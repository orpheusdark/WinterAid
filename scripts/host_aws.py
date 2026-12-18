"""Build cloud frontend, host via Amplify manual deployment, then set exact CORS.

Uses the existing AWS session. Never writes credentials to frontend configuration.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

import boto3

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stack', default='winteraid-dev')
    parser.add_argument('--region', default='ap-southeast-2')
    parser.add_argument('--profile')
    parser.add_argument('--branch', default='winteraid', help='Amplify branch name used as the public URL prefix')
    parser.add_argument('--frontend-only', action='store_true', help='Publish to existing Amplify hosting with an already configured browser origin')
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    cf = session.client('cloudformation')
    stack = cf.describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs = {o['OutputKey']: o['OutputValue'] for o in stack['Outputs']}
    env = dict(os.environ, VITE_MODE='cloud', VITE_API_BASE_URL=outputs['ApiBaseUrl'],
               VITE_AWS_REGION=args.region, VITE_COGNITO_CLIENT_ID=outputs['ClientId'],
               VITE_CAMPAIGN_ID=outputs['Campaign'])
    subprocess.run(['npm.cmd' if os.name == 'nt' else 'npm', 'run', 'build'],
                   cwd=ROOT / 'frontend', env=env, check=True)
    amplify = session.client('amplify')
    name = args.stack + '-web'
    # Stable stack tag avoids adopting an unrelated app with the same name.
    stack_id = stack['StackId']
    apps = [app for page in amplify.get_paginator('list_apps').paginate()
            for app in page['apps'] if app.get('tags', {}).get('WinterAidStack') == stack_id]
    if len(apps) > 1:
        raise SystemExit('Multiple hosting apps found for this stack; resolve before retrying.')
    if args.frontend_only and not apps:
        raise SystemExit('Set up the Amplify hosting app before publishing a frontend-only update.')
    app = apps[0] if apps else amplify.create_app(
        name=name, platform='WEB', tags={'WinterAidStack': stack_id},
        customRules=[{'source': '/<*>', 'target': '/index.html', 'status': '404-200'}])['app']
    app_id = app['appId']
    branch = args.branch
    origin = f"https://{branch}.{app['defaultDomain']}"
    allowed_origins = {p['ParameterValue'] for p in stack['Parameters']
                       if p['ParameterKey'] in {'AllowedOrigin', 'AdditionalAllowedOrigin'}}
    if args.frontend_only and origin not in allowed_origins:
        raise SystemExit(f'The API stack must allow the browser origin {origin} before publishing.')
    try:
        amplify.get_branch(appId=app_id, branchName=branch)
    except amplify.exceptions.NotFoundException:
        amplify.create_branch(appId=app_id, branchName=branch, stage='DEVELOPMENT',
                              enableAutoBuild=False)
    deployment = amplify.create_deployment(appId=app_id, branchName=branch)
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / 'frontend.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for path in (ROOT / 'frontend' / 'dist').rglob('*'):
                if path.is_file(): bundle.write(path, path.relative_to(ROOT / 'frontend' / 'dist'))
        request = urllib.request.Request(deployment['zipUploadUrl'], data=archive.read_bytes(), method='PUT')
        with urllib.request.urlopen(request, timeout=120): pass
    amplify.start_deployment(appId=app_id, branchName=branch, jobId=deployment['jobId'])
    for _ in range(120):
        status = amplify.get_job(appId=app_id, branchName=branch, jobId=deployment['jobId'])['job']['summary']['status']
        if status == 'SUCCEED': break
        if status in {'FAILED', 'CANCELLED'}: raise SystemExit('Amplify deployment ' + status)
        time.sleep(5)
    else:
        raise SystemExit('Amplify still deploying; inspect the console before retrying.')
    # Repackage the source template so SAM regenerates the API definition.
    # Keep the deployed template and its allowed origin in sync on every update.
    if not args.frontend_only:
        update = [sys.executable, str(ROOT / 'scripts/deploy_windows.py'),
                  '--stack', args.stack, '--region', args.region, '--allowed-origin', origin]
        if args.profile: update.extend(['--profile', args.profile])
        subprocess.run(update, check=True)
    # Public evidence only. Functional role/concurrency smoke tests are separate.
    with urllib.request.urlopen(outputs['ApiBaseUrl'] + '/health', timeout=30) as response:
        if not json.load(response).get('ok'): raise SystemExit('API health check failed')
    protected = outputs['ApiBaseUrl'] + '/v1/campaigns/' + outputs['Campaign'] + '/overview'
    preflight = urllib.request.Request(protected, method='OPTIONS', headers={
        'Origin': origin, 'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'authorization,content-type,idempotency-key'})
    with urllib.request.urlopen(preflight, timeout=30) as response:
        if response.headers.get('access-control-allow-origin') != origin:
            raise SystemExit('Deployed browser origin failed its API preflight check')
    try:
        urllib.request.urlopen(protected, timeout=30)
    except urllib.error.HTTPError as exc:
        if exc.code not in {401, 403}: raise
    else:
        raise SystemExit('Protected endpoint unexpectedly accepted an anonymous request')
    print('Live frontend: ' + origin)
    print('API health, browser preflight and anonymous-access rejection verified.')
    print('Next: sign in with a verified WinterAid account to check the live role-specific screens.')


if __name__ == '__main__':
    main()
