import os,sys,tempfile,subprocess,time,unittest,json,hashlib,socket
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from pathlib import Path
class Smoke(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
            env={**os.environ,"CHAT_USERS":json.dumps({"admin":"a"*32,"bob":"b"*32}),"CHAT_ADMIN":"admin","CHAT_DATA":tmp,"CHAT_HOST":"127.0.0.1","CHAT_PORT":str(port),"CHAT_CIDRS":"127.0.0.0/8","CHAT_CERT":"","CHAT_KEY":""}
            base="http://127.0.0.1:"+str(port)
            p=subprocess.Popen([sys.executable,str(Path(__file__).resolve().parents[1]/"server.py")],env=env)
            try:
                for _ in range(80):
                    try:
                        with urlopen(base,timeout=.3) as f: self.assertEqual(f.status,200)
                        break
                    except OSError: time.sleep(.1)
                else: self.fail("server not ready")
                def req(path,data=None,cookie="",headers=None):
                    h={"X-Chat-Request":"1","Cookie":cookie,**(headers or {})}
                    if data is not None and not isinstance(data,bytes): data=json.dumps(data).encode();h["Content-Type"]="application/json"
                    with urlopen(Request(base+path,data=data,headers=h),timeout=10) as f: return f.read(),f.headers
                def call(path,data=None,cookie="",headers=None):return json.loads(req(path,data,cookie,headers)[0])
                with self.assertRaises(HTTPError):call("/api/state")
                a=req("/api/login",{"user":"admin","token":"a"*32})[1]["Set-Cookie"].split(";")[0]
                b=req("/api/login",{"user":"bob","token":"b"*32})[1]["Set-Cookie"].split(";")[0]
                call("/api/chat",{"recipient":"bob","body":"xin chao"},a)
                self.assertEqual(call("/api/state",cookie=b)["messages"][0]["body"],"xin chao")
                self.assertEqual(call("/api/config",cookie=a)["cidrs"],["127.0.0.0/8"])
                with self.assertRaises(HTTPError):call("/api/config",cookie=b)
                i=call("/api/offer",{"recipient":"bob","name":"folder/a.txt","size":6},a)["id"]
                pre="/api/transfer/"+i
                def chunk(data,off):return call(pre+"/chunk",data,a,{"X-Offset":str(off),"X-SHA256":hashlib.sha256(data).hexdigest()})
                with self.assertRaises(HTTPError):chunk(b"abc",0)
                call(pre+"/accept",{},b)
                self.assertEqual(chunk(b"abc",0)["offset"],3)
                with self.assertRaises(HTTPError):chunk(b"def",0)
                self.assertEqual(chunk(b"def",3)["offset"],6)
                self.assertEqual(call(pre+"/finish",{},a)["sha"],hashlib.sha256(b"abcdef").hexdigest())
                self.assertEqual(req(pre+"/download",cookie=b)[0],b"abcdef")
                call("/api/block",{"peer":"admin"},b)
                with self.assertRaises(HTTPError):call("/api/chat",{"recipient":"bob","body":"blocked"},a)
            finally:
                p.terminate();p.wait(timeout=10)
if __name__=="__main__":unittest.main()
