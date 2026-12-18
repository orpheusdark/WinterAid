import {useEffect,useState} from 'react';
import type {Api} from './types';

type Movement={stockId:string;centerId:string;sku:string;counts:Record<string,{before:number;after:number}>};
type Entry={action:string;actor:string;timestamp:number;summary:string;revision:number;reference?:string;inventory:Movement[]};
type Page={entries:Entry[];olderCursor:string|null};
const countNames:Record<string,string>={received:'Received',available:'Available',reserved:'Reserved',inTransit:'In transit',delivered:'Delivered',lostOrDamaged:'Lost or damaged'};

export function AuditLog({api,revision,itemName,centerName,inventory=false}:{api:Api;revision:number;itemName:(id:string)=>string;centerName:(id:string)=>string;inventory?:boolean}){
  const [page,setPage]=useState<Page>();
  const [error,setError]=useState('');
  const [retry,setRetry]=useState(0);
  const [cursor,setCursor]=useState<string>();
  const [previous,setPrevious]=useState<(string|undefined)[]>([]);
  const [search,setSearch]=useState('');
  const route='/audit/'+(inventory?'inventory':'activity');
  useEffect(()=>{
    let active=true;setError('');
    void api<Page>(route+(cursor?'/'+cursor:'')).then(result=>{if(active)setPage(result)},reason=>{if(active){setPage(undefined);setError((reason as Error).message)}});
    return()=>{active=false};
  },[route,cursor,revision,retry]);
  function older(){if(page?.olderCursor){setPrevious(items=>[...items,cursor]);setCursor(page.olderCursor);setPage(undefined)}}
  function newer(){setCursor(previous.at(-1));setPrevious(items=>items.slice(0,-1));setPage(undefined)}
  const query=search.trim().toLocaleLowerCase();
  const visible=page?.entries.filter(entry=>[entry.summary,entry.actor,entry.reference,...entry.inventory.map(move=>itemName(move.sku)+' '+centerName(move.centerId))].join(' ').toLocaleLowerCase().includes(query));
  return <section className="panel custody-audit">
    <div className="panel-head"><div><h2>{inventory?'Inventory transaction history':'Campaign audit log'}</h2><p>{inventory?'Before and after counts for each recorded stock movement. Older operations may have summary entries only.':'Committed operations and their campaign revisions.'}</p></div></div>
    <label>Filter this page<input type="search" value={search} onChange={event=>setSearch(event.target.value)} placeholder="Find an operation, actor or item"/></label>
    {error?<div role="alert" className="alert">{error} <button type="button" className="secondary" onClick={()=>setRetry(value=>value+1)}>Retry</button></div>:!page?<p role="status">Loading history…</p>:!visible?.length?<p className="empty">{query?'No matching entries on this page.':'No entries have been recorded here yet.'}</p>:<ol className="custody-entries">{visible.map(entry=><li key={entry.revision}>
      <div><strong>{entry.summary}</strong><p>{entry.actor} · <time dateTime={new Date(entry.timestamp).toISOString()}>{new Date(entry.timestamp).toLocaleString()}</time> · Revision {entry.revision}</p>{entry.reference&&<small>Reference {entry.reference}</small>}</div>
      {entry.inventory.map(move=><details key={move.stockId} className="custody-entry" open={inventory||undefined}><summary>{itemName(move.sku)} · {centerName(move.centerId)}</summary><dl>{Object.entries(move.counts).map(([kind,count])=><div key={kind}><dt>{countNames[kind]}</dt><dd>{count.before} <span aria-label="to">→</span> {count.after}</dd></div>)}</dl></details>)}
    </li>)}</ol>}
    <div className="audit-pagination"><button type="button" className="secondary" disabled={!previous.length} onClick={newer}>Newer entries</button><button type="button" className="secondary" disabled={!page?.olderCursor} onClick={older}>Older entries</button></div>
  </section>;
}
