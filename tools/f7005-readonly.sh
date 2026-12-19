#!/bin/sh
# Run via an already authenticated Linux session. No device writes.
set -eu
export LC_ALL=C
board=$(cat /tmp/sysinfo/board_name)
printf 'board=%s\n' "$board"
cat /tmp/sysinfo/model
[ "$board" = zte,f7005mv3 ] || { echo "Unexpected board, stopping"; exit 2; }
uname -rm
grep -E '^DISTRIB_(RELEASE|TARGET|REVISION)=' /etc/openwrt_release
grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
cat /proc/mtd
for m in /sys/class/mtd/mtd[0-9]*; do
    case "$m" in *ro) continue;; esac
    printf '%s ' "${m##*/}"
    for field in name type offset size erasesize writesize oobsize bad_blocks ecc_failures corrected_bits; do
        if [ -r "$m/$field" ]; then printf '%s=%s ' "$field" "$(cat "$m/$field")"; fi
    done
    printf '\n'
done
for n in /sys/class/net/eth* /sys/class/net/lan*; do
    if [ -r "$n/operstate" ]; then printf '%s state=%s speed=%s\n' "${n##*/}" "$(cat "$n/operstate")" "$(cat "$n/speed" 2>/dev/null || true)"; fi
done
df -h /overlay || true
for util in nanddump fw_printenv sha256sum; do command -v "$util" || true; done
dmesg | grep -iE 'jffs2.*(crc|error)|uncorrectable|ecc failure|ubi.*(bad peb|error)' | tail -20 || true
