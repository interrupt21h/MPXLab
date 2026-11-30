import unittest, shutil, subprocess, json, sys, time
from pathlib import Path
import numpy as np
from advanced import FilterBank, inspect_group, metrics, Decoder
from receiver import Channel, State, reader
from fixture import bits,block,remainder,OFFSETS,iq
from catalog import parse_html
class AdvancedTests(unittest.TestCase):
    def test_pfb_equivalence_and_chunks(self):
        fs=3000000; rng=np.random.default_rng(9);x=(rng.normal(size=120003)+1j*rng.normal(size=120003)).astype(np.complex64)*.1
        offsets=[-400000,0,400000]; b=FilterBank(fs,offsets);y=np.concatenate([b.process(z) for z in np.array_split(x,7)],axis=1)
        for i,f in enumerate(offsets):
            c=Channel(fs,f);ref=c.process(x);got=Channel(fs,f).demodulate(y[i]);self.assertLessEqual(np.max(abs(ref.astype(int)-got.astype(int))),3)
    @unittest.skipUnless(Path(__file__).with_name('libpfb.so').exists(),'optional native library not compiled')
    def test_native_equivalence(self):
        rng=np.random.default_rng(3); x=(rng.normal(size=65539)+1j*rng.normal(size=65539)).astype(np.complex64);a=FilterBank(3000000,[-400000,0,400000]);b=FilterBank(3000000,[-400000,0,400000],native=True)
        for z in np.array_split(x,4):np.testing.assert_allclose(a.process(z),b.process(z),atol=1e-6,rtol=1e-5)
    def test_pfb_reject_grid(self):
        with self.assertRaises(ValueError):FilterBank(3000000,[123])
    def test_inspector(self):
        r=inspect_group('A123 2400 ---- 4142');self.assertEqual(r['group'],'2A');self.assertTrue(r['tp']);self.assertIsNone(r['blocks'][2]['value']);self.assertFalse(r['checkwords_available'])
    def test_crc_fixture(self):
        for o in OFFSETS:self.assertEqual(remainder(block(0xA123,o)),o)
    def test_catalog(self):
        self.assertEqual(parse_html('<table><tr><td>115</td><td>test event</td><td>0</td><td>0</td><td>0</td></tr></table>')['115']['description'],'test event')
    def test_metrics_export(self):
        s=State([95700000],':memory:');s.event(95700000,{'raw_data':'A123 2400 4142 4344'});self.assertIn('rds_groups_received{frequency_hz="95700000"} 1',metrics(s));s.db.close()
    def test_decoder_pipe(self):
        s=State([1],':memory:');d=Decoder([sys.executable,'-u','-c','import sys; sys.stdin.buffer.read(8); print(\'{"pi":"0x1234"}\')'],s,1,reader);d.submit(np.zeros(4,dtype='<i2'));d.close();self.assertEqual(s.stations['1']['groups'],1);s.db.close()
    @unittest.skipUnless(shutil.which('redsea'),'Redsea executable unavailable')
    def test_redsea_bits(self):
        r=subprocess.run(['redsea','--input','bits','-R'],input=(bits(0xA123,'TEST ONE')*30+'\n').encode(),capture_output=True,check=True,timeout=20);data=[json.loads(l) for l in r.stdout.splitlines()];self.assertTrue(any(e.get('pi')=='0xA123' for e in data));self.assertTrue(any(e.get('ps')=='TEST ONE' for e in data))
    @unittest.skipUnless(shutil.which('redsea'),'Redsea executable unavailable')
    def test_redsea_rf(self):
        rate=1200000;x=iq(rate,5,-200000,0xA123,'TEST ONE')+iq(rate,5,200000,0xB456,'TEST TWO');b=FilterBank(rate,[-200000,200000]);v=b.process(x)
        for i,pi in enumerate(('0xA123','0xB456')):
            c=Channel(rate,0);m=c.demodulate(v[i]);r=subprocess.run(['redsea','--input','mpx','-r',str(int(c.out_rate))],input=m.tobytes(),capture_output=True,check=True,timeout=30);self.assertTrue(any(json.loads(l).get('pi')==pi for l in r.stdout.splitlines()))
