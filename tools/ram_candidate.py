"""Build the upstream F7005 N22 read-only adapter separately. Never install."""
import subprocess,sys,struct,zlib,hashlib
from boards import ROOT

def run(*args):
    subprocess.run([sys.executable,*args],check=True,cwd=ROOT)

def main():
    output=ROOT/'dist/experimental/f7005-n22-ram-readonly.img'
    base=ROOT/'.build/ram-readonly-f7005'
    run('tools/build.py','--vendor-ram','--board','f7005','--ubsan')
    symbols=subprocess.check_output(['nm',str(base.with_suffix('.elf'))],text=True)
    names={line.split()[-1] for line in symbols.splitlines() if line.strip()}
    if not {'bw_no_erase','bw_no_write_page','bw_no_reboot','bw_vendor_probe','bw_vendor_net'}<=names:
        raise ValueError('incomplete read-only adapter')
    if names & {'bw_f7005_erase_checked','bw_f7005_write_checked','bw_f7005_reboot'}:
        raise ValueError('unexpected mutating adapter')
    run('tools/mk_f7005_img.py','--bin',str(base.with_suffix('.bin')),'--elf',str(base.with_suffix('.elf')),
        '--name','RAM-ONLY-F7005-N22','--timestamp','0','--out',str(output))
    data=output.read_bytes()
    h,body=data[:64],data[64:]
    magic,crc,stamp,size,load,entry,dcrc=struct.unpack('>7I',h[:28])
    if len(data)>=160*1024 or (magic,stamp,size,load,entry,dcrc)!=(0x27051956,0,len(body),0x93000000,0x93000000,zlib.crc32(body)) or crc!=zlib.crc32(h[:4]+bytes(4)+h[8:]):
        raise ValueError('invalid RAM candidate')
    (output.parent/'SHA256SUMS').write_text(hashlib.sha256(data).hexdigest()+'  '+output.name+'\n')
    print('Static checks only. Not verified on hardware; do not install.')
if __name__=='__main__':main()
