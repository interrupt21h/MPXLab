import unittest, socket, time
import numpy as np
from rf_display import Spectrum, HEADER
from rf_stream import encode
from receiver import State, serve
from wsproto import WSConnection, ConnectionType
from wsproto.events import Request, AcceptConnection, BytesMessage, TextMessage
class StreamTest(unittest.TestCase):
    def test_formats(self):
        s=Spectrum(); s.update(np.ones(8192),95700000,3000000)
        for fmt,magic,size in [('f32',b'RFV1',4),('i16',b'RFI2',2),('u8',b'RFU8',1)]:
            b=encode(s.frame,1024,fmt); self.assertEqual(HEADER.unpack_from(b)[0],magic); self.assertEqual(len(b),32+1024*size)
    def test_async(self):
        s=Spectrum(); s.submit(np.ones(8192),95700000,3000000)
        try:
            for _ in range(100):
                if s.frame: break
                time.sleep(.01)
            self.assertIsNotNone(s.frame); s.clear(); self.assertIsNone(s.frame)
        finally:s.close()
    def test_websocket(self):
        s=State([],':memory:'); server=serve(s,0,'127.0.0.1'); s.rf_display.update(np.ones(8192),95700000,3000000)
        try:
            with socket.create_connection(('127.0.0.1',server.server_port),timeout=2) as sock:
                ws=WSConnection(ConnectionType.CLIENT); host=f'127.0.0.1:{server.server_port}'; sock.sendall(ws.send(Request(host=host,target='/api/rf-stream?bins=1024&format=u8')))
                def frame():
                    data=bytearray()
                    while True:
                        ws.receive_data(sock.recv(65536))
                        for e in ws.events():
                            if isinstance(e,BytesMessage):
                                data.extend(e.data)
                                if e.message_finished:return bytes(data)
                self.assertEqual(frame()[:4],b'RFU8'); s.rf_display.update(np.ones(8192),95700000,3000000)
                sock.settimeout(.15)
                with self.assertRaises(socket.timeout):sock.recv(65536)
                sock.settimeout(2);sock.sendall(ws.send(TextMessage(data='ack')));self.assertEqual(HEADER.unpack_from(frame())[1],2)
        finally:s.rf_shutdown=True;server.shutdown();server.server_close();s.db.close()
