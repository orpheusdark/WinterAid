import copy,unittest
from unittest.mock import Mock,patch
from concurrent.futures import ThreadPoolExecutor
from campaigns import Campaigns,MemoryCampaignRepository
from fixtures import fixture
from service import Service,ApiError
from app import invoke,handler

class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.repo=MemoryCampaignRepository('winter-demo',fixture())
        self.identity=Mock();self.identity.contact.return_value={'sub':'demo-donor','name':'Verified Account','email':'verified@example.org','email_verified':'true'}
        self.directory=Campaigns(self.repo,self.identity)
    def create(self,key='create-drive-one',**overrides):
        body={'name':'Actual winter drive','description':'A separately managed relief drive',
            'centerName':'Collection center','centerAddress':'Public checked collection address','centerChecked':True}
        return self.directory.create('demo-coordinator',key,{**body,**overrides})['id']
    def join(self,cid,role='DONOR',actor='demo-donor'):
        return self.directory.join(actor,cid,'join-drive-key',{'role':role})
    def test_creation_starts_with_one_checked_center_and_preserves_existing_users(self):
        before=self.repo.store(self.repo.root).snapshot();cid=self.create();self.assertEqual(cid,self.create())
        self.assertEqual(before,self.repo.store(self.repo.root).snapshot())
        child=Service(self.repo.store(cid)).overview('demo-coordinator')
        for field in ['pledges','tasks','stock','shelters','requirements','notices']:self.assertEqual(child[field],[])
        self.assertEqual(len(child['centers']),1)
        center=child['centers'][0]
        self.assertTrue(center['verified']);self.assertEqual(child['campaign']['fixedCenterId'],center['id'])
        self.assertEqual(child['member']['role'],'COORDINATOR')
        with self.assertRaises(ApiError):self.directory.create('demo-coordinator','create-drive-one',{'name':'Different drive'})
    def test_creation_requires_checked_center_and_valid_cloud_cover(self):
        with self.assertRaises(ApiError):self.create(centerChecked=False)
        photos=Mock();photos.url.return_value='https://example.test/signed-cover'
        self.directory=Campaigns(self.repo,self.identity,photos)
        with self.assertRaises(ApiError):self.create()
        self.assertEqual(self.repo.ids(),[self.repo.root])
        cover='uploads/winter-demo/campaign-covers/demo-coordinator/cover.png'
        cid=self.create(coverKey=cover)
        self.assertEqual(cid,self.create(coverKey=cover))
        photos.validate.assert_called_once_with('demo-coordinator',[cover],'campaign-covers')
        listing=self.directory.listing('demo-donor')
        entry=next(c for c in listing['campaigns'] if c['id']==cid)
        self.assertEqual(entry['coverUrl'],photos.url.return_value)
        self.assertEqual(entry['collectionCenter']['address'],'Public checked collection address')
        self.assertNotIn('coverKey',entry)
    def test_only_existing_administrators_can_create(self):
        for actor in ['demo-donor','demo-volunteer-one','unknown']:
            with self.assertRaises(ApiError):self.directory.create(actor,'valid-operation-key',{'name':'Another drive'})
        self.assertEqual(self.repo.ids(),['winter-demo'])
    def test_parallel_creation_retry_does_not_duplicate(self):
        with ThreadPoolExecutor(max_workers=2) as pool:ids=list(pool.map(lambda _:self.create(),range(2)))
        self.assertEqual(ids[0],ids[1]);self.assertEqual(len(self.repo.ids()),2)
    def test_join_uses_trusted_identity_and_cannot_self_promote(self):
        cid=self.create()
        with self.assertRaises(ApiError):self.join(cid,'COORDINATOR')
        self.join(cid)
        self.join(cid,'SHELTER')
        member=self.repo.member(cid,'demo-donor')
        self.assertEqual(member['role'],'DONOR');self.assertEqual(member['email'],'verified@example.org')
        self.assertIsNone(member['shelterId']);self.assertTrue(member['active'])
    def test_approvals_and_identity_checks_are_campaign_specific(self):
        cid=self.create();self.join(cid,'VOLUNTEER','demo-volunteer-one')
        self.assertTrue(self.repo.member('winter-demo','demo-volunteer-one')['active'])
        self.assertFalse(self.repo.member(cid,'demo-volunteer-one')['active'])
        with self.assertRaises(ApiError):Service(self.repo.store(cid)).overview('demo-volunteer-one')
        Service(self.repo.store(cid)).command('demo-coordinator','approve-actual-user','approve_member',{'sub':'demo-volunteer-one','identityChecked':True,'contactChecked':True})
        self.assertEqual(Service(self.repo.store(cid)).overview('demo-volunteer-one')['tasks'],[])
    def test_data_and_command_keys_are_isolated(self):
        first=self.create();second=self.create('create-second-drive');self.join(first);self.join(second)
        a=Service(self.repo.store(first));b=Service(self.repo.store(second))
        center=a.overview('demo-coordinator')['centers'][0]['id']
        self.assertNotEqual(b.overview('demo-coordinator')['centers'][0]['id'],center)
        body={'kind':'SHELTER','name':'First shelter','address':'Public checked shelter address','checked':True}
        a.command('demo-coordinator','same-key-separate-campaign','create_location',body)
        b.command('demo-coordinator','same-key-separate-campaign','create_location',{**body,'name':'Other shelter'})
        with self.assertRaises(ApiError) as error:a.command('demo-coordinator','another-center-key','create_location',{**body,'kind':'CENTER'})
        self.assertEqual(error.exception.code,'FIXED_COLLECTION_CENTER')
        with self.assertRaises(ApiError):b.command('demo-donor','donation-bad-location','pledge',{'centerId':center,'sku':'BLANKET','qty':2,'description':'Clean winter items'})
        a.command('demo-donor','private-message-key','message',{'recipientSub':'demo-coordinator','text':'Private details for the first campaign'})
        self.assertEqual(b.messages('demo-coordinator')['messages'],[])
        self.assertEqual(b.overview('demo-coordinator')['notices'],[])
        status,_=invoke(b,'demo-coordinator','GET','/v1/campaigns/'+first+'/overview',{},{});self.assertEqual(status,404)
    def test_new_campaign_allocates_only_accepted_units_to_requested_shelter(self):
        cid=self.create();self.join(cid);self.join(cid,'SHELTER','shelter-contact')
        service=Service(self.repo.store(cid))
        def coordinator(action,body):return service.command('demo-coordinator','setup-'+action,action,body)
        center=service.overview('demo-coordinator')['centers'][0]['id']
        shelter=coordinator('create_location',{'kind':'SHELTER','name':'Checked shelter','address':'Public shelter address','checked':True})['id']
        coordinator('approve_member',{'sub':'shelter-contact','shelterId':shelter,'identityChecked':True,'contactChecked':True})
        coordinator('save_route',{'centerId':center,'shelterId':shelter,'distanceM':2000,'checked':True})
        service.command('shelter-contact','request-blankets','requirement',{'sku':'BLANKET','qty':5,'priority':'HIGH'})
        pledge=service.command('demo-donor','pledge-blankets','pledge',{'centerId':center,'sku':'BLANKET','qty':4,'description':'Four clean winter blankets.'})['id']
        self.assertEqual(service.preview('demo-coordinator')['optimized']['allocated'],0)
        coordinator('receive',{'id':pledge,'accepted':3,'rejected':1})
        plan=service.preview('demo-coordinator')
        self.assertEqual(plan['optimized']['allocated'],3)
        coordinator('approve',{'revision':plan['revision'],'digest':plan['digest']})
        incoming=service.overview('shelter-contact')['tasks']
        self.assertEqual([(t['centerId'],t['shelterId'],t['quantity']) for t in incoming],[(center,shelter,3)])
    def test_pending_and_unjoined_campaigns_are_discoverable_without_operations(self):
        cid=self.create();listing=self.directory.listing('demo-donor')
        entry=next(c for c in listing['campaigns'] if c['id']==cid)
        self.assertFalse(entry['joined']);self.assertFalse(listing['canCreate'])
        with self.assertRaises(ApiError):Service(self.repo.store(cid)).overview('demo-donor')
        self.identity.contact.return_value['email_verified']='false'
        with self.assertRaises(ApiError):self.join(cid)
        self.assertIsNone(self.repo.member(cid,'demo-donor'))
    def test_http_routes_select_campaign_and_require_membership(self):
        cid=self.create()
        event={'requestContext':{'http':{'method':'GET'},'authorizer':{'jwt':{'claims':{'sub':'demo-donor','token_use':'access'}}}},'rawPath':'/v1/campaigns/'+cid+'/overview'}
        with patch.dict('os.environ',{'CAMPAIGN_ID':'winter-demo','TABLE_NAME':'test'}),patch('app.DynamoCampaignRepository',return_value=self.repo):
            self.assertEqual(handler(event,None)['statusCode'],403)
            self.join(cid);self.assertEqual(handler(event,None)['statusCode'],200)
            event['rawPath']='/v1/campaigns';self.assertEqual(handler(event,None)['statusCode'],200)
            event['rawPath']='/v1/campaigns/not-found/overview';self.assertEqual(handler(event,None)['statusCode'],404)
    def test_recovery_visits_all_campaigns_and_only_reopens_expired_uncollected_claims(self):
        import recovery
        cid=self.create();store=self.repo.store(self.repo.root)
        store._items['MEMBER#winteraid-recovery-worker']={'sub':'winteraid-recovery-worker','role':'COORDINATOR','displayName':'Recovery','active':True}
        service=Service(store);plan=service.preview('demo-coordinator')
        service.command('demo-coordinator','approve-recovery-plan','approve',{'revision':plan['revision'],'digest':plan['digest']})
        tasks=service.overview('demo-coordinator')['tasks']
        for task,actor in zip(tasks,['demo-volunteer-one','demo-volunteer-two']):
            service.command(actor,'claim-recovery-task','claim',{'id':task['id'],'canCarry':True})
        service.command('demo-coordinator','pickup-recovery-task','pickup',{'id':tasks[1]['id'],'confirmedQty':tasks[1]['quantity']})
        for task in tasks:store._items['TASK#'+task['id']]['claimExpiresAt']=0
        stock_before=copy.deepcopy(service.overview('demo-coordinator')['stock'])
        with patch.dict('os.environ',{'CAMPAIGN_ID':self.repo.root,'TABLE_NAME':'test'}),patch('recovery.DynamoCampaignRepository',return_value=self.repo):
            self.assertEqual(recovery.handler({},None)['reopened'],1)
            self.assertEqual(recovery.handler({},None)['reopened'],0)
        after={t['id']:t for t in service.overview('demo-coordinator')['tasks']}
        self.assertEqual(after[tasks[0]['id']]['status'],'OPEN')
        self.assertEqual(after[tasks[1]['id']]['status'],'PICKED_UP')
        self.assertEqual(stock_before,service.overview('demo-coordinator')['stock'])
        self.assertEqual(Service(self.repo.store(cid)).overview('demo-coordinator')['tasks'],[])
