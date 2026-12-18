import React, {lazy, Suspense, useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './styles.css';
import './appearance.css';
import './design.css';
import {AppShell} from './AppShell';
import {DashboardHero,ProgressIndicator,RecentUpdates,ScreenSkeleton,StatCards} from './Dashboard';
import type {Stat} from './Dashboard';
import {useLaunchScreen} from './Appearance';
import {Auth} from './Authentication';
import {Logo,NavIcon} from './Brand';
import {RequestList,ShelterRequests} from './Requests';
import type {Requirement} from './Requests';
import {IntakeQueue} from './Intake';
import {Modal} from './ItemUI';
import {IncomingDeliveryDialog} from './DeliveryTracking';
import type {IncomingDeliveryAlert} from './DeliveryTracking';
import {RoleHome} from './RoleHome';
import {campaignNavigation,screenLabels} from './navigation';
import type {CampaignDirectory} from './Campaigns';
import type {CommandBody,Category,Pledge,Need,Notice,SupportRequest,Task,Listing,RewardsData,ChatTarget} from './types';
import {clearSession,restoreSession,renewSession,cognito} from './auth';
import type {Session} from './auth';

const Donations=lazy(()=>import('./Donations').then(module=>({default:module.Donations})));
const DonationCards=lazy(()=>import('./Donations').then(module=>({default:module.DonationCards})));
const PostDonation=lazy(()=>import('./Donations').then(module=>({default:module.PostDonation})));
const Marketplace=lazy(()=>import('./Marketplace').then(module=>({default:module.Marketplace})));
const Deliveries=lazy(()=>import('./Deliveries').then(module=>({default:module.Deliveries})));
const ShelterLocationSetup=lazy(()=>import('./ShelterLocations').then(module=>({default:module.ShelterLocationSetup})));
const AuditLog=lazy(()=>import('./AuditLog').then(module=>({default:module.AuditLog})));
const Leaderboard=lazy(()=>import('./Rewards').then(module=>({default:module.Leaderboard})));
const Rewards=lazy(()=>import('./Rewards').then(module=>({default:module.Rewards})));
const Profile=lazy(()=>import('./Profile').then(module=>({default:module.Profile})));
const Support=lazy(()=>import('./Profile').then(module=>({default:module.Support})));
const Campaigns=lazy(()=>import('./Campaigns').then(module=>({default:module.Campaigns})));
const Messages=lazy(()=>import('./Messages').then(module=>({default:module.Messages})));
const CampaignSetup=lazy(()=>import('./CampaignSetup').then(module=>({default:module.CampaignSetup})));

type Member = {sub:string;role:'COORDINATOR'|'DONOR'|'SHELTER'|'VOLUNTEER';displayName:string;active?:boolean;email?:string;emailVerified?:boolean;identityVerified?:boolean;emailNotifications?:boolean;shelterId?:string;preferredShelterId?:string;mapsEnabled?:boolean};
type Stock = {id:string;centerId:string;sku:string;received:number;available:number;reserved:number;inTransit:number;delivered:number;lostOrDamaged:number};
type Location = {id:string;name:string;address?:string;verified:boolean;latitudeE6?:number;longitudeE6?:number;coordinatesVerified?:boolean};
type RoadRoute = {centerId:string;shelterId:string;distanceM:number;source:string};
type Event = {action:string;actor:string;timestamp:number;summary:string;revision:number};
type Overview = {incomingDeliveryAlerts?:IncomingDeliveryAlert[];mapsEnabled:boolean;listings:Listing[];rewards:RewardsData;profile:Member&{photoUrl?:string;phoneNumber?:string;stats:{donatedItemsDelivered:number;completedDeliveries:number;badge:string}};categories:Category[];globalRequirements:Need[];notices:Notice[];supportRequests:SupportRequest[];photosEnabled:boolean;member:Member;campaign:{revision:number;mode:string;name?:string;coverUrl?:string;createdAt?:number;radiusM:number;claimTtlSec:number};stock:Stock[];requirements:Requirement[];pledges:Pledge[];tasks:Task[];centers:Location[];shelters:Location[];events:Event[];pendingMembers:Member[];shelterMembers:Member[];routes:RoadRoute[];unreadMessages:number;unreadAnnouncements?:number;emailEnabled:boolean};
type Allocation = {stockId:string;requirementId:string;centerId:string;shelterId:string;sku:string;quantity:number;distanceM:number};
type Result = {allocated:number;unmet:number;unitMeters:number;allocations:Allocation[]};
type Plan = {revision:number;digest:string;maxUnits?:number;routeSource:string;baseline:Result;optimized:Result};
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
  const [donationFocus,setDonationFocus]=useState<string>();
  const [trackingId,setTrackingId]=useState<string|null>(null);
  const [intakeReviewId,setIntakeReviewId]=useState<string>();
  const promptedIntakes=useRef(new Set<string>());
  const promptedDeliveries=useRef(new Set<string>());
  const deliveryNoticeBaseline=useRef<{scope:string;seen:Set<string>} | null>(null);
  const [handledDeliveryAlerts,setHandledDeliveryAlerts]=useState<string[]>([]);
  const [announcementFocus,setAnnouncementFocus]=useState(0);
  function openNotifications(){setAnnouncementFocus(value=>value+1);setView('Messages')}
  useEffect(()=>{if(view!=='Messages')setAnnouncementFocus(0)},[view]);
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
  const [showCustody,setShowCustody]=useState(false);
  const pending=useRef<{signature:string;key:string}|null>(null);
  const generation=useRef(0);
  const authentication=useRef(token||actor);authentication.current=token||actor;
  const enabled=local||!!token;
  let selectionKey='winteraid.campaign.'+actor;
  if(token){try{selectionKey='winteraid.campaign.'+JSON.parse(atob(token.split('.')[1].replaceAll('-','+').replaceAll('_','/'))).sub}catch{}}

  useEffect(()=>{if(!local)void restoreSession().then(value=>{setSession(value);setAuthReady(true)})},[]);
  useEffect(()=>{if(!session)return;const timer=setTimeout(()=>{void renewSession(session).then(setSession).catch(()=>{clearSession();setSession(null)})},Math.max(1000,session.expiresAt-Date.now()-60000));return()=>clearTimeout(timer)},[session]);
  function signOut(){if(session?.refreshToken)void cognito('RevokeToken',{Token:session.refreshToken}).catch(()=>{});clearSession();setSession(null)}

  async function authenticatedRequest(path:string,method='GET',body?:CommandBody,key?:string){
    if(authentication.current!==(token||actor))throw new Error('Your session changed. Please retry.');
    const headers:Record<string,string>={'Content-Type':'application/json'};
    if(local)headers['X-Demo-Actor']=actor;else headers.Authorization='Bearer '+token;
    if(key)headers['Idempotency-Key']=key;
    return fetch(base+(path.startsWith('/v1/')?path:route+path),{method,headers,...(body?{body:JSON.stringify(body)}:{})});
  }
  async function api<T>(path:string,method='GET',body?:CommandBody,key?:string):Promise<T>{
    const response=await authenticatedRequest(path,method,body,key);
    const json=await response.json().catch(()=>({ok:false,error:{message:'API response could not be read'}}));
    if(!response.ok||!json.ok)throw new ApiFailure(response.status,json.error?.message||'Request failed');
    return json.data;
  }
  async function downloadCertificate(){
    const response=await authenticatedRequest('/certificate');
    if(!response.ok){
      const json=await response.json().catch(()=>null);
      throw new Error(json?.error?.message||'The certificate could not be downloaded. Try again shortly.');
    }
    const pdf=await response.blob();
    if(pdf.type!=='application/pdf'||!pdf.size)throw new Error('The certificate could not be read. Try again shortly.');
    if(authentication.current!==(token||actor)||selectedCampaign.current!==campaign)return;
    const url=URL.createObjectURL(pdf);
    const link=document.createElement('a');
    const encodedName=/filename\*=UTF-8''([^;]+)/i.exec(response.headers.get('Content-Disposition')??'')?.[1];
    let filename='WinterAid Certificate.pdf';
    try{if(encodedName)filename=decodeURIComponent(encodedName)}catch{/* Keep the default if the header is malformed. */}
    link.href=url;link.download=filename;
    document.body.append(link);
    link.click();link.remove();
    window.setTimeout(()=>URL.revokeObjectURL(url),60000);
  }
  async function loadDirectory(){const next=await api<CampaignDirectory>('/v1/campaigns');if(authentication.current===(token||actor))setDirectory(next)}
  useEffect(()=>{let active=true;setDirectory(null);if(enabled)void api<CampaignDirectory>('/v1/campaigns').then(next=>{if(active)setDirectory(next)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[actor,token]);
  useEffect(()=>{setCampaign(sessionStorage.getItem(selectionKey)||defaultCampaign)},[selectionKey]);
  function selectCampaign(id:string){if(busy)return;setShowCustody(false);sessionStorage.setItem(selectionKey,id);if(id===campaign){setView('Overview');void refresh();return;}generation.current++;setTrackingId(null);setHandledDeliveryAlerts([]);setData(null);setAccount(null);setPlan(null);setRepair(null);pending.current=null;setView('Overview');setError('');setNotice('');setCampaign(id)}
  async function joinedCampaign(id:string){await loadDirectory();if(id===campaign){setView('Overview');await refresh()}else selectCampaign(id)}
  async function refresh(checkAccount=true){
    const gen=++generation.current;setLoad(true);
    try{
      if(!checkAccount&&data){
        try{const next=await api<Overview>('/overview');if(gen===generation.current)setData(next);return}
        catch(error){if(!(error instanceof ApiFailure)||error.status!==403)throw error;if(gen!==generation.current)return}
      }
      const own=await api<Member>('/account');if(gen!==generation.current)return;setAccount(own);if(own.active===false){setData(null);return}const next=await api<Overview>('/overview');if(gen===generation.current)setData(next)
    }
    catch(e){if(gen===generation.current){if(e instanceof ApiFailure&&e.status===404){setData(null);setAccount(null);setView('Campaigns')}else setError((e as Error).message)}}
    finally{if(gen===generation.current)setLoad(false)}
  }
  useEffect(()=>{
    setData(null);setAccount(null);setPlan(null);setRepair(null);setView('Overview');setError('');setNotice('');setIntakeReviewId(undefined);setDonationFocus(undefined);setChatTarget(undefined);setQuestionListingId(undefined);pending.current=null;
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
  async function preview(maxUnits?:number){
    setBusy(true);setError('');setNotice('');
    try{setPlan(await api<Plan>('/plans/preview'+(maxUnits?'/'+maxUnits:'')));setView('Allocation')}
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
  const needsFastDeliveryUpdates=!!data&&(data.member.role==='COORDINATOR'||data.pledges.some(pledge=>data.member.role==='DONOR'&&pledge.status==='PLEDGED'&&pledge.dropOffRequestedAt)||data.tasks.some(task=>['OPEN','CLAIMED','PICKED_UP','ARRIVED'].includes(task.status)
    && (data.member.role==='SHELTER'||task.volunteerSub===data.member.sub)));
  useEffect(()=>{
    if(!data||busy||intakeReviewId||document.visibilityState!=='visible')return;
    const member=data.member;
    for(const task of data.tasks){
      const assigned=member.role==='VOLUNTEER'&&task.volunteerSub===member.sub;
      const receiving=member.role==='SHELTER'&&member.shelterId===task.shelterId;
      const pickupReview=member.role==='COORDINATOR'&&task.status==='CLAIMED'&&(task.claimExpiresAt??0)*1000>Date.now();
      const inTransit=task.status==='PICKED_UP'&&(assigned||receiving);
      const receipt=task.status==='ARRIVED'&&receiving&&(!task.verificationRequired||!!task.handoverVerifiedAt);
      const inPerson=task.status==='ARRIVED'&&task.verificationRequired&&!task.handoverVerifiedAt&&(assigned||receiving);
      if(!pickupReview&&!inTransit&&!receipt&&!inPerson)continue;
      const reset=inPerson?task.history?.filter(event=>event.action==='reset_handover').at(-1)?.timestamp:undefined;
      const version=reset??task.handoverVerifiedAt??task.arrivedAt??task.pickedUpAt??task.claimedAt??task.claimExpiresAt;
      const key=JSON.stringify([campaign,member.sub,task.id,task.status,version,receipt]);
      if(promptedDeliveries.current.has(key)||trackingId&&trackingId!==task.id)continue;
      promptedDeliveries.current.add(key);
      setTrackingId(task.id);setView('Deliveries');
      break;
    }
  },[data,busy,campaign,trackingId,intakeReviewId]);
  const intakeReview=data?.member.role==='COORDINATOR'?data.pledges.find(pledge=>pledge.id===intakeReviewId&&pledge.status==='PLEDGED'&&pledge.dropOffRequestedAt):undefined;
  useEffect(()=>{
    if(intakeReviewId&&!intakeReview)setIntakeReviewId(undefined);
    if(!data||data.member.role!=='COORDINATOR'||busy||trackingId||intakeReviewId||document.visibilityState!=='visible'||document.querySelector('dialog[open]'))return;
    for(const pledge of data.pledges){
      if(pledge.status!=='PLEDGED'||!pledge.dropOffRequestedAt)continue;
      const key=JSON.stringify([campaign,data.member.sub,pledge.id,pledge.dropOffRequestedAt]);
      if(promptedIntakes.current.has(key))continue;
      promptedIntakes.current.add(key);
      setIntakeReviewId(pledge.id);break;
    }
  },[data,busy,campaign,trackingId,intakeReviewId,intakeReview]);
  useEffect(()=>{
    if(!data||busy)return;
    const scope=JSON.stringify([campaign,data.member.sub]);
    const previous=deliveryNoticeBaseline.current;
    deliveryNoticeBaseline.current={scope,seen:new Set(data.notices.map(notice=>notice.id))};
    if(previous?.scope!==scope)return;
    const update=data.notices.find(notice=>!previous.seen.has(notice.id)&&
      (notice.kind==='DELIVERY_CONFIRMED'||notice.kind==='DONATION_INTAKE'||(notice.deliveryAction==='confirm'&&data.member.role!=='SHELTER')||
       (notice.deliveryAction==='decline_pickup'&&data.member.role==='VOLUNTEER'&&notice.text.includes(' Reason: '))));
    if(update)setNotice(update.text);
  },[data,busy,campaign]);
  useEffect(()=>{
    if(!enabled||busy)return;
    const check=()=>{if(document.visibilityState==='visible'&&navigator.onLine)void refresh(false)};
    const timer=setInterval(check,needsFastDeliveryUpdates?6000:data?.member.role==='SHELTER'?15000:30000);
    document.addEventListener('visibilitychange',check);
    return()=>{clearInterval(timer);document.removeEventListener('visibilitychange',check)};
  },[enabled,actor,token,busy,campaign,data?.member.role,needsFastDeliveryUpdates]);
  if(!authReady)return <main className="loading-page"><Logo/><p>Getting things ready…</p></main>;
  if(!enabled)return <Auth onAuthenticated={setSession}/>;
  const member=data?.member;
  const itemName=(id:string)=>data?.categories.find(c=>c.id===id)?.name||label(id);
  const isLive=data?.campaign.mode==='LIVE';
  const centerName=(id:string)=>data?.centers.find(c=>c.id===id)?.name||'Collection point not linked';
  const shelterName=(id:string)=>data?.shelters.find(c=>c.id===id)?.name||'Shelter not linked';
  const assignedShelter=!!data?.shelters.some(s=>s.id===member?.shelterId);

  const role=member?.role??account?.role;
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
  const {tabs,tools}=campaignNavigation(member?.role);
  function navigate(page:string){
    if(page==='Post'){startPost();return}
    if(page==='My donations')setDonationFocus(undefined);
    if(page==='Campaigns')void loadDirectory().catch(reason=>setError((reason as Error).message));
    if(page==='Messages'){setChatTarget(undefined);setQuestionListingId(undefined);setPreferCoordinator(false);setAnnouncementFocus(0)}
    setView(page);
  }
  const stat=(name:string,value:number|null,detail:string,icon:string,tone:Stat['tone']):Stat=>({label:name,value,detail,icon,tone});
  const activeTasks=data?.tasks.filter(t=>['OPEN','CLAIMED','PICKED_UP','ARRIVED'].includes(t.status))??[];
  const confirmedTasks=data?.tasks.filter(t=>t.status==='COMPLETED')??[];
  const activeRequests=data?.requirements.filter(r=>r.need>0)??[];
  const urgentRequests=activeRequests.filter(r=>r.priority==='CRITICAL'||r.priority==='HIGH');
  const nextVolunteerDelivery=role==='VOLUNTEER'?activeTasks.find(task=>task.volunteerSub===member?.sub):undefined;
  const requestedUnits=data?.requirements.reduce((sum,request)=>sum+(request.cancelledAt?0:request.target),0)??0;
  const receivedUnits=data?.requirements.reduce((sum,request)=>sum+(request.cancelledAt?0:request.received+request.externalReceived),0)??0;
  const dashboard=data&&({
    COORDINATOR:{title:'Campaign home',description:'Keep donations, shelter requests and volunteer handovers moving from one place.',action:'Review intake',destination:'Inventory',stats:[
      stat('Awaiting intake',intakeCount,'Donations to check','Inventory','pine'),
      stat('Available stock',total(data.stock,'available'),'Accepted units ready to allocate','Allocation','blue'),
      stat('Open requests',activeRequests.length,urgentRequests.length+' high or critical','Requests','coral'),
      stat('Active deliveries',activeTasks.length,confirmedTasks.length+' confirmed deliveries','Deliveries','amber')]},
    DONOR:{title:'Your giving home',description:'Give winter essentials and follow your contribution from drop-off to confirmed receipt.',action:'Post a donation',destination:'Post',stats:[
      stat('Awaiting drop-off',intakeCount,'Pledges still to hand over','Inventory','pine'),
      stat('Units delivered',data.profile.stats?.donatedItemsDelivered??null,'Confirmed by a shelter','Deliveries','blue'),
      stat('Completed donations',data.rewards?.completedDonations??null,'Campaign contribution history','My donations','coral'),
      stat('Warmth points',data.rewards?.points??null,'Earned after confirmation','Impact','amber')]},
    VOLUNTEER:{title:'Volunteer home',description:'Find a delivery, check the collection point and follow your next handover.',action:nextVolunteerDelivery?'Track my delivery':'View deliveries',destination:'Deliveries',stats:[
      stat('Open deliveries',activeTasks.filter(t=>t.status==='OPEN').length,'Available to claim','Deliveries','pine'),
      stat('My assignments',activeTasks.filter(t=>t.volunteerSub===data.member.sub).length,'Current volunteer journeys','Allocation','blue'),
      stat('Completed journeys',data.profile.stats?.completedDeliveries??null,'Shelter-confirmed deliveries','Deliveries','coral'),
      stat('Helping points',data.rewards?.points??null,'Earned after confirmation','Impact','amber')]},
    SHELTER:{title:'Shelter home',description:'Request supplies for your shelter and confirm arrivals with the delivery team.',action:nextShelterDelivery?'Track incoming delivery':'Request supplies',destination:nextShelterDelivery?'Deliveries':'Requests',stats:[
      stat('Outstanding requests',assignedShelter?activeRequests.length:null,'Requests still to fulfill','Requests','pine'),
      stat('High or critical',assignedShelter?urgentRequests.length:null,'Open priority requests','Notifications','coral'),
      stat('Incoming deliveries',assignedShelter?activeTasks.length:null,'Planned and active handovers','Deliveries','blue'),
      stat('Confirmed receipts',assignedShelter?confirmedTasks.length:null,'Completed shelter handovers','Impact','amber')]}
  })[data.member.role];
  function relatedAction(target:ChatTarget){
    if(!data)return;
    if(target.kind==='TASK'&&data.tasks.some(task=>task.id===target.entityId)){
      return {label:'Open delivery tracking',run:()=>{setTrackingId(target.entityId);setView('Deliveries')}};
    }
    const pledge=data.pledges.find(item=>target.kind==='DONATION'?item.id===target.entityId:item.tracking?.some(delivery=>delivery.id===target.entityId));
    if(role==='DONOR'&&pledge)return {label:'Open donation details',run:()=>{setDonationFocus(pledge.id);setView('My donations')}};
    if(role==='COORDINATOR'&&pledge)return {label:'Open donation intake',run:()=>setView('Inventory')};
  }
  function noticeAction(notice:Notice){
    if(notice.taskId)return relatedAction({kind:'TASK',entityId:notice.taskId});
    if(notice.pledgeId)return relatedAction({kind:'DONATION',entityId:notice.pledgeId});
  }
  const deliveryAlert=role==='SHELTER'&&!trackingId?data?.incomingDeliveryAlerts?.find(alert=>!handledDeliveryAlerts.includes(alert.taskId)):undefined;
  async function handleDeliveryAlert(alert:IncomingDeliveryAlert,track:boolean){
    if(busy)return;
    setHandledDeliveryAlerts(current=>[...current,alert.taskId]);
    if(track){setTrackingId(alert.taskId);setView('Deliveries')}
    if(!await command('read_delivery_alert',{id:alert.taskId}))setHandledDeliveryAlerts(current=>current.filter(id=>id!==alert.taskId));
  }
  const taskList=data&&<Deliveries key={campaign} tasks={data.tasks} centers={data.centers} shelters={data.shelters} categories={data.categories} member={data.member} busy={busy} operationError={error} command={command} onChat={openChat} api={api} mapsEnabled={data.mapsEnabled} trackingId={trackingId} onTrackingOpened={setTrackingId} onTrackingClosed={()=>setTrackingId(null)}/>;
  const pledgeList=data&&<DonationCards pledges={data.pledges} categories={data.categories} centers={data.centers} onChat={openChat}/>;
  const StockTable=()=> <div className="table-wrap"><table><thead><tr><th>Center / SKU</th><th>Received</th><th>Available</th><th>Reserved</th><th>In transit</th><th>Delivered</th></tr></thead><tbody>{data!.stock.map(s=><tr key={s.id}><td data-label="Collection point"><strong>{centerName(s.centerId)}</strong><div className="subtle">{itemName(s.sku)}</div></td><td data-label="Received">{s.received}</td><td data-label="Available" className="emphasis">{s.available}</td><td data-label="Reserved">{s.reserved}</td><td data-label="In transit">{s.inTransit}</td><td data-label="Delivered">{s.delivered}</td></tr>)}</tbody></table></div>;
  const campaignName=data?.campaign.name||directory?.campaigns.find(entry=>entry.id===campaign)?.name||'WinterAid campaign';
  const campaignOptions=directory?.campaigns??[];
  const demo=local?<label className="role-switch"><span className="sr-only">Demo role</span><select aria-label="Demo role" disabled={busy} value={actor} onChange={e=>setActor(e.target.value)}>{roles.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>:undefined;
  return <AppShell view={view} tabs={tabs} tools={tools} navigate={navigate} campaign={campaign}
    campaigns={campaignOptions.some(entry=>entry.id===campaign)?campaignOptions:[{id:campaign,name:campaignName},...campaignOptions]}
    selectCampaign={selectCampaign} busy={busy} loading={load} refresh={()=>void refresh()}
    unreadChats={data?.unreadMessages??0} notificationCount={announcementCount} openNotifications={openNotifications}
    profile={data?.profile??account??undefined} signOut={local?undefined:signOut} demo={demo}>
        {announcementCount>0&&view!=='Messages'&&<button className="announcement-alert" type="button" onClick={openNotifications}><span aria-hidden="true">✦</span><strong>{announcementCount} unread campaign {announcementCount===1?'announcement':'announcements'}</strong><span>View updates ›</span></button>}
        <div key={view} className="screen-motion">
        {!(view==='Overview'&&dashboard)&&<div className="page-heading"><h1>{view==='Overview'?'Campaign workspace':view==='Messages'?'Inbox':screenLabels[view]||view}</h1></div>}
        {view==='Overview'&&dashboard&&role&&<>
          <DashboardHero title={dashboard.title} description={dashboard.description} role={label(role)} campaign={campaignName} action={<><button className="primary" type="button" onClick={()=>{const delivery=nextShelterDelivery||nextVolunteerDelivery;if(delivery)setTrackingId(delivery.id);navigate(dashboard.destination)}}>{dashboard.action} <span aria-hidden="true">↗</span></button>{role==='DONOR'&&<button className="secondary" type="button" onClick={()=>navigate('Campaigns')}>Explore campaigns</button>}</>}/>
          <StatCards items={dashboard.stats}/>
        </>}
        {error&&<div className="alert" role="alert">{error}<button aria-label="Dismiss error" onClick={()=>setError('')}>×</button></div>}
        {notice&&<div className="notice" role="status">{notice}<button aria-label="Dismiss notification" onClick={()=>setNotice('')}>×</button></div>}
        <Suspense fallback={<ScreenSkeleton/>}>{view==='Campaigns'?<Campaigns directory={directory} selected={campaign} busy={busy} api={api} onJoined={joinedCampaign} onSelect={selectCampaign} reload={loadDirectory} current={data?{createdAt:data.campaign.createdAt,confirmed:role==='COORDINATOR'?total(data.stock,'delivered'):role==='SHELTER'&&assignedShelter?confirmedTasks.length:undefined,confirmedLabel:role==='COORDINATOR'?'Units delivered':'Receipts confirmed',outstanding:role==='COORDINATOR'||role==='SHELTER'&&assignedShelter?activeRequests.length:undefined}:undefined}/>:!data?<div className="panel">{account?.active===false?<><h2>Membership review pending</h2><p>A coordinator for this campaign must approve your {account.role.toLowerCase()} membership. You can browse and participate in other campaigns while you wait.</p><button className="secondary" disabled={load} onClick={()=>void refresh()}>Check approval status</button>{account.role==='SHELTER'&&<ShelterLocationSetup api={api} command={command} busy={busy} mapsEnabled={account.mapsEnabled===true} pending/>}</>:load?<ScreenSkeleton/>:<><Empty>Choose a campaign to join or try loading this campaign again.</Empty><button className="secondary" type="button" onClick={()=>void refresh()}>Retry loading</button></>}</div>:<>
          {member?.role==='COORDINATOR'&&<>
            {view==='Overview'&&<>
              <RoleHome title="What needs attention" detail="Review incoming goods, plan deliveries and confirm handovers." actions={coordinatorActions} navigate={setView}/>
              <details className="panel compact-details"><summary>Shelter requirements</summary><RequestList requests={data.requirements} itemName={itemName} shelterName={shelterName}/></details>
              {data.requirements.some(r=>r.overcommit>0)&&<Section title="Disruptions requiring review" detail="Review excess uncollected commitments. Items in transit require separate coordinator resolution." action={<button className="secondary" disabled={busy} onClick={previewRepair}>Review repair</button>}>{data.requirements.filter(r=>r.overcommit>0).map(r=><div className="disruption" key={r.id}><strong>{shelterName(r.shelterId)}</strong><span>{r.overcommit} excess committed items; coordinator review required</span></div>)}</Section>}
            </>}
            {repair&&<Section title="Review delivery repair" detail="Released stock returns to its collection center. Changed tasks require a fresh volunteer claim; unchanged tasks keep their assignments.">
              {repair.releases.map(r=><div className="disruption" key={r.taskId}><strong>Task #{r.taskId.slice(0,6).toUpperCase()} · {shelterName(r.shelterId)}</strong><span>Release {r.quantity}; {r.remaining ? `retain ${r.remaining} as open work` : 'cancel uncollected task'}</span></div>)}
              {repair.holds.map(h=><div className="alert" key={h.requirementId}>{shelterName(h.shelterId)}: {h.quantity} excess items already in transit. Custody is retained; coordinator resolution required.</div>)}
              {!repair.releases.length&&<Empty>No excess uncollected stock can be released.</Empty>}
              <div className="approve"><span>Snapshot revision {repair.revision}</span><button className="primary" disabled={busy||!repair.releases.length||repair.revision!==data.campaign.revision} onClick={()=>command('repair',{revision:repair.revision,digest:repair.digest})}>Approve repair</button></div>
            </Section>}
            {view==='Inventory'&&<><Section title="Donation intake" detail="Count the goods at the collection center and label accepted goods with the batch ID."><IntakeQueue pledges={data.pledges} itemName={itemName} centerName={centerName} busy={busy} command={command}/></Section><details className="panel compact-details" open={showCustody} onToggle={event=>setShowCustody(event.currentTarget.open)}><summary>Inventory transaction history</summary>{showCustody&&<AuditLog key={campaign+'-inventory'} api={api} revision={data.campaign.revision} itemName={itemName} centerName={centerName} inventory/>}</details><details className="panel compact-details"><summary>Stock at collection points</summary>{data.stock.length?<StockTable/>:<Empty>No stock has been received for this campaign yet.</Empty>}</details><details className="panel compact-details"><summary>All donation records</summary>{pledgeList}</details></>}
            {view==='Allocation'&&<><Section title="Allocate available stock" detail="Match accepted stock to shelter requests using checked road distances." action={<form className="allocation-config" onSubmit={event=>{event.preventDefault();const limit=new FormData(event.currentTarget).get('limit');void preview(limit?Number(limit):undefined)}}><label>Unit limit <input name="limit" type="number" min="1" max="20" inputMode="numeric" placeholder="All eligible"/></label><button className="secondary" disabled={busy}>Generate plan</button></form>}>{!plan?<Empty>Generate a plan to compare coverage and review proposed deliveries.</Empty>:<><div className="comparison">{[['Nearest-center baseline',plan.baseline],['WinterAid optimizer',plan.optimized]].map(([title,r])=>{const result=r as Result;return <div className={'comparison-card '+(title==='WinterAid optimizer'?'optimal':'')} key={String(title)}><h3>{String(title)}</h3><strong>{result.allocated} / {result.allocated+result.unmet}</strong><p>Units allocated</p><ProgressIndicator value={result.allocated} max={result.allocated+result.unmet} label={String(title)+' allocation coverage'}/><p>{result.unmet} unmet · {nfmt(result.unitMeters)} unit-metres</p></div>})}</div><div className="table-wrap"><table><thead><tr><th>Origin</th><th>Destination</th><th>Units</th><th>Road distance</th></tr></thead><tbody>{plan.optimized.allocations.map((a,i)=><tr key={i}><td data-label="Origin">{centerName(a.centerId)}</td><td data-label="Destination">{shelterName(a.shelterId)}</td><td data-label="Items">{a.quantity}</td><td data-label="Road distance">{a.distanceM/1000} km</td></tr>)}</tbody></table></div><div className="approve"><span>Snapshot revision {plan.revision}{plan.maxUnits&&' · Up to '+plan.maxUnits+' units'}</span><button className="primary" disabled={busy||!plan.optimized.allocated||plan.revision!==data.campaign.revision} onClick={()=>command('approve',{revision:plan.revision,digest:plan.digest,...(plan.maxUnits?{maxUnits:plan.maxUnits}:{})})}>Approve plan</button></div></>}</Section><Section title="Requirements"><RequestList requests={data.requirements} itemName={itemName} shelterName={shelterName}/></Section></>}
            {view==='Deliveries'&&<>{taskList}</>}
            {view==='Activity'&&<AuditLog key={campaign+'-activity'} api={api} revision={data.campaign.revision} itemName={itemName} centerName={centerName}/>}
          </>}
          {role==='DONOR'&&view==='Overview'&&data.pledges.some(p=>p.status==='PLEDGED'||p.inTransitQty)&&<button className="role-action donor-resume" onClick={()=>setView('My donations')}>
            <span className="role-action-icon"><NavIcon name="My donations"/></span><span className="role-action-text"><strong>{data.pledges.some(p=>p.status==='PLEDGED')?'Donation drop-off pending':'Your donation is on the way'}</strong><small>Open Donations for the collection point and current status</small></span><span aria-hidden="true">›</span>
          </button>}
          {view==='Overview'&&role==='DONOR'&&<RoleHome title="Keep giving" detail="Find what shelters need and see the supplies you’ve already contributed." actions={[{label:'Explore shelter needs',detail:'See requested winter essentials',target:'Discover'},{label:'Your donation history',detail:'View drop-offs and confirmed arrivals',target:'My donations'},{label:'Community recognition',detail:'See your impact and leaderboard',target:'Profile'}]} navigate={navigate}/>}
          {view==='Discover'&&<Marketplace listings={data.listings} needs={data.globalRequirements} categories={data.categories} centers={data.centers} canDonate={member?.role==='DONOR'} onDonate={sku=>startPost(sku?{sku}:undefined)} onQuestion={askAbout}/>}
          {member?.role==='DONOR'&&view==='My donations'&&<Donations key={campaign+':'+(donationFocus||'list')} initialDonationId={donationFocus} data={data} api={api} mapsEnabled={data.mapsEnabled} busy={busy} command={command} onChat={openChat} onEdit={p=>startPost(p,true)} onAgain={p=>startPost(p)} onPost={()=>startPost()} onImpact={()=>setView('Profile')}/>}
          {member?.role==='DONOR'&&view==='Post'&&<PostDonation key={campaign+postDraft.key} data={data} busy={busy} api={api} command={command} seed={postDraft.seed} editing={postDraft.editing} onDone={()=>setView('My donations')}/>}

          {role==='SHELTER'&&view==='Overview'&&<RoleHome title={arrivalCount?'A delivery is waiting':'Manage shelter supplies'} detail={arrivalCount?'Open the delivery to verify the handover and confirm the count.':'Request goods, review deliveries or update your handover location.'} actions={[
            {label:nextShelterDelivery?'Track incoming delivery':'View deliveries',detail:nextShelterDelivery?'Open the current delivery and see its next milestone':'Incoming goods and receipt history',target:'Deliveries',count:arrivalCount,run:nextShelterDelivery?()=>{setTrackingId(nextShelterDelivery.id);setView('Deliveries')}:undefined},
            {label:'Request supplies',detail:'Submit a need or update quantities',target:'Requests'},
            {label:'Shelter location',detail:'Propose or correct the public handover pin',target:'Locations'},
          ]} navigate={setView}/>}
          {role==='SHELTER'&&view==='Locations'&&<ShelterLocationSetup key={campaign} api={api} command={command} busy={busy} mapsEnabled={data.mapsEnabled}/>}
          {role==='SHELTER'&&view==='Overview'&&assignedShelter&&<Section title="Supply fulfillment" action={<button className="text-button" type="button" onClick={()=>navigate('Requests')}>View requests <span aria-hidden="true">↗</span></button>}>
            {requestedUnits>0?<><p className="shelter-progress-summary"><strong>{nfmt(receivedUnits)} of {nfmt(requestedUnits)}</strong> requested units received</p><ProgressIndicator value={receivedUnits} max={requestedUnits} label="Shelter supply fulfillment"/></>:<p className="empty">Your shelter has no supply requests yet.</p>}
          </Section>}
          {role==='SHELTER'&&view==='Requests'&&<ShelterRequests key={campaign} requests={data.requirements} categories={data.categories} itemName={itemName} shelterName={shelterName} canRequest={assignedShelter} busy={busy} command={command}/>}
          {member?.role==='SHELTER'&&view==='Deliveries'&&<>{taskList}</>}
          {role==='VOLUNTEER'&&view==='Overview'&&<RoleHome title="Your next journey" detail="Check available work and track your current assignments." actions={[{label:'Browse deliveries',detail:'Available, assigned and completed journeys',target:'Deliveries',count:activeTasks.filter(task=>task.status==='OPEN').length},{label:'Messages',detail:'Keep in touch with your handover team',target:'Messages'},{label:'Contribution history',detail:'Your confirmed deliveries and helping points',target:'Profile'}]} navigate={navigate}/>}
          {role==='VOLUNTEER'&&view==='Deliveries'&&taskList}
          {view==='Setup'&&member?.role==='COORDINATOR'&&<CampaignSetup key={campaign} data={data} busy={busy} command={command} api={api}/>}
          {view==='Messages'&&<Messages key={campaign+data.member.sub} sessionKey={campaign+':'+(token||actor)} sub={data.member.sub} api={api} command={command} busy={busy} initialTarget={chatTarget} questionListingId={questionListingId} preferCoordinator={preferCoordinator} openAnnouncements={announcementFocus} notices={data.notices} noticeAction={noticeAction} relatedAction={relatedAction} onUnread={count=>setData(current=>current&&current.unreadMessages!==count?{...current,unreadMessages:count}:current)}/>}
          {view==='Support'&&<><Section title="Delivery help" detail="If goods or quantities do not match a task, contact your coordinator before confirming the handover."><button className="secondary" onClick={openSupportChat}>{member?.role==='COORDINATOR'?'Open handover conversations':'Message your coordinator'}</button></Section><Support key={campaign} profile={data.profile} requests={data.supportRequests} photosEnabled={data.photosEnabled} token={token} api={api} command={command} busy={busy}/></>}
            {role==='COORDINATOR'&&view==='Members'&&<Section title="Membership requests" detail="Check identity and contact ownership. Review shelter location proposals in Campaign setup → Maps, then approve membership here.">{!data.pendingMembers?.length?<Empty>No memberships waiting for review.</Empty>:data.pendingMembers.map(p=><form className="member-request" key={p.sub} onSubmit={e=>submitForm(e,'approve_member',f=>({sub:p.sub,shelterId:String(f.get('shelterId')||''),identityChecked:f.get('identityChecked')==='on',contactChecked:f.get('contactChecked')==='on'}))}><div><strong>{p.displayName}</strong><p>{p.email}</p><Badge value={p.role}/></div>{p.role==='SHELTER'&&<label>Verified shelter<select name="shelterId" defaultValue={p.preferredShelterId||''} required><option value="">Choose a verified shelter</option>{data.shelters.filter(s=>s.verified).map(s=><option value={s.id} key={s.id}>{s.name}</option>)}</select></label>}<label className="checkbox-label"><input type="checkbox" name="identityChecked" required/>Identity checked privately</label><label className="checkbox-label"><input type="checkbox" name="contactChecked" required/>Contact ownership checked</label><button className="primary" disabled={busy}>Approve membership</button></form>)}</Section>}
          {view==='Leaderboard'&&(data.rewards.eligible||role==='COORDINATOR')&&<Leaderboard key={campaign} data={data.rewards}/>}
          {view==='Profile'&&<>
            <Profile key={campaign} profile={data.profile} requests={data.supportRequests} photosEnabled={data.photosEnabled} token={token} api={api} command={command} busy={busy}/>
            <Section title="Campaign participation" action={<button className="secondary" type="button" onClick={()=>navigate('Campaigns')}>Browse campaigns</button>}>
              {directory?<ul className="profile-campaigns">{directory.campaigns.filter(entry=>entry.joined).map(entry=><li key={entry.id}><span><strong>{entry.name}</strong><small>{entry.role?label(entry.role):'Member'} · {entry.active?'Active':'Coordinator review pending'}</small></span>{entry.id===campaign?<span className="badge badge-normal">Selected</span>:<button className="text-button" type="button" disabled={busy} onClick={()=>selectCampaign(entry.id)}>Open campaign</button>}</li>)}</ul>:<p className="field-help">Campaign memberships are loading.</p>}
            </Section>
            <Rewards key={campaign+data.member.role} data={data.rewards} busy={busy} command={command} onLeaderboard={()=>navigate('Leaderboard')} onDownloadCertificate={downloadCertificate}/>
            <Section title="Email notifications" detail="Receive opt-in message and confirmed-delivery notifications. Private message contents stay inside WinterAid."><div className="preference-row"><div><strong>Campaign activity emails</strong><p>{data.emailEnabled?'Choose whether WinterAid emails you about campaign activity.':'Email notifications are awaiting AWS SES production access. In-app messages work now.'}</p></div><button className={'toggle '+(member?.emailNotifications?'on':'')} role="switch" aria-label="Campaign activity email notifications" aria-checked={!!member?.emailNotifications} disabled={busy||!data.emailEnabled} onClick={()=>command('preferences',{emailNotifications:!member?.emailNotifications})}><span/></button></div></Section>

            {member?.role==='COORDINATOR'&&<Section title="Campaign tools"><div className="account-tools"><button className="secondary" onClick={()=>setView('Setup')}>Campaign setup</button><button className="secondary" onClick={()=>setView('Allocation')}>Plan deliveries</button><button className="secondary" onClick={()=>setView('Members')}>Member approvals</button><button className="secondary" onClick={()=>setView('Discover')}>Explore campaign needs</button><button className="secondary" onClick={()=>setView('Activity')}>Campaign activity</button></div></Section>}
            {role==='SHELTER'&&<Section title="Shelter location"><button className="secondary" onClick={()=>setView('Locations')}>Review handover address</button></Section>}
            <Section title="Need help?"><button className="secondary full" onClick={()=>setView('Support')}>Open Support</button></Section>
            {!local&&<button className="secondary full" onClick={signOut}>Sign out of WinterAid</button>}
          </>}
          {view==='Overview'&&<RecentUpdates notices={data.notices} onOpen={openNotifications} noticeAction={noticeAction}/>}
        </>}</Suspense>
        </div>
        <footer>WinterAid · {isLive?'Live campaign':data?'Practice campaign':'Campaign workspace'}</footer>
    {operationFeedback&&<div className="operation-toast" role="status"><span className="operation-tick" aria-hidden="true">✓</span><strong>{operationFeedback}</strong><button type="button" className="icon-button" aria-label="Dismiss confirmation" onClick={()=>setOperationFeedback('')}>×</button></div>}
    {deliveryAlert&&<IncomingDeliveryDialog alert={deliveryAlert} item={itemName(deliveryAlert.sku)} center={centerName(deliveryAlert.centerId)} onTrack={()=>void handleDeliveryAlert(deliveryAlert,true)} onDismiss={()=>void handleDeliveryAlert(deliveryAlert,false)} busy={busy}/>}
    {intakeReview&&!trackingId&&<Modal title="Donation receipt needs review" onClose={()=>setIntakeReviewId(undefined)} layout="drawer"><div className="item-detail-body"><p>The donor checked in at the collection point. Inspect and count the goods before recording the receipt.</p>{error&&<p role="alert" className="alert">{error}</p>}<IntakeQueue key={intakeReview.id} pledges={[intakeReview]} itemName={itemName} centerName={centerName} busy={busy} command={command} onReceived={()=>setIntakeReviewId(undefined)}/><button type="button" className="secondary" onClick={()=>setIntakeReviewId(undefined)}>Review later</button></div></Modal>}
  </AppShell>
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
if(import.meta.env.PROD&&'serviceWorker' in navigator){
  window.addEventListener('load',()=>{void navigator.serviceWorker.register('/sw.js').catch(()=>{})},{once:true});
}
