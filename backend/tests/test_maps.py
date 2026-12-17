import copy,time,unittest
from unittest.mock import Mock
from botocore.exceptions import ClientError
from boto3.dynamodb.types import TypeSerializer,TypeDeserializer
from fixtures import fixture
from service import Service,ApiError
from storage import MemoryStore
from maps import AmazonMaps,DynamoMapCache,coordinate_e6,point

class FakeCache:
    def __init__(self):self.items={};self.calls=[]
    def get(self,key):
        data=self.items.get(key)
        return data if data and data['expiresAt']>int(time.time()) else None
    def put(self,key,data):self.items[key]=copy.deepcopy(data)
    def consume(self,kind,limit):self.calls.append((kind,limit))

class MapsTests(unittest.TestCase):
    def setUp(self):
        self.cache=FakeCache();self.routes=Mock();self.places=Mock();self.keys=Mock()
        self.keys.describe_key.return_value={'Key':'v1.public.test-key'}
        self.places.geocode.return_value={'ResultItems':[{'Title':'Matched public shelter','Address':{'Label':'Actual public address'},'Position':[73.1754843,22.3293285]}]}
        self.routes.calculate_routes.return_value={'Routes':[{'Summary':{'Distance':2000,'Duration':480},'Legs':[{'Geometry':{'LineString':[[73.3,22.3],[73.2,22.33]]}}]}]}
        self.maps=AmazonMaps(self.cache,'scoped-map-key','ap-southeast-2',{'location':self.keys,'geo-routes':self.routes,'geo-places':self.places})
        self.start={'id':'center','name':'Actual collection','address':'Actual collection address','latitudeE6':22300000,'longitudeE6':73300000,'coordinatesVerified':True}
        self.end={'id':'shelter','name':'Actual shelter','address':'Actual shelter address','latitudeE6':22330000,'longitudeE6':73200000,'coordinatesVerified':True}
    def test_coordinates_are_bounded_finite_and_stored_as_microdegrees(self):
        self.assertEqual(coordinate_e6('22.3293285',True),22329329)
        self.assertEqual(coordinate_e6('73.1754843'),73175484)
        for value,latitude in [('NaN',True),('Infinity',False),('',True),(True,True),('91',True),('181',False),('-181',False),('9'*60,False)]:
            with self.assertRaises(ApiError):coordinate_e6(value,latitude)
        with self.assertRaises(ApiError):point({'latitudeE6':1,'longitudeE6':1})
    def test_route_cache_reuses_results_and_changed_coordinates_invalidate_it(self):
        first=self.maps.route(self.start,self.end,'Car');second=self.maps.route(self.start,self.end,'Car')
        self.assertFalse(first['cached']);self.assertTrue(second['cached']);self.assertEqual(self.routes.calculate_routes.call_count,1)
        self.assertEqual(first['distanceM'],2000);self.assertEqual(first['geometryE6'][0],[73300000,22300000])
        self.assertEqual(self.routes.calculate_routes.call_args.kwargs['Origin'],[73.3,22.3])
        self.assertEqual(self.routes.calculate_routes.call_args.kwargs['Traffic'],{'Usage':'IgnoreTrafficData'})
        changed={**self.start,'longitudeE6':73301000};self.maps.route(changed,self.end,'Car')
        self.assertEqual(self.routes.calculate_routes.call_count,2)
        self.assertEqual(len(self.cache.calls),2)
        with self.assertRaises(ApiError):self.maps.route(self.start,self.end,'Scooter')
    def test_missing_unchecked_pins_do_not_consume_paid_calls(self):
        with self.assertRaises(ApiError):self.maps.route({**self.start,'coordinatesVerified':False},self.end,'Car')
        self.assertEqual(self.cache.calls,[]);self.routes.calculate_routes.assert_not_called()
    def test_geocode_uses_storage_permission_and_never_verifies_a_candidate(self):
        result=self.maps.geocode(self.end);cached=self.maps.geocode(self.end)
        self.assertTrue(cached['cached']);self.assertEqual(self.places.geocode.call_count,1)
        self.assertEqual(self.places.geocode.call_args.kwargs['IntendedUse'],'Storage')
        self.assertEqual(result['candidates'][0]['latitudeE6'],22329329)
        self.assertNotIn('coordinatesVerified',result['candidates'][0])
    def test_daily_lookup_cap_fails_before_provider_call(self):
        self.cache.consume=Mock(side_effect=ApiError(429,'MAP_DAILY_LIMIT','Daily limit reached'))
        with self.assertRaises(ApiError):self.maps.route(self.start,self.end,'Car')
        self.routes.calculate_routes.assert_not_called()
    def test_no_route_does_not_invent_a_straight_line(self):
        self.routes.calculate_routes.return_value={'Routes':[]}
        with self.assertRaises(ApiError) as error:self.maps.route(self.start,self.end,'Car')
        self.assertEqual(error.exception.code,'NO_MAP_ROUTE');self.assertEqual(self.cache.items,{})
    def test_dynamo_counter_is_conditional_and_expired_cache_is_ignored(self):
        cache=DynamoMapCache.__new__(DynamoMapCache);cache.ddb=Mock();cache.table='table';cache.pk='MAP_CACHE#actual';cache.ser=TypeSerializer();cache.des=TypeDeserializer()
        cache.ddb.update_item.side_effect=ClientError({'Error':{'Code':'ConditionalCheckFailedException'}},'UpdateItem')
        with self.assertRaises(ApiError) as error:cache.consume('ROUTE',50)
        self.assertEqual(error.exception.status,429)
        self.assertIn('ConditionExpression',cache.ddb.update_item.call_args.kwargs)
        cache.ddb.get_item.return_value={'Item':{'PK':{'S':cache.pk},'SK':{'S':'route'},'expiresAt':{'N':str(int(time.time())-1)}}}
        self.assertIsNone(cache.get('route'))

class LocationSetupTests(unittest.TestCase):
    def setUp(self):
        rows={k:v for k,v in fixture().items() if k=='META' or k.startswith('MEMBER#')};rows['META'].update(mode='LIVE',generation=1)
        for key,member in rows.items():
            if key.startswith('MEMBER#'):member['emailVerified']=True
        rows['MEMBER#demo-shelter-x'].update(active=False,shelterId=None)
        self.store=MemoryStore(rows);self.maps=Mock();self.service=Service(self.store,maps=self.maps);self.seq=0
    def cmd(self,action,body,actor='demo-coordinator'):
        self.seq+=1;return self.service.command(actor,'location-test-'+str(self.seq),action,body)
    def proposal(self):
        return self.cmd('propose_shelter_location',{'name':'Actual shelter','address':'Checked public handover address','latitude':'22.3293285','longitude':'73.1754843','checked':True},'demo-shelter-x')['id']
    def test_pending_shelter_can_propose_but_cannot_self_verify_or_access_operations(self):
        pid=self.proposal();rows=self.store.snapshot();self.assertEqual([k for k in rows if k.startswith('SHELTER#')],[])
        self.assertFalse(rows['MEMBER#demo-shelter-x']['active'])
        self.assertEqual(len(self.service.location_proposals('demo-shelter-x')['proposals']),1)
        self.assertEqual(self.service.location_proposals('demo-shelter-y')['proposals'],[])
        for action,body in [('save_coordinates',{'kind':'SHELTER','id':'x','checked':True,'latitude':'22','longitude':'73'}),('review_shelter_location',{'id':pid,'approved':True,'checked':True})]:
            with self.assertRaises(ApiError):self.cmd(action,body,'demo-shelter-x')
        with self.assertRaises(ApiError):self.service.overview('demo-shelter-x')
        with self.assertRaises(ApiError):self.proposal()
    def test_coordinator_location_review_keeps_membership_approval_separate(self):
        pid=self.proposal()
        with self.assertRaises(ApiError):self.cmd('review_shelter_location',{'id':pid,'approved':True})
        self.cmd('review_shelter_location',{'id':pid,'approved':True,'checked':True})
        rows=self.store.snapshot();member=rows['MEMBER#demo-shelter-x'];self.assertFalse(member['active'])
        location=rows['SHELTER#'+member['preferredShelterId']]
        self.assertTrue(location['verified']);self.assertTrue(location['coordinatesVerified']);self.assertEqual(location['latitudeE6'],22329329)
        self.cmd('approve_member',{'sub':'demo-shelter-x','shelterId':location['id'],'identityChecked':True,'contactChecked':True})
        self.assertTrue(self.service.overview('demo-shelter-x')['member']['active'])
    def test_pending_location_corrections_reuse_approved_site_instead_of_creating_duplicates(self):
        pid=self.proposal();self.cmd('review_shelter_location',{'id':pid,'approved':True,'checked':True})
        original=self.store.snapshot()['MEMBER#demo-shelter-x']['preferredShelterId']
        pid=self.proposal();self.cmd('review_shelter_location',{'id':pid,'approved':True,'checked':True})
        rows=self.store.snapshot();self.assertEqual(len([k for k in rows if k.startswith('SHELTER#')]),1)
        self.assertEqual(rows['MEMBER#demo-shelter-x']['preferredShelterId'],original)
    def test_pin_setting_requires_coordinator_check_and_uses_no_fake_coordinates(self):
        center=self.cmd('create_location',{'kind':'CENTER','name':'Actual center','address':'Actual public address','checked':True})['id']
        self.assertNotIn('latitudeE6',self.store.snapshot()['CENTER#'+center])
        body={'kind':'CENTER','id':center,'latitude':'22.3','longitude':'73.3','checked':True}
        with self.assertRaises(ApiError):self.cmd('save_coordinates',body,'demo-donor')
        with self.assertRaises(ApiError):self.cmd('save_coordinates',{**body,'checked':False})
        self.cmd('save_coordinates',body);row=self.store.snapshot()['CENTER#'+center]
        self.assertEqual(point(row),[73.3,22.3]);self.assertEqual(row['coordinatesCheckedBy'],'demo-coordinator')
        self.cmd('update_location',{'kind':'CENTER','id':center,'name':'Actual center','address':'Corrected public handover address','checked':True})
        self.assertNotIn('latitudeE6',self.store.snapshot()['CENTER#'+center])
    def test_donors_cannot_spend_address_lookup_quota_or_submit_shelter_sites(self):
        with self.assertRaises(ApiError):self.service.geocode_shelter_proposal('demo-donor',{'address':'A public address'})
        with self.assertRaises(ApiError):self.service.geocode_location('demo-donor',{'kind':'CENTER','id':'x'})
        with self.assertRaises(ApiError):self.cmd('propose_shelter_location',{'name':'Fake self grant'},'demo-donor')
        self.maps.geocode.assert_not_called()
    def test_pending_shelter_can_access_own_map_setup_only(self):
        self.service.map_config('demo-shelter-x');self.maps.config.assert_called_once()
        self.service.geocode_shelter_proposal('demo-shelter-x',{'address':'Actual public shelter address'})
        self.assertEqual(self.maps.geocode.call_count,1)
        self.assertEqual(self.service.location_proposals('demo-shelter-x')['proposals'],[])
