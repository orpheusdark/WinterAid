"""Donation experience: private teamwork rooms and receipt-derived donor rewards."""

def entities(rows,prefix):return [v for k,v in rows.items() if k.startswith(prefix)]
def active_people(rows):return {m['sub']:m for m in entities(rows,'MEMBER#') if m.get('active') and m['sub']!='winteraid-recovery-worker'}

def team_rooms(rows,actor):
    people=active_people(rows);coordinators={sub for sub,m in people.items() if m['role']=='COORDINATOR'};rooms=[]
    for pledge in entities(rows,'PLEDGE#'):
        participants=coordinators|{pledge['donorSub']}
        if actor not in participants:continue
        rooms.append({'key':'DONATION:'+pledge['id'],'kind':'DONATION','entityId':pledge['id'],'title':pledge.get('title',pledge['sku'].replace('_',' ').title()),'subtitle':'Donation #'+pledge['id'][:8], 'participants':[{'sub':sub,'displayName':people[sub]['displayName'],'role':people[sub]['role']} for sub in sorted(participants) if sub in people]})
    for task in entities(rows,'TASK#'):
        participants=coordinators|{p['donorSub'] for p in task.get('donations',[])}
        if task.get('volunteerSub'):participants.add(task['volunteerSub'])
        participants.update(sub for sub,m in people.items() if m['role']=='SHELTER' and m.get('shelterId')==task['shelterId'])
        if actor not in participants:continue
        shelter=rows.get('SHELTER#'+task['shelterId'],{}).get('name','Shelter')
        rooms.append({'key':'TASK:'+task['id'],'kind':'TASK','entityId':task['id'],'title':'Delivery to '+shelter,'subtitle':'Delivery #'+task['id'][:6].upper()+' / '+task['status'].replace('_',' ').lower(),'participants':[{'sub':sub,'displayName':people[sub]['displayName'],'role':people[sub]['role']} for sub in sorted(participants) if sub in people]})
    return rooms

BADGES=[(0,'Getting started'),(1,'First warmth'),(25,'Warmth builder'),(100,'Community champion'),(500,'Winter hero')]

def reward_data(rows,actor):
    # No client counter or award command. Only current campaign completed receipts
    # and their accepted intake lots can earn points, including genuine history.
    people=active_people(rows);pledges={p['id']:p for p in entities(rows,'PLEDGE#')};awards_by_actor={};remaining={pid:min(int(p.get('accepted',0)),int(p.get('deliveredQty',0))) for pid,p in pledges.items()}
    completed=sorted((t for t in entities(rows,'TASK#') if t['status']=='COMPLETED'),key=lambda t:(t.get('completedAt',0),t['id']))
    for task in completed:
        parts=task.get('donations',[])
        if sum(int(p['quantity']) for p in parts)!=int(task['quantity']):continue
        for part in parts:
            pledge=pledges.get(part['pledgeId'])
            if not pledge or pledge['donorSub']!=part['donorSub'] or pledge['centerId']!=task['centerId'] or pledge['sku']!=task['sku']:continue
            if int(part['quantity'])<=0:continue
            amount=min(int(part['quantity']),remaining[pledge['id']]);remaining[pledge['id']]-=amount
            if amount<=0:continue
            awards_by_actor.setdefault(part['donorSub'],[]).append({'id':task['id']+':'+pledge['id'],'taskId':task['id'],'pledgeId':pledge['id'],'title':pledge.get('title','Donation'),'quantity':amount,'points':amount,'confirmedAt':task.get('completedAt'),'shelterName':rows.get('SHELTER#'+task['shelterId'],{}).get('name','Shelter')})
    own=awards_by_actor.get(actor,[]);points=sum(a['points'] for a in own)
    badge=next(name for threshold,name in reversed(BADGES) if points>=threshold)
    upcoming=next(({'points':threshold,'name':name} for threshold,name in BADGES if threshold>points),None)
    leaderboard=[]
    for sub,awards in awards_by_actor.items():
        member=people.get(sub,{})
        if member.get('role')!='DONOR' or not member.get('leaderboardOptIn'):continue
        name=member['displayName'].split();public_name=name[0]+(' '+name[-1][0]+'.' if len(name)>1 else '')
        total=sum(a['points'] for a in awards)
        leaderboard.append({'name':public_name,'points':total,'donations':len({a['pledgeId'] for a in awards}),'badge':next(name for threshold,name in reversed(BADGES) if total>=threshold),'isYou':sub==actor})
    leaderboard.sort(key=lambda r:(-r['points'],r['name'].casefold()))
    last=None;rank=0
    for i,row in enumerate(leaderboard):
        if row['points']!=last:rank=i+1;last=row['points']
        row['rank']=rank
    return {'campaignPoints':sum(a['points'] for awards in awards_by_actor.values() for a in awards),'points':points,'badge':badge,'nextBadge':upcoming,'awards':list(reversed(own)),'completedDonations':len({a['pledgeId'] for a in own}),'deliveredUnits':sum(a['quantity'] for a in own),'optedIn':bool(people.get(actor,{}).get('leaderboardOptIn')),'rank':next((r['rank'] for r in leaderboard if r['isYou']),None),'leaderboard':leaderboard[:20],'policy':'One point per accepted unit whose receipt is confirmed by the shelter. Posting, claiming and arrival earn no points. Points have no cash value.'}
