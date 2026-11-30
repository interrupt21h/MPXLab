"""Independent, conservative decoding of corrected stream-zero RDS words."""
from datetime import datetime, timedelta, timezone
from collections import Counter
from advanced import inspect_group
from protocol import fields
from traffic import check

EXTRA={'4A':[('B',4,2,'Reserved'),('B',1,0,'MJD high'),('C',15,1,'MJD low'),('C',0,0,'Hour high'),('D',15,12,'Hour low'),('D',11,6,'Minute'),('D',5,5,'Offset sign'),('D',4,0,'Offset half-hours')], '1A':[('B',4,0,'Paging bits'),('C',15,15,'Linkage actuator'),('C',14,12,'Slow label variant'),('C',11,0,'Slow label payload'),('D',15,11,'PIN day'),('D',10,6,'PIN hour'),('D',5,0,'PIN minute')], '1B':[('B',4,0,'Paging bits'),('C',15,0,'Repeated PI'),('D',15,11,'PIN day'),('D',10,6,'PIN hour'),('D',5,0,'PIN minute')]}
def text_bytes(b):
    return ''.join(chr(x) if 32<=x<=126 else '␍' if x==13 else '·' for x in b)
def dissect(e):
    d=inspect_group(e.get('raw_data')); q=check(e); out={'checks':q,'fields':[],'blocks':[],'decoded':{},'supported':False}
    if not d or e.get('stream',0) not in (0,None): return out
    g=d['group']; a,b,c,z=[x['value'] for x in d['blocks']]; out['blocks']=d['blocks']; out['group']=g
    f=fields({'group':g,'block_inspection':d}); words=dict(zip('ABCD',(a,b,c,z)))
    if g in EXTRA:
        f=f[:5]+[dict(block=k,high=h,low=l,label=n,value=None if words[k] is None else (words[k]>>l)&((1<<(h-l+1))-1)) for k,h,l,n in EXTRA[g]]
    out['fields']=f
    if any(x is None for x in (a,b,c,z)) or any(x in q['issues'] for x in ('group_mismatch','filtered_pi_differs','version_b_pi_mismatch')): return out
    v=out['decoded']; v.update(pi=f'{a:04X}',pty=(b>>5)&31,tp=bool(b&1024)); out['supported']=True
    if g in ('0A','0B'):
        v.update(segment=b&3,ps_bytes=list(z.to_bytes(2,'big')),ta=bool(b&16),music=bool(b&8),di=bool(b&4))
        if g=='0A':
            v['af_codes']=list(c.to_bytes(2,'big')); v['af_mhz']=[round(87.5+x/10,1) for x in v['af_codes'] if 1<=x<=204]
    elif g in ('2A','2B'):
        v.update(segment=b&15,ab=(b>>4)&1,text_bytes=list((c.to_bytes(2,'big') if g=='2A' else b'')+z.to_bytes(2,'big')))
    elif g=='3A': v.update(aid=f'0x{z:04X}',transport=q['transport'],application_word=c)
    elif g=='4A':
        mjd=((b&3)<<15)|(c>>1); hour=((c&1)<<4)|(z>>12); minute=(z>>6)&63; offset=(z&31)*30*(-1 if z&32 else 1)
        v.update(mjd=mjd,hour=hour,minute=minute,offset_minutes=offset)
        if hour<24 and minute<60 and abs(offset)<=720:
            utc=datetime(1858,11,17,tzinfo=timezone.utc)+timedelta(days=mjd,hours=hour,minutes=minute); v['utc']=utc.isoformat(); v['local']=utc.astimezone(timezone(timedelta(minutes=offset))).isoformat()
        else: out['checks']['issues'].append('invalid_clock')
    elif g in ('1A','1B'):
        v['pin']={'day':z>>11,'hour':(z>>6)&31,'minute':z&63}
        if g=='1A': v.update(linkage=bool(c&32768),slow_variant=(c>>12)&7,slow_payload=c&4095)
    else: out['supported']=False
    return out

def application_payload(d,e):
    """Decode ALERT-C framing only when a recent 3A explicitly binds this group."""
    if d.get('application')!='0xCD46' or d.get('group')!='8A': return
    a,b,c,z=[x['value'] for x in d['blocks']]
    v=d['decoded']; v['alert_c']={'tuning':bool(b&16),'single_group_flag':bool(b&8)}
    m=v['alert_c']; spec=[('B',4,4,'Tuning flag')]
    if b&16:
        m.update(kind='tuning_or_service',variant=b&15); spec += [('B',3,0,'Tuning variant'),('C',15,0,'Service word Y'),('D',15,0,'Service word Z')]
    elif b&8:
        m.update(kind='single_group_candidate',duration_code=b&7,diversion=bool(c&32768),direction_bit=(c>>14)&1,extent=(c>>11)&7,event_code=c&2047,location_word=z)
        spec += [('B',3,3,'Single group flag'),('B',2,0,'Duration code'),('C',15,15,'Diversion'),('C',14,14,'Direction bit'),('C',13,11,'Extent'),('C',10,0,'Event code'),('D',15,0,'Location word (unresolved)')]
        m['caution']='Raw candidate only; special/control messages, repetition, service encryption and location resolution are not independently validated.'
    else:
        m.update(kind='multi_group_fragment',continuity_index=b&7); spec += [('B',3,3,'Single group flag'),('B',2,0,'Continuity index'),('C',15,0,'Fragment word Y'),('D',15,0,'Fragment word Z')]
    words=dict(zip('ABCD',(a,b,c,z))); d['fields']=d['fields'][:5]+[dict(block=k,high=h,low=l,label=n,value=(words[k]>>l)&((1<<(h-l+1))-1)) for k,h,l,n in spec]
    d['supported']=True

def analyze(rows):
    """Rows in reception order. Assemblies are scoped to RF frequency, PI and text format."""
    stations={}; packets=[]
    for ts,f,e in rows:
        d=dissect(e); v=d['decoded']; g=d.get('group'); key=(f,v.get('pi'))
        if v:
            s=stations.setdefault(key,{'frequency':f,'pi':v['pi'],'groups':Counter(),'ps':{},'rt':{},'af_candidates':set(),'oda':{},'last':ts})
            if ts-s['last']>120: s['ps']={}; s['rt']={}; s['oda']={}; s['af_candidates']=set()
            s['last']=ts; s['groups'][g]+=1
            if 'ps_bytes' in v:
                p=s['ps']; idx=v['segment']; val=v['ps_bytes']
                if idx in p and p[idx]!=val: p.clear()
                p[idx]=val; s['af_candidates'].update(v.get('af_mhz',[]))
            if 'text_bytes' in v:
                r=s['rt']; ident=(g,v['ab']); idx=v['segment']; val=v['text_bytes']
                if r.get('identity')!=ident or (idx in r.get('segments',{}) and r['segments'][idx]!=val): r={'identity':ident,'segments':{}}; s['rt']=r
                r['segments'][idx]=val
            if 'aid' in v and v['transport'] not in ('0A','0B','3A'): s['oda'][v['transport']]={'aid':v['aid'],'time':ts}
            app=s['oda'].get(g)
            if app and 0<=ts-app['time']<=120:
                d['application']=app['aid']; application_payload(d, e)
            if 'utc' in v: s['clock']=v['utc']
        packets.append({'time':ts,'frequency':f,'raw':e,'analysis':d})
    result=[]
    for s in stations.values():
        p=s.pop('ps'); r=s.pop('rt'); seg=r.get('segments',{}); size=4 if r.get('identity',('2A',))[0]=='2A' else 2
        s['ps_segments']=[text_bytes(p[i]) if i in p else None for i in range(4)]; s['ps_complete']=len(p)==4
        s['rt_segments']=[text_bytes(seg[i]) if i in seg else None for i in range(16)]; prefix=[]
        for i in range(16):
            if i not in seg: break
            prefix.extend(seg[i])
        s['rt_complete']=13 in prefix or len(prefix)==16*size; s['rt_prefix']=text_bytes(prefix[:prefix.index(13)] if 13 in prefix else prefix); s['af_candidates']=sorted(s['af_candidates']); result.append(s)
    return {'stations':result,'packets':list(reversed(packets))}
