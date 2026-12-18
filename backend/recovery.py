"""Scheduled worker. Reopens expired uncollected claims in every campaign."""
import os,time
from service import Service,ApiError,values
from campaigns import DynamoCampaignRepository

def recover_campaign(store):
    service=Service(store);rows=store.snapshot();reopened=0
    for task in values(rows,'TASK#'):
        if task['status']=='CLAIMED' and (task.get('claimExpiresAt') or 0)<=int(time.time()):
            try:
                service.command('winteraid-recovery-worker','expiry-'+task['id']+'-'+str(task.get('claimExpiresAt')),'expire',{'id':task['id']})
                reopened+=1
            except ApiError as e:
                if e.status!=409:raise
    return reopened

def handler(event,context):
    repo=DynamoCampaignRepository(os.environ['TABLE_NAME'],os.environ['CAMPAIGN_ID'])
    return {'reopened':sum(recover_campaign(repo.store(cid)) for cid in repo.ids())}
