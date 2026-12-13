'use strict';
const $=id=>document.getElementById(id),view=$('view'),status=$('status');
let generation=0,tab='attendance',busy=false;
let qrToken='';
function readQr(){
 const raw=new URLSearchParams(location.hash.slice(1)).get('qr')||'';
 if(location.hash)history.replaceState(null,'',location.pathname+location.search);
 qrToken=/^[A-Za-z0-9_-]{43}$/.test(raw)?raw:'';
}
readQr();
window.addEventListener('hashchange',()=>{readQr();if(qrToken&&!$('portal').hidden)openTab('attendance').catch(fail)});
if('serviceWorker' in navigator&&window.isSecureContext)navigator.serviceWorker.register('/worker-sw.js',{scope:'/worker'}).catch(()=>{});
const labels={in:'Entrada',out:'Salida',pause:'Inicio de pausa',resume:'Fin de pausa'};
const states={out:'Fuera de jornada',in:'En jornada',resume:'En jornada',pause:'En pausa'};
const leaveKinds={vacation:'Vacaciones',permission:'Permiso',absence:'Ausencia'};
const leaveStates={pending:'Pendiente',approved:'Aprobada',rejected:'Denegada',cancelled:'Cancelada'};
async function api(path,method='GET',data){
 const r=await fetch('/api/worker/'+path,{method,headers:{'X-ERP-Request':'1',...(data?{'Content-Type':'application/json'}:{})},...(data?{body:JSON.stringify(data)}:{}),cache:'no-store'});
 const d=await r.json();if(!r.ok){const e=new Error(typeof d.detail==='string'?d.detail:'Operación no disponible');e.code=r.status;throw e}return d;
}
function node(tag,text='',cls=''){const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e}
function button(text,fn,cls=''){const b=node('button',text,cls);b.type='button';b.onclick=fn;return b}
function field(name,title,type,value='',opts={}){const l=node('label',title),i=document.createElement('input');i.name=name;i.type=type;i.value=value;Object.assign(i,opts);l.append(i);return l}
function row(title,detail){const r=node('div','','record');r.append(node('strong',title),node('span',detail,'muted'));return r}
function actions(){return node('div','','actions')}
function showLogin(){generation++;$('portal').hidden=true;$('login').hidden=false;view.replaceChildren();$('name').textContent='';$('company').textContent='';$('loginform').reset()}
function fail(e){if(e.code===401)showLogin();status.textContent=e.message}
async function run(fn){if(busy)return;busy=true;const controls=[...document.querySelectorAll('button')];controls.forEach(b=>b.disabled=true);status.textContent='';try{await fn()}catch(e){fail(e)}finally{busy=false;controls.forEach(b=>b.disabled=false)}}
async function boot(){try{const d=await api('me');$('login').hidden=true;$('portal').hidden=false;$('name').textContent=d.given_name+' '+d.surnames;$('company').textContent=d.company_name+' · '+d.code;await openTab('attendance')}catch(e){if(e.code===401)showLogin();else fail(e)}}
$('loginform').onsubmit=e=>{e.preventDefault();const d=Object.fromEntries(new FormData(e.target));e.target.reset();$('recovery').replaceChildren();$('recovery').hidden=true;run(async()=>{await api('login','POST',d);await boot()})};
$('logout').onclick=()=>run(async()=>{await api('logout','POST');qrToken='';showLogin()});
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>openTab(b.dataset.tab).catch(fail));
async function openTab(t){tab=t;document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-current',b.dataset.tab===t?'page':'false'));status.textContent='';view.replaceChildren(node('p','Cargando…'));if(t==='attendance')await attendance();if(t==='schedules')await schedules();if(t==='leave')await leave();if(t==='corrections')await corrections();if(t==='documents')await documents();if(t==='security')await security()}
function pager(offset,total,size,fn){const a=actions();if(offset>0)a.append(button('Anterior',()=>fn(Math.max(0,offset-size)).catch(fail),'secondary'));if(offset+size<total)a.append(button('Siguiente',()=>fn(offset+size).catch(fail),'secondary'));a.append(node('span',total+' registros','muted'));return a}
function requestKey(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('')}
async function attendance(offset=0){const token=++generation,d=await api('attendance?limit=50&offset='+offset);if(token!==generation||tab!=='attendance')return;view.replaceChildren(node('h2',states[d.state.kind]));if(qrToken)view.append(node('p','Código QR recibido. Selecciona la operación antes de que caduque.','notice'),button('Descartar código QR',()=>{qrToken='';attendance().catch(fail)},'secondary'));const a=actions();for(const k of d.state.next)a.append(button(labels[k],()=>run(async()=>{if(!confirm('Registrar '+labels[k].toLowerCase()+' con la hora del servidor?'))return;const data={kind:k,ordinal:d.state.ordinal,request_key:requestKey()};if(qrToken){await api('qr-punch','POST',{...data,token:qrToken});qrToken=''}else await api('attendance','POST',data);await attendance()})));view.append(a,button('Horas efectivas y originales',()=>effectiveHistory().catch(fail),'secondary'),node('h2','Mis fichajes'));for(const x of d.items)view.append(row('N.º '+x.ordinal+' · '+labels[x.kind],new Date(x.occurred).toLocaleString('es-ES')+' · '+(x.source==='worker'?'Mi fichaje':'Responsable')));view.append(pager(offset,d.total,50,attendance))}
function month(){const d=new Date(),y=d.getFullYear(),m=d.getMonth()+1,p=String(m).padStart(2,'0');return [y+'-'+p+'-01',y+'-'+p+'-'+String(new Date(y,m,0).getDate()).padStart(2,'0')]}
function hh(n){return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')}
async function schedules(start='',end='',offset=0){if(!start||!end)[start,end]=month();const token=++generation,d=await api('schedules?'+new URLSearchParams({start,end,limit:'100',offset:String(offset)}));if(token!==generation||tab!=='schedules')return;const f=node('form');f.append(field('start','Desde','date',start,{required:true}),field('end','Hasta','date',end,{required:true}),node('button','Consultar'));f.onsubmit=e=>{e.preventDefault();const v=Object.fromEntries(new FormData(f));schedules(v.start,v.end).catch(fail)};view.replaceChildren(node('h2','Mis turnos'),f);for(const x of d.items)view.append(row(x.day+' · '+hh(x.start_min)+'–'+hh(x.end_min),x.center_name));view.append(pager(offset,d.total,100,n=>schedules(start,end,n)))}
async function leave(year=new Date().getFullYear(),offset=0){const token=++generation,d=await api('leave?'+new URLSearchParams({year:String(year),limit:'50',offset:String(offset)}));if(token!==generation||tab!=='leave')return;const f=node('form');f.append(field('year','Ejercicio','number',year,{min:'1900',max:'9999',required:true}),node('button','Consultar'));f.onsubmit=e=>{e.preventDefault();leave(Number(new FormData(f).get('year'))).catch(fail)};const metrics=node('div','','metrics');for(const [k,v] of [['Asignados',d.balance.configured?d.balance.allowance:'Sin cupo'],['Aprobados',d.balance.approved],['Pendientes',d.balance.pending],['Disponibles',d.balance.available]]){const m=node('div',k,'metric');m.append(node('strong',String(v)));metrics.append(m)}view.replaceChildren(node('h2','Vacaciones y permisos'),f,metrics);view.append(node('h2','Nueva solicitud'));const req=node('form'),l=node('label','Tipo'),sel=document.createElement('select');sel.name='kind';for(const [k,v] of Object.entries(leaveKinds)){const o=node('option',v);o.value=k;sel.append(o)}l.append(sel);req.append(l,field('start_date','Inicio','date','',{required:true}),field('end_date','Fin','date','',{required:true}),node('button','Enviar solicitud'));req.onsubmit=e=>{e.preventDefault();const v=Object.fromEntries(new FormData(req));run(async()=>{await api('leave','POST',v);await leave(Number(v.start_date.slice(0,4)))})};view.append(req,node('h2','Mis solicitudes'));for(const x of d.items)view.append(row(leaveKinds[x.kind]+' · '+leaveStates[x.state],x.start_date+' – '+x.end_date+' · '+x.days+' días naturales'));view.append(pager(offset,d.total,50,n=>leave(year,n)))}
async function corrections(offset=0){
 const token=++generation,d=await api('corrections?limit=50&offset='+offset);if(token!==generation||tab!=='corrections')return;
 const states={pending:'Pendiente',accepted_for_review:'Admitida a revisión, no aplicada',rejected:'Denegada'};
 view.replaceChildren(node('h2','Incidencias de fichaje'),node('p','Solicita revisar la hora de un fichaje existente. La admisión no modifica el original. Si se aplica, los informes usan la hora rectificada.','notice'));
 const f=node('form'),ordinal=field('ordinal','Número del fichaje','number','',{min:'1',required:true}),dt=field('proposed_at','Fecha y hora propuesta (hora de tu dispositivo)','datetime-local','',{required:true}),l=node('label','Motivo'),sel=document.createElement('select');
 sel.name='reason';for(const [k,v] of [['time_error','Error de hora'],['forgotten_punch','Error relacionado con olvido'],['other','Otro']]){const o=node('option',v);o.value=k;sel.append(o)}l.append(sel);
 f.append(ordinal,dt,l,node('button','Enviar incidencia'));f.onsubmit=e=>{e.preventDefault();const v=Object.fromEntries(new FormData(f));run(async()=>{await api('corrections','POST',{ordinal:Number(v.ordinal),proposed_at:new Date(v.proposed_at).toISOString(),reason:v.reason});await corrections()})};
 view.append(f,node('h2','Mis solicitudes'));for(const x of d.items)view.append(row('Fichaje '+x.ordinal+' · '+(x.applied?'Aplicada':x.event_corrected?'Fichaje ya rectificado':states[x.state]),new Date(x.occurred).toLocaleString('es-ES')+' → '+new Date(x.proposed_at).toLocaleString('es-ES')));view.append(pager(offset,d.total,50,corrections));
}
async function effectiveHistory(offset=0){
 const token=++generation,d=await api('effective-attendance?limit=50&offset='+offset);if(token!==generation||tab!=='attendance')return;
 view.replaceChildren(node('h2','Horas efectivas y originales'),button('Volver a mi jornada',()=>attendance().catch(fail),'secondary'));
 for(const x of d.items)view.append(row('N.º '+x.ordinal+' · '+labels[x.kind]+(x.correction_id?' · Rectificado':'')+(x.qr?' · QR':''),new Date(x.occurred).toLocaleString('es-ES')+' → '+new Date(x.effective_at).toLocaleString('es-ES')));
 view.append(pager(offset,d.total,50,effectiveHistory));
}
const docCategories={contract:'Contrato',annex:'Anexo',communication:'Comunicación',leave:'Justificante de permiso',certificate:'Certificado',prevention:'Prevención de riesgos',other:'Otro'};
async function documents(offset=0){
 const token=++generation,d=await api('documents?limit=50&offset='+offset);if(token!==generation||tab!=='documents')return;
 view.replaceChildren(node('h2','Mis documentos'),node('p','Solo aparecen los documentos cuya publicación ha autorizado la empresa. Custodia las copias descargadas.','notice'));
 for(const x of d.items){
 const item=row(docCategories[x.category]+' · Documento '+x.id,'Versión '+x.version+' · '+x.created);
 item.append(button('Descargar PDF',()=>run(async()=>{
 const g=generation,r=await fetch('/api/worker/documents/'+x.id+'/pdf?version='+x.version,{headers:{'X-ERP-Request':'1'},cache:'no-store'});
 if(!r.ok){const d=await r.json().catch(()=>({}));const e=Error(d.detail||'Documento no disponible');e.code=r.status;throw e}
 const blob=await r.blob();if(g!==generation||tab!=='documents')return;
 const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-DOC-'+x.id+'-V'+x.version+'.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }),'secondary'));view.append(item)
 }
 if(!d.total)view.append(node('p','No tienes documentos publicados.'));
 view.append(pager(offset,d.total,50,documents));
}
function securityForm(fields,label,handler){
 const f=node('form');f.append(...fields,node('button',label));
 f.onsubmit=e=>{e.preventDefault();const d=Object.fromEntries(new FormData(f));f.reset();run(()=>handler(d))};return f
}
const passwordField=(name,title,autocomplete='current-password')=>field(name,title,'password','',{required:true,maxLength:128,autocomplete});
const factorField=()=>field('code','Código TOTP o recuperación','text','',{required:true,maxLength:32,autocomplete:'one-time-code'});
function securityExit(){showLogin();status.textContent='Cambio realizado. Inicia sesión de nuevo.'}
async function security(){
 const g=++generation,d=await api('security');if(g!==generation||tab!=='security')return;
 view.replaceChildren(node('h2','Seguridad de mi cuenta'),node('p',d.mfa_enabled?'Doble factor activado · '+d.recovery_remaining+' códigos de recuperación disponibles':'Doble factor desactivado'));
 if(!d.mfa_enabled)view.append(securityForm([passwordField('password','Contraseña actual')],'Configurar doble factor',async data=>{
 const x=await api('security/enroll','POST',data);if(g!==generation)return;
 view.replaceChildren(node('h2','Configurar autenticador'),node('p','Introduce manualmente esta clave en tu aplicación autenticadora: TOTP, 6 dígitos, 30 segundos. No la compartas.','notice'),node('p',x.secret,'record'));
 view.append(securityForm([passwordField('password','Contraseña actual'),factorField()],'Confirmar doble factor',async data=>{
 const result=await api('security/confirm','POST',data);showLogin();
 const box=$('recovery');box.hidden=false;box.replaceChildren(node('h2','Códigos de recuperación'),node('p','Guárdalos fuera de ERP360. Solo se muestran una vez. Cada código permite un único acceso.','notice'));
 for(const code of result.recovery_codes)box.append(node('p',code,'record'));
 box.append(button('Ya los he guardado',()=>{box.replaceChildren();box.hidden=true},'secondary'));
 }));
 }));
 else view.append(securityForm([passwordField('password','Contraseña actual'),factorField()],'Desactivar doble factor',async data=>{if(!confirm('¿Desactivar el segundo factor?'))return;await api('security/disable-mfa','POST',data);securityExit()}));
 view.append(node('h2','Cambiar contraseña'),securityForm([passwordField('password','Contraseña actual'),passwordField('new_password','Nueva contraseña','new-password'),...(d.mfa_enabled?[factorField()]:[])],'Cambiar contraseña',async data=>{await api('security/password','POST',data);securityExit()}),node('h2','Sesiones'),button('Cerrar todas las sesiones',()=>run(async()=>{await api('security/revoke','POST',{});securityExit()}),'secondary'));
}
boot();
