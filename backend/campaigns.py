"""Campaign discovery, creation and explicit per-campaign enrollment."""
import copy,hashlib,time,threading
from service import ApiError,guard,text_field,canonical,Service
from storage import DynamoStore,MemoryStore,Conflict

REGISTRY='WINTERAID#CAMPAIGNS'
PUBLIC_ROLES={'DONOR','VOLUNTEER','SHELTER'}

class Campaigns:
    def __init__(self,repo,identity=None,photos=None):
        self.repo=repo;self.identity=identity;self.photos=photos
    def listing(self,actor):
        guard(bool(actor),401,'UNAUTHENTICATED','Sign in')
        root=self.repo.member(self.repo.root,actor)
        can_create=bool(root and root.get('active') and root['role']=='COORDINATOR')
        campaigns=[]
        for cid in self.repo.ids():
            meta=self.repo.meta(cid)
            if not meta:continue
            member=self.repo.member(cid,actor)
            center=self.repo.collection_center(cid,meta.get('fixedCenterId'))
            cover=meta.get('coverKey')
            campaigns.append({'collectionCenter':center,'coverUrl':self.photos.url(cover) if self.photos and cover else None,'id':cid,'name':meta.get('name','WinterAid relief campaign'),'description':meta.get('description',''),
                'status':meta.get('status','ACTIVE'),'role':member.get('role') if member else None,'active':bool(member and member.get('active')),'joined':bool(member)})
        return {'campaigns':campaigns,'canCreate':can_create,'coverUploadsEnabled':self.photos is not None,'rootCampaignId':self.repo.root}
    def create(self,actor,key,body):
        guard(isinstance(body,dict));guard(isinstance(key,str) and 8<=len(key)<=100,400,'IDEMPOTENCY_REQUIRED','Idempotency-Key required')
        root=self.repo.member(self.repo.root,actor)
        guard(root and root.get('active') and root['role']=='COORDINATOR',403,'FORBIDDEN','An existing campaign administrator must create a campaign')
        name=text_field(body.get('name'),'Campaign name',maximum=80)
        description=text_field(body.get('description',''),'Description',0,500)
        digest=hashlib.sha256(canonical(body).encode()).hexdigest()
        cid='drive-'+hashlib.sha256((actor+'\0'+key).encode()).hexdigest()[:20]
        existing=self.repo.meta(cid)
        if existing:
            guard(existing.get('creationHash')==digest,409,'KEY_REUSED','Use a new key for a different campaign')
            return {'id':cid,'message':'Campaign created'}
        guard(body.get('centerChecked') is True,message='Confirm the public collection address before creating the campaign')
        center_id='collection-'+cid
        center={'id':center_id,'name':text_field(body.get('centerName'),'Collection center name',maximum=100),
                'address':text_field(body.get('centerAddress'),'Public collection address',5,300),
                'verified':True,'source':'COORDINATOR_ENTERED'}
        cover=body.get('coverKey')
        if self.photos:
            guard(isinstance(cover,str) and cover,message='Upload a campaign cover photo')
            self.photos.validate(actor,[cover],'campaign-covers')
        else:guard(not cover,503,'PHOTOS_UNAVAILABLE','Cover uploads are unavailable')
        guard(len(self.repo.ids())<30,422,'PILOT_LIMIT','This pilot supports up to 30 campaigns')
        now=int(time.time()*1000)
        meta={'campaignId':cid,'name':name,'description':description,'status':'ACTIVE','mode':'LIVE','revision':0,'generation':1,
            'radiusM':5000,'claimTtlSec':1800,'createdAt':now,'createdBy':actor,'creationHash':digest,'fixedCenterId':center_id}
        if cover:meta['coverKey']=cover
        creator={**copy.deepcopy(root),'role':'COORDINATOR','shelterId':None,'emailNotifications':False}
        creator.pop('photoKey',None)
        worker={'sub':'winteraid-recovery-worker','displayName':'WinterAid claim recovery','role':'COORDINATOR','active':True,'shelterId':None}
        self.repo.create(cid,meta,creator,worker,center)
        return {'id':cid,'message':'Campaign created'}
    def join(self,actor,cid,key,body):
        guard(isinstance(body,dict));guard(isinstance(key,str) and 8<=len(key)<=100,400,'IDEMPOTENCY_REQUIRED','Idempotency-Key required')
        role=body.get('role');guard(role in PUBLIC_ROLES,message='Choose donor, volunteer or shelter representative')
        meta=self.repo.meta(cid);guard(meta,404,'NOT_FOUND','Campaign not found')
        guard(meta.get('status','ACTIVE')=='ACTIVE',409,'CAMPAIGN_CLOSED','This campaign is not accepting members')
        existing=self.repo.member(cid,actor)
        if existing:return {'message':'You have already joined this campaign','active':existing.get('active',False)}
        guard(self.identity is not None,503,'IDENTITY_UNAVAILABLE','Verified account lookup is unavailable')
        attrs=self.identity.contact(actor);guard(attrs.get('email_verified')=='true',403,'EMAIL_UNVERIFIED','Verify your account email first')
        member={'sub':actor,'role':role,'displayName':text_field(attrs.get('name'),'Account name',maximum=80),'email':attrs['email'],
            'emailVerified':True,'emailNotifications':False,'active':role=='DONOR','shelterId':None}
        store=self.repo.store(cid)
        for _ in range(4):
            rows=store.snapshot()
            if 'MEMBER#'+actor in rows:return {'message':'You have already joined this campaign','active':rows['MEMBER#'+actor].get('active',False)}
            try:
                store.commit(rows['META']['revision'],{'MEMBER#'+actor:member,'EVENT#join-'+actor:{'action':'JOIN_CAMPAIGN','actor':member['displayName'],'timestamp':int(time.time()*1000),'summary':'New '+role.lower()+' campaign membership','revision':int(rows['META']['revision'])+1}})
                return {'message':'Campaign joined' if member['active'] else 'Membership submitted for coordinator review','active':member['active']}
            except Conflict:continue
        raise ApiError(409,'CONFLICT','Campaign changed; please retry joining')

class DynamoCampaignRepository:
    def __init__(self,table,root):
        import boto3
        from boto3.dynamodb.types import TypeSerializer,TypeDeserializer
        self.ddb=boto3.client('dynamodb');self.table=table;self.root=root;self.ser=TypeSerializer();self.des=TypeDeserializer()
    def get(self,pk,sk):
        item=self.ddb.get_item(TableName=self.table,Key={'PK':{'S':pk},'SK':{'S':sk}},ConsistentRead=True).get('Item')
        return {k:self.des.deserialize(v) for k,v in item.items() if k not in {'PK','SK'}} if item else None
    def meta(self,cid):return self.get('CAMPAIGN#'+cid,'META')
    def member(self,cid,actor):return self.get('CAMPAIGN#'+cid,'MEMBER#'+actor)
    def store(self,cid):return DynamoStore(self.table,cid)
    def ids(self):
        ids=[self.root];start=None
        while True:
            args={'TableName':self.table,'KeyConditionExpression':'PK=:pk','ExpressionAttributeValues':{':pk':{'S':REGISTRY}},'ConsistentRead':True}
            if start:args['ExclusiveStartKey']=start
            page=self.ddb.query(**args)
            ids.extend(item['SK']['S'] for item in page['Items'] if item['SK']['S']!=self.root)
            start=page.get('LastEvaluatedKey')
            if not start:return ids
    def collection_center(self,cid,center_id):
        if center_id:
            center=self.get('CAMPAIGN#'+cid,'CENTER#'+center_id)
        else:
            items=self.ddb.query(TableName=self.table,ConsistentRead=True,Limit=2,
                KeyConditionExpression='PK=:pk AND begins_with(SK,:prefix)',
                ExpressionAttributeValues={':pk':{'S':'CAMPAIGN#'+cid},':prefix':{'S':'CENTER#'}})['Items']
            center={k:self.des.deserialize(v) for k,v in items[0].items()} if len(items)==1 else None
        return self.public_center(center)
    @staticmethod
    def public_center(center):
        return {k:center[k] for k in ('id','name','address') if k in center} if center and center.get('verified') else None
    def create(self,cid,meta,creator,worker,center):
        from botocore.exceptions import ClientError
        def put(pk,sk,data):
            item={k:self.ser.serialize(v) for k,v in {**data,'PK':pk,'SK':sk}.items()}
            return {'Put':{'TableName':self.table,'Item':item,'ConditionExpression':'attribute_not_exists(PK)'}}
        actions=[{'ConditionCheck':{'TableName':self.table,'Key':{'PK':{'S':'CAMPAIGN#'+self.root},'SK':{'S':'MEMBER#'+creator['sub']}},
            'ConditionExpression':'#active=:yes AND #role=:coordinator','ExpressionAttributeNames':{'#active':'active','#role':'role'},'ExpressionAttributeValues':{':yes':{'BOOL':True},':coordinator':{'S':'COORDINATOR'}}}},
            put(REGISTRY,cid,{'createdAt':meta['createdAt']}),put('CAMPAIGN#'+cid,'META',meta),
            put('CAMPAIGN#'+cid,'MEMBER#'+creator['sub'],creator),put('CAMPAIGN#'+cid,'MEMBER#'+worker['sub'],worker),
            put('CAMPAIGN#'+cid,'CENTER#'+center['id'],center)]
        try:self.ddb.transact_write_items(TransactItems=actions)
        except ClientError as exc:
            if exc.response['Error']['Code'] in {'TransactionCanceledException','TransactionConflictException'}:
                existing=self.meta(cid)
                if existing:
                    guard(existing.get('creationHash')==meta['creationHash'],409,'KEY_REUSED','Use a new key for a different campaign')
                    return
                raise ApiError(409,'CONFLICT','Campaign changed; retry creation') from exc
            raise

class MemoryCampaignRepository:
    def __init__(self,root,rows):self.root=root;self.stores={root:MemoryStore(rows)};self.lock=threading.Lock()
    def ids(self):return list(self.stores)
    def store(self,cid):return self.stores[cid]
    def meta(self,cid):return self.stores[cid].snapshot()['META'] if cid in self.stores else None
    def member(self,cid,actor):return self.stores[cid].snapshot().get('MEMBER#'+actor) if cid in self.stores else None
    def collection_center(self,cid,center_id):
        rows=self.store(cid).snapshot()
        centers=[item for key,item in rows.items() if key.startswith('CENTER#')]
        center=rows.get('CENTER#'+str(center_id)) if center_id else centers[0] if len(centers)==1 else None
        return DynamoCampaignRepository.public_center(center)
    def create(self,cid,meta,creator,worker,center):
        with self.lock:
            existing=self.meta(cid)
            if existing:
                guard(existing.get('creationHash')==meta['creationHash'],409,'KEY_REUSED','Use a new key for a different campaign')
                return
            self.stores[cid]=MemoryStore({'META':meta,'MEMBER#'+creator['sub']:creator,'MEMBER#'+worker['sub']:worker,'CENTER#'+center['id']:center})
