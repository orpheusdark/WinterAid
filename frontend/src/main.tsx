import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './styles.css';
import {Auth} from './Authentication';
import {Logo,NavIcon} from './Brand';
import {Messages} from './Messages';
import {CampaignSetup} from './CampaignSetup';
import {Workflow} from './Workflow';
import {clearSession,restoreSession,renewSession,cognito} from './auth';
import type {Session} from './auth';

type Member = {sub:string;role:'COORDINATOR'|'DONOR'|'SHELTER'|'VOLUNTEER';displayName:string;active?:boolean;email?:string;emailNotifications?:boolean;shelterId?:string};
type Stock = {id:string;centerId:string;sku:string;received:number;available:number;reserved:number;inTransit:number;delivered:number;lostOrDamaged:number};
type Requirement = {id:string;shelterId:string;sku:string;target:number;priority:string;received:number;externalReceived:number;committed:number;need:number;allocatable:number;overcommit:number};
type Pledge = {id:string;centerId:string;sku:string;pledged:number;accepted:number;status:string};
type Task = {id:string;centerId:string;shelterId:string;sku:string;quantity:number;status:string;volunteerSub:string|null;claimExpiresAt?:number|null};
type Location = {id:string;name:string;address?:string;verified:boolean};
type RoadRoute = {centerId:string;shelterId:string;distanceM:number;source:string};
type Event = {action:string;actor:string;timestamp:number;summary:string;revision:number};
type Overview = {member:Member;campaign:{revision:number;mode:string;name?:string;radiusM:number;claimTtlSec:number};stock:Stock[];requirements:Requirement[];pledges:Pledge[];tasks:Task[];centers:Location[];shelters:Location[];events:Event[];pendingMembers:Member[];shelterMembers:Member[];routes:RoadRoute[];unreadMessages:number;emailEnabled:boolean};
type Allocation = {stockId:string;requirementId:string;centerId:string;shelterId:string;sku:string;quantity:number;distanceM:number};
type Result = {allocated:number;unmet:number;unitMeters:number;allocations:Allocation[]};
type Plan = {revision:number;digest:string;routeSource:string;baseline:Result;optimized:Result};
type Repair = {revision:number;digest:string;releases:{taskId:string;shelterId:string;quantity:number;remaining:number;previousStatus:string}[];holds:{requirementId:string;shelterId:string;quantity:number;reason:string}[]};
type CommandBody = Record<string,string|number|boolean>;
const local = import.meta.env.VITE_MODE !== 'cloud' && import.meta.env.DEV;
const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/,'');
const campaign = import.meta.env.VITE_CAMPAIGN_ID || 'winter-demo';
const route = '/v1/campaigns/'+encodeURIComponent(campaign);
const roles = [
  ['demo-coordinator','Coordinator'],['demo-donor','Donor'],
  ['demo-shelter-x','Shelter X'],['demo-shelter-y','Shelter Y'],['demo-shelter-z','Shelter Z'],
  ['demo-volunteer-one','Volunteer 1'],['demo-volunteer-two','Volunteer 2']
];
const skus=['BLANKET','JACKET','SWEATER','SOCK_PAIR'];
const label=(value:string)=>value.replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase());
const nfmt=(n:number)=>new Intl.NumberFormat('en-IN').format(n);
const total=(rows:Stock[], key:keyof Stock)=>rows.reduce((acc,row)=>acc+Number(row[key]),0);
class ApiFailure extends Error { constructor(public status:number,message:string){super(message)} }

function Badge({value}:{value:string}) {return <span className={'badge badge-'+value.toLowerCase()}>{label(value)}</span>}
function Empty({children}:{children:React.ReactNode}) {return <div className="empty">{children}</div>}
function Section({title,detail,action,children}:{title:string;detail?:string;action?:React.ReactNode;children?:React.ReactNode}){
  return <section className="panel"><div className="panel-head"><div><h2>{title}</h2>{detail&&<p>{detail}</p>}</div>{action}</div>{children}</section>;
}
function App(){
  const [actor,setActor]=useState('demo-coordinator');
  const [session,setSession]=useState<Session|null>(null);
  const [authReady,setAuthReady]=useState(local);
  const [account,setAccount]=useState<Member|null>(null);
  const token=session?.accessToken||'';
  const [data,setData]=useState<Overview|null>(null);
  const [plan,setPlan]=useState<Plan|null>(null);
  const [repair,setRepair]=useState<Repair|null>(null);
  const [view,setView]=useState('Overview');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [load,setLoad]=useState(false);
  const pending=useRef<{signature:string;key:string}|null>(null);
  const generation=useRef(0);
  const enabled=local||!!token;
  useEffect(()=>{if(!local)void restoreSession().then(value=>{setSession(value);setAuthReady(true)})},[]);
  useEffect(()=>{if(!session)return;const timer=setTimeout(()=>{void renewSession(session).then(setSession).catch(()=>{clearSession();setSession(null)})},Math.max(1000,session.expiresAt-Date.now()-60000));return()=>clearTimeout(timer)},[session]);
  function signOut(){if(session?.refreshToken)void cognito('RevokeToken',{Token:session.refreshToken}).catch(()=>{});clearSession();setSession(null)}

  async function api<T>(path:string,method='GET',body?:CommandBody,key?:string):Promise<T>{
    const headers:Record<string,string>={'Content-Type':'application/json'};
    if(local)headers['X-Demo-Actor']=actor;else headers.Authorization='Bearer '+token;
    if(key)headers['Idempotency-Key']=key;
    const response=await fetch(base+route+path,{method,headers,...(body?{body:JSON.stringify(body)}:{})});
    const json=await response.json().catch(()=>({ok:false,error:{message:'API response could not be read'}}));
    if(!response.ok||!json.ok)throw new ApiFailure(response.status,json.error?.message||'Request failed');
    return json.data;
  }
  async function refresh(){
    const gen=++generation.current;setLoad(true);
    try{const own=await api<Member>('/account');if(gen!==generation.current)return;setAccount(own);if(own.active===false){setData(null);return}const next=await api<Overview>('/overview');if(gen===generation.current)setData(next)}
    catch(e){if(gen===generation.current)setError((e as Error).message)}
    finally{if(gen===generation.current)setLoad(false)}
  }
  useEffect(()=>{
    setData(null);setAccount(null);setPlan(null);setRepair(null);setView('Overview');setError('');setNotice('');pending.current=null;
    if(enabled)void refresh();else generation.current++;
    return()=>{generation.current++};
  },[actor,token]);
  async function command(name:string,body:CommandBody){
    if(busy)return;
    setBusy(true);setError('');setNotice('');
    const signature=JSON.stringify([actor,name,body]);
    const key=pending.current?.signature===signature?pending.current.key:crypto.randomUUID();
    pending.current={signature,key};
    try{
      const result=await api<{message:string}>('/commands/'+name,'POST',body,key);
      pending.current=null;setNotice(result.message);setPlan(null);setRepair(null);await refresh();return true;
    }catch(e){
      if(e instanceof ApiFailure&&e.status<500&&e.status!==429)pending.current=null;
      setError((e as Error).message);await refresh();return false;
    }finally{setBusy(false)}
  }
  async function preview(){
    setBusy(true);setError('');setNotice('');
    try{setPlan(await api<Plan>('/plans/preview'));setView('Allocation')}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function previewRepair(){
    setBusy(true);setError('');setNotice('');
    try{setRepair(await api<Repair>('/plans/repair'))}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  function submitForm(e:React.FormEvent<HTMLFormElement>,name:string,shape:(f:FormData)=>CommandBody){
    e.preventDefault();void command(name,shape(new FormData(e.currentTarget)));
  }
  if(!authReady)return <main className="loading-page"><Logo/><p>Getting things ready…</p></main>;
  if(!enabled)return <Auth onAuthenticated={setSession}/>;
  if(account?.active===false)return <main className="pending-page"><Logo/><section className="panel"><span className="eyebrow">YOUR NEXT STEP</span><h1>Thanks for joining, {account.displayName.split(' ')[0]}.</h1><p>Your email is verified. A coordinator will review your {account.role.toLowerCase()} membership before you can access campaign operations.</p><div className="pending-status"><span/> Membership review pending</div><button className="primary" disabled={load} onClick={refresh}>Check approval status</button><button className="text-button" onClick={signOut}>Sign out</button></section></main>;
  const member=data?.member;
  const isLive=data?.campaign.mode==='LIVE';
  const centerName=(id:string)=>data?.centers.find(c=>c.id===id)?.name||'Collection point not linked';
  const shelterName=(id:string)=>data?.shelters.find(c=>c.id===id)?.name||'Shelter not linked';
  const assignedShelter=!!data?.shelters.some(s=>s.id===member?.shelterId);

  const tabs=member?.role==='COORDINATOR'?['Overview','Inventory','Allocation','Deliveries','Activity','Setup','Workflow','Messages','Account']:['Overview','Workflow','Messages','Account'];
  const mobileTabs=member?.role==='COORDINATOR'?['Overview','Inventory','Deliveries','Messages','Account']:['Overview','Messages','Account'];
  const taskAction=(t:Task)=>{
    if(!member)return null;
    if(member.role==='VOLUNTEER'&&t.status==='OPEN')return <button className="secondary" disabled={busy} onClick={()=>{if(window.confirm('Confirm you can carry '+t.quantity+' '+label(t.sku)+' items.'))void command('claim',{id:t.id,canCarry:true})}}>Claim task</button>;
    if(member.role==='VOLUNTEER'&&t.volunteerSub===member.sub&&t.status==='CLAIMED')return <button className="secondary" disabled={busy} onClick={()=>command('release',{id:t.id})}>Release</button>;
    if(member.role==='VOLUNTEER'&&t.volunteerSub===member.sub&&t.status==='PICKED_UP')return <button className="primary small" disabled={busy} onClick={()=>command('arrive',{id:t.id})}>Mark arrived</button>;
    if(member.role==='COORDINATOR'&&t.status==='CLAIMED')return <button className="primary small" disabled={busy} onClick={()=>{if(window.confirm('Verify physical pickup of exactly '+t.quantity+' items?'))void command('pickup',{id:t.id,confirmedQty:t.quantity})}}>Verify pickup</button>;
    if(member.role==='SHELTER'&&t.status==='ARRIVED')return <button className="primary small" disabled={busy} onClick={()=>{if(window.confirm('Confirm receipt of exactly '+t.quantity+' items?'))void command('confirm',{id:t.id,confirmedQty:t.quantity})}}>Confirm receipt</button>;
    return null;
  };
  const TaskList=()=> <div className="tasks">{data!.tasks.length===0?<Empty>No delivery tasks yet.</Empty>:data!.tasks.map(t=><div className="task" key={t.id}><div className="task-line"><Badge value={t.status}/><span className="subtle">#{t.id.slice(0,6).toUpperCase()}</span></div><h3>{t.quantity} {label(t.sku)} items</h3><p>{centerName(t.centerId)} <span aria-hidden="true">→</span> {shelterName(t.shelterId)}</p>{t.status==='CLAIMED'&&t.claimExpiresAt&&<p className="subtle">Claim expires {new Date(t.claimExpiresAt*1000).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}<details className="handover-details"><summary>Handover addresses</summary><p><strong>Collect:</strong> {data!.centers.find(c=>c.id===t.centerId)?.address||'Ask the coordinator for the checked address.'}</p><p><strong>Deliver:</strong> {data!.shelters.find(s=>s.id===t.shelterId)?.address||'Ask the coordinator for the checked address.'}</p></details>{taskAction(t)}</div>)}</div>;
  const RequirementList=()=> <div className="table-wrap"><table><thead><tr><th>Shelter</th><th>Item</th><th>Priority</th><th>Need</th><th>Reserved</th><th>Unallocated</th><th>Status</th></tr></thead><tbody>{data!.requirements.map(r=><tr key={r.id}><td data-label="Shelter">{shelterName(r.shelterId)}</td><td data-label="Item">{label(r.sku)}</td><td data-label="Priority"><Badge value={r.priority}/></td><td data-label="Remaining need">{r.need}</td><td data-label="Committed">{r.committed}</td><td data-label="Unallocated">{r.allocatable}</td><td data-label="Status">{r.overcommit?<span className="danger-text">{r.overcommit} excess</span>:r.need===0?'Fulfilled':'Active'}</td></tr>)}</tbody></table>{!data!.requirements.length&&<Empty>No requests.</Empty>}</div>;
  const PledgeList=()=> <div className="table-wrap"><table><thead><tr><th>Center</th><th>Item</th><th>Pledged</th><th>Accepted</th><th>Status</th></tr></thead><tbody>{data!.pledges.map(p=><tr key={p.id}><td data-label="Center">{centerName(p.centerId)}</td><td data-label="Item">{label(p.sku)}</td><td data-label="Pledged">{p.pledged}</td><td data-label="Accepted">{p.accepted}</td><td data-label="Status"><Badge value={p.status}/></td></tr>)}</tbody></table>{!data!.pledges.length&&<Empty>No donor pledges yet.</Empty>}</div>;
  const StockTable=()=> <div className="table-wrap"><table><thead><tr><th>Center / SKU</th><th>Received</th><th>Available</th><th>Reserved</th><th>In transit</th><th>Delivered</th></tr></thead><tbody>{data!.stock.map(s=><tr key={s.id}><td data-label="Collection point"><strong>{centerName(s.centerId)}</strong><div className="subtle">{label(s.sku)}</div></td><td data-label="Received">{s.received}</td><td data-label="Available" className="emphasis">{s.available}</td><td data-label="Reserved">{s.reserved}</td><td data-label="In transit">{s.inTransit}</td><td data-label="Delivered">{s.delivered}</td></tr>)}</tbody></table></div>;
  return <div className="app">
    <aside><Logo/><div className="workspace"><small>Campaign</small><strong>{data?.campaign.name||'Winter relief'}</strong><span>{isLive?'Live campaign':'Practice data'}</span></div><nav>{tabs.map(t=><button key={t} className={view===t?'selected':''} aria-current={view===t?'page':undefined} onClick={()=>{setView(t);window.scrollTo({top:0,behavior:'smooth'})}}><NavIcon name={t}/><span>{t}</span>{t==='Messages'&&!!data?.unreadMessages&&<b className="nav-count">{data.unreadMessages}</b>}</button>)}</nav><div className="sidebar-footer"><div className="avatar">{(member?.displayName||'W').slice(0,1)}</div><div><strong>{member?.displayName||'WinterAid'}</strong><small>{member?label(member.role):'Loading'}</small></div></div></aside>
    <div className="main">
      <header><div><span className="mobile-header-logo"><Logo/></span><strong className="desktop-wordmark">WinterAid</strong><span className="header-divider">/</span><span>{view}</span></div><div className="header-actions">{local?<label className="role-switch"><span>Demo role</span><select aria-label="Demo role" disabled={busy} value={actor} onChange={e=>setActor(e.target.value)}>{roles.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>:<button className="secondary" onClick={signOut}>Sign out</button>}<button className="refresh" aria-label="Refresh data" disabled={load||busy} onClick={refresh}>↻</button></div></header>
      <main className="content">
        <div className="page-heading"><div><div className="context"><span className="context-dot"/>{local?'Local practice · sample data':isLive?(data?.campaign.name||'Live relief campaign'):'Practice campaign · sample data'}</div><h1>{view==='Messages'?'A conversation helps.':view==='Account'?'Your account':view==='Setup'?'Campaign setup':view==='Workflow'?'How WinterAid works':member?.role==='COORDINATOR'?(view==='Overview'?'Relief operations':view):member?.role==='DONOR'?'Your donations':member?.role==='SHELTER'?'Shelter requirements':'Delivery tasks'}</h1><p>{view==='Messages'?'Stay in touch with your campaign contacts.':view==='Account'?'Your membership, notifications and campaign tools.':view==='Setup'?'Build the campaign with locations and distances you have checked.':view==='Workflow'?'Follow each handover, from pledge to confirmed receipt.':member?.role==='COORDINATOR'?'Track verified supplies, allocate resources and resolve delivery issues.':member?.role==='DONOR'?'Pledge winter essentials and track verified intake.':member?.role==='SHELTER'?'Report needs and confirm incoming deliveries.':'Claim available delivery tasks and track handovers.'}</p></div>{member?.role==='COORDINATOR'&&!['Messages','Account','Setup','Workflow'].includes(view)&&<button className="primary" disabled={busy||!data} onClick={preview}>Run allocation <span>→</span></button>}</div>
        {error&&<div className="alert" role="alert">{error}<button aria-label="Dismiss error" onClick={()=>setError('')}>×</button></div>}
        {notice&&<div className="notice" role="status">{notice}<button aria-label="Dismiss notification" onClick={()=>setNotice('')}>×</button></div>}
        {!data?<div className="panel"><Empty>{load?'Loading campaign…':'Could not load the campaign. Start the local API or verify cloud configuration.'}</Empty></div>:<>
          {member?.role==='COORDINATOR'&&<>
            {view==='Overview'&&<>
              {(!data.centers.length||!data.shelters.length)&&<Section title="Build your real campaign" detail="Start with checked collection points and shelters. Stock and delivery totals will stay at zero until you record real handovers." action={<button className="primary" onClick={()=>setView('Setup')}>Open campaign setup</button>}/>}
              <div className="metrics">{([['Verified inventory','received'],['Available','available'],['Reserved','reserved'],['In transit','inTransit'],['Confirmed delivered','delivered']] as const).map(([title,key])=><div className="metric" key={key}><span>{title}</span><strong>{nfmt(total(data.stock,key))}</strong><small>Items</small></div>)}</div>
              <div className="two-cols"><Section title="Supply by collection point" detail="Verified stock and current custody"><StockTable/></Section><Section title="Operations" detail={'Campaign revision '+data.campaign.revision}><div className="ops-stats"><div><strong>{data.requirements.reduce((a,r)=>a+r.allocatable,0)}</strong><span>Unallocated need</span></div><div><strong>{data.tasks.filter(t=>t.status==='OPEN').length}</strong><span>Open deliveries</span></div><div><strong>{data.requirements.filter(r=>r.overcommit>0).length}</strong><span>Requirements to review</span></div></div><button className="secondary full" onClick={()=>setView('Allocation')}>View allocation workspace →</button></Section></div>
              <Section title="Shelter needs" detail="Demand remaining after confirmed deliveries and external receipts"><RequirementList/></Section>
              {data.requirements.some(r=>r.overcommit>0)&&<Section title="Disruptions requiring review" detail="Review excess uncollected commitments. Items in transit require separate coordinator resolution." action={<button className="secondary" disabled={busy} onClick={previewRepair}>Review repair</button>}>{data.requirements.filter(r=>r.overcommit>0).map(r=><div className="disruption" key={r.id}><strong>{shelterName(r.shelterId)}</strong><span>{r.overcommit} excess committed items; coordinator review required</span></div>)}</Section>}
            </>}
            {repair&&<Section title="Review delivery repair" detail="Released stock returns to its collection center. Changed tasks require a fresh volunteer claim; unchanged tasks keep their assignments.">
              {repair.releases.map(r=><div className="disruption" key={r.taskId}><strong>Task #{r.taskId.slice(0,6).toUpperCase()} · {shelterName(r.shelterId)}</strong><span>Release {r.quantity}; {r.remaining ? `retain ${r.remaining} as open work` : 'cancel uncollected task'}</span></div>)}
              {repair.holds.map(h=><div className="alert" key={h.requirementId}>{shelterName(h.shelterId)}: {h.quantity} excess items already in transit. Custody is retained; coordinator resolution required.</div>)}
              {!repair.releases.length&&<Empty>No excess uncollected stock can be released.</Empty>}
              <div className="approve"><span>Snapshot revision {repair.revision}</span><button className="primary" disabled={busy||!repair.releases.length||repair.revision!==data.campaign.revision} onClick={()=>command('repair',{revision:repair.revision,digest:repair.digest})}>Approve repair</button></div>
            </Section>}
            {view==='Inventory'&&<><Section title="Collection center inventory"><StockTable/>{!data.stock.length&&<Empty>No physical stock recorded. Receive a donor handover to add accepted goods.</Empty>}</Section><Section title="Donation intake" detail="Only accepted physical stock becomes available."><PledgeList/>{data.pledges.filter(p=>p.status==='PLEDGED').map(p=><form className="inline-form" key={p.id} onSubmit={e=>submitForm(e,'receive',f=>({id:p.id,accepted:Number(f.get('accepted')),rejected:Number(f.get('rejected'))}))}><strong>{p.pledged} {label(p.sku)} · {centerName(p.centerId)}</strong><label>Accepted<input name="accepted" type="number" defaultValue={p.pledged} min="0" max={p.pledged} required /></label><label>Rejected<input name="rejected" type="number" defaultValue="0" min="0" max={p.pledged} required/></label><button className="primary" disabled={busy}>Verify receipt</button></form>)}</Section></>}
            {view==='Allocation'&&<><Section title="Global allocation" detail="Compare the nearest-center baseline with the integer-flow allocation. Uses road distances checked and entered by the coordinator. Missing connections are excluded." action={<button className="secondary" disabled={busy} onClick={preview}>Generate plan</button>}>{!plan?<Empty>Generate a plan to compare coverage and review proposed deliveries.</Empty>:<><div className="comparison">{[['Nearest-center baseline',plan.baseline],['WinterAid optimizer',plan.optimized]].map(([title,r])=>{const result=r as Result;return <div className={'comparison-card '+(title==='WinterAid optimizer'?'optimal':'')} key={String(title)}><h3>{String(title)}</h3><strong>{result.allocated} / {result.allocated+result.unmet}</strong><p>Units allocated</p><div className="bar"><div style={{width:(100*result.allocated/Math.max(1,result.allocated+result.unmet))+'%'}}/></div><p>{result.unmet} unmet · {nfmt(result.unitMeters)} unit-metres</p></div>})}</div><div className="table-wrap"><table><thead><tr><th>Origin</th><th>Destination</th><th>Units</th><th>Road distance</th></tr></thead><tbody>{plan.optimized.allocations.map((a,i)=><tr key={i}><td data-label="Origin">{centerName(a.centerId)}</td><td data-label="Destination">{shelterName(a.shelterId)}</td><td data-label="Items">{a.quantity}</td><td data-label="Road distance">{a.distanceM/1000} km</td></tr>)}</tbody></table></div><div className="approve"><span>Snapshot revision {plan.revision} · review before approval</span><button className="primary" disabled={busy||!plan.optimized.allocated||plan.revision!==data.campaign.revision} onClick={()=>command('approve',{revision:plan.revision,digest:plan.digest})}>Approve plan</button></div></>}</Section><Section title="Requirements"><RequirementList/></Section></>}
            {view==='Deliveries'&&<Section title="Active and completed deliveries" detail="Confirm collection-center pickup only after physical handover."><TaskList/></Section>}
            {view==='Activity'&&<Section title="Audit history" detail="Committed operations in this campaign.">{!data.events.length?<Empty>No committed operations.</Empty>:data.events.map(e=><div key={e.revision} className="event"><span className="event-dot"/><div><strong>{e.summary}</strong><p>{e.actor} · {new Date(e.timestamp).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p></div><small>#{e.revision}</small></div>)}</Section>}
          </>}
          {member?.role==='DONOR'&&view==='Overview'&&<><Section title="Create a pledge" detail="A promise does not count as available inventory.">{!data.centers.length&&<Empty>A coordinator needs to add a real collection point before you can pledge goods.</Empty>}<form className="form-grid" onSubmit={e=>submitForm(e,'pledge',f=>({centerId:String(f.get('centerId')),sku:String(f.get('sku')),qty:Number(f.get('qty'))}))}><label>Collection center<select name="centerId" required><option value="">Choose collection point</option>{data.centers.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Item<select name="sku">{skus.map(s=><option key={s} value={s}>{label(s)}</option>)}</select></label><label>Quantity<input name="qty" type="number" min="1" required placeholder="Actual quantity"/></label><button className="primary" disabled={busy||!data.centers.length}>Submit pledge</button></form></Section><Section title="Your pledges"><PledgeList/></Section></>}
          {member?.role==='SHELTER'&&view==='Overview'&&<><Section title="Request winter supplies">{!assignedShelter&&<Empty>Ask a coordinator to link your account to your real shelter in Campaign setup. Your account has been retained.</Empty>}<form className="form-grid" onSubmit={e=>submitForm(e,'requirement',f=>({sku:String(f.get('sku')),priority:String(f.get('priority')),qty:Number(f.get('qty'))}))}><label>Item<select name="sku">{skus.map(s=><option key={s} value={s}>{label(s)}</option>)}</select></label><label>Priority<select name="priority"><option>NORMAL</option><option>HIGH</option><option>CRITICAL</option></select></label><label>Quantity<input type="number" name="qty" min="1" placeholder="Actual quantity" required/></label><button className="primary" disabled={busy||!assignedShelter}>Submit request</button></form></Section><Section title="Outstanding requirements"><RequirementList/>{data.requirements.filter(r=>r.need>0).map(r=><form key={r.id} className="inline-form" onSubmit={e=>submitForm(e,'external',f=>({id:r.id,qty:Number(f.get('qty'))}))}><strong>Record supplies received elsewhere · {label(r.sku)}</strong><label>Quantity<input type="number" name="qty" min="1" max={r.need} required/></label><button className="secondary" disabled={busy}>Record receipt</button></form>)}</Section><Section title="Incoming deliveries"><TaskList/></Section></>}
          {member?.role==='VOLUNTEER'&&view==='Overview'&&<Section title="Available and assigned tasks" detail="Claim only what you can transport. A coordinator verifies pickup; the shelter confirms receipt."><TaskList/></Section>}
          {view==='Setup'&&member?.role==='COORDINATOR'&&<CampaignSetup data={data} busy={busy} command={command}/>}
          {view==='Workflow'&&<Workflow/>}
          {view==='Messages'&&<Messages sessionKey={token||actor} sub={data.member.sub} api={api} command={command} busy={busy} onUnread={count=>setData(current=>current&&current.unreadMessages!==count?{...current,unreadMessages:count}:current)}/>}
          {view==='Account'&&<>
            <Section title="You’re part of WinterAid" detail="Your campaign membership"><div className="account-identity"><div className="avatar">{member?.displayName.slice(0,1)}</div><div><h3>{member?.displayName}</h3><p>{member?.email||'Privately provisioned campaign account'}</p><Badge value={member?.role||''}/></div></div></Section>
            <Section title="Email notifications" detail="Get a short email when a campaign member sends you a message. Message contents stay inside WinterAid."><div className="preference-row"><div><strong>New message emails</strong><p>{data.emailEnabled?'Choose whether WinterAid emails you about new messages.':'Email notifications are awaiting AWS SES production access. In-app messages work now.'}</p></div><button className={'toggle '+(member?.emailNotifications?'on':'')} role="switch" aria-label="New message email notifications" aria-checked={!!member?.emailNotifications} disabled={busy||!data.emailEnabled} onClick={()=>command('preferences',{emailNotifications:!member?.emailNotifications})}><span/></button></div></Section>
            {member?.role==='COORDINATOR'&&<Section title="Membership requests" detail="Approve volunteers after checking their identity. Assign each shelter to its verified location.">{!data.pendingMembers?.length?<Empty>No memberships waiting for review.</Empty>:data.pendingMembers.map(p=><form className="member-request" key={p.sub} onSubmit={e=>submitForm(e,'approve_member',f=>({sub:p.sub,shelterId:String(f.get('shelterId')||'')}))}><div><strong>{p.displayName}</strong><p>{p.email}</p><Badge value={p.role}/></div>{p.role==='SHELTER'&&<label>Verified shelter<select name="shelterId" required>{data.shelters.filter(s=>s.verified).map(s=><option value={s.id} key={s.id}>{s.name}</option>)}</select></label>}<button className="primary" disabled={busy}>Approve membership</button></form>)}</Section>}
            {member?.role==='COORDINATOR'&&<Section title="Campaign tools"><div className="account-tools"><button className="secondary" onClick={()=>setView('Setup')}>Campaign setup</button><button className="secondary" onClick={preview}>Allocation workspace</button><button className="secondary" onClick={()=>setView('Activity')}>Campaign activity</button></div></Section>}
            <Section title="How the project works" detail="See the complete coordinator, donor, volunteer and shelter workflow."><button className="secondary full" onClick={()=>setView('Workflow')}>View project workflow</button></Section>
            {!local&&<button className="secondary full" onClick={signOut}>Sign out of WinterAid</button>}
          </>}
        </>}
        <footer>WinterAid · A warmer winter, together · {isLive?'Live campaign':'Practice campaign'}</footer>
      </main>
    </div>
    <nav className="mobile-nav" aria-label="Main navigation">{mobileTabs.map(t=><button key={t} className={view===t?'selected':''} aria-current={view===t?'page':undefined} onClick={()=>{setView(t);window.scrollTo({top:0,behavior:'smooth'})}}><span className="mobile-nav-icon"><NavIcon name={t}/>{t==='Messages'&&!!data?.unreadMessages&&<b>{data.unreadMessages}</b>}</span><span>{t==='Overview'?'Home':t}</span></button>)}</nav>
  </div>
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
