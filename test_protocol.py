import unittest,tempfile,json,sqlite3
from pathlib import Path
from protocol import Resolver, fields
from advanced import inspect_group
class ProtocolTests(unittest.TestCase):
 def test_fields(self):
  f=fields({'group':'2A','block_inspection':inspect_group('A123 241F 4142 4344')}); self.assertEqual(next(x['value'] for x in f if x['label']=='Segment'),15)
 def test_resolution(self):
  with tempfile.TemporaryDirectory() as d:
   r=Resolver(str(Path(d)/'db'),Path(d)/'maps'); c=r.connect(); c.execute('CREATE TABLE groups(ts REAL,frequency INTEGER,payload TEXT)'); r.init(c)
   for t,e in [(100,{'pi':'0xA123','tmc':{'system_info':{'service_id':7,'encryption_id':3}}}),(101,{'pi':'0xA123','tmc':{'message':{'encrypted_location':42}}})]:c.execute('INSERT INTO groups VALUES(?,?,?)',(t,95700000,json.dumps(e)))
   c.commit(); rev,entries=r.load(); r.step(c,rev,entries); self.assertEqual(r.report()['counts'],{'awaiting_mapping':1})
   m=dict(frequency=95700000,pi='0xA123',service_id=7,encryption_id=3,encrypted_location=42,location_code=99,valid_from=90,valid_until=110,source='synthetic test')
   p=r.directory/'test.json';p.write_text(json.dumps({'mappings':[m]}));rev,entries=r.load();r.step(c,rev,entries);self.assertEqual(r.report()['rows'][0]['result']['location_code'],99)
   p.write_text(json.dumps({'mappings':[m,{**m,'location_code':100}]}));rev,entries=r.load();r.step(c,rev,entries);self.assertEqual(r.report()['counts'],{'conflict':1});c.close()
 def test_scope(self):
  ctx=dict(frequency=1,pi='0xA123',service_id=1,encryption_id=2,encrypted_location=3,time=100);m={**ctx,'valid_from':0,'valid_until':99,'location_code':4};self.assertEqual(Resolver.match(ctx,[m])[0],'awaiting_mapping');self.assertEqual(Resolver.match({**ctx,'service_id':None},[])[0],'missing_context')
