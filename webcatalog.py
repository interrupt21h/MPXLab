"""Validated persistent catalogs; updates use a fixed upstream, never arbitrary URLs."""
import json, threading, time, urllib.request, tempfile, os, hashlib, csv, io, secrets
from pathlib import Path
from catalog import parse_html
URL='https://wiki.openstreetmap.org/wiki/TMC/Event_Code_List'
SEED={'0xCD46':{'name':'ALERT-C'},'0x4BD7':{'name':'RadioText+'}}
MAX=8*1024*1024
class Catalogs:
    def __init__(self,path=None):
        self.path=Path(path) if path else None; self.lock=threading.RLock(); self.token=secrets.token_urlsafe(32); self.busy=False; self.error=None
        self.data={'events':{},'applications':SEED.copy(),'source':'built-in application subset','updated':None}
        if self.path and self.path.exists(): self.install(json.loads(self.path.read_text()),persist=False)
    def snapshot(self):
        with self.lock: return self.data
    def status(self):
        with self.lock: return {'busy':self.busy,'error':self.error,'events':len(self.data['events']),'applications':len(self.data['applications']),'source':self.data['source'],'updated':self.data['updated'],'sha256':self.data.get('sha256')}
    def install(self,data,persist=True):
        if not isinstance(data,dict): raise ValueError('expected object')
        events=data.get('events',{}); apps=data.get('applications',SEED)
        if not isinstance(events,dict) or not isinstance(apps,dict): raise ValueError('invalid catalog sections')
        for k,v in events.items():
            if not k.isdigit() or str(int(k))!=k or not 1<=int(k)<=2047 or not isinstance(v,dict) or not isinstance(v.get('description'),str) or not v['description'].strip(): raise ValueError('invalid event '+k)
        import re
        for k,v in apps.items():
            if not re.fullmatch(r'0x[0-9A-F]{4}',k) or not isinstance(v,dict) or not isinstance(v.get('name'),str) or not v['name'].strip(): raise ValueError('invalid AID '+k)
        out={'events':events,'applications':{**SEED,**apps},'source':str(data.get('source','local import')),'updated':data.get('updated') or time.time()}
        out['sha256']=hashlib.sha256(json.dumps([out['events'],out['applications']],sort_keys=True).encode()).hexdigest()
        with self.lock:
            if persist and self.path:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                fd,tmp=tempfile.mkstemp(dir=self.path.parent)
                try:
                    with os.fdopen(fd,'w') as f: json.dump(out,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
                    os.replace(tmp,self.path)
                finally:
                    if os.path.exists(tmp): os.unlink(tmp)
            self.data=out
        return out
    def refresh(self):
        with self.lock:
            if self.busy: return False
            self.busy=True; self.error=None
        threading.Thread(target=self._refresh,daemon=True).start(); return True
    def _refresh(self):
        try:
            req=urllib.request.Request(URL,headers={'User-Agent':'PlutoRDSObservatory/6 (operator initiated catalog update)'})
            with urllib.request.urlopen(req,timeout=25) as r: raw=r.read(MAX+1)
            if len(raw)>MAX: raise ValueError('upstream exceeds size limit')
            events=parse_html(raw.decode('utf-8'))
            if len(events)<1000: raise ValueError(f'upstream returned only {len(events)} entries')
            with self.lock: self.install({**self.data,'events':events,'source':URL,'updated':time.time()})
        except Exception as exc:
            with self.lock: self.error=str(exc)
        finally:
            with self.lock: self.busy=False
    def csv(self):
        f=io.StringIO(); w=csv.writer(f); w.writerow(['code','description'])
        for k,v in sorted(self.snapshot()['events'].items(),key=lambda x:int(x[0])):
            s=v['description']; w.writerow([k,"'"+s if s.lstrip().startswith(('=','+','-','@')) else s])
        return f.getvalue()
