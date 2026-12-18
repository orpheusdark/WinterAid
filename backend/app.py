"""HTTP API Lambda: no local demo actor bypass in AWS."""
import base64,json,os,re
from storage import DynamoStore,Conflict
from service import Service,ApiError,canonical,guard
from photos import S3Photos
from identity import CognitoIdentity
from maps import AmazonMaps,DynamoMapCache
from campaigns import Campaigns,DynamoCampaignRepository
from certificates import CertificateDownload

def dispatch(service,actor,method,path,headers,body):
    if method=="GET" and path=="/health": return 200,{"ok":True,"service":"WinterAid"}
    guard(bool(actor),401,"UNAUTHENTICATED","Sign in")
    prefix="/v1/campaigns/"+getattr(service.store,"campaign_id",os.environ.get("CAMPAIGN_ID","winter-demo"))
    guard(path.startswith(prefix+"/"),404,"NOT_FOUND","Unknown campaign")
    route=path[len(prefix):]
    if method=="GET" and route=="/account": return 200,{"ok":True,"data":service.account(actor)}
    if method=="GET" and route=="/messages": return 200,{"ok":True,"data":service.messages(actor)}
    if method=="POST" and route=="/uploads": return 200,{"ok":True,"data":service.upload(actor,body)}
    if method=='GET' and route.startswith('/chats/'):
        match=re.fullmatch(r'/chats/(DONATION|TASK)/([a-zA-Z0-9_-]{1,80})(?:/([0-9]{1,16}))?',route)
        guard(match,404,'NOT_FOUND','Unknown conversation')
        return 200,{'ok':True,'data':service.chat(actor,match.group(1),match.group(2),match.group(3))}
    if method=='GET' and route=='/maps/config':return 200,{'ok':True,'data':service.map_config(actor)}
    if method=='GET' and route=='/location-proposals':return 200,{'ok':True,'data':service.location_proposals(actor)}
    if method=='POST' and route=='/maps/shelter-geocode':return 200,{'ok':True,'data':service.geocode_shelter_proposal(actor,body)}
    if method=='POST' and route=='/maps/geocode':return 200,{'ok':True,'data':service.geocode_location(actor,body)}
    if method=='GET' and route.startswith('/maps/route/'):
        match=re.fullmatch(r'/maps/route/([a-zA-Z0-9_-]{1,80})/([a-zA-Z0-9_-]{1,80})/(Car|Pedestrian)',route)
        guard(match,404,'NOT_FOUND','Unknown map route')
        return 200,{'ok':True,'data':service.map_route(actor,*match.groups())}
    if method=="GET" and route=="/overview": return 200,{"ok":True,"data":service.overview(actor)}
    if method=='GET' and route=='/certificate':return 200,service.contribution_certificate(actor)
    if method=='GET' and route.startswith('/audit/'):
        match=re.fullmatch(r'/audit/(activity|inventory)(?:/([0-9]{1,16}))?',route)
        guard(match,404,'NOT_FOUND','Unknown audit view')
        cursor=int(match.group(2)) if match.group(2) is not None else None
        return 200,{'ok':True,'data':service.audit(actor,match.group(1)=='inventory',cursor)}
    if method=="GET" and route=="/plans/preview": return 200,{"ok":True,"data":service.preview(actor)}
    if method=='GET' and route.startswith('/plans/preview/'):
        match=re.fullmatch(r'/plans/preview/([0-9]{1,2})',route)
        guard(match,400,'INVALID_REQUEST','A bounded allocation must use 1 to 20 units')
        return 200,{'ok':True,'data':service.preview(actor,int(match.group(1)))}
    if method=="GET" and route=="/plans/repair": return 200,{"ok":True,"data":service.repair_preview(actor)}
    if method=="POST" and route.startswith("/commands/"):
        action=route.split("/")[-1]
        # Expiry is allowed only to the trusted scheduler, not a browser command.
        guard(action!="expire",403,"FORBIDDEN","Internal command")
        return 200,{"ok":True,"data":service.command(actor,headers.get("idempotency-key"),action,body)}
    raise ApiError(404,"NOT_FOUND","Unknown endpoint")

def invoke(service,actor,method,path,headers,body):
    try:return dispatch(service,actor,method,path,headers,body)
    except ApiError as e:return e.status,{"ok":False,"error":{"code":e.code,"message":e.message}}
    except Conflict:return 409,{"ok":False,"error":{"code":"CONFLICT","message":"Campaign changed; refresh and retry"}}

def handler(event,context):
    method=event["requestContext"]["http"]["method"];path=event["rawPath"];headers={k.lower():v for k,v in (event.get("headers") or {}).items()}
    # Browser preflight has no bearer token. Gateway supplies exact-origin CORS.
    if method=="OPTIONS": return {"statusCode":204,"body":""}
    claims=event.get("requestContext",{}).get("authorizer",{}).get("jwt",{}).get("claims",{})
    actor=claims.get("sub") if claims.get("token_use")=="access" else None
    try:
        body=json.loads(event.get("body") or "{}")
    except (ValueError,TypeError):return {"statusCode":400,"headers":{"content-type":"application/json"},"body":'{"ok":false,"error":{"code":"INVALID_JSON","message":"Invalid JSON"}}'}
    try:
        if path=="/health" and method=="GET":status,payload=200,{"ok":True,"service":"WinterAid"}
        else:
            guard(bool(actor),401,'UNAUTHENTICATED','Sign in')
            root=os.environ['CAMPAIGN_ID'];repo=DynamoCampaignRepository(os.environ['TABLE_NAME'],root)
            identity=CognitoIdentity(headers.get('authorization','').removeprefix('Bearer ').removeprefix('bearer '))
            directory_photos=S3Photos(os.environ['PHOTO_BUCKET'],root) if path=='/v1/campaigns' and os.environ.get('PHOTO_BUCKET') else None
            directory=Campaigns(repo,identity,directory_photos)
            if path=='/v1/campaigns':
                if method=='GET':result=directory.listing(actor)
                elif method=='POST':result=directory.create(actor,headers.get('idempotency-key'),body)
                else:raise ApiError(404,'NOT_FOUND','Unknown endpoint')
                status,payload=200,{'ok':True,'data':result}
            else:
                match=re.fullmatch(r'/v1/campaigns/([a-z0-9][a-z0-9-]{0,63})/(.+)',path)
                guard(match,404,'NOT_FOUND','Unknown campaign')
                campaign_id=match.group(1)
                guard(repo.meta(campaign_id),404,'NOT_FOUND','Campaign not found')
                if match.group(2)=='join' and method=='POST':
                    status,payload=200,{'ok':True,'data':directory.join(actor,campaign_id,headers.get('idempotency-key'),body)}
                else:
                    photos=S3Photos(os.environ['PHOTO_BUCKET'],campaign_id) if os.environ.get('PHOTO_BUCKET') else None
                    maps=AmazonMaps(DynamoMapCache(os.environ['TABLE_NAME'],campaign_id),os.environ['MAP_KEY_NAME']) if os.environ.get('MAP_KEY_NAME') else None
                    status,payload=invoke(Service(repo.store(campaign_id),photos,identity,maps),actor,method,path,headers,body)
    except ApiError as e:
        status,payload=e.status,{'ok':False,'error':{'code':e.code,'message':e.message}}
    except Conflict:
        status,payload=409,{'ok':False,'error':{'code':'CONFLICT','message':'Campaign changed; refresh and retry'}}
    except Exception as e:
        print(json.dumps({"event":"request_failed","type":type(e).__name__,"requestId":getattr(context,"aws_request_id","unknown")}))
        status,payload=500,{"ok":False,"error":{"code":"INTERNAL","message":"Request failed; retry safely"}}
    if isinstance(payload,CertificateDownload):
        return {'statusCode':status,'headers':payload.headers(),'isBase64Encoded':True,'body':base64.b64encode(payload.pdf).decode('ascii')}
    return {"statusCode":status,"headers":{"content-type":"application/json"},"body":canonical(payload)}
