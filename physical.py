"""Offline reference RDS demodulator for clean or moderately noisy MPX captures.
Not a streaming PLL; timing/carrier are assumed approximately constant per capture.
"""
import argparse,json
from pathlib import Path
import numpy as np
from scipy import signal
from replay import decode_bits
from fixture import remainder

def recover(m,rate):
    m=np.asarray(m,dtype=float)
    if len(m)<rate/4 or rate<150000:raise ValueError('Need at least 250 ms of MPX at >=150 kSPS')
    if len(m)>15_000_000:raise ValueError('Capture too large')
    t=np.arange(len(m))/rate
    # 24 samples per symbol at 28.5 kHz; complex downconversion retains unknown carrier phase.
    from fractions import Fraction
    ratio=Fraction(28500,rate);bb=signal.resample_poly(m*np.exp(-2j*np.pi*57000*t),ratio.numerator,ratio.denominator)
    template=np.sin(2*np.pi*np.arange(24)/24)
    best=None
    for timing in range(24):
        n=(len(bb)-timing)//24
        sym=bb[timing:timing+n*24].reshape(-1,24)@template
        score=float(np.mean(abs(sym)**2))
        if best is None or score>best[0]:best=(score,timing,sym)
    _,timing,sym=best;phase=np.angle(np.mean(sym**2))/2;rot=sym*np.exp(-1j*phase);hard=(rot.real<0).astype(np.int8);bits=hard[1:]^hard[:-1]
    # Search for valid A block then validate all four offsets; allow independent resync.
    text=''.join(map(str,bits));frames=[];i=0
    while i+104<=len(text):
        if remainder(int(text[i:i+26],2))==0xfc:
            f=decode_bits(text[i:i+104])[0]
            if f['valid']:
                f['bit_offset']=i;frames.append(f);i+=104;continue
        i+=1
    scale=max(float(np.median(abs(rot))),1e-12);eye=bb[timing:timing+(len(bb)-timing)//24*24].reshape(-1,24)*np.exp(-1j*phase)
    return {'rate':rate,'timing_sample':timing,'carrier_phase_rad':float(phase),'symbol_count':len(sym),'valid_groups':len(frames),'frames':frames,'constellation':[[float(v.real/scale),float(v.imag/scale)] for v in rot[:1000]],'eye':(eye[:64].real/max(float(np.max(abs(eye[:64]))),1e-12)).tolist(),'method':'offline fixed-frequency matched filter; exact CRC only'}

def main():
    p=argparse.ArgumentParser();p.add_argument('iq');p.add_argument('--rate',type=int,required=True);p.add_argument('--output',default='physical-report.json');a=p.parse_args();x=np.fromfile(a.iq,dtype='<c8');m=np.angle(x[1:]*np.conj(x[:-1]))*a.rate/(2*np.pi*75000);Path(a.output).write_text(json.dumps(recover(m,a.rate),indent=2))
if __name__=='__main__':main()
