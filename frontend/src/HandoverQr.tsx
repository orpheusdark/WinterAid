import {useEffect,useRef,useState} from 'react';
import QRCode from 'react-qr-code';
import type {Command,Task} from './types';

const prefix='winteraid:handover:v1:';

function QrScanner({taskId,onToken}:{taskId:string;onToken:(token:string)=>void}){
  const video=useRef<HTMLVideoElement>(null);
  const callback=useRef(onToken);
  callback.current=onToken;
  const [ready,setReady]=useState(false);
  const [error,setError]=useState('');
  useEffect(()=>{
    let active=true;
    let stream:MediaStream|undefined;
    let stop:(()=>void)|undefined;
    const stopCamera=()=>stream?.getTracks().forEach(track=>track.stop());
    async function start(){
      try{
        if(!navigator.mediaDevices?.getUserMedia)throw new Error('Camera access unavailable');
        const {BrowserQRCodeReader}=await import('@zxing/browser');
        if(!active)return;
        stream=await navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:{ideal:'environment'}}});
        if(!active||!video.current){stopCamera();return}
        const reader=new BrowserQRCodeReader();
        const controls=await reader.decodeFromStream(stream,video.current,(result,_error,scanner)=>{
          if(!active||!result)return;
          const scanned=result.getText();
          const [delivery,token,extra]=scanned.startsWith(prefix)?scanned.slice(prefix.length).split(':'):[];
          if(delivery!==taskId||extra!==undefined||!token||!/^[A-Za-z0-9_-]{43}$/.test(token)){
            setError('Show the WinterAid QR for this delivery, or use the six-digit code.');
            return;
          }
          active=false;
          scanner.stop();stopCamera();
          callback.current(token);
        });
        if(!active){controls.stop();stopCamera();return}
        stop=()=>controls.stop();
        setReady(true);
      }catch{
        stopCamera();
        if(active)setError('Camera unavailable or permission denied. Use the six-digit code below.');
      }
    }
    void start();
    return()=>{active=false;stop?.();stopCamera()};
  },[taskId]);
  return <div className="qr-scanner">
    <video ref={video} autoPlay muted playsInline aria-label="QR camera preview"/>
    {!ready&&!error&&<p role="status">Opening camera…</p>}
    {error&&<p className="danger-text" role="status">{error}</p>}
  </div>;
}

export function HandoverPanel({task,role,busy,command}:{task:Task;role:string;busy:boolean;command:Command}){
  const [scanning,setScanning]=useState(false);
  const [code,setCode]=useState('');
  const locked=(task.handoverFailures??0)>=5;
  useEffect(()=>{if(locked||task.handoverVerifiedAt)setScanning(false)},[locked,task.handoverVerifiedAt]);
  if(task.handoverVerifiedAt)return <p className="verified-label" role="status">✓ In-person handover verified</p>;
  if(role==='SHELTER')return <section className="handover-code qr-handover" aria-label="Share in-person handover credentials">
    <h3>{task.handoverQrToken?'Show the volunteer this QR':'Show the volunteer the handover code'}</h3>
    <p>{task.handoverQrToken?'Count the goods first, then let the assigned volunteer scan your screen.':'Count the goods first, then share this code with the assigned volunteer.'}</p>
    {task.handoverQrToken&&<div className="handover-qr"><QRCode size={186} value={`${prefix}${task.id}:${task.handoverQrToken}`} title="One-time handover QR. A six-digit alternative appears below."/></div>}
    {task.handoverCode&&<div><p>{task.handoverQrToken?'Six-digit fallback':'Six-digit handover code'}</p><strong className="handover-fallback">{task.handoverCode}</strong></div>}
    {locked&&<p className="danger-text" role="status">Verification is locked. Ask the coordinator to issue new credentials.</p>}
  </section>;
  return <section className="panel qr-handover" aria-label="Verify in-person handover">
    <h3>Verify the handover</h3><p>{task.handoverQrAvailable?'Scan the shelter’s QR or enter the six-digit code in person.':'Enter the six-digit code shown to you by the shelter.'}</p>
    {task.handoverQrAvailable&&(scanning&&!locked?<>
      <QrScanner taskId={task.id} onToken={token=>{setScanning(false);void command('verify_handover',{id:task.id,qrToken:token})}}/>
      <button className="secondary" type="button" onClick={()=>setScanning(false)}>Close camera</button>
    </>:<button className="primary" type="button" disabled={busy||locked} onClick={()=>setScanning(true)}>Scan shelter QR</button>)}
    <form className="setup-form handover-form" onSubmit={async event=>{event.preventDefault();setScanning(false);if(await command('verify_handover',{id:task.id,code}))setCode('')}}>
      <label>Six-digit handover code<input inputMode="numeric" autoComplete="off" pattern="[0-9]{6}" required maxLength={6} value={code} onChange={event=>setCode(event.target.value.replace(/\D/g,''))}/></label>
      <button className="secondary" disabled={busy||locked}>Verify handover code</button>
      {locked&&<p className="danger-text" role="status">Verification is locked. Ask the coordinator to issue new credentials.</p>}
    </form>
  </section>;
}
