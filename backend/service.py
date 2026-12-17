"""Domain commands; all material updates, idempotency and audit are atomic."""
import hashlib,json,time,uuid,copy,os
from decimal import Decimal
from domain.optimizer import optimize,greedy
from storage import Conflict

SKUS={"BLANKET","JACKET","SWEATER","SOCK_PAIR"}
PRIORITIES={"NORMAL","HIGH","CRITICAL"}

class ApiError(Exception):
    def __init__(self,status,code,message):
        super().__init__(message);self.status=status;self.code=code;self.message=message

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),default=lambda x:int(x) if isinstance(x,Decimal) and x==int(x) else str(x))

def guard(condition,status=400,code="INVALID_REQUEST",message="Invalid request"):
    if not condition: raise ApiError(status,code,message)

def qty(value,minimum=1):
    guard(type(value) is int and minimum<=value<=10000,message="Quantity must be a whole number within range")
    return value

def text_field(value,name,minimum=1,maximum=160):
    guard(isinstance(value,str) and minimum<=len(value.strip())<=maximum,message=f"{name} must be {minimum} to {maximum} characters")
    return value.strip()

def need(r): return max(0,int(r["target"]-r["received"]-r["externalReceived"]))
def unallocated(r): return max(0,need(r)-int(r["committed"]))
def overcommit(r): return max(0,int(r["committed"])-need(r))
def values(rows,prefix): return [v for k,v in rows.items() if k.startswith(prefix)]
def get(rows,key):
    if key not in rows: raise ApiError(404,"NOT_FOUND","Resource not found")
    return copy.deepcopy(rows[key])
def require(member,*roles): guard(member["role"] in roles,403,"FORBIDDEN","This role cannot perform that action")
def inventory_ok(s):
    fields=["available","reserved","inTransit","delivered","lostOrDamaged"]
    guard(all(s[f]>=0 for f in fields) and s["received"]==sum(s[f] for f in fields),409,"INVARIANT","Inventory would become inconsistent")

class Service:
    def __init__(self,store):self.store=store
    def email_enabled(self,member):
        sender=os.environ.get("NOTIFICATION_SENDER")
        return bool(sender) and (os.environ.get("SES_PRODUCTION_ACCESS")=="true" or member.get("email")==sender)
    def account(self,actor):
        member=get(self.store.snapshot(),"MEMBER#"+actor)
        return {key:member.get(key) for key in ("sub","role","displayName","active","shelterId","email","emailNotifications")}
    def messages(self,actor):
        rows=self.store.snapshot();member=self.member(rows,actor)
        contacts=[{k:m.get(k) for k in ("sub","displayName","role")} for m in values(rows,"MEMBER#") if m.get("active") and m["sub"]!=actor and m["sub"]!="winteraid-recovery-worker" and (member["role"]=="COORDINATOR" or m["role"]=="COORDINATOR")]
        messages=sorted((m for m in values(rows,"MESSAGE#") if actor in {m["senderSub"],m["recipientSub"]}),key=lambda m:(m["createdAt"],m["id"]))[-100:]
        return {"contacts":contacts,"messages":messages}
    def member(self,rows,actor):
        m=rows.get("MEMBER#"+actor)
        guard(m and m.get("active"),403,"FORBIDDEN","No active campaign membership")
        return m
    def overview(self,actor):
        rows=self.store.snapshot(); m=self.member(rows,actor); role=m["role"]
        stock=values(rows,"STOCK#"); reqs=values(rows,"REQ#"); pledges=values(rows,"PLEDGE#"); tasks=values(rows,"TASK#")
        if role=="DONOR": pledges=[p for p in pledges if p["donorSub"]==actor]; reqs=[]; tasks=[]; stock=[]
        elif role=="SHELTER": reqs=[r for r in reqs if r["shelterId"]==m["shelterId"]]; tasks=[t for t in tasks if t["shelterId"]==m["shelterId"]]; pledges=[]; stock=[]
        elif role=="VOLUNTEER": tasks=[t for t in tasks if t["status"]=="OPEN" or t.get("volunteerSub")==actor]; pledges=[]; stock=[]; reqs=[]
        return {"member":m,"campaign":rows["META"],"stock":stock,"requirements":[{**r,"need":need(r),"allocatable":unallocated(r),"overcommit":overcommit(r)} for r in reqs],"pledges":pledges,"tasks":tasks,"centers":values(rows,"CENTER#"),"shelters":values(rows,"SHELTER#"),"routes":values(rows,"ROUTE#") if role=="COORDINATOR" else [],"events":sorted((e for e in values(rows,"EVENT#") if int(e.get("revision",0))>=int(rows["META"].get("liveSinceRevision",0))),key=lambda e:e["timestamp"],reverse=True)[:12] if role=="COORDINATOR" else [],"shelterMembers":[{k:p.get(k) for k in ("sub","displayName","shelterId","active")} for p in values(rows,"MEMBER#") if p["role"]=="SHELTER"] if role=="COORDINATOR" else [],"pendingMembers":[{k:p.get(k) for k in ("sub","displayName","role","email")} for p in values(rows,"MEMBER#") if not p.get("active")] if role=="COORDINATOR" else [],"unreadMessages":sum(1 for msg in values(rows,"MESSAGE#") if msg["recipientSub"]==actor and not msg.get("readAt")),"emailEnabled":self.email_enabled(m)}
    def preview_data(self,rows):
        stocks=[{**s,"available":int(s["available"])} for s in values(rows,"STOCK#") if s["available"]>0]
        reqs=[{**r,"need":unallocated(r)} for r in values(rows,"REQ#") if unallocated(r)>0 and overcommit(r)==0]
        distances={(r["centerId"],r["shelterId"]):int(r["distanceM"]) for r in values(rows,"ROUTE#") if r["distanceM"]<=rows["META"]["radiusM"]}
        sources=sorted({r.get("source","COORDINATOR_ENTERED") for r in values(rows,"ROUTE#")})
        result={"revision":int(rows["META"]["revision"]),"routeSource":" + ".join(sources) if sources else "NO_ROUTES","baseline":greedy(stocks,reqs,distances),"optimized":optimize(stocks,reqs,distances)}
        result["digest"]=hashlib.sha256(canonical(result).encode()).hexdigest()
        return result
    def preview(self,actor):
        rows=self.store.snapshot(); require(self.member(rows,actor),"COORDINATOR"); return self.preview_data(rows)
    def repair_data(self,rows):
        releases=[]; holds=[]
        for r in sorted(values(rows,"REQ#"),key=lambda r:r["id"]):
            excess=overcommit(r)
            if not excess: continue
            # Open work changes first; custody already handed over never moves here.
            tasks=sorted((t for t in values(rows,"TASK#") if t["requirementId"]==r["id"] and t["status"] in {"OPEN","CLAIMED"}),key=lambda t:(t["status"]!="OPEN",t["id"]))
            for t in tasks:
                if not excess: break
                q=min(excess,int(t["quantity"]));excess-=q
                releases.append({"taskId":t["id"],"shelterId":t["shelterId"],"quantity":q,"remaining":int(t["quantity"])-q,"previousStatus":t["status"]})
            if excess: holds.append({"requirementId":r["id"],"shelterId":r["shelterId"],"quantity":excess,"reason":"IN_TRANSIT_REQUIRES_COORDINATOR_REVIEW"})
        result={"revision":int(rows["META"]["revision"]),"releases":releases,"holds":holds}
        result["digest"]=hashlib.sha256(canonical(result).encode()).hexdigest()
        return result
    def repair_preview(self,actor):
        rows=self.store.snapshot();require(self.member(rows,actor),"COORDINATOR");return self.repair_data(rows)
    def command(self,actor,key,action,body):
        guard(isinstance(key,str) and 8<=len(key)<=100,400,"IDEMPOTENCY_REQUIRED","Idempotency-Key required")
        guard(isinstance(body,dict))
        opkey=f"OP#{actor}#{key}"
        request_hash=hashlib.sha256(canonical([action,body]).encode()).hexdigest()
        for _ in range(4):
            rows=self.store.snapshot(); m=self.member(rows,actor)
            existing=rows.get(opkey)
            if existing:
                guard(int(existing.get("generation",0))==int(rows["META"].get("generation",0)),409,"PREVIOUS_CAMPAIGN_OPERATION","This request belongs to archived data. Refresh and start a new action.")
                guard(existing["hash"]==request_hash,409,"KEY_REUSED","Use a new key for a different action")
                return existing["result"]
            updates,result=self._apply(rows,m,actor,action,body)
            event={"action":action,"actor":m["displayName"],"timestamp":int(time.time()*1000),"summary":result.get("message",action),"revision":int(rows["META"]["revision"])+1}
            updates["EVENT#"+str(event["timestamp"])+"#"+uuid.uuid4().hex]=event
            updates[opkey]={"hash":request_hash,"result":result,"generation":int(rows["META"].get("generation",0)),"expiresAt":int(time.time())+7*86400}
            guard(len(updates)<=84,422,"PLAN_TOO_LARGE","Use a smaller allocation batch")
            try: self.store.commit(rows["META"]["revision"],updates);return result
            except Conflict:
                if action in {"approve","repair"}: raise ApiError(409,"STALE_PLAN","Generate and review a fresh plan")
        raise ApiError(409,"CONFLICT","The campaign changed; refresh and retry")
    def _apply(self,rows,m,actor,action,b):
        changes={}; identity=uuid.uuid4().hex[:12]
        if action=="campaign_settings":
            require(m,"COORDINATOR");meta=copy.deepcopy(rows["META"])
            name=text_field(b.get("name"),"Campaign name",maximum=80)
            radius=b.get("radiusM");minutes=b.get("claimMinutes")
            guard(type(radius) is int and 100<=radius<=500000,message="Service radius must be 0.1 to 500 km")
            guard(type(minutes) is int and 5<=minutes<=1440,message="Pickup claim window must be 5 minutes to 24 hours")
            meta.update(name=name,radiusM=radius,claimTtlSec=minutes*60)
            return {"META":meta},{"message":"Campaign settings saved"}
        if action=="create_location":
            require(m,"COORDINATOR");kind=b.get("kind")
            guard(kind in {"CENTER","SHELTER"});guard(b.get("checked") is True,message="Confirm that this is a real, checked location")
            limit=10 if kind=="CENTER" else 30
            guard(len(values(rows,kind+"#"))<limit,422,"PILOT_LIMIT",f"This campaign supports up to {limit} locations of this type")
            location={"id":identity,"name":text_field(b.get("name"),"Location name",maximum=100),"address":text_field(b.get("address"),"Public handover address",5,300),"verified":True,"source":"COORDINATOR_ENTERED"}
            return {kind+"#"+identity:location},{"id":identity,"message":"Collection center added" if kind=="CENTER" else "Shelter added"}
        if action=="save_route":
            require(m,"COORDINATOR");center=get(rows,"CENTER#"+str(b.get("centerId")));shelter=get(rows,"SHELTER#"+str(b.get("shelterId")))
            distance=b.get("distanceM")
            guard(center.get("verified") and shelter.get("verified") and b.get("checked") is True,message="Check both locations and the road distance")
            guard(type(distance) is int and 1<=distance<=2000000,message="Enter a positive checked road distance, up to 2,000 km")
            route={"centerId":center["id"],"shelterId":shelter["id"],"distanceM":distance,"source":"COORDINATOR_ENTERED"}
            return {f"ROUTE#{center['id']}#{shelter['id']}":route},{"message":"Road distance saved"}
        if action=="assign_shelter":
            require(m,"COORDINATOR");member=get(rows,"MEMBER#"+str(b.get("sub")));shelter=get(rows,"SHELTER#"+str(b.get("shelterId")))
            guard(member["role"]=="SHELTER" and member.get("active") and shelter.get("verified"),409,"INVALID_STATE","Approve the shelter membership first and select a verified shelter")
            if member.get("shelterId")!=shelter["id"]:
                guard(not any(t["shelterId"]==member.get("shelterId") and t["status"] in {"CLAIMED","PICKED_UP","ARRIVED"} for t in values(rows,"TASK#")),409,"ACTIVE_HANDOVER","Finish current handovers before changing the shelter assignment")
            member["shelterId"]=shelter["id"]
            return {"MEMBER#"+member["sub"]:member},{"message":"Shelter account linked to its verified location"}
        if action=="message":
            recipient=get(rows,"MEMBER#"+str(b.get("recipientSub")))
            guard(recipient.get("active") and recipient["sub"]!=actor and recipient["sub"]!="winteraid-recovery-worker",400,message="Choose an active recipient")
            guard(m["role"]=="COORDINATOR" or recipient["role"]=="COORDINATOR",403,"FORBIDDEN","Contact a campaign coordinator")
            text=b.get("text");guard(isinstance(text,str) and 1<=len(text.strip())<=2000,message="Write a message of 1 to 2,000 characters")
            message={"id":identity,"senderSub":actor,"senderName":m["displayName"],"recipientSub":recipient["sub"],"text":text.strip(),"createdAt":int(time.time()*1000),"readAt":None}
            changes["MESSAGE#"+identity]=message
            if self.email_enabled(recipient) and recipient.get("emailNotifications") and recipient.get("emailVerified") and recipient.get("email"):
                changes["OUTBOX#"+identity]={"id":identity,"recipientEmail":recipient["email"],"status":"PENDING","kind":"NEW_MESSAGE","createdAt":message["createdAt"]}
            return changes,{"message":"Message sent","id":identity}
        if action=="read_messages":
            sender=str(b.get("senderSub"))
            for msg in sorted(values(rows,"MESSAGE#"),key=lambda x:x["createdAt"],reverse=True)[:200]:
                if msg["recipientSub"]==actor and msg["senderSub"]==sender and not msg.get("readAt"):
                    msg=copy.deepcopy(msg);msg["readAt"]=int(time.time()*1000);changes["MESSAGE#"+msg["id"]]=msg
                    if len(changes)>=70:break
            return changes,{"message":"Conversation marked as read"}
        if action=="preferences":
            enabled=b.get("emailNotifications");guard(type(enabled) is bool)
            guard(not enabled or self.email_enabled(m),409,"EMAIL_NOT_CONFIGURED","Email notifications are awaiting AWS SES production access")
            guard(not enabled or m.get("emailVerified"),409,"EMAIL_UNVERIFIED","A verified account email is required")
            updated=copy.deepcopy(m);updated["emailNotifications"]=enabled
            return {"MEMBER#"+actor:updated},{"message":"Notification preferences saved"}
        if action=="approve_member":
            require(m,"COORDINATOR");pending=get(rows,"MEMBER#"+str(b.get("sub")))
            guard(not pending.get("active") and pending["role"] in {"VOLUNTEER","SHELTER"},409,"INVALID_STATE","This membership is not awaiting approval")
            if pending["role"]=="SHELTER":
                shelter=get(rows,"SHELTER#"+str(b.get("shelterId")));guard(shelter.get("verified"));pending["shelterId"]=shelter["id"]
            pending["active"]=True
            return {"MEMBER#"+pending["sub"]:pending},{"message":"Campaign membership approved"}
        if action=="repair":
            require(m,"COORDINATOR");plan=self.repair_data(rows)
            guard(b.get("revision")==plan["revision"] and b.get("digest")==plan["digest"],409,"STALE_PLAN","Generate and review a fresh repair")
            guard(plan["releases"],409,"EMPTY_PLAN","No uncollected excess can be released")
            for release in plan["releases"]:
                t=get(rows,"TASK#"+release["taskId"]);sk="STOCK#"+t["stockId"];rk="REQ#"+t["requirementId"]
                s=changes.get(sk) or get(rows,sk);r=changes.get(rk) or get(rows,rk);q=release["quantity"]
                s["reserved"]-=q;s["available"]+=q;r["committed"]-=q;inventory_ok(s)
                # A changed carrying commitment requires a fresh volunteer claim.
                t.update(quantity=release["remaining"],status="OPEN" if release["remaining"] else "CANCELLED",volunteerSub=None,claimExpiresAt=None)
                t["releasedQuantity"]=int(t.get("releasedQuantity",0))+q
                changes.update({sk:s,rk:r,"TASK#"+t["id"]:t})
            changes["PLAN#"+identity]={"id":identity,"snapshot":plan,"status":"REPAIR_APPROVED"}
            return changes,{"id":identity,"message":"Excess uncollected stock released; run allocation to review new destinations"}
        if action=="pledge":
            require(m,"DONOR"); center=get(rows,"CENTER#"+str(b.get("centerId")));sku=b.get("sku");q=qty(b.get("qty"))
            guard(center["verified"] and sku in SKUS)
            changes["PLEDGE#"+identity]={"id":identity,"donorSub":actor,"centerId":center["id"],"sku":sku,"pledged":q,"accepted":0,"status":"PLEDGED"}
            return changes,{"id":identity,"message":"Pledge submitted; stock not yet available"}
        if action=="receive":
            require(m,"COORDINATOR");p=get(rows,"PLEDGE#"+str(b.get("id")));guard(p["status"]=="PLEDGED",409,"ALREADY_RECEIVED","Pledge has already been received")
            a=qty(b.get("accepted"),0);r=qty(b.get("rejected",0),0);guard(a+r<=p["pledged"],message="Accepted plus rejected exceeds pledge")
            sid=p["centerId"]+"#"+p["sku"];sk="STOCK#"+sid
            s=copy.deepcopy(rows.get(sk,{"id":sid,"centerId":p["centerId"],"sku":p["sku"],"received":0,"available":0,"reserved":0,"inTransit":0,"delivered":0,"lostOrDamaged":0}))
            s["received"]+=a;s["available"]+=a; inventory_ok(s); p.update(accepted=a,rejected=r,unreceived=p["pledged"]-a-r,status="RECEIVED")
            changes.update({sk:s,"PLEDGE#"+p["id"]:p});return changes,{"message":f"Verified {a} items at collection center"}
        if action=="requirement":
            require(m,"SHELTER");guard(m.get("shelterId") and "SHELTER#"+m["shelterId"] in rows,409,"SHELTER_SETUP_REQUIRED","Ask a coordinator to link your account to a verified shelter")
            shelter=get(rows,"SHELTER#"+m["shelterId"]);sku=b.get("sku");priority=b.get("priority")
            guard(shelter["verified"] and sku in SKUS and priority in PRIORITIES)
            r={"id":identity,"shelterId":shelter["id"],"sku":sku,"priority":priority,"target":qty(b.get("qty")),"externalReceived":0,"received":0,"committed":0}
            return {"REQ#"+identity:r},{"id":identity,"message":"Requirement created"}
        if action=="external":
            require(m,"SHELTER","COORDINATOR");r=get(rows,"REQ#"+str(b.get("id")));guard(m["role"]=="COORDINATOR" or r["shelterId"]==m["shelterId"],403,"FORBIDDEN","Not your shelter")
            r["externalReceived"]+=qty(b.get("qty"))
            guard(r["externalReceived"]+r["received"]<=r["target"],message="Receipt exceeds target; contact coordinator")
            return {"REQ#"+r["id"]:r},{"message":"Demand updated; overcommitment flagged" if overcommit(r) else "External receipt recorded"}
        if action=="approve":
            require(m,"COORDINATOR"); plan=self.preview_data(rows)
            guard(b.get("revision")==plan["revision"] and b.get("digest")==plan["digest"],409,"STALE_PLAN","Generate and review a fresh plan")
            allocations=plan["optimized"]["allocations"];guard(allocations,409,"EMPTY_PLAN","No feasible allocation")
            for a in allocations:
                sk="STOCK#"+a["stockId"];rk="REQ#"+a["requirementId"]
                s=changes.get(sk) or get(rows,sk); r=changes.get(rk) or get(rows,rk);q=a["quantity"]
                guard(s["available"]>=q and unallocated(r)>=q,409,"CONFLICT","Allocation no longer feasible")
                s["available"]-=q;s["reserved"]+=q;r["committed"]+=q;inventory_ok(s)
                changes.update({sk:s,rk:r})
                while q:
                    chunk=min(q,40);q-=chunk;tid=uuid.uuid4().hex[:12]
                    changes["TASK#"+tid]={**a,"id":tid,"quantity":chunk,"status":"OPEN","volunteerSub":None}
            changes["PLAN#"+identity]={"id":identity,"snapshot":plan,"status":"APPROVED"}
            return changes,{"id":identity,"message":"Allocation approved atomically"}
        if action in {"claim","release","pickup","arrive","confirm","expire"}:
            t=get(rows,"TASK#"+str(b.get("id")));s=get(rows,"STOCK#"+t["stockId"]);r=get(rows,"REQ#"+t["requirementId"]);q=t["quantity"]
            if action=="claim":
                require(m,"VOLUNTEER");guard(t["status"]=="OPEN",409,"TASK_ALREADY_CLAIMED","Task no longer available");guard(not overcommit(r),409,"OVERCOMMITTED","Coordinator must review changed demand")
                guard(b.get("canCarry") is True,message="Confirm your carrying capacity")
                t.update(status="CLAIMED",volunteerSub=actor,claimExpiresAt=int(time.time())+int(rows["META"]["claimTtlSec"]))
            elif action=="release":
                require(m,"VOLUNTEER");guard(t["status"]=="CLAIMED" and t["volunteerSub"]==actor,409,"INVALID_STATE","Only an assigned uncollected task can be released");t.update(status="OPEN",volunteerSub=None,claimExpiresAt=None)
            elif action=="expire":
                require(m,"COORDINATOR");guard(t["status"]=="CLAIMED" and t["claimExpiresAt"]<=int(time.time()),409,"INVALID_STATE","Claim not expired");t.update(status="OPEN",volunteerSub=None,claimExpiresAt=None)
            elif action=="pickup":
                require(m,"COORDINATOR");guard(t["status"]=="CLAIMED" and t["claimExpiresAt"]>int(time.time()) and not overcommit(r),409,"INVALID_STATE","Claim expired or demand changed")
                guard(qty(b.get("confirmedQty"))==q,message="Confirm exact pickup quantity")
                s["reserved"]-=q;s["inTransit"]+=q;t["status"]="PICKED_UP";changes["STOCK#"+s["id"]]=s
            elif action=="arrive":
                require(m,"VOLUNTEER");guard(t["status"]=="PICKED_UP" and t["volunteerSub"]==actor,409,"INVALID_STATE","Invalid arrival");t["status"]="ARRIVED"
            else:
                require(m,"SHELTER");guard(m["shelterId"]==t["shelterId"],403,"FORBIDDEN","Not your shelter")
                guard(t["status"]=="ARRIVED" and qty(b.get("confirmedQty"))==q and need(r)>=q and r["committed"]>=q,409,"INVALID_STATE","Exact receipt cannot be confirmed; coordinator review required")
                s["inTransit"]-=q;s["delivered"]+=q;r["committed"]-=q;r["received"]+=q;t["status"]="COMPLETED";changes.update({"STOCK#"+s["id"]:s,"REQ#"+r["id"]:r})
            inventory_ok(s);changes["TASK#"+t["id"]]=t; return changes,{"message":t["status"].replace("_"," ").title(),"task":t}
        raise ApiError(404,"NOT_FOUND","Unknown command")
