import {useState} from 'react';
import type {FormEvent} from 'react';
import {NavIcon} from './Brand';
import type {Command,Pledge} from './types';

export function IntakeQueue({pledges,itemName,centerName,busy,command,onReceived}:{pledges:Pledge[];itemName:(id:string)=>string;centerName:(id:string)=>string;busy:boolean;command:Command;onReceived?:()=>void}){
  const queue=pledges.filter(pledge=>pledge.status==='PLEDGED');
  const [errors,setErrors]=useState<Record<string,string>>({});
  async function receive(event:FormEvent<HTMLFormElement>,pledge:Pledge){
    event.preventDefault();
    const fields=new FormData(event.currentTarget);
    const accepted=Number(fields.get('accepted'));
    const rejected=Number(fields.get('rejected'));
    if(accepted+rejected>pledge.pledged){
      setErrors(current=>({...current,[pledge.id]:`Accepted and rejected units must total ${pledge.pledged} or fewer.`}));
      return;
    }
    setErrors(current=>({...current,[pledge.id]:''}));
    if(await command('receive',{id:pledge.id,accepted,rejected}))onReceived?.();
  }
  if(!queue.length)return <p className="empty">No donations are waiting for intake.</p>;
  return <div className="intake-queue">{queue.map(pledge=><article className="intake-entry" key={pledge.id}>
    <div className="intake-identity">
      {pledge.photos?.[0]?<img src={pledge.photos[0]} alt="" loading="lazy"/>:<span className="stat-icon"><NavIcon name="Inventory"/></span>}
      <div><h3>{pledge.title||itemName(pledge.sku)}</h3><p>{pledge.pledged} offered · {centerName(pledge.centerId)}</p><small>Batch #{pledge.id}</small></div>
    </div>
    <form className="inline-form intake-count" onSubmit={event=>void receive(event,pledge)}>
      <label>Accepted<input name="accepted" type="number" inputMode="numeric" min="0" max={pledge.pledged} required/></label>
      <label>Rejected<input name="rejected" type="number" inputMode="numeric" defaultValue="0" min="0" max={pledge.pledged} required/></label>
      <button className="primary" disabled={busy}>Verify receipt</button>
      {onReceived&&<button className="secondary" type="button" disabled={busy} onClick={event=>{
        const form=event.currentTarget.form;
        const accepted=form?.elements.namedItem('accepted');
        const rejected=form?.elements.namedItem('rejected');
        if(accepted instanceof HTMLInputElement&&rejected instanceof HTMLInputElement){accepted.value='0';rejected.value=String(pledge.pledged)}
        form?.requestSubmit();
      }}>Reject all offered items</button>}
      {errors[pledge.id]&&<p className="danger-text" role="alert">{errors[pledge.id]}</p>}
    </form>
  </article>)}</div>;
}
