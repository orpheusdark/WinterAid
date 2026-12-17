"""Archive demo operations atomically, preserving all users/members and messages.

No Cognito users are changed. Old operation keys are moved to an ARCHIVE prefix;
a revision fence prevents racing campaign commands. A private local backup is
written before the transaction. This is a one-time administrator migration.
"""
import argparse,copy,json,time,uuid
from pathlib import Path
import boto3

PREFIXES=('CENTER#','SHELTER#','STOCK#','REQ#','PLEDGE#','TASK#','ROUTE#','PLAN#')


def archive_transaction(table,pk,raw,archive_id):
    meta=next(i for i in raw if i['SK']['S']=='META')
    if meta.get('mode',{}).get('S')!='DEMO_FIXTURE':raise ValueError('Only a demo campaign can be archived by this script')
    candidates=[i for i in raw if i['SK']['S'].startswith(PREFIXES)]
    revision=int(meta['revision']['N']);now=int(time.time()*1000)
    archived=[]
    for item in [meta,*candidates]:
        copied=copy.deepcopy(item);old=item['SK']['S']
        copied.update(SK={'S':'ARCHIVE#'+archive_id+'#'+old},originalSK={'S':old},archivedAt={'N':str(now)})
        archived.append({'Put':{'TableName':table,'Item':copied,'ConditionExpression':'attribute_not_exists(PK)'}})
    updated=copy.deepcopy(meta)
    updated.update(mode={'S':'LIVE'},name={'S':'WinterAid relief campaign'},revision={'N':str(revision+1)},
        generation={'N':str(int(meta.get('generation',{'N':'0'})['N'])+1)},
        liveSinceRevision={'N':str(revision+1)},activatedAt={'N':str(now)},
        archiveId={'S':archive_id},claimTtlSec={'N':'1800'})
    actions=[{'Put':{'TableName':table,'Item':updated,'ConditionExpression':'#r=:expected AND #mode=:demo',
        'ExpressionAttributeNames':{'#r':'revision','#mode':'mode'},
        'ExpressionAttributeValues':{':expected':{'N':str(revision)},':demo':{'S':'DEMO_FIXTURE'}}}},*archived]
    for item in candidates:
        actions.append({'Delete':{'TableName':table,'Key':{'PK':item['PK'],'SK':item['SK']}}})
    event={'PK':{'S':pk},'SK':{'S':'EVENT#'+str(now)+'#'+archive_id},
        'action':{'S':'ACTIVATE_LIVE_CAMPAIGN'},'actor':{'S':'Authorized campaign administrator'},
        'timestamp':{'N':str(now)},'revision':{'N':str(revision+1)},
        'summary':{'S':'Archived sample operations; live campaign starts empty. All users and conversations retained.'}}
    actions.append({'Put':{'TableName':table,'Item':event}})
    if len(actions)>100:raise ValueError('Archive exceeds atomic transaction limit; no records changed')
    return actions,candidates


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',default='winteraid');parser.add_argument('--region',default='ap-southeast-2')
    parser.add_argument('--stack',default='winteraid-dev');parser.add_argument('--apply',action='store_true')
    args=parser.parse_args();s=boto3.Session(profile_name=args.profile,region_name=args.region)
    stack=s.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs={x['OutputKey']:x['OutputValue'] for x in stack['Outputs']};ddb=s.client('dynamodb')
    table=outputs['TableName'];pk='CAMPAIGN#'+outputs['Campaign']
    def snapshot():
        for _ in range(5):
            before=ddb.get_item(TableName=table,Key={'PK':{'S':pk},'SK':{'S':'META'}},ConsistentRead=True)['Item']['revision']['N']
            items=[];start=None
            while True:
                request=dict(TableName=table,KeyConditionExpression='PK=:pk',ExpressionAttributeValues={':pk':{'S':pk}},ConsistentRead=True)
                if start:request['ExclusiveStartKey']=start
                page=ddb.query(**request);items+=page['Items'];start=page.get('LastEvaluatedKey')
                if not start:break
            after=ddb.get_item(TableName=table,Key={'PK':{'S':pk},'SK':{'S':'META'}},ConsistentRead=True)['Item']['revision']['N']
            if before==after:return items
        raise RuntimeError('Campaign is changing; retry when commands have completed')
    raw=snapshot();meta=next(i for i in raw if i['SK']['S']=='META')
    if meta.get('mode',{}).get('S')=='LIVE':print('Campaign is already live; no changes made.');return
    archive_id=str(int(time.time()))+'-'+uuid.uuid4().hex[:8]
    actions,candidates=archive_transaction(table,pk,raw,archive_id)
    members={i['SK']['S']:i for i in raw if i['SK']['S'].startswith('MEMBER#')}
    messages={i['SK']['S']:i for i in raw if i['SK']['S'].startswith('MESSAGE#')}
    cognito=s.client('cognito-idp')
    def usernames():
        return {u['Username'] for page in cognito.get_paginator('list_users').paginate(UserPoolId=outputs['UserPoolId']) for u in page['Users']}
    users_before=usernames()
    print(f'Archive preview: {len(candidates)} operation records; preserve {len(members)} memberships, {len(messages)} messages and {len(users_before)} Cognito users.')
    if not args.apply:return
    backup=Path(__file__).resolve().parents[1]/'artifacts'/('before-live-'+archive_id+'.json')
    backup.parent.mkdir(exist_ok=True)
    with backup.open('x',encoding='utf-8') as stream:json.dump({'table':table,'items':raw},stream,indent=2)
    ddb.transact_write_items(TransactItems=actions,ClientRequestToken=archive_id)
    after={i['SK']['S']:i for i in snapshot()}
    assert all(after[k]==v for k,v in members.items()),'Membership preservation check failed'
    assert all(after[k]==v for k,v in messages.items()),'Conversation preservation check failed'
    assert users_before.issubset(usernames()),'Cognito user preservation check failed'
    assert not any(k.startswith(PREFIXES) for k in after),'Active operation records remain'
    print('Live campaign activated. Every existing user, membership and conversation was preserved.')
    print('Private backup: '+str(backup))


if __name__=='__main__':main()
