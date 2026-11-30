import unittest,sqlite3,json,tempfile,urllib.request
from unittest.mock import Mock
import numpy as np
import replay,physical,lab_tx
from receiver import State,serve
class ReplayTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.db.execute('create table groups(ts real,frequency integer,payload text)')
  for t,raw in [(1,'A123 3410 0000 CD46'),(2,'A123 8408 5865 1234'),(3,'A123 8408 5865 1234'),(4,'A123 2800 A123 5445')]:self.db.execute('insert into groups values(?,?,?)',(t,95700000,json.dumps({'raw_data':raw,'pi':'0xA123'})))
 def tearDown(self):self.db.close()
 def test_filters(self):
  c=replay.capture(self.db,{'event':['101'],'aid':['CD46'],'dedup':['1']});self.assertEqual(len(c['records']),1);self.assertTrue(c['records'][0]['alert_candidate']);self.assertEqual(c['records'][0]['id'],3)
  self.assertEqual(len(replay.capture(self.db,{'groups':['2B']})['records']),1)
 def test_edits(self):
  p=replay.project(replay.capture(self.db,{}));n=replay.manipulate(p,101,500,0xB123);self.assertEqual(p['groups'][1]['words'][2]&2047,101);self.assertEqual(n['groups'][1]['words'][2]&2047,500);self.assertEqual(n['groups'][-1]['words'][2],0xB123)
 def test_text_edit(self):
  p={'schema':replay.SCHEMA,'groups':[{'words':[0xA123,0x0400,0,0]},{'words':[0xA123,0x2000,0,0]},{'words':[0xA123,0x2800,0xA123,0]}],'operations':[]}
  n=replay.manipulate(p,ps='TEST',rt='ABCD');self.assertEqual(n['groups'][0]['words'][3],0x5445);self.assertEqual(n['groups'][1]['words'][2:], [0x4142,0x4344]);self.assertEqual(n['groups'][2]['words'][2:], [0xA123,0x4142])
 def test_crc(self):
  p=replay.project(replay.capture(self.db,{}));bits=''.join(replay.group_bits(w) for w in replay.load_project(p));self.assertTrue(all(f['valid'] for f in replay.decode_bits(bits)));bad=('1' if bits[0]=='0' else '0')+bits[1:];self.assertFalse(replay.decode_bits(bad)[0]['valid'])
 def test_waveform(self):
  p=replay.project(replay.capture(self.db,{}));w=replay.load_project(p);m=replay.waveform(w,228000,1.5);x=replay.fm(m,228000);self.assertTrue(np.allclose(abs(x),1));r=physical.recover(np.angle(x[1:]*np.conj(x[:-1]))*228000/(2*np.pi*75000),228000);self.assertGreater(r['valid_groups'],5);self.assertTrue(any(f['words']==w[1] for f in r['frames']))
 def test_tx_cleanup(self):
  s=Mock();s.sample_rate=600000;lab_tx.transmit(np.ones(100,dtype=np.complex64),600000,95700000,.001,device=s);self.assertEqual(s.tx_destroy_buffer.call_count,2);self.assertEqual(s.tx_hardwaregain_chan0,-89.75);s.tx.assert_called_once()
  s.tx.side_effect=RuntimeError('mock failure');self.assertRaises(RuntimeError,lab_tx.transmit,np.ones(100),600000,95700000,.001,device=s);self.assertEqual(s.tx_hardwaregain_chan0,-89.75);self.assertEqual(s.tx_destroy_buffer.call_count,4)
 def test_http(self):
  st=State([],':memory:');st.event(95700000,{'raw_data':'A123 0400 E000 5445','pi':'0xA123'});server=serve(st,0,'127.0.0.1');base=f'http://127.0.0.1:{server.server_port}'
  try:
   for path in ('/replay','/replay-ui.js','/download/capture.csv','/download/capture.jsonl','/download/experiment.json','/api/capture?complete=1'):
    with urllib.request.urlopen(base+path) as r:self.assertEqual(r.status,200);self.assertTrue(r.read())
  finally:server.shutdown();server.server_close();st.db.close()
