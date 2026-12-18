"""Deterministic integer min-cost flow using shortest augmenting paths.

Unmet demand is an explicit high-cost edge; priority dominates distance.
No external dependencies, no AWS imports. Distances are per-unit proxies.
"""
from dataclasses import dataclass

@dataclass
class Edge:
    to: str
    rev: int
    cap: int
    cost: int

def optimize(stocks, requirements, distances, max_units=None):
    """stock/requirement dicts with id, sku, available/need, priority; distances keyed by (center,shelter)."""
    graph = {}
    refs = []
    total = sum(r["need"] for r in requirements)
    if not total:
        return {"allocations": [], "allocated": 0, "unmet": 0, "unitMeters": 0}
    maxcost = max([1, *distances.values()])
    penalty = total * maxcost + 1
    weights = {"NORMAL": penalty, "HIGH": (total + 1) * penalty, "CRITICAL": (total+1)**2 * penalty}
    def add(a,b,cap,cost):
        graph.setdefault(a, []); graph.setdefault(b, [])
        e = Edge(b,len(graph[b]),cap,cost)
        graph[a].append(e); graph[b].append(Edge(a,len(graph[a])-1,0,-cost))
        return e
    add("source","shortage",total,0)
    add("source","allocation",total if max_units is None else max_units,0)
    for s in sorted(stocks,key=lambda s:s["id"]):
        add("allocation","s:"+s["id"],s["available"],0)
    for r in sorted(requirements,key=lambda r:r["id"]):
        rn="r:"+r["id"]
        add(rn,"sink",r["need"],0)
        add("shortage",rn,r["need"],weights[r["priority"]])
        for s in sorted(stocks,key=lambda s:s["id"]):
            d=distances.get((s["centerId"],r["shelterId"]))
            if s["sku"] != r["sku"] or d is None or not s["available"]: continue
            capacity=min(s["available"],r["need"])
            e=add("s:"+s["id"],rn,capacity,d)
            refs.append((s,r,d,e,capacity))
    delivered=0
    while delivered<total:
        dist={"source":0}; prev={}
        for _ in range(len(graph)-1):
            changed=False
            for a in graph:
                if a not in dist: continue
                for i,e in enumerate(graph[a]):
                    if e.cap>0 and (e.to not in dist or dist[a]+e.cost<dist[e.to]):
                        dist[e.to]=dist[a]+e.cost; prev[e.to]=(a,i); changed=True
            if not changed: break
        if "sink" not in prev: raise RuntimeError("flow graph unexpectedly infeasible")
        node="sink"; amount=total-delivered
        while node!="source":
            a,i=prev[node]; amount=min(amount,graph[a][i].cap); node=a
        node="sink"
        while node!="source":
            a,i=prev[node]; e=graph[a][i]; e.cap-=amount; graph[node][e.rev].cap+=amount; node=a
        delivered+=amount
    allocations=[]
    for s,r,d,e,cap in refs:
        if qty:=cap-e.cap:
            allocations.append({"stockId":s["id"],"requirementId":r["id"],"centerId":s["centerId"],"shelterId":r["shelterId"],"sku":s["sku"],"quantity":qty,"distanceM":d})
    return summarize(allocations,total)

def greedy(stocks,requirements,distances,max_units=None):
    available={s["id"]:s["available"] for s in stocks}
    total=sum(r['need'] for r in requirements)
    capacity=total if max_units is None else max_units
    rank={"CRITICAL":0,"HIGH":1,"NORMAL":2}
    allocations=[]
    for r in sorted(requirements,key=lambda r:(rank[r["priority"]],r["id"])):
        remaining=r["need"]
        options=[(distances[(s["centerId"],r["shelterId"])],s) for s in stocks if s["sku"]==r["sku"] and (s["centerId"],r["shelterId"]) in distances]
        for d,s in sorted(options,key=lambda x:(x[0],x[1]["id"])):
            qty=min(available[s["id"]],remaining,capacity)
            if qty:
                allocations.append({"stockId":s["id"],"requirementId":r["id"],"centerId":s["centerId"],"shelterId":r["shelterId"],"sku":s["sku"],"quantity":qty,"distanceM":d})
                available[s["id"]]-=qty; remaining-=qty
                capacity-=qty
    return summarize(allocations,total)

def summarize(allocations,total):
    allocated=sum(a["quantity"] for a in allocations)
    return {"allocations":allocations,"allocated":allocated,"unmet":total-allocated,"unitMeters":sum(a["quantity"]*a["distanceM"] for a in allocations)}
