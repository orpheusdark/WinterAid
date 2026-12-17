"""Live private messaging tests on the existing fictional campaign; no secrets output."""
import json
from pathlib import Path
import urllib.error
import urllib.request
import uuid
import boto3

root=Path(__file__).resolve().parents[1]
session=boto3.Session(profile_name='winteraid',region_name='ap-southeast-2')
stack=session.client('cloudformation').describe_stacks(StackName='winteraid-dev')['Stacks'][0]
outputs={o['OutputKey']:o['OutputValue'] for o in stack['Outputs']}
passwords=json.loads((root/'artifacts/demo-users.json').read_text())
tokens={}
for role in ['coordinator','volunteer-one','volunteer-two']:
    email='demo-'+role+'@winteraid.example'
    tokens[role]=session.client('cognito-idp').initiate_auth(ClientId=outputs['ClientId'],AuthFlow='USER_PASSWORD_AUTH',AuthParameters={'USERNAME':email,'PASSWORD':passwords[email]})['AuthenticationResult']['AccessToken']
base=outputs['ApiBaseUrl']+'/v1/campaigns/'+outputs['Campaign']
def call(role,path,body=None,key=None):
    headers={'Authorization':'Bearer '+tokens[role],'Content-Type':'application/json'}
    if body is not None:headers['Idempotency-Key']=key or str(uuid.uuid4())
    req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
    try:
        with urllib.request.urlopen(req,timeout=30) as res:return res.status,json.load(res)
    except urllib.error.HTTPError as exc:return exc.code,json.load(exc)
def ok(role,path,body=None,key=None):
    status,data=call(role,path,body,key)
    assert status==200 and data.get('ok'),(status,data.get('error'))
    return data['data']
coord=ok('coordinator','/account')['sub'];volunteer=ok('volunteer-one','/account')['sub'];other=ok('volunteer-two','/account')['sub']
assert ok('coordinator','/overview')['campaign']['mode']=='DEMO_FIXTURE','Do not inject test messages into a live campaign'
key=str(uuid.uuid4());body={'recipientSub':coord,'text':'Fictional cloud messaging test: phone delivery coordination is connected.'}
first=ok('volunteer-one','/commands/message',body,key)
second=ok('volunteer-one','/commands/message',body,key)
assert first['id']==second['id']
assert any(m['id']==first['id'] for m in ok('coordinator','/messages')['messages'])
assert not any(m['id']==first['id'] for m in ok('volunteer-two','/messages')['messages'])
assert call('volunteer-one','/commands/message',{'recipientSub':other,'text':'forbidden direct peer message'})[0]==403
ok('coordinator','/commands/read_messages',{'senderSub':volunteer})
assert next(m for m in ok('volunteer-one','/messages')['messages'] if m['id']==first['id'])['readAt']
print('PASS: live account endpoint, private messaging, unread/read receipts, duplicate retry and recipient authorization')
