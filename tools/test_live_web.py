"""Loopback live integration. No uploads to device and no retained dump."""
import http.client,threading,sys,json,hashlib
from serve_demo import Demo,Core
from tools.linux_reader import LinuxReader
def check(layout):
    reader=LinuxReader(layout)
    with Demo(0,layout=layout,core=Core(),reader=reader) as srv:
        t=threading.Thread(target=srv.serve_forever,daemon=True)
        t.start()
        def call(route,status):
            c=http.client.HTTPConnection(*srv.server_address,timeout=120)
            try:
                c.request('GET' if route=='/api/state' else 'POST',route,b'',{'X-Bootweb-Token':srv.token})
                r=c.getresponse()
                data=r.read()
                if r.status!=status:raise RuntimeError((route,r.status))
                return data
            finally:c.close()
        try:
            state=json.loads(call('/api/state',200))
            if state['can_confirm'] or not state['live']:raise ValueError('unexpected mode')
            call('/api/confirm',409)
            call('/backup/kernel',409)
            data=call('/backup/boot',200)
            print(layout,'Linux RO web, confirm/kernel denied, boot double read',len(data),hashlib.sha256(data).hexdigest())
            if layout.startswith('sk-'):
                wlan=call('/backup/wlan',200)
                if len(wlan)!=4<<20:raise ValueError('truncated WLAN backup')
                print(layout,'Linux RO web, WLAN double read',len(wlan),hashlib.sha256(wlan).hexdigest())
        finally:
            srv.shutdown();t.join()
if __name__=='__main__':check(sys.argv[1])
