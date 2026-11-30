import unittest,tempfile,json,urllib.request,urllib.error
from pathlib import Path
from webcatalog import Catalogs
from receiver import State,serve
from traffic import inventory,enrich
class CatalogTest(unittest.TestCase):
 def test_persistence_validation(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'catalog.json'; c=Catalogs(p); c.install({'events':{'1':{'description':'Test'}}}); before=p.read_bytes()
   with self.assertRaises(ValueError): c.install({'events':{'2048':{'description':'bad'}}})
   self.assertEqual(p.read_bytes(),before); self.assertEqual(Catalogs(p).snapshot()['events']['1']['description'],'Test')
 def test_http(self):
  s=State([],':memory:'); server=serve(s,0,'127.0.0.1'); base=f'http://127.0.0.1:{server.server_port}'
  try:
   data=json.dumps({'events':{'1':{'description':'Test'}}}).encode(); url=base+'/api/catalog/import'
   with self.assertRaises(urllib.error.HTTPError) as err: urllib.request.urlopen(urllib.request.Request(url,data=data))
   self.assertEqual(err.exception.code,403)
   with urllib.request.urlopen(urllib.request.Request(url,data=data,headers={'X-Catalog-Token':s.catalogs.token})) as r: self.assertEqual(r.status,202)
   self.assertIn(b'Test',urllib.request.urlopen(base+'/download/catalog.csv').read())
  finally: server.shutdown(); server.server_close(); s.db.close()
 def test_evidence(self):
  a={'raw_data':'A123 3010 0000 CD46'}; b={'raw_data':'A123 8000 1234 5678','bler':10,'tmc':{'message':{'event_codes':[1]}}}; r=inventory([(1,1,a),(2,1,b),(4,1,b)])
  c=Catalogs(); c.install({'events':{'1':{'description':'Test'}}}); enrich(r,c.snapshot()); s=r['stations'][0]; self.assertEqual(s['payloads'],2); self.assertEqual(s['mean_bler'],10); self.assertEqual(s['group_intervals']['8A']['mean_seconds'],2); self.assertEqual(r['records'][1]['catalog_events'][0]['description'],'Test')
