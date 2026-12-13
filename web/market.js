const desk=$('desk'),workspace=document.querySelector('main')
let currentWatch='',marketTimer
const input=(k,label,v='',type='text',required=false)=>'<label>'+esc(label)+(type==='long'?'<textarea id="'+k+'" name="'+k+'" '+(required?'required':'')+'>'+esc(v)+'</textarea>':'<input name="'+k+'" id="'+k+'" type="'+type+'" value="'+esc(v)+'" '+(required?'required':'')+'>')+'</label>'
const check=(k,title,on=false)=>'<label class="check"><input type="checkbox" name="'+k+'" '+(on?'checked':'')+'>'+esc(title)+'</label>'
function showDesk(title,html){
 clearTimeout(marketTimer);workspace.hidden=true;desk.hidden=false
 desk.innerHTML='<button class="right" id="backDesk">Back to pipeline</button><label>'+esc(state?.brand||cfg.brand)+'   /   CAPTURE</label><h1>'+esc(title)+'</h1><div id="deskError" role="alert"></div>'+html
 $('backDesk').onclick=leaveDesk;window.scrollTo(0,0)
}
function leaveDesk(){clearTimeout(marketTimer);desk.hidden=true;desk.innerHTML='';workspace.hidden=false;render()}
function problem(e){if($('deskError')){$('deskError').textContent=e.message;$('deskError').scrollIntoView()}}
async function protect(fn,b){if(b)b.disabled=true;try{await fn()}catch(e){problem(e)}finally{if(b)b.disabled=false}}
async function market(data){
 const r=await fetch('/market'+(data?'':'?watch='+encodeURIComponent(currentWatch)),{method:data?'POST':'GET',headers:{'Content-Type':'application/json'},body:data?JSON.stringify(data):undefined})
 if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||({402:'Active subscription required.',403:'Operator access required.'})[r.status]||'Search unavailable')
 return r.json()
}
$('discover').onclick=()=>protect(()=>finder(),$('discover'))
async function finder(suggestion=''){
 const code=/^(?:naics\s+)?(\d{6})$/i.exec(suggestion)?.[1]
 const m=await market(),w=m.watches.find(x=>x.id===currentWatch),p=w?.config||{sources:[code?'sam':'wb'],daily:!!suggestion,query:code?'':suggestion,naics:code,name:suggestion.slice(0,80)},s=m.sources
 showDesk('Find tenders',`<div class="actions"><select id="chooseWatch" aria-label="Saved searches"><option value="">New search</option>${m.watches.map(x=>'<option value="'+x.id+'" '+(w?.id===x.id?'selected':'')+'>'+esc(x.config.name)+'</option>').join('')}</select><button id="manual">Import solicitation</button></div>
 <details id="filters" ${!w?'open':''}><summary>${w?'Edit criteria · '+esc(p.name):'Set your criteria'}</summary>
 <form id="watchForm"><div class="split">${input('name','Saved search name',p.name,'text',true)}${input('query','Keywords · match all words',p.query,'text',true)}${input('exclude','Exclude phrases · comma separated',p.exclude)}${input('place','Country, state or city',p.place)}${input('buyer','Buyer contains',p.buyer)}${input('naics','NAICS contains · federal',p.naics)}${input('setaside','Set-aside contains · federal',p.setaside)}${input('after','Closing on or after',p.after,'date')}${input('before','Closing on or before',p.before,'date')}</div>
 <div class="split">${check('africa','Africa focus',p.africa)}${check('daily','Run daily',p.daily)}</div>
 <h3>Publishers</h3><p class="muted">Indexed results are leads. Check eligibility and dates at the source. Deadline filters exclude undated listings. Use public keywords only. Indexed searches send search terms to Brave.</p>
 <div class="split">${Object.entries(s).map(([k,x])=>check('pub_'+k,x.name+(x.enabled?'':' · not connected'),p.sources.includes(k))).join('')}</div>
 <div class="actions"><button class="primary">Save and search</button>${w?'<button type="button" id="removeWatch">Delete search</button>':''}</div></form></details>
 ${w?'<div class="hero"><button class="right" id="rerun">Run again</button><h3>'+esc(p.query)+' · '+m.hits.length+' matches</h3><span id="runInfo">'+(w.running?'Searching…':esc(w.report.at||'No search yet'))+'</span><div>'+Object.entries(w.report.results||{}).map(([k,v])=>'<span class="tag '+(v.status==='Checked'?'':'warn')+'">'+esc(s[k]?.name)+' · '+esc(v.status)+' · '+v.count+'</span>').join('')+'</div></div>':''}
 <p class="muted">Coverage is limited to connected feeds and indexed publisher pages. Failed checks can leave earlier results here. Confirm the latest amendments.</p>
 ${m.hits.map((x,i)=>'<div class="result"><span class="tag">'+esc(s[x.source].name)+'</span><span class="tag '+(x.due?'':'warn')+'">'+esc(x.due?'Due '+x.due:'Verify deadline')+'</span> '+esc(x.kind)+'<h3>'+esc(x.title)+'</h3>'+esc([x.place,x.buyer].filter(Boolean).join(' · '))+'<p class="muted">'+esc(x.body)+'</p><button data-load="'+i+'">Get documents</button> '+(x.url?'<a target="_blank" rel="noreferrer" href="'+esc(x.url)+'">Publisher ↗</a>':'')+'</div>').join('')}`)
 $('manual').onclick=()=>intake()
 $('chooseWatch').onchange=e=>{currentWatch=e.target.value;protect(finder)}
 async function run(){await market({op:'run',watch:currentWatch});await finder()}
 $('watchForm').onsubmit=e=>{e.preventDefault();protect(async()=>{
 const f=new FormData(e.target),sources=Object.keys(s).filter(k=>f.has('pub_'+k))
 currentWatch=(await market({...Object.fromEntries(f),sources,op:'save',watch:currentWatch,africa:f.has('africa'),daily:f.has('daily')})).watch
 await run()},e.submitter)}
 if(w){
 $('rerun').disabled=w.running;$('rerun').onclick=()=>protect(run,$('rerun'))
 $('removeWatch').onclick=()=>protect(async()=>{if(!confirm('Remove this watch and its search results?'))return;await market({op:'delete',watch:currentWatch});currentWatch='';await finder()})
 if(w.running){async function poll(){if(!$('runInfo'))return;const updated=await market();if(!$('runInfo'))return;if(updated.watches.find(a=>a.id===currentWatch)?.running)marketTimer=setTimeout(()=>protect(poll),2000);else await finder()}marketTimer=setTimeout(()=>protect(poll),1300)}
 }
 desk.querySelectorAll('[data-load]').forEach(b=>b.onclick=()=>intake(m.hits[Number(b.dataset.load)]))
}
function intake(x,back=finder){
 const docs=[]
 const existing=x&&state.rows.filter(r=>r.market_source?.[0]===x.id&&r.actions.includes('amend'))||[]
 showDesk('Review solicitation',`<button id="returnSearch">Search results</button><p>Collect the notice, attachments and amendments. Compare the extraction with the originals. Tables, figures and scanned pages may need manual transcription.</p>
 <div class="hero">${x?['Notice',...x.links.map((_,i)=>'Attachment '+(i+1))].map((name,i)=>'<button data-get="'+(i-1)+'">'+name+'</button>').join(''):''}
 <p>Import PDF, DOCX or UTF-8 text · up to 2 MB per upload</p><input id="upload" type="file" accept=".pdf,.txt,.docx" multiple><div id="originals"></div></div>
 <form id="importForm">${existing.length?'<label>Destination · replacing resets approvals and price<select name="replace"><option value="">Create new pursuit</option>'+existing.map(r=>'<option value="'+r.id+'">Replace version · '+esc(r.title)+'</option>').join('')+'</select></label>':''}<div class="split">${input('name','Opportunity',x?.title,'text',true)}${input('agency','Verify buyer',x?.buyer,'text',true)}${input('source','Notice and amendment reference',x?.ref,'text',true)}${input('due','Verify local deadline date',x?.due,'date',true)}<label>Offer currency<select required name="currency"><option value="">Confirm currency</option>${bidCurrencies.map(c=>'<option '+(x?.currency===c?'selected':'')+'>'+c+'</option>').join('')}</select></label></div>
 ${input('scope','Editable compliance matrix · one requirement per line. Add section references, all instructions, forms and evaluation criteria.','','long',true)}
 <label class="check"><input type="checkbox" required>I checked the current complete solicitation, amendments, buyer, currency and deadline.</label><button class="primary">Create pursuit</button></form>`)
 $('returnSearch').onclick=()=>protect(back)
 async function add(req){
  const d=await market(req);if(!$('originals')||docs.includes(d.key))return
  docs.push(d.key)
  $('originals').insertAdjacentHTML('beforeend','<details><summary>Document '+docs.length+' · '+esc(d.key.slice(0,12))+'</summary><a href="/market/file/'+d.key+'">Download original</a><pre class="scroll">'+esc(d.full)+'</pre></details>')
  $('scope').value=[$('scope').value,d.scope].filter(Boolean).join('\n')
  if(!d.scope)$('deskError').textContent='No mandatory language detected. Review the full text and enter requirements.'
 }
 desk.querySelectorAll('[data-get]').forEach(b=>b.onclick=()=>protect(()=>add({op:'fetch',watch:currentWatch,hit:x.id,index:Number(b.dataset.get)}),b))
 $('upload').onchange=e=>protect(async()=>{for(const file of e.target.files){
  if(file.size>2000000)throw Error('Split this document into files under 2 MB.')
  const data=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(file)})
  await add({op:'upload',ext:file.name.split('.').pop().toLowerCase(),data})
 }})
 $('importForm').onsubmit=e=>{e.preventDefault();protect(async()=>{if(!docs.length)throw Error('Collect the original notice or upload a document.')
 const fields=Object.fromEntries(new FormData(e.target))
 action=fields.replace?'amend':'new'
 await sync({...fields,id:fields.replace||'',hit:x?.id||'',version:x?.version||'',documents:docs.join(',')});if(fields.replace)selected=fields.replace;leaveDesk()},e.submitter)}
 if(x)$('desk').querySelector('[data-get]').click()
}
function studioTools(r){
 if(!r.actions.includes('sign'))return
 const list=$('panel').querySelector('.actions'),b=node('button','Build proposal')
 b.className='primary';b.onclick=()=>volumes(r);list.prepend(b)
 if(state.advisor_enabled){const ai=node('button','Draft by specialty');ai.onclick=()=>protect(()=>specialists(r),ai);list.prepend(ai)}
 list.insertAdjacentHTML('afterend',r.documents.map((key,i)=>'<a class="packet" href="/market/file/'+key+'">Source '+(i+1)+'</a> ').join('')+(r.publication?'<a class="packet" href="/volumes/'+r.id+'?preview=1&rev='+state.rev+'">Review volumes</a> ':'')+(r.external_ready?'<a class="packet" href="/volumes/'+r.id+'?rev='+state.rev+'">Download submission ZIP</a>':''))
}
function volumes(r){
 const p=r.publication||{},plan=r.capture.plan,roles=[...new Set(r.experts.map(e=>e.role))],fmt=n=>cash(n,r.currency)
 const technical=r.matrix.filter((x,i)=>r.experts[i].volume==='Technical'&&x.response).map(x=>x.response.split(/(?<=\.)\s/)[0]).slice(0,3)
 const summary=technical.join(' ')
 const defaultFlow=roles.includes('Health interoperability lead')?['Source records','Profile mapping','Reconciliation','Accepted exchanges']:roles.includes('Data engineering lead')?['Source datasets','Transformations','Quality controls','Published data products']:['Buyer requirements','Workstream delivery','Acceptance tests','Operational handover']
 const files=[...(p.attachments||[])]
 const management='The program director will maintain a deliverable register for '+r.subtitle+'. Each workstream will name an accountable lead, record dependencies and notify the director of unresolved decisions. The director will issue a status report covering completed work, risks and decisions required from the buyer. Proposed workstreams include '+roles.join(', ')+'.'
 const acceptance='For each requirement, we will agree the demonstration, expected result and required evidence with '+r.subtitle+'. The workstream lead will log actual results, return exceptions for correction and repeat the check. We will deliver the evidence register for acceptance and record outstanding actions at handover.'
 const terms=plan.offer?'Our proposed price for '+r.title+' is '+fmt(plan.offer)+'. The attached schedule allocates this amount across '+r.schedule.length+' components. All amounts are stated in '+r.currency+'.':''
 showDesk('Build proposal',`<h3>${esc(r.title)}</h3><p>Confirm the buyer’s required structure and edit all proposed commitments. The workbook distributes the planned offer proportionally by delivery cost. Role names will be visible. Keep internal rates and margin out of all external fields.</p>
 <div class="hero">${r.schedule.length?r.schedule.map(([k,v])=>'<p><b>'+esc(k)+'</b> · '+fmt(v)+'</p>').join('')+'<strong>Total offer · '+fmt(plan.offer)+'</strong>':'Set the capture plan and labor rates in the pipeline before preparing volumes.'}</div>
 <form id="volumeForm"><div class="split">${input('company','Legal bidder name',p.company,'text',true)}${input('contact','Authorized proposal contact',p.contact,'text',true)}</div>
 ${input('summary','Executive summary · proposed buyer outcomes',p.summary||summary,'long',true)}
 ${input('architecture','Solution diagram · input, processing, validation and output, one line each, 32 characters maximum',(p.architecture||defaultFlow).join('\n'),'long',true)}
 ${input('acceptance','Technical verification and handover',p.acceptance||acceptance,'long',true)}
 ${input('management','Staffing, local delivery and governance',p.management||management,'long',true)}
 ${input('terms','Commercial terms · confirm validity, taxes, milestones and exclusions',p.terms||terms,'long',true)}
 <h3>Volume assignments</h3><p>Check each row. Move any financial content out of technical and business volumes.</p>
 ${r.matrix.map((x,i)=>'<label>R'+(i+1)+' · '+esc(r.experts[i].role)+' · '+esc(x.body.slice(0,130))+'<select class="allocation">'+['Technical','Business','Commercial'].map(v=>'<option '+((p.volumes?.[i]||r.experts[i].volume)===v?'selected':'')+'>'+v+'</option>').join('')+'</select></label>').join('')}
 ${input('instructions','Internal checklist · mandatory templates, annexes, signatures, page limits and submission rules',p.instructions,'long',true)}
 <h3>Required forms and signed annexes</h3><p>Only external PDFs. Preserve the exact required filename. Up to 12 PDFs, 2 MB each. All files here will be included in the package.</p><input id="annex" type="file" multiple accept=".pdf"><div id="annexList"></div>
 <label class="check"><input type="checkbox" required>I checked this proposed price allocation, content and volume structure.</label>
 <button class="primary">Prepare review volumes</button></form>`)
 function listFiles(){
  $('annexList').innerHTML=files.map((f,i)=>'<div><a href="/market/file/'+f.key+'">'+esc(f.name)+'</a><button type="button" data-drop="'+i+'">Remove</button></div>').join('')
  desk.querySelectorAll('[data-drop]').forEach(b=>b.onclick=()=>{files.splice(Number(b.dataset.drop),1);listFiles()})
 }
 listFiles()
 $('annex').onchange=e=>protect(async()=>{
  const submit=$('volumeForm').querySelector('.primary');submit.disabled=true
  try{for(const file of e.target.files){
   if(file.size>2000000||!file.name.toLowerCase().endsWith('.pdf'))throw Error('Select a PDF under 2 MB.')
   const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file)})
   const f=await market({op:'annex',ext:'pdf',data});files.push({key:f.key,name:file.name});listFiles()
  }}finally{submit.disabled=false}
 })
 $('volumeForm').onsubmit=e=>{e.preventDefault();protect(async()=>{
 action='publication';await sync({id:r.id,attachments:JSON.stringify(files),...Object.fromEntries(new FormData(e.target)),volumes:[...desk.querySelectorAll('.allocation')].map(x=>x.value).join(','),confirmed:'yes'})
 leaveDesk()},e.submitter)}
}
async function specialists(r){
 const open=r.matrix.map((x,i)=>x.response?null:i+1).filter(Boolean).slice(0,100)
 if(!open.length){showDesk('Specialist drafts','All rows have responses. Use the proposal assistant for revisions.');return}
 const get=n=>call('/advisor?subject='+r.id+'&number='+n)
 const a=await get(open[0])
 showDesk('Specialist drafts',`<h3>${esc(r.title)}</h3><p>Each selected row uses one request with the full requirement and any checked evidence. Specialists are AI roles. They cannot certify eligibility, set prices or approve a bid. ${a.remaining} requests remaining today.</p><select id="route">${Object.keys(a.providers).map(k=>'<option value="'+k+'">'+esc(a.providers[k])+'</option>').join('')}</select><div id="picks"></div><div id="consent"></div><div id="progress"></div>`)
 const selections=[]
 for(const n of open.slice(0,a.remaining)){
  const src=n===open[0]?a:await get(n)
  if(!$('picks'))return
  if(src.rev!==state.rev)throw Error('Refresh this workspace first.')
  const role=r.experts[n-1],keys=Object.keys(src.sources).filter(k=>/^E/.test(k))
  $('picks').insertAdjacentHTML('beforeend','<div class="result">'+check('pick'+n,'R'+n+' · '+role.role,true)+'<p>'+esc(src.sources.R)+'</p><small>'+esc(role.guide)+'</small>'+keys.map(k=>check(n+k,k+' · '+src.sources[k])).join('')+'<div id="job'+n+'"></div></div>')
  selections.push({n,keys})
 }
 if(!selections.length){$('progress').textContent='No daily requests remaining.';return}
 $('consent').innerHTML=check('permit','I authorize sending the selected requirements and checked evidence to the chosen model.')+'<button class="primary" id="draftAll">Generate selected drafts</button>'
 const ticked=k=>desk.querySelector('[name="'+k+'"]').checked
 desk.onchange=e=>{if($('draftAll')&&e.target.name!=='permit')desk.querySelector('[name=permit]').checked=false}
 $('draftAll').onclick=()=>protect(async()=>{
 if(!ticked('permit'))throw Error('Confirm source selection first.')
 const selected=selections.filter(({n})=>ticked('pick'+n))
 if(!selected.length)throw Error('Choose a requirement.')
 const jobs={},provider=$('route').value,view=$('progress')
 desk.querySelectorAll('input,select').forEach(x=>x.disabled=true)
 $('consent').innerHTML='Keep this view open. Review all outputs before adding drafts.'
 for(const {n,keys} of selected){
  if(view!==$('progress'))return
  const out=$('job'+n)
  try{
   out.textContent='Generating…'
   const {job}=await call('/advisor',{subject:r.id,number:n,rev:state.rev,mode:'draft',provider,sources:['R',...keys.filter(k=>ticked(n+k))],consent:true})
   let item
   do{await new Promise(done=>setTimeout(done,1300));if(view!==$('progress'))return;item=await call('/advisor?job='+job)}while(['queued','running'].includes(item.state))
   if(!item.result){out.textContent=item.state;continue}
   jobs[n]=job
   out.innerHTML='<pre>'+esc(item.result.answer)+'</pre>'+item.result.citations.map(c=>'<p>'+esc(c.source+' · '+c.quote)+'</p>').join('')+check('keep'+n,'Add as unapproved draft')
  }catch(e){out.textContent=e.message}
 }
 view.innerHTML='<button id="keep" class="primary">Add reviewed selections to matrix</button>'
 $('keep').onclick=()=>protect(async()=>{
  const retained=Object.fromEntries(Object.entries(jobs).filter(([n])=>ticked('keep'+n)))
  if(!Object.keys(retained).length)throw Error('Select at least one draft to add.')
  action='compose';await sync({id:r.id,jobs:JSON.stringify(retained)});leaveDesk()
 },$('keep'))
 },$('draftAll'))
}
