import {useEffect,useRef,useState} from 'react';
import type {Map as MapInstance,Marker as MapMarker,GeoJSONSource} from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import type {MapConfig,MapPin,MapRoute} from './types';
export default function MapCanvas({config,pins,route,onPick}:{config:MapConfig;pins:MapPin[];route?:MapRoute|null;onPick?:(latitude:number,longitude:number)=>void}){
 const container=useRef<HTMLDivElement>(null);const map=useRef<MapInstance|null>(null);const markers=useRef<MapMarker[]>([]);const library=useRef<typeof import('maplibre-gl')|null>(null);const latest=useRef({pins,route,onPick});latest.current={pins,route,onPick};const fitted=useRef({initial:false,route:''});const [error,setError]=useState('');const pendingRender=useRef(false);
 const pinSignature=JSON.stringify(pins);const routeSignature=JSON.stringify(route?.geometryE6||[]);
 function renderData(){
  const target=map.current;const lib=library.current;if(!target||!lib)return;if(!target.isStyleLoaded()){if(!pendingRender.current){pendingRender.current=true;target.once('idle',()=>{pendingRender.current=false;renderData()})}return;}
  for(const marker of markers.current)marker.remove();markers.current=[];
  for(const pin of latest.current.pins){
   const content=document.createElement('div');const title=document.createElement('strong');title.textContent=pin.name;const address=document.createElement('p');address.textContent=pin.address||'';const label=document.createElement('small');label.textContent=pin.candidate?'Candidate pin — requires confirmation':pin.kind==='CENTER'?'Checked collection point':'Checked shelter';content.append(title,address,label);
   const marker=new lib.Marker({color:pin.candidate?'#7c8490':pin.kind==='CENTER'?'#16695c':'#b88736'}).setLngLat([pin.longitudeE6/1e6,pin.latitudeE6/1e6]).setPopup(new lib.Popup({offset:20}).setDOMContent(content)).addTo(target);
   marker.getElement().setAttribute('aria-label',pin.name);markers.current.push(marker);
  }
  const coordinates=(latest.current.route?.geometryE6||[]).map(p=>[p[0]/1e6,p[1]/1e6]);
  const data={type:'FeatureCollection' as const,features:coordinates.length>1?[{type:'Feature' as const,properties:{},geometry:{type:'LineString' as const,coordinates}}]:[]};
  const source=target.getSource('winteraid-route');if(source)(source as GeoJSONSource).setData(data);else if(coordinates.length){target.addSource('winteraid-route',{type:'geojson',data});target.addLayer({id:'winteraid-route-line',type:'line',source:'winteraid-route',layout:{'line-join':'round','line-cap':'round'},paint:{'line-color':'#247e70','line-width':5,'line-opacity':0.85}})}
  const routeId=latest.current.route?latest.current.route.originId+':'+latest.current.route.destinationId+':'+latest.current.route.mode+':'+latest.current.route.calculatedAt:'';
  if(!fitted.current.initial||routeId!==fitted.current.route){const points=coordinates.length?coordinates:latest.current.pins.map(p=>[p.longitudeE6/1e6,p.latitudeE6/1e6]);if(points.length){const bounds=new lib.LngLatBounds();points.forEach(p=>bounds.extend([p[0],p[1]]));target.fitBounds(bounds,{padding:48,maxZoom:15,duration:0});fitted.current={initial:true,route:routeId}}}
 }
 useEffect(()=>{
  let disposed=false;pendingRender.current=false;setError('');fitted.current={initial:false,route:''};
  void import('maplibre-gl').then(lib=>{if(disposed||!container.current)return;library.current=lib;const first=latest.current.pins[0];
   const target=new lib.Map({container:container.current,style:config.styleUrl+'?key='+encodeURIComponent(config.key),center:first?[first.longitudeE6/1e6,first.latitudeE6/1e6]:[0,0],zoom:12,maxZoom:18,transformRequest:url=>{try{const value=new URL(url);if(value.origin===new URL(config.styleUrl).origin)value.searchParams.set('key',config.key);return {url:value.toString()}}catch{return {url}}}});map.current=target;
   target.addControl(new lib.NavigationControl({showCompass:false}),'top-right');target.on('load',renderData);target.on('click',event=>latest.current.onPick?.(event.lngLat.lat,event.lngLat.lng));target.on('error',()=>{if(!disposed)setError('Some AWS map data could not load. The checked addresses below remain available.')});
  }).catch(()=>{if(!disposed)setError('This device could not display the interactive map. Use the checked handover addresses below.')});
  return()=>{disposed=true;pendingRender.current=false;markers.current.forEach(marker=>marker.remove());markers.current=[];map.current?.remove();map.current=null};
 },[config.key,config.styleUrl]);
 useEffect(()=>{renderData()},[pinSignature,routeSignature]);
 return <div className="aws-map-renderer">{error&&<p className="map-warning" role="status">{error}</p>}<div className="aws-map-canvas" ref={container} role="region" aria-label="Amazon Location handover map"/></div>
}
