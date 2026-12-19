"""Compile reviewed board geometry to a C table. No profile authorizes I/O."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ('f7005', 'sg350h', 'sk-d840n', 'sk-d847n')

def profiles():
    result = []
    for i, name in enumerate(NAMES):
        p = json.loads((ROOT/'boards'/f'{name}.json').read_text())
        expected = (([7,16], [[23,233]]) if not i else
                    ([34,32], [[2,32], [76,179] if i == 1 else [92,164]]))
        if (p['kernel_mib'], p['ubi_mib']) != expected or p['layout'] != name:
            raise ValueError(f'unreviewed geometry: {name}')
        if p['compatible'] != ('zte,f7005mv3','star,sg350h','skyworth,sk-d840n','skyworth,sk-d847n')[i]:
            raise ValueError('board mismatch')
        result.append(p)
    return result

def generate(out):
    rows, definitions, segments = [], [], []
    for i,p in enumerate(profiles()):
        compat = p['compatible']
        ids = [compat] + (['zte,sg351-sg350-v1.1','zte,zxslc-sg351-sg350-v1_1'] if i==1 else [])
        definitions.append(f'static const char *const ids{i}[]={{'+','.join(map(json.dumps,ids))+',0};')
        if i >= 2:
            fingerprint = hashlib.sha256(bytes([66+i])*131072).hexdigest()
            definitions.append(f'#ifdef BW_TEST_BASE\n#define SK{i} "{fingerprint}"\n#else\n#define SK{i} ""\n#endif')
        base = ['BW_BASE_F7005','BW_BASE_SG350H','SK2','SK3'][i]
        k,cap = [v<<20 for v in p['kernel_mib']]
        size = sum(v for _,v in p['ubi_mib'])<<20
        start = 0x10000000 if i else 23<<20
        env = '0x180000,0x80000,0,0x92ffffc0' if i else '0x280000,0x20000,0,0x93000000'
        rows.append(f'''{{{i},0,0x20000,{base},0,{2<<20 if i else k},{start},{size},0,0,
        "{compat.replace(',','_')}","{compat.split(',')[1].upper()}","{compat}","rootfs.ubi",ids{i},
        {k},{cap},{cap-524288 if i else cap},BW_UPDATE_FULL,BW_PKG_SYSUPGRADE_UBI,
        {env},0x93000000,BW_MAX_UPLOAD}},''')
        segments.append('{'+','.join(str(v<<20) for pair in p['ubi_mib'] for v in pair)+'},')
    (out/'boards.inc').write_text('\n'.join(definitions+['static const struct bw_layout_info table[BW_LAYOUT_COUNT]={']+rows+['};']))
    (out/'segments.inc').write_text('\n'.join(segments))
