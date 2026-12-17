"""Scheduled AWS worker. Reopens only expired, uncollected claims."""
import os,time
from service import Service,ApiError,values
from storage import DynamoStore
def handler(event,context):
    store=DynamoStore(os.environ["TABLE_NAME"],os.environ["CAMPAIGN_ID"])
    service=Service(store);rows=store.snapshot()
    # Service principal seeded as a dedicated campaign coordinator, not a Cognito login.
    actor="winteraid-recovery-worker"
    reopened=0
    for task in values(rows,"TASK#"):
        if task["status"]=="CLAIMED" and task["claimExpiresAt"]<=int(time.time()):
            try:
                service.command(actor,"expiry-"+task["id"]+"-"+str(task["claimExpiresAt"]),"expire",{"id":task["id"]})
                reopened+=1
            except ApiError as e:
                if e.status!=409:raise
    return {"reopened":reopened}
