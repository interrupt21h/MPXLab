#!/usr/bin/env python3
import dissector
import replay
from settings import Settings
import argparse, json, math, os, sys, shutil, sqlite3, subprocess, threading, time, csv, re
from urllib.parse import urlsplit, parse_qs
from collections import Counter
from collections import deque
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import numpy as np
from scipy import signal
from advanced import FilterBank, Decoder, inspect_group, metrics
from protocol import Resolver, fields
import traffic
import public_feed
from webcatalog import Catalogs, MAX
from rf_display import Spectrum, VERSION
from rf_stream import stream
from band import Band, normalize_rx, assign

class Channel:
    def __init__(self, rate, offset):
        self.rate=rate; self.offset=offset; self.phase=0.; self.index=0
        self.dec=max(1,rate//300000); self.out_rate=rate/self.dec
        self.taps=signal.firwin(  161 if self.dec<=10 else 16*self.dec+1, 115000, fs=rate).astype(np.float32)
        self.history=np.zeros(len(self.taps)-1,np.complex64); self.prev=None; self.power=-120.; self.diagnostics={}
    def process(self,x,diagnostics=True):
        step=-2*np.pi*self.offset/self.rate
        y=x*np.exp(1j*(self.phase+step*np.arange(len(x)))).astype(np.complex64)
        self.phase=(self.phase+step*len(x))%(2*np.pi)
        z=np.concatenate((self.history,y)); start=(-self.index)%self.dec
        # Polyphase FIR: compute only retained output samples.
        h=len(self.history); base=(h+start)%self.dec
        v=signal.upfirdn(self.taps,z[base:],down=self.dec)
        first=(h+start-base)//self.dec
        count=max(0,(len(x)-start+self.dec-1)//self.dec)
        v=v[first:first+count]
        self.history=z[-h:]; self.index+=len(x)
        return self.demodulate(v,diagnostics)
    def demodulate(self,v,diagnostics=True):
        if not len(v): return np.empty(0,dtype='<i2')
        self.power=10*np.log10(max(float(np.mean(abs(v)**2)),1e-15))
        prior=v[0] if self.prev is None else self.prev
        m=np.angle(v*np.conj(np.concatenate(([prior],v[:-1])))); self.prev=v[-1]
        if diagnostics: self.diagnostics=mpx_metrics(m,self.out_rate)
        return np.clip(m*self.out_rate/(2*np.pi*75000)*16000,-32768,32767).astype('<i2')

def mpx_metrics(m, rate):
    if len(m)<512: return {}
    n=min(len(m),4096); x=m[-n:]; w=np.hanning(n)
    p=abs(np.fft.rfft((x-np.mean(x))*w))**2
    f=np.fft.rfftfreq(n,1/rate)
    def band(lo,hi): return float(p[(f>=lo)&(f<hi)].sum())
    total=max(float(p.sum()),1e-20)
    return {'pilot_relative_db':round(10*np.log10(max(band(18500,19500)/total,1e-15)),1),
            'rds_relative_db':round(10*np.log10(max(band(54500,59500)/total,1e-15)),1),
            'offset_hz_estimate':round(float(np.mean(x)*rate/(2*np.pi)),1),
            'mpx_spectrum':[[round(float(f[i]/1000),2),round(float(10*np.log10(max(p[i]/total,1e-15))),1)] for i in range(0,len(f),max(1,len(f)//180))]}

def candidates(center,rate):
    return [f for f in range(87900000,108000000,200000) if abs(f-center)<=rate/2-150000]

def scan_plan(rate):
    # Group contiguous grid slots and tune halfway between the middle slots when possible.
    slots=list(range(87900000,108000000,200000)); count=max(1,int((rate-300000)//200000))
    if count>1 and count%2: count-=1
    return [(round((g[0]+g[-1])/2),g) for i in range(0,len(slots),count) for g in [slots[i:i+count]]]

def discover(x, center, rate, freqs, threshold=10):
    n=min(16384,len(x)); chunks=len(x)//n
    if n<512: return []
    w=np.hanning(n); p=np.mean(abs(np.fft.fftshift(np.fft.fft(x[:chunks*n].reshape(chunks,n)*w,axis=1),axes=1))**2,axis=0)
    f=center+np.fft.fftshift(np.fft.fftfreq(n,1/rate)); floor=max(float(np.median(p)),1e-20)
    return [{'frequency':v,'relative_floor_db':round(float(10*np.log10(max(float(np.mean(p[abs(f-v)<80000])),1e-20)/floor)),1)} for v in freqs if np.any(abs(f-v)<80000) and 10*np.log10(max(float(np.mean(p[abs(f-v)<80000])),1e-20)/floor)>=threshold]

class State:
    def __init__(self,freqs,db):
        self.db_path=db; self.catalogs=Catalogs(None if db==':memory:' else str(db)+'.catalog.json'); self.lock=threading.Lock(); self.freqs=freqs; self.stations={str(f):{'frequency':f,'groups':0} for f in freqs}; self.events=deque(maxlen=500); self.db=sqlite3.connect(db,check_same_thread=False)
        self.db.execute('PRAGMA journal_mode=WAL'); self.db.execute('CREATE TABLE IF NOT EXISTS groups (ts REAL, frequency INTEGER, payload TEXT)'); self.db.execute('CREATE INDEX IF NOT EXISTS groups_freq_time ON groups(frequency,ts)'); self.db.execute('CREATE TABLE IF NOT EXISTS rf (ts REAL, frequency INTEGER, power REAL, pilot REAL, rds REAL)'); self.db.execute('CREATE INDEX IF NOT EXISTS rf_time ON rf(frequency,ts)'); self.db.commit(); self.status='Starting'; self.rf_display=Spectrum(); self.rf_second=Spectrum(); self.band=[Band(),Band()]; self.dual=False; self.assignment={}; self.spectrum=[]; self.active=[]; self.center=0; self.discovery=[]; self.health={}; self.pending=0; self.last_commit=time.monotonic()
    def event(self,f,e):
        now=time.time()
        msg=traffic.obj(traffic.obj(e.get('tmc')).get('message'))
        catalog=self.catalogs.snapshot()['events']
        if catalog and isinstance(msg.get('event_codes'),list):
            e={**e,'catalog_events':[{'code':v,**catalog[str(v)]} for v in msg['event_codes'] if str(v) in catalog]}
        decoded=inspect_group(e.get('raw_data'))
        if decoded: e={**e,'block_inspection':decoded}; e['protocol_fields']=fields(e)
        with self.lock:
            s=self.stations.setdefault(str(f),{'frequency':f,'groups':0})
            if e.get('stream',0) not in (0,None):
                stream=s.setdefault('additional_streams',{}).setdefault(str(e['stream']),{})
                stream.update(last_seen=now,groups=stream.get('groups',0)+1)
                self.events.appendleft({**e,'time':now,'frequency':f}); self.db.execute('INSERT INTO groups VALUES (?,?,?)',(now,f,json.dumps(e))); self.pending+=1; self.commit(); return
            if 'pi' in e and s.get('pi') not in (None,e['pi']):
                keep={k:v for k,v in s.items() if k in ('frequency','power_dbfs','pilot_relative_db','rds_relative_db','offset_hz_estimate','mpx_spectrum','decoder')}; s.clear(); s.update(keep,groups=0)
            for k,v in e.items():
                if k not in ('group','raw_data','tmc','open_data_app','unknown_oda','channel','block_inspection','catalog_events','protocol_fields'): s[k]=v
            if isinstance(e.get('open_data_app'),dict):
                oda=e['open_data_app']; key=oda.get('oda_group') or oda.get('app_name') or 'unknown'; s.setdefault('applications',{})[str(key)]=oda
            if isinstance(e.get('tmc'),dict) and 'system_info' in e['tmc']: s['tmc_system']=e['tmc']['system_info']
            group=str(e.get('group','unknown')); counts=s.setdefault('group_counts',{}); counts[group]=counts.get(group,0)+1
            s['groups']+=1; s['last_seen']=now
            row={**e,'time':now,'frequency':f}; self.events.appendleft(row)
            self.db.execute('INSERT INTO groups VALUES (?,?,?)',(now,f,json.dumps(e))); self.pending+=1; self.commit()
    def commit(self,force=False):
        if force or self.pending>=100 or time.monotonic()-self.last_commit>1:
            self.db.commit(); self.pending=0; self.last_commit=time.monotonic()
    def rf(self,f,c):
        with self.lock:
            s=self.stations.setdefault(str(f),{'frequency':f,'groups':0}); s.update(power_dbfs=round(float(c.power),1),**c.diagnostics)
            self.db.execute('INSERT INTO rf VALUES (?,?,?,?,?)',(time.time(),f,c.power,c.diagnostics.get('pilot_relative_db'),c.diagnostics.get('rds_relative_db'))); self.pending+=1; self.commit()
    def snapshot(self):
        with self.lock: return json.dumps(dict(version=VERSION,stations=list(self.stations.values()),events=list(self.events)[:150],status=self.status,spectrum=self.spectrum,active=self.active,center=self.center,discovery=self.discovery,health=self.health))
    def history(self,params,rf=False):
        limit=max(1,min(5000,int(params.get('limit',['250'])[0]))); freq=int(params.get('frequency',['0'])[0]); since=float(params.get('since',['0'])[0]); kind=params.get('kind',[''])[0]
        where=['ts>=?']; args=[since]
        if freq: where.append('frequency=?'); args.append(freq)
        if not rf and kind=='tmc': where.append("json_type(payload,'$.tmc.message') IS NOT NULL")
        if not rf and kind=='text': where.append("json_type(payload,'$.radiotext') IS NOT NULL")
        sql=('SELECT ts,frequency,power,pilot,rds FROM rf' if rf else 'SELECT ts,frequency,payload FROM groups')+' WHERE '+' AND '.join(where)+' ORDER BY ts DESC LIMIT ?'; args.append(limit)
        with self.lock: rows=self.db.execute(sql,args).fetchall()
        return [dict(time=r[0],frequency=r[1],power=r[2],pilot=r[3],rds=r[4]) if rf else {**json.loads(r[2]),'time':r[0],'frequency':r[1]} for r in rows]

class ReceiverHTTPServer(ThreadingHTTPServer):
    """Ignore normal peer disconnects, but retain unexpected tracebacks."""
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def serve(state,port,bind):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path=='/api/settings':
                ctl=getattr(state,'settings',None)
                if not ctl: self.send_error(503); return
                origin=self.headers.get('Origin')
                if origin and (urlsplit(origin).scheme not in ('http','https') or urlsplit(origin).netloc!=self.headers.get('Host')): self.send_error(403); return
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    if not 0<n<=16384: self.send_error(413); return
                    mode=ctl.apply(json.loads(self.rfile.read(n)),self.headers.get('X-Settings-Token'))
                except PermissionError: self.send_error(403); return
                except (ValueError,TypeError) as e: self.send_error(400,str(e)); return
                try:
                    body=json.dumps({'mode':mode}).encode(); self.send_response(202); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
                finally:
                    if mode=='restart': ctl.restart.set()
                return
            if self.path not in ('/api/catalog/update','/api/catalog/import'): self.send_error(404); return
            if self.headers.get('X-Catalog-Token') != state.catalogs.token: self.send_error(403); return
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<=n<=MAX: self.send_error(413); return
                if self.path.endswith('/update'):
                    if not state.catalogs.refresh(): self.send_error(409); return
                else:
                    with state.catalogs.lock:
                        if state.catalogs.busy: self.send_error(409); return
                        state.catalogs.install(json.loads(self.rfile.read(n)))
                body=json.dumps(state.catalogs.status()).encode()
            except (ValueError,TypeError,UnicodeError) as e: self.send_error(400,str(e)); return
            self.send_response(202); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            url=urlsplit(self.path)
            download=None
            if url.path=='/assets/icon.svg': body=(Path(__file__).parent/'assets'/'icon.svg').read_bytes(); mime='image/svg+xml'
            elif url.path=='/replay': body=Path(__file__).with_name('replay.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path=='/replay-ui.js': body=Path(__file__).with_name('replay-ui.js').read_bytes(); mime='text/javascript'
            elif url.path in ('/api/capture','/download/capture.json','/download/capture.jsonl','/download/capture.csv','/download/experiment.json'):
                try:
                    params=parse_qs(url.query)
                    if state.db_path==':memory:':
                        with state.lock: cap=replay.capture(state.db,params)
                    else:
                        conn=sqlite3.connect(Path(state.db_path).resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
                        try: cap=replay.capture(conn,params)
                        finally: conn.close()
                    if url.path.endswith('experiment.json'): body=json.dumps(replay.project(cap)).encode(); mime='application/json'; download='experiment.json'
                    elif url.path.endswith('.jsonl'): body=b''.join(replay.canonical(r)+b'\n' for r in cap['records']); mime='application/x-ndjson'; download='capture.jsonl'
                    elif url.path.endswith('.csv'): body=replay.capture_csv(cap).encode(); mime='text/csv'; download='capture.csv'
                    else: body=json.dumps(cap).encode(); mime='application/json'; download='capture.json' if url.path.startswith('/download') else None
                except (ValueError,TypeError,OverflowError,sqlite3.Error): self.send_error(400,'Invalid capture query or database unavailable'); return
            elif url.path=='/api/settings':
                if not getattr(state,'settings',None): self.send_error(503); return
                body=json.dumps(state.settings.status()).encode(); mime='application/json'
            elif url.path=='/settings': body=Path(__file__).with_name('settings.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path in ('/appearance.js','/palettes.js','/appearance.css','/settings-ui.js'): body=Path(__file__).with_name(url.path[1:]).read_bytes(); mime='text/css' if url.path.endswith('.css') else 'text/javascript'
            elif url.path=='/api/rf-stream': stream(self,state,url); return
            elif url.path=='/api/band':
                body=json.dumps({'dual':state.dual,'assignment':state.assignment,'rx':[b.snapshot() for b in state.band[:2 if state.dual else 1]]}).encode(); mime='application/json'
            elif url.path=='/band': body=Path(__file__).with_name('band.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path=='/api/version': body=json.dumps({'version':VERSION}).encode(); mime='application/json'
            elif url.path=='/api/spectrum':
                frame=(state.rf_second if parse_qs(url.query).get('rx',['1'])[0]=='2' else state.rf_display).frame
                if frame is None: self.send_response(204); self.send_header('Cache-Control','no-store'); self.end_headers(); return
                body=frame; mime='application/octet-stream'
            elif url.path in ('/rf.js','/rf_engine.js','/rf_worker.js'): body=Path(__file__).with_name(url.path[1:]).read_bytes(); mime='text/javascript'
            elif url.path=='/spectrum': body=Path(__file__).with_name('spectrum.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path=='/api/public-activity':
                with state.lock: body=json.dumps(public_feed.activity(state.db)).encode()
                mime='application/json'
            elif url.path in ('/api/traffic-report','/download/traffic.jsonl','/download/traffic.csv'):
                try:
                    params=parse_qs(url.query); limit=int(params.get('limit',['20000'])[0]); freq=int(params.get('frequency',['0'])[0])
                    with state.lock: report=traffic.report(state.db,limit,freq)
                    traffic.enrich(report,state.catalogs.snapshot())
                except (ValueError,OverflowError): self.send_error(400); return
                if url.path.endswith('.csv'): body=traffic.export_csv(report['records']).encode(); mime='text/csv'; download='traffic.csv'
                elif url.path.endswith('.jsonl'): body=''.join(json.dumps(r)+'\n' for r in report['records']).encode(); mime='application/x-ndjson'; download='traffic.jsonl'
                else: body=json.dumps(report).encode(); mime='application/json'
            elif url.path=='/traffic': body=Path(__file__).with_name('traffic.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path=='/api/resolution': body=json.dumps(state.resolver.report() if getattr(state,'resolver',None) else {'counts':{},'rows':[],'error':'Resolver disabled'}).encode(); mime='application/json'
            elif url.path=='/inspector': body=Path(__file__).with_name('inspector.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path in ('/api/inspect','/download/inspect.json'):
                try:
                    params=parse_qs(url.query); limit=max(1,min(2000,int(params.get('limit',['250'])[0]))); freq=int(params.get('frequency',['0'])[0]);
                    sql='SELECT ts,frequency,payload FROM groups'+(' WHERE frequency=?' if freq else '')+' ORDER BY rowid DESC LIMIT ?'
                    with state.lock: rows=state.db.execute(sql, (freq,limit) if freq else (limit,)).fetchall()
                    body=json.dumps(dissector.analyze((t,f,json.loads(e)) for t,f,e in reversed(rows))).encode(); mime='application/json'
                    if url.path.startswith('/download'): download='protocol-inspection.json'
                except (ValueError,OverflowError): self.send_error(400); return
            elif url.path=='/protocol': body=Path(__file__).with_name('protocol.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path=='/catalog': body=Path(__file__).with_name('catalog.html').read_bytes(); mime='text/html; charset=utf-8'
            elif url.path=='/api/catalog/status': body=json.dumps({**state.catalogs.status(),'token':state.catalogs.token}).encode(); mime='application/json'
            elif url.path in ('/api/catalog','/download/catalog.json','/download/catalog.csv'):
                data=state.catalogs.snapshot()
                if url.path.endswith('.csv'): body=state.catalogs.csv().encode(); mime='text/csv'; download='catalog.csv'
                else: body=json.dumps(data if url.path.endswith('.json') else data['events']).encode(); mime='application/json'; download='catalog.json' if url.path.endswith('.json') else None
            elif url.path=='/metrics': body=metrics(state).encode(); mime='text/plain; version=0.0.4'
            elif url.path in ('/vendor/leaflet.js','/vendor/leaflet.css'):
                path=Path(__file__).parent/url.path.lstrip('/')
                if not path.is_file(): self.send_error(404); return
                body=path.read_bytes(); mime='text/javascript' if path.suffix=='.js' else 'text/css'
            elif url.path=='/api/state': body=state.snapshot().encode(); mime='application/json'
            elif url.path in ('/api/history','/api/rf','/api/export','/api/geojson'):
                try: rows=state.history(parse_qs(url.query),url.path=='/api/rf')
                except (ValueError,OverflowError): self.send_error(400); return
                if url.path=='/api/geojson':
                    features=[]
                    for row in rows:
                        msg=row.get('tmc',{}).get('message',{}); coords=msg.get('coordinates') or []
                        pts=[[p['lon'],p['lat']] for p in coords if isinstance(p,dict) and isinstance(p.get('lon'),(int,float)) and isinstance(p.get('lat'),(int,float)) and -180<=p['lon']<=180 and -90<=p['lat']<=90]
                        if pts and 'encrypted_location' not in msg: features.append({'type':'Feature','geometry':{'type':'LineString' if len(pts)>1 else 'Point','coordinates':pts if len(pts)>1 else pts[0]},'properties':{'time':row['time'],'frequency':row['frequency'],'description':msg.get('description'),'road':msg.get('road_number')}})
                    rows={'type':'FeatureCollection','features':features}
                if url.path=='/api/export': body=('\n'.join(json.dumps(r) for r in rows)+'\n').encode(); mime='application/x-ndjson'
                else: body=json.dumps(rows).encode(); mime='application/json'
            elif url.path=='/': body=Path(__file__).with_name('index.html').read_bytes(); mime='text/html; charset=utf-8'
            else: self.send_error(404); return
            self.send_response(200); self.send_header('Content-Type',mime); self.send_header('Cache-Control','no-store');
            if download: self.send_header('Content-Disposition',f'attachment; filename="{download}"')
            self.end_headers(); self.wfile.write(body)
        def log_message(self,*args): pass
    server=ReceiverHTTPServer((bind,port),Handler); threading.Thread(target=server.serve_forever,daemon=True).start(); return server

def reader(proc,state,f):
    for line in proc.stdout:
        try: e=json.loads(line)
        except (ValueError,UnicodeError): continue
        if isinstance(e,dict): state.event(f,e)

def decoder_command(a,rate):
    cmd=[a.redsea,'--input','mpx','-r',str(int(rate)),'-R','-E','-p']
    if not a.rds: cmd.append('-u')
    for loc in a.loctable: cmd.extend(['-l',loc])
    if a.no_fec: cmd.append('--no-fec')
    if getattr(a,'rds2',False): cmd.append('--streams')
    return cmd

def run_window(a,state,center,freqs,read,deadline=None):
    channels=[]; procs=[]; last=0; last_rf=0; samples=0; begun=time.monotonic()
    bank=None; banks={}
    if freqs and a.channelizer != "ddc":
        try: bank=FilterBank(a.rate,[f-center for f in freqs],native=a.channelizer=="native")
        except ValueError:
            if a.channelizer in ("pfb","native"): raise
    if state.dual and bank:
        for rx in (0,1):
            subset=[f for f in freqs if state.assignment.get(f,0)==rx]
            if subset:banks[rx]=(subset,FilterBank(a.rate,[f-center for f in subset],native=a.channelizer=='native'))
        bank=None
    try:
        for f in freqs:
            c=Channel(a.rate,f-center)
            if not c.out_rate.is_integer(): raise ValueError('choose rate divisible by decimation factor')
            proc=Decoder(decoder_command(a,c.out_rate),state,f,reader); procs.append(proc); channels.append(c)
        with state.lock: state.active=freqs; state.center=center; state.status='Receiving'; state.rf_display.clear(); state.rf_second.clear()
        while deadline is None or time.monotonic()<deadline:
            if getattr(state,'settings',None) and state.settings.restart.is_set(): return True
            raw=read(); inputs=raw if isinstance(raw,tuple) else (raw,); x=inputs[0]
            if not len(x): return False
            if any(not np.all(np.isfinite(v)) for v in inputs): raise ValueError('non-finite IQ samples')
            samples+=len(x); now=time.monotonic(); update=now-last>=1
            if now-last_rf>=1/getattr(a,"rf_fps",15) * (3 if getattr(a,"rf_adaptive",False) and samples/max(now-begun,.001)<a.rate*.9 else 1):
                state.band[0].update(state.rf_display.frame); state.rf_display.submit(x,center,a.rate)
                if state.dual:
                    state.band[1].update(state.rf_second.frame); state.rf_second.submit(inputs[1],center,a.rate)
                last_rf=now
            wide=bank.process(x) if bank else None
            split={f:v for rx,(fs,b) in banks.items() for f,v in zip(fs,b.process(inputs[rx]))}
            for i,(f,c,proc) in enumerate(zip(freqs,channels,procs)):
                pcm=c.demodulate(split[f],update) if f in split else c.demodulate(wide[i],update) if bank else c.process(inputs[state.assignment.get(f,0)],update)
                proc.submit(pcm, block=bool(a.iq_file))
                if update:
                    state.rf(f,c)
                    with state.lock: state.stations[str(f)]['decoder']=proc.snapshot()
            if update:
                n=min(4096,len(x)); spec=20*np.log10(np.maximum(abs(np.fft.fftshift(np.fft.fft(x[:n]*np.hanning(n))))/(n/2),1e-9)); bins=np.array_split(spec,256)
                with state.lock:
                    state.spectrum=[[round((center+v*a.rate)/1e6,4),round(float(max(b)),1)] for v,b in zip(np.linspace(-.5,.5,256,endpoint=False),bins)]; state.health={'sample_rate_observed':round(samples/max(time.monotonic()-begun,.001)), 'channelizer':('native' if a.channelizer=='native' else 'pfb') if banks else ('native' if bank.native else 'pfb') if bank else 'ddc','clip_fraction':round(float(np.mean((abs(x.real)>=.99)|(abs(x.imag)>=.99))),5)}; state.commit()
                last=now
        return True
    finally:
        for proc in procs: proc.close()
        with state.lock: state.active=[]; state.commit(True)

def main():
    p=argparse.ArgumentParser(); p.add_argument("--version",action="version",version=VERSION); p.add_argument("--rf-adaptive",action="store_true",help="reduce display FFT cadence when acquisition falls behind"); p.add_argument("--rf-fps",type=int,choices=range(1,31),default=15,metavar="1..30"); p.add_argument('--uri',default='ip:192.168.50.10'); p.add_argument('--center',type=float,default=95.7); p.add_argument('--rate',type=int,default=3000000); p.add_argument('--gain',type=float,default=64); p.add_argument('--agc',action='store_true'); p.add_argument('--stations',type=float,nargs='+'); p.add_argument('--db',default='rds.sqlite'); p.add_argument('--port',type=int,default=8080); p.add_argument('--bind',default='127.0.0.1'); p.add_argument('--iq-file',help='complex64 raw IQ replay'); p.add_argument('--redsea',default='redsea'); p.add_argument('--buffer',type=int,default=65536); p.add_argument('--discover',action='store_true'); p.add_argument('--scan',action='store_true'); p.add_argument('--dwell',type=float,default=30); p.add_argument('--threshold',type=float,default=10); p.add_argument('--loctable',action='append',default=[]); p.add_argument('--rds',action='store_true',help='European RDS rather than North American RBDS'); p.add_argument('--no-fec',action='store_true'); p.add_argument('--record',help='record normalized CF32 IQ (fixed window only)'); p.add_argument('--catalog',help='Imported TMC JSON catalog'); p.add_argument('--rds2',action='store_true',help='Experimental Redsea additional streams'); p.add_argument('--channelizer',choices=['auto','pfb','native','ddc'],default='auto'); p.add_argument('--resolution-dir',default='resolution-mappings'); p.add_argument('--full-band',action='store_true',help='continuous 24 MSPS at 98 MHz (hardware/transport dependent)'); p.add_argument('--dual-rx',action='store_true'); p.add_argument('--antenna-mode',choices=['rx1','rx2','split','best'],default='best'); p.add_argument('--gain2',type=float); a=p.parse_args()
    if a.full_band:
        if a.scan or a.iq_file:p.error('--full-band is a live fixed-window mode')
        a.center=98.; a.rate=24000000
    if a.dual_rx and (a.iq_file or a.record):p.error('dual RX recording/replay not supported')
    center=round(a.center*1e6); rate=a.rate
    if rate<600000 or a.buffer<4096 or a.dwell<=0: p.error('rate >= 600000, buffer >= 4096 and dwell > 0 required')
    if a.scan and (a.iq_file or a.stations or a.record): p.error('--scan cannot be combined with IQ replay, explicit stations or recording')
    freqs=sorted(set(round(f*1e6) for f in a.stations)) if a.stations else candidates(center,rate)
    if not a.scan and (not freqs or any(abs(f-center)>rate/2-150000 for f in freqs)): p.error('stations must fit within usable capture bandwidth')
    if not shutil.which(a.redsea): p.error('redsea not installed')
    if any(not Path(d).is_dir() for d in a.loctable): p.error('location tables must be directories')
    sdr=None; source=None; server=None; recording=None
    plan=scan_plan(rate) if a.scan else [(center,freqs)]; state=State([f for _,fs in plan for f in fs],a.db)
    state.settings=Settings(a)
    state.dual=a.dual_rx
    state.resolver=Resolver(a.db,a.resolution_dir) if a.db!=':memory:' else None
    if state.resolver: state.resolver.start()
    try:
        if a.catalog: state.catalogs.install(json.loads(Path(a.catalog).read_text()))
        if a.iq_file: source=sys.stdin.buffer if a.iq_file=='-' else open(a.iq_file,'rb')
        else:
            import adi
            sdr=(adi.ad9361 if a.dual_rx else adi.Pluto)(uri=a.uri); sdr.rx_enabled_channels=[0,1] if a.dual_rx else [0]; sdr.sample_rate=rate; sdr.rx_rf_bandwidth=min(rate,20000000) if a.full_band else rate; sdr.rx_buffer_size=a.buffer; sdr.gain_control_mode_chan0='slow_attack' if a.agc else 'manual'
            if not a.agc: sdr.rx_hardwaregain_chan0=a.gain
            if a.dual_rx:
                sdr.gain_control_mode_chan1='slow_attack' if a.agc else 'manual'
                if not a.agc:sdr.rx_hardwaregain_chan1=a.gain if a.gain2 is None else a.gain2
            if a.full_band: print(f"Full-band requested: sample rate {sdr.sample_rate}, analog bandwidth {sdr.rx_rf_bandwidth}; edge sensitivity and real-time transport not guaranteed",flush=True)
            if int(sdr.sample_rate)!=rate: raise RuntimeError('hardware sample rate differs from requested rate')
        if a.record:
            recording=open(a.record,'xb'); Path(a.record+'.json').write_text(json.dumps({'center_hz':center,'sample_rate':rate,'format':'cf32le'},indent=2))
        def read():
            x=np.frombuffer(source.read(a.buffer*8),dtype='<c8') if source else normalize_rx(sdr.rx(),a.dual_rx)
            if not a.dual_rx and isinstance(x,tuple):x=x[0]
            if recording: x.astype('<c8',copy=False).tofile(recording)
            return x
        server=serve(state,a.port,a.bind); print(f'Dashboard: http://{a.bind}:{a.port}',flush=True)
        while True:
            for c,fs in plan:
                if state.settings.restart.is_set(): break
                if sdr:
                    sdr.rx_destroy_buffer(); sdr.rx_lo=c; time.sleep(.15); sdr.rx()
                selected=fs
                if a.discover or a.scan or a.dual_rx:
                    probe=read(); inputs=probe if isinstance(probe,tuple) else (probe,)
                    if not len(inputs[0]): return
                    results=[discover(x,c,rate,fs,a.threshold) for x in inputs]
                    quality=[{v['frequency']:v['relative_floor_db'] for v in result} for result in results]
                    found=list({v['frequency']:v for result in results for v in result}.values())
                    selected=sorted({v['frequency'] for v in found}) if a.discover or a.scan else fs
                    if a.dual_rx:state.assignment=assign(selected,a.antenna_mode,quality)
                    with state.lock: state.discovery=found
                    # Replay discovery consumes the first block; feed it back for decoding.
                    first=[probe]
                    def input_block(): return first.pop() if first else read()
                else: input_block=read
                if not run_window(a,state,c,selected,input_block,time.monotonic()+a.dwell if a.scan else None): return
            if state.settings.restart.is_set() or not a.scan: break
    except KeyboardInterrupt: pass
    finally:
        state.rf_shutdown=True; state.rf_display.close(); state.rf_second.close()
        if server: server.shutdown(); server.server_close()
        if state.resolver: state.resolver.close()
        if source and source is not sys.stdin.buffer: source.close()
        if recording: recording.close()
        if sdr: sdr.rx_destroy_buffer()
        with state.lock: state.commit(True); state.db.close()
    if state.settings.restart.is_set():
        os.execv(sys.executable,[sys.executable,str(Path(__file__).resolve()),*state.settings.argv()])
if __name__=='__main__': main()
