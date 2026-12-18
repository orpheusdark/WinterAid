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
VOLUNTEER_BADGES=[(0,'Getting started'),(10,'First delivery'),(100,'Helping hands'),(500,'Reliable volunteer'),(1000,'Winter ally')]

def receipt_awards(rows):
    pledges={p['id']:p for p in entities(rows,'PLEDGE#')}
    awards={'DONOR':{},'VOLUNTEER':{}}
    remaining={pid:min(int(p.get('accepted',0)),int(p.get('deliveredQty',0))) for pid,p in pledges.items()}
    completed=sorted((t for t in entities(rows,'TASK#') if t['status']=='COMPLETED'),key=lambda t:(t.get('completedAt',0),t['id']))
    for task in completed:
        shelter=rows.get('SHELTER#'+task['shelterId'],{}).get('name','Shelter')
        quantity=int(task['quantity'])
        if task.get('volunteerSub') and quantity>0:
            awards['VOLUNTEER'].setdefault(task['volunteerSub'],[]).append({'id':'delivery:'+task['id'],'kind':'DELIVERY','taskId':task['id'],'title':'Delivery #'+task['id'][:6].upper(),'quantity':quantity,'points':10+quantity,'confirmedAt':task.get('completedAt'),'shelterName':shelter})
        parts=task.get('donations',[])
        if sum(int(p['quantity']) for p in parts)!=quantity:continue
        for part in parts:
            pledge=pledges.get(part['pledgeId'])
            if not pledge or pledge['donorSub']!=part['donorSub'] or pledge['centerId']!=task['centerId'] or pledge['sku']!=task['sku']:continue
            if int(part['quantity'])<=0:continue
            amount=min(int(part['quantity']),remaining[pledge['id']]);remaining[pledge['id']]-=amount
            if amount<=0:continue
            awards['DONOR'].setdefault(part['donorSub'],[]).append({'id':task['id']+':'+pledge['id'],'kind':'DONATION','taskId':task['id'],'pledgeId':pledge['id'],'title':pledge.get('title','Donation'),'quantity':amount,'points':amount,'confirmedAt':task.get('completedAt'),'shelterName':shelter})
    return awards

def reward_data(rows,actor,avatar_url=None):
    people=active_people(rows)
    awards=receipt_awards(rows)
    def badge_for(role,points):return next(name for threshold,name in reversed(VOLUNTEER_BADGES if role=='VOLUNTEER' else BADGES) if points>=threshold)
    viewer_role=people.get(actor,{}).get('role')
    visible_roles=('DONOR','VOLUNTEER') if viewer_role=='COORDINATOR' else (viewer_role,) if viewer_role in awards else ()
    boards={}
    for role in visible_roles:
        board=[]
        for sub,member in people.items():
            # Everyone in the role participates by default; explicit privacy
            # choices from the previous opt-in setting are retained.
            if member['role']!=role or member.get('leaderboardOptIn',True) is False:continue
            own=awards[role].get(sub,[]);total=sum(a['points'] for a in own)
            name=member['displayName'].split();public_name=name[0]+(' '+name[-1][0]+'.' if len(name)>1 else '')
            count=len({a.get('pledgeId',a['taskId']) for a in own})
            board.append({'name':public_name,'points':total,'donations':count,'contributions':count,'completedDeliveries':len(own) if role=='VOLUNTEER' else 0,'deliveredUnits':sum(a['quantity'] for a in own),'badge':badge_for(role,total),'isYou':sub==actor,'role':role,'_avatarKey':member.get('photoKey')})
        board.sort(key=lambda r:(-r['points'],r['name'].casefold()))
        last=None;rank=0
        for i,row in enumerate(board):
            if row['points']>0:
                if row['points']!=last:rank=i+1;last=row['points']
                row['rank']=rank
            else:row['rank']=None
            avatar_key=row.pop('_avatarKey')
            if i<50 and avatar_key and avatar_url:
                row['photoUrl']=avatar_url(avatar_key)
        boards[role]=board
    role=viewer_role;eligible=role in awards
    own=awards.get(role,{}).get(actor,[]);points=sum(a['points'] for a in own)
    thresholds=VOLUNTEER_BADGES if role=='VOLUNTEER' else BADGES
    upcoming=next(({'points':threshold,'name':name} for threshold,name in thresholds if threshold>points),None)
    selected=boards.get(role,[])
    donor_policy='One point per accepted unit whose receipt is confirmed by the shelter.'
    volunteer_policy='Ten points per shelter-confirmed delivery, plus one point per confirmed unit carried.'
    return {'role':role,'eligible':eligible,'points':points,'badge':badge_for(role,points),'nextBadge':upcoming,'awards':list(reversed(own)),'completedDonations':len({a.get('pledgeId',a['taskId']) for a in own}),'completedDeliveries':len(own) if role=='VOLUNTEER' else 0,'deliveredUnits':sum(a['quantity'] for a in own),'optedIn':eligible and people[actor].get('leaderboardOptIn',True) is not False,'rank':next((r['rank'] for r in selected if r['isYou']),None),'leaderboard':selected[:50],'leaderboards':{key:value[:50] for key,value in boards.items()},'policies':{r:volunteer_policy if r=='VOLUNTEER' else donor_policy for r in visible_roles},'policy':(volunteer_policy if role=='VOLUNTEER' else donor_policy)+' Posting, claims and arrival earn no points. Points have no cash value.'}
