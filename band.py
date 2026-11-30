"""Full-band max-bin mosaic; explicitly timestamped, never implies simultaneous sweep."""
import threading,time
import numpy as np
from rf_display import HEADER
class Band:
    def __init__(self):
        self.lock=threading.Lock(); self.lo=88000000; self.hi=108000000; self.n=2000; self.db=np.full(self.n,np.nan); self.ts=np.zeros(self.n); self.seq=0; self.last=None
    def update(self,frame):
        if frame is None:return
        _,seq,t,c,r,n=HEADER.unpack_from(frame); p=np.frombuffer(frame,dtype='<f4',offset=HEADER.size)
        f=c+(np.arange(n)-n//2)*r/n; idx=np.floor((f-self.lo)/10000).astype(int)
        ok=(idx>=0)&(idx<self.n)&(abs(f-c)<r/2-150000)
        values=np.full(self.n,-np.inf); np.maximum.at(values,idx[ok],p[ok]); valid=np.isfinite(values)
        with self.lock:
            if self.last==(seq,t):return
            self.last=(seq,t); self.db[valid]=values[valid];self.ts[valid]=t;self.seq+=1
    def snapshot(self):
        with self.lock:return {'start':self.lo,'stop':self.hi,'step':10000,'db':[float(x) if np.isfinite(x) else None for x in self.db],'timestamps':self.ts.tolist(),'sequence':self.seq,'now':time.time()}

def normalize_rx(raw,dual=False):
    if dual:
        if not isinstance(raw,(list,tuple)) or len(raw)!=2:raise RuntimeError('Dual RX requested but device did not return two channels')
        a,b=(np.asarray(x,dtype=np.complex64)/2048 for x in raw)
        if a.ndim!=1 or a.shape!=b.shape:raise RuntimeError('RX channel shape mismatch')
        return a,b
    return (np.asarray(raw,dtype=np.complex64)/2048,)

def assign(freqs,mode,quality):
    if mode=='split':return {f:i%2 for i,f in enumerate(freqs)}
    if mode=='best':return {f:int(quality[1].get(f,-999)>quality[0].get(f,-999)) for f in freqs}
    return {f:int(mode=='rx2') for f in freqs}
