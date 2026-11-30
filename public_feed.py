"""Archive public GeoJSON traffic feeds and compare aggregate incident activity.
No ciphertext mappings are generated; external incidents remain independent evidence.
"""
import argparse, datetime, json, sqlite3, time, urllib.request

def timestamp(v):
    if isinstance(v,(int,float)): return float(v)
    if isinstance(v,str):
        try:
            d=datetime.datetime.fromisoformat(v.replace('Z','+00:00'))
            return d.timestamp() if d.tzinfo else None
        except ValueError: pass
    return None

def ingest(db,data,source,now):
    if data.get('type')!='FeatureCollection' or not isinstance(data.get('features'),list): raise ValueError('Expected GeoJSON FeatureCollection')
    db.execute('CREATE TABLE IF NOT EXISTS public_snapshots (source TEXT, fetched REAL, count INTEGER, payload TEXT)')
    db.execute('INSERT INTO public_snapshots VALUES(?,?,?,?)',(source,now,len(data['features']),json.dumps(data))); db.commit()

def activity(db, hours=24, step=900):
    now=time.time(); start=int((now-hours*3600)//step)*step
    try: snapshots=db.execute('SELECT source,fetched,count FROM public_snapshots WHERE fetched>=? ORDER BY fetched',(start,)).fetchall()
    except sqlite3.OperationalError as e:
        if 'no such table' not in str(e): raise
        snapshots=[]
    rows=db.execute("SELECT ts,count(*) FROM groups WHERE ts>=? AND json_type(payload,'$.tmc.message')='object' GROUP BY ts",(start,)).fetchall()
    bins={}
    for ts,n in rows:
        b=int(ts//step)*step; bins.setdefault(b,{'time':b,'broadcast_messages':0,'public_counts':{}})['broadcast_messages']+=n
    for source,ts,n in snapshots:
        b=int(ts//step)*step; bins.setdefault(b,{'time':b,'broadcast_messages':0,'public_counts':{}})['public_counts'][source]=n
    return {'bucket_seconds':step,'bins':sorted(bins.values(),key=lambda x:x['time']),'note':'Independent public snapshot counts versus broadcast message counts, including repetitions; not location mappings.'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',default='rds.sqlite');p.add_argument('--source',required=True);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--url');g.add_argument('--file');p.add_argument('--interval',type=int,default=0);a=p.parse_args()
    if a.interval and (a.interval<60 or not a.url): p.error('polling requires URL and interval >=60 seconds')
    with sqlite3.connect(a.db,timeout=30) as db:
        while True:
            try:
                if a.url:
                    if not a.url.startswith('https://'): raise ValueError('HTTPS required')
                    with urllib.request.urlopen(urllib.request.Request(a.url,headers={'User-Agent':'Pluto-RDS-Observatory/5'}),timeout=30) as r: raw=r.read(20_000_001)
                else:
                    with open(a.file,'rb') as f: raw=f.read(20_000_001)
                if len(raw)>20_000_000: raise ValueError('Feed too large')
                ingest(db,json.loads(raw),a.source,time.time());print('Archived public snapshot',flush=True)
            except Exception as e:
                if not a.interval: raise
                print('Feed error:',e,flush=True)
            if not a.interval: break
            time.sleep(a.interval)
if __name__=='__main__': main()
