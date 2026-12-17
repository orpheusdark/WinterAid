import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './styles.css';
import './appearance.css';
import {ThemeControl,useLaunchScreen} from './Appearance';
import {Auth} from './Authentication';
import {Logo,NavIcon} from './Brand';
import {Donations,DonationCards,PostDonation} from './Donations';
import {Marketplace} from './Marketplace';
import {IncomingDeliveryDialog} from './DeliveryTracking';
import type {IncomingDeliveryAlert} from './DeliveryTracking';
import {Deliveries} from './Deliveries';
import {RoleHome,screenLabels} from './RoleHome';
import {ShelterLocationSetup} from './ShelterLocations';
import {Rewards} from './Rewards';
import {Profile,Support} from './Profile';
import {Campaigns} from './Campaigns';
import type {CampaignDirectory} from './Campaigns';
import type {CommandBody,Category,Pledge,Need,Notice,SupportRequest,Task,Listing,RewardsData,ChatTarget} from './types';
import {Messages} from './Messages';
import {CampaignSetup} from './CampaignSetup';
import {clearSession,restoreSession,renewSession,cognito} from './auth';
import type {Session} from './auth';

type Member = {sub:string;role:'COORDINATOR'|'DONOR'|'SHELTER'|'VOLUNTEER';displayName:string;active?:boolean;email?:string;emailNotifications?:boolean;shelterId?:string;preferredShelterId?:string;mapsEnabled?:boolean};
type Stock = {id:string;centerId:string;sku:string;received:number;available:number;reserved:number;inTransit:number;delivered:number;lostOrDamaged:number};
type Requirement = {id:string;shelterId:string;sku:string;target:number;priority:string;received:number;externalReceived:number;committed:number;need:number;allocatable:number;overcommit:number};
type Location = {id:string;name:string;address?:string;verified:boolean;latitudeE6?:number;longitudeE6?:number;coordinatesVerified?:boolean};
type RoadRoute = {centerId:string;shelterId:string;distanceM:number;source:string};
type Event = {action:string;actor:string;timestamp:number;summary:string;revision:number};
type Overview = {incomingDeliveryAlerts?:IncomingDeliveryAlert[];mapsEnabled:boolean;listings:Listing[];rewards:RewardsData;profile:Member&{photoUrl?:string;phoneNumber?:string;stats:{donatedItemsDelivered:number;completedDeliveries:number;badge:string}};categories:Category[];globalRequirements:Need[];notices:Notice[];supportRequests:SupportRequest[];photosEnabled:boolean;member:Member;campaign:{revision:number;mode:string;name?:string;coverUrl?:string;radiusM:number;claimTtlSec:number};stock:Stock[];requirements:Requirement[];pledges:Pledge[];tasks:Task[];centers:Location[];shelters:Location[];events:Event[];pendingMembers:Member[];shelterMembers:Member[];routes:RoadRoute[];unreadMessages:number;unreadAnnouncements?:number;emailEnabled:boolean};
type Allocation = {stockId:string;requirementId:string;centerId:string;shelterId:string;sku:string;quantity:number;distanceM:number};
type Result = {allocated:number;unmet:number;unitMeters:number;allocations:Allocation[]};
type Plan = {revision:number;digest:string;routeSource:string;baseline:Result;optimized:Result};
type Repair = {revision:number;digest:string;releases:{taskId:string;shelterId:string;quantity:number;remaining:number;previousStatus:string}[];holds:{requirementId:string;shelterId:string;quantity:number;reason:string}[]};
const local = import.meta.env.VITE_MODE !== 'cloud' && import.meta.env.DEV;
const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/,'');
const defaultCampaign = import.meta.env.VITE_CAMPAIGN_ID || 'winter-demo';
const roles = [
  ['demo-coordinator','Coordinator'],['demo-donor','Donor'],
  ['demo-shelter-x','Shelter X'],['demo-shelter-y','Shelter Y'],['demo-shelter-z','Shelter Z'],
  ['demo-volunteer-one','Volunteer 1'],['demo-volunteer-two','Volunteer 2']
];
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
  const [campaign,setCampaign]=useState(defaultCampaign);
  const [directory,setDirectory]=useState<CampaignDirectory|null>(null);
  const route='/v1/campaigns/'+encodeURIComponent(campaign);
  const selectedCampaign=useRef(campaign);selectedCampaign.current=campaign;
  const [actor,setActor]=useState('demo-coordinator');
  const [session,setSession]=useState<Session|null>(null);
  const [authReady,setAuthReady]=useState(local);
  useLaunchScreen(authReady);
  const [account,setAccount]=useState<Member|null>(null);
  const token=session?.accessToken||'';
  const [data,setData]=useState<Overview|null>(null);
  const [plan,setPlan]=useState<Plan|null>(null);
  const [repair,setRepair]=useState<Repair|null>(null);
  const [view,setView]=useState('Overview');
  const [trackingId,setTrackingId]=useState<string|null>(null);
  const [handledDeliveryAlerts,setHandledDeliveryAlerts]=useState<string[]>([]);
  const [announcementFocus,setAnnouncementFocus]=useState(false);
  useEffect(()=>{if(view!=='Messages')setAnnouncementFocus(false)},[view]);
  useEffect(()=>{window.scrollTo({top:0});if(view!=='Deliveries'&&view!=='Overview')setTrackingId(null)},[view]);
  const [postDraft,setPostDraft]=useState<{seed?:Partial<Pledge>;editing:boolean;key:string}>({editing:false,key:'initial'});
  const [chatTarget,setChatTarget]=useState<ChatTarget|undefined>();
  const [questionListingId,setQuestionListingId]=useState<string|undefined>();
  const [preferCoordinator,setPreferCoordinator]=useState(false);
  function startPost(seed?:Partial<Pledge>,editing=false){setPostDraft({seed,editing,key:crypto.randomUUID()});setView('Post')}
  function openChat(target:ChatTarget){setPreferCoordinator(false);setChatTarget(target);setQuestionListingId(undefined);setView('Messages')}
  function askAbout(id:string){if(data?.member.role==='COORDINATOR'||data?.pledges.some(p=>p.id===id)){openChat({kind:'DONATION',entityId:id});return}setPreferCoordinator(true);setChatTarget(undefined);setQuestionListingId(id);setView('Messages')}
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [operationFeedback,setOperationFeedback]=useState('');
  useEffect(()=>{if(!operationFeedback)return;const timer=window.setTimeout(()=>setOperationFeedback(''),4200);return()=>clearTimeout(timer)},[operationFeedback]);
  const [load,setLoad]=useState(false);
  const pending=useRef<{signature:string;key:string}|null>(null);
  const generation=useRef(0);
  const authentication=useRef(token||actor);authentication.current=token||actor;
  const enabled=local||!!token;
  let selectionKey='winteraid.campaign.'+actor;
  if(token){try{selectionKey='winteraid.campaign.'+JSON.parse(atob(token.split('.')[1].replaceAll('-','+').replaceAll('_','/'))).sub}catch{}}

  useEffect(()=>{if(!local)void restoreSession().then(value=>{setSession(value);setAuthReady(true)})},[]);
  useEffect(()=>{if(!session)return;const timer=setTimeout(()=>{void renewSession(session).then(setSession).catch(()=>{clearSession();setSession(null)})},Math.max(1000,session.expiresAt-Date.now()-60000));return()=>clearTimeout(timer)},[session]);
  function signOut(){if(session?.refreshToken)void cognito('RevokeToken',{Token:session.refreshToken}).catch(()=>{});clearSession();setSession(null)}

  async function api<T>(path:string,method='GET',body?:CommandBody,key?:string):Promise<T>{
    if(authentication.current!==(token||actor))throw new Error('Your session changed. Please retry.');
    const headers:Record<string,string>={'Content-Type':'application/json'};
    if(local)headers['X-Demo-Actor']=actor;else headers.Authorization='Bearer '+token;
    if(key)headers['Idempotency-Key']=key;
    const response=await fetch(base+(path.startsWith('/v1/')?path:route+path),{method,headers,...(body?{body:JSON.stringify(body)}:{})});
    const json=await response.json().catch(()=>({ok:false,error:{message:'API response could not be read'}}));
    if(!response.ok||!json.ok)throw new ApiFailure(response.status,json.error?.message||'Request failed');
    return json.data;
  }
  async function loadDirectory(){const next=await api<CampaignDirectory>('/v1/campaigns');if(authentication.current===(token||actor))setDirectory(next)}
  useEffect(()=>{let active=true;setDirectory(null);if(enabled)void api<CampaignDirectory>('/v1/campaigns').then(next=>{if(active)setDirectory(next)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[actor,token]);
  useEffect(()=>{setCampaign(sessionStorage.getItem(selectionKey)||defaultCampaign)},[selectionKey]);
  function selectCampaign(id:string){if(busy)return;sessionStorage.setItem(selectionKey,id);if(id===campaign){setView('Overview');void refresh();return;}generation.current++;setTrackingId(null);setHandledDeliveryAlerts([]);setData(null);setAccount(null);setPlan(null);setRepair(null);pending.current=null;setView('Overview');setError('');setNotice('');setCampaign(id)}
  async function joinedCampaign(id:string){await loadDirectory();if(id===campaign){setView('Overview');await refresh()}else selectCampaign(id)}
  async function refresh(){
    const gen=++generation.current;setLoad(true);
    try{const own=await api<Member>('/account');if(gen!==generation.current)return;setAccount(own);if(own.active===false){setData(null);return}const next=await api<Overview>('/overview');if(gen===generation.current)setData(next)}
    catch(e){if(gen===generation.current){if(e instanceof ApiFailure&&e.status===404){setData(null);setAccount(null);setView('Campaigns')}else setError((e as Error).message)}}
    finally{if(gen===generation.current)setLoad(false)}
  }
  useEffect(()=>{
    setData(null);setAccount(null);setPlan(null);setRepair(null);setView('Overview');setError('');setNotice('');setChatTarget(undefined);setQuestionListingId(undefined);pending.current=null;
    if(enabled)void refresh();else generation.current++;
    return()=>{generation.current++};
  },[actor,selectionKey,campaign]);
  useEffect(()=>{if(token)void refresh()},[token]);
  async function command(name:string,body:CommandBody){
    if(busy||selectedCampaign.current!==campaign)return;
    setBusy(true);setError('');setNotice('');
    const signature=JSON.stringify([campaign,actor,name,body]);
    const key=pending.current?.signature===signature?pending.current.key:crypto.randomUUID();
    pending.current={signature,key};
    try{
      const result=await api<{message:string;verified?:boolean}>('/commands/'+name,'POST',body,key);
      if(authentication.current!==(token||actor)||selectedCampaign.current!==campaign)return false;
      pending.current=null;if(['approve','receive','pickup','confirm','arrive','claim'].includes(name))setOperationFeedback(result.message);else if(name!=='read_delivery_alert'&&name!=='pledge'&&name!=='edit_pledge')setNotice(result.message);setPlan(null);setRepair(null);await refresh();if(result.verified===false){setError(result.message);setNotice('');return false}return true;
    }catch(e){
      if(e instanceof ApiFailure&&e.status<500&&e.status!==429)pending.current=null;
      setError((e as Error).message);await refresh();return false;
    }finally{setBusy(false)}
  }
  function openSupportChat(){setChatTarget(undefined);setQuestionListingId(undefined);setPreferCoordinator(true);setView('Messages')}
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
  useEffect(()=>{
    if(!enabled||busy)return;
    const check=()=>{if(document.visibilityState==='visible')void refresh()};
    const timer=setInterval(check,data?.member.role==='SHELTER'?15000:30000);
    document.addEventListener('visibilitychange',check);
    return()=>{clearInterval(timer);document.removeEventListener('visibilitychange',check)};
  },[enabled,actor,token,busy,campaign,data?.member.role]);
  if(!authReady)return <main className="loading-page"><Logo/><p>Getting things ready…</p></main>;
  if(!enabled)return <Auth onAuthenticated={setSession}/>;
  const member=data?.member;
  const itemName=(id:string)=>data?.categories.find(c=>c.id===id)?.name||label(id);
  const isLive=data?.campaign.mode==='LIVE';
  const centerName=(id:string)=>data?.centers.find(c=>c.id===id)?.name||'Collection point not linked';
  const shelterName=(id:string)=>data?.shelters.find(c=>c.id===id)?.name||'Shelter not linked';
  const assignedShelter=!!data?.shelters.some(s=>s.id===member?.shelterId);

  const role=member?.role;
  const tabs=role==='COORDINATOR'?['Overview','Inventory','Deliveries','Messages','Profile']:role==='DONOR'?['Overview','My donations','Post','Messages','Profile']:role==='SHELTER'?['Overview','Requests','Deliveries','Messages','Profile']:['Overview','Messages','Profile'];
  const intakeCount=data?.pledges.filter(p=>p.status==='PLEDGED').length||0;
  const pickupCount=data?.tasks.filter(t=>t.status==='CLAIMED').length||0;
  const arrivalCount=data?.tasks.filter(t=>t.status==='ARRIVED').length||0;
  const nextShelterDelivery=role==='SHELTER'&&(['ARRIVED','PICKED_UP','CLAIMED','OPEN'].map(status=>data?.tasks.find(task=>task.status===status)).find(Boolean));
  const coordinatorActions=[
    {label:'Receive donations',detail:'Count goods that arrived at the collection point',target:'Inventory',count:intakeCount},
    {label:'Review deliveries',detail:pickupCount?'Volunteer pickups are waiting for confirmation':'Check assigned volunteers and handovers',target:'Deliveries',count:pickupCount},
    {label:'Plan deliveries',detail:'Match accepted stock to shelter requests',target:'Allocation'},
    {label:'Review members',detail:'Check new volunteers and shelter representatives',target:'Members',count:data?.pendingMembers.length},
  ];
  if(!intakeCount&&pickupCount)coordinatorActions.unshift(coordinatorActions.splice(1,1)[0]);
  if(data&&(!data.centers.length||!data.shelters.length))coordinatorActions.unshift({label:'Set up your campaign',detail:!data.centers.length?'Add the campaign’s collection center':'Add a shelter to receive donations',target:'Setup'});
  const announcementCount=data?.unreadAnnouncements??0;
  const inboxCount=(data?.unreadMessages??0)+announcementCount;
  const deliveryAlert=role==='SHELTER'&&!trackingId?data?.incomingDeliveryAlerts?.find(alert=>!handledDeliveryAlerts.includes(alert.taskId)):undefined;
  async function handleDeliveryAlert(alert:IncomingDeliveryAlert,track:boolean){
    if(busy)return;
    setHandledDeliveryAlerts(current=>[...current,alert.taskId]);
    if(track){setTrackingId(alert.taskId);setView('Deliveries')}
    if(!await command('read_delivery_alert',{id:alert.taskId}))setHandledDeliveryAlerts(current=>current.filter(id=>id!==alert.taskId));
  }
  const taskList=data&&<Deliveries key={campaign} tasks={data.tasks} centers={data.centers} shelters={data.shelters} categories={data.categories} member={data.member} busy={busy} command={command} onChat={openChat} api={api} mapsEnabled={data.mapsEnabled} trackingId={trackingId} onTrackingOpened={setTrackingId} onTrackingClosed={()=>setTrackingId(null)}/>;
  const RequirementList=()=> <div className="table-wrap"><table><thead><tr><th>Shelter</th><th>Item</th><th>Priority</th><th>Need</th><th>Reserved</th><th>Unallocated</th><th>Status</th></tr></thead><tbody>{data!.requirements.map(r=><tr key={r.id}><td data-label="Shelter">{shelterName(r.shelterId)}</td><td data-label="Item">{itemName(r.sku)}</td><td data-label="Priority"><Badge value={r.priority}/></td><td data-label="Remaining need">{r.need}</td><td data-label="Committed">{r.committed}</td><td data-label="Unallocated">{r.allocatable}</td><td data-label="Status">{r.overcommit?<span className="danger-text">{r.overcommit} excess</span>:r.need===0?'Fulfilled':'Active'}</td></tr>)}</tbody></table>{!data!.requirements.length&&<Empty>No requests.</Empty>}</div>;
  const pledgeList=data&&<DonationCards pledges={data.pledges} categories={data.categories} centers={data.centers} onChat={openChat}/>;
  const StockTable=()=> <div className="table-wrap"><table><thead><tr><th>Center / SKU</th><th>Received</th><th>Available</th><th>Reserved</th><th>In transit</th><th>Delivered</th></tr></thead><tbody>{data!.stock.map(s=><tr key={s.id}><td data-label="Collection point"><strong>{centerName(s.centerId)}</strong><div className="subtle">{itemName(s.sku)}</div></td><td data-label="Received">{s.received}</td><td data-label="Available" className="emphasis">{s.available}</td><td data-label="Reserved">{s.reserved}</td><td data-label="In transit">{s.inTransit}</td><td data-label="Delivered">{s.delivered}</td></tr>)}</tbody></table></div>;
  return <div className="app">
    <aside><Logo/><div className="workspace"><small>Campaign</small><strong>{data?.campaign.name||'Winter relief'}</strong><span>{isLive?'Live campaign':data?'Practice data':'Choose a campaign'}</span></div><nav aria-label="Main navigation">{tabs.map(t=><button key={t} className={view===t?'selected':''} aria-current={view===t?'page':undefined} onClick={()=>{setView(t);window.scrollTo({top:0,behavior:'smooth'})}}><NavIcon name={t}/><span>{screenLabels[t]}</span>{t==='Messages'&&inboxCount>0&&<b className="nav-count">{inboxCount}</b>}</button>)}</nav><div className="sidebar-footer"><div className="avatar">{(member?.displayName||'W').slice(0,1)}</div><div><strong>{member?.displayName||'WinterAid'}</strong><small>{member?label(member.role):'Loading'}</small></div></div></aside>
    <div className="main">
      <header><div><span className="mobile-header-logo"><Logo/></span><strong className="desktop-wordmark">WinterAid</strong><span className="header-divider">/</span><span>{screenLabels[view]||view}</span></div><div className="header-actions">{local?<label className="role-switch"><span>Demo role</span><select aria-label="Demo role" disabled={busy} value={actor} onChange={e=>setActor(e.target.value)}>{roles.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>:null}<button className="refresh" aria-label="Refresh data" disabled={load||busy} onClick={refresh}>↻</button></div></header>
      <main className="content">
        <div className="campaign-switcher"><label>Current campaign<select value={campaign} disabled={busy||load} onChange={e=>selectCampaign(e.target.value)}>{(directory?.campaigns||[{id:campaign,name:data?.campaign.name||'Loading campaign…'}]).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label><button className="secondary" disabled={busy} onClick={()=>{setView('Campaigns');void loadDirectory().catch(e=>setError(e.message))}}>Browse campaigns</button></div>
        {announcementCount>0&&view!=='Messages'&&<button className="announcement-alert" type="button" onClick={()=>{setAnnouncementFocus(true);setView('Messages')}}><span aria-hidden="true">✦</span><strong>{announcementCount} unread campaign {announcementCount===1?'announcement':'announcements'}</strong><span>View updates ›</span></button>}
        <div key={view} className="screen-motion">
        {view!=='Discover'&&!(role==='DONOR'&&view==='Overview')&&<div className="page-heading"><h1>{view==='Overview'?(role==='VOLUNTEER'?'Deliveries':role==='SHELTER'?'Shelter home':role==='COORDINATOR'?'Campaign home':'WinterAid'):screenLabels[view]||view}</h1></div>}
        {error&&<div className="alert" role="alert">{error}<button aria-label="Dismiss error" onClick={()=>setError('')}>×</button></div>}
        {notice&&<div className="notice" role="status">{notice}<button aria-label="Dismiss notification" onClick={()=>setNotice('')}>×</button></div>}
        {view==='Campaigns'?<Campaigns directory={directory} selected={campaign} busy={busy} api={api} onJoined={joinedCampaign} onSelect={selectCampaign} reload={loadDirectory}/>:!data?<div className="panel">{account?.active===false?<><h2>Membership review pending</h2><p>A coordinator for this campaign must approve your {account.role.toLowerCase()} membership. You can browse and participate in other campaigns while you wait.</p><button className="secondary" disabled={load} onClick={refresh}>Check approval status</button>{account.role==='SHELTER'&&<ShelterLocationSetup api={api} command={command} busy={busy} mapsEnabled={account.mapsEnabled===true} pending/>}</>:<Empty>{load?'Loading campaign…':'Choose a campaign to join or refresh to try again.'}</Empty>}</div>:<>
          {view==='Overview'&&member?.role!=='DONOR'&&data.notices.some(n=>n.kind==='DELIVERY_UPDATE')&&<details className="panel delivery-update-fold"><summary>Recent delivery updates</summary><div className="delivery-updates">{data.notices.filter(n=>n.kind==='DELIVERY_UPDATE').slice(0,5).map(n=><article key={n.id}><p>{n.text}</p><small>{new Date(n.createdAt).toLocaleString()}</small></article>)}</div></details>}
          {member?.role==='COORDINATOR'&&<>
            {view==='Overview'&&<>
              <RoleHome title="What needs attention" detail="Review incoming goods, plan deliveries and confirm handovers." actions={coordinatorActions} navigate={setView}/>
              <details className="panel compact-details"><summary>Campaign totals and shelter needs</summary><div className="metrics">{([['Available','available'],['Reserved','reserved'],['In transit','inTransit'],['Delivered','delivered']] as const).map(([title,key])=><div className="metric" key={key}><span>{title}</span><strong>{nfmt(total(data.stock,key))}</strong></div>)}</div><RequirementList/></details>
              {data.requirements.some(r=>r.overcommit>0)&&<Section title="Disruptions requiring review" detail="Review excess uncollected commitments. Items in transit require separate coordinator resolution." action={<button className="secondary" disabled={busy} onClick={previewRepair}>Review repair</button>}>{data.requirements.filter(r=>r.overcommit>0).map(r=><div className="disruption" key={r.id}><strong>{shelterName(r.shelterId)}</strong><span>{r.overcommit} excess committed items; coordinator review required</span></div>)}</Section>}
            </>}
            {repair&&<Section title="Review delivery repair" detail="Released stock returns to its collection center. Changed tasks require a fresh volunteer claim; unchanged tasks keep their assignments.">
              {repair.releases.map(r=><div className="disruption" key={r.taskId}><strong>Task #{r.taskId.slice(0,6).toUpperCase()} · {shelterName(r.shelterId)}</strong><span>Release {r.quantity}; {r.remaining ? `retain ${r.remaining} as open work` : 'cancel uncollected task'}</span></div>)}
              {repair.holds.map(h=><div className="alert" key={h.requirementId}>{shelterName(h.shelterId)}: {h.quantity} excess items already in transit. Custody is retained; coordinator resolution required.</div>)}
              {!repair.releases.length&&<Empty>No excess uncollected stock can be released.</Empty>}
              <div className="approve"><span>Snapshot revision {repair.revision}</span><button className="primary" disabled={busy||!repair.releases.length||repair.revision!==data.campaign.revision} onClick={()=>command('repair',{revision:repair.revision,digest:repair.digest})}>Approve repair</button></div>
            </Section>}
            {view==='Inventory'&&<><Section title="Donation intake" detail="Inspect and count goods. Label accepted batches with the donation ID shown below; hand over the batches listed on each task.">{!intakeCount&&<Empty>No donations waiting for intake.</Empty>}{data.pledges.filter(p=>p.status==='PLEDGED').map(p=><form className="inline-form" key={p.id} onSubmit={e=>submitForm(e,'receive',f=>({id:p.id,accepted:Number(f.get('accepted')),rejected:Number(f.get('rejected'))}))}><strong>{p.title||itemName(p.sku)} · #{p.id} · {p.pledged} {itemName(p.sku)} · {centerName(p.centerId)}</strong><label>Accepted<input name="accepted" type="number" placeholder="Count received" min="0" max={p.pledged} required /></label><label>Rejected<input name="rejected" type="number" defaultValue="0" min="0" max={p.pledged} required/></label><button className="primary" disabled={busy}>Verify receipt</button></form>)}</Section><details className="panel compact-details"><summary>Stock at collection points</summary><StockTable/></details><details className="panel compact-details"><summary>All donation records</summary>{pledgeList}</details></>}
            {view==='Allocation'&&<><Section title="Global allocation" detail="Compare the nearest-center baseline with the integer-flow allocation. Uses road distances checked and entered by the coordinator. Missing connections are excluded." action={<button className="secondary" disabled={busy} onClick={preview}>Generate plan</button>}>{!plan?<Empty>Generate a plan to compare coverage and review proposed deliveries.</Empty>:<><div className="comparison">{[['Nearest-center baseline',plan.baseline],['WinterAid optimizer',plan.optimized]].map(([title,r])=>{const result=r as Result;return <div className={'comparison-card '+(title==='WinterAid optimizer'?'optimal':'')} key={String(title)}><h3>{String(title)}</h3><strong>{result.allocated} / {result.allocated+result.unmet}</strong><p>Units allocated</p><div className="bar"><div style={{width:(100*result.allocated/Math.max(1,result.allocated+result.unmet))+'%'}}/></div><p>{result.unmet} unmet · {nfmt(result.unitMeters)} unit-metres</p></div>})}</div><div className="table-wrap"><table><thead><tr><th>Origin</th><th>Destination</th><th>Units</th><th>Road distance</th></tr></thead><tbody>{plan.optimized.allocations.map((a,i)=><tr key={i}><td data-label="Origin">{centerName(a.centerId)}</td><td data-label="Destination">{shelterName(a.shelterId)}</td><td data-label="Items">{a.quantity}</td><td data-label="Road distance">{a.distanceM/1000} km</td></tr>)}</tbody></table></div><div className="approve"><span>Snapshot revision {plan.revision} · review before approval</span><button className="primary" disabled={busy||!plan.optimized.allocated||plan.revision!==data.campaign.revision} onClick={()=>command('approve',{revision:plan.revision,digest:plan.digest})}>Approve plan</button></div></>}</Section><Section title="Requirements"><RequirementList/></Section></>}
            {view==='Deliveries'&&<>{taskList}</>}
            {view==='Activity'&&<Section title="Audit history" detail="Committed operations in this campaign.">{!data.events.length?<Empty>No committed operations.</Empty>:data.events.map(e=><div key={e.revision} className="event"><span className="event-dot"/><div><strong>{e.summary}</strong><p>{e.actor} · {new Date(e.timestamp).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p></div><small>#{e.revision}</small></div>)}</Section>}
          </>}
          {role==='DONOR'&&view==='Overview'&&data.pledges.some(p=>p.status==='PLEDGED'||p.inTransitQty)&&<button className="role-action donor-resume" onClick={()=>setView('My donations')}>
            <span className="role-action-icon"><NavIcon name="My donations"/></span><span className="role-action-text"><strong>{data.pledges.some(p=>p.status==='PLEDGED')?'Donation drop-off pending':'Your donation is on the way'}</strong><small>Open Donations for the collection point and current status</small></span><span aria-hidden="true">›</span>
          </button>}
          {(view==='Discover'||member?.role==='DONOR'&&view==='Overview')&&<Marketplace listings={data.listings} needs={data.globalRequirements} categories={data.categories} centers={data.centers} canDonate={member?.role==='DONOR'} onDonate={sku=>startPost(sku?{sku}:undefined)} onQuestion={askAbout}/>}
          {member?.role==='DONOR'&&view==='My donations'&&<Donations key={campaign} data={data} api={api} mapsEnabled={data.mapsEnabled} busy={busy} command={command} onChat={openChat} onEdit={p=>startPost(p,true)} onAgain={p=>startPost(p)} onPost={()=>startPost()} onImpact={()=>setView('Profile')}/>}
          {member?.role==='DONOR'&&view==='Post'&&<PostDonation key={campaign+postDraft.key} data={data} busy={busy} api={api} command={command} seed={postDraft.seed} editing={postDraft.editing} onDone={()=>setView('My donations')}/>}

          {role==='SHELTER'&&view==='Overview'&&<RoleHome title={arrivalCount?'A delivery is waiting':'Manage shelter supplies'} detail={arrivalCount?'Open the delivery to verify the handover and confirm the count.':'Request goods, review deliveries or update your handover location.'} actions={[
            {label:nextShelterDelivery?'Track incoming delivery':'View deliveries',detail:nextShelterDelivery?'Open the current delivery and see its next milestone':'Incoming goods and receipt history',target:'Deliveries',count:arrivalCount,run:nextShelterDelivery?()=>{setTrackingId(nextShelterDelivery.id);setView('Deliveries')}:undefined},
            {label:'Request supplies',detail:'Submit a need or update quantities',target:'Requests'},
            {label:'Shelter location',detail:'Propose or correct the public handover pin',target:'Locations'},
          ]} navigate={setView}/>}
          {role==='SHELTER'&&view==='Locations'&&<ShelterLocationSetup key={campaign} api={api} command={command} busy={busy} mapsEnabled={data.mapsEnabled}/>}
          {role==='SHELTER'&&view==='Requests'&&<><Section title="Request winter supplies">{!assignedShelter&&<Empty>Ask a coordinator to link your account to your real shelter in Campaign setup. Your account has been retained.</Empty>}<form className="form-grid" onSubmit={e=>submitForm(e,'requirement',f=>({sku:String(f.get('sku')),priority:String(f.get('priority')),qty:Number(f.get('qty'))}))}><label>Item<select name="sku">{data.categories.filter(c=>c.active).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Priority<select name="priority"><option>NORMAL</option><option>HIGH</option><option>CRITICAL</option></select></label><label>Quantity<input type="number" name="qty" min="1" placeholder="Actual quantity" required/></label><button className="primary" disabled={busy||!assignedShelter}>Submit request</button></form></Section><Section title="Outstanding requirements"><RequirementList/>{data.requirements.filter(r=>r.need>0).map(r=><form key={r.id} className="inline-form" onSubmit={e=>submitForm(e,'external',f=>({id:r.id,qty:Number(f.get('qty'))}))}><strong>Record supplies received elsewhere · {itemName(r.sku)}</strong><label>Quantity<input type="number" name="qty" min="1" max={r.need} required/></label><button className="secondary" disabled={busy}>Record receipt</button></form>)}</Section></>}
          {member?.role==='SHELTER'&&view==='Deliveries'&&<>{taskList}</>}
          {member?.role==='VOLUNTEER'&&view==='Overview'&&<>{taskList}</>}
          {view==='Setup'&&member?.role==='COORDINATOR'&&<CampaignSetup key={campaign} data={data} busy={busy} command={command} api={api}/>}
          {view==='Messages'&&<Messages sessionKey={campaign+':'+(token||actor)} sub={data.member.sub} api={api} command={command} busy={busy} initialTarget={chatTarget} questionListingId={questionListingId} preferCoordinator={preferCoordinator} openAnnouncements={announcementFocus} onUnread={count=>setData(current=>current&&current.unreadMessages!==count?{...current,unreadMessages:count}:current)}/>}
          {view==='Support'&&<><Section title="Delivery help" detail="If goods or quantities do not match a task, contact your coordinator before confirming the handover."><button className="secondary" onClick={openSupportChat}>{member?.role==='COORDINATOR'?'Open handover conversations':'Message your coordinator'}</button></Section><Support key={campaign} profile={data.profile} requests={data.supportRequests} photosEnabled={data.photosEnabled} token={token} api={api} command={command} busy={busy}/></>}
            {role==='COORDINATOR'&&view==='Members'&&<Section title="Membership requests" detail="Check identity and contact ownership. Review shelter location proposals in Campaign setup → Maps, then approve membership here.">{!data.pendingMembers?.length?<Empty>No memberships waiting for review.</Empty>:data.pendingMembers.map(p=><form className="member-request" key={p.sub} onSubmit={e=>submitForm(e,'approve_member',f=>({sub:p.sub,shelterId:String(f.get('shelterId')||''),identityChecked:f.get('identityChecked')==='on',contactChecked:f.get('contactChecked')==='on'}))}><div><strong>{p.displayName}</strong><p>{p.email}</p><Badge value={p.role}/></div>{p.role==='SHELTER'&&<label>Verified shelter<select name="shelterId" defaultValue={p.preferredShelterId||''} required><option value="">Choose a verified shelter</option>{data.shelters.filter(s=>s.verified).map(s=><option value={s.id} key={s.id}>{s.name}</option>)}</select></label>}<label className="checkbox-label"><input type="checkbox" name="identityChecked" required/>Identity checked privately</label><label className="checkbox-label"><input type="checkbox" name="contactChecked" required/>Contact ownership checked</label><button className="primary" disabled={busy}>Approve membership</button></form>)}</Section>}
          {view==='Profile'&&<>
            <Profile key={campaign} profile={data.profile} requests={data.supportRequests} photosEnabled={data.photosEnabled} token={token} api={api} command={command} busy={busy}/>
            <Section title="Appearance"><ThemeControl/></Section>
            <Rewards key={campaign+data.member.role} data={data.rewards} busy={busy} command={command}/>
            <Section title="Email notifications" detail="Receive opt-in message and confirmed-delivery notifications. Private message contents stay inside WinterAid."><div className="preference-row"><div><strong>Campaign activity emails</strong><p>{data.emailEnabled?'Choose whether WinterAid emails you about campaign activity.':'Email notifications are awaiting AWS SES production access. In-app messages work now.'}</p></div><button className={'toggle '+(member?.emailNotifications?'on':'')} role="switch" aria-label="Campaign activity email notifications" aria-checked={!!member?.emailNotifications} disabled={busy||!data.emailEnabled} onClick={()=>command('preferences',{emailNotifications:!member?.emailNotifications})}><span/></button></div></Section>

            {member?.role==='COORDINATOR'&&<Section title="Campaign tools"><div className="account-tools"><button className="secondary" onClick={()=>setView('Setup')}>Campaign setup</button><button className="secondary" onClick={()=>setView('Allocation')}>Plan deliveries</button><button className="secondary" onClick={()=>setView('Members')}>Member approvals</button><button className="secondary" onClick={()=>setView('Discover')}>Explore campaign needs</button><button className="secondary" onClick={()=>setView('Activity')}>Campaign activity</button></div></Section>}
            {role==='SHELTER'&&<Section title="Shelter location"><button className="secondary" onClick={()=>setView('Locations')}>Review handover address</button></Section>}
            <Section title="Need help?"><button className="secondary full" onClick={()=>setView('Support')}>Open Support</button></Section>
            {!local&&<button className="secondary full" onClick={signOut}>Sign out of WinterAid</button>}
          </>}
        </>}
        </div>
        <footer>WinterAid · A warmer winter, together · {isLive?'Live campaign':'Practice campaign'}</footer>
      </main>
    </div>
    {operationFeedback&&<div className="operation-toast" role="status"><span className="operation-tick" aria-hidden="true">✓</span><strong>{operationFeedback}</strong><button type="button" className="icon-button" aria-label="Dismiss confirmation" onClick={()=>setOperationFeedback('')}>×</button></div>}
    {deliveryAlert&&<IncomingDeliveryDialog alert={deliveryAlert} item={itemName(deliveryAlert.sku)} center={centerName(deliveryAlert.centerId)} onTrack={()=>void handleDeliveryAlert(deliveryAlert,true)} onDismiss={()=>void handleDeliveryAlert(deliveryAlert,false)} busy={busy}/>}
    <nav className="mobile-nav" aria-label="Main navigation">{tabs.map(t=><button key={t} className={view===t?'selected':''} aria-current={view===t?'page':undefined} onClick={()=>{setView(t);window.scrollTo({top:0,behavior:'smooth'})}}><span className="mobile-nav-icon"><NavIcon name={t}/>{t==='Messages'&&inboxCount>0&&<b>{inboxCount}</b>}</span><span>{screenLabels[t]}</span></button>)}</nav>
  </div>
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
