"""Atomic campaign-revision repository. Local demo is deliberately in memory."""
import copy, threading

class Conflict(Exception): pass

class MemoryStore:
    def __init__(self, initial):
        self.campaign_id=initial["META"].get("campaignId","winter-demo"); self._items=copy.deepcopy(initial); self._lock=threading.Lock()
    def snapshot(self):
        with self._lock: return copy.deepcopy(self._items)
    def commit(self, revision, updates):
        with self._lock:
            if self._items["META"]["revision"] != revision: raise Conflict()
            self._items.update(copy.deepcopy(updates))
            self._items["META"]["revision"]=revision+1

class DynamoStore:
    def __init__(self, table_name, campaign_id):
        import boto3
        from boto3.dynamodb.types import TypeSerializer, TypeDeserializer
        self.ddb=boto3.client("dynamodb"); self.table=table_name
        self.campaign_id=campaign_id; self.pk="CAMPAIGN#"+campaign_id
        self.ser=TypeSerializer(); self.des=TypeDeserializer()
    def _encode(self, k, v):
        return {key:self.ser.serialize(value) for key,value in {**v,"PK":self.pk,"SK":k}.items()}
    def _plain(self, item):
        return {key:self.des.deserialize(value) for key,value in item.items() if key not in {"PK","SK"}}
    def _meta(self):
        response=self.ddb.get_item(TableName=self.table,Key={"PK":{"S":self.pk},"SK":{"S":"META"}},ConsistentRead=True)
        if "Item" not in response: raise LookupError("Campaign not seeded")
        return self._plain(response["Item"])
    def snapshot(self):
        for _ in range(4):
            before=self._meta(); items={}; start=None
            while True:
                kwargs={"TableName":self.table,"ConsistentRead":True,"KeyConditionExpression":"PK = :pk","ExpressionAttributeValues":{":pk":{"S":self.pk}}}
                if start: kwargs["ExclusiveStartKey"]=start
                page=self.ddb.query(**kwargs)
                for item in page["Items"]: items[item["SK"]["S"]]=self._plain(item)
                start=page.get("LastEvaluatedKey")
                if not start: break
            if int(before["revision"])==int(self._meta()["revision"]): return items
        raise Conflict()
    def commit(self, revision, updates):
        from botocore.exceptions import ClientError
        if len(updates)+1>85: raise ValueError("Transaction limit exceeded")
        meta=copy.deepcopy(updates.get("META") or self._meta())
        meta["revision"]=int(revision)+1
        transaction=[{"Put":{"TableName":self.table,"Item":self._encode("META",meta),"ConditionExpression":"#r = :expected","ExpressionAttributeNames":{"#r":"revision"},"ExpressionAttributeValues":{":expected":{"N":str(revision)}}}}]
        for k,v in updates.items():
            if k=="META":continue
            put={"TableName":self.table,"Item":self._encode(k,v)}
            if k.startswith(("OP#","EVENT#","PLAN#")): put["ConditionExpression"]="attribute_not_exists(PK)"
            transaction.append({"Put":put})
        try: self.ddb.transact_write_items(TransactItems=transaction)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in {"TransactionCanceledException","TransactionConflictException","ConditionalCheckFailedException"}: raise Conflict() from exc
            raise
