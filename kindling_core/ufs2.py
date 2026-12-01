"""Minimal read-only UFS2 + GPT reader for OPNsense disk images.

Only what the installer builder needs: locate the UFS2 root filesystem inside a
GPT image, resolve a path to an inode, and report the file's size, mode and
byte offset in the image file.  No writes, no external dependencies.

Layout facts this module relies on (FreeBSD 15 / OPNsense 26.x, amd64):
  * UFS2 superblock at byte 65536 of the filesystem, magic 0x19540119 at +1372.
  * struct fs fields are 32-bit and begin at fixed offsets (see FIELD_* below);
    the layout has been stable across UFS2 releases.
  * UFS2 inodes are 256 bytes; inode blocks hold fs_inopb inodes and are
    fs_bsize bytes apart inside a cylinder group.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

SBLOCK_UFS2 = 65536
UFS_MAGIC = 0x19540119
UFS_ROOTINO = 2
INODE_SIZE = 256

# struct fs offsets (UFS2, little endian)
F_IBLKNO = 16
F_NCG = 44
F_BSIZE = 48
F_FSIZE = 52
F_FSBTODB = 100
F_NINDIR = 116
F_INOPB = 120
F_IPG = 184
F_FPG = 188
F_MAGIC = 1372

GPT_ESP = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"
GPT_UFS = ("516E7CB6-6ECF-11D6-8FF8-00022D09712B",)  # freebsd-ufs


class UFS2Error(Exception):
    """Raised when an image is not a supported UFS2 filesystem."""


@dataclass(frozen=True)
class Partition:
    index: int
    start: int          # bytes from the start of the image
    size: int           # bytes
    type_guid: str
    label: str


@dataclass(frozen=True)
class Entry:
    path: str
    inode: int
    offset: int         # byte offset of the file data in the image
    size: int           # di_size
    mode: int           # di_mode

    @property
    def is_file(self) -> bool:
        return (self.mode & 0o170000) == 0o100000


def _guid(raw: bytes) -> str:
    """Format a GPT GUID (mixed endian) as text."""
    d1, d2, d3 = struct.unpack_from("<IHH", raw, 0)
    d4 = raw[8:10].hex()
    d5 = raw[10:16].hex()
    return f"{d1:08X}-{d2:04X}-{d3:04X}-{d4.upper()}-{d5.upper()}"


def gpt_partitions(image: Path | str) -> list[Partition]:
    """Return the GPT partitions of an image, or [] when unpartitioned."""
    image = Path(image)
    with image.open("rb") as fh:
        fh.seek(512)
        header = fh.read(92)
        if len(header) < 92 or header[:8] != b"EFI PART":
            return []
        entries_lba, count, entry_size = struct.unpack_from("<QII", header, 72)
        fh.seek(entries_lba * 512)
        table = fh.read(count * entry_size)
    parts = []
    for i in range(count):
        raw = table[i * entry_size:(i + 1) * entry_size]
        if len(raw) < 128 or raw[:16] == b"\x00" * 16:
            continue
        start, end = struct.unpack_from("<QQ", raw, 32)
        label = raw[56:128].decode("utf-16-le", "replace").rstrip("\x00")
        parts.append(Partition(i + 1, start * 512, (end - start + 1) * 512,
                               _guid(raw), label))
    return parts


class UFS2:
    """Read-only view of a UFS2 filesystem inside an image file."""

    def __init__(self, image: Path, part_offset: int = 0):
        self.image = Path(image)
        self.part_offset = part_offset
        self._fh = self.image.open("rb")
        try:
            self._parse_superblock()
        except Exception:
            self._fh.close()
            raise

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> "UFS2":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- geometry -----------------------------------------------------------
    def _parse_superblock(self) -> None:
        self._fh.seek(self.part_offset + SBLOCK_UFS2)
        sb = self._fh.read(2048)
        if len(sb) < F_MAGIC + 4:
            raise UFS2Error("short read at superblock")
        self.magic = struct.unpack_from("<I", sb, F_MAGIC)[0]
        if self.magic != UFS_MAGIC:
            raise UFS2Error(
                f"no UFS2 superblock at {self.part_offset + SBLOCK_UFS2:#x} "
                f"(magic {self.magic:#010x}, expected {UFS_MAGIC:#010x})")
        get = lambda off: struct.unpack_from("<i", sb, off)[0]  # noqa: E731
        self.bsize = get(F_BSIZE)
        self.fsize = get(F_FSIZE)
        self.iblkno = get(F_IBLKNO)
        self.fsbtodb = get(F_FSBTODB)
        self.ipg = get(F_IPG)
        self.fpg = get(F_FPG)
        self.inopb = get(F_INOPB)
        self.nindir = get(F_NINDIR)
        if self.bsize <= 0 or self.fsize <= 0 or self.ipg <= 0 or self.inopb <= 0:
            raise UFS2Error("implausible UFS2 geometry")
        self.bpf = self.bsize // self.fsize
        self.frag_shift = self.fsbtodb + 9  # fragment -> byte offset

    def _byte_of_frag(self, frag: int) -> int:
        return self.part_offset + (frag << self.frag_shift)

    # -- inodes -------------------------------------------------------------
    def _inode_offset(self, ino: int) -> int:
        cg = ino // self.ipg
        within = ino % self.ipg
        frag = cg * self.fpg + self.iblkno + (within // self.inopb) * self.bpf
        return self._byte_of_frag(frag) + (within % self.inopb) * INODE_SIZE

    def inode(self, ino: int) -> tuple[int, int, list[int], list[int]]:
        """Return (mode, size, direct blocks, indirect blocks)."""
        self._fh.seek(self._inode_offset(ino))
        raw = self._fh.read(INODE_SIZE)
        if len(raw) != INODE_SIZE:
            raise UFS2Error(f"short read for inode {ino}")
        mode = struct.unpack_from("<H", raw, 0)[0]
        size = struct.unpack_from("<Q", raw, 16)[0]
        db = list(struct.unpack_from("<12Q", raw, 112))
        ib = list(struct.unpack_from("<3Q", raw, 208))
        return mode, size, db, ib

    def _blocks(self, ino: int) -> tuple[int, list[int]]:
        mode, size, db, ib = self.inode(ino)
        blocks = [b for b in db if b]
        if ib[0]:  # single indirect
            self._fh.seek(self._byte_of_frag(ib[0]))
            ptrs = struct.unpack(f"<{self.nindir}Q",
                                 self._fh.read(self.nindir * 8))
            blocks.extend(p for p in ptrs if p)
        if ib[1] or ib[2]:
            raise UFS2Error(f"inode {ino} uses double/triple indirect blocks")
        return size, blocks

    def read_data(self, ino: int) -> bytes:
        size, blocks = self._blocks(ino)
        out = bytearray()
        for block in blocks:
            self._fh.seek(self._byte_of_frag(block))
            out += self._fh.read(self.bsize)
            if len(out) >= size:
                break
        return bytes(out[:size])

    # -- paths --------------------------------------------------------------
    def _dir_entries(self, ino: int) -> list[tuple[int, str]]:
        data = self.read_data(ino)
        out: list[tuple[int, str]] = []
        off = 0
        while off + 8 <= len(data):
            d_ino, reclen, _d_type, namlen = struct.unpack_from("<IHBB", data, off)
            if reclen < 8 or off + reclen > len(data):
                break
            name = data[off + 8:off + 8 + namlen].decode("latin-1")
            if name not in (".", ".."):
                out.append((d_ino, name))
            off += reclen
        return out

    def lookup(self, path: str) -> Entry:
        """Resolve an absolute path to an Entry (raises UFS2Error if absent)."""
        ino = UFS_ROOTINO
        walk = [p for p in path.strip("/").split("/") if p]
        for part in walk:
            if not self.inode(ino)[0] & 0o170000 == 0o040000:
                raise UFS2Error(f"{path}: {part!r} parent is not a directory")
            match = None
            for child, name in self._dir_entries(ino):
                if name == part:
                    match = child
                    break
            if match is None:
                raise UFS2Error(f"{path}: component {part!r} not found")
            ino = match
        mode, size, db, ib = self.inode(ino)
        if not db:
            raise UFS2Error(f"{path}: no direct data block")
        return Entry(path, ino, self._byte_of_frag(db[0]), size, mode)

    def read(self, entry: Entry) -> bytes:
        data = self.read_data(entry.inode)
        if len(data) != entry.size:
            raise UFS2Error(f"{entry.path}: read {len(data)} of {entry.size} bytes")
        return data


def open_image(image: Path | str) -> UFS2:
    """Open the UFS2 filesystem inside an image, locating its partition."""
    image = Path(image)
    magic = struct.pack("<I", UFS_MAGIC)
    with image.open("rb") as fh:
        fh.seek(SBLOCK_UFS2 + F_MAGIC)
        if fh.read(4) == magic:
            return UFS2(image, 0)
    candidates = []
    for part in gpt_partitions(image):
        try:
            fh = image.open("rb")
            try:
                fh.seek(part.start + SBLOCK_UFS2 + F_MAGIC)
                if fh.read(4) == magic:
                    candidates.append(part)
            finally:
                fh.close()
        except OSError:
            continue
    if not candidates:
        raise UFS2Error("no UFS2 filesystem found in image")
    if len(candidates) > 1:
        names = ", ".join(f"p{p.index}" for p in candidates)
        raise UFS2Error(f"multiple UFS2 partitions ({names}); refusing to guess")
    return UFS2(image, candidates[0].start)


def esp_partition(image: Path | str) -> Partition:
    """Return the EFI system partition of a GPT image."""
    for part in gpt_partitions(image):
        if part.type_guid == GPT_ESP:
            return part
    raise UFS2Error("no EFI system partition in image")
