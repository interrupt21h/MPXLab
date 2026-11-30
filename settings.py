"""Validated browser receiver configuration; only allowlisted options are mutable."""
import math, secrets, threading, hmac

FIELDS={
 'center':('number',87.9,108.0), 'rate':('integer',600000,24000000),
 'gain':('number',0,73), 'gain2':('nullable',0,73), 'buffer':('integer',4096,1048576),
 'stations':('stations',), 'agc':('bool',), 'discover':('bool',), 'scan':('bool',),
 'dwell':('number',1,3600), 'threshold':('number',0,60), 'rds':('bool',),
 'no_fec':('bool',), 'rds2':('bool',), 'channelizer':('choice','auto','native','pfb','ddc'),
 'full_band':('bool',), 'dual_rx':('bool',), 'antenna_mode':('choice','best','split','rx1','rx2'),
 'rf_fps':('integer',1,30), 'rf_adaptive':('bool',),
}
LIVE={'rf_fps','rf_adaptive'}

def validate(values,base,replay=False,record=False):
    if not isinstance(values,dict) or set(values)-FIELDS.keys(): raise ValueError('Unknown setting')
    out=dict(base)
    for k,v in values.items():
        kind,*args=FIELDS[k]
        if kind=='bool': ok=type(v) is bool
        elif kind=='choice': ok=v in args
        elif kind=='stations': ok=v is None or (isinstance(v,list) and 1<=len(v)<=101 and all(type(x) in (float,int) and math.isfinite(x) and 87.9<=x<=107.9 for x in v))
        elif kind=='nullable' and v is None: ok=True
        else: ok=type(v) in (int,float) and math.isfinite(v) and args[0]<=v<=args[1] and (kind!='integer' or type(v) is int)
        if not ok: raise ValueError('Invalid '+k)
        out[k]=v
    if out['full_band']:
        if out['scan'] or replay: raise ValueError('Full band requires live fixed tuning')
        out.update(center=98.0,rate=24000000)
    if out['scan'] and (out['stations'] or replay or record): raise ValueError('Scan incompatible with explicit stations, replay or recording')
    if out['dual_rx'] and (replay or record): raise ValueError('Dual RX incompatible with recording/replay')
    if not out['dual_rx'] and out['antenna_mode']=='rx2': raise ValueError('RX2 requires dual RX')
    if out['rate'] % max(1,out['rate']//300000): raise ValueError('Sample rate must divide evenly by channel decimation')
    if out['stations'] and any(abs(f-out['center'])*1e6>out['rate']/2-150000+1e-5 for f in out['stations']): raise ValueError('Stations outside usable capture bandwidth')
    return out

class Settings:
    def __init__(self,args):
        self.args=args; self.lock=threading.Lock(); self.token=secrets.token_urlsafe(32); self.restart=threading.Event(); self.pending=None
        self.current={k:getattr(args,k) for k in FIELDS}
    def status(self):
        with self.lock: return {'current':dict(self.current),'pending':self.pending,'live':sorted(LIVE),'locked':bool(self.args.iq_file or self.args.record),'token':self.token}
    def apply(self,values,token):
        if not hmac.compare_digest(token or '',self.token): raise PermissionError('Invalid token')
        with self.lock:
            if self.pending is not None: raise ValueError('Restart already pending')
            desired=validate(values,self.current,bool(self.args.iq_file),bool(self.args.record))
            changed={k for k in desired if desired[k]!=self.current[k]}
            if changed-LIVE:
                if self.args.iq_file or self.args.record: raise ValueError('Hardware settings locked during recording or replay')
                self.pending=desired
                return 'restart'
            for k in changed: setattr(self.args,k,desired[k])
            self.current=desired
            return 'live'
    def argv(self):
        # Reconstruct from parsed options, preserving non-editable options and paths.
        a=vars(self.args).copy(); a.update(self.pending or self.current); result=[]
        for k,v in a.items():
            flag='--'+k.replace('_','-')
            if v is None or v is False or v==[]: continue
            if v is True: result.append(flag)
            elif k=='loctable':
                for item in v: result.extend([flag,str(item)])
            elif isinstance(v,list): result.extend([flag,*map(str,v)])
            else: result.extend([flag,str(v)])
        return result
