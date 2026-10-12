"""Windows-safe process lifecycle and JSON/HTTP client for Day43."""

from __future__ import annotations

import json,socket,subprocess,sys,time,urllib.error,urllib.request
from pathlib import Path

class RpcError(RuntimeError):
 def __init__(self,code):super().__init__(code);self.code=code
def request(url,payload=None,timeout=1.0):
 data=None if payload is None else json.dumps(payload).encode();req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json"})
 try:
  with urllib.request.urlopen(req,timeout=timeout) as r:return json.loads(r.read())
 except urllib.error.HTTPError as e:
  body=json.loads(e.read());raise RpcError(body.get("error",{}).get("code","RPC_HTTP_ERROR")) from e
 except (urllib.error.URLError,TimeoutError,ConnectionError,OSError) as e:raise RpcError("AGENT_UNAVAILABLE") from e

class AgentHarness:
 def __init__(self,directory):
  self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True);self.ports={r:self.free_port() for r in ("INITIATOR","RESPONDER")};self.processes={};self.handles={};self.offsets={"INITIATOR":-1,"RESPONDER":1}
 @staticmethod
 def free_port():
  with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
 def url(self,role):return f"http://127.0.0.1:{self.ports[role]}"
 def start(self,role,offset=None):
  self.stop(role);offset=self.offsets[role] if offset is None else offset;self.offsets[role]=offset;ready=self.directory/f"{role.lower()}.ready";ready.unlink(missing_ok=True);out=(self.directory/f"{role.lower()}.stdout.log").open("ab");err=(self.directory/f"{role.lower()}.stderr.log").open("ab");flags=subprocess.CREATE_NO_WINDOW if sys.platform=="win32" else 0
  proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name("agent_rpc_server.py")),"--role",role,"--db",str(self.directory/f"{role.lower()}.sqlite"),"--port",str(self.ports[role]),"--ready",str(ready),"--clock-offset-ms",str(offset)],stdout=out,stderr=err,creationflags=flags);self.processes[role]=proc;self.handles[role]=(out,err);end=time.monotonic()+5
  while time.monotonic()<end:
   if proc.poll() is not None:raise RuntimeError(f"{role} failed startup")
   if ready.exists():
    try:request(self.url(role)+"/health",timeout=.2);return
    except RpcError:pass
   time.sleep(.02)
  raise TimeoutError(role)
 def stop(self,role):
  p=self.processes.get(role)
  if p and p.poll() is None:
   p.terminate()
   try:p.wait(2)
   except subprocess.TimeoutExpired:p.kill();p.wait(2)
  for h in self.handles.pop(role,()):h.close()
 def start_all(self):self.start("INITIATOR");self.start("RESPONDER")
 def restart(self,role,offset=None):self.start(role,offset)
 def post(self,role,message,timeout=1):return request(self.url(role)+"/event",message,timeout)
 def get(self,role,nid):return request(self.url(role)+f"/negotiations/{nid}")
 def close(self):self.stop("INITIATOR");self.stop("RESPONDER")
