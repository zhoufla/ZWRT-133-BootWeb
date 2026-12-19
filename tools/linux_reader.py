"""Pinned SSH transport for the Linux-only read-only preview."""

import subprocess
import threading
from tools.boards import profiles
from tools.check_live import query,digest

class LinuxReader:
    def __init__(self,layout):
        self.board,=[p for p in profiles() if p['layout']==layout]
        self.lock=threading.Lock()
        self.parts={part['backup']:(i,part) for i,part in enumerate(self.board['partitions']) if part['readonly']}
        self.verify()
        self.base=query('dd if=/dev/mtd0ro bs=131072 count=1 2>/dev/null | sha256sum').split()[0].decode()
        if len(self.base)!=64:raise ValueError('no boot fingerprint')

    def verify(self):
        data=query('cat /tmp/sysinfo/board_name; for m in /sys/class/mtd/mtd[0-9]*; do [ -f "$m/offset" ] || continue; cd "$m"; echo "${m##*/}|$(cat name)|$(cat offset size erasesize writesize bad_blocks ecc_failures | xargs)"; done').decode().splitlines()
        if data[0]!=self.board['compatible']:raise ValueError('device identity mismatch')
        rows={}
        for line in data[1:]:
            dev,label,values=line.split('|')
            rows[dev]=(label,list(map(int,values.split())))
        for i,part in enumerate(self.board['partitions']):
            label,values=rows.get(f'mtd{i}',('',[]))
            if label!=part['label'] or values[:4]!=[part['start_mib']<<20,part['size_mib']<<20,131072,2048] or len(values)!=6:
                raise ValueError('unverified partition geometry')
        return rows

    def backup(self,key):
        if key not in self.parts:raise ValueError('partition not available')
        i,part=self.parts[key]
        with self.lock:
            try:
                if any(self.verify()[f'mtd{i}'][1][4:]):raise ValueError('bad block or ECC failure')
                blob=query(f'cat /dev/mtd{i}ro',part['size_mib']<<20)
                if digest(blob)!=query(f'sha256sum /dev/mtd{i}ro').decode().split()[0]:
                    raise ValueError('readback mismatch')
                if any(self.verify()[f'mtd{i}'][1][4:]):raise ValueError('bad block or ECC failure')
                return blob
            except subprocess.SubprocessError as exc:
                raise ValueError('device unavailable') from exc
