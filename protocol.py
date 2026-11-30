"""Read-only protocol analysis and provenance-preserving TMC resolution."""
import json, sqlite3, threading, time, hashlib
from pathlib import Path
from collections import Counter

FIELDS = {'0A': [('B',4,4,'TA'),('B',3,3,'Music/speech'),('B',2,2,'DI'),('B',1,0,'PS segment'),('C',15,8,'AF byte 1'),('C',7,0,'AF byte 2'),('D',15,8,'PS byte 1'),('D',7,0,'PS byte 2')], '0B':[('B',4,4,'TA'),('B',3,3,'Music/speech'),('B',2,2,'DI'),('B',1,0,'PS segment'),('C',15,0,'Repeated PI'),('D',15,0,'PS characters')], '2A':[('B',4,4,'Text A/B'),('B',3,0,'Segment'),('C',15,0,'Text bytes 1–2'),('D',15,0,'Text bytes 3–4')], '2B':[('B',4,4,'Text A/B'),('B',3,0,'Segment'),('C',15,0,'Repeated PI'),('D',15,0,'Text bytes')], '3A':[('B',4,0,'Application group code'),('C',15,0,'Application message'),('D',15,0,'Application ID')], '8A':[('B',4,0,'Application bits'),('C',15,0,'Application word Y'),('D',15,0,'Application word Z')]}

def fields(e):
    blocks=e.get('block_inspection',{}).get('blocks',[])
    words={b['block']:b.get('value') for b in blocks}
    spec=[('A',15,0,'PI'),('B',15,12,'Group type'),('B',11,11,'Version'),('B',10,10,'TP'),('B',9,5,'PTY')]+FIELDS.get(e.get('group'),[('B',4,0,'Payload'),('C',15,0,'Payload'),('D',15,0,'Payload')])
    return [dict(block=b,high=h,low=l,label=name,value=None if words.get(b) is None else (words[b]>>l)&((1<<(h-l+1))-1)) for b,h,l,name in spec]

def number(v):
    if isinstance(v,bool): raise ValueError('boolean is not a code')
    return int(v,0) if isinstance(v,str) else int(v)

class Resolver:
    def __init__(self,db,directory):
        self.db=db; self.directory=Path(directory); self.directory.mkdir(parents=True,exist_ok=True); self.stop=threading.Event(); self.error=''; self.thread=threading.Thread(target=self.run,daemon=True)
    def start(self): self.thread.start()
    def close(self): self.stop.set(); self.thread.join()
    def connect(self):
        c=sqlite3.connect(self.db,timeout=10); c.row_factory=sqlite3.Row; return c
    def init(self,c):
        c.executescript('''CREATE TABLE IF NOT EXISTS resolution (group_id INTEGER PRIMARY KEY, context TEXT NOT NULL, status TEXT NOT NULL, result TEXT, revision TEXT); CREATE TABLE IF NOT EXISTS resolver_cursor (id INTEGER PRIMARY KEY CHECK(id=1), last_id INTEGER, contexts TEXT); INSERT OR IGNORE INTO resolver_cursor VALUES(1,0,'{}');'''); c.commit()
    def load(self):
        entries=[]; dig=hashlib.sha256()
        for p in sorted(self.directory.glob('*.json')):
            raw=p.read_bytes(); dig.update(p.name.encode()+b'\0'+raw); data=json.loads(raw)
            for r in data['mappings']:
                r=dict(r); r['source']=str(r['source']); r['file']=p.name
                for k in ('frequency','service_id','encryption_id','encrypted_location','location_code'): r[k]=number(r[k])
                r['pi']=str(r['pi']).upper(); r['valid_from']=float(r['valid_from']); r['valid_until']=float(r['valid_until'])
                if not r['source'] or not r['valid_from']<r['valid_until'] or not 0<=r['encrypted_location']<=65535 or not 0<=r['location_code']<=65535: raise ValueError('invalid mapping in '+p.name)
                if 'coordinates' in r:
                    for pt in r['coordinates']:
                        if not -90<=pt['lat']<=90 or not -180<=pt['lon']<=180: raise ValueError('invalid coordinate')
                entries.append(r)
        return dig.hexdigest(),entries
    @staticmethod
    def match(ctx,entries):
        if any(ctx.get(k) is None for k in ('frequency','pi','service_id','encryption_id','encrypted_location')): return 'missing_context',None
        matches=[r for r in entries if all(r[k]==ctx[k] for k in ('frequency','pi','service_id','encryption_id','encrypted_location')) and r['valid_from']<=ctx['time']<r['valid_until']]
        if not matches:return 'awaiting_mapping',None
        signatures={json.dumps({k:r.get(k) for k in ('location_code','coordinates','road','table_id')},sort_keys=True) for r in matches}
        if len(signatures)!=1:return 'conflict',None
        r=matches[0]; return 'resolved_mapping',{k:r[k] for k in ('location_code','coordinates','road','table_id','source','file','valid_from','valid_until') if k in r}
    def step(self,c,revision,entries):
        last,raw=c.execute('SELECT last_id,contexts FROM resolver_cursor WHERE id=1').fetchone(); contexts=json.loads(raw)
        rows=c.execute('SELECT rowid,ts,frequency,payload FROM groups WHERE rowid>? ORDER BY rowid LIMIT 2000',(last,)).fetchall()
        for row in rows:
            last=row['rowid']; e=json.loads(row['payload']); t=e.get('tmc') or {}; pi=e.get('pi'); f=row['frequency']; ts=row['ts']
            if not isinstance(t,dict) or not pi or e.get('stream',0) not in (0,None): continue
            pi=str(pi).upper(); key=str(f)+':'+pi; old=contexts.get(key,{})
            # Context expires after 120 seconds; never infer an identifier from another station.
            ctx={k:v for k,v in old.items() if isinstance(v,list) and 0<=ts-v[1]<=120}
            si=t.get('system_info') or {}
            if isinstance(si,dict):
                if 'service_id' in si and ctx.get('service_id',[None])[0]!=si['service_id']: ctx={}
                for k in ('service_id','encryption_id','is_encrypted','location_table','location_table_number'):
                    if k in si: ctx[k]=[si[k],ts]
            contexts[key]=ctx
            m=t.get('message') or {}
            if not isinstance(m,dict) or 'encrypted_location' not in m: continue
            try: cipher=number(m['encrypted_location'])
            except (ValueError,TypeError): continue
            obs=dict(frequency=f,pi=pi,time=ts,encrypted_location=cipher,**{k:v[0] for k,v in ctx.items()})
            for k in ('service_id','encryption_id'):
                if obs.get(k) is not None: obs[k]=number(obs[k])
            status,result=self.match(obs,entries)
            c.execute('INSERT OR REPLACE INTO resolution VALUES(?,?,?,?,?)',(last,json.dumps(obs),status,json.dumps(result),revision))
        c.execute('UPDATE resolver_cursor SET last_id=?,contexts=? WHERE id=1',(last,json.dumps(contexts)))
        for r in c.execute('SELECT group_id,context FROM resolution WHERE revision<>? LIMIT 2000',(revision,)).fetchall():
            status,result=self.match(json.loads(r['context']),entries); c.execute('UPDATE resolution SET status=?,result=?,revision=? WHERE group_id=?',(status,json.dumps(result),revision,r['group_id']))
        c.commit()
    def run(self):
        c=self.connect()
        try:
            self.init(c)
            while not self.stop.is_set():
                try: rev,entries=self.load(); self.step(c,rev,entries); self.error=''
                except Exception as ex: c.rollback(); self.error=str(ex)
                self.stop.wait(3)
        finally:c.close()
    def report(self):
        from contextlib import closing
        with closing(self.connect()) as c:
            self.init(c); counts=dict(c.execute('SELECT status,count(*) FROM resolution GROUP BY status').fetchall()); rows=[dict(group_id=r['group_id'],context=json.loads(r['context']),status=r['status'],result=json.loads(r['result'])) for r in c.execute('SELECT * FROM resolution ORDER BY group_id DESC LIMIT 250')]; return dict(counts=counts,rows=rows,error=self.error)
