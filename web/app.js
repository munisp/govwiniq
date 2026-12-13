const $=id=>document.getElementById(id)
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]))
let state, selected, action, token='', busy=false
document.title=cfg.brand
for(const k of ['brand','label','sub','title'])$(k).textContent=cfg[k]
for(const k of ['accent','glow'])document.documentElement.style.setProperty('--'+k,cfg[k])
function buttons(keys){return keys.map((k,i)=>'<button class="'+(i?'':'primary')+'" data-act="'+k+'">'+esc(cfg.forms[k][0])+'</button>').join('')}
$('top').innerHTML=buttons(cfg.top)
function download(name,data){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:'text/plain'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
async function sync(fields){
 let headers={'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()}
 if(token)headers.Authorization='Bearer '+token
 let res=await fetch('/api',{headers,method:fields?'POST':'GET',body:fields?JSON.stringify({rev:state.rev,action,fields}):undefined})
 if(res.status===401&&!fields){location.assign('/login');return}
 if(res.status===402)throw Error('An active subscription is required. Open Billing.');if(!res.ok)throw Error((await res.json().catch(()=>({}))).error||'Request failed • '+res.status)
 state=await res.json()
 $("registry").disabled=false
 document.title=$("brand").textContent=state.brand
 $("growth").disabled=false
 $("crm").disabled=false
 $("matches").disabled=false
 $('servicesBtn').hidden=!state.admin
 if(fields&&action==='new'){selected=state.history[0]?.ref;$('search').value=''}
 $('mode').textContent=state.demo?'Sandbox  /  Synthetic records only':'Workspace';$('logout').hidden=state.demo
 $('stats').innerHTML=state.metrics.map(([k,v])=>'<article>'+esc(k)+'<strong>'+esc(v)+'</strong></article>').join('')
 $('filter').innerHTML=['All statuses',...new Set(state.rows.map(r=>r.status))].map(s=>'<option>'+esc(s)+'</option>').join('')
 render()
}
const cash=(n,currency)=>new Intl.NumberFormat('en-US',{style:'currency',currency}).format(n/100)
function render(){
 let rows=state.rows.filter(r=>(!$('filter').selectedIndex||r.status===$('filter').value)&&[r.title,r.subtitle,r.meta,r.status].join(' ').toLowerCase().includes($('search').value.toLowerCase()))
 let r=rows.find(x=>x.id===selected)||rows[0]
 selected=r?.id
 $('count').textContent=cfg.list+'  /  '+rows.length
 $('rows').innerHTML=rows.map(x=>'<button class="row '+(x.id===selected?'active':'')+'" data-id="'+x.id+'"><span>'+esc(x.title)+'<em>'+esc(x.subtitle)+'</em></span><mark class="'+(x.urgent?'hot':'')+'">'+esc(x.status)+'</mark><span>'+esc(x.value)+'<em>'+esc(x.meta)+'</em></span></button>').join('')||'<p class="empty">No records match.</p>'
 $('panel').innerHTML=r?'<label>'+esc(r.status)+'</label><h2>'+esc(r.title)+'</h2><pre>'+esc(r.detail)+'</pre><div class="actions">'+buttons(r.actions)+'</div><details open><summary>'+cfg.report+'</summary><pre>'+esc(r.report)+'</pre><button id="save">Download worksheet</button></details>':'Select or add a record.'
 if(r){
   const c=r.capture,p=c.plan,active=r.actions.includes("sign")
   const usd=n=>cash(n,r.currency)
   const plan=p.cutoff?'<strong>'+esc(p.lead)+'</strong> · '+esc(p.cutoff)+'<p>'+esc(p.channel)+' · '+esc(p.reference)+'</p><p>'+esc(p.strategy)+'</p><div class="numbers"><span>Offer<b>'+usd(p.offer)+'</b></span><span>Delivery<b>'+usd(c.delivery)+'</b></span><span>Contribution<b>'+usd(c.contribution)+'</b></span></div><p>Break-even win rate · '+(c.break_even==null?'No positive contribution':esc(c.break_even)+'%')+' based on '+usd(p.pursuit)+' bid cost</p>':''
   const changes=r.changes?'<details><summary>Amendment comparison · '+r.changes.unchanged+' unchanged</summary><pre>'+esc([...r.changes.added.map(x=>'+ '+x),...r.changes.removed.map(x=>'− '+x)].join('\n'))+'</pre></details>':''
   const notice=r.notice_info?'<details><summary>Source notice fields</summary><pre>'+esc(JSON.stringify(r.notice_info,null,2))+'</pre></details>':''
   const rows=r.matrix.map((x,i)=>'<section class="criterion"><label>ROW '+(i+1)+' · '+(x.approved?'ACCEPTED':x.response?'DRAFT':'OPEN')+'</label><p>'+esc(x.body)+'</p><small>'+esc(x.owner||'Unassigned')+'</small>'+(x.evaluation?'<pre>'+esc(x.evaluation.factor)+' · '+x.evaluation.quality+'/5 · weight '+x.evaluation.weight+'\n'+esc(x.evaluation.rationale)+'</pre>':'')+(active?'<button data-num="'+(i+1)+'" data-act="'+(!x.response?'evidence':!x.approved?'review':'evaluate')+'">'+(!x.response?'Write':!x.approved?'Review':'Rate')+'</button>':'')+'</section>').join('')
   const checklist=active?(c.issues.length?'<ol>'+c.issues.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ol>':r.digest?'<a class="packet" href="/packet/'+r.id+'?digest='+r.digest+'">Download internal review ZIP</a><p>Contains confidential pricing and reviewer notes. Separate the Word draft before sharing.</p>':'<p>Ready for final review</p>'):''
   $('panel').querySelector('.actions').insertAdjacentHTML('beforebegin','<div class="brief">'+plan+'<label>RESPONSE QUALITY · '+(c.quality??'—')+' / 100 · '+c.rated+' OF '+r.matrix.length+' RATED</label>'+checklist+'</div>'+changes+notice+'<details><summary>Evaluation by requirement</summary>'+rows+'</details>')
 }
 if(state.directory)$('panel').innerHTML+='<details><summary>Profile & library</summary><pre>'+esc(state.profile)+'\n'+esc(state.directory.map(x=>[x.name,x.skills,x.proof].join(' • ')).join('\n'))+'</pre></details>'
 if(r&&state.advisor_enabled&&r.actions.includes("evidence")){const assist=node("button","Proposal assistant");assist.className="primary";assist.id="assist";assist.onclick=()=>assistant(r);$("panel").querySelector(".actions").prepend(assist)}
 if(r&&state.demo===false&&!state.portal)$('panel').insertAdjacentHTML('beforeend','<p>Assignment ID • '+esc(r.id)+'</p>')
 if(r&&window.studioTools)studioTools(r)
 if(r&&window.registrationTools)registrationTools(r)
 if(r&&window.strategyTools)strategyTools(r)
 if(r&&window.relationships){const btn=node("button","Linked CRM records");btn.onclick=()=>protect(()=>relationships("Overview","","","",r.id),btn);$("panel").querySelector(".actions").append(btn)}
 if(r)$('save').onclick=()=>download(r.id+'.txt',r.report)
}
const modal=document.querySelector('dialog'),form=document.querySelector('form')
function show(k){
 action=k;let [title,...fields]=cfg.forms[k];form.querySelector('h2').textContent=title
 $('inputs').innerHTML=fields.map(f=>{
 let [name,label,type='text']=f.split('|')
 if(["plan","rate"].includes(k))label=label.replace("bid currency",state.rows.find(x=>x.id===selected)?.currency||"bid currency")
 let input=type==='long'?'<textarea required name="'+name+'"></textarea>':type.includes('/')?'<select required name="'+name+'"><option value="">Choose…</option>'+type.split('/').map(x=>'<option>'+esc(x)+'</option>').join('')+'</select>':'<input required name="'+name+'" type="'+type+'">'
 return '<label>'+esc(label)+input+'</label>'}).join('')
 if(k==='profile')form.elements.skills.value=state.capabilities||''
 form.querySelector('p').textContent='';modal.showModal()
}
form.onsubmit=async e=>{
 e.preventDefault();if(busy)return;busy=true
 try{await sync({id:cfg.top.includes(action)&&action!=="connector"?"":selected,...Object.fromEntries(new FormData(form))});modal.close()}catch(e){form.querySelector('p').textContent=e.message}finally{busy=false}
}
$('cancel').onclick=()=>modal.close()
document.onclick=e=>{
 let b=e.target.closest('button');if(!b)return
 if(b.dataset.id){selected=b.dataset.id;render();if(innerWidth<900)$('panel').scrollIntoView()}
 if(b.dataset.act){
  show(b.dataset.act)
  if(b.dataset.num)form.elements.namedItem("number").value=b.dataset.num
  if(["evidence","review","evaluate"].includes(action)){
   const record=state.rows.find(x=>x.id===selected)
   const num=form.elements.namedItem("number")
   const context=node("pre","Enter a requirement number to view the source.")
   num.closest("label").after(context)
   const update=()=>{
    const x=record.matrix[Number(num.value)-1]
    context.textContent=x?[x.body,x.response,x.proof,x.feedback,x.evaluation?.rationale,x.assistance?"Assisted by "+x.assistance.model+" · verify sources":""].filter(Boolean).join("\n"):"Enter a valid requirement number."
    if(action==="evidence")for(const key of ["owner","proof","response"])form.elements.namedItem(key).value=x?.[key]||""
   }
   num.oninput=update
   if(num.value)update()
  }
  if(action==="sign"&&state.rows.find(x=>x.id===selected)?.publication) $("inputs").insertAdjacentHTML("beforeend",'<label>External release<select name="release"><option value="no">Internal only</option><option value="yes">I verified current originals, all forms, signatures, format, pricing and every volume against buyer instructions</option></select></label>')
  if(action==="watch")form.elements.namedItem("query").value=state.watch_query
  if(action==="plan"){
   const r=state.rows.find(x=>x.id===selected)
   for(const [k,v] of Object.entries(r.capture.plan)){
    form.elements.namedItem(k).value=['offer','other','pursuit'].includes(k)?v/100:v
   }
   if(r.capture.labor){
    $('inputs').insertAdjacentHTML('beforeend','<div class="brief">Labor · '+esc(cash(r.capture.labor,r.currency))+'<label>Target contribution margin (%)<input type="number" min="0.01" max="99.99" step="0.01" id="margin"></label><button id="calculate" type="button">Calculate offer</button></div>')
    $('calculate').onclick=()=>{
     const basis=Math.round(Number($('margin').value)*100),other=Number(form.elements.namedItem('other').value)
     if(!(basis>0&&basis<10000&&other>=0&&Number.isFinite(other))){form.querySelector('p').textContent='Enter a margin between 0 and 100 and valid other costs.';return}
     const base=BigInt(r.capture.labor)+BigInt(Math.round(other*100)),den=BigInt(10000-basis)
     form.elements.namedItem('offer').value=(Number((base*10000n+den-1n)/den)/100).toFixed(2)
     form.querySelector('p').textContent=''
    }
   }
   if(!r.capture.plan.cutoff)form.elements.namedItem("cutoff").value=r.notice_info?.deadline||r.meta+"T"
  }
 }
}
$('home').onclick=()=>location.reload()
$('events').onclick=()=>{$('panel').innerHTML='<h2>Activity</h2>'+state.history.map(e=>'<pre>'+esc([e.at,e.actor,e.action,e.ref].join(' • '))+'</pre>').join('');$('panel').scrollIntoView()}
$('export').onclick=()=>download(state.brand+'.json',JSON.stringify(state,null,2))
$('search').oninput=$('filter').onchange=render
sync().catch(e=>$('mode').textContent=e.message)

async function call(path,data){
 const res=await fetch(path,{method:data?'POST':'GET',headers:{'Content-Type':'application/json'},body:data?JSON.stringify(data):undefined})
 if(res.status===401){location.assign('/login');throw Error('Sign in again')}
 if(!res.ok)throw Error(res.status===403?'This role lacks access.':res.status===409?'Check the record and refresh before retrying.':'Service unavailable. Check configuration.')
 return res.json()
}
function showPanel(html){
 $('panel').innerHTML=html
 if(innerWidth<900)$('panel').scrollIntoView()
}
async function inbox(data){
 try{
  const {jobs}=await call('/agents',data)
  showPanel('<h2>Agent queue</h2><p>Scheduled work runs in the background. Acknowledging a draft never sends it.</p>'+jobs.map(j=>'<section><label>'+esc(j.kind)+' • '+esc(j.status)+'</label><p>'+esc(state.rows.find(r=>r.id===j.subject)?.title||j.subject)+'</p><pre>'+esc(j.result||'Waiting for the next worker cycle')+'</pre>'+(['failed','review'].includes(j.status)?'<button data-job="'+j.id+'" data-retry="'+(j.status==='failed')+'">'+(j.status==='failed'?'Retry':'Acknowledge')+'</button>':'')+'</section>').join('')+(!jobs.length?'<p>No active tasks.</p>':''))
  document.querySelectorAll('[data-job]').forEach(b=>b.onclick=()=>inbox({id:b.dataset.job,retry:b.dataset.retry==='true'}))
 }catch(e){showPanel(esc(e.message))}
}
$('jobs').onclick=()=>inbox()
$('logout').onclick=async()=>{await fetch('/logout',{method:'POST'});location.replace('/login')}
$('plans').onclick=async()=>{
 try{
  const info=await call('/billing'),subject=info.care?selected:'org',contract=info.contracts.find(c=>c.subject===subject),r=state.rows.find(x=>x.id===selected)
  let html='<h2>Billing</h2><p>'+esc(info.care?r?.title||'Select a family':'Organization subscription')+'</p>'
  if(!info.enabled)html+='<pre>Preview only • payment processor disconnected</pre>'
  if(contract)html+='<p>'+esc(contract.plan==='EnterprisePlus'?'Enterprise Plus':contract.plan)+(contract.legacy?' (legacy pricing)':'')+' • '+esc(contract.status)+(contract.until?' • period ends '+esc(new Date(contract.until*1000).toISOString().slice(0,10)):'')+'</p>'
  for(const [plan,cost] of Object.entries(info.plans)){
   if(info.care&&r?.meta!==plan)continue
   html+='<pre>'+esc(plan==='EnterprisePlus'?'Enterprise Plus':plan)+' • '+cash(cost,'USD')+' per month • '+info.limits[plan]+' daily model requests</pre>'
   if(info.enabled&&(!contract||contract.status==='expired'||(contract.status==='pending'&&contract.plan===plan)))html+='<button data-plan="'+esc(plan)+'">Open Stripe Checkout</button>'
  }
  if(contract?.portal)html+='<button data-plan="">Manage subscription</button>'
  if(!state.portal)html+='<p><button id="finance">Download receipt and exception report</button></p>'
  showPanel(html)
  if($('finance'))$('finance').onclick=async()=>{try{download('receipts.json',JSON.stringify(await call('/finance'),null,2))}catch(e){showPanel(esc(e.message))}}
  document.querySelectorAll('[data-plan]').forEach(b=>b.onclick=async()=>{
   try{b.disabled=true;const {url}=await call('/billing',{subject,plan:b.dataset.plan,portal:!b.dataset.plan});location.assign(url)}
   catch(e){showPanel(esc(e.message))}
  })
 }catch(e){showPanel(esc(e.message))}
}
$('portfolio').onclick=()=>{
 const p=state.portfolio
 showPanel('<details><summary>Daily search history</summary><div id="searches"></div></details><label>ACTIVE PIPELINE</label><h2>'+(Object.entries(p.totals).map(([code,n])=>cash(n,code)).join(' · ')||'No open bids')+'</h2><p>Sum of planned offers. Excludes submitted and closed bids.</p>'+p.queue.map(x=>'<button class="task" data-id="'+esc(x.id)+'"><label>'+esc(x.due)+' · '+esc(x.lead)+'</label><strong>'+esc(x.name)+'</strong>'+esc(x.action)+'</button>').join('')+'<h2>Agency outcomes</h2>'+Object.entries(p.agencies).map(([name,x])=>'<section class="criterion"><strong>'+esc(name)+'</strong><p>'+x.Won+' won · '+x.Lost+' lost · '+x.Submitted+' awaiting result · '+x['No bid']+' declined</p>'+x.lessons.map(([n,l])=>'<pre>'+esc(n)+'\n'+esc(l)+'</pre>').join('')+'</section>').join(''))
 const target=$("searches")
 call("/searches").then(x=>{
   target.append(node("p",x.enabled?"SAM.gov configured":"SAM.gov key required"))
   for(const h of x.searches)target.append(node("p",h.day+" · "+h.keyword+" · "+h.state+" · "+h.hits+" returned · "+h.attempts+" attempts"))
 }).catch(()=>target.append(node("p","Search history unavailable")))
 document.querySelectorAll('.task').forEach(b=>b.onclick=()=>{$('filter').selectedIndex=0;$('search').value=''})
}
$('servicesBtn').onclick=()=>{showPanel('<h2>Integration health</h2><div id="services"></div>');loadStatus()}
function node(tag,txt){const n=document.createElement(tag);n.textContent=txt??'';return n}
async function loadStatus(){
 const out=$("services")
 out.replaceChildren(node("p","Checking delivery status…"))
 try{
 const res=await fetch("/integration-status",{cache:"no-store"})
 if(!res.ok)throw Error()
 const data=await res.json()
 out.replaceChildren(node("p",data.enabled.length?"Enabled destinations • "+data.enabled.join(", "):"No outbound integration enabled."))
 if(data.enabled.includes("redis"))out.append(node("p","Redis latest revision · "+(data.cached??"No current entry")+" / workspace "+state.rev))
 for(const x of data.activity)out.append(node("p","Kafka · "+x.action+" · "+x.count+" observed · latest revision "+x.latest))
 for(const w of data.warnings)out.append(node("strong",w),node("br"))
 for(const [k,v] of Object.entries(data.heartbeats))out.append(node("p",k+" · last cycle "+new Date(v*1000).toLocaleString()))
 for(const row of data.delivery)out.append(node("p",row.destination+" · "+row.state+" · "+row.count+" · "+new Date(row.latest_update*1000).toLocaleString()))
 out.append(node("p","Journal entries without a TigerBeetle delivery record · "+data.untracked_journals))
 for(const row of data.exceptions){
  const wrapper=node("div")
  wrapper.append(node("p",row.destination+" · "+row.error+" · "+row.source))
  if(data.can_retry){
   const ticket=node("input"),b=node("button","Retry this delivery")
   ticket.placeholder="Incident ticket reference"
   ticket.setAttribute("aria-label","Incident ticket reference")
   b.onclick=async()=>{
    if(!ticket.value.trim()){ticket.focus();return}
    b.disabled=true
    try{
     const result=await fetch("/integration-retry",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({destination:row.destination,source:row.source,ticket:ticket.value})})
     if(!result.ok)throw Error()
     await loadStatus()
    }catch{wrapper.append(node("p","Retry not confirmed. Refresh before acting."))}
   }
   wrapper.append(ticket,b)
  }
  out.append(wrapper)
 }
 }catch{out.replaceChildren(node("p","Status unavailable. Check your access and service health."))}
}
$("closeAssist").onclick=()=>$("assistant").close()
