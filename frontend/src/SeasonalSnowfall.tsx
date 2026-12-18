import {useEffect,useState} from 'react';
import type {CSSProperties} from 'react';

const preferenceKey='winteraid-seasonal-effects';

function readPreference(){try{return localStorage.getItem(preferenceKey)!=='off'}catch{return true}}

export function SeasonalPreference(){
  const [enabled,setEnabled]=useState(readPreference);
  function change(next:boolean){
    setEnabled(next);
    document.documentElement.dataset.snow=next?'on':'off';
    try{localStorage.setItem(preferenceKey,next?'on':'off')}catch{}
  }
  return <label className="checkbox-label seasonal-preference"><input type="checkbox" checked={enabled} onChange={event=>change(event.target.checked)}/>Seasonal snowfall</label>;
}

export function SeasonalSnowfall(){
  const [paused,setPaused]=useState(false);
  useEffect(()=>{
    const sync=()=>setPaused(document.hidden);
    sync();document.addEventListener('visibilitychange',sync);
    return()=>document.removeEventListener('visibilitychange',sync);
  },[]);
  return <div className="seasonal-snowfall" aria-hidden="true" data-paused={paused}>{Array.from({length:14},(_,index)=>{
    const style={
      '--flake-left':(7+index*23%90)+'%', '--flake-size':(2+index%3)+'px',
      '--flake-time':(11+index%7)+'s','--flake-delay':(-index*13%18)+'s','--flake-drift':(index%3*13-12)+'px',
    } as CSSProperties;
    return <i key={index} style={style}/>;
  })}</div>;
}
