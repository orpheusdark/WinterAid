"""Exercise a freshly seeded fictional campaign through its live authenticated API.

Mutates only winter-demo. Refuses non-fresh campaigns. Never prints passwords/tokens.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import urllib.error
import urllib.request
import uuid

import boto3


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', default='winteraid')
    parser.add_argument('--region', default='ap-southeast-2')
    parser.add_argument('--stack', default='winteraid-dev')
    parser.add_argument('--credentials-file', type=Path, required=True)
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    stack = session.client('cloudformation').describe_stacks(StackName=args.stack)['Stacks'][0]
    outputs = {o['OutputKey']: o['OutputValue'] for o in stack['Outputs']}
    assert outputs['Campaign'] == 'winter-demo', 'Only fictional demo campaigns may be exercised'
    passwords = json.loads(args.credentials_file.read_text(encoding='utf-8'))
    cognito = session.client('cognito-idp')
    tokens = {}
    for email, password in passwords.items():
        result = cognito.initiate_auth(ClientId=outputs['ClientId'], AuthFlow='USER_PASSWORD_AUTH',
            AuthParameters={'USERNAME': email, 'PASSWORD': password})
        tokens[email.split('@')[0].removeprefix('demo-')] = result['AuthenticationResult']['AccessToken']
    base = outputs['ApiBaseUrl'] + '/v1/campaigns/winter-demo'
    checks = []

    def call(role, path, body=None, key=None):
        headers = {'Content-Type': 'application/json'}
        if role: headers['Authorization'] = 'Bearer ' + tokens[role]
        if body is not None: headers['Idempotency-Key'] = key or str(uuid.uuid4())
        request = urllib.request.Request(base + path,
            data=json.dumps(body).encode() if body is not None else None, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    def ok(role, path, body=None, key=None):
        status, result = call(role, path, body, key)
        assert status == 200 and result.get('ok'), f'{path}: status={status} error={result.get("error")}'
        return result['data']

    def command(role, action, body, key=None):
        return ok(role, '/commands/' + action, body, key)

    overview = ok('coordinator', '/overview')
    assert overview['campaign']['revision'] == 0, 'Refusing to modify an already-used demo campaign'
    assert call(None, '/overview')[0] in {401, 403}
    assert call('donor', '/plans/preview')[0] == 403
    assert call('volunteer-one', '/commands/expire', {'id': 'invalid'})[0] == 403
    checks.append('anonymous rejection and role boundaries')
    plan = ok('coordinator', '/plans/preview')
    assert (plan['baseline']['allocated'], plan['optimized']['allocated']) == (40, 80)
    command('coordinator', 'approve', {'revision': plan['revision'], 'digest': plan['digest']})
    assert call('coordinator', '/commands/approve', {'revision': plan['revision'], 'digest': plan['digest']})[0] == 409
    checks.append('80-unit allocation and stale-plan rejection')
    overview = ok('coordinator', '/overview')
    task = overview['tasks'][0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        roles = ['volunteer-one', 'volunteer-two']
        results = list(pool.map(lambda role: call(role, '/commands/claim', {'id': task['id'], 'canCarry': True}), roles))
    assert sorted(status for status, _ in results) == [200, 409]
    winner = roles[next(i for i, (status, _) in enumerate(results) if status == 200)]
    loser = next(role for role in roles if role != winner)
    assert call(loser, '/commands/arrive', {'id': task['id']})[0] == 409
    command('coordinator', 'pickup', {'id': task['id'], 'confirmedQty': task['quantity']})
    command(winner, 'arrive', {'id': task['id']})
    wrong_shelter = 'shelter-y' if task['shelterId'] == 'X' else 'shelter-x'
    body = {'id': task['id'], 'confirmedQty': task['quantity']}
    assert call(wrong_shelter, '/commands/confirm', body)[0] == 403
    key = str(uuid.uuid4())
    command('shelter-' + task['shelterId'].lower(), 'confirm', body, key)
    command('shelter-' + task['shelterId'].lower(), 'confirm', body, key)
    checks.append('two authenticated volunteers race: exactly one claim persisted')
    checks.append('verified pickup, arrival and retry-safe shelter receipt')

    remaining = next(t for t in ok('coordinator', '/overview')['tasks'] if t['status'] == 'OPEN')
    rows = ok('coordinator', '/overview')
    requirement = next(r for r in rows['requirements'] if r['id'] == remaining['requirementId']) if 'requirementId' in remaining else next(r for r in rows['requirements'] if r['shelterId'] == remaining['shelterId'])
    command('coordinator', 'external', {'id': requirement['id'], 'qty': 25})
    repair = ok('coordinator', '/plans/repair')
    assert sum(r['quantity'] for r in repair['releases']) == 25
    body = {'revision': repair['revision'], 'digest': repair['digest']}
    key = str(uuid.uuid4())
    command('coordinator', 'repair', body, key)
    command('coordinator', 'repair', body, key)
    command('shelter-z', 'requirement', {'sku': 'BLANKET', 'qty': 25, 'priority': 'HIGH'})
    next_plan = ok('coordinator', '/plans/preview')
    assert next_plan['optimized']['allocated'] == 25
    command('coordinator', 'approve', {'revision': next_plan['revision'], 'digest': next_plan['digest']})
    checks.append('guarded uncollected repair and reallocation to Shelter Z')

    pledge = command('donor', 'pledge', {'centerId': 'A', 'sku': 'JACKET', 'qty': 3})
    body = {'id': pledge['id'], 'accepted': 2, 'rejected': 1}
    key = str(uuid.uuid4())
    command('coordinator', 'receive', body, key)
    command('coordinator', 'receive', body, key)
    final = ok('coordinator', '/overview')
    for stock in final['stock']:
        assert stock['received'] == sum(stock[f] for f in ['available', 'reserved', 'inTransit', 'delivered', 'lostOrDamaged'])
        assert all(stock[f] >= 0 for f in ['available', 'reserved', 'inTransit', 'delivered', 'lostOrDamaged'])
    assert sum(s['delivered'] for s in final['stock']) == 40
    assert next(s for s in final['stock'] if s['sku'] == 'JACKET')['available'] == 2
    checks.append('retry-safe intake and balanced persisted inventory')
    report = {'environment': 'AWS Sydney; fictional campaign', 'checks': checks,
              'fictionalDeliveredItems': 40, 'campaignRevision': final['campaign']['revision']}
    report_path = Path(__file__).resolve().parents[1] / 'artifacts' / 'aws-smoke-report.json'
    report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
