"""Clearly labeled fictional dataset. No live routing or relief impact."""
CAMPAIGN = "winter-demo"
PERSONAS = [
    ("demo-donor","DONOR","Donor",None),
    ("demo-coordinator","COORDINATOR","Coordinator",None),
    ("demo-shelter-x","SHELTER","Shelter X","X"),
    ("demo-shelter-y","SHELTER","Shelter Y","Y"),
    ("demo-shelter-z","SHELTER","Shelter Z","Z"),
    ("demo-volunteer-one","VOLUNTEER","Volunteer 1",None),
    ("demo-volunteer-two","VOLUNTEER","Volunteer 2",None),
]
def fixture(personas=PERSONAS):
    data={"META":{"revision":0,"campaignId":CAMPAIGN,"mode":"DEMO_FIXTURE","radiusM":5000,"claimTtlSec":120}}
    for sub,role,name,shelter in personas:
        data["MEMBER#"+sub]={"sub":sub,"role":role,"displayName":name,"shelterId":shelter,"active":True}
    for c in ["A","B"]:
        data["CENTER#"+c]={"id":c,"name":"Collection Center "+c,"verified":True}
        stock_id=c+"#BLANKET"
        data["STOCK#"+stock_id]={"id":stock_id,"centerId":c,"sku":"BLANKET","received":40,"available":40,"reserved":0,"inTransit":0,"delivered":0,"lostOrDamaged":0}
    for s in ["X","Y","Z"]:
        data["SHELTER#"+s]={"id":s,"name":"Shelter "+s,"verified":True}
    for s in ["X","Y"]:
        data["REQ#R-"+s]={"id":"R-"+s,"shelterId":s,"sku":"BLANKET","target":40,"received":0,"externalReceived":0,"committed":0,"priority":"HIGH"}
    for a,b,d in [("A","X",1000),("A","Y",2000),("B","X",3000),("B","Y",12000),("A","Z",3000),("B","Z",4000)]:
        data[f"ROUTE#{a}#{b}"]={"centerId":a,"shelterId":b,"distanceM":d,"source":"DEMO_FIXTURE"}
    return data
