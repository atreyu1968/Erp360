'use strict';
// Deliberately network-only: never cache employee data or credentials.
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{if(e.request.mode==='navigate'&&new URL(e.request.url).pathname==='/worker')e.respondWith(fetch(e.request,{cache:'no-store'}).catch(()=>new Response('ERP360: conexión necesaria. No se admiten fichajes sin conexión.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store'}})))});
