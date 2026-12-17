import {useEffect,useState} from 'react';

type Theme = 'light'|'dark'|'system';
const themeKey='winteraid-theme';

function savedTheme():Theme {
  try {
    const preference=localStorage.getItem(themeKey);
    if(preference==='dark'||preference==='light')return preference;
  } catch { /* Preferences may be unavailable in private browsing. */ }
  return 'system';
}

export function ThemeControl(){
  const [theme,setTheme]=useState(savedTheme);
  function change(next:Theme){
    setTheme(next);
    document.documentElement.dataset.theme=next;
    try {localStorage.setItem(themeKey,next)} catch { /* The current tab still uses the selection. */ }
  }
  return <label className="theme-control">Color theme
    <select value={theme} onChange={event=>change(event.target.value as Theme)}>
      <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
    </select>
  </label>;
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
          },reduced?0:220);
        },reduced?350:780);
      });
    });
    return()=>{
      cancelAnimationFrame(firstFrame);cancelAnimationFrame(secondFrame);
      clearTimeout(hold);clearTimeout(exit);
    };
  },[ready]);
}
