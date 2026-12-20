"""Compile reviewed board geometry to a C table. No profile authorizes I/O."""
import hashlib
import json, re, struct, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ('f7005', 'sg350h', 'sk-d840n', 'sk-d847n')

def validate(value, rule, path='board'):
    """Enforce the subset of JSON Schema used here without build-time packages."""
    import re
    if 'enum' in rule:
        if type(value)!=int or value not in rule['enum']:raise ValueError(path)
        return
    t=rule['type']
    if type(value) is not {'string':str,'integer':int,'boolean':bool,'array':list,'object':dict}[t]:
        raise ValueError(path)
    if t=='string' and not re.fullmatch(rule['pattern'],value):raise ValueError(path)
    if t=='integer' and not rule['minimum']<=value<=rule['maximum']:raise ValueError(path)
    if t=='array':
        if not rule['minItems']<=len(value)<=rule['maxItems']:raise ValueError(path)
        for i,item in enumerate(value):
            if item in value[:i]:raise ValueError(path+' duplicate')
            validate(item,rule['items'],f'{path}[{i}]')
    if t=='object':
        if set(rule['required'])-value.keys() or value.keys()-rule['properties'].keys():raise ValueError(path)
        for key,item in value.items():validate(item,rule['properties'][key],path+'.'+key)

def profiles():
    result = []
    for i, name in enumerate(NAMES):
        p = json.loads((ROOT/'boards'/f'{name}.json').read_text())
        validate(p,json.loads((ROOT/'boards/schema.json').read_text()),name)
        if p['id']!=i or p['layout']!=name:
            raise ValueError('unexpected layout')
        pos=0
        labels={}
        for v in p['partitions']:
            if v['start_mib']!=pos or type(v['size_mib'])!=int or v['size_mib']<=0 or v['label'] in labels:
                raise ValueError('non-contiguous or duplicate partition')
            writable=v['label'] in ('kernel','kernel1','ubi','ubiconcat0','ubiconcat1')
            if v['readonly'] is not (not writable) or ('backup' in v)!=v['readonly']:
                raise ValueError('incorrect partition access')
            labels[v['label']]=[pos,v['size_mib']]
            pos+=v['size_mib']
        p['kernel_mib']=labels['kernel1' if i else 'kernel']
        p['ubi_mib']=[labels[k] for k in (['ubiconcat0','ubiconcat1'] if i else ['ubi'])]
        if pos!=256 or len(labels)!=(5,7,9,9)[i] or p['slot_kib']!=[(sum(labels['others'])<<10)-256,256]:
            raise ValueError('invalid capacity or slot')
        env,sz=p['env_kib']
        if env<0 or sz<=0 or env+sz>p['partitions'][0]['size_mib']*1024:
            raise ValueError('environment outside boot')
        if p['concat_modes']!=([1,3] if i==1 else [3] if i else []):raise ValueError('unexpected concat modes')
        import ipaddress,re
        network=p['network']
        ip=ipaddress.IPv4Address(network['address'])
        if not ip.is_private or ip.packed[-1]!=1 or not 60<=network['lease_seconds']<=86400 or type(network['router'])!=bool:
            raise ValueError('network policy')
        for item in [p['fit_config'],*p['aliases'],*labels,*[v['backup'] for v in p['partitions'] if v['readonly']]]:
            if not re.fullmatch(r'[a-zA-Z0-9@_,. -]{1,48}',item):raise ValueError('invalid identifier')
        if p['compatible'] != ('zte,f7005mv3','star,sg350h','skyworth,sk-d840n','skyworth,sk-d847n')[i]:
            raise ValueError('board mismatch')
        result.append(p)
    return result

def generate(out):
    rows, definitions, segments = [], [], []
    geom=['struct bw_partition {const char *name,*backup;uint32_t start,size,ro;};',
          'static const struct bw_partition bw_parts[BW_LAYOUT_COUNT][10]={']
    net=[]
    boards=profiles()
    for i,p in enumerate(boards):
        geom.append('{')
        for v in p['partitions']:
            backup='/backup/'+v['backup'] if v['readonly'] else ''
            geom.append('{"%s","%s",%d,%d,%d},'%(v['label'],backup,v['start_mib']<<20,v['size_mib']<<20,v['readonly']))
        geom.append('},')
        n=p['network']
        net.extend(['#if !defined(BW_OFFLINE_BOARD) || BW_OFFLINE_BOARD==0' if not i else '#elif BW_OFFLINE_BOARD==%d'%i,
                    '#define BW_HOST '+json.dumps(n['address']),
                    '#define BW_ADDR '+n['address'].replace('.',','),
                    '#define BW_IPV4 0x%08xu'%int.from_bytes(bytes(map(int,n['address'].split('.'))),'big'),
                    '#define BW_LEASE %du'%n['lease_seconds'],'#define BW_ROUTER %d'%n['router']])
        compat = p['compatible']
        ids = [compat] + p['aliases']
        definitions.append(f'static const char *const ids{i}[]={{'+','.join(map(json.dumps,ids))+',0};')
        if i >= 2:
            macro = 'BW_BASE_D840N' if i == 2 else 'BW_BASE_D847N'
            fingerprint = hashlib.sha256(bytes([66+i])*131072).hexdigest()
            definitions.append(f'#ifdef {macro}\n#define SK{i} {macro}\n#elif defined(BW_TEST_BASE)\n#define SK{i} "{fingerprint}"\n#else\n#define SK{i} ""\n#endif')
        base = ['BW_BASE_F7005','BW_BASE_SG350H','SK2','SK3'][i]
        k,cap = [v<<20 for v in p['kernel_mib']]
        size = sum(v for _,v in p['ubi_mib'])<<20
        start = 0x10000000 if i else 23<<20
        env = '%d,%d,0,%d'%(p['env_kib'][0]<<10,p['env_kib'][1]<<10,0x92ffffc0 if i else 0x93000000)
        slot_off, slot_sz = p['slot_kib'][0] << 10, p['slot_kib'][1] << 10
        rows.append(f'''{{{i},0,0x20000,{base},0,{2<<20 if i else k},{start},{size},0,0,
        "{compat.replace(',','_')}","{compat.split(',')[1].upper()}","{compat}","rootfs.ubi",ids{i},
        {k},{cap},{cap-524288 if i else cap},BW_UPDATE_FULL,BW_PKG_SYSUPGRADE_UBI,
        {env},0x93000000,BW_MAX_UPLOAD,{slot_off},{slot_sz}}},''')
        segments.append('{'+','.join(str(v<<20) for pair in p['ubi_mib'] for v in pair)+'},')
    ver_match = re.search(r'#define\s+BW_VERSION\s+"([^"]+)"', (ROOT/'include/bootweb.h').read_text())
    ver_bytes = (ver_match.group(1) if ver_match else '0').encode()[:11].ljust(12, b'\x00')
    self_id_lines = ['#ifdef BW_OFFLINE_BOARD']
    for i, p in enumerate(boards):
        board_bytes = p['compatible'].replace(',', '_').encode()[:23].ljust(24, b'\x00')
        slot_off, slot_sz = p['slot_kib'][0] << 10, p['slot_kib'][1] << 10
        self_id_lines.append('#if BW_OFFLINE_BOARD == %d' % i)
        for j, (cond, flags) in enumerate([
            ('defined(BW_VENDOR_WRITE_ENABLE) && BW_VENDOR_WRITE_ENABLE', 3),
            ('defined(BW_VENDOR_RAM_ENABLE) && BW_VENDOR_RAM_ENABLE', 1),
            ('', 0),
        ]):
            if j == 0:
                self_id_lines.append('#if ' + cond)
            elif j == 1:
                self_id_lines.append('#elif ' + cond)
            else:
                self_id_lines.append('#else')
            body = struct.pack('<8sIIII24s12s', b'BWSELF01', i, slot_off, slot_sz, flags, board_bytes, ver_bytes)
            rec = body + struct.pack('<I', zlib.crc32(body) & 0xffffffff)
            vals = ','.join('0x%02x' % b for b in rec)
            self_id_lines.append('static const uint8_t bw_self_id_record[64] __attribute__((used, aligned(4), section(".rodata.bw_id"))) = {' + vals + '};')
        self_id_lines.append('#endif')
        self_id_lines.append('#endif')
    self_id_lines.append('#endif')
    (out/'boards.inc').write_text('\n'.join(definitions+self_id_lines+['static const struct bw_layout_info table[BW_LAYOUT_COUNT]={']+rows+['};']))
    (out/'segments.inc').write_text('\n'.join(segments))

    geom.extend(['};','static const char *const bw_config[]={'+','.join(json.dumps(p['fit_config']) for p in boards)+'};',
                 'static const unsigned bw_tables[]={'+','.join(str(len(p['concat_modes'])) for p in boards)+'};'])
    (out/'geometry.inc').write_text('\n'.join(geom))
    (out/'network.inc').write_text('\n'.join(net+['#endif','']))
