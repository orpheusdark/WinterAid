"""DynamoDB Streams outbox to SES; status records delivery-provider acceptance.

Retries can duplicate an email if execution stops after SES accepts it but before
the status write. Messages contain no conversation text or private location.
"""
import json,os,time


def handler(event,context):
    import boto3
    from botocore.exceptions import ClientError
    ddb=boto3.client('dynamodb');ses=boto3.client('sesv2');failures=[]
    for record in event.get('Records',[]):
        key=record['dynamodb']['Keys'];sequence=record['dynamodb']['SequenceNumber']
        try:
            item=ddb.get_item(TableName=os.environ['TABLE_NAME'],Key=key,ConsistentRead=True).get('Item',{})
            if item.get('status',{}).get('S')!='PENDING':continue
            testing=item.get('kind',{}).get('S')=='EMAIL_SETUP_TEST'
            subject='WinterAid email setup test' if testing else 'You have a new WinterAid message'
            body=('Your WinterAid email sender is connected. This is a setup test of the AWS notification worker.\n'+os.environ['WEB_ORIGIN']) if testing else ('A campaign member has sent you a message. Sign in to WinterAid to read it:\n'+os.environ['WEB_ORIGIN']+'\n\nYou enabled email notifications in your WinterAid account. You can turn them off in Account.')
            if item.get('kind',{}).get('S')=='DELIVERY_CONFIRMED':
                subject='Your WinterAid donation reached a shelter'
                body='Thank you! '+item['quantity']['N']+' of your donated items reached a shelter and receipt was confirmed. View your appreciation and delivery status in WinterAid:\n'+os.environ['WEB_ORIGIN']+'\n\nYou enabled campaign email notifications. You can turn them off in Account.'
            result=ses.send_email(FromEmailAddress='WinterAid <'+os.environ['NOTIFICATION_SENDER']+'>',
                Destination={'ToAddresses':[item['recipientEmail']['S']]},
                Content={'Simple':{'Subject':{'Data':subject,'Charset':'UTF-8'},'Body':{'Text':{'Data':body,'Charset':'UTF-8'}}}})
            ddb.update_item(TableName=os.environ['TABLE_NAME'],Key=key,
                UpdateExpression='SET #s=:sent, providerMessageId=:id, processedAt=:now',
                ExpressionAttributeNames={'#s':'status'},ExpressionAttributeValues={':sent':{'S':'SENT'},':id':{'S':result['MessageId']},':now':{'N':str(int(time.time()))}})
        except ClientError as exc:
            code=exc.response['Error']['Code']
            if code in {'MessageRejected','MailFromDomainNotVerifiedException','AccountSuspendedException','SendingPausedException'}:
                ddb.update_item(TableName=os.environ['TABLE_NAME'],Key=key,UpdateExpression='SET #s=:failed, failureCode=:code',
                    ExpressionAttributeNames={'#s':'status'},ExpressionAttributeValues={':failed':{'S':'FAILED'},':code':{'S':code}})
            else:failures.append({'itemIdentifier':sequence})
            print(json.dumps({'event':'notification_failed','code':code}))
    return {'batchItemFailures':failures}
