import {useEffect,useRef,useState} from 'react';
import type {ReactNode} from 'react';
export function Modal({title,onClose,children}:{title:string;onClose:()=>void;children:ReactNode}){
 const dialog=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const element=dialog.current;const overflow=document.documentElement.style.overflow;document.documentElement.style.overflow='hidden';if(element&&typeof element.showModal==='function')element.showModal();else element?.setAttribute('open','');return()=>{if(element&&typeof element.close==='function')element.close();document.documentElement.style.overflow=overflow}},[]);
 return <dialog ref={dialog} className="detail-dialog" aria-label={title} onCancel={e=>{e.preventDefault();onClose()}} onClick={e=>{if(e.target===e.currentTarget)onClose()}}><div className="dialog-heading"><h2>{title}</h2><button type="button" autoFocus className="icon-button" aria-label="Close details" onClick={onClose}>×</button></div>{children}</dialog>
}
export function Gallery({photos,title}:{photos:string[];title:string}){
 const [selected,setSelected]=useState(0);const index=Math.min(selected,Math.max(0,photos.length-1));
 return photos.length?<div className="item-gallery"><a href={photos[index]} target="_blank" rel="noreferrer"><img className="gallery-main" src={photos[index]} alt={title+' / photo '+(index+1)}/></a>{photos.length>1&&<div className="gallery-thumbnails">{photos.map((photo,i)=><button type="button" key={i} aria-label={'Show photo '+(i+1)} aria-pressed={index===i} onClick={()=>setSelected(i)}><img src={photo} alt=""/></button>)}</div>}</div>:<div className="item-placeholder" aria-label="No item photo"><span aria-hidden="true">◇</span><small>No item photo added</small></div>
}
export const friendly=(value:string)=>value.toLowerCase().replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
