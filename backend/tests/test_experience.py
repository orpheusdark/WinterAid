import base64,copy,unittest
from unittest.mock import patch
from fixtures import fixture
from storage import MemoryStore
from service import Service,ApiError
from app import handler,invoke

class ExperienceTests(unittest.TestCase):
    def setUp(self):
        rows={k:v for k,v in fixture().items() if k=='META' or k.startswith('MEMBER#')}
        rows['META'].update(mode='LIVE',generation=1,name='Actual drive')
        rows['MEMBER#another-donor']={'sub':'another-donor','role':'DONOR','displayName':'Other Donor','active':True}
        rows['MEMBER#demo-donor']['displayName']='Actual Contributor'
        self.store=MemoryStore(rows);self.service=Service(self.store);self.seq=0
    def cmd(self,action,body,actor='demo-coordinator',key=None):
        self.seq+=1
        if action in {'pledge','edit_pledge'}:body={'description':'Clean usable items with an actual physical handover',**body}
        return self.service.command(actor,key or 'experience-key-'+str(self.seq),action,body)
    def prepare(self,quantity=6):
        self.center=self.cmd('create_location',{'kind':'CENTER','name':'Checked collection','address':'Checked public handover address','checked':True})['id']
        self.shelter=self.cmd('create_location',{'kind':'SHELTER','name':'Checked shelter','address':'Checked shelter handover address','checked':True})['id']
        self.cmd('assign_shelter',{'sub':'demo-shelter-x','shelterId':self.shelter,'identityChecked':True,'contactChecked':True})
        self.cmd('save_route',{'centerId':self.center,'shelterId':self.shelter,'distanceM':2000,'checked':True})
        self.pledge=self.cmd('pledge',{'centerId':self.center,'sku':'BLANKET','qty':quantity,'listingVisible':True,'title':'Clean actual blankets'},'demo-donor')['id']
        self.cmd('receive',{'id':self.pledge,'accepted':quantity})
        self.cmd('requirement',{'sku':'BLANKET','qty':quantity,'priority':'HIGH'},'demo-shelter-x')
        plan=self.service.preview('demo-coordinator');self.cmd('approve',{'revision':plan['revision'],'digest':plan['digest']})
        self.task=self.service.overview('demo-coordinator')['tasks'][0]['id'];self.quantity=quantity
    def arrive(self):
        self.cmd('claim',{'id':self.task,'canCarry':True},'demo-volunteer-one')
        self.cmd('pickup',{'id':self.task,'confirmedQty':self.quantity})
        return self.cmd('arrive',{'id':self.task},'demo-volunteer-one')
    def verify(self):
        task=next(t for t in self.service.overview('demo-shelter-x')['tasks'] if t['id']==self.task)
        return self.cmd('verify_handover',{'id':self.task,'code':task['handoverCode']},'demo-volunteer-one')
    def complete(self):
        self.arrive();self.verify();return self.cmd('confirm',{'id':self.task,'confirmedQty':self.quantity},'demo-shelter-x')
    def test_points_require_a_verified_exact_receipt_and_retries_cannot_duplicate(self):
        self.prepare();self.arrive()
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],0)
        with self.assertRaises(ApiError):self.cmd('confirm',{'id':self.task,'confirmedQty':self.quantity},'demo-shelter-x')
        self.verify();self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],0)
        body={'id':self.task,'confirmedQty':self.quantity}
        self.cmd('confirm',body,'demo-shelter-x','same-receipt-key')
        self.cmd('confirm',body,'demo-shelter-x','same-receipt-key')
        with self.assertRaises(ApiError):self.cmd('confirm',body,'demo-shelter-x')
        reward=self.service.overview('demo-donor')['rewards']
        self.assertEqual(reward['points'],6);self.assertEqual(len(reward['awards']),1);self.assertEqual(reward['badge'],'First warmth')
        self.assertEqual(reward['leaderboard'][0]['points'],6);self.assertTrue(reward['optedIn']);self.assertEqual(reward['completedDonations'],1)
    def test_handover_code_is_hidden_from_volunteer_coordinator_and_donor(self):
        self.prepare();result=self.arrive()
        self.assertNotIn('handoverCode',result['task'])
        for actor in ['demo-coordinator','demo-volunteer-one']:
            self.assertNotIn('handoverCode',self.service.overview(actor)['tasks'][0])
        code=self.service.overview('demo-shelter-x')['tasks'][0]['handoverCode'];self.assertEqual(len(code),6)
        self.assertNotIn('handoverCode',self.service.overview('demo-donor')['pledges'][0]['tracking'][0])
        with self.assertRaises(ApiError):self.cmd('verify_handover',{'id':self.task,'code':code},'demo-volunteer-two')
        self.verify();self.assertNotIn('handoverCode',self.service.overview('demo-shelter-x')['tasks'][0])
    def test_qr_is_readable_only_by_shelter_and_does_not_replace_receipt(self):
        self.prepare();self.arrive()
        shelter_task=self.service.overview('demo-shelter-x')['tasks'][0]
        token=shelter_task['handoverQrToken']
        self.assertRegex(token,r'^[A-Za-z0-9_-]{43}$')
        for actor in ('demo-volunteer-one','demo-coordinator'):
            self.assertNotIn('handoverQrToken',self.service.overview(actor)['tasks'][0])
        data={'id':self.task,'qrToken':token}
        with self.assertRaises(ApiError):self.cmd('verify_handover',data,'demo-volunteer-two')
        self.assertTrue(self.cmd('verify_handover',data,'demo-volunteer-one')['task']['handoverVerifiedAt'])
        with self.assertRaises(ApiError):self.cmd('verify_handover',data,'demo-volunteer-one')
        task=self.service.overview('demo-shelter-x')['tasks'][0]
        self.assertEqual(task['status'],'ARRIVED')
        self.assertNotIn('handoverQrToken',task)
        self.assertNotIn('handoverCode',task)
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],0)
        self.cmd('confirm',{'id':self.task,'confirmedQty':self.quantity},'demo-shelter-x')
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],self.quantity)

    def test_coordinator_can_decline_only_the_current_uncollected_pickup(self):
        self.prepare()
        self.cmd('claim',{'id':self.task,'canCarry':True},'demo-volunteer-one')
        task=self.service.overview('demo-coordinator')['tasks'][0]
        before=self.store.snapshot()['STOCK#'+task['stockId']]
        reason='Volunteer could not carry the full batch'
        decision={'id':self.task,'claimedAt':task['claimedAt'],'reason':reason}
        with self.assertRaises(ApiError):self.cmd('decline_pickup',decision,'demo-volunteer-one')
        with self.assertRaises(ApiError) as stale:self.cmd('decline_pickup',{**decision,'claimedAt':task['claimedAt']-1})
        self.assertEqual(stale.exception.code,'CLAIM_CHANGED')
        updated=self.cmd('decline_pickup',decision)['task']
        self.assertEqual(updated['status'],'OPEN')
        self.assertIsNone(updated['volunteerSub'])
        self.assertEqual(self.store.snapshot()['STOCK#'+task['stockId']],before)
        self.assertEqual(updated['history'][-1]['reason'],reason)
        self.assertTrue(any(reason in n['text'] for n in self.service.overview('demo-volunteer-one')['notices']))
        donor=self.service.overview('demo-donor')
        self.assertNotIn('reason',donor['pledges'][0]['tracking'][0]['history'][-1])
        self.assertFalse(any(reason in n['text'] for n in donor['notices']))
        self.cmd('claim',{'id':self.task,'canCarry':True},'demo-volunteer-two')
        self.cmd('pickup',{'id':self.task,'confirmedQty':self.quantity})
        with self.assertRaises(ApiError):self.cmd('decline_pickup',decision)

    def test_donor_check_in_requests_intake_without_adding_inventory(self):
        center=self.cmd('create_location',{'kind':'CENTER','name':'Collection','address':'Public collection center','checked':True})['id']
        pledge=self.cmd('pledge',{'centerId':center,'sku':'BLANKET','qty':2},'demo-donor')['id']
        with self.assertRaises(ApiError):self.cmd('check_in_donation',{'id':pledge},'another-donor')
        self.cmd('check_in_donation',{'id':pledge},'demo-donor')
        review=self.service.overview('demo-coordinator')['pledges'][0]
        self.assertTrue(review['dropOffRequestedAt'])
        self.assertEqual(review['status'],'PLEDGED')
        self.assertFalse(self.service.overview('demo-coordinator')['stock'])
        with self.assertRaises(ApiError):self.cmd('check_in_donation',{'id':pledge},'demo-donor')
        self.cmd('receive',{'id':pledge,'accepted':0,'rejected':2})
        donor=self.service.overview('demo-donor')
        self.assertEqual(donor['pledges'][0]['rejected'],2)
        self.assertTrue(any(n['kind']=='DONATION_INTAKE' and '2 rejected' in n['text'] for n in donor['notices']))

    def test_reset_invalidates_qr_and_preserves_six_digit_fallback(self):
        self.prepare();self.arrive()
        original=self.service.overview('demo-shelter-x')['tasks'][0]['handoverQrToken']
        self.cmd('reset_handover',{'id':self.task,'reason':'Confirmed shelter needs a replacement credential'})
        self.assertNotEqual(original,self.service.overview('demo-shelter-x')['tasks'][0]['handoverQrToken'])
        self.assertFalse(self.cmd('verify_handover',{'id':self.task,'qrToken':original},'demo-volunteer-one')['verified'])
        self.verify()
        self.assertTrue(self.service.overview('demo-shelter-x')['tasks'][0]['handoverVerifiedAt'])
    def test_certificates_use_own_dated_receipts_and_exclude_unconfirmed_contributions(self):
        self.prepare();self.arrive();self.verify()
        for actor in ('demo-donor','demo-volunteer-one'):
            with self.assertRaises(ApiError) as error:self.service.contribution_certificate(actor)
            self.assertEqual(error.exception.code,'NO_CONFIRMED_CONTRIBUTIONS')
        body={'id':self.task,'confirmedQty':self.quantity}
        self.cmd('confirm',body,'demo-shelter-x','certificate-receipt-key')
        self.cmd('confirm',body,'demo-shelter-x','certificate-receipt-key')
        unconfirmed=self.cmd('pledge',{'centerId':self.center,'sku':'BLANKET','qty':10},'demo-donor')['id']
        self.cmd('receive',{'id':unconfirmed,'accepted':5})
        before=self.store.snapshot()
        with patch('certificates.render_certificate',return_value=b'%PDF-example') as render:
            for actor,role in (('demo-donor','DONOR'),('demo-volunteer-one','VOLUNTEER')):
                self.assertEqual(self.service.contribution_certificate(actor).pdf,b'%PDF-example')
                record=render.call_args.args[0]
                self.assertEqual((record.role,record.contributions,record.units),(role,1,self.quantity))
                self.assertGreater(record.last_receipt_ms,0)
                self.assertFalse(record.practice)
            for actor,code in (('another-donor','NO_CONFIRMED_CONTRIBUTIONS'),('demo-volunteer-two','NO_CONFIRMED_CONTRIBUTIONS'),('demo-coordinator','FORBIDDEN'),('demo-shelter-x','FORBIDDEN')):
                with self.assertRaises(ApiError) as error:self.service.contribution_certificate(actor)
                self.assertEqual(error.exception.code,code)
            self.assertEqual(render.call_count,2)
        self.assertEqual(self.store.snapshot(),before)

    def test_certificate_endpoint_protects_scope_and_sends_uncached_binary_pdf(self):
        self.prepare();self.complete()
        path='/v1/campaigns/winter-demo/certificate'
        self.assertEqual(invoke(self.service,None,'GET',path,{},{})[0],401)
        self.assertEqual(invoke(self.service,'demo-donor','GET','/v1/campaigns/other/certificate',{},{})[0],404)
        event={'rawPath':path,'requestContext':{'http':{'method':'GET'},'authorizer':{'jwt':{'claims':{'sub':'demo-donor','token_use':'access'}}}}}
        with patch.dict('os.environ',{'CAMPAIGN_ID':'winter-demo','TABLE_NAME':'test'}),patch('app.DynamoCampaignRepository') as repo:
            repo.return_value.store.return_value=self.store
            response=handler(event,None)
        self.assertEqual(response['statusCode'],200)
        self.assertTrue(response['isBase64Encoded'])
        self.assertTrue(base64.b64decode(response['body']).startswith(b'%PDF-'))
        self.assertEqual(response['headers']['content-type'],'application/pdf')
        self.assertEqual(response['headers']['cache-control'],'private, no-store')
        self.assertIn("filename*=UTF-8''Actual%20Contributor%20-%20WinterAid%20Certificate.pdf",response['headers']['content-disposition'])
    def test_wrong_code_attempts_are_durable_idempotent_and_lock_at_five(self):
        self.prepare()
        with patch('service.secrets.randbelow',side_effect=[123456,654321]):
            self.arrive();bad={'id':self.task,'code':'000000'}
            for i in range(5):
                result=self.cmd('verify_handover',bad,'demo-volunteer-one','wrong-code-'+str(i))
                self.assertFalse(result['verified'])
                self.cmd('verify_handover',bad,'demo-volunteer-one','wrong-code-'+str(i))
            self.assertEqual(self.store.snapshot()['TASK#'+self.task]['handoverFailures'],5)
            with self.assertRaises(ApiError) as error:self.cmd('verify_handover',{'id':self.task,'code':'123456'},'demo-volunteer-one')
            self.assertEqual(error.exception.status,429)
            with self.assertRaises(ApiError):self.cmd('reset_handover',{'id':self.task,'reason':'short'})
            self.cmd('reset_handover',{'id':self.task,'reason':'Shelter requested a new code after checking identity'})
            self.assertEqual(self.service.overview('demo-shelter-x')['tasks'][0]['handoverCode'],'654321')
            self.cmd('verify_handover',{'id':self.task,'code':'654321'},'demo-volunteer-one')
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],0)
    def test_leaderboard_defaults_include_members_and_preserves_hide_option(self):
        self.prepare();self.complete()
        self.assertEqual(self.service.overview('another-donor')['rewards']['leaderboard'][0]['points'],6)
        self.cmd('leaderboard_preferences',{'enabled':True,'points':100000},'demo-donor')
        board=self.service.overview('another-donor')['rewards']['leaderboard']
        self.assertEqual(board[0]['name'],'Actual C.');self.assertEqual(board[0]['points'],6)
        self.assertNotIn('sub',board[0]);self.assertNotIn('email',board[0])
        self.assertEqual(self.service.overview('another-donor')['rewards']['points'],0)
        self.cmd('leaderboard_preferences',{'enabled':False},'demo-donor')
        self.assertFalse(any(row['name']=='Actual C.' for row in self.service.overview('another-donor')['rewards']['leaderboard']))
    def test_existing_completed_history_earns_points_without_migration_or_new_records(self):
        self.prepare();self.complete();before=copy.deepcopy(self.store.snapshot())
        reward=self.service.overview('demo-donor')['rewards'];self.assertEqual(reward['points'],6)
        self.assertEqual(before,self.store.snapshot())
        self.store._items['TASK#'+self.task]['status']='ARRIVED'
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],0)
    def test_listing_visibility_ownership_edit_and_withdrawal(self):
        center=self.cmd('create_location',{'kind':'CENTER','name':'Real point','address':'Checked public address','checked':True})['id']
        pledge=self.cmd('pledge',{'centerId':center,'sku':'BLANKET','qty':4,'title':'Actual goods'},'demo-donor')['id']
        self.assertEqual(self.service.overview('another-donor')['listings'],[])
        self.cmd('listing_visibility',{'id':pledge,'enabled':True},'demo-donor')
        public=self.service.overview('another-donor')['listings'][0]
        self.assertEqual(public['availableQuantity'],4)
        for field in ['donorSub','email','phoneNumber','photoKeys']:self.assertNotIn(field,public)
        with self.assertRaises(ApiError):self.cmd('edit_pledge',{'id':pledge,'centerId':center,'sku':'BLANKET','qty':2},'another-donor')
        self.cmd('edit_pledge',{'id':pledge,'centerId':center,'sku':'JACKET','qty':3,'title':'Actual jackets','listingVisible':True},'demo-donor')
        self.assertEqual(self.service.overview('another-donor')['listings'][0]['sku'],'JACKET')
        self.cmd('withdraw_pledge',{'id':pledge},'demo-donor')
        self.assertEqual(self.service.overview('another-donor')['listings'],[])
        self.assertEqual(self.service.overview('demo-donor')['pledges'][0]['status'],'WITHDRAWN')
        self.assertEqual(self.service.overview('demo-coordinator')['stock'],[])
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],0)
    def test_intake_locks_edits_and_allocation_removes_unavailable_public_goods(self):
        self.prepare()
        with self.assertRaises(ApiError):self.cmd('withdraw_pledge',{'id':self.pledge},'demo-donor')
        with self.assertRaises(ApiError):self.cmd('edit_pledge',{'id':self.pledge,'centerId':self.center,'sku':'BLANKET','qty':10},'demo-donor')
        self.assertEqual(self.service.overview('another-donor')['listings'],[])
    def test_donation_chat_is_private_and_has_retry_and_unread_tracking(self):
        self.prepare();body={'kind':'DONATION','entityId':self.pledge,'text':'Can we agree the collection time?'}
        result=self.cmd('chat_message',body,'demo-donor','chat-retry-key')
        self.cmd('chat_message',body,'demo-donor','chat-retry-key')
        self.assertEqual(len(self.service.chat('demo-coordinator','DONATION',self.pledge)['messages']),1)
        self.assertEqual(self.service.overview('demo-coordinator')['unreadMessages'],1)
        for actor in ['another-donor','demo-volunteer-two','demo-shelter-x']:
            with self.assertRaises(ApiError):self.service.chat(actor,'DONATION',self.pledge)
        self.cmd('read_chat',{'kind':'DONATION','entityId':self.pledge})
        self.assertEqual(self.service.overview('demo-coordinator')['unreadMessages'],0)
        self.assertEqual(result['id'],self.service.chat('demo-coordinator','DONATION',self.pledge)['messages'][0]['id'])
    def test_delivery_chat_requires_current_assignment_and_is_revoked_on_release(self):
        self.prepare();body={'kind':'TASK','entityId':self.task,'text':'Please keep the labelled batches together.'}
        with self.assertRaises(ApiError):self.cmd('chat_message',body,'demo-volunteer-one')
        self.cmd('claim',{'id':self.task,'canCarry':True},'demo-volunteer-one')
        self.cmd('chat_message',body,'demo-volunteer-one')
        for actor in ['demo-donor','demo-shelter-x','demo-coordinator']:
            self.assertEqual(len(self.service.chat(actor,'TASK',self.task)['messages']),1)
        with self.assertRaises(ApiError):self.service.chat('demo-volunteer-two','TASK',self.task)
        self.cmd('release',{'id':self.task},'demo-volunteer-one')
        with self.assertRaises(ApiError):self.service.chat('demo-volunteer-one','TASK',self.task)
    def test_chat_history_paginates_without_duplicates(self):
        self.prepare()
        for i in range(56):self.cmd('chat_message',{'kind':'DONATION','entityId':self.pledge,'text':'Collection update '+str(i)})
        page=self.service.chat('demo-donor','DONATION',self.pledge);self.assertEqual(len(page['messages']),50)
        older=self.service.chat('demo-donor','DONATION',self.pledge,page['olderCursor']);self.assertEqual(len(older['messages']),6)
        self.assertIsNone(older['olderCursor']);self.assertFalse({m['id'] for m in page['messages']} & {m['id'] for m in older['messages']})
        self.cmd('read_chat',{'kind':'DONATION','entityId':self.pledge},'demo-donor')
        self.cmd('chat_message',{'kind':'DONATION','entityId':self.pledge,'text':'A new message after the read marker'})
        room=next(r for r in self.service.messages('demo-donor')['rooms'] if r['entityId']==self.pledge)
        self.assertEqual(room['unread'],1)
    def test_expired_claim_can_be_reopened_by_coordinator_without_changing_stock(self):
        self.prepare();self.cmd('claim',{'id':self.task,'canCarry':True},'demo-volunteer-one')
        with self.assertRaises(ApiError):self.cmd('reopen_claim',{'id':self.task})
        self.store._items['TASK#'+self.task]['claimExpiresAt']=0
        before=copy.deepcopy(self.service.overview('demo-coordinator')['stock'])
        with self.assertRaises(ApiError):self.cmd('reopen_claim',{'id':self.task},'demo-donor')
        self.cmd('reopen_claim',{'id':self.task})
        task=self.service.overview('demo-coordinator')['tasks'][0]
        self.assertEqual(task['status'],'OPEN');self.assertIsNone(task['volunteerSub'])
        self.assertEqual(before,self.service.overview('demo-coordinator')['stock'])
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],0)
    def test_removed_accounts_do_not_leave_unread_badges_but_history_is_retained(self):
        self.prepare();result=self.cmd('message',{'recipientSub':'demo-coordinator','text':'A historical conversation'},'demo-donor')
        self.assertEqual(self.service.overview('demo-coordinator')['unreadMessages'],1)
        del self.store._items['MEMBER#demo-donor']
        self.assertEqual(self.service.overview('demo-coordinator')['unreadMessages'],0)
        self.assertEqual(self.service.messages('demo-coordinator')['messages'],[])
        self.assertIn('MESSAGE#'+result['id'],self.store.snapshot())

    def test_volunteer_has_separate_receipt_based_points_and_leaderboard(self):
        self.prepare();self.arrive()
        self.assertEqual(self.service.overview('demo-volunteer-one')['rewards']['points'],0)
        self.verify();self.assertEqual(self.service.overview('demo-volunteer-one')['rewards']['points'],0)
        body={'id':self.task,'confirmedQty':self.quantity}
        self.cmd('confirm',body,'demo-shelter-x','volunteer-receipt-key');self.cmd('confirm',body,'demo-shelter-x','volunteer-receipt-key')
        volunteer=self.service.overview('demo-volunteer-one')['rewards'];donor=self.service.overview('demo-donor')['rewards']
        self.assertEqual(volunteer['points'],16);self.assertEqual(volunteer['completedDeliveries'],1);self.assertEqual(volunteer['deliveredUnits'],6)
        self.assertEqual(volunteer['role'],'VOLUNTEER');self.assertEqual(volunteer['badge'],'First delivery');self.assertEqual(volunteer['rank'],1)
        self.assertTrue(volunteer['optedIn']);self.assertEqual(donor['points'],6)
        self.assertTrue(all(row['role']=='DONOR' for row in donor['leaderboards']['DONOR']))
        self.assertEqual(set(donor['leaderboards']),{'DONOR'})
        self.assertEqual(set(volunteer['leaderboards']),{'VOLUNTEER'})
        self.assertEqual(set(self.service.overview('demo-coordinator')['rewards']['leaderboards']),{'DONOR','VOLUNTEER'})
        self.assertEqual(self.service.overview('demo-shelter-x')['rewards']['leaderboards'],{})
        self.assertTrue(any(row['points']==0 and row['rank'] is None for row in volunteer['leaderboards']['VOLUNTEER']))
        self.cmd('leaderboard_preferences',{'enabled':False},'demo-volunteer-one')
        hidden=self.service.overview('demo-volunteer-one')['rewards']
        self.assertEqual(hidden['points'],16);self.assertFalse(hidden['optedIn']);self.assertIsNone(hidden['rank'])
        self.assertFalse(any(row['isYou'] for row in hidden['leaderboards']['VOLUNTEER']))
        self.assertEqual(self.service.overview('demo-donor')['rewards']['points'],6)
    def test_new_delivery_alert_is_scoped_and_acknowledged_per_representative(self):
        self.prepare()
        overview=self.service.overview('demo-shelter-x')
        self.assertEqual([a['taskId'] for a in overview['incomingDeliveryAlerts']],[self.task])
        self.assertEqual(self.service.overview('demo-shelter-y')['incomingDeliveryAlerts'],[])
        self.assertEqual(self.service.overview('demo-donor')['incomingDeliveryAlerts'],[])
        with self.assertRaises(ApiError):self.cmd('read_delivery_alert',{'id':self.task},'demo-shelter-y')
        self.cmd('assign_shelter',{'sub':'demo-shelter-y','shelterId':self.shelter,'identityChecked':True,'contactChecked':True})
        self.cmd('read_delivery_alert',{'id':self.task},'demo-shelter-x',key='same-alert-read-key')
        self.cmd('read_delivery_alert',{'id':self.task},'demo-shelter-x',key='same-alert-read-key')
        self.assertEqual(self.service.overview('demo-shelter-x')['incomingDeliveryAlerts'],[])
        self.assertEqual(self.service.overview('demo-shelter-y')['incomingDeliveryAlerts'][0]['taskId'],self.task)
        self.complete()
        self.assertEqual(self.service.overview('demo-shelter-y')['incomingDeliveryAlerts'],[])
    def test_leaderboard_signs_only_photos_from_visible_entries(self):
        from unittest.mock import Mock
        photos=Mock()
        photos.url.side_effect=lambda key:'https://signed.invalid/'+key
        self.service.photos=photos
        self.store._items['MEMBER#demo-donor']['photoKey']='donor-avatar'
        self.store._items['MEMBER#demo-volunteer-one']['photoKey']='volunteer-avatar'
        self.store._items['MEMBER#demo-volunteer-two'].update(photoKey='hidden-avatar',leaderboardOptIn=False)
        donor=self.service.overview('another-donor')['rewards']
        self.assertEqual(set(donor['leaderboards']),{'DONOR'})
        self.assertEqual(donor['leaderboards']['DONOR'][0]['photoUrl'],'https://signed.invalid/donor-avatar')
        photos.url.assert_called_once_with('donor-avatar')
        photos.url.reset_mock()
        coordinator=self.service.overview('demo-coordinator')['rewards']['leaderboards']
        self.assertEqual(coordinator['VOLUNTEER'][0]['photoUrl'],'https://signed.invalid/volunteer-avatar')
        self.assertFalse(any('_avatarKey' in row for board in coordinator.values() for row in board))
        self.assertEqual({call.args[0] for call in photos.url.call_args_list},{'donor-avatar','volunteer-avatar'})
