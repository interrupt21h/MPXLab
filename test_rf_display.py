import unittest, json, urllib.request
import numpy as np
from rf_display import Spectrum, HEADER, VERSION
from receiver import State, serve
class RFDisplayTest(unittest.TestCase):
    def test_tone(self):
        s=Spectrum(); n=8192; x=.5*np.exp(2j*np.pi*100*np.arange(n)/n); s.update(x,95700000,3000000)
        magic,seq,ts,center,rate,bins=HEADER.unpack_from(s.frame); self.assertEqual((magic,seq,center,rate,bins),(b'RFV1',1,95700000,3000000,n)); p=np.frombuffer(s.frame,dtype='<f4',offset=HEADER.size); self.assertEqual(np.argmax(p),n//2+100); self.assertAlmostEqual(float(p.max()),-6.0206,places=3); s.clear(); self.assertIsNone(s.frame)
    def test_http(self):
        s=State([],':memory:'); server=serve(s,0,'127.0.0.1'); base='http://127.0.0.1:'+str(server.server_port)
        try:
            with urllib.request.urlopen(base+'/api/spectrum') as r:self.assertEqual(r.status,204)
            s.rf_display.update(np.ones(4096),95700000,3000000)
            with urllib.request.urlopen(base+'/api/spectrum') as r:self.assertEqual(r.read(),s.rf_display.frame)
            with urllib.request.urlopen(base+'/api/version') as r:self.assertEqual(json.load(r)['version'],VERSION)
            with urllib.request.urlopen(base+'/api/state') as r:self.assertEqual(json.load(r)['version'],VERSION)
            with urllib.request.urlopen(base+'/rf_engine.js') as r:self.assertIn(b'webgl',r.read())
        finally:server.shutdown();server.server_close();s.db.close()
