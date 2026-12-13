'use strict';
const $=id=>document.getElementById(id),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),eur=n=>new Intl.NumberFormat('es-ES',{style:'currency',currency:'EUR'}).format(n/100);
const modules=[['Inicio','Panel de dirección','home','#6259e8'],['Clientes','Cartera comercial','users','#8b5cf6'],['CRM','Prospectos y oportunidades','target','#0d9488'],['Ventas','Documentos comerciales','cart','#5169e5'],['Facturación','Preparación de facturas','doc','#6259e8'],['Contabilidad','Plan contable','chart','#148a91'],['Tesorería','Bancos, cajas y medios de pago','chart','#0f9f92'],['Recursos humanos','Organización y trabajadores','users','#a85590'],['Nóminas','Preparación laboral','doc','#8755a8'],['Proveedores','Directorio de compras','cart','#0d98ac'],['Artículos','Catálogo de productos','box','#e39537'],['Compras','Pedidos a proveedores','cart','#0d98ac'],['Almacenes','Stock y movimientos','box','#e39537'],['Centros','Establecimientos y oficinas','home','#0f9f92'],['Mi empresa','Identidad corporativa','settings','#6259e8'],['Usuarios','Accesos a la empresa','users','#db5e92'],['Auditoría','Registro de operaciones','settings','#188aa6'],['Empresas','Administración de plataforma','settings','#64748b']];
const pending=['Fiscalidad','Nóminas','Control horario','TPV','Producción','Proyectos','Servicios técnicos','Agenda','Documentación','Comercio electrónico','Portales','Asistente IA','Suscripciones'];
const kinds={presupuesto:'Presupuesto',pedido:'Pedido',albaran:'Albarán',factura_borrador:'Borrador de factura'};let me=null,co=null,active='Inicio',seq=0,timer,submitFn,saving=false,modalFocus=null,modalGeneration=0;
async function api(path,method='GET',data){let res=await fetch('/api'+path,{method,headers:{'X-ERP-Request':'1',...(data?{'Content-Type':'application/json'}:{})},...(data?{body:JSON.stringify(data)}:{})});let val=await res.json().catch(()=>({detail:'Error de comunicación'}));if(!res.ok)throw Error(typeof val.detail==='string'?val.detail:'Revisa los campos introducidos');return val}
const company=()=>me?.companies.find(x=>x.id===co),p=()=>'/c/'+co,can=(...rs)=>rs.includes(company()?.role);function toast(t){$('toast').textContent=t;$('toast').classList.remove('hidden');clearTimeout(timer);timer=setTimeout(()=>$('toast').classList.add('hidden'),4200)}
const moduleKeys={'CRM':'crm','Clientes':'clientes','Proveedores':'proveedores','Artículos':'articulos','Ventas':'ventas','Facturación':'facturacion','Contabilidad':'contabilidad','Tesorería':'tesoreria','Recursos humanos':'rrhh','Nóminas':'nominas','Centros':'centros','Mi empresa':'empresa','Compras':'compras','Almacenes':'almacen'};
const access=(k,w=false)=>w?company()?.permissions?.[k]==='write':['read','write'].includes(company()?.permissions?.[k]);
const permissionKeys={...moduleKeys,'Expedientes confidenciales':'rrhh_privado','Aprobación de nóminas':'nominas_aprobacion','Intercambio laboral':'nominas_intercambio','Control de gestión':'gestion','Aprobación presupuestaria':'gestion_aprobacion','Contabilidad analítica':'analitica','Aprobación de repartos':'analitica_aprobacion'};
const moduleVisible=m=>m==='Empresas'?me.platform:m==='Inicio'||(co&&(moduleKeys[m]?access(moduleKeys[m]):can('admin')));
function tile(k,c){return `<span class="tileicon" style="--c:${c}">${icon(k)}</span>`}function nav(){
 const groups=[['GENERAL',['Inicio']],['COMERCIAL',['CRM','Clientes','Ventas']],['OPERACIONES',['Proveedores','Compras','Artículos','Almacenes']],['FINANZAS',['Facturación','Contabilidad','Tesorería']],['PERSONAS',['Recursos humanos','Nóminas']],['ADMINISTRACIÓN',['Centros','Mi empresa','Usuarios','Auditoría','Empresas']]];
 const visible=new Map(modules.filter(m=>moduleVisible(m[0])).map(m=>[m[0],m]));
 $('nav').innerHTML=groups.map(([label,keys])=>{const ms=keys.map(k=>visible.get(k)).filter(Boolean);return ms.length?'<div class="navlabel">'+label+'</div>'+ms.map(m=>`<button class="navitem ${active===m[0]?'active':''}" data-go="${m[0]}" ${active===m[0]?'aria-current="page"':''}>${icon(m[2])}${m[0]}</button>`).join(''):''}).join('');
 $('activeview').textContent=active;
 $('suiteversion').textContent=me?.version?'v'+me.version+' · Desarrollo':'Edición de desarrollo';
 document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>go(b.dataset.go))
}
async function boot(){try{me=await api('/me');$('auth').classList.add('hidden');$('shell').classList.remove('hidden');co=me.companies.some(c=>c.id===co)?co:me.companies[0]?.id??null;$('company').innerHTML=me.companies.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('')||'<option>Sin empresas asignadas</option>';$('company').disabled=!co;if(co)$('company').value=co;go(!co&&me.platform?'Empresas':'Inicio')}catch(e){let setup;try{setup=(await api('/setup')).needed}catch(err){$('auth').classList.remove('hidden');$('auth').textContent=err.message;return} $('shell').classList.add('hidden');$('auth').classList.remove('hidden');if(setup){initialSetup();return}
$('auth').classList.remove('setup-workspace');$('auth').innerHTML=`<div class="hero auth-hero"><img class="auth-logo" src="/static/logo360.webp" width="84" height="84" alt="" aria-hidden="true"><div><div class="eyebrow">BUSINESS SUITE LOCAL</div><h1>ERP360</h1><p>Acceso seguro</p></div></div><h2>Iniciar sesión</h2><form id="loginform">${field('email','Correo electrónico','email',true,'autocomplete="username"')}${field('password','Contraseña','password',true,'autocomplete="current-password"')}<p class="error" id="loginerror" role="alert"></p><button class="primary">Acceder</button></form><p class="sub">ERP360 · Edición de desarrollo</p>`;$('loginform').onsubmit=async ev=>{ev.preventDefault();try{await api('/login','POST',Object.fromEntries(new FormData(ev.target)));await boot()}catch(err){$('loginerror').textContent=err.message}}}}
function initialSetup(){
 const root=$('auth');root.classList.add('setup-workspace');
 root.innerHTML=`<div class="hero auth-hero"><img class="auth-logo" src="/static/logo360.webp" width="84" height="84" alt="" aria-hidden="true"><div><div class="eyebrow">BUSINESS SUITE LOCAL</div><h1>Bienvenido a ERP360</h1><p>Asistente de primera configuración</p></div></div><p class="sub">Configura la instalación en un equipo de confianza y mantén el acceso local hasta completar la seguridad de red.</p><form id="setupform"><ol class="setup-steps" aria-label="Pasos"><li>Administrador</li><li>Empresa</li><li>Revisión</li></ol><fieldset class="setup-step" data-step="0"><legend>1. Cuenta de administración</legend>${field('email','Correo electrónico','email',true,'autocomplete="username"')}${field('password','Contraseña (12–128 caracteres)','password',true,'minlength="12" maxlength="128" autocomplete="new-password"')}${field('confirm_password','Repetir contraseña','password',true,'minlength="12" maxlength="128" autocomplete="new-password"')}<p class="sub">Esta cuenta administra la plataforma. Custodia sus credenciales y crea usuarios individuales para el trabajo diario.</p></fieldset><fieldset class="setup-step hidden" data-step="1"><legend>2. Primera empresa</legend><label class="setup-check"><input id="setupcompany" type="checkbox" checked> Crear una empresa ahora</label><div id="setupcompanyfields">${field('name','Razón social','text',true,'maxlength="150"')}${field('tax_id','NIF','text',true,'maxlength="30"')}${select('region','Régimen fiscal','<option value="">Seleccionar régimen</option><option value="IGIC">IGIC · Canarias</option><option value="IVA">IVA</option>')}<label class="setup-check"><input id="setupcenter" type="checkbox" checked> Crear el primer centro</label><div id="setupcenterfields">${field('center_code','Código del centro','text',true,'maxlength="40" value="CENTRAL"')}${field('center_name','Nombre del centro','text',true,'maxlength="150" value="Sede central"')}</div></div><p class="sub">El régimen fiscal no sustituye la revisión de las obligaciones aplicables. Puedes crear más empresas y centros posteriormente.</p></fieldset><fieldset class="setup-step hidden" data-step="2"><legend>3. Revisar y confirmar</legend><div id="setupreview" class="setup-review"></div><p class="sub">Tras finalizar, abre el Centro de Administración del equipo servidor para activar copias automáticas y, si procede, configurar HTTPS y acceso LAN. No se modificarán esas opciones desde este asistente.</p></fieldset><p class="error" id="loginerror" role="alert"></p><div class="setup-actions"><button type="button" class="mini" id="setupback">Atrás</button><button type="button" class="primary" id="setupnext">Continuar</button><button type="submit" class="primary hidden" id="setupfinish">Crear instalación</button></div></form>`;
 const form=$('setupform'),steps=[...form.querySelectorAll('.setup-step')];let step=0,busy=false;
 const f=id=>$('f_'+id),hasCompany=()=>$('setupcompany').checked,hasCenter=()=>hasCompany()&&$('setupcenter').checked;
 function enabled(){const c=hasCompany(),center=hasCenter();$('setupcompanyfields').classList.toggle('hidden',!c);$('setupcenterfields').classList.toggle('hidden',!center);['name','tax_id','region'].forEach(n=>f(n).disabled=!c);$('setupcenter').disabled=!c;['center_code','center_name'].forEach(n=>f(n).disabled=!center);f('region').required=c}
 function valid(){if(step===0){if(!f('email').reportValidity()||!f('password').reportValidity()||!f('confirm_password').reportValidity())return false;if(f('password').value!==f('confirm_password').value){$('loginerror').textContent='Las contraseñas no coinciden';return false}}if(step===1&&hasCompany()){for(const n of ['name','tax_id','region',...(hasCenter()?['center_code','center_name']:[])])if(!f(n).reportValidity())return false}return true}
 function render(){enabled();steps.forEach((s,i)=>{s.classList.toggle('hidden',i!==step);s.disabled=i!==step});form.querySelectorAll('.setup-steps li').forEach((el,i)=>{el.classList.toggle('current',i===step);if(i===step)el.setAttribute('aria-current','step');else el.removeAttribute('aria-current')});$('setupback').disabled=step===0||busy;$('setupnext').classList.toggle('hidden',step===2);$('setupfinish').classList.toggle('hidden',step!==2);$('loginerror').textContent='';if(step===2)$('setupreview').innerHTML=`<p><strong>Administrador:</strong> ${esc(f('email').value)}</p><p><strong>Empresa:</strong> ${hasCompany()?esc(f('name').value)+' · '+esc(f('tax_id').value)+' · '+esc(f('region').value):'Se creará más adelante'}</p><p><strong>Centro:</strong> ${hasCenter()?esc(f('center_name').value)+' ('+esc(f('center_code').value)+')':'No se creará ahora'}</p>`;steps[step].querySelector('input,select')?.focus()}
 $('setupcompany').onchange=enabled;$('setupcenter').onchange=enabled;
 $('setupback').onclick=()=>{if(!busy&&step>0){step--;render()}};
 $('setupnext').onclick=()=>{if(!busy&&valid()&&step<2){step++;render()}};
 form.onsubmit=async ev=>{ev.preventDefault();if(busy)return;if(step<2){$('setupnext').click();return}const data={email:f('email').value,password:f('password').value};if(hasCompany()){data.company={name:f('name').value,tax_id:f('tax_id').value,region:f('region').value};if(hasCenter())data.company.center={code:f('center_code').value,name:f('center_name').value}}busy=true;$('setupfinish').disabled=true;$('setupback').disabled=true;try{await api('/setup','POST',data);await boot()}catch(err){$('loginerror').textContent=err.message;busy=false;$('setupfinish').disabled=false;$('setupback').disabled=false}};render()
}
function field(n,label,type='text',required=true,extra=''){return `<div class="field"><label for="f_${n}">${esc(label)}</label><input id="f_${n}" name="${n}" type="${type}" ${required?'required':''} ${extra}></div>`}function select(n,label,options){return `<div class="field"><label for="f_${n}">${esc(label)}</label><select required name="${n}" id="f_${n}">${options.map(([v,t])=>`<option value="${esc(v)}">${esc(t)}</option>`).join('')}</select></div>`}function modal(title,html,fn,mode='default'){if(saving)return;$('modal').classList.toggle('report-workspace',mode==='report');$('modal').classList.toggle('record-workspace',mode==='record');modalGeneration++;if($('modal').classList.contains('hidden'))modalFocus=document.activeElement;$('mt').textContent=title;$('md').textContent=company()?.name||'Administración de plataforma';$('fields').innerHTML=html;$('formerror').textContent='';submitFn=fn;$('modal').classList.remove('hidden');$('save').classList.remove('hidden');$('save').disabled=false;$('shell').inert=true;$('auth').inert=true;const first=modalControls().find(e=>$('fields').contains(e))||$('close');first.focus()}function modalControls(){return [...$('modal').querySelectorAll('a[href],button,input,select,textarea,[tabindex],summary')].filter(e=>e.tabIndex>=0&&!e.matches(':disabled')&&e.type!=='hidden'&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden')}function close(){if(saving)return;modalGeneration++;const wasOpen=!$('modal').classList.contains('hidden');$('modal').classList.add('hidden');$('modal').classList.remove('report-workspace','record-workspace');$('fields').querySelectorAll('input[type=password]').forEach(e=>e.value='');$('fields').replaceChildren();$('formerror').textContent='';$('md').textContent='';$('mt').textContent='';submitFn=null;$('shell').inert=false;$('auth').inert=false;if(wasOpen){const target=modalFocus?.isConnected&&modalFocus.getClientRects().length?modalFocus:!$('shell').classList.contains('hidden')?$('content'):null;target?.focus()}modalFocus=null}
$('form').onsubmit=async e=>{e.preventDefault();if(!submitFn||saving)return;saving=true;$('save').disabled=true;$('close').disabled=true;$('company').disabled=true;$('logout').disabled=true;try{await submitFn(Object.fromEntries(new FormData(e.target)));saving=false;close();toast('Operación guardada');await render()}catch(err){$('formerror').textContent=err.message}finally{saving=false;$('save').disabled=false;$('close').disabled=false;$('company').disabled=!co;$('logout').disabled=false}};$('close').onclick=close;document.addEventListener('keydown',e=>{const open=!$('modal').classList.contains('hidden');if(e.key==='Escape'){if(open){e.preventDefault();close()}else if($('side').classList.contains('open')){$('side').classList.remove('open');$('hamb').setAttribute('aria-expanded','false');$('hamb').focus();e.preventDefault()}}if(e.key==='Tab'&&open){const controls=modalControls();if(!controls.length){e.preventDefault();return}const index=controls.indexOf(document.activeElement);if(index<0||e.shiftKey&&index===0||!e.shiftKey&&index===controls.length-1){e.preventDefault();(e.shiftKey?controls.at(-1):controls[0]).focus()}}});

// Workspace navigation: move existing DOM nodes, preserving event handlers.
const tabMemory=new Map();
const sectionGroups={
 'Almacenes':[['stock','Existencias',['Almacenes','Existencias']],['planning','Planificación',['Planificación de existencias']],['quality','Calidad',['Calidad y caducidades']],['movements','Movimientos',['Últimos 200 movimientos']],['returns','Devoluciones',['Devoluciones de mercancía','Histórico de devoluciones']],['inventory','Inventarios',['Inventarios físicos']],['trace','Lotes y series',['Lotes y números de serie']],['valuation','Valoración',['Valoración económica']]],
 'Facturación':[['preparations','Borradores',[]],['series','Series',['Series de facturación']],['contracts','Recurrentes',['Contratos recurrentes']],['lab','Laboratorio',['Registros de laboratorio']]],
 'Compras':[['orders','Pedidos',[]],['tariffs','Tarifas',['Tarifas de proveedores']],['procurement','Aprovisionamiento',['Asistente de aprovisionamiento']]],
 'Artículos':[['catalogue','Catálogo',['Herramientas de catálogo']],['families','Familias',['Familias y subfamilias']]],
 'Ventas':[['documents','Documentos',[]],['reservations','Reservas',['Reservas de pedidos activas']]],
 'Inicio':[['overview','Resumen',['Actividad comercial','Áreas operativas','Últimos documentos']],['roadmap','En desarrollo',['Próximos módulos']]]
};
let remoteCatalogue=null,contactDirectoryState=null;
function mountContactDirectory(records,base,kind,allow){
 const host=$('contactdirectory'),key=base+':'+kind;
 if(contactDirectoryState?.key!==key)contactDirectoryState={key,local:'',status:'all',city:'all',size:25,page:1,sort:'name',direction:1};
 const state=contactDirectoryState,collator=new Intl.Collator('es',{sensitivity:'base',numeric:true});
 const cities=[...new Set(records.map(r=>String(r.city||'').trim()).filter(Boolean))].sort(collator.compare);
 if(state.city!=='all'&&state.city!=='empty'&&!cities.some(x=>'city:'+x===state.city))state.city='all';
 const activeCount=records.filter(r=>r.active).length;
 const cols=[['name','Nombre'],['tax_id','NIF'],['email','Correo'],['city','Municipio'],['active','Estado']];
 host.innerHTML='<div class="directory-summary"><span>Total <strong>'+records.length+'</strong></span><span>Activos <strong>'+activeCount+'</strong></span><span>Archivados <strong>'+(records.length-activeCount)+'</strong></span></div>'+
 '<div class="tabletools directory-filters"><input id="directoryquery" type="search" aria-label="Filtrar directorio" placeholder="Nombre, NIF, correo, teléfono…"><select id="directorystatus" aria-label="Estado del contacto"><option value="all">Todos los estados</option><option value="active">Activos</option><option value="archived">Archivados</option></select>'+
 '<select id="directorycity" aria-label="Municipio"><option value="all">Todos los municipios</option><option value="empty">Sin municipio</option>'+cities.map(x=>'<option value="'+esc('city:'+x)+'">'+esc(x)+'</option>').join('')+'</select>'+
 '<button type="button" class="mini" id="directoryreset">Limpiar filtros</button></div>'+
 '<div class="card tablewrap directory-table" data-server="1"><table><thead><tr>'+cols.map(([k,label])=>'<th scope="col" aria-sort="none"><button type="button" class="directory-sort" data-directory-sort="'+k+'">'+label+' <span aria-hidden="true">↕</span></button></th>').join('')+'<th scope="col">Ficha</th></tr></thead><tbody></tbody></table></div>'+
 '<div class="tabletools directory-pagination"><span id="directorycount" class="tablecount" aria-live="polite"></span><select id="directorysize" aria-label="Filas por página"><option value="25">25 filas</option><option value="50">50 filas</option><option value="100">100 filas</option></select><button type="button" class="mini" id="directoryprev" aria-label="Página anterior">‹</button><button type="button" class="mini" id="directorynext" aria-label="Página siguiente">›</button></div>';
 const wrap=host.querySelector('.tablewrap'),body=wrap.querySelector('tbody'),query=$('directoryquery'),statusFilter=$('directorystatus'),city=$('directorycity'),size=$('directorysize'),prev=$('directoryprev'),next=$('directorynext'),count=$('directorycount');
 const indexed=records.map(r=>({r,search:normalizeSearch([r.name,r.tax_id,r.email,r.phone,r.city,r.province,r.postcode].join(' '))}));
 let global=normalizeSearch($('search').value);
 query.value=state.local;statusFilter.value=state.status;city.value=state.city;size.value=String(state.size);
 function draw(q=global){
  if(!host.isConnected||base!==p())return;
  if(q!==global){global=q;state.page=1}
  const local=normalizeSearch(state.local);
  const filtered=indexed.filter(({r,search})=>search.includes(global)&&search.includes(local)&&
   (state.status==='all'||(state.status==='active'?!!r.active:!r.active))&&
   (state.city==='all'||(state.city==='empty'?!String(r.city||'').trim():'city:'+String(r.city||'').trim()===state.city))).map(x=>x.r);
  filtered.sort((a,b)=>{const k=state.sort;const order=k==='active'?Number(!!a.active)-Number(!!b.active):collator.compare(String(a[k]||''),String(b[k]||''));return state.direction*order||a.id-b.id});
  state.page=Math.max(1,Math.min(state.page,Math.ceil(filtered.length/state.size)));
  const start=(state.page-1)*state.size,visible=filtered.slice(start,start+state.size),byId=new Map(visible.map(r=>[r.id,r]));
  body.innerHTML=visible.length?visible.map(r=>'<tr><td>'+esc(r.name)+'</td><td>'+esc(r.tax_id)+'</td><td>'+esc(r.email)+'</td><td>'+esc(r.city)+'</td><td>'+status(r.active)+'</td><td>'+editBtn(r.id,allow)+'</td></tr>').join(''):'<tr><td colspan="6" class="muted directory-empty">'+(records.length?'Sin coincidencias con los filtros.':'Sin registros en el directorio.')+'</td></tr>';
  body.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>editRecord('contacts',byId.get(Number(b.dataset.edit)),kind,allow));
  count.textContent=filtered.length?(start+1)+'–'+Math.min(start+state.size,filtered.length)+' de '+filtered.length+' registros':'0 registros';
  prev.disabled=state.page===1;next.disabled=start+state.size>=filtered.length;
  wrap.querySelectorAll('[data-directory-sort]').forEach(b=>{const selected=b.dataset.directorySort===state.sort;b.closest('th').setAttribute('aria-sort',selected?(state.direction===1?'ascending':'descending'):'none');b.querySelector('span').textContent=selected?(state.direction===1?'↑':'↓'):'↕'});
 }
 query.oninput=()=>{state.local=query.value;state.page=1;draw()};statusFilter.onchange=()=>{state.status=statusFilter.value;state.page=1;draw()};city.onchange=()=>{state.city=city.value;state.page=1;draw()};size.onchange=()=>{state.size=Number(size.value);state.page=1;draw()};
 prev.onclick=()=>{state.page--;draw()};next.onclick=()=>{state.page++;draw()};
 wrap.querySelectorAll('[data-directory-sort]').forEach(b=>b.onclick=()=>{const k=b.dataset.directorySort;state.direction=state.sort===k?-state.direction:1;state.sort=k;state.page=1;draw()});
 $('directoryreset').onclick=()=>{Object.assign(state,{local:'',status:'all',city:'all',size:25,page:1,sort:'name',direction:1});query.value='';statusFilter.value=city.value='all';size.value='25';$('search').value='';draw('')};
 tableControllers.set(wrap,draw);draw();
}
function mountCatalogue(first,cat,base,region,allow){
 const host=$('cataloguepage');host.innerHTML='<div class="tabletools"><input type="search" aria-label="Filtrar tabla" maxlength="150" placeholder="Filtrar catálogo…"><select aria-label="Estado del artículo"><option value="all">Todos</option><option value="active">Activos</option><option value="archived">Archivados</option></select><select aria-label="Filas por página"><option value="25">25 filas</option><option value="50">50 filas</option><option value="100">100 filas</option></select><span class="tablecount" aria-live="polite"></span><button type="button" class="mini" aria-label="Página anterior">‹</button><button type="button" class="mini" aria-label="Página siguiente">›</button></div><p class="error hidden" role="alert"></p><div class="catalogue-data"></div>';
 const input=host.querySelector('input'),[statusFilter,size]=host.querySelectorAll('select'),count=host.querySelector('.tablecount'),[prev,next]=host.querySelectorAll('button'),out=host.querySelector('.catalogue-data'),error=host.querySelector('.error');
 let page=1,total=0,global=$('search').value,serial=0,delay=null;
 const valid=()=>host.isConnected&&base===p()&&active==='Artículos';
 function draw(d){
  page=d.page;total=d.total;const a=d.items;cat.classifications=a.filter(x=>x.pack_qty!=null).map(x=>({...x,product_id:x.id}));
  out.innerHTML=table(['Referencia','Descripción','Código de barras','Familia','Marca','Trazabilidad','Precio',region,'Estado','Ficha'],a.map(x=>[esc(x.sku),esc(x.name),esc(x.barcode||'—'),esc([x.parent_name,x.family_name].filter(Boolean).join(' / ')||x.category||'—'),esc(x.brand||'—'),esc(x.trace_mode||'voluntaria'),eur(x.price),(x.tax/100)+' %',status(x.active),editBtn(x.id,allow)+` <button class="mini" data-label="${x.id}">Etiqueta</button>`+(allow?` <button class="mini" data-classify="${x.id}">Clasificar</button>${access('almacen',true)?` <button class="mini" data-trace-policy="${x.id}">Trazabilidad</button>`:''}`:'')]));
  out.querySelector('.tablewrap').dataset.server='1';out.querySelector('.tablewrap').style.marginTop='0';
  if(!a.length&&total===0&&(global||input.value||statusFilter.value!=='all'))out.querySelector('tbody td').textContent='Sin coincidencias.';
  count.textContent=total?((page-1)*d.size+1)+'–'+Math.min(page*d.size,total)+' de '+total+' registros':'Sin registros';
  prev.disabled=page<=1;next.disabled=page*d.size>=total;
  out.querySelectorAll('[data-label]').forEach(b=>b.onclick=()=>printLabel(a.find(x=>x.id===Number(b.dataset.label))));
  out.querySelectorAll('[data-trace-policy]').forEach(b=>b.onclick=()=>editTracePolicy(a.find(x=>x.id===Number(b.dataset.tracePolicy))));
  out.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>editRecord('products',a.find(x=>x.id===Number(b.dataset.edit)),null,allow));
  out.querySelectorAll('[data-classify]').forEach(b=>b.onclick=()=>classifyProduct(a.find(x=>x.id===Number(b.dataset.classify)),cat));
 }
 async function load(){
  if(!valid())return;const token=++serial;prev.disabled=next.disabled=true;error.classList.add('hidden');
  const params=new URLSearchParams({page:String(page),size:size.value,q:global,local:input.value,status:statusFilter.value});
  try{const d=await api(base+'/products-page?'+params);if(valid()&&token===serial)draw(d)}catch(e){if(valid()&&token===serial){error.textContent=e.message;error.classList.remove('hidden');prev.disabled=page<=1;next.disabled=page*Number(size.value)>=total}}
 }
 function schedule(){++serial;clearTimeout(delay);page=1;delay=setTimeout(load,180)}
 input.oninput=schedule;size.onchange=()=>{clearTimeout(delay);page=1;load()};statusFilter.onchange=()=>{clearTimeout(delay);page=1;load()};prev.onclick=()=>{clearTimeout(delay);page--;load()};next.onclick=()=>{clearTimeout(delay);page++;load()};
 remoteCatalogue=q=>{if(valid()&&q!==global){global=q;schedule()}};draw(first);
}

function enhanceWorkspace(root){
 const groups=sectionGroups[active];
 if(groups){
  const key=String(co)+':'+active,panels=new Map(),nodes=[...root.children],head=nodes.find(x=>x.classList.contains('hero'));
  if(head){const tabs=document.createElement('div');tabs.className='workspace-tabs';tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','Secciones de '+active);
   const area=document.createElement('div');area.className='workspace-panels';
   const byHeading=new Map(groups.flatMap(g=>g[2].map(h=>[h,g[0]])));
   let current=groups[0][0];
   for(const node of nodes.slice(nodes.indexOf(head)+1)){
    if(node.classList.contains('sectionhead'))current=byHeading.get(node.querySelector('h2')?.textContent)||current;
    if(!panels.has(current)){const panel=document.createElement('section');panel.className='workspace-panel';panel.id='panel-'+current;panel.setAttribute('role','tabpanel');panels.set(current,panel)}
    panels.get(current).append(node)
   }
   for(const [id,label] of groups){if(!panels.has(id))continue;const button=document.createElement('button');button.type='button';button.className='workspace-tab';button.id='tab-'+id;button.setAttribute('role','tab');button.setAttribute('aria-controls','panel-'+id);button.textContent=label;tabs.append(button);const panel=panels.get(id);panel.setAttribute('aria-labelledby',button.id);area.append(panel);button.onclick=()=>activate(id)}
   function activate(id){if(!panels.has(id))return;tabMemory.set(key,id);for(const [pid,panel] of panels){const on=pid===id;panel.hidden=!on;const button=tabs.querySelector('#tab-'+pid);button.setAttribute('aria-selected',String(on));button.tabIndex=on?0:-1}applySearch()}
   tabs.addEventListener('keydown',e=>{const bs=[...tabs.querySelectorAll('button')],i=bs.indexOf(document.activeElement);if(i<0)return;const next=e.key==='ArrowRight'?(i+1)%bs.length:e.key==='ArrowLeft'?(i-1+bs.length)%bs.length:e.key==='Home'?0:e.key==='End'?bs.length-1:-1;if(next<0)return;e.preventDefault();bs[next].click();bs[next].focus()});
   if(panels.size>1){head.after(tabs,area);activate(panels.has(tabMemory.get(key))?tabMemory.get(key):panels.keys().next().value)}else{head.after(area);for(const panel of panels.values())panel.removeAttribute('aria-labelledby')}
  }
 }
 for(const wrap of root.querySelectorAll('.tablewrap'))enhanceTable(wrap);
 applySearch();
}
const tableControllers=new WeakMap();
function normalizeSearch(s){return String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('es')}
function enhanceTable(wrap){if(wrap.dataset.server)return;
 const table=wrap.querySelector('table'),body=table?.tBodies[0];if(!body)return;
 const rows=[...body.rows].filter(r=>!r.querySelector('td[colspan]'));if(!rows.length)return;
 const bar=document.createElement('div');bar.className='tabletools';bar.innerHTML='<input type="search" aria-label="Filtrar tabla" placeholder="Filtrar registros…"><select aria-label="Filas por página"><option value="25">25 filas</option><option value="50">50 filas</option><option value="100">100 filas</option></select><span class="tablecount" aria-live="polite"></span><button type="button" class="mini" aria-label="Página anterior">‹</button><button type="button" class="mini" aria-label="Página siguiente">›</button>';
 wrap.before(bar);const input=bar.querySelector('input'),size=bar.querySelector('select'),count=bar.querySelector('span'),[prev,next]=bar.querySelectorAll('button');let page=0,global='',lastGlobal='';
 const searchable=rows.map(r=>normalizeSearch(r.textContent));
 function refresh(q=global){global=q;if(q!==lastGlobal){page=0;lastGlobal=q}const local=normalizeSearch(input.value),matched=[];for(let i=0;i<rows.length;i++)if(searchable[i].includes(q)&&searchable[i].includes(local))matched.push(i);const step=Number(size.value);page=Math.max(0,Math.min(page,Math.ceil(matched.length/step)-1));const visible=new Set(matched.slice(page*step,(page+1)*step));rows.forEach((r,i)=>r.hidden=!visible.has(i));count.textContent=matched.length?(page*step+1)+'–'+Math.min((page+1)*step,matched.length)+' de '+matched.length+' registros':'Sin coincidencias';prev.disabled=page===0;next.disabled=(page+1)*step>=matched.length}
 input.oninput=()=>{page=0;refresh()};size.onchange=()=>{page=0;refresh()};prev.onclick=()=>{page--;refresh()};next.onclick=()=>{page++;refresh()};tableControllers.set(wrap,refresh);refresh();
}
function applySearch(){remoteCatalogue?.($('search').value);const q=normalizeSearch($('search').value);document.querySelectorAll('#content .tablewrap').forEach(w=>tableControllers.get(w)?.(q));document.querySelectorAll('#content .module').forEach(x=>x.hidden=!normalizeSearch(x.textContent).includes(q))}

function hero(title,sub,button=''){return `<div class="hero"><div><div class="eyebrow">ERP360 / BUSINESS SUITE</div><h1>${esc(title)}</h1><p>${esc(sub)}</p></div>${button?`<button class="primary" id="new">${icon('plus')} ${button}</button>`:''}</div>`}function table(headers,items){return `<div class="card tablewrap" style="margin-top:20px"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${items.length?items.map(a=>`<tr>${a.map(t=>`<td>${t}</td>`).join('')}</tr>`).join(''):`<tr><td colspan="${headers.length}" class="muted" style="padding:30px;text-align:center">Sin registros. Crea el primero para comenzar.</td></tr>`}</tbody></table></div>`}function go(m){if(saving)return;close();contactDirectoryState=null;active=m;nav();$('side').classList.remove('open');$('hamb').setAttribute('aria-expanded','false');$('search').value='';render();window.scrollTo(0,0)}function bindNew(fn){if($('new'))$('new').onclick=fn}
async function render(){remoteCatalogue=null;let n=++seq,root=$('content');root.setAttribute('aria-busy','true');root.innerHTML='<p class="muted" role="status">Cargando…</p>';try{let html='',action=null,post=null;const c=company();if(active==='Empresas'){let a=await api('/companies');html=hero('Administración de empresas','Alta de organizaciones y asignación del administrador inicial','Nueva empresa')+table(['Empresa','NIF','Régimen'],a.map(x=>[esc(x.name),esc(x.tax_id),esc(x.region)]));action=()=>modal('Nueva empresa',recordSection('Identificación y fiscalidad',field('name','Razón social')+field('tax_id','NIF')+select('region','Fiscalidad',[['IGIC','IGIC · Canarias'],['IVA','IVA']]))+recordSection('Administrador inicial',field('admin_email','Correo del administrador','email')+field('admin_password','Contraseña inicial (solo usuario nuevo)','password',false))+'<p class="notice">El alta crea una organización independiente. Comprueba el NIF y el régimen fiscal antes de guardar.</p>',async d=>{await api('/companies','POST',d);me=await api('/me');$('company').innerHTML=me.companies.map(x=>`<option value="${x.id}">${esc(x.name)}</option>`).join('')||'<option>Sin empresas asignadas</option>';$('company').disabled=!me.companies.length;if(!co)co=me.companies[0]?.id??null;if(co)$('company').value=co;nav()},'record')}
else if(!c){html=hero('Bienvenido a ERP360','No tienes empresas asignadas. Contacta con el administrador de la plataforma.');}
else if(active==='Inicio'){let [ct,pr,ds]=await Promise.all([api(p()+'/contacts'),access('articulos')?api(p()+'/products'):[],access('ventas')?api(p()+'/documents'):[]]);let drafts=ds.filter(x=>x.kind==='factura_borrador');let stats=[['Clientes',ct.filter(x=>x.kind==='cliente').length,'users','#7664e9'],['Proveedores',ct.filter(x=>x.kind==='proveedor').length,'cart','#12a789'],['Artículos',pr.length,'box','#e89d39'],['Borradores de factura',eur(drafts.reduce((a,x)=>a+x.total,0)),'doc','#3e89e9']];html=hero('Tu empresa, bajo control.',c.name+' · '+c.region,access('ventas',true)?'Nuevo documento':'')+'<div class="sectionhead"><h2>Actividad comercial</h2><small>Datos reales de la empresa</small>'+(access('gestion')?'<button class="mini" id="managementhome">Cuadro de mando de dirección</button>':'')+'</div><div class="cards">'+stats.filter((x,i)=>access(['clientes','proveedores','articulos','ventas'][i])).map(x=>`<div class="card kpi"><div class="khead">${x[0]}${tile(x[2],x[3])}</div><strong>${x[1]}</strong><span class="sub">Registro acumulado</span></div>`).join('')+'</div><div class="sectionhead"><h2>Áreas operativas</h2><small>ERP360 Local · '+esc(me.version||'Desarrollo')+'</small></div><div class="modules">'+modules.filter(x=>moduleKeys[x[0]]&&moduleVisible(x[0])).map(x=>`<button class="module" data-open="${x[0]}">${tile(x[2],x[3])}<div><b>${x[0]}</b><small>${x[1]}</small></div></button>`).join('')+'</div><div class="sectionhead"><h2>Últimos documentos</h2></div>'+docTable(ds.slice(0,6),false)+'<div class="sectionhead"><h2>Próximos módulos</h2></div><div class="modules">'+pending.map(x=>`<div class="module">${tile('clock','#64748b')}<div><b>${x}</b><small>No disponible todavía</small></div></div>`).join('')+'</div>';action=newDoc;post=()=>{document.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>go(b.dataset.open));if($('managementhome'))$('managementhome').onclick=()=>managementDashboardHome(p())}}
else if(active==='CRM'){const base=p(),policy=access('clientes')?await api(base+'/crm/scope-policy'):null;if(n!==seq||base!==p())return;crmScoped=!!policy?.restricted;if(crmScoped&&!crmDeskState&&!crmAgendaState&&!crmBoardState)crmDeskState={base,month:crmLocalDay().slice(0,7),overdue:false,customer_offset:0,opportunity_offset:0,activity_offset:0,goal_offset:0};const desk=crmDeskState?.base===base&&access('clientes'),agenda=!desk&&crmAgendaState?.base===base&&access('clientes'),board=!desk&&!agenda&&crmBoardState?.base===base&&access('clientes');html=hero(desk?'CRM · Mi escritorio comercial':agenda?'CRM · Agenda comercial':board?'CRM · Embudo comercial':'CRM · Prospectos',c.name,desk||crmScoped&&!agenda?'':access('crm',true)?(agenda?'Nueva actividad':board?'Nueva oportunidad':'Nuevo prospecto'):'')+'<div id="crmregister"></div>';action=()=>agenda?crmActivityChoose(base):board?opportunityCreate(base):crmEdit(base);post=()=>desk?crmDeskLoad(base):agenda?crmAgendaLoad(base):board?crmBoardLoad(base):crmList(base)}
else if(['Clientes','Proveedores'].includes(active)){const base=p(),k=active==='Clientes'?'cliente':'proveedor',a=(await api(base+'/contacts')).filter(x=>x.kind===k),allow=access(moduleKeys[active],true);html=hero(active,c.name,allow?'Nuevo '+k:'')+'<section id="contactdirectory" aria-label="Directorio comercial"></section>';action=()=>editRecord('contacts',null,k,allow);post=()=>mountContactDirectory(a,base,k,allow)}
else if(active==='Artículos'){const base=p();let [first,cat]=await Promise.all([api(base+'/products-page?q='+encodeURIComponent($('search').value)),api(base+'/catalogue?include_classifications=false')]),allow=access('articulos',true);html=hero('Catálogo de artículos',c.name,allow?'Nuevo artículo':'')+'<div class="sectionhead"><h2>Herramientas de catálogo</h2><div class="actionbar"><button class="mini" id="scanproduct">Buscar código</button><button class="mini" id="exportcatalogue">Exportar CSV</button>'+(allow?'<button class="primary" id="importcatalogue">Importar CSV</button>':'')+'</div></div><div id="cataloguepage"></div><div class="sectionhead"><h2>Familias y subfamilias</h2>'+(allow?'<button class="primary" id="newfamily">Nueva familia</button>':'')+'</div>'+table(['Código','Familia','Familia superior'],cat.families.map(x=>[esc(x.code),esc(x.name),esc(x.parent_name||'—')]));action=()=>editRecord('products',null,null,allow);post=()=>{$('scanproduct').onclick=scanProduct;$('exportcatalogue').onclick=exportCatalogue;if($('importcatalogue'))$('importcatalogue').onclick=importCatalogue;if($('newfamily'))$('newfamily').onclick=()=>newFamily(cat.families);mountCatalogue(first,cat,base,c.region,allow)}}
else if(active==='Centros'){let a=await api(p()+'/centers'),allow=access('centros',true);html=hero('Centros de trabajo',c.name+' · Oficinas, tiendas y establecimientos',allow?'Nuevo centro':'')+table(['Código','Centro','Municipio','Teléfono','Estado','Ficha'],a.map(x=>[esc(x.code),esc(x.name),esc(x.city),esc(x.phone),status(x.active),editBtn(x.id,allow)]));action=()=>editRecord('centers',null,null,allow);post=()=>bindEdit(a,x=>editRecord('centers',x,null,allow))}
else if(active==='Mi empresa'){let a=await api(p()+'/profile'),allow=access('empresa',true);html=hero('Identidad empresarial',c.name,allow?'Editar ficha':'')+'<div class="cards profilecards">'+[['Razón social',a.name],['NIF',a.tax_id],['Régimen fiscal',a.region],['Nombre comercial',a.trade_name],['Domicilio',a.address],['Municipio',a.city],['Provincia',a.province],['Código postal',a.postcode],['País',a.country],['Correo',a.email],['Teléfono',a.phone],['Web',a.website]].map(([k,v])=>`<div class="card"><span class="sub">${esc(k)}</span><h3>${esc(v||'—')}</h3></div>`).join('')+'</div>';action=()=>editRecord('profile',a,null,allow)}
else if(active==='Ventas'){let [a,rs]=await Promise.all([api(p()+'/documents'),access('almacen')?api(p()+'/reservations'):Promise.resolve([])]);html=hero('Ventas',c.name+' · Documentos no fiscales',access('ventas',true)?'Nuevo documento':'')+'<p class="notice">No se emiten facturas fiscales ni se contabilizan estos documentos.</p>'+docTable(a,true,rs)+(access('almacen')?'<div class="sectionhead"><h2>Reservas de pedidos activas</h2></div>'+table(['Pedido','Almacén','Identificadores reservados','Fecha UTC','Acción'],rs.map(x=>['#'+x.order_id,esc(x.warehouse),x.allocations.map(t=>esc(t.code)+' · '+units(t.quantity)).join('<br>')||'Sin identificar',esc(x.created),access('ventas',true)&&access('almacen',true)?`<button class="mini" data-release="${x.id}">Liberar</button>`:'—'])):'');action=newDoc;post=()=>{document.querySelectorAll('[data-reserve]').forEach(b=>b.onclick=()=>reserveSale(b.dataset.reserve));document.querySelectorAll('[data-release]').forEach(b=>b.onclick=async()=>{if(!confirm('¿Liberar la reserva del pedido?'))return;b.disabled=true;try{await api(p()+'/reservations/'+b.dataset.release+'/release','POST');toast('Reserva liberada');render()}catch(e){toast(e.message);b.disabled=false}});document.querySelectorAll('[data-dispatch]').forEach(b=>b.onclick=()=>dispatchSale(b.dataset.dispatch));document.querySelectorAll('[data-dispatch-trace]').forEach(b=>b.onclick=()=>viewDispatchTrace(b.dataset.dispatchTrace));document.querySelectorAll('[data-detail]').forEach(b=>b.onclick=()=>details(b.dataset.detail));document.querySelectorAll('[data-convert]').forEach(b=>b.onclick=async()=>{b.disabled=true;try{await api(p()+'/documents/'+b.dataset.convert+'/convert','POST');toast('Documento convertido');render()}catch(e){toast(e.message);b.disabled=false}})}}
else if(active==='Facturación'){const base=p(),[d,rec,lab]=await Promise.all([api(base+'/billing'),api(base+'/billing/contracts'),api(base+'/billing/lab')]),w=access('facturacion',true);html=hero('Facturación',c.name+' · Preparación no fiscal',w&&access('ventas')?'Preparar borrador':'')+'<p class="notice">Módulo en desarrollo: no emite facturas, no consume numeración fiscal, no remite registros a Hacienda.</p>'+table(['Borrador','Cliente','Tipo','Serie prevista','Fecha UTC','Total','Revisión','Acción'],d.preparations.map(x=>['B-'+x.id,esc(x.customer),esc(x.kind),esc(x.code)+' / '+x.year,esc(x.created),eur(x.total),x.warnings.length?x.warnings.length+' avisos':'Sin avisos básicos',`<button class="mini" data-billing-detail="${x.id}">Ver</button>`]))+'<div class="sectionhead"><h2>Series de facturación</h2>'+(w?'<button class="primary" id="newseries">Nueva serie</button>':'')+(w&&access('empresa',true)?'<button class="mini" id="brandbilling">Imagen corporativa</button>':'')+(w&&access('ventas')?'<button class="mini" id="groupbilling">Agrupar documentos</button>':'')+'</div><p class="notice">Configuración preliminar. Número inicial previsto, no asignado a documentos.</p>'+table(['Código','Descripción','Tipo','Ejercicio','Número inicial'],d.series.map(x=>[esc(x.code),esc(x.label),esc(x.kind),x.year,x.first_number]))+'<div class="sectionhead"><h2>Contratos recurrentes</h2>'+(w&&access('ventas')?'<button class="primary" id="newcontract">Nuevo contrato</button>':'')+'</div><p class="notice">Generación manual del periodo vencido. No emite ni envía facturas.</p>'+table(['Contrato','Cliente','Serie','Periodicidad','Próximo periodo','Estado','Acciones'],rec.contracts.map(x=>[esc(x.label),esc(x.customer),esc(x.series_code),x.frequency+' mes(es)',esc(x.next_date),status(x.active),w?`<button class="mini" data-contract-status="${x.id}">${x.active?'Pausar':'Reactivar'}</button>`+(x.active&&x.next_date<=rec.today&&access('ventas')?` <button class="mini" data-contract-run="${x.id}">Generar borrador</button>`:''):'—']))+'<div class="sectionhead"><h2>Registros de laboratorio</h2><button class="mini" id="verifylab">Verificar cadena</button><button class="mini" id="vfselftest">Ensayo AEAT</button><button class="mini" id="vfxml">XML y XSD</button><button class="mini" id="vfqr">QR de ensayo</button>'+(can('admin')?'<button class="mini" id="vfcert">Certificado digital</button><button class="mini" id="vfconnect">Conexión AEAT</button><button class="mini" id="vfqueue">Cola de ensayo</button><button class="mini" id="vfreadiness">Auditoría técnica</button><button class="mini" id="vfissue">Emisión de ensayo</button><button class="mini" id="feinbox">Facturas recibidas</button><button class="mini" id="faceroutes">DIR3 y FACe</button>':'')+'</div><p class="notice">Simulación local. Numeración LAB, huellas internas no reglamentarias. Sin remisión ni efectos fiscales.</p>'+table(['Secuencia','Identificador','Revisión','Fecha UTC','Huella','Acción'],lab.map(x=>[x.seq,esc(x.label),x.revision,esc(x.created),esc(x.hash.slice(0,16))+'…',`<button class="mini" data-lab-record="${x.id}">Consultar</button>`]));action=()=>prepareBilling(d.series);post=()=>{$('verifylab').onclick=()=>verifyLab(base);$('vfselftest').onclick=()=>vfSelftest(base);$('vfxml').onclick=()=>vfXML(base);$('vfqr').onclick=()=>vfQR(base);if($('vfcert'))$('vfcert').onclick=()=>vfCert(base);if($('vfconnect'))$('vfconnect').onclick=()=>vfConnection(base);if($('vfqueue'))$('vfqueue').onclick=()=>vfQueue(base);if($('vfreadiness'))$('vfreadiness').onclick=()=>vfReadiness(base);if($('vfissue'))$('vfissue').onclick=()=>vfIssue(base);if($('feinbox'))$('feinbox').onclick=()=>feInbox(base);if($('faceroutes'))$('faceroutes').onclick=()=>faceRoutes(base);document.querySelectorAll('[data-lab-record]').forEach(b=>b.onclick=()=>viewLab(base,b.dataset.labRecord));if($('newseries'))$('newseries').onclick=newSeries;if($('brandbilling'))$('brandbilling').onclick=editBranding;if($('groupbilling'))$('groupbilling').onclick=()=>groupBilling(d.series);if($('newcontract'))$('newcontract').onclick=()=>newContract(d.series,rec.customers);document.querySelectorAll('[data-contract-status]').forEach(b=>b.onclick=()=>contractAction(base,rec.contracts.find(x=>x.id===Number(b.dataset.contractStatus)),false,b));document.querySelectorAll('[data-contract-run]').forEach(b=>b.onclick=()=>contractAction(base,rec.contracts.find(x=>x.id===Number(b.dataset.contractRun)),true,b));document.querySelectorAll('[data-billing-detail]').forEach(b=>b.onclick=()=>viewBilling(b.dataset.billingDetail))}}
else if(active==='Compras'){let [a,ts]=await Promise.all([api(p()+'/purchases'),api(p()+'/tariffs')]),w=access('compras',true);html=hero('Compras',c.name+' · Pedidos y recepciones',w?'Nuevo pedido':'')+table(['Pedido','Proveedor','Almacén','Estado','Total','Acciones'],a.map(x=>['PC-'+x.id,esc(x.supplier),esc(x.warehouse),esc(x.status==='pendiente'&&x.received_qty>0?'Parcialmente recibido':x.status),eur(x.total),`<div class="actionbar"><button class="mini" data-pdetail="${x.id}">Ver</button>${w&&x.status==='pendiente'?`${x.received_qty===0?`<button class="mini" data-pcancel="${x.id}">Cancelar</button>`:''}${access('almacen',true)?`<button class="mini" data-preceive="${x.id}">Registrar recepción</button>`:''}`:''}</div>`]));html+='<div class="sectionhead"><h2>Tarifas de proveedores</h2>'+(w?'<button class="primary" id="newtariff">Nueva tarifa</button>':'')+'</div><p class="sub">Busca un artículo para comparar proveedores y tramos de cantidad. Precios sin impuesto.</p>'+table(['Artículo','Proveedor','Ref. proveedor','Desde','Precio bruto','Descuento','Precio neto','Entrega (días)','Estado','Ficha'],ts.map(x=>[esc(x.sku)+' · '+esc(x.product),esc(x.supplier),esc(x.supplier_ref),x.min_qty/1000,eur(x.list_price),x.discount/100+' %',eur(x.net_price),x.lead_days,status(x.active),w?`<button class="mini" data-tariff="${x.id}">Editar</button>`:'—']));if(access('almacen'))html+='<div class="sectionhead"><h2>Asistente de aprovisionamiento</h2></div><div class="card"><p class="sub">Calcula necesidades, compara tarifas y revisa las propuestas antes de crear pedidos agrupados por proveedor y almacén.</p><div class="actionbar"><button class="primary" id="proc-cost">Priorizar coste</button><button class="mini" id="proc-time">Priorizar plazo</button></div></div>';action=newPurchase;post=()=>{if($('proc-cost'))$('proc-cost').onclick=()=>reviewProcurement('coste');if($('proc-time'))$('proc-time').onclick=()=>reviewProcurement('plazo');if($('newtariff'))$('newtariff').onclick=()=>editTariff(null);document.querySelectorAll('[data-tariff]').forEach(b=>b.onclick=()=>editTariff(ts.find(x=>x.id===Number(b.dataset.tariff))));document.querySelectorAll('[data-pdetail]').forEach(b=>b.onclick=()=>purchaseDetail(b.dataset.pdetail));document.querySelectorAll('[data-preceive]').forEach(b=>b.onclick=()=>receivePurchase(b.dataset.preceive));for(const [attr,op,msg] of [['data-pcancel','cancel','¿Cancelar el pedido?']])document.querySelectorAll('['+attr+']').forEach(b=>b.onclick=async()=>{if(!confirm(msg))return;b.disabled=true;try{await api(p()+'/purchases/'+b.getAttribute(attr)+'/'+op,'POST');toast('Operación registrada');render()}catch(e){toast(e.message);b.disabled=false}})}}
else if(active==='Almacenes'){let [ws,st,mv,rt,iv,tr,pl,quality]=await Promise.all([api(p()+'/warehouses'),api(p()+'/stock'),api(p()+'/movements'),api(p()+'/returns'),api(p()+'/inventories'),api(p()+'/trace'),access('compras')?api(p()+'/planning'):null,api(p()+'/quality')]);let w=access('almacen',true);html=hero('Almacenes e inventario',c.name+' · Existencias y trazabilidad',w?'Nuevo almacén':'')+'<div class="cards">'+[['Almacenes',ws.length,'home','#6259e8'],['Referencias con existencias',new Set(st.filter(x=>x.quantity>0).map(x=>x.product_id)).size,'box','#0d98ac'],['Movimientos recientes',mv.length,'doc','#e39537']].map(x=>`<div class="card kpi"><div class="khead">${x[0]}${tile(x[2],x[3])}</div><strong>${x[1]}</strong></div>`).join('')+'</div>'+(pl?planningPanel(pl,w):'')+qualityPanel(quality)+'<div class="sectionhead"><h2>Almacenes</h2></div>'+table(['Código','Almacén','Centro'],ws.map(x=>[esc(x.code),esc(x.name),esc(x.center_name||'—')]))+'<div class="sectionhead"><h2>Existencias</h2>'+(w?'<button class="primary" id="stockmove">Registrar movimiento</button>':'')+'</div>'+table(['Almacén','Referencia','Artículo','Físico','Reservado ventas (total)','Identificado (total)','Libre sin identificar'],st.map(x=>[esc(x.warehouse),esc(x.sku),esc(x.product),units(x.quantity),units(x.reserved_qty),units(x.traced_qty),units(x.available_qty)]))+'<div class="sectionhead"><h2>Últimos 200 movimientos</h2></div>'+table(['Fecha UTC','Tipo','Almacén','Artículo','Cantidad','Motivo'],mv.map(x=>[esc(x.created),esc(x.kind),esc(x.warehouse),esc(x.product),x.quantity/1000,esc(x.reason)]));html+='<div class="sectionhead"><h2>Devoluciones de mercancía</h2></div>'+table(['Origen','Almacén','Artículo','Cantidad original','Devuelta','Disponible','Acción'],rt.origins.map(x=>[esc(x.kind)+' #'+x.id,esc(x.warehouse),esc(x.product),Math.abs(x.quantity)/1000,x.returned_qty/1000,x.remaining_qty/1000,w&&access(x.kind==='expedicion'?'ventas':'compras',true)&&x.remaining_qty>0?`<button class="mini" data-return="${x.id}">Devolver</button>`:'—']))+'<div class="sectionhead"><h2>Histórico de devoluciones</h2></div>'+table(['Devolución','Movimiento original','Artículo','Cantidad','Motivo','Fecha UTC'],rt.history.map(x=>['D-'+x.id,x.original_movement_id,esc(x.product),x.quantity/1000,esc(x.reason),esc(x.created)]));html+='<div class="sectionhead"><h2>Inventarios físicos</h2>'+(w?'<button class="primary" id="newinventory">Nuevo recuento</button>':'')+'</div>'+table(['Inventario','Almacén','Fecha UTC','Artículos','Diferencias','Estado','Acciones'],iv.map(x=>['INV-'+x.id,esc(x.warehouse),esc(x.created),x.line_count,x.differences,esc(x.status),`<button class="mini" data-inv="${x.id}">Ver</button>${w&&x.status==='abierto'?` <button class="mini" data-count="${x.id}">Contar y cerrar</button> <button class="mini" data-cancel-inv="${x.id}">Cancelar</button>`:''}`]));html+='<div class="sectionhead"><h2>Lotes y números de serie</h2>'+(w?'<button class="primary" id="newtrace">Nuevo lote / serie</button>':'')+'</div><p class="notice">Asigna identificadores a existencias ya recibidas. Las salidas ordinarias no pueden consumir stock asignado.</p>'+table(['Artículo','Tipo','Identificador','Fabricación','Caducidad','Existencias por almacén','Acciones'],tr.units.map(x=>[esc(x.sku)+' · '+esc(x.product),esc(x.kind),esc(x.code),esc(x.manufactured||'—'),esc(x.expires||'—')+(x.expires&&x.expires<new Date().toLocaleDateString('sv-SE')?' · Vencido':''),tr.balances.filter(z=>z.trace_id===x.id).map(z=>esc(z.warehouse)+': '+z.quantity/1000).join(' / ')||'—',`<button class="mini" data-trace-view="${x.id}">Histórico</button>${access('compras')&&access('ventas')?` <button class="mini" data-recall="${x.id}">Retirada</button>`:''}${w?` <button class="mini" data-trace-move="${x.id}">Operar</button> <button class="mini" data-quality-hold="${x.id}">Bloquear</button> <button class="mini" data-quality-release="${x.id}">Desbloquear</button>`:''}`]));if(access('compras'))html+='<div class="sectionhead"><h2>Valoración económica</h2><button class="primary" id="valuation">Consultar FIFO / PMP</button></div><p class="notice">Valoración operativa por almacén. Los costes desconocidos no se contabilizan como cero.</p>';action=newWarehouse;post=()=>{if(pl)bindPlanning(pl);document.querySelectorAll('[data-quality-hold]').forEach(b=>b.onclick=()=>qualityAction(b.dataset.qualityHold,false));document.querySelectorAll('[data-quality-release]').forEach(b=>b.onclick=()=>qualityAction(b.dataset.qualityRelease,true));document.querySelectorAll('[data-recall]').forEach(b=>b.onclick=()=>recallTrace(b.dataset.recall));if($('valuation'))$('valuation').onclick=viewValuation;if($('newtrace'))$('newtrace').onclick=newTrace;document.querySelectorAll('[data-trace-view]').forEach(b=>b.onclick=()=>viewTrace(b.dataset.traceView));document.querySelectorAll('[data-trace-move]').forEach(b=>b.onclick=()=>moveTrace(tr.units.find(x=>x.id===Number(b.dataset.traceMove)),ws));if($('newinventory'))$('newinventory').onclick=newInventory;document.querySelectorAll('[data-inv]').forEach(b=>b.onclick=()=>viewInventory(b.dataset.inv,false));document.querySelectorAll('[data-count]').forEach(b=>b.onclick=()=>viewInventory(b.dataset.count,true));document.querySelectorAll('[data-cancel-inv]').forEach(b=>b.onclick=async()=>{if(!confirm('¿Cancelar el recuento sin ajustar existencias?'))return;b.disabled=true;try{await api(p()+'/inventories/'+b.dataset.cancelInv+'/cancel','POST');toast('Inventario cancelado');render()}catch(e){toast(e.message);b.disabled=false}});if($('stockmove'))$('stockmove').onclick=newMove;document.querySelectorAll('[data-return]').forEach(b=>b.onclick=()=>returnStock(rt.origins.find(x=>x.id===Number(b.dataset.return))))}}
else if(active==='Usuarios'){let a=await api(p()+'/users');html=hero('Usuarios y permisos',c.name,'Asignar usuario')+table(['Correo','Perfil','Módulos editables','Acciones'],a.map(x=>[esc(x.email),esc(x.role),Object.values(x.permissions).filter(v=>v==='write').length,`<div class="actionbar">${editBtn(x.id,true)}<button class="mini danger" data-revoke="${x.id}">Revocar acceso</button></div>`]));action=()=>modal('Asignar usuario',recordSection('Identificación del usuario',field('email','Correo','email')+field('password','Contraseña inicial (solo usuario nuevo)','password',false))+recordSection('Acceso a la empresa',select('role','Perfil',roleOptions))+'<p class="notice">La asignación afecta a la empresa activa, no a todas las organizaciones.</p>',d=>api(p()+'/users','POST',d),'record');post=()=>{bindEdit(a,editMember);document.querySelectorAll('[data-revoke]').forEach(b=>b.onclick=async()=>{if(!confirm('¿Revocar el acceso de este usuario a esta empresa?'))return;try{await api(p()+'/users/'+b.dataset.revoke,'DELETE');await boot();toast('Acceso revocado')}catch(e){toast(e.message)}})}}
else if(active==='Recursos humanos'){
 const base=p(),[o,d]=await Promise.all([api(base+'/hr/options'),api(base+'/hr/workers')]),allow=access('rrhh',true);
 html=hero('Recursos humanos',c.name+' · Organización y directorio profesional',allow?'Nuevo trabajador':'')+
 '<div class="cards">'+[['Trabajadores activos',d.counts.active_workers],['Trabajadores inactivos',d.counts.inactive_workers],['Departamentos activos',d.counts.departments],['Puestos activos',d.counts.positions]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 '<div class="sectionhead"><h2>Directorio profesional</h2><button class="mini" id="hrdepartments">Departamentos</button><button class="mini" id="hrpositions">Puestos</button><button class="mini" id="hrexpirations">Vencimientos contractuales</button><button class="mini" id="hrleaveall">Vacaciones y ausencias</button><button class="mini" id="hrschedules">Planificación laboral</button><button class="mini" id="hrreports">Informes de RRHH</button><button class="mini" id="hrperiods">Cierres mensuales</button><button class="mini" id="hrreadiness">Estado de preparación</button><button class="mini" id="hrcorrections">Incidencias de fichaje</button><button class="mini" id="hrqrterminals">Terminales QR</button></div>'+
 '<p class="notice">Estado administrativo, no alta ni baja laboral. Usa datos ficticios; no introduzcas DNI, datos de salud o información bancaria.</p>'+
 '<div id="hrdirectory"></div>';
 action=()=>hrWorkerEdit(base,o,null,[],allow);
 post=()=>{$('hrdepartments').onclick=()=>hrOrganization(base,o,'departments',allow);$('hrpositions').onclick=()=>hrOrganization(base,o,'positions',allow);mountHrDirectory(base,o,d,allow);$('hrexpirations').onclick=()=>hrExpirations(base);$('hrleaveall').onclick=()=>hrLeave(base,null,allow);$('hrschedules').onclick=()=>hrSchedules(base,null,o.centers,allow);$('hrreports').onclick=()=>hrReports(base,o.centers);$('hrperiods').onclick=()=>hrPeriods(base,allow);$('hrreadiness').onclick=()=>hrReadiness(base);$('hrcorrections').onclick=()=>hrCorrections(base,allow);$('hrqrterminals').onclick=()=>hrQrTerminals(base,o.centers,allow)};
}
else if(active==='Nóminas'){
 const base=p(),allow=access('nominas',true);
 html=hero('Nóminas',c.name+' · Preparación mensual de nóminas','')+
 '<p class="notice">Laboratorio: solo datos ficticios. Simulaciones internas; no calcula nóminas legales.</p><div class="sectionhead"><h2>Borradores laborales</h2><button class="mini" id="payrollopen">Consultar mes</button><button class="mini" id="payrollcatalog">Conceptos retributivos</button><button class="mini" id="payrollagreements">Convenios y tablas</button><button class="mini" id="payrollcontributions">Parámetros de cotización</button></div><div id="payrolllist"></div>';
 post=()=>{$('payrollopen').onclick=()=>payrollList(base,allow);$('payrollcatalog').onclick=()=>payrollCatalog(base,allow);$('payrollagreements').onclick=()=>payrollAgreements(base,allow);$('payrollcontributions').onclick=()=>payrollContributionCatalog(base,allow)};
}
else if(active==='Tesorería'){
 const base=p(),[a,m,o]=await Promise.all([api(base+'/treasury/accounts'),api(base+'/treasury/methods'),api(base+'/treasury/options')]),allow=access('tesoreria',true);
 html=hero('Tesorería',c.name+' · Bancos, cajas y medios de pago',allow?'Nueva cuenta de tesorería':'')+
 '<div class="cards">'+[['Bancos activos',a.filter(x=>x.kind==='banco'&&x.active).length],['Cajas activas',a.filter(x=>x.kind==='caja'&&x.active).length],['Medios activos',m.filter(x=>x.active).length]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 '<div class="sectionhead"><h2>Cuentas de tesorería</h2><button class="mini" id="treasurybalances">Consultar saldos contables</button><button class="mini" id="portfolioopen">Cartera de clientes y proveedores</button><button class="mini" id="bankstatements">Extractos bancarios</button><button class="mini" id="sepaopen">Remesas SEPA</button><button class="mini" id="forecastopen">Previsiones de liquidez</button><button class="primary" id="financialdashboard">Cuadro de mando financiero</button><button class="mini" id="treasuryreadiness">Estado de preparación</button></div><p class="notice">Sin conexión bancaria ni ejecución de pagos. Cada cuenta se vincula a una subcuenta contable individual en EUR.</p>'+
 table(['Código','Denominación','Tipo','Subcuenta','IBAN','Centro','Estado','Ficha'],a.map(x=>[esc(x.code),esc(x.name),x.kind==='banco'?'Banco':'Caja',esc(x.account_code),x.iban?'•••• '+esc(x.iban.slice(-4)):'—',esc(x.center_name||'Todos'),status(x.active),'<button class="mini" data-treasury="'+x.id+'">Ver ficha</button>']))+
 '<div class="sectionhead"><h2>Medios de cobro y pago</h2>'+(allow?'<button class="mini" id="treasurymethod">Nuevo medio de pago</button>':'')+'</div>'+
 table(['Código','Denominación','Tipo','Cuenta asociada','Estado','Ficha'],m.map(x=>[esc(x.code),esc(x.name),esc(x.kind),esc(x.treasury_code||'Sin asignar'),status(x.active),'<button class="mini" data-tmethod="'+x.id+'">Ver medio</button>']));
 action=()=>treasuryAccount(base,o,null,allow);
 post=()=>{$('treasurybalances').onclick=()=>treasuryBalances(base,o);$('portfolioopen').onclick=()=>portfolioHome(base,o);$('bankstatements').onclick=()=>bankStatements(base,a);$('sepaopen').onclick=()=>sepaHome(base);$('forecastopen').onclick=()=>forecastHome(base,o);$('financialdashboard').onclick=()=>financialDashboard(base,o);$('treasuryreadiness').onclick=()=>treasuryReadiness(base);if($('treasurymethod'))$('treasurymethod').onclick=()=>treasuryMethod(base,a,null,allow);
 document.querySelectorAll('[data-treasury]').forEach(b=>b.onclick=()=>treasuryAccount(base,o,a.find(x=>x.id===Number(b.dataset.treasury)),allow));
 document.querySelectorAll('[data-tmethod]').forEach(b=>b.onclick=()=>treasuryMethod(base,a,m.find(x=>x.id===Number(b.dataset.tmethod)),allow))};
}
else if(active==='Contabilidad'){
 const base=p(),[d,y]=await Promise.all([api(base+'/accounting/accounts'),api(base+'/accounting/years')]),allow=access('contabilidad',true),a=d.accounts;
 html=hero('Plan contable',c.name+' · Catálogo contable independiente',allow?'Nueva cuenta':'')+
 '<div class="cards">'+[['Cuentas principales',a.filter(x=>!x.parent_id).length],['Subcuentas',a.filter(x=>x.parent_id).length],['Activas',a.filter(x=>x.active).length]].map(x=>'<div class="card kpi"><span>'+esc(x[0])+'</span><strong>'+x[1]+'</strong></div>').join('')+'</div>'+
 '<div class="sectionhead"><h2>Ejercicio de trabajo</h2><button class="mini" id="accountingyears">Ejercicios contables</button><button class="mini" id="journalopen">Libro diario</button><button class="mini" id="ledgeropen">Libro mayor</button><button class="mini" id="extdocs">Facturas externas</button><button class="mini" id="taxbooks">Libros fiscales</button><button class="mini" id="assetsopen">Inmovilizado</button><button class="mini" id="adjustmentsopen">Ajustes contables</button><button class="mini" id="trialopen">Sumas y saldos</button><button class="mini" id="statementsopen">Estados financieros</button><button class="mini" id="yearendopen">Cierre y apertura</button><button class="mini" id="reportcenter">Informes y exportaciones</button><button class="mini" id="accountingaudit">Auditoría contable</button>'+(access('gestion')?'<button class="mini" id="budgetopen">Presupuestos económicos</button><button class="mini" id="managementdashboard">Cuadro de mando de dirección</button>':'')+(access('analitica')?'<button class="mini" id="analyticsopen">Contabilidad analítica</button>':'')+(access('gestion')&&access('ventas')&&access('compras')&&access('almacen')?'<button class="mini" id="profitopen">Margen por productos</button>':'')+(access('gestion')&&access('ventas')&&access('compras')&&access('almacen')&&access('tesoreria')&&access('clientes')?'<button class="mini" id="customerprofitopen">Rentabilidad por clientes</button>':'')+'</div><p class="notice">'+esc(y.years.find(x=>x.id===y.selected_id)?.label||'Sin ejercicio seleccionado')+'</p><div class="sectionhead"><h2>Cuadro de cuentas</h2>'+(allow?'<button class="mini" id="chartseed">Cargar plantilla PGC</button>':'')+'</div><p class="notice">Plantilla inicial de referencia, no exhaustiva. Los códigos fiscales de ERP360 son orientativos.</p>'+
 table(['Código','Denominación','Grupo','Origen','Estado','Ficha'],a.map(x=>['<strong>'+esc(x.code)+'</strong>',esc(x.name),esc(x.code[0]+' · '+d.groups[x.code[0]]),esc(({pgc:'PGC',erp360:'ERP360',custom:'Personalizada'})[x.origin]),status(x.active),editBtn(x.id,allow)]));
 action=()=>editAccountingAccount(base,null,allow);
 post=()=>{$('accountingyears').onclick=()=>accountingYears(base);$('journalopen').onclick=()=>journalList(base,y.selected_id);$('ledgeropen').onclick=()=>ledgerHome(base,y.selected_id);$('extdocs').onclick=()=>externalDocs(base);$('taxbooks').onclick=()=>taxBooks(base);$('assetsopen').onclick=()=>assetsHome(base);$('adjustmentsopen').onclick=()=>adjustmentsHome(base);$('trialopen').onclick=()=>trialBalance(base,y.selected_id);$('statementsopen').onclick=()=>financialStatements(base,y.selected_id);$('yearendopen').onclick=()=>yearEndHome(base,y.selected_id);$('reportcenter').onclick=()=>accountingReports(base,y.selected_id);$('accountingaudit').onclick=()=>accountingAudit(base);if($('budgetopen'))$('budgetopen').onclick=()=>managementBudgets(base,y.selected_id);if($('managementdashboard'))$('managementdashboard').onclick=()=>managementDashboardHome(base,y.selected_id);if($('analyticsopen'))$('analyticsopen').onclick=()=>analyticsHome(base,y.selected_id);if($('profitopen'))$('profitopen').onclick=()=>managementProfitability(base);if($('customerprofitopen'))$('customerprofitopen').onclick=()=>managementCustomerProfit(base);bindEdit(a,x=>editAccountingAccount(base,x,allow));if($('chartseed'))$('chartseed').onclick=()=>modal('Cargar plantilla inicial PGC','<p>Se añadirán las cuentas de referencia que falten. No se modificarán las cuentas existentes ni sus estados.</p><p class="notice">No constituye un catálogo oficial exhaustivo.</p>',()=>api(base+'/accounting/accounts/seed','POST',{}))};
}
else if(active==='Auditoría'){let a=await api(p()+'/audit');html=hero('Auditoría',c.name+' · Últimas 200 operaciones')+table(['Fecha (UTC)','Usuario','Acción','Detalle'],a.map(x=>[esc(x.created),esc(x.email),esc(x.action),esc(x.detail)]))}if(n!==seq)return;root.innerHTML=html;bindNew(action);post?.();enhanceWorkspace(root);}catch(e){if(n===seq)root.innerHTML=`<p class="error" role="alert">${esc(e.message)}</p>`}finally{if(n===seq)root.setAttribute('aria-busy','false')}}
function newSeries(){const base=p();modal('Nueva serie de facturación',recordSection('Identificación de la serie',field('code','Código')+field('label','Descripción')+select('kind','Tipo',[['ordinaria','Ordinaria'],['rectificativa','Rectificativa (prevista)'],['simplificada','Simplificada (prevista)']]))+recordSection('Ejercicio y numeración prevista',field('year','Ejercicio','number',true,'min="2000" max="2199" value="'+new Date().getFullYear()+'"')+field('first_number','Número inicial previsto','number',true,'min="1" max="999999999" value="1"'))+'<p class="notice">Configuración de una serie. No emite ni contabiliza documentos.</p>',d=>api(base+'/billing/series','POST',{...d,year:Number(d.year),first_number:Number(d.first_number)}),'record')}
async function groupBilling(series){try{const base=p(),src=await api(base+'/billing/sources');if(base!==p())return;const ss=series.filter(x=>x.kind==='ordinaria');if(!ss.length||src.length<2){toast('Se necesitan una serie y dos documentos disponibles');return}modal('Agrupar documentos',select('series_id','Serie',ss.map(x=>[x.id,x.code+' / '+x.year]))+'<p class="notice">Mismo cliente, centro y ejercicio; hasta 30 documentos y 100 líneas.</p><div id="groupitems" style="max-height:300px;overflow:auto">'+src.map(x=>'<label style="display:block;padding:6px"><input type="checkbox" value="'+x.id+'"> #'+x.id+' · '+esc(x.customer)+' · '+esc(x.date)+' · '+eur(x.total)+'</label>').join('')+'</div>',d=>api(base+'/billing/group','POST',{series_id:Number(d.series_id),source_ids:[...$('groupitems').querySelectorAll('input:checked')].map(e=>Number(e.value))}))}catch(e){toast(e.message)}}
function newContract(series,customers){const base=p(),ss=series.filter(x=>x.kind==='ordinaria');if(!ss.length||!customers.length){toast('Crea una serie ordinaria y un cliente activo');return}modal('Nuevo contrato recurrente',field('label','Nombre del contrato')+select('contact_id','Cliente',customers.map(x=>[x.id,x.name]))+select('series_id','Serie del primer periodo',ss.map(x=>[x.id,x.code+' / '+x.year]))+field('start_date','Primer periodo','date')+select('frequency','Periodicidad',[[1,'Mensual'],[3,'Trimestral'],[6,'Semestral'],[12,'Anual']])+'<p class="notice">Conceptos de precio fijo sin descuento, retención ni recargo; los borradores se pueden revisar después.</p><div id="contractlines"></div><button type="button" class="mini" id="addcontractline">+ Concepto</button>',d=>api(base+'/billing/contracts','POST',{label:d.label,contact_id:Number(d.contact_id),series_id:Number(d.series_id),start_date:d.start_date,frequency:Number(d.frequency),lines:[...$('contractlines').children].map(r=>({description:r.querySelector('[data-k=description]').value,quantity:r.querySelector('[data-k=quantity]').value,price:r.querySelector('[data-k=price]').value,tax:r.querySelector('[data-k=tax]').value}))}));function add(){if($('contractlines').children.length>=30)return;const r=document.createElement('div');r.className='card';r.style.marginBottom='8px';r.innerHTML='<label>Concepto<input data-k="description" maxlength="500" required></label><div class="recordgrid"><label>Cantidad<input data-k="quantity" type="number" min="0.001" step="0.001" value="1" required></label><label>Precio (€)<input data-k="price" type="number" min="0" step="0.01" required></label><label>Impuesto (%)<input data-k="tax" type="number" min="0" max="100" step="0.01" required></label></div><button type="button" class="mini danger">Quitar</button>';r.querySelector('button').onclick=()=>r.remove();$('contractlines').append(r)}add();$('addcontractline').onclick=add}
async function contractAction(base,x,generate,b){if(!x||base!==p())return;if(!confirm(generate?'¿Preparar el borrador del periodo '+x.next_date+'?':x.active?'¿Pausar contrato?':'¿Reactivar contrato?'))return;b.disabled=true;try{await api(base+'/billing/contracts/'+x.id+(generate?'/generate':'/status'),generate?'POST':'PUT',generate?{period:x.next_date}:{active:!x.active});if(base===p()){toast(generate?'Borrador preparado':'Contrato actualizado');render()}}catch(e){toast(e.message);b.disabled=false}}

async function prepareBilling(series){try{const base=p(),src=await api(base+'/billing/sources');if(base!==p())return;const ss=series.filter(x=>x.kind==='ordinaria'||x.kind==='simplificada');if(!ss.length||!src.length){toast('Crea una serie ordinaria y un borrador de factura en Ventas');return}modal('Preparar borrador no fiscal',select('source_id','Documento de ventas',src.map(x=>[x.id,'#'+x.id+' · '+x.customer+' · '+eur(x.total)]))+select('series_id','Serie prevista',ss.map(x=>[x.id,x.code+' / '+x.year+' · '+x.kind]))+'<p class="notice">Se conserva una copia de los datos comerciales y fiscales actuales. No se asigna número de factura.</p>',d=>api(base+'/billing/preparations','POST',{source_id:Number(d.source_id),series_id:Number(d.series_id)}))}catch(e){toast(e.message)}}
const fiscalNames={sujeta:'Sujeta y no exenta',exenta:'Exenta',no_sujeta:'No sujeta',inversion:'Inversión del sujeto pasivo',pendiente:'Pendiente de clasificación'};
const paymentNames={transferencia:'Transferencia',efectivo:'Efectivo',tarjeta:'Tarjeta',domiciliacion:'Domiciliación prevista',cheque:'Cheque',otro:'Otro'};
function paymentView(d){const plan=d.payment_plan||{installments:[],status:'sin_plan'};return '<h3>Previsión de cobros</h3><p class="notice">'+(plan.status==='requiere_revision'?'El líquido ha cambiado: requiere revisión.':'Previsión no fiscal. No acredita cobros ni genera deuda.')+'</p>'+table(['Vencimiento','Forma de pago','Importe previsto'],plan.installments.map(x=>[esc(x.date),esc(paymentNames[x.method]),eur(x.amount)]))+(plan.note?'<p>'+esc(plan.note)+'</p>':'')}
async function downloadBillingPdf(base,id,revision){try{if(base!==p())return;const response=await fetch('/api'+base+'/billing/preparations/'+id+'/pdf?revision='+revision,{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!response.ok){const d=await response.json().catch(()=>({}));throw Error(d.detail||'No se pudo generar el PDF')}const blob=await response.blob();if(base!==p())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ERP360-B-'+id+'-R'+revision+'.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}}
async function editBranding(){try{const base=p(),b=await api(base+'/billing/branding');if(base!==p())return;modal('Imagen corporativa de facturación',field('color','Color corporativo','color',true)+field('footer','Texto de cierre (máx. 300 caracteres)','text',false,'maxlength="300"')+'<p class="notice">Se aplica a las nuevas descargas de borradores, también históricos. No cambia datos fiscales ni elimina la marca de borrador.</p><label>Logotipo PNG o JPEG (máximo 500 KB)<input type="file" id="brandlogo" accept="image/png,image/jpeg"></label><p>'+ (b.logo_present?'Logotipo configurado. Selecciona otro para sustituirlo.':'Sin logotipo personalizado.')+'</p><label><input id="removelogo" type="checkbox"> Eliminar logotipo existente</label>',async f=>{const file=$('brandlogo').files[0],remove=$('removelogo').checked;let logo=null;if(file){if(remove||file.size>512000)throw Error('Elige sustituir o eliminar; máximo 500 KB');logo=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('No se pudo leer el logotipo'));reader.readAsDataURL(file)})}return api(base+'/billing/branding','PUT',{color:f.color,footer:f.footer,logo,remove_logo:remove})});$('f_color').value=b.color;$('f_footer').value=b.footer}catch(e){toast(e.message)}}

function billingView(d){const party=x=>'<p><b>'+esc(x.name)+'</b><br>'+esc(x.tax_id||'NIF pendiente')+'<br>'+esc([x.address,x.postcode,x.city,x.province,x.country].filter(Boolean).join(' · '))+'</p>',t=d.totals;return '<p class="notice">Sin número fiscal · '+esc(d.series.code)+' / '+d.series.year+' · '+esc(d.series.kind)+' · Revisión '+d.revision+'</p>'+(d.correction?'<p class="notice">Reversión simulada de B-'+d.correction.original_id+' · Revisión '+d.correction.original_revision+' · '+esc(d.correction.reason)+'</p>':'')+(d.source_ids?.length>1?'<p class="notice">Documentos agrupados: '+d.source_ids.map(x=>'#'+x).join(', ')+'</p>':'')+(d.contract_id?'<p class="notice">Contrato #'+d.contract_id+' · Periodo '+esc(d.contract_period)+'</p>':'')+'<div class="recordgrid"><div><h3>Emisor</h3>'+party(d.issuer)+'</div><div><h3>Cliente</h3>'+party(d.customer)+'</div></div>'+table(['Concepto','Cantidad','Precio','Dto.','Base','Tratamiento',esc(d.issuer.region),'Cuota','Recargo'],d.lines.map(x=>[esc(x.description),units(x.quantity),eur(x.price),(x.discount||0)/100+' %',eur(x.base),esc(fiscalNames[x.treatment||(x.tax?'sujeta':'pendiente')])+(x.fiscal_reference?'<br><small>'+esc(x.fiscal_reference)+'</small>':''),x.tax/100+' %',eur(x.tax_amount),eur(x.surcharge_amount||0)]))+table(['Tratamiento','Tipo','Base','Cuota','Tipo recargo','Recargo'],d.taxes.map(x=>[esc(fiscalNames[x.treatment||(x.rate?'sujeta':'pendiente')]),x.rate/100+' %',eur(x.base),eur(x.tax),(x.surcharge_rate||0)/100+' %',eur(x.surcharge||0)]))+'<div class="recordgrid"><div><p>Descuento: '+eur(t.discount||0)+'</p><p>Base: '+eur(t.base)+'</p><p>Impuesto: '+eur(t.tax)+'</p><p>Recargo: '+eur(t.surcharge||0)+'</p></div><div><p>Total antes de retención: '+eur(t.total)+'</p><p>Retención: '+eur(t.withholding||0)+'</p><h3>Líquido: '+eur(t.payable??t.total)+'</h3></div></div>'+d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join('')+paymentView(d)}
async function reverseBilling(d,base){try{const data=await api(base+'/billing');if(base!==p())return;const ss=data.series.filter(x=>x.kind==='rectificativa');if(!ss.length){toast('Crea una serie rectificativa del ejercicio actual');return}modal('Simular reversión total de B-'+d.id,select('series_id','Serie rectificativa prevista',ss.map(x=>[x.id,x.code+' / '+x.year]))+field('reason','Motivo','text',true,'maxlength="300"')+'<p class="notice">Se preparará una copia negativa de la revisión '+d.revision+' por '+eur(-(d.totals.payable??d.totals.total))+'. No se anula el original ni se generan efectos fiscales o monetarios.</p>',f=>api(base+'/billing/preparations/'+d.id+'/reverse','POST',{revision:d.revision,series_id:Number(f.series_id),reason:f.reason}))}catch(e){toast(e.message)}}

function recordLab(base,d){if(base!==p())return;modal('Registrar simulación · B-'+d.id,'<p class="notice">Se guardará una copia de la revisión '+d.revision+' con identificador LAB y huella SHA-256 interna. No se asignará numeración fiscal ni se enviarán datos a la AEAT. El borrador podrá seguir editándose.</p>',()=>api(base+'/billing/preparations/'+d.id+'/lab','POST',{revision:d.revision}))}
async function verifyLab(base){try{const d=await api(base+'/billing/lab/verify');if(base!==p())return;modal('Verificación de cadena local','<p class="notice">'+(d.ok?'Cadena interna íntegra':'Se han detectado inconsistencias')+' · '+d.count+' registros</p><p style="overflow-wrap:anywhere">'+esc(d.head||'Sin registros')+'</p>'+table(['Secuencia','Incidencia'],d.issues.map(x=>[x.seq,esc(x.problem)]))+'<p class="notice">La verificación local no constituye certificación VERI*FACTU.</p>',null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}
const vfQueueStates={pendiente:'Pendiente',espera:'Espera de reintento',correcto:'Correcto (simulado)',parcial:'Parcial (simulado)',incorrecto:'Rechazado (simulado)',revision_manual:'Revisión manual'};
function vfIssueKey(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')}
async function vfIssue(base){try{const d=await api(base+'/billing/issuance-lab');if(base!==p())return;modal('Emisión de ensayo · registros aislados','<p class="notice">NO ES FACTURACIÓN FISCAL. Sin clientes reales, sin series comerciales y sin remisión.</p><div class="actionbar"><button type="button" class="mini" id="vfnewissue">Nueva alta de ensayo</button><button type="button" class="mini" id="vfcheckissue">Verificar cadena</button><button type="button" class="mini" id="vfexportissue">Exportar expediente ZIP</button></div>'+table(['Secuencia','Número LAB','Tipo','Fecha UTC','Acción'],d.items.map(x=>[x.seq,esc(x.number),esc(x.kind)+(x.cancelled?' · Anulada':''),esc(x.created),'<button type="button" class="mini" data-vfissueid="'+x.id+'">Ver</button>'])),null);$('save').classList.add('hidden');$('vfnewissue').onclick=()=>{const key=vfIssueKey();modal('Alta de ensayo',select('region','Impuesto ilustrativo',[['IGIC','IGIC 7 %'],['IVA','IVA 21 %']])+'<label>Base ficticia (euros)<input name="amount" type="number" min="0.01" max="1000000" step="0.01" value="100" required></label><p class="notice">Solo operación sintética de servicio; no representa una factura real.</p>',f=>api(base+'/billing/issuance-lab','POST',{request_key:key,region:f.region,base_cents:Math.round(Number(f.amount)*100)}))};$('vfexportissue').onclick=()=>vfArchive(base);$('vfcheckissue').onclick=async()=>{try{const x=await api(base+'/billing/issuance-lab/verify');if(base!==p())return;modal('Integridad de emisión LAB','<p class="notice">'+(x.ok?'Cadena local íntegra':'Inconsistencias detectadas')+' · '+x.count+' registros</p><p style="overflow-wrap:anywhere">'+esc(x.head)+'</p>'+table(['Secuencia','Incidencia'],x.issues.map(y=>[y.seq,esc(y.problem)])),null);$('save').classList.add('hidden')}catch(e){toast(e.message)}};$('fields').querySelectorAll('[data-vfissueid]').forEach(b=>b.onclick=()=>vfIssueDetail(base,d.items.find(x=>x.id===Number(b.dataset.vfissueid))))}catch(e){toast(e.message)}}
async function vfArchive(base){try{if(base!==p())return;const r=await fetch('/api'+base+'/billing/issuance-lab/archive/zip',{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.detail||'No se pudo exportar')}const blob=await r.blob();if(base!==p())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ERP360-EXPEDIENTE-LAB-NO-FISCAL.zip';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}}
async function vfIssuePdf(base,id){try{if(base!==p())return;const r=await fetch('/api'+base+'/billing/issuance-lab/'+id+'/pdf',{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.detail||'No se pudo generar el PDF')}const blob=await r.blob();if(base!==p())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ERP360-LAB-'+id+'-NO-FISCAL.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}}

function feSummary(d){return '<p class="notice">Recepción documental pendiente de revisión. No se contabiliza ni se ordena el pago.</p>'+table(['Dato','Valor'],[['Proveedor',esc(d.seller_nif)],['Destinatario',esc(d.buyer_nif)],['Serie y número',esc((d.series?d.series+'/':'')+d.number)],['Fecha',esc(d.issued)],['Líneas',d.lines],['Base antes de impuestos',esc(d.totals.TotalGrossAmountBeforeTaxes)+' EUR'],['Cuotas repercutidas',esc(d.totals.TotalTaxOutputs)+' EUR'],['Retenciones',esc(d.totals.TotalTaxesWithheld)+' EUR'],['Total factura',esc(d.totals.InvoiceTotal)+' EUR'],['Pendiente',esc(d.totals.TotalOutstandingAmount)+' EUR'],['Firma',d.signature_present?'Presente, NO verificada':'No presente'],['Validación XSD',esc(d.xsd_status)+(d.xsd_valid===null?'':d.xsd_valid?' · válida según XSD instalado':' · no válida')]])+'<p style="overflow-wrap:anywhere">SHA-256: '+esc(d.sha256)+'</p><p class="notice">'+d.warnings.map(x=>esc(x)).join(' · ')+'</p>'}
async function feRaw(base,raw,preview,sha){const r=await fetch('/api'+base+'/billing/facturae-inbox'+(preview?'/preview':''),{method:'POST',headers:{'X-ERP-Request':'1','Content-Type':'application/xml',...(sha?{'X-ERP-XML-SHA256':sha}:{})},body:raw});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'No se pudo leer el documento');return d}
async function faceRoutes(base){try{const d=await api(base+'/billing/face-routes');if(base!==p())return;modal('DIR3 y FACe · relaciones administrativas','<p class="notice">Directorio local. Los códigos y relaciones requieren comprobación manual en el <a href="https://face.gob.es/es/directorio/administraciones" target="_blank" rel="noopener noreferrer">directorio oficial FACe</a>. Sin presentación.</p><div class="actionbar"><button type="button" class="mini" id="facenew">Nueva relación</button><button type="button" class="mini" id="facecheck">Revisar borrador</button></div>'+table(['Cliente','Relación','Oficina','Órgano','Unidad','Revisión manual','Estado','Acción'],d.routes.map(x=>[esc(x.customer),esc(x.label),esc(x.office),esc(x.manager),esc(x.unit),esc(x.reviewed||'Pendiente'),x.active&&x.customer_active?'Activa':'Inactiva','<button type="button" class="mini" data-faceid="'+x.id+'">Editar</button>'])),null);$('save').classList.add('hidden');$('facenew').onclick=()=>faceEdit(base,d,null);$('facecheck').onclick=()=>faceCheck(base,d);$('fields').querySelectorAll('[data-faceid]').forEach(b=>b.onclick=()=>faceEdit(base,d,d.routes.find(x=>x.id===Number(b.dataset.faceid))))}catch(e){toast(e.message)}}
function faceEdit(base,d,x){if(!x&&!d.customers.length){toast('Crea primero un cliente');return}modal(x?'Editar relación DIR3':'Nueva relación DIR3',(x?'<p>'+esc(x.customer)+'</p>':select('contact_id','Cliente',d.customers.map(c=>[c.id,c.name+' · '+c.tax_id])))+field('label','Nombre de la relación')+field('office','Oficina contable (9 caracteres)','text',true,'maxlength="9"')+field('manager','Órgano gestor (9 caracteres)','text',true,'maxlength="9"')+field('unit','Unidad tramitadora (9 caracteres)','text',true,'maxlength="9"')+field('reviewed','Fecha de comprobación manual en FACe','date',false)+select('active','Estado',[['true','Activa'],['false','Inactiva']])+'<p class="notice">La fecha es una anotación manual, no acredita validación oficial. Cambiar códigos de una relación elimina la revisión previa.</p>',f=>api(base+'/billing/face-routes'+(x?'/'+x.id:''),x?'PUT':'POST',{...f,active:f.active==='true',...(x?{revision:x.revision}:{contact_id:Number(f.contact_id)})}));if(x){for(const k of ['label','office','manager','unit','reviewed'])$('f_'+k).value=x[k];$('f_active').value=String(Boolean(x.active))}}
function faceCheck(base,d){const drafts=d.drafts.filter(p=>d.routes.some(x=>x.contact_id===p.contact_id&&x.active&&x.customer_active));if(!drafts.length){toast('Necesitas un borrador y una relación DIR3 activa de su cliente');return}modal('Comprobación de borrador para FACe',select('preparation','Borrador',drafts.map(x=>[x.id,x.code+' / '+x.year+' · Borrador '+x.id]))+'<div id="faceroutepick"></div><button type="button" class="mini" id="faceverify">Comprobar preparación</button><div id="facecheckresult"></div>',null);$('save').classList.add('hidden');const pick=()=>{const p=drafts.find(x=>x.id===Number($('f_preparation').value));$('faceroutepick').innerHTML=select('route','Relación DIR3',d.routes.filter(x=>x.contact_id===p.contact_id&&x.active&&x.customer_active).map(x=>[x.id,x.label]));$('facecheckresult').innerHTML=''};$('f_preparation').onchange=pick;pick();$('faceverify').onclick=async()=>{try{const p=drafts.find(x=>x.id===Number($('f_preparation').value));const result=$('facecheckresult');const r=await api(base+'/billing/face-check','POST',{preparation_id:p.id,revision:p.revision,route_id:Number($('f_route').value)});if(base!=='/c/'+co)return;if($('facecheckresult')!==result)return;result.innerHTML='<p class="notice">NO APTO PARA PRESENTACIÓN. Borrador '+r.preparation_id+' · revisión '+r.revision+'</p>'+table(['Centro','Código'],Object.entries(r.dir3).map(([k,v])=>[esc(k),esc(v)]))+'<h3>Advertencias</h3>'+r.warnings.map(x=>'<p>'+esc(x)+'</p>').join('')+'<h3>Bloqueos</h3>'+r.blockers.map(x=>'<p>'+esc(x)+'</p>').join('')+'<button type="button" class="mini" id="facejson">Descargar diagnóstico JSON</button>';$('facejson').onclick=()=>{if(base!=='/c/'+co)return;const u=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download='ERP360-FACe-BORRADOR-NO-PRESENTAR.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}}catch(e){toast(e.message)}}}

async function feInbox(base){try{const d=await api(base+'/billing/facturae-inbox');if(base!==p())return;modal('Facturas electrónicas recibidas','<p class="notice">Bandeja de recepción Facturae 3.2.2 individual en EUR. Todos los documentos quedan pendientes de revisión.</p><button type="button" class="mini" id="feimport">Importar XML</button>'+table(['Proveedor','Serie y número','Fecha','Recepción','Acción'],d.map(x=>[esc(x.seller_nif),esc((x.series?x.series+'/':'')+x.number),esc(x.issued),esc(x.received),'<button type="button" class="mini" data-feid="'+x.id+'">Ver</button>'])),null);$('save').classList.add('hidden');$('feimport').onclick=()=>feImport(base);$('fields').querySelectorAll('[data-feid]').forEach(b=>b.onclick=()=>feDetail(base,b.dataset.feid))}catch(e){toast(e.message)}}
function feImport(base){modal('Importar Facturae','<label>Archivo XML (máximo 2 MB)<input type="file" id="fefile" accept=".xml,.xsig,application/xml,text/xml"></label><p class="notice">El archivo original se conserva sin alterar. No se verifica la firma electrónica.</p><button type="button" class="mini" id="fepreview">Comprobar fichero</button><div id="feresult"></div><button type="button" class="mini" id="feback">Volver</button>',null);$('save').classList.add('hidden');$('feback').onclick=()=>feInbox(base);const file=$('fefile'),result=$('feresult'),preview=$('fepreview');file.onchange=()=>{result.innerHTML=''};preview.onclick=async()=>{if(base!==p())return;const selected=file.files[0];if(!selected||selected.size>2000000){toast('Selecciona un XML de hasta 2 MB');return}preview.disabled=true;file.disabled=true;try{const raw=await selected.arrayBuffer(),d=await feRaw(base,raw,true);if(base!==p()||$('feresult')!==result)return;result.innerHTML=feSummary(d)+(d.duplicate==='conflict'?'<p class="notice">Conflicto: mismo proveedor, serie y número con distinto contenido.</p>':d.duplicate==='exact'?'<p class="notice">El documento ya está archivado.</p>':'<button type="button" class="mini" id="fecommit">Archivar pendiente de revisión</button>');if($('fecommit'))$('fecommit').onclick=async()=>{if(base!==p())return;const b=$('fecommit');b.disabled=true;file.disabled=true;preview.disabled=true;try{await feRaw(base,raw,false,d.sha256);if(base===p())await feInbox(base)}catch(e){toast(e.message);b.disabled=false;file.disabled=false;preview.disabled=false}}}catch(e){result.textContent=e.message}finally{preview.disabled=false;file.disabled=false}}}
async function feDetail(base,id){try{const d=await api(base+'/billing/facturae-inbox/'+id);if(base!==p())return;modal('Factura recibida · '+d.number,feSummary(d)+'<button type="button" class="mini" id="fedloriginal">Descargar XML original</button><button type="button" class="mini" id="feback">Volver</button>',null);$('save').classList.add('hidden');$('feback').onclick=()=>feInbox(base);$('fedloriginal').onclick=async()=>{try{if(base!==p())return;const r=await fetch('/api'+base+'/billing/facturae-inbox/'+id+'/xml',{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok)throw Error('No se pudo descargar');const blob=await r.blob();if(base!==p())return;const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-RECIBIDA-'+id+'.xml';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}}}catch(e){toast(e.message)}}

async function feSignLab(base,id,publicMode){if(base!==p()||!confirm('Generar firma con certificado ficticio y política NO oficial. No presentar. ¿Continuar?'))return;try{const r=await fetch('/api'+base+'/billing/issuance-lab/'+id+'/facturae/sign-lab?public='+publicMode,{method:'POST',headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.detail||'Error de firma de ensayo')}const blob=await r.blob();if(base!==p())return;const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-Facturae-LAB-'+id+'-FIRMA-FICTICIA-NO-PRESENTAR.xsig';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);toast('Firma de ensayo comprobada localmente')}catch(e){toast(e.message)}}
async function vfFacturae(base,id,publicMode){try{const url=base+'/billing/issuance-lab/'+id+'/facturae',query='?public='+publicMode;const d=await api(url+query);if(base!==p())return;modal('Facturae 3.2.2 · laboratorio','<p class="notice">Sin firma, sin presentación y con identidades ficticias. NO ES FACTURA.</p><p>'+esc(d.number)+' · '+esc(d.region)+' · '+eur(d.total_cents)+'</p><p>Validación XSD: '+esc(d.status)+(d.valid===null?'':d.valid?' · Válido según XSD instalado':' · No válido')+'</p>'+d.missing.map(x=>'<p>'+esc(x)+'</p>').join('')+d.errors.map(x=>'<p class="notice">'+esc(x)+'</p>').join('')+'<p style="overflow-wrap:anywhere">SHA-256: '+esc(d.xml_sha256)+'</p><div class="actionbar"><button type="button" class="mini" id="femode">'+(publicMode?'Ensayo sin DIR3':'Ensayo con DIR3')+'</button><button type="button" class="mini" id="fedownload">Descargar XML sin firma</button><button type="button" class="mini" id="fesignlab">Firmar ensayo XAdES</button></div>'+table(['Rol DIR3','Código ficticio','Unidad'],d.dir3.map(x=>[esc(x.role),esc(x.code),esc(x.label)])),null);$('save').classList.add('hidden');$('femode').onclick=()=>vfFacturae(base,id,!publicMode);$('fesignlab').onclick=()=>feSignLab(base,id,publicMode);$('fedownload').onclick=async()=>{try{if(base!==p())return;const r=await fetch('/api'+url+'/xml'+query,{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok)throw Error('No se pudo descargar');const blob=await r.blob();if(base!==p())return;const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-Facturae-LAB-'+id+'-SIN-FIRMA-NO-PRESENTAR.xml';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}}}catch(e){toast(e.message)}}

async function vfUBL(base,id){try{const url=base+'/billing/issuance-lab/'+id+'/ubl',d=await api(url);if(base!==p())return;modal('UBL 2.5 · factura B2B de ensayo','<p class="notice">NO ES FACTURA. Perfil local no oficial. Sin validación XSD, EN 16931 completa ni SPFE. No remitir.</p>'+table(['Dato','Valor'],[['Número',esc(d.number)],['Versión',esc(d.version)],['Impuesto',esc(d.region)],['Categoría',esc(d.category)],['Régimen',esc(d.regime)],['Base',eur(d.base_cents)],['Cuota',eur(d.tax_cents)],['Total',eur(d.total_cents)],['Controles internos',d.internal_ok?'Correctos':'Incidencias']])+'<p style="overflow-wrap:anywhere">SHA-256: '+esc(d.xml_sha256)+'</p>'+d.issues.map(x=>'<p>'+esc(x)+'</p>').join('')+'<button type="button" class="mini" id="ubldownload">Descargar XML de ensayo</button>',null);$('save').classList.add('hidden');$('ubldownload').onclick=async()=>{try{if(base!==p())return;const r=await fetch('/api'+url+'/xml',{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok)throw Error('No se pudo descargar');const blob=await r.blob();if(base!==p())return;const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-UBL-LAB-'+id+'-NO-REMITIR.xml';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}}}catch(e){toast(e.message)}}


const b2bLabels={aceptada:'Aceptación comercial',rechazada:'Rechazo comercial',pago_parcial:'Pago parcial',pago_completo:'Pago completo'};
async function vfB2B(base,item){try{
    const path=base+'/billing/issuance-lab/'+item.id+'/b2b',d=await api(path);
    if(base!==p())return;
    const commercial={pendiente:'Pendiente de decisión',aceptada:'Aceptada',rechazada:'Rechazada'};
    const payment={pendiente:'Pendiente',parcial:'Pago parcial',pagada:'Pagada'};
    modal('Estados B2B · '+d.number,
        '<p class="notice">ENSAYO LOCAL · Sin factura real, pagos, asientos ni comunicación a la AEAT.'+(d.cancelled?' Alta anulada: historial de solo lectura.':'')+'</p>'+
        table(['Concepto','Estado / importe'],[['Decisión comercial',esc(commercial[d.commercial_status])],['Estado de pago',esc(payment[d.payment_status])],['Total · '+esc(d.region),eur(d.total_cents)],['Pagado (simulado)',eur(d.paid_cents)],['Saldo pendiente',eur(d.outstanding_cents)]])+
        '<div class="actionbar">'+d.allowed_events.map(k=>'<button type="button" class="mini" data-b2b-event="'+esc(k)+'">Registrar '+esc(b2bLabels[k].toLowerCase())+'</button>').join('')+
        '<button type="button" class="mini" id="b2bback">Volver</button></div><h3>Historial de estados</h3>'+
        table(['Revisión','Estado','Fecha efectiva','Importe','Motivo','Registro UTC','Usuario'],d.events.map(x=>[x.revision,esc(b2bLabels[x.kind]),esc(x.effective_date),x.amount_cents?eur(x.amount_cents):'—',esc(x.reason||'—'),esc(x.created),x.user_id])),null);
    $('save').classList.add('hidden');
    $('b2bback').onclick=()=>vfIssueDetail(base,item);
    $('fields').querySelectorAll('[data-b2b-event]').forEach(b=>b.onclick=()=>{
        if(base!==p())return;
        const kind=b.dataset.b2bEvent,key=vfIssueKey(),today=new Date().toISOString().slice(0,10);
        let html='<p class="notice">Registro ficticio. No modifica la factura ni genera movimientos financieros.</p>'+
            field('effective_date','Fecha efectiva','date',true,'min="'+esc(d.last_effective_date)+'" max="'+esc(today)+'" value="'+esc(today)+'"');
        if(kind==='rechazada')html+=field('reason','Motivo del rechazo','text',true,'maxlength="300"');
        if(kind==='pago_parcial')html+=field('amount','Importe del pago (EUR)','number',true,'min="0.01" step="0.01" max="'+((d.outstanding_cents-1)/100).toFixed(2)+'"');
        if(kind==='pago_completo')html+='<p>Se simulará el pago del saldo pendiente: <strong>'+eur(d.outstanding_cents)+'</strong>.</p>';
        modal(b2bLabels[kind]+' · '+d.number,html,f=>{
            if(base!==p())throw Error('La empresa activa ha cambiado');
            const cents=kind==='pago_completo'?d.outstanding_cents:kind==='pago_parcial'?Math.round(Number(f.amount)*100):0;
            return api(path,'POST',{request_key:key,revision:d.revision,kind,effective_date:f.effective_date,amount_cents:cents,reason:f.reason||''})
        })
    })
}catch(e){toast(e.message)}}

async function vfIssueDetail(base,item){try{const d=await api(base+'/billing/issuance-lab/'+item.id);if(base!==p())return;const x=d.payload;modal('Registro de ensayo · '+x.identity.number,'<p class="notice">NO ES FACTURA · '+esc(x.kind)+' · Secuencia '+d.seq+'</p><p>Fecha del documento: '+esc(x.identity.issued)+'</p>'+(x.kind==='alta'?'<p>Base: '+eur(x.base_cents)+' · '+esc(x.region)+' '+x.rate+' % · Cuota: '+eur(x.tax_cents)+' · Total: '+eur(x.base_cents+x.tax_cents)+'</p>':'<p>Alta original: '+x.original_id+' · '+esc(x.reason)+'</p>')+'<p style="overflow-wrap:anywhere">Huella: '+esc(d.hash)+'</p><p style="overflow-wrap:anywhere">Anterior: '+esc(x.previous?.hash||'Inicio')+'</p><div class="actionbar"><button type="button" class="mini" id="vfidxml">Descargar XML</button><button type="button" class="mini" id="vfidpdf">Descargar PDF de ensayo</button>'+(x.kind==='alta'&&!item.cancelled?'<button type="button" class="mini" id="vfidfacturae">Facturae 3.2.2</button><button type="button" class="mini" id="vfidubl">UBL 2.5 de ensayo</button>':'')+(x.kind==='alta'?'<button type="button" class="mini" id="vfidb2b">Estados B2B</button>':'')+(x.kind==='alta'&&!item.cancelled?'<button type="button" class="mini danger" id="vfidcancel">Anular ensayo</button>':'')+'<button type="button" class="mini" id="vfidback">Volver</button></div>',null);$('save').classList.add('hidden');$('vfidback').onclick=()=>vfIssue(base);$('vfidpdf').onclick=()=>vfIssuePdf(base,item.id);if($('vfidfacturae'))$('vfidfacturae').onclick=()=>vfFacturae(base,item.id,false);if($('vfidubl'))$('vfidubl').onclick=()=>vfUBL(base,item.id);if($('vfidb2b'))$('vfidb2b').onclick=()=>vfB2B(base,item);$('vfidxml').onclick=async()=>{try{const r=await fetch('/api'+base+'/billing/issuance-lab/'+item.id+'/xml',{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok)throw Error('No se pudo descargar');const blob=await r.blob();if(base!==p())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ERP360-LAB-'+item.id+'-NO-REMITIR.xml';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}};if($('vfidcancel'))$('vfidcancel').onclick=()=>{const key=vfIssueKey();modal('Anular alta de ensayo',select('reason','Motivo',[['error_simulado','Error simulado'],['duplicidad_simulada','Duplicidad simulada'],['prueba_anulacion','Prueba de anulación']])+'<p class="notice">Se añadirá un registro encadenado; el alta no se borra.</p>',f=>api(base+'/billing/issuance-lab/'+item.id+'/cancel','POST',{request_key:key,reason:f.reason}))}}catch(e){toast(e.message)}}

async function vfReadiness(base){try{const d=await api(base+'/billing/readiness');if(base!==p())return;modal('Auditoría técnica · '+d.version,'<p class="notice">NO APTO PARA EMISIÓN FISCAL. Informe interno, no declaración responsable.</p><h3>Controles de datos · auditoría ampliada</h3><p>Resultado interno: '+(d.internal_checks_ok?'Sin incidencias detectadas':'Incidencias detectadas; revisar antes de continuar')+' · '+Object.keys(d.checks).length+' controles de datos. No equivale a conformidad fiscal.</p>'+table(['Control','Incidencias'],Object.entries(d.checks).map(([k,v])=>[esc(k.replaceAll('_',' ')),v]))+'<p>Vectores oficiales: '+(d.hash_vectors_ok?'Coinciden':'Error')+' · XSD local: '+esc(d.local_xsd_status)+' · Certificado: '+esc(d.certificate_local)+'</p><h3>Requisitos pendientes</h3>'+table(['Requisito','Situación'],d.blockers.map(x=>[esc(x.requirement),esc(x.status)]))+'<button type="button" class="mini" id="vfexportaudit">Descargar diagnóstico JSON</button>',null);$('save').classList.add('hidden');$('vfexportaudit').onclick=()=>{if(base!==p())return;const url=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='ERP360-diagnostico-NO-CERTIFICADO.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}}catch(e){toast(e.message)}}

async function vfQueue(base){try{const d=await api(base+'/billing/verifactu-queue');if(base!==p())return;modal('VERI*FACTU · Cola de ensayo','<p class="notice">Simulación local. No utiliza datos reales ni transmite a Hacienda.</p><div class="actionbar"><button type="button" class="mini" id="newvfjob">Crear ensayo</button><button type="button" class="mini" id="refreshvfjobs">Actualizar</button></div>'+table(['Ensayo','Estado','Intentos','Próximo intento UTC','Acción'],d.jobs.map(x=>['LAB-'+x.id,esc(vfQueueStates[x.state]),x.attempts,esc(x.next_attempt),'<button type="button" class="mini" data-vfjob="'+x.id+'">Consultar</button>'])),null);$('save').classList.add('hidden');$('refreshvfjobs').onclick=()=>vfQueue(base);$('newvfjob').onclick=async()=>{if(base!==p())return;const b=$('newvfjob');b.disabled=true;const key=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');try{await api(base+'/billing/verifactu-queue','POST',{request_key:key});if(base===p())await vfQueue(base)}catch(e){toast(e.message);b.disabled=false}};$('fields').querySelectorAll('[data-vfjob]').forEach(b=>b.onclick=()=>vfJob(base,b.dataset.vfjob))}catch(e){toast(e.message)}}
async function vfJob(base,id){try{const d=await api(base+'/billing/verifactu-queue/'+id);if(base!==p())return;const active=['pendiente','espera'].includes(d.state);modal('Ensayo LAB-'+id,'<p class="notice">Resultado exclusivamente simulado. '+esc(vfQueueStates[d.state])+' · '+d.attempts+' intentos</p><p style="overflow-wrap:anywhere">SHA-256 del mensaje: '+esc(d.payload_hash)+'</p><p>Próximo intento permitido (UTC): '+esc(d.next_attempt)+'</p>'+d.history.map(h=>'<h3>Intento '+h.attempt+' · '+esc(h.created)+'</h3><p>'+esc(h.response.EstadoEnvio||'Sin respuesta simulada')+'</p>'+table(['Registro','Estado','Código','Descripción'],h.response.records.map(x=>[x.position,esc(x.EstadoRegistro),esc(x.code||'—'),esc(x.message||'—')]))).join('')+(active?select('scenario','Escenario de ensayo',[['correcto','Todos correctos'],['mixto','Respuesta parcial'],['rechazado','Todos rechazados'],['sin_respuesta','Interrupción sin respuesta']])+'<p class="notice">Entre intentos: 60 segundos. Máximo cinco intentos sin respuesta. Los rechazos no se reenvían automáticamente.</p>':'')+'<button type="button" class="mini" id="backvfqueue">Volver a la cola</button>',active?f=>api(base+'/billing/verifactu-queue/'+id+'/simulate','POST',{scenario:f.scenario,attempts:d.attempts}):null);if(!active)$('save').classList.add('hidden');$('backvfqueue').onclick=()=>vfQueue(base)}catch(e){toast(e.message)}}

async function vfConnection(base){try{const d=await api(base+'/billing/verifactu-connection');if(base!==p())return;modal('AEAT · Diagnóstico de preproducción','<p class="notice">Sin conexión desde el navegador. El diagnóstico local comprueba descifrado y vigencia temporal del certificado, no su aceptación por Hacienda.</p><p>Certificado local: '+(d.local_certificate==='ready'?'Disponible y descifrable':'No preparado')+'</p>'+table(['Tipo','Servidor de pruebas'],Object.entries(d.endpoints).map(([k,v])=>[esc(k),'<span style="overflow-wrap:anywhere">'+esc(v)+'</span>']))+'<p class="notice">Un operador autorizado puede ejecutar verifactu_connection.py desde el servidor con confirmación explícita. Solo realiza TLS, sin petición HTTP ni SOAP. Producción bloqueada.</p>',null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}

async function vfCert(base){try{const d=await api(base+'/billing/certificate');if(base!==p())return;modal('Certificado digital · custodia local','<p class="notice">Sin conexión tributaria. La importación se realiza desde el servidor con certificate_vault.py.</p><p>Clave maestra: '+(d.master_configured?'Configurada (formato y acceso comprobados)':'No disponible')+'</p>'+(d.present?table(['Propiedad','Valor'],[['Huella SHA-256','<span style="overflow-wrap:anywhere">'+esc(d.fingerprint)+'</span>'],['Desde',esc(d.not_before)],['Hasta',esc(d.not_after)],['Vigencia temporal',d.valid_dates?'Vigente por fechas':'No vigente'],['Días restantes',d.days_remaining],['Importado',esc(d.imported)]])+(d.renewal_warning?'<p class="notice">Revisar renovación del certificado.</p>':'')+'<button type="button" class="mini danger" id="vfcertremove">Retirar de ERP360</button>':'<p>Sin certificado configurado.</p>')+'<p class="notice">La retirada no revoca el certificado ante su emisor ni elimina copias de seguridad. La vigencia por fechas no acredita confianza, identidad ni ausencia de revocación.</p>',null);$('save').classList.add('hidden');if($('vfcertremove'))$('vfcertremove').onclick=async()=>{if(base!==p()||!confirm('¿Retirar el certificado de esta empresa de ERP360?'))return;try{await api(base+'/billing/certificate','DELETE');if(base===p())await vfCert(base)}catch(e){toast(e.message)}}}catch(e){toast(e.message)}}

async function vfQR(base){try{const d=await api(base+'/billing/verifactu-qr');if(base!==p())return;modal('VERI*FACTU · QR de ensayo','<p class="notice">Identidad ficticia. No es una factura ni se ha consultado Hacienda.</p><div style="text-align:center"><img id="vfqrimage" alt="QR de ensayo" style="width:180px;height:180px;background:white"></div>'+table(['Parámetro','Valor'],Object.entries(d.parameters).map(([k,v])=>[esc(k),esc(v)]))+'<p>35 × 35 mm · Corrección M · Margen blanco de 6 mm en PDF</p><p style="overflow-wrap:anywhere">'+esc(d.url)+'</p><div class="actionbar"><button type="button" class="mini" id="vfqrpng">Descargar PNG</button><button type="button" class="mini" id="vfqrpdf">Descargar hoja PDF</button></div><p class="notice">Si se escanea el código, el lector puede abrir el portal de pruebas de la AEAT. No remitir.</p>',null);$('save').classList.add('hidden');const load=async ext=>{const r=await fetch('/api'+base+'/billing/verifactu-qr/'+ext,{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok)throw Error('No se pudo obtener el QR');return await r.blob()};for(const ext of ['png','pdf'])$('vfqr'+ext).onclick=async()=>{try{if(base!==p())return;const blob=await load(ext);if(base!==p())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ERP360-QR-ENSAYO-NO-FISCAL.'+ext;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}};const blob=await load('png');if(base!==p()||!$('vfqrimage'))return;const url=URL.createObjectURL(blob);$('vfqrimage').onload=()=>URL.revokeObjectURL(url);$('vfqrimage').onerror=()=>URL.revokeObjectURL(url);$('vfqrimage').src=url}catch(e){toast(e.message)}}

async function vfXML(base){try{const d=await api(base+'/billing/verifactu-xml');if(base!==p())return;const msg=d.status==='missing'?'Faltan esquemas XSD locales':d.status==='error'?'Error de configuración XSD':d.valid?'XML válido según los XSD instalados':'XML no válido según los XSD instalados';modal('VERI*FACTU · XML de ensayo','<p class="notice">'+esc(msg)+' · Tres registros ficticios. Sin remisión.</p>'+d.missing.map(x=>'<p>'+esc(x)+'</p>').join('')+d.errors.map(x=>'<p class="notice">'+esc(x)+'</p>').join('')+table(['Esquema','SHA-256'],Object.entries(d.sha256).map(([k,v])=>[esc(k),'<span style="overflow-wrap:anywhere">'+esc(v)+'</span>']))+'<p class="notice">La procedencia de los esquemas debe comprobarla el administrador. La validación XSD no equivale a aceptación de Hacienda.</p><div class="actionbar"><button type="button" class="mini" id="vfbody">Descargar XML</button><button type="button" class="mini" id="vfsoap">Descargar SOAP</button></div>',null);$('save').classList.add('hidden');for(const [id,soap] of [['vfbody',false],['vfsoap',true]])$(id).onclick=async()=>{try{if(base!==p())return;const r=await fetch('/api'+base+'/billing/verifactu-xml/download?soap='+soap,{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok)throw Error('No se pudo descargar');const blob=await r.blob();if(base!==p())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ERP360-LAB-'+(soap?'SOAP':'XML')+'-NO-REMITIR.xml';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}}}catch(e){toast(e.message)}}

async function vfSelftest(base){try{const d=await api(base+'/billing/verifactu-test');if(base!==p())return;modal('VERI*FACTU · ensayo local','<p class="notice">'+esc(d.specification)+' · '+(d.ok?'Vectores correctos':'Error de cálculo')+' · Sin conexión con Hacienda.</p>'+table(['Caso','Tipo','Resultado','Huella calculada'],d.cases.map(x=>[x.case,esc(x.kind),x.ok?'Coincide':'No coincide','<span style="overflow-wrap:anywhere">'+esc(x.actual)+'</span>']))+'<p class="notice">Ejemplos públicos de la AEAT. El XML es un informe de ensayo, no un registro oficial remitible.</p><button type="button" class="mini" id="vfxmldl">Descargar informe XML</button>',null);$('save').classList.add('hidden');$('vfxmldl').onclick=async()=>{try{if(base!==p())return;const r=await fetch('/api'+base+'/billing/verifactu-test/xml',{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok)throw Error('No se pudo descargar');const blob=await r.blob();if(base!==p())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='ERP360-ensayo-huella-NO-REMITIR.xml';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast(e.message)}}}catch(e){toast(e.message)}}

async function viewLab(base,id){try{const d=await api(base+'/billing/lab/'+id);if(base!==p())return;modal('Laboratorio · '+d.label,'<p class="notice">Solo simulación. Borrador B-'+d.preparation_id+' · Revisión '+d.revision+'</p><p style="overflow-wrap:anywhere">Anterior: '+esc(d.previous_hash||'Inicio')+'</p><p style="overflow-wrap:anywhere">Huella: '+esc(d.hash)+'</p><p>Secuencia de empresa: '+d.seq+' · Serie: '+d.series_seq+'</p><p>Fecha UTC: '+esc(d.created)+'</p>'+billingView({...d.payload.snapshot,revision:d.revision}),null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}


async function accountingBridge(base,d){try{
    const path=base+'/billing/preparations/'+d.id+'/accounting',a=await api(path);
    if(base!==p())return;
    if(a.revision!==d.revision){toast('El borrador ha cambiado; vuelve a abrirlo');return}
    const current=a.history.find(x=>x.current);
    const renderProposal=x=>'<h3>Revisión '+x.revision+(x.current?' · Vigente':' · Histórica')+'</h3>'+
        (x.original_proposal_id?'<p>Reversión de propuesta #'+x.original_proposal_id+'</p>':'')+
        table(['Cuenta','Concepto','Debe','Haber'],x.lines.map(l=>[esc(l.account),esc(l.label),l.debit?eur(l.debit):'—',l.credit?eur(l.credit):'—']))+
        '<p><b>Debe: '+eur(x.debit_total)+' · Haber: '+eur(x.credit_total)+'</b></p><p style="overflow-wrap:anywhere">Huella del borrador: '+esc(x.snapshot_hash)+'</p><p style="overflow-wrap:anywhere">Huella de propuesta: '+esc(x.proposal_hash)+'</p>';
    let html='<p class="notice">PROPUESTAS CONTABLES NO CONTABILIZADAS · Sin libro diario, obligación fiscal ni movimientos de tesorería.</p>';
    if(!current&&access('facturacion',true)){
        html+=a.correction?'<p>La reversión hereda la clasificación de la propuesta original de la revisión exacta.</p>':
            '<p>Clasifica cada línea. Las cuentas son orientativas; el plan de cuentas configurable se incorporará en v0.6.</p>'+
            d.lines.map((l,i)=>select('acct_'+i,esc(l.description)+' · '+eur(l.base),[['700','700 · Ventas de mercaderías'],['705','705 · Prestaciones de servicios']])).join('');
        html+='<button type="button" class="mini" id="accountingcreate">Generar propuesta contable</button>';
    }
    html+='<button type="button" class="mini" id="accountingback">Volver al borrador</button><h3>Historial de propuestas</h3>'+
        (a.history.length?a.history.map(renderProposal).join(''):'<p>Sin propuestas registradas.</p>');
    const key=vfIssueKey();
    modal('Propuestas contables · B-'+d.id,html,(!current&&access('facturacion',true))?f=>{
        if(base!==p())throw Error('La empresa activa ha cambiado');
        return api(path,'POST',{request_key:key,revision:d.revision,accounts:a.correction?[]:d.lines.map((_,i)=>f['acct_'+i])})
    }:null);
    $('save').classList.add('hidden');
    if($('accountingcreate'))$('accountingcreate').onclick=()=>$('form').requestSubmit();
    $('accountingback').onclick=()=>{if(base===p())viewBilling(d.id)};
}catch(e){toast(e.message)}}

async function viewBilling(id){try{const base=p(),d=await api(base+'/billing/preparations/'+id);if(base!==p())return;modal('BORRADOR NO FISCAL · B-'+id,billingView(d)+'<div class="actionbar">'+(access('facturacion',true)&&!d.correction?'<button type="button" class="primary" id="editbilling">Editar borrador</button><button type="button" class="mini" id="editpayment">Vencimientos</button>':'')+(access('facturacion',true)&&access('ventas')&&!d.correction?'<button type="button" class="mini" id="reversebilling">Simular reversión</button>':'')+'<button type="button" class="mini" id="accountingbridge">Propuestas contables</button><button type="button" class="mini" id="billinghistory">Historial de revisiones</button><button type="button" class="mini" id="billingpdf">Descargar PDF</button>'+(access('facturacion',true)?'<button type="button" class="mini" id="recordlab">Registrar prueba</button>':'')+'</div>',null);$('save').classList.add('hidden');if($('editbilling'))$('editbilling').onclick=()=>editBilling(d,base);if($('editpayment'))$('editpayment').onclick=()=>editPayment(d,base);if($('reversebilling'))$('reversebilling').onclick=()=>reverseBilling(d,base);$('billinghistory').onclick=()=>billingHistory(id,base);$('accountingbridge').onclick=()=>accountingBridge(base,d);$('billingpdf').onclick=()=>downloadBillingPdf(base,id,d.revision);if($('recordlab'))$('recordlab').onclick=()=>recordLab(base,d)}catch(e){toast(e.message)}}
function editPayment(d,base){if(base!==p())return;const total=d.totals.payable??d.totals.total;modal('Vencimientos previstos · B-'+d.id,'<p class="notice">Líquido a distribuir: '+eur(total)+' · No registra cobros reales.</p><div class="sectionhead"><h3>Calendario previsto</h3><button type="button" class="mini" id="adddue">+ Añadir vencimiento</button></div><div id="paymentrows"></div><div class="financial-preview" id="paymentbalance" role="status" aria-live="polite"></div>'+recordSection('Condiciones y trazabilidad',field('note','Condiciones / observaciones','text',false,'maxlength="500"')+field('reason','Motivo de la revisión','text',true,'maxlength="300"')),f=>api(base+'/billing/preparations/'+d.id+'/payment-plan','PUT',{revision:d.revision,note:f.note,reason:f.reason,installments:[...$('paymentrows').children].map(r=>({date:r.querySelector('[data-due=date]').value,amount:r.querySelector('[data-due=amount]').value,method:r.querySelector('[data-due=method]').value}))}),'record');
$('f_note').value=d.payment_plan?.note||'';function balance(){const inputs=[...$('paymentrows').querySelectorAll('[data-due=amount]')],valid=inputs.every(x=>x.value&&x.checkValidity()),sum=inputs.reduce((a,x)=>a+Math.round((Number(x.value)||0)*100),0);const result=$('paymentbalance');result.dataset.state=!valid?'incomplete':sum===total?'balanced':'difference';result.innerHTML='<div class="financial-status">'+(!valid?'Importes pendientes o incorrectos':sum===total?'Importe distribuido':'Distribución pendiente de ajuste')+'</div><div class="financial-metrics">'+[['Líquido previsto',total],['Distribuido',sum],['Pendiente',total-sum]].map(([k,v])=>'<div><span>'+k+'</span><strong>'+esc(eur(v))+'</strong></div>').join('')+'</div>'}
function add(x={}){if($('paymentrows').children.length>=24){toast('Máximo 24 vencimientos');return}const row=document.createElement('div');row.className='card';row.style.marginBottom='8px';row.innerHTML='<div class="recordgrid"><label>Fecha<input type="date" data-due="date" required></label><label>Importe (€)<input type="number" min="0.01" step="0.01" data-due="amount" required></label><label>Forma de pago<select data-due="method">'+Object.entries(paymentNames).map(([v,n])=>'<option value="'+v+'">'+esc(n)+'</option>').join('')+'</select></label></div><button type="button" class="mini danger">Quitar vencimiento</button>';row.querySelector('[data-due=date]').min=d.document_date;row.querySelector('[data-due=date]').value=x.date||d.document_date;row.querySelector('[data-due=amount]').value=x.amount?x.amount/100:'';row.querySelector('[data-due=method]').value=x.method||'transferencia';row.querySelector('[data-due=amount]').oninput=balance;row.querySelector('button').onclick=()=>{row.remove();balance()};$('paymentrows').append(row);balance()}
const entries=d.payment_plan?.installments||[];if(entries.length)entries.forEach(add);else if(total>0)add({amount:total});$('adddue').onclick=()=>add();balance()}

function editBilling(d,base){if(base!==p())return;modal('Editar borrador B-'+d.id,'<p class="notice">Los cambios solo afectan al borrador, no a ventas ni a existencias. Los porcentajes fiscales introducidos requieren revisión profesional.</p><div id="billinglines"></div><button type="button" class="mini" id="addbillingline">+ Añadir concepto</button>'+field('withholding_rate','Retención (%)','number',true,'min="0" max="100" step="0.01"')+field('reason','Motivo de la revisión','text',true,'maxlength="300"'),f=>api(base+'/billing/preparations/'+d.id,'PUT',{revision:d.revision,reason:f.reason,withholding_rate:f.withholding_rate,lines:[...$('billinglines').children].map(r=>({description:r.querySelector('[data-k=description]').value,quantity:r.querySelector('[data-k=quantity]').value,price:r.querySelector('[data-k=price]').value,tax:r.querySelector('[data-k=tax]').value,discount:r.querySelector('[data-k=discount]').value,withholding:r.querySelector('[data-k=withholding]').checked,treatment:r.querySelector('[data-k=treatment]').value,fiscal_reference:r.querySelector('[data-k=fiscal_reference]').value,surcharge_rate:r.querySelector('[data-k=surcharge_rate]').value}))}));$('f_withholding_rate').value=(d.totals.withholding_rate||0)/100;function add(x={}){if($('billinglines').children.length>=100){toast('Máximo 100 líneas');return}const r=document.createElement('div');r.className='card';r.style.marginBottom='8px';r.innerHTML='<label>Concepto<input data-k="description" required maxlength="500"></label><div class="recordgrid"><label>Cantidad<input data-k="quantity" type="number" min="0.001" step="0.001" required></label><label>Precio unitario (€)<input data-k="price" type="number" min="0" step="0.01" required></label><label>Impuesto (%)<input data-k="tax" type="number" min="0" max="100" step="0.01" required></label><label>Descuento (%)<input data-k="discount" type="number" min="0" max="100" step="0.01" required></label><label>Tratamiento fiscal<select data-k="treatment">'+Object.entries(fiscalNames).map(([v,n])=>'<option value="'+v+'">'+esc(n)+'</option>').join('')+'</select></label><label>Recargo de equivalencia (%)<input data-k="surcharge_rate" type="number" min="0" max="100" step="0.01" required></label></div><label>Fundamento fiscal / referencia normativa<input data-k="fiscal_reference" maxlength="500" placeholder="Indica la norma y el motivo cuando proceda"></label><div class="actionbar"><label><input data-k="withholding" type="checkbox"> Sujeta a retención</label><button type="button" class="mini danger">Quitar línea</button></div>';for(const [k,v] of Object.entries({description:x.description||'',quantity:(x.quantity??1000)/1000,price:(x.price||0)/100,tax:(x.tax||0)/100,discount:(x.discount||0)/100,treatment:x.treatment||(x.tax?'sujeta':'pendiente'),fiscal_reference:x.fiscal_reference||'',surcharge_rate:(x.surcharge_rate||0)/100}))r.querySelector('[data-k='+k+']').value=v;r.querySelector('[data-k=withholding]').checked=!!x.withholding;const mode=r.querySelector('[data-k=treatment]'),tax=r.querySelector('[data-k=tax]'),sur=r.querySelector('[data-k=surcharge_rate]'),ref=r.querySelector('[data-k=fiscal_reference]');const toggle=()=>{const exempt=mode.value!=='sujeta';if(exempt)tax.value=0;tax.readOnly=exempt;if(exempt||d.issuer.region!=='IVA')sur.value=0;sur.readOnly=exempt||d.issuer.region!=='IVA';ref.required=['exenta','no_sujeta','inversion'].includes(mode.value)||(mode.value==='sujeta'&&Number(tax.value)===0)||Number(sur.value)>0};mode.onchange=toggle;tax.oninput=toggle;sur.oninput=toggle;toggle();r.querySelector('button').onclick=()=>r.remove();$('billinglines').append(r)}d.lines.forEach(add);$('addbillingline').onclick=()=>add()}
async function billingHistory(id,base){try{const a=await api(base+'/billing/preparations/'+id+'/revisions');if(base!==p())return;modal('Historial de borrador B-'+id,table(['Revisión anterior','Motivo del cambio','Fecha UTC','Acción'],a.map(x=>[x.revision,esc(x.reason),esc(x.created),'<button type="button" class="mini" data-bill-rev="'+x.revision+'">Consultar</button>']))+'<button type="button" class="mini" id="backbilling">Volver al borrador</button>',null);$('save').classList.add('hidden');$('backbilling').onclick=()=>viewBilling(id);$('fields').querySelectorAll('[data-bill-rev]').forEach(b=>b.onclick=async()=>{try{const d=await api(base+'/billing/preparations/'+id+'/revisions/'+b.dataset.billRev);if(base!==p())return;modal('Revisión histórica · B-'+id,billingView(d)+'<button type="button" class="mini" id="backhistory">Volver al historial</button><button type="button" class="mini" id="historypdf">Descargar PDF</button>',null);$('save').classList.add('hidden');$('backhistory').onclick=()=>billingHistory(id,base);$('historypdf').onclick=()=>downloadBillingPdf(base,id,d.revision)}catch(e){toast(e.message)}})}catch(e){toast(e.message)}}
async function newTrace(){try{const base=p(),{products:ps}=await api(base+'/stock-options');if(base!==p())return;if(!ps.length){toast('Crea un artículo');return}modal('Nuevo lote o número de serie',select('product_id','Artículo',ps.map(x=>[x.id,x.sku+' · '+x.name]))+select('kind','Tipo',[['lote','Lote'],['serie','Número de serie']])+field('code','Identificador')+field('manufactured','Fecha de fabricación','date',false)+field('expires','Fecha de caducidad','date',false),d=>api(base+'/trace','POST',d))}catch(e){toast(e.message)}}
async function viewTrace(i){try{const base=p(),d=await api(base+'/trace/'+i);if(base!==p())return;modal('Trazabilidad · '+d.code,table(['Fecha UTC','Almacén','Tipo','Cantidad','Motivo','Movimiento físico'],d.events.map(x=>[esc(x.created),esc(x.warehouse),esc(x.kind),x.quantity/1000,esc(x.reason),x.batch_id??'—'])),null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}
function moveTrace(x,ws){if(!ws.length){toast('Crea un almacén');return}const base=p(),key=Array.from(crypto.getRandomValues(new Uint8Array(24)),b=>b.toString(16).padStart(2,'0')).join('');modal('Operación · '+x.code,select('kind','Tipo',[['asignar','Asignar a existencias'],['desasignar','Liberar identificación'],['traspaso','Traspaso trazado'],['salida','Salida física trazada']])+select('warehouse_id','Almacén',ws.map(z=>[z.id,z.name]))+select('target_id','Destino (solo traspaso)',ws.map(z=>[z.id,z.name]))+field('quantity','Cantidad','number',true,x.kind==='serie'?'min="1" max="1" step="1" value="1"':'min="0.001" step="0.001"')+field('reason','Motivo'),d=>api(base+'/trace/'+x.id+'/move','POST',{...d,request_key:key}));const toggle=()=>$('f_target_id').parentElement.classList.toggle('hidden',$('f_kind').value!=='traspaso');$('f_kind').onchange=toggle;toggle()}
const CSV_HEADER='sku;name;price;tax;category;unit;barcode;cost;notes';
function downloadText(text,name){const url=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
async function exportCatalogue(){try{const base=p(),res=await fetch('/api'+base+'/catalogue-export');if(!res.ok)throw Error('No se pudo exportar');const raw=await res.text();if(base!==p())return;downloadText(raw,'ERP360_articulos.csv')}catch(e){toast(e.message)}}
function importCatalogue(){const base=p();let raw='',token=null;modal('Importar catálogo CSV','<p class="notice">Hasta 2000 artículos, archivo UTF-8 de hasta 2 MB, separado por punto y coma. Las referencias nuevas se crean; actualizar existentes es opcional.</p><button type="button" class="mini" id="csvtemplate">Descargar plantilla</button><div class="field"><label for="csvfile">Archivo CSV</label><input id="csvfile" type="file" accept=".csv,text/csv"></div><button class="mini" type="button" id="csvpreview">Validar y previsualizar</button><div id="csvresult"></div><label><input type="checkbox" name="update_existing" value="yes"> Actualizar fichas existentes</label>',async d=>{if(!token)throw Error('Valida primero el archivo');if(!confirm('¿Confirmar la importación seleccionada?'))throw Error('Importación no confirmada');const result=await api(base+'/catalogue-import/apply','POST',{csv:raw,token,update_existing:d.update_existing==='yes'});alert('Creados: '+result.created+' · Actualizados: '+result.updated+' · Omitidos: '+result.skipped)});$('csvtemplate').onclick=()=>downloadText('\uFEFF'+CSV_HEADER+'\r\nREF-001;Artículo de ejemplo;10,00;7,00;General;ud;;5,00;\r\n','ERP360_plantilla.csv');$('csvfile').onchange=()=>{raw='';token=null;$('csvresult').textContent='';$('save').classList.add('hidden')};$('save').classList.add('hidden');$('csvpreview').onclick=async()=>{const btn=$('csvpreview'),file=$('csvfile').files[0];token=null;$('save').classList.add('hidden');if(!file||file.size>2000000){$('csvresult').textContent='Selecciona un CSV de hasta 2 MB';return}btn.disabled=true;try{const input=await file.text(),v=await api(base+'/catalogue-import/preview','POST',{csv:input});if(base!==p()||$('csvfile')?.files[0]!==file)return;raw=input;token=v.token;$('csvresult').innerHTML='<p class="notice">Nuevos: '+v.summary.crear+' · Cambios: '+v.summary.actualizar+' · Sin cambios: '+v.summary.sin_cambios+'</p>'+table(['Referencia','Artículo','Acción'],v.rows.slice(0,100).map(x=>[esc(x.sku),esc(x.name),esc(x.action)]))+(v.rows.length>100?'<p class="sub">Primeras 100 filas; todas han sido validadas.</p>':'');$('save').classList.remove('hidden')}catch(e){if($('csvresult'))$('csvresult').textContent=e.message}finally{btn.disabled=false}}}
function scanProduct(){const base=p();modal('Buscar por código de barras o referencia',field('code','Escanea con el lector USB o escribe el código')+'<p class="notice">Compatible con lectores configurados como teclado, con terminación Intro.</p><div id="scanresults"></div>',null);$('save').classList.add('hidden');const input=$('f_code');const search=async()=>{const code=input.value.trim();if(!code)return;try{const items=await api(base+'/barcode-search?code='+encodeURIComponent(code));if(base!==p()||$('f_code')!==input)return;$('scanresults').innerHTML=table(['Referencia','Artículo','Código','Precio','Acción'],items.map(x=>[esc(x.sku),esc(x.name),esc(x.barcode),eur(x.price),`<button type="button" class="mini" data-scan-label="${x.id}">Etiqueta</button>`]));$('scanresults').querySelectorAll('[data-scan-label]').forEach(b=>b.onclick=()=>printLabel(items.find(x=>x.id===Number(b.dataset.scanLabel))))}catch(e){toast(e.message)}};input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();search()}};const btn=document.createElement('button');btn.type='button';btn.className='primary';btn.textContent='Buscar';btn.onclick=search;input.parentElement.append(btn)}
function ean13(code){if(!/^\d{13}$/.test(code))return null;const digits=[...code].map(Number);if((10-digits.slice(0,12).reduce((a,d,i)=>a+d*(i%2?3:1),0)%10)%10!==digits[12])return null;const L=['0001101','0011001','0010011','0111101','0100011','0110001','0101111','0111011','0110111','0001011'],G=['0100111','0110011','0011011','0100001','0011101','0111001','0000101','0010001','0001001','0010111'],parity=['LLLLLL','LLGLGG','LLGGLG','LLGGGL','LGLLGG','LGGLLG','LGGGLL','LGLGLG','LGLGGL','LGGLGL'];let bits='101';for(let i=1;i<=6;i++)bits+=(parity[digits[0]][i-1]==='L'?L:G)[digits[i]];bits+='01010';for(let i=7;i<=12;i++)bits+=L[digits[i]].replace(/[01]/g,c=>c==='0'?'1':'0');return bits+'101'}
function printLabel(x){if(!x)return;const code=String(x.barcode||''),bits=ean13(code);const bars=bits?[...bits].map((v,i)=>v==='1'?'<rect x="'+(i+11)+'" y="0" width="1" height="65"/>':'').join(''):'';const graphic=bits?'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 113 65" width="38mm" height="22mm" fill="black" shape-rendering="crispEdges">'+bars+'</svg>':'<p class="small">Sin EAN-13 válido · etiqueta textual</p>';const win=window.open('','_blank');if(!win){toast('Permite ventanas emergentes para imprimir');return}win.opener=null;win.document.write('<!doctype html><html lang="es"><meta charset="utf-8"><title>Etiqueta ERP360</title><style>@page{margin:8mm}body{font-family:Arial,sans-serif;color:black;background:white}.label{width:55mm;border:1px solid #bbb;padding:3mm;text-align:center;overflow-wrap:anywhere}h2{font-size:12px;margin:2mm 0}p{margin:1mm 0;font-size:12px}.small{font-size:10px}@media print{button{display:none}.label{border:none}}</style><button onclick="window.print()">Imprimir etiqueta</button><div class="label"><h2>'+esc(x.name)+'</h2><p>'+esc(x.sku)+'</p>'+graphic+'<p>'+esc(code)+'</p></div></html>');win.document.close()}
function editTracePolicy(x){const base=p();modal('Política de trazabilidad · '+x.sku,select('mode','Identificación requerida',[['voluntaria','Voluntaria'],['lote','Lote obligatorio'],['serie','Número de serie obligatorio']])+'<p class="notice">Para cambiar de política, el artículo debe tener saldo cero en todos los almacenes. Con trazabilidad obligatoria se bloquean las entradas, salidas y ajustes sin identificación completa; usa recepciones identificadas, expediciones FEFO, traspasos trazados o devoluciones trazadas.</p>',d=>api(base+'/products/'+x.id+'/trace-policy','PUT',d));prefill({mode:x.trace_mode||'voluntaria'})}
function newFamily(fs){const base=p();modal('Nueva familia o subfamilia',field('code','Código')+field('name','Nombre')+select('parent_id','Familia superior',[[0,'Ninguna · familia principal'],...fs.filter(x=>x.parent_id==null).map(x=>[x.id,x.code+' · '+x.name])]),d=>api(base+'/families','POST',{...d,parent_id:Number(d.parent_id)||null}))}
function classifyProduct(x,cat){const base=p(),z=cat.classifications.find(y=>y.product_id===x.id);modal('Clasificación · '+x.name,select('family_id','Familia / subfamilia',[[0,'Sin clasificación'],...cat.families.map(y=>[y.id,(y.parent_name?y.parent_name+' / ':'')+y.name])])+field('brand','Marca','text',false)+field('manufacturer','Fabricante','text',false)+field('pack_qty','Unidades por embalaje','number',true,'min="0.001" step="0.001"'),d=>api(base+'/products/'+x.id+'/classification','PUT',{...d,family_id:Number(d.family_id)||null}));prefill(z?{...z,family_id:z.family_id||0,pack_qty:z.pack_qty/1000}:{family_id:0,pack_qty:1})}
async function newInventory(){try{const base=p(),{warehouses:ws,products:ps}=await api(base+'/stock-options');if(base!==p())return;if(!ws.length||!ps.length){toast('Crea un almacén y un artículo');return}
modal('Abrir inventario físico',recordSection('Almacén y motivo',select('warehouse_id','Almacén',ws.map(x=>[x.id,x.name]))+field('reason','Motivo del recuento'))+'<p class="notice">Selecciona hasta 100 artículos. El sistema guarda las existencias de referencia y bloquea el cierre si hay movimientos posteriores en esos artículos.</p><div class="tabletools"><input type="search" id="invquery" aria-label="Buscar artículos del inventario" placeholder="Referencia o descripción"><span id="invcount" class="tablecount" role="status" aria-live="polite"></span></div><div class="inventory-selector" id="invproducts">'+ps.map(x=>`<label class="inventory-choice"><input type="checkbox" value="${x.id}"> <span>${esc(x.sku)} · ${esc(x.name)}</span></label>`).join('')+'</div>',d=>api(base+'/inventories','POST',{warehouse_id:d.warehouse_id,reason:d.reason,product_ids:[...$('invproducts').querySelectorAll('input:checked')].map(e=>Number(e.value))}),'record');
const rows=[...$('invproducts').children];function refresh(){const q=normalizeSearch($('invquery').value.trim());let selected=0,visible=0;for(const row of rows){const input=row.querySelector('input');if(input.checked)selected++;row.hidden=!normalizeSearch(row.textContent).includes(q);if(!row.hidden)visible++}for(const row of rows){const input=row.querySelector('input');input.disabled=selected>=100&&!input.checked}$('invcount').textContent=selected+' / 100 seleccionados · '+visible+' visibles'}
$('invquery').oninput=refresh;$('invproducts').onchange=refresh;refresh()
}catch(e){toast(e.message)}}
async function viewInventory(i,count){try{const base=p(),d=await api(base+'/inventories/'+i);if(base!==p())return;if(count&&d.status!=='abierto'){toast('Inventario no abierto');return}let content='<p class="notice">'+esc(d.reason)+' · '+esc(d.status)+'</p>';if(count){content+='<p class="sub">Introduce las cantidades físicas observadas, incluidos los ceros. Al guardar se regularizarán las diferencias.</p>'+d.lines.map(x=>field('count_'+x.id,esc(x.sku)+' · '+esc(x.description),'number',true,'min="0" step="0.001"')).join('')}else{content+=table(['Artículo','Teórica','Contada','Diferencia'],d.lines.map(x=>[esc(x.sku)+' · '+esc(x.description),x.expected_qty/1000,x.counted_qty==null?'—':x.counted_qty/1000,x.counted_qty==null?'—':(x.counted_qty-x.expected_qty)/1000]))}modal('Inventario INV-'+i,content,count?async f=>{if(!confirm('¿Cerrar el inventario y registrar las diferencias?'))throw Error('Cierre no confirmado');await api(base+'/inventories/'+i+'/close','POST',{lines:d.lines.map(x=>({line_id:x.id,quantity:f['count_'+x.id]}))})}:null);if(!count)$('save').classList.add('hidden')}catch(e){toast(e.message)}}
async function returnStock(x){try{const base=p(),key=Array.from(crypto.getRandomValues(new Uint8Array(24)),b=>b.toString(16).padStart(2,'0')).join(''),t=await api(base+'/returns/'+x.id+'/trace-options');if(base!==p())return;const traced=t.allocations.length>0,limits=t.allocations.map(a=>({...a,limit:x.quantity>0?Math.min(a.remaining,a.available):a.remaining}));let content='<p class="notice">'+esc(x.product)+' · '+esc(x.warehouse)+' · Disponible para devolución: '+units(t.remaining)+' unidades. Solo movimiento físico, no factura rectificativa.</p>';if(traced){content+=limits.map(a=>field('ret_'+a.trace_id,esc(a.code)+' · Máximo '+units(a.limit),'number',true,'min="0" max="'+a.limit/1000+'" step="'+(a.kind==='serie'?'1':'0.001')+'" value="0"')).join('')+field('untraced_quantity','Cantidad original sin identificar','number',true,'min="0" max="'+t.untraced_remaining/1000+'" step="0.001" value="0"')}else content+=field('quantity','Cantidad devuelta','number',true,'min="0.001" max="'+t.remaining/1000+'" step="0.001"');modal(x.kind==='expedicion'?'Devolución de cliente':'Devolución a proveedor',content+field('reason','Motivo de devolución'),d=>traced?api(base+'/returns/traced','POST',{movement_id:x.id,reason:d.reason,request_key:key,untraced_quantity:d.untraced_quantity,allocations:limits.filter(a=>Number(d['ret_'+a.trace_id])>0).map(a=>({trace_id:a.trace_id,quantity:d['ret_'+a.trace_id]}))}):api(base+'/returns','POST',{movement_id:x.id,quantity:d.quantity,reason:d.reason,request_key:key}))}catch(e){toast(e.message)}}
async function newWarehouse(){try{const base=p(),{centers}=await api(base+'/stock-options');if(base!==p())return;modal('Nuevo almacén',recordSection('Identificación del almacén',field('code','Código')+field('name','Nombre'))+recordSection('Centro de trabajo',select('center_id','Centro',[[0,'Sin centro'],...centers.map(x=>[x.id,x.name])]))+'<p class="notice">El alta no genera movimientos ni existencias iniciales.</p>',d=>api(base+'/warehouses','POST',{...d,center_id:Number(d.center_id)||null}),'record')}catch(e){toast(e.message)}}
const planningLabels={sin_stock:'Sin stock',seguridad:'Bajo seguridad',bajo_minimo:'Bajo mínimo',reponer:'Reponer',exceso:'Exceso previsto',normal:'Normal',archivado:'Archivado'};
const units=n=>new Intl.NumberFormat('es-ES',{maximumFractionDigits:3}).format(n/1000);
function qualityPanel(q){return '<div class="sectionhead"><h2>Calidad y caducidades</h2></div><div class="cards">'+[['En cuarentena','cuarentena','#dc2626'],['Caducados','caducado','#e39537'],['Próximos a vencer','proximo','#6259e8']].map(([label,status,color])=>`<div class="card kpi"><div class="khead">${label}${tile('box',color)}</div><strong>${q.rows.filter(x=>x.status===status).length}</strong></div>`).join('')+'</div><p class="notice">Alertas de los próximos '+q.days+' días. Los identificadores bloqueados se excluyen de FEFO y del cálculo de aprovisionamiento.</p>'+table(['Artículo','Identificador','Almacén','Cantidad','Caducidad','Estado','Motivo'],q.rows.map(x=>[esc(x.product),esc(x.code),esc(x.warehouse),units(x.quantity),esc(x.expires||'—'),esc(x.status),esc(x.hold_reason||'—')]))}
function qualityAction(id,release){const base=p();modal(release?'Liberar cuarentena':'Bloquear identificador',field('reason','Motivo', 'text',true,'maxlength="300"')+'<p class="notice">'+(release?'La liberación no habilita mercancías caducadas.':'El bloqueo afecta al identificador en todos los almacenes de la empresa.')+'</p>',d=>api(base+'/trace/'+id+'/'+(release?'release-hold':'hold'),'POST',d))}
async function recallTrace(id){try{const base=p(),d=await api(base+'/trace/'+id+'/recall');if(base!==p())return;modal('Retirada · '+esc(d.trace.code),'<p class="notice">Informe de documentos identificados; no envía avisos automáticamente ni reconstruye movimientos sin trazabilidad.</p><h3>Clientes y expediciones</h3>'+table(['Cliente','Albarán','Fecha','Expedido','Devuelto','Pendiente'],d.sales.map(x=>[esc(x.customer),'ALB-'+x.document_id,esc(x.date),units(x.quantity),units(x.returned),units(x.quantity-x.returned)]))+'<h3>Proveedores y recepciones</h3>'+table(['Proveedor','Pedido','Recepción','Cantidad'],d.receipts.map(x=>[esc(x.supplier),'PC-'+x.order_id,'R-'+x.receipt_id,units(x.quantity)])),null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}
function planningPanel(pl,w){return '<div class="sectionhead"><h2>Planificación de existencias</h2>'+(w?'<button class="primary" id="newpolicy">Configurar niveles</button>':'')+'</div><div class="cards">'+[['Sin stock',pl.summary.stockouts,'box','#dc2626'],['Bajo seguridad',pl.summary.below_safety,'box','#e39537'],['Necesitan reposición',pl.summary.replenish,'cart','#6259e8'],['Exceso previsto',pl.summary.excess,'box','#0d98ac']].map(x=>`<div class="card kpi"><div class="khead">${x[0]}${tile(x[2],x[3])}</div><strong>${x[1]}</strong></div>`).join('')+'</div><p class="notice">Proyección = existencias físicas + compras pendientes − reservas activas − identificadores bloqueados o caducados. No descuenta pedidos sin reserva. Las sugerencias requieren aprobación.</p>'+table(['Almacén / artículo','Físico','Bloqueado/caducado','Reservado','Libre sin identificar','Pendiente compra','Proyectado','Seg. / mín. / pedido / máx.','Cobertura (días)','Reposición','Alerta','Acciones'],pl.rows.map((x,i)=>[esc(x.warehouse)+' · '+esc(x.sku)+' '+esc(x.product),units(x.physical_qty),units(x.blocked_qty),units(x.reserved_qty),units(x.available_qty),units(x.incoming_qty),units(x.projected_qty),[x.safety_qty,x.min_qty,x.reorder_qty,x.max_qty].map(units).join(' / '),x.coverage_days??'—',units(x.suggested_qty),esc(planningLabels[x.alert]||x.alert),`<button class="mini" data-plan-view="${i}">Detalle</button>${w&&x.active?` <button class="mini" data-plan-edit="${i}">Editar</button>`:''}${w?` <button class="mini" data-plan-delete="${i}">Quitar</button>`:''}`]))}
function bindPlanning(pl){if($('newpolicy'))$('newpolicy').onclick=()=>editPolicy(null);document.querySelectorAll('[data-plan-view]').forEach(b=>b.onclick=()=>viewPolicy(pl.rows[Number(b.dataset.planView)]));document.querySelectorAll('[data-plan-edit]').forEach(b=>b.onclick=()=>editPolicy(pl.rows[Number(b.dataset.planEdit)]));document.querySelectorAll('[data-plan-delete]').forEach(b=>b.onclick=async()=>{if(!confirm('¿Eliminar la política de reposición? Las existencias no se modificarán.'))return;const x=pl.rows[Number(b.dataset.planDelete)];try{await api(p()+'/stock-policy/'+x.warehouse_id+'/'+x.product_id,'DELETE');toast('Política eliminada');render()}catch(e){toast(e.message)}})}
function viewPolicy(x){modal('Planificación · '+x.sku,table(['Indicador','Valor'],[['Almacén',esc(x.warehouse)],['Existencias físicas',units(x.physical_qty)],['Bloqueadas o caducadas',units(x.blocked_qty)],['Reservas de venta',units(x.reserved_qty)],['Existencias libres sin identificar',units(x.available_qty)],['Identificadas por lotes/series',units(x.traced_qty)],['Pendientes de compra',units(x.incoming_qty)],['Expediciones brutas últimos 30 días',units(x.dispatch_30d)],['Plazo de suministro',x.lead_days+' días'],['Demanda estimada durante suministro',units(x.lead_demand_qty)],['Cobertura física estimada',x.coverage_days==null?'Sin expediciones':x.coverage_days+' días'],['Reposición sugerida',units(x.suggested_qty)],['Alerta',esc(planningLabels[x.alert]||x.alert)]])+'<p class="notice">Estimación basada solo en expediciones comerciales registradas durante los últimos 30 días. No es una previsión de demanda completa.</p>',null);$('save').classList.add('hidden')}
async function editPolicy(x){try{const base=p(),{warehouses:ws,products:ps}=await api(base+'/stock-options');if(base!==p())return;if(!ws.length||!ps.length){toast('Crea un almacén y un artículo');return}const quantity=(k,label)=>field(k,label,'number',true,'min="0" step="0.001"');modal(x?'Editar niveles de existencias':'Configurar niveles de existencias',select('warehouse_id','Almacén',ws.map(z=>[z.id,z.name]))+select('product_id','Artículo',ps.map(z=>[z.id,z.sku+' · '+z.name]))+quantity('safety_qty','Stock de seguridad')+quantity('min_qty','Stock mínimo')+quantity('reorder_qty','Punto de pedido')+quantity('max_qty','Stock máximo')+field('lead_days','Plazo de suministro (días)','number',true,'min="0" max="3650" step="1"')+'<p class="notice">Seguridad ≤ mínimo ≤ punto de pedido ≤ máximo. El punto de pedido se aplica a la posición proyectada.</p>',d=>api(base+'/stock-policy','PUT',{...d,...(x?{warehouse_id:x.warehouse_id,product_id:x.product_id}:{})}));prefill(x?{...x,safety_qty:x.safety_qty/1000,min_qty:x.min_qty/1000,reorder_qty:x.reorder_qty/1000,max_qty:x.max_qty/1000}:{safety_qty:0,min_qty:0,reorder_qty:0,max_qty:1,lead_days:0});if(x){$('f_warehouse_id').disabled=true;$('f_product_id').disabled=true}}catch(e){toast(e.message)}}
async function reviewProcurement(mode){try{const base=p(),d=await api(base+'/procurement?criterion='+mode);if(base!==p())return;const key=Array.from(crypto.getRandomValues(new Uint8Array(24)),b=>b.toString(16).padStart(2,'0')).join('');const writable=access('compras',true),eligible=d.rows.filter(x=>x.options.length);let html='<p class="notice">Criterio: '+(mode==='coste'?'menor coste total sin impuestos':'menor plazo de entrega')+'. Selecciona las líneas que deseas aprobar (máximo 100). Si cambian las existencias, compras o tarifas, se exigirá revisar de nuevo. El pedido mínimo puede superar el máximo de stock.</p>';html+=table(['Almacén / artículo','Necesidad','Proveedor y condiciones','Aprobar'],d.rows.map((x,i)=>[esc(x.warehouse)+' · '+esc(x.sku)+' '+esc(x.product),units(x.need),x.options.length?`<select aria-label="Proveedor" data-proc-provider="${i}">${x.options.map(z=>`<option value="${z.supplier_id}">${esc(z.supplier)} · ${units(z.quantity)} uds. · ${eur(z.base)} sin impuesto · ${z.lead_days} días${z.extra_qty?' · exceso '+units(z.extra_qty):''}</option>`).join('')}</select>`:'Sin tarifa activa aplicable',writable&&x.options.length?`<input type="checkbox" aria-label="Aprobar propuesta" data-proc-check="${i}">`:'—']));html+='<p id="proc-summary" class="notice"></p>';modal('Revisión de propuestas de compra',html,writable&&eligible.length?async()=>{const lines=selection();if(!lines.length||lines.length>100)throw Error('Selecciona de 1 a 100 propuestas');if(!confirm('¿Crear los pedidos seleccionados? No se enviarán al proveedor.'))throw Error('Aprobación no confirmada');const result=await api(base+'/procurement/approve','POST',{criterion:mode,request_key:key,lines});if(!result.orders.length)throw Error('No se han creado pedidos')}:null);function selection(){return [...$('fields').querySelectorAll('[data-proc-check]:checked')].map(e=>{const i=Number(e.dataset.procCheck),x=d.rows[i];return {warehouse_id:x.warehouse_id,product_id:x.product_id,supplier_id:Number($('fields').querySelector('[data-proc-provider="'+i+'"]').value),fingerprint:x.fingerprint}})}function update(){const ls=selection();let total=0;const groups=new Set();for(const x of ls){const row=d.rows.find(z=>z.warehouse_id===x.warehouse_id&&z.product_id===x.product_id),t=row.options.find(z=>z.supplier_id===x.supplier_id);total+=t.total;groups.add(x.warehouse_id+':'+x.supplier_id)}$('proc-summary').textContent=ls.length+' líneas · '+groups.size+' pedidos · Total con impuesto: '+eur(total)}$('fields').querySelectorAll('[data-proc-check],[data-proc-provider]').forEach(e=>e.onchange=update);update();if(!writable||!eligible.length)$('save').classList.add('hidden')}catch(e){toast(e.message)}}
async function viewValuation(){try{const base=p(),v=await api(base+'/valuation');if(base!==p())return;const fmt=x=>x==null?'Sin valorar':eur(x);modal('Valoración de existencias', '<div class="cards">'+[['FIFO',v.fifo_total,v.fifo_known_total,v.fifo_unknown_rows],['PMP móvil',v.pmp_total,v.pmp_known_total,v.pmp_unknown_rows]].map(x=>`<div class="card kpi"><div class="khead">${x[0]}</div><strong>${fmt(x[1])}</strong><small>Subtotal de filas conocidas: ${eur(x[2])} · ${x[3]} sin valorar</small></div>`).join('')+'</div><p class="notice">Informe provisional por almacén. No sustituye a la valoración contable; los costes históricos sin registrar, ajustes positivos y gastos accesorios pueden impedir una valoración completa.</p>'+table(['Almacén','Artículo','Cantidad','FIFO','PMP móvil'],v.rows.map(x=>[esc(x.warehouse),esc(x.sku)+' · '+esc(x.product),x.quantity/1000,fmt(x.fifo_value),fmt(x.pmp_value)])),null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}
async function newMove(){try{const base=p(),{warehouses:ws,products:ps}=await api(base+'/stock-options');if(base!==p())return;if(!ws.length||!ps.length){toast('Crea un almacén y un artículo');return}modal('Movimiento de existencias',select('kind','Tipo',[['entrada','Entrada / regularización positiva'],['salida','Salida / regularización negativa'],['traspaso','Traspaso']])+select('warehouse_id','Almacén de origen o entrada',ws.map(x=>[x.id,x.name]))+select('target_id','Destino del traspaso',ws.map(x=>[x.id,x.name]))+select('product_id','Artículo',ps.map(x=>[x.id,x.sku+' · '+x.name]))+field('quantity','Cantidad','number',true,'min="0.001" step="0.001"')+(access('compras',true)?field('unit_cost','Coste unitario sin impuesto (€), opcional','number',false,'min="0" step="0.01"'):'')+field('reason','Motivo'),d=>api(base+'/stock-move','POST',d));const toggle=()=>{$('f_target_id').parentElement.classList.toggle('hidden',$('f_kind').value!=='traspaso');if($('f_unit_cost')){$('f_unit_cost').parentElement.classList.toggle('hidden',$('f_kind').value!=='entrada');$('f_unit_cost').disabled=$('f_kind').value!=='entrada'}};$('f_kind').onchange=toggle;toggle()}catch(e){toast(e.message)}}
async function editTariff(x){try{const base=p(),{suppliers:su,products:ps}=await api(base+'/tariff-options');if(base!==p())return;if(x){if(!su.some(z=>z.id===x.supplier_id))su.push({id:x.supplier_id,name:x.supplier});if(!ps.some(z=>z.id===x.product_id))ps.push({id:x.product_id,name:x.product,sku:x.sku})}if(!su.length||!ps.length){toast('Crea un proveedor y un artículo');return}modal(x?'Editar tarifa':'Nueva tarifa',select('supplier_id','Proveedor',su.map(z=>[z.id,z.name]))+select('product_id','Artículo',ps.map(z=>[z.id,z.sku+' · '+z.name]))+field('min_qty','Cantidad mínima del tramo','number',true,'min="0.001" step="0.001"')+field('list_price','Precio unitario bruto sin impuesto (€)','number',true,'min="0" step="0.01"')+field('discount','Descuento (%)','number',true,'min="0" max="100" step="0.01"')+field('supplier_ref','Referencia del proveedor','text',false)+field('lead_days','Plazo de entrega (días)','number',true,'min="0" max="3650" step="1"')+select('active','Estado',[[1,'Activa'],[0,'Archivada']]),d=>api(base+'/tariffs'+(x?'/'+x.id:''),x?'PUT':'POST',{...d,...(x?{supplier_id:x.supplier_id,product_id:x.product_id,min_qty:x.min_qty/1000}:{})}));prefill(x?{...x,min_qty:x.min_qty/1000,list_price:x.list_price/100,discount:x.discount/100}:{min_qty:1,discount:0,lead_days:0,active:1});if(x)for(const k of ['supplier_id','product_id','min_qty'])$('f_'+k).disabled=true}catch(e){toast(e.message)}}
async function newPurchase(){try{const base=p(),{suppliers:su,warehouses:ws,products:ps,tariffs:ts}=await api(base+'/purchase-options');if(base!==p())return;if(!su.length||!ws.length||!ps.length){toast('Crea proveedor, almacén y artículo');return}modal('Nuevo pedido de compra',recordSection('Proveedor y destino',select('supplier_id','Proveedor',su.map(x=>[x.id,x.name]))+select('warehouse_id','Almacén receptor',ws.map(x=>[x.id,x.name])))+'<p class="notice">El precio manual es opcional: déjalo vacío para aplicar automáticamente el tramo de tarifa correspondiente a la cantidad de cada línea.</p><div class="sectionhead"><h3>Líneas del pedido</h3><button type="button" class="mini" id="padd">+ Añadir línea</button></div><p id="plinecount" class="sub" role="status" aria-live="polite"></p><div id="plines"></div>',d=>api(base+'/purchases','POST',{supplier_id:d.supplier_id,warehouse_id:d.warehouse_id,lines:[...$('plines').children].map(e=>{let [product_id,quantity,price,tax]=[...e.querySelectorAll('select,input')].map(z=>z.value);return {product_id,quantity,...(price!==''?{price}:{}),tax}})}),'record');function renumber(){const rows=[...$('plines').children];rows.forEach((r,i)=>{r.querySelector('.purchase-line-index').textContent='Línea '+(i+1);r.querySelector('button').disabled=rows.length===1});$('plinecount').textContent=rows.length+' / 100 líneas';$('padd').disabled=rows.length>=100}function preview(e){let z=ps.find(x=>x.id===Number(e.querySelector('select').value)),f=e.querySelectorAll('input'),s=Number($('f_supplier_id').value),q=Number(f[0].value)*1000;let options=ts.filter(t=>t.supplier_id===s&&t.product_id===z.id),t=options.filter(t=>t.min_qty<=q).sort((a,b)=>b.min_qty-a.min_qty)[0];let msg=t?'Tarifa: '+eur(Math.round(t.list_price*(10000-t.discount)/10000))+' · '+t.lead_days+' días':options.length?'Cantidad inferior al mínimo; ajusta cantidad o introduce precio manual':'Coste de catálogo: '+eur(z.cost);e.querySelector('.tariffhint').textContent=f[1].value!==''?'Precio manual: '+f[1].value+' €':msg}function add(){if($('plines').children.length>=100)return;let e=document.createElement('div');e.className='recordgrid purchase-line';e.innerHTML=`<div class="purchase-line-index"></div><label class="purchase-article">Artículo<select aria-label="Artículo">${ps.map(x=>`<option value="${x.id}">${esc(x.sku)} · ${esc(x.name)}</option>`).join('')}</select></label><label>Cantidad<input aria-label="Cantidad" type="number" min="0.001" step="0.001" value="1" required></label><label>Precio manual (€)<input aria-label="Precio manual" placeholder="Automático" type="number" min="0" step="0.01"></label><label>Impuesto (%)<input aria-label="Impuesto" type="number" min="0" max="100" step="0.01" required></label><small class="tariffhint"></small><button type="button" class="mini">Eliminar línea</button>`;$('plines').append(e);const fill=()=>{let z=ps.find(x=>x.id===Number(e.querySelector('select').value)),f=e.querySelectorAll('input');f[1].value='';f[2].value=z.tax/100;preview(e)};e.querySelector('select').onchange=fill;e.oninput=()=>preview(e);e.querySelector('button').onclick=()=>{if($('plines').children.length>1){e.remove();renumber()}};fill();renumber()}$('f_supplier_id').onchange=()=>{for(const e of $('plines').children){e.querySelectorAll('input')[1].value='';preview(e)}};$('padd').onclick=add;add()}catch(e){toast(e.message)}}
async function purchaseDetail(i){try{let base=p(),[d,tr]=await Promise.all([api(base+'/purchases/'+i),access('almacen')?api(base+'/purchases/'+i+'/receipt-trace'):Promise.resolve([])]);if(base!==p())return;modal('Pedido PC-'+i,table(['Artículo','Ref. proveedor','Pedido','Recibido','Pendiente','Precio neto','Descuento','Entrega','Base'],d.lines.map(x=>[esc(x.description),esc(x.supplier_ref||'—'),x.quantity/1000,x.received_qty/1000,(x.quantity-x.received_qty)/1000,eur(x.price),x.discount==null?'—':x.discount/100+' %',x.lead_days==null?'—':x.lead_days+' días',eur(x.base)]))+'<h3>Recepciones registradas</h3>'+table(['Recepción','Referencia','Fecha UTC'],d.receipts.map(x=>['R-'+x.id,esc(x.reference||'—'),esc(x.created)]))+(tr.length?'<h3>Identificadores recibidos</h3>'+table(['Recepción','Artículo','Identificador','Cantidad'],tr.map(x=>['R-'+x.receipt_id,esc(x.description),esc(x.code),units(x.quantity)])):'')+'<p class="notice">Estado: '+esc(d.status)+' · Documento no fiscal. Las recepciones anteriores a esta versión no tienen ficha individual.</p>',null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}
async function receivePurchase(i){try{const base=p(),[d,tr]=await Promise.all([api(base+'/purchases/'+i),api(base+'/trace')]);if(base!==p())return;if(d.status!=='pendiente'){toast('El pedido no está pendiente');return}const key=Array.from(crypto.getRandomValues(new Uint8Array(24)),b=>b.toString(16).padStart(2,'0')).join('');const ls=d.lines.filter(x=>x.quantity>x.received_qty);modal('Recepción del pedido PC-'+i,recordSection('Referencia documental',field('reference','Referencia del albarán del proveedor','text',false))+'<p class="notice">Indica las cantidades entregadas y, opcionalmente, sus lotes o series. Crea antes los identificadores en Almacenes. El resto quedará sin identificar.</p>'+ls.map(x=>'<div class="card">'+field('line_'+x.id,esc(x.description)+' · Pendiente: '+units(x.quantity-x.received_qty),'number',true,'min="0" max="'+(x.quantity-x.received_qty)/1000+'" step="0.001" value="0"')+'<div id="alloc_'+x.id+'"></div>'+(tr.units.some(t=>t.product_id===x.product_id)?'<button type="button" class="mini" data-add-alloc="'+x.id+'">+ Añadir lote / serie</button>':'<p class="sub">Sin identificadores registrados.</p>')+'</div>').join(''),async f=>{let lines=ls.map(x=>({line_id:x.id,quantity:f['line_'+x.id],allocations:[...$('alloc_'+x.id).children].map(r=>({trace_id:Number(r.querySelector('select').value),quantity:r.querySelector('input').value}))}));if(lines.some(x=>Number(x.quantity)<=0&&x.allocations.length))throw Error('Indica la cantidad recibida de las líneas identificadas');lines=lines.filter(x=>Number(x.quantity)>0);if(!lines.length)throw Error('Indica al menos una cantidad recibida');await api(base+'/purchases/'+i+'/receipts','POST',{request_key:key,reference:f.reference,lines})},'record');document.querySelectorAll('[data-add-alloc]').forEach(b=>b.onclick=()=>{const x=ls.find(z=>z.id===Number(b.dataset.addAlloc)),container=$('alloc_'+x.id);if(container.children.length>=100)return;const row=document.createElement('div');row.className='recordgrid';row.innerHTML='<select aria-label="Lote o serie">'+tr.units.filter(t=>t.product_id===x.product_id).map(t=>'<option value="'+t.id+'">'+esc(t.kind)+' · '+esc(t.code)+'</option>').join('')+'</select><input aria-label="Cantidad identificada" type="number" min="0.001" step="0.001" value="1" required><button type="button" class="mini">Quitar</button>';row.querySelector('button').onclick=()=>row.remove();container.append(row)})}catch(e){toast(e.message)}}
async function reserveSale(i){try{const base=p(),{warehouses:ws}=await api(base+'/stock-options');if(base!==p())return;if(!ws.length){toast('Crea un almacén');return}let plan=null;modal('Reservar pedido #'+i,select('warehouse_id','Almacén',ws.map(x=>[x.id,x.name]))+select('trace_mode','Tipo de reserva',[['ordinary','Mercancía libre sin identificación'],['fefo','Lotes o series · selección FEFO']])+'<p class="notice">Reserva íntegra en un almacén. En modo FEFO toda la mercancía debe estar identificada y la selección se mantiene hasta liberar o expedir la reserva.</p><button class="mini" type="button" id="reservepreview">Revisar identificadores</button><div id="reserveplan"></div>',d=>{if(d.trace_mode==='fefo'&&(!plan||!plan.ready||Number(d.warehouse_id)!==plan.warehouse_id))throw Error('Revisa primero la selección');return api(base+'/documents/'+i+'/reserve','POST',{...d,...(d.trace_mode==='fefo'?{fingerprint:plan.fingerprint}:{})})});const reset=()=>{plan=null;$('reserveplan').innerHTML='';$('reservepreview').classList.toggle('hidden',$('f_trace_mode').value!=='fefo')};$('f_warehouse_id').onchange=reset;$('f_trace_mode').onchange=reset;reset();$('reservepreview').onclick=async()=>{const btn=$('reservepreview'),w=$('f_warehouse_id').value;btn.disabled=true;plan=null;try{const v=await api(base+'/documents/'+i+'/reserve-plan?warehouse_id='+encodeURIComponent(w));if(base!==p()||$('reservepreview')!==btn||$('f_warehouse_id').value!==w||$('f_trace_mode').value!=='fefo')return;plan=v;$('reserveplan').innerHTML=table(['Artículo','Identificadores','Faltante'],v.lines.map(x=>[esc(x.description),x.allocations.map(t=>esc(t.code)+' · '+units(t.quantity)+' uds.').join('<br>')||'—',units(x.shortage)]))+'<p class="notice">'+(v.ready?'Selección completa. Puedes confirmar.':'No hay suficiente mercancía identificada libre.')+'</p>'}catch(e){if($('reserveplan'))$('reserveplan').textContent=e.message}finally{btn.disabled=false}}}catch(e){toast(e.message)}}
async function dispatchSale(i){try{const base=p(),{warehouses:ws}=await api(base+'/stock-options');if(base!==p())return;if(!ws.length){toast('Crea un almacén');return}let plan=null;modal('Expedir albarán #'+i,select('warehouse_id','Almacén de salida',ws.map(x=>[x.id,x.name]))+select('trace_mode','Selección de mercancía',[['ordinary','Mercancía libre sin identificación'],['fefo','FEFO · primero la caducidad más próxima']])+'<p class="notice">FEFO excluye identificadores vencidos y utiliza mercancía libre sin identificar si es necesario. Revisa las asignaciones antes de confirmar.</p><button class="mini" type="button" id="dispatchpreview">Revisar selección FEFO</button><div id="dispatchplan"></div>',d=>{if(d.trace_mode==='fefo'&&(!plan||!plan.ready||Number(d.warehouse_id)!==plan.warehouse_id))throw Error('Revisa primero el plan FEFO');return api(base+'/documents/'+i+'/dispatch','POST',{...d,...(d.trace_mode==='fefo'?{fingerprint:plan.fingerprint}:{})})});const reset=()=>{plan=null;$('dispatchplan').innerHTML='';$('dispatchpreview').classList.toggle('hidden',$('f_trace_mode').value!=='fefo')};$('f_warehouse_id').onchange=reset;$('f_trace_mode').onchange=reset;reset();$('dispatchpreview').onclick=async()=>{const btn=$('dispatchpreview'),w=$('f_warehouse_id').value;btn.disabled=true;plan=null;try{const v=await api(base+'/documents/'+i+'/dispatch-plan?warehouse_id='+encodeURIComponent(w));if(base!==p()||$('dispatchpreview')!==btn||$('f_warehouse_id').value!==w||$('f_trace_mode').value!=='fefo')return;plan=v;$('dispatchplan').innerHTML=table(['Artículo','Identificadores seleccionados','Sin identificar','Faltante'],v.lines.map(x=>[esc(x.description),x.allocations.map(t=>esc(t.code)+' · '+units(t.quantity)+' uds. · '+esc(t.expires||'Sin fecha')).join('<br>')||'—',units(x.untraced),units(x.shortage)]))+'<p class="notice">'+(v.ready?'Selección completa. Puedes confirmar.':'Mercancía elegible insuficiente. No se puede confirmar.')+'</p>'}catch(e){if($('dispatchplan'))$('dispatchplan').textContent=e.message}finally{btn.disabled=false}}}catch(e){toast(e.message)}}
async function viewDispatchTrace(i){try{const base=p(),a=await api(base+'/documents/'+i+'/dispatch-trace');if(base!==p())return;modal('Trazabilidad del albarán #'+i,table(['Artículo','Tipo','Identificador','Cantidad','Caducidad'],a.map(x=>[esc(x.description),esc(x.kind),esc(x.code),units(x.quantity),esc(x.expires||'—')]))+(a.length?'':'<p class="notice">No hay identificadores asociados a este albarán.</p>'),null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}
function docTable(ds,actions,rs=[]){return table(['Documento','Cliente','Centro','Fecha','Total',...(actions?['Acciones']:[])],ds.map(x=>[esc(kinds[x.kind])+' #'+x.id,esc(x.customer),esc(x.center_name||'—'),esc(x.date),eur(x.total),...(actions?[`<div class="actionbar"><button class="mini" data-detail="${x.id}">Ver</button>${access('ventas',true)&&access('almacen',true)&&x.kind==='pedido'?(rs.some(z=>z.order_id===x.id)?' <span class="state on">Reservado</span>':` <button class="mini" data-reserve="${x.id}">Reservar</button>`):''}${access('ventas',true)&&access('almacen',true)&&x.kind==='albaran'?`<button class="mini" data-dispatch="${x.id}">Expedir</button><button class="mini" data-dispatch-trace="${x.id}">Trazabilidad</button>`:''}${access('ventas',true)&&x.kind!=='factura_borrador'&&!ds.some(z=>z.source_id===x.id)?`<button class="mini" data-convert="${x.id}">Convertir</button>`:''}</div>`]:[])]))}
async function newDoc(){try{const base=p(),{contacts:ct,products:pr,centers:cs}=await api(base+'/sales-options');if(base!==p())return;if(!ct.length||!pr.length){toast('Crea al menos un cliente y un artículo');return}
modal('Nuevo documento comercial',recordSection('Identificación comercial',select('kind','Tipo',Object.entries(kinds))+select('contact_id','Cliente',ct.map(x=>[x.id,x.name]))+select('center_id','Centro de trabajo',[[0,'Sin centro asignado'],...cs.map(x=>[x.id,x.name])]))+'<p class="notice">Documento de trabajo sin validez fiscal. Importes orientativos; el servidor valida y calcula el documento.</p><div class="sectionhead"><h3>Líneas del documento</h3><button type="button" class="mini" id="addline">+ Añadir línea</button></div><div id="lines"></div><div class="financial-preview" role="status" aria-live="polite" id="salespreview"><div class="financial-status" id="salescount"></div><div class="financial-metrics"><div><span>Base</span><strong id="salesbase"></strong></div><div><span>Impuesto</span><strong id="salestax"></strong></div><div><span>Total orientativo</span><strong id="total"></strong></div></div></div>',d=>{if(base!==p())throw Error('La empresa activa ha cambiado');return api(base+'/documents','POST',{kind:d.kind,contact_id:Number(d.contact_id),center_id:Number(d.center_id)||null,lines:[...$('lines').children].map(e=>({product_id:Number(e.querySelector('select').value),quantity:e.querySelector('input').value}))})},'record');
function update(){const rows=[...$('lines').children];let net=0,tax=0,valid=true;rows.forEach((e,i)=>{const x=pr.find(z=>z.id===Number(e.querySelector('select').value)),q=e.querySelector('input');e.querySelector('.purchase-line-index').textContent='Línea '+(i+1);e.querySelector('button').disabled=rows.length===1;if(!x||!q.value||!q.checkValidity()){valid=false;return}const b=Math.round(x.price*Number(q.value));net+=b;tax+=Math.round(b*x.tax/10000)});$('salescount').textContent=rows.length+' '+(rows.length===1?'línea':'líneas')+(valid?' · Estimación':' · Revisa las cantidades');$('salespreview').dataset.state=valid?'balanced':'incomplete';$('salesbase').textContent=valid?eur(net):'—';$('salestax').textContent=valid?eur(tax):'—';$('total').textContent=valid?eur(net+tax):'—'}
function add(){let e=document.createElement('div');e.className='recordgrid purchase-line';e.innerHTML=`<div class="purchase-line-index"></div><label class="purchase-article">Artículo<select aria-label="Artículo">${pr.map(x=>`<option value="${x.id}">${esc(x.name)} · ${eur(x.price)}</option>`).join('')}</select></label><label>Cantidad<input aria-label="Cantidad" type="number" min="0.001" step="0.001" value="1" required></label><button type="button" class="mini" aria-label="Eliminar línea">Eliminar línea</button>`;$('lines').append(e);e.oninput=update;e.onchange=update;e.querySelector('button').onclick=()=>{if($('lines').children.length>1)e.remove();update()};update()}$('addline').onclick=add;add()}catch(e){toast(e.message)}}
async function details(i){try{let d=await api(p()+'/documents/'+i);modal(kinds[d.kind]+' #'+i,table(['Artículo','Cantidad','Base','Impuesto','Total'],d.lines.map(x=>[esc(x.description),x.quantity/1000,eur(x.base),eur(x.tax_amount),eur(x.base+x.tax_amount)]))+'<p class="notice">Documento de trabajo sin validez fiscal.</p>',null);$('save').classList.add('hidden')}catch(e){toast(e.message)}}
const roleOptions=[['admin','Administrador'],['ventas','Ventas'],['compras','Compras'],['consulta','Consulta']];
function status(a){return `<span class="state ${a?'on':'off'}">${a?'Activo':'Archivado'}</span>`}
function editBtn(id,write){return `<button class="mini" data-edit="${id}">${write?'Editar ficha':'Ver ficha'}</button>`}
function bindEdit(a,fn){document.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>fn(a.find(x=>x.id===Number(b.dataset.edit))))}
const commonAddr=[['address','Dirección'],['postcode','Código postal'],['city','Municipio'],['province','Provincia']];
function makeFields(spec){return spec.map(([n,t,type='text',req=false,extra=''])=>field(n,t,type,req,extra)).join('')}
function prefill(d){for(let [k,v] of Object.entries(d||{})){const f=$('f_'+k);if(f)f.value=v??''}}
function recordSection(title,html){return '<fieldset class="record-section"><legend>'+esc(title)+'</legend><div class="recordgrid">'+html+'</div></fieldset>'}
function editRecord(kind,x,k,allow){let spec,title,record=x?{...x}:null;
if(kind==='contacts'){title=k==='cliente'?'Ficha de cliente':'Ficha de proveedor';spec=[['name','Nombre o razón social','text',true],['tax_id','NIF'],['email','Correo','email'],['phone','Teléfono'],...commonAddr,['country','País'],['notes','Observaciones']]}
if(kind==='products'){title='Ficha de artículo';spec=[['sku','Referencia','text',true],['name','Descripción','text',true],['category','Familia'],['unit','Unidad de medida'],['barcode','Código de barras'],['price','Precio de venta sin impuesto (€)','number',true,'min="0" step="0.01"'],['cost','Coste (€)','number',false,'min="0" step="0.01"'],['tax',company().region+' (%)','number',true,'min="0" max="100" step="0.01"'],['notes','Observaciones']];if(record){for(const z of ['price','cost','tax'])record[z]/=100}}
if(kind==='centers'){title='Ficha de centro';spec=[['code','Código','text',true],['name','Nombre del establecimiento','text',true],...commonAddr,['phone','Teléfono']]}
if(kind==='profile'){title='Ficha empresarial';spec=[['name','Razón social','text',true],['trade_name','Nombre comercial'],...commonAddr,['country','País'],['email','Correo','email'],['phone','Teléfono'],['website','Página web']]}
let base=p()+'/'+kind;
const statusField=x&&kind!=='profile'?select('active','Estado',[[1,'Activo'],[0,'Archivado']]):'';
const form=kind==='contacts'?'<p class="record-intro">'+(allow?'Datos del directorio comercial. Los campos obligatorios están indicados.':'Consulta de ficha · Solo lectura')+'</p>'+
 recordSection('Identificación',makeFields(spec.slice(0,2))+statusField)+
 recordSection('Contacto',makeFields(spec.slice(2,4)))+
 recordSection('Domicilio',makeFields(spec.slice(4,-1)))+
 recordSection('Observaciones',makeFields(spec.slice(-1))):
 kind==='products'?recordSection('Identificación del artículo',makeFields(spec.slice(0,5))+statusField)+recordSection('Precios e impuestos',makeFields(spec.slice(5,8)))+recordSection('Observaciones',makeFields(spec.slice(8))):
 kind==='centers'?recordSection('Identificación del centro',makeFields(spec.slice(0,2))+statusField)+recordSection('Localización y contacto',makeFields(spec.slice(2))):
 kind==='profile'?recordSection('Identidad empresarial',makeFields(spec.slice(0,2)))+'<p class="notice">NIF: '+esc(x.tax_id)+' · Régimen fiscal: '+esc(x.region)+'. Estos datos se fijan en el alta de empresa.</p>'+recordSection('Domicilio',makeFields(spec.slice(2,7)))+recordSection('Contacto y web',makeFields(spec.slice(7))):
 '<div class="recordgrid">'+makeFields(spec)+statusField+'</div>';
modal(title,form,allow?async d=>{await api(base+(x&&kind!=='profile'?'/'+x.id:''),x?'PUT':'POST',{...d,...(k?{kind:k}:{})});if(kind==='profile'){me=await api('/me');$('company').querySelector(`option[value="${co}"]`).textContent=company().name}}:null,['contacts','products','centers','profile'].includes(kind)?'record':'default');prefill(record);if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(f=>f.disabled=true)}}
function editMember(x){const base=p(),options=[['none','Sin acceso'],['read','Consultar'],['write','Consultar y editar']];
 const groups=[['Comercial y operaciones',['crm','clientes','proveedores','articulos','ventas','compras','almacen']],['Finanzas',['facturacion','contabilidad','tesoreria']],['Personas',['rrhh','rrhh_privado','nominas','nominas_aprobacion','nominas_intercambio']],['Dirección y administración',['centros','empresa','gestion','gestion_aprobacion','analitica','analitica_aprobacion']]];
 const entries=Object.entries(permissionKeys),covered=new Set(groups.flatMap(g=>g[1])),remaining=entries.filter(([,k])=>!covered.has(k));if(remaining.length)groups.push(['Otros módulos',remaining.map(([,k])=>k)]);
 const matrix=groups.map(([label,keys])=>recordSection(label,entries.filter(([,k])=>keys.includes(k)).map(([label,key])=>select(key,label,options)).join(''))).join('');
 modal('Permisos de '+x.email,recordSection('Perfil de acceso',select('role','Perfil',roleOptions)+select('mode','Configuración',[['custom','Personalizar por módulo'],['default','Permisos del perfil']]))+'<div id="matrix">'+matrix+'</div><p class="notice">El administrador tiene acceso completo. Los permisos de ventas incluyen las referencias imprescindibles para crear documentos. Los cambios se aplican únicamente a esta empresa.</p>',async d=>{if(base!==p())throw Error('La empresa activa ha cambiado');await api(base+'/users/'+x.id,'PUT',{role:d.role,permissions:d.mode==='custom'?Object.fromEntries(Object.values(permissionKeys).map(k=>[k,d[k]])):null});me=await api('/me');if(!can('admin'))go('Inicio')},'record');
 prefill({role:x.role,...x.permissions});const toggle=()=>{$('matrix').classList.toggle('hidden',$('f_role').value==='admin'||$('f_mode').value==='default')};$('f_role').onchange=toggle;$('f_mode').onchange=toggle;toggle()}
function applyTheme(dark){document.body.classList.toggle('dark',dark);$('theme').setAttribute('aria-pressed',String(dark));$('theme').innerHTML=icon('moon')}
function initTheme(){let dark=false;try{dark=localStorage.getItem('erp360.local.theme')==='dark'}catch(e){}applyTheme(dark)}
$('searchicon').innerHTML=icon('search');initTheme();$('hamb').innerHTML=icon('menu');$('theme').onclick=()=>{const dark=!document.body.classList.contains('dark');applyTheme(dark);try{localStorage.setItem('erp360.local.theme',dark?'dark':'light')}catch(e){}};$('hamb').onclick=()=>$('hamb').setAttribute('aria-expanded',String($('side').classList.toggle('open')));$('logout').onclick=async()=>{close();try{await api('/logout','POST');co=null;me=null;contactDirectoryState=null;crmBoardState=null;crmAgendaState=null;crmDeskState=null;boot()}catch(e){toast(e.message)}};$('company').onchange=e=>{crmBoardState=null;crmAgendaState=null;crmDeskState=null;co=Number(e.target.value);close();go('Inicio')};$('search').oninput=applySearch;boot();

function editAccountingAccount(base,x,allow){
 const code=x?'<p><strong>Código:</strong> '+esc(x.code)+'</p>':field('code','Código contable (3 a 12 dígitos)','text',true,'pattern="[1-9][0-9]{2,11}" maxlength="12" inputmode="numeric"');
 if(!allow){modal('Ficha contable',code+'<p>'+esc(x.name)+'</p><p>'+ (x.active?'Activa':'Inactiva')+'</p>',null);$('save').classList.add('hidden');return}
 modal(x?'Editar cuenta':'Nueva cuenta',recordSection('Identificación contable',code+field('name','Denominación','text',true,'maxlength="180"')+(x?select('active','Estado',[['1','Activa'],['0','Inactiva']]):''))+(x?'':'<p class="notice">Las subcuentas requieren una cuenta principal activa con los mismos tres primeros dígitos.</p>'),f=>api(base+'/accounting/accounts'+(x?'/'+x.id:''),x?'PUT':'POST',x?{name:f.name,active:f.active==='1',revision:x.revision}:{code:f.code,name:f.name}),'record');
 if(x)prefill({name:x.name,active:String(x.active)})
}

async function accountingYears(base){try{
 const d=await api(base+'/accounting/years');if(base!==p())return;
 modal('Ejercicios contables','<p class="notice">Calendario administrativo por empresa. No genera asientos de apertura o cierre.</p>'+
 (access('contabilidad',true)?'<button type="button" class="mini" id="newyear">Nuevo ejercicio</button>':'')+
 table(['Ejercicio','Inicio','Fin','Estado','Bloqueados','Acción'],d.years.map(x=>[esc(x.label)+(x.id===d.selected_id?' · Seleccionado':''),esc(x.start_date),esc(x.end_date),esc(x.status),x.locked_count+' / '+x.period_count,'<button type="button" class="mini" data-year="'+x.id+'">Ver periodos</button>'])),null);
 $('save').classList.add('hidden');
 if($('newyear'))$('newyear').onclick=()=>{const year=new Date().getFullYear();modal('Nuevo ejercicio contable',field('label','Denominación','text',true,'maxlength="80"')+field('start_date','Inicio','date',true,'value="'+year+'-01-01"')+field('end_date','Fin','date',true,'value="'+year+'-12-31"')+'<p class="notice">Se crearán periodos mensuales automáticamente. Las fechas no podrán cambiarse.</p>',f=>api(base+'/accounting/years','POST',f));prefill({label:String(year)})};
 $('fields').querySelectorAll('[data-year]').forEach(b=>b.onclick=()=>accountingYearDetail(base,Number(b.dataset.year)));
}catch(e){toast(e.message)}}
async function accountingYearDetail(base,id){try{
 const path=base+'/accounting/years/'+id,d=await api(path);if(base!==p())return;const y=d.year,allow=access('contabilidad',true),admin=can('admin');
 const actions=x=>y.status==='abierto'&&allow&&(x.status==='abierto'||admin)?'<button type="button" class="mini" data-period="'+x.id+'">'+(x.status==='abierto'?'Bloquear':'Desbloquear')+'</button>':'—';
 modal('Ejercicio · '+y.label,'<p class="notice">Estado: '+esc(y.status)+' · '+esc(y.start_date)+' a '+esc(y.end_date)+' · Cierre exclusivamente administrativo.</p>'+
 '<div class="actionbar"><button type="button" class="mini" id="chooseyear">Seleccionar ejercicio</button><button type="button" class="mini" id="backyears">Volver</button>'+
 (admin&&allow&&y.status==='abierto'&&d.periods.every(x=>x.status==='bloqueado')?'<button type="button" class="mini danger" id="closeyear">Cerrar administrativamente</button>':'')+'</div>'+
 table(['Periodo','Inicio','Fin','Estado','Acción'],d.periods.map(x=>[x.ordinal,esc(x.start_date),esc(x.end_date),esc(x.status),actions(x)]))+
 '<h3>Historial de cambios</h3>'+table(['Acción','Periodo','Motivo','Usuario','Fecha UTC'],d.events.map(x=>[esc(x.action),x.period_id||'—',esc(x.reason),x.user_id,esc(x.created)])),null);
 $('save').classList.add('hidden');$('backyears').onclick=()=>accountingYears(base);
 $('chooseyear').onclick=()=>modal('Seleccionar ejercicio','<p>Se guardará '+esc(y.label)+' como ejercicio de trabajo para este usuario y empresa.</p>',()=>api(path+'/select','PUT',{}));
 $('fields').querySelectorAll('[data-period]').forEach(b=>b.onclick=()=>{const x=d.periods.find(v=>v.id===Number(b.dataset.period)),status=x.status==='abierto'?'bloqueado':'abierto';modal(status==='bloqueado'?'Bloquear periodo':'Desbloquear periodo','<p>'+esc(x.start_date)+' a '+esc(x.end_date)+'</p>'+field('reason','Motivo','text',true,'maxlength="300"'),f=>api(path+'/periods/'+x.id,'PUT',{status,reason:f.reason,revision:x.revision,year_revision:y.revision}))});
 if($('closeyear'))$('closeyear').onclick=()=>modal('Cierre administrativo irreversible','<p class="notice">No se podrá reabrir el ejercicio en esta versión. No equivale al cierre contable legal.</p>'+field('reason','Motivo','text',true,'maxlength="300"')+'<label><input type="checkbox" name="confirm" required> Confirmo el cierre administrativo irreversible</label>',f=>api(path+'/close','POST',{revision:y.revision,reason:f.reason,confirm:f.confirm==='on'}));
}catch(e){toast(e.message)}}

async function journalList(base,year,offset=0){try{
 if(!year){toast('Selecciona antes un ejercicio de trabajo');return}
 const [d,ys]=await Promise.all([api(base+'/accounting/journal?year_id='+year+'&offset='+offset),api(base+'/accounting/years')]);if(base!==p())return;
 const y=ys.years.find(x=>x.id===year),allow=access('contabilidad',true);
 modal('Libro diario · '+y.label,'<p class="notice">Asientos manuales. La numeración se asigna al contabilizar; orden de consulta por fecha contable.</p>'+
 (allow&&y.status==='abierto'?'<button type="button" class="mini" id="journalnew">Nuevo asiento</button>':'')+
 table(['N.º','Fecha','Concepto','Referencia','Estado','Debe','Acción'],d.entries.map(x=>[x.number??'—',esc(x.entry_date),esc(x.description),esc(x.reference),esc(x.status),x.debit_total===null?'—':eur(x.debit_total),'<button type="button" class="mini" data-journal="'+x.id+'">Ver asiento</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="journalprev" '+(!offset?'disabled':'')+'>Anterior</button><span>'+esc(d.total?String(offset+1)+'–'+Math.min(offset+100,d.total)+' de '+d.total:'Sin asientos')+'</span><button type="button" class="mini" id="journalnext" '+(offset+100>=d.total?'disabled':'')+'>Siguiente</button></div>',null);
 $('save').classList.add('hidden');
 if($('journalnew'))$('journalnew').onclick=()=>journalEditor(base,y,null);
 $('journalprev').onclick=()=>journalList(base,year,Math.max(0,offset-100));$('journalnext').onclick=()=>journalList(base,year,offset+100);
 $('fields').querySelectorAll('[data-journal]').forEach(b=>b.onclick=()=>journalDetail(base,y,Number(b.dataset.journal)));
}catch(e){toast(e.message)}}
async function journalEditor(base,y,x,copy=false){try{
 const opts=await api(base+'/accounting/journal/options');if(base!==p())return;
 if(!opts.accounts.length){toast('Carga o crea primero las cuentas contables');return}
 const key=vfIssueKey(),path=base+'/accounting/journal',editing=x&&!copy;
 const today=new Date().toISOString().slice(0,10),initial=x?x.entry_date:today<y.start_date?y.start_date:today>y.end_date?y.end_date:today;
 const cents=v=>{if(!v)return 0;if(!/^\d{1,10}(\.\d{1,2})?$/.test(v))throw Error('Importe inválido');const [a,b='']=v.split('.');return Number(a)*100+Number(b.padEnd(2,'0'))};
 modal(editing?'Editar asiento provisional':copy?'Duplicar asiento':'Nuevo asiento',recordSection('Cabecera del asiento',field('date','Fecha contable','date',true,'min="'+y.start_date+'" max="'+y.end_date+'"')+field('description','Concepto','text',true,'maxlength="250"')+field('reference','Referencia documental','text',false,'maxlength="150"')+
 select('center_id','Centro de trabajo',[['','Sin centro'],...opts.centers.map(c=>[c.id,c.code+' · '+c.name])]))+
 '<div class="sectionhead"><h3>Partidas contables</h3><button type="button" class="mini" id="journaladd">Añadir partida</button></div><p class="notice">Importes en euros; una sola columna por partida. El cuadre mostrado es orientativo: guardar no contabiliza.</p><div id="journalrows"></div><div class="financial-preview" id="journaltotals" role="status" aria-live="polite"></div>',f=>{
   const lines=[...$('journalrows').querySelectorAll('[data-jrow]')].map(el=>{
     const get=k=>el.querySelector('[data-jfield="'+k+'"]').value;
     return {account_id:Number(get('account')),concept:get('concept'),debit:cents(get('debit')),credit:cents(get('credit'))}
   });
   const data={date:f.date,description:f.description,reference:f.reference,center_id:f.center_id?Number(f.center_id):null,lines};
   if(base!==p())throw Error('La empresa activa ha cambiado');
   return api(path+(editing?'/'+x.id:''),editing?'PUT':'POST',editing?{...data,revision:x.revision}:{...data,request_key:key});
 },'record');
 // select helper marks all selects required; center is deliberately optional.
 $('f_center_id').required=false;
 prefill({date:initial,description:x?.description||'',reference:x?.reference||'',center_id:x?.center_id||''});
 function totals(){
  let d=0,h=0,invalid=false,incomplete=false;
  const rows=[...$('journalrows').children];
  rows.forEach((row,i)=>{
   row.querySelector('.journal-index').textContent='Partida '+(i+1);
   const debit=row.querySelector('[data-jfield="debit"]'),credit=row.querySelector('[data-jfield="credit"]');
   try{
    if(!debit.checkValidity()||!credit.checkValidity())throw Error('Importe inválido');
    const a=cents(debit.value),b=cents(credit.value);d+=a;h+=b;
    if(!row.querySelector('[data-jfield="account"]').value||(!a&&!b)||(a&&b))incomplete=true;
   }catch(e){invalid=true}
   row.querySelector('[data-remove]').disabled=rows.length<=2;
  });
  const result=$('journaltotals'),balanced=!invalid&&!incomplete&&d>0&&d===h;
  result.dataset.state=invalid||incomplete?'incomplete':balanced?'balanced':'difference';
  const label=invalid?'Importes inválidos':incomplete?'Partidas pendientes o incorrectas':balanced?'Cuadre aritmético correcto':'Asiento descuadrado';
  result.innerHTML='<div class="financial-status">'+label+'</div><div class="financial-metrics">'+[['Debe',d],['Haber',h],['Diferencia',d-h]].map(([k,v])=>'<div><span>'+k+'</span><strong>'+ (invalid?'—':esc(eur(v)))+'</strong></div>').join('')+'</div>';
 }
 function add(l={}){if($('journalrows').children.length>=100){toast('Máximo 100 partidas');return}
   const el=document.createElement('div');el.className='journal-row recordgrid';el.setAttribute('data-jrow','1');
   el.innerHTML='<div class="journal-index"></div><div class="field"><label>Cuenta</label><select data-jfield="account" required aria-label="Cuenta"><option value="">Selecciona cuenta</option>'+opts.accounts.map(a=>'<option value="'+a.id+'">'+esc(a.code+' · '+a.name)+'</option>').join('')+'</select></div><div class="field"><label>Concepto partida</label><input data-jfield="concept" maxlength="250" aria-label="Concepto partida"></div><div class="field"><label>Debe (€)</label><input data-jfield="debit" type="number" step="0.01" min="0" aria-label="Debe"></div><div class="field"><label>Haber (€)</label><input data-jfield="credit" type="number" step="0.01" min="0" aria-label="Haber"></div><button type="button" class="mini danger" data-remove>Quitar partida</button>';
   for(const [k,v] of Object.entries({account:l.account_id||'',concept:l.concept||'',debit:l.debit?(l.debit/100).toFixed(2):'',credit:l.credit?(l.credit/100).toFixed(2):''}))el.querySelector('[data-jfield="'+k+'"]').value=v;
   el.querySelector('[data-remove]').onclick=()=>{if($('journalrows').children.length<=2)return;el.remove();totals()};el.oninput=totals;el.onchange=totals;$('journalrows').append(el);totals();
 }
 (x?.lines||[{},{}]).forEach(add);$('journaladd').onclick=()=>add();
}catch(e){toast(e.message)}}
async function journalDetail(base,y,id){try{
 const path=base+'/accounting/journal/'+id,[x,opts]=await Promise.all([api(path),api(base+'/accounting/journal/options')]);if(base!==p())return;
 const allow=access('contabilidad',true),draft=x.status==='borrador',open=y.status==='abierto';
 modal('Asiento '+(x.number||'provisional')+' · '+x.description,'<p class="notice">'+esc(x.entry_date)+' · '+esc(x.status)+' · '+esc(x.reference)+'</p>'+
 table(['Cuenta','Concepto','Debe','Haber'],x.lines.map(l=>[esc(l.account_code||opts.accounts.find(a=>a.id===l.account_id)?.code||String(l.account_id)),esc(l.concept),eur(l.debit),eur(l.credit)]))+
 '<p><b>Debe '+eur(x.debit_total)+' · Haber '+eur(x.credit_total)+'</b></p>'+(x.posted_hash?'<p style="overflow-wrap:anywhere">Huella: '+esc(x.posted_hash)+'</p>':'')+
 '<div class="actionbar"><button type="button" class="mini" id="journalback">Volver al diario</button>'+
 (x.adjustments?.length?x.adjustments.map(a=>'<button type="button" class="mini" data-jadjustment="'+a.id+'">Ajuste '+esc(a.code)+'</button>').join(''):'')+(x.assets?.length?x.assets.map(a=>'<button type="button" class="mini" data-jasset="'+a.id+'">Activo '+esc(a.code)+'</button>').join(''):'')+(x.external_document_id?'<button type="button" class="mini" id="journalextdoc">Factura externa vinculada</button>':'')+(x.payment&&access('tesoreria')?'<button type="button" class="mini" id="journalpayment">Pago vinculado</button>':'')+(x.receipt&&access('tesoreria')?'<button type="button" class="mini" id="journalreceipt">Cobro vinculado</button>':'')+(allow&&open&&!x.external_document_id&&!x.receipt_managed?'<button type="button" class="mini" id="journalcopy">Duplicar</button>':'')+
 (allow&&open&&draft?'<button type="button" class="mini" id="journaledit">Editar asiento</button><button type="button" class="primary" id="journalpost">Contabilizar</button><button type="button" class="mini danger" id="journaldiscard">Descartar borrador</button>':'')+
 (allow&&x.status==='contabilizado'&&!x.reversed&&!x.source_id&&!x.assets?.length&&!x.adjustments?.length&&!x.closing&&!x.receipt_managed?'<button type="button" class="mini" id="journalreverse">Contraasiento</button>':'')+'</div>',null);
 $('save').classList.add('hidden');$('journalback').onclick=()=>journalList(base,y.id);
 $('fields').querySelectorAll('[data-jadjustment]').forEach(b=>b.onclick=()=>adjustmentDetail(base,Number(b.dataset.jadjustment)));
 $('fields').querySelectorAll('[data-jasset]').forEach(b=>b.onclick=()=>assetDetail(base,Number(b.dataset.jasset)));
 if($('journalextdoc'))$('journalextdoc').onclick=()=>externalDocDetail(base,x.external_document_id);
 if($('journalpayment'))$('journalpayment').onclick=async()=>{try{const o=await api(base+'/treasury/options');if(base===p())paymentDetail(base,o,{},x.payment.id)}catch(e){toast(e.message)}};
 if($('journalreceipt'))$('journalreceipt').onclick=async()=>{try{const o=await api(base+'/treasury/options');if(base===p())receiptDetail(base,o,{},x.receipt.id)}catch(e){toast(e.message)}};
 if($('journalcopy'))$('journalcopy').onclick=()=>journalEditor(base,y,x,true);
 if($('journaledit'))$('journaledit').onclick=()=>journalEditor(base,y,x);
 if($('journalpost'))$('journalpost').onclick=()=>{const key=vfIssueKey();modal('Contabilizar asiento','<p class="notice">La contabilización es irreversible. El asiento recibirá un número definitivo. Solo podrá corregirse mediante contraasiento.</p>',()=>api(path+'/post','POST',{revision:x.revision,request_key:key}))};
 if($('journaldiscard'))$('journaldiscard').onclick=()=>modal('Descartar asiento provisional','<p>El borrador se conservará en el historial sin consumir numeración.</p>'+field('reason','Motivo','text',true,'maxlength="300"'),f=>api(path+'/discard','POST',{revision:x.revision,reason:f.reason}));
 if($('journalreverse'))$('journalreverse').onclick=()=>{const key=vfIssueKey();modal('Contraasiento íntegro',field('date','Fecha contable','date',true,'min="'+x.entry_date+'"')+field('reason','Motivo','text',true,'maxlength="200"'),f=>api(path+'/reverse','POST',{...f,request_key:key}));prefill({date:x.entry_date})};
}catch(e){toast(e.message)}}

function ledgerBalance(v){return eur(Math.abs(v))+(v>0?' D':v<0?' H':'')}
function ledgerQuery(year,f,offset){const q=new URLSearchParams({year_id:year,start:f.start,end:f.end});if(f.center!=='')q.set('center_id',f.center);if(f.as_of!==undefined)q.set('as_of',f.as_of);if(offset!==undefined){q.set('offset',offset);q.set('include_children',String(f.children))}return '?'+q.toString()}
async function ledgerHome(base,year,previous=null){try{
 if(!year){toast('Selecciona antes un ejercicio de trabajo');return}
 const [ys,o]=await Promise.all([api(base+'/accounting/years'),api(base+'/accounting/ledger/options')]);if(base!==p())return;
 const y=ys.years.find(x=>x.id===year),f=previous||{start:y.start_date,end:y.end_date,center:'',account:'',children:false};
 const d=await api(base+'/accounting/ledger'+ledgerQuery(year,f));if(base!==p())return;
 const centerOptions=[['','Todos los centros'],['0','Sin centro'],...o.centers.map(c=>[c.id,c.code+' · '+c.name+(c.active?'':' (inactivo)')])];
 const accountOptions=[['','Selecciona una cuenta'],...o.accounts.map(a=>[a.id,a.code+' · '+a.name+(a.active?'':' (inactiva)')])];
 modal('Libro mayor · '+y.label,'<p class="notice">Solo asientos contabilizados. El saldo inicial incluye movimientos del ejercicio anteriores al intervalo, no ejercicios anteriores. D = deudor, H = acreedor.</p>'+
 '<div class="recordgrid">'+field('start','Desde','date',true,'min="'+y.start_date+'" max="'+y.end_date+'"')+field('end','Hasta','date',true,'min="'+y.start_date+'" max="'+y.end_date+'"')+select('center','Centro',centerOptions)+select('account','Cuenta o subcuenta',accountOptions)+'</div><label><input id="ledgerchildren" type="checkbox"> Incluir subcuentas de la cuenta principal</label>'+
 '<div class="actionbar"><button type="button" class="mini" id="ledgerfilter">Actualizar resumen</button><button type="button" class="primary" id="ledgerdetail">Consultar extracto</button></div>'+
 '<h3>Resumen por cuentas exactas</h3><p class="notice">Corte de contabilización: '+d.as_of+' · Debe '+eur(d.totals.debit)+' · Haber '+eur(d.totals.credit)+'</p>'+
 table(['Cuenta','Denominación','Saldo inicial','Debe','Haber','Saldo final','Acción'],d.accounts.map(a=>[esc(a.code),esc(a.name),ledgerBalance(a.opening_balance),eur(a.debit),eur(a.credit),ledgerBalance(a.closing_balance),'<button type="button" class="mini" data-ledger="'+a.id+'">Ver mayor</button>'])),null);
 $('save').classList.add('hidden');prefill({start:f.start,end:f.end,center:f.center,account:f.account});$('ledgerchildren').checked=f.children;
 function current(){return {start:$('f_start').value,end:$('f_end').value,center:$('f_center').value,account:$('f_account').value,children:$('ledgerchildren').checked}}
 $('ledgerfilter').onclick=()=>ledgerHome(base,year,current());
 $('ledgerdetail').onclick=()=>{const v=current();if(!v.account){toast('Selecciona una cuenta');return}ledgerDetail(base,y,v,0)};
 $('fields').querySelectorAll('[data-ledger]').forEach(b=>b.onclick=()=>ledgerDetail(base,y,{...f,account:b.dataset.ledger,children:false,as_of:d.as_of},0));
}catch(e){toast(e.message)}}
async function ledgerDetail(base,y,f,offset=0){try{
 const d=await api(base+'/accounting/ledger/'+Number(f.account)+ledgerQuery(y.id,f,offset));if(base!==p())return;
 const frozen={...f,as_of:d.as_of},t=d.totals;
 modal('Mayor · '+d.account.code+' · '+d.account.name,'<p class="notice">'+esc(d.start)+' a '+esc(d.end)+' · '+(d.include_children?'Cuenta y subcuentas':'Cuenta exacta')+' · Corte n.º '+d.as_of+(d.latest_number>d.as_of?' (hay nuevos asientos)':'')+'</p>'+
 '<div class="cards">'+[['Saldo inicial',ledgerBalance(t.opening_balance)],['Debe',eur(t.debit)],['Haber',eur(t.credit)],['Saldo final',ledgerBalance(t.closing_balance)]].map(x=>'<div class="card kpi"><span>'+x[0]+'</span><strong>'+esc(x[1])+'</strong></div>').join('')+'</div>'+
 '<h3>Movimientos contabilizados</h3>'+
 table(['Fecha','Asiento','Cuenta','Concepto / referencia','Centro','Debe','Haber','Saldo'],d.movements.map(x=>[esc(x.entry_date),'<button type="button" class="mini" data-ledger-entry="'+x.entry_id+'">Asiento '+x.number+'</button>',esc(x.account_code),esc(x.concept||x.description)+'<br><small>'+esc(x.reference)+'</small>',esc(x.center_code||'—'),eur(x.debit),eur(x.credit),ledgerBalance(x.balance)]))+
 '<div class="actionbar"><button type="button" class="mini" id="ledgerprev" '+(!offset?'disabled':'')+'>Anterior</button><span>'+esc(t.movement_count?String(offset+1)+'–'+Math.min(offset+d.limit,t.movement_count)+' de '+t.movement_count:'Sin movimientos')+'</span><button type="button" class="mini" id="ledgernext" '+(offset+d.limit>=t.movement_count?'disabled':'')+'>Siguiente</button></div>'+
 '<h3>Auxiliar por centro</h3>'+table(['Centro','Saldo inicial','Debe','Haber','Saldo final'],d.centers.map(x=>[esc(x.code?x.code+' · '+x.name:'Sin centro'),ledgerBalance(x.opening_balance),eur(x.debit),eur(x.credit),ledgerBalance(x.closing_balance)]))+
 '<div class="actionbar"><button type="button" class="mini" id="ledgerback">Volver al resumen</button><button type="button" class="mini" id="ledgerrefresh">Actualizar extracto</button></div>',null);
 $('save').classList.add('hidden');$('ledgerprev').onclick=()=>ledgerDetail(base,y,frozen,Math.max(0,offset-d.limit));$('ledgernext').onclick=()=>ledgerDetail(base,y,frozen,offset+d.limit);
 $('ledgerback').onclick=()=>ledgerHome(base,y.id,frozen);$('ledgerrefresh').onclick=()=>{const fresh={...frozen};delete fresh.as_of;ledgerDetail(base,y,fresh,0)};
 $('fields').querySelectorAll('[data-ledger-entry]').forEach(b=>b.onclick=async()=>{await journalDetail(base,y,Number(b.dataset.ledgerEntry));if($('journalback')){$('journalback').textContent='Volver al mayor';$('journalback').onclick=()=>ledgerDetail(base,y,frozen,offset)}});
}catch(e){toast(e.message)}}

async function externalDocs(base){try{
 const d=await api(base+'/accounting/external-documents');if(base!==p())return;
 modal('Facturas externas · Contabilidad','<p class="notice">Registro contable de facturas reales emitidas o recibidas por otros medios. No emite facturas ni valida su autenticidad. No uses documentos de ensayo.</p>'+
 (access('contabilidad',true)?'<div class="actionbar"><button type="button" class="primary" id="extnew">Registrar factura externa</button><button type="button" class="mini" id="extmapping">Asignaciones contables</button></div>':'')+
 table(['Tipo','Documento','Fecha','Tercero','Estado','Acción'],d.map(x=>[esc(x.direction),esc(x.series+' '+x.number),esc(x.issued),esc(x.contact_name),x.entry_id?'Contabilizado':'Pendiente de aprobación','<button type="button" class="mini" data-extdoc="'+x.id+'">Ver documento</button>'])),null);
 $('save').classList.add('hidden');
 if($('extnew'))$('extnew').onclick=()=>externalEditor(base);
 if($('extmapping'))$('extmapping').onclick=()=>externalMappings(base);
 $('fields').querySelectorAll('[data-extdoc]').forEach(b=>b.onclick=()=>externalDocDetail(base,Number(b.dataset.extdoc)));
}catch(e){toast(e.message)}}
async function externalMappings(base){try{
 const o=await api(base+'/accounting/document-options');if(base!==p())return;
 const label=id=>o.accounts.find(a=>a.id===id)?.code||'Sin asignar';
 modal('Asignaciones contables','<p class="notice">Las subcuentas de terceros son individuales y permanentes. Las cuentas por artículo pueden actualizarse para nuevas operaciones.</p>'+
 '<h3>Clientes y proveedores</h3>'+table(['Tercero','Tipo','Cuenta','Acción'],o.contacts.map(t=>[esc(t.name),esc(t.kind),esc(label(t.account_id)),t.account_id?'Asignada':'<button type="button" class="mini" data-extcontact="'+t.id+'">Asignar</button>']))+
 '<h3>Artículos y servicios</h3>'+table(['Artículo','Ventas','Compras','Acción'],o.products.map(t=>[esc(t.sku+' · '+t.name),esc(label(t.sale_account_id)),esc(label(t.purchase_account_id)),'<button type="button" class="mini" data-extproduct="'+t.id+'">Configurar</button>']))+
 '<button type="button" class="mini" id="extmapback">Volver a facturas</button>',null);
 $('save').classList.add('hidden');$('extmapback').onclick=()=>externalDocs(base);
 const opts=(prefixes,sub=false)=>[['','Sin asignar'],...o.accounts.filter(a=>prefixes.some(p=>a.code.startsWith(p))&&(!sub||a.code.length>3)).map(a=>[a.id,a.code+' · '+a.name])];
 $('fields').querySelectorAll('[data-extcontact]').forEach(b=>b.onclick=()=>{const t=o.contacts.find(x=>x.id===Number(b.dataset.extcontact));
 modal('Asignar · '+t.name,select('account_id','Subcuenta existente',opts(t.kind==='cliente'?['430']:['400','410'],true))+'<button type="button" class="mini" id="extgenerate">Generar subcuenta automáticamente</button>',f=>api(base+'/accounting/contact-account/'+t.id,'PUT',{account_id:Number(f.account_id)}));
 $('extgenerate').onclick=()=>modal('Generar subcuenta individual','<p>Se creará una subcuenta permanente de ocho dígitos para '+esc(t.name)+'.</p>',()=>api(base+'/accounting/contact-account/'+t.id+'/generate','POST',{}));
 });
 $('fields').querySelectorAll('[data-extproduct]').forEach(b=>b.onclick=()=>{const t=o.products.find(x=>x.id===Number(b.dataset.extproduct));
 modal('Cuentas · '+t.name,select('sale_account_id','Cuenta de ventas',opts(['70']))+select('purchase_account_id','Cuenta de compras',opts(['60','62','2'])),f=>api(base+'/accounting/product-accounts/'+t.id,'PUT',{sale_account_id:f.sale_account_id?Number(f.sale_account_id):null,purchase_account_id:f.purchase_account_id?Number(f.purchase_account_id):null}));
 $('f_sale_account_id').required=$('f_purchase_account_id').required=false;prefill({sale_account_id:t.sale_account_id||'',purchase_account_id:t.purchase_account_id||''});
 });
}catch(e){toast(e.message)}}
function externalCents(v){if(v==='')return 0;if(!/^\d{1,10}(\.\d{1,2})?$/.test(v))throw Error('Importe inválido');const [a,b='']=v.split('.');return Number(a)*100+Number(b.padEnd(2,'0'))}
async function externalEditor(base){try{
 const o=await api(base+'/accounting/document-options');if(base!==p())return;
 const today=new Date().toISOString().slice(0,10),key=vfIssueKey();
 const amounts= (n,l,required=false)=>field(n,l,'number',required,'min="0" step="0.01"');
 const accOpts=prefixes=>[['','Seleccionar'],...o.accounts.filter(a=>prefixes.some(p=>a.code.startsWith(p))).map(a=>[a.id,a.code+' · '+a.name])];
 modal('Registrar factura externa',select('direction','Tipo',[['venta','Venta emitida externamente'],['compra','Compra recibida']])+select('contact_id','Tercero',[['','Seleccionar']])+field('series','Serie','text',false,'maxlength="60"')+field('number','Número externo','text',true,'maxlength="60"')+
 field('issued','Fecha de factura','date',true)+field('date','Fecha contable','date',true)+select('center_id','Centro',[['','Sin centro'],...o.centers.map(c=>[c.id,c.code+' · '+c.name])])+
 field('origin','ID preparación de venta o pedido recibido (opcional)','number',false,'min="1" step="1"')+'<p class="notice">El origen comercial debe coincidir con el tercero, centro e importes; no sustituye la factura real.</p><div id="extlines"></div><button type="button" class="mini" id="extadd">Añadir línea</button>'+
 '<div class="recordgrid">'+select('tax_account_id','Cuenta de '+o.region,[['','Sin cuota']])+amounts('withholding','Retención (€)')+select('withholding_account_id','Cuenta de retención',[['','Sin retención']])+amounts('surcharge','Recargo (€)')+select('surcharge_account_id','Cuenta de recargo',accOpts(['477']))+amounts('total','Líquido de la factura (€)',true)+'</div>'+
 '<p class="notice">Transcribe cuotas de la factura original. Solo facturas positivas en euros y compras con deducción íntegra.</p><label><input type="checkbox" name="external_confirmed" required> Confirmo que dispongo de una factura real externa y he revisado sus importes y tratamiento.</label><div class="actionbar"><button type="button" class="primary" id="extpreview">Revisar propuesta</button></div>',null);
 $('save').classList.add('hidden');prefill({issued:today,date:today});
 for(const n of ['center_id','tax_account_id','withholding_account_id','surcharge_account_id'])$('f_'+n).required=false;
 function fillSelect(el,options,value=''){el.innerHTML=options.map(([v,t])=>'<option value="'+esc(String(v))+'">'+esc(t)+'</option>').join('');el.value=String(value)}
 function sale(){return $('f_direction').value==='venta'}
 function direction(){fillSelect($('f_contact_id'),[['','Seleccionar'],...o.contacts.filter(t=>t.kind===(sale()?'cliente':'proveedor')&&t.account_id).map(t=>[t.id,t.name+' · '+t.tax_id])]);fillSelect($('f_tax_account_id'),accOpts([sale()?'477':'472']));fillSelect($('f_withholding_account_id'),accOpts([sale()?'473':'4751']));
 for(const row of $('extlines').children)fillSelect(row.querySelector('[data-extfield="account"]'),accOpts(sale()?['70']:['60','62','2']));}
 function add(){if($('extlines').children.length>=90)return;const row=document.createElement('div');row.className='recordgrid';row.innerHTML='<div class="field"><label>Artículo opcional</label><select data-extfield="product" aria-label="Artículo opcional"></select></div><div class="field"><label>Cuenta de ingreso o gasto</label><select data-extfield="account" required aria-label="Cuenta de ingreso o gasto"></select></div><div class="field"><label>Descripción</label><input data-extfield="description" required maxlength="250" aria-label="Descripción línea"></div><div class="field"><label>Importe bruto (€)</label><input data-extfield="gross" type="number" step="0.01" min="0" required aria-label="Bruto"></div><div class="field"><label>Descuento (€)</label><input data-extfield="discount" type="number" step="0.01" min="0" aria-label="Descuento"></div><div class="field"><label>Cuota tributaria (€)</label><input data-extfield="tax" type="number" step="0.01" min="0" required aria-label="Cuota"></div><button type="button" class="mini danger" data-extremove>Quitar línea</button>';
 const get=k=>row.querySelector('[data-extfield="'+k+'"]');fillSelect(get('product'),[['','Sin artículo'],...o.products.map(p=>[p.id,p.sku+' · '+p.name])]);fillSelect(get('account'),accOpts(sale()?['70']:['60','62','2']));
 get('product').onchange=()=>{const p=o.products.find(x=>x.id===Number(get('product').value));if(p){get('description').value=p.name;get('account').value=String((sale()?p.sale_account_id:p.purchase_account_id)||'')}};get('tax').value='0';row.querySelector('[data-extremove]').onclick=()=>{if($('extlines').children.length>1)row.remove()};$('extlines').append(row)}
 $('f_direction').onchange=direction;$('extadd').onclick=add;add();direction();
 $('extpreview').onclick=async()=>{if(!$('form').reportValidity())return;try{
 const f=Object.fromEntries(new FormData($('form'))),num=v=>v?Number(v):null;
 const lines=[...$('extlines').children].map(row=>{const get=k=>row.querySelector('[data-extfield="'+k+'"]').value,gross=externalCents(get('gross')),discount=externalCents(get('discount'));return {product_id:num(get('product')),account_id:num(get('account')),description:get('description'),gross,discount,base:gross-discount,tax_amount:externalCents(get('tax'))}});
 const data={direction:f.direction,source:'externa_manual',external_confirmed:f.external_confirmed==='on',contact_id:num(f.contact_id),series:f.series,number:f.number,issued:f.issued,date:f.date,center_id:num(f.center_id),tax:o.region,tax_account_id:num(f.tax_account_id),withholding:externalCents(f.withholding),withholding_account_id:num(f.withholding_account_id),surcharge:externalCents(f.surcharge),surcharge_account_id:num(f.surcharge_account_id),total:externalCents(f.total),lines};
 if(f.origin)data[sale()?'preparation_id':'purchase_order_id']=num(f.origin);
 const v=await api(base+'/accounting/external-documents/preview','POST',data);if(base!==p()||$('extpreview')===null)return;
 modal('Revisar propuesta documental',externalProposal(v.document,o)+'<p class="notice">Guardar registra el documento como pendiente. No contabiliza ni emite factura.</p>',()=>api(base+'/accounting/external-documents','POST',{...data,preview_hash:v.preview_hash,request_key:key}));
 }catch(e){toast(e.message)}};
}catch(e){toast(e.message)}}
function externalProposal(d,o){return '<p>'+esc(d.direction+' · '+d.series+' '+d.number)+' · '+esc(d.issued)+'</p><p>Base '+eur(d.base)+' · '+esc(d.tax)+' '+eur(d.tax_amount)+' · Retención '+eur(d.withholding)+' · Recargo '+eur(d.surcharge)+' · Líquido '+eur(d.total)+'</p>'+
 table(['Cuenta','Concepto','Debe','Haber'],d.journal.lines.map(l=>[esc(o.accounts.find(a=>a.id===l.account_id)?.code||String(l.account_id)),esc(l.concept),eur(l.debit),eur(l.credit)]))+
 (d.commercial_origin?'<p>Origen: '+esc(d.commercial_origin.kind)+' #'+d.commercial_origin.id+'</p>':'')+'<p class="notice">'+esc(d.warnings.join(' '))+'</p>'}
async function externalDocDetail(base,id){try{
 const path=base+'/accounting/external-documents/'+id,[x,o,ys]=await Promise.all([api(path),api(base+'/accounting/document-options'),api(base+'/accounting/years')]);if(base!==p())return;
 modal('Factura externa · '+x.document.number,externalProposal(x.document,o)+'<p style="overflow-wrap:anywhere">Huella: '+esc(x.data_hash)+'</p><div class="actionbar"><button type="button" class="mini" id="extback">Volver a facturas</button>'+
 (x.posting?'<button type="button" class="mini" id="extjournal">Ver asiento vinculado</button>':access('contabilidad',true)?'<button type="button" class="primary" id="extpost">Aprobar y contabilizar</button>':'')+'</div>',null);
 $('save').classList.add('hidden');$('extback').onclick=()=>externalDocs(base);
 if($('extjournal'))$('extjournal').onclick=()=>journalDetail(base,ys.years.find(y=>y.id===x.document.journal.year_id),x.posting.entry_id);
 if($('extpost'))$('extpost').onclick=()=>{const key=vfIssueKey();modal('Aprobación contable definitiva','<p class="notice">Confirma haber comprobado el documento real, el devengo, las cuentas, los impuestos y el periodo. No se realizará emisión fiscal.</p><label><input type="checkbox" name="confirm" required> Confirmo la contabilización</label>',f=>api(path+'/post','POST',{confirm:f.confirm==='on',data_hash:x.data_hash,request_key:key}))};
}catch(e){toast(e.message)}}

async function taxBooks(base,f=null){const generation=++modalGeneration;try{
 const today=new Date().toISOString().slice(0,10),year=today.slice(0,4);f=f||{start:year+'-01-01',end:year+'-12-31'};
 const query='?'+new URLSearchParams(f),d=await api(base+'/accounting/tax-books'+query);if(base!==p()||generation!==modalGeneration)return;
 const issueLabels={contraasiento_sin_rectificacion_fiscal:'Contraasiento sin rectificación fiscal',movimiento_fiscal_no_conciliado:'Movimiento fiscal no conciliado'};
 modal('Libros fiscales · IVA e IGIC','<p class="notice">Registro interno, no oficial. No permite presentar modelos 303/420. El periodo fiscal es independiente del ejercicio contable.</p><div class="recordgrid">'+field('start','Desde','date')+field('end','Hasta','date')+'</div><div class="actionbar"><button type="button" class="mini" id="taxfilter">Actualizar periodo</button><button type="button" class="mini" id="taxexport">Exportar CSV interno</button></div>'+
 Object.entries(d.by_tax).map(([k,t])=>'<h3>'+esc(k)+' · Resumen indicativo</h3><div class="cards">'+[['Repercutido',t.output],['Soportado',t.input],['Deducible declarado',t.deductible],['Recargo',t.surcharge],['Diferencia indicativa',t.indicative_net]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(v)+'</strong></div>').join('')+'</div><p>Retenciones de ventas: '+eur(t.withholding_sales)+' · Retenciones de compras: '+eur(t.withholding_purchases)+'</p>').join('')+
 '<h3>Facturas expedidas</h3>'+taxTable(d.registers.filter(x=>x.direction==='venta'))+
 '<h3>Facturas recibidas</h3>'+taxTable(d.registers.filter(x=>x.direction==='compra'))+
 '<h3>Desglose por tipo</h3>'+table(['Impuesto','Operación','Tratamiento','Tipo %','Recargo %','Base','Cuota','Deducible','Recargo'],d.groups.map(x=>[esc(x.tax),esc(x.direction),esc(x.treatment),x.rate_bp/100,x.surcharge_rate_bp/100,eur(x.base),eur(x.tax_amount),eur(x.deductible),eur(x.surcharge)]))+
 '<h3>Pendientes de revisión · '+d.pending.length+'</h3>'+table(['Documento','Estado','Fecha contable','Acción'],d.pending.map(x=>[esc(x.document),esc(x.status.replaceAll('_',' ')),esc(x.accounting_date||'—'),'<button type="button" class="mini" data-taxpending="'+x.id+'" data-taxstatus="'+esc(x.status)+'">'+(x.status==='pendiente_clasificacion'?'Clasificar':'Ver documento')+'</button>']))+
 '<h3>Conciliación contable · '+d.issues.length+' incidencias</h3>'+table(['Concepto','Contabilidad','Documentos'],[['472 · Soportado',eur(d.reconciliation.input),eur(d.reconciliation.expected_input)],['477 · Repercutido y recargo',eur(d.reconciliation.output),eur(d.reconciliation.expected_output)]])+
 table(['Incidencia','Asiento','Diferencia soportada','Diferencia repercutida'],d.issues.map(x=>[esc(issueLabels[x.type]||x.type),x.entry_id,eur(x.input_difference||0),eur(x.output_difference||0)]))+
 d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');prefill(f);
 $('taxfilter').onclick=()=>taxBooks(base,{start:$('f_start').value,end:$('f_end').value});
 $('taxexport').onclick=async()=>{try{const r=await fetch('/api'+base+'/accounting/tax-books/export'+query,{cache:'no-store'});if(!r.ok)throw Error('No se pudo exportar');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-registro-interno-NO-OFICIAL.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 $('fields').querySelectorAll('[data-taxdoc]').forEach(b=>b.onclick=()=>taxReview(base,Number(b.dataset.taxdoc),f));
 $('fields').querySelectorAll('[data-taxpending]').forEach(b=>b.onclick=()=>b.dataset.taxstatus==='pendiente_clasificacion'?taxReview(base,Number(b.dataset.taxpending),f):externalDocDetail(base,Number(b.dataset.taxpending)));
}catch(e){toast(e.message)}}
function taxTable(a){return table(['Documento','Tercero / NIF','Fecha fiscal','Base','Cuota','Total','Acción'],a.map(x=>[esc(x.series+' '+x.number),esc(x.contact_name)+'<br>'+esc(x.direction==='venta'?x.recipient_nif:x.issuer_nif),esc(x.fiscal_date),eur(x.base),eur(x.tax_amount),eur(x.total),'<button type="button" class="mini" data-taxdoc="'+x.id+'">Ver revisión</button>']))}
async function taxReview(base,id,f){try{
 const path=base+'/accounting/tax-books/documents/'+id,[x,o]=await Promise.all([api(path),api(base+'/accounting/document-options')]);if(base!==p())return;
 const d=x.document,old=x.history[0],sale=d.direction==='venta',allow=access('contabilidad',true),key=vfIssueKey(),treatments=[['sujeta','Sujeta con cuota'],['tipo_cero','Tipo cero'],['exenta','Exenta'],['no_sujeta','No sujeta']];
 let html='<p class="notice">'+esc(d.series+' '+d.number)+' · '+esc(d.tax)+' · Fecha factura '+esc(d.issued)+' · Asiento '+x.entry_id+'. No certifica el tratamiento tributario.</p>'+
 field('contact_name','Nombre fiscal del tercero','text',true,'maxlength="180"')+field('operation_date','Fecha de operación','date')+(!sale?field('received_date','Fecha de recepción','date'):'')+field('fiscal_date','Fecha fiscal / deducción','date')+
 '<h3>Clasificación por línea</h3>';
 d.lines.forEach((l,i)=>{html+='<p><b>'+esc(l.description)+'</b> · Base '+eur(l.base)+' · Cuota '+eur(l.tax_amount)+'</p><div class="recordgrid">'+select('treatment'+i,'Tratamiento',treatments)+field('rate'+i,'Tipo %','number',true,'min="0" max="100" step="0.01"')+field('line_reason'+i,'Justificación','text',false,'maxlength="250"')+(d.surcharge?field('sr'+i,'Recargo %','number',true,'min="0" max="100" step="0.01"')+field('sa'+i,'Cuota recargo €','number',true,'min="0" step="0.01"'):'')+'</div>'});
 html+=field('reason','Motivo de revisión','text',!!old,'maxlength="300"')+'<p class="notice">Compras: deducción íntegra declarada, sin prorrata. Confirma los datos del documento original.</p>'+
 (allow?'<label><input type="checkbox" name="confirm" required> Confirmo clasificación y fechas</label>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Fecha fiscal','Motivo','Fecha registro'],x.history.map(a=>[a.revision,esc(a.fiscal_date),esc(a.reason),esc(a.created)]))+'<button type="button" class="mini" id="taxback">Volver a libros fiscales</button>';
 modal('Revisión fiscal · '+d.number,html,allow?v=>{
 const lines=d.lines.map((l,i)=>({treatment:v['treatment'+i],rate_bp:externalCents(v['rate'+i]),reason:v['line_reason'+i],surcharge_rate_bp:externalCents(v['sr'+i]||''),surcharge_amount:externalCents(v['sa'+i]||'')}));
 return api(path,'POST',{request_key:key,revision:old?.revision||0,document_hash:x.document_hash,confirm:v.confirm==='on',contact_name:v.contact_name,operation_date:v.operation_date,received_date:v.received_date||null,fiscal_date:v.fiscal_date,reason:v.reason,lines});
 }:null);
 prefill({contact_name:old?.contact_name||o.contacts.find(t=>t.id===d.contact_id)?.name||'',operation_date:old?.operation_date||d.issued,received_date:old?.received_date||d.issued,fiscal_date:old?.fiscal_date||d.issued,reason:''});
 d.lines.forEach((l,i)=>{const a=old?.lines[i];prefill({['treatment'+i]:a?.treatment||'sujeta',['rate'+i]:a?a.rate_bp/100:'',['line_reason'+i]:a?.reason||'',['sr'+i]:a?a.surcharge_rate_bp/100:0,['sa'+i]:a?a.surcharge_amount/100:0})});
 if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
 $('taxback').onclick=()=>taxBooks(base,f);
}catch(e){toast(e.message)}}

async function assetsHome(base){try{
 const d=await api(base+'/accounting/assets');if(base!==p())return;
 const active=d.filter(a=>!a.retired);
 modal('Inventario de inmovilizado','<p class="notice">Método lineal por días. Cada ficha corresponde a una partida de adquisición contabilizada.</p>'+
 '<div class="cards">'+[['Activos vigentes',active.length],['Coste vigente',eur(active.reduce((s,a)=>s+a.cost,0))],['Valor neto vigente',eur(active.reduce((s,a)=>s+a.cost-a.accumulated,0))]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+esc(String(v))+'</strong></div>').join('')+'</div>'+
 (access('contabilidad',true)?'<button type="button" class="primary" id="assetnew">Alta de activo</button>':'')+
 table(['Código','Denominación','Coste','Amortizado','Valor neto','Estado','Acción'],d.map(a=>[esc(a.code),esc(a.name),eur(a.cost),eur(a.accumulated),eur(a.retired?0:a.cost-a.accumulated),a.retired?'Baja':'Vigente','<button type="button" class="mini" data-asset="'+a.id+'">Ver activo</button>'])),null);
 $('save').classList.add('hidden');if($('assetnew'))$('assetnew').onclick=()=>assetNew(base);
 $('fields').querySelectorAll('[data-asset]').forEach(b=>b.onclick=()=>assetDetail(base,Number(b.dataset.asset)));
}catch(e){toast(e.message)}}
async function assetNew(base){try{
 const o=await api(base+'/accounting/assets/options');if(base!==p())return;
 if(!o.acquisitions.length){toast('No existen partidas de adquisición amortizables disponibles');return}
 const key=vfIssueKey();
 modal('Alta de activo',select('acquisition_line_id','Partida de adquisición',o.acquisitions.map(l=>[l.id,l.entry_date+' · Asiento '+l.number+' · '+l.account_code+' · '+eur(l.debit)]))+
 '<p class="notice" id="assetcost"></p>'+field('code','Código de inventario','text',true,'maxlength="50"')+field('name','Denominación','text',true,'maxlength="180"')+field('in_service','Puesta en servicio','date')+
 field('residual','Valor residual (€)','number',true,'min="0" step="0.01"')+field('life_months','Vida útil contable (meses)','number',true,'min="1" max="600" step="1"')+field('fiscal_months','Vida útil fiscal estimada (opcional, meses)','number',false,'min="1" max="600" step="1"')+
 select('accumulated_account_id','Amortización acumulada',[])+select('expense_account_id','Gasto de amortización',[])+select('loss_account_id','Pérdida por baja',[])+
 '<label><input type="checkbox" name="confirm" required> Confirmo que la partida corresponde a un único activo y no tiene amortización previa.</label><p class="notice">La ficha no vuelve a contabilizar la adquisición. La configuración es inmutable en esta versión.</p>',f=>api(base+'/accounting/assets','POST',{request_key:key,confirm:f.confirm==='on',acquisition_line_id:Number(f.acquisition_line_id),code:f.code,name:f.name,in_service:f.in_service,residual:externalCents(f.residual),life_months:Number(f.life_months),fiscal_months:f.fiscal_months?Number(f.fiscal_months):null,accumulated_account_id:Number(f.accumulated_account_id),expense_account_id:Number(f.expense_account_id),loss_account_id:Number(f.loss_account_id)}));
 function update(){const l=o.acquisitions.find(x=>x.id===Number($('f_acquisition_line_id').value)),prefixes={20:['280','680','670'],21:['281','681','671'],22:['282','682','672']}[l.account_code.slice(0,2)];
 $('assetcost').textContent='Coste de adquisición: '+eur(l.debit)+' · Centro heredado '+(l.center_id||'sin centro');$('f_in_service').min=l.entry_date;$('f_in_service').value=l.entry_date;
 ['accumulated_account_id','expense_account_id','loss_account_id'].forEach((n,i)=>{$('f_'+n).innerHTML=o.accounts.filter(a=>a.code.startsWith(prefixes[i])).map(a=>'<option value="'+a.id+'">'+esc(a.code+' · '+a.name)+'</option>').join('')})}
 $('f_acquisition_line_id').onchange=update;update();prefill({residual:'0',life_months:'60'});
}catch(e){toast(e.message)}}
async function assetDetail(base,id){try{
 const path=base+'/accounting/assets/'+id,[x,ys,o]=await Promise.all([api(path),api(base+'/accounting/years'),api(base+'/accounting/assets/options')]);if(base!==p())return;
 const a=x.asset,allow=access('contabilidad',true);
 modal('Activo · '+a.code+' · '+a.name,'<div class="cards">'+[['Coste',a.cost],['Amortización acumulada',x.accumulated],['Valor neto',x.net_value],['Residual',a.residual]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(v)+'</strong></div>').join('')+'</div>'+
 '<p>'+esc(a.acquired)+' · En servicio '+esc(a.in_service)+' · '+a.life_months+' meses · '+(x.retired?'Baja':'Vigente')+'</p>'+
 '<div class="actionbar"><button type="button" class="mini" id="assetback">Volver a inventario</button><button type="button" class="mini" id="assetacquisition">Asiento de adquisición</button>'+(x.external_document_id?'<button type="button" class="mini" id="assetinvoice">Factura vinculada</button>':'')+
 (allow&&x.next?'<button type="button" class="primary" id="assetdepreciate">Amortizar siguiente cuota</button>':'')+(allow&&!x.retired?'<button type="button" class="mini" id="assetretire">Baja sin contraprestación</button>':'')+'</div>'+
 '<h3>Cuadro contable</h3>'+table(['Fecha','Cuota','Acumulado previsto','Estado'],x.schedule.map(v=>[esc(v.date),eur(v.amount),eur(v.accumulated),v.posted?'Contabilizada':v.cancelled?'Cancelada por baja':'Pendiente']))+
 (x.fiscal_estimate?'<h3>Estimación fiscal no validada</h3>'+table(['Fecha','Cuota teórica','Acumulado teórico'],x.fiscal_estimate.map(v=>[esc(v.date),eur(v.amount),eur(v.accumulated)])):'')+
 '<h3>Movimientos definitivos</h3>'+table(['Tipo','Fecha','Importe','Asiento'],x.events.map(e=>[esc(e.kind),esc(e.event_date),eur(e.amount),'<button type="button" class="mini" data-assetevent="'+e.entry_id+'">Ver asiento</button>'])),null);
 $('save').classList.add('hidden');$('assetback').onclick=()=>assetsHome(base);
 async function entry(eid){const j=await api(base+'/accounting/journal/'+eid);if(base!==p())return;await journalDetail(base,ys.years.find(y=>y.id===j.year_id),eid)}
 $('assetacquisition').onclick=()=>entry(x.acquisition_entry_id);if($('assetinvoice'))$('assetinvoice').onclick=()=>externalDocDetail(base,x.external_document_id);
 $('fields').querySelectorAll('[data-assetevent]').forEach(b=>b.onclick=()=>entry(Number(b.dataset.assetevent)));
 async function review(data){try{const v=await api(path+'/preview','POST',data);if(base!==p())return;const key=vfIssueKey();modal('Revisar movimiento de inmovilizado','<p>'+esc(v.proposal.kind)+' · '+esc(v.proposal.date)+' · '+eur(v.proposal.amount)+'</p>'+table(['Cuenta','Debe','Haber'],v.proposal.journal.lines.map(l=>[esc(o.accounts.find(a=>a.id===l.account_id)?.code||String(l.account_id)),eur(l.debit),eur(l.credit)]))+'<label><input type="checkbox" name="confirm" required> Confirmo contabilización definitiva</label>',f=>api(path+'/post','POST',{...data,confirm:f.confirm==='on',preview_hash:v.preview_hash,request_key:key}));}catch(e){toast(e.message)}}
 if($('assetdepreciate'))$('assetdepreciate').onclick=()=>review({kind:'amortizacion',date:x.next.date});
 if($('assetretire'))$('assetretire').onclick=()=>{modal('Baja sin contraprestación',field('date','Fecha de baja a fin de mes','date')+field('reason','Motivo','text',true,'maxlength="180"')+'<p class="notice">No genera factura de venta. Requiere todas las cuotas devengadas contabilizadas.</p><button type="button" class="primary" id="assetretirepreview">Revisar baja</button>',null);$('save').classList.add('hidden');$('assetretirepreview').onclick=()=>{if($('form').reportValidity())review({kind:'baja',date:$('f_date').value,reason:$('f_reason').value})}};
}catch(e){toast(e.message)}}

const adjustmentLabels={gasto_anticipado:'Gasto anticipado',ingreso_anticipado:'Ingreso anticipado',gasto_devengado:'Gasto devengado',ingreso_devengado:'Ingreso devengado',traspaso:'Traspaso',imputacion:'Imputación',devengo:'Devengo',reversion:'Reversión'};
async function adjustmentsHome(base){try{
 const d=await api(base+'/accounting/adjustments');if(base!==p())return;
 modal('Ajustes contables · Periodificaciones','<p class="notice">Planes de devengo y periodificación. No modifica facturas ni registra impuestos. No incluye regularización de existencias.</p>'+
 '<div class="cards">'+[['Planes pendientes',d.filter(x=>!x.complete).length],['Planes terminados',d.filter(x=>x.complete).length],['Sin asiento inicial',d.filter(x=>!x.events.length).length]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 (access('contabilidad',true)?'<button type="button" class="primary" id="adjustmentnew">Nuevo ajuste</button>':'')+
 table(['Código','Tipo','Concepto','Importe','Saldo pendiente','Próximo movimiento','Acción'],d.map(x=>[esc(x.plan.code),esc(adjustmentLabels[x.plan.kind]),esc(x.plan.description),eur(x.plan.amount),eur(x.pending_balance),x.next?esc(x.next.date+' · '+adjustmentLabels[x.next.kind]):'Finalizado','<button type="button" class="mini" data-adjustment="'+x.id+'">Ver ajuste</button>'])),null);
 $('save').classList.add('hidden');if($('adjustmentnew'))$('adjustmentnew').onclick=()=>adjustmentNew(base);
 $('fields').querySelectorAll('[data-adjustment]').forEach(b=>b.onclick=()=>adjustmentDetail(base,Number(b.dataset.adjustment)));
}catch(e){toast(e.message)}}
async function adjustmentNew(base){try{
 const o=await api(base+'/accounting/adjustments/options');if(base!==p())return;
 const key=vfIssueKey(),today=new Date().toISOString().slice(0,10),kinds=Object.entries(adjustmentLabels).slice(0,4);
 modal('Nuevo ajuste contable',select('kind','Tipo de ajuste',kinds)+field('code','Código','text',true,'maxlength="50"')+field('description','Concepto','text',true,'maxlength="180"')+field('evidence','Referencia de evidencia documental','text',true,'maxlength="250"')+
 '<div id="adjustmentfields"></div><label><input type="checkbox" name="confirm" required> Confirmo la evidencia y que el ajuste no está duplicado.</label><p class="notice">El plan no contabiliza hasta aprobar sus movimientos. La ficha es inmutable en esta versión.</p>',f=>{
 const data={kind:f.kind,code:f.code,description:f.description,evidence:f.evidence,confirm:f.confirm==='on',initial_date:f.initial_date,end:f.end,offset_account_id:Number(f.offset_account_id),request_key:key};
 if(f.kind.endsWith('anticipado'))Object.assign(data,{source_line_id:Number(f.source_line_id),start:f.start});else Object.assign(data,{amount:externalCents(f.amount),account_id:Number(f.account_id),center_id:f.center_id?Number(f.center_id):null});
 return api(base+'/accounting/adjustments','POST',data);
 });
 function update(){
 const kind=$('f_kind').value,expense=kind.startsWith('gasto'),deferred=kind.endsWith('anticipado'),prefixes=expense?['60','62']:['70','75'],offset=deferred?(expense?['480']:['485']):(expense?['4009','4109']:['4309']);
 const opts=p=>o.accounts.filter(a=>p.some(v=>a.code.startsWith(v))).map(a=>[a.id,a.code+' · '+a.name]);
 $('adjustmentfields').innerHTML=(deferred?select('source_line_id','Partida contabilizada de origen',o.sources.filter(l=>prefixes.some(p=>l.account_code.startsWith(p))&&(expense?l.debit:l.credit)).map(l=>[l.id,l.entry_date+' · Asiento '+l.number+' · '+l.account_code+' · '+eur(expense?l.debit:l.credit)]))+field('start','Inicio del servicio','date'):select('account_id','Cuenta de gasto o ingreso',opts(prefixes))+field('amount','Importe sin impuestos (€)','number',true,'min="0.01" step="0.01"')+select('center_id','Centro',[['','Sin centro'],...o.centers.map(c=>[c.id,c.code+' · '+c.name])]))+
 field('initial_date',deferred?'Fecha de traspaso':'Fecha de devengo','date')+field('end',deferred?'Fin del servicio':'Fecha de reversión','date')+select('offset_account_id','Cuenta de contrapartida',opts(offset));
 prefill({initial_date:today,start:today,end:today});
 if(deferred){const set=()=>{const l=o.sources.find(x=>x.id===Number($('f_source_line_id').value));if(l)prefill({initial_date:l.entry_date,start:l.entry_date})};$('f_source_line_id').onchange=set;set()}else $('f_center_id').required=false;
 }
 $('f_kind').onchange=update;update();
}catch(e){toast(e.message)}}
async function adjustmentDetail(base,id){try{
 const path=base+'/accounting/adjustments/'+id,[x,o,ys]=await Promise.all([api(path),api(base+'/accounting/adjustments/options'),api(base+'/accounting/years')]);if(base!==p())return;
 const s=x.plan;
 modal('Ajuste · '+s.code+' · '+s.description,'<p class="notice">'+esc(adjustmentLabels[s.kind])+' · '+esc(s.evidence)+'</p><p>Importe '+eur(s.amount)+' · Saldo pendiente '+eur(x.pending_balance)+' · '+(x.complete?'Finalizado':'Pendiente')+'</p>'+
 '<div class="actionbar"><button type="button" class="mini" id="adjustmentback">Volver a ajustes</button>'+(s.source_entry_id?'<button type="button" class="mini" id="adjustmentsource">Asiento de origen</button>':'')+
 (x.next&&access('contabilidad',true)?'<button type="button" class="primary" id="adjustmentpost">Revisar siguiente movimiento</button>':'')+'</div>'+
 '<h3>Calendario previsto</h3>'+table(['Fecha','Movimiento','Importe','Estado'],x.schedule.map(v=>[esc(v.date),esc(adjustmentLabels[v.kind]),eur(v.amount),v.posted?'Contabilizado':'Pendiente']))+
 '<h3>Movimientos definitivos</h3>'+table(['Fecha','Importe','Asiento'],x.events.map(e=>[esc(e.event_date),eur(e.amount),'<button type="button" class="mini" data-adjevent="'+e.entry_id+'">Ver asiento</button>'])),null);
 $('save').classList.add('hidden');$('adjustmentback').onclick=()=>adjustmentsHome(base);
 async function entry(eid){const j=await api(base+'/accounting/journal/'+eid);if(base!==p())return;await journalDetail(base,ys.years.find(y=>y.id===j.year_id),eid)}
 if($('adjustmentsource'))$('adjustmentsource').onclick=()=>entry(s.source_entry_id);
 $('fields').querySelectorAll('[data-adjevent]').forEach(b=>b.onclick=()=>entry(Number(b.dataset.adjevent)));
 if($('adjustmentpost'))$('adjustmentpost').onclick=async()=>{try{const data={date:x.next.date,kind:x.next.kind},v=await api(path+'/preview','POST',data);if(base!==p())return;const key=vfIssueKey();modal('Revisar ajuste contable','<p>'+esc(adjustmentLabels[v.proposal.kind])+' · '+esc(v.proposal.date)+' · '+eur(v.proposal.amount)+'</p>'+table(['Cuenta','Debe','Haber'],v.proposal.journal.lines.map(l=>[esc(o.accounts.find(a=>a.id===l.account_id)?.code||String(l.account_id)),eur(l.debit),eur(l.credit)]))+'<label><input type="checkbox" name="confirm" required> Confirmo contabilización definitiva</label>',f=>api(path+'/post','POST',{...data,confirm:f.confirm==='on',preview_hash:v.preview_hash,request_key:key}));}catch(e){toast(e.message)}};
}catch(e){toast(e.message)}}

function trialQuery(f){const q=new URLSearchParams();for(const [k,v] of Object.entries(f))if(v!==''&&v!==null&&v!==undefined)q.set(k,String(v));return '?'+q.toString()}
async function trialBalance(base,year,previous=null){const generation=++modalGeneration;try{
 const [ys,o]=await Promise.all([api(base+'/accounting/years'),api(base+'/accounting/ledger/options')]);if(base!==p()||generation!==modalGeneration)return;
 if(!ys.years.length){toast('Crea un ejercicio contable');return}
 const y=ys.years.find(x=>x.id===Number(year))||ys.years[0],f=previous||{year_id:y.id,start:y.start_date,end:y.end_date,center_id:'',level:'exact',include_zero:false,compare_year_id:'',compare_start:'',compare_end:''};
 const d=await api(base+'/accounting/trial-balance'+trialQuery(f));if(base!==p()||generation!==modalGeneration)return;
 const years=ys.years.map(x=>[x.id,x.label]),centers=[['','Todos los centros'],['0','Sin centro'],...o.centers.map(c=>[c.id,c.code+' · '+c.name])],fields=['opening_debtor','opening_creditor','debit','credit','closing_debtor','closing_creditor'];
 const amounts=x=>fields.map(k=>eur(x[k]));
 const frozen={...f,as_of:d.as_of,...(d.comparison?{compare_as_of:d.comparison.as_of}:{})};
 modal('Balance de sumas y saldos','<p class="notice">Informe interno de asientos definitivos. Saldos iniciales del ejercicio, no arrastre automático de ejercicios previos. Corte n.º '+d.as_of+'</p>'+
 '<div class="recordgrid">'+select('year_id','Ejercicio',years)+field('start','Desde','date')+field('end','Hasta','date')+select('center_id','Centro',centers)+select('level','Agrupación',[['exact','Cuentas exactas'],['main','Cuentas principales'],['group','Grupos contables']])+select('compare_year_id','Ejercicio comparativo',[['','Sin comparación'],...years])+field('compare_start','Comparativo desde','date',false)+field('compare_end','Comparativo hasta','date',false)+'</div><label><input id="trialzero" type="checkbox"> Incluir cuentas sin movimientos</label>'+
 '<div class="actionbar"><button type="button" class="primary" id="trialrefresh">Actualizar balance</button><button type="button" class="mini" id="trialexport">Exportar CSV</button></div>'+
 '<div class="cards">'+[['Debe',eur(d.totals.debit)],['Haber',eur(d.totals.credit)],['Saldo deudor',eur(d.totals.closing_debtor)],['Saldo acreedor',eur(d.totals.closing_creditor)]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 '<p class="notice">'+(d.balanced?'Balance cuadrado':'ATENCIÓN: diferencias o anomalías')+' · Diferencia inicial '+eur(d.differences.opening)+' · Movimientos '+eur(d.differences.movements)+' · Final '+eur(d.differences.closing)+'</p>'+
 table(['Cuenta','Denominación','Inicial D','Inicial H','Debe','Haber','Final D','Final H','Mayor'],[...d.rows.map(a=>[esc(a.code),esc(a.name),...amounts(a),a.account_id?'<button type="button" class="mini" data-trialaccount="'+a.account_id+'">Ver mayor</button>':'—']),['<b>TOTAL</b>','',...amounts(d.totals),'']])+
 (d.comparison?'<h3>Comparación · '+esc(d.comparison.start)+' a '+esc(d.comparison.end)+'</h3>'+table(['Cuenta','Denominación','Debe anterior','Haber anterior','Final D anterior','Final H anterior','Variación D','Variación H'],d.comparison.differences_by_code.map(a=>[esc(a.code),esc(a.name),eur(a.previous.debit),eur(a.previous.credit),eur(a.previous.closing_debtor),eur(a.previous.closing_creditor),eur(a.delta.closing_debtor),eur(a.delta.closing_creditor)])):'')+
 (d.anomalies.length?'<h3>Anomalías del diario</h3>'+table(['Asiento ID','Partidas','Debe','Haber','Cuentas inválidas'],d.anomalies.map(a=>[a.id,a.n,eur(a.debit),eur(a.credit),a.invalid_accounts])):'')+
 d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');prefill(f);$('trialzero').checked=f.include_zero;
 for(const n of ['center_id','compare_year_id'])$('f_'+n).required=false;
 function resetDates(key,start,end){const z=ys.years.find(x=>x.id===Number($('f_'+key).value));$('f_'+start).value=z?.start_date||'';$('f_'+end).value=z?.end_date||''}
 $('f_year_id').onchange=()=>resetDates('year_id','start','end');$('f_compare_year_id').onchange=()=>resetDates('compare_year_id','compare_start','compare_end');
 $('trialrefresh').onclick=()=>{const v=Object.fromEntries(new FormData($('form')));v.include_zero=$('trialzero').checked;trialBalance(base,Number(v.year_id),v)};
 $('trialexport').onclick=async()=>{try{const r=await fetch('/api'+base+'/accounting/trial-balance/export'+trialQuery(frozen),{cache:'no-store'});if(!r.ok)throw Error('No se pudo exportar');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-balance-comprobacion.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 $('fields').querySelectorAll('[data-trialaccount]').forEach(b=>b.onclick=async()=>{await ledgerDetail(base,ys.years.find(x=>x.id===d.year_id),{start:d.start,end:d.end,center:f.center_id??'',account:b.dataset.trialaccount,children:d.level==='main',as_of:d.as_of},0);if($('ledgerback')){$('ledgerback').textContent='Volver a sumas y saldos';$('ledgerback').onclick=()=>trialBalance(base,d.year_id,frozen)}});
}catch(e){toast(e.message)}}

const statementLabels={intangible:'Inmovilizado intangible',material:'Inmovilizado material',investment_property:'Inversiones inmobiliarias',long_investments:'Inversiones financieras a largo plazo',deferred_tax_asset:'Activos por impuesto diferido',stock:'Existencias',receivables:'Deudores y cuentas a cobrar',short_investments:'Inversiones financieras a corto plazo',prepaid:'Periodificaciones activas',cash:'Efectivo y equivalentes',equity:'Patrimonio neto registrado',long_provisions:'Provisiones a largo plazo',long_debt:'Deudas a largo plazo',deferred_tax_liability:'Pasivos por impuesto diferido',short_debt:'Deudas a corto plazo',payables:'Acreedores y cuentas a pagar',deferred_income:'Periodificaciones pasivas',turnover:'Importe neto de cifra de negocios',inventory_change:'Variación de existencias',capitalized_work:'Trabajos para el activo',supplies:'Aprovisionamientos',other_operating_income:'Otros ingresos de explotación',personnel:'Gastos de personal',other_operating_expenses:'Otros gastos de explotación',depreciation:'Amortizaciones',capital_grants:'Imputación de subvenciones',asset_results:'Resultados de inmovilizado',other_results:'Otros resultados',financial_income:'Ingresos financieros',financial_expense:'Gastos financieros',income_tax:'Impuesto sobre beneficios',noncurrent_assets:'Activo no corriente',current_assets:'Activo corriente',assets:'Total activo',equity_excluding_unclosed_result:'Patrimonio registrado',unclosed_result:'Resultado pendiente de regularizar',noncurrent_liabilities:'Pasivo no corriente',current_liabilities:'Pasivo corriente',liabilities:'Total pasivo',equity_and_liabilities:'Total patrimonio neto y pasivo',difference:'Diferencia',operating_result:'Resultado de explotación',financial_result:'Resultado financiero',before_tax:'Resultado antes de impuestos',result:'Resultado del ejercicio'};
async function financialStatements(base,year,previous=null){const generation=++modalGeneration;try{
 const ys=await api(base+'/accounting/years');if(base!==p()||generation!==modalGeneration)return;
 if(!ys.years.length){toast('Crea un ejercicio contable');return}
 const y=ys.years.find(x=>x.id===Number(year))||ys.years[0],f=previous||{year_id:y.id,end:y.end_date,compare_year_id:'',compare_end:''};
 const d=await api(base+'/accounting/statements'+trialQuery(f));if(base!==p()||generation!==modalGeneration)return;
 const frozen={...f,...(!d.archived_preclose?{as_of:d.as_of}:{}),...(d.comparison&&!d.comparison.archived_preclose?{compare_as_of:d.comparison.as_of}:{})},b=d.balance,pl=d.profit_loss;
 const opts=ys.years.map(x=>[x.id,x.label]),fmt=n=>n===null?'No calculable':Number(n).toLocaleString('es-ES',{maximumFractionDigits:2}),pct=n=>n===null?'No calculable':fmt(n*100)+' %';
 function sectionRow(s,k,category=false){const now=category?d[s].categories[k]:d[s][k],old=d.comparison?(category?d.comparison[s].categories[k]:d.comparison[s][k]):null;return [esc(statementLabels[k]||k),eur(now),...(d.comparison?[eur(old),eur(now-old)]:[])]}
 function financialTable(s,keys){return table(['Partida','Actual',...(d.comparison?['Comparativo','Variación']:[])],keys.map(([k,cat])=>sectionRow(s,k,cat)))}
 const assets=['intangible','material','investment_property','long_investments','deferred_tax_asset','stock','receivables','short_investments','prepaid','cash'];
 const debts=['long_provisions','long_debt','deferred_tax_liability','short_debt','payables','deferred_income'];
 modal('Estados financieros internos','<p class="notice">Acumulados desde el inicio del ejercicio. No constituyen cuentas anuales. '+(d.archived_preclose?'Archivo anterior al cierre · ':'')+'Corte n.º '+d.as_of+'</p>'+
 '<div class="recordgrid">'+select('year_id','Ejercicio',opts)+field('end','Fecha de corte','date')+select('compare_year_id','Ejercicio comparativo',[['','Sin comparación'],...opts])+field('compare_end','Fecha de corte comparativa','date',false)+'</div><div class="actionbar"><button type="button" class="primary" id="statrefresh">Actualizar estados</button><button type="button" class="mini" id="statexport">Exportar CSV</button></div>'+
 '<div class="cards">'+[['Activo',b.assets],['Patrimonio neto',b.equity],['Pasivo',b.liabilities],['Resultado acumulado',pl.result]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(v)+'</strong></div>').join('')+'</div>'+
 '<p class="notice">'+(d.complete_mapping?'Clasificación interna sin incidencias detectadas':'Revisión necesaria: clasificación o cuadre incompletos')+' · Diferencia '+eur(b.difference)+'</p>'+
 '<h3>Balance de situación · Activo</h3>'+financialTable('balance',[...assets.slice(0,5).map(k=>[k,true]),['noncurrent_assets',false],...assets.slice(5).map(k=>[k,true]),['current_assets',false],['assets',false]])+
 '<h3>Patrimonio neto y pasivo</h3>'+financialTable('balance',[['equity_excluding_unclosed_result',false],['unclosed_result',false],['equity',false],...debts.slice(0,3).map(k=>[k,true]),['noncurrent_liabilities',false],...debts.slice(3).map(k=>[k,true]),['current_liabilities',false],['equity_and_liabilities',false],['difference',false]])+
 '<h3>Cuenta de pérdidas y ganancias</h3>'+financialTable('profit_loss',[...Object.keys(pl.categories).filter(k=>!['financial_income','financial_expense','income_tax'].includes(k)).map(k=>[k,true]),['operating_result',false],['financial_income',true],['financial_expense',true],['financial_result',false],['before_tax',false],['income_tax',true],['result',false]])+
 '<h3>Indicadores</h3>'+(d.ratios?table(['Indicador','Valor'],[['Fondo de maniobra',eur(d.ratios.working_capital)],['Liquidez',fmt(d.ratios.liquidity)],['Solvencia',fmt(d.ratios.solvency)],['Endeudamiento (pasivo/activo)',pct(d.ratios.debt_ratio)],['ROA sobre saldo final',pct(d.ratios.roa_period_end)],['ROE sobre saldo final',pct(d.ratios.roe_period_end)],['Margen neto',pct(d.ratios.net_margin)]]):'<p class="notice">Indicadores no disponibles mientras existan incidencias de clasificación o cuadre.</p>')+
 '<h3>Cuentas sin clasificar</h3>'+table(['Cuenta','Denominación','Saldo neto deudor'],d.unclassified.map(a=>[esc(a.code),esc(a.name),eur(a.net_debit)]))+
 '<h3>Advertencias</h3>'+table(['Cuenta','Motivo'],d.review_warnings.map(a=>[esc(a.code),esc(a.reason)]))+
 (d.comparison?'<p class="notice">Comparativo: '+(d.comparison.complete_mapping?'sin incidencias detectadas':'revisión necesaria')+' · Diferencia '+eur(d.comparison.balance.difference)+' · '+d.comparison.unclassified.length+' cuentas sin clasificar.</p>':'')+
 '<h3>Trazabilidad por cuenta</h3>'+table(['Cuenta','Denominación','Partida','Importe','Mayor'],d.details.map(a=>[esc(a.code),esc(a.name),esc(statementLabels[a.category]||a.category),eur(a.amount),'<button type="button" class="mini" data-stataccount="'+a.account_id+'">Ver mayor</button>']))+
 d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');prefill(f);$('f_compare_year_id').required=false;
 function reset(key,date){const z=ys.years.find(x=>x.id===Number($('f_'+key).value));$('f_'+date).value=z?.end_date||''}
 $('f_year_id').onchange=()=>reset('year_id','end');$('f_compare_year_id').onchange=()=>reset('compare_year_id','compare_end');
 $('statrefresh').onclick=()=>{const v=Object.fromEntries(new FormData($('form')));financialStatements(base,Number(v.year_id),v)};
 $('statexport').onclick=async()=>{try{const r=await fetch('/api'+base+'/accounting/statements/export'+trialQuery(frozen),{cache:'no-store'});if(!r.ok)throw Error('No se pudo exportar');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-estados-internos.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 $('fields').querySelectorAll('[data-stataccount]').forEach(b=>b.onclick=async()=>{await ledgerDetail(base,ys.years.find(x=>x.id===d.year_id),{start:d.start,end:d.end,center:'',account:b.dataset.stataccount,children:false,as_of:d.as_of},0);if($('ledgerback')){$('ledgerback').textContent='Volver a estados financieros';$('ledgerback').onclick=()=>financialStatements(base,d.year_id,frozen)}});
}catch(e){toast(e.message)}}

async function yearEndHome(base,year){const generation=++modalGeneration;try{
 const ys=await api(base+'/accounting/years');if(base!==p()||generation!==modalGeneration)return;
 if(!ys.years.length){toast('Crea un ejercicio contable');return}
 const y=ys.years.find(x=>x.id===Number(year))||ys.years[0],x=await api(base+'/accounting/year-end/'+y.id);if(base!==p()||generation!==modalGeneration)return;
 const closing=x.closing,next=ys.years.filter(z=>z.start_date>y.end_date&&z.status==='abierto');
 const opts=ys.years.map(z=>[z.id,z.label+' · '+z.status]);
 modal('Cierre y apertura de ejercicios',select('year_id','Ejercicio de cierre',opts)+
 '<p class="notice">Bloquea todos los periodos anteriores y deja abierto el último. El siguiente ejercicio debe ser consecutivo y estar vacío. Revisa inventario, impuestos, deterioros, reclasificaciones y obligaciones pendientes.</p>'+
 (closing?'<h3>Cierre registrado</h3><p>Huella: '+esc(closing.data_hash)+'</p><p>Resultado anterior al cierre: '+eur(closing.proposal.financial.profit_loss.result)+'</p>'+
 table(['Tipo','Ejercicio','Número','Fecha','Centro','Acción'],closing.entries.map(e=>[esc(e.kind),esc(ys.years.find(z=>z.id===e.year_id)?.label||e.year_id),e.number,esc(e.entry_date),e.center_id||'—','<button type="button" class="mini" data-close-entry="'+e.id+'" data-close-year="'+e.year_id+'">Ver asiento</button>']))+
 '<button type="button" class="mini" id="yearendarchive">Consultar estados archivados</button>':
 (y.status==='abierto'&&can('admin')&&access('contabilidad',true)?select('next_year_id','Ejercicio siguiente',next.map(z=>[z.id,z.label]))+'<button type="button" class="primary" id="yearendpreview">Preparar cierre</button>':'<p class="notice">Cierre no disponible para este ejercicio o permiso.</p>')),null);
 $('save').classList.add('hidden');$('f_year_id').value=String(y.id);$('f_year_id').onchange=()=>yearEndHome(base,Number($('f_year_id').value));
 $('fields').querySelectorAll('[data-close-entry]').forEach(b=>b.onclick=()=>journalDetail(base,ys.years.find(z=>z.id===Number(b.dataset.closeYear)),Number(b.dataset.closeEntry)));
 if($('yearendarchive'))$('yearendarchive').onclick=()=>financialStatements(base,y.id,{year_id:y.id,end:y.end_date,compare_year_id:'',compare_end:''});
 if($('yearendpreview'))$('yearendpreview').onclick=async()=>{const token=++modalGeneration;try{
 const next_id=Number($('f_next_year_id').value),path=base+'/accounting/year-end/'+y.id,v=await api(path+'/preview','POST',{next_year_id:next_id});if(base!==p()||token!==modalGeneration)return;
 const p0=v.proposal,key=vfIssueKey(),o=await api(base+'/accounting/ledger/options');if(base!==p()||token!==modalGeneration)return;
 modal('Revisar cierre irreversible','<p class="notice">Esta operación contabiliza regularización, cierre y apertura en una única transacción y bloquea definitivamente el ejercicio.</p>'+
 '<p>Resultado del ejercicio: <b>'+eur(p0.financial.profit_loss.result)+'</b> · Corte n.º '+p0.preclose_number+'</p>'+
 Object.entries(p0.stages).map(([k,ls])=>'<h3>'+esc(k)+' · '+ls.length+' asientos</h3>'+ls.map(a=>'<p>'+esc(a.date)+' · Centro '+(a.center_id||'—')+'</p>'+table(['Cuenta','Debe','Haber'],a.lines.map(l=>[esc(o.accounts.find(z=>z.id===l.account_id)?.code||l.account_id),eur(l.debit),eur(l.credit)]))).join('')).join('')+
 field('reason','Motivo del cierre','text',true,'maxlength="300"')+'<label><input type="checkbox" name="reviewed_adjustments" required> He revisado inventario, impuestos, deterioros y ajustes necesarios.</label><label><input type="checkbox" name="confirm" required> Confirmo el cierre irreversible y la apertura.</label>',
 f=>api(path+'/close','POST',{next_year_id:next_id,preview_hash:v.preview_hash,request_key:key,reason:f.reason,reviewed_adjustments:f.reviewed_adjustments==='on',confirm:f.confirm==='on'}));
 }catch(e){toast(e.message)}};
}catch(e){toast(e.message)}}

async function accountingReports(base,year){const generation=++modalGeneration;try{
 const [ys,o]=await Promise.all([api(base+'/accounting/years'),api(base+'/accounting/ledger/options')]);if(base!==p()||generation!==modalGeneration)return;
 if(!ys.years.length){toast('Crea un ejercicio contable');return}
 const y=ys.years.find(x=>x.id===Number(year))||ys.years[0],years=ys.years.map(x=>[x.id,x.label+' · '+x.status]);
 const centers=[['','Todos los centros'],['0','Sin centro'],...o.centers.map(c=>[c.id,c.code+' · '+c.name])];
 modal('Informes y exportaciones contables','<p class="notice">Documentación interna en PDF y Excel; expediente ZIP de ejercicios cerrados. No constituye presentación fiscal ni copia restaurable de base de datos.</p>'+
 select('year_id','Ejercicio',years)+select('kind','Informe',[['diario','Libro diario'],['mayor','Libro mayor'],['balance','Sumas y saldos'],['estados','Estados financieros'],['fiscal','Libros fiscales internos'],['cierre','Expediente de cierre']])+
 '<div id="reportfilters"></div><div class="actionbar"><button type="button" class="primary" id="reportpdf">Descargar PDF</button><button type="button" class="mini" id="reportxlsx">Descargar Excel</button><button type="button" class="mini" id="reportzip">Descargar expediente ZIP</button></div>'+
 '<p class="notice">PDF: máximo 2.500 filas. Excel y expediente: máximo 20.000 filas. Los documentos contienen datos empresariales; deben custodiarse.</p><p id="reportstatus" role="status"></p>',null);
 $('save').classList.add('hidden');$('f_year_id').value=String(y.id);
 function filters(){const k=$('f_kind').value,z=ys.years.find(x=>x.id===Number($('f_year_id').value));let h='';
 if(k!=='cierre'){if(k!=='estados')h+=field('start','Desde','date');h+=field('end','Hasta','date')}
 if(['diario','mayor','balance'].includes(k))h+=select('center_id','Centro',centers);
 if(k==='mayor')h+=select('account_id','Cuenta',o.accounts.map(a=>[a.id,a.code+' · '+a.name]))+'<label><input id="reportchildren" type="checkbox"> Incluir subcuentas</label>';
 if(k==='balance')h+=select('level','Agrupación',[['exact','Cuentas exactas'],['main','Cuentas principales'],['group','Grupos contables']]);
 if(k==='estados')h+=select('compare_year_id','Ejercicio comparativo',[['','Sin comparación'],...years])+field('compare_end','Fecha comparativa','date',false);
 $('reportfilters').innerHTML=h;prefill({start:z.start_date,end:z.end_date});
 if($('f_center_id'))$('f_center_id').required=false;if($('f_compare_year_id')){$('f_compare_year_id').required=false;$('f_compare_year_id').onchange=()=>{$('f_compare_end').value=ys.years.find(a=>a.id===Number($('f_compare_year_id').value))?.end_date||''}};
 $('reportzip').disabled=k!=='cierre';$('reportstatus').textContent='';
 }
 $('f_kind').onchange=filters;$('f_year_id').onchange=filters;filters();
 async function download(format){if(!$('form').reportValidity())return;const f=Object.fromEntries(new FormData($('form')));f.format=format;if($('reportchildren'))f.include_children=$('reportchildren').checked;
 const status=$('reportstatus'),buttons=['reportpdf','reportxlsx','reportzip'].map(n=>$(n)),token=modalGeneration;buttons.forEach(b=>b.disabled=true);status.textContent='Generando informe…';
 try{const r=await fetch('/api'+base+'/accounting/reports'+trialQuery(f),{cache:'no-store'});if(!r.ok){const e=await r.json();throw Error(typeof e.detail==='string'?e.detail:'No se pudo generar el informe')}const b=await r.blob();if(base!==p()||token!==modalGeneration)return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-'+f.kind+'-'+f.year_id+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);status.textContent='Informe generado.'}catch(e){if(token===modalGeneration)status.textContent=e.message}finally{if(token===modalGeneration){buttons.forEach(b=>b.disabled=false);$('reportzip').disabled=$('f_kind').value!=='cierre'}}
 }
 $('reportpdf').onclick=()=>download('pdf');$('reportxlsx').onclick=()=>download('xlsx');$('reportzip').onclick=()=>download('zip');
}catch(e){toast(e.message)}}

async function accountingAudit(base){const generation=++modalGeneration;try{
 const d=await api(base+'/accounting/audit');if(base!==p()||generation!==modalGeneration)return;
 const total=d.checks.reduce((s,x)=>s+x.count,0),pendingLabels={borradores:'Asientos provisionales',facturas_sin_contabilizar:'Facturas pendientes de contabilizar',facturas_sin_clasificar:'Facturas sin clasificación fiscal',contraasientos_documentales:'Contraasientos documentales a revisar',ejercicios_cerrados_sin_apertura:'Ejercicios cerrados sin apertura registrada',cuotas_pendientes:'Cuotas de amortización pendientes (incluye futuras)',ajustes_pendientes:'Ajustes pendientes (incluye futuros)'};
 modal('Auditoría contable · Beta 0.6','<p class="notice">Control de solo lectura de la empresa activa. No certifica cumplimiento legal ni habilita producción.</p>'+
 '<div class="cards">'+[['Controles estructurales',d.checks.length],['Incidencias',total],['Tiempo de consulta',d.elapsed_ms+' ms']].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+esc(String(v))+'</strong></div>').join('')+'</div>'+
 '<p class="notice">'+(d.structural_ok?'Sin incidencias estructurales detectadas':'ATENCIÓN: existen incidencias estructurales. Revisa antes de continuar.')+'</p>'+
 '<h3>Controles de integridad</h3>'+table(['Control','Incidencias','Referencias (máximo 20)'],d.checks.map(x=>[esc(x.key.replaceAll('_',' ')),x.count,esc(x.sample_ids.join(', ')||'—')]))+
 '<h3>Operaciones pendientes de revisar</h3>'+table(['Control','Número'],Object.entries(d.pending).map(([k,v])=>[esc(pendingLabels[k]||k),v]))+
 d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join('')+'<button type="button" class="mini" id="auditrefresh">Actualizar auditoría</button>',null);
 $('save').classList.add('hidden');$('auditrefresh').onclick=()=>accountingAudit(base);
}catch(e){toast(e.message)}}

function treasuryAccount(base,o,x,allow){
 const isEdit=!!x,centers=[['','Sin centro asignado'],...o.centers.map(z=>[z.id,z.code+' · '+z.name])];
 if(x?.center_id&&!o.centers.some(z=>z.id===x.center_id))centers.push([x.center_id,x.center_name+' (inactivo)']);
 const accountOpts=(kind)=>o.accounts.filter(a=>kind==='caja'?a.code.startsWith('570'):['572','574'].includes(a.code.slice(0,3))).map(a=>[a.id,a.code+' · '+a.name]);
 modal(isEdit?'Cuenta · '+x.code:'Nueva cuenta de tesorería',
 (isEdit?'<p class="notice">'+esc(x.code)+' · '+esc(x.kind)+' · '+esc(x.account_code)+(x.iban?' · IBAN '+esc(x.iban):'')+'</p>':'')+recordSection('Identificación y contabilidad',(isEdit?'':field('code','Código','text',true,'maxlength="40"')+select('kind','Tipo',[['banco','Banco'],['caja','Caja']])+select('account_id','Subcuenta contable',accountOpts('banco')))+field('name','Denominación','text',true,'maxlength="150"')+select('center_id','Centro de trabajo',centers)+(isEdit?select('active','Estado',[['1','Activa'],['0','Inactiva']]):''))+'<div id="treasurybankfields"></div>'+
 '<p class="notice">Código, tipo, IBAN y subcuenta no se modifican. Para un nuevo IBAN crea otra ficha. No se comprueba la titularidad.</p>',
 allow?f=>{const data={name:f.name,center_id:f.center_id?Number(f.center_id):null,bank_name:f.bank_name||'',bic:f.bic||null};
 if(isEdit)return api(base+'/treasury/accounts/'+x.id,'PUT',{...data,revision:x.revision,active:f.active==='1'});
 return api(base+'/treasury/accounts','POST',{...data,code:f.code,kind:f.kind,account_id:Number(f.account_id),iban:f.iban||null})}:null,'record');
 function bankFields(){const kind=isEdit?x.kind:$('f_kind').value;if(!isEdit)$('f_account_id').innerHTML=accountOpts(kind).map(([v,t])=>'<option value="'+v+'">'+esc(t)+'</option>').join('');
 $('treasurybankfields').innerHTML=kind==='banco'?recordSection('Datos bancarios',(!isEdit?field('iban','IBAN español','text',true,'maxlength="40" autocomplete="off"'):'')+field('bank_name','Entidad bancaria','text',false,'maxlength="150"')+field('bic','BIC / SWIFT (opcional)','text',false,'maxlength="15"')):'';
 if(isEdit)prefill(x);
 }
 $('f_center_id').required=false;if(!isEdit)$('f_kind').onchange=bankFields;bankFields();if(x)prefill(x);
 if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
}
const treasuryKinds=[['transferencia','Transferencia'],['domiciliacion','Domiciliación'],['efectivo','Efectivo'],['tarjeta','Tarjeta'],['cheque','Cheque'],['otros','Otros']];
function treasuryMethod(base,a,x,allow){
 const isEdit=!!x;
 modal(isEdit?'Medio · '+x.code:'Nuevo medio de pago',(isEdit?'<p class="notice">'+esc(x.code)+' · '+esc(x.kind)+'</p>':'')+recordSection('Identificación del medio',(isEdit?'':field('code','Código','text',true,'maxlength="40"')+select('kind','Tipo',treasuryKinds))+field('name','Denominación','text',true,'maxlength="150"'))+recordSection('Cuenta y estado',select('treasury_id','Cuenta asociada',[])+(isEdit?select('active','Estado',[['1','Activo'],['0','Inactivo']]):''))+
 '<p class="notice">Configuración interna; no autoriza cargos ni transferencias.</p>',allow?f=>{const d={name:f.name,treasury_id:f.treasury_id?Number(f.treasury_id):null};return isEdit?api(base+'/treasury/methods/'+x.id,'PUT',{...d,revision:x.revision,active:f.active==='1'}):api(base+'/treasury/methods','POST',{...d,code:f.code,kind:f.kind})}:null,'record');
 function targets(){const k=isEdit?x.kind:$('f_kind').value,opts=a.filter(t=>(t.active||x?.treasury_id===t.id)&&(k==='otros'||(k==='efectivo'?t.kind==='caja':t.kind==='banco')));const optional=['otros','tarjeta'].includes(k);
 $('f_treasury_id').innerHTML=(optional?'<option value="">Sin asignar</option>':'')+opts.map(t=>'<option value="'+t.id+'">'+esc(t.code+' · '+t.name)+'</option>').join('');$('f_treasury_id').required=!optional;if(x)prefill(x)}
 if(!isEdit)$('f_kind').onchange=targets;targets();if(x)prefill(x);
 if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
}
async function treasuryBalances(base,o,filters=null){const generation=++modalGeneration;try{
 if(!o.years.length){toast('Crea un ejercicio contable');return}
 const y=o.years.find(x=>x.status==='abierto')||o.years[0],f=filters||{year_id:y.id,end:y.end_date};
 const d=await api(base+'/treasury/balances'+trialQuery(f));if(base!==p()||generation!==modalGeneration)return;
 modal('Saldos contables de tesorería','<p class="notice">Saldo de diario, no confirmado por la entidad bancaria. '+(d.archived_preclose?'Corte anterior al cierre · ':'')+'Asiento n.º '+d.as_of+'</p>'+
 '<div class="recordgrid">'+select('year_id','Ejercicio',o.years.map(z=>[z.id,z.label]))+field('end','Fecha de corte','date')+'</div><button type="button" class="mini" id="treasuryrefresh">Actualizar saldos</button>'+
 '<div class="cards">'+[['Saldo asignado',d.total_mapped],['Saldo sin asignar',d.total_unmapped],['Saldo total',d.total_mapped+d.total_unmapped]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(v)+'</strong></div>').join('')+'</div>'+
 table(['Código','Cuenta','Debe','Haber','Saldo','Estado'],d.accounts.map(x=>[esc(x.code),esc(x.account_code),eur(x.debit),eur(x.credit),eur(x.balance),x.active&&x.account_active?'Activa':'Inactiva']))+
 '<h3>Subcuentas contables sin ficha de tesorería</h3>'+table(['Cuenta','Denominación','Saldo'],d.unmapped.map(x=>[esc(x.code),esc(x.name),eur(x.balance)]))+d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');prefill(f);$('f_year_id').onchange=()=>{$('f_end').value=o.years.find(x=>x.id===Number($('f_year_id').value)).end_date};$('treasuryrefresh').onclick=()=>treasuryBalances(base,o,Object.fromEntries(new FormData($('form'))));
}catch(e){toast(e.message)}}

const portfolioStates={confirmado:'Pendiente confirmado',sin_confirmar:'Sin confirmar',por_revisar:'Movimientos sin asignar',revertido:'Asiento revertido'};
async function portfolioHome(base,o,filters={}){const generation=++modalGeneration;try{
 const d=await api(base+'/treasury/portfolio'+trialQuery(filters));if(base!==p()||generation!==modalGeneration)return;
 const f={...filters,as_at:d.as_at},v=d.totals.venta,c=d.totals.compra;
 const buckets=[['sin_fecha','Sin fecha'],['no_vencido','No vencido'],['1_30','1–30 días'],['31_60','31–60 días'],['61_90','61–90 días'],['mas_90','Más de 90 días']];
 modal('Cartera de clientes y proveedores','<p class="notice">Facturas contabilizadas. Solo se consideran pendientes confirmados los importes admitidos expresamente sin movimientos contables sin asignar.</p>'+
 '<div class="recordgrid">'+field('as_at','Fecha de referencia','date')+select('direction','Dirección',[['','Todas'],['venta','A cobrar'],['compra','A pagar']])+select('contact_id','Tercero',[['','Todos'],...d.contacts.map(t=>[t.id,t.name+' · '+t.kind])])+select('center_id','Centro',[['','Todos'],['0','Sin centro'],...o.centers.map(z=>[z.id,z.code+' · '+z.name])])+'</div><button type="button" class="mini" id="portfoliofilter">Actualizar cartera</button><button type="button" class="mini" id="portfolioagenda">Agenda financiera</button><button type="button" class="mini" id="portfolioterms">Condiciones de pago</button><button type="button" class="mini" id="receipthistory">Historial de cobros</button><button type="button" class="mini" id="paymenthistory">Historial de pagos</button>'+(access('tesoreria',true)&&access('contabilidad',true)?'<button type="button" class="primary" id="receiptnew">Registrar cobro</button><button type="button" class="primary" id="paymentnew">Registrar pago</button>':'')+
 '<div class="cards">'+[['Pendiente de cobro confirmado',v.confirmed_pending],['Pendiente de pago confirmado',c.confirmed_pending],['Cobros por confirmar',v.unconfirmed_amount],['Pagos por confirmar',c.unconfirmed_amount]].map(([l,n])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(n)+'</strong></div>').join('')+'</div>'+
 '<h3>Antigüedad de importes confirmados</h3>'+table(['Vencimiento','A cobrar','A pagar'],buckets.map(([k,l])=>[esc(l),eur(v.aging[k]),eur(c.aging[k])]))+
 '<h3>Facturas y situación individual</h3>'+table(['Factura','Tercero','Cuenta','Fecha contable','Importe','Vencimiento','Pendiente confirmado','Estado','Acción'],d.items.map(x=>[esc(x.series+' '+x.number),esc(x.contact_name),esc(x.account_code),esc(x.entry_date),eur(x.amount),esc(x.installments.length>1?x.installments.length+' vencimientos · '+x.due_date:x.due_date||'Sin fecha'),x.pending===null?'—':eur(x.pending),esc(x.settlement_status==='liquidado'?'Liquidada':x.settlement_status==='parcial'?(x.direction==='venta'?'Cobro parcial':'Pago parcial'):portfolioStates[x.state]),'<button type="button" class="mini" data-portfolio="'+x.id+'">Ver factura</button>']))+
 d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');prefill(f);for(const n of ['direction','contact_id','center_id'])$('f_'+n).required=false;
 $('portfoliofilter').onclick=()=>portfolioHome(base,o,Object.fromEntries(new FormData($('form'))));$('portfolioagenda').onclick=()=>portfolioAgenda(base,o,d,f);$('portfolioterms').onclick=()=>portfolioTermsChoose(base,o,d,f);$('receipthistory').onclick=()=>receiptHistory(base,o,f);$('paymenthistory').onclick=()=>paymentHistory(base,o,f);if($('paymentnew'))$('paymentnew').onclick=()=>paymentEditor(base,o,d,f);if($('receiptnew'))$('receiptnew').onclick=()=>receiptEditor(base,o,d,f);
 $('fields').querySelectorAll('[data-portfolio]').forEach(b=>b.onclick=()=>portfolioDetail(base,o,Number(b.dataset.portfolio),f));
}catch(e){toast(e.message)}}
async function portfolioDetail(base,o,id,f){const generation=++modalGeneration;try{
 const path=base+'/treasury/portfolio/documents/'+id,x=await api(path);if(base!==p()||generation!==modalGeneration)return;
 const allow=access('tesoreria',true)&&x.state==='sin_confirmar';
 modal('Cartera · '+x.series+' '+x.number,'<p class="notice">'+esc(x.contact_name)+' · '+esc(x.direction==='venta'?'A cobrar':'A pagar')+' · '+esc(portfolioStates[x.state])+'</p>'+
 '<div class="cards">'+[['Importe de factura',eur(x.amount)],['Pendiente confirmado',x.pending===null?'Sin confirmar':eur(x.pending)],['Vencimiento',x.due_date||'Sin fecha']].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 '<p>Subcuenta '+esc(x.account_code)+' · Asiento '+x.journal_number+' · '+esc(x.entry_date)+'</p>'+
 (x.evidence?'<p>Evidencia: '+esc(x.evidence)+'</p>':'')+(x.unallocated_movements?'<p class="notice">Partidas no asignadas: '+x.unallocated_movements+' · Neto contable '+eur(x.unallocated_net)+'</p>':'')+
 '<button type="button" class="mini" id="portfolioback">Volver a cartera</button>'+(x.portfolio_id?'<button type="button" class="mini" id="portfolioplan">Vencimientos y revisiones</button>':'')+
 (access('contabilidad')?'<button type="button" class="mini" id="portfoliojournal">Ver asiento</button><button type="button" class="mini" id="portfoliodoc">Ver documento contable</button>':'')+
 (allow?'<h3>Admisión de factura íntegramente impagada</h3>'+field('evidence','Referencia de evidencia documental','text',true,'maxlength="250"')+field('due_date','Vencimiento confirmado (opcional)','date',false)+'<label><input type="checkbox" name="confirm_unpaid" required> Confirmo que el importe íntegro está pendiente y he revisado los cobros o pagos previos.</label>':'')+
 '<p class="notice">La admisión no genera un nuevo asiento ni un pago. Si aparecen partidas sin asignar, el saldo deja de considerarse confirmado.</p>',
 allow?((key)=>v=>api(path+'/admit','POST',{request_key:key,document_hash:x.data_hash,journal_hash:x.posted_hash,evidence:v.evidence,due_date:v.due_date||null,confirm_unpaid:v.confirm_unpaid==='on'}))(vfIssueKey()):null);
 if(!allow)$('save').classList.add('hidden');$('portfolioback').onclick=()=>portfolioHome(base,o,f);
 if($('portfolioplan'))$('portfolioplan').onclick=()=>maturityDetail(base,o,id,f,x);
 if($('portfoliodoc'))$('portfoliodoc').onclick=()=>externalDocDetail(base,id);
 if($('portfoliojournal'))$('portfoliojournal').onclick=()=>journalDetail(base,o.years.find(y=>y.id===x.year_id),x.entry_id);
}catch(e){toast(e.message)}}

function portfolioAgenda(base,o,d,f){
 const items=d.items.filter(x=>x.state==='confirmado').flatMap(x=>x.installments.filter(p=>p.pending>0).map(p=>({...p,amount:p.pending,document:x.series+' '+x.number,contact:x.contact_name,direction:x.direction,id:x.id}))).sort((a,b)=>(a.due_date||'9999').localeCompare(b.due_date||'9999'));
 modal('Agenda financiera','<p class="notice">Calendario vigente de cuotas confirmadas · referencia '+esc(d.as_at)+' · No implica cobro o pago ejecutado.</p>'+
 select('horizon','Periodo',[['overdue','Vencidos'],['0','Hoy'],['7','Próximos 7 días'],['30','Próximos 30 días'],['90','Próximos 90 días'],['all','Todos']])+
 '<div id="agendaresult"></div><button type="button" class="mini" id="agendaback">Volver a cartera</button>',null);
 $('save').classList.add('hidden');
 function show(){const k=$('f_horizon').value;const ls=items.filter(x=>{if(k==='all')return true;if(!x.due_date)return false;const days=Math.round((Date.parse(x.due_date)-Date.parse(d.as_at))/86400000);return k==='overdue'?days<0:days>=0&&days<=Number(k)});
 $('agendaresult').innerHTML='<div class="cards">'+[['Cobros previstos',ls.filter(x=>x.direction==='venta').reduce((n,x)=>n+x.amount,0)],['Pagos previstos',ls.filter(x=>x.direction==='compra').reduce((n,x)=>n+x.amount,0)]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(v)+'</strong></div>').join('')+'</div>'+
 table(['Vencimiento','Factura','Tercero','Dirección','Importe','Acción'],ls.map(x=>[esc(x.due_date||'Sin fecha'),esc(x.document),esc(x.contact),x.direction==='venta'?'Cobro':'Pago',eur(x.amount),'<button type="button" class="mini" data-agenda-doc="'+x.id+'">Ver factura</button>']));
 $('agendaresult').querySelectorAll('[data-agenda-doc]').forEach(b=>b.onclick=()=>portfolioDetail(base,o,Number(b.dataset.agendaDoc),f))}
 $('f_horizon').value='30';$('f_horizon').onchange=show;show();$('agendaback').onclick=()=>portfolioHome(base,o,f);
}
function portfolioTermsChoose(base,o,d,f){
 modal('Condiciones de pago por tercero',select('contact','Cliente o proveedor',d.contacts.map(t=>[t.id,t.name+' · '+t.kind]))+'<button type="button" class="primary" id="termschoose">Consultar condiciones</button><button type="button" class="mini" id="termsback">Volver a cartera</button>',null);
 $('save').classList.add('hidden');$('termschoose').onclick=()=>{const id=Number($('f_contact').value);if(id)portfolioTerms(base,o,id,f)};$('termsback').onclick=()=>portfolioHome(base,o,f);
}
function maturityRows(kind,items){
 return '<div id="maturityrows">'+items.map(x=>maturityRow(kind,x)).join('')+'</div><button type="button" class="mini" id="maturityadd">Añadir tramo</button>';
}
function maturityRow(kind,x){return '<div class="recordgrid" data-maturity-row><label>'+ (kind==='terms'?'Días naturales<input data-maturity-date type="number" min="0" max="3650" step="1" required value="'+esc(String(x.days??0))+'">':'Vencimiento<input data-maturity-date type="date" required value="'+esc(x.due_date||'')+'">')+'</label><label>'+(kind==='terms'?'Porcentaje':'Importe EUR')+'<input data-maturity-amount type="number" min="0.01" step="0.01" required value="'+esc(String((kind==='terms'?x.basis_points:x.amount)/100||0))+'"></label><button type="button" class="mini" data-maturity-remove>Quitar</button></div>'}
function bindMaturityRows(kind){const root=$('maturityrows');$('maturityadd').onclick=()=>{if(root.children.length<24){root.insertAdjacentHTML('beforeend',maturityRow(kind,{}));bindRemove()}};function bindRemove(){root.querySelectorAll('[data-maturity-remove]').forEach(b=>b.onclick=()=>{if(root.children.length>1)b.closest('[data-maturity-row]').remove()})}bindRemove()}
function collectMaturity(kind){return Array.from($('maturityrows').querySelectorAll('[data-maturity-row]')).map(r=>{const a=r.querySelector('[data-maturity-date]').value,n=externalCents(r.querySelector('[data-maturity-amount]').value);return kind==='terms'?{days:Number(a),basis_points:n}:{due_date:a,amount:n}})}
async function portfolioTerms(base,o,id,f){const generation=++modalGeneration;try{
 const path=base+'/treasury/terms/'+id,d=await api(path);if(base!==p()||generation!==modalGeneration)return;const allow=access('tesoreria',true),key=vfIssueKey();
 modal('Condiciones · '+d.contact.name,'<p class="notice">Días naturales desde expedición y porcentajes al 100 %. Las nuevas condiciones no cambian planes ya aprobados.</p>'+
 (allow?maturityRows('terms',d.current?.terms||[{days:30,basis_points:10000}])+field('reason','Motivo','text',true,'maxlength="250"'):'')+
 '<h3>Historial de condiciones</h3>'+table(['Revisión','Tramos','Motivo','Fecha'],d.history.map(x=>[x.revision,esc(x.terms.map(t=>t.days+' días · '+(t.basis_points/100)+' %').join(' / ')),esc(x.reason),esc(x.created)]))+
 '<button type="button" class="mini" id="termsback">Volver a cartera</button>',allow?v=>api(path,'POST',{request_key:key,revision:d.current?.revision||0,terms:collectMaturity('terms'),reason:v.reason}):null);
 if(allow)bindMaturityRows('terms');else $('save').classList.add('hidden');$('termsback').onclick=()=>portfolioHome(base,o,f);
}catch(e){toast(e.message)}}
async function maturityDetail(base,o,id,f,x){const generation=++modalGeneration;try{
 const path=base+'/treasury/portfolio/documents/'+id+'/maturities',d=await api(path);if(base!==p()||generation!==modalGeneration)return;
 const allow=access('tesoreria',true)&&x.state==='confirmado'&&!d.locked_by_receipts&&!d.reserved;
 modal('Vencimientos · '+x.series+' '+x.number,'<p class="notice">Importe original '+eur(d.amount)+' · revisión '+d.revision+' · No se generan asientos.</p>'+(d.locked_by_receipts||d.reserved?'<p class="notice">Calendario protegido por liquidaciones o reservas activas.</p>':'')+
 table(['Fecha','Importe'],d.installments.map(v=>[esc(v.due_date||'Sin fecha'),eur(v.amount)]))+
 '<h3>Historial</h3>'+table(['Revisión','Modo','Motivo','Fecha','Cuotas'],d.history.map(v=>[v.revision,esc(v.mode),esc(v.reason),esc(v.created),esc(v.installments.map(z=>z.due_date+' · '+eur(z.amount)).join(' / '))]))+
 (allow?'<button type="button" class="primary" id="maturityedit">Preparar nueva revisión</button>':'')+'<button type="button" class="mini" id="maturityback">Volver a factura</button>',null);
 $('save').classList.add('hidden');$('maturityback').onclick=()=>portfolioDetail(base,o,id,f);
 if(allow)$('maturityedit').onclick=()=>maturityEdit(base,o,id,f,x,d,path);
}catch(e){toast(e.message)}}
function maturityEdit(base,o,id,f,x,d,path){
 modal('Preparar vencimientos',select('mode','Método',[['manual','Fechas e importes manuales'],...(d.terms?[['condiciones','Aplicar condiciones del tercero']]:[])])+
 '<div id="maturitymanual">'+maturityRows('manual',d.installments.map(v=>({...v,due_date:v.due_date||d.issued})))+'</div>'+
 (d.terms?'<p>Condiciones vigentes: '+esc(d.terms.terms.map(t=>t.days+' días · '+t.basis_points/100+' %').join(' / '))+'</p>':'')+
 field('reason','Motivo o acuerdo de renegociación','text',true,'maxlength="250"')+'<button type="button" class="primary" id="maturitypreview">Revisar propuesta</button>',null);
 $('save').classList.add('hidden');bindMaturityRows('manual');$('f_mode').onchange=()=>{const manual=$('f_mode').value==='manual';$('maturitymanual').hidden=!manual;$('maturitymanual').querySelectorAll('input').forEach(e=>e.disabled=!manual)};
 $('maturitypreview').onclick=async()=>{if(!$('form').reportValidity())return;const generation=++modalGeneration;try{const mode=$('f_mode').value,payload={mode,revision:d.revision,reason:$('f_reason').value,...(mode==='manual'?{installments:collectMaturity('manual')}:{})},v=await api(path+'/preview','POST',payload);if(base!==p()||generation!==modalGeneration)return;const key=vfIssueKey();
 modal('Confirmar revisión de vencimientos',table(['Vencimiento','Importe'],v.proposal.installments.map(p=>[esc(p.due_date),eur(p.amount)]))+'<p>Total: '+eur(v.proposal.amount)+'</p><label><input type="checkbox" name="confirm" required> Confirmo el calendario y su evidencia.</label>',z=>api(path,'POST',{...payload,confirm:z.confirm==='on',preview_hash:v.preview_hash,request_key:key}));
 }catch(e){toast(e.message)}};
}

async function receiptEditor(base,o,d,f){const generation=++modalGeneration;try{
 const [accounts,methods]=await Promise.all([api(base+'/treasury/accounts'),api(base+'/treasury/methods')]);if(base!==p()||generation!==modalGeneration)return;
 const eligible=d.items.filter(x=>x.direction==='venta'&&x.state==='confirmado'&&x.pending>0),groups=[...new Map(eligible.map(x=>[x.contact_id+':'+(x.center_id??'none'),x])).entries()];
 const targets=accounts.filter(a=>a.active&&a.account_active&&methods.some(m=>m.active&&m.treasury_id===a.id));
 if(!groups.length||!targets.length){toast('Se requiere factura pendiente y cuenta con medio activo');return}
 modal('Registrar cobro de cliente','<p class="notice">Registra un cobro ya recibido, no ejecuta pagos bancarios. Selecciona cuotas de un mismo cliente y centro.</p>'+
 recordSection('Identificación y fecha',select('group','Cliente y centro',groups.map(([k,x])=>[k,x.contact_name+' · centro '+(x.center_id??'sin asignar')]))+field('date','Fecha de cobro','date'))+recordSection('Cuenta y medio',select('treasury_id','Banco o caja',targets.map(a=>[a.id,a.code+' · '+a.name]))+select('method_id','Medio de cobro',[]))+recordSection('Trazabilidad',field('reference','Referencia única de cobro','text',true,'maxlength="150"')+field('evidence','Evidencia documental','text',true,'maxlength="250"'))+
 '<div id="receiptallocations"></div><button type="button" class="primary" id="receiptpreview">Revisar cobro</button><button type="button" class="mini" id="receiptback">Volver a cartera</button>',null,'record');
 $('save').classList.add('hidden');$('f_date').value=new Date().toISOString().slice(0,10);
 function methodsFor(){const id=Number($('f_treasury_id').value);$('f_method_id').innerHTML=methods.filter(m=>m.active&&m.treasury_id===id).map(m=>'<option value="'+m.id+'">'+esc(m.name)+'</option>').join('')}
 function allocations(){const group=$('f_group').value,ls=eligible.filter(x=>x.contact_id+':'+(x.center_id??'none')===group).flatMap(x=>x.installments.filter(p=>p.pending>0&&!p.reserved).map(p=>({...p,doc:x})));
 $('receiptallocations').innerHTML='<h3>Importes a asignar (EUR)</h3>'+table(['Factura','Vencimiento','Pendiente','Cobro'],ls.map(p=>[esc(p.doc.series+' '+p.doc.number),esc(p.due_date||'Sin fecha'),eur(p.pending),'<input type="number" step="0.01" min="0" max="'+p.pending/100+'" value="0" aria-label="Importe a cobrar" data-receipt-doc="'+p.doc.id+'" data-receipt-rev="'+p.doc.maturity_revision+'" data-receipt-ordinal="'+p.ordinal+'">']))}
 methodsFor();allocations();$('f_treasury_id').onchange=methodsFor;$('f_group').onchange=allocations;$('receiptback').onclick=()=>portfolioHome(base,o,f);
 $('receiptpreview').onclick=async()=>{if(!$('form').reportValidity())return;try{const token=++modalGeneration,fields=Object.fromEntries(new FormData($('form'))),payload={date:fields.date,treasury_id:Number(fields.treasury_id),method_id:Number(fields.method_id),reference:fields.reference,evidence:fields.evidence,allocations:Array.from($('receiptallocations').querySelectorAll('[data-receipt-doc]')).map(e=>({document_id:Number(e.dataset.receiptDoc),maturity_revision:Number(e.dataset.receiptRev),ordinal:Number(e.dataset.receiptOrdinal),amount:externalCents(e.value)})).filter(a=>a.amount>0)},v=await api(base+'/treasury/receipts/preview','POST',payload);
 if(base!==p()||token!==modalGeneration)return;receiptConfirm(base+'/treasury/receipts',payload,v);
 }catch(e){toast(e.message)}};
}catch(e){toast(e.message)}}
function receiptConfirm(path,payload,v){
 const key=vfIssueKey(),p0=v.proposal;
 modal('Confirmar '+p0.kind,'<p class="notice">Registro contable definitivo; importe '+eur(p0.amount)+' · '+esc(p0.event_date)+'</p>'+
 table(['Cartera ID','Cuota','Importe'],p0.allocations.map(a=>[a.portfolio_id,a.ordinal,eur(a.amount)]))+
 '<h3>Asiento propuesto</h3>'+table(['Cuenta ID','Concepto','Debe','Haber'],p0.journal.lines.map(l=>[l.account_id,esc(l.concept),eur(l.debit),eur(l.credit)]))+
 '<label><input type="checkbox" name="confirm" required> Confirmo la evidencia y la contabilización definitiva.</label>',z=>api(path,'POST',{...payload,confirm:z.confirm==='on',preview_hash:v.preview_hash,request_key:key}));
}
async function receiptHistory(base,o,f){const generation=++modalGeneration;try{
 const d=await api(base+'/treasury/receipts');if(base!==p()||generation!==modalGeneration)return;
 modal('Historial de cobros','<p class="notice">Últimas 200 operaciones; las rectificaciones conservan el original.</p>'+table(['Fecha','Cliente','Referencia','Cuenta','Importe','Estado','Acción'],d.map(x=>[esc(x.event_date),esc(x.contact_name),esc(x.reference),esc(x.treasury_name),eur(x.amount),esc(x.kind==='rectificacion'?'Rectificación':x.reversed?'Rectificado':'Registrado'),'<button type="button" class="mini" data-receipt="'+x.id+'">Ver cobro</button>']))+'<button type="button" class="mini" id="receiptsback">Volver a cartera</button>',null);
 $('save').classList.add('hidden');$('receiptsback').onclick=()=>portfolioHome(base,o,f);$('fields').querySelectorAll('[data-receipt]').forEach(b=>b.onclick=()=>receiptDetail(base,o,f,Number(b.dataset.receipt)));
}catch(e){toast(e.message)}}
async function receiptDetail(base,o,f,id){const generation=++modalGeneration;try{
 const path=base+'/treasury/receipts/'+id,x=await api(path);if(base!==p()||generation!==modalGeneration)return;
 modal('Cobro · '+x.reference,'<p class="notice">'+esc(x.kind)+' · '+esc(x.event_date)+' · '+eur(x.amount)+(x.reversed?' · Rectificado':'')+'</p><p>Evidencia: '+esc(x.data.evidence)+' · Asiento '+x.journal_number+'</p>'+
 table(['Cartera ID','Cuota','Importe'],x.data.allocations.map(a=>[a.portfolio_id,a.ordinal,eur(a.amount)]))+
 '<button type="button" class="mini" id="receiptpdf">Descargar justificante PDF</button>'+
 (access('contabilidad')?'<button type="button" class="mini" id="receiptjournal">Ver asiento</button>':'')+
 (x.kind==='cobro'&&!x.reversed&&access('tesoreria',true)&&access('contabilidad',true)?'<button type="button" class="mini" id="receiptreverse">Rectificar cobro</button>':'')+
 '<button type="button" class="mini" id="receipthistoryback">Volver al historial</button>',null);
 $('save').classList.add('hidden');$('receipthistoryback').onclick=()=>receiptHistory(base,o,f);
 if($('receiptjournal'))$('receiptjournal').onclick=()=>journalDetail(base,o.years.find(y=>y.id===x.year_id),x.entry_id);
 $('receiptpdf').onclick=async()=>{try{const r=await fetch('/api'+path+'/pdf',{cache:'no-store'});if(!r.ok)throw Error('No se pudo generar justificante');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-cobro-'+id+'.pdf';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 if($('receiptreverse'))$('receiptreverse').onclick=()=>{modal('Preparar rectificación',field('date','Fecha','date')+field('reference','Referencia','text',true,'maxlength="150"')+field('reason','Motivo','text',true,'maxlength="200"')+'<button type="button" class="primary" id="reversepreview">Revisar rectificación</button>',null);$('save').classList.add('hidden');$('f_date').value=x.event_date;$('reversepreview').onclick=async()=>{if(!$('form').reportValidity())return;try{const token=++modalGeneration,payload=Object.fromEntries(new FormData($('form'))),v=await api(path+'/reverse/preview','POST',payload);if(base!==p()||token!==modalGeneration)return;receiptConfirm(path+'/reverse',payload,v)}catch(e){toast(e.message)}}};
}catch(e){toast(e.message)}}

async function paymentEditor(base,o,d,f){const generation=++modalGeneration;try{
 const [accounts,methods]=await Promise.all([api(base+'/treasury/accounts'),api(base+'/treasury/methods')]);if(base!==p()||generation!==modalGeneration)return;
 const eligible=d.items.filter(x=>x.direction==='compra'&&x.state==='confirmado'&&x.pending>0),groups=[...new Map(eligible.map(x=>[x.contact_id+':'+(x.center_id??'none'),x])).entries()];
 const targets=accounts.filter(a=>a.active&&a.account_active&&methods.some(m=>m.active&&m.treasury_id===a.id));
 if(!groups.length||!targets.length){toast('Se requiere factura pendiente y cuenta con medio activo');return}
 modal('Registrar pago de proveedor','<p class="notice">Registra un pago ya realizado, no ejecuta transferencias bancarias. Selecciona cuotas de un mismo proveedor y centro.</p>'+
 recordSection('Identificación y fecha',select('group','Proveedor y centro',groups.map(([k,x])=>[k,x.contact_name+' · centro '+(x.center_id??'sin asignar')]))+field('date','Fecha de pago','date'))+recordSection('Cuenta y medio',select('treasury_id','Banco o caja',targets.map(a=>[a.id,a.code+' · '+a.name]))+select('method_id','Medio de pago',[]))+recordSection('Trazabilidad',field('reference','Referencia única de pago','text',true,'maxlength="150"')+field('evidence','Evidencia documental','text',true,'maxlength="250"'))+
 '<div id="paymentallocations"></div><button type="button" class="primary" id="paymentpreview">Revisar pago</button><button type="button" class="mini" id="paymentback">Volver a cartera</button>',null,'record');
 $('save').classList.add('hidden');$('f_date').value=new Date().toISOString().slice(0,10);
 function methodsFor(){const id=Number($('f_treasury_id').value);$('f_method_id').innerHTML=methods.filter(m=>m.active&&m.treasury_id===id).map(m=>'<option value="'+m.id+'">'+esc(m.name)+'</option>').join('')}
 function allocations(){const group=$('f_group').value,ls=eligible.filter(x=>x.contact_id+':'+(x.center_id??'none')===group).flatMap(x=>x.installments.filter(p=>p.pending>0&&!p.reserved).map(p=>({...p,doc:x})));
 $('paymentallocations').innerHTML='<h3>Importes a asignar (EUR)</h3>'+table(['Factura','Vencimiento','Pendiente','Pago'],ls.map(p=>[esc(p.doc.series+' '+p.doc.number),esc(p.due_date||'Sin fecha'),eur(p.pending),'<input type="number" step="0.01" min="0" max="'+p.pending/100+'" value="0" aria-label="Importe a pagar" data-payment-doc="'+p.doc.id+'" data-payment-rev="'+p.doc.maturity_revision+'" data-payment-ordinal="'+p.ordinal+'">']))}
 methodsFor();allocations();$('f_treasury_id').onchange=methodsFor;$('f_group').onchange=allocations;$('paymentback').onclick=()=>portfolioHome(base,o,f);
 $('paymentpreview').onclick=async()=>{if(!$('form').reportValidity())return;try{const token=++modalGeneration,fields=Object.fromEntries(new FormData($('form'))),payload={date:fields.date,treasury_id:Number(fields.treasury_id),method_id:Number(fields.method_id),reference:fields.reference,evidence:fields.evidence,allocations:Array.from($('paymentallocations').querySelectorAll('[data-payment-doc]')).map(e=>({document_id:Number(e.dataset.paymentDoc),maturity_revision:Number(e.dataset.paymentRev),ordinal:Number(e.dataset.paymentOrdinal),amount:externalCents(e.value)})).filter(a=>a.amount>0)},v=await api(base+'/treasury/payments/preview','POST',payload);
 if(base!==p()||token!==modalGeneration)return;receiptConfirm(base+'/treasury/payments',payload,v);
 }catch(e){toast(e.message)}};
}catch(e){toast(e.message)}}
async function paymentHistory(base,o,f){const generation=++modalGeneration;try{
 const d=await api(base+'/treasury/payments');if(base!==p()||generation!==modalGeneration)return;
 modal('Historial de pagos','<p class="notice">Últimas 200 operaciones; las rectificaciones conservan el original.</p>'+table(['Fecha','Proveedor','Referencia','Cuenta','Importe','Estado','Acción'],d.map(x=>[esc(x.event_date),esc(x.contact_name),esc(x.reference),esc(x.treasury_name),eur(x.amount),esc(x.kind==='rectificacion'?'Rectificación':x.reversed?'Rectificado':'Registrado'),'<button type="button" class="mini" data-payment="'+x.id+'">Ver pago</button>']))+'<button type="button" class="mini" id="paymentsback">Volver a cartera</button>',null);
 $('save').classList.add('hidden');$('paymentsback').onclick=()=>portfolioHome(base,o,f);$('fields').querySelectorAll('[data-payment]').forEach(b=>b.onclick=()=>paymentDetail(base,o,f,Number(b.dataset.payment)));
}catch(e){toast(e.message)}}
async function paymentDetail(base,o,f,id){const generation=++modalGeneration;try{
 const path=base+'/treasury/payments/'+id,x=await api(path);if(base!==p()||generation!==modalGeneration)return;
 modal('Pago · '+x.reference,'<p class="notice">'+esc(x.kind)+' · '+esc(x.event_date)+' · '+eur(x.amount)+(x.reversed?' · Rectificado':'')+'</p><p>Evidencia: '+esc(x.data.evidence)+' · Asiento '+x.journal_number+'</p>'+
 table(['Cartera ID','Cuota','Importe'],x.data.allocations.map(a=>[a.portfolio_id,a.ordinal,eur(a.amount)]))+
 '<button type="button" class="mini" id="paymentpdf">Descargar justificante PDF</button>'+
 (access('contabilidad')?'<button type="button" class="mini" id="paymentjournal">Ver asiento</button>':'')+
 (x.kind==='pago'&&!x.reversed&&access('tesoreria',true)&&access('contabilidad',true)?'<button type="button" class="mini" id="paymentreverse">Rectificar pago</button>':'')+
 '<button type="button" class="mini" id="paymenthistoryback">Volver al historial</button>',null);
 $('save').classList.add('hidden');$('paymenthistoryback').onclick=()=>paymentHistory(base,o,f);
 if($('paymentjournal'))$('paymentjournal').onclick=()=>journalDetail(base,o.years.find(y=>y.id===x.year_id),x.entry_id);
 $('paymentpdf').onclick=async()=>{try{const r=await fetch('/api'+path+'/pdf',{cache:'no-store'});if(!r.ok)throw Error('No se pudo generar justificante');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-pago-'+id+'.pdf';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 if($('paymentreverse'))$('paymentreverse').onclick=()=>{modal('Preparar rectificación',field('date','Fecha','date')+field('reference','Referencia','text',true,'maxlength="150"')+field('reason','Motivo','text',true,'maxlength="200"')+'<button type="button" class="primary" id="paymentreversepreview">Revisar rectificación</button>',null);$('save').classList.add('hidden');$('f_date').value=x.event_date;$('paymentreversepreview').onclick=async()=>{if(!$('form').reportValidity())return;try{const token=++modalGeneration,payload=Object.fromEntries(new FormData($('form'))),v=await api(path+'/reverse/preview','POST',payload);if(base!==p()||token!==modalGeneration)return;receiptConfirm(path+'/reverse',payload,v)}catch(e){toast(e.message)}}};
}catch(e){toast(e.message)}}

async function bankStatements(base,accounts){const token=++modalGeneration;try{
 const d=await api(base+'/treasury/statements');if(base!==p()||token!==modalGeneration)return;
 modal('Extractos bancarios','<p class="notice">Extractos importados, independientes del diario contable. No se contabilizan automáticamente. Conserva el fichero original fuera del ERP.</p>'+
 (access('tesoreria',true)?'<button type="button" class="primary" id="bankimport">Importar extracto</button>':'')+
 table(['Cuenta','Desde','Hasta','Saldo inicial','Saldo final','Movimientos','Acción'],d.map(x=>[esc(x.account_name),esc(x.start_date),esc(x.end_date),eur(x.opening),eur(x.closing),x.movement_count,'<button type="button" class="mini" data-bank-statement="'+x.id+'">Ver extracto</button>'])),null);
 $('save').classList.add('hidden');
 if($('bankimport'))$('bankimport').onclick=()=>bankImport(base,accounts);
 $('fields').querySelectorAll('[data-bank-statement]').forEach(b=>b.onclick=()=>bankStatementDetail(base,accounts,Number(b.dataset.bankStatement)));
}catch(e){toast(e.message)}}
function bankImport(base,accounts){
 const banks=accounts.filter(a=>a.kind==='banco');if(!banks.length){toast('Registra primero una cuenta bancaria');return}
 modal('Importar extracto bancario','<p class="record-intro">Paso 1 de 3 · Identificar el extracto</p>'+recordSection('Cuenta bancaria',select('treasury_id','Cuenta bancaria',banks.map(a=>[a.id,a.code+' · '+a.name]))+
 field('iban','IBAN que figura en el extracto','text',true,'maxlength="40" autocomplete="off"'))+
 recordSection('Periodo y saldos',field('start_date','Inicio del periodo completo','date')+field('end_date','Fin del periodo completo','date')+
 field('opening','Saldo inicial EUR','number',true,'step="0.01"')+field('closing','Saldo final EUR','number',true,'step="0.01"'))+
 recordSection('Formato del fichero',select('format','Formato',[['csv','CSV'],['xlsx','Excel XLSX']]))+
 '<div id="bankformatfields"></div><label>Fichero (hasta 2 MB)<input type="file" id="bankfile" accept=".csv,.xlsx" required></label>'+
 '<p class="notice">Primera fila con cabeceras únicas; importe firmado (abono positivo, cargo negativo). Sin separador de miles.</p>'+
 '<button type="button" class="primary" id="bankinspect">Leer columnas</button><button type="button" class="mini" id="bankback">Volver a extractos</button>',null,'record');
 $('save').classList.add('hidden');
 function format(){ $('bankformatfields').innerHTML=$('f_format').value==='csv'?select('separator','Separador',[[';','Punto y coma'],[',','Coma'],['\t','Tabulador']])+select('encoding','Codificación',[['utf-8-sig','UTF-8'],['cp1252','Windows-1252']]):field('sheet','Nombre de hoja (vacío: primera)','text',false);}
 $('f_format').onchange=format;format();$('bankback').onclick=()=>bankStatements(base,accounts);
 $('bankinspect').onclick=async()=>{if(!$('form').reportValidity())return;try{
 const token=++modalGeneration,f=$('bankfile').files[0];if(!f||f.size>2000000)throw Error('Selecciona un fichero de hasta 2 MB');
 const fields=Object.fromEntries(new FormData($('form')));const bytes=new Uint8Array(await f.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
 const payload={...fields,treasury_id:Number(fields.treasury_id),opening:bankCents(fields.opening),closing:bankCents(fields.closing),file:btoa(binary),filename:f.name};
 delete payload.bankfile;
 const d=await api(base+'/treasury/statements/inspect','POST',payload);if(base!==p()||token!==modalGeneration)return;bankMapping(base,accounts,payload,d);
 }catch(e){toast(e.message)}};
}
function bankCents(v){if(!/^[+-]?\d+(\.\d{1,2})?$/.test(String(v)))throw Error('Saldo inválido');const n=Math.round(Number(v)*100);if(!Number.isSafeInteger(n))throw Error('Saldo fuera de rango');return n}
function bankMapping(base,accounts,payload,d){
 const opts=d.headers.map(h=>[h,h]),optional=[['','Sin asignar'],...opts];
 modal('Asignar columnas del extracto','<p class="record-intro">Paso 2 de 3 · Asignar columnas</p><p>'+esc(payload.filename)+' · '+d.row_count+' movimientos</p>'+
 table(d.headers,d.sample.map(r=>r.map(esc)))+
 recordSection('Correspondencia de columnas',select('booking_date','Fecha contable',opts)+select('amount','Importe firmado',opts)+select('description','Concepto',opts)+select('value_date','Fecha valor (opcional)',optional)+select('reference','Referencia (opcional)',optional))+
 recordSection('Interpretación de valores',select('date_format','Formato de fecha',[['%Y-%m-%d','AAAA-MM-DD'],['%d/%m/%Y','DD/MM/AAAA'],['%d-%m-%Y','DD-MM-AAAA']])+select('decimal','Separador decimal',[['.','Punto'],[',','Coma']]))+
 '<button type="button" class="primary" id="bankpreview">Validar extracto</button>',null,'record');
 $('save').classList.add('hidden');$('f_value_date').required=false;$('f_reference').required=false;
 $('bankpreview').onclick=async()=>{if(!$('form').reportValidity())return;try{
 const token=++modalGeneration,f=Object.fromEntries(new FormData($('form'))),mapping={};for(const k of ['booking_date','amount','description','value_date','reference'])if(f[k])mapping[k]=f[k];
 const request={...payload,mapping,date_format:f.date_format,decimal:f.decimal},v=await api(base+'/treasury/statements/preview','POST',request);if(base!==p()||token!==modalGeneration)return;bankConfirm(base,request,v);
 }catch(e){toast(e.message)}};
}
function bankMovementTable(p0){return table(['Fecha contable','Fecha valor','Concepto','Referencia','Importe'],p0.movements.slice(0,200).map(m=>[esc(m.booking_date),esc(m.value_date||'—'),esc(m.description),esc(m.reference),eur(m.amount)]))+(p0.movements.length>200?'<p>Primeros 200 de '+p0.movements.length+' movimientos.</p>':'')}
function bankSummary(p0){return '<div class="cards">'+[['Saldo inicial',p0.opening],['Abonos',p0.credits],['Cargos',p0.debits],['Saldo final',p0.closing]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(v)+'</strong></div>').join('')+'</div>'}
function bankConfirm(base,request,v){const p0=v.proposal,key=vfIssueKey();modal('Confirmar importación bancaria','<p class="record-intro">Paso 3 de 3 · Revisar y confirmar</p><p class="notice">Cuadre correcto · '+p0.movements.length+' movimientos · '+esc(p0.start_date)+' a '+esc(p0.end_date)+'. No genera asientos.</p>'+bankSummary(p0)+bankMovementTable(p0)+'<label><input type="checkbox" name="confirm" required> Confirmo IBAN, periodo completo, movimientos y saldos del extracto original.</label>',f=>api(base+'/treasury/statements','POST',{...request,preview_hash:v.preview_hash,request_key:key,confirm:f.confirm==='on'}),'report')}
async function bankStatementDetail(base,accounts,id){const token=++modalGeneration;try{
 const x=await api(base+'/treasury/statements/'+id);if(base!==p()||token!==modalGeneration)return;const d=x.data;
 modal('Extracto bancario · '+d.end_date,'<p>'+esc(d.filename)+' · '+esc(d.start_date)+' a '+esc(d.end_date)+' · '+d.movements.length+' movimientos</p>'+bankSummary(d)+
 '<p>SHA-256 del fichero: '+esc(d.file_hash)+'</p><p>Huella de datos: '+esc(x.data_hash)+'</p><div id="bankmovementlist">'+bankMovementTable(d)+'</div>'+
 '<button type="button" class="mini" id="bankall">Mostrar todos los movimientos</button><button type="button" class="primary" id="reconcileopen">Conciliación bancaria</button><button type="button" class="mini" id="bankback">Volver a extractos</button>',null,'report');
 $('save').classList.add('hidden');$('reconcileopen').onclick=()=>reconciliationHome(base,accounts,id);$('bankall').onclick=()=>{$('bankmovementlist').innerHTML=table(['Fecha contable','Fecha valor','Concepto','Referencia','Importe'],d.movements.map(m=>[esc(m.booking_date),esc(m.value_date||'—'),esc(m.description),esc(m.reference),eur(m.amount)]));$('bankall').disabled=true};$('bankback').onclick=()=>bankStatements(base,accounts);
}catch(e){toast(e.message)}}

async function reconciliationHome(base,accounts,id){const token=++modalGeneration;try{
 const path=base+'/treasury/statements/'+id+'/reconciliation',d=await api(path);if(base!==p()||token!==modalGeneration)return;
 const allow=access('tesoreria',true),s=d.summary,fmt=x=>x.reconciliation_id?'Grupo '+x.reconciliation_id:'Pendiente';
 modal('Conciliación bancaria','<p class="notice">'+esc(d.account.code+' · '+d.account.name)+' · '+esc(d.start)+' a '+esc(d.end)+'</p>'+
 '<div class="cards">'+[['Variación extracto',s.bank_net],['Variación diario',s.ledger_period_net],['Diferencia de movimientos',s.movement_difference],['Pendientes en banco',s.bank_unmatched_count],['Pendientes en diario del periodo',s.ledger_unmatched_count]].map(([l,v],i)=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+(i<3?eur(v):v)+'</strong></div>').join('')+'</div>'+
 '<p class="notice">No certifica el saldo final. Las partidas de diario incluyen un margen de 30 días antes y después; se excluye el ciclo de cierre y apertura.</p>'+
 '<div class="actionbar"><button type="button" class="mini" id="reconcilexlsx">Descargar Excel</button><button type="button" class="mini" id="reconcilepdf">Descargar PDF</button><button type="button" class="mini" id="reconcileback">Volver a extracto</button></div>'+
 '<h3>Propuestas de coincidencia única</h3>'+table(['Movimiento banco','Partida diario','Importe','Acción'],d.suggestions.slice(0,200).map(x=>{const b=d.bank.find(m=>m.id===x.movement_id),l=d.ledger.find(m=>m.id===x.line_id);return [esc(b.booking_date+' · '+b.description),esc(l.entry_date+' · '+l.concept),eur(b.amount),allow?'<button type="button" class="mini" data-suggest-bank="'+b.id+'" data-suggest-ledger="'+l.id+'">Revisar coincidencia</button>':'—']}))+
 '<h3>Conciliación manual</h3><div class="recordgrid">'+field('filter','Buscar concepto, referencia o fecha','text',false)+select('pending','Estado',[['pending','Solo pendientes'],['all','Todos']])+'</div>'+
 '<p>Selecciona partidas de ambos lados. Máximo 50 por lado, mismo signo y suma exacta.</p><div id="reconcilelists"></div>'+
 (allow?field('reason','Motivo de conciliación','text',true,'maxlength="250"')+'<button type="button" class="primary" id="reconcilepreview">Revisar grupo</button>':'')+
 '<h3>Historial de grupos</h3>'+table(['Grupo','Importe','Motivo','Estado','Acción'],d.history.map(x=>[x.id,eur(x.data.amount),esc(x.data.reason),x.cancellation?'Cancelado · '+esc(x.cancellation.reason):'Activo',allow&&!x.cancellation?'<button type="button" class="mini" data-cancel-match="'+x.id+'">Deshacer conciliación</button>':'—']))+
 d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null,'report');
 $('save').classList.add('hidden');
 const chosenBank=new Set(),chosenLedger=new Set();
 function renderLists(){
 const filter=normalizeSearch($('f_filter').value.trim()),pending=$('f_pending').value==='pending';
 const keep=x=>(!pending||!x.reconciliation_id)&&[x.booking_date,x.entry_date,x.description,x.concept,x.reference].some(v=>normalizeSearch(v).includes(filter));
 const b=d.bank.filter(keep),l=d.ledger.filter(keep);
 const check=(x,k,set)=>allow&&!x.reconciliation_id?'<input type="checkbox" aria-label="Seleccionar '+k+'" data-match-'+k+'="'+x.id+'" '+(set.has(x.id)?'checked':'')+'>':'';
 $('reconcilelists').innerHTML='<div id="reconcilechosen" class="financial-preview" role="status" aria-live="polite"></div><h4>Banco ('+b.length+')</h4>'+table(['Elegir','Fecha','Concepto','Importe','Estado'],b.slice(0,200).map(x=>[check(x,'bank',chosenBank),esc(x.booking_date),esc(x.description),eur(x.amount),fmt(x)]))+
 '<h4>Diario ('+l.length+')</h4>'+table(['Elegir','Fecha','Asiento','Concepto','Importe','Estado'],l.slice(0,200).map(x=>[check(x,'ledger',chosenLedger),esc(x.entry_date),x.number,esc(x.concept),eur(x.amount),fmt(x)]))+
 '<p>Se muestran hasta 200 filas por lado; utiliza la búsqueda. La selección se mantiene al filtrar.</p>';
 function total(){const b=d.bank.filter(x=>chosenBank.has(x.id)).reduce((n,x)=>n+x.amount,0),l=d.ledger.filter(x=>chosenLedger.has(x.id)).reduce((n,x)=>n+x.amount,0);const panel=$('reconcilechosen'),selected=chosenBank.size>0&&chosenLedger.size>0,balanced=selected&&b===l&&b!==0;panel.dataset.state=!selected?'incomplete':balanced?'balanced':'difference';panel.innerHTML='<div class="financial-status">'+(!selected?'Selecciona partidas de ambos lados':balanced?'Totales coincidentes · pendiente revisión':'Revisa la diferencia y el signo')+'</div><div class="financial-metrics">'+[['Banco · '+chosenBank.size+' partidas',b],['Diario · '+chosenLedger.size+' partidas',l],['Diferencia',b-l]].map(([k,v])=>'<div><span>'+esc(k)+'</span><strong>'+esc(eur(v))+'</strong></div>').join('')+'</div>'}
 for(const [k,set] of [['bank',chosenBank],['ledger',chosenLedger]])$('reconcilelists').querySelectorAll('[data-match-'+k+']').forEach(e=>e.onchange=()=>{const id=Number(e.getAttribute('data-match-'+k));if(e.checked)set.add(id);else set.delete(id);total()});
 total();
 }
 $('f_filter').oninput=renderLists;$('f_pending').onchange=renderLists;renderLists();
 async function prepare(payload){try{const token=++modalGeneration,v=await api(path+'/preview','POST',payload);if(base!==p()||token!==modalGeneration)return;const q=v.proposal,key=vfIssueKey();
 modal('Confirmar conciliación','<p>Importe común: '+eur(q.amount)+'</p><h3>Banco</h3>'+table(['Fecha','Concepto','Importe'],q.bank.map(x=>[esc(x.booking_date),esc(x.description),eur(x.amount)]))+
 '<h3>Diario</h3>'+table(['Fecha','Asiento','Importe'],q.ledger.map(x=>[esc(x.entry_date),x.number,eur(x.amount)]))+
 '<label><input type="checkbox" name="confirm" required> Confirmo la correspondencia documental.</label>',f=>api(path,'POST',{...payload,confirm:f.confirm==='on',request_key:key,preview_hash:v.preview_hash}));
 }catch(e){toast(e.message)}}
 if($('reconcilepreview'))$('reconcilepreview').onclick=()=>{if(!$('form').reportValidity())return;prepare({movement_ids:[...chosenBank],line_ids:[...chosenLedger],reason:$('f_reason').value})};
 $('fields').querySelectorAll('[data-suggest-bank]').forEach(b=>b.onclick=()=>prepare({movement_ids:[Number(b.dataset.suggestBank)],line_ids:[Number(b.dataset.suggestLedger)],reason:'Coincidencia única de importe y fecha revisada'}));
 $('fields').querySelectorAll('[data-cancel-match]').forEach(b=>b.onclick=()=>{const x=d.history.find(z=>z.id===Number(b.dataset.cancelMatch)),key=vfIssueKey();modal('Deshacer conciliación',field('reason','Motivo','text',true,'maxlength="250"')+'<label><input type="checkbox" name="confirm" required> Confirmo liberar las partidas sin modificar el diario.</label>',f=>api(base+'/treasury/reconciliations/'+x.id+'/cancel','POST',{reason:f.reason,confirm:f.confirm==='on',data_hash:x.hash,request_key:key}))});
 for(const format of ['xlsx','pdf'])$('reconcile'+format).onclick=async()=>{try{const r=await fetch('/api'+path+'/export?format='+format,{cache:'no-store'});if(!r.ok)throw Error('No se pudo exportar; comprueba el límite de filas');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-conciliacion-'+id+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 $('reconcileback').onclick=()=>bankStatementDetail(base,accounts,id);
}catch(e){toast(e.message)}}

async function sepaHome(base){const token=++modalGeneration;try{
 const [o,d]=await Promise.all([api(base+'/treasury/sepa/options'),api(base+'/treasury/sepa/batches')]);if(base!==p()||token!==modalGeneration)return;
 const allow=access('tesoreria',true);
 modal('Remesas SEPA · preparación interna','<p class="notice">NO APTO PARA BANCO. No transmite órdenes, no liquida facturas ni genera asientos. Utiliza datos ficticios en esta versión.</p>'+
 '<button type="button" class="mini" id="sepaprofiles">Datos bancarios y mandatos</button>'+
 (allow?'<button type="button" class="primary" id="sepanew">Preparar remesa</button>':'')+
 table(['Código','Modalidad','Fecha prevista','Importe','Estado','Acción'],d.map(x=>[esc(x.code),esc(x.kind),esc(x.execution_date),eur(x.amount),x.cancelled?'Cancelada':'Preparada · reservada','<button type="button" class="mini" data-sepa="'+x.id+'">Ver remesa</button>'])),null);
 $('save').classList.add('hidden');$('sepaprofiles').onclick=()=>sepaChooseProfile(base,o,allow);
 if($('sepanew'))$('sepanew').onclick=()=>sepaEditor(base,o);
 $('fields').querySelectorAll('[data-sepa]').forEach(b=>b.onclick=()=>sepaDetail(base,Number(b.dataset.sepa)));
}catch(e){toast(e.message)}}
function sepaChooseProfile(base,o,allow){modal('Datos bancarios de terceros',select('contact','Cliente o proveedor',o.contacts.map(t=>[t.id,t.name+' · '+t.kind]))+'<button type="button" class="primary" id="sepachoose">Consultar perfil</button><button type="button" class="mini" id="sepaback">Volver a remesas</button>',null);$('save').classList.add('hidden');$('sepaback').onclick=()=>sepaHome(base);$('sepachoose').onclick=()=>{const id=Number($('f_contact').value);if(id)sepaProfile(base,id,allow)}}
async function sepaProfile(base,id,allow){const token=++modalGeneration;try{
 const path=base+'/treasury/sepa/profiles/'+id,x=await api(path);if(base!==p()||token!==modalGeneration)return;
 const v=x.current||{},m=v.mandate||{},customer=x.contact.kind==='cliente';
 modal('Perfil bancario · '+x.contact.name,'<p class="notice">Datos declarados y versionados. No verifica titularidad ni validez jurídica del mandato.</p>'+
 field('holder','Titular','text',true,'maxlength="140"')+field('iban','IBAN español','text',true,'maxlength="40" autocomplete="off"')+field('bic','BIC opcional','text',false,'maxlength="15"')+field('evidence','Referencia de evidencia','text',true,'maxlength="250"')+
 select('active','Estado',[['1','Activo'],['0','Inactivo']])+
 (customer?select('scheme','Mandato',[['','Sin mandato'],['CORE','CORE'],['B2B','B2B']])+'<div id="sepamandate"></div>':'')+
 '<button type="button" class="mini" id="sepaback">Volver a remesas</button>',allow?f=>api(path,'POST',{revision:v.revision||0,holder:f.holder,iban:f.iban,bic:f.bic||null,evidence:f.evidence,active:f.active==='1',mandate:f.scheme?{scheme:f.scheme,sequence:f.sequence,reference:f.reference,signed:f.signed,creditor_id:f.creditor_id,evidence:f.mandate_evidence,confirmed:f.mandate_confirmed==='on'}:null}):null);
 prefill({...v,active:v.active===false?'0':'1',scheme:m.scheme||''});
 if(customer){$('f_scheme').required=false;function mandate(){ $('sepamandate').innerHTML=$('f_scheme').value?select('sequence','Secuencia',[['OOFF','Único'],['RCUR','Recurrente']])+field('reference','Referencia mandato','text',true,'maxlength="35"')+field('signed','Fecha firma','date')+field('creditor_id','Identificador acreedor','text',true,'maxlength="35"')+field('mandate_evidence','Evidencia mandato','text',true,'maxlength="250"')+'<label><input type="checkbox" name="mandate_confirmed" required> Confirmo disponer del mandato documentado.</label>':'';prefill({sequence:m.sequence||'RCUR',reference:m.reference||'',signed:m.signed||'',creditor_id:m.creditor_id||'',mandate_evidence:m.evidence||''})} $('f_scheme').onchange=mandate;mandate()}
 if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
 $('sepaback').onclick=()=>sepaHome(base);
}catch(e){toast(e.message)}}
async function sepaEditor(base,o){const token=++modalGeneration;try{
 const d=await api(base+'/treasury/portfolio');if(base!==p()||token!==modalGeneration)return;
 if(!o.banks.length){toast('Registra primero una cuenta bancaria');return}
 modal('Preparar remesa interna',select('kind','Modalidad',[['SCT','Transferencias a proveedores'],['CORE','Adeudos CORE'],['B2B','Adeudos B2B']])+select('treasury_id','Banco',o.banks.map(b=>[b.id,b.code+' · '+b.name]))+field('code','Código único','text',true,'maxlength="35"')+field('execution_date','Fecha prevista','date')+
 '<p class="notice">Selecciona cuotas completas pendientes. La reserva impide su liquidación o nueva remesa hasta cancelarla.</p><div id="sepaeligible"></div><button type="button" class="primary" id="sepapreview">Revisar remesa</button>',null);
 $('save').classList.add('hidden');$('f_execution_date').value=new Date().toISOString().slice(0,10);
 function eligible(){const kind=$('f_kind').value,day=$('f_execution_date').value,ls=d.items.filter(x=>x.state==='confirmado'&&x.direction===(kind==='SCT'?'compra':'venta')).flatMap(x=>x.installments.filter(v=>v.pending>0&&!v.reserved&&v.due_date&&v.due_date<=day).map(v=>({...v,doc:x})));
 $('sepaeligible').innerHTML=table(['Elegir','Factura','Tercero','Vencimiento','Pendiente'],ls.map(v=>['<input type="checkbox" data-sepa-doc="'+v.doc.id+'" data-sepa-revision="'+v.doc.maturity_revision+'" data-sepa-ordinal="'+v.ordinal+'" aria-label="Seleccionar vencimiento">',esc(v.doc.series+' '+v.doc.number),esc(v.doc.contact_name),esc(v.due_date),eur(v.pending)]))}
 $('f_kind').onchange=eligible;$('f_execution_date').onchange=eligible;eligible();
 $('sepapreview').onclick=async()=>{if(!$('form').reportValidity())return;try{const token=++modalGeneration,f=Object.fromEntries(new FormData($('form'))),payload={...f,treasury_id:Number(f.treasury_id),items:Array.from($('sepaeligible').querySelectorAll('[data-sepa-doc]:checked')).map(e=>({document_id:Number(e.dataset.sepaDoc),revision:Number(e.dataset.sepaRevision),ordinal:Number(e.dataset.sepaOrdinal)}))},v=await api(base+'/treasury/sepa/batches/preview','POST',payload);if(base!==p()||token!==modalGeneration)return;const q=v.proposal,key=vfIssueKey();modal('Confirmar remesa interna','<p class="notice">NO APTO PARA BANCO · '+esc(q.target_message)+' es solo el formato objetivo. Total '+eur(q.amount)+'</p>'+table(['Factura','Tercero','IBAN','Importe'],q.items.map(x=>[esc(x.document),esc(x.contact_name),'•••• '+esc(x.profile.iban.slice(-4)),eur(x.amount)]))+'<label><input type="checkbox" name="confirm" required> Confirmo la reserva interna, sin ejecutar operaciones bancarias.</label>',f=>api(base+'/treasury/sepa/batches','POST',{...payload,confirm:f.confirm==='on',request_key:key,preview_hash:v.preview_hash}))}catch(e){toast(e.message)}};
}catch(e){toast(e.message)}}
async function sepaDetail(base,id){const token=++modalGeneration;try{
 const path=base+'/treasury/sepa/batches/'+id,x=await api(path);if(base!==p()||token!==modalGeneration)return;const q=x.data;
 modal('Remesa · '+q.code,'<p class="notice">NO APTO PARA BANCO · '+esc(q.kind)+' · '+esc(q.execution_date)+' · '+eur(q.amount)+' · '+(x.cancellation?'Cancelada':'Reservada')+'</p>'+
 table(['Factura','Tercero','Vencimiento','Importe'],q.items.map(v=>[esc(v.document),esc(v.contact_name),esc(v.due_date),eur(v.amount)]))+
 '<button type="button" class="mini" id="sepaxml">Descargar XML interno</button>'+
 (!x.cancellation&&access('tesoreria',true)?'<button type="button" class="mini" id="sepacancel">Cancelar reserva</button>':'')+'<button type="button" class="mini" id="sepaback">Volver a remesas</button>',null);
 $('save').classList.add('hidden');$('sepaback').onclick=()=>sepaHome(base);
 $('sepaxml').onclick=async()=>{try{const r=await fetch('/api'+path+'/xml',{cache:'no-store'});if(!r.ok)throw Error('No se pudo exportar');const b=await r.blob();if(base!==p()||$('mt').textContent!=='Remesa · '+q.code)return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-INTERNO-NO-BANCO-'+id+'.xml';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 if($('sepacancel'))$('sepacancel').onclick=()=>modal('Cancelar reserva',field('reason','Motivo','text',true,'maxlength="250"')+'<label><input type="checkbox" name="confirm" required> Confirmo liberar los vencimientos.</label>',f=>api(path+'/cancel','POST',{reason:f.reason,confirm:f.confirm==='on',data_hash:x.hash}));
}catch(e){toast(e.message)}}

async function forecastHome(base,o,f=null){const token=++modalGeneration;try{
 const today=new Date().toISOString().slice(0,10),y=o.years.find(z=>z.start_date<=today&&z.end_date>=today)||o.years.find(z=>z.start_date<=today);
 if(!y){toast('Crea un ejercicio contable');return}
 f=f||{year_id:y.id,cutoff:today<y.end_date?today:y.end_date,horizon:90,scenario:'base',minimum:0};
 const path=base+'/treasury/forecast',d=await api(path+trialQuery(f));if(base!==p()||token!==modalGeneration)return;
 modal('Previsiones de liquidez','<p class="notice">Estimación interna a partir del saldo contable y cartera confirmada. No equivale a fondos disponibles.</p>'+
 '<div class="recordgrid">'+select('year_id','Ejercicio',o.years.map(z=>[z.id,z.label]))+field('cutoff','Fecha de corte','date')+field('horizon','Días de horizonte','number',true,'min="1" max="366"')+
 select('scenario','Escenario',[['base','Base'],['optimista','Optimista'],['pesimista','Pesimista']])+field('minimum','Saldo mínimo EUR','number',true,'min="0" step="0.01"')+'</div>'+
 '<button type="button" class="primary" id="forecastrefresh">Calcular previsión</button><button type="button" class="mini" id="forecastplans">Ingresos y gastos previstos</button><button type="button" class="mini" id="forecastxlsx">Descargar Excel</button><button type="button" class="mini" id="forecasthistory">Previsiones archivadas</button>'+(access('tesoreria',true)&&f.cutoff===today?'<button type="button" class="mini" id="forecastarchive">Archivar previsión</button>':'')+
 '<div class="cards">'+[['Saldo inicial',d.opening],['Saldo final previsto',d.closing],['Saldo mínimo previsto',d.lowest_balance],['Necesidad para alcanzar umbral',d.maximum_gap]].map(([l,v])=>'<div class="card kpi"><span>'+esc(l)+'</span><strong>'+eur(v)+'</strong></div>').join('')+'</div>'+
 '<p>Primer déficit: '+esc(d.first_gap_date||'No previsto')+' · saldo sin ficha excluido: '+eur(d.unmapped_net)+'</p>'+
 '<h3>Evolución estimada</h3><div id="forecastchart"></div>'+select('grouping','Agrupación',[['week','Semanal'],['month','Mensual'],['day','Diaria']])+'<div id="forecasttable"></div>'+
 '<h3>Operaciones previstas</h3>'+table(['Origen','Concepto','Fecha prevista','Dirección','Importe'],d.events.slice(0,200).map(x=>[esc(x.source),esc(x.label)+(x.reserved?' · Remesa reservada':''),esc(x.projected_date),esc(x.direction),eur(x.amount)]))+
 (d.events.length>200?'<p>Primeras 200 operaciones; exporta para consultar todas.</p>':'')+'<h3>Exclusiones</h3>'+table(['Concepto','Valor'],Object.entries(d.excluded).map(([k,v])=>[esc(({unknown_receipts:'Cobros sin confirmar',unknown_payments:'Pagos sin confirmar',undated_receipts:'Cobros sin fecha',undated_payments:'Pagos sin fecha',outside_horizon_receipts:'Cobros fuera de horizonte',outside_horizon_payments:'Pagos fuera de horizonte',past_manual:'Estimaciones manuales vencidas (número)'})[k]||k),k==='past_manual'?v:eur(v)]))+
 d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');prefill({...f,minimum:f.minimum/100});
 $('f_year_id').onchange=()=>{const z=o.years.find(z=>z.id===Number($('f_year_id').value));$('f_cutoff').value=today<z.end_date?today:z.end_date};
 $('forecastrefresh').onclick=()=>{if(!$('form').reportValidity())return;try{const x=Object.fromEntries(new FormData($('form')));forecastHome(base,o,{year_id:Number(x.year_id),cutoff:x.cutoff,horizon:Number(x.horizon),scenario:x.scenario,minimum:bankCents(x.minimum)})}catch(e){toast(e.message)}};
 $('forecastplans').onclick=()=>forecastPlans(base,o,f);
 $('forecasthistory').onclick=()=>forecastHistory(base,o,f);
 if($('forecastarchive'))$('forecastarchive').onclick=()=>{const key=vfIssueKey();modal('Archivar previsión','<p>Se conservará el cálculo vigente para comparar con los movimientos contables posteriores.</p><label><input type="checkbox" name="confirm" required> Confirmo archivar esta previsión.</label>',v=>api(base+'/treasury/forecast-snapshots','POST',{...f,confirm:v.confirm==='on',request_key:key,preview_hash:d.preview_hash}))};
 $('forecastxlsx').onclick=async()=>{try{const r=await fetch('/api'+path+'/export'+trialQuery(f),{cache:'no-store'});if(!r.ok)throw Error('No se pudo exportar');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-prevision.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 const values=[d.opening,...d.daily.map(v=>v.balance)],lo=Math.min(...values,d.minimum),hi=Math.max(...values,d.minimum),scale=v=>145-120*(v-lo)/(hi-lo||1),points=values.map((v,i)=>(15+570*i/(values.length-1))+','+scale(v)).join(' ');
 $('forecastchart').innerHTML='<svg viewBox="0 0 600 165" role="img" aria-label="Evolución prevista de liquidez" style="width:100%;max-height:220px"><line x1="15" x2="585" y1="'+scale(d.minimum)+'" y2="'+scale(d.minimum)+'" stroke="#dc2626" stroke-dasharray="5 5"/><polyline points="'+points+'" fill="none" stroke="#148a91" stroke-width="2.5"/><text x="15" y="12" fill="currentColor" font-size="10">'+esc(eur(hi))+'</text><text x="15" y="158" fill="currentColor" font-size="10">'+esc(eur(lo))+'</text></svg><p>La línea discontinua representa el umbral mínimo.</p>';
 function show(){const k=$('f_grouping').value,groups={};for(const [i,v] of d.daily.entries()){const key=k==='day'?v.date:k==='month'?v.date.slice(0,7):String(Math.floor(i/7)+1);const g=groups[key]||(groups[key]={start:v.date,end:v.date,receipts:0,payments:0,balance:v.balance,gap:0});g.end=v.date;g.receipts+=v.receipts;g.payments+=v.payments;g.balance=v.balance;g.gap=Math.max(g.gap,v.gap)}
 $('forecasttable').innerHTML=table(['Periodo','Cobros previstos','Pagos previstos','Saldo final','Déficit máximo'],Object.values(groups).map(v=>[esc(v.start===v.end?v.start:v.start+' / '+v.end),eur(v.receipts),eur(v.payments),eur(v.balance),eur(v.gap)]))}
 $('f_grouping').onchange=show;show();
}catch(e){toast(e.message)}}
const forecastCategories=[['personal','Personal'],['impuestos','Impuestos'],['alquiler','Alquiler'],['financiacion','Financiación'],['inversion','Inversión'],['ventas_previstas','Ventas previstas'],['compras_previstas','Compras previstas'],['otros','Otros']];
async function forecastPlans(base,o,f){const token=++modalGeneration;try{
 const d=await api(base+'/treasury/plans');if(base!==p()||token!==modalGeneration)return;const allow=access('tesoreria',true);
 modal('Presupuesto manual de tesorería','<p class="notice">No dupliques facturas ni operaciones contabilizadas. Desactiva la estimación al materializarse.</p>'+
 (allow?'<button type="button" class="primary" id="forecastnew">Nueva estimación</button>':'')+table(['Código','Concepto','Fecha','Dirección','Importe','Estado','Acción'],d.map(v=>[esc(v.code),esc(v.description),esc(v.due_date),esc(v.direction),eur(v.amount),v.active?'Activa':'Inactiva','<button type="button" class="mini" data-plan="'+v.plan_id+'">Ver ficha</button>']))+
 '<button type="button" class="mini" id="forecastback">Volver a previsión</button>',null);
 $('save').classList.add('hidden');$('forecastback').onclick=()=>forecastHome(base,o,f);if($('forecastnew'))$('forecastnew').onclick=()=>forecastPlanEdit(base,o,f,null,[],allow);
 $('fields').querySelectorAll('[data-plan]').forEach(b=>b.onclick=async()=>{try{const token=++modalGeneration,id=Number(b.dataset.plan),h=await api(base+'/treasury/plans/'+id);if(base===p()&&token===modalGeneration)forecastPlanEdit(base,o,f,h.history.at(-1),h.history,allow)}catch(e){toast(e.message)}});
}catch(e){toast(e.message)}}
function forecastPlanEdit(base,o,f,x,h,allow){const key=vfIssueKey();modal(x?'Estimación · '+x.code:'Nueva estimación',
 (x?'<p>Código '+esc(x.code)+'</p>':field('code','Código único','text',true,'maxlength="40"'))+
 field('description','Concepto','text',true,'maxlength="200"')+select('direction','Dirección',[['ingreso','Ingreso'],['gasto','Gasto']])+select('category','Categoría',forecastCategories)+
 field('due_date','Fecha prevista','date')+field('amount','Importe EUR','number',true,'min="0.01" step="0.01"')+select('active','Estado',[['1','Activa'],['0','Inactiva']])+field('reason','Motivo / evidencia','text',true,'maxlength="250"')+
 '<h3>Historial</h3>'+table(['Revisión','Concepto','Fecha prevista','Importe','Estado','Motivo'],h.map(v=>[v.revision,esc(v.description),esc(v.due_date),eur(v.amount),v.active?'Activa':'Inactiva',esc(v.reason)]))+'<button type="button" class="mini" id="forecastback">Volver a estimaciones</button>',
 allow?v=>api(base+'/treasury/plans'+(x?'/'+x.plan_id:''),'POST',{...v,amount:bankCents(v.amount),active:v.active==='1',revision:x?.revision||0,request_key:key}):null);
 if(x)prefill({...x,amount:x.amount/100,active:x.active?'1':'0',reason:''});if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}$('forecastback').onclick=()=>forecastPlans(base,o,f);
}

async function forecastHistory(base,o,f){const token=++modalGeneration;try{
 const path=base+'/treasury/forecast-snapshots',d=await api(path);if(base!==p()||token!==modalGeneration)return;
 modal('Previsiones archivadas',table(['Corte','Horizonte','Escenario','Saldo inicial','Saldo previsto','Acción'],d.map(v=>[esc(v.cutoff),esc(v.end),esc(v.scenario),eur(v.opening),eur(v.closing),'<button type="button" class="mini" data-forecast-snapshot="'+v.id+'">Ver comparación</button>']))+'<button type="button" class="mini" id="forecastback">Volver a previsión</button>',null);
 $('save').classList.add('hidden');$('forecastback').onclick=()=>forecastHome(base,o,f);
 $('fields').querySelectorAll('[data-forecast-snapshot]').forEach(b=>b.onclick=async()=>{try{const token=++modalGeneration,x=await api(path+'/'+b.dataset.forecastSnapshot);if(base!==p()||token!==modalGeneration)return;
 modal('Comparación con movimientos posteriores','<p class="notice">'+esc(x.comparison_warning)+'</p><p>Corte '+esc(x.forecast.cutoff)+' · Observado hasta '+esc(x.observed_until)+'</p>'+table(['Fecha','Saldo previsto','Variación registrada','Saldo observado','Diferencia'],x.comparison.map(v=>[esc(v.date),eur(v.forecast_balance),eur(v.actual_net),eur(v.observed_balance),eur(v.difference)]))+'<button type="button" class="mini" id="forecastback">Volver a archivo</button>',null);
 $('save').classList.add('hidden');$('forecastback').onclick=()=>forecastHistory(base,o,f)}catch(e){toast(e.message)}});
}catch(e){toast(e.message)}}

async function financialDashboard(base,o,f=null){const token=++modalGeneration;try{
 const today=new Date().toISOString().slice(0,10),y=o.years.find(z=>z.start_date<=today&&z.end_date>=today)||o.years.find(z=>z.start_date<=today);
 if(!y){toast('Crea un ejercicio contable');return}
 f=f||{year_id:y.id,cutoff:today<y.end_date?today:y.end_date,soon:7,minimum:0,concentration_pct:40,stale_days:30};
 const path=base+'/treasury/dashboard',d=await api(path+trialQuery(f));if(base!==p()||token!==modalGeneration)return;
 const t=d.portfolio.totals,v=t.venta,c=t.compra,l=d.liquidity,stats=d.settlement_metrics,ratio=d.financial?.ratios;
 const tiles=(ls)=>'<div class="cards">'+ls.map(([name,value])=>'<div class="card kpi"><span>'+esc(name)+'</span><strong>'+esc(String(value))+'</strong></div>').join('')+'</div>';
 const pct=n=>n===null||n===undefined?'Sin datos':n.toLocaleString('es-ES')+' %',num=n=>n===null||n===undefined?'Sin datos':n.toLocaleString('es-ES',{maximumFractionDigits:2}),val=n=>n===null||n===undefined?'—':eur(n);
 modal('Cuadro de mando financiero','<p class="notice">Dirección financiera · '+esc(d.start)+' a '+esc(d.cutoff)+' · Datos internos, no certificación financiera.</p>'+
 '<div class="recordgrid">'+select('year_id','Ejercicio',o.years.map(z=>[z.id,z.label]))+field('cutoff','Fecha de corte','date')+field('soon','Vencimientos próximos (días)','number',true,'min="1" max="90"')+field('minimum','Saldo mínimo EUR','number',true,'min="0" step="0.01"')+field('concentration_pct','Umbral concentración %','number',true,'min="1" max="100"')+field('stale_days','Antigüedad máxima extracto (días)','number',true,'min="1" max="366"')+'</div>'+
 '<div class="actionbar"><button type="button" class="primary" id="dashboardrefresh">Actualizar indicadores</button><button type="button" class="mini" id="dashboardxlsx">Descargar Excel</button><button type="button" class="mini" id="dashboardpdf">Descargar PDF</button></div>'+
 tiles([['Saldo contable vinculado',eur(l.opening)],['Pendiente de cobro',eur(v.pending)],['Pendiente de pago',eur(c.pending)],['Previsión final a 30 días',eur(l.closing)],['Déficit máximo previsto',eur(l.maximum_gap)],['Alertas activas',d.alerts.length]])+
 '<h3>Alertas de gestión</h3>'+table(['Nivel','Aviso','Importe','N.º'],d.alerts.map(x=>[esc(x.level),esc(x.message),val(x.amount),x.count??'—']))+
 '<h3>Posición comercial</h3>'+table(['Indicador','Clientes','Proveedores'],[['Vencido',eur(v.overdue),eur(c.overdue)],['Porcentaje vencido',pct(v.overdue_pct),pct(c.overdue_pct)],['Próximos vencimientos',eur(v.due_soon),eur(c.due_soon)],['Sin fecha',eur(v.undated),eur(c.undated)],['Bruto sin confirmar',eur(v.unconfirmed_gross),eur(c.unconfirmed_gross)],['Reservado en remesas',eur(v.reserved),eur(c.reserved)],['Días medios ponderados',num(stats.venta.weighted_days),num(stats.compra.weighted_days)],['Importe liquidado analizado',eur(stats.venta.settled_amount),eur(stats.compra.settled_amount)]])+
 '<h3>Antigüedad de deuda confirmada</h3><div id="dashboardaging"></div>'+
 '<h3>Concentración comercial</h3>'+tiles([['Cliente principal',pct(d.portfolio.concentration.venta.top_one_pct)],['Cinco primeros clientes',pct(d.portfolio.concentration.venta.top_five_pct)],['Proveedor principal',pct(d.portfolio.concentration.compra.top_one_pct)],['Cinco primeros proveedores',pct(d.portfolio.concentration.compra.top_five_pct)]])+
 table(['Dirección','Tercero','Pendiente','Vencido','Concentración'],['venta','compra'].flatMap(k=>d.portfolio.concentration[k].third_parties.slice(0,20).map(x=>[esc(k),esc(x.contact),eur(x.pending),eur(x.overdue),pct(x.share_pct)])))+
 '<h3>Vencimientos próximos y vencidos</h3>'+table(['Dirección','Factura','Tercero','Fecha','Importe'],d.portfolio.due.slice(0,200).map(x=>[esc(x.direction),esc(x.document),esc(x.contact),esc(x.due_date),eur(x.amount)]))+
 '<h3>Situación bancaria · último extracto</h3>'+table(['Cuenta','Fecha','Pendientes','Diferencia de movimientos','Estado'],d.banks.map(x=>[esc(x.code+' · '+x.name),esc(x.end||'Sin extracto'),x.pending_count??'—',val(x.movement_difference),x.stale?'Revisar antigüedad':'—']))+
 '<h3>Ratios contables</h3>'+(d.financial?(ratio?tiles([['Fondo de maniobra',eur(ratio.working_capital)],['Liquidez',num(ratio.liquidity)],['Solvencia',num(ratio.solvency)],['Endeudamiento (ratio)',num(ratio.debt_ratio)],['Rentabilidad económica (ratio)',num(ratio.roa_period_end)],['Rentabilidad financiera (ratio)',num(ratio.roe_period_end)] ]):'<p class="notice">No disponibles: clasificación o controles pendientes.</p>'):'<p class="notice">Requiere permiso de lectura en Contabilidad.</p>')+
 '<h3>Previsión de liquidez a 30 días</h3><div id="dashboardchart"></div><p>Primer déficit: '+esc(l.first_gap_date||'No previsto')+'</p>'+
 '<h3>Advertencias y alcance</h3>'+d.warnings.map(x=>'<p class="notice">'+esc(x)+'</p>').join('')+'<p>Tablas en pantalla limitadas a 20 terceros por dirección y 200 vencimientos; el informe exporta todos dentro de los límites.</p>',null);
 $('save').classList.add('hidden');prefill({...f,minimum:f.minimum/100});
 $('f_year_id').onchange=()=>{const z=o.years.find(z=>z.id===Number($('f_year_id').value));$('f_cutoff').value=today<z.end_date?today:z.end_date};
 $('dashboardrefresh').onclick=()=>{if(!$('form').reportValidity())return;try{const x=Object.fromEntries(new FormData($('form')));financialDashboard(base,o,{year_id:Number(x.year_id),cutoff:x.cutoff,soon:Number(x.soon),minimum:bankCents(x.minimum),concentration_pct:Number(x.concentration_pct),stale_days:Number(x.stale_days)})}catch(e){toast(e.message)}};
 const names={sin_fecha:'Sin fecha',no_vencido:'No vencido','1_30':'1–30 días','31_60':'31–60 días','61_90':'61–90 días',mas_90:'Más de 90 días'},max=Math.max(1,...Object.values(v.aging),...Object.values(c.aging));
 $('dashboardaging').innerHTML='<div style="display:grid;gap:8px">'+Object.keys(names).map(k=>'<div><strong>'+names[k]+'</strong><div style="display:flex;align-items:center;gap:8px"><div style="background:#148a91;height:9px;width:'+Math.round(v.aging[k]/max*65)+'%"></div><span>Cobros '+eur(v.aging[k])+'</span></div><div style="display:flex;align-items:center;gap:8px"><div style="background:#64748b;height:9px;width:'+Math.round(c.aging[k]/max*65)+'%"></div><span>Pagos '+eur(c.aging[k])+'</span></div></div>').join('')+'</div>';
 const a=[l.opening,...l.daily.map(x=>x.balance)],lo=Math.min(...a,f.minimum),hi=Math.max(...a,f.minimum),scale=n=>145-120*(n-lo)/(hi-lo||1),points=a.map((n,i)=>(15+570*i/(a.length-1))+','+scale(n)).join(' ');
 $('dashboardchart').innerHTML='<svg viewBox="0 0 600 165" role="img" aria-label="Previsión a 30 días" style="width:100%;max-height:220px"><line x1="15" x2="585" y1="'+scale(f.minimum)+'" y2="'+scale(f.minimum)+'" stroke="#dc2626" stroke-dasharray="5 5"/><polyline points="'+points+'" fill="none" stroke="#148a91" stroke-width="2.5"/><text x="15" y="12" fill="currentColor" font-size="10">'+esc(eur(hi))+'</text><text x="15" y="158" fill="currentColor" font-size="10">'+esc(eur(lo))+'</text></svg>';
 for(const format of ['xlsx','pdf'])$('dashboard'+format).onclick=async()=>{try{const r=await fetch('/api'+path+'/export'+trialQuery({...f,format}),{cache:'no-store'});if(!r.ok)throw Error('No se pudo exportar el informe; revisa el límite de filas');const b=await r.blob();if(base!==p())return;const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download='ERP360-direccion-financiera.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
}catch(e){toast(e.message)}}

async function treasuryReadiness(base){const token=++modalGeneration;try{
 const d=await api(base+'/treasury/readiness');if(base!==p()||token!==modalGeneration)return;
 const names={accounts:'Cuentas',portfolio:'Facturas admitidas',receipts:'Cobros y rectificaciones',payments:'Pagos y rectificaciones',statements:'Extractos',reconciliations:'Grupos de conciliación',batches:'Remesas',forecasts:'Previsiones archivadas'};
 modal('Estado de preparación de Tesorería','<p class="notice">BETA · NO APTA PARA PRODUCCIÓN · Operaciones bancarias reales deshabilitadas.</p><p>'+esc(d.note)+'</p>'+
 table(['Registro','Número'],Object.entries(d.counts).map(([k,v])=>[esc(names[k]||k),v]))+'<h3>Requisitos pendientes</h3>'+d.blockers.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');
}catch(e){toast(e.message)}}

function mountHrDirectory(base,o,first,allow){
 const host=$('hrdirectory');host.innerHTML='<div class="tabletools"><input type="search" aria-label="Buscar trabajador" placeholder="Código, nombre o apellidos" maxlength="150"><select aria-label="Estado del trabajador"><option value="all">Todos</option><option value="active">Activos</option><option value="inactive">Inactivos</option></select><button class="mini" type="button" aria-label="Página anterior">‹</button><button class="mini" type="button" aria-label="Página siguiente">›</button><span class="tablecount" aria-live="polite"></span></div><div id="hrlist"></div>';
 const input=host.querySelector('input'),state=host.querySelector('select'),[prev,next]=host.querySelectorAll('button'),count=host.querySelector('.tablecount'),out=host.querySelector('#hrlist');
 let offset=0,serial=0,total=0,delay=null;
 const valid=()=>host.isConnected&&base===p()&&active==='Recursos humanos';
 function draw(d){offset=d.offset;total=d.total;count.textContent=total?(offset+1)+'–'+Math.min(offset+d.items.length,total)+' de '+total:'Sin registros';prev.disabled=offset===0;next.disabled=offset+d.limit>=total;
 out.innerHTML=table(['Código','Nombre y apellidos','Centro','Departamento','Puesto','Estado','Ficha'],d.items.map(w=>[esc(w.code),esc(w.given_name+' '+w.surnames),esc(w.center_name),esc(w.department_name),esc(w.position_name),status(w.active),'<button class="mini" data-hr-worker="'+w.id+'">Ver trabajador</button>']));
 out.querySelector('.tablewrap').dataset.server='1';
 out.querySelectorAll('[data-hr-worker]').forEach(b=>b.onclick=async()=>{try{const token=++modalGeneration,x=await api(base+'/hr/workers/'+b.dataset.hrWorker);if(base===p()&&token===modalGeneration)hrWorkerEdit(base,o,x.worker,x.history,allow)}catch(e){toast(e.message)}});
 }
 async function load(){if(!valid())return;const token=++serial;try{const d=await api(base+'/hr/workers?'+new URLSearchParams({q:input.value,state:state.value,offset:String(offset),limit:'100'}));if(valid()&&token===serial)draw(d)}catch(e){if(valid())toast(e.message)}}
 input.oninput=()=>{++serial;clearTimeout(delay);offset=0;delay=setTimeout(load,180)};state.onchange=()=>{offset=0;load()};prev.onclick=()=>{offset=Math.max(0,offset-100);load()};next.onclick=()=>{if(offset+100<total){offset+=100;load()}};draw(first);
}
function hrOrganization(base,o,kind,allow){
 const isDep=kind==='departments',title=isDep?'Departamentos':'Puestos',items=o[kind];
 modal(title,(allow?'<button type="button" class="primary" id="hrorgnew">'+(isDep?'Nuevo departamento':'Nuevo puesto')+'</button>':'')+
 table(isDep?['Código','Nombre','Estado','Ficha']:['Código','Nombre','Departamento','Estado','Ficha'],items.map(x=>[esc(x.code),esc(x.name),...(isDep?[]:[esc(x.department_name)]),status(x.active),'<button type="button" class="mini" data-hr-org="'+x.id+'">Ver ficha</button>'])),null);
 $('save').classList.add('hidden');if($('hrorgnew'))$('hrorgnew').onclick=()=>hrOrgEdit(base,o,kind,null,allow);
 $('fields').querySelectorAll('[data-hr-org]').forEach(b=>b.onclick=()=>hrOrgEdit(base,o,kind,items.find(x=>x.id===Number(b.dataset.hrOrg)),allow));
}
function hrOrgEdit(base,o,kind,x,allow){
 const dep=kind==='departments';if(!dep&&!x&&!o.departments.some(d=>d.active)){toast('Crea primero un departamento activo');return}
 modal((x?'Ficha de ':'Nuevo ')+(dep?'departamento':'puesto'),(x?'<p>Código: '+esc(x.code)+'</p>':field('code','Código interno','text',true,'maxlength="40"'))+
 field('name','Denominación','text',true,'maxlength="150"')+
 (!dep?(x?'<p>Departamento: '+esc(x.department_name)+'</p>':select('department_id','Departamento',o.departments.filter(d=>d.active).map(d=>[d.id,d.code+' · '+d.name]))):'')+
 select('active','Estado',[['1','Activo'],['0','Inactivo']]),allow?f=>{const d={...f,active:f.active==='1'};if(!dep&&!x)d.department_id=Number(f.department_id);if(x)d.revision=x.revision;return api(base+'/hr/'+kind+(x?'/'+x.id:''),x?'PUT':'POST',d)}:null);
 if(x)prefill({...x,active:x.active?'1':'0'});if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
}
function hrWorkerEdit(base,o,x,h,allow){
 const centers=o.centers.filter(z=>z.active||z.id===x?.center_id),positions=o.positions.filter(z=>z.active||z.id===x?.position_id);
 if(!x&&(!centers.length||!positions.length)){toast('Crea primero un centro y un puesto activo');return}
 modal(x?'Trabajador · '+x.code:'Nuevo trabajador','<p class="notice">Directorio profesional; no implica alta laboral. No introduzcas información personal sensible.</p>'+
 (x?'<p>Código interno: '+esc(x.code)+'</p>':'')+recordSection('Identificación profesional',(x?'':field('code','Código interno','text',true,'maxlength="40"'))+field('given_name','Nombre','text',true,'maxlength="100"')+field('surnames','Apellidos','text',true,'maxlength="150"'))+
 recordSection('Contacto profesional',field('work_email','Correo profesional','email',false,'maxlength="254"')+field('work_phone','Teléfono profesional','tel',false,'maxlength="40"'))+
 recordSection('Asignación organizativa',select('center_id','Centro principal',centers.map(z=>[z.id,z.code+' · '+z.name+(z.active?'':' (inactivo)')]))+
 select('position_id','Puesto',positions.map(z=>[z.id,z.department_name+' / '+z.name+(z.active?'':' (inactivo)')]))+
 select('active','Estado administrativo',[['1','Activo'],['0','Inactivo']]))+recordSection('Trazabilidad',field('reason','Motivo de la revisión','text',true,'maxlength="200"'))+
 (x?'<div class="actionbar"><button type="button" class="mini" id="hrcontracts">Contratos internos</button><button type="button" class="mini" id="hrleaveworker">Vacaciones y ausencias</button><button type="button" class="mini" id="hrscheduleworker">Turnos planificados</button><button type="button" class="mini" id="hrattendance">Registro de jornada</button><button type="button" class="mini" id="hrportal">Cuenta del portal</button>'+(access('rrhh_privado')?'<button type="button" class="mini" id="hrprivate">Expediente confidencial</button><button type="button" class="mini" id="hrdocs">Documentación laboral</button>':'')+'</div>':'')+
 '<h3>Historial de asignaciones</h3>'+table(['Revisión','Fecha de registro','Centro','Departamento','Puesto','Estado','Motivo'],h.map(v=>[v.revision,esc(v.created),esc(v.center_name),esc(v.department_name),esc(v.position_name),status(v.active),esc(v.reason)])),
 allow?f=>api(base+'/hr/workers'+(x?'/'+x.id:''),x?'PUT':'POST',{...f,active:f.active==='1',center_id:Number(f.center_id),position_id:Number(f.position_id),...(x?{revision:x.revision}:{})}):null,'record');
 if(x)prefill({...x,active:x.active?'1':'0'});if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
 if(x){$('hrcontracts').onclick=()=>hrContracts(base,x,allow);$('hrleaveworker').onclick=()=>hrLeave(base,x,allow);$('hrscheduleworker').onclick=()=>hrSchedules(base,x,o.centers,allow);$('hrattendance').onclick=()=>hrAttendance(base,x,allow);$('hrportal').onclick=()=>hrPortalAccount(base,x,allow)}
 if(x&&$('hrprivate')){$('hrprivate').onclick=()=>hrPrivate(base,x,allow&&access('rrhh_privado',true));$('hrdocs').onclick=()=>hrDocuments(base,x,allow&&access('rrhh_privado',true))}
}

async function hrContracts(base,w,allow,offset=0){
 const token=++modalGeneration;
 try{
 const d=await api(base+'/hr/contracts?'+new URLSearchParams({worker_id:String(w.id),offset:String(offset),limit:'50'}));
 if(base!==p()||token!==modalGeneration)return;
 const states={draft:'Borrador',recorded:'Registrado internamente',cancelled:'Descartado'};
 modal('Contratos internos · '+w.code,'<p class="notice">Solo datos ficticios. El registro no comunica ni formaliza contratos laborales. No incluyas identificadores personales.</p>'+
 (allow&&w.active?'<button type="button" class="primary" id="hrcontractnew">Nuevo borrador</button>':'')+
 table(['Código','Modalidad interna','Inicio','Fin','Horas/semana','Estado','Ficha'],d.items.map(x=>[esc(x.code),esc(x.kind),esc(x.start_date),esc(x.end_date||'—'),(x.weekly_minutes/60).toLocaleString('es-ES'),esc(states[x.state]),'<button type="button" class="mini" data-contract="'+x.id+'">Ver contrato</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrcontractprev">Anterior</button><button type="button" class="mini" id="hrcontractnext">Siguiente</button><span>'+d.total+' registros</span></div>',null);
 $('save').classList.add('hidden');
 $('hrcontractprev').disabled=offset===0;$('hrcontractnext').disabled=offset+50>=d.total;
 $('hrcontractprev').onclick=()=>hrContracts(base,w,allow,Math.max(0,offset-50));
 $('hrcontractnext').onclick=()=>hrContracts(base,w,allow,offset+50);
 if($('hrcontractnew'))$('hrcontractnew').onclick=()=>hrContractNew(base,w);
 $('fields').querySelectorAll('[data-contract]').forEach(b=>b.onclick=()=>hrContractDetail(base,w,Number(b.dataset.contract),allow));
 }catch(e){if(base===p())toast(e.message)}
}
function hrContractNew(base,w){
 modal('Nuevo borrador contractual','<p class="notice">Datos internos de prueba, sin validez legal. Los campos serán inmutables: descarta el borrador y crea otro si necesitas corregirlo.</p>'+
 recordSection('Identificación contractual',field('code','Código interno','text',true,'maxlength="40"')+field('kind','Modalidad descriptiva (no código oficial)','text',true,'maxlength="80"'))+
 recordSection('Vigencia y jornada',field('start_date','Inicio','date')+field('end_date','Fin previsto','date',false)+
 field('weekly_minutes','Jornada semanal en minutos (40 h = 2400)','number',true,'min="1" max="10080" step="1"'))+
 recordSection('Trazabilidad',field('reason','Motivo del registro','text',true,'maxlength="200"')),
 f=>api(base+'/hr/contracts','POST',{...f,worker_id:w.id,weekly_minutes:Number(f.weekly_minutes)}),'record');
}
async function hrContractDetail(base,w,id,allow){
 const token=++modalGeneration;
 try{
 const d=await api(base+'/hr/contracts/'+id);if(base!==p()||token!==modalGeneration)return;
 const x=d.contract,states={draft:'Borrador',recorded:'Registrado internamente',cancelled:'Descartado'};
 const write=allow&&x.state==='draft';
 modal('Contrato · '+x.code,'<p class="notice">Registro interno, no comunicación a organismos públicos.</p>'+
 table(['Dato','Valor'],[['Modalidad',esc(x.kind)],['Inicio',esc(x.start_date)],['Fin',esc(x.end_date||'—')],['Minutos semanales',x.weekly_minutes],['Estado',esc(states[x.state])]])+
 '<h3>Historial</h3>'+table(['Revisión','Estado','Motivo','Fecha'],d.history.map(e=>[e.revision,esc(states[e.state]),esc(e.reason),esc(e.created)]))+
 (x.state==='recorded'?'<button type="button" class="primary" id="hrlifecycle">Ciclo de vida contractual</button>':'')+
 (write?select('state','Operación',[['recorded','Registrar internamente'],['cancelled','Descartar borrador']])+field('reason','Motivo','text',true,'maxlength="200"'):''),
 write?f=>api(base+'/hr/contracts/'+id+'/transition','POST',{...f,revision:x.revision}):null);
 if(!write)$('save').classList.add('hidden');
 if($('hrlifecycle'))$('hrlifecycle').onclick=()=>hrLifecycle(base,id,allow);
 }catch(e){if(base===p())toast(e.message)}
}

async function hrPrivate(base,w,allow){
 const token=++modalGeneration,path=base+'/hr/workers/'+w.id+'/private';
 try{
 const st=await api(path+'/status');if(base!==p()||token!==modalGeneration)return;
 if(!st.configured){modal('Expediente confidencial','<p class="notice">Laboratorio deshabilitado. La clave debe configurarse localmente. No introduzcas datos reales.</p>',null);$('save').classList.add('hidden');return}
 if(!confirm('Consulta confidencial de prueba. Se registrará el acceso. ¿Continuar?'))return;
 const d=await api(path);if(base!==p()||token!==modalGeneration)return;
 modal('Expediente confidencial · '+w.code,'<div data-private-form><p class="notice">SOLO DATOS FICTICIOS. Sin validación oficial ni uso en producción.</p>'+
 select('document_type','Tipo de documento',[['','Sin documento'],['DNI','DNI'],['NIE','NIE'],['PASAPORTE','Pasaporte'],['OTRO','Otro']]).replace(' required','')+
 field('document_number','Número de documento','text',false,'maxlength="40" autocomplete="off"')+
 field('social_security','Identificador Seguridad Social','text',false,'maxlength="30" autocomplete="off"')+
 field('address','Domicilio','text',false,'maxlength="300" autocomplete="off"')+
 field('iban','Cuenta bancaria','text',false,'maxlength="40" autocomplete="off"')+'</div>',
 allow?f=>api(path,'PUT',{revision:d.revision,data:f}):null);
 prefill(d.data);if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
 }catch(e){if(base===p())toast(e.message)}
}

async function hrLifecycle(base,id,allow,cutoff=''){
 const token=++modalGeneration;
 try{
 const d=await api(base+'/hr/contracts/'+id+'/lifecycle'+(cutoff?'?as_of='+encodeURIComponent(cutoff):''));
 if(base!==p()||token!==modalGeneration)return;
 const x=d.contract,z=d.planned,v=d.current,labels={extension:'Prórroga',hours:'Jornada',category:'Categoría',termination:'Finalización'};
 modal('Ciclo de vida · '+x.code,'<p class="notice">Registro interno de ensayo; sin comunicación oficial. Los cambios se conservan de forma inmutable.</p>'+
 field('as_of','Consultar a fecha','date')+'<button type="button" class="mini" id="hrliferefresh">Consultar</button>'+
 '<h3>Condiciones a la fecha consultada</h3>'+(v?table(['Fin','Horas/semana','Categoría','Situación'],[[esc(v.end_date||'Indefinido'),(v.weekly_minutes/60).toLocaleString('es-ES'),esc(v.category||'Sin informar'),v.terminated?'Finalización registrada':v.end_date&&d.as_of>v.end_date?'Fin previsto superado':'Sin finalización registrada']]):'<p>Anterior al inicio del contrato.</p>')+
 '<h3>Últimas condiciones planificadas</h3>'+table(['Fin','Horas/semana','Categoría'],[[esc(z.end_date||'Indefinido'),(z.weekly_minutes/60).toLocaleString('es-ES'),esc(z.category||'Sin informar')]])+
 '<h3>Historial de modificaciones</h3>'+table(['N.º','Fecha efectos','Tipo','Fin resultante','Horas/semana','Categoría','Motivo'],d.history.map(e=>[e.ordinal,esc(e.effective),esc(labels[e.kind]),esc(e.end_date||'—'),(e.weekly_minutes/60).toLocaleString('es-ES'),esc(e.category||'—'),esc(e.reason)]))+
 (allow&&!z.terminated&&x.state==='recorded'?'<button type="button" class="primary" id="hrchange">Registrar modificación</button>':''),null);
 $('save').classList.add('hidden');prefill({as_of:d.as_of});$('hrliferefresh').onclick=()=>hrLifecycle(base,id,allow,$('f_as_of').value);
 if($('hrchange'))$('hrchange').onclick=()=>hrChange(base,id,z);
 }catch(e){if(base===p())toast(e.message)}
}
function hrChange(base,id,z){
 modal('Registrar modificación contractual','<p class="notice">El evento será inmutable. Comprueba los datos antes de guardar. No tiene validez oficial.</p>'+
 select('kind','Operación',[...(z.end_date?[['extension','Prórroga']]:[]),['hours','Cambio de jornada'],['category','Cambio de categoría'],['termination','Finalización']])+
 field('effective','Fecha de efectos','date')+
 '<div id="changeend">'+field('end_date','Nuevo fin','date',false)+'</div><div id="changehours">'+field('weekly_minutes','Nueva jornada semanal en minutos','number',false,'min="1" max="10080" step="1"')+'</div><div id="changecategory">'+field('category','Categoría descriptiva','text',false,'maxlength="150"')+'</div>'+
 field('reason','Motivo','text',true,'maxlength="200"'),
 f=>api(base+'/hr/contracts/'+id+'/lifecycle','POST',{kind:f.kind,effective:f.effective,ordinal:z.ordinal,reason:f.reason,...(f.kind==='extension'?{end_date:f.end_date}:f.kind==='hours'?{weekly_minutes:Number(f.weekly_minutes)}:f.kind==='category'?{category:f.category}:{})}));
 const toggle=()=>{for(const [id,k,n] of [['changeend','extension','end_date'],['changehours','hours','weekly_minutes'],['changecategory','category','category']]){const show=$('f_kind').value===k;$(id).classList.toggle('hidden',!show);$('f_'+n).disabled=!show;$('f_'+n).required=show}};
 $('f_kind').onchange=toggle;toggle();$('f_effective').min=z.effective;if(z.end_date)$('f_effective').max=z.end_date;
}
async function hrExpirations(base,offset=0,cutoff='',days=30){
 const token=++modalGeneration;
 try{
 const query=new URLSearchParams({offset:String(offset),limit:'50',days:String(days)});if(cutoff)query.set('as_of',cutoff);
 const d=await api(base+'/hr/contract-expirations?'+query);if(base!==p()||token!==modalGeneration)return;
 modal('Vencimientos contractuales','<p class="notice">Previsión interna según las últimas condiciones registradas; incluye finalizaciones planificadas.</p>'+
 field('as_of','Desde','date')+field('days','Días de horizonte','number',true,'min="1" max="365"')+
 '<button type="button" class="mini" id="hrexprefresh">Actualizar</button>'+
 table(['Contrato','Trabajador','Fin previsto','Tipo'],d.items.map(x=>[esc(x.code),esc(x.worker_code+' · '+x.given_name+' '+x.surnames),esc(x.end_date),x.terminated?'Finalización registrada':'Fin previsto']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrexpprev">Anterior</button><button type="button" class="mini" id="hrexpnext">Siguiente</button><span>'+d.total+' registros</span></div>',null);
 $('save').classList.add('hidden');prefill({as_of:d.as_of,days});$('hrexprefresh').onclick=()=>{if($('form').reportValidity())hrExpirations(base,0,$('f_as_of').value,Number($('f_days').value))};
 $('hrexpprev').disabled=offset===0;$('hrexpnext').disabled=offset+50>=d.total;
 $('hrexpprev').onclick=()=>hrExpirations(base,Math.max(0,offset-50),d.as_of,days);$('hrexpnext').onclick=()=>hrExpirations(base,offset+50,d.as_of,days);
 }catch(e){if(base===p())toast(e.message)}
}

const hrLeaveLabels={vacation:'Vacaciones',permission:'Permiso',absence:'Ausencia'};
const hrLeaveStates={pending:'Pendiente',approved:'Aprobada',rejected:'Denegada',cancelled:'Cancelada'};
async function hrLeave(base,w,allow,year='',state='all',offset=0){
 const token=++modalGeneration;
 try{
 const query=new URLSearchParams({state,offset:String(offset),limit:'50'});
 if(w)query.set('worker_id',w.id);if(year)query.set('year',year);
 const d=await api(base+'/hr/leave?'+query);if(base!==p()||token!==modalGeneration)return;
 modal(w?'Vacaciones y ausencias · '+w.code:'Vacaciones y ausencias','<p class="notice">Planificación interna de prueba. Días naturales; no incluir datos médicos.</p>'+
 field('year','Ejercicio (vacío = todos)','number',false,'min="1900" max="9999" step="1"')+
 select('state','Estado',[['all','Todos'],...Object.entries(hrLeaveStates)])+
 '<div class="actionbar"><button type="button" class="mini" id="hrleaverefresh">Filtrar</button>'+
 (w?'<button type="button" class="mini" id="hrleavebalance">Saldo anual</button>':'')+
 (w&&w.active&&allow?'<button type="button" class="primary" id="hrleavenew">Nueva solicitud</button>':'')+'</div>'+
 table(['Trabajador','Tipo','Inicio','Fin','Días','Estado','Ficha'],d.items.map(x=>[esc(x.worker_code+' · '+x.given_name+' '+x.surnames),esc(hrLeaveLabels[x.kind]),esc(x.start_date),esc(x.end_date),x.days,esc(hrLeaveStates[x.state]),'<button type="button" class="mini" data-leave="'+x.id+'">Ver solicitud</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrleaveprev">Anterior</button><button type="button" class="mini" id="hrleavenext">Siguiente</button><span>'+d.total+' registros</span></div>',null);
 $('save').classList.add('hidden');prefill({year,state});$('hrleaverefresh').onclick=()=>{if($('form').reportValidity())hrLeave(base,w,allow,$('f_year').value,$('f_state').value)};
 $('hrleaveprev').disabled=offset===0;$('hrleavenext').disabled=offset+50>=d.total;
 $('hrleaveprev').onclick=()=>hrLeave(base,w,allow,year,state,Math.max(0,offset-50));$('hrleavenext').onclick=()=>hrLeave(base,w,allow,year,state,offset+50);
 if($('hrleavebalance'))$('hrleavebalance').onclick=()=>hrLeaveBalance(base,w,allow,Number($('f_year').value)||new Date().getFullYear());
 if($('hrleavenew'))$('hrleavenew').onclick=()=>hrLeaveNew(base,w);
 $('fields').querySelectorAll('[data-leave]').forEach(b=>b.onclick=()=>hrLeaveDetail(base,Number(b.dataset.leave),allow));
 }catch(e){if(base===p())toast(e.message)}
}
function hrLeaveNew(base,w){
 modal('Nueva solicitud de ausencia','<p class="notice">Solo planificación ficticia. Se computan días naturales inclusive; divide los períodos entre ejercicios.</p>'+
 select('kind','Tipo',Object.entries(hrLeaveLabels))+field('start_date','Inicio','date')+field('end_date','Fin','date'),
 f=>api(base+'/hr/leave','POST',{...f,worker_id:w.id}));
}
async function hrLeaveBalance(base,w,allow,year){
 const token=++modalGeneration;
 try{
 const path=base+'/hr/workers/'+w.id+'/leave-balance/'+year,d=await api(path);
 if(base!==p()||token!==modalGeneration)return;
 modal('Saldo anual · '+w.code+' · '+year,'<p class="notice">Cupo manual de días naturales. Las solicitudes pendientes no reservan saldo.</p>'+
 table(['Asignados','Aprobados','Pendientes','Disponibles'],[[d.configured?d.allowance:'Sin configurar',d.approved,d.pending,d.available]])+
 (allow?field('days','Cupo anual total','number',true,'min="'+d.approved+'" max="366" step="1"'):''),
 allow?f=>api(path,'PUT',{days:Number(f.days),revision:d.revision}):null);
 if(allow)prefill({days:d.allowance});else $('save').classList.add('hidden');
 }catch(e){if(base===p())toast(e.message)}
}
async function hrLeaveDetail(base,id,allow){
 const token=++modalGeneration,path=base+'/hr/leave/'+id;
 try{
 const d=await api(path);if(base!==p()||token!==modalGeneration)return;
 const x=d.request,a=d.balance,opts=x.state==='pending'?[['approved','Aprobar'],['rejected','Denegar'],['cancelled','Cancelar']]:x.state==='approved'?[['cancelled','Cancelar aprobación']]:[];
 const write=allow&&opts.length>0;
 modal('Solicitud de ausencia · '+id,'<p class="notice">Registro interno, no comunica bajas ni acredita derechos laborales.</p>'+
 table(['Tipo','Inicio','Fin','Días','Estado'],[[esc(hrLeaveLabels[x.kind]),esc(x.start_date),esc(x.end_date),x.days,esc(hrLeaveStates[x.state])]])+
 (x.kind==='vacation'?table(['Cupo','Aprobados','Disponibles'],[[a.configured?a.allowance:'Sin configurar',a.approved,a.available]]):'')+
 '<h3>Historial</h3>'+table(['Revisión','Estado','Usuario','Fecha'],d.history.map(e=>[e.revision,esc(hrLeaveStates[e.state]),e.actor,esc(e.created)]))+
 (write?select('state','Resolución',opts):''),write?f=>api(path+'/transition','POST',{state:f.state,revision:x.revision}):null);
 if(!write)$('save').classList.add('hidden');
 }catch(e){if(base===p())toast(e.message)}
}

function hrMonth(){
 const d=new Date(),y=d.getFullYear(),m=d.getMonth()+1,p=String(m).padStart(2,'0');
 return [y+'-'+p+'-01',y+'-'+p+'-'+new Date(y,m,0).getDate()];
}
function hrTime(n){return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')}
function hrMinutes(t){const [h,m]=t.split(':').map(Number);return h*60+m}
async function hrSchedules(base,w,centers,allow,start='',end='',center='',offset=0){
 if(!start||!end)[start,end]=hrMonth();
 const token=++modalGeneration;
 try{
 const query=new URLSearchParams({start,end,offset:String(offset),limit:'50'});
 if(w)query.set('worker_id',w.id);if(center)query.set('center_id',center);
 const d=await api(base+'/hr/schedules?'+query);if(base!==p()||token!==modalGeneration)return;
 modal(w?'Turnos planificados · '+w.code:'Planificación laboral','<p class="notice">Planificación interna. Horas previstas, no fichajes reales. Los turnos nocturnos se dividen en dos fechas.</p>'+
 field('start','Desde','date')+field('end','Hasta','date')+select('center','Centro',[['','Todos'],...centers.map(z=>[z.id,z.code+' · '+z.name])]).replace(' required','')+
 '<div class="actionbar"><button type="button" class="mini" id="hrschedrefresh">Filtrar</button>'+
 (w&&w.active&&allow?'<button type="button" class="primary" id="hrschednew">Nuevo tramo</button>':'')+
 '<button type="button" class="mini" id="hrcalendar">Calendario del centro</button></div>'+
 '<h3>Horas previstas: '+esc((d.planned_minutes/60).toLocaleString('es-ES',{maximumFractionDigits:2}))+'</h3>'+
 table(['Fecha','Trabajador','Centro','Inicio','Fin','Estado','Acción'],d.items.map(x=>[esc(x.day),esc(x.worker_code+' · '+x.given_name+' '+x.surnames),esc(x.center_name),hrTime(x.start_min),hrTime(x.end_min),x.state==='planned'?'Planificado':'Cancelado',allow&&x.state==='planned'?'<button type="button" class="mini" data-shift="'+x.id+'">Cancelar tramo</button>':'—']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrschedprev">Anterior</button><button type="button" class="mini" id="hrschednext">Siguiente</button><span>'+d.total+' registros</span></div>',null);
 $('save').classList.add('hidden');prefill({start,end,center});$('hrschedrefresh').onclick=()=>{if($('form').reportValidity())hrSchedules(base,w,centers,allow,$('f_start').value,$('f_end').value,$('f_center').value)};
 $('hrschedprev').disabled=offset===0;$('hrschednext').disabled=offset+50>=d.total;
 $('hrschedprev').onclick=()=>hrSchedules(base,w,centers,allow,start,end,center,Math.max(0,offset-50));$('hrschednext').onclick=()=>hrSchedules(base,w,centers,allow,start,end,center,offset+50);
 if($('hrschednew'))$('hrschednew').onclick=()=>hrScheduleNew(base,w);
 $('hrcalendar').onclick=()=>{const z=Number($('f_center').value)||w?.center_id;if(!z){toast('Selecciona un centro');return}hrCalendar(base,z,centers,allow,$('f_start').value,$('f_end').value)};
 $('fields').querySelectorAll('[data-shift]').forEach(b=>b.onclick=()=>{const x=d.items.find(v=>v.id===Number(b.dataset.shift));modal('Cancelar tramo','<p>Confirma la cancelación del tramo de '+esc(x.day)+' de '+hrTime(x.start_min)+' a '+hrTime(x.end_min)+'.</p>',()=>api(base+'/hr/schedules/'+x.id+'/cancel','POST',{revision:x.revision}))});
 }catch(e){if(base===p())toast(e.message)}
}
function hrScheduleNew(base,w){
 modal('Nuevo tramo de trabajo','<p class="notice">Centro actual del trabajador. Para finalizar a medianoche marca la opción correspondiente.</p>'+
 field('day','Fecha','date')+field('start','Inicio','time')+field('end','Fin','time',false)+
 select('midnight','Finaliza a medianoche',[['no','No'],['yes','Sí']]),
 f=>api(base+'/hr/schedules','POST',{worker_id:w.id,center_id:w.center_id,day:f.day,start_min:hrMinutes(f.start),end_min:f.midnight==='yes'?1440:hrMinutes(f.end)}));
 const toggle=()=>{$('f_end').disabled=$('f_midnight').value==='yes';$('f_end').required=!$('f_end').disabled};$('f_midnight').onchange=toggle;toggle();
}
async function hrCalendar(base,z,centers,allow,start,end){
 const token=++modalGeneration;
 try{
 const q=new URLSearchParams({center_id:String(z),start,end}),d=await api(base+'/hr/calendar-days?'+q);if(base!==p()||token!==modalGeneration)return;
 const name=centers.find(x=>x.id===z)?.name||String(z);
 modal('Calendario · '+name,'<p class="notice">Fechas especiales configuradas manualmente. No equivale al calendario laboral oficial.</p>'+
 (allow?'<button type="button" class="primary" id="hrdaynew">Nueva fecha especial</button>':'')+
 table(['Fecha','Descripción','Estado','Acción'],d.map(x=>[esc(x.day),esc(x.label),x.closed?'Cerrado':'Abierto',allow?'<button type="button" class="mini" data-day="'+x.day+'">Editar fecha</button>':'—'])),null);
 $('save').classList.add('hidden');
 if($('hrdaynew'))$('hrdaynew').onclick=()=>hrCalendarEdit(base,z,null);
 $('fields').querySelectorAll('[data-day]').forEach(b=>b.onclick=()=>hrCalendarEdit(base,z,d.find(x=>x.day===b.dataset.day)));
 }catch(e){if(base===p())toast(e.message)}
}
function hrCalendarEdit(base,z,x){
 modal(x?'Editar fecha especial':'Nueva fecha especial',field('day','Fecha','date')+field('label','Descripción','text',true,'maxlength="100"')+select('closed','Estado',[['yes','Centro cerrado'],['no','Centro abierto']]),
 f=>api(base+'/hr/calendar-days','PUT',{center_id:z,day:x?x.day:f.day,label:f.label,closed:f.closed==='yes',revision:x?x.revision:-1}));
 if(x){prefill({day:x.day,label:x.label,closed:x.closed?'yes':'no'});$('f_day').disabled=true}
}

const hrAttendanceLabels={in:'Entrada',out:'Salida',pause:'Inicio de pausa',resume:'Fin de pausa'};
async function hrAttendance(base,w,allow,offset=0){
 const token=++modalGeneration,path=base+'/hr/workers/'+w.id+'/attendance';
 try{
 const d=await api(path+'?limit=50&offset='+offset);if(base!==p()||token!==modalGeneration)return;
 const labels={out:'Fuera de jornada',in:'En jornada',resume:'En jornada',pause:'En pausa'};
 modal('Registro de jornada · '+w.code,'<p class="notice">Laboratorio: fichajes por responsable de RRHH, con hora del servidor. No acredita cumplimiento laboral.</p>'+
 '<h3>'+labels[d.state.kind]+'</h3>'+
 '<div class="actionbar">'+(allow?d.state.next.filter(k=>k!=='in'||w.active).map(k=>'<button type="button" class="primary" data-punch="'+k+'">'+hrAttendanceLabels[k]+'</button>').join(''):'')+
 '<button type="button" class="mini" id="hrattreport">Resumen de jornada</button><button type="button" class="mini" id="hreffective">Horas efectivas y originales</button></div>'+
 table(['N.º','Evento','Fecha y hora UTC','Origen','Usuario'],d.items.map(e=>[e.ordinal,esc(hrAttendanceLabels[e.kind]),esc(e.occurred),e.source==='worker'?'Trabajador':'Responsable',e.actor]))+
 '<div class="actionbar"><button type="button" class="mini" id="hrattprev">Anterior</button><button type="button" class="mini" id="hrattnext">Siguiente</button><span>'+d.total+' registros</span></div>',null);
 $('save').classList.add('hidden');
 $('hrattprev').disabled=offset===0;$('hrattnext').disabled=offset+50>=d.total;
 $('hrattprev').onclick=()=>hrAttendance(base,w,allow,Math.max(0,offset-50));$('hrattnext').onclick=()=>hrAttendance(base,w,allow,offset+50);
 $('hrattreport').onclick=()=>hrAttendanceReport(base,w);$('hreffective').onclick=()=>hrEffective(base,w);
 $('fields').querySelectorAll('[data-punch]').forEach(b=>b.onclick=()=>{
 const k=b.dataset.punch,key=Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
 modal('Confirmar fichaje','<p>Registrar '+esc(hrAttendanceLabels[k])+' de '+esc(w.code)+' con la hora actual del servidor. El evento no se podrá editar.</p>',
 ()=>api(path,'POST',{kind:k,ordinal:d.state.ordinal,request_key:key}));
 });
 }catch(e){if(base===p())toast(e.message)}
}
async function hrAttendanceReport(base,w,start='',end='',zone='Atlantic/Canary'){
 if(!start||!end)[start,end]=hrMonth();
 const token=++modalGeneration;
 try{
 const d=await api(base+'/hr/workers/'+w.id+'/attendance-summary?'+new URLSearchParams({start,end,zone}));
 if(base!==p()||token!==modalGeneration)return;
 const hours=n=>(n/3600).toLocaleString('es-ES',{maximumFractionDigits:2});
 modal('Resumen de jornada · '+w.code,'<p class="notice">Comparación orientativa: solo intervalos de trabajo cerrados. No calcula horas extraordinarias ni retribuciones.</p>'+
 field('start','Desde','date')+field('end','Hasta','date')+select('zone','Zona horaria',[['Atlantic/Canary','Canarias'],['Europe/Madrid','Península'],['UTC','UTC']])+
 '<button type="button" class="mini" id="hrattrefresh">Actualizar</button>'+
 table(['Previstas','Registradas (intervalos cerrados)','Diferencia'],[[hours(d.planned_minutes*60)+' h',hours(d.worked_seconds_closed)+' h',hours(d.difference_seconds)+' h']])+
 (d.incomplete_at_cutoff?'<p class="notice">Existe una sesión no finalizada al cierre del período. No interpretar la diferencia como saldo definitivo.</p>':''),null);
 $('save').classList.add('hidden');prefill({start,end,zone});$('hrattrefresh').onclick=()=>{if($('form').reportValidity())hrAttendanceReport(base,w,$('f_start').value,$('f_end').value,$('f_zone').value)};
 }catch(e){if(base===p())toast(e.message)}
}

async function hrPortalAccount(base,w,allow){
 const token=++modalGeneration,path=base+'/hr/workers/'+w.id+'/portal';
 try{
 const d=await api(path);if(base!==p()||token!==modalGeneration)return;
 modal('Cuenta del portal · '+w.code,'<p class="notice">Acceso separado al <a href="/worker" target="_blank" rel="noopener">portal del trabajador</a>. Cada cambio revoca las sesiones anteriores. Solo datos ficticios.</p>'+
 (allow&&d.revision>=0?'<button type="button" class="mini" id="hrportalrevoke">Revocar sesiones</button>':'')+field('username','Usuario','text',true,'minlength="4" maxlength="80" autocomplete="off"')+
 select('enabled','Estado',[['1','Habilitada'],['0','Deshabilitada']])+
 (allow?field('password',d.revision<0?'Contraseña inicial':'Nueva contraseña (vacío = conservar)','password',d.revision<0,'minlength="12" maxlength="128" autocomplete="new-password"'):''),
 allow?f=>api(path,'PUT',{username:f.username,enabled:f.enabled==='1',password:f.password||'',revision:d.revision}):null);
 prefill({username:d.username,enabled:d.enabled?'1':'0'});if($('hrportalrevoke'))$('hrportalrevoke').onclick=()=>modal('Revocar sesiones del portal','<p>El trabajador deberá identificarse nuevamente.</p>',()=>api(path+'/revoke','POST',{}));
 if(!allow){$('save').classList.add('hidden');$('fields').querySelectorAll('input,select').forEach(e=>e.disabled=true)}
 }catch(e){if(base===p())toast(e.message)}
}

async function hrReports(base,centers,start='',end='',zone='Atlantic/Canary',center=''){
 if(!start||!end)[start,end]=hrMonth();
 const token=++modalGeneration;
 try{
 const q=new URLSearchParams({start,end,zone});if(center)q.set('center_id',center);
 const d=await api(base+'/hr/reports?'+q);if(base!==p()||token!==modalGeneration)return;
 const t=d.totals,h=n=>(n/3600).toLocaleString('es-ES',{maximumFractionDigits:2})+' h';
 modal('Informes de RRHH','<p class="notice">Informe interno de ensayo. Plantilla y filtro por centro según asignación actual, no histórica. Ausencias aprobadas en días naturales. Las diferencias no son horas extraordinarias.</p>'+
 field('start','Desde','date')+field('end','Hasta','date')+select('zone','Zona horaria',[['Atlantic/Canary','Canarias'],['Europe/Madrid','Península'],['UTC','UTC']])+
 select('center','Centro actual',[['','Todos'],...centers.map(z=>[z.id,z.code+' · '+z.name])]).replace(' required','')+
 '<div class="actionbar"><button type="button" class="mini" id="hrreportrefresh">Actualizar informe</button><button type="button" class="mini" id="hrreportxlsx">Descargar Excel</button></div>'+
 '<h3>Indicadores</h3>'+table(['Indicador','Valor'],[['Plantilla total',t.workers],['Activos actuales',t.active_workers],['Horas previstas',h(t.planned_minutes*60)],['Horas registradas cerradas',h(t.worked_seconds_closed)],['Diferencia',h(t.difference_seconds)],['Sesiones abiertas al corte',t.incomplete_workers],['Vacaciones aprobadas (días)',t.vacation_days],['Permisos aprobados (días)',t.permission_days],['Ausencias genéricas aprobadas (días)',t.absence_days],['Solicitudes pendientes',t.pending_requests],['Contratos registrados acumulados',t.recorded_contracts],['Fines previstos en período',t.ends_in_period]])+
 '<h3>Detalle por trabajador</h3>'+table(['Código','Trabajador','Centro actual','Previstas','Registradas','Diferencia','Vac.','Perm.','Aus.','Sesión abierta'],d.workers.map(w=>[esc(w.code),esc(w.given_name+' '+w.surnames),esc(w.center),h(w.planned_minutes*60),h(w.worked_seconds_closed),h(w.difference_seconds),w.vacation_days,w.permission_days,w.absence_days,w.incomplete_at_cutoff?'Sí':'No']))+
 '<h3>Vencimientos previstos</h3>'+table(['Trabajador','Contrato','Fecha','Tipo'],d.expirations.map(e=>[esc(e.worker_code),esc(e.code),esc(e.end_date),e.terminated?'Finalización registrada':'Fin previsto'])),null);
 $('save').classList.add('hidden');prefill({start,end,zone,center});
 $('hrreportrefresh').onclick=()=>{if($('form').reportValidity())hrReports(base,centers,$('f_start').value,$('f_end').value,$('f_zone').value,$('f_center').value)};
 $('hrreportxlsx').onclick=async()=>{try{const generation=modalGeneration;const r=await fetch('/api'+base+'/hr/reports/export?'+q,{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok){const e=await r.json().catch(()=>({}));throw Error(e.detail||'Exportación no disponible')}const blob=await r.blob();if(base!==p()||generation!==modalGeneration)return;const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-RRHH-INTERNO.xlsx';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}catch(e){toast(e.message)}};
 }catch(e){if(base===p())toast(e.message)}
}

const hrCorrectionStates={pending:'Pendiente',accepted_for_review:'Admitida a revisión (no aplicada)',rejected:'Denegada'};
const hrCorrectionReasons={time_error:'Error de hora',forgotten_punch:'Error relacionado con olvido',other:'Otro'};
async function hrReadiness(base){
 const token=++modalGeneration;
 try{const d=await api(base+'/hr/readiness');if(base!==p()||token!==modalGeneration)return;
 const counts={workers:'Trabajadores',contracts:'Contratos',leave:'Ausencias',shifts:'Turnos',punches:'Fichajes',portal_accounts:'Cuentas de portal',corrections:'Solicitudes de revisión'};
 const issues={open_sessions:'Sesiones abiertas',pending_corrections:'Solicitudes pendientes',accepted_not_applied:'Admitidas sin aplicar',inactive_open_sessions:'Inactivos con sesión abierta'};
 modal('Estado de preparación de RRHH','<p class="notice">NO APTA PARA PRODUCCIÓN · '+esc(d.note)+'</p><h3>Inventario</h3>'+table(['Registro','Cantidad'],Object.entries(d.counts).map(([k,v])=>[esc(counts[k]),v]))+
 '<h3>Indicadores de revisión</h3>'+table(['Indicador','Cantidad'],Object.entries(d.issues).map(([k,v])=>[esc(issues[k]),v]))+'<h3>Bloqueos pendientes</h3>'+d.blockers.map(x=>'<p class="notice">'+esc(x)+'</p>').join(''),null);
 $('save').classList.add('hidden');
 }catch(e){if(base===p())toast(e.message)}
}
async function hrCorrections(base,allow,state='all',offset=0){
 const token=++modalGeneration;
 try{const d=await api(base+'/hr/corrections?'+new URLSearchParams({state,offset:String(offset),limit:'50'}));if(base!==p()||token!==modalGeneration)return;
 modal('Incidencias de fichaje','<p class="notice">Admitir y aplicar son operaciones separadas. Aplicar rectifica la hora efectiva sin alterar el original.</p>'+
 select('state','Estado',[['all','Todos'],...Object.entries(hrCorrectionStates)])+'<button type="button" class="mini" id="hrcorrfilter">Filtrar</button>'+
 table(['Trabajador','Evento','Original UTC','Propuesta UTC','Motivo','Estado','Acción'],d.items.map(x=>[esc(x.worker_code),esc(hrAttendanceLabels[x.kind]),esc(x.occurred),esc(x.proposed_at),esc(hrCorrectionReasons[x.reason]),esc(x.applied?'Aplicada':x.event_corrected?'Fichaje ya rectificado':hrCorrectionStates[x.state]),allow&&x.state==='pending'?'<button type="button" class="mini" data-corr="'+x.id+'">Revisar</button>':allow&&x.state==='accepted_for_review'&&!x.event_corrected?'<button type="button" class="mini" data-apply="'+x.id+'">Aplicar rectificación</button>':'—']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrcorrprev">Anterior</button><button type="button" class="mini" id="hrcorrnext">Siguiente</button><span>'+d.total+' registros</span></div>',null);
 $('save').classList.add('hidden');prefill({state});$('hrcorrfilter').onclick=()=>hrCorrections(base,allow,$('f_state').value);
 $('hrcorrprev').disabled=offset===0;$('hrcorrnext').disabled=offset+50>=d.total;
 $('hrcorrprev').onclick=()=>hrCorrections(base,allow,state,Math.max(0,offset-50));$('hrcorrnext').onclick=()=>hrCorrections(base,allow,state,offset+50);
 $('fields').querySelectorAll('[data-apply]').forEach(b=>b.onclick=()=>{const x=d.items.find(v=>v.id===Number(b.dataset.apply));modal('Aplicar rectificación','<p class="notice">Se recalcularán los informes con la hora efectiva. El original se conserva. No existe reversión todavía.</p>'+table(['Original UTC','Hora efectiva UTC'],[[esc(x.occurred),esc(x.proposed_at)]]),()=>api(base+'/hr/corrections/'+x.id+'/apply','POST',{revision:x.revision}))});
 $('fields').querySelectorAll('[data-corr]').forEach(b=>b.onclick=()=>{const x=d.items.find(v=>v.id===Number(b.dataset.corr));modal('Revisar incidencia','<p class="notice">La resolución no altera horas ni fichajes originales.</p>'+table(['Original UTC','Propuesta UTC'],[[esc(x.occurred),esc(x.proposed_at)]])+select('state','Resolución',[['accepted_for_review','Admitir a revisión'],['rejected','Denegar']]),f=>api(base+'/hr/corrections/'+x.id+'/review','POST',{revision:x.revision,state:f.state}))});
 }catch(e){if(base===p())toast(e.message)}
}

async function hrEffective(base,w,offset=0){
 const token=++modalGeneration;
 try{const d=await api(base+'/hr/workers/'+w.id+'/effective-attendance?limit=50&offset='+offset);if(base!==p()||token!==modalGeneration)return;
 modal('Horas efectivas · '+w.code,table(['N.º','Evento','Original UTC','Efectiva UTC','Rectificado','QR'],d.items.map(e=>[e.ordinal,esc(hrAttendanceLabels[e.kind]),esc(e.occurred),esc(e.effective_at),e.correction_id?'Sí':'No',e.qr?'Sí':'No']))+
 '<div class="actionbar"><button type="button" class="mini" id="hreffprev">Anterior</button><button type="button" class="mini" id="hreffnext">Siguiente</button></div>',null);$('save').classList.add('hidden');
 $('hreffprev').disabled=offset===0;$('hreffnext').disabled=offset+50>=d.total;
 $('hreffprev').onclick=()=>hrEffective(base,w,Math.max(0,offset-50));$('hreffnext').onclick=()=>hrEffective(base,w,offset+50);
 }catch(e){if(base===p())toast(e.message)}
}

async function hrQrTerminals(base,centers,allow){
 const token=++modalGeneration,path=base+'/hr/qr-terminals';
 try{const d=await api(path);if(base!==p()||token!==modalGeneration)return;
 modal('Terminales QR','<p class="notice">Terminal independiente por centro. La credencial se muestra una sola vez. No es prueba de presencia física. El fichaje directo sigue disponible.</p><p><a href="/terminal" target="_blank" rel="noopener">Abrir terminal en tablet</a></p>'+
 (allow?'<button type="button" class="primary" id="hrqrnew">Crear terminal</button>':'')+
 table(['Terminal','Centro','Estado','Acción'],d.map(x=>[esc(x.label),esc(x.center_name),x.active?'Activo':'Revocado',allow&&x.active?'<button type="button" class="mini" data-revoke-qr="'+x.id+'">Revocar</button>':'—'])),null);
 $('save').classList.add('hidden');
 if($('hrqrnew'))$('hrqrnew').onclick=()=>{modal('Crear terminal QR',select('center_id','Centro',centers.filter(z=>z.active).map(z=>[z.id,z.code+' · '+z.name]))+field('label','Nombre','text',true,'maxlength="80"')+'<button type="button" class="primary" id="hrqrcreate">Generar credencial</button>',null);$('save').classList.add('hidden');
 $('hrqrcreate').onclick=async()=>{if(!$('form').reportValidity())return;const b=$('hrqrcreate');b.disabled=true;const g=modalGeneration;try{const x=await api(path,'POST',{center_id:Number($('f_center_id').value),label:$('f_label').value});if(base!==p()||g!==modalGeneration)return;window.prompt('Copia la credencial del terminal ahora. No volverá a mostrarse.',x.secret);hrQrTerminals(base,centers,allow)}catch(e){if(base===p()&&g===modalGeneration){toast(e.message);b.disabled=false}}}};
 $('fields').querySelectorAll('[data-revoke-qr]').forEach(b=>b.onclick=()=>modal('Revocar terminal','<p>La credencial y todos sus códigos dejarán de funcionar.</p>',()=>api(path+'/'+Number(b.dataset.revokeQr)+'/revoke','POST',{})));
 }catch(e){if(base===p())toast(e.message)}
}

const hrDocLabels={contract:'Contrato',annex:'Anexo',communication:'Comunicación',leave:'Justificante de permiso',certificate:'Certificado',prevention:'Prevención de riesgos',other:'Otro'};
async function hrDocuments(base,w,allow,offset=0){
 const token=++modalGeneration,path=base+'/hr/workers/'+w.id+'/documents';
 try{const d=await api(path+'?limit=50&offset='+offset);if(base!==p()||token!==modalGeneration)return;
 modal('Documentación laboral · '+w.code,'<p class="notice">Custodia cifrada de ensayo. PDF hasta 5 MiB. No introducir datos reales ni documentos médicos. No hay análisis antimalware.</p>'+
 (allow?'<button type="button" class="primary" id="hrdocnew">Añadir PDF</button>':'')+
 table(['Código','Categoría','Última versión','Versión publicada','Acción'],d.items.map(x=>[x.id,esc(hrDocLabels[x.category]),x.latest_version,x.publication.version??'Privada','<button type="button" class="mini" data-hrdoc="'+x.id+'">Versiones</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrdocprev">Anterior</button><button type="button" class="mini" id="hrdocnext">Siguiente</button><span>'+d.total+' registros</span></div>',null);$('save').classList.add('hidden');
 $('hrdocprev').disabled=offset===0;$('hrdocnext').disabled=offset+50>=d.total;
 $('hrdocprev').onclick=()=>hrDocuments(base,w,allow,Math.max(0,offset-50));$('hrdocnext').onclick=()=>hrDocuments(base,w,allow,offset+50);
 if($('hrdocnew'))$('hrdocnew').onclick=()=>hrDocUpload(base,w,allow,null);
 $('fields').querySelectorAll('[data-hrdoc]').forEach(b=>b.onclick=()=>hrDocVersions(base,w,allow,Number(b.dataset.hrdoc)));
 }catch(e){if(base===p())toast(e.message)}
}
function hrDocUpload(base,w,allow,j,expected){
 const path=base+'/hr/workers/'+w.id+'/documents';
 modal(j?'Nueva versión PDF':'Añadir documento PDF',(j?'':select('category','Categoría',Object.entries(hrDocLabels)))+
 '<label>Archivo PDF<input type="file" id="hrdocfile" accept="application/pdf,.pdf" required></label><p class="notice">El archivo se almacena cifrado y no se publica automáticamente.</p><button type="button" class="primary" id="hrdocupload">Guardar cifrado</button>',null);
 $('save').classList.add('hidden');
 $('hrdocupload').onclick=async()=>{if(!$('form').reportValidity())return;const file=$('hrdocfile').files[0];if(!file||file.size>5242880){toast('Selecciona un PDF de hasta 5 MiB');return}
 const b=$('hrdocupload'),g=modalGeneration;b.disabled=true;
 try{const query=j?'/'+j+'/versions?expected='+expected:'?category='+encodeURIComponent($('f_category').value);
 const r=await fetch('/api'+path+query,{method:'POST',headers:{'X-ERP-Request':'1','Content-Type':'application/pdf'},body:file,cache:'no-store'});
 const d=await r.json();if(!r.ok)throw Error(d.detail||'No se pudo guardar');if(base!==p()||g!==modalGeneration)return;hrDocVersions(base,w,allow,d.id);
 }catch(e){if(base===p()&&g===modalGeneration){toast(e.message);b.disabled=false}}};
}
async function hrDocVersions(base,w,allow,j,offset=0){
 const token=++modalGeneration,path=base+'/hr/workers/'+w.id+'/documents/'+j;
 try{const d=await api(path+'/versions?limit=50&offset='+offset);if(base!==p()||token!==modalGeneration)return;
 modal('Versiones del documento '+j,'<p class="notice">Publicación actual: '+(d.publication.version??'ninguna')+'. Una versión nueva no sustituye automáticamente la publicada.</p>'+
 (allow?'<div class="actionbar"><button type="button" class="primary" id="hrdocadd">Nueva versión</button>'+(d.publication.version!==null?'<button type="button" class="mini" id="hrdocrevoke">Retirar publicación</button>':'')+'</div>':'')+
 table(['Versión','Creada','Descarga','Publicación'],d.items.map(x=>[x.version,esc(x.created),'<button type="button" class="mini" data-doc-download="'+x.version+'">Descargar PDF</button>',d.publication.version===x.version?'Publicada':allow?'<button type="button" class="mini" data-doc-publish="'+x.version+'">Publicar versión</button>':'Privada']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrdocvprev">Anterior</button><button type="button" class="mini" id="hrdocvnext">Siguiente</button><button type="button" class="mini" id="hrdocback">Volver</button></div><h3>Últimas publicaciones</h3>'+table(['Revisión','Versión','Responsable','Fecha'],d.publication_history.map(x=>[x.revision,x.version??'Retirada',x.actor,esc(x.created)])),null);
 $('save').classList.add('hidden');$('hrdocback').onclick=()=>hrDocuments(base,w,allow);
 $('hrdocvprev').disabled=offset===0;$('hrdocvnext').disabled=offset+50>=d.latest_version;
 $('hrdocvprev').onclick=()=>hrDocVersions(base,w,allow,j,Math.max(0,offset-50));$('hrdocvnext').onclick=()=>hrDocVersions(base,w,allow,j,offset+50);
 if($('hrdocadd'))$('hrdocadd').onclick=()=>hrDocUpload(base,w,allow,j,d.latest_version);
 const publish=v=>modal(v===null?'Retirar publicación':'Publicar versión '+v,'<p>Confirma el cambio de acceso del trabajador. No elimina copias descargadas anteriormente.</p>',()=>api(path+'/publication','POST',{revision:d.publication.revision,version:v}));
 if($('hrdocrevoke'))$('hrdocrevoke').onclick=()=>publish(null);
 $('fields').querySelectorAll('[data-doc-publish]').forEach(b=>b.onclick=()=>publish(Number(b.dataset.docPublish)));
 $('fields').querySelectorAll('[data-doc-download]').forEach(b=>b.onclick=()=>hrDocDownload(base,path,j,Number(b.dataset.docDownload)));
 }catch(e){if(base===p())toast(e.message)}
}
async function hrDocDownload(base,path,j,v){
 const g=modalGeneration;
 try{const r=await fetch('/api'+path+'/versions/'+v+'/pdf',{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.detail||'Descarga no disponible')}const blob=await r.blob();if(base!==p()||g!==modalGeneration)return;
 const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-DOC-'+j+'-V'+v+'.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }catch(e){toast(e.message)}
}

async function hrPeriods(base,allow,offset=0){
 const token=++modalGeneration,path=base+'/hr/periods';
 try{const d=await api(path+'?limit=50&offset='+offset);if(base!==p()||token!==modalGeneration)return;
 modal('Cierres mensuales de jornada','<p class="notice">Cierre interno de fichajes, no cierre de nóminas. Cada revisión conserva su instantánea.</p>'+
 field('month','Mes','month')+'<button type="button" class="mini" id="hrperiodopen">Consultar mes</button>'+
 table(['Mes','Zona','Revisión','Estado','Acción'],d.items.map(x=>[esc(x.month),esc(x.zone),x.revision,x.state==='closed'?'Cerrado':'Reabierto','<button type="button" class="mini" data-period="'+x.month+'">Consultar</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="hrperiodprev">Anterior</button><button type="button" class="mini" id="hrperiodnext">Siguiente</button><span>'+d.total+' meses</span></div>',null);
 $('save').classList.add('hidden');prefill({month:hrMonth()[0].slice(0,7)});
 $('hrperiodopen').onclick=()=>{if($('form').reportValidity())hrPeriodDetail(base,allow,$('f_month').value)};
 $('fields').querySelectorAll('[data-period]').forEach(b=>b.onclick=()=>hrPeriodDetail(base,allow,b.dataset.period));
 $('hrperiodprev').disabled=offset===0;$('hrperiodnext').disabled=offset+50>=d.total;
 $('hrperiodprev').onclick=()=>hrPeriods(base,allow,Math.max(0,offset-50));$('hrperiodnext').onclick=()=>hrPeriods(base,allow,offset+50);
 }catch(e){if(base===p())toast(e.message)}
}
async function hrPeriodDetail(base,allow,month,exportRevision=null){
 const token=++modalGeneration,path=base+'/hr/periods/'+encodeURIComponent(month);
 try{const d=await api(path+(exportRevision===null?'':'?export_revision='+exportRevision));if(base!==p()||token!==modalGeneration)return;
 const closed=d.state==='closed';
 modal('Cierre mensual · '+month,'<p class="notice">'+(closed?'Cerrado':d.state==='reopened'?'Reabierto':'Abierto')+' · Revisión '+d.revision+' · '+esc(d.zone||'Zona sin configurar')+'</p>'+
 (allow?'<button type="button" class="primary" id="hrperiodchange">'+(closed?'Reabrir período':'Cerrar período')+'</button>':'')+
 '<h3>Historial de revisiones</h3>'+table(['Revisión','Estado','Motivo','Fecha','Exportación'],d.history.map(x=>[x.revision,x.state==='closed'?'Cerrado':'Reabierto',esc(x.reason),esc(x.created),x.state==='closed'?'<button type="button" class="mini" data-period-rev="'+x.revision+'">Seleccionar revisión</button>':'—']))+
 (d.export_revision!==null?'<h3>Exportar revisión '+d.export_revision+'</h3><button type="button" class="mini" id="hrperiodxlsx">Excel completo</button>'+select('worker','Trabajador',d.workers.map(w=>[w.id,w.code+' · '+w.name]))+'<button type="button" class="mini" id="hrperiodpdf">PDF individual</button>':'')+
 '<button type="button" class="mini" id="hrperiodback">Volver</button>',null);
 $('save').classList.add('hidden');$('hrperiodback').onclick=()=>hrPeriods(base,allow);
 $('fields').querySelectorAll('[data-period-rev]').forEach(b=>b.onclick=()=>hrPeriodDetail(base,allow,month,Number(b.dataset.periodRev)));
 if($('hrperiodchange'))$('hrperiodchange').onclick=()=>{modal(closed?'Reabrir período':'Cerrar período','<p class="notice">La operación se audita. Las revisiones anteriores se conservan.</p>'+
 (closed?'':select('zone','Zona horaria',[['Atlantic/Canary','Canarias'],['Europe/Madrid','Península'],['UTC','UTC']]))+field('reason','Motivo','text',true,'maxlength="200"'),
 f=>api(path+(closed?'/reopen':'/close'),'POST',{revision:d.revision,reason:f.reason,...(closed?{}:{zone:f.zone})}));if(!closed)prefill({zone:d.zone||'Atlantic/Canary'})};
 if($('hrperiodxlsx'))$('hrperiodxlsx').onclick=()=>hrPeriodDownload(base,path,month,d.export_revision,'xlsx');
 if($('hrperiodpdf')){$('hrperiodpdf').disabled=!d.workers.length;$('hrperiodpdf').onclick=()=>hrPeriodDownload(base,path,month,d.export_revision,'pdf',$('f_worker').value)}
 }catch(e){if(base===p())toast(e.message)}
}
async function hrPeriodDownload(base,path,month,revision,format,worker){
 const g=modalGeneration,q=new URLSearchParams({revision:String(revision),format});if(worker)q.set('worker_id',worker);
 try{const r=await fetch('/api'+path+'/export?'+q,{headers:{'X-ERP-Request':'1'},cache:'no-store'});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.detail||'Exportación no disponible')}
 const blob=await r.blob();if(base!==p()||g!==modalGeneration)return;const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-jornada-'+month+'-R'+revision+'.'+format;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }catch(e){toast(e.message)}
}

async function payrollList(base,allow,month='',offset=0){
 if(!month)month=hrMonth()[0].slice(0,7);
 const token=++modalGeneration,path=base+'/payroll';
 try{const d=await api(path+'?'+new URLSearchParams({month,limit:'50',offset:String(offset)}));if(base!==p()||token!==modalGeneration)return;
 modal('Borradores de nómina','<p class="notice">Solo preparación de datos. No hay cálculo salarial.</p>'+field('month','Mes','month')+
 (access('contabilidad')&&access('tesoreria')&&access('nominas_intercambio')?'<button type="button" class="mini" id="payrollreadiness">Diagnóstico salarial</button>':'')+'<button type="button" class="mini" id="payrollfilter">Consultar</button><button type="button" class="mini" id="payrollreports">Informes salariales</button>'+(access('nominas_intercambio')?'<button type="button" class="mini" id="payrollexchange">Intercambio de ensayo</button>':'')+(access('tesoreria')?'<button type="button" class="mini" id="payrollremit">Remesas salariales</button>':'')+(allow?'<button type="button" class="primary" id="payrollnew">Nuevo borrador</button>':'')+
 table(['Trabajador','Contrato','Cierre','Estado','Origen','Acción'],d.items.map(x=>[esc(x.worker_code),esc(x.contract_code),x.period_revision,x.state==='draft'?'Borrador':'Cancelado',x.stale?'Desactualizado':'Vigente','<button type="button" class="mini" data-payroll="'+x.id+'">Ver</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="payrollprev">Anterior</button><button type="button" class="mini" id="payrollnext">Siguiente</button><span>'+d.total+' registros</span></div>',null);
 $('save').classList.add('hidden');prefill({month});
 $('payrollfilter').onclick=()=>{if($('form').reportValidity())payrollList(base,allow,$('f_month').value)};
 if($('payrollnew'))$('payrollnew').onclick=()=>payrollNew(base,month);
 if($('payrollremit'))$('payrollremit').onclick=()=>payrollRemittances(base,allow,month);
 $('payrollreports').onclick=()=>payrollReports(base,allow,month,month);
 if($('payrollreadiness'))$('payrollreadiness').onclick=()=>payrollReadiness(base,allow,month);
 if($('payrollexchange'))$('payrollexchange').onclick=()=>payrollExchange(base,allow,month);
 $('payrollprev').disabled=offset===0;$('payrollnext').disabled=offset+50>=d.total;
 $('payrollprev').onclick=()=>payrollList(base,allow,month,Math.max(0,offset-50));$('payrollnext').onclick=()=>payrollList(base,allow,month,offset+50);
 $('fields').querySelectorAll('[data-payroll]').forEach(b=>b.onclick=()=>payrollDetail(base,allow,Number(b.dataset.payroll)));
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollNew(base,month,worker=null){
 const token=++modalGeneration,path=base+'/payroll',q=new URLSearchParams({month});if(worker!==null)q.set('worker_id',String(worker));
 try{const d=await api(path+'/options?'+q);if(base!==p()||token!==modalGeneration)return;
 if(worker===null){modal('Seleccionar trabajador · '+month,select('worker','Trabajador de la instantánea',d.workers.map(w=>[w.id,w.code+' · '+w.name]))+'<button type="button" class="mini" id="payrollchoose">Continuar</button>',null,'record');$('save').classList.add('hidden');$('payrollchoose').disabled=!d.workers.length;$('payrollchoose').onclick=()=>payrollNew(base,month,Number($('f_worker').value));return}
 modal('Preparar borrador · '+month,'<p class="notice">Cierre '+d.period_revision+'. Selecciona un contrato registrado; no se valida la cobertura laboral ni se calcula salario.</p>'+select('contract','Contrato',d.contracts.map(h=>[h.id,h.code+' · '+h.start_date+' / '+(h.end_date||'Sin fin')])),f=>api(path,'POST',{month,worker_id:worker,contract_id:Number(f.contract),period_revision:d.period_revision}),'record');
 $('save').disabled=!d.contracts.length;
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollDetail(base,allow,i){
 const token=++modalGeneration,path=base+'/payroll/'+i;
 try{const d=await api(path);if(base!==p()||token!==modalGeneration)return;const x=d.inputs,w=x.worker,h=x.contract;
 modal('Borrador '+i,'<p class="notice">Sin cálculo salarial · '+(d.stale?'Cierre de origen desactualizado':'Cierre de origen vigente')+'</p>'+
 table(['Dato','Valor'],[['Mes',esc(x.month)],['Trabajador',esc(w.code+' · '+w.given_name+' '+w.surnames)],['Contrato',esc(h.code)],['Revisión de cierre',x.period_revision],['Minutos previstos',w.planned_minutes],['Segundos efectivos',w.worked_seconds_closed],['Vacaciones (días naturales)',w.vacation_days],['Permisos (días naturales)',w.permission_days],['Ausencias (días naturales)',w.absence_days],['Huella',esc(d.digest)]])+
 '<button type="button" class="mini" id="payrollinputs">Conceptos e importes</button><button type="button" class="mini" id="payrollagreementref">Convenio de referencia</button><button type="button" class="mini" id="payrollsimulation">Simular cotizaciones</button><button type="button" class="mini" id="payrollwithholding">Simular IRPF</button><button type="button" class="mini" id="payrollcalculation">Cálculo integrado</button><button type="button" class="mini" id="payrolladjustments">Pagas y atrasos</button><button type="button" class="mini" id="payrollincidents">Incidencias salariales</button><button type="button" class="mini" id="payrollsettlements">Finiquito e indemnización</button>'+(allow&&d.state==='draft'?'<button type="button" class="mini" id="payrollcancel">Cancelar borrador</button>':''),null,'report');
 $('save').classList.add('hidden');$('payrollinputs').onclick=()=>payrollInputs(base,allow,i);$('payrollagreementref').onclick=()=>payrollAgreementRef(base,allow,i,h.id,x.month);$('payrollsimulation').onclick=()=>payrollContributionSimulation(base,allow,i);$('payrollwithholding').onclick=()=>payrollWithholding(base,allow,i);$('payrollcalculation').onclick=()=>payrollCalculation(base,allow,i);$('payrolladjustments').onclick=()=>payrollAdjustments(base,allow,i);$('payrollincidents').onclick=()=>payrollIncidents(base,allow,i);$('payrollsettlements').onclick=()=>payrollSettlements(base,allow,i);if($('payrollcancel'))$('payrollcancel').onclick=()=>modal('Cancelar borrador','<p>El original se conserva. Podrás preparar otro borrador.</p>',()=>api(path+'/cancel','POST',{revision:d.revision}));
 }catch(e){if(base===p())toast(e.message)}
}

const payrollKinds={salary:'Salarial',non_salary:'Extrasalarial',deduction:'Deducción'};
const payrollEuro=n=>(n/100).toLocaleString('es-ES',{style:'currency',currency:'EUR'});
function payrollCents(raw){
 const m=/^(0|[1-9][0-9]{0,6})(?:[,.]([0-9]{1,2}))?$/.exec(raw.trim());
 if(!m)throw Error('Importe inválido. Introduce euros sin separador de miles y hasta dos decimales.');
 const n=Number(m[1])*100+Number((m[2]||'').padEnd(2,'0'));if(n<1||n>100000000)throw Error('Importe fuera de rango');return n;
}
async function payrollCatalog(base,allow,month=''){
 if(!month)month=hrMonth()[0].slice(0,7);
 const g=++modalGeneration,path=base+'/payroll/concepts/catalog';
 try{const d=await api(path+'?month='+encodeURIComponent(month));if(base!==p()||g!==modalGeneration)return;
 modal('Conceptos retributivos','<p class="notice">Catálogo interno. La clasificación no determina cotización ni tributación. Cada cambio crea una nueva versión desde el primer día de un mes.</p>'+field('month','Mes de consulta','month')+'<button type="button" class="mini" id="pcfilter">Consultar</button>'+
 (allow?'<button type="button" class="primary" id="pcnew">Nueva definición</button>':'')+
 table(['Código','Denominación','Clase','Vigencia','Estado'],d.items.map(x=>[esc(x.code),esc(x.label),esc(payrollKinds[x.kind]),esc(x.effective),x.active?'Activo':'Inactivo'])),null);
 $('save').classList.add('hidden');prefill({month});
 $('pcfilter').onclick=()=>{if($('form').reportValidity())payrollCatalog(base,allow,$('f_month').value)};
 if($('pcnew'))$('pcnew').onclick=()=>{modal('Nueva versión de concepto',field('code','Código','text',true,'maxlength="32" pattern="[A-Z0-9_-]+"')+field('label','Denominación','text',true,'maxlength="100"')+select('kind','Clase',Object.entries(payrollKinds))+field('effective','Vigencia (primer día del mes)','date')+select('active','Estado',[['1','Activo'],['0','Inactivo']]),v=>api(path,'POST',{code:v.code,label:v.label,kind:v.kind,effective:v.effective,active:v.active==='1'}));prefill({effective:month+'-01',active:'1'})};
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollInputs(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/inputs';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const list=d.items.map(x=>({...x})),editable=allow&&d.editable;
 const available=d.catalog.filter(x=>x.active),activeIds=new Set(available.map(x=>x.id));
 const total=k=>list.filter(x=>x.kind===k).reduce((a,x)=>a+x.amount_cents,0);
 let dirty=false;
 const summary=()=>'<div class="financial-status">'+(dirty?'Cambios locales sin guardar':'Importes de la revisión consultada')+'</div><div class="financial-metrics">'+Object.keys(payrollKinds).map(k=>'<div><span>'+esc(payrollKinds[k])+'</span><strong>'+esc(payrollEuro(total(k)))+'</strong></div>').join('')+'</div>';
 modal('Conceptos e importes · '+d.month,'<p class="notice">Entradas manuales en euros. Totales por clase, no nómina calculada. Los importes no se derivan de las horas. '+(d.editable?'':'Borrador no editable.')+'</p>'+
 table(['Código','Concepto','Importe','Vigencia','Acción'],list.map(x=>[esc(x.code),esc(x.label),payrollEuro(x.amount_cents),activeIds.has(x.id)?'Vigente':'Requiere revisión',editable?'<button type="button" class="mini" data-pcremove="'+x.id+'">Quitar</button>':'—']))+
 '<div id="payrollinputsummary" class="financial-preview" role="status" aria-live="polite">'+summary()+'</div>'+
 (editable?recordSection('Añadir o sustituir concepto',select('concept','Concepto vigente',available.map(x=>[x.id,x.code+' · '+x.label]))+field('amount','Importe en euros','text',false,'inputmode="decimal" maxlength="10"'))+'<button type="button" class="mini" id="pcadd">Añadir / sustituir importe</button><button type="button" class="primary" id="pcsave">Guardar revisión</button>':'')+
 (revision===null?'':'<button type="button" class="mini" id="pcLatest">Volver a la última revisión</button>')+'<h3>Historial de revisiones</h3>'+table(['Revisión','Fecha','Responsable','Huella','Acción'],d.history.map(x=>[x.revision,esc(x.created),x.actor,esc(x.digest),'<button type="button" class="mini" data-pcrev="'+x.revision+'">Consultar</button>'])),null,'report');
 $('save').classList.add('hidden');
 if($('pcLatest'))$('pcLatest').onclick=()=>payrollInputs(base,allow,i);
 $('fields').querySelectorAll('[data-pcrev]').forEach(b=>b.onclick=()=>payrollInputs(base,allow,i,Number(b.dataset.pcrev)));
 if(!editable)return;
 $('pcadd').disabled=!available.length;$('pcadd').onclick=()=>{try{const x=available.find(v=>v.id===Number($('f_concept').value)),amount_cents=payrollCents($('f_amount').value);if(!x)return;const next=list.filter(v=>v.code!==x.code);next.push({...x,amount_cents});render(next)}catch(e){toast(e.message)}};
 $('fields').querySelectorAll('[data-pcremove]').forEach(b=>b.onclick=()=>render(list.filter(x=>x.id!==Number(b.dataset.pcremove))));
 $('pcsave').onclick=async()=>{const b=$('pcsave'),screen=modalGeneration;b.disabled=true;try{await api(path,'PUT',{revision:d.revision,items:list.map(x=>({concept_id:x.id,amount_cents:x.amount_cents}))});if(base===p()&&screen===modalGeneration)payrollInputs(base,allow,i)}catch(e){if(base===p()&&screen===modalGeneration){toast(e.message);b.disabled=false}}};
 function render(next){
  // Keep the original revision for all local edits; no silent refresh of optimistic revision.
  dirty=true;list.splice(0,list.length,...next);
  // Reopen from server only on explicit save; local edits are represented by rebuilding the same dialog.
  drawLocal();
 }
 function drawLocal(){
  const rows=list.map(x=>[esc(x.code),esc(x.label),payrollEuro(x.amount_cents),activeIds.has(x.id)?'Vigente':'Requiere revisión','<button type="button" class="mini" data-pcremove="'+x.id+'">Quitar</button>']);
  const tables=$('fields').querySelectorAll('table');
  tables[0].outerHTML=table(['Código','Concepto','Importe','Vigencia','Acción'],rows);
  $('payrollinputsummary').innerHTML=summary();
  $('fields').querySelectorAll('[data-pcremove]').forEach(b=>b.onclick=()=>render(list.filter(x=>x.id!==Number(b.dataset.pcremove))));
 }
 }catch(e){if(base===p())toast(e.message)}
}

const agreementScopes={national:'Estatal',regional:'Autonómico',provincial:'Provincial',company:'Empresa'};
async function payrollAgreements(base,allow,offset=0){
 const g=++modalGeneration,path=base+'/payroll/agreements/catalog';
 try{const d=await api(path+'?limit=50&offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Convenios y tablas salariales','<p class="notice">Referencias introducidas manualmente. No verificadas jurídicamente.</p>'+
 (allow?'<button type="button" class="primary" id="panew">Registrar convenio</button>':'')+
 table(['ID','Código','Denominación','Ámbito','Acción'],d.items.map(x=>[x.id,esc(x.code),esc(x.label),esc(agreementScopes[x.scope]),'<button type="button" class="mini" data-pa="'+x.id+'">Tablas</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="paprev">Anterior</button><button type="button" class="mini" id="panext">Siguiente</button></div>',null);
 $('save').classList.add('hidden');$('paprev').disabled=offset===0;$('panext').disabled=offset+50>=d.total;
 $('paprev').onclick=()=>payrollAgreements(base,allow,Math.max(0,offset-50));$('panext').onclick=()=>payrollAgreements(base,allow,offset+50);
 if($('panew'))$('panew').onclick=()=>modal('Registrar convenio',field('code','Código interno','text',true,'maxlength="32"')+field('label','Denominación','text',true,'maxlength="160"')+select('scope','Ámbito',Object.entries(agreementScopes)),v=>api(path,'POST',v));
 $('fields').querySelectorAll('[data-pa]').forEach(b=>b.onclick=()=>payrollTables(base,allow,Number(b.dataset.pa)));
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollTables(base,allow,j,offset=0){
 const g=++modalGeneration,path=base+'/payroll/agreements/'+j+'/tables';
 try{const d=await api(path+'?limit=50&offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Tablas · '+d.agreement.code,'<p class="notice">Salario base mensual de referencia, sin prorrateo automático. Fuente declarada por el responsable.</p>'+
 (allow?'<button type="button" class="primary" id="ptnew">Nueva tabla o versión</button>':'')+
 table(['Grupo','Denominación','Vigencia','Base mensual','Minutos anuales','Pagas de referencia','Fuente'],d.items.map(x=>[esc(x.group_code),esc(x.label),esc(x.effective),payrollEuro(x.base_cents),x.annual_minutes,x.payments,esc(x.source)]))+
 '<div class="actionbar"><button type="button" class="mini" id="ptprev">Anterior</button><button type="button" class="mini" id="ptnext">Siguiente</button><button type="button" class="mini" id="ptback">Volver</button></div>',null);
 $('save').classList.add('hidden');$('ptprev').disabled=offset===0;$('ptnext').disabled=offset+50>=d.total;
 $('ptprev').onclick=()=>payrollTables(base,allow,j,Math.max(0,offset-50));$('ptnext').onclick=()=>payrollTables(base,allow,j,offset+50);$('ptback').onclick=()=>payrollAgreements(base,allow);
 if($('ptnew'))$('ptnew').onclick=()=>{modal('Nueva versión de tabla',field('group_code','Código de grupo','text',true,'maxlength="32"')+field('label','Denominación','text',true,'maxlength="160"')+field('effective','Vigencia (primer día del mes)','date')+field('base','Salario base mensual en euros','text',true,'inputmode="decimal"')+field('annual_minutes','Minutos anuales de referencia','number',true,'min="1" max="527040" step="1"')+field('payments','Número de pagas de referencia','number',true,'min="12" max="24" step="1"')+field('source','Referencia oficial o fuente ficticia','text',true,'maxlength="500"'),v=>api(path,'POST',{group_code:v.group_code,label:v.label,effective:v.effective,base_cents:/^0(?:[,.]00?)?$/.test(v.base.trim())?0:payrollCents(v.base),annual_minutes:Number(v.annual_minutes),payments:Number(v.payments),source:v.source}));prefill({effective:hrMonth()[0],payments:14})};
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollAgreementRef(base,allow,i,contractId,month){
 const g=++modalGeneration,path=base+'/payroll/contracts/'+contractId+'/agreement';
 try{const [d,h]=await Promise.all([api(base+'/payroll/'+i+'/agreement-reference'),api(path)]);if(base!==p()||g!==modalGeneration)return;
 const x=d.reference,t=x?.table;
 modal('Convenio de referencia · '+month,'<p class="notice">Referencia dinámica a inicio de mes; no valida cobertura legal ni modifica importes guardados.</p>'+
 (x?table(['Dato','Valor'],[['Convenio',esc(x.agreement_code+' · '+x.agreement_label)],['Asignación',esc(x.assignment_effective)],['Grupo',esc(t?.group_code||'—')],['Salario base de referencia',t?payrollEuro(t.base_cents):'—'],['Fuente',esc(t?.source||'—')]]):'<p>Sin convenio asignado para el mes.</p>')+
 '<h3>Últimas asignaciones del contrato</h3>'+table(['Vigencia','Convenio','Grupo'],h.items.map(v=>[esc(v.effective),esc(v.code),esc(v.group_code)]))+
 (allow&&h.contract.state==='recorded'?'<button type="button" class="primary" id="paassign">Asignar convenio y grupo</button>':'')+'<button type="button" class="mini" id="parefback">Volver al borrador</button>',null);
 $('save').classList.add('hidden');$('parefback').onclick=()=>payrollDetail(base,allow,i);
 if($('paassign'))$('paassign').onclick=()=>modal('Asignar referencia al contrato',field('agreement_id','Identificador del convenio','number',true,'min="1" step="1"')+field('group_code','Código de grupo','text',true,'maxlength="32"')+field('effective','Vigencia (primer día del mes)','date'),v=>api(path,'POST',{agreement_id:Number(v.agreement_id),group_code:v.group_code,effective:v.effective}));
 }catch(e){if(base===p())toast(e.message)}
}

function payrollScaled(raw,places,max){
 const m=/^(0|[1-9][0-9]{0,6})(?:[,.]([0-9]+))?$/.exec(String(raw).trim());
 if(!m||(m[2]||'').length>places)throw Error('Número inválido; máximo '+places+' decimales');
 const n=Number(m[1])*10**places+Number((m[2]||'').padEnd(places,'0'));if(n>max)throw Error('Cantidad fuera de rango');return n;
}
const payrollRate=n=>(n/10000).toLocaleString('es-ES',{maximumFractionDigits:4})+' %';
async function payrollContributionCatalog(base,allow,month=''){
 if(!month)month=hrMonth()[0].slice(0,7);
 const g=++modalGeneration,path=base+'/payroll/contributions/catalog';
 try{const d=await api(path+'?month='+encodeURIComponent(month));if(base!==p()||g!==modalGeneration)return;
 modal('Parámetros de cotización','<p class="notice">Solo simulación con parámetros ficticios. No son tipos legales. Cada versión entra en vigor al inicio de un mes.</p>'+field('month','Mes','month')+'<button type="button" class="mini" id="pccfilter">Consultar</button>'+
 (allow?'<button type="button" class="primary" id="pccnew">Nueva regla o versión</button>':'')+
 table(['Perfil','Código','Base','Vigencia','Trabajador','Empresa','Estado','Fuente'],d.items.map(x=>[esc(x.profile),esc(x.code),esc(x.base_code),esc(x.effective),payrollRate(x.worker_ppm),payrollRate(x.employer_ppm),x.active?'Activa':'Inactiva',esc(x.source)])),null);
 $('save').classList.add('hidden');prefill({month});
 $('pccfilter').onclick=()=>{if($('form').reportValidity())payrollContributionCatalog(base,allow,$('f_month').value)};
 if($('pccnew'))$('pccnew').onclick=()=>{modal('Nueva regla de simulación',field('profile','Perfil interno','text',true,'maxlength="32"')+field('code','Código de aportación','text',true,'maxlength="32"')+field('label','Denominación','text',true,'maxlength="160"')+
 field('effective','Vigencia (primer día del mes)','date')+field('base_code','Código de base compartida','text',true,'maxlength="32"')+
 field('min','Base mínima (€)','text',true,'inputmode="decimal"')+field('max','Base máxima (€)','text',true,'inputmode="decimal"')+
 field('worker','Tipo trabajador (%)','text',true,'inputmode="decimal"')+field('employer','Tipo empresa (%)','text',true,'inputmode="decimal"')+
 select('active','Estado',[['1','Activa'],['0','Inactiva']])+field('source','Fuente ficticia de referencia','text',true,'maxlength="500"'),v=>api(path,'POST',{profile:v.profile,code:v.code,label:v.label,effective:v.effective,base_code:v.base_code,min_cents:payrollScaled(v.min,2,100000000),max_cents:payrollScaled(v.max,2,100000000),worker_ppm:payrollScaled(v.worker,4,1000000),employer_ppm:payrollScaled(v.employer,4,1000000),active:v.active==='1',source:v.source}));prefill({effective:month+'-01',active:'1',min:'0',worker:'0',employer:'0'})};
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollContributionSimulation(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/contributions';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const x=d.simulation,profiles=[...new Set(d.catalog.filter(v=>v.active).map(v=>v.profile))];
 modal('Simulación de cotizaciones · '+d.month,'<p class="notice">Bases manuales. No se infiere cotización de conceptos ni se aplica una norma legal. '+(d.outdated?'Origen desactualizado.':'')+'</p>'+
 (x?table(['Concepto','Base','Tipo trabajador','Cuota trabajador','Tipo empresa','Cuota empresa'],x.lines.map(v=>[esc(v.code),payrollEuro(v.base_cents),payrollRate(v.worker_ppm),payrollEuro(v.worker_cents),payrollRate(v.employer_ppm),payrollEuro(v.employer_cents)]))+table(['Total simulado','Importe'],[['Trabajador',payrollEuro(x.worker_cents)],['Empresa',payrollEuro(x.employer_cents)]]):'<p>Sin simulación guardada.</p>')+
 (allow&&d.editable?select('profile','Perfil',profiles.map(v=>[v,v]))+'<button type="button" class="primary" id="pcsim">Preparar simulación</button>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Entradas','Fecha','Acción'],d.history.map(v=>[v.revision,v.input_revision,esc(v.created),'<button type="button" class="mini" data-sim-rev="'+v.revision+'">Consultar</button>']))+
 (revision!==null?'<button type="button" class="mini" id="pcsimlatest">Última revisión</button>':'')+'<button type="button" class="mini" id="pcsimback">Volver al borrador</button>',null);
 $('save').classList.add('hidden');$('pcsimback').onclick=()=>payrollDetail(base,allow,i);
 if($('pcsimlatest'))$('pcsimlatest').onclick=()=>payrollContributionSimulation(base,allow,i);
 $('fields').querySelectorAll('[data-sim-rev]').forEach(b=>b.onclick=()=>payrollContributionSimulation(base,allow,i,Number(b.dataset.simRev)));
 if($('pcsim')){$('pcsim').disabled=!profiles.length;$('pcsim').onclick=()=>{const profile=$('f_profile').value,rules=d.catalog.filter(v=>v.active&&v.profile===profile),bases=[...new Set(rules.map(v=>v.base_code))];
 modal('Bases manuales · '+profile,'<p class="notice">Se rechazan bases fuera de los límites configurados. No hay ajuste automático.</p>'+bases.map((k,n)=>field('base'+n,k+' (€)','text',true,'inputmode="decimal"')).join('')+
 table(['Aportación','Base','Mínima','Máxima'],rules.map(v=>[esc(v.code),esc(v.base_code),payrollEuro(v.min_cents),payrollEuro(v.max_cents)])),
 v=>api(path,'POST',{revision:d.revision,input_revision:d.input_revision,profile,rule_ids:rules.map(v=>v.id),bases:Object.fromEntries(bases.map((k,n)=>[k,payrollScaled(v['base'+n],2,100000000)]))}));
 }};
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollWithholding(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/withholding';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const x=d.simulation;
 modal('Simulación de IRPF · '+d.month,'<p class="notice">Base y porcentaje ficticios introducidos manualmente. No es el algoritmo oficial de la AEAT. '+(d.outdated?'Origen desactualizado.':'')+'</p>'+
 (x?table(['Dato','Valor'],[['Revisión',d.selected_revision],['Fecha de pago prevista',esc(x.payment_date)],['Ejercicio',x.tax_year],['Base manual',payrollEuro(x.base_cents)],['Tipo manual',payrollRate(x.rate_bp*100)],['Retención simulada',payrollEuro(x.withheld_cents)],['Referencia ficticia',esc(x.reference)],['Revisión de entradas',x.input_revision]]):'<p>Sin simulación guardada.</p>')+
 (allow&&d.editable?'<button type="button" class="primary" id="pwnew">Nueva simulación</button>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Entradas','Fecha','Acción'],d.history.map(v=>[v.revision,v.input_revision,esc(v.created),'<button type="button" class="mini" data-pw-rev="'+v.revision+'">Consultar</button>']))+
 (revision!==null?'<button type="button" class="mini" id="pwlatest">Última revisión</button>':'')+'<button type="button" class="mini" id="pwback">Volver al borrador</button>',null);
 $('save').classList.add('hidden');$('pwback').onclick=()=>payrollDetail(base,allow,i);
 if($('pwlatest'))$('pwlatest').onclick=()=>payrollWithholding(base,allow,i);
 $('fields').querySelectorAll('[data-pw-rev]').forEach(b=>b.onclick=()=>payrollWithholding(base,allow,i,Number(b.dataset.pwRev)));
 if($('pwnew'))$('pwnew').onclick=()=>{modal('Nueva simulación de IRPF','<p class="notice">No introducir datos personales o familiares en la referencia. La fecha es una previsión, no acredita pago real.</p>'+field('payment_date','Fecha prevista de pago','date',true)+field('base','Base manual (€)','text',true,'inputmode="decimal"')+field('rate','Tipo manual (%)','text',true,'inputmode="decimal"')+field('reference','Referencia ficticia','text',true,'maxlength="300"'),
 v=>api(path,'POST',{revision:d.revision,input_revision:d.input_revision,payment_date:v.payment_date,base_cents:payrollScaled(v.base,2,1000000000),rate_bp:payrollScaled(v.rate,2,10000),reference:v.reference}),'record');prefill({payment_date:x?.payment_date||d.month+'-01',base:x?(x.base_cents/100).toFixed(2):'',rate:x?(x.rate_bp/100).toFixed(2):'',reference:x?.reference||''})};
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollCalculation(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/calculation';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const x=d.calculation,t=x?.totals;
 modal('Cálculo integrado · '+d.month,'<p class="notice">Simulación exclusivamente ficticia. No es una nómina oficial ni genera pagos. '+(d.outdated?'Cálculo histórico desactualizado.':'')+'</p>'+
 (d.problems.length?'<h3>Requisitos pendientes</h3>'+table(['Comprobación'],d.problems.map(v=>[esc(v)])):'<p>Orígenes preparados para calcular.</p>')+
 (t?'<div class="financial-preview" id="payrollcalcsum"><div class="financial-status">'+(d.outdated?'Revisión histórica desactualizada':'Resumen de simulación · R'+d.selected_revision)+'</div><div class="financial-metrics">'+[['Total devengado',t.gross_cents],['Total deducciones',t.deductions_cents],['Líquido simulado',t.net_cents]].map(([k,v])=>'<div><span>'+esc(k)+'</span><strong>'+esc(payrollEuro(v))+'</strong></div>').join('')+'</div></div><h3>Revisión '+d.selected_revision+'</h3>'+table(['Concepto','Importe'],[['Devengos salariales',payrollEuro(t.salary_cents)],['Devengos extrasalariales',payrollEuro(t.non_salary_cents)],['Total devengado',payrollEuro(t.gross_cents)],['Deducciones manuales',payrollEuro(t.manual_deductions_cents)],['Cotizaciones trabajador',payrollEuro(t.worker_contributions_cents)],['IRPF simulado',payrollEuro(t.withholding_cents)],['Total deducciones',payrollEuro(t.deductions_cents)],['Líquido simulado',payrollEuro(t.net_cents)],['Cotizaciones empresa',payrollEuro(t.employer_contributions_cents)],['Coste empresarial parcial',payrollEuro(t.employer_cost_cents)]])+(t.negative_net?'<p class="notice">Líquido negativo: requiere revisión, no es importe pagadero.</p>':''):'<p>Sin cálculo guardado.</p>')+
 (t?'<button type="button" class="mini" id="pcalcpdf">Descargar recibo de ensayo PDF</button><button type="button" class="mini" id="pcalcaccounting">Propuesta contable</button><button type="button" class="mini" id="pcalcapproval">Revisión y cierre</button>':'')+'<h3>Revisiones de origen actuales</h3>'+table(['Entradas','Cotizaciones','IRPF'],[[d.sources.input_revision,d.sources.contribution_revision,d.sources.withholding_revision]])+
 (allow&&d.editable?'<label><input id="pcalcconfirm" type="checkbox"> Confirmo que las deducciones manuales no duplican IRPF ni cotizaciones.</label><button type="button" class="primary" id="pcalcsave">Guardar cálculo simulado</button>':'')+
 '<h3>Historial de cálculos</h3>'+table(['Revisión','Entradas','Cotizaciones','IRPF','Acción'],d.history.map(v=>[v.revision,v.input_revision,v.contribution_revision,v.withholding_revision,'<button type="button" class="mini" data-calc-rev="'+v.revision+'">Consultar</button>']))+
 (revision!==null?'<button type="button" class="mini" id="pcalclatest">Última revisión</button>':'')+'<button type="button" class="mini" id="pcalcback">Volver al borrador</button>',null,'report');
 $('save').classList.add('hidden');$('pcalcback').onclick=()=>payrollDetail(base,allow,i);
 if($('pcalcpdf'))$('pcalcpdf').onclick=()=>payrollPdfDownload(base,i,'salary',d.selected_revision);
 if($('pcalcaccounting'))$('pcalcaccounting').onclick=()=>payrollAccounting(base,allow,i);
 if($('pcalcapproval'))$('pcalcapproval').onclick=()=>payrollApproval(base,allow,i);
 if($('pcalclatest'))$('pcalclatest').onclick=()=>payrollCalculation(base,allow,i);
 $('fields').querySelectorAll('[data-calc-rev]').forEach(b=>b.onclick=()=>payrollCalculation(base,allow,i,Number(b.dataset.calcRev)));
 if($('pcalcsave')){$('pcalcsave').disabled=true;$('pcalcconfirm').onchange=()=>{$('pcalcsave').disabled=!$('pcalcconfirm').checked};$('pcalcsave').onclick=async()=>{const screen=modalGeneration,b=$('pcalcsave');b.disabled=true;try{await api(path,'POST',{revision:d.revision,...d.sources,confirm_no_double_count:true});if(base===p()&&screen===modalGeneration)payrollCalculation(base,allow,i)}catch(e){if(base===p()&&screen===modalGeneration){toast(e.message);b.disabled=false}}}}
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollAdjustments(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/adjustment-estimates';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const x=d.estimate,items=x?.items||[],editable=allow&&d.editable;
 const clean=v=>Object.fromEntries(Object.entries(v).filter(([k])=>!['period_days','amount_cents'].includes(k)));
 const save=items=>api(path,'POST',{revision:d.revision,items:items.map(clean)});
 modal('Pagas y atrasos · '+d.month,'<p class="notice">Estimaciones independientes, no incorporadas al cálculo integrado. Días e importes manuales. No acredita derecho de cobro. '+(d.outdated?'Origen desactualizado.':'')+'</p>'+
 table(['Clase','Período','Días computados','Importe estimado','Referencia','Acción'],items.map((v,n)=>[v.kind==='extra'?(v.mode==='prorated'?'Paga · Prorrateo':'Paga separada'):'Atrasos',esc(v.kind==='extra'?v.start+' / '+v.end:v.origin_month),v.eligible_days+' / '+v.period_days,payrollEuro(v.amount_cents),esc(v.reference),editable?'<button type="button" class="mini" data-adjust-remove="'+n+'">Retirar</button>':'—']))+
 table(['Subtotal independiente','Importe'],[['Pagas extraordinarias',payrollEuro(x?.extra_cents||0)],['Diferencias salariales',payrollEuro(x?.arrears_cents||0)]])+
 (editable?'<button type="button" class="primary" id="padextra">Estimar paga extraordinaria</button><button type="button" class="mini" id="padarrears">Estimar atrasos</button>':'')+
 '<h3>Historial de estimaciones</h3>'+table(['Revisión','Fecha','Acción'],d.history.map(v=>[v.revision,esc(v.created),'<button type="button" class="mini" data-adjust-rev="'+v.revision+'">Consultar</button>']))+
 (revision!==null?'<button type="button" class="mini" id="padlatest">Última revisión</button>':'')+'<button type="button" class="mini" id="padback">Volver al borrador</button>',null);
 $('save').classList.add('hidden');$('padback').onclick=()=>payrollDetail(base,allow,i);
 if($('padlatest'))$('padlatest').onclick=()=>payrollAdjustments(base,allow,i);
 $('fields').querySelectorAll('[data-adjust-rev]').forEach(b=>b.onclick=()=>payrollAdjustments(base,allow,i,Number(b.dataset.adjustRev)));
 $('fields').querySelectorAll('[data-adjust-remove]').forEach(b=>b.onclick=()=>modal('Retirar estimación','<p>Se guardará una nueva revisión. El histórico se conserva.</p>',()=>save(items.filter((_,n)=>n!==Number(b.dataset.adjustRemove)))));
 const money=v=>payrollScaled(v,2,100000000);
 if($('padextra'))$('padextra').onclick=()=>modal('Estimar paga extraordinaria','<p class="notice">La cuantía íntegra y los días computables son manuales. La modalidad es informativa; no distribuye importes entre nóminas.</p>'+select('mode','Modalidad',[['separate','Separada'],['prorated','Prorrateada (estimación)']])+field('start','Inicio del devengo','date',true)+field('end','Fin del devengo','date',true)+field('eligible_days','Días computables','number',true,'min="0" max="366" step="1"')+field('full','Cuantía íntegra (€)','text',true,'inputmode="decimal"')+field('reference','Referencia ficticia','text',true,'maxlength="300"'),v=>save([...items,{kind:'extra',mode:v.mode,start:v.start,end:v.end,eligible_days:Number(v.eligible_days),full_cents:money(v.full),reference:v.reference}]));
 if($('padarrears'))$('padarrears').onclick=()=>modal('Estimar atrasos','<p class="notice">Diferencia entre importes mensuales anteriores y nuevos. No genera nómina complementaria.</p>'+field('origin_month','Mes de origen','month',true)+field('eligible_days','Días computables','number',true,'min="0" max="31" step="1"')+field('old','Importe mensual anterior (€)','text',true,'inputmode="decimal"')+field('new','Importe mensual revisado (€)','text',true,'inputmode="decimal"')+field('reference','Referencia ficticia','text',true,'maxlength="300"'),v=>save([...items,{kind:'arrears',origin_month:v.origin_month,eligible_days:Number(v.eligible_days),old_cents:money(v.old),new_cents:money(v.new),reference:v.reference}]));
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollIncidents(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/incident-estimates';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const x=d.estimate,items=x?.items||[],editable=allow&&d.editable;
 const clean=v=>({kind:v.kind,start:v.start,end:v.end,daily_base_cents:v.daily_base_cents,bands:v.bands.map(b=>({first:b.first,last:b.last,benefit_bp:b.benefit_bp,supplement_bp:b.supplement_bp}))});
 const save=list=>api(path,'POST',{revision:d.revision,items:list.map(clean)});
 modal('Incidencias salariales · '+d.month,'<p class="notice">Simulación ficticia. No guardar datos médicos ni reales. Los importes no se incluyen en la nómina. '+(d.outdated?'Origen desactualizado.':'')+'</p>'+
 table(['Clase','Intervalo','Días del mes','Prestación simulada','Complemento simulado','Acción'],items.map((v,n)=>[v.kind==='temporary_incapacity'?'IT simulada':'Otra incidencia',esc(v.start+' / '+v.end),v.month_days,payrollEuro(v.benefit_cents),payrollEuro(v.supplement_cents),'<button type="button" class="mini" data-inc-detail="'+n+'">Tramos</button>'+(editable?' <button type="button" class="mini" data-inc-remove="'+n+'">Retirar</button>':'')]))+
 table(['Subtotal independiente','Importe'],[['Prestación simulada',payrollEuro(x?.benefit_cents||0)],['Complemento simulado',payrollEuro(x?.supplement_cents||0)]])+
 (editable?'<button type="button" class="primary" id="pincnew">Nueva incidencia</button>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Fecha','Acción'],d.history.map(v=>[v.revision,esc(v.created),'<button type="button" class="mini" data-inc-rev="'+v.revision+'">Consultar</button>']))+
 (revision!==null?'<button type="button" class="mini" id="pinclatest">Última revisión</button>':'')+'<button type="button" class="mini" id="pincback">Volver al borrador</button>',null);
 $('save').classList.add('hidden');$('pincback').onclick=()=>payrollDetail(base,allow,i);
 if($('pinclatest'))$('pinclatest').onclick=()=>payrollIncidents(base,allow,i);
 $('fields').querySelectorAll('[data-inc-rev]').forEach(b=>b.onclick=()=>payrollIncidents(base,allow,i,Number(b.dataset.incRev)));
 $('fields').querySelectorAll('[data-inc-detail]').forEach(b=>b.onclick=()=>{const v=items[Number(b.dataset.incDetail)];modal('Tramos de incidencia',table(['Desde día','Hasta día','Días del mes','Prestación %','Complemento %','Prestación','Complemento'],v.bands.map(t=>[t.first,t.last,t.month_days,payrollRate(t.benefit_bp*100),payrollRate(t.supplement_bp*100),payrollEuro(t.benefit_cents),payrollEuro(t.supplement_cents)]))+'<button type="button" class="mini" id="pincdetailback">Volver</button>',null);$('save').classList.add('hidden');$('pincdetailback').onclick=()=>payrollIncidents(base,allow,i,revision)});
 $('fields').querySelectorAll('[data-inc-remove]').forEach(b=>b.onclick=()=>modal('Retirar incidencia','<p>Se guardará una nueva revisión.</p>',()=>save(items.filter((_,n)=>n!==Number(b.dataset.incRemove)))));
 if($('pincnew'))$('pincnew').onclick=()=>{modal('Preparar incidencia','<p class="notice">Solo datos ficticios. El número de tramos determina los campos de la siguiente pantalla.</p>'+select('count','Número de tramos',Array.from({length:20},(_,n)=>[String(n+1),String(n+1)]))+'<button type="button" class="primary" id="pinccontinue">Continuar</button>',null);$('save').classList.add('hidden');$('pinccontinue').onclick=()=>{const count=Number($('f_count').value);
 modal('Configurar incidencia',select('kind','Clase de simulación',[['temporary_incapacity','Incapacidad temporal ficticia'],['other','Otra incidencia ficticia']])+field('start','Inicio del intervalo','date',true)+field('end','Fin del intervalo','date',true)+field('daily','Base diaria manual (€)','text',true,'inputmode="decimal"')+
 '<p class="notice">Tramos consecutivos numerados desde el día 1 del intervalo completo, aunque empiece en un mes anterior. No usar tipos legales sin validación.</p>'+
 Array.from({length:count},(_,n)=>'<h3>Tramo '+(n+1)+'</h3>'+field('first'+n,'Desde día','number',true,'min="1" max="730" step="1"')+field('last'+n,'Hasta día','number',true,'min="1" max="730" step="1"')+field('benefit'+n,'Prestación (%)','text',true,'inputmode="decimal"')+field('supplement'+n,'Complemento (%)','text',true,'inputmode="decimal"')).join(''),
 v=>save([...items,{kind:v.kind,start:v.start,end:v.end,daily_base_cents:payrollScaled(v.daily,2,10000000),bands:Array.from({length:count},(_,n)=>({first:Number(v['first'+n]),last:Number(v['last'+n]),benefit_bp:payrollScaled(v['benefit'+n],2,10000),supplement_bp:payrollScaled(v['supplement'+n],2,10000)}))}]));prefill({first0:1});
 }};
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollSettlements(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/settlement-estimates';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const x=d.estimate;
 modal('Finiquito e indemnización · '+d.month,'<p class="notice">Estimación ficticia independiente. No acredita deuda, extinción legal, derecho de cobro ni importe pagadero.</p>'+
 (d.termination?'<p>Extinción registrada: '+esc(d.termination.effective)+' · Evento '+d.termination.ordinal+'</p>':'<p class="notice">Se requiere extinción registrada en el mes del borrador.</p>')+
 (d.outdated?'<p class="notice">Origen desactualizado.</p>':'')+
 (x?table(['Concepto','Importe'],[['Salario pendiente',payrollEuro(x.inputs.salary_cents)],['Pagas pendientes',payrollEuro(x.inputs.extra_cents)],['Otros conceptos pendientes',payrollEuro(x.inputs.other_cents)],['Vacaciones pendientes estimadas',payrollEuro(x.vacation_cents)],['Total finiquito antes de deducciones',payrollEuro(x.settlement_gross_cents)],['Deducciones manuales',payrollEuro(x.inputs.deductions_cents)],['Saldo estimado del finiquito',payrollEuro(x.settlement_balance_cents)],['Indemnización manual independiente',payrollEuro(x.indemnity_cents)],['Estimación conjunta',payrollEuro(x.combined_estimate_cents)]])+(x.negative_settlement?'<p class="notice">Saldo de finiquito negativo: requiere revisión, no autoriza descuentos.</p>':''):'<p>Sin estimación guardada.</p>')+
 (x?'<button type="button" class="mini" id="psettlepdf">Descargar liquidación de ensayo PDF</button>':'')+
 (allow&&d.editable?'<button type="button" class="primary" id="psettlenew">Preparar estimación</button>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Fecha','Acción'],d.history.map(v=>[v.revision,esc(v.created),'<button type="button" class="mini" data-settle-rev="'+v.revision+'">Consultar</button>']))+
 (revision!==null?'<button type="button" class="mini" id="psettlelatest">Última revisión</button>':'')+'<button type="button" class="mini" id="psettleback">Volver al borrador</button>',null,'report');
 $('save').classList.add('hidden');$('psettleback').onclick=()=>payrollDetail(base,allow,i);
 if($('psettlepdf'))$('psettlepdf').onclick=()=>payrollPdfDownload(base,i,'settlement',d.selected_revision);
 if($('psettlelatest'))$('psettlelatest').onclick=()=>payrollSettlements(base,allow,i);
 $('fields').querySelectorAll('[data-settle-rev]').forEach(b=>b.onclick=()=>payrollSettlements(base,allow,i,Number(b.dataset.settleRev)));
 if($('psettlenew'))$('psettlenew').onclick=()=>{
 const defs=[['salary_cents','Salario pendiente (€)'],['extra_cents','Pagas pendientes (€)'],['other_cents','Otros conceptos pendientes (€)'],['vacation_days_x100','Días de vacaciones pendientes'],['vacation_daily_cents','Valor diario de vacaciones (€)'],['deductions_cents','Deducciones manuales (€)'],['indemnity_cents','Indemnización manual (€)']];
 modal('Preparar finiquito ficticio','<p class="notice">Introduce únicamente cantidades pendientes, sin repetir salarios, pagas, atrasos ni deducciones ya liquidados. No se calcula automáticamente indemnización, IRPF ni cotizaciones.</p>'+recordSection('Retribuciones pendientes',defs.slice(0,3).map(([k,t])=>field(k,t,'text',true,'inputmode="decimal"')).join(''))+recordSection('Vacaciones pendientes',defs.slice(3,5).map(([k,t])=>field(k,t,'text',true,'inputmode="decimal"')).join(''))+recordSection('Deducciones e indemnización',defs.slice(5).map(([k,t])=>field(k,t,'text',true,'inputmode="decimal"')).join(''))+'<label><input id="psettleconfirm" type="checkbox" required> Confirmo que no duplico importes de otras liquidaciones.</label>',
 v=>{if(!$('psettleconfirm').checked)throw Error('Confirma que no hay duplicidad');return api(path,'POST',{revision:d.revision,termination_ordinal:d.termination.ordinal,confirm_no_double_count:true,inputs:Object.fromEntries(defs.map(([k])=>[k,payrollScaled(v[k],2,k==='vacation_days_x100'?36600:100000000)]))})},'record');
 prefill(Object.fromEntries(defs.map(([k])=>[k,((x?.inputs[k]||0)/100).toFixed(2)])));
 };
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollPdfDownload(base,i,kind,revision){
 const g=modalGeneration;
 try{
  const r=await fetch('/api'+base+'/payroll/'+i+'/documents/'+kind+'?revision='+revision,{headers:{'X-ERP-Request':'1'},cache:'no-store'});
  if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.detail||'Documento no disponible')}
  const blob=await r.blob();if(base!==p()||g!==modalGeneration)return;
  const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download='ERP360-'+kind+'-B'+i+'-R'+revision+'.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

const payrollAccountRoles={salary:'Retribuciones salariales',non_salary:'Retribuciones extrasalariales',employer_cost:'Cotización a cargo de empresa',social_security:'Cuotas de Seguridad Social',withholding:'Retención IRPF',manual_deduction:'Deducciones manuales',payable:'Remuneraciones pendientes'};
async function payrollAccounting(base,allow,i,revision=null){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/accounting-proposals';
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const x=d.proposal;
 modal('Propuesta contable de ensayo · '+d.month,'<p class="notice">No contabilizada. No genera asientos en el diario, deudas ni pagos. '+(d.outdated?'Propuesta histórica desactualizada.':'')+'</p>'+
 (d.problems.length?table(['Requisitos pendientes'],d.problems.map(v=>[esc(v)])):'<p>Cálculo de origen R'+d.calculation_revision+'</p>')+
 (x?table(['Partida','Cuenta','Debe','Haber'],x.lines.map(v=>[esc(v.label||payrollAccountRoles[v.role]),esc(v.account_code+' · '+v.account_name),payrollEuro(v.debit_cents),payrollEuro(v.credit_cents)]).concat([['TOTAL','',payrollEuro(x.debit_cents),payrollEuro(x.credit_cents)]])):'<p>Sin propuesta guardada.</p>')+
 (allow&&d.editable?'<button type="button" class="primary" id="paccountnew">Preparar propuesta</button>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Cálculo','Fecha','Acción'],d.history.map(v=>[v.revision,v.calculation_revision,esc(v.created),'<button type="button" class="mini" data-account-rev="'+v.revision+'">Consultar</button>']))+
 (revision!==null?'<button type="button" class="mini" id="paccountlatest">Última revisión</button>':'')+'<button type="button" class="mini" id="paccountback">Volver al cálculo</button>',null,'report');
 $('save').classList.add('hidden');$('paccountback').onclick=()=>payrollCalculation(base,allow,i);
 if($('paccountlatest'))$('paccountlatest').onclick=()=>payrollAccounting(base,allow,i);
 $('fields').querySelectorAll('[data-account-rev]').forEach(b=>b.onclick=()=>payrollAccounting(base,allow,i,Number(b.dataset.accountRev)));
 if($('paccountnew')){$('paccountnew').disabled=!d.accounts.length;$('paccountnew').onclick=()=>{
 const items=d.required_items,roles=items.map(v=>v.role);
 modal('Seleccionar cuentas contables','<p class="notice">Revisa la naturaleza de cada partida. Cada concepto se asigna individualmente. No se presupone una cuenta legal correcta.</p>'+
 recordSection('Asignación de cuentas por concepto',items.map(v=>select(v.role,(v.label||payrollAccountRoles[v.role])+' · '+payrollEuro(v.debit_cents||v.credit_cents),[['','Seleccionar cuenta'],...d.accounts.map(a=>[a.id,a.code+' · '+a.name])])).join(''))+
 '<label><input id="paccountconfirm" type="checkbox" required> Confirmo la asignación de cuentas para esta simulación.</label>',
 v=>{if(!$('paccountconfirm').checked||roles.some(k=>!v[k]))throw Error('Selecciona y confirma todas las cuentas');return api(path,'POST',{revision:d.revision,calculation_revision:d.calculation_revision,accounts:Object.fromEntries(roles.map(k=>{const a=d.accounts.find(a=>a.id===Number(v[k]));return [k,{id:a.id,revision:a.revision}]})),confirm_mapping:true,method:'synthetic_accounting_v2'})},'record');
 }};
 }catch(e){if(base===p())toast(e.message)}
}

const payrollApprovalStates={none:'Sin presentar',pending:'Pendiente de revisión',approved:'Aprobada de ensayo',returned:'Devuelta a preparación',closed:'Cerrada de ensayo'};
const payrollApprovalActions={submit:'Presentar a revisión',approve:'Aprobar ensayo',return:'Devolver a preparación',close:'Cerrar ensayo'};
async function payrollApproval(base,allow,i){
 const g=++modalGeneration,path=base+'/payroll/'+i+'/approval';
 try{const d=await api(path);if(base!==p()||g!==modalGeneration)return;
 const x=d.snapshot||d.current;
 modal('Revisión y cierre de nómina','<p class="notice">Exclusivamente simulación. No autoriza pago ni contabilización. El cierre no admite reapertura en esta versión.</p>'+
 '<h3>'+esc(payrollApprovalStates[d.state])+' · R'+d.revision+'</h3>'+
 (d.outdated?'<p class="notice">Los orígenes actuales difieren de la revisión presentada.</p>':'')+
 (d.problems.length?table(['Requisitos'],d.problems.map(v=>[esc(v)])):'')+
 (x?table(['Cálculo','Propuesta','Líquido','Coste empresarial'],[[x.calculation_revision,x.proposal_revision,payrollEuro(x.totals.net_cents),payrollEuro(x.totals.employer_cost_cents)]]):'')+
 '<div class="actionbar">'+d.actions.map(a=>'<button type="button" class="mini" data-approval-action="'+a+'">'+esc(payrollApprovalActions[a])+'</button>').join('')+'</div>'+
 '<h3>Historial de decisiones</h3>'+table(['Revisión','Estado','Usuario','Motivo','Fecha'],d.history.map(v=>[v.revision,esc(payrollApprovalStates[v.state]),v.actor,esc(v.reason),esc(v.created)]))+
 '<button type="button" class="mini" id="papback">Volver al cálculo</button>',null);
 $('save').classList.add('hidden');$('papback').onclick=()=>payrollCalculation(base,allow,i);
 $('fields').querySelectorAll('[data-approval-action]').forEach(b=>b.onclick=()=>{
 const action=b.dataset.approvalAction,source=action==='submit'?d.current:d.snapshot;
 modal(payrollApprovalActions[action],'<p class="notice">'+(action==='close'?'Cierre irreversible en esta versión. ': '')+'Confirma únicamente una decisión de ensayo.</p><label>Motivo<input id="papreason" maxlength="500" required></label><label><input id="papconfirm" type="checkbox" required> Confirmo la decisión y las revisiones indicadas.</label>',
 ()=>{if(!$('papconfirm').checked||!$('papreason').value.trim())throw Error('Indica el motivo y confirma');return api(path,'POST',{revision:d.revision,action,reason:$('papreason').value.trim(),calculation_revision:source.calculation_revision,proposal_revision:source.proposal_revision})});
 });
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollRemittances(base,allow,month,offset=0){
 const g=++modalGeneration,path=base+'/payroll-remittances';
 try{const d=await api(path+'?month='+encodeURIComponent(month)+'&offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Remesas salariales de ensayo · '+month,'<p class="notice">Sin ejecución bancaria ni contabilización. Solo datos ficticios.</p>'+
 table(['Código','Estado','Total','Acción'],d.items.map(v=>[esc(v.code),esc(({prepared:'Preparada',authorized:'Autorizada de ensayo',cancelled:'Cancelada'})[v.state]),payrollEuro(v.total_cents),'<button type="button" class="mini" data-remit="'+v.id+'">Ver</button>']))+
 (access('tesoreria',true)?'<button type="button" class="primary" id="premnew">Preparar remesa</button>':'')+
 '<button type="button" class="mini" id="premprev">Anterior</button><button type="button" class="mini" id="premnext">Siguiente</button><button type="button" class="mini" id="premback">Volver a nóminas</button>',null);
 $('save').classList.add('hidden');$('premback').onclick=()=>payrollList(base,allow,month);
 $('premprev').disabled=offset===0;$('premnext').disabled=d.items.length<100;
 $('premprev').onclick=()=>payrollRemittances(base,allow,month,Math.max(0,offset-100));$('premnext').onclick=()=>payrollRemittances(base,allow,month,offset+100);
 if($('premnew'))$('premnew').onclick=()=>payrollRemittanceNew(base,allow,month);
 $('fields').querySelectorAll('[data-remit]').forEach(b=>b.onclick=()=>payrollRemittanceDetail(base,allow,month,Number(b.dataset.remit)));
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollRemittanceNew(base,allow,month,offset=0){
 const g=++modalGeneration,path=base+'/payroll-remittances';
 try{const d=await api(path+'/options?month='+encodeURIComponent(month)+'&offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Preparar remesa salarial de ensayo',field('code','Código')+field('execution_date','Fecha prevista','date')+
 select('bank','Banco general',d.banks.map(b=>[b.id,b.code+' · '+b.name]))+
 '<h3>Nóminas cerradas disponibles</h3>'+table(['Seleccionar','Trabajador','Líquido'],d.items.map(v=>['<input type="checkbox" data-salary="'+v.draft_id+'">',esc(v.worker_code),payrollEuro(v.amount_cents)]))+
 '<button type="button" class="mini" id="premoptprev">Anterior</button><button type="button" class="mini" id="premoptnext">Siguiente</button><p class="sub">Cada remesa puede incluir hasta 100 nóminas de la página actual.</p>'+
 '<label><input id="premconfirm" type="checkbox" required> Confirmo que es una simulación sin efectos bancarios.</label>',
 f=>{const b=d.banks.find(v=>v.id===Number(f.bank));const ids=[...$('fields').querySelectorAll('[data-salary]:checked')].map(v=>Number(v.dataset.salary));if(!b||!ids.length||!$('premconfirm').checked)throw Error('Selecciona banco, nóminas y confirma');return api(path,'POST',{code:f.code.trim().toUpperCase(),month,treasury_id:b.id,bank_revision:b.revision,execution_date:f.execution_date,items:d.items.filter(v=>ids.includes(v.draft_id)).map(v=>({draft_id:v.draft_id,approval_revision:v.approval_revision})),confirm_lab:true})});
 $('save').disabled=!d.items.length||!d.banks.length;$('premoptprev').disabled=offset===0;$('premoptnext').disabled=!d.more;
 $('premoptprev').onclick=()=>payrollRemittanceNew(base,allow,month,Math.max(0,offset-100));$('premoptnext').onclick=()=>payrollRemittanceNew(base,allow,month,offset+100);
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollRemittanceDetail(base,allow,month,i){
 const g=++modalGeneration,path=base+'/payroll-remittances/'+i;
 try{const d=await api(path);if(base!==p()||g!==modalGeneration)return;const x=d.snapshot;
 const mayReview=access('tesoreria',true)&&access('nominas_aprobacion',true)&&!d.own_batch;
 modal('Remesa '+x.code,'<p class="notice">Ensayo: no es una orden SEPA ni bancaria.</p>'+
 table(['Banco','Fecha prevista','Total','Estado'],[[esc(x.bank.name),esc(x.execution_date),payrollEuro(x.total_cents),esc(d.state)]])+
 table(['Trabajador','Cierre','Líquido'],x.items.map(v=>[esc(v.worker_code),v.approval_revision,payrollEuro(v.amount_cents)]))+
 (d.state==='prepared'&&mayReview?'<button type="button" class="mini" data-premdecision="authorize">Autorizar ensayo</button>':'')+
 ((d.state==='prepared'&&access('tesoreria',true))||(d.state==='authorized'&&mayReview)?'<button type="button" class="mini" data-premdecision="cancel">Cancelar remesa</button>':'')+
 (d.state==='authorized'?'<a class="mini" href="/api'+path+'/export" download>Exportar JSON de ensayo</a>':'')+
 table(['Revisión','Estado','Responsable','Motivo'],d.history.map(v=>[v.revision,esc(v.state),v.actor,esc(v.reason)]))+'<button type="button" class="mini" id="premdetailback">Volver</button>',null);
 $('save').classList.add('hidden');$('premdetailback').onclick=()=>payrollRemittances(base,allow,month);
 $('fields').querySelectorAll('[data-premdecision]').forEach(b=>b.onclick=()=>modal('Decisión de remesa de ensayo',field('reason','Motivo'),f=>api(path+'/decision','POST',{revision:d.revision,action:b.dataset.premdecision,reason:f.reason})));
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollReports(base,allow,start,end){
 const g=++modalGeneration,path=base+'/payroll-reports',qs=new URLSearchParams({start,end});
 try{const d=await api(path+'?'+qs);if(base!==p()||g!==modalGeneration)return;
 const t=d.totals;
 const headers=['Nóminas','Devengado','Cuotas trabajador','Cuotas empresa','Retención','Líquido','Coste parcial'];
 const vals=v=>[v.payroll_count,...['gross_cents','worker_contributions_cents','employer_contributions_cents','withholding_cents','net_cents','employer_cost_cents'].map(k=>payrollEuro(v[k]))];
 modal('Informes salariales internos','<p class="notice">Solo nóminas cerradas de ensayo. No acredita pago ni retenciones fiscales reales. Adscripción al cierre de jornada, agrupada por nombre.</p>'+
 field('start','Desde','month')+field('end','Hasta','month')+'<button type="button" class="mini" id="prun">Consultar</button>'+
 '<h3>Totales · '+esc(d.start)+' / '+esc(d.end)+'</h3>'+table(headers,[vals(t)])+
 '<p>Borradores abiertos excluidos: '+d.excluded_open_drafts+'</p>'+
 '<h3>Resumen mensual</h3>'+table(['Mes',...headers],d.monthly.map(v=>[esc(v.month),...vals(v)]))+
 '<h3>Por trabajador</h3>'+table(['Código',...headers],d.workers.map(v=>[esc(v.worker_code),...vals(v)]))+
 '<h3>Centros al cierre</h3>'+table(['Centro',...headers],d.centers.map(v=>[esc(v.center),...vals(v)]))+
 '<h3>Departamentos al cierre</h3>'+table(['Departamento',...headers],d.departments.map(v=>[esc(v.department),...vals(v)]))+
 '<h3>Retención por ejercicio simulado</h3>'+table(['Ejercicio','Nóminas','Retención'],d.retention_by_simulated_year.map(v=>[v.tax_year,v.payroll_count,payrollEuro(v.withholding_cents)]))+
 '<div class="actionbar"><a class="mini" download href="/api'+path+'/export?'+qs+'&format=xlsx">Exportar Excel</a><a class="mini" download href="/api'+path+'/export?'+qs+'&format=pdf">Exportar PDF</a><button type="button" class="mini" id="prback">Volver a nóminas</button></div>',null);
 $('save').classList.add('hidden');prefill({start,end});
 $('prun').onclick=()=>{if($('form').reportValidity())payrollReports(base,allow,$('f_start').value,$('f_end').value)};
 $('prback').onclick=()=>payrollList(base,allow,start);
 }catch(e){if(base===p())toast(e.message)}
}

const exchangeKinds={retentions_period:'Retenciones por período simulado',retentions_annual:'Retenciones anuales por trabajador',contributions:'Cotizaciones simuladas',contracts:'Referencias contractuales',worker_summary:'Resumen salarial individual'};
async function payrollExchange(base,allow,month,offset=0){
 const g=++modalGeneration,path=base+'/payroll-exchange';
 try{const d=await api(path+'?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Expedientes de intercambio de ensayo','<p class="notice">No son modelos oficiales, certificados ni ficheros RED, SILTRA o Contrat@. No se transmiten datos.</p>'+
 table(['Código','Tipo','Desde','Hasta','Acción'],d.items.map(v=>[esc(v.code),esc(exchangeKinds[v.kind]),esc(v.start_month),esc(v.end_month),'<button type="button" class="mini" data-exchange="'+v.id+'">Ver</button>']))+
 (allow&&access('nominas_intercambio',true)?'<button type="button" class="primary" id="pexnew">Preparar expediente</button>':'')+
 '<button type="button" class="mini" id="pexprev">Anterior</button><button type="button" class="mini" id="pexnext">Siguiente</button><button type="button" class="mini" id="pexback">Volver</button>',null);
 $('save').classList.add('hidden');$('pexback').onclick=()=>payrollList(base,allow,month);
 $('pexprev').disabled=offset===0;$('pexnext').disabled=d.items.length<100;
 $('pexprev').onclick=()=>payrollExchange(base,allow,month,Math.max(0,offset-100));$('pexnext').onclick=()=>payrollExchange(base,allow,month,offset+100);
 if($('pexnew'))$('pexnew').onclick=()=>{
 modal('Preparar intercambio interno',select('kind','Tipo',Object.entries(exchangeKinds))+field('start','Mes inicial','month')+field('end','Mes final','month')+'<button type="button" class="primary" id="pexpreview">Previsualizar</button>',null);
 $('save').classList.add('hidden');prefill({start:month,end:month});
 $('pexpreview').onclick=()=>{if($('form').reportValidity())payrollExchangePreview(base,allow,month,$('f_kind').value,$('f_start').value,$('f_end').value)};
 };
 $('fields').querySelectorAll('[data-exchange]').forEach(b=>b.onclick=()=>payrollExchangeDetail(base,allow,month,Number(b.dataset.exchange)));
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollExchangePreview(base,allow,month,kind,start,end){
 const g=++modalGeneration,path=base+'/payroll-exchange';
 try{const d=await api(path+'/preview?'+new URLSearchParams({kind,start,end}));if(base!==p()||g!==modalGeneration)return;const x=d.snapshot;
 modal('Previsualización de expediente','<p class="notice">'+esc(x.warning)+'</p><p>Nóminas: '+x.count+' · Borradores excluidos: '+x.excluded_open_drafts+'</p>'+
 table(['Código trabajador','Mes','Revisión cierre'],x.items.map(v=>[esc(v.worker_code),esc(v.month),v.approval_revision]))+
 field('code','Código de expediente')+'<label><input id="pexconfirm" type="checkbox" required> Confirmo uso exclusivamente de ensayo.</label>',
 f=>{if(!$('pexconfirm').checked)throw Error('Confirma el ensayo');return api(path,'POST',{code:f.code.trim().toUpperCase(),kind,start,end,digest:d.digest,confirm_lab:true})});
 $('save').disabled=!x.count;
 }catch(e){if(base===p())toast(e.message)}
}
async function payrollExchangeDetail(base,allow,month,i){
 const g=++modalGeneration,path=base+'/payroll-exchange/'+i;
 try{const d=await api(path);if(base!==p()||g!==modalGeneration)return;const x=d.snapshot;
 modal('Expediente '+d.code,'<p class="notice">'+esc(x.warning)+'</p><p>Huella SHA-256: '+esc(d.digest)+'</p>'+
 table(['Código','Mes','Cierre'],x.items.map(v=>[esc(v.worker_code),esc(v.month),v.approval_revision]))+
 '<a class="mini" download href="/api'+path+'/export">Descargar JSON interno</a><button type="button" class="mini" id="pexdetailback">Volver</button>',null);
 $('save').classList.add('hidden');$('pexdetailback').onclick=()=>payrollExchange(base,allow,month);
 }catch(e){if(base===p())toast(e.message)}
}

async function payrollReadiness(base,allow,month){
 const g=++modalGeneration;
 try{const d=await api(base+'/payroll-readiness');if(base!==p()||g!==modalGeneration)return;
 const labels={drafts:'Borradores',calculations:'Cálculos',proposals:'Propuestas',approval_events:'Decisiones',remittances:'Remesas',exchange_packages:'Expedientes',closed:'Cierres',duplicate_reservations:'Reservas duplicadas',closed_integrity:'Integridad de cierres',remittances_integrity:'Integridad de remesas',exchange_packages_integrity:'Integridad de expedientes'};
 modal('Diagnóstico salarial · Beta 1','<p class="notice">No apto para explotación comercial. '+esc(d.note)+'</p>'+
 '<h3>Registros de la empresa</h3>'+table(['Registro','Cantidad'],Object.entries(d.counts).map(([k,v])=>[esc(labels[k]||k),v]))+
 '<h3>Comprobaciones de muestra</h3>'+table(['Registro','Verificados'],Object.entries(d.sampled).map(([k,v])=>[esc(labels[k]||k),v]))+
 '<p>'+esc(d.sample_ok?'Sin incidencias detectadas en la muestra':'Se han detectado incidencias')+'</p>'+
 (d.truncated.length?'<p class="notice">Muestra limitada: '+esc(d.truncated.join(', '))+'</p>':'')+
 table(['Control','Incidencias'],Object.entries(d.issues).map(([k,v])=>[esc(labels[k]||k),v]))+
 '<h3>Bloqueos para producción</h3>'+d.blockers.map(v=>'<p>'+esc(v)+'</p>').join('')+
 '<button type="button" class="mini" id="preadback">Volver a nóminas</button>',null);
 $('save').classList.add('hidden');$('preadback').onclick=()=>payrollList(base,allow,month);
 }catch(e){if(base===p())toast(e.message)}
}

async function managementBudgets(base,yearId=null,offset=0){
 const g=++modalGeneration,path=base+'/management/budgets';
 try{const o=await api(path+'/options'+(yearId?'?year_id='+yearId:''));if(base!==p()||g!==modalGeneration)return;yearId=o.year_id;
 const d=yearId?await api(path+'?year_id='+yearId+'&offset='+offset):{items:[]};if(base!==p()||g!==modalGeneration)return;
 modal('Presupuestos económicos','<p class="notice">Control interno de ingresos y gastos por cuenta, período y centro. Sin centro significa no imputado.</p>'+
 select('year','Ejercicio',o.years.map(v=>[v.id,v.label]))+'<button type="button" class="mini" id="mbconsult">Consultar</button>'+
 (yearId&&access('gestion',true)?'<button type="button" class="primary" id="mbnew">Nuevo escenario</button>':'')+
 table(['Código','Escenario','Última revisión','Aprobada','Acción'],d.items.map(v=>[esc(v.code),esc(v.name),v.revision,v.approved_revision||'—','<button type="button" class="mini" data-budget="'+v.id+'">Ver</button>']))+
 '<button type="button" class="mini" id="mbprev">Anterior</button><button type="button" class="mini" id="mbnext">Siguiente</button>',null);
 $('save').classList.add('hidden');prefill({year:yearId});$('mbconsult').disabled=!o.years.length;
 $('mbconsult').onclick=()=>managementBudgets(base,Number($('f_year').value));
 $('mbprev').disabled=offset===0;$('mbnext').disabled=d.items.length<100;
 $('mbprev').onclick=()=>managementBudgets(base,yearId,Math.max(0,offset-100));$('mbnext').onclick=()=>managementBudgets(base,yearId,offset+100);
 if($('mbnew'))$('mbnew').onclick=()=>managementBudgetEdit(base,o,null);
 $('fields').querySelectorAll('[data-budget]').forEach(b=>b.onclick=()=>managementBudgetDetail(base,Number(b.dataset.budget)));
 }catch(e){if(base===p())toast(e.message)}
}
function managementBudgetEdit(base,o,d){
 const path=base+'/management/budgets',items=d?d.snapshot.items:[{}];let next=0;
 if(items.length>200){toast('Editor limitado a 200 partidas; utiliza la API para presupuestos mayores');return}
 if(!o.accounts.length||!o.periods.length){toast('Necesitas cuentas de grupos 6/7 y períodos');return}
 modal(d?'Nueva revisión de presupuesto':'Nuevo escenario presupuestario',
 (d?'':field('code','Código')+field('name','Nombre del escenario'))+field('reason','Motivo')+
 '<p class="notice">Hasta 200 partidas en este editor. Los importes se expresan en euros, sin separador de miles.</p>'+
 '<div id="mbrows"></div><button type="button" class="mini" id="mbadd">Añadir partida</button>',f=>{
 const list=[...$('mbrows').querySelectorAll('[data-mbrow]')].map(row=>{
 const n=row.dataset.mbrow,raw=$('f_mba'+n).value.trim(),m=/^(0|[1-9][0-9]{0,10})(?:[,.]([0-9]{1,2}))?$/.exec(raw);
 if(!m)throw Error('Importe inválido');const amount=Number(m[1])*100+Number((m[2]||'').padEnd(2,'0'));if(amount>1e12)throw Error('Importe fuera de rango');
 const period=Number($('f_mbp'+n).value),account=Number($('f_mbc'+n).value),z=$('f_mbz'+n).value;
 if(!period||!account)throw Error('Selecciona período y cuenta');
 return {period_id:period,account_id:account,center_id:z==='none'?null:Number(z),planned_cents:amount};
 });
 if(!list.length)throw Error('Añade al menos una partida');
 return d?api(path+'/'+d.budget.id,'PUT',{revision:d.latest_revision,items:list,reason:f.reason}):api(path,'POST',{year_id:o.year_id,code:f.code.trim().toUpperCase(),name:f.name,items:list,reason:f.reason});
 });
 function add(v={}){
 if($('mbrows').children.length>=200){toast('Máximo de 200 partidas');return}
 const n=next++,row=document.createElement('div');row.className='recordgrid';row.dataset.mbrow=n;
 row.innerHTML=select('mbp'+n,'Período',o.periods.map(p=>[p.id,p.start_date+' / '+p.end_date]))+
 select('mbc'+n,'Cuenta',[['','Seleccionar'],...o.accounts.map(a=>[a.id,a.code+' · '+a.name])])+
 select('mbz'+n,'Centro',[['none','Sin centro'],...o.centers.map(z=>[z.id,z.code+' · '+z.name])])+
 field('mba'+n,'Presupuesto (€)')+'<button type="button" class="mini" data-mbremove>Quitar partida</button>';
 $('mbrows').append(row);
 if(v.period_id!==undefined)$('f_mbp'+n).value=String(v.period_id);
 if(v.account_id!==undefined)$('f_mbc'+n).value=String(v.account_id);
 if(v.center_id!==undefined)$('f_mbz'+n).value=v.center_id===null?'none':String(v.center_id);
 if(v.planned_cents!==undefined)$('f_mba'+n).value=(v.planned_cents/100).toFixed(2);
 row.querySelector('[data-mbremove]').onclick=()=>row.remove();
 }
 items.forEach(add);$('mbadd').onclick=()=>add();
}
async function managementBudgetDetail(base,i,revision=null){
 const g=++modalGeneration,path=base+'/management/budgets/'+i;
 try{const d=await api(path+(revision===null?'':'?revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const o=await api(base+'/management/budgets/options?year_id='+d.budget.year_id);if(base!==p()||g!==modalGeneration)return;
 const current=d.revision===d.latest_revision;
 const name=(arr,id)=>arr.find(v=>v.id===id)?.code||String(id);
 modal('Presupuesto '+d.budget.code,'<p class="notice">'+esc(d.budget.name)+' · R'+d.revision+' · '+(d.state==='approved'?'Aprobada':'Borrador')+'</p>'+
 table(['Período ID','Cuenta','Centro','Importe'],d.snapshot.items.slice(0,200).map(v=>[v.period_id,esc(name(o.accounts,v.account_id)),v.center_id===null?'Sin centro':esc(name(o.centers,v.center_id)),eur(v.planned_cents)]))+
 '<p>Partidas: '+d.snapshot.items.length+(d.snapshot.items.length>200?' · Mostrando primeras 200':'')+'</p>'+
 (current&&access('gestion',true)?'<button type="button" class="mini" id="mbedit">Nueva revisión</button>':'')+
 (current&&d.state==='draft'&&!d.own_revision&&access('gestion_aprobacion',true)?'<button type="button" class="mini" id="mbapprove">Aprobar revisión</button>':'')+
 '<button type="button" class="mini" id="mbcompare">Comparar revisión</button><button type="button" class="mini" id="mbexecution">Ejecución presupuestaria</button><button type="button" class="mini" id="mbforecast">Previsión económica</button>'+
 (d.approved_revision?'<button type="button" class="mini" id="mbapproved">Comparar última aprobada</button>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Estado','Responsable','Motivo','Acción'],d.history.map(v=>[v.revision,esc(v.state),v.actor,esc(v.reason),'<button type="button" class="mini" data-mbrev="'+v.revision+'">Ver</button>']))+
 '<button type="button" class="mini" id="mbback">Volver</button>',null);
 $('save').classList.add('hidden');$('mbback').onclick=()=>managementBudgets(base,d.budget.year_id);
 if($('mbedit'))$('mbedit').onclick=()=>managementBudgetEdit(base,o,d);
 if($('mbapprove'))$('mbapprove').onclick=()=>modal('Aprobar presupuesto R'+d.revision,'<p class="notice">Se conservará la revisión aprobada como referencia histórica.</p>'+field('reason','Motivo'),f=>api(path+'/approve','POST',{revision:d.revision,digest:d.digest,reason:f.reason}));
 $('mbcompare').onclick=()=>managementBudgetComparison(base,i,d.revision);$('mbexecution').onclick=()=>managementExecution(base,i,d.revision);$('mbforecast').onclick=()=>managementForecast(base,i,d.revision);
 if($('mbapproved'))$('mbapproved').onclick=()=>managementBudgetComparison(base,i,d.approved_revision);
 $('fields').querySelectorAll('[data-mbrev]').forEach(b=>b.onclick=()=>managementBudgetDetail(base,i,Number(b.dataset.mbrev)));
 }catch(e){if(base===p())toast(e.message)}
}
async function managementBudgetComparison(base,i,rev,asOf=null){
 const g=++modalGeneration;try{const d=await api(base+'/management/budgets/'+i+'/comparison?revision='+rev+(asOf===null?'':'&as_of='+asOf));if(base!==p()||g!==modalGeneration)return;
 const t=d.totals;
 modal('Desviaciones presupuestarias','<p class="notice">R'+rev+' · '+(d.state==='approved'?'Referencia aprobada':'Simulación de borrador')+' · Corte contable '+d.as_of+'. Solo diario contabilizado; excluye asientos especiales de cierre y apertura.</p>'+
 field('cut','Corte de numeración','number',true,'min="0" step="1" max="'+d.latest_number+'"')+'<button type="button" class="mini" id="mbcut">Recalcular</button>'+
 table(['Concepto','Previsto','Real'],[['Ingresos',eur(t.planned_income_cents),eur(t.actual_income_cents)],['Gastos',eur(t.planned_expense_cents),eur(t.actual_expense_cents)],['Resultado grupos 6/7',eur(t.planned_margin_cents),eur(t.actual_margin_cents)]])+
 '<h3>Partidas · primeras 200 de '+d.rows.length+'</h3>'+table(['Período ID','Cuenta','Centro ID','Previsto','Real','Favorable','Presupuestada'],d.rows.slice(0,200).map(v=>[v.period_id,esc(v.account_code),v.center_id===null?'Sin centro':v.center_id,eur(v.planned_cents),eur(v.actual_cents),eur(v.favorable_cents),v.budgeted?'Sí':'No']))+
 '<button type="button" class="mini" id="mbcmpback">Volver</button>',null);
 $('save').classList.add('hidden');prefill({cut:d.as_of});$('mbcut').onclick=()=>{if($('form').reportValidity())managementBudgetComparison(base,i,rev,Number($('f_cut').value))};
 $('mbcmpback').onclick=()=>managementBudgetDetail(base,i,rev);
 }catch(e){if(base===p())toast(e.message)}
}

async function analyticsHome(base,year=null){
 const g=++modalGeneration,path=base+'/management/analytics';
 try{const d=await api(path+'/dimensions');if(base!==p()||g!==modalGeneration)return;
 modal('Contabilidad analítica','<p class="notice">Dimensiones independientes. No se modifican los asientos financieros ni se suman dimensiones entre sí.</p>'+
 select('year','Ejercicio',d.years.map(v=>[v.id,v.label]))+
 (access('analitica',true)?'<button type="button" class="primary" id="annew">Nueva dimensión</button>':'')+
 table(['Código','Dimensión','Acción'],d.dimensions.map(v=>[esc(v.code),esc(v.name),'<button type="button" class="mini" data-an-dim="'+v.id+'">Gestionar</button>'])),null);
 $('save').classList.add('hidden');prefill({year:year||d.years[0]?.id});
 if($('annew'))$('annew').onclick=()=>modal('Nueva dimensión analítica',field('code','Código')+field('name','Denominación'),f=>api(path+'/dimensions','POST',{code:f.code.trim().toUpperCase(),name:f.name}));
 $('fields').querySelectorAll('[data-an-dim]').forEach(b=>b.onclick=()=>{const y=Number($('f_year').value);if(!y){toast('Crea un ejercicio contable');return}analyticsLines(base,y,Number(b.dataset.anDim))});
 }catch(e){if(base===p())toast(e.message)}
}
async function analyticsLines(base,year,dim,offset=0){
 const g=++modalGeneration,path=base+'/management/analytics',qs=new URLSearchParams({year_id:year,dimension_id:dim,offset});
 try{const d=await api(path+'/lines?'+qs);if(base!==p()||g!==modalGeneration)return;
 modal('Analítica · '+d.dimension.name,'<p class="notice">Partidas contabilizadas de los grupos 6 y 7. Las imputaciones se registran de manera independiente.</p>'+
 '<h3>Valores de la dimensión</h3>'+table(['Código','Denominación'],d.values.map(v=>[esc(v.code),esc(v.name)]))+
 (access('analitica',true)?'<button type="button" class="mini" id="anvalue">Nuevo valor</button>':'')+
 '<button type="button" class="mini" id="anreport">Informe conciliado</button><button type="button" class="mini" id="anrules">Reglas de reparto</button><button type="button" class="mini" id="antree">Jerarquía de valores</button>'+(access('gestion')?'<button type="button" class="mini" id="projectopen">Presupuestos por proyecto</button>':'')+
 '<h3>Partidas contables</h3>'+table(['Asiento','Fecha','Cuenta','Importe','Revisión','Acción'],d.items.map(v=>[v.number,esc(v.entry_date),esc(v.account_code),eur(v.account_code.startsWith('6')?v.debit-v.credit:v.credit-v.debit),v.revision,'<button type="button" class="mini" data-an-line="'+v.id+'">Imputación</button>']))+
 '<button type="button" class="mini" id="anprev">Anterior</button><button type="button" class="mini" id="annext">Siguiente</button><button type="button" class="mini" id="anback">Volver</button>',null);
 $('save').classList.add('hidden');$('anprev').disabled=offset===0;$('annext').disabled=!d.more;
 $('anprev').onclick=()=>analyticsLines(base,year,dim,Math.max(0,offset-100));$('annext').onclick=()=>analyticsLines(base,year,dim,offset+100);$('anback').onclick=()=>analyticsHome(base,year);
 if($('anvalue'))$('anvalue').onclick=()=>modal('Nuevo valor analítico',field('code','Código')+field('name','Denominación'),f=>api(path+'/dimensions/'+dim+'/values','POST',{code:f.code.trim().toUpperCase(),name:f.name}));
 $('anreport').onclick=()=>analyticsReport(base,year,dim);$('anrules').onclick=()=>analyticRules(base,year,dim);$('antree').onclick=()=>analyticTree(base,year,dim);if($('projectopen'))$('projectopen').onclick=()=>projectList(base,year,dim);
 $('fields').querySelectorAll('[data-an-line]').forEach(b=>b.onclick=()=>analyticsAllocation(base,year,dim,Number(b.dataset.anLine)));
 }catch(e){if(base===p())toast(e.message)}
}
async function analyticsAllocation(base,year,dim,i){
 const g=++modalGeneration,path=base+'/management/analytics/lines/'+i;
 try{const d=await api(path+'?dimension_id='+dim);if(base!==p()||g!==modalGeneration)return;
 const x=d.snapshot,allow=access('analitica',true),sign=x.signed_cents<0?-1:1;
 let next=0;
 modal('Imputación · asiento '+d.number,'<p>'+esc(d.line.account_code)+' · '+esc(d.line.account_name)+' · '+eur(x.signed_cents)+'</p>'+
 '<p class="notice">Introduce importes positivos. Las partidas de signo negativo conservan su signo en el informe. El resto queda sin imputar. Eliminar todas las filas registra una desimputación.</p>'+
 '<div id="anrows"></div><p id="anbalance"></p>'+
 (allow?'<button type="button" class="mini" id="anadd">Añadir imputación</button>'+field('reason','Motivo de revisión'):'')+
 '<h3>Historial</h3>'+table(['Revisión','Responsable','Motivo'],d.history.map(v=>[v.revision,v.actor,esc(v.reason)]))+
 '<button type="button" class="mini" id="anreturn">Volver</button>',allow?f=>api(path,'PUT',{dimension_id:dim,revision:d.revision,items:read(),reason:f.reason}):null);
 function cents(raw){const m=/^(0|[1-9][0-9]{0,10})(?:[,.]([0-9]{1,2}))?$/.exec(raw.trim());if(!m)throw Error('Importe inválido');const v=Number(m[1])*100+Number((m[2]||'').padEnd(2,'0'));if(v<=0||v>1e12)throw Error('Importe fuera de rango');return v}
 function read(){return [...$('anrows').querySelectorAll('[data-an-row]')].map(row=>{const n=row.dataset.anRow;return {value_id:Number($('f_anv'+n).value),cents:cents($('f_ana'+n).value)}})}
 function balance(){try{const total=read().reduce((a,v)=>a+v.cents,0),remain=Math.abs(x.signed_cents)-total;$('anbalance').textContent=remain<0?'Exceso de imputación: '+eur(-remain):'Sin imputar: '+eur(sign*remain);if(allow)$('save').disabled=remain<0}catch(e){$('anbalance').textContent='Completa los importes';if(allow)$('save').disabled=true}}
 function add(v={}){
 if($('anrows').children.length>=100){toast('Máximo de 100 imputaciones');return}
 if(!d.values.length){toast('Crea primero un valor analítico');return}
 const n=next++,row=document.createElement('div');row.className='recordgrid';row.dataset.anRow=n;
 row.innerHTML=select('anv'+n,'Valor',d.values.map(v=>[v.id,v.code+' · '+v.name]))+field('ana'+n,'Importe (€)')+(allow?'<button type="button" class="mini" data-anremove>Quitar</button>':'');
 $('anrows').append(row);if(v.value_id!==undefined)$('f_anv'+n).value=v.value_id;if(v.cents!==undefined)$('f_ana'+n).value=(v.cents/100).toFixed(2);
 if(allow){row.querySelector('[data-anremove]').onclick=()=>{row.remove();balance()};$('f_ana'+n).oninput=balance}else row.querySelectorAll('input,select').forEach(e=>e.disabled=true);
 balance();
 }
 x.items.forEach(add);balance();if(allow)$('anadd').onclick=()=>add();else $('save').classList.add('hidden');
 $('anreturn').onclick=()=>analyticsLines(base,year,dim);
 }catch(e){if(base===p())toast(e.message)}
}
async function analyticsReport(base,year,dim,filters={}){
 const g=++modalGeneration,path=base+'/management/analytics/report',qs=new URLSearchParams({year_id:year,dimension_id:dim,...filters});
 try{const d=await api(path+'?'+qs);if(base!==p()||g!==modalGeneration)return;
 const t=d.totals;
 modal('Informe analítico · '+d.dimension.name,'<p class="notice">'+esc(d.note)+' · Conciliado con partidas contabilizadas de grupos 6 y 7, sin asientos especiales.</p>'+
 field('start','Desde','date')+field('end','Hasta','date')+field('as_of','Corte contable','number',true,'min="0" step="1" max="'+d.scope.latest_number+'"')+
 field('allocation_cut','Corte analítico','number',true,'min="0" step="1" max="'+d.latest_allocation_cut+'"')+
 '<button type="button" class="mini" id="anrun">Recalcular</button>'+
 '<p>Partidas imputadas íntegramente: '+d.fully_allocated_lines+' / '+d.line_count+'</p>'+
 table(['Valor','Ingresos','Gastos','Resultado'],[...d.groups.map(v=>[esc(v.name),eur(v.income_cents),eur(v.expense_cents),eur(v.margin_cents)]),['<strong>Total</strong>',eur(t.income_cents),eur(t.expense_cents),eur(t.margin_cents)]])+
 '<button type="button" class="mini" id="anreportback">Volver</button>',null);
 $('save').classList.add('hidden');prefill({start:d.scope.start,end:d.scope.end,as_of:d.scope.as_of,allocation_cut:d.allocation_cut});
 $('anrun').onclick=()=>{if($('form').reportValidity())analyticsReport(base,year,dim,{start:$('f_start').value,end:$('f_end').value,as_of:$('f_as_of').value,allocation_cut:$('f_allocation_cut').value})};
 $('anreportback').onclick=()=>analyticsLines(base,year,dim);
 }catch(e){if(base===p())toast(e.message)}
}

const analyticBases={percent:'Porcentaje (centésimas)',surface:'Superficie',workers:'Trabajadores',hours:'Horas',consumption:'Consumo',custom:'Otros pesos'};
async function analyticTree(base,year,dim){
 const g=++modalGeneration,path=base+'/management/rules/tree';
 try{const d=await api(path+'?dimension_id='+dim);if(base!==p()||g!==modalGeneration)return;
 const depth=new Map(),names=new Map(d.items.map(v=>[v.id,v.code+' · '+v.name]));
 const result=d.items.map(v=>{const n=v.parent_id===null?0:(depth.get(v.parent_id)||0)+1;depth.set(v.id,n);return [esc('— '.repeat(n)+v.code+' · '+v.name),esc(names.get(v.parent_id)||'Raíz')]});
 modal('Jerarquía analítica','<p class="notice">Los valores existentes son raíces. Los nuevos hijos conservan su relación histórica; todavía no se consolidan importes por niveles.</p>'+table(['Valor','Superior'],result)+
 (access('analitica',true)&&d.items.length?'<button type="button" class="mini" id="anchild">Nuevo valor subordinado</button>':'')+'<button type="button" class="mini" id="antback">Volver</button>',null);
 $('save').classList.add('hidden');$('antback').onclick=()=>analyticsLines(base,year,dim);
 if($('anchild'))$('anchild').onclick=()=>modal('Nuevo valor subordinado',select('parent','Valor superior',d.items.map(v=>[v.id,v.code+' · '+v.name]))+field('code','Código')+field('name','Nombre'),f=>api(path,'POST',{dimension_id:dim,parent_id:Number(f.parent),code:f.code.trim().toUpperCase(),name:f.name}));
 }catch(e){if(base===p())toast(e.message)}
}
async function analyticRules(base,year,dim,offset=0){
 const g=++modalGeneration,path=base+'/management/rules';
 try{const d=await api(path+'?dimension_id='+dim+'&offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Reglas de reparto','<p class="notice">Aplicación explícita de reglas aprobadas a partidas sin historial de imputación. No se modifican los asientos.</p>'+
 table(['Código','Revisión','Estado','Acción'],d.items.map(v=>[esc(v.code),v.revision,v.approved_by?'Aprobada':'Borrador','<button type="button" class="mini" data-rule="'+v.id+'">Ver regla</button>']))+
 (access('analitica',true)?'<button type="button" class="primary" id="arnew">Nueva regla</button>':'')+
 '<button type="button" class="mini" id="arprev">Anterior</button><button type="button" class="mini" id="arnext">Siguiente</button><button type="button" class="mini" id="arback">Volver</button>',null);
 $('save').classList.add('hidden');$('arback').onclick=()=>analyticsLines(base,year,dim);
 $('arprev').disabled=offset===0;$('arnext').disabled=d.items.length<100;
 $('arprev').onclick=()=>analyticRules(base,year,dim,Math.max(0,offset-100));$('arnext').onclick=()=>analyticRules(base,year,dim,offset+100);
 if($('arnew'))$('arnew').onclick=()=>analyticRuleEdit(base,year,dim);
 $('fields').querySelectorAll('[data-rule]').forEach(b=>b.onclick=()=>analyticRuleDetail(base,year,dim,Number(b.dataset.rule)));
 }catch(e){if(base===p())toast(e.message)}
}
async function analyticRuleEdit(base,year,dim,old=null){
 const g=++modalGeneration,path=base+'/management/rules';
 try{const o=await api(path+'/options?dimension_id='+dim);if(base!==p()||g!==modalGeneration)return;
 if(!o.values.length||!o.accounts.length){toast('Crea valores analíticos y cuentas de grupos 6/7');return}
 let next=0;const v=old?.rule||{};
 modal(old?'Nueva revisión de regla':'Nueva regla de reparto',(old?'':field('code','Código'))+field('name','Nombre')+
 select('account_id','Cuenta exacta',o.accounts.map(a=>[a.id,a.code+' · '+a.name]))+
 select('basis','Criterio',Object.entries(analyticBases))+field('valid_from','Válida desde','date')+field('valid_to','Válida hasta','date')+
 '<p class="notice">Pesos enteros positivos. Para porcentajes, 60 % = 6000; suma obligatoria 10000. Para otras magnitudes usa pesos proporcionales con la misma unidad y escala.</p><div id="arrows"></div><button type="button" class="mini" id="aradd">Añadir destino</button>',f=>{
 const weights=[...$('arrows').querySelectorAll('[data-ar-row]')].map(row=>{const n=row.dataset.arRow;return {value_id:Number($('f_arv'+n).value),weight:Number($('f_arw'+n).value)}});
 return api(path,'POST',{dimension_id:dim,code:old?old.code:f.code.trim().toUpperCase(),revision:old?old.revision:0,rule:{name:f.name,account_id:Number(f.account_id),basis:f.basis,valid_from:f.valid_from,valid_to:f.valid_to,weights}});
 });
 prefill(v);
 function add(w={}){
 if($('arrows').children.length>=100){toast('Máximo de 100 destinos');return}
 const n=next++,row=document.createElement('div');row.dataset.arRow=n;row.className='recordgrid';
 row.innerHTML=select('arv'+n,'Destino',o.values.map(a=>[a.id,a.code+' · '+a.name]))+field('arw'+n,'Peso entero','number',true,'min="1" max="1000000000" step="1"')+'<button type="button" class="mini" data-arremove>Quitar</button>';
 $('arrows').append(row);if(w.value_id)$('f_arv'+n).value=w.value_id;if(w.weight)$('f_arw'+n).value=w.weight;row.querySelector('[data-arremove]').onclick=()=>row.remove();
 }
 (v.weights||[{}]).forEach(add);$('aradd').onclick=()=>add();
 }catch(e){if(base===p())toast(e.message)}
}
async function analyticRuleDetail(base,year,dim,i){
 const g=++modalGeneration,path=base+'/management/rules';
 try{const d=await api(path+'/'+i),o=await api(path+'/options?dimension_id='+dim);if(base!==p()||g!==modalGeneration)return;
 const v=d.rule,names=new Map(o.values.map(a=>[a.id,a.code+' · '+a.name]));
 modal('Regla '+d.code+' · R'+d.revision,'<p>'+esc(v.name)+' · '+esc(analyticBases[v.basis])+' · '+esc(v.valid_from)+' / '+esc(v.valid_to)+'</p><p>Cuenta ID: '+v.account_id+' · '+(d.approval?'Aprobada':'Borrador')+'</p>'+
 table(['Destino','Peso'],v.weights.map(w=>[esc(names.get(w.value_id)||String(w.value_id)),w.weight]))+
 (access('analitica',true)?'<button type="button" class="mini" id="arrev">Nueva revisión</button>':'')+
 (!d.approval&&!d.own&&access('analitica_aprobacion',true)?'<button type="button" class="mini" id="arapprove">Aprobar regla</button>':'')+
 (d.approval?field('start','Desde','date')+field('end','Hasta','date')+'<button type="button" class="mini" id="arpreview">Previsualizar reparto</button>':'')+
 '<button type="button" class="mini" id="ardback">Volver</button>',null);
 $('save').classList.add('hidden');prefill({start:v.valid_from,end:v.valid_to});$('ardback').onclick=()=>analyticRules(base,year,dim);
 if($('arrev'))$('arrev').onclick=()=>analyticRuleEdit(base,year,dim,d);
 if($('arapprove'))$('arapprove').onclick=()=>modal('Aprobar regla',field('reason','Motivo'),f=>api(path+'/'+i+'/approve','POST',{digest:d.digest,reason:f.reason}));
 if($('arpreview'))$('arpreview').onclick=()=>{if($('form').reportValidity())analyticRulePreview(base,year,dim,i,{year_id:year,start:$('f_start').value,end:$('f_end').value})};
 }catch(e){if(base===p())toast(e.message)}
}
async function analyticRulePreview(base,year,dim,i,scope){
 const g=++modalGeneration,path=base+'/management/rules/'+i;
 try{const d=await api(path+'/preview','POST',scope);if(base!==p()||g!==modalGeneration)return;const x=d.snapshot,allow=access('analitica',true)&&x.items.length>0;
 modal('Previsualización de reparto','<p>Partidas nuevas: '+x.items.length+' · Omitidas con historial: '+x.skipped_existing+'</p>'+
 table(['Partida ID','Importe','Destinos'],x.items.map(v=>[v.line_id,eur(v.signed_cents),v.items.map(w=>w.value_id+': '+eur(w.cents)).join(' · ')]))+
 (allow?field('reason','Motivo')+'<label><input id="arconfirm" type="checkbox" required> Confirmo aplicar las imputaciones revisadas.</label>':'')+'<button type="button" class="mini" id="arpback">Volver</button>',
 allow?f=>{if(!$('arconfirm').checked)throw Error('Confirma el reparto');return api(path+'/apply','POST',{...scope,digest:d.digest,reason:f.reason,confirm:true})}:null);
 if(!allow)$('save').classList.add('hidden');$('arpback').onclick=()=>analyticRuleDetail(base,year,dim,i);
 }catch(e){if(base===p())toast(e.message)}
}

const executionAlerts={unbudgeted:'No presupuestada',zero_budget:'Presupuesto cero',unfavorable:'Desviación desfavorable'};
async function managementExecution(base,i,rev,filters={},offset=0){
 const g=++modalGeneration,path=base+'/management/budgets/'+i+'/execution';
 try{const d=await api(path+'?'+new URLSearchParams({revision:rev,offset,...filters}));if(base!==p()||g!==modalGeneration)return;
 const t=d.totals,pct=v=>v===null?'—':(v/100).toLocaleString('es-ES',{minimumFractionDigits:2,maximumFractionDigits:2})+' %';
 const params={revision:d.revision,as_of:d.as_of,first:d.first,last:d.last,threshold:d.threshold_bp};
 if(d.center_id!==null)params.center_id=d.center_id;
 const download=fmt=>'/api'+path+'/export?'+new URLSearchParams({...params,format:fmt});
 const resultRows=(v)=>[eur(v.planned_margin_cents),eur(v.actual_margin_cents),eur(v.margin_variance_cents)];
 const groupTable=groups=>table(['Grupo','Ingresos prev.','Ingresos real','Gastos prev.','Gastos real','Desv. resultado'],groups.map(v=>[esc(v.name),eur(v.planned_income_cents),eur(v.actual_income_cents),eur(v.planned_expense_cents),eur(v.actual_expense_cents),eur(v.margin_variance_cents)]));
 modal('Ejecución presupuestaria','<p class="notice">'+esc(d.code)+' · R'+d.revision+' · '+(d.state==='approved'?'Referencia aprobada':'Simulación de borrador')+' · Períodos completos; excluye asientos especiales de cierre y apertura.</p>'+
 '<div class="recordgrid">'+select('first','Primer período',d.period_options.map(v=>[v.ordinal,v.ordinal+' · '+v.start_date+' / '+v.end_date]))+
 select('last','Último período',d.period_options.map(v=>[v.ordinal,v.ordinal+' · '+v.start_date+' / '+v.end_date]))+
 select('center','Centro',[['all','Todos'],['0','Sin centro'],...d.center_options.map(v=>[v.id,v.code+' · '+v.name])])+
 field('threshold','Umbral desfavorable (%)','number',true,'min="0" max="1000" step="0.01"')+
 field('cut','Corte contable','number',true,'min="0" max="'+d.latest_number+'" step="1"')+
 select('alerts','Partidas',[['false','Todas'],['true','Solo alertas']])+'</div>'+
 '<button type="button" class="mini" id="merun">Actualizar ejecución</button>'+
 '<h3>Resumen del período</h3>'+table(['Concepto','Previsto','Real','Ejecución'],[['Ingresos',eur(t.planned_income_cents),eur(t.actual_income_cents),pct(t.income_execution_bp)],['Gastos',eur(t.planned_expense_cents),eur(t.actual_expense_cents),pct(t.expense_execution_bp)],['Resultado grupos 6/7',eur(t.planned_margin_cents),eur(t.actual_margin_cents),pct(t.margin_execution_bp)]])+
 '<p>Alertas: '+d.alerts.unbudgeted+' sin presupuesto · '+d.alerts.zero_budget+' con presupuesto cero · '+d.alerts.unfavorable+' desfavorables.</p>'+
 '<h3>Evolución por período</h3>'+table(['Período','Resultado previsto','Resultado real','Desviación','Desviación acumulada'],d.periods.map(v=>[v.ordinal,...resultRows(v.totals),eur(v.cumulative.margin_variance_cents)]))+
 '<h3>Por cuenta</h3>'+groupTable(d.accounts.map(v=>({...v,name:v.code+' · '+v.name})))+
 '<h3>Por centro</h3>'+groupTable(d.centers)+
 '<h3>Detalle · '+d.row_count+' partidas</h3>'+table(['Período','Cuenta','Centro','Previsto','Real','Favorable','Ejecución','Alerta'],d.rows.map(v=>[v.ordinal,esc(v.account_code),esc(v.center_name),eur(v.planned_cents),eur(v.actual_cents),eur(v.favorable_cents),pct(v.execution_bp),esc(executionAlerts[v.alert]||'—')]))+
 '<button type="button" class="mini" id="meprev">Anterior</button><button type="button" class="mini" id="menext">Siguiente</button>'+
 '<p><a class="mini" download href="'+esc(download('xlsx'))+'">Descargar Excel</a> <a class="mini" download href="'+esc(download('pdf'))+'">Descargar PDF</a></p>'+
 '<p class="notice">Las exportaciones incluyen todas las partidas del ámbito, también si se muestran solo alertas. PDF limitado a 2500 filas.</p>'+
 '<button type="button" class="mini" id="meback">Volver</button>',null);
 $('save').classList.add('hidden');prefill({first:d.first,last:d.last,center:d.center_id===null?'all':d.center_id,threshold:d.threshold_bp/100,cut:d.as_of,alerts:String(d.alerts_only)});
 const next={...params,alerts_only:d.alerts_only};delete next.revision;
 $('meprev').disabled=offset===0;$('menext').disabled=offset+100>=d.row_count;
 $('meprev').onclick=()=>managementExecution(base,i,rev,next,Math.max(0,offset-100));$('menext').onclick=()=>managementExecution(base,i,rev,next,offset+100);
 $('merun').onclick=()=>{if(!$('form').reportValidity())return;const o={first:$('f_first').value,last:$('f_last').value,threshold:Math.round(Number($('f_threshold').value)*100),as_of:$('f_cut').value,alerts_only:$('f_alerts').value};if($('f_center').value!=='all')o.center_id=$('f_center').value;managementExecution(base,i,rev,o)};
 $('meback').onclick=()=>managementBudgetDetail(base,i,rev);
 }catch(e){if(base===p())toast(e.message)}
}

async function managementProfitability(base,filters={},offset=0){
 const g=++modalGeneration,path=base+'/management/profitability/products';
 try{const d=await api(path+'?'+new URLSearchParams({offset,...filters}));if(base!==p()||g!==modalGeneration)return;
 const t=d.totals,money=v=>v===null?'Desconocido':eur(v),qty=v=>(v/1000).toLocaleString('es-ES',{maximumFractionDigits:3});
 const params={start:d.start,end:d.end,batch_cut:d.batch_cut};
 if(d.warehouse_id!==null)params.warehouse_id=d.warehouse_id;
 if(d.family_id!==null)params.family_id=d.family_id;
 const url=fmt=>'/api'+path+'/export?'+new URLSearchParams({...params,format:fmt});
 const vals=v=>[eur(v.dispatch_base_cents),money(v.fifo_cost_cents),money(v.fifo_margin_cents),money(v.pmp_cost_cents),money(v.pmp_margin_cents),qty(v.return_quantity)];
 modal('Margen por productos','<p class="notice">'+esc(d.note)+'</p>'+
 '<div class="recordgrid">'+field('start','Desde (UTC)','date')+field('end','Hasta (UTC)','date')+
 select('warehouse','Almacén',[['all','Todos'],...d.warehouses.map(w=>[w.id,w.code+' · '+w.name])])+
 select('family','Familia exacta',[['all','Todas'],['0','Sin familia'],...d.families.map(w=>[w.id,w.code+' · '+w.name])])+
 field('cut','Corte de lotes','number',true,'min="0" max="'+d.latest_batch+'" step="1"')+'</div>'+
 '<button type="button" class="mini" id="mprun">Actualizar margen</button>'+
 '<h3>Resumen operativo</h3>'+table(['Base sin impuesto','Coste FIFO','Margen FIFO','Coste PMP','Margen PMP','Cantidad devuelta'],[vals(t)])+
 '<p>Los impuestos se excluyen del margen. Los costes de devolución se muestran por separado; no equivalen a abonos de factura. Las cantidades totales pueden mezclar unidades de artículos distintos.</p>'+
 '<h3>Familias actuales</h3>'+table(['Familia','Base sin impuesto','Coste FIFO','Margen FIFO','Coste PMP','Margen PMP','Devuelta'],d.family_totals.map(v=>[esc(v.name),...vals(v)]))+
 '<h3>Productos · '+d.row_count+'</h3>'+table(['Referencia','Artículo','Expedida','Base sin impuesto','Coste FIFO','Margen FIFO','Coste PMP','Margen PMP','Devuelta','Coste retornado FIFO','Coste retornado PMP'],d.rows.map(v=>[esc(v.sku),esc(v.name),qty(v.dispatch_quantity),...vals(v),money(v.fifo_returned_cost_cents),money(v.pmp_returned_cost_cents)]))+
 '<button type="button" class="mini" id="mpprev">Anterior</button><button type="button" class="mini" id="mpnext">Siguiente</button>'+
 '<p><a download href="'+esc(url('xlsx'))+'">Descargar Excel</a> · <a download href="'+esc(url('pdf'))+'">Descargar PDF</a></p>',null);
 $('save').classList.add('hidden');prefill({start:d.start,end:d.end,warehouse:d.warehouse_id??'all',family:d.family_id??'all',cut:d.batch_cut});
 $('mpprev').disabled=offset===0;$('mpnext').disabled=offset+100>=d.row_count;
 $('mpprev').onclick=()=>managementProfitability(base,params,Math.max(0,offset-100));$('mpnext').onclick=()=>managementProfitability(base,params,offset+100);
 $('mprun').onclick=()=>{if(!$('form').reportValidity())return;const o={start:$('f_start').value,end:$('f_end').value,batch_cut:$('f_cut').value};if($('f_warehouse').value!=='all')o.warehouse_id=$('f_warehouse').value;if($('f_family').value!=='all')o.family_id=$('f_family').value;managementProfitability(base,o)};
 }catch(e){if(base===p())toast(e.message)}
}

async function managementCustomerProfit(base,filters={},offset=0){
 const g=++modalGeneration,path=base+'/management/profitability/customers';
 try{const d=await api(path+'?'+new URLSearchParams({offset,...filters}));if(base!==p()||g!==modalGeneration)return;
 const t=d.totals,c=d.credit_totals,money=v=>v===null?'Desconocido':eur(v),pct=v=>v===null?'—':(v/100).toLocaleString('es-ES',{maximumFractionDigits:2})+' %';
 const params={start:d.start,end:d.end,batch_cut:d.batch_cut,as_at:d.as_at};if(d.contact_id!==null)params.contact_id=d.contact_id;
 const url=fmt=>'/api'+path+'/export?'+new URLSearchParams({...params,format:fmt});
 const aging={'sin_fecha':'Sin fecha','no_vencido':'No vencido','1_30':'1–30 días','31_60':'31–60 días','61_90':'61–90 días','mas_90':'Más de 90 días'};
 modal('Rentabilidad por clientes','<p class="notice">'+esc(d.note)+'</p>'+
 '<div class="recordgrid">'+field('start','Expediciones desde (UTC)','date')+field('end','Expediciones hasta (UTC)','date')+field('as_at','Fecha de referencia cartera','date')+
 select('contact','Cliente',[['all','Todos'],...d.customers.map(v=>[v.id,v.name])])+field('cut','Corte de lotes','number',true,'min="0" max="'+d.latest_batch+'" step="1"')+'</div>'+
 '<button type="button" class="mini" id="mcrun">Actualizar clientes</button>'+
 '<h3>Actividad comercial</h3>'+table(['Base expedida','Margen FIFO','Margen PMP'],[[eur(t.dispatch_base_cents),money(t.fifo_margin_cents),money(t.pmp_margin_cents)]])+
 '<h3>Cartera documentada</h3>'+table(['Cobrado confirmado','Pendiente confirmado','Vencido confirmado','Por revisar'],[[eur(c.confirmed_paid_cents),eur(c.confirmed_pending_cents),eur(c.overdue_cents),eur(c.unconfirmed_amount_cents)]])+
 '<h3>Antigüedad de deuda confirmada</h3>'+table(['Tramo','Pendiente'],Object.entries(c.aging).map(([k,v])=>[aging[k],eur(v)]))+
 '<h3>Clientes · '+d.row_count+'</h3>'+table(['Cliente','Base expedida','Margen FIFO','Margen PMP','Peso comercial','Pendiente confirmado','Vencido','Por revisar','Acción'],d.rows.map(v=>[esc(v.name),eur(v.dispatch_base_cents),money(v.fifo_margin_cents),money(v.pmp_margin_cents),pct(v.commercial_share_bp),eur(v.credit.confirmed_pending_cents),eur(v.credit.overdue_cents),eur(v.credit.unconfirmed_amount_cents),'<button type="button" class="mini" data-mc-id="'+v.contact_id+'">Ver</button>']))+
 '<button type="button" class="mini" id="mcprev">Anterior</button><button type="button" class="mini" id="mcnext">Siguiente</button>'+
 '<p><a download href="'+esc(url('xlsx'))+'">Descargar Excel</a> · <a download href="'+esc(url('pdf'))+'">Descargar PDF</a></p>',null);
 $('save').classList.add('hidden');prefill({start:d.start,end:d.end,as_at:d.as_at,contact:d.contact_id??'all',cut:d.batch_cut});
 $('mcprev').disabled=offset===0;$('mcnext').disabled=offset+100>=d.row_count;
 $('mcprev').onclick=()=>managementCustomerProfit(base,params,Math.max(0,offset-100));$('mcnext').onclick=()=>managementCustomerProfit(base,params,offset+100);
 $('mcrun').onclick=()=>{if(!$('form').reportValidity())return;const o={start:$('f_start').value,end:$('f_end').value,as_at:$('f_as_at').value,batch_cut:$('f_cut').value};if($('f_contact').value!=='all')o.contact_id=$('f_contact').value;managementCustomerProfit(base,o)};
 $('fields').querySelectorAll('[data-mc-id]').forEach(b=>b.onclick=()=>{
 const v=d.rows.find(x=>x.contact_id===Number(b.dataset.mcId)),k=v.credit;
 modal('Cliente · '+v.name,'<p class="notice">Los cobros y los márgenes no representan el mismo período ni la misma base económica.</p>'+
 table(['Indicador','Valor'],[['Base expedida',eur(v.dispatch_base_cents)],['Coste FIFO',money(v.fifo_cost_cents)],['Margen FIFO',money(v.fifo_margin_cents)],['Margen FIFO (%)',pct(v.fifo_margin_bp)],['Margen PMP',money(v.pmp_margin_cents)],['Coste retornado FIFO',money(v.fifo_returned_cost_cents)],['Cobrado confirmado',eur(k.confirmed_paid_cents)],['Pendiente confirmado',eur(k.confirmed_pending_cents)],['Peso del pendiente en el ámbito',pct(v.pending_share_bp)],['Vencido confirmado',eur(k.overdue_cents)],['Documentos por revisar',k.unconfirmed_documents],['Movimientos sin asignar',k.unallocated_movements]])+
 table(['Antigüedad','Importe'],Object.entries(k.aging).map(([key,value])=>[aging[key],eur(value)]))+'<button type="button" class="mini" id="mcback">Volver</button>',null);
 $('save').classList.add('hidden');$('mcback').onclick=()=>managementCustomerProfit(base,params,offset);
 });
 }catch(e){if(base===p())toast(e.message)}
}

async function projectList(base,year,dim){
 const g=++modalGeneration,path=base+'/management/projects',qs=new URLSearchParams({year_id:year,dimension_id:dim});
 try{const d=await api(path+'/options?'+qs);if(base!==p()||g!==modalGeneration)return;
 modal('Presupuestos por proyecto','<p class="notice">Cada valor de la dimensión seleccionada representa un proyecto independiente. No se consolidan descendientes automáticamente.</p>'+
 table(['Código','Proyecto','Revisión actual','Aprobada','Acción'],d.items.map(v=>[esc(v.code),esc(v.name),v.revision??'—',v.approved_revision??'—','<button type="button" class="mini" data-project="'+v.id+'">Ver proyecto</button>']))+
 '<button type="button" class="mini" id="prback">Volver</button>',null);
 $('save').classList.add('hidden');$('prback').onclick=()=>analyticsLines(base,year,dim);
 $('fields').querySelectorAll('[data-project]').forEach(b=>b.onclick=()=>projectDetail(base,year,dim,Number(b.dataset.project)));
 }catch(e){if(base===p())toast(e.message)}
}
async function projectDetail(base,year,dim,i,revision=null){
 const g=++modalGeneration,path=base+'/management/projects/'+i,qs=new URLSearchParams({year_id:year,dimension_id:dim});
 try{const d=await api(path+'/budget?'+qs+(revision===null?'':'&revision='+revision));if(base!==p()||g!==modalGeneration)return;
 const current=d.revision===d.latest_revision,canEdit=current&&access('gestion',true),plan=new Map((d.snapshot?.items||[]).map(v=>[v.period_id,v]));
 modal('Proyecto · '+d.project.name,'<p>'+esc(d.project.code)+' · '+esc(d.year_label)+' · '+(d.state==='approved'?'Aprobada':d.state==='draft'?'Borrador':'Sin presupuesto')+' · R'+d.revision+'</p>'+
 table(['Período','Ingresos previstos','Gastos previstos'],d.periods.map(v=>[v.ordinal,plan.has(v.id)?eur(plan.get(v.id).income_cents):'—',plan.has(v.id)?eur(plan.get(v.id).expense_cents):'—']))+
 (canEdit?'<button type="button" class="mini" id="predit">Editar presupuesto</button>':'')+
 (current&&d.state==='draft'&&!d.own&&access('gestion_aprobacion',true)?'<button type="button" class="mini" id="prapprove">Aprobar presupuesto</button>':'')+
 '<button type="button" class="mini" id="prreport">Resultado económico</button>'+
 (d.revision?'<button type="button" class="mini" id="prsimulate">Comparar revisión</button>':'')+
 '<h3>Historial</h3>'+table(['Revisión','Estado','Motivo','Acción'],d.history.map(v=>[v.revision,esc(v.state),esc(v.reason),'<button type="button" class="mini" data-pr-revision="'+v.revision+'">Ver</button>']))+
 '<button type="button" class="mini" id="prlist">Volver</button>',null);
 $('save').classList.add('hidden');$('prlist').onclick=()=>projectList(base,year,dim);
 if($('predit'))$('predit').onclick=()=>projectEdit(base,year,dim,i,d);
 if($('prapprove'))$('prapprove').onclick=()=>modal('Aprobar presupuesto de proyecto',field('reason','Motivo'),f=>api(path+'/approve?'+qs,'POST',{revision:d.revision,digest:d.digest,reason:f.reason}));
 $('prreport').onclick=()=>projectReport(base,year,dim,i);
 if($('prsimulate'))$('prsimulate').onclick=()=>projectReport(base,year,dim,i,{revision:d.revision});
 $('fields').querySelectorAll('[data-pr-revision]').forEach(b=>b.onclick=()=>projectDetail(base,year,dim,i,Number(b.dataset.prRevision)));
 }catch(e){if(base===p())toast(e.message)}
}
function projectEdit(base,year,dim,i,d){
 const qs=new URLSearchParams({year_id:year,dimension_id:dim}),plan=new Map((d.snapshot?.items||[]).map(v=>[v.period_id,v]));
 modal('Editar presupuesto de proyecto','<p class="notice">Importes en euros. Marca los períodos que quieres presupuestar; los restantes quedan sin plan.</p>'+d.periods.map(v=>'<div class="recordgrid"><label><input type="checkbox" id="prperiod'+v.id+'"> Período '+v.ordinal+'</label>'+field('pri'+v.id,'Ingresos (€)')+field('pre'+v.id,'Gastos (€)')+'</div>').join('')+field('reason','Motivo'),f=>{
 function cents(raw){const m=/^(0|[1-9][0-9]{0,10})(?:[,.]([0-9]{1,2}))?$/.exec(raw.trim());if(!m)throw Error('Importe inválido');const v=Number(m[1])*100+Number((m[2]||'').padEnd(2,'0'));if(v>1e12)throw Error('Importe fuera de rango');return v}
 const items=d.periods.filter(v=>$('prperiod'+v.id).checked).map(v=>({period_id:v.id,income_cents:cents($('f_pri'+v.id).value),expense_cents:cents($('f_pre'+v.id).value)}));
 return api(base+'/management/projects/'+i+'/budget?'+qs,'PUT',{revision:d.latest_revision,items,reason:f.reason});
 });
 for(const v of d.periods){$('prperiod'+v.id).checked=plan.has(v.id);$('f_pri'+v.id).value=((plan.get(v.id)?.income_cents||0)/100).toFixed(2);$('f_pre'+v.id).value=((plan.get(v.id)?.expense_cents||0)/100).toFixed(2)}
}
async function projectReport(base,year,dim,i,filters={}){
 const g=++modalGeneration,path=base+'/management/projects/'+i+'/report',qs=new URLSearchParams({year_id:year,dimension_id:dim,...filters});
 try{const d=await api(path+'?'+qs);if(base!==p()||g!==modalGeneration)return;
 const t=d.totals,money=v=>v===null?'—':eur(v),params={year_id:year,dimension_id:dim,first:d.first,last:d.last,as_of:d.scope.as_of,allocation_cut:d.allocation_cut};
 if(d.revision!==null)params.revision=d.revision;
 const url=fmt=>'/api'+path+'/export?'+new URLSearchParams({...params,format:fmt});
 const vals=v=>[eur(v.income_cents),eur(v.expense_cents),eur(v.margin_cents)];
 modal('Resultado económico · '+d.project.name,'<p class="notice">'+esc(d.note)+' · '+(d.state==='approved'?'Referencia aprobada':d.state==='draft'?'Simulación de borrador':'Sin presupuesto aprobado')+'</p>'+
 '<div class="recordgrid">'+select('first','Primer período',d.period_options.map(v=>[v.ordinal,v.ordinal]))+select('last','Último período',d.period_options.map(v=>[v.ordinal,v.ordinal]))+
 field('cut','Corte contable','number',true,'min="0" max="'+d.scope.latest_number+'" step="1"')+field('acut','Corte analítico','number',true,'min="0" max="'+d.latest_allocation_cut+'" step="1"')+'</div><button type="button" class="mini" id="prrun">Actualizar resultado</button>'+
 table(['Concepto','Previsto','Real'],[['Ingresos',money(t.planned_income_cents),eur(t.income_cents)],['Gastos',money(t.planned_expense_cents),eur(t.expense_cents)],['Resultado',money(t.planned_margin_cents),eur(t.margin_cents)]])+
 '<p>Desviación del resultado: '+money(t.variance_cents)+' · Gastos procedentes de regla: '+eur(t.rule_expense_cents)+' · Otros gastos: '+eur(t.other_expense_cents)+'</p>'+
 '<h3>Períodos</h3>'+table(['Período','Plan','Ingresos','Gastos','Resultado','Desviación'],d.periods.map(v=>[v.ordinal,v.budgeted?'Sí':'No',...vals(v),money(v.variance_cents)]))+
 '<h3>Conciliación de la dimensión</h3>'+table(['Ámbito','Ingresos','Gastos','Resultado'],[['Proyecto',...vals(t)],['Otros valores',...vals(d.reconciliation.other_values)],['Sin imputar',...vals(d.reconciliation.unassigned)],['Total diario',...vals(d.reconciliation.company)]])+
 '<p><a download href="'+esc(url('xlsx'))+'">Descargar Excel</a> · <a download href="'+esc(url('pdf'))+'">Descargar PDF</a></p><button type="button" class="mini" id="prrback">Volver</button>',null);
 $('save').classList.add('hidden');prefill({first:d.first,last:d.last,cut:d.scope.as_of,acut:d.allocation_cut});
 $('prrun').onclick=()=>{if(!$('form').reportValidity())return;const o={first:$('f_first').value,last:$('f_last').value,as_of:$('f_cut').value,allocation_cut:$('f_acut').value};if(d.revision!==null)o.revision=d.revision;projectReport(base,year,dim,i,o)};
 $('prrback').onclick=()=>projectDetail(base,year,dim,i);
 }catch(e){if(base===p())toast(e.message)}
}

async function managementForecast(base,i,revision,filters={}){
 const g=++modalGeneration,path=base+'/management/budgets/'+i+'/forecast',qs=new URLSearchParams({revision,...filters});
 try{const d=await api(path+'?'+qs);if(base!==p()||g!==modalGeneration)return;
 const sc=d.scenarios,params={revision:d.revision,completed:d.completed,as_of:d.as_of,
 con_income:sc.conservador.income_bp,con_expense:sc.conservador.expense_bp,base_income:sc.base.income_bp,base_expense:sc.base.expense_bp,fav_income:sc.favorable.income_bp,fav_expense:sc.favorable.expense_bp};
 if(d.center_id!==null)params.center_id=d.center_id;
 if(d.liquidity){params.cash_cutoff=d.liquidity.cutoff;params.cash_horizon=d.liquidity.horizon;params.cash_minimum=d.liquidity.minimum}
 const url=fmt=>'/api'+path+'/export?'+new URLSearchParams({...params,format:fmt});
 const names={conservador:'Conservador',base:'Base',favorable:'Favorable'};
 const totals=v=>[eur(v.projected_income_cents),eur(v.projected_expense_cents),eur(v.projected_margin_cents),eur(v.variance_cents)];
 const factorField=(id,label)=>field(id,label,'number',true,'min="0" max="300" step="0.01"');
 const cash=access('tesoreria');
 modal('Previsión económica','<p class="notice">'+esc(d.note)+' · '+(d.state==='approved'?'Referencia aprobada':'Simulación de borrador')+' · R'+d.revision+'</p>'+
 '<div class="recordgrid">'+select('completed','Último período realizado',[[0,'Ninguno'],...d.period_options.map(v=>[v.ordinal,v.ordinal+' · '+v.end_date])])+
 select('center','Centro',[['all','Todos'],['0','Sin centro'],...d.center_options.map(v=>[v.id,v.code+' · '+v.name])])+
 field('cut','Corte contable','number',true,'min="0" max="'+d.latest_number+'" step="1"')+'</div>'+
 '<h3>Hipótesis sobre el presupuesto restante (%)</h3><div class="recordgrid">'+factorField('con_income','Ingresos conservador')+factorField('con_expense','Gastos conservador')+
 factorField('base_income','Ingresos base')+factorField('base_expense','Gastos base')+factorField('fav_income','Ingresos favorable')+factorField('fav_expense','Gastos favorable')+'</div>'+
 (cash?'<h3>Liquidez independiente (todos los centros)</h3><label><input id="mfcash" type="checkbox"> Incluir previsión de tesorería</label><div class="recordgrid">'+
 field('cash_cutoff','Fecha base','date',false)+field('cash_horizon','Horizonte (días)','number',false,'min="1" max="366" step="1"')+
 field('cash_minimum','Saldo mínimo (€)','number',false,'min="0" step="0.01"')+'</div>':'')+
 '<button type="button" class="mini" id="mfrun">Recalcular escenarios</button>'+
 (d.missing_future_periods.length?'<p class="notice">Sin presupuesto futuro en períodos: '+d.missing_future_periods.join(', ')+'</p>':'')+
 '<h3>Resultado previsto al cierre</h3>'+table(['Escenario','Ingresos','Gastos','Resultado','Desviación'],Object.entries(sc).map(([k,v])=>[names[k],...totals(v.totals)]))+
 '<h3>Evolución acumulada</h3>'+table(['Período','Origen','Conservador','Base','Favorable'],sc.base.periods.map((v,n)=>[v.ordinal,v.source==='actual'?'Realizado':'Hipótesis',...Object.keys(names).map(k=>eur(sc[k].periods[n].cumulative_margin_cents))]))+
 '<p class="notice">Movimientos de períodos posteriores excluidos de la proyección: ingresos '+eur(sc.base.totals.future_posted_income_cents)+' · gastos '+eur(sc.base.totals.future_posted_expense_cents)+'. Revisa el período realizado para evitar omisiones.</p>'+
 (d.liquidity?'<h3>Previsión de liquidez</h3><p class="notice">'+esc(d.liquidity.note)+'</p>'+
 table(['Escenario','Saldo inicial','Saldo final','Mínimo','Déficit máximo','Primer déficit'],Object.entries(d.liquidity.scenarios).map(([k,v])=>[names[k],eur(v.opening),eur(v.closing),eur(v.lowest_balance),eur(v.maximum_gap),esc(v.first_gap_date||'—')]))+
 '<h3>Advertencias y exclusiones</h3>'+Object.entries(d.liquidity.scenarios).map(([k,v])=>'<p><strong>'+names[k]+'</strong></p>'+table(['Exclusión','Valor'],Object.entries(v.excluded).map(([n,a])=>[esc(n),n==='past_manual'?a:eur(a)]))+'<p>'+v.warnings.map(esc).join(' · ')+'</p>').join(''):'')+
 '<p><a download href="'+esc(url('xlsx'))+'">Descargar Excel</a> · <a download href="'+esc(url('pdf'))+'">Descargar PDF</a></p><button type="button" class="mini" id="mfback">Volver</button>',null);
 $('save').classList.add('hidden');
 prefill({completed:d.completed,center:d.center_id??'all',cut:d.as_of,con_income:params.con_income/100,con_expense:params.con_expense/100,base_income:params.base_income/100,base_expense:params.base_expense/100,fav_income:params.fav_income/100,fav_expense:params.fav_expense/100});
 if(cash){$('mfcash').checked=!!d.liquidity;prefill({cash_cutoff:d.liquidity?.cutoff||'',cash_horizon:d.liquidity?.horizon||90,cash_minimum:(d.liquidity?.minimum||0)/100})}
 $('mfrun').onclick=()=>{if(!$('form').reportValidity())return;const o={completed:$('f_completed').value,as_of:$('f_cut').value};
 if($('f_center').value!=='all')o.center_id=$('f_center').value;
 for(const k of ['con_income','con_expense','base_income','base_expense','fav_income','fav_expense'])o[k]=Math.round(Number($('f_'+k).value)*100);
 if(cash&&$('mfcash').checked){if(!$('f_cash_cutoff').value){toast('Indica la fecha base de tesorería');return}if(o.center_id!==undefined){toast('Selecciona todos los centros para liquidez');return}o.cash_cutoff=$('f_cash_cutoff').value;o.cash_horizon=$('f_cash_horizon').value;o.cash_minimum=Math.round(Number($('f_cash_minimum').value)*100)}
 managementForecast(base,i,d.revision,o)};
 $('mfback').onclick=()=>managementBudgetDetail(base,i,d.revision);
 }catch(e){if(base===p())toast(e.message)}
}

async function managementDashboardHome(base,year=null){
 const g=++modalGeneration,path=base+'/management/dashboard';
 try{const o=await api(path+'/options');if(base!==p()||g!==modalGeneration)return;
 const y=o.years.find(v=>v.id===year)||o.years[0],today=new Date().toISOString().slice(0,10);
 const end=y?(y.start_date<=today&&today<y.end_date?today:y.end_date):today,start=y?y.start_date:today.slice(0,4)+'-01-01';
 await managementDashboard(base,o,{start,end,...(y?{year_id:y.id}:{})});
 }catch(e){if(base===p())toast(e.message)}
}
async function managementDashboard(base,o,filters){
 const g=++modalGeneration,path=base+'/management/dashboard';
 try{const d=await api(path+'?'+new URLSearchParams(filters));if(base!==p()||g!==modalGeneration)return;
 const sections=d.sections,metric=(label,value)=>'<div class="card kpi"><span class="khead">'+esc(label)+'</span><strong>'+esc(String(value))+'</strong></div>';
 const money=v=>v===null?'Desconocido':eur(v),pct=v=>v===null?'—':(v/100).toLocaleString('es-ES',{maximumFractionDigits:2})+' %';
 const today=new Date().toISOString().slice(0,10);
 const formatSection=(key,title,render)=>{
 const s=sections[key];if(s.status==='restricted')return '';
 return '<div class="sectionhead"><h2>'+esc(title)+'</h2></div>'+
 (s.status==='unavailable'?'<p class="notice">'+esc(s.reason)+'</p>':s.data.selection_required?'<p class="notice">Selecciona el ejercicio o presupuesto correspondiente.</p>':render(s.data)+'<p class="notice">'+esc(s.data.note||'')+'</p>');
 };
 const cards=(arr)=>'<div class="cards">'+arr.map(([k,v])=>metric(k,v)).join('')+'</div>';
 const link=(id,label)=>'<button type="button" class="mini" id="'+id+'">'+esc(label)+'</button>';
 modal('Cuadro de mando de dirección','<p class="notice">'+esc(d.note)+'</p>'+
 '<div class="recordgrid">'+field('start','Desde','date')+field('end','Hasta','date')+
 (o.years.length?select('year','Ejercicio',[['none','Sin ejercicio'],...o.years.map(v=>[v.id,v.label])])+select('budget','Presupuesto aprobado',[['none','Sin presupuesto'],...o.budgets.filter(v=>v.year_id===Number(filters.year_id)).map(v=>[v.id,v.code+' · '+v.name])])+field('cut','Corte contable (opcional)','number',false,'min="0" step="1"'):'')+'</div>'+
 link('mdrun','Actualizar cuadro de mando')+link('mdkpi','Indicadores y objetivos KPI')+(access('contabilidad')&&access('analitica')?link('mdreview','Diagnóstico de gestión'):'')+
 formatSection('economics','Resultados económicos',v=>cards([['Ingresos contabilizados',money(v.income_cents)],['Gastos contabilizados',money(v.expense_cents)],['Resultado grupos 6/7',money(v.margin_cents)],['Margen',pct(v.margin_bp)]])+link('mdaccount','Contabilidad'))+
 formatSection('budget','Ejecución presupuestaria',v=>cards([['Resultado previsto',money(v.totals.planned_margin_cents)],['Resultado realizado',money(v.totals.actual_margin_cents)],['Desviación',money(v.totals.margin_variance_cents)],['Alertas',Object.values(v.alerts).reduce((a,b)=>a+b,0)]])+link('mdbudget','Ver ejecución presupuestaria'))+
 formatSection('sales','Actividad comercial',v=>table(['Tipo de documento','Cantidad'],v.documents.map(x=>[esc(x.kind),x.n])))+
 formatSection('profitability','Rentabilidad operativa',v=>cards([['Base expedida',money(v.dispatch_base_cents)],['Margen FIFO',money(v.fifo_margin_cents)],['Margen PMP',money(v.pmp_margin_cents)],['Productos con actividad',v.products]])+(access('contabilidad')?link('mdprofit','Margen por productos'):''))+
 formatSection('treasury','Cartera financiera',v=>table(['Indicador','Clientes','Proveedores'],[['Pendiente confirmado',money(v.sales.pending),money(v.purchases.pending)],['Vencido confirmado',money(v.sales.overdue),money(v.purchases.overdue)],['Sin confirmar',money(v.sales.unconfirmed_gross),money(v.purchases.unconfirmed_gross)],['Vence en 7 días',money(v.sales.due_soon),money(v.purchases.due_soon)] ])+link('mdtreasury','Tesorería'))+
 formatSection('inventory','Almacenes y existencias actuales',v=>cards([['Almacenes',v.warehouses],['Referencias con existencias',v.references_in_stock],['Posiciones negativas',v.negative_positions]])+link('mdstock','Almacenes'))+
 formatSection('people','Organización actual',v=>cards([['Trabajadores activos',v.active_workers],['Departamentos activos',v.active_departments],['Puestos activos',v.active_positions]]))+
 (Object.values(sections).every(v=>v.status==='restricted')?'<p>No tienes acceso a los módulos de origen.</p>':''),null);
 $('save').classList.add('hidden');
 prefill({start:d.start,end:d.end,year:filters.year_id??'none',budget:filters.budget_id??'none',cut:filters.as_of??''});
 if($('f_year'))$('f_year').onchange=()=>{
 const y=o.years.find(v=>v.id===Number($('f_year').value));
 $('f_budget').replaceChildren(new Option('Sin presupuesto','none'),...o.budgets.filter(v=>v.year_id===y?.id).map(v=>new Option(v.code+' · '+v.name,v.id)));
 if(y){$('f_start').value=y.start_date;$('f_end').value=y.start_date<=today&&today<y.end_date?today:y.end_date}$('f_cut').value='';
 };
 if($('mdreview'))$('mdreview').onclick=()=>managementReview(base,filters.year_id);
 $('mdkpi').onclick=()=>managementKpis(base,o,{start:d.start,end:d.end,...(filters.year_id?{year_id:filters.year_id}:{}),...(filters.as_of!==undefined?{as_of:filters.as_of}:{})});
 $('mdrun').onclick=()=>{if(!$('form').reportValidity())return;const next={start:$('f_start').value,end:$('f_end').value};
 if($('f_year')&&$('f_year').value!=='none')next.year_id=$('f_year').value;
 if($('f_budget')&&$('f_budget').value!=='none')next.budget_id=$('f_budget').value;
 if($('f_cut')&&$('f_cut').value!=='')next.as_of=$('f_cut').value;
 managementDashboard(base,o,next)};
 if($('mdaccount'))$('mdaccount').onclick=()=>go('Contabilidad');
 if($('mdbudget'))$('mdbudget').onclick=()=>managementExecution(base,Number(filters.budget_id),sections.budget.data.revision,{first:sections.budget.data.first,last:sections.budget.data.last,as_of:sections.budget.data.as_of});
 if($('mdprofit'))$('mdprofit').onclick=()=>managementProfitability(base,{start:d.start,end:d.end,batch_cut:sections.profitability.data.batch_cut});
 if($('mdtreasury'))$('mdtreasury').onclick=()=>go('Tesorería');
 if($('mdstock'))$('mdstock').onclick=()=>go('Almacenes');
 }catch(e){if(base===p())toast(e.message)}
}

const kpiStates={met:'Cumplido',warning:'En tolerancia',missed:'Incumplido',unknown:'Indeterminado',no_goal:'Sin objetivo'};
function kpiValue(v,unit,difference=false){
 if(v===null||v===undefined)return '—';
 return unit==='EUR'?eur(v):unit==='percent'?(v/100).toLocaleString('es-ES',{maximumFractionDigits:2})+(difference?' pp':' %'):v.toLocaleString('es-ES');
}
async function managementKpis(base,o,filters){
 const g=++modalGeneration,path=base+'/management/kpis';
 try{const d=await api(path+'?'+new URLSearchParams(filters));if(base!==p()||g!==modalGeneration)return;
 const params={start:d.start,end:d.end};for(const k of ['year_id','as_of','compare_start','compare_end','compare_year_id'])if(d[k]!==null)params[k]=d[k];
 const url=fmt=>'/api'+path+'/export?'+new URLSearchParams({...params,format:fmt});
 const years=[['none','Sin ejercicio'],...o.years.map(v=>[v.id,v.label])];
 const counts=Object.fromEntries(Object.keys(kpiStates).map(k=>[k,d.items.filter(v=>v.status===k).length]));
 modal('Indicadores y objetivos KPI','<p class="notice">'+esc(d.note)+'</p>'+
 '<div class="recordgrid">'+field('start','Desde','date')+field('end','Hasta','date')+
 (o.years.length?select('year','Ejercicio',years)+field('cut','Corte contable','number',false,'min="0" step="1"'):'')+
 field('compare_start','Comparar desde','date',false)+field('compare_end','Comparar hasta','date',false)+(o.years.length?select('compare_year','Ejercicio anterior',years):'')+'</div>'+
 '<button type="button" class="mini" id="kpirun">Actualizar indicadores</button>'+
 '<div class="cards">'+Object.entries(counts).map(([k,v])=>'<div class="card kpi"><span>'+esc(kpiStates[k])+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 table(['Indicador','Valor','Objetivo','Estado','Anterior','Diferencia','Acción'],d.items.map(v=>[esc(v.name),esc(kpiValue(v.value,v.unit)),v.goal?.active?esc(kpiValue(v.goal.target,v.unit)):'—',esc(kpiStates[v.status]),esc(kpiValue(v.previous,v.unit)),esc(kpiValue(v.difference,v.unit,true)),'<button type="button" class="mini" data-kpi="'+v.metric+'">Ver objetivo</button>']))+
 '<p><a download href="'+esc(url('xlsx'))+'">Descargar Excel</a> · <a download href="'+esc(url('pdf'))+'">Descargar PDF</a></p>'+
 '<button type="button" class="mini" id="kpiback">Volver al cuadro de mando</button>',null);
 $('save').classList.add('hidden');
 prefill({start:d.start,end:d.end,year:d.year_id??'none',cut:d.as_of??'',compare_start:d.compare_start??'',compare_end:d.compare_end??'',compare_year:d.compare_year_id??'none'});
 $('kpirun').onclick=()=>{if(!$('form').reportValidity())return;const x={start:$('f_start').value,end:$('f_end').value};
 if($('f_year')&&$('f_year').value!=='none')x.year_id=$('f_year').value;
 if($('f_cut')&&$('f_cut').value!=='')x.as_of=$('f_cut').value;
 if($('f_compare_start').value||$('f_compare_end').value){if(!$('f_compare_start').value||!$('f_compare_end').value){toast('Indica ambas fechas comparativas');return}x.compare_start=$('f_compare_start').value;x.compare_end=$('f_compare_end').value;if($('f_compare_year')&&$('f_compare_year').value!=='none')x.compare_year_id=$('f_compare_year').value}
 managementKpis(base,o,x)};
 $('kpiback').onclick=()=>managementDashboard(base,o,{start:d.start,end:d.end,...(d.year_id===null?{}:{year_id:d.year_id}),...(d.as_of===null?{}:{as_of:d.as_of})});
 $('fields').querySelectorAll('[data-kpi]').forEach(b=>b.onclick=()=>kpiGoal(base,o,params,d.items.find(v=>v.metric===b.dataset.kpi)));
 }catch(e){if(base===p())toast(e.message)}
}
async function kpiGoal(base,o,params,v){
 const g=++modalGeneration,path=base+'/management/kpis/goals/'+v.metric+'?'+new URLSearchParams({start:params.start,end:params.end});
 try{const h=await api(path);if(base!==p()||g!==modalGeneration)return;
 const latest=h.items[0],scale=v.unit==='count'?1:100,unit=v.unit==='EUR'?'€':v.unit==='percent'?'%':'unidades',can=access('gestion',true);
 modal(v.name,'<p>'+esc(params.start)+' / '+esc(params.end)+'</p><p class="notice">'+esc(v.note||'Fuente sin dato verificable en este ámbito.')+'</p>'+
 (can?field('target','Objetivo ('+unit+')','number',true,'step="'+(scale===1?'1':'0.01')+'"')+
 select('direction','Cumplimiento',[['min','Igual o superior'],['max','Igual o inferior']])+field('tolerance','Tolerancia ('+unit+')','number',true,'min="0" step="'+(scale===1?'1':'0.01')+'"')+
 select('active','Estado',[['true','Activo'],['false','Desactivado']])+field('reason','Motivo'):'')+
 '<h3>Historial de objetivos</h3>'+table(['Revisión','Objetivo','Tolerancia','Estado','Motivo'],h.items.map(x=>[x.revision,esc(kpiValue(x.target,v.unit)),esc(kpiValue(x.tolerance,v.unit)),x.active?'Activo':'Desactivado',esc(x.reason)]))+
 '<button type="button" class="mini" id="kpigoalback">Volver</button>',
 can?f=>{const target=Math.round(Number(f.target)*scale),tolerance=Math.round(Number(f.tolerance)*scale);if(!Number.isSafeInteger(target)||!Number.isSafeInteger(tolerance))throw Error('Importe inválido');return api(path,'PUT',{revision:latest?.revision||0,goal:{target,tolerance,direction:f.direction,active:f.active==='true'},reason:f.reason})}:null);
 if(can)prefill({target:(latest?.target??0)/scale,tolerance:(latest?.tolerance??0)/scale,direction:latest?.direction||v.default_direction,active:String(latest?.active??true)});else $('save').classList.add('hidden');
 $('kpigoalback').onclick=()=>managementKpis(base,o,params);
 }catch(e){if(base===p())toast(e.message)}
}

async function managementReview(base,year=null,dim=null){
 const g=++modalGeneration,path=base+'/management/review';
 try{const o=await api(path+'/options');if(base!==p()||g!==modalGeneration)return;
 const y=o.years.find(v=>v.id===Number(year))||o.years[0],z=o.dimensions.find(v=>v.id===Number(dim))||o.dimensions[0];
 const d=await api(path+(y&&z?'?'+new URLSearchParams({year_id:y.id,dimension_id:z.id}):''));if(base!==p()||g!==modalGeneration)return;
 const names={budgets:'Revisiones presupuestarias',allocations:'Imputaciones analíticas',rules:'Reglas de reparto',batches:'Lotes de reparto',projects:'Presupuestos por proyecto',goals:'Objetivos KPI autorizados'};
 const states={ok:'Sin incidencias detectadas',issues:'Incidencias',partial:'Muestra parcial',incomplete:'Comprobación incompleta',restricted:'Restringido',unavailable:'No disponible',selection_required:'Selecciona ejercicio y dimensión'};
 const x=d.reconciliation;
 modal('Diagnóstico de gestión','<p class="notice">'+esc(d.note)+'</p><h3>'+esc(states[d.status])+'</h3>'+
 table(['Comprobación','Registros','Revisados','Incidencias','Estado'],Object.entries(d.checks).filter(([k,v])=>v.status!=='restricted').map(([k,v])=>[names[k],v.total,v.checked,v.errors,esc(states[v.status])]))+
 '<h3>Conciliación con el diario</h3>'+
 (o.years.length&&o.dimensions.length?select('year','Ejercicio',o.years.map(v=>[v.id,v.label]))+select('dim','Dimensión',o.dimensions.map(v=>[v.id,v.code+' · '+v.name]))+'<button type="button" class="mini" id="mvrun">Verificar conciliación</button>':'<p>Crea un ejercicio y una dimensión analítica para comprobar la conciliación.</p>')+
 '<p>'+esc(states[x.status])+'</p>'+
 (x.analytic_difference?table(['Concepto','Diferencia analítica','Diferencia presupuesto'],[['Ingresos',eur(x.analytic_difference.income_cents),x.budget_difference?eur(x.budget_difference.income_cents):'Sin presupuesto aprobado'],['Gastos',eur(x.analytic_difference.expense_cents),x.budget_difference?eur(x.budget_difference.expense_cents):'—'],['Resultado',eur(x.analytic_difference.margin_cents),x.budget_difference?eur(x.budget_difference.margin_cents):'—']])+'<p>Partidas: '+x.lines+' · Completamente imputadas: '+x.fully_allocated_lines+' · Corte diario: '+x.scope.as_of+' · Corte analítico: '+x.allocation_cut+'</p>':'')+
 '<p class="notice">No certifica la preparación comercial del ERP. El diagnóstico no modifica registros.</p>',null);
 $('save').classList.add('hidden');
 if($('mvrun')){prefill({year:y.id,dim:z.id});$('mvrun').onclick=()=>managementReview(base,$('f_year').value,$('f_dim').value)}
 }catch(e){if(base===p())toast(e.message)}
}

const crmStates={nuevo:'Nuevo',cualificado:'Cualificado',descartado:'Descartado',convertido:'Convertido'};
async function crmList(base,filters={},offset=0){
 try{const d=await api(base+'/crm/prospects?'+new URLSearchParams({offset,...filters}));if(base!==p()||active!=='CRM'||!$('crmregister'))return;
 const shortcuts=[
 ['crmoppopen','Oportunidades comerciales','Gestiona las operaciones abiertas','target','#2563eb'],
 ['crmboardopen','Embudo de ventas','Visualiza las etapas comerciales','chart','#7c3aed'],
 ['crmagendaopen','Agenda comercial','Organiza actividades y plazos','calendar','#0d9488'],
 ['crmteamsopen','Equipos comerciales','Distribuye responsabilidades','users','#475569'],
 ['crmcampaignopen','Campañas','Organiza acciones comerciales','spark','#a85590'],
 ['crmforecastopen','Previsiones comerciales','Analiza escenarios de ventas','chart','#2563eb'],
 ['crmdashboardopen','Cuadro de mando comercial','Indicadores y objetivos','home','#0d9488'],
 ...(crmProfitAccess()?[['crmprofitopen','Rentabilidad comercial','Costes y márgenes conciliados','money','#15803d']]:[]),
 ['crmdeskopen','Mi escritorio comercial','Mi cartera y tareas','users','#b45309']];
 $('crmregister').innerHTML=(access('clientes')?'<div class="sectionhead"><h2>Centro de trabajo comercial</h2><small>Accesos rápidos</small></div><div class="crm-shortcuts">'+shortcuts.map(([id,label,description,k,color])=>`<button type="button" class="crm-shortcut" id="${id}" aria-labelledby="${id}-label" aria-describedby="${id}-description">${tile(k,color)}<span><strong id="${id}-label">${esc(label)}</strong><small id="${id}-description">${esc(description)}</small></span></button>`).join('')+'</div>':'')+'<div class="sectionhead"><h2>Prospectos</h2><small>Registro comercial</small></div>'+'<div class="cards">'+Object.entries(d.counts).map(([k,v])=>'<div class="card kpi"><span>'+crmStates[k]+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 '<div class="recordgrid">'+field('crmquery','Buscar nombre o correo','text',false)+select('crmstate','Estado',[['all','Todos'],...Object.entries(crmStates)])+'</div>'+
 '<button class="mini" id="crmfilter">Buscar</button>'+
 table(['Prospecto','Correo','Teléfono','Origen','Estado','Contacto','Ficha'],d.items.map(v=>[esc(v.name),esc(v.email),esc(v.phone),esc(v.source),crmStates[v.state],v.do_not_contact?'No contactar':'Sin autorización acreditada','<button class="mini" data-prospect="'+v.id+'">Ver ficha</button>']))+
 '<p>'+d.count+' registros</p><button class="mini" id="crmprev">Anterior</button><button class="mini" id="crmnext">Siguiente</button>';
 prefill({crmquery:filters.q||'',crmstate:filters.state||'all'});
 if($('crmoppopen'))$('crmoppopen').onclick=()=>opportunityList(base);
 if($('crmboardopen'))$('crmboardopen').onclick=()=>{crmAgendaState=null;crmBoardState={base,filters:{}};render()};
 if($('crmagendaopen'))$('crmagendaopen').onclick=()=>crmAgendaOpen(base);if($('crmteamsopen'))$('crmteamsopen').onclick=()=>crmTeamsList(base);if($('crmcampaignopen'))$('crmcampaignopen').onclick=()=>crmCampaignList(base);if($('crmforecastopen'))$('crmforecastopen').onclick=()=>crmForecast(base);if($('crmdashboardopen'))$('crmdashboardopen').onclick=()=>crmExecutiveDashboard(base);if($('crmprofitopen'))$('crmprofitopen').onclick=()=>crmProfitReport(base);if($('crmdeskopen'))$('crmdeskopen').onclick=()=>crmDeskOpen(base);
 $('crmfilter').onclick=()=>{const q=$('f_crmquery').value,state=$('f_crmstate').value;crmList(base,{q,...(state==='all'?{}:{state})})};
 $('crmprev').disabled=offset===0;$('crmnext').disabled=offset+100>=d.count;
 $('crmprev').onclick=()=>crmList(base,filters,Math.max(0,offset-100));$('crmnext').onclick=()=>crmList(base,filters,offset+100);
 $('crmregister').querySelectorAll('[data-prospect]').forEach(b=>b.onclick=()=>crmDetail(base,Number(b.dataset.prospect)));
 }catch(e){if(base===p())toast(e.message)}
}
async function crmDetail(base,i){
 const g=++modalGeneration;try{const d=await api(base+'/crm/prospects/'+i);if(base!==p()||g!==modalGeneration)return;const v=d.prospect;
 modal(v.name,'<p class="notice">'+crmStates[v.state]+' · R'+v.revision+' · '+(v.do_not_contact?'No contactar':'No acredita autorización de comunicaciones')+'</p>'+
 table(['Campo','Valor'],[['Correo',esc(v.email)],['Teléfono',esc(v.phone)],['Origen',esc(v.source)],['Observaciones',esc(v.notes)],['Cliente vinculado',v.contact_id??'—']])+
 (access('crm',true)&&v.state!=='convertido'?'<button type="button" class="mini" id="crmedit">Editar ficha</button>':'')+
 (access('crm',true)&&access('clientes',true)&&v.state==='cualificado'?'<button type="button" class="mini" id="crmconvert">Convertir en cliente</button>':'')+
 '<h3>Historial de estados</h3>'+table(['Revisión','Estado','Acción','Fecha'],d.history.map(x=>[x.revision,crmStates[x.state],esc(x.action),esc(x.created)])),null);
 $('save').classList.add('hidden');if($('crmedit'))$('crmedit').onclick=()=>crmEdit(base,v);if($('crmconvert'))$('crmconvert').onclick=()=>crmConvert(base,v);
 }catch(e){if(base===p())toast(e.message)}
}
function crmEdit(base,v=null){
 const states=v?(v.state==='descartado'?['descartado','nuevo']:['nuevo','cualificado','descartado']):[];
 modal(v?'Editar prospecto':'Nuevo prospecto',field('name','Nombre o razón social')+field('email','Correo','email',false)+field('phone','Teléfono','text',false)+field('source','Origen','text',false)+field('notes','Observaciones no sensibles','text',false)+
 select('do_not_contact','Preferencia de contacto',[['false','Sin autorización acreditada'],['true','No contactar']])+
 (v?select('state','Estado',states.map(k=>[k,crmStates[k]])):'')+'<p class="notice">Esta ficha no autoriza el envío de comunicaciones comerciales.</p>',f=>{
 const d={name:f.name,email:f.email,phone:f.phone,source:f.source,notes:f.notes,do_not_contact:f.do_not_contact==='true'};
 return api(base+'/crm/prospects'+(v?'/'+v.id:''),v?'PUT':'POST',v?{...d,revision:v.revision,state:f.state}:d)});
 prefill({...v,do_not_contact:String(!!v?.do_not_contact)});
}
async function crmConvert(base,v,q=''){
 const g=++modalGeneration;try{const d=await api(base+'/crm/prospects/'+v.id+'/matches?'+new URLSearchParams({q}));if(base!==p()||g!==modalGeneration)return;
 const candidates=[...new Map([...d.matches,...d.candidates].filter(x=>x.active).map(x=>[x.id,x])).values()];
 modal('Convertir en cliente','<p class="notice">Se creará o vinculará un cliente del directorio. No se modificarán los datos del cliente existente. La conversión no autoriza comunicaciones comerciales.</p>'+
 (v.do_not_contact?'<p class="notice">Prospecto marcado como no contactar. Conserva esta restricción en el proceso comercial.</p>':'')+
 table(['Coincidencia','Correo','Estado'],d.matches.map(x=>[esc(x.name),esc(x.email),x.active?'Activo':'Inactivo']))+
 field('search','Buscar cliente existente','text',false)+'<button type="button" class="mini" id="crmfind">Buscar cliente</button>'+
 select('contact_id','Destino',[['choose','Seleccionar'],...(!d.matches.length?[['new','Crear cliente nuevo']]:[]),...candidates.map(x=>[x.id,x.name+' · '+x.email])])+
 '<label><input id="crmconfirm" type="checkbox"> Confirmo la conversión y he comprobado posibles duplicados.</label>',f=>{
 if(!$('crmconfirm').checked||f.contact_id==='choose')throw Error('Confirma y selecciona destino');
 return api(base+'/crm/prospects/'+v.id+'/convert','POST',{revision:v.revision,contact_id:f.contact_id==='new'?null:Number(f.contact_id),confirm:true})});
 prefill({search:q,contact_id:'choose'});$('crmfind').onclick=()=>crmConvert(base,v,$('f_search').value);
 }catch(e){if(base===p())toast(e.message)}
}

const opportunityStages={deteccion:'Detección',propuesta:'Propuesta',negociacion:'Negociación',ganada:'Ganada',perdida:'Perdida'};
const oppOpen=v=>['deteccion','propuesta','negociacion'].includes(v.stage);
function oppPct(v){return (v/100).toLocaleString('es-ES',{maximumFractionDigits:2})+' %'}
async function opportunityList(base,filters={},offset=0){
 const g=++modalGeneration,path=base+'/crm/opportunities';
 try{const d=await api(path+'?'+new URLSearchParams({offset,...filters}));if(base!==p()||g!==modalGeneration)return;
 modal('Oportunidades comerciales','<p class="notice">'+esc(d.note)+'</p>'+
 '<div class="cards"><div class="card kpi"><span>Cartera abierta</span><strong>'+esc(eur(d.open_amount_cents))+'</strong></div><div class="card kpi"><span>Valor ponderado abierto</span><strong>'+esc(eur(d.open_weighted_cents))+'</strong></div></div>'+
 table(['Etapa','Operaciones','Importe estimado','Valor ponderado'],Object.entries(d.stages).map(([k,v])=>[opportunityStages[k],v.count,eur(v.amount_cents),eur(v.weighted_cents)]))+
 '<div class="recordgrid">'+field('oppq','Buscar por título','text',false)+select('oppstage','Etapa',[['all','Todas'],...Object.entries(opportunityStages)])+'</div>'+
 '<button type="button" class="mini" id="oppfilter">Buscar oportunidades</button>'+
 (access('crm',true)&&!crmScoped?'<button type="button" class="mini" id="oppnew">Nueva oportunidad</button>':'')+
 table(['Oportunidad','Origen','Etapa','Importe sin impuesto','Probabilidad','Ponderado','Cierre previsto','Ficha'],d.items.map(v=>[esc(v.title),esc(v.origin.name),opportunityStages[v.stage],eur(v.amount_cents),oppPct(v.probability_bp),eur(v.weighted_cents),esc(v.expected_close)+(v.overdue?' · Vencida':''),'<button type="button" class="mini" data-opp="'+v.id+'">Ver oportunidad</button>']))+
 '<p>'+d.count+' registros</p><button type="button" class="mini" id="oppprev">Anterior</button><button type="button" class="mini" id="oppnext">Siguiente</button>',null);
 $('save').classList.add('hidden');prefill({oppq:filters.q||'',oppstage:filters.stage||'all'});
 $('oppfilter').onclick=()=>{const stage=$('f_oppstage').value;opportunityList(base,{q:$('f_oppq').value,...(stage==='all'?{}:{stage})})};
 $('oppprev').disabled=offset===0;$('oppnext').disabled=offset+100>=d.count;
 $('oppprev').onclick=()=>opportunityList(base,filters,Math.max(0,offset-100));$('oppnext').onclick=()=>opportunityList(base,filters,offset+100);
 if($('oppnew'))$('oppnew').onclick=()=>opportunityCreate(base);
 $('fields').querySelectorAll('[data-opp]').forEach(b=>b.onclick=()=>opportunityDetail(base,Number(b.dataset.opp),filters,offset));
 }catch(e){if(base===p())toast(e.message)}
}
async function opportunityDetail(base,i,filters={},offset=0){
 const g=++modalGeneration;try{const d=await api(base+'/crm/opportunities/'+i);if(base!==p()||g!==modalGeneration)return;
 const v=d.opportunity;
 modal(v.title,'<p class="notice">'+esc(v.origin.name)+' · '+opportunityStages[v.stage]+' · R'+v.revision+'</p>'+
 table(['Concepto','Valor'],[['Importe estimado sin impuesto',eur(v.amount_cents)],['Probabilidad manual',oppPct(v.probability_bp)],['Valor ponderado',eur(v.weighted_cents)],['Cierre previsto',esc(v.expected_close)],['Cierre registrado',esc(v.closed_date||'—')],['Estado del origen',esc(v.origin.state)],['Cliente vinculado',v.origin.resolved_contact_id??'—']])+
 (v.origin.do_not_contact?'<p class="notice">Prospecto marcado como no contactar.</p>':'')+
 (oppOpen(v)&&access('crm',true)?'<button type="button" class="mini" id="oppedit">Editar oportunidad</button>':'')+
 '<div class="actionbar"><button type="button" class="mini" id="oppactivities">Ver actividades</button> <button type="button" class="mini" id="oppassignment">Responsabilidad comercial</button>'+(access('ventas')?'<button type="button" class="mini" id="oppsales">Documentos de venta</button>':'')+''+ (oppOpen(v)&&access('crm',true)?'<button type="button" class="mini" id="oppactivitynew">Nueva actividad</button>':'')+'</div><h3>Historial de negociación</h3>'+table(['Rev.','Etapa','Importe','Probabilidad','Cierre previsto','Motivo'],d.history.map(x=>[x.revision,opportunityStages[x.stage],eur(x.amount_cents),oppPct(x.probability_bp),esc(x.expected_close),esc(x.reason)]))+
 '<button type="button" class="mini" id="oppback">Volver a oportunidades</button>',null);
 $('save').classList.add('hidden');if($('oppedit'))$('oppedit').onclick=()=>opportunityForm(base,v);
 $('oppback').onclick=()=>opportunityList(base,filters,offset);
 $('oppactivities').onclick=()=>{close();crmAgendaOpen(base,i)};$('oppassignment').onclick=()=>crmAssignmentDetail(base,v);if($('oppsales'))$('oppsales').onclick=()=>crmSalesList(base,v);if($('oppactivitynew'))$('oppactivitynew').onclick=()=>crmActivityForm(base,i,null,v.title);
 }catch(e){if(base===p())toast(e.message)}
}
async function opportunityCreate(base,q=''){
 const g=++modalGeneration;try{const d=await api(base+'/crm/opportunities/options?'+new URLSearchParams({q}));if(base!==p()||g!==modalGeneration)return;
 modal('Seleccionar origen de oportunidad',field('search','Buscar prospecto o cliente','text',false)+'<button type="button" class="mini" id="oppfind">Buscar origen</button>'+
 select('origin','Origen',[['none','Seleccionar'],...d.prospects.map(v=>['p:'+v.id,'Prospecto · '+v.name]),...d.contacts.map(v=>['c:'+v.id,'Cliente · '+v.name])])+
 '<button type="button" class="mini" id="oppcontinue">Continuar</button><button type="button" class="mini" id="oppback">Volver a oportunidades</button>',null);
 $('save').classList.add('hidden');prefill({search:q,origin:'none'});
 $('oppfind').onclick=()=>opportunityCreate(base,$('f_search').value);$('oppback').onclick=()=>opportunityList(base);
 $('oppcontinue').onclick=()=>{const value=$('f_origin').value;if(value==='none'){toast('Selecciona un origen');return}const [kind,id]=value.split(':');opportunityForm(base,null,{prospect_id:kind==='p'?Number(id):null,contact_id:kind==='c'?Number(id):null})};
 }catch(e){if(base===p())toast(e.message)}
}
function opportunityForm(base,v=null,origin=null){
 modal(v?'Editar oportunidad':'Nueva oportunidad',
 recordSection('Identificación comercial',field('title','Título comercial')+field('expected_close','Cierre previsto','date')+(v?select('stage','Etapa',Object.entries(opportunityStages)):'<div class="record-value"><span>Etapa inicial</span><strong>Detección</strong></div>'))+
 recordSection('Estimación económica',field('amount','Importe estimado sin impuesto (€)','number',true,'min="0" max="10000000000" step="0.01"')+
 field('probability','Probabilidad (%)','number',true,'min="0" max="100" step="0.01"')+
 '<div class="record-value record-weighted"><span>Valor ponderado estimado</span><output id="oppweighted" for="f_amount f_probability" aria-live="polite">—</output></div>')+
 recordSection('Trazabilidad',field('reason','Motivo de la revisión'))+
 '<p class="notice">Estimación comercial, no venta ni factura. Ganada exige cliente activo y probabilidad 100%; perdida, 0%. Los cierres son definitivos.</p>',f=>{
 const amount=Math.round(Number(f.amount)*100),bp=Math.round(Number(f.probability)*100);
 if(!Number.isSafeInteger(amount)||!Number.isSafeInteger(bp))throw Error('Importe o probabilidad inválidos');
 const d={title:f.title,amount_cents:amount,probability_bp:bp,expected_close:f.expected_close,stage:v?f.stage:'deteccion',reason:f.reason};
 return api(base+'/crm/opportunities'+(v?'/'+v.id:''),v?'PUT':'POST',v?{...d,revision:v.revision}:{...d,...origin})},'record');
 prefill({title:v?.title||'',amount:(v?.amount_cents??0)/100,probability:(v?.probability_bp??1000)/100,expected_close:v?.expected_close||new Date().toISOString().slice(0,10),stage:v?.stage||'deteccion'});
 const updateWeighted=()=>{const a=$('f_amount'),b=$('f_probability'),out=$('oppweighted');if(!out)return;
  if(!a.value||!b.value||!a.checkValidity()||!b.checkValidity()){out.textContent='—';return}
  const cents=Math.round(Number(a.value)*100),bp=Math.round(Number(b.value)*100);
  if(!Number.isSafeInteger(cents)||!Number.isSafeInteger(bp)){out.textContent='—';return}
  const weighted=(BigInt(cents)*BigInt(bp)+5000n)/10000n;
  out.textContent=eur(Number(weighted));
 };
 $('f_amount').oninput=updateWeighted;$('f_probability').oninput=updateWeighted;
 if(v)$('f_stage').onchange=()=>{if($('f_stage').value==='ganada')$('f_probability').value=100;if($('f_stage').value==='perdida')$('f_probability').value=0;updateWeighted()};
 updateWeighted();
}

let crmBoardState=null,crmBoardRequest=0;
async function crmBoardLoad(base){
 const token=++crmBoardRequest,view=seq,filters=crmBoardState?.filters||{},root=$('crmregister');
 try{
 const d=await api(base+'/crm/pipeline?'+new URLSearchParams(filters));
 if(token!==crmBoardRequest||view!==seq||base!==p()||active!=='CRM'||crmBoardState?.base!==base||root!==$('crmregister'))return;
 const allow=access('crm',true),cards=new Map(d.columns.flatMap(c=>c.items.map(v=>[v.id,v])));
 const nav='<div class="actionbar"><button class="mini" id="boardprospects">Prospectos</button><button class="mini" id="boardtable">Listado de oportunidades</button><button class="mini" id="boardagenda">Agenda comercial</button><button class="mini" id="boardteams">Equipos comerciales</button><button class="mini" id="boarddesk">Mi escritorio comercial</button></div>';
 const totals=[['Oportunidades abiertas',d.open_count],['Cartera abierta',eur(d.open_amount_cents)],['Valor ponderado',eur(d.open_weighted_cents)],['Cierres previstos vencidos',d.overdue_count]];
 const card=v=>'<article class="crm-opp-card'+(v.overdue?' crm-late':'')+'" data-board-card="'+v.id+'" draggable="'+(allow&&oppOpen(v)?'true':'false')+'">'+
 '<div class="crm-opp-top"><strong>'+esc(v.title)+'</strong>'+(v.overdue?'<span class="crm-alert">Vencida</span>':'')+'</div>'+
 '<div class="muted crm-origin">'+esc(v.origin.name)+'</div><div class="crm-amount">'+esc(eur(v.amount_cents))+'</div>'+
 '<div class="crm-prob"><span>Probabilidad</span><strong>'+esc(oppPct(v.probability_bp))+'</strong></div>'+
 '<progress max="10000" value="'+v.probability_bp+'" aria-label="Probabilidad de éxito"></progress>'+
 '<div class="crm-opp-meta"><span>Ponderado</span><strong>'+esc(eur(v.weighted_cents))+'</strong></div>'+
 '<div class="crm-opp-meta"><span>Cierre previsto</span><span>'+esc(v.expected_close)+'</span></div>'+
 (v.origin.do_not_contact?'<p class="crm-alert">No contactar</p>':'')+
 '<div class="actionbar"><button class="mini" data-board-detail="'+v.id+'">Ver ficha</button>'+
 (allow&&oppOpen(v)?'<button class="mini" data-board-move="'+v.id+'">Cambiar etapa</button>':'')+'</div></article>';
 root.innerHTML=nav+'<div class="cards">'+totals.map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(String(v))+'</strong></div>').join('')+'</div>'+
 '<div class="crm-filter card">'+field('boardq','Buscar por título','text',false)+field('boardstart','Cierre previsto desde','date',false)+field('boardend','Cierre previsto hasta','date',false)+
 '<label class="crm-check"><input type="checkbox" id="boardlate"> Solo vencidas</label><button class="primary" id="boardfilter">Aplicar filtros</button><button class="mini" id="boardreset">Limpiar</button></div>'+
 '<p class="notice">'+esc(d.note)+(allow?' Arrastra una tarjeta o utiliza Cambiar etapa. Debes confirmar cada modificación.':' Vista de solo lectura.')+'</p>'+
 '<div class="crm-board" role="region" aria-label="Embudo de ventas">'+d.columns.map(c=>'<section class="crm-column" data-board-stage="'+c.stage+'" aria-label="'+esc(opportunityStages[c.stage])+'">'+
 '<header class="crm-column-header"><div class="crm-stage-title"><h2>'+esc(opportunityStages[c.stage])+'</h2><span>'+c.count+'</span></div>'+
 '<strong>'+esc(eur(c.amount_cents))+'</strong><small>Ponderado: '+esc(eur(c.weighted_cents))+'</small>'+
 (c.overdue_count?'<small class="crm-alert">'+c.overdue_count+' vencidas</small>':'')+'</header>'+
 '<div class="crm-column-cards">'+(c.items.length?c.items.map(card).join(''):'<p class="crm-empty">Sin oportunidades</p>')+'</div>'+
 '<footer class="crm-page"><button class="mini" data-board-prev="'+c.stage+'" '+(c.offset===0?'disabled':'')+' aria-label="Página anterior '+esc(opportunityStages[c.stage])+'">‹</button>'+
 '<span>'+(c.count?c.offset+1:0)+'–'+Math.min(c.offset+d.page_size,c.count)+' / '+c.count+'</span>'+
 '<button class="mini" data-board-next="'+c.stage+'" '+(c.offset+d.page_size>=c.count?'disabled':'')+' aria-label="Página siguiente '+esc(opportunityStages[c.stage])+'">›</button></footer></section>').join('')+'</div>';
 prefill({boardq:filters.q||'',boardstart:filters.start||'',boardend:filters.end||''});$('boardlate').checked=!!filters.overdue;
 $('boardprospects').hidden=crmScoped;$('boardteams').hidden=crmScoped;$('boardprospects').onclick=()=>{crmBoardState=null;render()};
 $('boardtable').onclick=()=>opportunityList(base);$('boardagenda').onclick=()=>crmAgendaOpen(base);$('boardteams').onclick=()=>crmTeamsList(base);$('boarddesk').onclick=()=>crmDeskOpen(base);
 function update(f){crmBoardState={base,filters:f};crmBoardLoad(base)}
 $('boardfilter').onclick=()=>{const q=$('f_boardq').value,start=$('f_boardstart').value,end=$('f_boardend').value;if(start&&end&&start>end){toast('Intervalo inválido');return}update({q,...(start?{start}:{}),...(end?{end}:{}),...($('boardlate').checked?{overdue:true}:{})})};
 $('boardreset').onclick=()=>update({});
 for(const c of d.columns){
 const column=root.querySelector('[data-board-stage="'+c.stage+'"]');
 column.querySelector('[data-board-prev]').onclick=()=>update({...filters,['offset_'+c.stage]:Math.max(0,c.offset-d.page_size)});
 column.querySelector('[data-board-next]').onclick=()=>update({...filters,['offset_'+c.stage]:c.offset+d.page_size});
 }
 root.querySelectorAll('[data-board-detail]').forEach(b=>b.onclick=()=>opportunityDetail(base,Number(b.dataset.boardDetail)));
 root.querySelectorAll('[data-board-move]').forEach(b=>b.onclick=()=>crmBoardMove(base,cards.get(Number(b.dataset.boardMove))));
 let dragged=null;
 if(allow){
 root.querySelectorAll('[draggable="true"]').forEach(el=>{
 el.addEventListener('dragstart',e=>{dragged=Number(el.dataset.boardCard);e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',String(dragged));el.classList.add('crm-dragging')});
 el.addEventListener('dragend',()=>{dragged=null;el.classList.remove('crm-dragging');root.querySelectorAll('.crm-drop').forEach(x=>x.classList.remove('crm-drop'))});
 });
 root.querySelectorAll('[data-board-stage]').forEach(col=>{
 col.addEventListener('dragover',e=>{const v=cards.get(dragged);if(v&&oppOpen(v)&&v.stage!==col.dataset.boardStage){e.preventDefault();e.dataTransfer.dropEffect='move';col.classList.add('crm-drop')}});
 col.addEventListener('dragleave',e=>{if(!col.contains(e.relatedTarget))col.classList.remove('crm-drop')});
 col.addEventListener('drop',e=>{e.preventDefault();col.classList.remove('crm-drop');const v=cards.get(dragged);dragged=null;if(v&&oppOpen(v)&&v.stage!==col.dataset.boardStage)crmBoardMove(base,v,col.dataset.boardStage)});
 });
 }
 }catch(e){if(token===crmBoardRequest&&base===p()&&root===$('crmregister')){root.textContent=e.message;toast(e.message)}}
}
function crmBoardMove(base,v,target=null){
 if(!v||!oppOpen(v)||base!==p()||!access('crm',true))return;
 const stages=Object.entries(opportunityStages).filter(([k])=>k!==v.stage);
 modal('Cambiar etapa · '+v.title,'<p class="notice">Etapa actual: '+esc(opportunityStages[v.stage])+'. El cambio se registra como revisión. Ganada y perdida son definitivas.</p>'+
 select('stage','Etapa de destino',stages)+field('probability','Probabilidad (%)','number',true,'min="0" max="100" step="0.01"')+field('reason','Motivo del cambio')+
 '<label><input id="boardconfirm" type="checkbox"> Confirmo el cambio de etapa.</label>',f=>{
 if(!$('boardconfirm').checked)throw Error('Confirma el cambio de etapa');
 const bp=Math.round(Number(f.probability)*100);
 if(!Number.isSafeInteger(bp))throw Error('Probabilidad inválida');
 return api(base+'/crm/opportunities/'+v.id,'PUT',{title:v.title,amount_cents:v.amount_cents,probability_bp:bp,expected_close:v.expected_close,stage:f.stage,reason:f.reason,revision:v.revision});
 });
 const stage=target||stages[0][0];prefill({stage,probability:v.probability_bp/100});
 const refresh=()=>{const k=$('f_stage').value;$('f_probability').value=k==='ganada'?100:k==='perdida'?0:v.probability_bp/100};
 $('f_stage').onchange=refresh;refresh();
}

/* Date-only commercial agenda. No time slots, sending or external sync. */
const crmActivityKinds={tarea:'Tarea interna',llamada:'Llamada',correo:'Correo',reunion:'Reunión',visita:'Visita'};
const crmActivityStates={pendiente:'Pendiente',realizada:'Realizada',cancelada:'Cancelada'};
let crmAgendaState=null,crmAgendaRequest=0;
function crmLocalDay(){const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}
function crmDay(s){return new Date(s+'T00:00:00Z')}
function crmISO(d){return d.toISOString().slice(0,10)}
function crmShift(s,n){const d=crmDay(s);d.setUTCDate(d.getUTCDate()+n);return crmISO(d)}
function crmPeriod(mode,anchor){
 const d=crmDay(anchor);
 if(mode==='day')return [anchor,anchor];
 if(mode==='week'){const start=crmShift(anchor,-((d.getUTCDay()+6)%7));return [start,crmShift(start,6)]}
 if(mode==='month'){const start=anchor.slice(0,7)+'-01';const e=crmDay(start);e.setUTCMonth(e.getUTCMonth()+1);e.setUTCDate(0);return [start,crmISO(e)]}
 return [null,null];
}
function crmAgendaOpen(base,opportunityId=null){
 if(base!==p()||!access('crm')||!access('clientes'))return;
 crmDeskState=null;crmBoardState=null;crmAgendaState={base,mode:opportunityId?'list':'week',anchor:crmLocalDay(),state:'all',overdue:false,opportunityId,offset:0};render();
}
async function crmAgendaLoad(base){
 const s=crmAgendaState,root=$('crmregister'),token=++crmAgendaRequest,view=seq;
 if(!s||s.base!==base||!root)return;
 const valid=()=>token===crmAgendaRequest&&view===seq&&root===$('crmregister')&&base===p()&&active==='CRM'&&crmAgendaState===s;
 const [start,end]=crmPeriod(s.mode,s.anchor),f={offset:s.offset};
 if(start)f.start=start;if(end)f.end=end;if(s.state!=='all')f.state=s.state;if(s.overdue)f.overdue=true;if(s.opportunityId)f.opportunity_id=s.opportunityId;
 try{
 const d=await api(base+'/crm/activities?'+new URLSearchParams(f));if(!valid())return;
 if(s.offset&&s.offset>=d.count){crmAgendaState={...s,offset:Math.max(0,Math.floor((d.count-1)/d.page_size)*d.page_size)};return crmAgendaLoad(base)}
 const allow=access('crm',true);
 const update=x=>{crmAgendaState={...s,...x,offset:x.offset??0};crmAgendaLoad(base)};
 const activity=v=>'<button type="button" class="crm-activity-card'+(v.overdue?' crm-late':'')+'" data-activity="'+v.id+'"><strong>'+esc(v.title)+'</strong><span>'+esc(crmActivitySlot(v))+'</span><span>'+esc(crmActivityKinds[v.kind])+' · '+esc(crmActivityStates[v.state])+(v.overdue?' · Vencida':'')+'</span><small>Oportunidad #'+v.opportunity_id+'</small></button>';
 const grouped=new Map();
 for(const v of d.items){if(!grouped.has(v.due_date))grouped.set(v.due_date,[]);grouped.get(v.due_date).push(v)}
 const cell=(day,muted=false)=>'<section class="crm-agenda-day'+(muted?' crm-day-outside':'')+(day===d.today?' crm-day-today':'')+'"><header><strong>'+esc(new Intl.DateTimeFormat('es-ES',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'}).format(crmDay(day)))+'</strong>'+(day===d.today?'<small>Hoy</small>':'')+'</header>'+((grouped.get(day)||[]).map(activity).join('')||'<span class="muted">—</span>')+'</section>';
 let body='';
 if(s.mode==='list'){
 body=table(['Fecha y hora','Actividad','Tipo','Estado','Oportunidad','Ficha'],d.items.map(v=>[esc(v.due_date)+' · '+esc(crmActivitySlot(v)),esc(v.title),esc(crmActivityKinds[v.kind]),esc(crmActivityStates[v.state])+(v.overdue?' · Vencida':''),v.opportunity_id,'<button type="button" class="mini" data-activity="'+v.id+'">Ver actividad</button>']));
 }else{
 let first=start,last=end;
 if(s.mode==='month'){first=crmShift(start,-((crmDay(start).getUTCDay()+6)%7));last=crmShift(end,(7-crmDay(end).getUTCDay())%7)}
 const days=[];for(let day=first;day<=last;day=crmShift(day,1))days.push(cell(day,day<start||day>end));
 body='<div class="crm-agenda-grid '+(s.mode==='day'?'crm-agenda-single':'')+'" role="region" aria-label="Calendario de actividades">'+days.join('')+'</div>';
 }
 root.innerHTML='<div class="actionbar"><button class="mini" id="agprospects">Prospectos</button><button class="mini" id="agboard">Embudo de ventas</button><button class="mini" id="agopps">Oportunidades</button><button class="mini" id="agteams">Equipos comerciales</button><button class="mini" id="agdesk">Mi escritorio comercial</button></div>'+
 '<div class="cards"><div class="card kpi"><span>Actividades de la selección</span><strong>'+d.count+'</strong></div><div class="card kpi"><span>Vencidas en página</span><strong>'+d.items.filter(x=>x.overdue).length+'</strong></div></div>'+
 '<div class="crm-filter card">'+select('agmode','Vista',[['day','Diaria'],['week','Semanal'],['month','Mensual'],['list','Listado sin límite de fechas']])+field('aganchor','Fecha de referencia','date',true,'min="1900-01-01" max="2099-12-31"')+select('agstate','Estado',[['all','Todos'],...Object.entries(crmActivityStates)])+
 '<label class="crm-check"><input type="checkbox" id="aglate"> Solo vencidas</label><button class="primary" id="agfilter">Aplicar</button><button class="mini" id="agtoday">Hoy</button>'+
 (s.opportunityId?'<button class="mini" id="agclear">Quitar filtro oportunidad #'+s.opportunityId+'</button>':'')+'</div>'+
 '<div class="actionbar"><button class="mini" id="agprevperiod">‹ Periodo anterior</button><strong>'+esc(start?start+' — '+end:'Todas las fechas')+'</strong><button class="mini" id="agnextperiod">Periodo siguiente ›</button></div>'+
 '<p class="notice">Planificación por fecha y franja horaria local; las actividades sin hora siguen disponibles. '+(d.count>d.page_size?'El calendario muestra únicamente la página seleccionada; cambia de página para consultar las demás actividades. ':'')+(allow?'Selecciona una actividad para ver su ficha.':'Vista de solo lectura.')+'</p>'+body+
 '<div class="actionbar"><button class="mini" id="agprevpage">Anterior</button><span>'+ (d.count?s.offset+1:0)+'–'+Math.min(s.offset+d.page_size,d.count)+' de '+d.count+'</span><button class="mini" id="agnextpage">Siguiente</button></div>';
 prefill({agmode:s.mode,aganchor:s.anchor,agstate:s.state});$('aglate').checked=s.overdue;
 $('agprospects').hidden=crmScoped;$('agteams').hidden=crmScoped;$('agprospects').onclick=()=>{crmAgendaState=null;render()};
 $('agboard').onclick=()=>{crmAgendaState=null;crmBoardState={base,filters:{}};render()};
 $('agopps').onclick=()=>opportunityList(base);$('agteams').onclick=()=>crmTeamsList(base);$('agdesk').onclick=()=>crmDeskOpen(base);
 if($('agclear'))$('agclear').onclick=()=>update({opportunityId:null});
 $('agfilter').onclick=()=>{const anchor=$('f_aganchor').value;if(!anchor||!$('f_aganchor').checkValidity()){toast('Selecciona una fecha válida');return}update({mode:$('f_agmode').value,anchor,state:$('f_agstate').value,overdue:$('aglate').checked})};
 $('agtoday').onclick=()=>update({anchor:d.today});
 const step=n=>{let anchor=s.anchor;if(s.mode==='month'){const a=crmDay(start);a.setUTCMonth(a.getUTCMonth()+n);anchor=crmISO(a)}else anchor=crmShift(anchor,n*(s.mode==='week'?7:1));if(anchor>='1900-01-01'&&anchor<='2099-12-31')update({anchor})};
 $('agprevperiod').disabled=$('agnextperiod').disabled=s.mode==='list';
 $('agprevperiod').onclick=()=>step(-1);$('agnextperiod').onclick=()=>step(1);
 $('agprevpage').disabled=s.offset===0;$('agnextpage').disabled=s.offset+d.page_size>=d.count;
 $('agprevpage').onclick=()=>update({offset:Math.max(0,s.offset-d.page_size)});$('agnextpage').onclick=()=>update({offset:s.offset+d.page_size});
 root.querySelectorAll('[data-activity]').forEach(b=>b.onclick=()=>crmActivityDetail(base,Number(b.dataset.activity)));
 }catch(e){if(valid()){root.textContent=e.message;toast(e.message)}}
}
async function crmActivityChoose(base,q='',stage='deteccion',offset=0){
 if(!access('crm',true)||base!==p())return;
 const g=++modalGeneration;
 try{
 const d=await api(base+'/crm/opportunities?'+new URLSearchParams({q,stage,offset}));
 if(base!==p()||g!==modalGeneration)return;
 modal('Seleccionar oportunidad',field('agq','Buscar por título','text',false)+select('agstage','Etapa',Object.entries(opportunityStages).filter(([k])=>['deteccion','propuesta','negociacion'].includes(k)))+
 '<button type="button" class="mini" id="agfindopp">Buscar</button>'+
 table(['Oportunidad','Origen','Acción'],d.items.map(v=>[esc(v.title),esc(v.origin.name),'<button type="button" class="mini" data-agchoose="'+v.id+'">Seleccionar</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="agchooseprev">Anterior</button><span>'+d.count+' registros</span><button type="button" class="mini" id="agchoosenext">Siguiente</button></div>',null);
 $('save').classList.add('hidden');prefill({agq:q,agstage:stage});
 $('agfindopp').onclick=()=>crmActivityChoose(base,$('f_agq').value,$('f_agstage').value);
 $('agchooseprev').disabled=offset===0;$('agchoosenext').disabled=offset+100>=d.count;
 $('agchooseprev').onclick=()=>crmActivityChoose(base,q,stage,Math.max(0,offset-100));$('agchoosenext').onclick=()=>crmActivityChoose(base,q,stage,offset+100);
 $('fields').querySelectorAll('[data-agchoose]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.id===Number(b.dataset.agchoose));crmActivityForm(base,v.id,null,v.title)});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmActivityDetail(base,i){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/activities/'+i);if(base!==p()||g!==modalGeneration)return;
 const v=d.activity;
 modal(v.title,'<p class="notice">'+esc(crmActivityKinds[v.kind])+' · '+esc(crmActivityStates[v.state])+' · R'+v.revision+'</p>'+
 table(['Campo','Valor'],[['Fecha prevista',esc(v.due_date)],['Horario',esc(crmActivitySlot(v))],['Responsable',v.owner_id?'Usuario #'+v.owner_id+' (delegado)':v.effective_owner_id?'Usuario #'+v.effective_owner_id+' (heredado)':'Sin responsable vigente'],['Oportunidad',v.opportunity_id],['Nota o resultado',esc(v.note||'—')]])+
 '<div class="actionbar">'+(v.can_open_opportunity?'<button type="button" class="mini" id="agopdetail">Ver oportunidad</button>':'')+(v.state==='pendiente'&&access('crm',true)?'<button type="button" class="mini" id="agedit">Editar planificación</button><button type="button" class="mini" id="agdone">Marcar realizada</button><button type="button" class="mini" id="agcancel">Cancelar actividad</button>':'')+'</div>'+
 '<h3>Historial</h3>'+table(['Rev.','Fecha prevista','Horario','Responsable','Estado','Título','Nota','Registro'],d.history.map(x=>[x.revision,esc(x.due_date),esc(crmActivitySlot(x)),x.owner_id??'Heredado',esc(crmActivityStates[x.state]),esc(x.title),esc(x.note),esc(x.created)])),null);
 $('save').classList.add('hidden');if($('agopdetail'))$('agopdetail').onclick=()=>opportunityDetail(base,v.opportunity_id);
 if($('agedit')){$('agedit').onclick=()=>crmActivityForm(base,v.opportunity_id,v);$('agdone').onclick=()=>crmActivityForm(base,v.opportunity_id,v,'','realizada');$('agcancel').onclick=()=>crmActivityForm(base,v.opportunity_id,v,'','cancelada')}
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmActivityForm(base,opportunityId,v=null,title='',target='pendiente'){
 if(base!==p()||!access('crm',true)||!access('clientes'))return;
 const terminal=target!=='pendiente';
 if(terminal&&!v)return;
 let owners=[[0,'Heredar responsable de oportunidad']];const g=++modalGeneration;
 if(!terminal&&crmTeamAdmin()){try{const a=(await api(base+'/crm/opportunities/'+opportunityId+'/assignment')).assignment;if(base!==p()||g!==modalGeneration)return;if(a.effective){const t=(await api(base+'/crm/teams/'+a.team_id)).team;if(base!==p()||g!==modalGeneration)return;const d=await api(base+'/crm/teams/options');if(base!==p()||g!==modalGeneration)return;owners.push(...t.eligible_members.map(id=>[id,d.users.find(u=>u.id===id)?.email||'Usuario #'+id]));}if(v?.owner_id&&!owners.some(x=>x[0]===v.owner_id))owners.push([v.owner_id,'Usuario #'+v.owner_id+' (revisar)']);}catch(e){if(base===p()&&g===modalGeneration)toast(e.message);return}}
 modal(terminal?(target==='realizada'?'Registrar resultado':'Cancelar actividad'):v?'Editar actividad':'Nueva actividad',
 '<p class="notice">Oportunidad #'+opportunityId+(title?' · '+esc(title):'')+'. Registro manual: no se envían comunicaciones.</p>'+
 (terminal?'<p>'+esc(v.title)+' · '+esc(v.due_date)+'</p>':select('kind','Tipo',Object.entries(crmActivityKinds))+field('title','Título','text',true,'maxlength="150"')+field('due_date','Fecha prevista','date',true,'min="1900-01-01" max="2099-12-31"')+field('start_time','Hora de inicio (opcional)','time',false)+field('end_time','Hora de fin (opcional)','time',false)+select('time_zone','Zona horaria',[['Atlantic/Canary','Canarias'],['Europe/Madrid','Península']])+(crmTeamAdmin()?select('owner_id','Responsable de actividad',owners):'')+'<p class="muted">Sin horas: actividad de día completo. La delegación no concede acceso a la oportunidad.</p>')+
 '<div class="field"><label for="f_note">'+(terminal?'Resultado o motivo obligatorio':'Nota interna')+'</label><textarea id="f_note" name="note" maxlength="1000" '+(terminal?'required':'')+'></textarea></div>',
 async f=>{
 const x={kind:terminal?v.kind:f.kind,title:terminal?v.title:f.title,due_date:terminal?v.due_date:f.due_date,state:target,note:f.note};
 if(!terminal){const start=f.start_time||null,end=f.end_time||null;if(!!start!==!!end)throw Error('Indica las dos horas o ninguna');x.plan={owner_id:crmTeamAdmin()?(Number(f.owner_id)||null):v?.owner_id??null,start_time:start,end_time:end,time_zone:start?f.time_zone:null}}
 await api(base+'/crm/activities'+(v?'/'+v.id:''),v?'PUT':'POST',v?{...x,revision:v.revision}:{...x,opportunity_id:opportunityId});
 if(!crmDeskState&&(!crmAgendaState||crmAgendaState.base!==base)){crmBoardState=null;crmAgendaState={base,mode:'list',anchor:x.due_date,state:'all',overdue:false,opportunityId,offset:0}}
 });
 prefill({kind:v?.kind||'tarea',title:v?.title||'',due_date:v?.due_date||crmAgendaState?.anchor||crmLocalDay(),note:terminal?'':v?.note||'',start_time:v?.start_time||'',end_time:v?.end_time||'',time_zone:v?.time_zone||'Atlantic/Canary',owner_id:v?.owner_id||0});
}

/* Commercial teams and responsibility; does not change module permissions. */
const crmTeamAdmin=()=>can('admin')&&access('crm',true)&&access('clientes');
async function crmTeamsList(base,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/teams?'+new URLSearchParams({offset}));if(base!==p()||g!==modalGeneration)return;
 modal('Equipos comerciales','<p class="notice">Organización de equipos por centro y responsables. La pertenencia no concede permisos adicionales.</p>'+
 '<button type="button" class="mini" id="teamworkload">Cartera y actividad comercial</button> <button type="button" class="mini" id="teamgoals">Objetivos comerciales</button> <button type="button" class="mini" id="teamportfolios">Cartera de clientes</button>'+ (crmTeamAdmin()?'<button type="button" class="mini" id="teamnew">Nuevo equipo</button> <button type="button" class="mini" id="teamscope">Política de acceso CRM</button>':'')+
 table(['Código','Equipo','Centro','Miembros disponibles','Estado','Ficha'],d.items.map(v=>[esc(v.code),esc(v.name),v.center_id??'General',v.eligible_members.length+' / '+v.members.length,v.active?'Activo':'Inactivo','<button type="button" class="mini" data-team="'+v.id+'">Ver equipo</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="teamprev">Anterior</button><span>'+d.count+' equipos</span><button type="button" class="mini" id="teamnext">Siguiente</button></div>',null);
 $('save').classList.add('hidden');
 $('teamworkload').onclick=()=>crmWorkload(base);$('teamgoals').onclick=()=>crmGoals(base);$('teamportfolios').onclick=()=>crmCustomerPortfolios(base);if($('teamnew'))$('teamnew').onclick=()=>crmTeamForm(base);if($('teamscope'))$('teamscope').onclick=()=>crmScopePolicy(base);
 $('teamprev').disabled=offset===0;$('teamnext').disabled=offset+100>=d.count;
 $('teamprev').onclick=()=>crmTeamsList(base,Math.max(0,offset-100));$('teamnext').onclick=()=>crmTeamsList(base,offset+100);
 $('fields').querySelectorAll('[data-team]').forEach(b=>b.onclick=()=>crmTeamDetail(base,Number(b.dataset.team),offset));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmTeamDetail(base,i,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/teams/'+i);if(base!==p()||g!==modalGeneration)return;
 const v=d.team;
 modal(v.code+' · '+v.name,'<p class="notice">'+(v.active?'Activo':'Inactivo')+' · R'+v.revision+'</p>'+
 table(['Campo','Valor'],[['Centro',v.center_id??'General'],['Responsable','Usuario #'+v.leader_id],['Miembros disponibles',v.eligible_members.length+' / '+v.members.length]])+
 table(['Usuario','Función','Permisos comerciales vigentes'],v.members.map(id=>['#'+id,id===v.leader_id?'Responsable':'Comercial',v.eligible_members.includes(id)?'Sí':'No']))+
 (crmTeamAdmin()?'<button type="button" class="mini" id="teamedit">Editar equipo</button>':'')+
 '<h3>Historial de composición</h3>'+table(['Rev.','Nombre','Responsable','Miembros','Estado','Motivo'],d.history.map(x=>[x.revision,esc(x.name),x.leader_id,esc(x.members.join(', ')),x.active?'Activo':'Inactivo',esc(x.reason)]))+
 '<button type="button" class="mini" id="teamback">Volver a equipos</button>',null);
 $('save').classList.add('hidden');if($('teamedit'))$('teamedit').onclick=()=>crmTeamForm(base,v);$('teamback').onclick=()=>crmTeamsList(base,offset);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmTeamForm(base,v=null){
 if(!crmTeamAdmin()||base!==p())return;
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/teams/options');if(base!==p()||g!==modalGeneration)return;
 const users=[...d.users,...(v?.members||[]).filter(id=>!d.users.some(u=>u.id===id)).map(id=>({id,email:'Usuario #'+id+' (no disponible)'}))];
 const centers=[['none','General · sin centro'],...d.centers.map(x=>[x.id,x.code+' · '+x.name])];
 if(v?.center_id!=null&&!d.centers.some(x=>x.id===v.center_id))centers.push([v.center_id,'Centro #'+v.center_id+' (no disponible)']);
 modal(v?'Editar equipo':'Nuevo equipo',(v?'':field('code','Código','text',true,'maxlength="30" pattern="[A-Za-z0-9_\\-]+"'))+
 field('name','Nombre','text',true,'maxlength="150"')+select('center_id','Centro de trabajo',centers)+
 select('leader_id','Responsable',[['none','Seleccionar'],...users.map(u=>[u.id,u.email])])+
 '<fieldset class="crm-team-roster"><legend>Miembros del equipo (incluido responsable)</legend>'+users.map(u=>'<label class="crm-check"><input type="checkbox" data-team-user="'+u.id+'">'+esc(u.email)+'</label>').join('')+'</fieldset>'+
 (v?select('active','Estado',[['true','Activo'],['false','Inactivo']]):'')+field('reason','Motivo','text',true,'maxlength="500"')+
 '<p class="notice">Para desactivar un equipo conserva su composición. No se asignarán oportunidades a equipos o comerciales sin permisos vigentes.</p>',f=>{
 const members=[...$('fields').querySelectorAll('[data-team-user]:checked')].map(e=>Number(e.dataset.teamUser));
 if(f.leader_id==='none'||!members.includes(Number(f.leader_id)))throw Error('Selecciona un responsable incluido entre los miembros');
 const x={name:f.name,center_id:f.center_id==='none'?null:Number(f.center_id),leader_id:Number(f.leader_id),members,active:v?f.active==='true':true,reason:f.reason};
 return api(base+'/crm/teams'+(v?'/'+v.id:''),v?'PUT':'POST',v?{...x,revision:v.revision}:{...x,code:f.code})
 });
 prefill({name:v?.name||'',center_id:v?.center_id??'none',leader_id:v?.leader_id??'none',active:String(v?.active??true)});
 $('fields').querySelectorAll('[data-team-user]').forEach(e=>{e.checked=!!v?.members.includes(Number(e.dataset.teamUser))});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmAssignmentDetail(base,v){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/opportunities/'+v.id+'/assignment');if(base!==p()||g!==modalGeneration)return;
 const a=d.assignment;
 modal('Responsabilidad · '+v.title,'<p class="notice">Asignación organizativa: no restringe la visibilidad de las oportunidades ni modifica permisos.</p>'+
 table(['Campo','Valor'],[['Equipo',a.team_id??'Sin asignar'],['Comercial',a.owner_id??'Sin asignar'],['Situación',a.team_id==null?'Sin asignar':a.effective?'Vigente':'Requiere revisión']])+
 (crmTeamAdmin()&&oppOpen(v)?'<button type="button" class="mini" id="assignedit">Cambiar asignación</button>':'')+
 '<h3>Historial</h3>'+table(['Rev.','Equipo','Comercial','Motivo','Fecha'],d.history.map(x=>[x.revision,x.team_id??'—',x.owner_id??'—',esc(x.reason),esc(x.created)]))+
 '<button type="button" class="mini" id="assignback">Volver a oportunidad</button>',null);
 $('save').classList.add('hidden');if($('assignedit'))$('assignedit').onclick=()=>crmAssignmentForm(base,v,a);$('assignback').onclick=()=>opportunityDetail(base,v.id);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmAssignmentForm(base,v,a){
 if(!crmTeamAdmin()||base!==p()||!oppOpen(v))return;
 const g=++modalGeneration;try{
 const [first,opts]=await Promise.all([api(base+'/crm/teams'),api(base+'/crm/teams/options')]);if(base!==p()||g!==modalGeneration)return;
 const all=[...first.items];
 for(let off=100;off<first.count;off+=100){const page=await api(base+'/crm/teams?offset='+off);if(base!==p()||g!==modalGeneration)return;all.push(...page.items)}
 const teams=all.filter(t=>t.active&&t.eligible_members.includes(t.leader_id));
 const names=new Map(opts.users.map(u=>[u.id,u.email]));
 modal('Asignar oportunidad · '+v.title,select('team_id','Equipo',[['none','Sin asignar'],...teams.map(t=>[t.id,t.code+' · '+t.name])])+
 select('owner_id','Comercial',[['none','Sin asignar']])+field('reason','Motivo','text',true,'maxlength="500"')+
 '<p class="notice">Los permisos vigentes se vuelven a verificar al guardar.</p>',f=>{
 const team_id=f.team_id==='none'?null:Number(f.team_id),owner_id=f.owner_id==='none'?null:Number(f.owner_id);
 if((team_id===null)!==(owner_id===null))throw Error('Selecciona equipo y comercial, o desasigna ambos');
 return api(base+'/crm/opportunities/'+v.id+'/assignment','PUT',{team_id,owner_id,revision:a.revision,reason:f.reason});
 });
 function fillOwners(){const t=teams.find(t=>t.id===Number($('f_team_id').value));$('f_owner_id').replaceChildren(new Option('Sin asignar','none'));for(const id of t?.eligible_members||[])$('f_owner_id').append(new Option(names.get(id)||'Usuario #'+id,String(id)))}
 if(teams.some(t=>t.id===a.team_id))$('f_team_id').value=String(a.team_id);
 fillOwners();if([...$('f_owner_id').options].some(o=>o.value===String(a.owner_id)))$('f_owner_id').value=String(a.owner_id);
 $('f_team_id').onchange=fillOwners;
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

async function crmWorkload(base,filters={scope:'effective'},offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/teams/workload?'+new URLSearchParams({...filters,offset}));if(base!==p()||g!==modalGeneration)return;
 const cards=[['Oportunidades abiertas',d.count],['Orígenes distintos',d.origin_count],['Importe estimado',eur(d.amount_cents)],['Valor ponderado',eur(d.weighted_cents)],['Actividades pendientes',d.pending_count],['Actividades vencidas',d.overdue_count]];
 modal('Cartera y actividad comercial','<p class="notice">'+esc(d.note)+'</p><div class="cards">'+cards.map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 '<div class="crm-filter card">'+select('workteam','Equipo',[['all','Todos'],...d.teams.map(t=>[t.id,t.name+(t.active?'':' (inactivo)')])])+select('workowner','Comercial',[['all','Todos'],...d.owners.map(u=>[u.id,u.email])])+select('workscope','Asignación',[['effective','Vigente'],['review','Sin asignar o requiere revisión'],['all','Todas']])+
 '<button type="button" class="mini" id="workfilter">Aplicar filtros</button></div>'+
 '<h3>Oportunidades abiertas</h3>'+table(['Oportunidad','Equipo','Responsable','Asignación','Importe estimado','Cierre previsto','Ficha'],d.items.map(v=>[esc(v.title),esc(v.team_name||'—'),esc(v.owner_name||'—'),v.effective?'Vigente':'Revisar',eur(v.amount_cents),esc(v.expected_close),'<button type="button" class="mini" data-workopp="'+v.id+'">Ver oportunidad</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="workprev">Anterior</button><span>'+d.count+' registros</span><button type="button" class="mini" id="worknext">Siguiente</button></div>'+
 '<h3>Actividades pendientes de la cartera</h3><p class="muted">Primeras '+d.activities.length+' de '+d.pending_count+' por fecha.</p>'+table(['Actividad','Fecha','Vencida','Ficha'],d.activities.map(v=>[esc(v.title),esc(v.due_date),v.overdue?'Sí':'No','<button type="button" class="mini" data-workactivity="'+v.id+'">Ver actividad</button>']))+
 '<button type="button" class="mini" id="workback">Volver a equipos</button>',null);
 $('save').classList.add('hidden');prefill({workteam:filters.team_id||'all',workowner:filters.owner_id||'all',workscope:filters.scope||'effective'});
 $('workfilter').onclick=()=>{const t=$('f_workteam').value,u=$('f_workowner').value;crmWorkload(base,{scope:$('f_workscope').value,...(t==='all'?{}:{team_id:t}),...(u==='all'?{}:{owner_id:u})})};
 $('workprev').disabled=offset===0;$('worknext').disabled=offset+100>=d.count;
 $('workprev').onclick=()=>crmWorkload(base,filters,Math.max(0,offset-100));$('worknext').onclick=()=>crmWorkload(base,filters,offset+100);
 $('workback').onclick=()=>crmTeamsList(base);
 $('fields').querySelectorAll('[data-workopp]').forEach(b=>b.onclick=()=>opportunityDetail(base,Number(b.dataset.workopp)));
 $('fields').querySelectorAll('[data-workactivity]').forEach(b=>b.onclick=()=>crmActivityDetail(base,Number(b.dataset.workactivity)));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

async function crmGoals(base,month=crmLocalDay().slice(0,7),offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/teams/goals?'+new URLSearchParams({month,offset}));if(base!==p()||g!==modalGeneration)return;
 const teams=new Map(d.teams.map(t=>[t.id,t.name])),users=new Map(d.users.map(u=>[u.id,u.email]));
 const ratio=(n,t)=>t?(n/t*100).toLocaleString('es-ES',{maximumFractionDigits:1})+' %':'—';
 modal('Objetivos comerciales mensuales','<p class="notice">'+esc(d.note)+'</p>'+
 '<div class="actionbar">'+field('goalmonth','Mes','month',true,'min="1900-01" max="2099-12"')+'<button type="button" class="mini" id="goalfilter">Consultar</button>'+(crmTeamAdmin()?'<button type="button" class="mini" id="goalnew">Nuevo objetivo</button>':'')+'</div>'+
 table(['Equipo','Comercial','Ganadas / objetivo','Cumplimiento','Importe ganado / objetivo','Cumplimiento','Revisión'],d.items.map((v,i)=>[esc(teams.get(v.team_id)||'#'+v.team_id),esc(v.owner_key?(users.get(v.owner_key)||'#'+v.owner_key):'Todo el equipo'),v.actual_count+' / '+v.target_count,ratio(v.actual_count,v.target_count),eur(v.actual_cents)+' / '+eur(v.target_cents),ratio(v.actual_cents,v.target_cents),'<button type="button" class="mini" data-goal-history="'+i+'">R'+v.revision+' · Historial</button>'+(crmTeamAdmin()?' <button type="button" class="mini" data-goal="'+i+'">Editar</button>':'')]))+
 '<div class="actionbar"><button type="button" class="mini" id="goalprev">Anterior</button><span>'+d.count+' objetivos</span><button type="button" class="mini" id="goalnext">Siguiente</button></div><button type="button" class="mini" id="goalback">Volver a equipos</button>',null);
 $('save').classList.add('hidden');prefill({goalmonth:month});
 $('goalfilter').onclick=()=>{const f=$('f_goalmonth');if(f.reportValidity())crmGoals(base,f.value)};
 if($('goalnew'))$('goalnew').onclick=()=>crmGoalForm(base,d);
 $('goalprev').disabled=offset===0;$('goalnext').disabled=offset+100>=d.count;
 $('goalprev').onclick=()=>crmGoals(base,month,Math.max(0,offset-100));$('goalnext').onclick=()=>crmGoals(base,month,offset+100);
 $('goalback').onclick=()=>crmTeamsList(base);
 $('fields').querySelectorAll('[data-goal]').forEach(b=>b.onclick=()=>crmGoalForm(base,d,d.items[Number(b.dataset.goal)]));$('fields').querySelectorAll('[data-goal-history]').forEach(b=>b.onclick=()=>crmGoalHistory(base,d.items[Number(b.dataset.goalHistory)],offset));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
function crmGoalForm(base,d,v=null){
 if(!crmTeamAdmin()||base!==p())return;
 const teams=d.teams.filter(t=>t.active&&t.eligible_members.includes(t.leader_id)),names=new Map(d.users.map(u=>[u.id,u.email]));
 modal(v?'Modificar objetivo':'Nuevo objetivo','<p class="notice">Periodo '+esc(d.month)+'. Importes estimados de oportunidades ganadas, no facturación real. Para modificar un objetivo existente utiliza su fila.</p>'+
 (v?'<p>'+esc(d.teams.find(t=>t.id===v.team_id)?.name||'#'+v.team_id)+' · '+esc(v.owner_key?(names.get(v.owner_key)||'#'+v.owner_key):'Todo el equipo')+'</p>':select('team_id','Equipo',[['none','Seleccionar'],...teams.map(t=>[t.id,t.name])])+select('owner_key','Comercial',[[0,'Todo el equipo']]))+
 field('target_count','Número de oportunidades ganadas','number',true,'min="0" max="10000" step="1"')+field('target_amount','Importe objetivo sin impuestos (€)','number',true,'min="0" max="1000000000000" step="0.01"')+field('reason','Motivo','text',true,'maxlength="500"'),f=>{
 const team_id=v?v.team_id:Number(f.team_id),owner_key=v?v.owner_key:Number(f.owner_key),target_count=Number(f.target_count),target_cents=Math.round(Number(f.target_amount)*100);
 if(!Number.isSafeInteger(team_id)||!Number.isSafeInteger(target_cents)||!Number.isSafeInteger(target_count)||!Number.isSafeInteger(owner_key)||(!target_count&&!target_cents))throw Error('Indica un objetivo válido');
 return api(base+'/crm/teams/goals','PUT',{month:d.month,team_id,owner_key,revision:v?.revision||0,target_count,target_cents,reason:f.reason});
 });
 prefill({target_count:v?.target_count||0,target_amount:v?v.target_cents/100:0});
 if(!v){$('f_team_id').onchange=()=>{const t=teams.find(t=>t.id===Number($('f_team_id').value));$('f_owner_key').replaceChildren(new Option('Todo el equipo','0'));for(const id of t?.eligible_members||[])$('f_owner_key').append(new Option(names.get(id)||'Usuario #'+id,String(id)))}}
}

async function crmGoalHistory(base,v,offset){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/teams/goals/history?'+new URLSearchParams({month:v.month,team_id:v.team_id,owner_key:v.owner_key}));if(base!==p()||g!==modalGeneration)return;
 modal('Historial del objetivo · '+v.month,table(['Rev.','Oportunidades','Importe','Motivo','Fecha'],d.history.map(x=>[x.revision,x.target_count,eur(x.target_cents),esc(x.reason),esc(x.created)]))+'<button type="button" class="mini" id="goalhistback">Volver a objetivos</button>',null);
 $('save').classList.add('hidden');$('goalhistback').onclick=()=>crmGoals(base,v.month,offset);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

const crmPortfolioStatus={effective:'Vigente',review:'Requiere revisión',unassigned:'Sin asignar'};
async function crmCustomerPortfolios(base,filters={},offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/customer-portfolios?'+new URLSearchParams({...filters,offset}));if(base!==p()||g!==modalGeneration)return;
 modal('Cartera directa de clientes','<p class="notice">'+esc(d.note)+'</p><div class="cards">'+Object.entries(d.counts).map(([k,v])=>'<div class="card kpi"><span>'+esc(crmPortfolioStatus[k])+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 '<div class="crm-filter card">'+field('portfolioq','Buscar cliente','text',false,'maxlength="150"')+
 select('portfolioteam','Equipo',[['all','Todos'],...d.teams.map(t=>[t.id,t.name+(t.active?'':' (inactivo)')])])+select('portfolioowner','Comercial',[['all','Todos'],...d.owners.map(u=>[u.id,u.email])])+select('portfolioscope','Asignación',[['all','Todas'],...Object.entries(crmPortfolioStatus)])+
 '<button type="button" class="mini" id="portfoliofilter">Aplicar filtros</button></div>'+
 table(['Cliente','Estado cliente','Equipo','Comercial','Asignación','Ficha'],d.items.map(v=>[esc(v.name),v.active?'Activo':'Inactivo',esc(v.team_name||'—'),esc(v.owner_name||(v.owner_id?'#'+v.owner_id:'—')),esc(crmPortfolioStatus[v.status]),'<button type="button" class="mini" data-portfolio-client="'+v.id+'">Ver cartera</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="portfolioprev">Anterior</button><span>'+d.count+' clientes</span><button type="button" class="mini" id="portfolionext">Siguiente</button></div><button type="button" class="mini" id="portfolioback">Volver a equipos</button>',null);
 $('save').classList.add('hidden');prefill({portfolioq:filters.q||'',portfolioteam:filters.team_id||'all',portfolioowner:filters.owner_id||'all',portfolioscope:filters.scope||'all'});
 $('portfoliofilter').onclick=()=>{const t=$('f_portfolioteam').value,o=$('f_portfolioowner').value;crmCustomerPortfolios(base,{q:$('f_portfolioq').value,scope:$('f_portfolioscope').value,...(t==='all'?{}:{team_id:t}),...(o==='all'?{}:{owner_id:o})})};
 $('portfolioprev').disabled=offset===0;$('portfolionext').disabled=offset+d.page_size>=d.count;
 $('portfolioprev').onclick=()=>crmCustomerPortfolios(base,filters,Math.max(0,offset-d.page_size));$('portfolionext').onclick=()=>crmCustomerPortfolios(base,filters,offset+d.page_size);
 $('portfolioback').onclick=()=>crmTeamsList(base);
 $('fields').querySelectorAll('[data-portfolio-client]').forEach(b=>b.onclick=()=>crmCustomerPortfolioDetail(base,Number(b.dataset.portfolioClient),d,filters,offset));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmCustomerPortfolioDetail(base,i,options,filters,offset){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/customer-portfolios/'+i);if(base!==p()||g!==modalGeneration)return;
 const a=d.assignment,t=options.teams.find(x=>x.id===a.team_id),u=options.owners.find(x=>x.id===a.owner_id);
 modal('Cartera · '+d.customer.name,'<p class="notice">'+esc(crmPortfolioStatus[a.status])+' · '+(d.customer.active?'Cliente activo':'Cliente inactivo')+'</p>'+
 table(['Campo','Valor'],[['Equipo',esc(t?.name||'Sin asignar')],['Comercial',esc(u?.email||(a.owner_id?'#'+a.owner_id:'Sin asignar'))],['Revisión',a.revision]])+
 (crmTeamAdmin()&&(d.customer.active||a.team_id!==null)?'<button type="button" class="mini" id="portfolioedit">Cambiar asignación</button>':'')+
 '<h3>Historial de cartera</h3>'+table(['Rev.','Equipo','Comercial','Motivo','Fecha'],d.history.map(x=>[x.revision,x.team_id??'—',x.owner_id??'—',esc(x.reason),esc(x.created)]))+
 '<button type="button" class="mini" id="portfoliodetailback">Volver a cartera</button>',null);
 $('save').classList.add('hidden');if($('portfolioedit'))$('portfolioedit').onclick=()=>crmCustomerPortfolioForm(base,d,options);
 $('portfoliodetailback').onclick=()=>crmCustomerPortfolios(base,filters,offset);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
function crmCustomerPortfolioForm(base,d,options){
 if(!crmTeamAdmin()||base!==p())return;
 const a=d.assignment,teams=d.customer.active?options.teams.filter(t=>t.available):[],names=new Map(options.owners.map(u=>[u.id,u.email]));
 modal('Asignar cliente · '+d.customer.name,select('team_id','Equipo',[['none','Sin asignar'],...teams.map(t=>[t.id,t.name])])+select('owner_id','Comercial',[['none','Sin asignar']])+field('reason','Motivo','text',true,'maxlength="500"')+
 '<p class="notice">No modifica las oportunidades comerciales existentes. El servidor comprueba los permisos y la disponibilidad del equipo.</p>',f=>{
 const team_id=f.team_id==='none'?null:Number(f.team_id),owner_id=f.owner_id==='none'?null:Number(f.owner_id);
 if((team_id===null)!==(owner_id===null))throw Error('Selecciona equipo y comercial o desasigna ambos');
 return api(base+'/crm/customer-portfolios/'+d.customer.id,'PUT',{team_id,owner_id,revision:a.revision,reason:f.reason});
 });
 function fill(){const t=teams.find(t=>t.id===Number($('f_team_id').value));$('f_owner_id').replaceChildren(new Option('Sin asignar','none'));for(const id of t?.eligible_members||[])$('f_owner_id').append(new Option(names.get(id)||'#'+id,String(id)))}
 if(teams.some(t=>t.id===a.team_id))$('f_team_id').value=String(a.team_id);fill();
 if([...$('f_owner_id').options].some(o=>o.value===String(a.owner_id)))$('f_owner_id').value=String(a.owner_id);
 $('f_team_id').onchange=fill;
}

let crmDeskState=null,crmDeskRequest=0,crmScoped=false;
function crmDeskOpen(base){
 if(base!==p()||!access('crm')||!access('clientes'))return;
 close();crmBoardState=null;crmAgendaState=null;
 crmDeskState={base,month:crmLocalDay().slice(0,7),overdue:false,customer_offset:0,opportunity_offset:0,activity_offset:0,goal_offset:0};render();
}
async function crmDeskLoad(base){
 const s=crmDeskState,root=$('crmregister'),token=++crmDeskRequest,view=seq;
 if(!s||s.base!==base||!root)return;
 const valid=()=>token===crmDeskRequest&&view===seq&&root===$('crmregister')&&base===p()&&active==='CRM'&&crmDeskState===s;
 const update=x=>{crmDeskState={...s,...x};crmDeskLoad(base)};
 try{
 const {base:ignored,...filters}=s;
 const d=await api(base+'/crm/my-workspace?'+new URLSearchParams(filters));if(!valid())return;
 const pager=(k,x)=>'<div class="actionbar"><button class="mini" data-desk-prev="'+k+'" '+(x.offset===0?'disabled':'')+'>Anterior</button><span>'+(x.count?Math.min(x.offset+1,x.count):0)+'–'+Math.min(x.offset+x.page_size,x.count)+' de '+x.count+'</span><button class="mini" data-desk-next="'+k+'" '+(x.offset+x.page_size>=x.count?'disabled':'')+'>Siguiente</button></div>';
 const totals=[['Mis clientes activos',d.customers.count],['Mis oportunidades abiertas',d.opportunities.count],['Importe estimado',eur(d.amount_cents)],['Valor ponderado',eur(d.weighted_cents)],['Actividades pendientes',d.pending_count],['Actividades vencidas',d.overdue_count]];
 const ratio=(n,t)=>t?(n/t*100).toLocaleString('es-ES',{maximumFractionDigits:1})+' %':'—';
 root.innerHTML='<div class="actionbar"><button class="mini" id="deskprospects">Prospectos</button><button class="mini" id="deskboard">Embudo de ventas</button><button class="mini" id="deskagenda">Agenda general</button><button class="mini" id="deskrefresh">Actualizar</button></div>'+
 '<p class="notice">'+esc(d.note)+'</p><div class="cards">'+totals.map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 '<h2>Mis actividades pendientes</h2><div class="actionbar"><label class="crm-check"><input type="checkbox" id="deskoverdue"> Solo vencidas</label></div>'+
 table(['Fecha y hora','Actividad','Tipo','Equipo','Estado','Ficha'],d.activities.items.map(v=>[esc(v.due_date)+' · '+esc(crmActivitySlot(v)),esc(v.title),esc(crmActivityKinds[v.kind]),esc(v.team_name),v.overdue?'Vencida':'Pendiente','<button class="mini" data-desk-activity="'+v.id+'">Ver actividad</button>']))+pager('activity',d.activities)+
 '<h2>Mis oportunidades abiertas</h2>'+table(['Oportunidad','Equipo','Etapa','Importe estimado','Cierre previsto','Ficha'],d.opportunities.items.map(v=>[esc(v.title),esc(v.team_name),esc(opportunityStages[v.stage]),eur(v.amount_cents),esc(v.expected_close),'<button class="mini" data-desk-opp="'+v.id+'">Ver oportunidad</button>']))+pager('opportunity',d.opportunities)+
 '<h2>Mi cartera directa</h2>'+table(['Cliente','Equipo'],d.customers.items.map(v=>[esc(v.name),esc(v.team_name)]))+pager('customer',d.customers)+
 '<h2>Mis objetivos individuales</h2><div class="actionbar">'+field('deskmonth','Mes','month',true,'min="1900-01" max="2099-12"')+'<button class="mini" id="deskgoalfilter">Consultar</button></div>'+
 table(['Equipo','Ganadas / objetivo','Cumplimiento','Importe ganado / objetivo','Cumplimiento'],d.goals.items.map(v=>[esc(v.team_name),v.actual_count+' / '+v.target_count,ratio(v.actual_count,v.target_count),eur(v.actual_cents)+' / '+eur(v.target_cents),ratio(v.actual_cents,v.target_cents)]))+pager('goal',d.goals);
 $('deskoverdue').checked=s.overdue;prefill({deskmonth:d.month});
 $('deskprospects').hidden=crmScoped;$('deskprospects').onclick=()=>{crmDeskState=null;render()};
 $('deskboard').onclick=()=>{crmDeskState=null;crmBoardState={base,filters:{}};render()};
 $('deskagenda').onclick=()=>{crmDeskState=null;crmAgendaOpen(base)};
 $('deskrefresh').onclick=()=>crmDeskLoad(base);
 $('deskoverdue').onchange=()=>update({overdue:$('deskoverdue').checked,activity_offset:0});
 $('deskgoalfilter').onclick=()=>{const f=$('f_deskmonth');if(f.reportValidity())update({month:f.value,goal_offset:0})};
 for(const [k,v] of Object.entries({activity:d.activities,opportunity:d.opportunities,customer:d.customers,goal:d.goals})){
 root.querySelector('[data-desk-prev="'+k+'"]').onclick=()=>update({[k+'_offset']:Math.max(0,v.offset-v.page_size)});
 root.querySelector('[data-desk-next="'+k+'"]').onclick=()=>update({[k+'_offset']:v.offset+v.page_size});
 }
 root.querySelectorAll('[data-desk-activity]').forEach(b=>b.onclick=()=>crmActivityDetail(base,Number(b.dataset.deskActivity)));
 root.querySelectorAll('[data-desk-opp]').forEach(b=>b.onclick=()=>opportunityDetail(base,Number(b.dataset.deskOpp)));
 }catch(e){if(valid()){root.textContent=e.message;toast(e.message)}}
}

async function crmScopePolicy(base){
 if(!crmTeamAdmin()||base!==p())return;
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/scope-policy');if(base!==p()||g!==modalGeneration)return;
 modal('Política de acceso CRM','<p class="notice">Modo empresa: los permisos generales del CRM determinan el acceso. Modo asignado: comerciales ven sus oportunidades vigentes; responsables ven las de sus equipos. Administración conserva las operaciones globales. La creación de oportunidades y la gestión de prospectos y carteras globales quedan reservadas a administración. El directorio de clientes de otros módulos no cambia.</p>'+
 select('mode','Visibilidad',[['company','Empresa (permisos generales)'],['assigned','Asignaciones vigentes']])+field('reason','Motivo del cambio','text',true,'maxlength="500"'),f=>api(base+'/crm/scope-policy','PUT',{mode:f.mode,revision:d.revision,reason:f.reason}));
 prefill({mode:d.mode});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

function crmActivitySlot(v){return v.start_time?v.start_time+'–'+v.end_time+' · '+(v.time_zone==='Atlantic/Canary'?'Canarias':'Península'):'Sin hora'}

const crmCampaignStates={borrador:'Borrador',planificada:'Planificada',activa:'Activa',pausada:'Pausada',finalizada:'Finalizada',cancelada:'Cancelada'};
const crmCampaignChannels={email:'Correo',telefono:'Teléfono',presencial:'Presencial',digital:'Digital',mixta:'Mixta',otra:'Otra'};
const crmCampaignTransitions={borrador:['borrador','planificada','cancelada'],planificada:['planificada','borrador','activa','cancelada'],activa:['activa','pausada','finalizada','cancelada'],pausada:['pausada','activa','finalizada','cancelada']};
async function crmCampaignList(base,filters={},offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns?'+new URLSearchParams({...filters,offset}));if(base!==p()||g!==modalGeneration)return;
 modal('Marketing · Campañas comerciales','<p class="notice">'+esc(d.note)+'</p><div class="cards">'+Object.entries(d.counts).map(([k,v])=>'<div class="card kpi"><span>'+esc(crmCampaignStates[k])+'</span><strong>'+v+'</strong></div>').join('')+'<div class="card kpi"><span>Presupuesto de la selección</span><strong>'+esc(eur(d.budget_cents))+'</strong></div></div>'+
 '<div class="crm-filter card">'+field('campaignq','Buscar por nombre o código','text',false,'maxlength="150"')+select('campaignstate','Estado',[['all','Todos'],...Object.entries(crmCampaignStates)])+'<button type="button" class="mini" id="campaignfilter">Buscar</button></div>'+
 '<button type="button" class="mini" id="segmentsopen">Segmentos comerciales</button>'+ (crmTeamAdmin()?'<button type="button" class="mini" id="campaignnew">Nueva campaña</button>':'')+
 table(['Código','Campaña','Canal','Periodo','Presupuesto','Estado','Ficha'],d.items.map(v=>[esc(v.code),esc(v.name),esc(crmCampaignChannels[v.channel]),esc(v.start_date)+' – '+esc(v.end_date),eur(v.budget_cents),esc(crmCampaignStates[v.state]),'<button type="button" class="mini" data-campaign="'+v.id+'">Ver campaña</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="campaignprev">Anterior</button><span>'+d.count+' campañas</span><button type="button" class="mini" id="campaignnext">Siguiente</button></div>',null);
 $('save').classList.add('hidden');prefill({campaignq:filters.q||'',campaignstate:filters.state||'all'});
 $('campaignfilter').onclick=()=>{const state=$('f_campaignstate').value;crmCampaignList(base,{q:$('f_campaignq').value,...(state==='all'?{}:{state})})};
 $('segmentsopen').onclick=()=>crmSegmentsList(base);if($('campaignnew'))$('campaignnew').onclick=()=>crmCampaignForm(base);
 $('campaignprev').disabled=offset===0;$('campaignnext').disabled=offset+d.page_size>=d.count;
 $('campaignprev').onclick=()=>crmCampaignList(base,filters,Math.max(0,offset-d.page_size));$('campaignnext').onclick=()=>crmCampaignList(base,filters,offset+d.page_size);
 $('fields').querySelectorAll('[data-campaign]').forEach(b=>b.onclick=()=>crmCampaignDetail(base,Number(b.dataset.campaign),filters,offset));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmCampaignDetail(base,i,filters={},offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/'+i);if(base!==p()||g!==modalGeneration)return;
 const v=d.campaign;
 modal(v.code+' · '+v.name,'<p class="notice">'+esc(crmCampaignStates[v.state])+' · Revisión '+v.revision+' · No se realizan envíos automáticos.</p>'+
 table(['Campo','Valor'],[['Objetivo',esc(v.objective)],['Canal',esc(crmCampaignChannels[v.channel])],['Inicio',esc(v.start_date)],['Fin',esc(v.end_date)],['Presupuesto previsto',eur(v.budget_cents)],['Centro',v.center_id??'General'],['Responsable',v.owner_id??'Sin asignar']])+
 (crmTeamAdmin()&&crmCampaignTransitions[v.state]?'<button type="button" class="mini" id="campaignedit">Editar campaña</button>':'')+
 '<button type="button" class="mini" id="campaignrecipients">Destinatarios</button> <button type="button" class="mini" id="campaignactions">Acciones y respuestas</button> <button type="button" class="mini" id="campaigncosts">Control económico</button> <button type="button" class="mini" id="campaignattribution">Conversiones</button>'+ '<h3>Historial de planificación</h3>'+table(['Rev.','Estado','Presupuesto','Motivo','Fecha'],d.history.map(x=>[x.revision,esc(crmCampaignStates[x.state]),eur(x.budget_cents),esc(x.reason),esc(x.created)]))+
 '<button type="button" class="mini" id="campaignback">Volver a campañas</button>',null);
 $('save').classList.add('hidden');if($('campaignedit'))$('campaignedit').onclick=()=>crmCampaignForm(base,v);
 $('campaignback').onclick=()=>crmCampaignList(base,filters,offset);$('campaignrecipients').onclick=()=>crmRecipientList(base,v);$('campaignactions').onclick=()=>crmCampaignActions(base,v);$('campaigncosts').onclick=()=>crmCampaignCosts(base,v);$('campaignattribution').onclick=()=>crmCampaignAttribution(base,v);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmCampaignForm(base,v=null){
 if(!crmTeamAdmin()||base!==p())return;
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/options');if(base!==p()||g!==modalGeneration)return;
 const centers=[[0,'General'],...d.centers.map(c=>[c.id,c.code+' · '+c.name])],owners=[[0,'Sin asignar'],...d.users.map(u=>[u.id,u.email])];
 if(v?.center_id&&!centers.some(x=>x[0]===v.center_id))centers.push([v.center_id,'Centro #'+v.center_id+' (revisar)']);
 if(v?.owner_id&&!owners.some(x=>x[0]===v.owner_id))owners.push([v.owner_id,'Usuario #'+v.owner_id+' (revisar)']);
 modal(v?'Editar campaña':'Nueva campaña','<p class="notice">Planificación manual; no se envían mensajes. Para finalizar o cancelar conserva la planificación anterior.</p>'+
 (v?'<p>Código: '+esc(v.code)+'</p>':field('code','Código','text',true,'maxlength="30"'))+
 field('name','Nombre','text',true,'maxlength="150"')+'<div class="field"><label for="f_objective">Objetivo comercial</label><textarea id="f_objective" name="objective" maxlength="2000" required></textarea></div>'+
 select('channel','Canal',Object.entries(crmCampaignChannels))+field('start_date','Inicio','date',true)+field('end_date','Fin','date',true)+field('budget','Presupuesto previsto (€)','number',true,'min="0" max="10000000000" step="0.01"')+
 select('center_id','Centro de trabajo',centers)+select('owner_id','Responsable',owners)+select('state','Estado',(v?crmCampaignTransitions[v.state]:['borrador']).map(k=>[k,crmCampaignStates[k]]))+field('reason','Motivo','text',true,'maxlength="500"'),f=>{
 const budget_cents=Math.round(Number(f.budget)*100);
 if(!Number.isSafeInteger(budget_cents)||budget_cents<0)throw Error('Presupuesto inválido');
 const x={name:f.name,objective:f.objective,channel:f.channel,start_date:f.start_date,end_date:f.end_date,budget_cents,center_id:Number(f.center_id)||null,owner_id:Number(f.owner_id)||null,state:f.state,reason:f.reason};
 return api(base+'/crm/campaigns'+(v?'/'+v.id:''),v?'PUT':'POST',v?{...x,revision:v.revision}:{...x,code:f.code});
 });
 prefill({name:v?.name||'',objective:v?.objective||'',channel:v?.channel||'mixta',start_date:v?.start_date||crmLocalDay(),end_date:v?.end_date||crmLocalDay(),budget:v?v.budget_cents/100:0,center_id:v?.center_id||0,owner_id:v?.owner_id||0,state:v?.state||'borrador'});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

const crmSegmentAudience={clientes:'Clientes activos',prospectos:'Prospectos abiertos',ambos:'Clientes y prospectos'};
const crmSegmentMethods={any:'Cualquiera',email:'Con correo',phone:'Con teléfono',both:'Con ambos'};
const crmSegmentDefaults={audience:'ambos',q:'',city:'',province:'',country:'',source:'',prospect_state:'all',contact_method:'any',exclude_blocked:true};
async function crmSegmentsList(base,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/segments?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Segmentación comercial','<p class="notice">Los segmentos se recalculan al consultar. No son listas autorizadas de envío.</p><div class="actionbar"><button type="button" class="mini" id="segmentpreview">Previsualizar criterios</button>'+(crmTeamAdmin()?'<button type="button" class="mini" id="segmentnew">Nuevo segmento</button>':'')+'<button type="button" class="mini" id="segmentsback">Campañas</button></div>'+
 table(['Código','Segmento','Destinatarios','Contacto','Estado','Ficha'],d.items.map(v=>[esc(v.code),esc(v.name),esc(crmSegmentAudience[v.criteria.audience]),esc(crmSegmentMethods[v.criteria.contact_method]),v.active?'Activo':'Inactivo','<button type="button" class="mini" data-segment="'+v.id+'">Ver segmento</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="segmentprev">Anterior</button><span>'+d.count+' segmentos</span><button type="button" class="mini" id="segmentnext">Siguiente</button></div>',null);
 $('save').classList.add('hidden');$('segmentsback').onclick=()=>crmCampaignList(base);
 $('segmentpreview').onclick=()=>crmSegmentForm(base,null,true);if($('segmentnew'))$('segmentnew').onclick=()=>crmSegmentForm(base);
 $('segmentprev').disabled=offset===0;$('segmentnext').disabled=offset+d.page_size>=d.count;
 $('segmentprev').onclick=()=>crmSegmentsList(base,Math.max(0,offset-d.page_size));$('segmentnext').onclick=()=>crmSegmentsList(base,offset+d.page_size);
 $('fields').querySelectorAll('[data-segment]').forEach(b=>b.onclick=()=>crmSegmentDetail(base,Number(b.dataset.segment),offset));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
function crmSegmentFields(){
 return select('audience','Tipo de destinatario',Object.entries(crmSegmentAudience))+field('q','Nombre o correo contiene','text',false,'maxlength="150"')+
 field('city','Municipio (solo clientes)','text',false,'maxlength="150"')+field('province','Provincia (solo clientes)','text',false,'maxlength="150"')+field('country','País (solo clientes)','text',false,'maxlength="150"')+
 field('source','Origen (solo prospectos)','text',false,'maxlength="150"')+select('prospect_state','Estado del prospecto',[['all','Cualquiera'],['nuevo','Nuevo'],['cualificado','Cualificado']])+
 select('contact_method','Datos de contacto',Object.entries(crmSegmentMethods))+select('exclude_blocked','Prospectos marcados no contactar',[['true','Excluir'],['false','Mostrar bloqueados (solo revisión)']]);
}
function crmSegmentCriteria(f){return {audience:f.audience,q:f.q||'',city:f.city||'',province:f.province||'',country:f.country||'',source:f.source||'',prospect_state:f.prospect_state||'all',contact_method:f.contact_method,exclude_blocked:f.exclude_blocked==='true'}}
function crmSegmentForm(base,v=null,previewOnly=false,initial=null){
 if(base!==p()||(!previewOnly&&!crmTeamAdmin()))return;
 modal(previewOnly?'Previsualizar criterios':v?'Editar segmento':'Nuevo segmento',
 '<p class="notice">Todos los criterios se combinan con Y. Los filtros geográficos solo están disponibles para clientes; origen y estado, para prospectos. No se acredita consentimiento.</p>'+
 (previewOnly?'':(v?'<p>Código: '+esc(v.code)+'</p>':field('code','Código','text',true,'maxlength="30"'))+field('name','Nombre','text',true,'maxlength="150"'))+
 crmSegmentFields()+(previewOnly?'':select('active','Estado',[['true','Activo'],['false','Inactivo']])+field('reason','Motivo','text',true,'maxlength="500"')),
 async f=>{
 const x=crmSegmentCriteria(f);
 if(previewOnly){return}
 const d={name:f.name,criteria:x,active:f.active==='true',reason:f.reason};
 return api(base+'/crm/segments'+(v?'/'+v.id:''),v?'PUT':'POST',v?{...d,revision:v.revision}:{...d,code:f.code});
 });
 prefill({...crmSegmentDefaults,...(initial||v?.criteria||{}),exclude_blocked:String((initial||v?.criteria||crmSegmentDefaults).exclude_blocked),name:v?.name||'',active:String(v?v.active:true)});
 const sync=()=>{const a=$('f_audience').value;for(const k of ['city','province','country']){const el=$('f_'+k);el.disabled=a!=='clientes';if(el.disabled)el.value=''}for(const k of ['source','prospect_state']){const el=$('f_'+k);el.disabled=a!=='prospectos';if(el.disabled)el.value=k==='source'?'':'all'}};
 $('f_audience').onchange=sync;
 if(previewOnly){$('save').classList.add('hidden');const b=document.createElement('button');b.type='button';b.className='mini';b.textContent='Consultar candidatos';b.onclick=()=>{const f={};for(const k of Object.keys(crmSegmentDefaults))f[k]=$('f_'+k).value;crmSegmentPreview(base,crmSegmentCriteria(f))};$('fields').append(b)}
 // Disabled form controls may be omitted by generic modal serialization; preserve defaults.
 sync();
}
async function crmSegmentDetail(base,i,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/segments/'+i);if(base!==p()||g!==modalGeneration)return;const v=d.segment,c=v.criteria;
 modal(v.code+' · '+v.name,'<p class="notice">'+(v.active?'Activo':'Inactivo')+' · R'+v.revision+'</p>'+
 table(['Criterio','Valor'],[['Destinatarios',esc(crmSegmentAudience[c.audience])],['Nombre/correo',esc(c.q||'—')],['Municipio',esc(c.city||'—')],['Provincia',esc(c.province||'—')],['País',esc(c.country||'—')],['Origen',esc(c.source||'—')],['Estado prospecto',esc(c.prospect_state)],['Datos contacto',esc(crmSegmentMethods[c.contact_method])],['Excluir no contactar',c.exclude_blocked?'Sí':'No']])+
 '<div class="actionbar"><button type="button" class="mini" id="segmentview">Previsualizar candidatos</button>'+(crmTeamAdmin()?'<button type="button" class="mini" id="segmentedit">Editar</button>':'')+'<button type="button" class="mini" id="segmentback">Volver</button></div>'+
 '<h3>Historial</h3>'+table(['Rev.','Nombre','Estado','Motivo','Registro'],d.history.map(e=>[e.revision,esc(e.name),e.active?'Activo':'Inactivo',esc(e.reason),esc(e.created)])),null);
 $('save').classList.add('hidden');$('segmentview').onclick=()=>crmSegmentPreview(base,c,0,i);if($('segmentedit'))$('segmentedit').onclick=()=>crmSegmentForm(base,v);$('segmentback').onclick=()=>crmSegmentsList(base,offset);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmSegmentPreview(base,c,offset=0,id=null){
 const g=++modalGeneration;try{
 const d=id?await api(base+'/crm/segments/'+id+'/preview?offset='+offset):await api(base+'/crm/segments/preview?offset='+offset,'POST',c);if(base!==p()||g!==modalGeneration)return;
 modal('Candidatos del segmento','<p class="notice">'+esc(d.note)+'</p><div class="cards"><div class="card kpi"><span>Clientes</span><strong>'+d.counts.cliente+'</strong></div><div class="card kpi"><span>Prospectos</span><strong>'+d.counts.prospecto+'</strong></div><div class="card kpi"><span>Total</span><strong>'+d.count+'</strong></div></div>'+
 table(['Tipo','Nombre','Correo','Teléfono','Localización / origen','Correo / teléfono'],d.items.map(v=>[v.kind==='cliente'?'Cliente':'Prospecto',esc(v.name),esc(v.email||'—'),esc(v.phone||'—'),esc(v.kind==='cliente'?[v.city,v.province,v.country].filter(Boolean).join(', '):v.source||'—'),esc(crmCommunicationLabel(v.communication_channels.email))+' / '+esc(crmCommunicationLabel(v.communication_channels.phone))+' <button type="button" class="mini" data-communication="'+v.kind+':'+v.id+'">Revisar</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="previewprev">Anterior</button><span>'+d.count+' candidatos</span><button type="button" class="mini" id="previewnext">Siguiente</button><button type="button" class="mini" id="previewback">Volver</button></div>',null);
 $('fields').querySelectorAll('[data-communication]').forEach(b=>b.onclick=()=>{const [kind,i]=b.dataset.communication.split(':');crmCommunicationDetail(base,kind,Number(i),()=>crmSegmentPreview(base,c,offset,id))});
 $('save').classList.add('hidden');$('previewprev').disabled=offset===0;$('previewnext').disabled=offset+d.page_size>=d.count;
 $('previewprev').onclick=()=>crmSegmentPreview(base,c,Math.max(0,offset-d.page_size),id);$('previewnext').onclick=()=>crmSegmentPreview(base,c,offset+d.page_size,id);$('previewback').onclick=()=>id?crmSegmentDetail(base,id):crmSegmentForm(base,null,true,c);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

function crmCommunicationLabel(s){return ({unverified:'No verificada',documented:'Documentada',blocked:'Bloqueada',missing:'Sin dato',inactive:'Inactiva'})[s]||'No verificada'}
async function crmCommunicationDetail(base,kind,i,back){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/communications/'+kind+'/'+i);if(base!==p()||g!==modalGeneration)return;
 modal('Comunicaciones · '+d.recipient.name,'<p class="notice">'+esc(d.note)+'</p>'+
 table(['Canal','Destino actual','Estado efectivo','Revisión','Acción'],Object.entries(d.channels).map(([k,v])=>[k==='email'?'Correo electrónico':'Teléfono',esc(v.current_destination||'—'),esc(crmCommunicationLabel(v.effective_state)),v.revision,crmTeamAdmin()?'<button type="button" class="mini" data-communication-channel="'+k+'">Registrar revisión</button>':'—']))+
 '<h3>Historial de evidencias y bloqueos</h3>'+table(['Canal','Rev.','Estado','Destino','Referencia de evidencia','Motivo','Fecha'],d.history.map(e=>[e.channel==='email'?'Correo':'Teléfono',e.revision,esc(crmCommunicationLabel(e.state)),esc(e.destination||'—'),esc(e.evidence||'—'),esc(e.reason),esc(e.created)]))+
 '<button type="button" class="mini" id="communicationback">Volver a candidatos</button>',null);
 $('save').classList.add('hidden');$('communicationback').onclick=back;
 $('fields').querySelectorAll('[data-communication-channel]').forEach(b=>b.onclick=()=>crmCommunicationForm(base,kind,i,b.dataset.communicationChannel,d.channels[b.dataset.communicationChannel]));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
function crmCommunicationForm(base,kind,i,channel,v){
 if(!crmTeamAdmin()||base!==p())return;
 modal('Registrar revisión · '+(channel==='email'?'Correo':'Teléfono'),'<p class="notice">Destino actual: '+esc(v.current_destination||'Sin dato')+'. Registra únicamente la referencia necesaria a la evidencia, sin copiar documentos personales. Documentar no significa que se autorice automáticamente un envío. Levantar un bloqueo exige evidencia.</p>'+
 select('state','Estado registrado',[['unverified','No verificada'],['documented','Evidencia documentada'],['blocked','Bloqueada']])+
 field('evidence','Referencia de evidencia','text',false,'maxlength="1000"')+field('reason','Motivo de revisión','text',true,'maxlength="500"'),f=>api(base+'/crm/communications/'+kind+'/'+i+'/'+channel,'PUT',{revision:v.revision,state:f.state,evidence:f.evidence||'',reason:f.reason}));
 prefill({state:v.state,evidence:v.evidence||''});
}

const crmRecipientLabels={reviewable:'Pendiente de revisión',eligible:'Con evidencia',duplicate:'Duplicado',excluded:'Excluido',blocked:'Bloqueado',changed:'Destino cambiado',unverified:'No verificado',missing:'Sin dato',inactive:'Inactivo',channel_changed:'Canal incompatible'};
async function crmRecipientList(base,camp,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/'+camp.id+'/recipients?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Destinatarios · '+camp.name,'<p class="notice">'+esc(d.note)+'</p><div class="cards">'+Object.entries(d.counts).map(([k,v])=>'<div class="card kpi"><span>'+esc(crmRecipientLabels[k])+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 (crmTeamAdmin()&&['borrador','planificada'].includes(camp.state)&&['email','telefono','mixta'].includes(camp.channel)?'<button type="button" class="mini" id="recipientimport">Preparar desde segmento</button>':'')+
 table(['Nombre','Canal','Destino registrado','Estado actual','Acción'],d.items.map(v=>[esc(v.name),v.channel==='email'?'Correo':'Teléfono',esc(v.destination),esc(crmRecipientLabels[v.effective_state]),(crmTeamAdmin()&&v.effective_state!=='excluded'?'<button type="button" class="mini" data-recipient-exclude="'+v.id+'">Excluir</button> ':'')+(crmTeamAdmin()&&['activa','pausada','finalizada','cancelada'].includes(camp.state)?'<button type="button" class="mini" data-recipient-action="'+v.id+'">Registrar acción</button> <button type="button" class="mini" data-recipient-attribution="'+v.id+'">Vincular oportunidad</button>':'')]))+
 '<div class="actionbar"><button type="button" class="mini" id="recipientprev">Anterior</button><span>'+d.count+' registros</span><button type="button" class="mini" id="recipientnext">Siguiente</button><button type="button" class="mini" id="recipientback">Campaña</button></div>',null);
 $('save').classList.add('hidden');$('recipientback').onclick=()=>crmCampaignDetail(base,camp.id);
 $('recipientprev').disabled=offset===0;$('recipientnext').disabled=offset+d.page_size>=d.count;
 $('recipientprev').onclick=()=>crmRecipientList(base,camp,Math.max(0,offset-d.page_size));$('recipientnext').onclick=()=>crmRecipientList(base,camp,offset+d.page_size);
 if($('recipientimport'))$('recipientimport').onclick=()=>crmRecipientSelect(base,camp);
 $('fields').querySelectorAll('[data-recipient-attribution]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.id===Number(b.dataset.recipientAttribution));if(v)crmAttributionOptions(base,camp,v)});
 $('fields').querySelectorAll('[data-recipient-action]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.id===Number(b.dataset.recipientAction));if(v)crmCampaignActionForm(base,camp,v)});
 $('fields').querySelectorAll('[data-recipient-exclude]').forEach(b=>b.onclick=()=>modal('Excluir destinatario','<p class="notice">La exclusión conserva el historial y no se deshace mediante otra importación.</p>'+field('reason','Motivo','text',true,'maxlength="500"'),f=>api(base+'/crm/campaigns/'+camp.id+'/recipients/'+b.dataset.recipientExclude+'/exclude','POST',{reason:f.reason})));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmRecipientSelect(base,camp){
 const g=++modalGeneration;try{
 let items=[],offset=0;while(true){const d=await api(base+'/crm/segments?offset='+offset);if(base!==p()||g!==modalGeneration)return;items.push(...d.items.filter(x=>x.active));offset+=d.page_size;if(offset>=d.count)break}
 if(!items.length){toast('No hay segmentos activos');return}
 const channels=[['email','Correo electrónico'],['phone','Teléfono']].filter(x=>camp.channel==='mixta'||(camp.channel==='email'?x[0]==='email':x[0]==='phone'));
 modal('Preparar destinatarios','<p class="notice">Solo se incorporan candidatos con evidencia vigente registrada. Esto no autoriza envíos.</p>'+select('segment','Segmento',items.map(v=>[v.id,v.code+' · '+v.name]))+select('channel','Canal',channels)+'<button type="button" class="mini" id="recipientpreview">Previsualizar selección</button>',null);
 $('save').classList.add('hidden');$('recipientpreview').onclick=()=>{const v=items.find(v=>v.id===Number($('f_segment').value));if(v)crmRecipientPreview(base,camp,{segment_id:v.id,segment_revision:v.revision,campaign_revision:camp.revision,channel:$('f_channel').value})};
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmRecipientPreview(base,camp,selection){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/'+camp.id+'/recipients/preview','POST',selection);if(base!==p()||g!==modalGeneration)return;
 modal('Previsualización de destinatarios','<p class="notice">'+esc(d.note)+'</p><div class="cards">'+Object.entries(d.counts).map(([k,v])=>'<div class="card kpi"><span>'+esc(crmRecipientLabels[k])+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 '<p>Se muestran hasta '+d.page_size+' candidatos de '+d.count+'. Al guardar se vuelve a comprobar la selección completa.</p>'+table(['Nombre','Destino'],d.items.map(v=>[esc(v.name),esc(v.destination)]))+field('reason','Motivo de importación','text',true,'maxlength="500"'),f=>api(base+'/crm/campaigns/'+camp.id+'/recipients/import','POST',{...selection,reason:f.reason}));
 if(!d.count)$('save').classList.add('hidden');
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

const crmActionOutcomes={contactado:'Contacto realizado',sin_respuesta:'Sin respuesta',error:'Error',reunion:'Reunión acordada',interesado:'Interesado',no_interesado:'No interesado',oposicion:'Oposición',otra:'Otra respuesta'};
const crmActionDirections={saliente:'Acción saliente realizada',entrante:'Respuesta recibida'};
async function crmCampaignActions(base,camp,offset=0,direction='all'){
 const g=++modalGeneration;try{
 const query=new URLSearchParams({offset,...(direction==='all'?{}:{direction})});
 const d=await api(base+'/crm/campaigns/'+camp.id+'/actions?'+query);if(base!==p()||g!==modalGeneration)return;
 modal('Acciones y respuestas · '+camp.name,'<p class="notice">'+esc(d.note)+'</p><div class="cards">'+[['Acciones registradas',d.totals.actions],['Filas con acción saliente',d.totals.contacted_rows],['Filas con respuesta',d.totals.responding_rows]].map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 '<div class="cards">'+Object.entries(d.counts).sort().map(([k,v])=>'<div class="card kpi"><span>'+esc(crmActionOutcomes[k])+'</span><strong>'+v+'</strong></div>').join('')+'</div>'+
 '<div class="actionbar">'+select('actiondirection','Tipo',[['all','Todos'],...Object.entries(crmActionDirections)])+'<button type="button" class="mini" id="actionfilter">Filtrar</button><button type="button" class="mini" id="actionrecipients">Destinatarios</button></div>'+
 table(['Fecha','Destinatario','Canal','Tipo','Resultado','Nota'],d.items.map(v=>[esc(v.action_date),esc(v.kind)+' #'+v.recipient_id,v.channel==='email'?'Correo':'Teléfono',esc(crmActionDirections[v.direction]),esc(crmActionOutcomes[v.outcome]),esc(v.note)]))+
 '<div class="actionbar"><button type="button" class="mini" id="actionprev">Anterior</button><span>'+d.count+' registros</span><button type="button" class="mini" id="actionnext">Siguiente</button><button type="button" class="mini" id="actionback">Campaña</button></div>',null);
 $('save').classList.add('hidden');prefill({actiondirection:direction});$('actionfilter').onclick=()=>crmCampaignActions(base,camp,0,$('f_actiondirection').value);
 $('actionrecipients').onclick=()=>crmRecipientList(base,camp);$('actionback').onclick=()=>crmCampaignDetail(base,camp.id);
 $('actionprev').disabled=offset===0;$('actionnext').disabled=offset+d.page_size>=d.count;
 $('actionprev').onclick=()=>crmCampaignActions(base,camp,Math.max(0,offset-d.page_size),direction);$('actionnext').onclick=()=>crmCampaignActions(base,camp,offset+d.page_size,direction);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
function crmCampaignActionForm(base,camp,v){
 if(base!==p()||!crmTeamAdmin())return;
 const allowOutbound=camp.state==='activa'&&v.effective_state==='reviewable';
 const directions=allowOutbound?Object.entries(crmActionDirections):[['entrante',crmActionDirections.entrante]];
 const outcomes={saliente:['contactado','sin_respuesta','error','reunion'],entrante:['interesado','no_interesado','reunion','oposicion','otra']};
 const key=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
 modal('Registrar acción · '+v.name,'<p class="notice">Registro de un hecho ya realizado, no inicia una comunicación. La oposición excluye la fila y registra un bloqueo por canal. No copiar información personal innecesaria.</p>'+
 select('direction','Tipo',directions)+field('date','Fecha de la acción','date',true)+select('outcome','Resultado',outcomes[directions[0][0]].map(k=>[k,crmActionOutcomes[k]]))+
 '<div id="actionreview"><label class="crm-check"><input type="checkbox" id="actionattest"> He revisado la procedencia de la comunicación realizada y su evidencia.</label></div>'+
 '<div class="field"><label for="f_note">Nota del resultado</label><textarea id="f_note" name="note" required maxlength="1000"></textarea></div>',
 f=>{
 const reviewed=f.direction==='saliente'&&$('actionattest').checked;
 if(f.direction==='saliente'&&!reviewed)throw Error('Confirma la revisión expresa de la comunicación');
 return api(base+'/crm/campaigns/'+camp.id+'/actions','POST',{recipient_row_id:v.id,campaign_revision:camp.revision,request_key:key,date:f.date,direction:f.direction,outcome:f.outcome,note:f.note,reviewed});
 });
 prefill({date:crmLocalDay()});
 const sync=()=>{const k=$('f_direction').value;$('f_outcome').replaceChildren(...outcomes[k].map(o=>new Option(crmActionOutcomes[o],o)));$('actionreview').hidden=k!=='saliente';$('actionattest').checked=false};$('f_direction').onchange=sync;sync();
}

const crmCostCategories={publicidad:'Publicidad',personal:'Personal',material:'Material promocional',desplazamientos:'Desplazamientos',servicios:'Servicios externos',otros:'Otros'};
function crmCostKey(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')}
async function crmCampaignCosts(base,camp,offset=0,category='all'){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/'+camp.id+'/costs?'+new URLSearchParams({offset,...(category==='all'?{}:{category})}));if(base!==p()||g!==modalGeneration)return;
 const t=d.totals,ratio=t.consumed_bp===null?'Sin presupuesto':(t.consumed_bp/100).toLocaleString('es-ES',{maximumFractionDigits:2})+' %';
 modal('Control económico · '+camp.name,'<p class="notice">'+esc(d.note)+'</p><div class="cards">'+[['Presupuesto previsto',eur(t.budget_cents)],['Coste neto declarado',eur(t.net_cents)],[t.over_budget?'Exceso presupuestario':'Saldo disponible',eur(Math.abs(t.remaining_cents))],['Presupuesto consumido',ratio],['Costes brutos',eur(t.gross_cents)],['Rectificaciones',eur(t.reversed_cents)]].map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 (t.over_budget?'<p class="notice">El coste neto supera el presupuesto previsto.</p>':'')+
 '<h3>Distribución por categoría</h3>'+table(['Categoría','Coste neto'],Object.entries(t.categories).map(([k,v])=>[esc(crmCostCategories[k]),eur(v)]))+
 '<div class="actionbar">'+select('costcategory','Categoría',[['all','Todas'],...Object.entries(crmCostCategories)])+'<button type="button" class="mini" id="costfilter">Filtrar</button>'+(crmTeamAdmin()?'<button type="button" class="mini" id="costnew">Registrar coste</button>':'')+'</div>'+
 table(['Fecha','Categoría','Concepto','Referencia','Importe','Estado','Acción'],d.items.map(v=>[esc(v.cost_date),esc(crmCostCategories[v.category]),esc(v.description),esc(v.reference||'—'),eur(v.amount_cents),v.reversal_of?'Rectificación de #'+v.reversal_of:v.reversed?'Rectificado':'Vigente',crmTeamAdmin()&&!v.reversal_of&&!v.reversed?'<button type="button" class="mini" data-cost-reverse="'+v.id+'">Rectificar</button>':'—']))+
 '<div class="actionbar"><button type="button" class="mini" id="costprev">Anterior</button><span>'+d.count+' registros</span><button type="button" class="mini" id="costnext">Siguiente</button><button type="button" class="mini" id="costback">Campaña</button></div>',null);
 $('save').classList.add('hidden');prefill({costcategory:category});$('costfilter').onclick=()=>crmCampaignCosts(base,camp,0,$('f_costcategory').value);
 if($('costnew'))$('costnew').onclick=()=>crmCampaignCostForm(base,camp);
 $('costback').onclick=()=>crmCampaignDetail(base,camp.id);$('costprev').disabled=offset===0;$('costnext').disabled=offset+d.page_size>=d.count;
 $('costprev').onclick=()=>crmCampaignCosts(base,camp,Math.max(0,offset-d.page_size),category);$('costnext').onclick=()=>crmCampaignCosts(base,camp,offset+d.page_size,category);
 $('fields').querySelectorAll('[data-cost-reverse]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.id===Number(b.dataset.costReverse));if(v)crmCampaignCostReverse(base,camp,v)});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
function crmCampaignCostForm(base,camp){
 if(!crmTeamAdmin()||base!==p())return;
 const key=crmCostKey();
 modal('Registrar coste de campaña','<p class="notice">Importe interno declarado en euros. No genera asiento contable ni registra un pago.</p>'+
 field('date','Fecha del coste','date',true)+select('category','Categoría',Object.entries(crmCostCategories))+field('description','Concepto','text',true,'maxlength="500"')+field('reference','Referencia justificativa (opcional)','text',false,'maxlength="150"')+field('amount','Importe (€)','number',true,'min="0.01" max="10000000000" step="0.01"'),f=>{
 const raw=String(f.amount);if(!/^\d+(?:\.\d{1,2})?$/.test(raw))throw Error('Indica un importe con hasta dos decimales');
 const [whole,dec='']=raw.split('.');const amount_cents=Number(whole)*100+Number(dec.padEnd(2,'0'));
 return api(base+'/crm/campaigns/'+camp.id+'/costs','POST',{campaign_revision:camp.revision,request_key:key,date:f.date,category:f.category,description:f.description,reference:f.reference||'',amount_cents});
 });
 prefill({date:crmLocalDay()});
}
function crmCampaignCostReverse(base,camp,v){
 if(!crmTeamAdmin()||base!==p())return;const key=crmCostKey();
 modal('Rectificar coste','<p class="notice">Se conserva el registro original y se crea una contrapartida por '+esc(eur(v.amount_cents))+'. No se modifica la contabilidad. Para corregir un importe, registra después el coste correcto.</p>'+
 field('date','Fecha de rectificación','date',true)+field('reason','Motivo','text',true,'maxlength="500"'),f=>api(base+'/crm/campaigns/'+camp.id+'/costs/'+v.id+'/reverse','POST',{campaign_revision:camp.revision,request_key:key,date:f.date,reason:f.reason}));
 prefill({date:crmLocalDay()});
}

function crmMetricPercent(bp){return bp===null?'No disponible':(bp/100).toLocaleString('es-ES',{maximumFractionDigits:2})+' %'}
async function crmCampaignAttribution(base,camp,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/'+camp.id+'/attribution?offset='+offset);if(base!==p()||g!==modalGeneration)return;const m=d.metrics;
 const money=v=>v===null?'No disponible':eur(v);
 const kpis=[['Oportunidades vinculadas',m.opportunities],['Filas preparadas',m.prepared_rows],['Filas convertidas',m.converted_rows],['Conversión por fila',crmMetricPercent(m.conversion_bp)],['Tasa de cierre ganado',crmMetricPercent(m.win_bp)],['Coste por fila con acción saliente',money(m.cost_per_contact_cents)],['Coste por oportunidad',money(m.cost_per_opportunity_cents)],['Importe estimado ganado',eur(m.won_estimate_cents)],['Cartera abierta ponderada',eur(m.open_weighted_cents)],['Coste neto declarado',eur(m.net_cost_cents)],['Estimación ganada / coste',m.won_estimate_to_cost_bp===null?'No disponible':(m.won_estimate_to_cost_bp/10000).toLocaleString('es-ES',{maximumFractionDigits:2})+'×'],['ROI real','No disponible']];
 modal('Conversiones · '+camp.name,'<p class="notice">'+esc(d.note)+'</p><div class="cards">'+kpis.map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 '<h3>Oportunidades por estado</h3>'+table(['Estado','Cantidad','Importe estimado'],Object.entries(m.stages).map(([k,v])=>[esc(opportunityStages[k]),v.count,eur(v.amount_cents)]))+
 '<div class="actionbar"><button type="button" class="mini" id="attrrecipients">Destinatarios</button><button type="button" class="mini" id="attrhistory">Historial de atribución</button>'+(crmProfitAccess()?' <button type="button" class="mini" id="attrprofit">Rentabilidad de campaña</button>':'')+'</div>'+
 table(['Oportunidad','Estado','Importe','Motivo','Acción'],d.items.map(v=>[esc(v.title),esc(opportunityStages[v.stage]),eur(v.amount_cents),esc(v.reason),'<button type="button" class="mini" data-attr-view="'+v.opportunity_id+'">Ver</button> '+(crmTeamAdmin()?'<button type="button" class="mini" data-attr-revoke="'+v.opportunity_id+'">Revocar vínculo</button>':'')]))+
 '<div class="actionbar"><button type="button" class="mini" id="attrprev">Anterior</button><span>'+d.count+' oportunidades</span><button type="button" class="mini" id="attrnext">Siguiente</button><button type="button" class="mini" id="attrback">Campaña</button></div>',null);
 $('save').classList.add('hidden');$('attrrecipients').onclick=()=>crmRecipientList(base,camp);$('attrhistory').onclick=()=>crmAttributionHistory(base,camp);if($('attrprofit'))$('attrprofit').onclick=()=>crmProfitReport(base,'cliente',camp);$('attrback').onclick=()=>crmCampaignDetail(base,camp.id);
 $('attrprev').disabled=offset===0;$('attrnext').disabled=offset+d.page_size>=d.count;$('attrprev').onclick=()=>crmCampaignAttribution(base,camp,Math.max(0,offset-d.page_size));$('attrnext').onclick=()=>crmCampaignAttribution(base,camp,offset+d.page_size);
 $('fields').querySelectorAll('[data-attr-view]').forEach(b=>b.onclick=()=>opportunityDetail(base,Number(b.dataset.attrView)));
 $('fields').querySelectorAll('[data-attr-revoke]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.opportunity_id===Number(b.dataset.attrRevoke));if(v)modal('Revocar atribución','<p class="notice">Se retira el vínculo del cálculo, sin borrar la oportunidad ni su historial.</p>'+field('reason','Motivo','text',true,'maxlength="500"'),f=>api(base+'/crm/campaigns/'+camp.id+'/attribution/'+v.opportunity_id+'/revoke','POST',{revision:v.revision,campaign_revision:camp.revision,reason:f.reason}))});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmAttributionOptions(base,camp,v,q='',offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/'+camp.id+'/attribution/options?'+new URLSearchParams({recipient_row_id:v.id,q,offset}));if(base!==p()||g!==modalGeneration)return;
 modal('Vincular oportunidad · '+v.name,'<p class="notice">'+esc(d.note||'Selecciona una oportunidad del mismo destinatario, aún no atribuida. La vinculación es manual y exclusiva.')+'</p>'+
 '<div class="actionbar">'+field('attrq','Buscar oportunidad','text',false,'maxlength="150"')+'<button type="button" class="mini" id="attroptionsfilter">Buscar</button></div>'+
 table(['Oportunidad','Estado','Importe','Acción'],d.items.map(x=>[esc(x.title),esc(opportunityStages[x.stage]),eur(x.amount_cents),'<button type="button" class="mini" data-attr-link="'+x.id+'">Vincular</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="attroptionsprev">Anterior</button><span>'+d.count+' oportunidades</span><button type="button" class="mini" id="attroptionsnext">Siguiente</button><button type="button" class="mini" id="attroptionsback">Destinatarios</button></div>',null);
 $('save').classList.add('hidden');prefill({attrq:q});$('attroptionsfilter').onclick=()=>crmAttributionOptions(base,camp,v,$('f_attrq').value);
 $('attroptionsprev').disabled=offset===0;$('attroptionsnext').disabled=offset+d.page_size>=d.count;
 $('attroptionsprev').onclick=()=>crmAttributionOptions(base,camp,v,q,Math.max(0,offset-d.page_size));$('attroptionsnext').onclick=()=>crmAttributionOptions(base,camp,v,q,offset+d.page_size);$('attroptionsback').onclick=()=>crmRecipientList(base,camp);
 $('fields').querySelectorAll('[data-attr-link]').forEach(b=>b.onclick=()=>{const x=d.items.find(z=>z.id===Number(b.dataset.attrLink));if(x)modal('Confirmar atribución','<p>'+esc(x.title)+'</p><p class="notice">Justifica la relación comercial. No acredita causalidad ni registra ingresos.</p>'+field('reason','Motivo','text',true,'maxlength="500"'),f=>api(base+'/crm/campaigns/'+camp.id+'/attribution','POST',{revision:x.attribution_revision,campaign_revision:camp.revision,opportunity_id:x.id,recipient_row_id:v.id,reason:f.reason}))});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmAttributionHistory(base,camp,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/campaigns/'+camp.id+'/attribution/history?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Historial de atribución','<p class="notice">Vínculos y revocaciones conservados sin modificación.</p>'+table(['Oportunidad','Rev.','Estado','Motivo','Registro'],d.items.map(v=>[v.opportunity_id,v.revision,v.state==='linked'?'Vinculada':'Revocada',esc(v.reason),esc(v.created)]))+
 '<div class="actionbar"><button type="button" class="mini" id="attrhistprev">Anterior</button><span>'+d.count+' registros</span><button type="button" class="mini" id="attrhistnext">Siguiente</button><button type="button" class="mini" id="attrhistback">Conversiones</button></div>',null);
 $('save').classList.add('hidden');$('attrhistprev').disabled=offset===0;$('attrhistnext').disabled=offset+d.page_size>=d.count;$('attrhistprev').onclick=()=>crmAttributionHistory(base,camp,Math.max(0,offset-d.page_size));$('attrhistnext').onclick=()=>crmAttributionHistory(base,camp,offset+d.page_size);$('attrhistback').onclick=()=>crmCampaignAttribution(base,camp);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

async function crmSalesList(base,opp,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/opportunities/'+opp.id+'/sales?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Documentos de venta · '+opp.title,'<p class="notice">'+esc(d.note)+'</p>'+
 '<div class="actionbar">'+(crmTeamAdmin()&&access('ventas',true)&&opp.stage!=='perdida'&&d.resolved_contact_id?'<button type="button" class="mini" id="saleslinknew">Vincular presupuesto existente</button> <button type="button" class="mini" id="salesquotenew">Generar presupuesto</button>':'')+'<button type="button" class="mini" id="saleslinkhistory">Historial de vínculos</button></div>'+
 d.items.map(v=>'<section class="card"><h3>Presupuesto #'+v.quotation_id+'</h3><p>'+esc(v.reason)+'</p>'+(v.consistent?'':'<p class="notice">Cadena o cliente incompatible: requiere revisión.</p>')+
 table(['Documento','Fecha','Estado','Base','Impuesto','Total','Ficha'],v.documents.map(x=>[esc(kinds[x.kind])+' #'+x.id,esc(x.date),esc(x.status),eur(x.base_cents),eur(x.tax_cents),eur(x.total_cents),'<button type="button" class="mini" data-crm-sale-doc="'+x.id+'">Ver documento</button>']))+
 crmSalesChainActions(opp,v)+crmSalesLogistics(v.logistics,d.logistics_access)+crmSalesFinance(v.finance,d.financial_permissions)+(v.consistent&&['gestion','compras','almacen','facturacion','contabilidad'].every(k=>access(k))?'<button type="button" class="mini" data-sales-margin="'+v.quotation_id+'">Margen comercial</button>':'')+
 (crmTeamAdmin()&&access('ventas',true)?'<button type="button" class="mini" data-sales-revoke="'+v.quotation_id+'">Revocar vínculo</button>':'')+'</section>').join('')+
 '<div class="actionbar"><button type="button" class="mini" id="saleslinkprev">Anterior</button><span>'+d.count+' cadenas vinculadas</span><button type="button" class="mini" id="saleslinknext">Siguiente</button><button type="button" class="mini" id="saleslinkback">Oportunidad</button></div>',null);
 $('save').classList.add('hidden');$('saleslinkback').onclick=()=>opportunityDetail(base,opp.id);
 $('saleslinkhistory').onclick=()=>crmSalesHistory(base,opp);if($('saleslinknew'))$('saleslinknew').onclick=()=>crmSalesOptions(base,opp);if($('salesquotenew'))$('salesquotenew').onclick=()=>crmQuoteEditor(base,opp);
 $('saleslinkprev').disabled=offset===0;$('saleslinknext').disabled=offset+d.page_size>=d.count;
 $('saleslinkprev').onclick=()=>crmSalesList(base,opp,Math.max(0,offset-d.page_size));$('saleslinknext').onclick=()=>crmSalesList(base,opp,offset+d.page_size);
 $('fields').querySelectorAll('[data-crm-sale-doc]').forEach(b=>b.onclick=()=>details(Number(b.dataset.crmSaleDoc)));
 $('fields').querySelectorAll('[data-sales-margin]').forEach(b=>b.onclick=()=>crmSalesMargin(base,opp,Number(b.dataset.salesMargin)));
 $('fields').querySelectorAll('[data-sales-convert]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.quotation_id===Number(b.dataset.salesConvert));if(v)crmSalesConvert(base,opp,v)});
 $('fields').querySelectorAll('[data-crm-reserve]').forEach(b=>b.onclick=()=>reserveSale(Number(b.dataset.crmReserve)));
 $('fields').querySelectorAll('[data-crm-dispatch]').forEach(b=>b.onclick=()=>dispatchSale(Number(b.dataset.crmDispatch)));
 $('fields').querySelectorAll('[data-sales-revoke]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.quotation_id===Number(b.dataset.salesRevoke));if(v)modal('Revocar vínculo documental','<p class="notice">No elimina ni modifica documentos de venta.</p>'+field('reason','Motivo','text',true,'maxlength="500"'),f=>api(base+'/crm/opportunities/'+opp.id+'/sales/'+v.quotation_id+'/revoke','POST',{revision:v.revision,reason:f.reason}))});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmSalesOptions(base,opp,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/opportunities/'+opp.id+'/sales/options?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Vincular presupuesto','<p class="notice">Presupuestos existentes del cliente, sin vínculo vigente. No se generan documentos ni se modifican importes.</p>'+
 table(['Presupuesto','Fecha','Centro','Base','Total','Acción'],d.items.map(v=>['#'+v.id,esc(v.date),v.center_id??'General',eur(v.base_cents),eur(v.total_cents),'<button type="button" class="mini" data-sales-link="'+v.id+'">Vincular</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="salesoptprev">Anterior</button><span>'+d.count+' presupuestos</span><button type="button" class="mini" id="salesoptnext">Siguiente</button><button type="button" class="mini" id="salesoptback">Volver</button></div>',null);
 $('save').classList.add('hidden');$('salesoptprev').disabled=offset===0;$('salesoptnext').disabled=offset+d.page_size>=d.count;
 $('salesoptprev').onclick=()=>crmSalesOptions(base,opp,Math.max(0,offset-d.page_size));$('salesoptnext').onclick=()=>crmSalesOptions(base,opp,offset+d.page_size);$('salesoptback').onclick=()=>crmSalesList(base,opp);
 $('fields').querySelectorAll('[data-sales-link]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.id===Number(b.dataset.salesLink));if(v)modal('Confirmar vínculo','<p>Presupuesto #'+v.id+' · '+esc(eur(v.total_cents))+'</p>'+field('reason','Motivo','text',true,'maxlength="500"'),f=>api(base+'/crm/opportunities/'+opp.id+'/sales','POST',{quotation_id:v.id,revision:v.link_revision,reason:f.reason}))});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmSalesHistory(base,opp,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/opportunities/'+opp.id+'/sales/history?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Historial de vínculos documentales',table(['Presupuesto','Revisión','Estado','Motivo','Fecha'],d.items.map(v=>[v.quotation_id,v.revision,v.state==='linked'?'Vinculado':'Revocado',esc(v.reason),esc(v.created)]))+
 '<div class="actionbar"><button type="button" class="mini" id="saleshistprev">Anterior</button><span>'+d.count+' registros</span><button type="button" class="mini" id="saleshistnext">Siguiente</button><button type="button" class="mini" id="saleshistback">Volver</button></div>',null);
 $('save').classList.add('hidden');$('saleshistprev').disabled=offset===0;$('saleshistnext').disabled=offset+d.page_size>=d.count;
 $('saleshistprev').onclick=()=>crmSalesHistory(base,opp,Math.max(0,offset-d.page_size));$('saleshistnext').onclick=()=>crmSalesHistory(base,opp,offset+d.page_size);$('saleshistback').onclick=()=>crmSalesList(base,opp);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

async function crmQuoteEditor(base,opp,draft={center_id:null,lines:[]},q='',offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/opportunities/'+opp.id+'/sales/quotation/options?'+new URLSearchParams({q,offset}));if(base!==p()||g!==modalGeneration)return;
 const centers=[[0,'General'],...d.centers.map(x=>[x.id,x.code+' · '+x.name])];
 if(draft.center_id&&!centers.some(x=>x[0]===draft.center_id))draft.center_id=null;
 modal('Generar presupuesto · '+opp.title,'<p class="notice">Cliente: '+esc(d.customer.name)+'. Selecciona artículos del catálogo. No se crea el documento hasta confirmar la previsualización.</p>'+
 select('quotecenter','Centro de trabajo',centers)+
 '<div class="actionbar">'+field('quoteq','Buscar por nombre o referencia','text',false,'maxlength="150"')+'<button type="button" class="mini" id="quotequery">Buscar</button></div>'+
 table(['Referencia','Artículo','Precio unitario','Impuesto','Añadir'],d.products.map(v=>[esc(v.sku),esc(v.name),eur(v.price),(v.tax/100).toLocaleString('es-ES')+' %','<button type="button" class="mini" data-quote-add="'+v.id+'">Añadir</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="quoteprev">Anterior</button><span>'+d.count+' artículos</span><button type="button" class="mini" id="quotenext">Siguiente</button></div>'+
 '<h3>Líneas seleccionadas</h3><div id="quotelines"></div><button type="button" class="mini" id="quotepreview">Previsualizar presupuesto</button><button type="button" class="mini" id="quoteback">Volver</button>',null);
 $('save').classList.add('hidden');prefill({quoteq:q,quotecenter:draft.center_id||0});
 const sync=()=>{draft.center_id=Number($('f_quotecenter').value)||null};
 const draw=()=>{$('quotelines').innerHTML=table(['Artículo','Cantidad','Acción'],draft.lines.map((l,n)=>[esc(l.name),'<input aria-label="Cantidad de línea '+(n+1)+'" type="number" min="0.001" max="100000" step="0.001" data-quote-qty="'+n+'" value="'+esc(l.quantity)+'">','<button type="button" class="mini" data-quote-remove="'+n+'">Quitar</button>']));
 $('quotelines').querySelectorAll('[data-quote-qty]').forEach(x=>x.oninput=()=>{draft.lines[Number(x.dataset.quoteQty)].quantity=x.value});
 $('quotelines').querySelectorAll('[data-quote-remove]').forEach(x=>x.onclick=()=>{draft.lines.splice(Number(x.dataset.quoteRemove),1);draw()});
 $('quotepreview').disabled=!draft.lines.length;};
 $('fields').querySelectorAll('[data-quote-add]').forEach(x=>x.onclick=()=>{if(draft.lines.length>=100){toast('Máximo 100 líneas');return}const v=d.products.find(z=>z.id===Number(x.dataset.quoteAdd));if(v){draft.lines.push({product_id:v.id,name:v.name,quantity:'1'});draw()}});
 $('quoteprev').disabled=offset===0;$('quotenext').disabled=offset+d.page_size>=d.count;
 $('quoteprev').onclick=()=>{sync();crmQuoteEditor(base,opp,draft,q,Math.max(0,offset-d.page_size))};$('quotenext').onclick=()=>{sync();crmQuoteEditor(base,opp,draft,q,offset+d.page_size)};
 $('quotequery').onclick=()=>{sync();crmQuoteEditor(base,opp,draft,$('f_quoteq').value)};
 $('quoteback').onclick=()=>crmSalesList(base,opp);
 $('quotepreview').onclick=()=>{sync();if(draft.lines.some(x=>!/^\d{1,6}(?:\.\d{1,3})?$/.test(x.quantity)||Number(x.quantity)<=0)){toast('Comprueba las cantidades');return}crmQuotePreview(base,opp,draft,d.opportunity_revision)};
 draw();
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmQuotePreview(base,opp,draft,rev){
 const g=++modalGeneration;try{
 const x={opportunity_revision:rev,center_id:draft.center_id,lines:draft.lines.map(({product_id,quantity})=>({product_id,quantity}))};
 const d=await api(base+'/crm/opportunities/'+opp.id+'/sales/quotation/preview','POST',x);if(base!==p()||g!==modalGeneration)return;
 const key=crmCostKey();
 modal('Confirmar presupuesto','<p class="notice">'+esc(d.note)+'</p>'+
 table(['Artículo','Cantidad','Precio','Base','Impuesto','Total'],d.plan.lines.map(l=>[esc(l.description),l.quantity/1000,eur(l.price),eur(l.base),eur(l.tax_amount),eur(l.base+l.tax_amount)]))+
 table(['Concepto','Importe'],[['Base imponible',eur(d.totals.base)],['Impuestos',eur(d.totals.tax_amount)],['Total',eur(d.totals.total)]])+
 field('reason','Motivo de generación','text',true,'maxlength="500"')+'<button type="button" class="mini" id="quoteedit">Revisar líneas</button>',
 f=>api(base+'/crm/opportunities/'+opp.id+'/sales/quotation','POST',{...x,fingerprint:d.fingerprint,request_key:key,reason:f.reason}));
 $('quoteedit').onclick=()=>crmQuoteEditor(base,opp,draft);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

function crmSalesChainActions(opp,v){
 const last=v.documents.at(-1),next={presupuesto:'pedido',pedido:'albaran',albaran:'factura_borrador'}[last?.kind];
 return v.consistent&&next&&opp.stage!=='perdida'&&crmTeamAdmin()&&access('ventas',true)?'<button type="button" class="mini" data-sales-convert="'+v.quotation_id+'">Generar '+esc(kinds[next])+'</button>':'';
}
function crmSalesConvert(base,opp,v){
 const last=v.documents.at(-1),next={presupuesto:'pedido',pedido:'albaran',albaran:'factura_borrador'}[last.kind];if(!next)return;
 modal('Confirmar conversión comercial','<p class="notice">Se copiarán las líneas y los importes del documento original al siguiente documento. No se realizará reserva, expedición ni emisión fiscal automática.</p>'+
 table(['Origen','Destino'],[[esc(kinds[last.kind])+' #'+last.id,esc(kinds[next])]])+field('reason','Motivo','text',true,'maxlength="500"'),f=>api(base+'/crm/opportunities/'+opp.id+'/sales/'+v.quotation_id+'/convert','POST',{revision:v.revision,source_id:last.id,reason:f.reason}));
}
function crmSalesLogistics(l,allowed){
 if(!allowed)return '<p class="muted">Información logística no disponible con tus permisos.</p>';
 if(!l)return '';
 const canWrite=crmTeamAdmin()&&access('ventas',true)&&access('almacen',true);
 let html='<h4>Seguimiento logístico</h4>';
 if(!l.order_id)return html+'<p class="muted">Todavía no existe pedido.</p>';
 html+='<p>Reserva: '+(l.active_reservation?'Activa':l.reservations.length?'Sin reserva activa':'Sin reserva registrada')+'</p>'+
 table(['Reserva','Almacén','Estado','Fecha'],l.reservations.map(r=>[r.id,esc(r.warehouse),esc(r.status),esc(r.created)]));
 if(canWrite&&!l.active_reservation&&!l.dispatch)html+='<button type="button" class="mini" data-crm-reserve="'+l.order_id+'">Reservar pedido</button>';
 if(l.dispatch){
   html+='<p>Expedición registrada #'+l.dispatch.id+' · '+esc(l.dispatch.created)+'</p>'+table(['Artículo','Almacén','Cantidad expedida','Devuelta'],l.dispatch.movements.map(m=>[esc(m.product),esc(m.warehouse),units(m.dispatched_qty),units(m.returned_qty)]));
 }else if(l.delivery_id){
   html+='<p>Albarán creado, sin expedición registrada.</p>';
   if(canWrite)html+='<button type="button" class="mini" data-crm-dispatch="'+l.delivery_id+'">Expedir albarán</button>';
 }else html+='<p>Todavía no existe albarán.</p>';
 return html;
}

function crmSalesFinance(f,permissions){
 if(!permissions?.facturacion)return '<p class="muted">Información de facturación no disponible con tus permisos.</p>';
 if(!f)return '';
 const labels={sin_borrador:'Sin factura borrador',sin_preparar:'Borrador pendiente de preparación',preparada_no_fiscal:'Preparación no fiscal',externa_registrada:'Factura externa registrada',contabilizada:'Contabilizada',asiento_revertido:'Asiento revertido',asiento_por_revisar:'Asiento por revisar',origen_incoherente:'Origen incoherente'};
 let html='<h4>Facturación, contabilidad y cobros</h4><p>Estado: '+esc(labels[f.state]||f.state)+'</p>';
 if(f.preparation){
  const p=f.preparation;
  html+=table(['Preparación','Serie','Revisión','Advertencias'],[[p.id,esc(p.code)+' · '+p.year,p.revision,p.warning_count]]);
  if(p.shared)html+='<p class="notice">Preparación agrupada ('+p.source_count+' documentos): importe no atribuido individualmente a esta oportunidad.</p>';
  else if(p.totals)html+=table(['Base','Impuestos','Total a pagar'],[[eur(p.totals.base),eur(p.totals.tax),eur(p.totals.payable??p.totals.total)]]);
 }
 if(!permissions.contabilidad)return html+'<p class="muted">Sin acceso a los registros contables.</p>';
 if(f.external){const e=f.external;html+=table(['Factura externa registrada','Fecha','Importe','Asiento'],[[esc(e.series+' '+e.number),esc(e.issued),e.shared?'Compartido':eur(e.total_cents),e.entry_id??'Pendiente']]);}
 if(!permissions.tesoreria)return html+'<p class="muted">Sin acceso a tesorería.</p>';
 if(f.treasury){
  const t=f.treasury;const states={confirmado:'Saldo confirmado',sin_confirmar:'Sin confirmar',por_revisar:'Por revisar',revertido:'Revertido',fecha_posterior:'Fecha posterior'};
  html+='<p>Situación de cartera: '+esc(states[t.state]||t.state)+'</p>';
  html+=table(['Cobros netos registrados','Pendiente confirmado','Vencimiento'],[[t.paid_cents===null?'No disponible':eur(t.paid_cents),t.pending_cents===null?'No disponible':eur(t.pending_cents),esc(t.due_date||'—')]]);
 }
 return html+'<p class="muted">Facturas externas registradas, no emisión fiscal por el CRM. No se incluyen ensayos ni se presume cobro por contabilización.</p>';
}

async function crmSalesMargin(base,opp,j){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/opportunities/'+opp.id+'/sales/'+j+'/margin');if(base!==p()||g!==modalGeneration)return;
 const labels={sin_expedicion:'Sin expedición',limite_historico:'Histórico demasiado amplio',expedicion_incoherente:'Expedición no conciliada',valoracion_incoherente:'Valoración por revisar',devolucion_incoherente:'Devolución incoherente',sin_factura_contabilizada:'Sin factura contabilizada vigente',factura_agrupada:'Factura agrupada',asiento_fecha_posterior:'Asiento de fecha posterior',asiento_por_revisar:'Asiento por revisar',factura_no_conciliada:'Factura no conciliada por artículo',devolucion_pendiente_conciliar:'Devolución física pendiente de conciliación fiscal',margen_disponible:'Margen bruto orientativo disponible',coste_desconocido:'Coste desconocido'};
 const money=v=>v==null?'No disponible':eur(v);
 modal('Margen comercial · '+opp.title,'<p class="notice">'+esc(d.note)+'</p><p>'+esc(labels[d.state]||d.state)+'</p>'+
 table(['Concepto','Importe'],[['Base de albarán',money(d.dispatch_base_cents)],['Base de factura contabilizada',money(d.posted_base_cents)],['Cantidad física devuelta',units(d.returned_quantity)]])+
 (d.methods?table(['Método','Coste expedido','Coste devuelto','Coste neto','Margen','Margen %'],Object.entries(d.methods).map(([k,v])=>[k.toUpperCase(),money(v.dispatch_cost_cents),money(v.return_cost_cents),money(v.net_cost_cents),money(v.margin_cents),v.margin_bp==null?'No disponible':(v.margin_bp/100).toLocaleString('es-ES',{maximumFractionDigits:2})+' %'])):'')+
 '<button type="button" class="mini" id="marginback">Volver a documentos</button>',null);
 $('save').classList.add('hidden');$('marginback').onclick=()=>crmSalesList(base,opp);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

function crmProfitAccess(){return !crmScoped&&['ventas','gestion','compras','almacen','facturacion','contabilidad'].every(k=>access(k))}
async function crmProfitReport(base,dimension='cliente',camp=null,method='fifo',offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/profitability?'+new URLSearchParams({group_by:dimension,offset,...(camp?{campaign_id:camp.id}:{})}));if(base!==p()||g!==modalGeneration)return;
 const dimensions={cliente:'Cliente',comercial:'Comercial actual',centro:'Centro de venta',campana:'Campaña'};
 const money=v=>v==null?'No disponible':eur(v);
 const t=d.totals.methods[method];
 const cards=[['Cadenas vinculadas',d.totals.chains],['Cadenas con margen',t.covered],['Cobertura',crmMetricPercent(t.coverage_bp)],['Base conciliada',money(t.base_cents)],['Coste valorado',money(t.cost_cents)],['Margen bruto cubierto',money(t.margin_cents)]];
 let html='<p class="notice">'+esc(d.note)+'</p><div class="cards">'+cards.map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 '<div class="actionbar">'+select('profitdimension','Agrupar por',Object.entries(dimensions))+select('profitmethod','Valoración',[['fifo','FIFO'],['pmp','PMP']])+'<button type="button" class="mini" id="profitapply">Aplicar</button></div>'+
 table([dimensions[dimension],'Cadenas','Con margen','Cobertura','Base conciliada','Coste','Margen cubierto','Margen %'],d.groups.map(v=>{const m=v.methods[method];return [esc(v.label),v.chains,m.covered,crmMetricPercent(m.coverage_bp),money(m.base_cents),money(m.cost_cents),money(m.margin_cents),crmMetricPercent(m.margin_bp)]}));
 if(d.campaign){
   const c=d.campaign,m=c.methods[method];
   html+='<h3>Contribución de campaña</h3><p class="notice">'+esc(c.note)+'</p>'+table(['Concepto','Resultado'],[['Coste neto declarado',money(c.net_cost_cents)],['Oportunidades atribuidas',c.attributed_opportunities],['Sin cadena de venta',c.opportunities_without_chain],['Contribución orientativa',money(m.contribution_cents)],['Contribución / coste de campaña',crmMetricPercent(m.contribution_to_campaign_cost_bp)]]);
 }
 html+='<h3>Detalle de cobertura</h3><p class="muted">'+(d.items.length?`${d.offset+1}–${d.offset+d.items.length} de ${d.count}`:`0 de ${d.count}`)+' cadenas · totales de toda la selección</p>'+table(['Oportunidad','Presupuesto','Estado','Margen cubierto'],d.items.map(v=>['#'+v.opportunity_id,'#'+v.quotation_id,esc(v.state.replaceAll('_',' ')),money(v.methods[method])]))+
 '<div class="actionbar"><button type="button" class="mini" id="profitprev" '+(d.offset===0?'disabled':'')+'>Anterior</button> <button type="button" class="mini" id="profitnext" '+(d.offset+d.page_size>=d.count?'disabled':'')+'>Siguiente</button> <button type="button" class="mini" id="profitback">Volver</button></div>';
 modal(camp?'Rentabilidad · '+camp.name:'Rentabilidad comercial',html,null);
 $('save').classList.add('hidden');prefill({profitdimension:dimension,profitmethod:method});
 $('profitapply').onclick=()=>crmProfitReport(base,$('f_profitdimension').value,camp,$('f_profitmethod').value);
 $('profitprev').onclick=()=>crmProfitReport(base,dimension,camp,method,Math.max(0,d.offset-d.page_size));
 $('profitnext').onclick=()=>crmProfitReport(base,dimension,camp,method,d.offset+d.page_size);
 $('profitback').onclick=()=>camp?crmCampaignAttribution(base,camp):crmList(base);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

async function crmForecast(base,filters={},period='monthly'){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/forecast?'+new URLSearchParams(filters));if(base!==p()||g!==modalGeneration)return;
 const t=d.totals,money=v=>v==null?'No disponible':eur(v);
 const params={start:d.start,months:d.months,down_bp:d.down_bp,up_bp:d.up_bp};if(d.team_id!==null)params.team_id=d.team_id;if(d.owner_id!==null)params.owner_id=d.owner_id;
 const cards=[['Cartera abierta del horizonte',eur(t.open_cents)],['Ganadas en CRM',eur(t.won_cents)],['Previsión base',eur(t.base_projection_cents)],['Objetivos declarados',t.goal_count?eur(t.target_cents):'Sin objetivos'],['Cartera vencida excluida',eur(d.overdue.open_cents)],['Cartera fuera del horizonte',eur(d.outside.open_cents)]];
 modal('Previsiones comerciales','<p class="notice">'+esc(d.note)+'</p><div class="cards">'+cards.map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 '<div class="recordgrid">'+field('forecaststart','Mes inicial','month',true)+field('forecastmonths','Horizonte (meses)','number',true,'min="1" max="24" step="1"')+field('forecastdown','Reducción pesimista (puntos porcentuales)','number',true,'min="0" max="100" step="0.01"')+field('forecastup','Incremento optimista (puntos porcentuales)','number',true,'min="0" max="100" step="0.01"')+select('forecastteam','Equipo',[['all','Todos'],...d.teams.map(v=>[v.id,v.name])])+select('forecastowner','Comercial',[['all','Todos']])+select('forecastperiod','Agrupación',[['monthly','Mensual'],['quarterly','Trimestral']])+'</div>'+
 '<button type="button" class="mini" id="forecastapply">Recalcular escenarios</button> <button type="button" class="mini" id="forecasthistory">Histórico de previsiones</button>'+ (crmTeamAdmin()?'<button type="button" class="mini" id="forecastsave">Guardar previsión actual</button>':'')+
 table(['Periodo','Abiertas','Ganadas CRM','Pesimista','Base','Optimista','Objetivo','Desviación prevista'],d[period].map(v=>[esc(v.month||v.quarter),v.open_count,eur(v.won_cents),eur(v.pessimistic_projection_cents),eur(v.base_projection_cents),eur(v.optimistic_projection_cents),v.goal_count?eur(v.target_cents):'Sin objetivo',money(v.base_gap_cents)]))+
 '<h3>Resumen de escenarios</h3>'+table(['Pesimista','Base','Optimista'],[[eur(t.pessimistic_projection_cents),eur(t.base_projection_cents),eur(t.optimistic_projection_cents)]])+
 '<p>Vencidas: '+d.overdue.open_count+' · Fuera de horizonte: '+d.outside.open_count+' · Sin asignación efectiva: '+d.unassigned_count+'</p>'+
 '<div class="actionbar"><button type="button" class="mini" id="forecastpdf">Exportar PDF</button><button type="button" class="mini" id="forecastxlsx">Exportar Excel</button>'+(access('gestion')&&access('contabilidad')?'<button type="button" class="mini" id="forecastbudget">Comparar presupuesto aprobado</button>':'')+'<button type="button" class="mini" id="forecastback">Volver a CRM</button></div><p class="muted">Las exportaciones actuales recalculan los datos; para conservar un escenario, guárdalo antes.</p>',null);
 $('save').classList.add('hidden');
 prefill({forecaststart:d.start,forecastmonths:d.months,forecastdown:d.down_bp/100,forecastup:d.up_bp/100,forecastteam:d.team_id??'all',forecastperiod:period});
 const syncOwners=(selected='all')=>{const team=d.teams.find(v=>v.id===Number($('f_forecastteam').value));const el=$('f_forecastowner');el.replaceChildren(new Option('Todos','all'));if(team)for(const u of d.users.filter(v=>team.eligible_members.includes(v.id)))el.add(new Option(u.email,String(u.id)));el.disabled=!team;el.value=Array.from(el.options).some(o=>o.value===String(selected))?String(selected):'all';};
 syncOwners(d.owner_id??'all');$('f_forecastteam').onchange=()=>syncOwners();
 $('forecasthistory').onclick=()=>crmForecastHistory(base);
 if($('forecastsave'))$('forecastsave').onclick=()=>crmForecastSave(base,d);
 $('forecastapply').onclick=()=>{const f={start:$('f_forecaststart').value,months:Number($('f_forecastmonths').value),down_bp:Math.round(Number($('f_forecastdown').value)*100),up_bp:Math.round(Number($('f_forecastup').value)*100)};const team=$('f_forecastteam').value;if(team!=='all')f.team_id=Number(team);const owner=$('f_forecastowner').value;if(team!=='all'&&owner!=='all')f.owner_id=Number(owner);crmForecast(base,f,$('f_forecastperiod').value)};
 $('forecastpdf').onclick=()=>crmForecastDownload(base,'/crm/forecast/export',params,'pdf','ERP360-prevision-comercial');$('forecastxlsx').onclick=()=>crmForecastDownload(base,'/crm/forecast/export',params,'xlsx','ERP360-prevision-comercial');
 if($('forecastbudget'))$('forecastbudget').onclick=()=>crmForecastBudgets(base,{start:d.start,months:d.months,down_bp:d.down_bp,up_bp:d.up_bp});
 $('forecastback').onclick=()=>crmList(base);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

function crmForecastSave(base,d){
 const key=crmCostKey();
 modal('Guardar previsión actual','<p class="notice">Se volverán a calcular los datos con los parámetros de la última consulta al confirmar. Se conservará una fotografía inmutable del escenario y su cohorte de oportunidades.</p>'+
 field('label','Nombre de la previsión','text',true,'maxlength="150"')+field('reason','Motivo','text',true,'maxlength="500"'),
 f=>api(base+'/crm/forecast/snapshots','POST',{start:d.start,months:d.months,down_bp:d.down_bp,up_bp:d.up_bp,team_id:d.team_id,owner_id:d.owner_id,label:f.label,reason:f.reason,request_key:key}));
}
async function crmForecastHistory(base,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/forecast/snapshots?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Histórico de previsiones','<p class="notice">Fotografías inmutables de escenarios guardados. La comparación posterior utiliza la cohorte original, no las nuevas oportunidades.</p>'+
 table(['Nombre','Guardada','Inicio','Meses','Equipo','Comercial','Acción'],d.items.map(v=>[esc(v.label),esc(v.created),esc(v.start),v.months,esc(v.team_name||'Todos'),esc(v.owner_name||'Todos'),'<button type="button" class="mini" data-forecast-snapshot="'+v.id+'">Comparar</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="forecastprev">Anterior</button><span>'+d.count+' previsiones</span><button type="button" class="mini" id="forecastnext">Siguiente</button><button type="button" class="mini" id="forecastlive">Previsión actual</button></div>',null);
 $('save').classList.add('hidden');$('forecastprev').disabled=offset===0;$('forecastnext').disabled=offset+d.page_size>=d.count;
 $('forecastprev').onclick=()=>crmForecastHistory(base,Math.max(0,offset-d.page_size));$('forecastnext').onclick=()=>crmForecastHistory(base,offset+d.page_size);$('forecastlive').onclick=()=>crmForecast(base);
 $('fields').querySelectorAll('[data-forecast-snapshot]').forEach(b=>b.onclick=()=>crmForecastSnapshot(base,Number(b.dataset.forecastSnapshot)));
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmForecastSnapshot(base,i){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/forecast/snapshots/'+i);if(base!==p()||g!==modalGeneration)return;
 const f=d.forecast,c=d.comparison,t=f.totals,money=v=>v==null?'Pendiente de cierre':eur(v);
 modal('Previsión histórica · '+d.label,'<p class="notice">'+esc(c.note)+'</p><p>'+esc(d.created)+' · '+esc(f.team_name||'Todos los equipos')+' · '+esc(f.owner_name||'Todos los comerciales')+'</p>'+
 '<p>'+esc(d.reason)+'</p><div class="cards">'+[['Previsión base congelada',eur(t.base_projection_cents)],['Ganadas de cohorte en horizonte',eur(c.actual_cents)],['Oportunidades de cohorte',c.cohort_count],['Aún abiertas',c.counts.open],['Ganadas',c.counts.won],['Perdidas',c.counts.lost],['Ganadas fuera del horizonte',c.counts.won_outside]].map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 table(['Mes','Pesimista original','Base original','Optimista original','Ganadas de cohorte','Desviación','Periodo'],c.monthly.map((v,n)=>[esc(v.month),eur(f.monthly[n].pessimistic_projection_cents),eur(v.forecast_cents),eur(f.monthly[n].optimistic_projection_cents),eur(v.actual_cents),money(v.deviation_cents),v.closed_period?'Cerrado':'Provisional']))+
 '<p class="muted">Huella SHA-256: '+esc(d.hash)+'</p><div class="actionbar"><button type="button" class="mini" id="snapshotpdf">Exportar PDF</button><button type="button" class="mini" id="snapshotxlsx">Exportar Excel</button><button type="button" class="mini" id="snapshotback">Volver al histórico</button></div>',null);
 $('save').classList.add('hidden');$('snapshotback').onclick=()=>crmForecastHistory(base);$('snapshotpdf').onclick=()=>crmForecastDownload(base,'/crm/forecast/snapshots/'+i+'/export',{},'pdf','ERP360-prevision-historica-'+i);$('snapshotxlsx').onclick=()=>crmForecastDownload(base,'/crm/forecast/snapshots/'+i+'/export',{},'xlsx','ERP360-prevision-historica-'+i);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

async function crmForecastDownload(base,path,params,format,name){
 try{if(base!==p())return;
 const r=await fetch('/api'+base+path+'?'+new URLSearchParams({...params,format}),{headers:{'X-ERP-Request':'1'},cache:'no-store'});
 if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(typeof d.detail==='string'?d.detail:'No se pudo exportar la previsión')}
 const blob=await r.blob();if(base!==p())return;
 const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name+'.'+format;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
 }catch(e){toast(e.message)}
}
async function crmForecastBudgets(base,params,offset=0){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/forecast/budgets?offset='+offset);if(base!==p()||g!==modalGeneration)return;
 modal('Presupuestos económicos aprobados','<p class="notice">Comparación global de empresa: no utiliza el filtro de equipo o comercial. Solo cuentas de ventas y prestaciones de servicios (70).</p>'+
 table(['Código','Presupuesto','Ejercicio (ID)','Revisión aprobada','Acción'],d.items.map(v=>[esc(v.code),esc(v.name),v.year_id,v.revision,'<button type="button" class="mini" data-forecast-budget="'+v.id+'">Comparar</button>']))+
 '<div class="actionbar"><button type="button" class="mini" id="fbprev">Anterior</button><span>'+d.count+' presupuestos</span><button type="button" class="mini" id="fbnext">Siguiente</button><button type="button" class="mini" id="fbback">Volver a previsión global</button></div>',null);
 $('save').classList.add('hidden');$('fbprev').disabled=offset===0;$('fbnext').disabled=offset+d.page_size>=d.count;
 $('fbprev').onclick=()=>crmForecastBudgets(base,params,Math.max(0,offset-d.page_size));$('fbnext').onclick=()=>crmForecastBudgets(base,params,offset+d.page_size);$('fbback').onclick=()=>crmForecast(base,params);
 $('fields').querySelectorAll('[data-forecast-budget]').forEach(b=>b.onclick=()=>{const v=d.items.find(x=>x.id===Number(b.dataset.forecastBudget));if(v)crmForecastBudgetCompare(base,params,v)});
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
async function crmForecastBudgetCompare(base,params,v){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/forecast/budgets/'+v.id+'?'+new URLSearchParams({...params,revision:v.revision}));if(base!==p()||g!==modalGeneration)return;
 const money=x=>x==null?'No disponible':eur(x),pct=x=>x==null?'No disponible':crmMetricPercent(x);
 const alerts={period_unavailable:'Período no compatible',budget_missing:'Sin presupuesto de ventas',forecast_shortfall:'Previsión insuficiente',posted_shortfall:'Ventas contabilizadas insuficientes',zero_budget_activity:'Actividad con presupuesto cero'};
 const paramsUsed={start:d.start,months:d.months,down_bp:d.down_bp,up_bp:d.up_bp,revision:d.revision,threshold_bp:d.threshold_bp};
 modal('Previsión frente a presupuesto · '+d.code,'<p class="notice">'+esc(d.note)+'</p><p>Revisión aprobada '+d.revision+' · Corte contable '+d.as_of+'</p>'+
 table(['Mes','Objetivo CRM','Previsión CRM','Ganadas CRM','Presupuesto ventas','Ventas contabilizadas','Desv. prevista','Desv. contable'],d.monthly.map(x=>[esc(x.month),money(x.goal_cents),money(x.forecast_cents),money(x.won_cents),money(x.budget_cents),money(x.posted_sales_cents),money(x.forecast_gap_cents),money(x.posted_gap_cents)]))+
 '<h3>Alertas de desviación ('+d.alert_count+')</h3>'+field('fbthreshold','Umbral de desviación (%)','number',true,'min="0" max="100" step="0.01"')+'<button type="button" class="mini" id="fbthresholdapply">Aplicar umbral</button>'+
 table(['Mes','Ejecución prevista','Ejecución contable','Mes terminado','Alertas'],d.monthly.map(x=>[esc(x.month),pct(x.forecast_execution_bp),pct(x.posted_execution_bp),x.closed_month?'Sí':'No',esc(x.alerts.map(a=>alerts[a]||a).join(' · ')||'Sin alertas')]))+
 '<div class="actionbar"><button type="button" class="mini" id="fbpdf">Exportar PDF</button><button type="button" class="mini" id="fbxlsx">Exportar Excel</button><button type="button" class="mini" id="fbcompareback">Volver a presupuestos</button></div>',null);
 $('save').classList.add('hidden');prefill({fbthreshold:d.threshold_bp/100});
 $('fbthresholdapply').onclick=()=>{const el=$('f_fbthreshold');if(!el.checkValidity()){el.reportValidity();return}crmForecastBudgetCompare(base,{...params,threshold_bp:Math.round(Number(el.value)*100)},v)};
 $('fbpdf').onclick=()=>crmForecastDownload(base,'/crm/forecast/budgets/'+v.id+'/export',paramsUsed,'pdf','ERP360-contraste-presupuestario');
 $('fbxlsx').onclick=()=>crmForecastDownload(base,'/crm/forecast/budgets/'+v.id+'/export',paramsUsed,'xlsx','ERP360-contraste-presupuestario');
 $('fbcompareback').onclick=()=>crmForecastBudgets(base,params);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}


function crmClosureChart(monthly){
 const width=760,h=180,base=140,step=(width-70)/Math.max(1,monthly.length),max=Math.max(1,...monthly.flatMap(v=>[v.won_count,v.lost_count]));
 const bars=monthly.map((v,i)=>{
  const x=48+i*step,bw=Math.min(22,step*.34),w=v.won_count*112/max,l=v.lost_count*112/max;
  return '<rect x="'+x+'" y="'+(base-w)+'" width="'+bw+'" height="'+w+'" rx="2" fill="#14866d"><title>'+esc(v.month)+' · Ganadas: '+v.won_count+'</title></rect>'+
   '<rect x="'+(x+bw+3)+'" y="'+(base-l)+'" width="'+bw+'" height="'+l+'" rx="2" fill="#b45335"><title>'+esc(v.month)+' · Perdidas: '+v.lost_count+'</title></rect>'+
   '<text x="'+(x+bw)+'" y="158" font-size="10" text-anchor="middle" fill="currentColor">'+esc(v.month.slice(2))+'</text>';
 }).join('');
 return '<div id="crmclosurechart"><p class="muted">Ganadas (verde) · Perdidas (ocre). Detalle numérico en la tabla.</p><svg role="img" aria-label="Evolución mensual de oportunidades ganadas y perdidas" viewBox="0 0 '+width+' '+h+'" width="100%" xmlns="http://www.w3.org/2000/svg"><line x1="30" x2="745" y1="'+base+'" y2="'+base+'" stroke="currentColor" opacity=".3"/>'+bars+'</svg></div>';
}

function crmReportKpis(cards){
 return '<div class="crm-report-kpis">'+cards.map(([label,value,k,color])=>`<article class="card kpi crm-report-kpi" style="--metric:${color}"><div class="khead"><span>${esc(label)}</span>${tile(k,color)}</div><strong>${esc(value)}</strong></article>`).join('')+'</div>';
}
function crmReportToolbar(buttonId){
 const action=$(buttonId)?.closest('.actionbar');
 if(action){action.classList.add('crm-report-toolbar');$('fields').prepend(action)}
}
async function crmExecutiveDashboard(base,filters={}){
 const g=++modalGeneration;try{
 const d=await api(base+'/crm/dashboard?'+new URLSearchParams(filters));if(base!==p()||g!==modalGeneration)return;
 const t=d.totals,rate=v=>v==null?'Sin cierres':(v/100).toLocaleString('es-ES',{maximumFractionDigits:2})+' %';
 const goal=d.goals,progress=v=>v==null?'No definido':rate(v),gt=goal.totals;
 const cards=[['Cartera actual',eur(t.open_cents),'money','#7935ef'],['Cartera ponderada',eur(t.weighted_cents),'chart','#2563eb'],['Oportunidades abiertas',t.open_count,'doc','#078ac0'],['Vencidas',t.overdue_count,'clock',t.overdue_count?'#b45309':'#64748b'],['Ganadas en el período',eur(t.won_cents),'money','#078b76'],['Tasa de éxito',rate(t.win_rate_bp),'chart','#078b76']];
 modal('Cuadro de mando comercial','<div class="crm-report-context"><span>Cierres: '+esc(d.start)+' — '+esc(d.end)+'</span><span>Objetivos: '+esc(goal.month)+'</span></div><p class="notice">'+esc(d.note)+'</p>'+crmReportKpis(cards)+
 '<div class="recordgrid">'+field('crmdstart','Cierres desde','date',true)+field('crmdend','Cierres hasta','date',true)+select('crmdgroup','Agrupar por',[['team','Equipo'],['owner','Comercial'],['center','Centro del equipo']])+'</div><button type="button" class="mini" id="crmdapply">Actualizar indicadores</button>'+
 '<h3>Comparativa comercial</h3>'+table(['Grupo','Abiertas','Cartera','Ponderada','Vencidas','Ganadas','Perdidas','Tasa de éxito'],d.groups.map(v=>[esc(v.label),v.open_count,eur(v.open_cents),eur(v.weighted_cents),v.overdue_count,v.won_count,v.lost_count,rate(v.win_rate_bp)]))+
 '<h3>Evolución de cierres CRM</h3><section class="crm-report-chart">'+crmClosureChart(d.monthly)+'</section>'+table(['Mes','Ganadas','Importe ganado','Perdidas','Importe perdido','Tasa de éxito'],d.monthly.map(v=>[esc(v.month),v.won_count,eur(v.won_cents),v.lost_count,eur(v.lost_cents),rate(v.win_rate_bp)]))+
 '<h3>Objetivos comerciales mensuales</h3><p class="notice">'+esc(goal.note)+'</p><div class="recordgrid">'+field('crmdgoalmonth','Mes de objetivos','month',true)+select('crmdgoalscope','Ámbito',[['team','Equipos'],['owner','Individuales']])+'</div><button type="button" class="mini" id="crmdgoalapply">Consultar objetivos</button>'+
 '<div class="cards">'+[['Importe objetivo',goal.items.length?eur(gt.target_cents):'Sin objetivos'],['Importe ganado con objetivo monetario',gt.target_cents>0?eur(gt.actual_cents):'Sin objetivo monetario'],['Cumplimiento de importe',progress(gt.amount_bp)],['Cumplimiento de operaciones',progress(gt.count_bp)]].map(([k,v])=>'<div class="card kpi"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join('')+'</div>'+
 table(['Equipo','Comercial','Objetivo operaciones','Ganadas','Cumplimiento','Objetivo importe','Importe ganado','Cumplimiento importe'],goal.items.map(v=>[esc(v.team_name),esc(v.owner_name||'Equipo'),v.target_count,v.actual_count,progress(v.count_bp),eur(v.target_cents),eur(v.actual_cents),progress(v.amount_bp)]))+
 '<h3>Prioridades de seguimiento ('+d.priority_count+')</h3>'+table(['Oportunidad','Fecha prevista','Grupo','Cartera ponderada','Estado'],d.priorities.map(v=>[esc(v.title),esc(v.expected_close),esc(v.group),eur(v.weighted_cents),v.overdue?'Vencida':'Próxima']))+
 '<div class="actionbar"><button type="button" class="mini" id="crmdpdf">Exportar PDF</button><button type="button" class="mini" id="crmdxlsx">Exportar Excel</button>'+
 (access('gestion')&&access('contabilidad')&&goal.month>='2000-01'?'<button type="button" class="mini" id="crmdbudget">Contraste presupuestario del mes</button>':'')+
 (crmProfitAccess()?'<button type="button" class="mini" id="crmdprofit">Rentabilidad comercial</button> <button type="button" class="mini" id="crmdintegrated">Informe económico-comercial</button>':'')+
 '<button type="button" class="mini" id="crmdback">Volver a CRM</button></div><p class="muted">Exportación de los filtros consultados: recalcula los datos al descargar. Rentabilidad y presupuesto son consultas independientes con su propio alcance y permisos.</p>',null,'report');
 crmReportToolbar('crmdpdf');
 $('save').classList.add('hidden');prefill({crmdstart:d.start,crmdend:d.end,crmdgroup:d.group_by,crmdgoalmonth:goal.month,crmdgoalscope:goal.scope});
 const refresh=()=>crmExecutiveDashboard(base,{start:$('f_crmdstart').value,end:$('f_crmdend').value,group_by:$('f_crmdgroup').value,goal_month:$('f_crmdgoalmonth').value,goal_scope:$('f_crmdgoalscope').value});
 $('crmdapply').onclick=refresh;$('crmdgoalapply').onclick=refresh;
 const params={start:d.start,end:d.end,group_by:d.group_by,goal_month:goal.month,goal_scope:goal.scope};
 $('crmdpdf').onclick=()=>crmForecastDownload(base,'/crm/dashboard/export',params,'pdf','ERP360-direccion-comercial');
 $('crmdxlsx').onclick=()=>crmForecastDownload(base,'/crm/dashboard/export',params,'xlsx','ERP360-direccion-comercial');
 if($('crmdbudget'))$('crmdbudget').onclick=()=>crmForecastBudgets(base,{start:goal.month,months:1});
 if($('crmdprofit'))$('crmdprofit').onclick=()=>crmProfitReport(base,d.group_by==='owner'?'comercial':d.group_by==='center'?'centro':'cliente');
 if($('crmdintegrated'))$('crmdintegrated').onclick=()=>crmIntegratedDashboard(base,params);
 $('crmdback').onclick=()=>{$('close').click();crmList(base)};
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}

async function crmIntegratedDashboard(base,filters,selection={},offset=0){
 const g=++modalGeneration;try{
 const params={...filters,...selection};
 const [d,budgets]=await Promise.all([api(base+'/crm/dashboard/integrated?'+new URLSearchParams(params)),api(base+'/crm/forecast/budgets?offset='+offset)]);
 if(base!==p()||g!==modalGeneration)return;
 const t=d.dashboard.totals,goal=d.dashboard.goals,profit=d.profitability,b=d.budget;
 const money=v=>v==null?'No disponible':eur(v),pct=v=>v==null?'No disponible':crmMetricPercent(v);
 const options=[['none','Sin presupuesto seleccionado'],...budgets.items.map(v=>[v.id+':'+v.revision,v.code+' · '+v.name+' · R'+v.revision])];
 const chosen=b?b.budget_id+':'+b.revision:'none';
 if(b&&!options.some(v=>v[0]===chosen))options.push([chosen,b.code+' · R'+b.revision]);
 const cards=[['Cartera CRM actual',money(t.open_cents),'money','#7935ef'],['Ganadas CRM del intervalo',money(t.won_cents),'chart','#078b76'],['Cumplimiento de objetivo mensual',pct(goal.totals.amount_bp),'target','#2563eb'],['Cadenas vinculadas actuales',profit.totals.chains,'doc','#078ac0']];
 const marginRows=v=>Object.entries(v.methods).map(([k,x])=>[esc(v.label||'Total'),k.toUpperCase(),v.chains,x.covered,pct(x.coverage_bp),money(x.base_cents),money(x.cost_cents),money(x.margin_cents),pct(x.margin_bp),x.complete?'Completa':'Parcial / no disponible']);
 const heads=['Grupo','Método','Cadenas','Conciliadas','Cobertura','Base cubierta','Coste','Margen bruto','Margen %','Cobertura'];
 const budgetSection=b?'<p>'+esc(b.code)+' · R'+b.revision+' · Corte contable '+b.as_of+'</p><p class="notice">'+esc(b.note)+'</p>'+
 table(['Mes','Previsión CRM','Presupuesto','Ventas contabilizadas','Desv. prevista','Desv. contable','Alertas'],b.monthly.map(v=>[esc(v.month),money(v.forecast_cents),money(v.budget_cents),money(v.posted_sales_cents),money(v.forecast_gap_cents),money(v.posted_gap_cents),v.alerts.length])):'<p>Sin presupuesto seleccionado; no se ha calculado el contraste económico.</p>';
 modal('Informe económico-comercial','<div class="crm-report-context"><span>Objetivos: '+esc(goal.month)+'</span><span>'+esc(b?b.code+' · R'+b.revision:'Sin presupuesto seleccionado')+'</span></div><p class="notice">'+esc(d.note)+'</p>'+crmReportKpis(cards)+
 '<h3>Rentabilidad de cadenas vinculadas</h3><p class="notice">'+esc(profit.note)+'</p>'+table(heads,marginRows(profit.totals))+table(heads,profit.groups.flatMap(marginRows))+
 '<h3>Contraste presupuestario · '+esc(goal.month)+'</h3>'+select('integratedbudget','Presupuesto aprobado',options)+field('integratedthreshold','Umbral (%)','number',true,'min="0" max="100" step="0.01"')+
 '<div class="actionbar"><button type="button" class="mini" id="integratedprev">Anterior</button><button type="button" class="mini" id="integratednext">Siguiente</button><button type="button" class="mini" id="integratedapply">Aplicar presupuesto</button></div>'+budgetSection+
 '<div class="actionbar"><button type="button" class="mini" id="integratedpdf">Exportar PDF</button><button type="button" class="mini" id="integratedxlsx">Exportar Excel</button><button type="button" class="mini" id="integratedback">Volver a dirección comercial</button></div><p class="muted">El informe recalcula las tres secciones al descargar. Los importes de margen parcial no son el margen total de la empresa.</p>',null,'report');
 crmReportToolbar('integratedpdf');
 $('save').classList.add('hidden');prefill({integratedbudget:chosen,integratedthreshold:d.threshold_bp/100});
 const effective={threshold_bp:d.threshold_bp,...(b?{budget_id:b.budget_id,revision:b.revision}:{})};
 $('integratedprev').disabled=offset===0;$('integratednext').disabled=offset+budgets.page_size>=budgets.count;
 $('integratedprev').onclick=()=>crmIntegratedDashboard(base,filters,effective,Math.max(0,offset-budgets.page_size));
 $('integratednext').onclick=()=>crmIntegratedDashboard(base,filters,effective,offset+budgets.page_size);
 $('integratedapply').onclick=()=>{const el=$('f_integratedthreshold');if(!el.checkValidity()){el.reportValidity();return}const v=$('f_integratedbudget').value,sel={threshold_bp:Math.round(Number(el.value)*100)};if(v!=='none'){const [id,rev]=v.split(':').map(Number);sel.budget_id=id;sel.revision=rev}crmIntegratedDashboard(base,filters,sel,offset)};
 $('integratedpdf').onclick=()=>crmForecastDownload(base,'/crm/dashboard/integrated/export',{...filters,...effective},'pdf','ERP360-direccion-economico-comercial');
 $('integratedxlsx').onclick=()=>crmForecastDownload(base,'/crm/dashboard/integrated/export',{...filters,...effective},'xlsx','ERP360-direccion-economico-comercial');
 $('integratedback').onclick=()=>crmExecutiveDashboard(base,filters);
 }catch(e){if(base===p()&&g===modalGeneration)toast(e.message)}
}
