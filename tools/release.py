"""Build offline ARM64 artifacts with reproducible legacy uImage headers."""
from pathlib import Path
import hashlib, json, struct, subprocess, sys, zlib
from boards import NAMES,ROOT
from verify import dependency

def digest(data):
    return hashlib.sha256(data).hexdigest()

def check(blob,name):
    if not 64<len(blob)<160*1024: raise ValueError('invalid image size')
    header,body=blob[:64],blob[64:]
    magic,hcrc,stamp,size,load,entry,crc,kind,label=struct.unpack('>7I4s32s',header)
    if (magic,stamp,size,load,entry,kind,label.rstrip(b'\0'))!=(0x27051956,0,len(body),0x93000000,0x93000000,bytes([17,22,1,0]),('offline-'+name).encode()):
        raise ValueError('image/board mismatch')
    if zlib.crc32(body)!=crc or zlib.crc32(header[:4]+bytes(4)+header[8:])!=hcrc:
        raise ValueError('image CRC mismatch')

def main():
    out=ROOT/'dist'
    out.mkdir(exist_ok=True)
    lock=json.loads((ROOT/'tools/dependencies.lock.json').read_text())
    zig=ROOT/'.build/toolchain/zig-x86_64-linux-0.14.1/zig'
    if digest(zig.read_bytes())!=lock['zig']['linux_executable_sha256']:raise ValueError('unexpected compiler')
    if dependency(ROOT/'third_party/lwip/src')['source_and_headers_sha256']!=lock['lwip']['source_and_headers_sha256']:raise ValueError('unexpected lwIP')
    hashes=[]
    for i,name in enumerate(NAMES):
        cmd=[sys.executable,'tools/build.py','--board',name]
        if not i:cmd+=['--ubsan','--test-net','--test-service','--test-core']
        subprocess.run(cmd,check=True,cwd=ROOT)
        body=(ROOT/f'.build/offline-{name}.bin').read_bytes()
        header=struct.pack('>7I4B32s',0x27051956,0,0,len(body),0x93000000,0x93000000,zlib.crc32(body),17,22,1,0,('offline-'+name).encode())
        blob=header[:4]+struct.pack('>I',zlib.crc32(header))+header[8:]+body
        check(blob,name)
        path=out/('zwrt-bootweb-'+('f7005mv3' if not i else name)+'.img')
        path.write_bytes(blob)
        hashes.append(digest(blob)+'  '+path.name)
        print(path.name,len(blob),flush=True)
    (out/'SHA256SUMS').write_text('\n'.join(hashes)+'\n')
    subprocess.run([sys.executable,'-m','unittest','discover','-s','tests'],cwd=ROOT,check=True)
if __name__=='__main__':main()
