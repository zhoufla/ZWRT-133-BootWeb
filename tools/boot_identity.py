"""Read-only snapshot evidence, deliberately independent of hardware permissions."""
import hashlib
import json
from pathlib import Path

REFERENCES=json.loads((Path(__file__).resolve().parents[1]/'profiles/boot-code.json').read_text())

def code_match(profile, data):
    end,env_size=profile['env_kib']
    if len(data)!=(end+env_size)*1024 or not end:
        raise ValueError('unexpected boot snapshot length')
    digest=hashlib.sha256(memoryview(data)[:end*1024]).hexdigest()
    matches=[name for name,refs in REFERENCES.items() if digest in refs]
    return digest, matches==[profile['layout']]
