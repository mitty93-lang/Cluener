import contextlib,http.client,io,json,os,tempfile,threading,unittest,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from sound_b import Board,LocalServer,MCP,load_cues,state_create,state_read,local_call,mcp_stdio,enc,decode
# Non-audio opaque byte sentinel for transport tests only. Never interpreted or played.
OPAQUE=b"TEST_ONLY_OPAQUE_NON_AUDIO_BYTES"
class Fixture(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)
  self.b=Board({"victory":(OPAQUE,1.0),"milestone":(OPAQUE,1.0)})
  self.s=LocalServer(self.b,0);self.thread=threading.Thread(target=self.s.serve_forever,daemon=True);self.thread.start()
  self.addCleanup(self.s.server_close);self.addCleanup(self.s.shutdown)
  self.state=self.path/'state.json';state_create(self.state,self.s.server_port,self.b.token)
 def call(self,method,path,body=None,token=True,header=None):
  c=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=3)
  h={}
  if token:h["X-Cue-Token"]=self.b.token
  if body is not None:h["Content-Type"]="application/json"
  if header:h.update(header)
  try:
   c.request(method,path,body=enc(body) if body is not None else None,headers=h)
   r=c.getresponse();return r.status,r.read(),dict(r.getheaders())
  finally:c.close()
 def test_real_http_scoped_transport(self):
  self.assertEqual(self.call("GET","/",token=False)[0],200)
  self.assertEqual(self.call("GET","/api/cues",token=False)[0],400)
  self.assertEqual(self.call("POST","/api/trigger",{"name":"victory"})[0],400)
  self.assertEqual(self.call("POST","/api/claim",{},header={"Origin":"https://unrelated.invalid"})[0],400)
  self.assertEqual(self.call("GET","/api/cues",header={"Host":"elsewhere.invalid"})[0],400)
  _,body,_=self.call("POST","/api/claim",{});lease=decode(body)["lease"]
  receipt=local_call(self.state,"POST","/api/trigger",{"name":"victory"});self.assertEqual(receipt["name"],"victory");self.assertEqual(receipt["seconds"],1.0);self.assertIn("not confirmed",receipt["status"])
  _,body,_=self.call("GET","/api/events?after=0",header={"X-Cue-Lease":lease});self.assertEqual(decode(body)["events"],[{"id":1,"name":"victory"}])
  self.assertEqual(self.call("GET","/api/audio/victory",header={"X-Cue-Lease":lease})[1],OPAQUE)
  self.assertEqual(self.call("GET","/api/audio/victory")[0],400)
  self.assertEqual(self.call("GET","/api/audio/../state.json",header={"X-Cue-Lease":lease})[0],400)
  self.assertEqual(self.call("GET","/api/audio/unknown",header={"X-Cue-Lease":lease})[0],400)
  n=decode(self.call("POST","/api/claim",{})[1]);self.assertEqual(n["after"],1);self.assertNotEqual(n["lease"],lease)
  self.assertEqual(self.call("GET","/api/events?after=1",header={"X-Cue-Lease":lease})[0],400)
  self.call("POST","/api/release",{},header={"X-Cue-Lease":n["lease"]})
  self.assertEqual(self.call("POST","/api/trigger",{"name":"victory"})[0],400)
 def test_mcp_real_stdio_frames(self):
  messages=[
   {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}},
   {"jsonrpc":"2.0","method":"notifications/initialized"},
   {"jsonrpc":"2.0","id":2,"method":"tools/list"},
   {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"list_cues","arguments":{}}},
   {"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"trigger_cue","arguments":{"name":"victory"}}},
   {"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"trigger_cue","arguments":{"name":"victory","path":"/tmp/x"}}},
  ]
  self.b.claim();out=io.BytesIO();mcp_stdio(self.state,io.BytesIO(b"".join(enc(v)+b"\n" for v in messages)),out)
  result=[decode(x) for x in out.getvalue().splitlines()]
  self.assertEqual([x["id"] for x in result],[1,2,3,4,5])
  self.assertEqual(result[0]["result"]["protocolVersion"],"2025-11-25")
  self.assertEqual(len(result[1]["result"]["tools"]),2)
  self.assertFalse(result[3]["result"]["isError"]);receipt=decode(result[3]["result"]["content"][0]["text"]);self.assertEqual(receipt["seconds"],1.0);self.assertTrue(receipt["queued"])
  self.assertEqual(result[4]["error"]["code"],-32602)
  self.assertEqual(self.b.seq,1)
  out=io.BytesIO();mcp_stdio(self.state,io.BytesIO(b"x"*65537),out);self.assertEqual(decode(out.getvalue())["error"]["code"],-32700)
 def test_stdio_child_process(self):
  self.b.claim()
  frames=[{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","clientInfo":{"name":"test","version":"1"},"capabilities":{}}},{"jsonrpc":"2.0","method":"notifications/initialized"},{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"trigger_cue","arguments":{"name":"milestone"}}}]
  r=subprocess.run([sys.executable,"-B",str(Path(__file__).with_name("sound_b.py")),"mcp","--state",str(self.state)],input=b"".join(enc(x)+b"\n" for x in frames),capture_output=True,timeout=8)
  self.assertEqual(r.returncode,0);lines=[decode(x) for x in r.stdout.splitlines()];self.assertEqual([x["id"] for x in lines],[1,2]);self.assertFalse(lines[-1]["result"]["isError"]);self.assertNotIn(b"Adam Joseph Rivers",r.stdout);self.assertIn(b"Adam Joseph Rivers",r.stderr)
 def test_strict_utf8_stdio_child_process(self):
  init={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","clientInfo":{"name":"test","version":"1"},"capabilities":{}}}
  cmd=[sys.executable,"-B",str(Path(__file__).with_name("sound_b.py")),"mcp","--state",str(self.state)]
  for encoding in ("utf-16-be","utf-16-le","utf-32-be","utf-32-le","utf-16","utf-32","utf-8-sig"):
   with self.subTest(encoding=encoding):
    bad=json.dumps(init).encode(encoding)+b"\n"
    r=subprocess.run(cmd,input=bad+enc(init)+b"\n",capture_output=True,timeout=8)
    self.assertEqual(r.returncode,0);lines=[decode(x) for x in r.stdout.splitlines()]
    self.assertEqual(len(lines),2);self.assertEqual(lines[0]["error"]["code"],-32700);self.assertIsNone(lines[0]["id"])
    self.assertEqual(lines[1]["id"],1);self.assertEqual(lines[1]["result"]["protocolVersion"],"2025-11-25")
  self.assertEqual(self.b.seq,0)
  for raw in (b'{"value":"\xff"}',b'\xef\xbb\xbf{}'):
   with self.assertRaises(ValueError):decode(raw)
  self.assertEqual(decode('{"value":"é"}'.encode("utf-8")),{"value":"é"})
 def test_strict_utf8_http_config_state(self):
  audio=self.path/"audio";audio.mkdir();c=self.path/"cues.json"
  for encoding in ("utf-16-be","utf-32-be"):
   with self.subTest(encoding=encoding):
    c.write_bytes(json.dumps({"cues":[]}).encode(encoding))
    with self.assertRaises(ValueError):load_cues(c,audio)
    c.write_bytes(json.dumps({"port":self.s.server_port,"token":self.b.token}).encode(encoding));c.chmod(0o600)
    with self.assertRaises(ValueError):state_read(c)
    con=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=3)
    try:
     con.request("POST","/api/claim",body="{}".encode(encoding),headers={"X-Cue-Token":self.b.token,"Content-Type":"application/json"})
     response=con.getresponse();self.assertEqual(response.status,400);response.read()
    finally:con.close()
 def test_state_and_queue(self):
  self.assertEqual(state_read(self.state)["port"],self.s.server_port)
  with self.assertRaises(FileExistsError):state_create(self.state,1111,"0"*64)
  if os.name=="posix":
   self.state.chmod(0o644)
   with self.assertRaises(ValueError):state_read(self.state)
  l=self.b.claim()["lease"]
  for i in range(4):self.b.trigger("victory")
  with self.assertRaises(ValueError):self.b.trigger("victory")
  self.assertEqual(self.b.poll(l,0)["after"],4)
  for i in range(5,40):
   with self.b.lock:self.b.seq=i;self.b.events.append({"id":i,"name":"victory"})
  self.assertTrue(self.b.poll(l,0)["missed"])
  self.b.lease_until=0
  with self.assertRaises(ValueError):self.b.trigger("victory")
 def test_duplicate_headers_and_chunked(self):
  c=http.client.HTTPConnection("127.0.0.1",self.s.server_port,timeout=3)
  try:
   c.putrequest("GET","/api/cues")
   c.putheader("X-Cue-Token",self.b.token);c.putheader("X-Cue-Token",self.b.token);c.endheaders();r=c.getresponse();self.assertEqual(r.status,400);r.read()
  finally:c.close()
 def test_config_rejections_no_audio_fixture(self):
  audio=self.path/'audio';audio.mkdir();c=self.path/'cues.json'
  c.write_bytes(enc({'cues':[{'name':'victory','file':'../external.wav'}]}))
  with self.assertRaises(ValueError):load_cues(c,audio)
  c.write_bytes(enc({'cues':[{'name':'victory','file':'take.wav'}]}));(audio/'take.wav').write_bytes(OPAQUE)
  with self.assertRaises(ValueError):load_cues(c,audio)
  # Mock metadata reader, not playable PCM; exercises bound checks and raw byte retention.
  class MockWave:
   def __enter__(self):return self
   def __exit__(self,*a):pass
   def getnchannels(self):return 1
   def getsampwidth(self):return 2
   def getframerate(self):return 8000
   def getnframes(self):return 1
   def getcomptype(self):return "NONE"
   def readframes(self,n):return b"xx"
  with patch("sound_b.wave.open",return_value=MockWave()):self.assertEqual(load_cues(c,audio)["victory"][0],OPAQUE)
  c.write_bytes(enc({'cues':[{'name':'victory','file':'link.wav'}]}));(audio/'link.wav').symlink_to(audio/'take.wav')
  with self.assertRaises(ValueError):load_cues(c,audio)
if __name__=="__main__":unittest.main()
