import argparse,json,unittest,urllib.request,urllib.error
from settings import Settings,FIELDS
from receiver import State,serve

def args():
 return argparse.Namespace(center=95.7,rate=3000000,gain=64,gain2=None,buffer=65536,stations=[95.7],agc=True,discover=False,scan=False,dwell=30,threshold=6,rds=False,no_fec=False,rds2=False,channelizer='auto',full_band=False,dual_rx=False,antenna_mode='best',rf_fps=15,rf_adaptive=False,iq_file=None,record=None,loctable=['/first','/second'],db='test.sqlite',uri='ip:192.168.50.10')
class SettingsTests(unittest.TestCase):
 def test_live(self):
  a=args();s=Settings(a);self.assertEqual(s.apply({'rf_fps':30},s.token),'live');self.assertEqual(a.rf_fps,30);self.assertFalse(s.restart.is_set())
 def test_restart(self):
  a=args();s=Settings(a);self.assertEqual(s.apply({'center':96.1,'stations':[96.1]},s.token),'restart');self.assertEqual(a.center,95.7);self.assertEqual(s.pending['center'],96.1);argv=s.argv();self.assertEqual(argv.count('--loctable'),2);self.assertIn('test.sqlite',argv)
 def test_invalid(self):
  for change in ({'rate':0},{'rate':True},{'gain':float('nan')},{'stations':[107.9]},{'scan':True},{'uri':'bad'},{'antenna_mode':'rx2'}):
   s=Settings(args());self.assertRaises(ValueError,s.apply,change,s.token);self.assertIsNone(s.pending)
 def test_token_and_replay(self):
  a=args();a.iq_file='fixture';s=Settings(a);self.assertRaises(PermissionError,s.apply,{'rf_fps':10},'wrong');self.assertRaises(ValueError,s.apply,{'gain':20},s.token);self.assertEqual(s.apply({'rf_fps':10},s.token),'live')
 def test_http(self):
  state=State([],':memory:');state.settings=Settings(args());server=serve(state,0,'127.0.0.1');base=f'http://127.0.0.1:{server.server_port}'
  try:
   with urllib.request.urlopen(base+'/api/settings') as r: token=json.load(r)['token']
   def post(v,t=token,origin=None):
    h={'X-Settings-Token':t,'Content-Type':'application/json'}
    if origin:h['Origin']=origin
    return urllib.request.urlopen(urllib.request.Request(base+'/api/settings',json.dumps(v).encode(),h))
   with post({'rf_fps':20}) as r:self.assertEqual(json.load(r)['mode'],'live')
   for v,t,o,code in [({'gain':90},token,None,400),({'gain':40},'wrong',None,403),({'gain':40},token,'https://example.com',403)]:
    with self.assertRaises(urllib.error.HTTPError) as e:post(v,t,o)
    self.assertEqual(e.exception.code,code)
   for path in ('/settings','/appearance.js','/palettes.js','/appearance.css','/settings-ui.js'):
    with urllib.request.urlopen(base+path) as r:self.assertEqual(r.status,200)
   with post({'gain':40}) as r:self.assertEqual(json.load(r)['mode'],'restart')
   self.assertTrue(state.settings.restart.wait(1))
  finally:server.shutdown();server.server_close();state.db.close()
