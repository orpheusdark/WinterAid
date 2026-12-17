"""Cognito post-confirmation: verified signups get bounded campaign membership."""
import os
from storage import DynamoStore,Conflict


def enroll(store,attributes,metadata):
    if attributes.get('email_verified') != 'true': raise ValueError('Verify email before joining')
    sub=attributes['sub'];role=metadata.get('role','DONOR')
    if role not in {'DONOR','VOLUNTEER','SHELTER'}: raise ValueError('Invalid registration role')
    name=attributes.get('name','').strip()
    if not 1<=len(name)<=80: raise ValueError('Name must be 1 to 80 characters')
    member={'sub':sub,'role':role,'displayName':name,'email':attributes['email'],
            'emailVerified':True,'emailNotifications':False,'active':role=='DONOR','shelterId':None}
    for _ in range(5):
        rows=store.snapshot()
        if 'MEMBER#'+sub in rows:return
        try:
            store.commit(rows['META']['revision'],{'MEMBER#'+sub:member});return
        except Conflict:continue
    raise Conflict('Campaign changed during registration; retry confirmation')


def handler(event,context):
    if event.get('triggerSource')=='PostConfirmation_ConfirmSignUp':
        enroll(DynamoStore(os.environ['TABLE_NAME'],os.environ['CAMPAIGN_ID']),
               event['request']['userAttributes'],event['request'].get('clientMetadata') or {})
    return event
