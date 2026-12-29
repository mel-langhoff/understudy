"""Read the current prompt's ComfyUI events. History remains authoritative."""
from threading import Thread
from queue import SimpleQueue,Empty

class Update(str):
    def __new__(cls,text,percent):
        msg=super().__new__(cls,text)
        msg.percent=percent
        return msg

class Meter:
    def __init__(self,emit,extra=False):
        self.emit=emit
        self.end=67 if extra else 88
        self.current=0
    def send(self,text,n):
        self.current=max(self.current,min(99,int(n)))
        self.emit(str(text),self.current,100)
    def main(self,msg):
        stages={'Checking':2,'Locating':5,'Removing':8,'Portrait crop':11,'Finding':8,'Framing':11,'Uploading':13,
                'Artwork saved':100}
        n=getattr(msg,'percent',next((v for k,v in stages.items() if msg.startswith(k)),1))
        self.send(msg,round(n*self.end/100))
    def faces(self,msg,n=0,total=0):
        self.send(msg,self.end+1+(round(4*n/total) if total else 0))
    def extra(self,msg,n=0,total=0):
        self.send('Face refinement · '+str(msg),73+round(20*n/total) if total else 73)

class Live:
    def __init__(self,client,emit):
        self.emit=emit;self.ws=None;self.thread=None;self.events=SimpleQueue()
        self.last=0;self.pid=None
        try:
            from ...director8.klein_core import WebSocket
            self.ws=WebSocket(client.port,client.id)
        except Exception:
            self.close()
    def start(self,pid):
        self.pid=str(pid)
        self.push('Submitted · waiting for ComfyUI' if self.ws else 'Submitted · live steps unavailable, checking history',18)
        if self.ws:
            self.thread=Thread(target=self.read,daemon=True)
            self.thread.start()
    def read(self):
        try:
            for msg in self.ws.messages():
                if isinstance(msg,dict) and msg.get('type') in ('progress','executing','execution_start','execution_success'):
                    self.events.put(msg)
        except Exception:pass
        finally:self.events.put(None)
    def push(self,text,p):
        if p>=self.last:
            self.last=p;self.emit(Update(text,p))
    def drain(self):
        while True:
            try:msg=self.events.get_nowait()
            except Empty:return
            if msg is None:
                if self.last<93:self.push('Live steps disconnected · checking history',self.last)
                continue
            d=msg.get('data')
            if not isinstance(d,dict) or str(d.get('prompt_id'))!=self.pid:continue
            event=msg['type'];node=str(d.get('node'))
            if event=='progress' and node=='14':
                n,m=d.get('value'),d.get('max')
                if type(n)!=int or type(m)!=int or not 0<=n<=m or m<=0:continue
                self.push(f'Drawing · step {n} of {m} ({100*n//m}%)',28+64*n//m)
            elif event=='execution_start':self.push('ComfyUI started',19)
            elif event=='executing':
                stages={'59':('Loading model',20),'60':('Loading Icon style',21),
                    '2':('Preparing text encoder',22),'4':('Encoding directions',23),
                    '62':('Encoding starting image',24),'17':('Encoding references',26),
                    '14':('Starting sampler',28),'8':('Decoding artwork',93),'16':('Saving artwork',95)}
                if node in stages:self.push(*stages[node])
            elif event=='execution_success':self.push('Retrieving artwork',96)
    def close(self):
        if self.ws:
            try:self.ws.close()
            except Exception:pass
        if self.thread and self.thread.is_alive():self.thread.join(.5)
