import {useState} from 'react';
import {SeasonalSnowfall} from './SeasonalSnowfall';
import type {Command,LeaderboardEntry,RewardsData} from './types';
function LeaderboardAvatar({name,photoUrl}:{name:string;photoUrl?:string}){
  const [failedUrl,setFailedUrl]=useState<string>();
  const initials=name.trim().split(/\s+/).slice(0,2).map(word=>Array.from(word)[0]).join('').toLocaleUpperCase();
  return <span className="leaderboard-avatar" aria-hidden="true">
    {photoUrl&&failedUrl!==photoUrl?<img src={photoUrl} alt="" loading="lazy" decoding="async" onError={()=>setFailedUrl(photoUrl)}/>:initials}
  </span>;
}

const pageSize=12;
const recognized=['DONOR','VOLUNTEER'];
const medalNames:Record<number,string>={1:'Gold',2:'Silver',3:'Bronze'};

function RecognitionPodium({entries}:{entries:LeaderboardEntry[]}){
  if(!entries.length)return null;
  const hasThreePlaces=entries.length===3&&entries.every((entry,index)=>entry.rank===index+1);
  return <section className="recognition-podium" aria-labelledby="podium-title">
    <div className="podium-atmosphere"><SeasonalSnowfall/></div>
    <h3 id="podium-title">Top contributors</h3>
    <ol className={'podium-places'+(hasThreePlaces?' podium-three-places':'')} style={{gridTemplateColumns:`repeat(${entries.length},minmax(0,1fr))`}}>
      {entries.map((row,index)=><li className="podium-person" data-rank={row.rank??undefined} key={index}>
        <span className="podium-medal" aria-label={`${medalNames[row.rank??0]} · Rank ${row.rank}`}>#{row.rank}</span>
        <LeaderboardAvatar name={row.name} photoUrl={row.photoUrl}/>
        <div className="podium-person-label"><strong>{row.name}{row.isYou?' (you)':''}</strong><span>{row.points.toLocaleString()} points</span></div>
      </li>)}
    </ol>
  </section>;
}

export function Leaderboard({data}:{data:RewardsData}){
  const [selected,setSelected]=useState<'DONOR'|'VOLUNTEER'>('DONOR');
  const [search,setSearch]=useState('');
  const [page,setPage]=useState(0);
  if(!data.eligible&&data.role!=='COORDINATOR')return null;
  const board=data.role==='COORDINATOR'?selected:data.role==='VOLUNTEER'?'VOLUNTEER':'DONOR';
  const allEntries=data.leaderboards[board]??[];
  const query=search.trim().toLocaleLowerCase();
  const featuredCount=query?0:Math.min(3,allEntries.filter(row=>row.rank!==null&&row.rank>=1&&row.rank<=3&&row.points>0).length);
  const featured=allEntries.slice(0,featuredCount);
  const entries=query?allEntries.filter(row=>row.name.toLocaleLowerCase().includes(query)):allEntries.slice(featuredCount);
  const pageCount=Math.max(1,Math.ceil(entries.length/pageSize));
  const index=Math.min(page,pageCount-1);
  return <section className="panel community-board">
    <div className="panel-head"><div><h2>{board==='DONOR'?'Donor leaderboard':'Volunteer leaderboard'}</h2><p>{data.policies[board]}</p></div>
      {data.eligible&&<div className="board-own"><strong>{data.points.toLocaleString()} points</strong><small>{data.rank!==null?`Rank #${data.rank}`:data.optedIn?'Unranked in this view':'Entry hidden'}</small></div>}
    </div>
    <div className="board-controls">{data.role==='COORDINATOR'&&<div className="request-filters" aria-label="Leaderboard role">
      <button type="button" aria-pressed={board==='DONOR'} onClick={()=>{setSelected('DONOR');setPage(0)}}>Donors</button><button type="button" aria-pressed={board==='VOLUNTEER'} onClick={()=>{setSelected('VOLUNTEER');setPage(0)}}>Volunteers</button>
    </div>}
    <label>Search contributors<input type="search" value={search} onChange={event=>{setSearch(event.target.value);setPage(0)}} placeholder="Name"/></label></div>
    <RecognitionPodium entries={featured}/>
    {!entries.length?(query||!featured.length)&&<p className="empty">{query?'No visible contributors match that name.':'There are no visible entries for this role yet.'}</p>:
      <ol className="leaderboard recognition-list motion-reveal" start={featured.length+index*pageSize+1}>{entries.slice(index*pageSize,(index+1)*pageSize).map((row,rowIndex)=><li className={row.isYou?'is-you':''} key={index*pageSize+rowIndex}>
        <span className={'rank-medal '+(row.rank?'rank-'+row.rank:'rank-start')} aria-label={row.rank?'Rank '+row.rank:'Unranked'}>{row.rank?'#'+row.rank:'—'}</span><LeaderboardAvatar name={row.name} photoUrl={row.photoUrl}/>
        <div><strong>{row.name}{row.isYou?' (you)':''}</strong><small>{row.badge} · {row.contributions} confirmed</small></div><b>{row.points.toLocaleString()}<small>points</small></b>
      </li>)}</ol>}
      {pageCount>1&&<div className="audit-pagination"><button type="button" className="secondary" disabled={index===0} onClick={()=>setPage(index-1)}>Previous</button><span>Page {index+1} of {pageCount}</span><button type="button" className="secondary" disabled={index+1===pageCount} onClick={()=>setPage(index+1)}>Next</button></div>}
  </section>;
}

const activityDate=new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeZone:'UTC'});
const monthName=new Intl.DateTimeFormat('en-GB',{month:'short',timeZone:'UTC'});
const dayMs=86400000;
function ActivityHeatmap({awards}:{awards:RewardsData['awards']}){
  const now=new Date();
  const currentYear=now.getUTCFullYear();
  const [year,setYear]=useState(currentYear);
  const start=Date.UTC(year,0,1)/dayMs;
  const end=Date.UTC(year+1,0,1)/dayMs;
  const today=Math.floor(now.getTime()/dayMs);
  const firstWeekday=new Date(start*dayMs).getUTCDay();
  const lastDay=year===currentYear?Math.min(end,today+1):end;
  const columns=Math.ceil((end-start+firstWeekday)/7);
  const counts=new Map<number,number>();
  const availableYears=new Set([currentYear]);
  for(const award of awards){
    if(!award.confirmedAt||!Number.isFinite(Number(award.confirmedAt)))continue;
    const day=Math.floor(award.confirmedAt/dayMs);
    if(day>today)continue;
    availableYears.add(new Date(day*dayMs).getUTCFullYear());
    if(day>=start&&day<lastDay)counts.set(day,(counts.get(day)??0)+1);
  }
  const activity=[...counts].sort(([left],[right])=>right-left);
  const total=activity.reduce((sum,[,count])=>sum+count,0);
  return <section className="panel contribution-calendar">
    <div className="panel-head"><div><h2>Contribution calendar</h2><p>{total.toLocaleString()} shelter-confirmed {total===1?'contribution':'contributions'} in {year}</p></div>
      <label>Year<select aria-label="Contribution year" value={year} onChange={event=>setYear(Number(event.target.value))}>{[...availableYears].sort((a,b)=>b-a).map(option=><option key={option}>{option}</option>)}</select></label>
    </div>
    <div className="contribution-calendar-scroll" tabIndex={0} aria-label={`Contribution calendar for ${year}. Scroll to see all weeks.`}>
      <div className="contribution-grid" style={{gridTemplateColumns:`28px repeat(${columns},var(--calendar-cell))`}} aria-hidden="true">
        {[['Mon',3],['Wed',5],['Fri',7]].map(([label,row])=><span className="calendar-axis" key={label} style={{gridColumn:1,gridRow:row}}>{label}</span>)}
        {Array.from({length:12},(_,month)=>{
          const day=Date.UTC(year,month,1)/dayMs;
          return <span className="calendar-axis" key={month} style={{gridRow:1,gridColumn:2+Math.floor((day-start+firstWeekday)/7)}}>{monthName.format(day*dayMs)}</span>;
        })}
        {Array.from({length:lastDay-start},(_,index)=>{
          const day=start+index;
          const count=counts.get(day)??0;
          const cell=index+firstWeekday;
          return <span key={day} className="calendar-day" style={{gridRow:2+cell%7,gridColumn:2+Math.floor(cell/7)}} title={`${activityDate.format(day*dayMs)} · ${count} confirmed`} data-level={Math.min(count,4)}/>;
        })}
      </div>
    </div>
    <div className="calendar-legend" aria-hidden="true"><span>Less</span>{[0,1,2,3,4].map(level=><span key={level} className="calendar-day" data-level={level}/>)}<span>More</span></div>
    {activity.length>0?<details className="activity-dates"><summary>Confirmed activity by date (UTC)</summary><ul>{activity.map(([day,count])=><li key={day}>{activityDate.format(day*dayMs)} · {count} {count===1?'contribution':'contributions'}</li>)}</ul></details>:<p className="field-help">There are no confirmed contributions in {year}.</p>}
  </section>;
}

export function Rewards({data,busy,command,onLeaderboard,onDownloadCertificate}:{data:RewardsData;busy:boolean;command:Command;onLeaderboard?:()=>void;onDownloadCertificate?:()=>Promise<void>}){
  const [downloading,setDownloading]=useState(false);
  const [downloadError,setDownloadError]=useState('');
  if(!data.eligible||!recognized.includes(data.role))return null;
  const volunteer=data.role==='VOLUNTEER';
  const next=data.nextBadge;
  const hasConfirmedContribution=data.awards.some(award=>award.quantity>0&&Number(award.confirmedAt)>0);
  async function download(){
    if(downloading||!onDownloadCertificate)return;
    setDownloading(true);setDownloadError('');
    try{await onDownloadCertificate()}
    catch(error){setDownloadError((error as Error).message)}
    finally{setDownloading(false)}
  }
  return <div className="profile-rewards">
    <section className="panel profile-points">
      <div className="profile-points-top"><div><h2>{data.badge}</h2><p>{volunteer?'Delivery work earns points when the shelter confirms receipt.':'Your donations earn points when accepted goods reach a shelter.'}</p></div><div className="profile-points-total"><strong>{data.points.toLocaleString()}</strong><span>{volunteer?'Helping points':'Warmth points'}</span></div></div>
      <div className="profile-contribution-stats"><div><strong>{volunteer?data.completedDeliveries:data.completedDonations}</strong><span>{volunteer?'Confirmed deliveries':'Donations with confirmed impact'}</span></div><div><strong>{data.deliveredUnits}</strong><span>Units confirmed delivered</span></div><div><strong>{data.rank?'#'+data.rank:data.optedIn?'Unranked':'Hidden'}</strong><span>{volunteer?'Volunteer leaderboard':'Donor leaderboard'}</span></div></div>
      {next&&<><p className="next-badge">{next.points-data.points} more points to <strong>{next.name}</strong></p><progress className="personal-progress" aria-label="Next contribution milestone" value={data.points} max={next.points}/></>}
      {onLeaderboard&&<button type="button" className="secondary" onClick={onLeaderboard}>View leaderboard</button>}
      <div className="leaderboard-choice"><div><strong>Show my profile on my role’s leaderboard</strong><p>Your visible entry includes your first name, last initial and profile photo. You can hide the entry and keep your personal points and history.</p></div><button className={'toggle '+(data.optedIn?'on':'')} role="switch" aria-label="Show my leaderboard entry" aria-checked={data.optedIn} disabled={busy} onClick={()=>command('leaderboard_preferences',{enabled:!data.optedIn})}><span/></button></div>
    </section>
    {onDownloadCertificate&&<section className="panel profile-certification">
      <div className="panel-head"><div><h2>Contribution certificate</h2><p>{hasConfirmedContribution?'Download a PDF for your shelter-confirmed contributions in this campaign.':'Your certificate becomes available after a shelter confirms your first contribution.'}</p></div>
        {hasConfirmedContribution&&<button className="primary" type="button" disabled={busy||downloading} onClick={()=>void download()}>{downloading?'Preparing PDF…':'Download certificate (PDF)'}</button>}
      </div>
      {downloadError&&<p role="alert" className="danger-text">{downloadError}</p>}
    </section>}
    <ActivityHeatmap awards={data.awards}/>
    <section className="panel"><div className="panel-head"><h2>Your contribution history</h2></div>
      {!data.awards.length?<p className="empty">Contributions appear here after a shelter confirms receipt.</p>:<div className="award-history">{data.awards.map(award=><article key={award.id}><span className="award-icon" aria-hidden="true">✦</span><div><strong>{award.title}</strong><p>{award.quantity} units {volunteer?'helped deliver to':'reached'} {award.shelterName}</p><small>{award.confirmedAt?new Date(award.confirmedAt).toLocaleString():'Confirmed delivery receipt'} · #{award.taskId.slice(0,6).toUpperCase()}</small></div><b>+{award.points}</b></article>)}</div>}
    </section>
  </div>;
}
