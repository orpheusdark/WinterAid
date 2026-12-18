import {useEffect,useRef,useState} from 'react';
import {NavIcon} from './Brand';

type Theme = 'light'|'dark'|'system';
const themeKey='winteraid-theme';

function savedTheme():Theme {
  try {
    const preference=localStorage.getItem(themeKey);
    if(preference==='dark'||preference==='light')return preference;
  } catch { /* Preferences may be unavailable in private browsing. */ }
  return 'system';
}

function useThemePreference(){
  const [theme,setTheme]=useState(savedTheme);
  function change(next:Theme){
    setTheme(next);
    document.documentElement.dataset.theme=next;
    try {localStorage.setItem(themeKey,next)} catch { /* The current tab still uses the selection. */ }
  }
  return [theme,change] as const;
}

export function ThemeControl(){
  const [theme,change]=useThemePreference();
  return <label className="theme-control">Color theme
    <select value={theme} onChange={event=>change(event.target.value as Theme)}>
      <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
    </select>
  </label>;
}

export function NavbarTheme(){
  const [theme,change]=useThemePreference();
  const menu=useRef<HTMLDetailsElement>(null);
  const summary=useRef<HTMLElement>(null);
  const choices=[['system','System'],['light','Light'],['dark','Dark']] as const;
  function close(){menu.current?.removeAttribute('open');summary.current?.focus()}
  return <details ref={menu} className="topbar-profile topbar-theme" onKeyDown={event=>{if(event.key==='Escape')close()}}>
    <summary ref={summary} className="topbar-icon" aria-label={'Color theme · '+theme} title="Color theme">
      <span className="navbar-theme-sun"><NavIcon name="Sun"/></span>
      <span className="navbar-theme-moon"><NavIcon name="Moon"/></span>
    </summary>
    <div className="account-popover theme-popover" aria-label="Color theme options">
      <strong>Color theme</strong>
      {choices.map(([value,label])=><button type="button" key={value} aria-pressed={theme===value} onClick={()=>{change(value);close()}}>{label}{theme===value&&<span aria-hidden="true">✓</span>}</button>)}
    </div>
  </details>;
}

export function useLaunchScreen(ready:boolean){
  useEffect(()=>{
    if(!ready)return;
    const launch=document.getElementById('app-launch');
    const root=document.getElementById('root');
    if(!launch)return;
    let firstFrame=0,secondFrame=0,hold=0,exit=0;
    const reduced=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    firstFrame=requestAnimationFrame(()=>{
      secondFrame=requestAnimationFrame(()=>{
        hold=window.setTimeout(()=>{
          launch.classList.add('launch-leaving');
          exit=window.setTimeout(()=>{
            launch.remove();
            root?.removeAttribute('inert');
          },reduced?0:180);
        },reduced?180:380);
      });
    });
    return()=>{
      cancelAnimationFrame(firstFrame);cancelAnimationFrame(secondFrame);
      clearTimeout(hold);clearTimeout(exit);
    };
  },[ready]);
}
