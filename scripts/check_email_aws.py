"""One sender-to-self setup email through DynamoDB Streams and the SES worker."""
import json,time,uuid
from pathlib import Path
import boto3

session=boto3.Session(profile_name='winteraid',region_name='ap-southeast-2')
stack=session.client('cloudformation').describe_stacks(StackName='winteraid-dev')['Stacks'][0]
outputs={o['OutputKey']:o['OutputValue'] for o in stack['Outputs']}
parameters={p['ParameterKey']:p['ParameterValue'] for p in stack['Parameters']}
sender=parameters.get('NotificationSender')
assert sender,'No sender configured'
assert session.client('sesv2').get_email_identity(EmailIdentity=sender)['VerifiedForSendingStatus']
identity='email-setup-'+uuid.uuid4().hex
key={'PK':{'S':'CAMPAIGN#'+outputs['Campaign']},'SK':{'S':'OUTBOX#'+identity}}
ddb=session.client('dynamodb')
ddb.put_item(TableName=outputs['TableName'],Item={**key,'id':{'S':identity},'recipientEmail':{'S':sender},
    'kind':{'S':'EMAIL_SETUP_TEST'},'status':{'S':'PENDING'},'createdAt':{'N':str(int(time.time()*1000))},
    'expiresAt':{'N':str(int(time.time())+7*86400)}},ConditionExpression='attribute_not_exists(PK)')
print('Queued one setup email to the verified sender; waiting for the AWS stream worker.',flush=True)
for _ in range(30):
    item=ddb.get_item(TableName=outputs['TableName'],Key=key,ConsistentRead=True)['Item']
    status=item['status']['S']
    if status=='SENT':
        report={'check':'DynamoDB Streams → Lambda → SES sender-to-self setup email','status':'SES_ACCEPTED',
                'providerMessageId':item['providerMessageId']['S'],'inboxReceipt':'not independently confirmed'}
        (Path(__file__).resolve().parents[1]/'artifacts/aws-email-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print('PASS: stream worker sent the setup email; SES accepted it. Check the inbox for delivery.');break
    if status=='FAILED':raise SystemExit('Email worker reported: '+item.get('failureCode',{}).get('S','unknown failure'))
    time.sleep(3)
else:raise SystemExit('No final delivery status yet; inspect the notification Lambda logs and failure queue.')
