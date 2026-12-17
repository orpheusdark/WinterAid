import {useRef,useState} from 'react';
import type {Api,CommandBody} from './types';
export type CampaignEntry={id:string;name:string;description:string;status:string;role:string|null;active:boolean;joined:boolean};
export type CampaignDirectory={campaigns:CampaignEntry[];canCreate:boolean};

export function Campaigns({directory,selected,busy,api,onJoined,onSelect,reload}:{directory:CampaignDirectory|null;selected:string;busy:boolean;api:Api;onJoined:(id:string)=>Promise<void>;onSelect:(id:string)=>void;reload:()=>Promise<void>}){
  const [working,setWorking]=useState(false);
  const [error,setError]=useState('');
  const [search,setSearch]=useState('');
  const [scope,setScope]=useState<'all'|'joined'|'open'>('all');
  const pending=useRef<{body:string;key:string}|null>(null);
  const campaigns=directory?.campaigns??[];
  const active=campaigns.find(c=>c.id===selected);
  const needle=search.trim().toLowerCase();
  const visible=campaigns.filter(c=>{
    if(scope==='joined'&&!c.joined)return false;
    if(scope==='open'&&(c.joined||c.status!=='ACTIVE'))return false;
    return `${c.name} ${c.description||''}`.toLowerCase().includes(needle);
  }).sort((a,b)=>Number(b.id===selected)-Number(a.id===selected)||Number(b.joined)-Number(a.joined));

  async function mutate(path:string,body:CommandBody){
    const signature=JSON.stringify([path,body]);
    const key=pending.current?.body===signature?pending.current.key:crypto.randomUUID();
    pending.current={body:signature,key};
    return api<{id?:string}>(path,'POST',body,key);
  }
  async function run(action:()=>Promise<void>){
    if(busy||working)return;
    setWorking(true);setError('');
    try{await action();pending.current=null}catch(e){setError((e as Error).message)}finally{setWorking(false)}
  }

  return <div className="campaign-directory">
    {error&&<div className="alert" role="alert">{error}</div>}
    {active?.joined&&<section className="campaign-current-card"><div><small>SELECTED CAMPAIGN</small><h2>{active.name}</h2><p>{active.active?'Your work and messages are scoped to this campaign.':'Membership review pending'}</p></div><button className="secondary" disabled={busy||working} onClick={()=>onSelect(active.id)}>Continue ›</button></section>}
    <section className="panel campaign-browser">
      <div className="panel-head"><div><h2>Browse campaigns</h2><p>Switch to a campaign you joined or find another relief drive.</p></div><button className="secondary small" disabled={busy||working} onClick={()=>reload().catch(e=>setError(e.message))}>Refresh</button></div>
      <label className="campaign-search"><span className="sr-only">Search campaigns</span><input type="search" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search campaigns"/></label>
      <div className="campaign-filter" aria-label="Campaign filters">{(['all','joined','open'] as const).map(filter=><button key={filter} type="button" aria-pressed={scope===filter} onClick={()=>setScope(filter)}>{filter==='all'?'All campaigns':filter==='joined'?'Joined':'Open to join'}</button>)}</div>
      {!directory?<div className="empty">Loading campaigns…</div>:!visible.length?<div className="empty">No campaigns match this view.{(needle||scope!=='all')&&<button className="text-button" onClick={()=>{setSearch('');setScope('all')}}>Clear filters</button>}</div>:<div key={scope} className="campaign-grid motion-reveal">{visible.map(c=><article className={'campaign-card '+(c.id===selected?'current':'')} key={c.id}>
        <span className="category-chip">{c.id===selected?'Selected':c.joined?'Joined':c.status==='ACTIVE'?'Open to join':c.status.toLowerCase()}</span><h3>{c.name}</h3>{c.description&&<p>{c.description}</p>}
        {c.joined?<><p className="field-help">{c.role?.toLowerCase()} · {c.active?'Membership active':'Coordinator review pending'}</p><button className="secondary" disabled={busy||working} onClick={()=>onSelect(c.id)}>Open campaign ›</button></>:c.status==='ACTIVE'&&<details className="campaign-join"><summary>Join campaign</summary><form className="setup-form" onSubmit={e=>{e.preventDefault();const role=String(new FormData(e.currentTarget).get('role'));void run(async()=>{await mutate('/v1/campaigns/'+encodeURIComponent(c.id)+'/join',{role});await onJoined(c.id)})}}><label>Join as<select name="role"><option value="DONOR">Donor</option><option value="VOLUNTEER">Volunteer</option><option value="SHELTER">Shelter representative</option></select></label><p className="field-help">Volunteers and shelter representatives require coordinator approval.</p><button className="primary" disabled={busy||working}>Confirm membership</button></form></details>}
      </article>)}</div>}
    </section>
    {directory?.canCreate&&<details className="panel campaign-create"><summary>Create a campaign</summary><form className="setup-form" onSubmit={e=>{e.preventDefault();const form=e.currentTarget;const f=new FormData(form);void run(async()=>{const result=await mutate('/v1/campaigns',{name:String(f.get('name')),description:String(f.get('description'))});await reload();form.reset();if(result.id)onSelect(result.id)})}}><label>Campaign name<input name="name" required maxLength={80}/></label><label>Description<textarea name="description" maxLength={500} rows={3}/></label><button className="primary" disabled={busy||working}>Create campaign</button></form></details>}
  </div>;
}
