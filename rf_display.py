"""Compact independent RF display stream; relative FFT-bin peak amplitude."""
import struct,time,threading
import numpy as np
VERSION='11.0.0'
HEADER=struct.Struct('<4sIddII')
class Spectrum:
    def __init__(self):
        self.seq=0; self.frame=None; self.window=None; self.cv=threading.Condition(); self.pending=None; self.generation=0; self.worker=None; self.closed=False; self.dropped=0
    def update(self,x,center,rate,generation=None):
        n=min(8192,len(x))
        if n<2:return
        if self.window is None or len(self.window)!=n:self.window=np.hanning(n).astype(np.float32)
        p=np.abs(np.fft.fftshift(np.fft.fft(x[-n:]*self.window)))/self.window.sum()
        db=(20*np.log10(np.maximum(p,1e-9))).astype('<f4')
        with self.cv:
            if generation is not None and generation!=self.generation:return
            self.seq=(self.seq+1)&0xffffffff
            self.frame=HEADER.pack(b'RFV1',self.seq,time.time(),float(center),int(rate),n)+db.tobytes()
    def submit(self,x,center,rate):
        with self.cv:
            if self.closed:return
            if self.worker is None:
                self.worker=threading.Thread(target=self._run,daemon=True); self.worker.start()
            if self.pending is not None:self.dropped+=1
            self.pending=(x[-8192:].copy(),center,rate,self.generation); self.cv.notify()
    def _run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.pending is not None or self.closed)
                if self.closed:return
                args=self.pending; self.pending=None
            self.update(*args)
    def clear(self):
        with self.cv:self.generation+=1; self.pending=None; self.frame=None
    def close(self):
        with self.cv:self.closed=True; self.pending=None; self.cv.notify_all()
        if self.worker:self.worker.join(timeout=2)

