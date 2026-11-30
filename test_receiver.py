import unittest
import numpy as np
from receiver import Channel
class Tests(unittest.TestCase):
    def test_fm_and_chunk_continuity(self):
        fs=3000000; t=np.arange(120003)/fs; x=np.exp(1j*(2*np.pi*400000*t+5*np.sin(2*np.pi*1000*t))).astype(np.complex64)
        a=Channel(fs,400000); b=Channel(fs,400000); whole=a.process(x); split=np.concatenate([b.process(z) for z in np.array_split(x,7)])
        self.assertEqual(len(whole),len(split)); self.assertLess(np.max(abs(whole.astype(int)-split.astype(int))),4)
        expected=16000*5000/75000*np.cos(2*np.pi*1000*np.arange(len(whole))/a.out_rate); self.assertGreater(np.corrcoef(whole[100:],expected[100:])[0,1],.95)
    def test_adjacent_rejection(self):
        fs=3000000;t=np.arange(60000)/fs;x=np.exp(2j*np.pi*400000*t).astype(np.complex64); a=Channel(fs,400000); b=Channel(fs,0); a.process(x); b.process(x);self.assertGreater(a.power-b.power,35)
    def test_two_station_mpx(self):
        fs=3000000; t=np.arange(300000)/fs
        x=np.exp(1j*(2*np.pi*400000*t+0.08*np.sin(2*np.pi*57000*t)))+np.exp(1j*(-2*np.pi*400000*t+0.12*np.sin(2*np.pi*57000*t)))
        for offset in (400000,-400000):
            c=Channel(fs,offset); m=c.process(x.astype(np.complex64))[200:].astype(float)
            spec=abs(np.fft.rfft(m*np.hanning(len(m)))); freq=np.fft.rfftfreq(len(m),1/c.out_rate)
            self.assertLess(abs(freq[np.argmax(spec)]-57000),30)

class ExtendedTests(unittest.TestCase):
    def test_scan_coverage(self):
        from receiver import scan_plan,candidates
        for rate in (600000,3000000,6000000):
            plan=scan_plan(rate)
            self.assertEqual([f for _,fs in plan for f in fs],list(range(87900000,108000000,200000)))
            for c,fs in plan: self.assertTrue(set(fs)<=set(candidates(c,rate)))
    def test_discovery(self):
        from receiver import discover
        rng=np.random.default_rng(8); fs=3000000; t=np.arange(65536)/fs
        x=.01*(rng.normal(size=len(t))+1j*rng.normal(size=len(t)))+.5*np.exp(2j*np.pi*400000*t)
        self.assertEqual([v['frequency'] for v in discover(x,95700000,fs,[95300000,96100000])],[96100000])
    def test_archive(self):
        from receiver import State
        s=State([95700000],':memory:'); s.event(95700000,{'pi':'0x1234','group':'8A','tmc':{'message':{'event_codes':[1]}}});s.event(95700000,{'pi':'0x1234','group':'2A','radiotext':'Example'})
        self.assertEqual(len(s.history({'kind':['tmc']})),1);self.assertEqual(len(s.history({'kind':['text']})),1);self.assertEqual(s.stations['95700000']['group_counts'],{'8A':1,'2A':1});s.db.close()
    def test_metrics(self):
        from receiver import mpx_metrics
        t=np.arange(4096)/300000; x=np.sin(2*np.pi*19000*t)+.1*np.sin(2*np.pi*57000*t)
        m=mpx_metrics(x,300000); self.assertGreater(m['pilot_relative_db'],m['rds_relative_db']);self.assertAlmostEqual(m['rds_relative_db'],-20,delta=2)
if __name__=='__main__': unittest.main()
