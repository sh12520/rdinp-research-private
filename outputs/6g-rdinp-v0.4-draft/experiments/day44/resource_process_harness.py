from __future__ import annotations
import json,socket,subprocess,sys,time,urllib.error,urllib.request
from pathlib import Path
class RpcError(RuntimeError):
 def __init__(self,code):super().__init__(code);self.code=code
def request(url,payload=None,timeout=1):
 try:
  data=None if payload is None else json.dumps(payload).encode();req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json"});
  with urllib.request.urlopen(req,timeout=timeout) as r:return json.loads(r.read())
 except urllib.error.HTTPError as e:raise RpcError(json.loads(e.read()).get("error",{}).get("code","RPC_HTTP_ERROR")) from e
 except (urllib.error.URLError,TimeoutError,ConnectionError,OSError) as e:raise RpcError("RESOURCE_AGENT_UNAVAILABLE") from e
class ResourceHarness:
 def __init__(self,directory):self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True);self.ports={p:self.free_port() for p in ("radio.tx","agent.buffer")};self.processes={};self.handles={}
 @staticmethod
 def free_port():
  with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
 def url(self,p):return f"http://127.0.0.1:{self.ports[p]}"
 def start(self,p):
  self.stop(p);ready=self.directory/f"{p}.ready";ready.unlink(missing_ok=True);out=(self.directory/f"{p}.out.log").open("ab");err=(self.directory/f"{p}.err.log").open("ab");flags=subprocess.CREATE_NO_WINDOW if sys.platform=="win32" else 0;proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name("resource_agent_server.py")),"--participant-id",p,"--db",str(self.directory/f"{p}.sqlite"),"--port",str(self.ports[p]),"--ready",str(ready)],stdout=out,stderr=err,creationflags=flags);self.processes[p]=proc;self.handles[p]=(out,err);end=time.monotonic()+5
  while time.monotonic()<end:
   if proc.poll() is not None:raise RuntimeError(f"{p} startup failed")
   if ready.exists():
    try:request(self.url(p)+"/health",timeout=.2);return
    except RpcError:pass
   time.sleep(.02)
  raise TimeoutError(p)
 def stop(self,p):
  proc=self.processes.get(p)
  if proc and proc.poll() is None:
   proc.terminate()
   try:proc.wait(2)
   except subprocess.TimeoutExpired:proc.kill();proc.wait(2)
  for h in self.handles.pop(p,()):h.close()
 def start_all(self):
  for p in self.ports:self.start(p)
 def post(self,p,m):return request(self.url(p)+"/event",m)
 def get(self,p,tx):return request(self.url(p)+f"/transactions/{tx}")
 def config(self,path):path.write_text(json.dumps({"endpoints":{p:self.url(p) for p in self.ports}},indent=2))
 def close(self):
  for p in self.ports:self.stop(p)
