"""Compare a live Skyworth WLAN partition to local backups without saving device data."""
import argparse
from pathlib import Path
import re
from tools.check_live import query, digest
from tools.linux_reader import LinuxReader


def local_matches(profile, root, sha):
    part, = [p for p in profile['partitions'] if p['label'] == 'wlan' and p['readonly']]
    size = part['size_mib'] << 20
    if profile['layout'] == 'sk-d840n':
        candidates = [root / 'backup/pre-sysupgrade/mtd7_wlan.bin']
        expected, offset = size, 0
    elif profile['layout'] == 'sk-d847n':
        candidates = sorted(root.glob('*/files/mtd0_whole.bin'))
        expected, offset = 256 << 20, part['start_mib'] << 20
    else:
        raise ValueError('unsupported WLAN backup format')
    hits = []
    for index, file in enumerate(candidates, 1):
        if file.stat().st_size != expected:
            raise ValueError('unexpected backup length')
        with file.open('rb') as stream:
            stream.seek(offset)
            block = stream.read(size)
        if len(block) == size and digest(block) == sha:
            hits.append(index)
    if len(hits) != 1:
        raise ValueError(f'expected one matching WLAN partition, found {len(hits)}')
    return hits[0], len(candidates)


def verify_eeprom(records):
    if len(records) != 3:
        raise ValueError('expected extracted calibration and both PHYs')
    fingerprints = set()
    for line in records:
        fields = line.split()
        if len(fields) != 2 or fields[0] != '4096' or not re.fullmatch('[0-9a-f]{64}', fields[1]):
            raise ValueError('missing or truncated EEPROM')
        fingerprints.add(fields[1])
    if len(fingerprints) != 1 or fingerprints & {digest(bytes(4096)), digest(b'\xff'*4096)}:
        raise ValueError('EEPROM mismatch or blank data')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layout',choices=['sk-d840n','sk-d847n'])
    parser.add_argument('directory',type=Path)
    args = parser.parse_args()
    device = LinuxReader(args.layout)
    sha = digest(device.backup('wlan'))
    hit, total = local_matches(device.board,args.directory,sha)
    print(f'{args.layout}: WLAN matches backup {hit} of {total} in sorted order, SHA256 {sha}')
    if args.layout == 'sk-d847n':
        records = query("""set -e
for f in /tmp/zte-wlan/mt7916_eeprom.bin /sys/kernel/debug/ieee80211/phy0/mt76/eeprom /sys/kernel/debug/ieee80211/phy1/mt76/eeprom; do
    [ -r "$f" ] || exit 2
    n=$(wc -c < "$f")
    h=$(sha256sum "$f")
    echo "$n ${h%% *}"
done""").decode().splitlines()
        verify_eeprom(records)
        print('MT7916: both PHY EEPROMs match extracted 4096-byte calibration')


if __name__=='__main__':
    main()
