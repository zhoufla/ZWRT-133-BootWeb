"""Read-only snapshot evidence, deliberately independent of hardware permissions."""
import hashlib
import json
from pathlib import Path

REFERENCES=json.loads((Path(__file__).resolve().parents[1]/'profiles/boot-code.json').read_text())

def code_match(profile, data):
    end,_=profile['env_kib']
    boot_bytes=profile['partitions'][0]['size_mib']*1024*1024
    if len(data)!=boot_bytes or not end or end*1024>boot_bytes:
        raise ValueError('unexpected boot snapshot length')
    digest=hashlib.sha256(memoryview(data)[:end*1024]).hexdigest()
    matches=[name for name,refs in REFERENCES.items() if digest in refs]
    return digest, matches==[profile['layout']]
