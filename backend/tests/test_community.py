import copy
import os
import unittest
from unittest.mock import patch
from fixtures import fixture
from onboarding import enroll
from service import Service,ApiError
from storage import MemoryStore


class CommunityTests(unittest.TestCase):
    def setUp(self):
        self.store=MemoryStore(fixture());self.svc=Service(self.store)
    def command(self,actor,action,body,key=None):
        return self.svc.command('demo-'+actor,key or action+'-test-key',action,body)
    def enroll(self,sub='new-user',role='VOLUNTEER'):
        enroll(self.store,{'sub':sub,'email':'person@example.com','name':'New member','email_verified':'true'},{'role':role})
    def test_signup_requires_verified_email_and_never_grants_coordinator(self):
        for attrs,meta in [({'sub':'x','email_verified':'false'},{'role':'DONOR'}),({'sub':'x','email_verified':'true'},{'role':'COORDINATOR'})]:
            with self.assertRaises(ValueError):enroll(self.store,attrs,meta)
        self.assertNotIn('MEMBER#x',self.store.snapshot())
    def test_donor_onboarding_and_duplicate_confirmation_are_idempotent(self):
        self.enroll(role='DONOR');before=copy.deepcopy(self.store.snapshot());self.enroll(role='SHELTER')
        self.assertEqual(before,self.store.snapshot())
        self.assertTrue(self.svc.account('new-user')['active'])
        self.assertEqual(self.svc.account('new-user')['role'],'DONOR')
    def test_volunteer_pending_until_coordinator_approval(self):
        self.enroll()
        self.assertFalse(self.svc.account('new-user')['active'])
        with self.assertRaises(ApiError):self.svc.overview('new-user')
        with self.assertRaises(ApiError):self.command('donor','approve_member',{'sub':'new-user'})
        self.command('coordinator','approve_member',{'sub':'new-user'})
        self.assertTrue(self.svc.overview('new-user')['member']['active'])
    def test_shelter_approval_requires_verified_shelter_assignment(self):
        self.enroll(role='SHELTER')
        with self.assertRaises(ApiError):self.command('coordinator','approve_member',{'sub':'new-user'})
        self.command('coordinator','approve_member',{'sub':'new-user','shelterId':'Z'})
        self.assertEqual(self.svc.account('new-user')['shelterId'],'Z')
    def test_message_is_private_and_durable_retry_does_not_duplicate(self):
        body={'recipientSub':'demo-coordinator','text':'Can I help with a delivery?'}
        self.command('volunteer-one','message',body)
        self.command('volunteer-one','message',body)
        self.assertEqual(len(self.svc.messages('demo-coordinator')['messages']),1)
        self.assertEqual(len(self.svc.messages('demo-volunteer-one')['messages']),1)
        self.assertEqual(self.svc.messages('demo-volunteer-two')['messages'],[])
        self.assertEqual(self.svc.messages('demo-donor')['messages'],[])
    def test_non_coordinator_cannot_message_other_volunteers_or_worker(self):
        for recipient in ('demo-volunteer-two','winteraid-recovery-worker'):
            with self.assertRaises(ApiError):self.command('volunteer-one','message',{'recipientSub':recipient,'text':'hello'})
    def test_read_receipt_only_recipient_can_set(self):
        result=self.command('volunteer-one','message',{'recipientSub':'demo-coordinator','text':'hello'})
        self.command('volunteer-two','read_messages',{'senderSub':'demo-volunteer-one'})
        self.assertIsNone(self.store.snapshot()['MESSAGE#'+result['id']]['readAt'])
        self.command('coordinator','read_messages',{'senderSub':'demo-volunteer-one'})
        self.assertIsNotNone(self.store.snapshot()['MESSAGE#'+result['id']]['readAt'])
    def test_message_validation(self):
        for text in ('',' '*10,'x'*2001,123):
            with self.assertRaises(ApiError):self.command('donor','message',{'recipientSub':'demo-coordinator','text':text})
    def test_email_is_opt_in_and_sandbox_does_not_allow_unverified_recipient(self):
        self.enroll(role='DONOR')
        with patch.dict(os.environ,{'NOTIFICATION_SENDER':'sender@example.com','SES_PRODUCTION_ACCESS':'false'}):
            with self.assertRaises(ApiError):self.svc.command('new-user','pref-test-key','preferences',{'emailNotifications':True})
        with patch.dict(os.environ,{'NOTIFICATION_SENDER':'person@example.com','SES_PRODUCTION_ACCESS':'false'}):
            self.svc.command('new-user','pref-test-key','preferences',{'emailNotifications':True})
            self.command('coordinator','message',{'recipientSub':'new-user','text':'Welcome'})
        outbox=[v for k,v in self.store.snapshot().items() if k.startswith('OUTBOX#')]
        self.assertEqual(len(outbox),1)
        self.assertNotIn('text',outbox[0])

    def test_announcement_unread_is_audience_specific_and_per_member(self):
        self.command('coordinator','announcement',{'audience':'VOLUNTEER','text':'Pickup window changed'})
        inbox=self.svc.messages('demo-volunteer-one');announcement=inbox['announcements'][0]
        self.assertTrue(announcement['unread'])
        self.assertEqual(self.svc.overview('demo-volunteer-one')['unreadAnnouncements'],1)
        self.assertEqual(self.svc.overview('demo-donor')['unreadAnnouncements'],0)
        self.assertEqual(self.svc.overview('demo-coordinator')['unreadAnnouncements'],0)
        with self.assertRaises(ApiError):self.command('donor','read_announcement',{'id':announcement['id']})
        self.command('volunteer-one','read_announcement',{'id':announcement['id']})
        self.assertEqual(self.svc.messages('demo-volunteer-one')['unreadAnnouncements'],0)
        self.assertEqual(self.svc.messages('demo-volunteer-two')['unreadAnnouncements'],1)
        self.command('coordinator','announcement',{'audience':'ALL','text':'Campaign handover schedule'},key='announcement-all-test')
        for role in ('donor','shelter-x','volunteer-one'):
            self.assertEqual(self.svc.overview('demo-'+role)['unreadAnnouncements'],1)
