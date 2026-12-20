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
                         'kernel':sg350h_slot(fit_data=sg350h_initramfs(dtb_board=p['compatible'],config=p['fit_config'])),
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

    def test_wrong_configuration_and_geometry(self):
        core=Core(testing=True)
        import struct
        for p in profiles()[1:]:
            name=p['layout']
            fit=sg350h_initramfs(dtb_board=p['compatible'],config=p['fit_config'])
            core.validate(fit,layout=name)
            refs=struct.pack('>II',6,7)
            for original,wrong in [(p['fit_config'].encode(),b'x'*len(p['fit_config'])),
                                   (refs,struct.pack('>II',7,6)),
                                   (struct.pack('>II',0x2200000,0x2000000),struct.pack('>II',0x2200000,0x2100000)),
                                   (b'read-only\0',b'read-onlx\0')]:
                self.assertIn(original,fit)
                with self.assertRaises(ValidationError):
                    core.validate(fit.replace(original,wrong),layout=name)

    def test_sg350h_field_bad_blocks(self):
        from host.simulator import SparseNand
        import ctypes as C
        core=Core(testing=True)
        name='sg350h'
        board='star_sg350h'
        data=system({'CONTROL':b'BOARD=star_sg350h\n','kernel':sg350h_slot(),'root':squashfs(300000)},
                    metadata=meta(board,['star,sg350h','zte,sg351-sg350-v1.1','zte,zxslc-sg351-sg350-v1_1']),
                    prefix='sysupgrade-'+board)
        nand=SparseNand(seed(name),layout=name,capabilities=0x1ff)
        nand.bad.update([0xa600000,0xa620000,0xc000000,0xc020000])
        scratch=C.create_string_buffer(131072)
        err=C.create_string_buffer(192)
        rc=core.lib.bw_execute(data,len(data),core.bases[name].encode(),1,C.byref(nand.port),scratch,len(scratch),None,0,err)
        self.assertEqual(rc,0,err.value)
        self.assertFalse(nand.errors)
        erases={off for op,off in nand.events if op=='erase'}
        self.assertFalse(erases & nand.bad)
        self.assertEqual(len(erases),1684+256)

    def test_device_preflight_and_write_lock(self):
        from device_ctl import generate
        import subprocess
        self.assertEqual((ROOT/'zwrt-bootweb-ctl.sh').read_text(),generate())
        for op in ('install','rollback'):
            result=subprocess.run(['sh','zwrt-bootweb-ctl.sh',op],capture_output=True,cwd=ROOT)
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b'LOCKED',result.stderr)
        for flag in ('--vendor-write','--f7005-write-test'):
            result=subprocess.run([sys.executable,'tools/build.py',flag],capture_output=True,cwd=ROOT)
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b'writes disabled',result.stderr)

    def test_profile_schema_and_host_rejections(self):
        import json
        from boards import validate
        schema=json.loads((ROOT/'boards/schema.json').read_text())
        for name in NAMES:
            p=json.loads((ROOT/'boards'/f'{name}.json').read_text())
            validate(p,schema)
            with self.assertRaises(ValueError):validate(dict(p,unexpected=True),schema)
            with self.assertRaises(ValueError):validate(dict(p,id=False),schema)
            with self.assertRaises(ValueError):validate(dict(p,network=dict(p['network'],lease_seconds=0)),schema)

    def test_boot_code_identity_ignores_only_env(self):
        import hashlib
        from unittest.mock import patch
        from tools import boot_identity
        profile=profiles()[2]
        blob=bytearray(2<<20)
        ref=hashlib.sha256(blob[:0x180000]).hexdigest()
        with patch.dict(boot_identity.REFERENCES,{'sk-d840n':[ref]}):
            blob[0x180000]=1
            self.assertTrue(boot_identity.code_match(profile,blob)[1])
            self.assertFalse(boot_identity.code_match(profiles()[3],blob)[1])
            with patch.dict(boot_identity.REFERENCES,{'sk-d847n':[ref]}):
                self.assertFalse(boot_identity.code_match(profile,blob)[1])
            blob[0x17ffff]=1
            self.assertFalse(boot_identity.code_match(profile,blob)[1])
            with self.assertRaises(ValueError):boot_identity.code_match(profile,blob[:-1])

    def test_wlan_requires_unique_full_backup(self):
        import tempfile
        from tools.check_wlan import local_matches, digest
        p=profiles()[3]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            block=b'X'*(4<<20)
            for name in ('a','b'):
                f=root/name/'files/mtd0_whole.bin'
                f.parent.mkdir(parents=True)
                with f.open('wb') as out:
                    out.truncate(256<<20)
                    out.seek(88<<20)
                    out.write(block)
                if name=='a':
                    self.assertEqual(local_matches(p,root,digest(block)),(1,1))
                    with self.assertRaises(ValueError):local_matches(p,root,digest(b'other'))
            with self.assertRaises(ValueError):local_matches(p,root,digest(block))

    def test_calibration_requires_both_phys(self):
        from tools.check_wlan import verify_eeprom,digest
        row='4096 '+digest(b'x'*4096)
        verify_eeprom([row]*3)
        for invalid in ([row]*2,[row,row,'4096 '+digest(b'y'*4096)],
                        ['4096 '+digest(bytes(4096))]*3,['2048 '+digest(b'x'*2048)]*3):
            with self.assertRaises(ValueError):verify_eeprom(invalid)

    def test_rx_hook_probe(self):
        import ctypes as C, struct
        probe = Core().lib.bw_probe_rx_hook
        probe.argtypes = [C.POINTER(C.c_uint32), C.c_size_t, C.c_size_t]
        probe.restype = C.c_size_t
        def adrp(rd, imm_pages):
            u = imm_pages & 0x1FFFFF
            immlo = u & 3
            immhi = (u >> 2) & 0x7FFFF
            return 0x90000000 | (immlo << 29) | (immhi << 5) | (rd & 31)
        def ldr_x(rt, rn, imm_bytes):
            assert imm_bytes % 8 == 0
            return 0xF9400000 | ((imm_bytes // 8) << 10) | ((rn & 31) << 5) | (rt & 31)
        def cbnz_x(rt, imm_words=4):
            return 0xB5000000 | ((imm_words & 0x7FFFF) << 5) | (rt & 31)
        def blr(rn):
            return 0xD63F0000 | ((rn & 31) << 5)
        nop = 0xD503201F
        base = 0x9F6CBDD4
        # Positive offset with decoy ldr (no cbnz) before real sequence.
        seq = [ldr_x(1, 0, 0xE0), nop, adrp(0, 0xA0), ldr_x(3, 0, 0xE0), cbnz_x(3), nop, nop, blr(3)]
        arr = (C.c_uint32 * len(seq))(*seq)
        expected = ((base + 2 * 4) & ~0xFFF) + (0xA0 << 12) + 0xE0
        self.assertEqual(probe(arr, len(seq), base), expected)
        # Negative page offset (signed 21-bit decode, UBSan clean).
        neg = [adrp(8, -0x12), nop, ldr_x(9, 8, 0xA60), cbnz_x(9), nop, blr(9)]
        narr = (C.c_uint32 * len(neg))(*neg)
        nexp = (base & ~0xFFF) - (0x12 << 12) + 0xA60
        self.assertEqual(probe(narr, len(neg), base), nexp)
        # Negative cases: missing blr, mismatched regs, missing adrp, too short.
        for bad in (
            [adrp(0, 5), ldr_x(3, 0, 0xE0), cbnz_x(3), nop, nop],
            [adrp(0, 5), ldr_x(3, 0, 0xE0), cbnz_x(4), blr(3)],
            [adrp(0, 5), ldr_x(3, 0, 0xE0), cbnz_x(3), blr(4)],
            [nop, ldr_x(3, 0, 0xE0), cbnz_x(3), blr(3)],
            [adrp(0, 5), ldr_x(3, 0, 0xE0)],
        ):
            barr = (C.c_uint32 * len(bad))(*bad)
            self.assertEqual(probe(barr, len(bad), base), 0)

    def test_ram_readonly_candidates_metadata(self):
        import struct, zlib
        exp = ROOT / 'dist/experimental'
        for filename in (
            'f7005-n22-ram-readonly.img',
            'sg350h-ram-readonly.img',
            'sk-d840n-ram-readonly.img',
            'sk-d847n-ram-readonly.img',
        ):
            path = exp / filename
            self.assertTrue(path.is_file(), f'missing {filename}')
            data = path.read_bytes()
            self.assertGreater(len(data), 64)
            self.assertLess(len(data), 160 * 1024)
            hdr, body = data[:64], data[64:]
            magic, hcrc, stamp, size, load, entry, dcrc = struct.unpack('>7I', hdr[:28])
            self.assertEqual((magic, stamp, size, load, entry), (0x27051956, 0, len(body), 0x93000000, 0x93000000))
            self.assertEqual(dcrc, zlib.crc32(body))
            self.assertEqual(hcrc, zlib.crc32(hdr[:4] + bytes(4) + hdr[8:]))

    def test_self_update_all_boards_and_protected_others(self):
        import ctypes as C, hashlib, struct, zlib
        from host.simulator import SparseNand
        core = Core(testing=True)
        images = {}
        for p in profiles():
            name = p['layout']
            path = ROOT / 'dist' / ('zwrt-bootweb-' + ('f7005mv3' if name == 'f7005' else name) + '.img')
            images[name] = path.read_bytes()
        for p in profiles():
            name = p['layout']
            img = images[name]
            slot_off = p['slot_kib'][0] << 10
            slot_sz = p['slot_kib'][1] << 10
            others_off = next(v['start_mib'] << 20 for v in p['partitions'] if v['label'] == 'others')
            res = core.validate(img, layout=name)
            self.assertEqual(res.kind, 3)
            self.assertEqual(res.count, 1)
            self.assertEqual(res.writes[0].offset, slot_off)
            self.assertEqual(res.writes[0].capacity, slot_sz)
            self.assertEqual(res.writes[0].length, len(img))

            # Preload mock UpModeInfo and ZXICVID inside others outside the slot
            upmode = b'UpModeInfo=0x00000040,Boot=1\x00'.ljust(0x20000, b'\xff')
            nand = SparseNand(seed(name), layout=name, capabilities=0x3ff)
            nand.place(others_off, upmode)
            if name != 'f7005':
                zxic = b'ZXICVID_MOCK_DATA_1234'.ljust(0x20000, b'\xff')
                zxic_off = others_off + 0x580000
                nand.place(zxic_off, zxic)

            # Without BW_CAP_SELF_WRITE (0x1ff), execution must fail without touching NAND
            nand_locked = SparseNand(seed(name), layout=name, capabilities=0x1ff)
            err = C.create_string_buffer(192)
            scratch = C.create_string_buffer(0x20000)
            rc = core.lib.bw_execute(img, len(img), core.base_for(name).encode(),
                                     profiles().index(p), C.byref(nand_locked.port),
                                     scratch, len(scratch), None, 0, err)
            self.assertNotEqual(rc, 0)
            self.assertEqual(nand_locked.events, [])

            # With BW_CAP_SELF_WRITE (0x3ff), slot is written and verified
            rc = core.lib.bw_execute(img, len(img), core.base_for(name).encode(),
                                     profiles().index(p), C.byref(nand.port),
                                     scratch, len(scratch), None, 0, err)
            self.assertEqual(rc, 0, err.value.decode())
            self.assertEqual(nand.read(slot_off, len(img)), img)
            self.assertEqual(hashlib.sha256(nand.read(slot_off, len(img))).hexdigest(),
                             res.package_sha256.decode())
            self.assertEqual(nand.read(others_off, 0x20000), upmode)
            if name != 'f7005':
                self.assertEqual(nand.read(others_off + 0x580000, 0x20000), zxic)
            self.assertTrue(all(slot_off <= off < slot_off + slot_sz for _, off in nand.events))

            # Bad block inside the fixed slot must abort preflight without erasing/writing
            nand_bad = SparseNand(seed(name), layout=name, capabilities=0x3ff)
            nand_bad.bad.add(slot_off)
            rc = core.lib.bw_execute(img, len(img), core.base_for(name).encode(),
                                     profiles().index(p), C.byref(nand_bad.port),
                                     scratch, len(scratch), None, 0, err)
            self.assertNotEqual(rc, 0)
            self.assertIn(b'bad block in fixed bootweb slot', err.value)
            self.assertEqual(nand_bad.events, [])

            # Cross-board rejection
            for other_name, other_img in images.items():
                if other_name != name:
                    with self.assertRaises(ValidationError):
                        core.validate(other_img, layout=name)

            # Corrupted header CRC
            bad_hcrc = bytearray(img)
            bad_hcrc[4] ^= 0xff
            with self.assertRaises(ValidationError):
                core.validate(bytes(bad_hcrc), layout=name)

            # Corrupted payload CRC
            bad_dcrc = bytearray(img)
            bad_dcrc[-1] ^= 0x01
            with self.assertRaises(ValidationError):
                core.validate(bytes(bad_dcrc), layout=name)

            # Corrupted BWSELF01 record CRC with re-signed uImage CRCs
            idx = img.find(b'BWSELF01')
            self.assertGreaterEqual(idx, 64)
            bad_rec = bytearray(img)
            bad_rec[idx + 60] ^= 0x01
            hdr = bytearray(bad_rec[:64])
            hdr[4:8] = b'\x00\x00\x00\x00'
            struct.pack_into('>I', hdr, 24, zlib.crc32(bad_rec[64:]) & 0xffffffff)
            struct.pack_into('>I', hdr, 4, zlib.crc32(hdr) & 0xffffffff)
            bad_rec[:64] = hdr
            with self.assertRaises(ValidationError):
                core.validate(bytes(bad_rec), layout=name)

            # Plain uImage without BWSELF01 record
            plain_body = b'\x00' * 2048
            phdr = struct.pack('>7I4B32s', 0x27051956, 0, 0, len(plain_body),
                               0x93000000, 0x93000000, zlib.crc32(plain_body) & 0xffffffff,
                               17, 22, 1, 0, b'plain')
            phdr = phdr[:4] + struct.pack('>I', zlib.crc32(phdr) & 0xffffffff) + phdr[8:]
            with self.assertRaises(ValidationError):
                core.validate(phdr + plain_body, layout=name)

            # Oversized uImage (> 256 KiB)
            big_body = b'\x00' * (256 * 1024)
            bhdr = struct.pack('>7I4B32s', 0x27051956, 0, 0, len(big_body),
                               0x93000000, 0x93000000, zlib.crc32(big_body) & 0xffffffff,
                               17, 22, 1, 0, b'oversized')
            bhdr = bhdr[:4] + struct.pack('>I', zlib.crc32(bhdr) & 0xffffffff) + bhdr[8:]
            with self.assertRaises(ValidationError):
                core.validate(bhdr + big_body, layout=name)
