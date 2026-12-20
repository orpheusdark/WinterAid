"""Read-only release checks with AWS administrator invocation, not fabricated logins.

Uses existing members without passwords, new users, messages or donation writes.
Gateway checks here cover CORS/anonymous rejection; role response checks invoke
Lambda directly using the administrator's AWS IAM session and existing subjects.
"""
import argparse,json,sys,urllib.request,urllib.error
from pathlib import Path
import boto3
from boto3.dynamodb.types import TypeDeserializer


def main():
    p=argparse.ArgumentParser();p.add_argument('--profile',default='winteraid');p.add_argument('--region',default='ap-southeast-2');p.add_argument('--stack',default='winteraid-dev');p.add_argument('--origin',default='https://winteraid.d1ofopcilxg799.amplifyapp.com');args=p.parse_args()
    session=boto3.Session(profile_name=args.profile,region_name=args.region);cf=session.client('cloudformation');d=session.client('dynamodb');c=session.client('cognito-idp');functions=session.client('lambda')
    outputs={v['OutputKey']:v['OutputValue'] for v in cf.describe_stacks(StackName=args.stack)['Stacks'][0]['Outputs']}
    resources=[r for page in cf.get_paginator('list_stack_resources').paginate(StackName=args.stack) for r in page['StackResourceSummaries']]
    function=next(r['PhysicalResourceId'] for r in resources if r['LogicalResourceId']=='ApiFunction')
    known={a['Value'] for page in c.get_paginator('list_users').paginate(UserPoolId=outputs['UserPoolId']) for u in page['Users'] if u.get('Enabled') for a in u['Attributes'] if a['Name']=='sub'}
    raw=[];start=None
    while True:
        request=dict(TableName=outputs['TableName'],ConsistentRead=True,KeyConditionExpression='PK=:p',ExpressionAttributeValues={':p':{'S':'CAMPAIGN#'+outputs['Campaign']}})
        if start:request['ExclusiveStartKey']=start
        page=d.query(**request);raw+=page['Items'];start=page.get('LastEvaluatedKey')
        if not start:break
    decoder=TypeDeserializer();rows={r['SK']['S']:{k:decoder.deserialize(v) for k,v in r.items() if k not in {'PK','SK'}} for r in raw}
    members=[m for key,m in rows.items() if key.startswith('MEMBER#') and m.get('active') and m['sub'] in known]
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
    from experience import reward_data
    base='/v1/campaigns/'+outputs['Campaign']
    def read(actor,path):
        event={'requestContext':{'http':{'method':'GET'},'authorizer':{'jwt':{'claims':{'sub':actor,'token_use':'access'}}}},'rawPath':path,'headers':{}}
        response=functions.invoke(FunctionName=function,Payload=json.dumps(event).encode());stream=response['Payload']
        try:result=json.load(stream)
        finally:stream.close()
        assert not response.get('FunctionError')
        payload=json.loads(result['body'])
        assert result['statusCode']==200,(result['statusCode'],payload.get('error'))
        return payload['data']
    checked=set()
    for role in ['COORDINATOR','DONOR','VOLUNTEER','SHELTER']:
        member=next((m for m in members if m['role']==role),None)
        if not member:continue
        actor=member['sub'];overview=read(actor,base+'/overview');checked.add(role)
        assert overview['member']['sub']==actor
        assert overview['rewards']['points']==reward_data(rows,actor)['points']
        for listing in overview['listings']:
            assert not any(k in listing for k in ['donorSub','email','phoneNumber','photoKeys'])
        for task in overview['tasks']:
            if role!='SHELTER':assert 'handoverCode' not in task
        inbox=read(actor,base+'/messages')
        assert all(actor in {p['sub'] for p in room['participants']} for room in inbox['rooms'])
        if inbox['rooms']:
            room=inbox['rooms'][0];chat=read(actor,base+'/chats/'+room['kind']+'/'+room['entityId']);assert chat['room']['key']==room['key']
    assert 'COORDINATOR' in checked and 'DONOR' in checked
    for route,method in [('/v1/campaigns','GET'),(base+'/overview','GET'),(base+'/commands/chat_message','POST')]:
        request=urllib.request.Request(outputs['ApiBaseUrl']+route,method='OPTIONS',headers={'Origin':args.origin,'Access-Control-Request-Method':method,'Access-Control-Request-Headers':'authorization,content-type,idempotency-key'})
        with urllib.request.urlopen(request,timeout=30) as response:assert response.headers.get('access-control-allow-origin')==args.origin
    try:urllib.request.urlopen(outputs['ApiBaseUrl']+base+'/overview',timeout=30)
    except urllib.error.HTTPError as exc:assert exc.code in {401,403}
    else:raise AssertionError('Anonymous access allowed')
    with urllib.request.urlopen(args.origin,timeout=30) as response:assert 'WinterAid' in response.read().decode()
    print('PASS: read-only IAM-invoked Lambda checks for '+', '.join(sorted(checked))+'; real receipt points, private listings, assigned chats, public CORS and anonymous rejection. No users, donations or messages created.')

if __name__=='__main__':main()
