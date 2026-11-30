"""Oversampled uniform DFT filter bank and operational helpers."""
import math, queue, re, subprocess, threading, time, json, ctypes
from pathlib import Path
import numpy as np
from scipy import signal, fft

class FilterBank:
    """Causal polyphase analysis bank; output at every hop, not critically sampled.

    Offsets must be integer multiples of the bin spacing. The same prototype
    and input history are shared by all channels. Output phase is derotated.
    """
    def __init__(self, rate, offsets, spacing=100000, native=False):
        if rate % spacing or any(v % spacing for v in offsets):
            raise ValueError('DFT bank requires sample rate and offsets on 100 kHz grid')
        self.rate=rate; self.M=rate//spacing; self.hop=max(1,rate//300000)
        self.out_rate=rate/self.hop; self.offsets=list(offsets)
        self.bins=np.asarray([v//spacing for v in offsets],dtype=int)
        taps=signal.firwin(161 if self.hop<=10 else 16*self.hop+1,115000,fs=rate).astype(np.float32)
        self.L=math.ceil(len(taps)/self.M)*self.M
        self.taps=np.pad(taps,(0,self.L-len(taps))).reshape(-1,self.M)
        self.history=np.zeros(self.L-1,np.complex64); self.index=0
        self.native=None
        if native:
            lib=ctypes.CDLL(str(Path(__file__).resolve().with_name('libpfb.so')))
            fn=lib.pfb_accumulate; fn.argtypes=[np.ctypeslib.ndpointer(dtype=np.complex64,flags='C_CONTIGUOUS'),np.ctypeslib.ndpointer(dtype=np.float32,flags='C_CONTIGUOUS'),np.ctypeslib.ndpointer(dtype=np.int64,flags='C_CONTIGUOUS'),np.ctypeslib.ndpointer(dtype=np.complex64,flags='C_CONTIGUOUS'),ctypes.c_size_t,ctypes.c_size_t,ctypes.c_size_t];fn.restype=None
            self.native=fn; self.lib=lib
    def process(self,x):
        z=np.concatenate((self.history,x)); start=(-self.index)%self.hop
        n=np.arange(start,len(x),self.hop,dtype=np.int64)
        result=np.empty((len(self.bins),len(n)),np.complex64)
        windows=np.lib.stride_tricks.sliding_window_view(z,self.L)
        for j in range(0,len(n),512):
            ns=n[j:j+512]
            if self.native:
                p=np.empty((len(ns),self.M),np.complex64);self.native(z,self.taps,ns,p,len(ns),self.M,self.L)
            else:
                w=windows[ns,::-1].reshape(-1,self.L//self.M,self.M);p=np.einsum('ijk,jk->ik',w,self.taps,optimize=False)
            v=fft.ifft(p,axis=1)*self.M
            phase=np.exp(-2j*np.pi*((self.index+ns[:,None])*self.bins[None,:]%self.M)/self.M)
            result[:,j:j+len(ns)]=(v[:,self.bins%self.M]*phase).T
        self.history=z[-(self.L-1):]; self.index+=len(x)
        return result

class Decoder:
    """Bounded asynchronous pipe writer. Dropped buffers force resynchronization."""
    def __init__(self,cmd,state,f,reader):
        self.cmd=cmd;self.state=state;self.f=f;self.reader=reader
        self.q=queue.Queue(maxsize=32);self.stop=threading.Event();self.reset=threading.Event();self.proc=None
        self.lock=threading.Lock();self.stats={'dropped_buffers':0,'restarts':0,'write_errors':0}; self.error=''
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def submit(self,pcm,block=False):
        try:self.q.put(pcm.tobytes(),block=block,timeout=2 if block else None)
        except queue.Full:
            with self.lock:self.stats['dropped_buffers']+=1
            self.reset.set()
            if self.proc and self.proc.poll() is None:
                try:self.proc.kill()
                except OSError:pass
    def snapshot(self):
        with self.lock:return dict(self.stats,error=self.error,queued_buffers=self.q.qsize())
    def cleanup(self,grace=False):
        p=self.proc
        if p is None:return
        if grace:
            try:p.stdin.close();p.wait(timeout=2)
            except (OSError,subprocess.TimeoutExpired):pass
        if p.poll() is None:p.kill()
        p.wait()
        try:p.stdin.close()
        except OSError:pass
        for t in self.readers:t.join(timeout=2)
        p.stdout.close();p.stderr.close();self.proc=None
    def stderr(self,p):
        for line in p.stderr:
            with self.lock:self.error=line.decode(errors='replace').strip()[-500:]
    def run(self):
        while not self.stop.is_set() or not self.q.empty():
            try:
                if self.reset.is_set():
                    self.cleanup();self.reset.clear()
                    while True:
                        try:self.q.get_nowait();self.q.task_done()
                        except queue.Empty:break
                if self.proc is None or self.proc.poll() is not None:
                    self.cleanup();self.proc=subprocess.Popen(self.cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
                    self.readers=[threading.Thread(target=self.reader,args=(self.proc,self.state,self.f),daemon=True),threading.Thread(target=self.stderr,args=(self.proc,),daemon=True)]
                    for t in self.readers:t.start()
                    with self.lock:self.stats['restarts']+=1
                try:data=self.q.get(timeout=.1)
                except queue.Empty:continue
                try:
                    v=memoryview(data)
                    while len(v):
                        n=self.proc.stdin.write(v)
                        if not n:raise BrokenPipeError()
                        v=v[n:]
                finally:self.q.task_done()
            except OSError as e:
                with self.lock:self.stats['write_errors']+=1;self.error=str(e)
                self.reset.set();time.sleep(.2)
                if self.stop.is_set():break
        self.cleanup(grace=True)
    def close(self):
        self.stop.set();self.thread.join(timeout=5)
        if self.thread.is_alive() and self.proc:
            try:self.proc.kill()
            except OSError:pass
        self.thread.join(timeout=5)

def inspect_group(raw):
    """Redsea reports corrected 16-bit words, not received CRC/checkwords."""
    if not isinstance(raw,str):return None
    words=raw.split()
    if len(words)!=4:return None
    blocks=[]
    for name,w in zip('ABCD',words):
        valid=bool(re.fullmatch(r'[0-9a-fA-F]{4}',w));v=int(w,16) if valid else None
        blocks.append({'block':name,'hex':w,'bits':format(v,'016b') if valid else None,'value':v})
    b=blocks[1]['value'];a=blocks[0]['value']
    return {'blocks':blocks,'pi':a,'group':None if b is None else str(b>>12)+('B' if b&2048 else 'A'),'tp':None if b is None else bool(b&1024),'pty':None if b is None else (b>>5)&31,'checkwords_available':False}

def metrics(state):
    with state.lock:
        lines=['# TYPE rds_groups_received gauge','# TYPE rds_rf_power_dbfs gauge','# TYPE rds_decoder_dropped_buffers gauge']
        for s in state.stations.values():
            label='{frequency_hz="%d"}'%s['frequency']
            for name,value in [('groups_received',s.get('groups')),('rf_power_dbfs',s.get('power_dbfs')),('pilot_relative_db',s.get('pilot_relative_db')),('rds_relative_db',s.get('rds_relative_db')),('decoder_dropped_buffers',s.get('decoder',{}).get('dropped_buffers')),('decoder_starts',s.get('decoder',{}).get('restarts'))]:
                if isinstance(value,(int,float)) and math.isfinite(value):lines.append('rds_'+name+label+' '+str(value))
        for k in ('sample_rate_observed','clip_fraction'):
            if k in state.health:lines.append('rds_'+k+' '+str(state.health[k]))
        return '\n'.join(lines)+'\n'
