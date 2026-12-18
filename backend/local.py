"""Loopback-only development API. In-memory fixture resets on restart."""
import json,re
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from fixtures import fixture,PERSONAS
from storage import MemoryStore
from service import Service,canonical,ApiError,guard
from app import invoke
from campaigns import Campaigns,MemoryCampaignRepository
from certificates import CertificateDownload
repo=MemoryCampaignRepository('winter-demo',fixture())
class LocalIdentity:
    def contact(self,actor):
        member=repo.member(repo.root,actor)
        guard(member,403,'FORBIDDEN','Unknown local demo actor')
        return {'sub':actor,'name':member['displayName'],'email':actor+'@winteraid.example','email_verified':'true'}
directory=Campaigns(repo,LocalIdentity())
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):self.handle_request("GET")
    def do_POST(self):self.handle_request("POST")
    def handle_request(self,method):
        try:
            n=int(self.headers.get("content-length",0))
            if n>100000: raise ValueError
            body=json.loads(self.rfile.read(n) or b"{}")
            actor=self.headers.get('X-Demo-Actor');guard(actor,401,'UNAUTHENTICATED','Choose a local demo actor')
            if self.path=='/health':status,payload=200,{'ok':True,'service':'WinterAid'}
            elif self.path=='/v1/campaigns':
                result=directory.listing(actor) if method=='GET' else directory.create(actor,self.headers.get('Idempotency-Key'),body)
                status,payload=200,{'ok':True,'data':result}
            else:
                match=re.fullmatch(r'/v1/campaigns/([a-z0-9][a-z0-9-]{0,63})/(.+)',self.path)
                guard(match and repo.meta(match.group(1)),404,'NOT_FOUND','Campaign not found')
                cid=match.group(1)
                if match.group(2)=='join' and method=='POST':
                    status,payload=200,{'ok':True,'data':directory.join(actor,cid,self.headers.get('Idempotency-Key'),body)}
                else:status,payload=invoke(Service(repo.store(cid)),actor,method,self.path,{k.lower():v for k,v in self.headers.items()},body)
        except ApiError as e:status,payload=e.status,{'ok':False,'error':{'code':e.code,'message':e.message}}
        except (ValueError,TypeError):status,payload=400,{"ok":False,"error":{"code":"INVALID_JSON","message":"Invalid request"}}
        except Exception:status,payload=500,{"ok":False,"error":{"code":"INTERNAL","message":"Request failed"}}
        data=payload.pdf if isinstance(payload,CertificateDownload) else canonical(payload).encode()
        headers=payload.headers() if isinstance(payload,CertificateDownload) else {'content-type':'application/json'}
        self.send_response(status)
        for name,value in headers.items():self.send_header(name,value)
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
if __name__=="__main__":
    print("WinterAid local demo API: http://127.0.0.1:8000 (fictional data; no AWS)",flush=True)
    ThreadingHTTPServer(("127.0.0.1",8000),Handler).serve_forever()
