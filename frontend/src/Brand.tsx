export function Logo(){return <div className="logo" aria-label="WinterAid"><img src="/brand-mark.svg" alt="" width="36" height="36"/><span>Winter<span className="logo-accent">Aid</span></span></div>}
export function NavIcon({name}:{name:string}){
  const paths:Record<string,string>={Overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',Inventory:'M4 7l8-4 8 4v13H4z M4 7l8 4 8-4 M12 11v9',Allocation:'M4 7h16m-4-4 4 4-4 4 M20 17H4m4-4-4 4 4 4',Deliveries:'M3 6h12v12H3z M15 10h4l3 4v4h-7 M6 18a2 2 0 1 0 4 0 M16 18a2 2 0 1 0 4 0',Activity:'M4 5h16v16H4z M8 2v6 M16 2v6 M8 12h8 M8 16h5',Messages:'M3 4h18v13H8l-5 4z M7 8h10 M7 12h7',Account:'M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M4 21v-3a8 6 0 0 1 16 0v3'};
  return <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]||paths.Overview}/></svg>
}
