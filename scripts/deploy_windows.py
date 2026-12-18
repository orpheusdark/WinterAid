"""Package Python 3.12 Lambda code and deploy with AWS CLI on Windows or CloudShell."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import boto3
from botocore.exceptions import ClientError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default=os.environ.get('AWS_PROFILE'))
    parser.add_argument('--region', default='ap-southeast-2')
    parser.add_argument('--stack', default='winteraid-dev')
    parser.add_argument('--allowed-origin', help='Explicit HTTPS origin when publishing or changing the frontend')
    parser.add_argument('--notification-sender', help='A verified SES email identity for branded email')
    parser.add_argument('--package-only', action='store_true', help='Upload the Lambda artifact and write the template for a separately reviewed change set')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    parameters = {'AllowedOrigin': 'http://localhost:5173', 'CampaignId': 'winter-demo', 'EnableRecovery': 'false'}
    try:
        existing = session.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
        parameters.update({p['ParameterKey']: p['ParameterValue'] for p in existing['Parameters']})
    except ClientError as exc:
        if 'does not exist' not in str(exc): raise
    if args.allowed_origin: parameters['AllowedOrigin'] = args.allowed_origin
    if args.notification_sender: parameters['NotificationSender'] = args.notification_sender
    if parameters.get('NotificationSender'):
        ses=session.client('sesv2')
        identity=ses.get_email_identity(EmailIdentity=parameters['NotificationSender'])
        if not identity.get('VerifiedForSendingStatus'):
            raise SystemExit('Verify the SES sender email before enabling notification delivery')
        production=ses.get_account().get('ProductionAccessEnabled',False)
        parameters['SesProductionAccess']='true' if production else 'false'
        print('SES delivery mode: '+('production' if production else 'sandbox; only the verified sender can opt in'),flush=True)
    account = session.client('sts').get_caller_identity()['Account']
    s3 = session.client('s3')
    bucket = f'{args.stack}-artifacts-{account}-{args.region}'
    try:
        s3.head_bucket(Bucket=bucket, ExpectedBucketOwner=account)
    except ClientError as exc:
        if exc.response['Error']['Code'] not in {'404', 'NoSuchBucket', 'NotFound'}: raise
        config = {'Bucket': bucket}
        if args.region != 'us-east-1': config['CreateBucketConfiguration'] = {'LocationConstraint': args.region}
        s3.create_bucket(**config)
    s3.put_public_access_block(Bucket=bucket, ExpectedBucketOwner=account,
        PublicAccessBlockConfiguration={k: True for k in ('BlockPublicAcls', 'IgnorePublicAcls', 'BlockPublicPolicy', 'RestrictPublicBuckets')})
    s3.put_bucket_encryption(Bucket=bucket, ExpectedBucketOwner=account,
        ServerSideEncryptionConfiguration={'Rules': [{'ApplyServerSideEncryptionByDefault': {'SSEAlgorithm': 'AES256'}}]})
    aws = shutil.which('aws')
    if not aws:
        aws = str(Path(os.environ['LOCALAPPDATA']) / 'Programs/Amazon/AWSCLIV2/aws.exe')
    artifact = root / 'artifacts' / 'packaged.yaml'
    artifact.parent.mkdir(exist_ok=True)
    common = ['--region', args.region]
    if args.profile: common.extend(['--profile', args.profile])
    env = dict(os.environ, AWS_PAGER='')
    # Exclude test files and interpreter caches from Lambda artifacts. Their
    # timestamps otherwise force code updates on frontend-only deployments.
    with tempfile.TemporaryDirectory(prefix='winteraid-package-',dir=root/'artifacts') as temporary:
        staged=Path(temporary)
        shutil.copytree(root/'backend',staged/'backend',ignore=shutil.ignore_patterns('__pycache__','tests','*.pyc'))
        subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check','--no-compile','--only-binary=:all:',
            '--platform','manylinux_2_28_x86_64','--platform','manylinux2014_x86_64',
            '--implementation','cp','--python-version','3.12','--abi','cp312',
            '--target',str(staged/'backend'),'-r',str(root/'backend/certificate-requirements.txt')],check=True)
        # Stable timestamps keep repeated packaging of the same dependency set reproducible.
        for file in (staged/'backend').rglob('*'):
            if file.is_file():os.utime(file,(1704067200,1704067200))
        (staged/'infrastructure').mkdir()
        source=staged/'infrastructure/template.yaml'
        shutil.copyfile(root/'infrastructure/template.yaml',source)
        subprocess.run([aws, 'cloudformation', 'package', '--template-file', str(source),
            '--s3-bucket', bucket, '--s3-prefix', 'backend', '--output-template-file', str(artifact), *common], check=True, env=env)
    if args.package_only:
        print(f'Packaged template ready for change set review: {artifact}', flush=True)
        return
    subprocess.run([aws, 'cloudformation', 'deploy', '--template-file', str(artifact), '--stack-name', args.stack,
        '--capabilities', 'CAPABILITY_IAM', '--no-fail-on-empty-changeset', '--parameter-overrides',
        *[f'{key}={value}' for key, value in parameters.items()], *common], check=True, env=env)
    print('Backend deployed. Deployment bucket: ' + bucket)


if __name__ == '__main__':
    main()
