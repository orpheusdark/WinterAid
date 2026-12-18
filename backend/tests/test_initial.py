import unittest
import itertools, random
from threading import Barrier
from domain.optimizer import optimize
from concurrent.futures import ThreadPoolExecutor
from fixtures import fixture
from storage import MemoryStore
from service import Service,ApiError,inventory_ok
class InitialTests(unittest.TestCase):
    def setUp(self):self.store=MemoryStore(fixture());self.svc=Service(self.store)
    def cmd(self,a,k,c,b):return self.svc.command("demo-"+a,k,c,b)
    def approved(self):
        p=self.svc.preview("demo-coordinator")
        self.cmd("coordinator","approve-key","approve",{"revision":p["revision"],"digest":p["digest"]})
        return next(v for k,v in self.store.snapshot().items() if k.startswith("TASK#"))
    def test_optimizer(self):
        p=self.svc.preview("demo-coordinator")
        self.assertEqual(p["baseline"]["allocated"],40)
        self.assertEqual(p["optimized"]["allocated"],80)
    def test_bounded_preview_limits_the_committed_plan(self):
        plan=self.svc.preview('demo-coordinator',20)
        self.assertEqual((plan['optimized']['allocated'],plan['optimized']['unmet']),(20,60))
        params={'revision':plan['revision'],'digest':plan['digest']}
        with self.assertRaises(ApiError):self.cmd('coordinator','unbounded-key','approve',params)
        self.cmd('coordinator','bounded-plan-key','approve',{**params,'maxUnits':20})
        self.assertEqual(sum(row['reserved'] for key,row in self.store.snapshot().items() if key.startswith('STOCK#')),20)
    def test_concurrent_replay_of_approval_returns_one_committed_operation(self):
        plan=self.svc.preview('demo-coordinator')
        body={'revision':plan['revision'],'digest':plan['digest']}
        barrier=Barrier(2)
        original=self.store.commit
        def commit(revision,updates):
            if revision==plan['revision']:barrier.wait(timeout=5)
            original(revision,updates)
        self.store.commit=commit
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:self.cmd('coordinator','same-approval-key','approve',body),range(2)))
        self.assertEqual(results[0],results[1])
        self.assertEqual([event['action'] for event in self.svc.audit('demo-coordinator',True)['entries']],['approve'])
    def test_pledge_receipt_idempotency(self):
        p=self.cmd("donor","pledge-key","pledge",{"centerId":"A","sku":"BLANKET","qty":12})
        self.assertEqual(self.store.snapshot()["STOCK#A#BLANKET"]["available"],40)
        b={"id":p["id"],"accepted":10,"rejected":1}
        self.cmd("coordinator","receipt-key","receive",b)
        self.cmd("coordinator","receipt-key","receive",b)
        self.assertEqual(self.store.snapshot()["STOCK#A#BLANKET"]["available"],50)
    def test_unauthorized(self):
        with self.assertRaises(ApiError):self.svc.preview("demo-donor")
    def test_stale_approval(self):
        p=self.svc.preview("demo-coordinator")
        self.cmd("donor","pledge-key","pledge",{"centerId":"A","sku":"JACKET","qty":1})
        with self.assertRaisesRegex(ApiError,"fresh plan"):self.cmd("coordinator","approve-key","approve",{"revision":p["revision"],"digest":p["digest"]})
    def test_concurrent_claim_and_delivery(self):
        t=self.approved()
        def claim(w):
            try:self.cmd(w,"claim-key-"+w,"claim",{"id":t["id"],"canCarry":True});return w
            except ApiError as e:self.assertEqual(e.status,409);return None
        with ThreadPoolExecutor(max_workers=2) as pool: winners=[x for x in pool.map(claim,["volunteer-one","volunteer-two"]) if x]
        self.assertEqual(len(winners),1)
        self.cmd("coordinator","pickup-key","pickup",{"id":t["id"],"confirmedQty":t["quantity"]})
        self.cmd(winners[0],"arrival-key","arrive",{"id":t["id"]})
        b={"id":t["id"],"confirmedQty":t["quantity"]}
        self.cmd("shelter-"+t["shelterId"].lower(),"confirm-key","confirm",b)
        self.cmd("shelter-"+t["shelterId"].lower(),"confirm-key","confirm",b)
        rows=self.store.snapshot()
        self.assertEqual(rows["STOCK#"+t["stockId"]]["delivered"],t["quantity"])
        for k,v in rows.items():
            if k.startswith("STOCK#"):inventory_ok(v)
    def test_changed_demand_blocks_pickup(self):
        t=self.approved()
        self.cmd("volunteer-one","claim-key","claim",{"id":t["id"],"canCarry":True})
        self.cmd("shelter-"+t["shelterId"].lower(),"external-key","external",{"id":t["requirementId"],"qty":25})
        with self.assertRaises(ApiError):self.cmd("coordinator","pickup-key","pickup",{"id":t["id"],"confirmedQty":t["quantity"]})
    def test_negative_quantity(self):
        with self.assertRaises(ApiError):self.cmd("donor","invalid-key","pledge",{"centerId":"A","sku":"BLANKET","qty":-2})
    def test_revise_and_cancel_preserves_outside_receipts(self):
        request=self.cmd('shelter-x','new-request-key','requirement',{'sku':'BLANKET','qty':10,'priority':'HIGH'})['id']
        self.cmd('shelter-x','outside-receipt-key','external',{'id':request,'qty':3})
        with self.assertRaises(ApiError):self.cmd('shelter-x','invalid-edit-key','update_requirement',{'id':request,'qty':2,'priority':'NORMAL'})
        self.cmd('shelter-x','edit-request-key','update_requirement',{'id':request,'qty':8,'priority':'CRITICAL'})
        self.cmd('shelter-x','cancel-request-key','cancel_requirement',{'id':request})
        row=next(r for r in self.svc.overview('demo-shelter-x')['requirements'] if r['id']==request)
        self.assertEqual((row['target'],row['externalReceived'],row['need'],row['allocatable']),(8,3,0,0))
        self.assertTrue(row['cancelledAt'])
    def test_priority_over_distance(self):
        stocks=[{"id":"a","centerId":"A","sku":"BLANKET","available":1}]
        reqs=[{"id":"x","shelterId":"X","sku":"BLANKET","need":1,"priority":"NORMAL"},
              {"id":"y","shelterId":"Y","sku":"BLANKET","need":1,"priority":"CRITICAL"}]
        result=optimize(stocks,reqs,{("A","X"):1,("A","Y"):5000})
        self.assertEqual(result["allocations"][0]["requirementId"],"y")
    def test_small_flow_against_enumeration(self):
        rng=random.Random(20261217)
        for _ in range(25):
            ss=[{"id":str(i),"centerId":str(i),"sku":"BLANKET","available":rng.randrange(3)} for i in range(2)]
            rr=[{"id":str(j),"shelterId":str(j),"sku":"BLANKET","need":rng.randrange(3),"priority":rng.choice(["CRITICAL","HIGH","NORMAL"])} for j in range(2)]
            dd={(str(i),str(j)):rng.randrange(1,20) for i in range(2) for j in range(2) if rng.random()>.2}
            feasible=[]
            def score(a):
                units=[sum(a[i*2+j] for i in range(2)) for j in range(2)]
                return tuple(sum(rr[j]["need"]-units[j] for j in range(2) if rr[j]["priority"]==p) for p in ["CRITICAL","HIGH","NORMAL"])+(sum(a[i*2+j]*dd.get((str(i),str(j)),0) for i in range(2) for j in range(2)),)
            for a in itertools.product(range(3),repeat=4):
                if any(a[i*2+j] and (str(i),str(j)) not in dd for i in range(2) for j in range(2)):continue
                if any(sum(a[i*2+j] for j in range(2))>ss[i]["available"] for i in range(2)):continue
                if any(sum(a[i*2+j] for i in range(2))>rr[j]["need"] for j in range(2)):continue
                feasible.append(score(a))
            result=optimize(ss,rr,dd);a=[0]*4
            for edge in result["allocations"]:a[int(edge["stockId"])*2+int(edge["requirementId"])]=edge["quantity"]
            self.assertEqual(score(a),min(feasible))
    def test_expiry_retains_reservation(self):
        data=fixture();data["META"]["claimTtlSec"]=0
        self.store=MemoryStore(data);self.svc=Service(self.store)
        t=self.approved()
        self.cmd("volunteer-one","claim-key","claim",{"id":t["id"],"canCarry":True})
        self.cmd("coordinator","expiry-key","expire",{"id":t["id"]})
        rows=self.store.snapshot()
        self.assertEqual(rows["TASK#"+t["id"]]["status"],"OPEN")
        self.assertEqual(rows["STOCK#"+t["stockId"]]["reserved"],t["quantity"])
    def test_idempotency_reused_with_different_payload(self):
        self.cmd("donor","pledge-key","pledge",{"centerId":"A","sku":"BLANKET","qty":5})
        with self.assertRaises(ApiError) as err:self.cmd("donor","pledge-key","pledge",{"centerId":"A","sku":"BLANKET","qty":6})
        self.assertEqual(err.exception.code,"KEY_REUSED")
if __name__=="__main__":unittest.main()
