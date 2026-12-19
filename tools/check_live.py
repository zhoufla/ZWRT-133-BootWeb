"""Stream only read-only Linux MTD nodes through a pinned SSH connection."""
import hashlib, subprocess, sys, zlib, struct, tarfile
import ctypes as C
from pathlib import Path
from os import environ
from ipaddress import IPv4Address
HOST=str(IPv4Address(environ.get("BOOTWEB_HOST","192.168.1.1")))

def query(cmd, length=None):
    key=Path(environ["BOOTWEB_HOSTS"]).resolve(strict=True)
    socket=environ.get("BOOTWEB_SOCKET")
    options=["-S",str(Path(socket).resolve(strict=True))] if socket else []
    data=subprocess.check_output(["ssh","-n",*options,"-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","UpdateHostKeys=no","-o","HostKeyAlgorithms=ssh-ed25519","-o","UserKnownHostsFile="+str(key),"-o","ConnectTimeout=5","root@"+HOST,cmd],timeout=90)
    if length is not None and len(data)!=length: raise ValueError(('short read',len(data),length))
    return data

def digest(data):return hashlib.sha256(data).hexdigest()
def read(i,n):return query(f"cat /dev/mtd{i}ro",n<<20)
if __name__=="__main__":
    if query("cat /tmp/sysinfo/board_name").strip()!=b'zte,f7005mv3':raise ValueError("wrong model")
    offsets=[0,3,5,7,23]
    sizes=[3,2,2,16,233]
    geo=query('for i in 0 1 2 3 4; do cd /sys/class/mtd/mtd$i && cat offset size erasesize writesize bad_blocks ecc_failures; done').split()
    if list(map(int,geo))!=[v for a,b in zip(offsets,sizes) for v in (a<<20,b<<20,131072,2048,0,0)]:raise ValueError('layout/ECC mismatch')
    root=Path(sys.argv[1])
    core=C.CDLL(str(Path(__file__).resolve().parents[1]/'.build/bootweb.so'))
    for i,n in enumerate(sizes[:4]):
        data=read(i,n)
        if data!=read(i,n): raise ValueError(f'mtd{i} changed')
        print(f'mtd{i} {len(data)} bytes two identical reads',digest(data),flush=True)
        if i==0:
            print("first block SHA256",digest(data[:131072]))
            print("environment CRC valid",int.from_bytes(data[0x280000:0x280004],"little")==zlib.crc32(data[0x280004:0x2a0000]))
            print("project snapshot match", bool(core.bw_snapshot_matches(0,data,C.c_size_t(2<<20))))
            env=data[0x280004:0x2a0000].split(b'\0')
            print("bootcmd references reserved slot",any(x.startswith(b'bootcmd=') and b'4c0000' in x.lower() for x in env))
        if i==1:
            slot=data[-262144:]
            print("last 256 KiB erased",slot==bytes([255])*len(slot))
            if slot[:4]==bytes.fromhex('27051956'):
                m,h,t,n,a,e,c,k,name=struct.unpack('>7I4s32s',slot[:64])
                if n>len(slot)-64 or zlib.crc32(slot[:4]+bytes(4)+slot[8:64])!=h or zlib.crc32(slot[64:64+n])!=c:
                    raise ValueError('invalid occupied slot')
                ref=root/'zte133-flash/flash-script/f7005/bootweb-f7005-ubi.img'
                print("occupied slot, uImage CRC OK",n+64,digest(slot[:64+n]))
                print("matches local upstream",slot[:64+n]==ref.read_bytes())
        if i==3:
            size=int.from_bytes(data[4:8],'big')
            if not 40<=size<=len(data):raise ValueError('invalid FIT size')
            fit=data[:size]
            err=C.create_string_buffer(192)
            ptr=C.c_void_p()
            length=C.c_size_t()
            if (core.bw_fit_check(fit,C.c_size_t(size),err) or
                core.bw_fit_dtb(fit,C.c_size_t(size),C.byref(ptr),C.byref(length),err) or
                core.bw_fdt_layout(ptr,length,0,err)):raise ValueError(err.value)
            print("project FIT and embedded F7005 DTB checks passed",size,digest(fit))
            for path in sorted(root.glob('*sysupgrade.bin')):
                with tarfile.open(path) as archive:
                    kernel=archive.extractfile('sysupgrade-zte_f7005mv3/kernel').read()
                print(path.name,"kernel matches",data.startswith(kernel))
    print(query('for i in 0 1 2 3 4; do cd /sys/class/mtd/mtd$i; echo mtd$i bad=$(cat bad_blocks) failed=$(cat ecc_failures) corrected=$(cat corrected_bits); done').decode())
