import {useRef,useState} from 'react';
import type {ReactNode} from 'react';
import {Logo,NavIcon} from './Brand';
import {screenLabels} from './RoleHome';

type ShellProps={view:string;tabs:string[];tools:string[];navigate:(page:string)=>void;campaign:string;
  campaigns:{id:string;name:string}[];selectCampaign:(id:string)=>void;busy:boolean;loading:boolean;
  refresh:()=>void;notificationCount:number;unreadChats:number;openNotifications:()=>void;
  profile?:{displayName:string;role:string;photoUrl?:string};signOut?:()=>void;demo?:ReactNode;children:ReactNode};

export function Avatar({name,photoUrl}:{name:string;photoUrl?:string}){
  const [failed,setFailed]=useState<string>();
  const initials=name.trim().split(/\s+/).filter(Boolean).slice(0,2).map(part=>part[0]).join('').toUpperCase();
  return <span className="identity-avatar" aria-hidden="true">{photoUrl&&photoUrl!==failed?<img src={photoUrl} alt="" onError={()=>setFailed(photoUrl)}/>:initials||'W'}</span>;
}

export function AppShell({view,tabs,tools,navigate,campaign,campaigns,selectCampaign,busy,loading,refresh,notificationCount,unreadChats,openNotifications,profile,signOut,demo,children}:ShellProps){
  const [collapsed,setCollapsed]=useState(()=>{try{return localStorage.getItem('winteraid-sidebar')==='compact'}catch{return false}});
  const profileMenu=useRef<HTMLDetailsElement>(null);
  function toggleSidebar(){
    const next=!collapsed;setCollapsed(next);
    try{localStorage.setItem('winteraid-sidebar',next?'compact':'full')}catch{}
  }
  function profileAction(action:()=>void){profileMenu.current?.removeAttribute('open');action()}
  const drawNav=(tab:string,mobile=false)=>{
    const page=screenLabels[tab]||tab;
    return <button type="button" key={tab} className={view===tab?'selected':''} aria-label={tab==='Messages'&&unreadChats?`${page}, ${unreadChats} unread`:page} aria-current={view===tab?'page':undefined} title={page} onClick={()=>navigate(tab)}>
      <span className={mobile?'mobile-nav-icon':'rail-nav-icon'}><NavIcon name={tab}/>{tab==='Messages'&&unreadChats>0&&<b aria-hidden="true">{Math.min(99,unreadChats)}</b>}</span><span className="nav-label">{page}</span>
    </button>;
  };
  return <div className="app winter-shell" data-compact={collapsed}>
    <a className="skip-to-content" href="#main-content">Skip to content</a>
    <aside className="side-rail" aria-label="WinterAid workspace">
      <div className="rail-brand"><Logo/></div>
      <nav className="rail-nav" aria-label="Main navigation"><span className="rail-label">Workspace</span>{tabs.map(tab=>drawNav(tab))}</nav>
      <nav className="rail-nav rail-tools" aria-label="Campaign tools"><span className="rail-label">Campaign tools</span>{tools.map(tab=>drawNav(tab))}</nav>
      <button className="rail-collapse" type="button" aria-label={collapsed?'Expand sidebar':'Collapse sidebar'} aria-pressed={collapsed} onClick={toggleSidebar}><NavIcon name="Sidebar"/><span className="nav-label">Collapse sidebar</span></button>
    </aside>
    <div className="main">
      <header className="app-topbar">
        <div className="topbar-context"><div className="topbar-mobile-brand"><Logo/></div><span className="topbar-breadcrumb">{screenLabels[view]||view}</span></div>
        <div className="topbar-campaign">
          <NavIcon name="Campaigns"/>
          <select aria-label="Current campaign" value={campaign} disabled={busy} onChange={event=>selectCampaign(event.target.value)}>
            {campaigns.map(entry=><option value={entry.id} key={entry.id}>{entry.name}</option>)}
          </select>
          <button type="button" className="topbar-browse" onClick={()=>navigate('Campaigns')} aria-label="Browse campaigns" title="Browse campaigns"><NavIcon name="Discover"/><span>Browse campaigns</span></button>
        </div>
        <div className="header-actions">
          {demo}
          <button type="button" className="topbar-icon topbar-refresh" aria-label="Refresh data" title="Refresh data" disabled={loading||busy} onClick={refresh}><NavIcon name="Refresh"/></button>
          <button type="button" className="topbar-icon" aria-label={notificationCount?`Notifications, ${notificationCount} unread`:'Notifications'} title="Notifications" onClick={openNotifications}><NavIcon name="Notifications"/>{notificationCount>0&&<span className="notification-dot" aria-hidden="true"/>}</button>
          <details ref={profileMenu} className="topbar-profile" onKeyDown={event=>{if(event.key==='Escape'){profileMenu.current?.removeAttribute('open');profileMenu.current?.querySelector('summary')?.focus()}}}>
            <summary aria-label="Account menu"><Avatar name={profile?.displayName??'WinterAid'} photoUrl={profile?.photoUrl}/></summary>
            <div className="account-popover"><strong>{profile?.displayName??'WinterAid'}</strong>{profile&&<small>{profile.role.toLowerCase()}</small>}
              <button type="button" onClick={()=>profileAction(()=>navigate('Profile'))}>Profile and preferences</button>
              <button type="button" onClick={()=>profileAction(()=>navigate('Support'))}>Support</button>
              {signOut&&<button type="button" onClick={()=>profileAction(signOut)}>Sign out</button>}
            </div>
          </details>
        </div>
      </header>
      <main className="content" id="main-content" tabIndex={-1}>{children}</main>
    </div>
    <nav className="mobile-nav" aria-label="Main navigation">{tabs.map(tab=>drawNav(tab,true))}</nav>
  </div>;
}
