import unittest
from notifications import eligible_recipient

class NotificationTests(unittest.TestCase):
    def test_email_requires_current_verified_cognito_address_and_campaign_opt_in(self):
        item={'recipientEmail':{'S':'current@example.org'}}
        member={'active':{'BOOL':True},'emailNotifications':{'BOOL':True}}
        attrs={'email':'current@example.org','email_verified':'true'}
        self.assertTrue(eligible_recipient(item,member,attrs))
        self.assertFalse(eligible_recipient(item,member,{**attrs,'email':'old@example.org'}))
        self.assertFalse(eligible_recipient(item,member,{**attrs,'email_verified':'false'}))
        self.assertFalse(eligible_recipient(item,{**member,'emailNotifications':{'BOOL':False}},attrs))
        self.assertFalse(eligible_recipient(item,{**member,'active':{'BOOL':False}},attrs))
