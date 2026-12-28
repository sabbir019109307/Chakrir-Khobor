const CACHE_NAME='chakrir-khobor-shell-v85';
const SHELL=['./','./index.html','./all-jobs.html','./candidate.html','./company-jobs.html','./application-tracker.html','./cv-builder.html','./skill-test.html','./salary-guide.html','./employer-dashboard.html','./apply.html','./tools-language.js','./tools-language.js?v=1','./career-guide.html','./about.html','./contact.html','./report','./site-admin.html','./privacy.html','./terms.html','./collection-report','./manifest.json?v=6','./favicon.svg','./brand-logo.svg','./brand-icon.svg','./app-icon.svg','./app-icon-192.png','./app-icon-512.png','./app-icon-512-maskable.png','./app-icon-192.png?v=3','./app-icon-512.png?v=3','./app-icon-512-maskable.png?v=3','./apple-touch-icon.png','./favicon-32.png','./assets/job-seeker-illustration.svg','./assets/professional-office-illustration.svg','./assets/ai-assistant.js','./assets/ai-assistant.css'];
self.addEventListener('install',event=>{event.waitUntil(caches.open(CACHE_NAME).then(async cache=>{await Promise.allSettled(SHELL.map(path=>cache.add(new Request(path,{cache:'reload'}))));}));});
self.addEventListener('message',event=>{if(event.data&&event.data.type==='SKIP_WAITING')self.skipWaiting()});
self.addEventListener('activate',event=>{event.waitUntil(Promise.all([caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith('chakrir-khobor-shell-')&&key!==CACHE_NAME).map(key=>caches.delete(key)))),clients.claim()]));});
self.addEventListener('fetch',event=>{
 const request=event.request;if(request.method!=='GET')return;
 const url=new URL(request.url);if(url.origin!==self.location.origin)return;
 if(request.mode==='navigate'){
  const cacheUrl=new URL(request.url);cacheUrl.search='';
  event.respondWith(fetch(request).then(response=>{
   if(response.ok){const copy=response.clone();caches.open(CACHE_NAME).then(cache=>cache.put(cacheUrl.href,copy));}
   return response;
  }).catch(async()=>{
   const cached=await caches.match(cacheUrl.href);
   return cached||caches.match('./index.html');
  }));
  return;
 }
 if(/\.(json|xml)$/i.test(url.pathname))return;
 event.respondWith(fetch(request).then(response=>{
  if(response.ok){const copy=response.clone();caches.open(CACHE_NAME).then(cache=>cache.put(request,copy));}
  return response;
 }).catch(()=>caches.match(request)));
});
self.addEventListener('push',event=>{let data={title:'চাকরির খবর',body:'আপনার CV-এর সঙ্গে মিলে যাওয়া নতুন চাকরি পাওয়া গেছে।',url:'./candidate.html'};try{data={...data,...event.data.json()}}catch{}event.waitUntil(self.registration.showNotification(data.title,{body:data.body,icon:'./app-icon-192.png',badge:'./app-icon-192.png',data:{url:data.url||'./candidate.html'},tag:data.tag||'chakrir-khobor-job-alert',renotify:false}))});
self.addEventListener('notificationclick',event=>{event.notification.close();const target=new URL(event.notification.data?.url||'./candidate.html',self.location.origin);event.waitUntil((async()=>{if(target.origin!==self.location.origin){return clients.openWindow(target.href)}const list=await clients.matchAll({type:'window',includeUncontrolled:true});for(const client of list){if(client.url.startsWith(self.location.origin)&&'focus'in client){await client.navigate(target.href);return client.focus()}}return clients.openWindow(target.href)})())});
