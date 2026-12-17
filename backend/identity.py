"""Verified contact attributes are read from Cognito, never from request JSON."""
from service import guard


class CognitoIdentity:
    def __init__(self,access_token):self.token=access_token
    def contact(self,actor):
        import boto3
        response=boto3.client('cognito-idp').get_user(AccessToken=self.token)
        attrs={a['Name']:a['Value'] for a in response['UserAttributes']}
        guard(attrs.get('sub')==actor,403,'FORBIDDEN','Account identity does not match')
        return attrs
