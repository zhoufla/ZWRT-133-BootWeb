"""Offline installation journal. No device or partition file backend."""
from pathlib import Path
import argparse
from boards import NAMES
from release import check

class RecoverySlot:
    def __init__(self,board,slot,environment):
        if board not in NAMES:raise ValueError('unknown board')
        self.board=board
        self.slot=slot
        self.env=environment.copy()
        self.journal=None

    def preflight(self,image):
        check(image,self.board)
        if self.journal or self.slot!=b'\xff'*262144 or not self.env.get('bootcmd'):
            raise ValueError('occupied slot or missing environment')

    def install(self,image):
        self.preflight(image)
        self.journal=(self.slot,self.env.copy())
        self.slot=image.ljust(len(self.slot),b'\xff')
        if self.slot[:len(image)]!=image:
            self.rollback()
            raise ValueError('readback mismatch')
        self.env['bootcmd']='SIMULATED_RECOVERY_THEN_ORIGINAL'

    def rollback(self):
        if not self.journal:raise ValueError('no saved state')
        self.slot,self.env=self.journal
        self.journal=None

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['check','simulate','install','rollback'])
    p.add_argument('board',choices=NAMES)
    p.add_argument('image',type=Path,nargs='?')
    a=p.parse_args()
    if a.action in ('install','rollback'):p.error('hardware not verified: installation and rollback locked')
    if not a.image or not a.image.is_file() or a.image.stat().st_size>=163840:p.error('supply a regular offline uImage')
    image=a.image.read_bytes()
    before=(b'\xff'*262144,{'bootcmd':'original'})
    state=RecoverySlot(a.board,*before)
    state.preflight(image)
    if a.action=='simulate':
        state.install(image)
        state.rollback()
        if (state.slot,state.env)!=before:raise RuntimeError('rollback failed')
    print(a.board,a.action,'OK (synthetic RAM only)')
