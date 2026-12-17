"""Check signed private S3 uploads without adding any campaign operations."""
import base64,json,urllib.request,urllib.error,uuid
from pathlib import Path
import boto3

ROOT=Path(__file__).resolve().parents[1]
def main():
    session=boto3.Session(profile_name='winteraid',region_name='ap-southeast-2')
    outputs={o['OutputKey']:o['OutputValue'] for o in session.client('cloudformation').describe_stacks(StackName='winteraid-dev')['Stacks'][0]['Outputs']}
    passwords=json.loads((ROOT/'artifacts/demo-users.json').read_text(encoding='utf-8'))
    email='demo-donor@winteraid.example'
    auth=session.client('cognito-idp').initiate_auth(ClientId=outputs['ClientId'],AuthFlow='USER_PASSWORD_AUTH',AuthParameters={'USERNAME':email,'PASSWORD':passwords[email]})
    token=auth['AuthenticationResult']['AccessToken'];base=outputs['ApiBaseUrl']+'/v1/campaigns/'+outputs['Campaign']
    def api(path,body=None):
        request=urllib.request.Request(base+path,data=json.dumps(body).encode() if body else None,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','Origin':'https://demo.d1ofopcilxg799.amplifyapp.com'})
        with urllib.request.urlopen(request,timeout=30) as response:return json.load(response)['data']
    before=api('/overview');assert before['photosEnabled'] and len(before['categories'])>=4
    signed=api('/uploads',{'purpose':'donations','contentType':'image/png'})
    image=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
    boundary='winteraid-'+uuid.uuid4().hex;parts=[]
    for k,v in signed['fields'].items():parts.append(('--'+boundary+'\r\nContent-Disposition: form-data; name="'+k+'"\r\n\r\n'+v+'\r\n').encode())
    parts.append(('--'+boundary+'\r\nContent-Disposition: form-data; name="file"; filename="upload-check.png"\r\nContent-Type: image/png\r\n\r\n').encode()+image+b'\r\n')
    parts.append(('--'+boundary+'--\r\n').encode())
    s3=session.client('s3');bucket=outputs['PhotoBucket'];key=signed['key']
    try:
        request=urllib.request.Request(signed['url'],data=b''.join(parts),headers={'Content-Type':'multipart/form-data; boundary='+boundary,'Origin':'https://demo.d1ofopcilxg799.amplifyapp.com'})
        with urllib.request.urlopen(request,timeout=30) as response:
            assert response.status==204
            assert response.headers.get('Access-Control-Allow-Origin')=='https://demo.d1ofopcilxg799.amplifyapp.com'
        import sys
        sys.path.insert(0,str(ROOT/'backend'))
        from photos import S3Photos
        photos=S3Photos.__new__(S3Photos);photos.s3=s3;photos.bucket=bucket;photos.campaign=outputs['Campaign']
        actor=before['member']['sub'];assert photos.validate(actor,[key])==[key]
        with urllib.request.urlopen(photos.url(key),timeout=30) as response:assert response.read()==image
        try:urllib.request.urlopen('https://'+bucket+'.s3.ap-southeast-2.amazonaws.com/'+key,timeout=30)
        except urllib.error.HTTPError as exc:assert exc.code==403
        else:raise AssertionError('Image unexpectedly public')
        after=api('/overview');assert before['campaign']['revision']==after['campaign']['revision']
        assert before['pledges']==after['pledges']
        print('PASS: live signed S3 POST, exact-origin upload CORS, ownership/image validation, signed read, anonymous rejection; no campaign data created')
    finally:s3.delete_object(Bucket=bucket,Key=key)
if __name__=='__main__':main()
