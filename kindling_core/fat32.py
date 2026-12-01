"""Tiny FAT32 reader/writer for the EFI partition of an OPNsense image.

Only what the installer builder needs: list the root directory, write small
files with 8.3 names, read them back. Pure Python, so the builder runs on
Windows or macOS without mtools and without WSL.

Deliberate limits: FAT32 only, root directory only, short names only.
"""
from __future__ import annotations

import struct
from pathlib import Path

ATTR_DIRECTORY = 0x10
ATTR_ARCHIVE = 0x20
ATTR_LFN = 0x0F
FAT_EOC = 0x0FFFFFFF
FAT_MASK = 0x0FFFFFFF


def short_name(name: str) -> bytes:
    """Return an 11-byte FAT short name (upper case, space padded)."""
    name = name.upper()
    base, _, ext = name.partition(".")
    if not base or len(base) > 8 or len(ext) > 3:
        raise ValueError(f"{name!r} is not a valid 8.3 name")
    bad = set(' "*/:<>?\\|+[],;=')
    if bad & set(base + ext):
        raise ValueError(f"{name!r} contains characters FAT rejects")
    return base.ljust(8).encode("ascii") + ext.ljust(3).encode("ascii")


class FAT32:
    def __init__(self, image: Path | str, offset: int = 0):
        self.image = Path(image)
        self.offset = offset
        self._fh = self.image.open("r+b")
        try:
            self._read_bpb()
        except Exception:
            self._fh.close()
            raise
        self._fat = bytearray(self._read_fat())

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> "FAT32":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- geometry -----------------------------------------------------------
    def _read_bpb(self) -> None:
        self._fh.seek(self.offset)
        sector = self._fh.read(512)
        if len(sector) < 512 or sector[510:512] != b"\x55\xaa":
            raise ValueError("not a FAT boot sector")
        (self.bps, self.spc, self.reserved, self.nfats, _rootent,
         _tot16, _media, _fatsz16) = struct.unpack_from("<HBHBHHBH", sector, 11)
        self.total, self.fatsz = struct.unpack_from("<II", sector, 32)
        self.root_cluster, self.fsinfo = struct.unpack_from("<IH", sector, 44)
        if self.bps not in (512, 1024, 2048, 4096) or not self.fatsz or not self.total:
            raise ValueError("not a FAT32 volume")
        self.cluster_size = self.bps * self.spc
        self.fat_offset = self.offset + self.reserved * self.bps
        self.fat_size = self.fatsz * self.bps
        self.data_offset = self.fat_offset + self.nfats * self.fat_size

    def _cluster_offset(self, cluster: int) -> int:
        return self.data_offset + (cluster - 2) * self.cluster_size

    def _cluster_count(self) -> int:
        return (self.total - (self.reserved + self.nfats * self.fatsz)) // self.spc

    # -- FAT ----------------------------------------------------------------
    def _read_fat(self) -> bytes:
        self._fh.seek(self.fat_offset)
        return self._fh.read(self.fat_size)

    def fat_get(self, cluster: int) -> int:
        return struct.unpack_from("<I", self._fat, cluster * 4)[0] & FAT_MASK

    def _fat_set(self, cluster: int, value: int) -> None:
        struct.pack_into("<I", self._fat, cluster * 4, value & FAT_MASK)

    # -- directory ----------------------------------------------------------
    def _read_cluster(self, cluster: int) -> bytes:
        self._fh.seek(self._cluster_offset(cluster))
        return self._fh.read(self.cluster_size)

    def _write_cluster(self, cluster: int, data: bytes) -> None:
        self._fh.seek(self._cluster_offset(cluster))
        self._fh.write(data)

    def _chain(self, start: int) -> list[int]:
        out: list[int] = []
        cluster = start
        while 2 <= cluster < 0x0FFFFFF8:
            out.append(cluster)
            cluster = self.fat_get(cluster)
            if len(out) > 4096:
                raise ValueError("cluster chain loop")
        return out

    def _slots(self) -> list[int]:
        """Volume offsets of every 32-byte directory slot in the root dir."""
        out = []
        for cluster in self._chain(self.root_cluster):
            out.extend(self._cluster_offset(cluster) + off
                       for off in range(0, self.cluster_size, 32))
        return out

    def _entry_at(self, slot: int) -> bytes:
        self._fh.seek(slot)
        return self._fh.read(32)

    def list(self) -> list[str]:
        names = []
        for slot in self._slots():
            entry = self._entry_at(slot)
            if entry[0] == 0x00:
                break
            if entry[0] == 0xE5:
                continue
            if entry[11] == ATTR_LFN or entry[11] & 0x3F == 0x08:
                continue
            raw = entry[0:11]
            if raw[0] == 0x05:
                raw = b"\xe5" + raw[1:]
            base = raw[0:8].decode("ascii", "replace").rstrip()
            ext = raw[8:11].decode("ascii", "replace").rstrip()
            names.append(base + ("." + ext if ext else ""))
        return names

    def find(self, name: str) -> tuple[int, int, int] | None:
        """Return (slot, first cluster, size) for a file, or None."""
        want = short_name(name)
        for slot in self._slots():
            entry = self._entry_at(slot)
            if entry[0] == 0x00:
                break
            if entry[0] == 0xE5 or entry[11] == ATTR_LFN:
                continue
            if entry[0:11] == want and not entry[11] & ATTR_DIRECTORY:
                start = (struct.unpack_from("<H", entry, 20)[0] << 16) | \
                    struct.unpack_from("<H", entry, 26)[0]
                size = struct.unpack_from("<I", entry, 28)[0]
                return slot, start, size
        return None

    def read_file(self, name: str) -> bytes | None:
        found = self.find(name)
        if found is None:
            return None
        _slot, start, size = found
        out = bytearray()
        for cluster in self._chain(start):
            out += self._read_cluster(cluster)
            if len(out) >= size:
                break
        return bytes(out[:size])

    # -- allocation ---------------------------------------------------------
    def _alloc(self, count: int) -> list[int]:
        clusters: list[int] = []
        for cluster in range(2, self._cluster_count() + 2):
            if len(clusters) == count:
                break
            if self.fat_get(cluster) == 0:
                clusters.append(cluster)
        if len(clusters) < count:
            raise OSError("EFI partition is full")
        return clusters

    def _free_chain(self, start: int) -> None:
        for cluster in self._chain(start):
            self._fat_set(cluster, 0)

    def _free_slot(self) -> int:
        for slot in self._slots():
            first = self._entry_at(slot)[0]
            if first == 0xE5:
                return slot
            if first == 0x00:
                # the used entry becomes the new end-of-directory marker, so
                # clear the next slot in case it still holds old data
                cluster = (slot - self.data_offset) // self.cluster_size + 2
                limit = self._cluster_offset(cluster) + self.cluster_size
                if slot + 64 <= limit:
                    self._fh.seek(slot + 32)
                    self._fh.write(b"\x00" * 32)
                return slot
        cluster = self._alloc(1)[0]
        self._fat_set(cluster, FAT_EOC)
        self._fat_set(self._chain(self.root_cluster)[-1], cluster)
        self._write_cluster(cluster, b"\x00" * self.cluster_size)
        return self._cluster_offset(cluster)

    def _drop_lfn(self, slot: int) -> None:
        """Mark any long-name entries just before an entry as deleted."""
        idx = self._slots().index(slot)
        prev = idx - 1
        while prev >= 0:
            entry = self._entry_at(self._slots()[prev])
            if entry[11] != ATTR_LFN:
                return
            self._fh.seek(self._slots()[prev])
            self._fh.write(b"\xe5")
            prev -= 1

    # -- writing ------------------------------------------------------------
    def write_file(self, name: str, data: bytes) -> None:
        want = short_name(name)
        found = self.find(name)
        if found:
            slot, old_start, _size = found
            self._free_chain(old_start)
            self._drop_lfn(slot)
        else:
            slot = self._free_slot()
        count = max(1, (len(data) + self.cluster_size - 1) // self.cluster_size)
        clusters = self._alloc(count)
        for i, cluster in enumerate(clusters):
            chunk = data[i * self.cluster_size:(i + 1) * self.cluster_size]
            self._write_cluster(cluster, chunk.ljust(self.cluster_size, b"\x00"))
        for i, cluster in enumerate(clusters):
            self._fat_set(cluster, clusters[i + 1] if i + 1 < len(clusters) else FAT_EOC)
        entry = bytearray(32)
        entry[0:11] = want
        entry[11] = ATTR_ARCHIVE
        start = clusters[0]
        struct.pack_into("<H", entry, 20, (start >> 16) & 0xFFFF)
        struct.pack_into("<H", entry, 26, start & 0xFFFF)
        struct.pack_into("<I", entry, 28, len(data))
        self._fh.seek(slot)
        self._fh.write(entry)

    def flush(self) -> None:
        for copy in range(self.nfats):
            self._fh.seek(self.fat_offset + copy * self.fat_size)
            self._fh.write(self._fat)
        free = sum(1 for c in range(2, self._cluster_count() + 2)
                   if self.fat_get(c) == 0)
        fsinfo_offset = self.offset + self.fsinfo * self.bps
        self._fh.seek(fsinfo_offset)
        info = bytearray(self._fh.read(512).ljust(512, b"\x00"))
        struct.pack_into("<I", info, 488, free)
        struct.pack_into("<I", info, 492, 2)
        self._fh.seek(fsinfo_offset)
        self._fh.write(info)
        self._fh.flush()
