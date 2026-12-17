"""Read-only check of the deployed website/API browser contract; no token output."""
import argparse
import json
from pathlib import Path
import urllib.error
import urllib.request

import boto3


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default='winteraid')
    parser.add_argument('--region', default='ap-southeast-2')
    parser.add_argument('--stack', default='winteraid-dev')
    parser.add_argument('--origin', required=True)
    parser.add_argument('--credentials-file', type=Path, required=True)
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    stack = session.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs = {o['OutputKey']: o['OutputValue'] for o in stack['Outputs']}
    base = outputs['ApiBaseUrl'] + '/v1/campaigns/' + outputs['Campaign']
    for route, method in [('/overview', 'GET'), ('/commands/claim', 'POST')]:
        request = urllib.request.Request(base + route, method='OPTIONS', headers={
            'Origin': args.origin, 'Access-Control-Request-Method': method,
            'Access-Control-Request-Headers': 'authorization,content-type,idempotency-key'})
        with urllib.request.urlopen(request, timeout=30) as response:
            assert response.headers.get('access-control-allow-origin') == args.origin
            assert method in response.headers.get('access-control-allow-methods', '')
    passwords = json.loads(args.credentials_file.read_text(encoding='utf-8'))
    email = 'demo-coordinator@winteraid.example'
    token = session.client('cognito-idp').initiate_auth(ClientId=outputs['ClientId'],
        AuthFlow='USER_PASSWORD_AUTH', AuthParameters={'USERNAME': email, 'PASSWORD': passwords[email]})['AuthenticationResult']['AccessToken']
    request = urllib.request.Request(base + '/overview', headers={
        'Origin': args.origin, 'Authorization': 'Bearer ' + token})
    with urllib.request.urlopen(request, timeout=30) as response:
        assert response.headers.get('access-control-allow-origin') == args.origin
        assert json.load(response)['data']['member']['role'] == 'COORDINATOR'
    try:
        urllib.request.urlopen(base + '/overview', timeout=30)
    except urllib.error.HTTPError as exc:
        assert exc.code in {401, 403}
    else:
        raise AssertionError('Anonymous request unexpectedly allowed')
    with urllib.request.urlopen(args.origin, timeout=30) as response:
        assert 'WinterAid' in response.read().decode()
    print('PASS: hosted frontend, GET/POST browser preflights, authenticated CORS and anonymous rejection')


if __name__ == '__main__':
    main()
