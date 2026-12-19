"""Read only known backup regions, never export device-specific data."""
from pathlib import Path
import hashlib,zipfile,sys
import ctypes as C
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host.core import Core,LAYOUTS
def verify(board,boot,others):
    if len(boot)!=2097152 or len(others)!=6291456:raise ValueError('wrong partition sizes')
    match=Core().lib.bw_snapshot_matches
    match.argtypes=[C.c_uint32,C.c_void_p,C.c_size_t]
    if [name for name,index in LAYOUTS.items() if match(index,boot,len(boot))]!=[board]:raise ValueError("unknown or ambiguous boot snapshot")
    print(board,hashlib.sha256(boot).hexdigest(),'tail blank:',others[-262144:]==b'\xff'*262144)
if __name__=='__main__':
    root=Path(sys.argv[1])
    base=root/'SK-D840N/backup/pre-sysupgrade'
    verify('sk-d840n',(base/'mtd0_boot.bin').read_bytes(),(base/'mtd3_others.bin').read_bytes())
    for f in (root/'SK-D847N').glob('*/files/mtd0_whole.bin'):
        with f.open('rb') as fp:
            boot=fp.read(2097152)
            fp.seek(0x4200000)
            verify('sk-d847n',boot,fp.read(6291456))
    for f in (root/'SG350H').glob('*备份*.zip'):
        with zipfile.ZipFile(f) as z:
            def part(i):
                entry,=[e for e in z.infolist() if e.filename.endswith(f'/mtd{i}.img')]
                if entry.file_size>6291456:raise ValueError('oversized backup')
                return z.read(entry)
            verify('sg350h',part(1),part(7))
