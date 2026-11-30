#!/usr/bin/env python3
"""Immutable capture exports, editable experiment projects and offline RDS encoding."""
import argparse, csv, hashlib, io, json, math, re, sqlite3, wave
from pathlib import Path
import numpy as np
from scipy import signal
from advanced import inspect_group
from traffic import check, obj
from fixture import block, remainder

SCHEMA='pluto-rds-experiment/1'
MAX_ROWS=20000
MAX_SCAN=200000
GROUPS={f'{i}{v}' for i in range(16) for v in 'AB'}

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def words(e):
    d=inspect_group(e.get('raw_data'))
    return [v['value'] for v in d['blocks']] if d else None

def capture(db, params):
    def val(k,default=''): return params.get(k,[default])[0]
    limit=int(val('limit','1000')); scan=int(val('scan_limit',str(MAX_SCAN)))
    if not 1<=limit<=MAX_ROWS or not limit<=scan<=MAX_SCAN: raise ValueError('Invalid export limits')
    where=['1=1']; args=[]
    for name,op in [('since','>='),('until','<=')]:
        if val(name):
            n=float(val(name));
            if not math.isfinite(n): raise ValueError('Invalid time')
            where.append('ts'+op+'?');args.append(n)
    if val('frequency'):
        where.append('frequency=?');args.append(int(val('frequency')))
    groups=set(filter(None,val('groups').upper().split(',')))
    if groups-GROUPS: raise ValueError('Invalid group filter')
    pi=val('pi').upper().removeprefix('0X'); aid=val('aid').upper().removeprefix('0X')
    if any(v and not re.fullmatch('[0-9A-F]{4}',v) for v in (pi,aid)): raise ValueError('Invalid PI/AID')
    event=int(val('event')) if val('event') else None
    if event is not None and not 0<=event<=2047: raise ValueError('Invalid event')
    bler=float(val('max_bler')) if val('max_bler') else None
    if bler is not None and (not math.isfinite(bler) or not 0<=bler<=100): raise ValueError('Invalid BLER')
    rows=db.execute('SELECT rowid,ts,frequency,payload FROM groups WHERE '+' AND '.join(where)+' ORDER BY ts DESC,rowid DESC LIMIT ?',(*args,scan+1)).fetchall()
    clipped=len(rows)>scan; rows=rows[:scan]; found=[]; bindings={}; seen=set()
    for rid,ts,f,p in reversed(rows):
        e=json.loads(p); q=check(e); w=words(e); g=q['group']; ident=f'{w[0]:04X}' if w and w[0] is not None else str(e.get('pi','')).upper().removeprefix('0X'); key=(f,ident)
        valid=w is not None and all(x is not None for x in w) and not any(i in q['issues'] for i in ('group_mismatch','filtered_pi_differs','version_b_pi_mismatch')) and e.get('stream',0) in (0,None)
        if valid and q['aid']: bindings[(key,q['transport'])]=(q['aid'][2:],ts)
        b=bindings.get((key,g)); app=q['aid'][2:] if q['aid'] else b[0] if b and 0<=ts-b[1]<=300 else None
        m=obj(obj(e.get('tmc')).get('message')); codes=m.get('event_codes',[]); candidate=valid and app=='CD46' and g=='8A' and (w[1]&24)==8
        if groups and g not in groups or pi and ident!=pi or aid and app!=aid: continue
        if event is not None and not (isinstance(codes,list) and event in codes or candidate and w[2]&2047==event): continue
        if val('complete')=='1' and not valid: continue
        if val('encrypted') in ('yes','no') and bool('encrypted_location' in m)!=(val('encrypted')=='yes'): continue
        if val('issues')=='1' and not q['issues']: continue
        if val('text') and val('text').casefold() not in p.casefold(): continue
        if bler is not None and (type(e.get('bler')) not in (int,float) or not 0<=e['bler']<=bler): continue
        if val('antenna') and str(e.get('rx',e.get('antenna','')))!=val('antenna'): continue
        if val('resolved') in ('yes','no') and bool(m.get('coordinates'))!=(val('resolved')=='yes'): continue
        found.append({'id':rid,'time':ts,'frequency':f,'group':g,'pi':ident,'aid':app,'words':w,'valid':valid,'alert_candidate':bool(candidate),'checks':q['issues'],'payload':e})
    if val('dedup')=='1':
        unique=[]
        for r in reversed(found):
            k=(r['frequency'],tuple(r['words']) if r['words'] else canonical(r['payload']))
            if k not in seen: unique.append(r);seen.add(k)
        found=list(reversed(unique))
    return {'schema':'pluto-rds-capture/1','records':found[-limit:],'matched':len(found),'examined':len(rows),'scan_truncated':clipped,'filter_context':'ODA association only within selected time/frequency scan; expiry 300 s','filters':params}

def capture_csv(cap):
    f=io.StringIO();w=csv.writer(f);w.writerow(['id','time','frequency','group','pi','aid','valid','words','checks','payload'])
    def safe(v):return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
    for r in cap['records']:w.writerow([safe(v) for v in [r['id'],r['time'],r['frequency'],r['group'],r['pi'],r['aid'],r['valid'],json.dumps(r['words']),json.dumps(r['checks']),json.dumps(r['payload'])]])
    return f.getvalue()

def project(cap):
    entries=[{'source_id':r['id'],'words':r['words'],'original':r['words'][:],'frequency':r['frequency'],'time':r['time'],'aid':r['aid'],'alert_candidate':r['alert_candidate']} for r in cap['records'] if r['valid']]
    return {'schema':SCHEMA,'source_sha256':hashlib.sha256(canonical(cap)).hexdigest(),'groups':entries,'operations':[]}

def validate_group(w):
    if not isinstance(w,list) or len(w)!=4 or any(type(x) is not int or not 0<=x<=65535 for x in w): raise ValueError('Four unsigned 16-bit words required')
    if w[1]&2048 and w[0]!=w[2]: raise ValueError('Version B requires repeated PI in C prime')
    return w

def load_project(p):
    if not isinstance(p,dict) or p.get('schema')!=SCHEMA or not isinstance(p.get('groups'),list) or not 1<=len(p['groups'])<=MAX_ROWS: raise ValueError('Invalid or empty experiment project')
    return [validate_group(r['words']) for r in p['groups']]

def group_bits(w):
    validate_group(w); offsets=(0xfc,0x198,0x350 if w[1]&2048 else 0x168,0x1b4)
    return ''.join(f'{block(v,o):026b}' for v,o in zip(w,offsets))

def decode_bits(bits):
    """Independent exact CRC checks for aligned 104-bit frames; no correction."""
    bits=''.join(bits.split()); result=[]
    if set(bits)-{'0','1'}: raise ValueError('Expected binary text')
    for i in range(0,len(bits)-103,104):
        vals=[int(bits[i+j:i+j+26],2) for j in range(0,104,26)]; w=[x>>10 for x in vals]; offs=[0xfc,0x198,0x350 if w[1]&2048 else 0x168,0x1b4]
        syndromes=[remainder(v)^o for v,o in zip(vals,offs)];result.append({'bit_offset':i,'words':w,'syndromes':syndromes,'valid':not any(syndromes),'codewords':[f'{x:07X}' for x in vals]})
    return result

def manipulate(p, old=None,new=None,pi=None,repeat=1,drop=None,ps=None,rt=None):
    load_project(p)
    if (old is None)!=(new is None) or any(v is not None and not 0<=v<=2047 for v in (old,new)): raise ValueError('Event codes must be 0..2047')
    if pi is not None and not 0<=pi<=65535: raise ValueError('PI range')
    if not 1<=repeat<=100: raise ValueError('Repeat range')
    if ps is not None: ps=ps.encode('ascii')[:8].ljust(8,b' ')
    if rt is not None: rt=(rt.encode('ascii')[:63]+b'\r').ljust(64,b' ')
    p=json.loads(json.dumps(p)); out=[]; changed=0
    for r in p['groups']:
        w=r['words']; g=f'{w[1]>>12}{"B" if w[1]&2048 else "A"}'
        if g==drop: continue
        if old is not None and r.get('alert_candidate') and g=='8A' and w[1]&24==8 and w[2]&2047==old: w[2]=(w[2]&0xf800)|new;changed+=1
        if pi is not None:
            w[0]=pi
            if w[1]&2048:w[2]=pi
        if ps is not None and g in ('0A','0B'):
            i=(w[1]&3)*2;w[3]=int.from_bytes(ps[i:i+2],'big')
        if rt is not None and g in ('2A','2B'):
            n=4 if g=='2A' else 2; i=(w[1]&15)*n; text=rt if n==4 else (rt[:31]+b'\r').ljust(32,b' '); chunk=text[i:i+n]
            if n==4:w[2]=int.from_bytes(chunk[:2],'big')
            w[3]=int.from_bytes(chunk[-2:],'big')
        out.append(r)
    if not out or len(out)*repeat>MAX_ROWS: raise ValueError('Empty or oversized experiment')
    p['groups']=out*repeat;p['operations'].append({'event_swap':[old,new],'changed':changed,'pi':pi,'repeat':repeat,'drop':drop,'ps':ps.decode('ascii') if ps is not None else None,'rt':rt.decode('ascii') if rt is not None else None});return p

def waveform(groups,rate=228000,seconds=None, pilot=.09,rds=.04,audio=0.,noise=0.,seed=1):
    if type(rate) is not int or not 171000<=rate<=3000000: raise ValueError('Rate must be 171000..3000000')
    bits=''.join(group_bits(w) for w in groups)
    seconds=len(bits)/1187.5 if seconds is None else seconds
    if not math.isfinite(seconds) or seconds<=0 or rate*seconds>15_000_000: raise ValueError('Waveform exceeds 15 million samples')
    if any(not math.isfinite(x) or x<0 or x>1 for x in (pilot,rds,audio,noise)) or pilot+rds+audio>1: raise ValueError('Invalid modulation amplitudes')
    n=int(round(rate*seconds));
    if n<1:raise ValueError('Empty waveform')
    t=np.arange(n,dtype=np.float64)/rate;pos=t*1187.5
    b=np.fromiter(map(int,bits),dtype=np.int8); diff=np.cumsum(np.resize(b,int(pos[-1])+1 if n else 1))%2
    base=(1-2*diff[pos.astype(int)])*np.sin(2*np.pi*pos)
    m=pilot*np.sin(2*np.pi*19000*t)+rds*base*np.cos(2*np.pi*57000*t)+audio*np.sin(2*np.pi*1000*t)
    if noise:m+=np.random.default_rng(seed).normal(0,noise,n)
    return np.asarray(m,dtype=np.float32)

def fm(m,rate,deviation=75000,offset=0):
    if not 0<deviation<=75000 or not math.isfinite(offset) or abs(offset)+deviation>=rate/2: raise ValueError('Invalid FM parameters')
    return np.exp(1j*np.cumsum((np.asarray(m,dtype=np.float64)*deviation+offset)*(2*np.pi/rate))).astype('<c8')

def write_iq(path,iq,rate,center=95700000):
    path=Path(path);iq.astype('<c8').tofile(path); meta={'global':{'core:datatype':'cf32_le','core:sample_rate':rate,'core:version':'1.2.0','core:description':'Synthetic laboratory waveform, regenerated RDS checkwords'},'captures':[{'core:sample_start':0,'core:frequency':center}],'annotations':[]};Path(str(path)+'.json').write_text(json.dumps({'sample_rate':rate,'center_hz':center,'format':'cf32le'}));
    if path.suffix=='.sigmf-data':path.with_suffix('.sigmf-meta').write_text(json.dumps(meta,indent=2))

def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('edit');a.add_argument('input');a.add_argument('output');a.add_argument('--event-from',type=int);a.add_argument('--event-to',type=int);a.add_argument('--pi',type=lambda x:int(x,16));a.add_argument('--repeat',type=int,default=1);a.add_argument('--drop',choices=sorted(GROUPS));a.add_argument('--ps');a.add_argument('--rt')
    a=sub.add_parser('render');a.add_argument('input');a.add_argument('output');a.add_argument('--format',choices=['bits','wav','iq'],default='iq');a.add_argument('--rate',type=int,default=1200000);a.add_argument('--seconds',type=float);a.add_argument('--center',type=int,default=95700000);a.add_argument('--noise',type=float,default=0);a.add_argument('--offset',type=float,default=0);a.add_argument('--audio',type=float,default=0)
    a=sub.add_parser('crc');a.add_argument('input')
    a=sub.add_parser('synthetic');a.add_argument('output');a.add_argument('--pi',type=lambda x:int(x,16),default=0xA123);a.add_argument('--ps',default='LAB TEST');a.add_argument('--rt',default='Synthetic laboratory test')
    args=ap.parse_args()
    if args.cmd=='crc':print(json.dumps(decode_bits(Path(args.input).read_text()),indent=2));return
    if args.cmd=='synthetic':
        from fixture import groups as ps_groups
        text=(args.rt.encode('ascii')[:63]+b'\r').ljust(64,b' '); w=[list(v) for v in ps_groups(args.pi,args.ps)];w += [[args.pi,0x2000|i,int.from_bytes(text[i*4:i*4+2],'big'),int.from_bytes(text[i*4+2:i*4+4],'big')] for i in range(16)];[validate_group(v) for v in w];Path(args.output).write_text(json.dumps({'schema':SCHEMA,'synthetic':True,'groups':[{'words':v,'original':v[:]} for v in w],'operations':[]},indent=2));return
    p=json.loads(Path(args.input).read_text());g=load_project(p)
    if args.cmd=='edit':Path(args.output).write_text(json.dumps(manipulate(p,args.event_from,args.event_to,args.pi,args.repeat,args.drop,args.ps,args.rt),indent=2));return
    if args.format=='bits':Path(args.output).write_text(''.join(group_bits(w) for w in g)+'\n');return
    m=waveform(g,args.rate,args.seconds,audio=args.audio,noise=args.noise)
    if args.format=='wav':
        with wave.open(args.output,'wb') as f:f.setparams((1,2,args.rate,0,'NONE','not compressed'));f.writeframes(np.clip(m*32767,-32768,32767).astype('<i2').tobytes())
    else:write_iq(args.output,fm(m,args.rate,offset=args.offset),args.rate,args.center)
if __name__=='__main__':main()
