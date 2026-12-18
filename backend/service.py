"""Domain commands; all material updates, idempotency and audit are atomic."""
import hashlib,json,time,uuid,copy,os,re,secrets
from decimal import Decimal
from domain.optimizer import optimize,greedy
from storage import Conflict
from catalog import categories,allowed_sku
from experience import team_rooms,reward_data,receipt_awards

SKUS={"BLANKET","JACKET","SWEATER","SOCK_PAIR"}
PRIORITIES={"NORMAL","HIGH","CRITICAL"}
STOCK_COUNTS=('received','available','reserved','inTransit','delivered','lostOrDamaged')
DELIVERY_TRANSITIONS={
    'claim':('VOLUNTEER','OPEN','CLAIMED'), 'release':('VOLUNTEER','CLAIMED','OPEN'),
    'expire':('COORDINATOR','CLAIMED','OPEN'), 'pickup':('COORDINATOR','CLAIMED','PICKED_UP'),
    'decline_pickup':('COORDINATOR','CLAIMED','OPEN'),
    'arrive':('VOLUNTEER','PICKED_UP','ARRIVED'), 'verify_handover':('VOLUNTEER','ARRIVED','ARRIVED'),
    'reset_handover':('COORDINATOR','ARRIVED','ARRIVED'), 'confirm':('SHELTER','ARRIVED','COMPLETED'),
}
CAMPAIGN_INTAKE_ACTIONS={'pledge','edit_pledge','check_in_donation','requirement','receive','approve'}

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

def allocation_cap(value):
    guard(value is None or type(value) is int and 1<=value<=20,message='A bounded allocation must use 1 to 20 units')
    return value

def text_field(value,name,minimum=1,maximum=160):
    guard(isinstance(value,str) and minimum<=len(value.strip())<=maximum,message=f"{name} must be {minimum} to {maximum} characters")
    return value.strip()

def need(r): return 0 if r.get('cancelledAt') else max(0,int(r["target"]-r["received"]-r["externalReceived"]))
def unallocated(r): return max(0,need(r)-int(r["committed"]))
def overcommit(r): return max(0,int(r["committed"])-need(r))
def values(rows,prefix): return [v for k,v in rows.items() if k.startswith(prefix)]
def get(rows,key):
    if key not in rows: raise ApiError(404,"NOT_FOUND","Resource not found")
    return copy.deepcopy(rows[key])
def require(member,*roles): guard(member["role"] in roles,403,"FORBIDDEN","This role cannot perform that action")
def inventory_ok(s):
    fields=STOCK_COUNTS[1:]
    guard(all(s[f]>=0 for f in fields) and s["received"]==sum(s[f] for f in fields),409,"INVARIANT","Inventory would become inconsistent")

def donation_ok(p):
    quantities=[int(p.get(f,0)) for f in ('reservedQty','inTransitQty','deliveredQty')]
    guard(all(q>=0 for q in quantities) and sum(quantities)<=int(p.get('accepted',0)),409,'INVARIANT','Donation custody would become inconsistent')

def inventory_movements(rows,updates):
    movements=[]
    for key,stock in updates.items():
        if not key.startswith('STOCK#'):continue
        previous=rows.get(key,{})
        counts={field:{'before':int(previous.get(field,0)),'after':int(stock.get(field,0))}
                for field in STOCK_COUNTS if previous.get(field,0)!=stock.get(field,0)}
        if counts:movements.append({'stockId':stock['id'],'centerId':stock['centerId'],'sku':stock['sku'],'counts':counts})
    return movements

def handover_location_allowed(member,shelter_id,tasks):
    if member['role']=='COORDINATOR':return True
    if member['role']=='SHELTER':return member.get('shelterId')==shelter_id
    return member['role']=='VOLUNTEER' and any(t['shelterId']==shelter_id and t.get('volunteerSub')==member['sub']
        and t['status'] in {'CLAIMED','PICKED_UP','ARRIVED'} for t in tasks)

def reserve_donations(rows,changes,stock,quantity,strict):
    contributions=[];remaining=quantity
    for original in sorted(values(rows,'PLEDGE#'),key=lambda p:(p.get('receivedAt',0),p['id'])):
        if original['centerId']!=stock['centerId'] or original['sku']!=stock['sku'] or original['status']!='RECEIVED':continue
        key='PLEDGE#'+original['id'];p=changes.get(key) or get(rows,key)
        available=int(p['accepted'])-sum(int(p.get(f,0)) for f in ('reservedQty','inTransitQty','deliveredQty'))
        take=min(remaining,available)
        if take:
            p['reservedQty']=int(p.get('reservedQty',0))+take;donation_ok(p);changes[key]=p
            contributions.append({'pledgeId':p['id'],'donorSub':p['donorSub'],'quantity':take});remaining-=take
        if not remaining or (strict and len(contributions)==10):break
    guard(not strict or not remaining or len(contributions)==10,409,'DONATION_LEDGER_MISSING','Received stock needs a recorded donor intake before allocation')
    return contributions

def release_donations(rows,changes,task,quantity):
    left=quantity;contributions=copy.deepcopy(task.get('donations',[]))
    for part in reversed(contributions):
        take=min(left,int(part['quantity']))
        if take:
            key='PLEDGE#'+part['pledgeId'];p=changes.get(key) or get(rows,key)
            p['reservedQty']=int(p.get('reservedQty',0))-take;donation_ok(p);changes[key]=p
            part['quantity']-=take;left-=take
        if not left:break
    return [part for part in contributions if part['quantity']>0]

class Service:
    def __init__(self,store,photos=None,identity=None,maps=None):self.store=store;self.photos=photos;self.identity=identity;self.maps=maps
    def upload(self,actor,body):
        rows=self.store.snapshot();member=self.member(rows,actor)
        guard(isinstance(body,dict))
        purpose=body.get('purpose','donations')
        guard(isinstance(purpose,str) and purpose in {'donations','avatars','campaign-covers'})
        if purpose=='donations':require(member,'DONOR')
        if purpose=='campaign-covers':require(member,'COORDINATOR')
        guard(self.photos is not None,503,'PHOTOS_UNAVAILABLE','Photo uploads are not configured in this environment')
        return self.photos.upload(actor,purpose,body.get('contentType'))
    def location_proposals(self,actor):
        rows=self.store.snapshot();member=get(rows,'MEMBER#'+actor)
        guard(member['role']=='SHELTER' and member.get('emailVerified') or member['role']=='COORDINATOR' and member.get('active'),403,'FORBIDDEN','Shelter members and coordinators can review location setup')
        proposals=[p for p in values(rows,'LOCATION_PROPOSAL#') if member['role']=='COORDINATOR' or p['memberSub']==actor]
        current=rows.get('SHELTER#'+str(member.get('shelterId') or member.get('preferredShelterId')))
        return {'proposals':sorted(proposals,key=lambda p:p['createdAt'],reverse=True),'current':current,'canReview':member['role']=='COORDINATOR'}
    def map_config(self,actor):
        rows=self.store.snapshot();member=get(rows,'MEMBER#'+actor)
        guard(member.get('active') or member['role']=='SHELTER' and member.get('emailVerified'),403,'FORBIDDEN','Verify your account before setting up a map pin')
        guard(self.maps is not None,503,'MAPS_UNAVAILABLE','AWS maps are not configured in this environment')
        return self.maps.config()
    def geocode_shelter_proposal(self,actor,body):
        rows=self.store.snapshot();member=get(rows,'MEMBER#'+actor)
        guard(member['role']=='SHELTER' and member.get('emailVerified'),403,'FORBIDDEN','A verified shelter signup is required')
        guard(isinstance(body,dict));address=text_field(body.get('address'),'Public handover address',5,200)
        guard(self.maps is not None,503,'MAPS_UNAVAILABLE','AWS maps are not configured in this environment')
        return self.maps.geocode({'name':'Proposed shelter location','address':address})
    def geocode_location(self,actor,body):
        rows=self.store.snapshot();require(self.member(rows,actor),'COORDINATOR');guard(isinstance(body,dict))
        kind=body.get('kind');guard(kind in {'CENTER','SHELTER'})
        location=get(rows,kind+'#'+str(body.get('id')));guard(location.get('verified'))
        guard(self.maps is not None,503,'MAPS_UNAVAILABLE','AWS maps are not configured in this environment')
        return self.maps.geocode(location)
    def map_route(self,actor,center_id,shelter_id,mode):
        rows=self.store.snapshot();member=self.member(rows,actor)
        tasks=[task for task in values(rows,'TASK#') if task['centerId']==center_id]
        guard(handover_location_allowed(member,shelter_id,tasks),403,'FORBIDDEN','This route is available to its authorized handover team')
        center=get(rows,'CENTER#'+center_id);shelter=get(rows,'SHELTER#'+shelter_id)
        guard(center.get('verified') and shelter.get('verified'),message='Both handover locations must be checked')
        allowed=member['role']=='COORDINATOR' or 'ROUTE#'+center_id+'#'+shelter_id in rows or any(t['shelterId']==shelter_id for t in tasks)
        guard(allowed,403,'FORBIDDEN','Ask the coordinator to check this campaign route first')
        guard(self.maps is not None,503,'MAPS_UNAVAILABLE','AWS maps are not configured in this environment')
        return self.maps.route(center,shelter,mode)
    def email_enabled(self,member):
        sender=os.environ.get("NOTIFICATION_SENDER")
        return bool(sender) and (os.environ.get("SES_PRODUCTION_ACCESS")=="true" or member.get("email")==sender)
    def account(self,actor):
        member=get(self.store.snapshot(),"MEMBER#"+actor)
        return {**{key:member.get(key) for key in ("sub","role","displayName","active","shelterId","email","emailNotifications")},"mapsEnabled":self.maps is not None}
    def visible_announcements(self,rows,member):
        actor=member['sub']
        visible=[]
        for announcement in values(rows,'ANNOUNCEMENT#'):
            if member['role']!='COORDINATOR' and announcement['audience'] not in {'ALL',member['role']}:continue
            addressed=announcement['audience'] in {'ALL',member['role']} and announcement.get('senderSub')!=actor
            unread=addressed and f"ANNOUNCEMENT_READ#{actor}#{announcement['id']}" not in rows
            visible.append({**announcement,'unread':unread})
        return sorted(visible,key=lambda item:(item['createdAt'],item['id']),reverse=True)

    def messages(self,actor):
        rows=self.store.snapshot();member=self.member(rows,actor)
        contacts=[{k:m.get(k) for k in ("sub","displayName","role")} for m in values(rows,"MEMBER#") if m.get("active") and m["sub"]!=actor and m["sub"]!="winteraid-recovery-worker" and (member["role"]=="COORDINATOR" or m["role"]=="COORDINATOR")]
        allowed_peers={p["sub"] for p in contacts}
        messages=sorted((m for m in values(rows,"MESSAGE#") if (m["recipientSub"]==actor and m["senderSub"] in allowed_peers) or (m["senderSub"]==actor and m["recipientSub"] in allowed_peers)),key=lambda m:(m["createdAt"],m["id"]))[-100:]
        announcements=self.visible_announcements(rows,member)
        rooms=team_rooms(rows,actor)
        by_room={}
        for message in values(rows,'CHAT#'):by_room.setdefault(message['roomKey'],[]).append(message)
        for room in rooms:
            chat=by_room.get(room['key'],[])
            marker=rows.get('READ#'+actor+'#'+room['key'],{}).get('revision',0)
            latest=max(chat,key=lambda msg:msg['sequence'],default=None)
            room.update(unread=sum(msg['senderSub']!=actor and msg['sequence']>marker for msg in chat),
                        lastMessage=latest['text'] if latest else '',lastSequence=latest['sequence'] if latest else 0,
                        lastMessageAt=latest['createdAt'] if latest else None)
        rooms.sort(key=lambda r:(-r['lastSequence'],r['title']))
        return {"contacts":contacts,"messages":messages,"rooms":rooms,"announcements":sorted(announcements,key=lambda a:not a['unread'])[:30],"unreadAnnouncements":sum(a['unread'] for a in announcements),"canAnnounce":member['role']=='COORDINATOR'}
    def chat(self,actor,kind,entity_id,before=None):
        rows=self.store.snapshot();self.member(rows,actor);key=kind+':'+entity_id
        room=next((r for r in team_rooms(rows,actor) if r['key']==key),None)
        guard(room,403,'FORBIDDEN','Only the assigned participants can open this conversation')
        guard(before is None or (isinstance(before,str) and before.isdigit() and len(before)<=16),message='Invalid message cursor')
        messages=sorted((msg for msg in values(rows,'CHAT#') if msg['roomKey']==key and (before is None or msg['sequence']<int(before))),key=lambda m:m['sequence'])
        page=messages[-50:]
        return {'room':room,'messages':page,'olderCursor':str(page[0]['sequence']) if len(messages)>50 else None}
    def task_view(self,rows,task,member):
        view=copy.deepcopy(task)
        view['handoverQrAvailable']=bool(task.get('handoverQrToken'))
        if not (member['role']=='SHELTER' and member.get('shelterId')==task['shelterId'] and task['status']=='ARRIVED' and not task.get('handoverVerifiedAt')):
            view.pop('handoverCode',None)
            view.pop('handoverQrToken',None)
        if member['role']!='COORDINATOR':
            view.pop('handoverResets',None)
            for part in view.get('donations',[]):part.pop('donorSub',None)
            for event in view.get('history',[]):event.pop('reason',None)
        view['volunteerName']=rows.get('MEMBER#'+str(task.get('volunteerSub')),{}).get('displayName')
        keys=[]
        for part in task.get('donations',[]):
            pledge=rows.get('PLEDGE#'+part['pledgeId'],{})
            if member['role']=='COORDINATOR' or task.get('volunteerSub')==member['sub'] or member.get('shelterId')==task['shelterId'] or pledge.get('listingVisible'):
                keys.extend(pledge.get('photoKeys',[]))
        view['itemPhotos']=self.photos.urls(keys[:3]) if self.photos else []
        return view
    def member(self,rows,actor):
        m=rows.get("MEMBER#"+actor)
        guard(m and m.get("active"),403,"FORBIDDEN","No active campaign membership")
        return m
    def contribution_certificate(self,actor):
        from certificates import CertificateDownload,ContributionCertificate,UnsupportedCertificateText,render_certificate

        rows=self.store.snapshot()
        member=self.member(rows,actor)
        require(member,'DONOR','VOLUNTEER')
        role=member['role']
        awards=[award for award in receipt_awards(rows)[role].get(actor,[])
                if award.get('confirmedAt') and int(award['confirmedAt'])>0 and award['quantity']>0]
        guard(awards,409,'NO_CONFIRMED_CONTRIBUTIONS','A certificate is available after a shelter confirms your first contribution')
        campaign=rows['META']
        name=member['displayName']
        campaign_name=campaign.get('name') or 'WinterAid relief campaign'
        dates=[int(award['confirmedAt']) for award in awards]
        sources=sorted((award['id'],award['quantity'],int(award['confirmedAt'])) for award in awards)
        reference=hashlib.sha256(canonical([self.store.campaign_id,actor,role,name,campaign_name,sources]).encode()).hexdigest()[:16].upper()
        certificate=ContributionCertificate(name,campaign_name,role,
            len({award.get('pledgeId',award['taskId']) for award in awards}),sum(award['quantity'] for award in awards),
            min(dates),max(dates),reference,campaign.get('mode')!='LIVE')
        try:return CertificateDownload(render_certificate(certificate),name)
        except UnsupportedCertificateText as error:
            raise ApiError(422,'CERTIFICATE_TEXT_UNSUPPORTED','This name contains characters the current certificate fonts cannot print. Contact WinterAid Support for help.') from error
    def overview(self,actor):
        rows=self.store.snapshot();m=self.member(rows,actor);role=m['role']
        all_tasks=values(rows,'TASK#');all_pledges=values(rows,'PLEDGE#')
        stock=values(rows,'STOCK#');reqs=values(rows,'REQ#');pledges=all_pledges;tasks=all_tasks
        if role=='DONOR':pledges=[p for p in pledges if p['donorSub']==actor];reqs=[];tasks=[];stock=[]
        elif role=='SHELTER':reqs=[r for r in reqs if r['shelterId']==m.get('shelterId')];tasks=[t for t in tasks if t['shelterId']==m.get('shelterId')];pledges=[];stock=[]
        elif role=='VOLUNTEER':tasks=[t for t in tasks if t['status']=='OPEN' or t.get('volunteerSub')==actor];pledges=[];stock=[];reqs=[]
        incoming_alerts=[]
        if role == 'SHELTER':
            incoming_alerts = [
                {'taskId': task['id'], 'sku': task['sku'], 'quantity': task['quantity'],
                 'centerId': task['centerId'], 'status': task['status']}
                for task in sorted(tasks, key=lambda item: (item.get('trackingStartedAt', 0), item['id']), reverse=True)
                if task.get('trackingStartedAt') and task['status'] not in {'COMPLETED', 'CANCELLED'}
                and not (task['status']=='ARRIVED' and task.get('verificationRequired'))
                and f"DELIVERY_ALERT_READ#{actor}#{task['id']}" not in rows
            ]
        pledge_views=[]
        for p in pledges:
            tracking=[{'id':t['id'],'status':t['status'],'quantity':next(part['quantity'] for part in t.get('donations',[]) if part['pledgeId']==p['id']),'shelterName':rows.get('SHELTER#'+t['shelterId'],{}).get('name','Shelter'),'volunteerName':rows.get('MEMBER#'+str(t.get('volunteerSub')),{}).get('displayName'),'history':[{key:value for key,value in event.items() if key!='reason'} for event in t.get('history',[])],'handoverVerifiedAt':t.get('handoverVerifiedAt')} for t in all_tasks if any(part['pledgeId']==p['id'] for part in t.get('donations',[]))]
            pledge_views.append({**p,'photos':self.photos.urls(p.get('photoKeys',[])) if self.photos else [],'tracking':tracking})
        public_requirements=[]
        shelters=values(rows,'SHELTER#')
        authorized_locations={s['id'] for s in shelters if handover_location_allowed(m,s['id'],tasks)}
        for r in values(rows,'REQ#'):
            shelter=rows.get('SHELTER#'+r['shelterId'])
            verified_member=any(person['role']=='SHELTER' and person.get('active') and person.get('shelterId')==r['shelterId'] and (rows['META'].get('mode')!='LIVE' or (person.get('identityVerified') and person.get('contactVerified'))) for person in values(rows,'MEMBER#'))
            if shelter and shelter.get('verified') and verified_member and unallocated(r)>0:
                public_requirements.append({'id':r['id'],'sku':r['sku'],'priority':r['priority'],'need':unallocated(r),'shelterName':shelter['name'],'address':shelter.get('address','') if shelter['id'] in authorized_locations else ''})
        own_pledges=[p for p in all_pledges if p['donorSub']==actor]
        delivered=sum(int(p.get('deliveredQty',0)) for p in own_pledges)
        completed=[t for t in all_tasks if t.get('volunteerSub')==actor and t['status']=='COMPLETED']
        stats={'donatedItemsDelivered':delivered,'completedDeliveries':len(completed),'deliveredItemsCarried':sum(int(t['quantity']) for t in completed),'badge':'Warmth delivered' if delivered else 'Verified volunteer' if completed else 'Community member'}
        rewards=reward_data(rows,actor,self.photos.url if self.photos else None);stats['points']=rewards['points']
        if rewards['points']:stats['badge']=rewards['badge']
        listings=[]
        for pledge in all_pledges:
            if not pledge.get('listingVisible') or pledge['status'] not in {'PLEDGED','RECEIVED'}:continue
            available=int(pledge['pledged']) if pledge['status']=='PLEDGED' else int(pledge['accepted'])-sum(int(pledge.get(k,0)) for k in ('reservedQty','inTransitQty','deliveredQty'))
            if available<=0:continue
            public={k:pledge.get(k) for k in ('id','title','description','condition','centerId','sku','pledged','accepted','status','createdAt')}
            public.update(availableQuantity=available,isOwn=pledge['donorSub']==actor,photos=self.photos.urls(pledge.get('photoKeys',[])) if self.photos else [])
            listings.append(public)
        profile={**m,'photoUrl':self.photos.url(m['photoKey']) if self.photos and m.get('photoKey') else None,'stats':stats}
        campaign={k:v for k,v in rows['META'].items() if k!='coverKey'}
        cover=rows['META'].get('coverKey')
        if cover and self.photos:campaign['coverUrl']=self.photos.url(cover)
        return {'member':m,'profile':profile,'campaign':campaign,'stock':stock,
            'incomingDeliveryAlerts':incoming_alerts[:20],
            'requirements':[{**r,'need':need(r),'allocatable':unallocated(r),'overcommit':overcommit(r)} for r in reqs],
            'globalRequirements':public_requirements,'categories':categories(rows),'pledges':pledge_views,'tasks':[self.task_view(rows,t,m) for t in tasks],'listings':sorted(listings,key=lambda p:p.get('createdAt') or 0,reverse=True),'rewards':rewards,
            'centers':values(rows,'CENTER#'),'shelters':[s if s['id'] in authorized_locations else {key:s[key] for key in ('id','name','verified')} for s in shelters],
            'routes':values(rows,'ROUTE#') if role=='COORDINATOR' else [],
            'events':[self.audit_summary(e) for e in self.audit_entries(rows)[:12]] if role=='COORDINATOR' else [],
            'shelterMembers':[{k:p.get(k) for k in ('sub','displayName','shelterId','active','identityVerified','contactVerified')} for p in values(rows,'MEMBER#') if p['role']=='SHELTER'] if role=='COORDINATOR' else [],
            'pendingMembers':[{k:p.get(k) for k in ('sub','displayName','role','email','emailVerified','preferredShelterId')} for p in values(rows,'MEMBER#') if not p.get('active')] if role=='COORDINATOR' else [],
            'supportRequests':[p for p in values(rows,'SUPPORT#') if role=='COORDINATOR' or p['memberSub']==actor],
            'notices':sorted((n for n in values(rows,'NOTICE#') if n['recipientSub']==actor),key=lambda n:n['createdAt'],reverse=True)[:30],
            'unreadAnnouncements':sum(a['unread'] for a in self.visible_announcements(rows,m)),
            'unreadMessages':sum(1 for msg in values(rows,'MESSAGE#') if msg['recipientSub']==actor and not msg.get('readAt') and rows.get('MEMBER#'+msg['senderSub'],{}).get('active') and (role=='COORDINATOR' or rows.get('MEMBER#'+msg['senderSub'],{}).get('role')=='COORDINATOR'))+sum(1 for room in team_rooms(rows,actor) for msg in values(rows,'CHAT#') if msg['roomKey']==room['key'] and msg['senderSub']!=actor and msg['sequence']>rows.get('READ#'+actor+'#'+room['key'],{}).get('revision',0)),
            'emailEnabled':self.email_enabled(m),'photosEnabled':self.photos is not None,'mapsEnabled':self.maps is not None,'smsEnabled':False}
    @staticmethod
    def audit_summary(event):
        return {field:event[field] for field in ('action','actor','timestamp','summary','revision')}
    @staticmethod
    def audit_entries(rows):
        first_revision=int(rows['META'].get('liveSinceRevision',0))
        return sorted((e for e in values(rows,'EVENT#') if int(e.get('revision',0))>=first_revision),
                      key=lambda e:e.get('revision',0),reverse=True)
    def audit(self,actor,inventory_only=False,before=None):
        rows=self.store.snapshot();require(self.member(rows,actor),'COORDINATOR')
        entries=[event for event in self.audit_entries(rows)
                 if (not inventory_only or event.get('inventory')) and (before is None or event['revision']<before)]
        page=[{**self.audit_summary(event),'inventory':event.get('inventory',[]),'reference':event.get('reference')}
              for event in entries[:25]]
        return {'entries':page,'olderCursor':str(page[-1]['revision']) if len(entries)>25 else None}
    def preview_data(self,rows,max_units=None):
        stocks=[{**s,"available":int(s["available"])} for s in values(rows,"STOCK#") if s["available"]>0]
        reqs=[{**r,"need":unallocated(r)} for r in values(rows,"REQ#") if unallocated(r)>0 and overcommit(r)==0]
        distances={(r["centerId"],r["shelterId"]):int(r["distanceM"]) for r in values(rows,"ROUTE#") if r["distanceM"]<=rows["META"]["radiusM"]}
        sources=sorted({r.get("source","COORDINATOR_ENTERED") for r in values(rows,"ROUTE#")})
        result={"revision":int(rows["META"]["revision"]),"routeSource":" + ".join(sources) if sources else "NO_ROUTES","baseline":greedy(stocks,reqs,distances,max_units),"optimized":optimize(stocks,reqs,distances,max_units)}
        if max_units is not None:result['maxUnits']=max_units
        result["digest"]=hashlib.sha256(canonical(result).encode()).hexdigest()
        return result
    def preview(self,actor,max_units=None):
        rows=self.store.snapshot(); require(self.member(rows,actor),"COORDINATOR"); return self.preview_data(rows,allocation_cap(max_units))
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
            rows=self.store.snapshot(); m=get(rows,'MEMBER#'+actor) if action=='propose_shelter_location' else self.member(rows,actor)
            existing=rows.get(opkey)
            if existing:
                guard(int(existing.get("generation",0))==int(rows["META"].get("generation",0)),409,"PREVIOUS_CAMPAIGN_OPERATION","This request belongs to archived data. Refresh and start a new action.")
                guard(existing["hash"]==request_hash,409,"KEY_REUSED","Use a new key for a different action")
                return existing["result"]
            guard(action not in CAMPAIGN_INTAKE_ACTIONS or rows['META'].get('status','ACTIVE')=='ACTIVE',
                  409,'CAMPAIGN_CLOSED','This campaign has closed intake and new allocations')
            updates,result=self._apply(rows,m,actor,action,body)
            event={"action":action,"actor":m["displayName"],"timestamp":int(time.time()*1000),"summary":result.get("message",action),"revision":int(rows["META"]["revision"])+1}
            movements=inventory_movements(rows,updates)
            if movements:
                event['inventory']=movements
                event['reference']=result.get('id') or body.get('id') or next((key.removeprefix('PLAN#') for key in updates if key.startswith('PLAN#')),None)
            updates["EVENT#"+str(event["timestamp"])+"#"+uuid.uuid4().hex]=event
            updates[opkey]={"hash":request_hash,"result":result,"generation":int(rows["META"].get("generation",0)),"expiresAt":int(time.time())+7*86400}
            guard(len(updates)<=84,422,"PLAN_TOO_LARGE","For large allocations, generate a bounded plan of up to 20 units")
            try: self.store.commit(rows["META"]["revision"],updates);return result
            except Conflict:continue
        raise ApiError(409,"CONFLICT","The campaign changed; refresh and retry")
    def _apply(self,rows,m,actor,action,b):
        changes={}; identity=uuid.uuid4().hex[:12]
        if action=='reopen_claim':action='expire'
        if action=='propose_shelter_location':
            from maps import coordinate_e6
            guard(m['role']=='SHELTER' and m.get('emailVerified'),403,'FORBIDDEN','Only verified shelter accounts can propose their location')
            guard(b.get('checked') is True,message='Confirm that the pin and public handover address describe your actual shelter')
            guard(not any(p['memberSub']==actor and p['status']=='PENDING' for p in values(rows,'LOCATION_PROPOSAL#')),409,'PROPOSAL_PENDING','Your location proposal is already waiting for coordinator review')
            proposal={'id':identity,'memberSub':actor,'memberName':m['displayName'],'shelterId':m.get('shelterId') or m.get('preferredShelterId'),'name':text_field(b.get('name'),'Shelter name',1,100),'address':text_field(b.get('address'),'Public handover address',5,200),'latitudeE6':coordinate_e6(b.get('latitude'),True),'longitudeE6':coordinate_e6(b.get('longitude')),'status':'PENDING','createdAt':int(time.time()*1000)}
            return {'LOCATION_PROPOSAL#'+identity:proposal},{'id':identity,'message':'Shelter location submitted for coordinator review; it is not a verified handover point yet'}
        if action=='review_shelter_location':
            require(m,'COORDINATOR');proposal=get(rows,'LOCATION_PROPOSAL#'+str(b.get('id')))
            guard(proposal['status']=='PENDING',409,'ALREADY_REVIEWED','This proposal has already been reviewed')
            approved=b.get('approved');guard(type(approved) is bool)
            if approved:
                guard(b.get('checked') is True,message='Check the actual public handover address and map pin before approving')
                representative=get(rows,'MEMBER#'+proposal['memberSub']);guard(representative['role']=='SHELTER')
                guard(proposal.get('shelterId')==(representative.get('shelterId') or representative.get('preferredShelterId')),409,'STALE_LOCATION_PROPOSAL','The shelter assignment changed; return this proposal and request a new one')
                sid=representative.get('shelterId') or representative.get('preferredShelterId') or identity
                guard('SHELTER#'+sid in rows or len(values(rows,'SHELTER#'))<30,422,'PILOT_LIMIT','This campaign supports up to 30 shelters')
                location=copy.deepcopy(rows.get('SHELTER#'+sid,{'id':sid}))
                if location.get('address')!=proposal['address']:
                    guard(not any(t['shelterId']==sid and t['status'] in {'PICKED_UP','ARRIVED'} for t in values(rows,'TASK#')),409,'ACTIVE_HANDOVER','Finish in-transit handovers before changing the shelter address')
                location.update({k:proposal[k] for k in ('name','address','latitudeE6','longitudeE6')})
                location.update(verified=True,coordinatesVerified=True,coordinatesCheckedBy=actor,coordinatesCheckedAt=int(time.time()*1000),source='SHELTER_PROPOSED_COORDINATOR_CHECKED')
                changes['SHELTER#'+sid]=location;proposal['approvedShelterId']=sid
                representative['preferredShelterId']=sid
                if representative.get('active') and not representative.get('shelterId'):representative['shelterId']=sid
                changes['MEMBER#'+representative['sub']]=representative
            proposal.update(status='APPROVED' if approved else 'REJECTED',reviewedBy=actor,reviewedAt=int(time.time()*1000),reviewNote=text_field(b.get('note',''),'Review note',0,300))
            changes['LOCATION_PROPOSAL#'+proposal['id']]=proposal
            return changes,{'message':'Shelter location approved; membership identity/contact approval is still separate' if approved else 'Location proposal returned to the shelter'}
        if action=='update_location':
            require(m,'COORDINATOR');kind=b.get('kind');guard(kind in {'CENTER','SHELTER'});guard(b.get('checked') is True,message='Check the actual public handover location before saving')
            location=get(rows,kind+'#'+str(b.get('id')));address=text_field(b.get('address'),'Public handover address',5,300)
            if address!=location.get('address'):
                guard(not any(t['status'] in {'PICKED_UP','ARRIVED'} and t['centerId' if kind=='CENTER' else 'shelterId']==location['id'] for t in values(rows,'TASK#')),409,'ACTIVE_HANDOVER','Finish in-transit handovers before changing this address')
                for key in ('latitudeE6','longitudeE6','coordinatesVerified','coordinatesCheckedBy','coordinatesCheckedAt'):location.pop(key,None)
            location.update(name=text_field(b.get('name'),'Location name',1,100),address=address,verified=True)
            return {kind+'#'+location['id']:location},{'message':'Public handover address updated; recheck its map pin if the address changed'}
        if action=='save_coordinates':
            from maps import coordinate_e6
            require(m,'COORDINATOR');kind=b.get('kind');guard(kind in {'CENTER','SHELTER'})
            guard(b.get('checked') is True,message='Check that this map pin matches the real public handover address')
            location=get(rows,kind+'#'+str(b.get('id')));guard(location.get('verified'))
            location.update(latitudeE6=coordinate_e6(b.get('latitude'),True),longitudeE6=coordinate_e6(b.get('longitude')),coordinatesVerified=True,coordinatesCheckedBy=actor,coordinatesCheckedAt=int(time.time()*1000))
            return {kind+'#'+location['id']:location},{'message':'Checked handover map pin saved'}
        if action=='leaderboard_preferences':
            require(m,'DONOR','VOLUNTEER');enabled=b.get('enabled');guard(type(enabled) is bool)
            member=copy.deepcopy(m);member['leaderboardOptIn']=enabled
            return {'MEMBER#'+actor:member},{'message':'Your shortened name and profile photo are visible on this campaign leaderboard' if enabled else 'Your leaderboard profile is private'}
        if action in {'chat_message','read_chat'}:
            kind=b.get('kind');entity_id=b.get('entityId');guard(kind in {'DONATION','TASK'} and isinstance(entity_id,str))
            key=kind+':'+entity_id
            guard(any(r['key']==key for r in team_rooms(rows,actor)),403,'FORBIDDEN','Only assigned participants can use this chat')
            if action=='read_chat':
                return {'READ#'+actor+'#'+key:{'revision':int(rows['META']['revision'])}},{'message':'Conversation marked as read'}
            text=text_field(b.get('text'),'Message',1,2000)
            message={'id':identity,'roomKey':key,'senderSub':actor,'senderName':m['displayName'],'text':text,'createdAt':int(time.time()*1000),'sequence':int(rows['META']['revision'])+1}
            changes={'CHAT#'+key+'#'+identity:message}
            room=next(r for r in team_rooms(rows,actor) if r['key']==key)
            for person in room['participants']:
                recipient=rows['MEMBER#'+person['sub']]
                if recipient['sub']!=actor and self.email_enabled(recipient) and recipient.get('emailNotifications') and recipient.get('emailVerified'):
                    out_id=identity+'-'+recipient['sub']
                    changes['OUTBOX#'+out_id]={'id':out_id,'recipientSub':recipient['sub'],'recipientEmail':recipient['email'],'status':'PENDING','kind':'NEW_MESSAGE','createdAt':message['createdAt']}
            return changes,{'message':'Message sent','id':identity}
        if action in {'withdraw_pledge','listing_visibility'}:
            require(m,'DONOR');pledge=get(rows,'PLEDGE#'+str(b.get('id')))
            guard(pledge['donorSub']==actor,403,'FORBIDDEN','This donation belongs to another donor')
            if action=='withdraw_pledge':
                guard(pledge['status']=='PLEDGED',409,'ALREADY_RECEIVED','Contact the coordinator after goods have been received')
                pledge.update(status='WITHDRAWN',listingVisible=False,withdrawnAt=int(time.time()*1000))
            else:
                enabled=b.get('enabled');guard(type(enabled) is bool);guard(pledge['status']!='WITHDRAWN',409,'INVALID_STATE','This donation was withdrawn')
                pledge['listingVisible']=enabled
            return {'PLEDGE#'+pledge['id']:pledge},{'message':'Donation withdrawn' if action=='withdraw_pledge' else 'Listing visibility updated'}
        if action=='create_category':
            require(m,'COORDINATOR');guard(len(categories(rows))<40,422,'PILOT_LIMIT','Use up to 40 donation categories')
            category={'id':'ITEM_'+identity.upper(),'name':text_field(b.get('name'),'Category name',maximum=60),'group':text_field(b.get('group'),'Category group',maximum=60),'unit':text_field(b.get('unit'),'Counting unit',maximum=24),'active':True}
            guard(not any(c['name'].casefold()==category['name'].casefold() for c in categories(rows)),409,'CATEGORY_EXISTS','This category already exists')
            return {'CATEGORY#'+category['id']:category},{'id':category['id'],'message':'Donation category added'}
        if action=='profile_photo':
            guard(self.photos is not None,503,'PHOTOS_UNAVAILABLE','Photo uploads are not configured')
            key=b.get('photoKey');self.photos.validate(actor,[key],'avatars')
            member=copy.deepcopy(m);member['photoKey']=key
            return {'MEMBER#'+actor:member},{'message':'Profile photo saved'}
        if action=='sync_contact':
            guard(self.identity is not None,503,'IDENTITY_UNAVAILABLE','Contact verification is not configured')
            verified=self.identity.contact(actor)
            guard(verified.get('email_verified')=='true',409,'EMAIL_UNVERIFIED','Verify your new email code first')
            member=copy.deepcopy(m)
            if member.get('email')!=verified['email']:member['emailNotifications']=False
            member.update(email=verified['email'],emailVerified=True)
            return {'MEMBER#'+actor:member},{'message':'Verified email saved to your campaign profile'}
        if action=='request_profile_change':
            name=str(b.get('name','')).strip();email=str(b.get('email','')).strip().lower();phone=str(b.get('phone','')).strip()
            guard(name or email or phone,message='Enter at least one requested change')
            guard(not name or len(name)<=80,message='Name must be up to 80 characters')
            guard(not email or bool(re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email)),message='Enter a valid email address')
            guard(not phone or bool(re.fullmatch(r'\+[1-9][0-9]{7,14}',phone)),message='Use an international phone number, including + and country code')
            guard(sum(1 for r in values(rows,'SUPPORT#') if r['memberSub']==actor and r['status']=='OPEN')<3,409,'REQUEST_PENDING','You already have open profile requests')
            request={'id':identity,'memberSub':actor,'memberName':m['displayName'],'name':name,'email':email,'phone':phone,'reason':text_field(b.get('reason'),'Reason',5,500),'status':'OPEN','createdAt':int(time.time()*1000)}
            return {'SUPPORT#'+identity:request},{'message':'Profile-change request sent to the coordinator','id':identity}
        if action=='resolve_profile_change':
            require(m,'COORDINATOR');request=get(rows,'SUPPORT#'+str(b.get('id')));guard(request['status']=='OPEN',409,'INVALID_STATE','This request has already been reviewed')
            approved=b.get('approved');guard(type(approved) is bool)
            member=get(rows,'MEMBER#'+request['memberSub'])
            if approved:
                guard(b.get('identityChecked') is True,message='Confirm the identity check before changing a profile')
                if request['email']:guard(member.get('email')==request['email'] and member.get('emailVerified'),409,'EMAIL_VERIFICATION_REQUIRED','The member must verify the new email in Profile first')
                if request['phone']:guard(b.get('contactChecked') is True,message='Confirm that you verified the requested phone number')
                if request['name']:member['displayName']=request['name']
                if request['phone']:member.update(phoneNumber=request['phone'],phoneVerification='COORDINATOR_CHECKED')
                changes['MEMBER#'+member['sub']]=member
            request.update(status='RESOLVED' if approved else 'REJECTED',reviewedBy=actor,reviewedAt=int(time.time()*1000))
            changes['SUPPORT#'+request['id']]=request
            return changes,{'message':'Profile request reviewed'}
        if action == 'read_delivery_alert':
            require(m, 'SHELTER')
            task = get(rows, 'TASK#' + str(b.get('id')))
            guard(m.get('shelterId') == task['shelterId'] and task.get('trackingStartedAt'), 404, 'NOT_FOUND', 'Delivery alert not found')
            return {f"DELIVERY_ALERT_READ#{actor}#{task['id']}": {'readAt': int(time.time()*1000)}}, {'message': 'Delivery alert read'}
        if action=='read_announcement':
            announcement_id=b.get('id')
            guard(isinstance(announcement_id,str) and any(a['id']==announcement_id for a in self.visible_announcements(rows,m)),404,'NOT_FOUND','Announcement not found')
            return {f'ANNOUNCEMENT_READ#{actor}#{announcement_id}':{'readAt':int(time.time()*1000)}},{'message':'Announcement marked as read'}
        if action=='announcement':
            require(m,'COORDINATOR');audience=b.get('audience');guard(audience in {'ALL','DONOR','VOLUNTEER','SHELTER'})
            announcement={'id':identity,'audience':audience,'text':text_field(b.get('text'),'Update',1,2000),'senderName':m['displayName'],'senderSub':actor,'createdAt':int(time.time()*1000)}
            return {'ANNOUNCEMENT#'+identity:announcement},{'message':'Campaign update posted'}
        if action=="campaign_settings":
            require(m,"COORDINATOR");meta=copy.deepcopy(rows["META"])
            name=text_field(b.get("name"),"Campaign name",maximum=80)
            radius=b.get("radiusM");minutes=b.get("claimMinutes")
            guard(type(radius) is int and 100<=radius<=500000,message="Service radius must be 0.1 to 500 km")
            guard(type(minutes) is int and 5<=minutes<=1440,message="Pickup claim window must be 5 minutes to 24 hours")
            meta.update(name=name,radiusM=radius,claimTtlSec=minutes*60)
            return {"META":meta},{"message":"Campaign settings saved"}
        if action=='campaign_cover':
            require(m,'COORDINATOR')
            guard(self.photos is not None,503,'PHOTOS_UNAVAILABLE','Cover uploads are unavailable')
            cover=b.get('coverKey')
            self.photos.validate(actor,[cover],'campaign-covers')
            return {'META':{**rows['META'],'coverKey':cover}},{'message':'Campaign cover updated'}
        if action=="create_location":
            require(m,"COORDINATOR");kind=b.get("kind")
            guard(kind in {"CENTER","SHELTER"});guard(b.get("checked") is True,message="Confirm that this is a real, checked location")
            if kind=='CENTER' and rows['META'].get('mode')=='LIVE':
                guard(not values(rows,'CENTER#'),409,'FIXED_COLLECTION_CENTER','This campaign already has a fixed collection center')
            limit=10 if kind=="CENTER" else 30
            guard(len(values(rows,kind+"#"))<limit,422,"PILOT_LIMIT",f"This campaign supports up to {limit} locations of this type")
            location={"id":identity,"name":text_field(b.get("name"),"Location name",maximum=100),"address":text_field(b.get("address"),"Public handover address",5,300),"verified":True,"source":"COORDINATOR_ENTERED"}
            locations={kind+"#"+identity:location}
            if kind=='CENTER' and rows['META'].get('mode')=='LIVE':locations['META']={**rows['META'],'fixedCenterId':identity}
            return locations,{"id":identity,"message":"Collection center added" if kind=="CENTER" else "Shelter added"}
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
            if rows['META'].get('mode')=='LIVE':
                guard(b.get('identityChecked') is True and b.get('contactChecked') is True,message='Verify the shelter representative identity and contact before linking')
                member.update(identityVerified=True,contactVerified=True,verifiedBy=actor)
            return {"MEMBER#"+member["sub"]:member},{"message":"Shelter account linked to its verified location"}
        if action=="message":
            recipient=get(rows,"MEMBER#"+str(b.get("recipientSub")))
            guard(recipient.get("active") and recipient["sub"]!=actor and recipient["sub"]!="winteraid-recovery-worker",400,message="Choose an active recipient")
            guard(m["role"]=="COORDINATOR" or recipient["role"]=="COORDINATOR",403,"FORBIDDEN","Contact a campaign coordinator")
            text=b.get("text");guard(isinstance(text,str) and 1<=len(text.strip())<=2000,message="Write a message of 1 to 2,000 characters")
            message={"id":identity,"senderSub":actor,"senderName":m["displayName"],"recipientSub":recipient["sub"],"text":text.strip(),"createdAt":int(time.time()*1000),"readAt":None}
            changes["MESSAGE#"+identity]=message
            if self.email_enabled(recipient) and recipient.get("emailNotifications") and recipient.get("emailVerified") and recipient.get("email"):
                changes["OUTBOX#"+identity]={"id":identity,"recipientSub":recipient["sub"],"recipientEmail":recipient["email"],"status":"PENDING","kind":"NEW_MESSAGE","createdAt":message["createdAt"]}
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
            if rows['META'].get('mode')=='LIVE':
                guard(b.get('identityChecked') is True and b.get('contactChecked') is True,message='Check the member identity and contact details before approval')
                pending.update(identityVerified=True,contactVerified=True,verifiedBy=actor)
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
                t['donations']=release_donations(rows,changes,t,q)
                t.update(quantity=release["remaining"],status="OPEN" if release["remaining"] else "CANCELLED",volunteerSub=None,claimExpiresAt=None)
                t["releasedQuantity"]=int(t.get("releasedQuantity",0))+q
                changes.update({sk:s,rk:r,"TASK#"+t["id"]:t})
            changes["PLAN#"+identity]={"id":identity,"snapshot":plan,"status":"REPAIR_APPROVED"}
            return changes,{"id":identity,"message":"Excess uncollected stock released; run allocation to review new destinations"}
        if action in {'pledge','edit_pledge'}:
            previous=get(rows,'PLEDGE#'+str(b.get('id'))) if action=='edit_pledge' else None
            if previous:
                guard(previous['donorSub']==actor,403,'FORBIDDEN','This donation belongs to another donor')
                guard(previous['status']=='PLEDGED',409,'ALREADY_RECEIVED','Only donations awaiting collection-center intake can be edited')
            require(m,"DONOR"); center=get(rows,"CENTER#"+str(b.get("centerId")));sku=b.get("sku");q=qty(b.get("qty"))
            fixed_center=rows['META'].get('fixedCenterId')
            guard(not fixed_center or center['id']==fixed_center,message='Use this campaign’s fixed collection center')
            guard(center["verified"] and allowed_sku(rows,sku))
            title=b.get('title',str(sku).replace('_',' ').title());description=b.get('description','')
            title=text_field(title,'Donation title',1,100)
            description=text_field(description,'Item description',10 if rows['META'].get('mode')=='LIVE' else 0,1500)
            condition=b.get('condition','CLEAN_USABLE');guard(condition in {'CLEAN_USABLE','NEEDS_INSPECTION'})
            keys=b.get('photoKeys',[])
            guard(isinstance(keys,list) and len(keys)<=6,message='Use up to six photos')
            if keys:
                guard(self.photos is not None,503,'PHOTOS_UNAVAILABLE','Photo uploads are not configured');self.photos.validate(actor,keys)
            visible=b.get('listingVisible',previous.get('listingVisible',False) if previous else False);guard(type(visible) is bool)
            pledge_id=previous['id'] if previous else identity
            changes["PLEDGE#"+pledge_id]={"id":pledge_id,"donorSub":actor,"centerId":center["id"],"sku":sku,"pledged":q,"accepted":0,"status":"PLEDGED",'title':title,'description':description,'condition':condition,'photoKeys':keys,'createdAt':previous.get('createdAt',int(time.time()*1000)) if previous else int(time.time()*1000),'listingVisible':visible,'reservedQty':0,'inTransitQty':0,'deliveredQty':0}
            return changes,{"id":pledge_id,"message":"Donation updated" if previous else "Donation posted. Bring the goods to your collection point for inspection."}
        if action=='check_in_donation':
            require(m,'DONOR');p=get(rows,'PLEDGE#'+str(b.get('id')))
            guard(p['donorSub']==actor,403,'FORBIDDEN','You can only check in your own donation')
            guard(p['status']=='PLEDGED' and not p.get('dropOffRequestedAt'),409,'INVALID_STATE','This donation is already checked in or has been processed')
            p['dropOffRequestedAt']=int(time.time()*1000)
            return {'PLEDGE#'+p['id']:p},{'message':'You are checked in. The coordinator can now review your donation.'}
        if action=="receive":
            require(m,"COORDINATOR");p=get(rows,"PLEDGE#"+str(b.get("id")));guard(p["status"]=="PLEDGED",409,"ALREADY_RECEIVED","Pledge has already been received")
            a=qty(b.get("accepted"),0);r=qty(b.get("rejected",0),0);guard(a+r<=p["pledged"],message="Accepted plus rejected exceeds pledge")
            sid=p["centerId"]+"#"+p["sku"];sk="STOCK#"+sid
            s=copy.deepcopy(rows.get(sk,{"id":sid,"centerId":p["centerId"],"sku":p["sku"],"received":0,"available":0,"reserved":0,"inTransit":0,"delivered":0,"lostOrDamaged":0}))
            s["received"]+=a;s["available"]+=a; inventory_ok(s); p.update(accepted=a,rejected=r,unreceived=p["pledged"]-a-r,status="RECEIVED",receivedAt=int(time.time()*1000),reservedQty=0,inTransitQty=0,deliveredQty=0)
            changes.update({sk:s,"PLEDGE#"+p["id"]:p})
            notice_id='intake-'+p['id']
            changes['NOTICE#'+notice_id]={'id':notice_id,'recipientSub':p['donorSub'],'kind':'DONATION_INTAKE','pledgeId':p['id'],'quantity':a,'createdAt':p['receivedAt'],
                'text':f'Collection receipt for {p.get("title") or "your donation"}: {a} accepted, {r} rejected, {p["unreceived"]} not handed over.'}
            return changes,{"message":f"Verified {a} items at collection center"}
        if action=="requirement":
            require(m,"SHELTER");guard(m.get("shelterId") and "SHELTER#"+m["shelterId"] in rows,409,"SHELTER_SETUP_REQUIRED","Ask a coordinator to link your account to a verified shelter")
            shelter=get(rows,"SHELTER#"+m["shelterId"]);sku=b.get("sku");priority=b.get("priority")
            guard(shelter["verified"] and allowed_sku(rows,sku) and isinstance(priority,str) and priority in PRIORITIES)
            if rows['META'].get('mode')=='LIVE':guard(m.get('identityVerified') and m.get('contactVerified'),403,'VERIFICATION_REQUIRED','A coordinator must verify your identity and contact before you publish requirements')
            r={"id":identity,"shelterId":shelter["id"],"sku":sku,"priority":priority,"target":qty(b.get("qty")),"externalReceived":0,"received":0,"committed":0}
            return {"REQ#"+identity:r},{"id":identity,"message":"Requirement created"}
        if action=="external":
            require(m,"SHELTER","COORDINATOR");r=get(rows,"REQ#"+str(b.get("id")));guard(m["role"]=="COORDINATOR" or r["shelterId"]==m["shelterId"],403,"FORBIDDEN","Not your shelter")
            guard(not r.get('cancelledAt'),409,'INVALID_STATE','This request is cancelled')
            r["externalReceived"]+=qty(b.get("qty"))
            guard(r["externalReceived"]+r["received"]<=r["target"],message="Receipt exceeds target; contact coordinator")
            in_custody=sum(t['quantity'] for t in values(rows,'TASK#') if t['requirementId']==r['id'] and t['status'] in {'PICKED_UP','ARRIVED'})
            guard(need(r)>=in_custody,409,'DELIVERY_IN_CUSTODY','These units are already on the way. Coordinate with your campaign before recording outside supplies.')
            return {"REQ#"+r["id"]:r},{"message":"Demand updated; overcommitment flagged" if overcommit(r) else "External receipt recorded"}
        if action in {'update_requirement','cancel_requirement'}:
            require(m,'SHELTER','COORDINATOR');row=get(rows,'REQ#'+str(b.get('id')))
            guard(m['role']=='COORDINATOR' or row['shelterId']==m.get('shelterId'),403,'FORBIDDEN','Not your shelter')
            guard(not row.get('cancelledAt'),409,'INVALID_STATE','This request is cancelled')
            if action=='cancel_requirement':
                guard(not row['committed'],409,'REQUEST_COMMITTED','Resolve active deliveries before cancelling this request')
                guard(need(row)>0,409,'INVALID_STATE','This request is already fulfilled')
                row['cancelledAt']=int(time.time()*1000)
                return {'REQ#'+row['id']:row},{'message':'Request cancelled'}
            target=qty(b.get('qty'));priority=b.get('priority')
            guard(isinstance(priority,str) and priority in PRIORITIES,message='Choose a valid request priority')
            guard(target>=row['received']+row['externalReceived']+row['committed'],409,'REQUEST_COMMITTED',
                  'Keep the target at or above the quantity already received or committed')
            row.update(target=target,priority=priority)
            return {'REQ#'+row['id']:row},{'message':'Request updated'}
        if action=="approve":
            require(m,"COORDINATOR"); plan=self.preview_data(rows,allocation_cap(b.get('maxUnits')))
            guard(b.get("revision")==plan["revision"] and b.get("digest")==plan["digest"],409,"STALE_PLAN","Generate and review a fresh plan")
            allocations=plan["optimized"]["allocations"];guard(allocations,409,"EMPTY_PLAN","No feasible allocation")
            for a in allocations:
                sk="STOCK#"+a["stockId"];rk="REQ#"+a["requirementId"]
                s=changes.get(sk) or get(rows,sk); r=changes.get(rk) or get(rows,rk);q=a["quantity"]
                guard(s["available"]>=q and unallocated(r)>=q,409,"CONFLICT","Allocation no longer feasible")
                s["available"]-=q;s["reserved"]+=q;r["committed"]+=q;inventory_ok(s)
                changes.update({sk:s,rk:r})
                while q:
                    chunk=min(q,40);tid=uuid.uuid4().hex[:12]
                    live=rows['META'].get('mode')=='LIVE'
                    contributions=reserve_donations(rows,changes,s,chunk,live)
                    if live:chunk=sum(part['quantity'] for part in contributions)
                    q-=chunk
                    changes["TASK#"+tid]={**a,"id":tid,"quantity":chunk,"status":"OPEN","volunteerSub":None,'donations':contributions,'verificationRequired':live,'trackingStartedAt':int(time.time()*1000),'createdAt':int(time.time()*1000),'history':[{'action':'allocated','status':'OPEN','timestamp':int(time.time()*1000),'actorName':m['displayName']}]}
            changes["PLAN#"+identity]={"id":identity,"snapshot":plan,"status":"APPROVED"}
            return changes,{"id":identity,"message":"Allocation approved atomically"}
        if action in DELIVERY_TRANSITIONS:
            role,current_state,next_state=DELIVERY_TRANSITIONS[action]
            require(m,role)
            t=get(rows,"TASK#"+str(b.get("id")));s=get(rows,"STOCK#"+t["stockId"]);r=get(rows,"REQ#"+t["requirementId"]);q=t["quantity"]
            guard(t['status']==current_state,409,'TASK_ALREADY_CLAIMED' if action=='claim' else 'INVALID_STATE',
                  'Task no longer available' if action=='claim' else 'This action is unavailable at the current delivery milestone')
            if action=="claim":
                guard(not overcommit(r),409,"OVERCOMMITTED","Coordinator must review changed demand")
                guard(b.get("canCarry") is True,message="Confirm your carrying capacity")
                t.update(volunteerSub=actor,claimExpiresAt=int(time.time())+int(rows["META"]["claimTtlSec"]))
            elif action=="release":
                guard(t["volunteerSub"]==actor,403,"FORBIDDEN","Not your delivery");t.update(volunteerSub=None,claimExpiresAt=None)
            elif action=='decline_pickup':
                guard((t.get('claimExpiresAt') or 0)>int(time.time()),409,'INVALID_STATE','This pickup claim has expired')
                guard(b.get('claimedAt')==t.get('claimedAt'),409,'CLAIM_CHANGED','Review the current volunteer assignment before declining pickup')
                reason=text_field(b.get('reason'),'Reason for declining pickup',5,300)
                t.update(volunteerSub=None,claimExpiresAt=None)
            elif action=="expire":
                guard((t.get("claimExpiresAt") or 0)<=int(time.time()),409,"INVALID_STATE","Claim not expired");t.update(volunteerSub=None,claimExpiresAt=None)
            elif action=="pickup":
                guard(t.get('volunteerSub') and (t.get("claimExpiresAt") or 0)>int(time.time()) and not overcommit(r),409,"INVALID_STATE","Claim expired or demand changed")
                guard('claimedAt' not in b or b['claimedAt']==t.get('claimedAt'),409,'CLAIM_CHANGED','Review the current volunteer assignment before confirming pickup')
                guard(qty(b.get("confirmedQty"))==q,message="Confirm exact pickup quantity")
                s["reserved"]-=q;s["inTransit"]+=q;changes["STOCK#"+s["id"]]=s
            elif action=="arrive":
                guard(t["volunteerSub"]==actor,403,"FORBIDDEN","Not your delivery")
            elif action in {'verify_handover','reset_handover'}:
                guard(t.get('verificationRequired') and not t.get('handoverVerifiedAt'),409,'INVALID_STATE','Handover verification is not pending')
                if action=='reset_handover':
                    reason=text_field(b.get('reason'),'Reason for reset',10,300)
                    t['handoverResets']=[*t.get('handoverResets',[]),{'reason':reason,'actorSub':actor,'timestamp':int(time.time()*1000)}][-10:]

                    t.update(self.handover_challenge())
                else:
                    guard(t['volunteerSub']==actor,403,'FORBIDDEN','Not your delivery')
                    guard(int(t.get('handoverFailures',0))<5,429,'HANDOVER_LOCKED','Ask the coordinator to reset handover verification after five failed attempts')
                    code,token=b.get('code'),b.get('qrToken')
                    if token is not None:
                        guard(code is None and isinstance(token,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{43}',token)),message='Scan the QR shown to the shelter for this delivery')
                        expected,provided=t.get('handoverQrToken'),token
                    else:
                        guard(isinstance(code,str) and bool(re.fullmatch(r'[0-9]{6}',code)),message='Enter the six-digit code shown to the shelter')
                        expected,provided=t.get('handoverCode'),code
                    if not expected or not secrets.compare_digest(expected,provided):
                        t['handoverFailures']=int(t.get('handoverFailures',0))+1
                        return {'TASK#'+t['id']:t},{'message':'Handover credential did not match. '+str(5-t['handoverFailures'])+' attempts remain.','verified':False}
                    t['handoverVerifiedAt']=int(time.time()*1000)
                    t.pop('handoverCode',None)
                    t.pop('handoverQrToken',None)
            else:
                guard(m["shelterId"]==t["shelterId"],403,"FORBIDDEN","Not your shelter")
                guard(qty(b.get("confirmedQty"))==q and need(r)>=q and r["committed"]>=q,409,"INVALID_STATE","Exact receipt cannot be confirmed; coordinator review required")
                guard(not t.get('verificationRequired') or t.get('handoverVerifiedAt'),409,'HANDOVER_REQUIRED','The assigned volunteer must verify the shelter handover code first')
                s["inTransit"]-=q;s["delivered"]+=q;r["committed"]-=q;r["received"]+=q;t["completedAt"]=int(time.time()*1000);changes.update({"STOCK#"+s["id"]:s,"REQ#"+r["id"]:r})
            t['status']=next_state
            now=int(time.time()*1000)
            if action=='arrive' and t.get('verificationRequired'):t.update(self.handover_challenge())
            if action=='pickup':t['pickedUpAt']=now
            if action=='arrive':t['arrivedAt']=now
            if action=='claim':t['claimedAt']=now
            update={'action':action,'status':t['status'],'timestamp':now,'actorName':m['displayName']}
            if action=='decline_pickup':update['reason']=reason
            t['history']=[*t.get('history',[]),update][-30:]
            if action in {'pickup','confirm'}:
                for part in t.get('donations',[]):
                    key='PLEDGE#'+part['pledgeId'];p=changes.get(key) or get(rows,key);amount=int(part['quantity'])
                    if action=='pickup':
                        p['reservedQty']=int(p.get('reservedQty',0))-amount;p['inTransitQty']=int(p.get('inTransitQty',0))+amount
                    else:
                        p['inTransitQty']=int(p.get('inTransitQty',0))-amount;p['deliveredQty']=int(p.get('deliveredQty',0))+amount
                        notice_id='delivery-'+t['id']+'-'+p['id']
                        changes['NOTICE#'+notice_id]={'id':notice_id,'recipientSub':p['donorSub'],'kind':'DELIVERY_CONFIRMED','pledgeId':p['id'],'taskId':t['id'],'quantity':amount,'text':f'Thank you! {amount} of your donated items reached a shelter and their receipt was confirmed.','createdAt':int(time.time()*1000)}
                        donor=rows.get('MEMBER#'+p['donorSub'],{})
                        if self.email_enabled(donor) and donor.get('emailNotifications') and donor.get('emailVerified'):
                            changes['OUTBOX#'+notice_id]={'id':notice_id,'recipientSub':donor['sub'],'recipientEmail':donor['email'],'kind':'DELIVERY_CONFIRMED','quantity':amount,'status':'PENDING','createdAt':int(time.time()*1000)}
                    donation_ok(p);changes[key]=p
            self.delivery_updates(rows,changes,t,action,identity)
            inventory_ok(s);changes["TASK#"+t["id"]]=t; return changes,{"message":"Handover verified. The shelter can now confirm receipt." if action=="verify_handover" else "New handover credentials issued to the shelter" if action=="reset_handover" else 'Pickup declined. The delivery is available to volunteers again.' if action=='decline_pickup' else t["status"].replace("_"," ").title(),"task":self.task_view(rows,t,m)}
        raise ApiError(404,"NOT_FOUND","Unknown command")

    @staticmethod
    def handover_challenge():
        return {'handoverCode':str(secrets.randbelow(1000000)).zfill(6),
                'handoverQrToken':secrets.token_urlsafe(32),'handoverFailures':0}

    def delivery_updates(self,rows,changes,task,action,operation):
        # Updates are written in the same transaction as custody and idempotency.
        messages={'verify_handover':'The volunteer verified the in-person handover. Shelter receipt confirmation is still required.','reset_handover':'The coordinator reset the recipient handover credentials.','claim':'A volunteer claimed a delivery.','release':'An uncollected delivery was released for another volunteer.',
            'pickup':'The coordinator confirmed physical pickup. The delivery is in transit.',
            'decline_pickup':'The coordinator declined this pickup. The delivery is available to volunteers again.',
            'arrive':'The volunteer marked arrival. The shelter still needs to confirm receipt.',
            'confirm':'The shelter confirmed receipt. The delivery is completed.',
            'expire':'An expired, uncollected claim is available to volunteers again.'}
        recipients={m['sub'] for m in values(rows,'MEMBER#') if m.get('active') and m['role']=='COORDINATOR' and m['sub']!='winteraid-recovery-worker'}
        recipients.update(m['sub'] for m in values(rows,'MEMBER#') if m.get('active') and m['role']=='SHELTER' and m.get('shelterId')==task['shelterId'])
        volunteer=task.get('volunteerSub') or rows.get('TASK#'+task['id'],{}).get('volunteerSub')
        if volunteer:recipients.add(volunteer)
        if action!='confirm':recipients.update(part['donorSub'] for part in task.get('donations',[]))
        text='Delivery #'+task['id'][:6].upper()+': '+messages[action]
        for recipient in recipients:
            member=rows.get('MEMBER#'+recipient,{})
            if not member.get('active'):continue
            notice_id='delivery-'+task['id']+'-'+action+'-'+operation+'-'+recipient
            recipient_text=text
            if action=='decline_pickup' and recipient==volunteer:
                recipient_text+=' Reason: '+task['history'][-1]['reason']
            changes['NOTICE#'+notice_id]={'id':notice_id,'recipientSub':recipient,'kind':'DELIVERY_UPDATE','taskId':task['id'],'deliveryAction':action,'text':recipient_text,'quantity':task['quantity'],'createdAt':int(time.time()*1000)}
            if action in {'pickup','arrive','confirm'} and self.email_enabled(member) and member.get('emailVerified') and member.get('emailNotifications'):
                changes['OUTBOX#'+notice_id]={'id':notice_id,'recipientSub':recipient,'recipientEmail':member['email'],'kind':'DELIVERY_UPDATE','text':text,'campaignName':rows['META'].get('name','WinterAid relief campaign'),'status':'PENDING','createdAt':int(time.time()*1000)}
