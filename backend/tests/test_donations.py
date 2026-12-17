import copy,io,unittest
from unittest.mock import Mock
from tests import test_setup
from service import Service,ApiError
from photos import S3Photos,MAX_BYTES

class DonationWorkflowTests(test_setup.SetupTests):
    def prepare(self,quantity=7):
        center=self.location('CENTER','Checked collection point');shelter=self.location('SHELTER','Checked shelter')
        self.cmd('assign_shelter',{'sub':'demo-shelter-x','shelterId':shelter})
        self.cmd('save_route',{'centerId':center,'shelterId':shelter,'distanceM':2000,'checked':True})
        p=self.cmd('pledge',{'centerId':center,'sku':'BLANKET','qty':quantity},'demo-donor')
        self.cmd('receive',{'id':p['id'],'accepted':quantity})
        self.cmd('requirement',{'sku':'BLANKET','priority':'HIGH','qty':quantity},'demo-shelter-x')
        return center,shelter,p['id']
    def test_verified_board_and_exact_once_appreciation(self):
        _,_,pid=self.prepare()
        donor=self.svc.overview('demo-donor');self.assertEqual(donor['globalRequirements'][0]['need'],7)
        self.assertEqual(donor['profile']['stats']['donatedItemsDelivered'],0)
        plan=self.svc.preview('demo-coordinator');self.cmd('approve',{'revision':plan['revision'],'digest':plan['digest']})
        task=self.svc.overview('demo-coordinator')['tasks'][0]
        self.assertEqual(task['donations'][0]['pledgeId'],pid)
        self.assertEqual(self.svc.overview('demo-donor')['globalRequirements'],[])
        self.cmd('claim',{'id':task['id'],'canCarry':True},'demo-volunteer-one')
        self.cmd('pickup',{'id':task['id'],'confirmedQty':7})
        self.assertEqual(self.svc.overview('demo-donor')['pledges'][0]['inTransitQty'],7)
        self.assertTrue(any(n['kind']=='DELIVERY_UPDATE' and 'in transit' in n['text'] for n in self.svc.overview('demo-donor')['notices']))
        self.assertTrue(any('physical pickup' in n['text'] for n in self.svc.overview('demo-shelter-x')['notices']))
        self.cmd('arrive',{'id':task['id']},'demo-volunteer-one')
        code=next(t for t in self.svc.overview('demo-shelter-x')['tasks'] if t['id']==task['id'])['handoverCode']
        self.cmd('verify_handover',{'id':task['id'],'code':code},'demo-volunteer-one')
        self.assertEqual([n for n in self.svc.overview('demo-donor')['notices'] if n['kind']=='DELIVERY_CONFIRMED'],[])
        body={'id':task['id'],'confirmedQty':7};key='exact-receipt-key'
        self.svc.command('demo-shelter-x',key,'confirm',body)
        self.svc.command('demo-shelter-x',key,'confirm',body)
        with self.assertRaises(ApiError):self.cmd('confirm',body,'demo-shelter-x')
        donor=self.svc.overview('demo-donor');self.assertEqual(len([n for n in donor['notices'] if n['kind']=='DELIVERY_CONFIRMED']),1)
        self.assertEqual(donor['profile']['stats']['donatedItemsDelivered'],7)
        self.assertEqual(donor['pledges'][0]['inTransitQty'],0)
        self.assertEqual(donor['pledges'][0]['reservedQty'],0)
    def test_repair_releases_reserved_donor_batches(self):
        self.prepare(10);plan=self.svc.preview('demo-coordinator');self.cmd('approve',{'revision':plan['revision'],'digest':plan['digest']})
        req=self.svc.overview('demo-shelter-x')['requirements'][0]
        self.cmd('external',{'id':req['id'],'qty':4},'demo-shelter-x')
        repair=self.svc.repair_preview('demo-coordinator')
        self.cmd('repair',{'revision':repair['revision'],'digest':repair['digest']})
        p=self.svc.overview('demo-donor')['pledges'][0];self.assertEqual(p['reservedQty'],6)
        self.assertEqual(sum(t['quantity'] for t in p['tracking']),6)
    def test_custom_categories_validate_and_work_in_intake(self):
        with self.assertRaises(ApiError):self.cmd('create_category',{'name':'Shoes','group':'Clothing','unit':'pairs'},'demo-donor')
        cat=self.cmd('create_category',{'name':'Shoes','group':'Clothing','unit':'pairs'})['id']
        with self.assertRaises(ApiError):self.cmd('create_category',{'name':'shoes','group':'Clothing','unit':'pairs'})
        center=self.location('CENTER','Actual point')
        p=self.cmd('pledge',{'centerId':center,'sku':cat,'qty':2},'demo-donor')
        self.cmd('receive',{'id':p['id'],'accepted':2})
        self.assertEqual(self.svc.overview('demo-coordinator')['stock'][0]['sku'],cat)
    def test_contact_cannot_be_forged_and_name_requires_review(self):
        with self.assertRaises(ApiError):self.cmd('sync_contact',{'email':'fake@example.org','emailVerified':True},'demo-donor')
        identity=Mock();identity.contact.return_value={'email':'actual@example.org','email_verified':'true'}
        self.svc=Service(self.store,identity=identity)
        self.cmd('sync_contact',{'email':'fake@example.org'},'demo-donor')
        self.assertEqual(self.svc.overview('demo-donor')['member']['email'],'actual@example.org')
        req=self.cmd('request_profile_change',{'name':'Checked Name','reason':'Correct legal name'},'demo-donor')['id']
        with self.assertRaises(ApiError):self.cmd('resolve_profile_change',{'id':req,'approved':True})
        self.cmd('resolve_profile_change',{'id':req,'approved':True,'identityChecked':True})
        self.assertEqual(self.svc.overview('demo-donor')['member']['displayName'],'Checked Name')
    def test_announcements_are_scoped_and_private_messages_stay_private(self):
        self.cmd('announcement',{'audience':'VOLUNTEER','text':'Collection update'})
        self.assertEqual(self.svc.messages('demo-donor')['announcements'],[])
        self.assertEqual(len(self.svc.messages('demo-volunteer-one')['announcements']),1)
        with self.assertRaises(ApiError):self.cmd('announcement',{'audience':'ALL','text':'Fake official update'},'demo-donor')

class PhotoTests(unittest.TestCase):
    def setUp(self):
        self.photos=S3Photos.__new__(S3Photos);self.photos.bucket='private';self.photos.campaign='actual';self.photos.s3=Mock()
        self.key=self.photos.prefix('alice','donations')+'one.png'
        self.photos.s3.head_object.return_value={'ContentLength':32,'ContentType':'image/png'}
        self.photos.s3.get_object.side_effect=lambda **kwargs:{'Body':io.BytesIO(b'\x89PNG\r\n\x1a\n'+b'0'*24)}
    def test_ownership_limits_and_image_content(self):
        self.assertEqual(self.photos.validate('alice',[self.key]),[self.key])
        for keys in [[self.key]*2,[self.key.replace('alice','bob')],[self.key+str(i) for i in range(7)]]:
            with self.assertRaises(ApiError):self.photos.validate('alice',keys)
        self.photos.s3.head_object.return_value={'ContentLength':MAX_BYTES+1,'ContentType':'image/png'}
        with self.assertRaises(ApiError):self.photos.validate('alice',[self.key])
        self.photos.s3.head_object.return_value={'ContentLength':32,'ContentType':'image/png'}
        self.photos.s3.get_object.side_effect=lambda **kwargs:{'Body':io.BytesIO(b'<script>not a photo</script>')}
        with self.assertRaises(ApiError):self.photos.validate('alice',[self.key])
    def test_signed_upload_has_size_type_and_expiry_constraints(self):
        self.photos.s3.generate_presigned_post.return_value={'url':'https://private.s3.amazonaws.com','fields':{}}
        result=self.photos.upload('alice','donations','image/png')
        self.assertTrue(result['key'].startswith(self.photos.prefix('alice','donations')))
        args=self.photos.s3.generate_presigned_post.call_args.kwargs
        self.assertEqual(args['ExpiresIn'],300)
        self.assertIn(['content-length-range',1,MAX_BYTES],args['Conditions'])
        with self.assertRaises(ApiError):self.photos.upload('alice','donations','image/svg+xml')
