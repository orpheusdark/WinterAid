const pageCache='winteraid-offline-page-1';

self.addEventListener('install',event=>{
  event.waitUntil(caches.open(pageCache).then(cache=>cache.add('/offline.html')));
});

self.addEventListener('activate',event=>{
  event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith('winteraid-offline-page-')&&key!==pageCache).map(key=>caches.delete(key)))).then(()=>self.clients.claim()));
});

self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url);
  if(event.request.mode!=='navigate'||event.request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/v1/'))return;
  event.respondWith(fetch(event.request,{cache:'no-store'}).catch(async()=>{
    const cache=await caches.open(pageCache);
    return await cache.match('/offline.html')??Response.error();
  }));
});
