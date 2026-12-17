"""Seed fictional, admin-created users. Run on the user's authenticated AWS CLI profile.
No passwords in source or output; prompts use getpass. Refuses to overwrite a campaign.
"""
import argparse,getpass,sys,json,secrets,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from fixtures import fixture,PERSONAS
from boto3.dynamodb.types import TypeSerializer
import boto3

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stack",default="winteraid-dev")
    parser.add_argument("--region",default="ap-southeast-2")
    parser.add_argument("--profile")
    parser.add_argument("--if-missing",action="store_true",help="Skip an existing campaign without resetting users or data")
    parser.add_argument("--credentials-file",type=Path,help="Generate unique demo passwords into a new private local file instead of prompting")
    args=parser.parse_args()
    session=boto3.Session(profile_name=args.profile,region_name=args.region)
    cf=session.client("cloudformation")
    outputs={v["OutputKey"]:v["OutputValue"] for v in cf.describe_stacks(StackName=args.stack)["Stacks"][0]["Outputs"]}
    table=outputs["TableName"]; pool=outputs["UserPoolId"]; campaign=outputs["Campaign"]
    if campaign!="winter-demo":raise SystemExit("This seed script supports the fictional winter-demo campaign only.")
    ddb=session.client("dynamodb"); cognito=session.client("cognito-idp"); serializer=TypeSerializer()
    pk="CAMPAIGN#"+campaign
    existing=ddb.get_item(TableName=table,Key={"PK":{"S":pk},"SK":{"S":"META"}},ConsistentRead=True)
    if "Item" in existing:
        if args.if_missing:
            print("Campaign already seeded; preserving all users and data.");return
        raise SystemExit("Campaign already exists. Refusing to overwrite.")
    generated={}
    if args.credentials_file:
        for local,role,name,shelter in PERSONAS:
            generated[local+"@winteraid.example"]=secrets.token_urlsafe(24)+"aA1!"
        args.credentials_file.parent.mkdir(parents=True,exist_ok=True)
        descriptor=os.open(args.credentials_file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(descriptor,"w",encoding="utf-8") as credentials:
            json.dump(generated,credentials,indent=2)
    personas=[]
    for local,role,name,shelter in PERSONAS:
        email=local+"@winteraid.example"
        password=generated[email] if generated else getpass.getpass(f"Choose unique password for {email} (min 12, upper/lower/numeral/symbol): ")
        if len(password)<12:raise SystemExit("Password too short.")
        try:
            user=cognito.admin_create_user(UserPoolId=pool,Username=email,UserAttributes=[{"Name":"email","Value":email},{"Name":"email_verified","Value":"true"}],MessageAction="SUPPRESS")["User"]
        except cognito.exceptions.UsernameExistsException:
            user=cognito.admin_get_user(UserPoolId=pool,Username=email)
            user["Attributes"]=user["UserAttributes"]
        cognito.admin_set_user_password(UserPoolId=pool,Username=user["Username"],Password=password,Permanent=True)
        sub=next(a["Value"] for a in user["Attributes"] if a["Name"]=="sub")
        personas.append((sub,role,name,shelter))
    personas.append(("winteraid-recovery-worker","COORDINATOR","Recovery worker",None))
    data=fixture(personas); actions=[]
    for k,v in data.items():
        item={key:serializer.serialize(value) for key,value in {**v,"PK":pk,"SK":k}.items()}
        actions.append({"Put":{"TableName":table,"Item":item,"ConditionExpression":"attribute_not_exists(PK)"}})
    ddb.transact_write_items(TransactItems=actions)
    print("Fictional campaign seeded. Use the demo email usernames and passwords you chose.")
    if args.credentials_file: print("Generated demo passwords saved locally to "+str(args.credentials_file.resolve())+"; keep this file private.")
    print("Public frontend configuration:")
    for key,value in {"VITE_MODE":"cloud","VITE_API_BASE_URL":outputs["ApiBaseUrl"],"VITE_AWS_REGION":outputs["Region"],"VITE_COGNITO_CLIENT_ID":outputs["ClientId"],"VITE_CAMPAIGN_ID":campaign}.items():print(f"{key}={value}")
if __name__=="__main__":main()
