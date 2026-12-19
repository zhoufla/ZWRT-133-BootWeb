"""Build strictly read-only RAM probe candidates for all 4 boards. Never install."""
import subprocess,sys,struct,zlib,hashlib
from boards import ROOT

CANDIDATES = (
    ("f7005", "f7005-n22-ram-readonly.img", "RAM-ONLY-F7005-N22"),
    ("sg350h", "sg350h-ram-readonly.img", "RAM-ONLY-SG350H"),
    ("sk-d840n", "sk-d840n-ram-readonly.img", "RAM-ONLY-SK-D840N"),
    ("sk-d847n", "sk-d847n-ram-readonly.img", "RAM-ONLY-SK-D847N"),
)

def run(*args):
    subprocess.run([sys.executable,*args],check=True,cwd=ROOT)

def main():
    outdir=ROOT/'dist/experimental'
    outdir.mkdir(parents=True,exist_ok=True)
    sums=[]
    for board,filename,label in CANDIDATES:
        output=outdir/filename
        base=ROOT/f'.build/ram-readonly-{board}'
        run('tools/build.py','--vendor-ram','--board',board,'--ubsan')
        symbols=subprocess.check_output(['nm',str(base.with_suffix('.elf'))],text=True)
        names={line.split()[-1] for line in symbols.splitlines() if line.strip()}
        if not {'bw_no_erase','bw_no_write_page','bw_no_reboot','bw_vendor_probe','bw_vendor_net'}<=names:
            raise ValueError(f'incomplete read-only adapter: {board}')
        if names & {'bw_f7005_erase_checked','bw_f7005_write_checked','bw_f7005_reboot'}:
            raise ValueError(f'unexpected mutating adapter: {board}')
        run('tools/mk_f7005_img.py','--bin',str(base.with_suffix('.bin')),'--elf',str(base.with_suffix('.elf')),
            '--name',label,'--timestamp','0','--out',str(output))
        data=output.read_bytes()
        h,body=data[:64],data[64:]
        magic,crc,stamp,size,load,entry,dcrc=struct.unpack('>7I',h[:28])
        if len(data)>=160*1024 or (magic,stamp,size,load,entry,dcrc)!=(0x27051956,0,len(body),0x93000000,0x93000000,zlib.crc32(body)) or crc!=zlib.crc32(h[:4]+bytes(4)+h[8:]):
            raise ValueError(f'invalid RAM candidate: {board}')
        sums.append(hashlib.sha256(data).hexdigest()+'  '+output.name)
        print(output.name,len(data),flush=True)
    (outdir/'SHA256SUMS').write_text('\n'.join(sums)+'\n')
    print('Static checks only. Not verified on hardware; do not install.')
if __name__=='__main__':main()
