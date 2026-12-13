'use strict';
const $=id=>document.getElementById(id);
let secret='',timer=null,expires=0,epoch=0;
function stop(){epoch++;clearInterval(timer);timer=null;secret='';expires=0;$('qr').removeAttribute('src');$('view').hidden=true;$('login').hidden=false;$('terminalkey').value=''}
async function refresh(){const g=epoch;try{const r=await fetch('/api/terminal/challenge',{method:'POST',headers:{'X-ERP-Request':'1','X-Terminal-Key':secret},cache:'no-store'});const d=await r.json();if(g!==epoch)return;if(!r.ok)throw Error(d.detail||'Terminal no disponible');$('center').textContent=d.center;$('qr').src='data:image/svg+xml;base64,'+d.qr_svg;expires=Date.now()+d.expires_in*1000;$('login').hidden=true;$('view').hidden=false;$('status').textContent=''}catch(e){if(g===epoch){stop();$('status').textContent=e.message}}}
$('terminalform').onsubmit=async e=>{e.preventDefault();stop();secret=$('terminalkey').value||new FormData(e.target).get('key')||''};
// Keep the terminal credential only in memory.
$('terminalform').onsubmit=async e=>{e.preventDefault();const k=$('terminalkey').value;stop();secret=k;await refresh();if(secret)timer=setInterval(()=>{const n=Math.max(0,Math.ceil((expires-Date.now())/1000));$('count').textContent='Renovación en '+n+' s';if(n<=8){expires=Date.now()+45000;refresh()}},1000)};
$('stop').onclick=stop;window.addEventListener('pagehide',stop);
