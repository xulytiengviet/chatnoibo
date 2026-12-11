"""ChatNoiBo pilot: authenticated LAN hub, not a P2P or E2EE relay."""
import os, json, sqlite3, secrets, hashlib, hmac, ipaddress, ssl, time, threading, re
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, quote
from urllib.request import Request, urlopen

ROOT=Path(os.environ.get("CHAT_DATA","data")).resolve()
ROOT.mkdir(parents=True,exist_ok=True)
STORE=ROOT/"files"; STORE.mkdir(exist_ok=True)
DB=ROOT/"chat.sqlite3"
STATIC=Path(__file__).resolve().parent/"web"
LOCK=threading.RLock()
CHUNK=4*1024*1024
USERS=json.loads(os.environ.get("CHAT_USERS","{}"))
ADMIN=os.environ.get("CHAT_ADMIN","admin")
if not USERS or ADMIN not in USERS or any(not isinstance(v,str) or len(v)<24 for v in USERS.values()):
    raise SystemExit("Set CHAT_USERS JSON with unique random tokens >=24 chars and CHAT_ADMIN")
if len(set(USERS.values()))!=len(USERS): raise SystemExit("Tokens must be unique")
SESS={}
FAIL={}
def db():
    c=sqlite3.connect(DB,timeout=30)
    c.row_factory=sqlite3.Row
    return c
with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, sender TEXT, recipient TEXT, body TEXT, ts INTEGER);
    CREATE TABLE IF NOT EXISTS blocks(owner TEXT, peer TEXT, PRIMARY KEY(owner,peer));
    CREATE TABLE IF NOT EXISTS transfers(id TEXT PRIMARY KEY,sender TEXT,recipient TEXT,name TEXT,size INTEGER,offset INTEGER DEFAULT 0,state TEXT,sha TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS prefs(user TEXT PRIMARY KEY,lan INTEGER DEFAULT 1);
    """)
    c.execute("INSERT OR IGNORE INTO settings VALUES('cidrs',?)",(json.dumps(os.environ.get("CHAT_CIDRS","127.0.0.0/8,::1/128").split(",")),))
    c.execute("INSERT OR IGNORE INTO settings VALUES('ai_url',?)",(os.environ.get("DEEPSEEK_URL",""),))
    c.execute("INSERT OR IGNORE INTO settings VALUES('ai_model',?)",(os.environ.get("DEEPSEEK_MODEL","deepseek-chat"),))
def setting(c,k): return c.execute("SELECT v FROM settings WHERE k=?",(k,)).fetchone()[0]
def enabled(c,u):
    row=c.execute("SELECT lan FROM prefs WHERE user=?",(u,)).fetchone()
    return row is None or bool(row[0])
def blocked(c,a,b):
    return bool(c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(a,b,b,a)).fetchone())
def digest(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def safe_name(s):
    s=str(s).replace("\\","/")
    if not s or len(s)>500 or any(x in ("",".","..") for x in s.split("/")) or any(ord(x)<32 for x in s): raise ValueError("Tên file không hợp lệ")
    return s
def cidrs(values):
    if not isinstance(values,list) or not values or len(values)>64: raise ValueError("Cần danh sách CIDR")
    return [str(ipaddress.ip_network(v.strip(),strict=False)) for v in values]
class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    def setup(self):
        super().setup(); self.connection.settimeout(60)
    def log_message(self,*a): pass
    def out(self,status,data,extra=None):
        b=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(b))); self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        for k,v in (extra or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(b)
    def user(self):
        token=next((x.strip()[4:] for x in self.headers.get("Cookie","").split(";") if x.strip().startswith("sid=")),"")
        with LOCK:
            entry=SESS.get(token)
            if entry and entry[1]>time.time(): return entry[0]
        return None
    def body(self,limit=65536):
        n=int(self.headers.get("Content-Length","0"))
        if n<0 or n>limit: raise ValueError("Dung lượng request vượt giới hạn")
        b=self.rfile.read(n)
        if len(b)!=n: raise ValueError("Request thiếu dữ liệu")
        return b
    def jsonbody(self): return json.loads(self.body())
    def allowed(self,c):
        ip=ipaddress.ip_address(self.client_address[0])
        return any(ip in ipaddress.ip_network(x) for x in json.loads(setting(c,"cidrs")))
    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def route(self,method):
        path=urlsplit(self.path).path
        try:
            with db() as c:
                if not self.allowed(c): return self.out(403,{"error":"IP ngoài dãy cho phép"})
                if method=="GET" and path in ("/","/app.js","/style.css"):
                    f=STATIC/({"/":"index.html","/app.js":"app.js","/style.css":"style.css"}[path])
                    b=f.read_bytes(); self.send_response(200)
                    self.send_header("Content-Type",{"/":"text/html; charset=utf-8","/app.js":"application/javascript; charset=utf-8","/style.css":"text/css; charset=utf-8"}[path])
                    self.send_header("Content-Length",str(len(b))); self.send_header("Content-Security-Policy","default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
                    self.send_header("X-Content-Type-Options","nosniff"); self.end_headers(); self.wfile.write(b); return
                if method=="POST" and self.headers.get("X-Chat-Request")!="1": return self.out(403,{"error":"CSRF"})
                if method=="POST" and path=="/api/login":
                    d=self.jsonbody(); u=d.get("user",""); key=d.get("token","")
                    ip=self.client_address[0]
                    with LOCK:
                        now=time.time(); count,until=FAIL.get(ip,(0,now+60))
                        if until<now: count,until=0,now+60
                        if count>=10: return self.out(429,{"error":"Thử lại sau"})
                        if not isinstance(u,str) or not isinstance(key,str) or u not in USERS or not hmac.compare_digest(USERS[u],key):
                            FAIL[ip]=(count+1,until); return self.out(401,{"error":"Sai tài khoản hoặc token"})
                        token=secrets.token_urlsafe(32); SESS[token]=(u,now+12*3600)
                    secure="; Secure" if isinstance(self.connection,ssl.SSLSocket) else ""
                    return self.out(200,{"user":u},{"Set-Cookie":"sid="+token+"; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200"+secure})
                u=self.user()
                if not u: return self.out(401,{"error":"Đăng nhập trước"})
                if method=="POST" and path=="/api/logout":
                    with LOCK:
                        for token,entry in list(SESS.items()):
                            if entry[0]==u: SESS.pop(token,None)
                    return self.out(200,{},{"Set-Cookie":"sid=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"})
                if method=="GET" and path=="/api/state":
                    messages=[dict(x) for x in c.execute("SELECT * FROM messages WHERE sender=? OR recipient=? OR recipient='*' ORDER BY id DESC LIMIT 200",(u,u)) if not blocked(c,u,x["sender"] if x["sender"]!=u else x["recipient"])]
                    transfers=[dict(x) for x in c.execute("SELECT * FROM transfers WHERE sender=? OR recipient=? ORDER BY rowid DESC LIMIT 200",(u,u))]
                    active=enabled(c,u)
                    return self.out(200,{"user":u,"admin":u==ADMIN,"lan":active,"peers":[p for p in USERS if active and p!=u and enabled(c,p) and not blocked(c,u,p)],"messages":messages[::-1] if active else [],"transfers":transfers if active else [],"blocks":[x[0] for x in c.execute("SELECT peer FROM blocks WHERE owner=?",(u,))]})
                if method=="POST" and path=="/api/prefs":
                    d=self.jsonbody(); c.execute("INSERT OR REPLACE INTO prefs VALUES(?,?)",(u,int(bool(d.get("lan"))))); c.commit(); return self.out(200,{})
                if method=="POST" and path=="/api/block":
                    d=self.jsonbody(); p=d.get("peer")
                    if p not in USERS or p==u: raise ValueError("Thiết bị không hợp lệ")
                    if d.get("block",True): c.execute("INSERT OR IGNORE INTO blocks VALUES(?,?)",(u,p))
                    else: c.execute("DELETE FROM blocks WHERE owner=? AND peer=?",(u,p))
                    c.commit(); return self.out(200,{})
                if path=="/api/config" and u==ADMIN:
                    if method=="GET": return self.out(200,{"cidrs":json.loads(setting(c,"cidrs")),"ai_url":setting(c,"ai_url"),"ai_model":setting(c,"ai_model"),"key_set":bool(os.environ.get("DEEPSEEK_API_KEY"))})
                    d=self.jsonbody(); nets=cidrs(d["cidrs"]); ip=ipaddress.ip_address(self.client_address[0])
                    if not any(ip in ipaddress.ip_network(x) for x in nets): raise ValueError("Không được tự khóa IP quản trị")
                    url=str(d.get("ai_url","")).rstrip("/"); model=str(d.get("ai_model","")).strip()
                    if url:
                        p=urlsplit(url)
                        if p.scheme not in ("http","https") or not p.hostname or p.username or p.password or p.query or p.fragment: raise ValueError("URL AI không hợp lệ")
                        if p.scheme=="http" and p.hostname not in ("127.0.0.1","localhost","::1"): raise ValueError("AI từ xa phải dùng HTTPS")
                    for k,v in (("cidrs",json.dumps(nets)),("ai_url",url),("ai_model",model)): c.execute("UPDATE settings SET v=? WHERE k=?",(v,k))
                    c.commit(); return self.out(200,{})
                if method=="POST" and path=="/api/ai":
                    if not enabled(c,u): return self.out(403,{"error":"LAN đang tắt"})
                    d=self.jsonbody(); prompt=str(d.get("prompt","")).strip()
                    if not prompt or len(prompt)>16000: raise ValueError("Prompt không hợp lệ")
                    url=setting(c,"ai_url")
                    if not url: return self.out(503,{"error":"Chưa cấu hình DeepSeek"})
                    from urllib.request import build_opener, HTTPRedirectHandler
                    class NoRedirect(HTTPRedirectHandler):
                        def redirect_request(self,*a,**kw): return None
                    headers={"Content-Type":"application/json"}
                    if os.environ.get("DEEPSEEK_API_KEY"): headers["Authorization"]="Bearer "+os.environ["DEEPSEEK_API_KEY"]
                    request=Request(url+"/chat/completions",data=json.dumps({"model":setting(c,"ai_model"),"messages":[{"role":"user","content":prompt}],"max_tokens":2048}).encode(),headers=headers)
                    try:
                        with build_opener(NoRedirect()).open(request,timeout=45) as res: answer=json.loads(res.read(2*1024*1024))["choices"][0]["message"]["content"]
                    except Exception: return self.out(502,{"error":"Không kết nối được AI gateway"})
                    return self.out(200,{"answer":answer})
                if not enabled(c,u): return self.out(403,{"error":"LAN đang tắt"})
                if method=="POST" and path in ("/api/chat","/api/offer"):
                    d=self.jsonbody(); p=d.get("recipient")
                    if p!="*" and (p not in USERS or p==u or blocked(c,u,p) or not enabled(c,p)): raise ValueError("Người nhận không khả dụng")
                    if path=="/api/chat":
                        s=str(d.get("body","")).strip()
                        if not s or len(s)>8000: raise ValueError("Tin nhắn không hợp lệ")
                        c.execute("INSERT INTO messages(sender,recipient,body,ts) VALUES(?,?,?,?)",(u,p,s,int(time.time()))); c.commit(); return self.out(200,{})
                    if p=="*": raise ValueError("Chọn người nhận file")
                    n=safe_name(d["name"]); size=int(d["size"])
                    if not 0<=size<=1024**4: raise ValueError("File vượt 1 TiB")
                    i=secrets.token_hex(16)
                    c.execute("INSERT INTO transfers(id,sender,recipient,name,size,state) VALUES(?,?,?,?,?,'offered')",(i,u,p,n,size)); c.commit(); return self.out(200,{"id":i})
                m=re.fullmatch(r"/api/transfer/([0-9a-f]{32})/(accept|reject|chunk|finish|download)",path)
                if m:
                    i,action=m.groups(); f=STORE/(i+".part")
                    with LOCK:
                        t=c.execute("SELECT * FROM transfers WHERE id=?",(i,)).fetchone()
                        if not t or u not in (t["sender"],t["recipient"]) or blocked(c,t["sender"],t["recipient"]) or not enabled(c,t["recipient"]) or not enabled(c,t["sender"]): return self.out(404,{"error":"Không có quyền"})
                        if method=="POST" and action in ("accept","reject") and u==t["recipient"] and t["state"]=="offered":
                            c.execute("UPDATE transfers SET state=? WHERE id=?",("accepted" if action=="accept" else "rejected",i)); c.commit(); return self.out(200,{})
                        if method=="POST" and action=="chunk" and u==t["sender"] and t["state"]=="accepted":
                            off=int(self.headers.get("X-Offset","-1")); b=self.body(CHUNK)
                            if off!=t["offset"]: return self.out(409,{"error":"Offset không khớp","offset":t["offset"]})
                            if not b or off+len(b)>t["size"] or not hmac.compare_digest(hashlib.sha256(b).hexdigest(),self.headers.get("X-SHA256","")): raise ValueError("Chunk không hợp lệ")
                            with f.open("r+b" if f.exists() else "wb") as fp:
                                fp.truncate(off); fp.seek(off); fp.write(b); fp.flush(); os.fsync(fp.fileno())
                            c.execute("UPDATE transfers SET offset=? WHERE id=?",(off+len(b),i)); c.commit(); return self.out(200,{"offset":off+len(b)})
                        if method=="POST" and action=="finish" and u==t["sender"] and t["state"]=="accepted" and t["offset"]==t["size"]:
                            if not f.exists(): f.touch()
                            if f.stat().st_size!=t["size"]: raise ValueError("Kích thước không khớp")
                            sha=digest(f); c.execute("UPDATE transfers SET state='complete',sha=? WHERE id=?",(sha,i)); c.commit(); return self.out(200,{"sha":sha})
                        if method=="GET" and action=="download" and u==t["recipient"] and t["state"]=="complete":
                            download=(f,t["name"],t["size"])
                        else:
                            return self.out(409,{"error":"Trạng thái không hợp lệ"})
                    # Never hold the global transfer lock during a network download.
                    f,name,size=download
                    self.send_response(200); self.send_header("Content-Type","application/octet-stream"); self.send_header("Content-Length",str(size)); self.send_header("Content-Disposition","attachment; filename*=UTF-8''"+quote(name.split("/")[-1],safe="")); self.send_header("X-Content-Type-Options","nosniff"); self.end_headers()
                    with f.open("rb") as fp:
                        while b:=fp.read(CHUNK): self.wfile.write(b)
                    return
                return self.out(404,{"error":"Không tìm thấy"})
        except (ValueError,KeyError,TypeError,OverflowError): self.out(400,{"error":"Dữ liệu không hợp lệ"})
        except (BrokenPipeError,ConnectionResetError): pass
        except Exception: self.out(500,{"error":"Lỗi máy chủ"})
if __name__=="__main__":
    host=os.environ.get("CHAT_HOST","127.0.0.1"); port=int(os.environ.get("CHAT_PORT","8765"))
    cert=os.environ.get("CHAT_CERT"); key=os.environ.get("CHAT_KEY")
    if not ipaddress.ip_address(host).is_loopback and not (cert and key): raise SystemExit("LAN requires TLS certificate and key")
    server=ThreadingHTTPServer((host,port),Handler)
    if cert and key:
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.minimum_version=ssl.TLSVersion.TLSv1_2; ctx.load_cert_chain(cert,key); server.socket=ctx.wrap_socket(server.socket,server_side=True)
    print("ChatNoiBo listening",host,port,flush=True); server.serve_forever()
