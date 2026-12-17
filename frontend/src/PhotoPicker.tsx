import {useEffect,useMemo,useState} from 'react';
import type {Api} from './types';
const maxBytes=5*1024*1024;
const accepted=['image/jpeg','image/png','image/webp'];
export async function uploadPhotos(files:File[],api:Api,purpose='donations'){
  const keys:string[]=[];
  for(const file of files){
    if(!accepted.includes(file.type)||!file.size||file.size>maxBytes)throw new Error('Choose JPG, PNG or WebP photos up to 5 MB each.');
    const signed=await api<{url:string;fields:Record<string,string>;key:string}>('/uploads','POST',{purpose,contentType:file.type});
    const form=new FormData();for(const [key,value] of Object.entries(signed.fields))form.append(key,value);form.append('file',file);
    const response=await fetch(signed.url,{method:'POST',body:form,credentials:'omit'});
    if(!response.ok)throw new Error('Photo upload did not complete. Please try again.');keys.push(signed.key);
  }
  return keys;
}
export function PhotoPicker({files,onChange,disabled=false,max=6,label}:{files:File[];onChange:(files:File[])=>void;disabled?:boolean;max?:number;label?:string}){
  const [error,setError]=useState('');
  const previews=useMemo(()=>files.map(file=>({name:file.name,url:URL.createObjectURL(file)})),[files]);
  useEffect(()=>()=>previews.forEach(p=>URL.revokeObjectURL(p.url)),[previews]);
  return <div className="photo-picker"><label className="photo-add">{label??(max===1?'Choose a profile photo':'Add item photos')}<span>{max===1?'One photo':`Up to ${max} photos`} · JPG, PNG, WebP · 5 MB each</span><input type="file" accept="image/jpeg,image/png,image/webp" multiple={max>1} disabled={disabled} onChange={e=>{const incoming=Array.from(e.target.files||[]);e.currentTarget.value='';if(incoming.some(f=>!accepted.includes(f.type)||!f.size||f.size>maxBytes)){setError('Use JPG, PNG or WebP files up to 5 MB each.');return}if(files.length+incoming.length>max){setError(`Choose up to ${max} photos.`);return}setError('');onChange([...files,...incoming])}}/></label>{error&&<p className="danger-text" role="alert">{error}</p>}<div className="photo-previews">{previews.map((preview,i)=><div key={preview.url}><img src={preview.url} alt={'Selected photo '+(i+1)}/><button type="button" aria-label={'Remove selected photo '+(i+1)} disabled={disabled} onClick={()=>onChange(files.filter((_,index)=>index!==i))}>×</button></div>)}</div></div>
}
