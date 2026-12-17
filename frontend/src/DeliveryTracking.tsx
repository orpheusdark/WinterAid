import {Modal} from './ItemUI';
import type {Task} from './types';

const stages = [
  {status:'OPEN', label:'Delivery planned', hint:'The coordinator set aside goods for your shelter.', action:'allocated'},
  {status:'CLAIMED', label:'Volunteer assigned', hint:'The volunteer is arranging collection.', action:'claim'},
  {status:'PICKED_UP', label:'On the way', hint:'Collection is confirmed. Keep the handover point ready.', action:'pickup'},
  {status:'ARRIVED', label:'At the handover point', hint:'Count the goods and follow the receipt instructions.', action:'arrive'},
  {status:'COMPLETED', label:'Receipt confirmed', hint:'The shelter confirmed delivery.', action:'confirm'},
];

export type IncomingDeliveryAlert = Pick<Task,'sku'|'quantity'|'centerId'|'status'> & {taskId:string};

export function DeliveryProgress({task}:{task:Task}){
  const current=stages.findIndex(stage=>stage.status===task.status);
  if(current<0)return null;
  return <section className="delivery-progress" aria-label="Delivery progress">
    <div key={task.status} className="tracking-current motion-reveal" aria-live="polite">
      <small>DELIVERY STATUS</small><h3>{stages[current].label}</h3><p>{stages[current].hint}</p>
    </div>
    <ol className="delivery-stepper">{stages.map((stage,index)=>{
      const timestamp=[...(task.history??[])].reverse().find(event=>event.action===stage.action)?.timestamp;
      return <li key={stage.status} className={index<current?'step-done':index===current?'step-current':'step-waiting'} aria-current={index===current?'step':undefined}>
        <span className="delivery-step-dot" aria-hidden="true">{index<current?'✓':' '}</span><div><strong>{stage.label}</strong>{index<=current&&timestamp&&<time dateTime={new Date(timestamp).toISOString()}>{new Date(timestamp).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})}</time>}</div>
      </li>;
    })}</ol>
  </section>;
}

export function IncomingDeliveryDialog({alert,item,center,onTrack,onDismiss,busy}:{alert:IncomingDeliveryAlert;item:string;center:string;onTrack:()=>void;onDismiss:()=>void;busy:boolean}){
  return <Modal title="New delivery for your shelter" onClose={onDismiss}>
    <div className="incoming-delivery-content">
      <div className="incoming-icon" aria-hidden="true">↗</div>
      <h3>{alert.quantity} × {item}</h3><p>From {center}</p>
      <p>{alert.status==='OPEN'?'The goods have been reserved. Follow the delivery as a volunteer is assigned and collects them.':'Follow the delivery for the latest pickup and handover updates.'}</p>
      <div className="card-actions"><button className="primary" disabled={busy} onClick={onTrack}>Open delivery tracking</button><button className="secondary" disabled={busy} onClick={onDismiss}>Dismiss</button></div>
    </div>
  </Modal>;
}
