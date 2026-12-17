"""Amazon Location maps, public-address geocoding and bounded route lookups."""
import hashlib,json,os,time
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP
from service import ApiError,guard

ROUTE_LIMIT=50
GEOCODE_LIMIT=25

def coordinate_e6(value,latitude=False):
    guard(isinstance(value,(str,int,float,Decimal)) and not isinstance(value,bool),message='Enter numeric coordinates')
    guard(not isinstance(value,str) or len(value)<=40,message='Coordinate is too long')
    try:number=Decimal(str(value))
    except InvalidOperation as exc:raise ApiError(400,'INVALID_COORDINATE','Enter numeric coordinates') from exc
    bound=Decimal('85.051128') if latitude else Decimal('180')
    guard(number.is_finite() and -bound<=number<=bound,message='Coordinate is outside the supported map range')
    return int((number*1000000).to_integral_value(rounding=ROUND_HALF_UP))

def point(location):
    guard(location.get('coordinatesVerified') and 'latitudeE6' in location and 'longitudeE6' in location,409,'COORDINATES_REQUIRED','Ask the coordinator to check and save map pins for both locations first')
    return [int(location['longitudeE6'])/1000000,int(location['latitudeE6'])/1000000]

class DynamoMapCache:
    def __init__(self,table,campaign):
        import boto3
        from boto3.dynamodb.types import TypeSerializer,TypeDeserializer
        self.ddb=boto3.client('dynamodb');self.table=table;self.pk='MAP_CACHE#'+campaign;self.ser=TypeSerializer();self.des=TypeDeserializer()
    def get(self,key):
        raw=self.ddb.get_item(TableName=self.table,Key={'PK':{'S':self.pk},'SK':{'S':key}},ConsistentRead=True).get('Item')
        if not raw:return None
        item={k:self.des.deserialize(v) for k,v in raw.items() if k not in {'PK','SK'}}
        return item if item['expiresAt']>int(time.time()) else None
    def put(self,key,data):
        item={k:self.ser.serialize(v) for k,v in {**data,'PK':self.pk,'SK':key}.items()}
        if len(json.dumps(item))>250000:return
        self.ddb.put_item(TableName=self.table,Item=item)
    def consume(self,kind,limit):
        from botocore.exceptions import ClientError
        day=datetime.now(timezone.utc).strftime('%Y-%m-%d')
        try:
            self.ddb.update_item(TableName=self.table,Key={'PK':{'S':'MAP_USAGE#'+day},'SK':{'S':kind}},UpdateExpression='SET expiresAt=:expiry ADD #count :one',ConditionExpression='attribute_not_exists(#count) OR #count<:limit',ExpressionAttributeNames={'#count':'count'},ExpressionAttributeValues={':expiry':{'N':str(int(time.time())+3*86400)},':one':{'N':'1'},':limit':{'N':str(limit)}})
        except ClientError as exc:
            if exc.response['Error']['Code']=='ConditionalCheckFailedException':raise ApiError(429,'MAP_DAILY_LIMIT','The daily AWS '+kind.lower()+' lookup limit was reached. Cached routes and checked addresses remain available; try another day.') from exc
            raise

class AmazonMaps:
    def __init__(self,cache,key_name,region=None,clients=None):
        self.cache=cache;self.key_name=key_name;self.region=region or os.environ.get('AWS_REGION','ap-southeast-2');self.clients=clients or {}
    def client(self,name):
        if name not in self.clients:
            import boto3
            self.clients[name]=boto3.client(name,region_name=self.region)
        return self.clients[name]
    def config(self):
        from botocore.exceptions import ClientError
        try:description=self.client('location').describe_key(KeyName=self.key_name)
        except ClientError as exc:raise ApiError(503,'MAPS_UNAVAILABLE','AWS maps are not available yet. Checked handover addresses remain usable.') from exc
        return {'enabled':True,'region':self.region,'key':description['Key'],'styleUrl':'https://maps.geo.'+self.region+'.amazonaws.com/v2/styles/Standard/descriptor','routeDailyLimit':ROUTE_LIMIT,'geocodeDailyLimit':GEOCODE_LIMIT,'routeCacheSeconds':900}
    def geocode(self,location):
        from botocore.exceptions import ClientError
        query=location['address'].strip()[:200]
        key='GEOCODE#'+hashlib.sha256(query.encode()).hexdigest()
        cached=self.cache.get(key)
        if cached:return {**cached,'cached':True}
        self.cache.consume('GEOCODE',GEOCODE_LIMIT)
        try:response=self.client('geo-places').geocode(QueryText=query,MaxResults=5,IntendedUse='Storage')
        except ClientError as exc:raise ApiError(503,'GEOCODE_UNAVAILABLE','AWS could not look up this address. You can enter and check the pin coordinates manually.') from exc
        candidates=[]
        for item in response.get('ResultItems',[]):
            position=item.get('Position')
            if not position or len(position)!=2:continue
            candidates.append({'title':item.get('Title',location['name']),'address':item.get('Address',{}).get('Label',query),'longitudeE6':coordinate_e6(position[0]),'latitudeE6':coordinate_e6(position[1],True)})
        now=int(time.time());result={'candidates':candidates,'calculatedAt':now,'expiresAt':now+7*86400,'source':'AMAZON_LOCATION'}
        self.cache.put(key,result);return {**result,'cached':False}
    def route(self,origin,destination,mode):
        from botocore.exceptions import ClientError
        guard(mode in {'Car','Pedestrian'},message='Choose a car or walking route')
        start=point(origin);end=point(destination)
        signature=[origin['id'],destination['id'],origin['longitudeE6'],origin['latitudeE6'],destination['longitudeE6'],destination['latitudeE6'],mode]
        key='ROUTE#'+hashlib.sha256(json.dumps(signature,default=int).encode()).hexdigest()
        cached=self.cache.get(key)
        if cached:return {**cached,'cached':True}
        self.cache.consume('ROUTE',ROUTE_LIMIT)
        try:response=self.client('geo-routes').calculate_routes(Origin=start,Destination=end,TravelMode=mode,LegGeometryFormat='Simple',MaxAlternatives=0,Traffic={'Usage':'IgnoreTrafficData'})
        except ClientError as exc:raise ApiError(503,'ROUTE_UNAVAILABLE','AWS could not calculate this route. Use the checked addresses and coordinator guidance.') from exc
        routes=response.get('Routes',[]);guard(routes,422,'NO_MAP_ROUTE','AWS found no route between these pins for the selected travel mode')
        route=routes[0];geometry=[]
        for leg in route.get('Legs',[]):
            for lon,lat in leg.get('Geometry',{}).get('LineString',[]):
                pair=[coordinate_e6(lon),coordinate_e6(lat,True)]
                if not geometry or geometry[-1]!=pair:geometry.append(pair)
        guard(len(geometry)>1,422,'NO_MAP_GEOMETRY','AWS returned no drawable route; use the checked addresses')
        summary=route['Summary'];now=int(time.time())
        result={'originId':origin['id'],'destinationId':destination['id'],'mode':mode,'distanceM':int(round(summary['Distance'])),'durationSec':int(round(summary['Duration'])),'geometryE6':geometry,'calculatedAt':now,'expiresAt':now+900,'source':'AMAZON_LOCATION','estimated':True}
        self.cache.put(key,result);return {**result,'cached':False}
