import type {ReactNode} from 'react';
import {SeasonalSnowfall} from './SeasonalSnowfall';
import {NavIcon} from './Brand';
import type {Notice} from './types';

export type Stat={label:string;value:number|null;detail:string;icon:string;tone:'pine'|'blue'|'amber'|'coral'};
const number=new Intl.NumberFormat('en-IN');

export function StatCards({items}:{items:Stat[]}){
  return <dl className="stat-grid">{items.map(item=><div className="stat-card" data-tone={item.tone} key={item.label}>
    <dt><span className="stat-icon"><NavIcon name={item.icon}/></span>{item.label}</dt>
    <dd>{item.value===null?<span className="stat-unavailable">Unavailable</span>:number.format(item.value)}</dd>
    <dd className="stat-detail">{item.detail}</dd>
  </div>)}</dl>;
}

export function DashboardHero({title,description,role,campaign,action,children}:{title:string;description:string;role:string;campaign:string;action?:ReactNode;children?:ReactNode}){
  return <section className="dashboard-hero" aria-labelledby="dashboard-title">
    <div className="dashboard-hero-copy"><div className="dashboard-context"><span/>{role} workspace</div><h1 id="dashboard-title">{title}</h1><p>{description}</p>{action&&<div className="dashboard-hero-actions">{action}</div>}</div>
    <div className="dashboard-hero-art"><SeasonalSnowfall/><span>{campaign}</span></div>
    {children}
  </section>;
}

export function ProgressIndicator({value,max,label}:{value:number;max:number;label:string}){
  const percent=max>0?Math.max(0,Math.min(100,Math.round(value/max*100))):0;
  return <div className="fulfillment"><progress aria-label={label} value={percent} max={100}/><span>{max>0?`${percent}%`:'—'}</span></div>;
}

export function RecentUpdates({notices,onOpen,inline=false,noticeAction}:{notices:Notice[];onOpen:()=>void;inline?:boolean;noticeAction?:(notice:Notice)=>{label:string;run:()=>void}|undefined}){
  return <section className="panel dashboard-updates"><div className="panel-head"><h2>Recent updates</h2>{!inline&&<button className="text-button" type="button" onClick={onOpen}>Notification center <span aria-hidden="true">↗</span></button>}</div>
    {notices.length?<ol>{notices.slice(0,inline?30:4).map(notice=>{const action=noticeAction?.(notice);return <li key={notice.id}><span className="update-icon"><NavIcon name={notice.kind.startsWith('DELIVERY')?'Deliveries':'Notifications'}/></span><div><p>{notice.text}</p>{notice.createdAt>0&&<time dateTime={new Date(notice.createdAt).toISOString()}>{new Date(notice.createdAt).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}</time>}{action&&<button className="text-button notice-entity" type="button" onClick={action.run}>{action.label} <span aria-hidden="true">↗</span></button>}</div></li>})}</ol>:<p className="empty">Campaign updates will appear here as they arrive.</p>}
  </section>;
}

export function ScreenSkeleton(){
  return <div className="screen-skeleton" role="status"><span className="sr-only">Loading campaign workspace…</span><div/><div/><div/></div>;
}
