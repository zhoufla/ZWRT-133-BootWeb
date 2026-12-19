import sys,unittest,threading,http.client
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from control import RecoverySlot
from boards import profiles,NAMES
from fixtures import system,sg350h_slot,sg350h_initramfs,meta,squashfs
from tools.serve_demo import Demo
from tools.replay import seed,replay
from host.core import Core,ValidationError

class Offline(unittest.TestCase):
    def test_concat(self):
        for i,p in enumerate(profiles()[1:],1):
            board=p['compatible'].replace(',','_')
            devices=[p['compatible']]
            if i==1:devices+=['zte,sg351-sg350-v1.1','zte,zxslc-sg351-sg350-v1_1']
            data=system({'CONTROL':f'BOARD={board}\n'.encode(),
                         'kernel':sg350h_slot(fit_data=sg350h_initramfs(dtb_board=p['compatible'])),
                         'root':squashfs(33<<20)},metadata=meta(board,devices),prefix='sysupgrade-'+board)
            result,nand=replay(p['layout'],data)
            self.assertGreater(result.writes[0].length,32<<20)
            self.assertEqual(nand.read(p['ubi_mib'][1][0]<<20,4),b'UBI#')
            self.assertFalse(nand.writable(0x4200000,1))
            with self.assertRaises(ValidationError):
                Core(testing=True).validate(data,layout=NAMES[1+i%3])

    def test_cycle(self):
        for name in NAMES:
            path=ROOT/'dist'/('zwrt-bootweb-'+('f7005mv3' if name=='f7005' else name)+'.img')
            image=path.read_bytes()
            before=b'\xff'*262144,{'bootcmd':'initial','other':'retain'}
            slot=RecoverySlot(name,*before)
            with self.assertRaises(ValueError):slot.install(image[:-1])
            slot.install(image)
            with self.assertRaises(ValueError):slot.install(image)
            slot.rollback()
            self.assertEqual((slot.slot,slot.env),before)
            with self.assertRaises(ValueError):RecoverySlot(name,bytes(262144),before[1]).install(image)

    def test_web_backup(self):
        for i,name in enumerate(NAMES):
            with Demo(0,boot=seed(name),layout=name,core=Core(testing=True)) as srv:
                t=threading.Thread(target=srv.serve_forever,daemon=True)
                t.start()
                try:
                    c=http.client.HTTPConnection(*srv.server_address,timeout=5)
                    c.request('POST','/backup/boot',b'',{'X-Bootweb-Token':srv.token})
                    r=c.getresponse()
                    self.assertEqual(r.status,200)
                    self.assertEqual(r.read()[:32],seed(name)[:32])
                    c.close()
                finally:
                    srv.shutdown()
                    t.join()
