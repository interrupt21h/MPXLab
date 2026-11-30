"""Same-origin, bounded-client, latest-frame WebSocket transport."""
import select, threading, time, struct
from urllib.parse import urlsplit, parse_qs
import numpy as np
from rf_display import HEADER

CLIENTS = threading.BoundedSemaphore(8)

def encode(frame, bins, fmt):
    magic,seq,ts,center,rate,n=HEADER.unpack_from(frame)
    p=np.frombuffer(frame,dtype='<f4',offset=HEADER.size)
    if bins<n:
        # Preserve peak energy while reducing evenly spaced bins.
        edges=np.arange(bins)*n//bins
        p=np.maximum.reduceat(p,edges)
    n=len(p)
    if fmt=='u8':
        data=np.rint(np.clip((p+160)*1.5,0,255)).astype('u1'); magic=b'RFU8'
    elif fmt=='i16':
        data=np.rint(np.clip(p*100,-32768,32767)).astype('<i2'); magic=b'RFI2'
    else: data=p.astype('<f4',copy=False); magic=b'RFV1'
    return HEADER.pack(magic,seq,ts,center,rate,n)+data.tobytes()

def stream(handler,state,url):
    try:
        from wsproto import WSConnection, ConnectionType
        from wsproto.events import AcceptConnection, BytesMessage, Ping, CloseConnection, Request, TextMessage
    except ImportError:
        handler.send_error(503,'Install wsproto'); return
    origin=handler.headers.get('Origin')
    if origin and (urlsplit(origin).scheme not in ('http','https') or urlsplit(origin).netloc != handler.headers.get('Host')):
        handler.send_error(403); return
    try:
        q=parse_qs(url.query); fps=int(q.get('fps',['15'])[0]); bins=int(q.get('bins',['8192'])[0]); fmt=q.get('format',['f32'])[0]
        if not 1<=fps<=30 or bins not in (512,1024,2048,4096,8192) or fmt not in ('f32','u8','i16'): raise ValueError()
    except ValueError: handler.send_error(400); return
    if not CLIENTS.acquire(False): handler.send_error(503); return
    handler.close_connection=True
    sock=handler.connection
    try:
        ws=WSConnection(ConnectionType.SERVER)
        ws.initiate_upgrade_connection([(k.lower().encode('ascii'),v.encode('latin1')) for k,v in handler.headers.items()],handler.path)
        if not any(isinstance(e,Request) for e in ws.events()): handler.send_error(400); return
        sock.settimeout(1); sock.sendall(ws.send(AcceptConnection()))
        last=None; next_at=0; heartbeat=time.monotonic(); acknowledged=True; sent_at=heartbeat
        # One outstanding frame per client; ACK after rendering, not reception.
        while not getattr(state,'rf_shutdown',False):
            now=time.monotonic()
            if select.select([sock],[],[],.01)[0]:
                data=sock.recv(4096)
                if not data: break
                ws.receive_data(data)
                for e in ws.events():
                    if isinstance(e,CloseConnection): sock.sendall(ws.send(e.response())); return
                    if isinstance(e,Ping): sock.sendall(ws.send(e.response()))
                    if isinstance(e,TextMessage) and e.message_finished and e.data=='ack': acknowledged=True
            if not acknowledged and now-sent_at>10: break
            frame=(state.rf_second if q.get('rx',['1'])[0]=='2' else state.rf_display).frame
            if acknowledged and frame is not None and frame is not last and now>=next_at:
                sock.sendall(ws.send(BytesMessage(data=encode(frame,bins,fmt))))
                last=frame; next_at=now+1/fps; acknowledged=False; sent_at=now
            if now-heartbeat>20: sock.sendall(ws.send(Ping(payload=b'rf'))); heartbeat=now
    except Exception:
        # A malformed or disconnected client must never affect acquisition.
        return
    finally: CLIENTS.release()
