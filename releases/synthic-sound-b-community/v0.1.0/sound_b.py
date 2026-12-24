"""Synthic Sound-B Community: explicit local one-shot audio cues."""
import argparse,collections,contextlib,hashlib,hmac,http.client,http.server,io,json,os,re,secrets,stat,sys,threading,time,wave
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
ROOT=Path(__file__).resolve().parent
CREDIT="Adam Joseph Rivers, CEO & Founder, Synthicsoft Labs LLC | https://github.com/mitty93-lang/NULLIFY"
VERSION="0.1.0"
NAME=re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")
FILE=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\.wav\Z")
TOKEN=re.compile(r"[0-9a-f]{64}\Z")
MAX_AUDIO=8*1024*1024
MAX_TOTAL=32*1024*1024
MAX_LINE=65536
PROTOCOLS=("2025-11-25","2025-06-18","2025-03-26","2024-11-05")
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("duplicate JSON field")
        out[k]=v
    return out
def decode(b):
    if isinstance(b,(bytes,bytearray)):b=b.decode("utf-8",errors="strict")
    return json.loads(b,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("nonfinite JSON")))
def enc(o):return json.dumps(o,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode()
def exact_read(p,cap):
    p=Path(p)
    if p.is_symlink() or not p.is_file():raise ValueError("regular local file required")
    with p.open("rb") as f:b=f.read(cap+1)
    if len(b)>cap:raise ValueError("file exceeds limit")
    return b
def load_cues(config,audio_dir):
    d=Path(audio_dir)
    if d.is_symlink() or not d.is_dir():raise ValueError("explicit regular audio directory required")
    d=d.resolve();doc=decode(exact_read(config,65536))
    if type(doc)is not dict or set(doc)!={"cues"} or type(doc["cues"])is not list or not 1<=len(doc["cues"])<=24:raise ValueError("configure 1–24 cues")
    out={};total=0
    for c in doc["cues"]:
        if type(c)is not dict or set(c)!={"name","file"} or type(c["name"])is not str or not NAME.fullmatch(c["name"]) or c["name"] in out or type(c["file"])is not str or not FILE.fullmatch(c["file"]) or ".." in c["file"]:raise ValueError("invalid or duplicate cue")
        f=d/c["file"]
        if f.is_symlink() or f.resolve().parent!=d:raise ValueError("cue must be inside local audio directory")
        b=exact_read(f,MAX_AUDIO);total+=len(b)
        if total>MAX_TOTAL:raise ValueError("aggregate audio exceeds 32 MiB")
        try:
            with wave.open(io.BytesIO(b),"rb") as w:
                channels,width,rate,frames=w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes()
                if w.getcomptype()!="NONE" or channels not in (1,2) or width not in (1,2,3,4) or not 8000<=rate<=192000 or not 1<=frames<=20*rate or len(w.readframes(frames))!=frames*channels*width:raise ValueError("bounded PCM WAV cue required")
        except (wave.Error,EOFError) as ex:raise ValueError("invalid PCM WAV") from ex
        out[c["name"]]=(b,round(frames/rate,4))
    return out
class Board:
    def __init__(self,cues):
        self.cues=cues;self.token=secrets.token_hex(32);self.lock=threading.Lock();self.seq=0;self.events=collections.deque(maxlen=32);self.lease=None;self.lease_until=0;self.stamps=collections.deque(maxlen=16)
    def metadata(self):
        return [{"name":n,"seconds":s} for n,(_,s) in sorted(self.cues.items())]
    def claim(self):
        with self.lock:
            self.lease=secrets.token_hex(32);self.lease_until=time.monotonic()+10
            return {"lease":self.lease,"after":self.seq,"cues":self.metadata()}
    def live(self,lease=None):
        return self.lease is not None and time.monotonic()<self.lease_until and (lease is None or hmac.compare_digest(self.lease,lease))
    def poll(self,lease,after):
        with self.lock:
            if not self.live(lease):raise ValueError("browser session expired or replaced")
            if type(after)is not int or not 0<=after<=self.seq:raise ValueError("invalid event cursor")
            self.lease_until=time.monotonic()+10
            first=self.events[0]["id"] if self.events else self.seq+1
            if after<first-1:return {"events":[],"after":self.seq,"missed":True}
            return {"events":[x for x in self.events if x["id"]>after],"after":self.seq,"missed":False}
    def release(self,lease):
        with self.lock:
            if self.live(lease):self.lease=None;self.lease_until=0
            return {"released":True}
    def trigger(self,name):
        with self.lock:
            if name not in self.cues:raise ValueError("unknown cue")
            if not self.live():raise ValueError("enable a local browser first")
            now=time.monotonic()
            while self.stamps and now-self.stamps[0]>1:self.stamps.popleft()
            if len(self.stamps)>=4:raise ValueError("cue rate limited")
            self.stamps.append(now);self.seq+=1
            self.events.append({"id":self.seq,"name":name})
            return {"queued":True,"id":self.seq,"name":name,"seconds":self.cues[name][1],"status":"queued; audible playback not confirmed"}
    def audio(self,name,lease):
        with self.lock:
            if not self.live(lease) or name not in self.cues:raise ValueError("unavailable cue")
            return self.cues[name][0]
class LocalServer(http.server.HTTPServer):
    allow_reuse_address=False
    def __init__(self,board,port):
        self.board=board;super().__init__(("127.0.0.1",port),Handler);self.origin=f"http://127.0.0.1:{self.server_port}"
    def get_request(self):
        s,a=super().get_request();s.settimeout(2);return s,a
class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    def log_message(self,*args):pass
    def safe_header(self,n):
        v=self.headers.get_all(n,[])
        if len(v)!=1:raise ValueError("missing or repeated header")
        return v[0]
    def host(self):
        if self.safe_header("Host")!=f"127.0.0.1:{self.server.server_port}":raise ValueError("invalid Host")
        origin=self.headers.get_all("Origin",[])
        if origin and origin!=[self.server.origin]:raise ValueError("invalid origin")
    def authorized(self):
        self.host()
        if not hmac.compare_digest(self.safe_header("X-Cue-Token"),self.server.board.token):raise ValueError("authorization required")
    def send(self,code,b,kind="application/json"):
        self.send_response(code);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(b)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin");self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; media-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("Connection","close");self.end_headers();self.wfile.write(b)
    def reject(self):
        self.send(400,enc({"error":"request held"}))
    def do_GET(self):
        try:
            self.host();p=urlsplit(self.path)
            if p.scheme or p.netloc or p.fragment:raise ValueError("invalid URL")
            static={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
            if p.path in static and not p.query:
                f,typ=static[p.path];self.send(200,(ROOT/"web"/f).read_bytes(),typ);return
            self.authorized();b=self.server.board
            if p.path=="/api/cues" and not p.query:self.send(200,enc({"cues":b.metadata()}));return
            if p.path=="/api/events":
                q=parse_qs(p.query,strict_parsing=True,max_num_fields=1)
                if set(q)!={"after"} or len(q["after"])!=1 or not re.fullmatch(r"[0-9]{1,18}",q["after"][0]):raise ValueError("invalid cursor")
                self.send(200,enc(b.poll(self.safe_header("X-Cue-Lease"),int(q["after"][0]))));return
            if p.path.startswith("/api/audio/") and not p.query:
                n=p.path[len("/api/audio/"):]
                if not NAME.fullmatch(n):raise ValueError("unknown cue")
                self.send(200,b.audio(n,self.safe_header("X-Cue-Lease")),"audio/wav");return
            raise ValueError("unknown path")
        except (ValueError,KeyError,TypeError,OSError,UnicodeError):self.reject()
    def do_POST(self):
        try:
            self.authorized()
            if self.headers.get_all("Transfer-Encoding"):raise ValueError("chunked body not accepted")
            if self.safe_header("Content-Type")!="application/json":raise ValueError("JSON required")
            n=self.safe_header("Content-Length")
            if not re.fullmatch(r"[0-9]{1,4}",n) or not 2<=int(n)<=1024:raise ValueError("body limit")
            raw=self.rfile.read(int(n))
            if len(raw)!=int(n):raise ValueError("incomplete body")
            o=decode(raw);b=self.server.board
            if self.path=="/api/claim" and o=={}:r=b.claim()
            elif self.path=="/api/release" and o=={}:r=b.release(self.safe_header("X-Cue-Lease"))
            elif self.path=="/api/trigger" and type(o)is dict and set(o)=={"name"} and type(o["name"])is str and NAME.fullmatch(o["name"]):r=b.trigger(o["name"])
            else:raise ValueError("unknown request")
            self.send(200,enc(r))
        except (ValueError,KeyError,TypeError,OSError,UnicodeError,RecursionError):self.reject()
def state_create(path,port,token):
    b=enc({"port":port,"token":token})
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as f:f.write(b);f.flush();os.fsync(f.fileno())
    return b
def state_read(path):
    p=Path(path)
    if os.name=="posix" and (p.stat().st_mode & 0o077):raise ValueError("state must be private")
    d=decode(exact_read(p,1024))
    if type(d)is not dict or set(d)!={"port","token"} or type(d["port"])is not int or not 1<=d["port"]<=65535 or type(d["token"])is not str or not TOKEN.fullmatch(d["token"]):raise ValueError("invalid local state")
    return d
def local_call(state,method,path,body=None):
    # Fixed literal loopback address; never follows redirects or accepts host arguments.
    d=state_read(state);c=http.client.HTTPConnection("127.0.0.1",d["port"],timeout=3)
    headers={"X-Cue-Token":d["token"]}
    if body is not None:headers["Content-Type"]="application/json"
    try:
        c.request(method,path,body=enc(body) if body is not None else None,headers=headers);r=c.getresponse();b=r.read(65537)
        if r.status!=200 or len(b)>65536:raise ValueError("local cue request held")
        return decode(b)
    finally:c.close()
TOOLS=[
 {"name":"list_cues","description":"List named local one-shot cues configured by the operator. No audio content or file paths.","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
 {"name":"trigger_cue","description":"Queue one explicit named cue to the operator-enabled local browser. Reports queue acceptance, not audible playback.","inputSchema":{"type":"object","properties":{"name":{"type":"string","pattern":"^[a-z][a-z0-9_-]{0,39}$"}},"required":["name"],"additionalProperties":False}}
]
def rpc_error(i,c,m):return {"jsonrpc":"2.0","id":i,"error":{"code":c,"message":m}}
def rpc_result(i,r):return {"jsonrpc":"2.0","id":i,"result":r}
class MCP:
    def __init__(self,state):self.state=state;self.stage=0
    def handle(self,o):
        if type(o)is not dict or o.get("jsonrpc")!="2.0" or type(o.get("method"))is not str:return rpc_error(None,-32600,"Invalid request")
        i=o.get("id");has="id" in o
        if has and not (type(i) in (str,int) or i is None):return rpc_error(None,-32600,"Invalid request id")
        method=o["method"];p=o.get("params",{})
        if not has:
            if method=="notifications/initialized" and self.stage==1:self.stage=2
            return None
        if type(p)is not dict:return rpc_error(i,-32602,"Invalid params")
        if method=="ping":return rpc_result(i,{})
        if method=="initialize":
            if self.stage!=0 or type(p.get("protocolVersion"))is not str:return rpc_error(i,-32602,"Invalid initialization")
            version=p["protocolVersion"] if p["protocolVersion"] in PROTOCOLS else PROTOCOLS[0]
            self.stage=1
            return rpc_result(i,{"protocolVersion":version,"capabilities":{"tools":{}},"serverInfo":{"name":"synthic-sound-b-community","version":VERSION},"instructions":"Explicit local cue names only. User must enable the browser first."})
        if self.stage!=2:return rpc_error(i,-32000,"Initialize first")
        if method=="tools/list":return rpc_result(i,{"tools":TOOLS})
        if method=="tools/call":
            args=p.get("arguments",{});n=p.get("name")
            if n=="list_cues" and args=={}:request=("GET","/api/cues",None)
            elif n=="trigger_cue" and type(args)is dict and set(args)=={"name"} and type(args["name"])is str and NAME.fullmatch(args["name"]):request=("POST","/api/trigger",args)
            else:return rpc_error(i,-32602,"Unknown tool or invalid arguments")
            try:r=local_call(self.state,*request);return rpc_result(i,{"content":[{"type":"text","text":enc(r).decode()}],"isError":False})
            except (OSError,ValueError,http.client.HTTPException,UnicodeError):return rpc_result(i,{"content":[{"type":"text","text":"Local cue request held. Check the board and enabled browser."}],"isError":True})
        return rpc_error(i,-32601,"Method not found")
def mcp_stdio(state,stdin,stdout):
    server=MCP(state)
    while True:
        raw=stdin.readline(MAX_LINE+1)
        if not raw:return
        if len(raw)>MAX_LINE or not raw.endswith(b"\n"):
            stdout.write(enc(rpc_error(None,-32700,"Oversized or incomplete frame"))+b"\n");stdout.flush();return
        try:r=server.handle(decode(raw))
        except (ValueError,UnicodeError,RecursionError):r=rpc_error(None,-32700,"Parse error")
        if r is not None:stdout.write(enc(r)+b"\n");stdout.flush()
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="cmd",required=True)
    a=s.add_parser("serve");a.add_argument("--config",required=True);a.add_argument("--audio-dir",required=True);a.add_argument("--state",required=True);a.add_argument("--port",type=int,default=0)
    a=s.add_parser("mcp");a.add_argument("--state",required=True)
    a=s.add_parser("trigger");a.add_argument("--state",required=True);a.add_argument("name")
    x=p.parse_args()
    print(CREDIT,file=sys.stderr)
    try:
        if x.cmd=="mcp":
            mcp_stdio(x.state,sys.stdin.buffer,sys.stdout.buffer)
        elif x.cmd=="trigger":
            if not NAME.fullmatch(x.name):raise ValueError("invalid cue name")
            print(enc(local_call(x.state,"POST","/api/trigger",{"name":x.name})).decode())
        else:
            if not 0<=x.port<=65535:raise ValueError("invalid port")
            board=Board(load_cues(x.config,x.audio_dir));server=LocalServer(board,x.port);state=Path(x.state);data=None
            try:
                data=state_create(state,server.server_port,board.token)
                print(f"{server.origin}/#{board.token}",flush=True)
                server.serve_forever()
            except KeyboardInterrupt:pass
            finally:
                server.server_close()
                if data is not None:
                    with contextlib.suppress(OSError,ValueError):
                        if exact_read(state,1024)==data:state.unlink()
    except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException,UnicodeError,RecursionError) as ex:p.exit(2,"Sound-B held: "+str(ex)+"\n")
if __name__=="__main__":main()
