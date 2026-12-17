import {useEffect,useRef,useState} from 'react';
import type {CommandBody as Body} from './types';
import type {FormEvent} from 'react';

type Contact={sub:string;displayName:string;role:string};
type Message={id:string;senderSub:string;senderName:string;recipientSub:string;text:string;createdAt:number;readAt:number|null};
type Inbox={contacts:Contact[];messages:Message[];announcements?:{id:string;text:string;audience:string;senderName:string}[];canAnnounce?:boolean};
export function Messages({sessionKey,sub,api,command,busy,onUnread}:{sessionKey:string;sub:string;api:<T>(path:string)=>Promise<T>;command:(name:string,body:Body)=>Promise<boolean|undefined>;busy:boolean;onUnread:(count:number)=>void}){
  const [inbox,setInbox]=useState<Inbox>({contacts:[],messages:[]});const [peer,setPeer]=useState('');
  const [text,setText]=useState('');const [error,setError]=useState('');const [loading,setLoading]=useState(true);
  const threadRef=useRef<HTMLDivElement>(null);
  useEffect(()=>{if(threadRef.current)threadRef.current.scrollTop=threadRef.current.scrollHeight},[peer,inbox.messages.at(-1)?.id]);
  async function load(){const next=await api<Inbox>('/messages');setInbox(next);setPeer(current=>current||next.contacts[0]?.sub||'');onUnread(next.messages.filter(m=>m.recipientSub===sub&&!m.readAt).length)}
  useEffect(()=>{
    let active=true;
    async function poll(){try{const next=await api<Inbox>('/messages');if(!active)return;setInbox(next);setPeer(current=>current||next.contacts[0]?.sub||'');onUnread(next.messages.filter(m=>m.recipientSub===sub&&!m.readAt).length);setError('')}catch(e){if(active)setError((e as Error).message)}finally{if(active)setLoading(false)}}
    void poll();const interval=setInterval(()=>{if(document.visibilityState==='visible')void poll()},20000);
    return()=>{active=false;clearInterval(interval)};
  },[sessionKey]);
  const contact=inbox.contacts.find(c=>c.sub===peer);
  const thread=inbox.messages.filter(m=>m.senderSub===peer||m.recipientSub===peer);
  const unread=thread.some(m=>m.recipientSub===sub&&!m.readAt);
  async function send(e:FormEvent){e.preventDefault();if(!peer||!text.trim()||busy)return;const sent=await command('message',{recipientSub:peer,text:text.trim()});if(sent){setText('');try{await load()}catch(e){setError((e as Error).message)}}}
  return <section className="panel inbox-panel"><div className="panel-head"><div><h2>Your conversations</h2><p>Private campaign messages. Updates refresh every 20 seconds while this page is open.</p></div><button className="secondary" disabled={busy} onClick={()=>load().catch(e=>setError(e.message))}>Refresh</button></div>
    <div className="campaign-updates"><h3>Campaign updates</h3>{inbox.announcements?.map(a=><article className="campaign-update" key={a.id}><strong>{a.senderName} / {a.audience.toLowerCase()}</strong><p>{a.text}</p></article>)}{inbox.canAnnounce&&<form className="setup-form" onSubmit={async e=>{e.preventDefault();const form=e.currentTarget;const f=new FormData(form);if(await command('announcement',{audience:String(f.get('audience')),text:String(f.get('text'))})){form.reset();await load()}}}><label>Audience<select name="audience"><option value="ALL">Everyone</option><option value="DONOR">Donors</option><option value="VOLUNTEER">Volunteers</option><option value="SHELTER">Shelters</option></select></label><label>Coordinator update<textarea name="text" maxLength={2000} required/></label><button className="secondary" disabled={busy}>Post update</button></form>}</div>
    {error&&<div className="alert" role="alert">{error}</div>}
    {loading?<div className="empty">Loading your messages…</div>:!inbox.contacts.length?<div className="empty">No active contacts yet. A coordinator will appear here when available.</div>:<div className="inbox-layout"><div className="conversation-list"><label>Conversation<select value={peer} onChange={e=>setPeer(e.target.value)}>{inbox.contacts.map(c=><option key={c.sub} value={c.sub}>{c.displayName} · {c.role.toLowerCase()}</option>)}</select></label><p className="field-help">Only you and the selected person can read this conversation.</p></div><div className="conversation"><div className="conversation-heading"><div><strong>{contact?.displayName}</strong><small>{contact?.role.toLowerCase()}</small></div>{unread&&<button className="secondary" disabled={busy} onClick={async()=>{if(await command('read_messages',{senderSub:peer}))await load()}}>Mark read</button>}</div><div ref={threadRef} className="message-thread" role="log" aria-label="Conversation messages" aria-live="polite">{!thread.length?<div className="conversation-empty"><span aria-hidden="true">✦</span><h3>Start with a hello.</h3><p>Ask a question or share a delivery update with your campaign contact.</p></div>:thread.map(m=><div className={'message-bubble '+(m.senderSub===sub?'outgoing':'incoming')} key={m.id}><p>{m.text}</p><small>{new Date(m.createdAt).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}{m.senderSub===sub&&(m.readAt?' · Read':' · Sent')}</small></div>)}</div><form className="message-compose" onSubmit={send}><label className="sr-only" htmlFor="message-text">Your message</label><textarea id="message-text" maxLength={2000} value={text} onChange={e=>setText(e.target.value)} placeholder="Write a message…" rows={2} required/><button className="primary" disabled={busy||!text.trim()}>Send <span aria-hidden="true">↗</span></button></form><p className="field-help">Keep beneficiary details and sensitive personal information out of messages.</p></div></div>}
  </section>
}
