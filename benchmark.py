import argparse,time,json
from pathlib import Path
import numpy as np
from advanced import FilterBank
from receiver import Channel,candidates

def main():
    p=argparse.ArgumentParser();p.add_argument('--rate',type=int,default=3000000);p.add_argument('--blocks',type=int,default=20);p.add_argument('--buffer',type=int,default=65536);a=p.parse_args()
    fs=a.rate;center=98000000;offsets=[f-center for f in candidates(center,fs)];rng=np.random.default_rng(3);x=(rng.normal(size=a.buffer)+1j*rng.normal(size=a.buffer)).astype(np.complex64)*.1
    results={}
    for mode in ['ddc','pfb']+(['native'] if Path(__file__).with_name('libpfb.so').exists() else []):
        channels=[Channel(fs,f) for f in offsets];bank=FilterBank(fs,offsets,native=mode=='native') if mode!='ddc' else None
        t=time.perf_counter()
        for _ in range(a.blocks):
            if bank:
                y=bank.process(x)
                for c,v in zip(channels,y):c.demodulate(v,False)
            else:
                for c in channels:c.process(x,False)
        elapsed=time.perf_counter()-t;results[mode]={'samples_per_second':round(a.blocks*len(x)/elapsed),'realtime_factor':a.blocks*len(x)/elapsed/fs}
    print(json.dumps({'rate':fs,'channels':len(offsets),'results':results,'scope':'channelization and FM discrimination only; excludes radio, decoding, diagnostics, archive'},indent=2))
if __name__=='__main__':main()
