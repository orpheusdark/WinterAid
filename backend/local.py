"""Loopback-only development API. In-memory fixture resets on restart."""
import json
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from fixtures import fixture,PERSONAS
from storage import MemoryStore
from service import Service,canonical
from app import invoke
svc=Service(MemoryStore(fixture()))
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):self.handle_request("GET")
    def do_POST(self):self.handle_request("POST")
    def handle_request(self,method):
        try:
            n=int(self.headers.get("content-length",0))
            if n>100000: raise ValueError
            body=json.loads(self.rfile.read(n) or b"{}")
            status,payload=invoke(svc,self.headers.get("X-Demo-Actor"),method,self.path,{k.lower():v for k,v in self.headers.items()},body)
        except (ValueError,TypeError):status,payload=400,{"ok":False,"error":{"code":"INVALID_JSON","message":"Invalid request"}}
        except Exception:status,payload=500,{"ok":False,"error":{"code":"INTERNAL","message":"Request failed"}}
        data=canonical(payload).encode()
        self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
if __name__=="__main__":
    print("WinterAid local demo API: http://127.0.0.1:8000 (fictional data; no AWS)",flush=True)
    ThreadingHTTPServer(("127.0.0.1",8000),Handler).serve_forever()
