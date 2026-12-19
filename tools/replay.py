"""Exercise production package parser and flash engine with sparse RAM only."""
import argparse
import ctypes as C
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from host.core import Core, LAYOUTS
from host.simulator import SparseNand, ERASE_SIZE

def seed(layout):
    return bytes([b'BSDE'[LAYOUTS[layout]]])*0x200000

def replay(layout, data):
    core = Core(testing=True)
    result = core.validate(data, layout=layout)
    nand = SparseNand(seed(layout),layout=layout,capabilities=0x1ff)
    err, scratch = C.create_string_buffer(192), C.create_string_buffer(ERASE_SIZE)
    if core.lib.bw_execute(data,len(data),core.bases[layout].encode(),LAYOUTS[layout],
                           C.byref(nand.port),scratch,len(scratch),None,0,err):
        raise RuntimeError((err.value, nand.errors))
    if nand.errors:
        raise RuntimeError(nand.errors)
    return result, nand

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layout',choices=LAYOUTS)
    parser.add_argument('package',type=Path)
    args=parser.parse_args()
    r,nand=replay(args.layout,args.package.read_bytes())
    print(args.layout,'RAM readback OK',[(w.name,w.length) for w in r.writes[:r.count]])
