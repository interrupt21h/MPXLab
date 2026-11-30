"""GNU Radio complex IQ sink adapter. Requires GNU Radio's Python bindings."""
import subprocess,sys
from pathlib import Path
import numpy as np
from gnuradio import gr
class RDSObservatorySink(gr.sync_block):
    def __init__(self, center=95.7, rate=3000000, port=8080, db='rds.sqlite', scale=1.0, extra_args=()):
        gr.sync_block.__init__(self,name='RDS Observatory IQ sink',in_sig=[np.complex64],out_sig=None)
        self.args=[sys.executable,str(Path(__file__).with_name('receiver.py')),'--iq-file','-','--center',str(center),'--rate',str(int(rate)),'--port',str(port),'--db',db,*extra_args];self.scale=scale;self.proc=None
    def start(self):
        self.proc=subprocess.Popen(self.args,stdin=subprocess.PIPE,bufsize=0);return True
    def work(self,input_items,output_items):
        x=input_items[0];data=memoryview(np.ascontiguousarray(x*self.scale,dtype='<c8')).cast('B')
        try:
            while data:
                n=self.proc.stdin.write(data)
                if not n:return -1
                data=data[n:]
        except (BrokenPipeError,OSError):return -1
        return len(x)
    def stop(self):
        if self.proc:
            try:self.proc.stdin.close()
            except OSError:pass
            try:self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
            self.proc=None
        return True
