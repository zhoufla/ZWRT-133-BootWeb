"""Loopback-only integration check using real local packages."""
import http.client,json,threading,time,sys
from pathlib import Path
from serve_demo import Demo,Core,seed
def exercise(name,path):
    with Demo(0,layout=name,core=Core(testing=True),boot=seed(name)) as s:
        t=threading.Thread(target=s.serve_forever,daemon=True)
        t.start()
        def call(route,body=None):
            c=http.client.HTTPConnection(*s.server_address,timeout=90)
            c.request('GET' if body is None else 'POST','/api/'+route,body,{'X-Bootweb-Token':s.token})
            r=c.getresponse()
            data=json.loads(r.read())
            c.close()
            if r.status>=400:raise ValueError(data.get('error'))
            return data
        try:
            u=call('upload',path.read_bytes())
            call('confirm',(u['id']+'\n'+u['result']['sha256']+'\n').encode())
            for _ in range(900):
                state=call('state')
                if state['state']=='success':
                    print(name,path.name,'HTTP + RAM readback OK',flush=True)
                    return
                if state['state']=='failed':raise RuntimeError(state['error'])
                time.sleep(.1)
            raise TimeoutError(name)
        finally:
            s.shutdown()
            t.join()
if __name__=='__main__':
    exercise(sys.argv[1],Path(sys.argv[2]))
