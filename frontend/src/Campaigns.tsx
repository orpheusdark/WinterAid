import {useRef,useState} from 'react';
import type {FormEvent} from 'react';
import {PhotoPicker,uploadPhotos} from './PhotoPicker';
import type {Api,CommandBody} from './types';
export type CampaignEntry={id:string;name:string;description:string;status:string;role:string|null;active:boolean;joined:boolean;coverUrl?:string|null;collectionCenter?:{id:string;name:string;address:string}|null};
export type CampaignSummary={createdAt?:number;confirmed?:number;confirmedLabel:string;outstanding?:number};
export type CampaignDirectory={campaigns:CampaignEntry[];canCreate:boolean;coverUploadsEnabled?:boolean;rootCampaignId?:string};

export function CampaignCover({url}:{url?:string|null}){
  const [failed,setFailed]=useState<string>();
  return <div className="campaign-cover">{url&&failed!==url
    ?<img src={url} alt="" loading="lazy" decoding="async" onError={()=>setFailed(url)}/>
    :<img className="campaign-cover-mark" src="/brand-mark.svg" alt=""/>}</div>;
}

export function Campaigns({directory,selected,busy,api,onJoined,onSelect,reload,current}:{directory:CampaignDirectory|null;selected:string;busy:boolean;api:Api;onJoined:(id:string)=>Promise<void>;onSelect:(id:string)=>void;reload:()=>Promise<void>;current?:CampaignSummary}){
  const [working,setWorking]=useState(false);
  const [error,setError]=useState('');
  const [createError,setCreateError]=useState('');
  const [search,setSearch]=useState('');
  const [scope,setScope]=useState<'all'|'joined'|'open'>('all');
  const [coverFiles,setCoverFiles]=useState<File[]>([]);
  const uploaded=useRef<{file:File;key:string}|null>(null);
  const pending=useRef<{body:string;key:string}|null>(null);
  const campaigns=directory?.campaigns??[];
  const needle=search.trim().toLowerCase();
  const visible=campaigns.filter(c=>{
    if(scope==='joined'&&!c.joined)return false;
    if(scope==='open'&&(c.joined||c.status!=='ACTIVE'))return false;
    return `${c.name} ${c.description} ${c.collectionCenter?.name??''} ${c.collectionCenter?.address??''}`.toLowerCase().includes(needle);
  }).sort((a,b)=>Number(b.id===selected)-Number(a.id===selected)||Number(b.joined)-Number(a.joined));

  async function mutate(path:string,body:CommandBody){
    const signature=JSON.stringify([path,body]);
    const key=pending.current?.body===signature?pending.current.key:crypto.randomUUID();
    pending.current={body:signature,key};
    return api<{id?:string}>(path,'POST',body,key);
  }
  async function run(action:()=>Promise<void>,showError=setError){
    if(busy||working)return;
    setWorking(true);showError('');
    try{await action();pending.current=null}catch(e){showError((e as Error).message)}finally{setWorking(false)}
  }

  function createCampaign(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    const form=e.currentTarget;
    const fields=new FormData(form);
    void run(async()=>{
      const body:CommandBody={name:String(fields.get('name')),description:String(fields.get('description')),
        centerName:String(fields.get('centerName')),centerAddress:String(fields.get('centerAddress')),centerChecked:fields.get('centerChecked')==='on'};
      if(directory?.coverUploadsEnabled){
        const file=coverFiles[0];
        if(!file)throw new Error('Choose a campaign cover photo.');
        const root=encodeURIComponent(directory.rootCampaignId||selected);
        const rootApi:Api=(path,method,body,key)=>api(`/v1/campaigns/${root}${path}`,method,body,key);
        if(uploaded.current?.file!==file){
          const [key]=await uploadPhotos([file],rootApi,'campaign-covers');
          uploaded.current={file,key};
        }
        body.coverKey=uploaded.current.key;
      }
      const result=await mutate('/v1/campaigns',body);
      await reload();
      form.reset();setCoverFiles([]);uploaded.current=null;
      if(result.id)onSelect(result.id);
    },setCreateError);
  }

  return <div className="campaign-directory">
    {error&&<div className="alert" role="alert">{error}</div>}
    <section className="panel campaign-browser">
      <div className="panel-head"><div><h2>Browse campaigns</h2><p>Switch to a campaign you joined or find another relief drive.</p></div><button className="secondary small" disabled={busy||working} onClick={()=>reload().catch(e=>setError(e.message))}>Refresh</button></div>
      <label className="campaign-search"><span className="sr-only">Search campaigns</span><input type="search" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search campaigns"/></label>
      <div className="campaign-filter" aria-label="Campaign filters">{(['all','joined','open'] as const).map(filter=><button key={filter} type="button" aria-pressed={scope===filter} onClick={()=>setScope(filter)}>{filter==='all'?'All campaigns':filter==='joined'?'Joined':'Open to join'}</button>)}</div>
      {!directory?<div className="empty">Loading campaigns…</div>:!visible.length?<div className="empty">No campaigns match this view.{(needle||scope!=='all')&&<button className="text-button" onClick={()=>{setSearch('');setScope('all')}}>Clear filters</button>}</div>:<div key={scope} className="campaign-grid motion-reveal">{visible.map(c=><article className={'campaign-card '+(c.id===selected?'current':'')} key={c.id}>
        <CampaignCover url={c.coverUrl}/>
        <div className="campaign-card-body">
          <div className="campaign-card-tags"><span className="badge badge-normal">{c.status==='ACTIVE'?'Active':c.status.toLowerCase()}</span>{(c.id===selected||c.joined)&&<span className="category-chip">{c.id===selected?'Selected':'Joined'}</span>}</div>
          <h3>{c.name}</h3>{c.description&&<p className="campaign-description">{c.description}</p>}
          {c.collectionCenter&&<div className="campaign-dropoff"><small>Donation drop-off</small><strong>{c.collectionCenter.name}</strong><p>{c.collectionCenter.address}</p></div>}
          {c.id===selected&&current&&<dl className="campaign-card-metrics">
            {current.createdAt!==undefined&&<div><dt>Started</dt><dd>{new Date(current.createdAt).toLocaleDateString(undefined,{dateStyle:'medium'})}</dd></div>}
            {current.confirmed!==undefined&&<div><dt>{current.confirmedLabel}</dt><dd>{current.confirmed}</dd></div>}
            {current.outstanding!==undefined&&<div><dt>Open requests</dt><dd>{current.outstanding}</dd></div>}
          </dl>}
          <div className="campaign-card-action">{c.joined?<><p className="field-help">{c.active?c.role?.toLowerCase():'Coordinator review pending'}</p><button className="secondary" disabled={busy||working} onClick={()=>onSelect(c.id)}>Open campaign ›</button></>:c.status==='ACTIVE'&&<details className="campaign-join"><summary>Join campaign</summary><form className="setup-form" onSubmit={e=>{e.preventDefault();const role=String(new FormData(e.currentTarget).get('role'));void run(async()=>{await mutate('/v1/campaigns/'+encodeURIComponent(c.id)+'/join',{role});await onJoined(c.id)})}}><label>Join as<select name="role"><option value="DONOR">Donor</option><option value="VOLUNTEER">Volunteer</option><option value="SHELTER">Shelter representative</option></select></label><p className="field-help">Volunteers and shelter representatives require coordinator approval.</p><button className="primary" disabled={busy||working}>Confirm membership</button></form></details>}</div>
        </div>
      </article>)}</div>}
    </section>
    {directory?.canCreate&&<details className="panel campaign-create"><summary>Create a campaign</summary>
      <form className="setup-form" onSubmit={createCampaign}>
        <label>Campaign name<input name="name" required maxLength={80}/></label>
        <label>Description<textarea name="description" maxLength={500} rows={3}/></label>
        {directory.coverUploadsEnabled&&<PhotoPicker files={coverFiles} max={1} label="Campaign cover photo (required)" onChange={setCoverFiles} disabled={busy||working}/>}
        <fieldset className="campaign-center-fields"><legend>Fixed collection center</legend>
          <p className="field-help">Donors drop off items here and volunteers pick up supplies for shelters here.</p>
          <label>Collection center name<input name="centerName" required maxLength={100}/></label>
          <label>Public drop-off address<textarea name="centerAddress" required minLength={5} maxLength={300} rows={2}/></label>
          <label className="checkbox-label"><input name="centerChecked" type="checkbox" required/>I checked this address and have permission to use it for handovers.</label>
        </fieldset>
        {createError&&<p className="danger-text" role="alert">{createError}</p>}
        <button className="primary" disabled={busy||working}>Create campaign</button>
      </form>
    </details>}
  </div>;
}
