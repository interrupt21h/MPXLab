"""Independent RDS checks, traffic inventory and downloadable evidence."""
import json, re, csv, io, time, sqlite3
from collections import Counter, defaultdict
from advanced import inspect_group

def obj(x): return x if isinstance(x,dict) else {}
def group_code(v): return f'{v>>1}{"B" if v&1 else "A"}'
def check(e):
    d=inspect_group(e.get('raw_data')); issues=[]; aid=None; transport=None
    if not d: issues.append('raw_unavailable')
    else:
        a,b,c,z=[x['value'] for x in d['blocks']]
        if any(x is None for x in (a,b,c,z)): issues.append('missing_word')
        if d['group'] and e.get('group') and d['group']!=e['group']: issues.append('group_mismatch')
        if a is not None and e.get('pi') and str(e['pi']).upper()!=f'0X{a:04X}': issues.append('filtered_pi_differs')
        if b is not None and b&2048 and a is not None and c is not None and a!=c: issues.append('version_b_pi_mismatch')
        if d['group']=='3A' and a is not None and b is not None and z is not None and not any(x in issues for x in ('group_mismatch','filtered_pi_differs')):
            aid=f'0x{z:04X}'; transport=group_code(b&31)
            if obj(e.get('open_data_app')).get('oda_group') not in (None,transport): issues.append('oda_transport_mismatch')
    t=obj(e.get('tmc')); m=obj(t.get('message')); si=obj(t.get('system_info'))
    if 'encrypted_location' in m and (type(m['encrypted_location']) is not int or not 0<=m['encrypted_location']<=65535): issues.append('invalid_encrypted_location')
    if 'event_codes' in m and (not isinstance(m['event_codes'],list) or any(type(v) is not int or not 0<=v<=2047 for v in m['event_codes'])): issues.append('invalid_event_codes')
    return dict(group=d['group'] if d and d['group'] else e.get('group','unknown'),aid=aid,transport=transport,issues=issues,message=bool(m),system=bool(si),encrypted='encrypted_location' in m,coordinates=bool(m.get('coordinates')))

def inventory(rows):
    stations={}; bindings={}; records=[]
    for ts,f,e in rows:
        if e.get('stream',0) not in (0,None): continue
        q=check(e); raw=inspect_group(e.get('raw_data')); pi=e.get('pi') or (f"0x{raw['pi']:04X}" if raw and raw['pi'] is not None else 'unknown'); pi=str(pi).upper().replace('0X','0x'); key=(f,pi)
        s=stations.setdefault(key,dict(frequency=f,pi=pi,groups=Counter(),checks=Counter(),applications={},messages=0,system=0,encrypted=0,coordinates=0,payloads=0,unclassified_8a=0,first=ts,last=ts,unknown_oda=0,raw_complete=0,bler_samples=0,bler_sum=0,group_intervals={}))
        s['raw_complete']+=not any(i in q['issues'] for i in ('raw_unavailable','missing_word')); bler=e.get('bler');
        if type(bler) in (int,float) and 0<=bler<=100: s['bler_samples']+=1; s['bler_sum']+=bler
        g=s['group_intervals'].setdefault(q['group'],{'last':ts,'count':0,'sum_seconds':0,'max_seconds':0}); gap=max(0,ts-g['last']);
        if s['groups'][q['group']]: g['count']+=1; g['sum_seconds']+=gap; g['max_seconds']=max(g['max_seconds'],gap)
        g['last']=ts; s['groups'][q['group']]+=1; s['checks'].update(q['issues']); s['last']=ts
        if q['aid']:
            k=(key,q['transport']); old=bindings.get(k)
            if old and old[0]!=q['aid']: s['checks']['oda_reassignment']+=1
            bindings[k]=(q['aid'],ts); app=s['applications'].setdefault(q['aid']+' / '+q['transport'],dict(aid=q['aid'],transport=q['transport'],announcements=0)); app['announcements']+=1
        binding=bindings.get((key,q['group'])); alert=bool(binding and binding[0]=='0xCD46' and 0<=ts-binding[1]<=300 and q['group']!='3A')
        alert=alert and not any(i in q['issues'] for i in ('group_mismatch','filtered_pi_differs','version_b_pi_mismatch','missing_word','raw_unavailable'))
        s['payloads']+=alert; s['unclassified_8a']+=q['group']=='8A' and not alert; s['unknown_oda']+=bool(e.get('unknown_oda'))
        for k in ('messages','system','encrypted','coordinates'): s[k]+=q['message' if k=='messages' else k]
        if alert or q['aid']=='0xCD46' or q['message'] or q['system'] or q['group']=='8A': records.append(dict(time=ts,frequency=f,pi=pi,classification='decoder_message' if q['message'] else 'service_info' if q['system'] else 'alert_c_announcement' if q['aid']=='0xCD46' else 'alert_c_payload' if alert else 'unclassified_8a',checks=q,payload=e))
    for s in stations.values():
        s['mean_bler']=s['bler_sum']/s['bler_samples'] if s['bler_samples'] else None
        for g in s['group_intervals'].values(): g['mean_seconds']=g['sum_seconds']/g['count'] if g['count'] else None
        s['status']='Traffic messages decoded' if s['messages'] else 'Service signaling only' if s['system'] else 'ALERT-C payload; no decoded events' if s['payloads'] else 'ALERT-C announced; awaiting payload' if any(a['aid']=='0xCD46' for a in s['applications'].values()) else 'Unclassified 8A' if s['unclassified_8a'] else 'No TMC evidence in window'
    return dict(stations=list(stations.values()),records=records,groups_examined=sum(sum(s['groups'].values()) for s in stations.values()))

def report(db, limit=20000, frequency=0):
    limit=max(1,min(100000,int(limit))); sql='SELECT ts,frequency,payload FROM groups'; args=[]
    if frequency: sql+=' WHERE frequency=?'; args.append(frequency)
    rows=db.execute(sql+' ORDER BY rowid DESC LIMIT ?',(*args,limit)).fetchall()
    return inventory((ts,f,json.loads(p)) for ts,f,p in reversed(rows))

def export_csv(records):
    f=io.StringIO(); w=csv.writer(f); w.writerow(['time_unix','frequency_hz','pi','classification','group','description','event_codes','location','encrypted_location','raw_data','payload_json'])
    def safe(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
    for r in records:
        e=r['payload']; m=obj(obj(e.get('tmc')).get('message')); w.writerow([safe(v) for v in [r['time'],r['frequency'],r['pi'],r['classification'],r['checks']['group'],m.get('description') or '; '.join(v['description'] for v in r.get('catalog_events',[])),json.dumps(m.get('event_codes',[])),m.get('location',''),m.get('encrypted_location',''),e.get('raw_data',''),json.dumps(e)]])
    return f.getvalue()

def enrich(report,catalog):
    """Apply current catalog to historical evidence without rewriting captures."""
    for s in report['stations']:
        for a in s['applications'].values():
            a['name']=catalog['applications'].get(a['aid'],{}).get('name','Unregistered / unknown')
    for r in report['records']:
        m=obj(obj(r['payload'].get('tmc')).get('message'))
        r['catalog_events']=[{'code':v,**catalog['events'][str(v)]} for v in (m.get('event_codes') or []) if str(v) in catalog['events']] if isinstance(m.get('event_codes'),list) else []
    report['catalog_revision']=catalog.get('sha256')
