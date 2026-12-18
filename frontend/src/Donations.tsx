import {useEffect,useMemo,useRef,useState} from 'react';
import type {FormEvent} from 'react';
import {PhotoPicker,uploadPhotos} from './PhotoPicker';
import {AwsMapView} from './AwsMaps';
import {Gallery,Modal,friendly} from './ItemUI';
import type {Api,Category,ChatTarget,Command,Need,Notice,Pledge,Place} from './types';
export function donationState(p:Pledge){if(p.status==='WITHDRAWN')return 'Withdrawn';if(p.accepted>0&&(p.deliveredQty||0)>=p.accepted)return 'Delivered';if(p.deliveredQty)return 'Part delivered';if(p.inTransitQty)return 'On the way';if(p.reservedQty)return 'Delivery arranged';if(p.status==='RECEIVED')return p.accepted?'At collection point':'Intake closed';return 'Awaiting intake'}
export function DonationCards({pledges,categories,centers,onChat,onEdit,onAgain,command,busy=false,ownerActions=false,api,initialDonationId}:{pledges:Pledge[];categories:Category[];centers:Place[];onChat?:(target:ChatTarget)=>void;onEdit?:(p:Pledge)=>void;onAgain?:(p:Pledge)=>void;command?:Command;busy?:boolean;ownerActions?:boolean;api?:Api;initialDonationId?:string}){
 const [selected,setSelected]=useState<string|null>(initialDonationId??null);const [mapOpen,setMapOpen]=useState(false);const current=pledges.find(p=>p.id===selected);const category=(id:string)=>categories.find(c=>c.id===id);const center=(id:string)=>centers.find(c=>c.id===id);
 if(!pledges.length)return <div className="empty"><h3>No donations here yet.</h3><p>Your actual posts and recorded handovers will appear here.</p></div>;
 return <><div className="order-cards">{pledges.map(p=><article className="donation-order-card" key={p.id}><button className="order-image" onClick={()=>{setSelected(p.id);setMapOpen(false)}} aria-label={'View '+(p.title||'donation')}>{p.photos?.[0]?<img src={p.photos[0]} alt={p.title||'Donation'} loading="lazy"/>:<span aria-hidden="true">◇</span>}</button><div className="order-card-info"><span key={donationState(p)} className="order-status status-motion">{donationState(p)}</span><h3>{p.title||category(p.sku)?.name||friendly(p.sku)}</h3><p>{p.pledged} {category(p.sku)?.unit||'items'} offered · {center(p.centerId)?.name}</p><small>#{p.id.slice(0,8)}{p.createdAt?' · '+new Date(p.createdAt).toLocaleDateString():''}</small>{!!p.deliveredQty&&<p className="earned-points">✦ {p.deliveredQty} confirmed delivered</p>}<div className="card-actions"><button className="secondary small" onClick={()=>{setSelected(p.id);setMapOpen(false)}}>Track & details</button>{onChat&&<button className="text-button" onClick={()=>onChat({kind:'DONATION',entityId:p.id})}>Chat about this donation</button>}{ownerActions&&p.status==='PLEDGED'&&onEdit&&<button className="text-button" onClick={()=>onEdit(p)}>Edit</button>}</div></div></article>)}</div>{current&&<Modal title={current.title||'Your donation'} onClose={()=>setSelected(null)}><Gallery photos={current.photos||[]} title={current.title||'Donation'}/><div className="item-detail-body"><div className="item-detail-heading"><span className="order-status">{donationState(current)}</span><span>#{current.id.slice(0,8)}</span></div><p className="donation-description">{current.description}</p><p>{category(current.sku)?.name} · {friendly(current.condition||'NEEDS_INSPECTION')}</p><div className="receipt-counts"><div><strong>{current.pledged}</strong><small>Offered</small></div><div><strong>{current.accepted}</strong><small>Accepted</small></div><div><strong>{current.inTransitQty||0}</strong><small>On the way</small></div><div><strong>{current.deliveredQty||0}</strong><small>Receipt confirmed</small></div></div><h3>Collection handover</h3><p><strong>{center(current.centerId)?.name}</strong><br/>{center(current.centerId)?.address}</p>{api&&center(current.centerId)?.coordinatesVerified&&<><button className="secondary small" onClick={()=>setMapOpen(!mapOpen)}>{mapOpen?'Hide collection map':'Show collection point on map'}</button>{mapOpen&&<AwsMapView api={api} places={[{...center(current.centerId)!,kind:'CENTER'}]} showAddresses={false}/>}</>}{current.status==='PLEDGED'&&<p className="next-action">Next: bring the actual goods to this collection point. The coordinator must inspect and count them before delivery can be arranged.</p>}{ownerActions&&command&&current.status==='PLEDGED'&&(current.dropOffRequestedAt?<p className="verified-label" role="status">Checked in · waiting for the coordinator's receipt</p>:<button type="button" className="primary" disabled={busy} onClick={()=>void command('check_in_donation',{id:current.id})}>I’m at the collection point</button>)}{current.status==='WITHDRAWN'&&<p>This post was withdrawn before intake. It added no stock or points.</p>}{current.status==='RECEIVED'&&<p>Intake: {current.accepted} accepted, {current.rejected||0} rejected, {current.unreceived||0} not handed over. Accepted goods remain traceable to this donation.</p>}<h3>Delivery tracking</h3>{!current.tracking?.length?<p className="field-help">{current.status==='RECEIVED'?'No delivery is assigned to this donation yet.':'Delivery tracking starts after physical intake and allocation.'}</p>:current.tracking.map(t=><div className="parcel-detail" key={t.id}><div><strong>{t.quantity} {category(current.sku)?.unit||'items'} → {t.shelterName}</strong><span className="order-status">{friendly(t.status)}</span></div>{t.volunteerName&&<p>Volunteer: {t.volunteerName}</p>}<div className="parcel-steps">{['OPEN','CLAIMED','PICKED_UP','ARRIVED','COMPLETED'].map((status,i)=><span className={i<=['OPEN','CLAIMED','PICKED_UP','ARRIVED','COMPLETED'].indexOf(t.status)?'done':''} key={status}>{['Allocated','Claimed','Collected','Arrived','Receipt confirmed'][i]}</span>)}</div>{t.handoverVerifiedAt&&<p className="verified-label">✓ Recipient handover code verified</p>}{onChat&&<button className="secondary small" onClick={()=>{onChat({kind:'TASK',entityId:t.id});setSelected(null)}}>Open delivery chat</button>}</div>)}{(current.deliveredQty||0)>0&&<div className="donation-thanks">♡ Thank you. {current.deliveredQty} donated {category(current.sku)?.unit||'items'} reached a shelter with a confirmed receipt. Your earned points are in Profile.</div>}<div className="detail-actions">{onChat&&<button className="primary" onClick={()=>{onChat({kind:'DONATION',entityId:current.id});setSelected(null)}}>Message about this donation</button>}{ownerActions&&onAgain&&<button className="secondary" onClick={()=>{onAgain(current);setSelected(null)}}>Donate something similar</button>}{ownerActions&&current.status==='PLEDGED'&&onEdit&&<button className="secondary" onClick={()=>{onEdit(current);setSelected(null)}}>Edit post</button>}{ownerActions&&command&&current.status!=='WITHDRAWN'&&(current.status==='PLEDGED'||current.accepted-Number(current.reservedQty||0)-Number(current.inTransitQty||0)-Number(current.deliveredQty||0)>0)&&<button className="text-button" disabled={busy} onClick={()=>command('listing_visibility',{id:current.id,enabled:!current.listingVisible})}>{current.listingVisible?'Hide from Discover':'Publish item photos on Discover'}</button>}{ownerActions&&command&&current.status==='PLEDGED'&&<button className="text-button danger-text" disabled={busy} onClick={async()=>{if(window.confirm('Withdraw this donation before intake? No goods will be added to stock.'))await command('withdraw_pledge',{id:current.id})}}>Withdraw post</button>}</div></div></Modal>}</>
}
export function Donations({data,busy,api,mapsEnabled=false,command,onChat,onAgain,onEdit,onPost,onImpact,initialDonationId}:{data:{categories:Category[];globalRequirements:Need[];pledges:Pledge[];centers:Place[];notices:Notice[];photosEnabled:boolean};busy:boolean;api:Api;command:Command;onChat?:(target:ChatTarget)=>void;onAgain?:(p:Pledge)=>void;onEdit?:(p:Pledge)=>void;onPost?:()=>void;onImpact?:()=>void;mapsEnabled?:boolean;initialDonationId?:string}){
 const [filter,setFilter]=useState(initialDonationId?'all':'active');const [search,setSearch]=useState('');const appreciation=data.notices.filter(n=>n.kind==='DELIVERY_CONFIRMED');
 const done=(p:Pledge)=>p.status==='WITHDRAWN'||p.status==='RECEIVED'&&((p.deliveredQty||0)>=p.accepted);
 const visible=data.pledges.filter(p=>(filter==='all'||filter==='past'?filter==='all'||done(p):!done(p))&&[p.title,p.id,data.categories.find(c=>c.id===p.sku)?.name].join(' ').toLowerCase().includes(search.toLowerCase())).sort((a,b)=>(b.createdAt||0)-(a.createdAt||0));
 return <>{!!appreciation.length&&<section className="panel appreciation-card"><span className="eyebrow">YOUR IMPACT, CONFIRMED</span><h2>A little warmth went a long way.</h2><p>{appreciation[0].text}</p>{onImpact&&<button className="secondary" onClick={onImpact}>View my Profile points →</button>}</section>}<section className="panel donation-history"><div className="panel-head"><div><h2>Your donations</h2><p>Every post, handover and confirmed receipt in this campaign.</p></div>{onPost&&<button className="primary" onClick={onPost}>＋ Donate</button>}</div><div className="section-tabs" role="tablist" aria-label="Donation history">{[['active','In progress'],['past','Previous donations'],['all','All posts']].map(([key,name])=><button role="tab" key={key} aria-selected={filter===key} onClick={()=>setFilter(key)}>{name}</button>)}</div><label className="history-search"><span className="sr-only">Search your donations</span><input type="search" placeholder="Search donation title, category or ID" value={search} onChange={e=>setSearch(e.target.value)}/></label><DonationCards initialDonationId={initialDonationId} pledges={visible} categories={data.categories} centers={data.centers} command={command} busy={busy} api={mapsEnabled?api:undefined} ownerActions onChat={onChat} onAgain={onAgain} onEdit={onEdit}/></section></>
}
export function PostDonation({data,busy,api,command,seed,editing=false,onDone}:{data:{categories:Category[];centers:Place[];photosEnabled:boolean};busy:boolean;api:Api;command:Command;seed?:Partial<Pledge>;editing?:boolean;onDone:()=>void}){
  const [step,setStep]=useState(0);
  const [sku,setSku]=useState(seed?.sku||'');
  const [title,setTitle]=useState(seed?.title||'');
  const [description,setDescription]=useState(seed?.description||'');
  const [quantity,setQuantity]=useState(editing?String(seed?.pledged||''):'');
  const [condition,setCondition]=useState(seed?.condition||'CLEAN_USABLE');
  const [centerId,setCenterId]=useState(seed?.centerId||'');
  const [published,setPublished]=useState(seed?.listingVisible??true);
  const [files,setFiles]=useState<File[]>([]);
  const [existing,setExisting]=useState(editing?seed?.photoKeys||[]:[]);
  const [keys,setKeys]=useState<string[]|null>(null);
  const [uploading,setUploading]=useState(false);
  const [error,setError]=useState('');
  const heading=useRef<HTMLHeadingElement>(null);
  const moved=useRef(false);
  const previews=useMemo(()=>step===2?files.map(file=>URL.createObjectURL(file)):[],[files,step]);
  useEffect(()=>()=>previews.forEach(url=>URL.revokeObjectURL(url)),[previews]);
  useEffect(()=>{if(moved.current)heading.current?.focus()},[step]);
  const category=data.categories.find(item=>item.id===sku);
  const fixedCenter=data.centers.length===1?data.centers[0]:undefined;
  const center=fixedCenter??data.centers.find(place=>place.id===centerId);
  const stepTitles=['What are you giving?','Photos and drop-off','Check your donation'];

  function go(next:number){moved.current=true;setStep(next);setError('')}
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(step<2){go(step+1);return}
    if(busy||uploading||!center)return;
    setUploading(true);setError('');
    try{
      const uploaded=keys??await uploadPhotos(files,api);
      setKeys(uploaded);
      const body={sku,title,description,qty:Number(quantity),condition,centerId:center.id,listingVisible:published,photoKeys:[...existing,...uploaded],...(editing?{id:seed?.id||''}:{})};
      if(await command(editing?'edit_pledge':'pledge',body))go(3);
    }catch(reason){setError((reason as Error).message)}finally{setUploading(false)}
  }
  if(step===3)return <section className="panel posting-success" role="status">
    <span className="success-orbit" aria-hidden="true"><span>✓</span></span><h2 ref={heading} tabIndex={-1}>{editing?'Donation updated':'Donation posted'}</h2>
    <p>Bring the goods to <strong>{center?.name}</strong>. The coordinator will check what can be accepted and arrange deliveries against shelter needs.</p>
    {center?.address&&<p>{center.address}</p>}
    <p className="field-help">Points arrive after the shelter confirms receipt.</p><button className="primary" type="button" onClick={onDone}>View my donations →</button>
  </section>;
  return <section className="panel donation-composer">
    <div className="panel-head"><div><h2>{editing?'Edit your donation':'Post a donation'}</h2><p>Tell the campaign what you can bring to the collection center.</p></div></div>
    <ol className="posting-steps" aria-label="Donation steps">{['The item','Photos & handover','Review & post'].map((name,index)=><li className={step===index?'current':step>index?'done':''} aria-current={step===index?'step':undefined} key={name}><span aria-hidden="true">{step>index?'✓':index+1}</span>{name}</li>)}</ol>
    {!data.centers.length&&<p className="empty">The coordinator needs to set a checked collection point before you can post.</p>}
    {fixedCenter&&<div className="campaign-dropoff donation-dropoff"><small>Donation drop-off</small><strong>{fixedCenter.name}</strong><p>{fixedCenter.address}</p></div>}
    <form className="setup-form" aria-busy={uploading||busy} onSubmit={submit}>
      <h3 ref={heading} tabIndex={-1}>{stepTitles[step]}</h3>
      {step===0&&<>
        <label>Category<select value={sku} onChange={event=>setSku(event.target.value)} required><option value="">Choose an item category</option>{data.categories.filter(option=>option.active).map(option=><option value={option.id} key={option.id}>{option.group} / {option.name}</option>)}</select></label>
        <label>Title<input required maxLength={100} value={title} onChange={event=>setTitle(event.target.value)} placeholder="For example, clean wool blankets"/></label>
        <label>Description<textarea required minLength={10} maxLength={1500} rows={4} value={description} onChange={event=>setDescription(event.target.value)} placeholder="Mention sizes, condition and what is included."/></label>
        <div className="setup-form-row"><label>Actual quantity ({category?.unit||'items'})<input type="number" inputMode="numeric" required min={1} max={10000} value={quantity} onChange={event=>setQuantity(event.target.value)}/></label><label>Condition<select value={condition} onChange={event=>setCondition(event.target.value)}><option value="CLEAN_USABLE">Clean and usable</option><option value="NEEDS_INSPECTION">Needs coordinator inspection</option></select></label></div>
      </>}
      {step===1&&<>
        {existing.length>0&&<div className="existing-photos"><p>{existing.length} existing photos will be kept.</p><button className="text-button" type="button" onClick={()=>setExisting([])}>Remove existing photos</button></div>}
        {data.photosEnabled&&existing.length<6&&<><PhotoPicker files={files} label="Add item photos" max={6-existing.length} onChange={value=>{setFiles(value);setKeys(null)}} disabled={uploading||busy}/><p className="field-help">Keep faces, IDs and personal information out of item photos.</p></>}
        {!fixedCenter&&<><label>Collection point<select value={centerId} onChange={event=>setCenterId(event.target.value)} required><option value="">Choose your collection point</option>{data.centers.map(place=><option value={place.id} key={place.id}>{place.name}</option>)}</select></label>{center?.address&&<p className="next-action">{center.address}</p>}</>}
        <label className="checkbox-label"><input type="checkbox" checked={published} onChange={event=>setPublished(event.target.checked)}/>Show the item photos and description in the campaign’s Explore feed.</label>
      </>}
      {step===2&&<div className="post-review">
        {(existing.length>0||previews.length>0)&&<Gallery photos={[...(existing.length?seed?.photos||[]:[]),...previews]} title={title}/>}
        <h4>{title}</h4><p>{description}</p><dl className="donation-review-facts"><div><dt>Quantity</dt><dd>{quantity} {category?.unit||'items'}</dd></div><div><dt>Condition</dt><dd>{friendly(condition)}</dd></div><div><dt>Listing</dt><dd>{published?'Visible in Explore':'Private handover team'}</dd></div></dl>
        {!fixedCenter&&<p><strong>{center?.name}</strong><br/>{center?.address}</p>}
        <p className="next-action">The coordinator checks goods at drop-off. A shelter confirms receipt after delivery.</p>
      </div>}
      {error&&<div className="alert" role="alert">{error}</div>}
      <div className="composer-actions">{step>0&&<button className="secondary" type="button" disabled={busy||uploading} onClick={()=>go(step-1)}>Back</button>}<button className="primary" disabled={busy||uploading||!data.centers.length}>{uploading?'Saving donation…':step===2?(editing?'Save changes':'Post donation'):'Continue →'}</button></div>
    </form>
  </section>;
}
