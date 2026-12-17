import copy,unittest
from fixtures import fixture
from service import Service,ApiError
from storage import MemoryStore


class SetupTests(unittest.TestCase):
    def setUp(self):
        rows=fixture()
        self.members={k:copy.deepcopy(v) for k,v in rows.items() if k.startswith('MEMBER#')}
        rows={k:v for k,v in rows.items() if k=='META' or k.startswith('MEMBER#')}
        rows['META'].update(mode='LIVE',generation=1,name='WinterAid')
        self.store=MemoryStore(rows);self.svc=Service(self.store);self.sequence=0
    def cmd(self,action,body,actor='demo-coordinator'):
        self.sequence+=1
        if action=='pledge':body={'description':'Actual clean usable essentials for the checked drive',**body}
        if action=='assign_shelter':body={**body,'identityChecked':True,'contactChecked':True}
        return self.svc.command(actor,'setup-key-'+str(self.sequence),action,body)
    def location(self,kind,name):
        return self.cmd('create_location',{'kind':kind,'name':name,'address':'Verified public handover address','checked':True})['id']
    def test_empty_campaign_and_settings_keep_all_members(self):
        view=self.svc.overview('demo-coordinator')
        for field in ['stock','tasks','requirements','centers','shelters','routes']:self.assertEqual(view[field],[])
        self.cmd('campaign_settings',{'name':'Actual relief drive','radiusM':25000,'claimMinutes':60})
        rows=self.store.snapshot();self.assertEqual(rows['META']['radiusM'],25000)
        self.assertEqual(rows['META']['claimTtlSec'],3600)
        for key,value in self.members.items():self.assertEqual(rows[key],value)
    def test_setup_requires_coordinator_and_checked_locations(self):
        with self.assertRaises(ApiError):self.cmd('create_location',{'kind':'CENTER','name':'Actual','address':'Address','checked':True},'demo-donor')
        with self.assertRaises(ApiError):self.cmd('create_location',{'kind':'CENTER','name':'Actual','address':'Address','checked':False})
        self.assertEqual(self.svc.overview('demo-coordinator')['centers'],[])
    def test_full_user_entered_workflow(self):
        center=self.location('CENTER','Real collection point');shelter=self.location('SHELTER','Real shelter')
        self.cmd('assign_shelter',{'sub':'demo-shelter-x','shelterId':shelter})
        self.cmd('save_route',{'centerId':center,'shelterId':shelter,'distanceM':2500,'checked':True})
        pledge=self.cmd('pledge',{'centerId':center,'sku':'BLANKET','qty':7},'demo-donor')
        self.assertEqual(self.svc.overview('demo-coordinator')['stock'],[])
        self.cmd('receive',{'id':pledge['id'],'accepted':7,'rejected':0})
        self.cmd('requirement',{'sku':'BLANKET','priority':'HIGH','qty':7},'demo-shelter-x')
        plan=self.svc.preview('demo-coordinator');self.assertEqual(plan['routeSource'],'COORDINATOR_ENTERED')
        self.assertEqual(plan['optimized']['allocated'],7)
        self.cmd('approve',{'revision':plan['revision'],'digest':plan['digest']})
        task=self.svc.overview('demo-coordinator')['tasks'][0]
        self.cmd('claim',{'id':task['id'],'canCarry':True},'demo-volunteer-one')
        self.cmd('pickup',{'id':task['id'],'confirmedQty':7})
        self.cmd('arrive',{'id':task['id']},'demo-volunteer-one')
        code=next(t for t in self.svc.overview('demo-shelter-x')['tasks'] if t['id']==task['id'])['handoverCode']
        self.cmd('verify_handover',{'id':task['id'],'code':code},'demo-volunteer-one')
        self.cmd('confirm',{'id':task['id'],'confirmedQty':7},'demo-shelter-x')
        self.assertEqual(self.svc.overview('demo-coordinator')['stock'][0]['delivered'],7)
    def test_missing_route_cannot_allocate(self):
        center=self.location('CENTER','Real center');shelter=self.location('SHELTER','Real shelter')
        self.cmd('assign_shelter',{'sub':'demo-shelter-x','shelterId':shelter})
        pledge=self.cmd('pledge',{'centerId':center,'sku':'JACKET','qty':2},'demo-donor')
        self.cmd('receive',{'id':pledge['id'],'accepted':2})
        self.cmd('requirement',{'sku':'JACKET','priority':'NORMAL','qty':2},'demo-shelter-x')
        self.assertEqual(self.svc.preview('demo-coordinator')['optimized']['allocated'],0)
    def test_old_operation_key_cannot_replay_after_activation(self):
        self.store._items['OP#demo-coordinator#previous-key']={'generation':0,'hash':'anything','result':{'message':'old'}}
        with self.assertRaises(ApiError) as error:self.svc.command('demo-coordinator','previous-key','campaign_settings',{})
        self.assertEqual(error.exception.code,'PREVIOUS_CAMPAIGN_OPERATION')
