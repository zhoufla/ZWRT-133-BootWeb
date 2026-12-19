"""Compare immutable pre-environment ranges only. Never export boot contents."""
from check_live import query,digest
from pathlib import Path
import zipfile,sys
from boards import profiles
p,=[p for p in profiles() if p['layout']==sys.argv[1]]
if query("cat /tmp/sysinfo/board_name").decode().strip()!=p['compatible']:raise ValueError('unexpected board')
data=query('cat /dev/mtd0ro',2097152)
end=p['env_kib'][0]*1024
print('pre-env SHA256',digest(data[:end]))
def compare(other):
    print('matching pre-env:',data[:end]==other[:end],'matching env:',data[end:]==other[end:],'different 128K blocks:',[i for i in range(16) if data[i*131072:(i+1)*131072]!=other[i*131072:(i+1)*131072]])
root=Path(sys.argv[2])
if p['id']==1:
    for f in sorted(root.glob('*备份*.zip')):
        with zipfile.ZipFile(f) as z:
            entry,=[e for e in z.infolist() if e.filename.endswith('/mtd1.img') and e.file_size==2097152]
            compare(z.read(entry))
else:
    for f in sorted(root.glob('*/files/mtd0_whole.bin' if p['id']==3 else 'backup/pre-sysupgrade/mtd0_boot.bin')):
        with f.open('rb') as stream:compare(stream.read(2097152))
