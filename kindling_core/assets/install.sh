#!/bin/sh
# Stage-2 JSON installer. Runs from the stick's EFI partition; clones the boot
# disk to the target, grows the target filesystem, applies the deployment profile
# to the cloned config, removes every installer entry point from the target and
# powers off (or reboots).
#
# The EFI partition uses 8.3 names (INSTALL.SH, APPLY.PY, DEPLOY.JSN) so the
# builder can write it with plain Python instead of mtools.
set -eu

HERE=$(dirname "$0")
LOG=/tmp/deploy.log

first_file() {
    for name in "$@"; do
        if [ -f "$name" ]; then
            printf '%s\n' "$name"
            return 0
        fi
    done
    return 1
}

DEPLOY=$(first_file "$HERE/deploy.json" "$HERE/DEPLOY.JSON" "$HERE/DEPLOY.JSN" || true)
APPLY=$(first_file "$HERE/apply-deploy.py" "$HERE/APPLY-DEPLOY.PY" "$HERE/APPLY.PY" || true)

log() {
    echo "install: $*" | tee -a "$LOG" > /dev/console
}

fail() {
    log "FAILED: $*"
    exit 1
}

[ -n "${DEPLOY:-}" ] || fail "deploy.json missing on the EFI partition"
[ -n "${APPLY:-}" ] || fail "apply-deploy.py missing on the EFI partition"

# --- source disk: the filesystem backing / -----------------------------------
real=$(glabel status 2>/dev/null | awk '$1 ~ /^ufs\// {print $3; exit}')
[ -n "$real" ] || real=$(df -P / | awk 'NR==2 { print $1 }')
SRC=$(printf '%s\n' "$real" | sed -e 's|^/dev/||' -e 's|p[0-9][0-9]*$||')
[ -c "/dev/$SRC" ] || fail "no /dev/$SRC (root is $real)"

# --- target disk --------------------------------------------------------------
read_json() {
    python3 - "$DEPLOY" "$1" <<'PY' 2>/dev/null || true
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        value = json.load(handle)
    for key in sys.argv[2].split("."):
        value = value.get(key)
    print("" if value is None else value)
except Exception:
    print("")
PY
}

TARGET=$(read_json target_disk)
[ -n "$TARGET" ] || TARGET=auto
if [ "$TARGET" = "auto" ]; then
    CANDIDATES=""
    FOUND=0
    for disk in $(sysctl -n kern.disks | tr ' ' '\n' | sort); do
        case "$disk" in
            cd*|md*|sr*|fd*) continue ;;
        esac
        [ "$disk" = "$SRC" ] && continue
        CANDIDATES="$CANDIDATES $disk"
        FOUND=$((FOUND + 1))
        if [ "$FOUND" -eq 1 ]; then
            TARGET=$disk
        fi
    done
    [ "$FOUND" -ge 1 ] || fail "no target disk found (disks: $(sysctl -n kern.disks))"
    [ "$FOUND" -eq 1 ] || fail "multiple candidate disks ($CANDIDATES); set target_disk in deploy.json"
fi
DST=/dev/$TARGET
[ -c "$DST" ] || fail "no $DST"
[ "$TARGET" != "$SRC" ] || fail "refusing to write the source disk $SRC"

# --- size pre-check -----------------------------------------------------------
END_SEC=$(gpart show "$SRC" | awk '/^[[:space:]]+[0-9]/ { end = $1 + $2 } END { print end }')
[ -n "$END_SEC" ] || fail "cannot read the extent of $SRC"
NEED=$(( END_SEC * 512 ))
# A blank target has no GPT yet, so ask GEOM for the media size instead.
T_BYTES=$(diskinfo "$DST" 2>/dev/null | awk '{ print $3 }')
[ -n "$T_BYTES" ] || T_BYTES=$(geom disk list "$DST" 2>/dev/null | awk '/Mediasize:/ { print $2; exit }')
[ -n "$T_BYTES" ] || fail "cannot read the size of $DST"
[ "$T_BYTES" -ge "$NEED" ] || fail "target $DST is $T_BYTES bytes, need at least $NEED"

COUNT=$(( (NEED + 4194303) / 4194304 ))
log "$SRC -> $TARGET ($END_SEC sectors, $COUNT x 4M)"

# --- clone --------------------------------------------------------------------
dd if="/dev/$SRC" of="$DST" bs=4M count="$COUNT" status=progress
sync

gpart recover "$DST" || true
PART_IDX=$(gpart show -p "$DST" | awk '/freebsd-ufs/ { sub(/.*p/, "", $3); print $3; exit }')
[ -n "$PART_IDX" ] || fail "no UFS partition on $DST"
gpart resize -i "$PART_IDX" "$DST" || true
growfs -y "${DST}p${PART_IDX}" || true

# --- apply profile ------------------------------------------------------------
mkdir -p /mnt/target
mount -t ufs "${DST}p${PART_IDX}" /mnt/target || fail "cannot mount the target"
mkdir -p /mnt/target/conf
if [ ! -f /mnt/target/conf/config.xml ]; then
    cp /mnt/target/usr/local/etc/config.xml /mnt/target/conf/config.xml \
        || fail "no default config.xml on the target"
fi
mkdir -p /mnt/target/usr/local/sbin
cp "$APPLY" /mnt/target/usr/local/sbin/apply-deploy.py
chmod 755 /mnt/target/usr/local/sbin/apply-deploy.py
cp "$DEPLOY" /mnt/target/conf/deploy.json
python3 /mnt/target/usr/local/sbin/apply-deploy.py \
    /mnt/target/conf/deploy.json /mnt/target/conf/config.xml || fail "apply-deploy.py failed"
python3 -c 'import sys, xml.etree.ElementTree as ET; ET.parse(sys.argv[1])' \
    /mnt/target/conf/config.xml || fail "patched config.xml does not parse"
python3 - /mnt/target/conf/config.xml <<'PY' >> "$LOG"
import sys, xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
for role in ("wan", "lan"):
    node = root.find("interfaces/" + role)
    if node is None:
        print(f"config: {role} missing")
        continue
    print(f"config: {role} if={node.findtext('if')} "
          f"ipaddr={node.findtext('ipaddr')} subnet={node.findtext('subnet')}")
print("config: hostname=" + str(root.findtext("system/hostname")))
PY

# --- put the real /etc/rc back and remove every installer entry point --------
if [ -f "$HERE/RCORIG.BIN" ]; then
    cp "$HERE/RCORIG.BIN" /mnt/target/etc/rc
    chmod 644 /mnt/target/etc/rc
fi
rm -f /mnt/target/conf/deploy.json
rm -f /mnt/target/etc/rc.local
rm -f /mnt/target/root/install-to-disk.sh
for hook in /mnt/target/usr/local/etc/rc.syshook.d/early/*; do
    case "$hook" in
        *10-install|*10-autoinstall) rm -f "$hook" ;;
    esac
done
mkdir -p /mnt/esp
if mount -t msdosfs "${DST}p1" /mnt/esp 2>/dev/null; then
    rm -f /mnt/esp/INSTALL.SH /mnt/esp/install.sh
    rm -f /mnt/esp/APPLY.PY /mnt/esp/DEPLOY.JSN /mnt/esp/RCORIG.BIN
    rm -f /mnt/esp/deploy.json /mnt/esp/apply-deploy.py
    umount /mnt/esp
fi

mkdir -p /mnt/target/var/log
cp "$LOG" /mnt/target/var/log/deploy.log 2>/dev/null || true
touch /mnt/target/root/.install-done
sync
umount /mnt/target || fail "cannot unmount the target"
rmdir /mnt/target 2>/dev/null || true

ACTION=$(read_json shutdown)
case "${ACTION:-halt}" in
    reboot) log "done on $TARGET; rebooting"; reboot ;;
    *)      log "done on $TARGET; powering off"; halt -p ;;
esac
