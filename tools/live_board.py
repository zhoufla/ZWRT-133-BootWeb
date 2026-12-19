"""Read-only Linux geometry, installed FIT and reserved slot checks. No raw dumps saved."""
from check_live import query,digest
from boards import profiles,ROOT
from boot_identity import code_match
import sys,ctypes as C,struct,zlib
def main(name):
    p,=[b for b in profiles() if b['layout']==name]
    if not p['id'] or query("cat /tmp/sysinfo/board_name").decode().strip()!=p['compatible']:raise ValueError('unexpected board')
    print(p['compatible'],query("uname -rm; grep DISTRIB_REVISION /etc/openwrt_release; df -h /overlay").decode())
    parts=p['partitions']+[dict(label='ubi',start_mib=0,size_mib=sum(b for a,b in p['ubi_mib']))]
    rows=query('for m in /sys/class/mtd/mtd[0-9]*; do [ -f "$m/offset" ] || continue; cd "$m"; echo "${m##*/}|$(cat name)|$(cat offset size erasesize writesize bad_blocks ecc_failures corrected_bits | xargs)"; done').decode().splitlines()
    if len(rows)!=len(parts):raise ValueError('unexpected MTD count')
    bad=[]
    print('MTD: name | offset size erase page bad failed corrected')
    for i,row in enumerate(rows):
        print(row)
        dev,label,values=row.split('|')
        idx=int(dev[3:])
        v=parts[idx]
        nums=list(map(int,values.split()))
        if label!=v['label'] or nums[:4]!=[v['start_mib']<<20,v['size_mib']<<20,131072,2048] or nums[5]:
            raise ValueError('geometry/ECC mismatch')
        if nums[4]:bad.append(idx)
    print(query("dmesg |grep -iE 'nand:|good PEB|bad erase|ECC fail' |head -24").decode())
    lib=C.CDLL(str(ROOT/'.build/bootweb.so'))
    for i in (0,3,2):
        if i in bad:
            print('skip MTD with bad blocks',i);continue
        size=parts[i]['size_mib']<<20
        data=query(f'cat /dev/mtd{i}ro',size)
        if query(f'sha256sum /dev/mtd{i}ro').decode().split()[0]!=digest(data):raise ValueError('inconsistent NAND read')
        print('mtd',i,'double read SHA256',digest(data),flush=True)
        if i==0:
            print('pre-env code SHA256 and unique board match',*code_match(p,data))
            print('full snapshot match',bool(lib.bw_snapshot_matches(p['id'],data,C.c_size_t(size))))
            print('first block',digest(data[:131072]))
        if i==3:
            slot=data[-262144:]
            print('slot erased',slot==b'\xff'*len(slot))
            if slot[:4]==bytes.fromhex('27051956'):
                m,h,t,n,a,e,c,k,label=struct.unpack('>7I4s32s',slot[:64])
                print('uImage',label.rstrip(b'\0'),n,'crc',n<=len(slot)-64 and zlib.crc32(slot[:4]+bytes(4)+slot[8:64])==h and zlib.crc32(slot[64:64+n])==c)
        if i==2:
            start=data.find(bytes.fromhex('d00dfeed'),0,512)
            if start not in (0,480):raise ValueError('unknown kernel format')
            fit=data[start:start+int.from_bytes(data[start+4:start+8],'big')]
            print('FIT',start,len(fit),digest(fit))
            err=C.create_string_buffer(192)
            ptr=C.c_void_p()
            length=C.c_size_t()
            if (lib.bw_fit_check(fit,C.c_size_t(len(fit)),err) or
                lib.bw_fit_board(fit,C.c_size_t(len(fit)),p['id'],err) or
                lib.bw_fit_dtb(fit,C.c_size_t(len(fit)),C.byref(ptr),C.byref(length),err) or
                lib.bw_fdt_layout(ptr,length,p['id'],err)):raise ValueError(err.value)
            print('embedded DTB and FIT configuration match')
    print('Linux read-only checks finished. No device writes.')
if __name__=='__main__':main(sys.argv[1])
