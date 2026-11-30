import unittest,sqlite3,time,json
from traffic import check,inventory,export_csv,report
from public_feed import ingest,activity
class TrafficTests(unittest.TestCase):
 def test_oda(self):
  a={'pi':'0xA123','group':'3A','raw_data':'A123 3010 0000 CD46'}; b={'pi':'0xA123','group':'8A','raw_data':'A123 8000 1234 5678'}
  r=inventory([(1,95700000,a),(2,95700000,b),(3,96100000,b),(400,95700000,b)])
  self.assertEqual(r['stations'][0]['payloads'],1);self.assertEqual(r['stations'][1]['unclassified_8a'],1);self.assertEqual(r['records'][0]['classification'],'alert_c_announcement')
  self.assertIn('alert_c_payload',export_csv(r['records']))
 def test_checks(self):
  self.assertIn('version_b_pi_mismatch',check({'raw_data':'A123 0800 B123 0000'})['issues'])
  self.assertIn('group_mismatch',check({'raw_data':'A123 8000 0000 0000','group':'0A'})['issues'])
 def test_feed(self):
  with sqlite3.connect(':memory:') as db:
   db.execute('CREATE TABLE groups(ts REAL,frequency INTEGER,payload TEXT)'); now=time.time();db.execute('INSERT INTO groups VALUES(?,?,?)',(now,1,json.dumps({'tmc':{'message':{'event_codes':[1]}}})))
   ingest(db,{'type':'FeatureCollection','features':[]},'test',now);r=activity(db);self.assertEqual(r['bins'][-1]['public_counts']['test'],0);self.assertEqual(r['bins'][-1]['broadcast_messages'],1)
