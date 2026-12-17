"""HTTP API Lambda: no local demo actor bypass in AWS."""
import json,os
from storage import DynamoStore,Conflict
from service import Service,ApiError,canonical,guard
from photos import S3Photos
from identity import CognitoIdentity

def dispatch(service,actor,method,path,headers,body):
    if method=="GET" and path=="/health": return 200,{"ok":True,"service":"WinterAid"}
    guard(bool(actor),401,"UNAUTHENTICATED","Sign in")
    prefix="/v1/campaigns/"+os.environ.get("CAMPAIGN_ID","winter-demo")
    guard(path.startswith(prefix+"/"),404,"NOT_FOUND","Unknown campaign")
    route=path[len(prefix):]
    if method=="GET" and route=="/account": return 200,{"ok":True,"data":service.account(actor)}
    if method=="GET" and route=="/messages": return 200,{"ok":True,"data":service.messages(actor)}
    if method=="POST" and route=="/uploads": return 200,{"ok":True,"data":service.upload(actor,body)}
    if method=="GET" and route=="/overview": return 200,{"ok":True,"data":service.overview(actor)}
    if method=="GET" and route=="/plans/preview": return 200,{"ok":True,"data":service.preview(actor)}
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
            photos=S3Photos(os.environ["PHOTO_BUCKET"],os.environ["CAMPAIGN_ID"]) if os.environ.get("PHOTO_BUCKET") else None
            identity=CognitoIdentity(headers.get('authorization','').removeprefix('Bearer ').removeprefix('bearer '))
            status,payload=invoke(Service(DynamoStore(os.environ["TABLE_NAME"],os.environ["CAMPAIGN_ID"]),photos,identity),actor,method,path,headers,body)
    except Exception as e:
        print(json.dumps({"event":"request_failed","type":type(e).__name__,"requestId":getattr(context,"aws_request_id","unknown")}))
        status,payload=500,{"ok":False,"error":{"code":"INTERNAL","message":"Request failed; retry safely"}}
    return {"statusCode":status,"headers":{"content-type":"application/json"},"body":canonical(payload)}
