#!/usr/bin/env python3
"""Local-only finite-duration Pluto TX for conducted/shielded experiments."""
import argparse,json,math,time,signal
from pathlib import Path
import numpy as np

def transmit(iq,rate,center,seconds,gain=-60,uri='ip:192.168.50.10',channel=0,device=None):
    if not 600000<=rate<=24000000 or not 70000000<=center<=6000000000 or not 0<seconds<=300 or not -89.75<=gain<=0 or channel not in (0,1): raise ValueError('Invalid TX settings')
    x=np.asarray(iq,dtype=np.complex64)
    if x.ndim!=1 or not 1<=len(x)<=15_000_000 or not np.isfinite(x).all() or np.max(np.abs(x))>1.00001: raise ValueError('Invalid normalized CF32 waveform')
    if device is None:
        import adi
        device=(adi.ad9361 if channel else adi.Pluto)(uri=uri)
    s=device
    try:
        s.tx_destroy_buffer();s.tx_enabled_channels=[channel];s.sample_rate=int(rate);s.tx_lo=int(center);s.tx_rf_bandwidth=min(int(rate),20000000);setattr(s,f'tx_hardwaregain_chan{channel}',float(gain));s.tx_cyclic_buffer=True
        if int(s.sample_rate)!=rate:raise RuntimeError('TX rate mismatch')
        # AD936x TX samples use signed 16-bit values (14-bit effective DAC data).
        s.tx(x*8191)
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:time.sleep(min(.1,max(0,deadline-time.monotonic())))
    finally:
        try:setattr(s,f'tx_hardwaregain_chan{channel}',-89.75)
        finally:s.tx_destroy_buffer()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('iq');p.add_argument('--uri',default='ip:192.168.50.10');p.add_argument('--rate',type=int);p.add_argument('--center',type=int);p.add_argument('--seconds',type=float,required=True);p.add_argument('--gain',type=float,default=-60);p.add_argument('--channel',type=int,choices=[0,1],default=0);p.add_argument('--shielded-lab',action='store_true',required=True);a=p.parse_args()
    path=Path(a.iq);side=Path(str(path)+'.json');meta=json.loads(side.read_text()) if side.exists() else {};rate=a.rate or meta.get('sample_rate');center=a.center or meta.get('center_hz')
    if not rate or not center:p.error('Provide --rate and --center or a matching IQ sidecar')
    if path.stat().st_size%8 or path.stat().st_size>120000000:p.error('Invalid or oversized CF32 file')
    def stop(signum,frame):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    print(f'Conducted lab TX: {center} Hz, {rate} S/s, {a.gain} dB, {a.seconds} seconds',flush=True)
    try:transmit(np.fromfile(path,dtype='<c8'),rate,center,a.seconds,a.gain,a.uri,a.channel)
    except KeyboardInterrupt:print('TX interrupted; cleanup requested',flush=True)
if __name__=='__main__':main()
