import {NavIcon} from './Brand';

export type HomeAction = {label:string;detail:string;target:string;count?:number;run?:()=>void};

export function RoleHome({title, detail, actions, navigate}:{title:string;detail:string;actions:HomeAction[];navigate:(target:string)=>void}){
 return <section className="role-home" aria-label={title}>
   <h2>{title}</h2><p>{detail}</p>
   <div className="role-action-list">{actions.map(({label,detail,target,count,run},index)=><button key={label} className={'role-action '+(index===0?'role-action-primary':'')} onClick={run??(()=>navigate(target))}>
     <span className="role-action-icon"><NavIcon name={target}/></span>
     <span className="role-action-text"><strong>{label}</strong><small>{detail}</small></span>
     {count!==undefined&&<span className="role-count">{count}</span>}<span aria-hidden="true">›</span>
   </button>)}</div>
 </section>;
}

export const screenLabels:Record<string,string>={Overview:'Home',Inventory:'Intake',Deliveries:'Deliveries',Messages:'Chats',Profile:'Profile','My donations':'Donations',Post:'Donate',Discover:'Explore',Allocation:'Plan deliveries',Setup:'Campaign setup',Members:'Member approvals',Requests:'Requests',Locations:'Shelter location',Activity:'Activity',Campaigns:'Campaigns',Support:'Support'};
