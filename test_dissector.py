import unittest
from dissector import dissect,analyze

def event(b,c,d,a=0xA123):return {'raw_data':f'{a:04X} {b:04X} {c:04X} {d:04X}'}
class DissectorTests(unittest.TestCase):
 def test_clock(self):
  mjd=60310; e=event(0x4000|(mjd>>15),(mjd&32767)<<1,12<<12|34<<6|32|10); v=dissect(e)['decoded'];self.assertEqual(v['utc'],'2024-01-01T12:34:00+00:00');self.assertEqual(v['local'],'2024-01-01T07:34:00-05:00')
 def test_assembly(self):
  rows=[(i,95700000,event(i,0, int.from_bytes(v,'big'))) for i,v in enumerate([b'TE',b'ST',b' F',b'M '])];s=analyze(rows)['stations'][0];self.assertTrue(s['ps_complete']);self.assertEqual(''.join(s['ps_segments']),'TEST FM ')
 def test_rt_reset(self):
  rows=[(1,1,event(0x2000,0x4142,0x4344)),(2,1,event(0x2011,0x4546,0x470D))];s=analyze(rows)['stations'][0];self.assertFalse(s['rt_complete']);self.assertEqual(s['rt_prefix'],'')
 def test_rt_end(self):
  s=analyze([(1,1,event(0x2000,0x4849,0x0D20))])['stations'][0];self.assertTrue(s['rt_complete']);self.assertEqual(s['rt_prefix'],'HI')
 def test_reject(self):
  self.assertFalse(dissect({**event(0,0,0),'group':'2A'})['decoded'])
 def test_oda(self):
  p=analyze([(1,1,event(0x3010,0,0xCD46)),(2,1,event(0x8000,0,0))])['packets'];self.assertEqual(p[0]['analysis']['application'],'0xCD46')
 def test_gap(self):
  s=analyze([(1,1,event(0,0,0x4142)),(200,1,event(1,0,0x4344))])['stations'][0];self.assertIsNone(s['ps_segments'][0])
 def test_alert_c(self):
  p=analyze([(1,1,event(0x3010,0,0xCD46)),(2,1,event(0x800B,0x4000|3<<11|101,0x1234))])['packets'][0]['analysis']; m=p['decoded']['alert_c'];self.assertEqual((m['event_code'],m['extent'],m['location_word']),(101,3,0x1234));self.assertEqual(m['kind'],'single_group_candidate');self.assertNotIn('alert_c',dissect(event(0x800B,101,0x1234))['decoded'])
 def test_http(self):
  import urllib.request,json
  from receiver import State,serve
  s=State([],':memory:'); server=serve(s,0,'127.0.0.1'); base=f'http://127.0.0.1:{server.server_port}'
  try:
   s.event(95700000,event(0,0,0x4142)); s.event(96100000,event(0,0,0x4344));
   with urllib.request.urlopen(base+'/api/inspect?frequency=95700000') as r: self.assertEqual(len(json.load(r)['packets']),1)
   with urllib.request.urlopen(base+'/download/inspect.json') as r: self.assertIn('attachment',r.headers['Content-Disposition']);self.assertEqual(len(json.load(r)['packets']),2)
   with urllib.request.urlopen(base+'/inspector') as r: self.assertIn(b'Packet workbench',r.read())
  finally: server.shutdown(); server.server_close(); s.db.close()
