"""Private, bounded image uploads; no public bucket and no arbitrary URL fetches."""
import uuid
from service import ApiError,guard

MAX_PHOTOS=6
MAX_BYTES=5*1024*1024
TYPES={'image/jpeg':'jpg','image/png':'png','image/webp':'webp'}


class S3Photos:
    def __init__(self,bucket,campaign):
        import boto3
        from botocore.config import Config
        self.s3=boto3.client('s3',config=Config(signature_version='s3v4',s3={'addressing_style':'virtual'}))
        self.bucket=bucket;self.campaign=campaign
    def prefix(self,actor,purpose):return f'uploads/{self.campaign}/{purpose}/{actor}/'
    def upload(self,actor,purpose,content_type):
        guard(purpose in {'donations','avatars','campaign-covers'} and content_type in TYPES,message='Choose a JPG, PNG or WebP image')
        key=self.prefix(actor,purpose)+uuid.uuid4().hex+'.'+TYPES[content_type]
        post=self.s3.generate_presigned_post(Bucket=self.bucket,Key=key,
            Fields={'Content-Type':content_type,'Cache-Control':'private, max-age=300'},
            Conditions=[{'Content-Type':content_type},{'Cache-Control':'private, max-age=300'},['content-length-range',1,MAX_BYTES]],ExpiresIn=300)
        return {**post,'key':key,'maxBytes':MAX_BYTES}
    def validate(self,actor,keys,purpose='donations'):
        from botocore.exceptions import ClientError
        limit=1 if purpose in {'avatars','campaign-covers'} else MAX_PHOTOS
        guard(isinstance(keys,list) and len(keys)<=limit and all(isinstance(k,str) for k in keys),message='Too many photos or invalid photo list')
        guard(len(set(keys))==len(keys),message='Each photo must be unique')
        for key in keys:
            guard(key.startswith(self.prefix(actor,purpose)) and '..' not in key and len(key)<300,403,'PHOTO_OWNERSHIP','Choose photos uploaded by your own account')
            try:
                info=self.s3.head_object(Bucket=self.bucket,Key=key)
                guard(0<info['ContentLength']<=MAX_BYTES and info.get('ContentType') in TYPES,message='Photo must be a JPG, PNG or WebP up to 5 MB')
                response=self.s3.get_object(Bucket=self.bucket,Key=key,Range='bytes=0-31')
                stream=response['Body']
                try:head=stream.read()
                finally:stream.close()
                valid=(info['ContentType']=='image/jpeg' and head.startswith(b'\xff\xd8\xff')) or (info['ContentType']=='image/png' and head.startswith(b'\x89PNG\r\n\x1a\n')) or (info['ContentType']=='image/webp' and head[:4]==b'RIFF' and head[8:12]==b'WEBP')
                guard(valid,message='The file content does not match an accepted image format')
            except ClientError as exc:
                if exc.response['Error']['Code'] in {'404','NoSuchKey','NotFound'}:raise ApiError(400,'PHOTO_MISSING','Upload the photo before saving') from exc
                raise
        return keys
    def url(self,key):
        return self.s3.generate_presigned_url('get_object',Params={'Bucket':self.bucket,'Key':key,'ResponseContentDisposition':'inline'},ExpiresIn=300)
    def urls(self,keys):return [self.url(k) for k in keys]
