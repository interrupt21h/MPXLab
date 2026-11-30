import unittest
import numpy as np
from band import Band,normalize_rx,assign
from rf_display import Spectrum
from receiver import candidates,scan_plan
class BandTests(unittest.TestCase):
 def test_full_band(self):
  self.assertEqual(len(candidates(98000000,24000000)),101)
  s=Spectrum();s.update(np.ones(8192),98000000,24000000);b=Band();b.update(s.frame);d=b.snapshot();self.assertTrue(all(x is not None for x in d['db']));b.update(s.frame);self.assertEqual(b.snapshot()['sequence'],1)
 def test_sweep(self):
  b=Band();s=Spectrum()
  for c,_ in scan_plan(3000000):s.update(np.ones(8192),c,3000000);b.update(s.frame)
  self.assertTrue(all(x is not None for x in b.snapshot()['db']))
 def test_dual(self):
  a,b=normalize_rx([np.ones(32)*2048,np.ones(32)*1024],True);self.assertEqual(a[0],1);self.assertEqual(b[0],.5)
  self.assertEqual(assign([1,2],'split',[{},{}]),{1:0,2:1});self.assertEqual(assign([1,2],'best',[{1:5,2:4},{1:3,2:9}]),{1:0,2:1})
  with self.assertRaises(RuntimeError):normalize_rx(a,True)
