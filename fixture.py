"""Deterministic classic RDS group/bit and synthetic RF fixture generator."""
import argparse
import numpy as np
OFFSETS=(0x0FC,0x198,0x168,0x1B4)
def remainder(v):
    for i in range(v.bit_length()-1,9,-1):
        if v&(1<<i):v^=0x5B9<<(i-10)
    return v

def block(word,offset):return (word<<10)|(remainder(word<<10)^offset)
def groups(pi,ps):
    ps=ps.ljust(8)[:8].encode('ascii')
    return [(pi,0x0400|i,0xE000,int.from_bytes(ps[2*i:2*i+2],'big')) for i in range(4)]
def bits(pi,ps):return ''.join(format(block(w,o),'026b') for g in groups(pi,ps) for w,o in zip(g,OFFSETS))
def iq(rate,seconds,offset,pi,ps):
    n=int(rate*seconds); t=np.arange(n)/rate; b=np.array(list(map(int,bits(pi,ps))),dtype=np.int8); diff=np.cumsum(np.resize(b,int(seconds*1187.5)+2))%2
    pos=t*1187.5; symbol=1-2*diff[pos.astype(int)]; wave=symbol*np.sin(2*np.pi*pos)
    m=.10*np.sin(2*np.pi*19000*t)+.04*wave*np.cos(2*np.pi*57000*t)+.08*np.sin(2*np.pi*1000*t)
    return (.4*np.exp(1j*(2*np.pi*offset*t+2*np.pi*75000/rate*np.cumsum(m)))).astype(np.complex64)
def main():
    p=argparse.ArgumentParser();p.add_argument('output');p.add_argument('--rate',type=int,default=3000000);p.add_argument('--seconds',type=float,default=5);p.add_argument('--format',choices=['bits','iq'],default='iq');a=p.parse_args()
    if a.format=='bits':open(a.output,'w').write(bits(0xA123,'TEST ONE')*30+'\n')
    else:
        # Generate in one block to maintain modulation continuity; memory scales with duration.
        x=iq(a.rate,a.seconds,-400000,0xA123,'TEST ONE');x+=iq(a.rate,a.seconds,400000,0xB456,'TEST TWO');x.astype('<c8').tofile(a.output)
if __name__=='__main__':main()
