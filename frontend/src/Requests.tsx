import {useState} from 'react';
import type {FormEvent} from 'react';
import {ProgressIndicator} from './Dashboard';
import type {Category,Command} from './types';

export type Requirement={id:string;shelterId:string;sku:string;target:number;priority:string;received:number;externalReceived:number;committed:number;need:number;allocatable:number;overcommit:number;cancelledAt?:number};
const priorities={NORMAL:'Normal',HIGH:'High',CRITICAL:'Critical'};
const priorityName=(priority:string)=>priorities[priority as keyof typeof priorities]??priority;

export function PriorityBadge({priority}:{priority:string}){
  return <span className={'badge badge-'+priority.toLowerCase()}>{priorityName(priority)}</span>;
}

function RequestProgress({request,name}:{request:Requirement;name:string}){
  const received=request.received+request.externalReceived;
  return <><span className="request-received">{received} of {request.target} received</span><ProgressIndicator value={received} max={request.target} label={name+' fulfillment'}/></>;
}

export function RequestList({requests,itemName,shelterName,command,busy=false}:{requests:Requirement[];itemName:(id:string)=>string;shelterName:(id:string)=>string;command?:Command;busy?:boolean}){
  const [filter,setFilter]=useState<'active'|'fulfilled'|'all'>('active');
  const [priority,setPriority]=useState('');
  const [search,setSearch]=useState('');
  const [expanded,setExpanded]=useState<string>();
  const needle=search.trim().toLocaleLowerCase();
  const visible=requests.filter(item=>(filter==='all'||(filter==='active'?item.need>0:item.need===0&&!item.cancelledAt))&&(!priority||priority===item.priority)&&
    `${itemName(item.sku)} ${shelterName(item.shelterId)}`.toLocaleLowerCase().includes(needle));
  const selected=visible.find(request=>request.id===expanded&&request.need>0);
  function status(request:Requirement){
    if(request.cancelledAt)return <span className="badge">Cancelled</span>;
    return request.overcommit?<span className="badge badge-critical">{request.overcommit} excess committed</span>:<span className={'badge '+(request.need===0?'badge-normal':'')}>{request.need===0?'Fulfilled':'Active'}</span>;
  }
  return <div className="requests-view">
    <div className="request-toolbar">
      <div className="request-filters" aria-label="Filter by request status">{(['active','fulfilled','all'] as const).map(option=><button type="button" key={option} aria-pressed={option===filter} onClick={()=>setFilter(option)}>{option==='active'?'Active':option==='fulfilled'?'Fulfilled':'All requests'}</button>)}</div>
      <label><span className="sr-only">Search requests</span><input type="search" value={search} onChange={event=>setSearch(event.target.value)} placeholder="Search supplies or shelters"/></label>
      <label><span className="sr-only">Filter by priority</span><select value={priority} onChange={event=>setPriority(event.target.value)}><option value="">All priorities</option>{Object.keys(priorities).map(option=><option value={option} key={option}>{priorityName(option)}</option>)}</select></label>
    </div>
    {!visible.length?<p className="empty">{requests.length?'No requests match these filters.':'There are no supply requests yet.'}</p>:<>
      <div className="request-table"><table><thead><tr><th scope="col">Request</th><th scope="col">Priority</th><th scope="col">Fulfillment</th><th scope="col">Needed</th><th scope="col">Committed</th><th scope="col">Unallocated</th><th scope="col">Status</th>{command&&<th scope="col">Action</th>}</tr></thead><tbody>
        {visible.map(request=><tr key={request.id}><th scope="row"><strong>{itemName(request.sku)}</strong><small>{shelterName(request.shelterId)}</small></th><td><PriorityBadge priority={request.priority}/></td><td><RequestProgress request={request} name={itemName(request.sku)}/></td><td>{request.need}</td><td>{request.committed}</td><td>{request.allocatable}</td><td>{status(request)}</td>{command&&<td>{request.need>0&&<button className="text-button" type="button" aria-expanded={expanded===request.id} onClick={()=>setExpanded(expanded===request.id?undefined:request.id)}>Manage request</button>}</td>}</tr>)}
      </tbody></table></div>
      <div className="request-cards">{visible.map(request=><details key={request.id} className="request-card"><summary><span><strong>{itemName(request.sku)}</strong><small>{shelterName(request.shelterId)}</small></span><PriorityBadge priority={request.priority}/></summary><div className="request-card-details">
        {status(request)}<RequestProgress request={request} name={itemName(request.sku)}/><dl><div><dt>Needed</dt><dd>{request.need}</dd></div><div><dt>Committed</dt><dd>{request.committed}</dd></div><div><dt>Unallocated</dt><dd>{request.allocatable}</dd></div></dl>
        {command&&request.need>0&&<button className="text-button" type="button" aria-expanded={expanded===request.id} onClick={()=>setExpanded(expanded===request.id?undefined:request.id)}>Manage request</button>}
        {selected?.id===request.id&&command&&<RequestActions request={request} busy={busy} command={command} onDone={()=>setExpanded(undefined)}/>}
      </div></details>)}</div>
      {selected&&command&&<div className="request-table-receipt"><RequestActions request={selected} busy={busy} command={command} onDone={()=>setExpanded(undefined)}/></div>}
    </>}
  </div>;
}

function RequestActions({request,busy,command,onDone}:{request:Requirement;busy:boolean;command:Command;onDone:()=>void}){
  const [action,setAction]=useState('receipt');
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();const fields=new FormData(event.currentTarget);
    const qty=Number(fields.get('qty'));
    const ok=action==='receipt'?await command('external',{id:request.id,qty}):action==='update'?
      await command('update_requirement',{id:request.id,qty,priority:String(fields.get('priority'))}):
      await command('cancel_requirement',{id:request.id});
    if(ok)onDone();
  }
  return <form className="request-receipt request-actions" onSubmit={submit}>
    <label>Action<select value={action} onChange={event=>setAction(event.target.value)}><option value="receipt">Record outside receipt</option><option value="update">Update target or priority</option>{request.committed===0&&<option value="cancel">Cancel this request</option>}</select></label>
    {action==='receipt'?<label>Units received outside WinterAid<input name="qty" type="number" inputMode="numeric" min="1" max={request.need} required/></label>:
      action==='update'?<><label>Total target<input name="qty" type="number" inputMode="numeric" defaultValue={request.target} min={Math.max(1,request.received+request.externalReceived+request.committed)} max="10000" required/></label>
        <label>Priority<select name="priority" defaultValue={request.priority}>{Object.entries(priorities).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></label></>:
        <p className="field-help">Cancelling stops this request from receiving future allocations. Recorded receipts remain in history.</p>}
    <button className="secondary" disabled={busy}>{action==='receipt'?'Record receipt':action==='update'?'Save request':'Confirm cancellation'}</button>
  </form>;
}

export function ShelterRequests({requests,categories,itemName,shelterName,canRequest,busy,command}:{requests:Requirement[];categories:Category[];itemName:(id:string)=>string;shelterName:(id:string)=>string;canRequest:boolean;busy:boolean;command:Command}){
  const [creating,setCreating]=useState(false);
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();const fields=new FormData(event.currentTarget);
    if(await command('requirement',{sku:String(fields.get('sku')),priority:String(fields.get('priority')),qty:Number(fields.get('qty'))}))setCreating(false);
  }
  return <section className="panel shelter-requests"><div className="panel-head"><div><h2>Supply requests</h2><p>Track what your shelter needs and what has been reserved or received.</p></div><button className="primary" type="button" disabled={!canRequest||busy} aria-expanded={creating} onClick={()=>setCreating(!creating)}>{creating?'Close new request':'+ Create request'}</button></div>
    {!canRequest&&<p className="empty">Ask a coordinator to link your account to a verified shelter before submitting a request.</p>}
    {creating&&<form className="form-grid new-request-form motion-reveal" onSubmit={submit}><label>Item<select name="sku" required><option value="">Choose a supply</option>{categories.filter(category=>category.active).map(category=><option key={category.id} value={category.id}>{category.name}</option>)}</select></label><label>Priority<select name="priority"><option value="NORMAL">Normal</option><option value="HIGH">High</option><option value="CRITICAL">Critical</option></select></label><label>Quantity<input name="qty" type="number" inputMode="numeric" min="1" max="10000" required/></label><button className="primary" disabled={busy}>Submit request</button></form>}
    <RequestList requests={requests} itemName={itemName} shelterName={shelterName} command={canRequest?command:undefined} busy={busy}/>
  </section>;
}
