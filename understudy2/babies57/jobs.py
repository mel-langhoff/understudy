"""Backend thread protocol (no Qt dependency)."""
import queue
import threading
import traceback
import time

class Work:
    def __init__(self,task):
        self.task=task;self.events=queue.Queue();self.flag=threading.Event()
        self.thread=None;self.started=None
    def start(self):
        if self.thread is not None:raise RuntimeError("Work already started.")
        self.started=time.monotonic()
        self.thread=threading.Thread(target=self._run,daemon=False)
        self.thread.start()
    def _run(self):
        try:
            result=self.task(lambda *args:self.events.put(("progress",args)),self.flag.is_set)
            self.events.put(("terminal",result,None))
        except BaseException as exc:
            self.events.put(("terminal",None,str(exc)+"\n"+traceback.format_exc()))
    def cancel(self):self.flag.set()
    def join(self):
        if self.thread:self.thread.join()
