function authorityMenu(value){
 return '<label>Procurement source<select name="kind" id="authorityKind">'+Object.entries(state.registration_guides).map(([k,v])=>'<option value="'+k+'" '+(value===k?'selected':'')+'>'+esc(v[0])+'</option>').join('')+'</select></label><section id="guide" class="hero"></section>'
}
function guidance(){
 const update=()=>{
  const [title,url,summary]=state.registration_guides[$('authorityKind').value]
  $('guide').innerHTML='<strong>'+esc(title)+'</strong><p>'+esc(summary)+'</p>'+(url?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">Official guidance ↗</a>':'')
 }
 $('authorityKind').onchange=update;update()
}
function regStatus(x){
 const days=Math.ceil((Date.parse(x.expiry+'T00:00Z')-Date.now())/86400000)
 if(x.revoked)return 'Revoked'
 if(days<0)return 'Expired'
 if(x.mode==='pending')return 'Pending'
 if(x.mode==='sam'&&(Date.now()-Date.parse(x.checked+'T00:00Z'))>=86400000*8)return 'Recheck SAM'
 return (x.mode==='sam'?'SAM record matched':'Manual evidence')+(days<=30?' · renew or recheck soon':'')
}
function regLabel(x){return [x.company,x.authority,x.reference,x.expiry,regStatus(x)].join(' · ')}
function registry(kind='sam',r=null){
 showDesk('Supplier registrations',`<p>Use the legal bidding entity. Follow the source’s official process first. Store evidence references only. Never enter passwords, API keys, bank details or personal identity documents.</p>
 ${r?'<button id="resume">Return to submission checks</button>':''}
 ${state.admin?'<h3>Saved searches and open pursuits</h3><p>Check each individual buyer. A record in the same category may cover a different authority.</p>'+state.registration_tasks.map(x=>'<button type="button" data-source="'+esc(x.kind)+'">'+esc(state.registration_guides[x.kind]?.[0]||x.kind)+' · '+esc(x.status)+'</button>').join(''):''}
 <form id="regForm">${authorityMenu(kind)}${state.admin?`<div class="split">
 ${input('company','Exact legal bidder',r?.publication?.company,'text',true)}
 ${input('authority','Issuing agency and portal',r?.subtitle,'text',true)}
 <label>Verification method<select name="mode" id="method"><option value="pending">Pending registration</option><option value="manual">Admin checked official evidence</option><option value="sam">Query SAM.gov by UEI</option></select></label>
 ${input('reference','Vendor ID, UEI or application reference','','text',true)}
 ${input('expiry','Expiry or next verification date','','date',true)}
 ${input('owner','Internal owner','','text',true)}</div>
 ${input('evidence','Official evidence reference or application tracking record','','text',true)}
 <button class="primary">Save record</button>`:'<p>Ask a workspace administrator to record the evidence.</p>'}</form>
 ${state.admin?'<h3>Organization records</h3>'+state.registrations.map(x=>'<div class="result"><b>'+esc(regLabel(x))+'</b><p>'+esc(x.owner)+' · '+esc(x.evidence)+' · '+esc(x.checked)+'</p>'+(!x.revoked?'<button type="button" data-revoke="'+x.id+'">Revoke</button>':'')+'</div>').join(''):''}`)
 guidance()
 if(r)$('resume').onclick=()=>clearBid(state.rows.find(y=>y.id===r.id))
 if(!state.admin)return
 desk.querySelectorAll('[data-source]').forEach(b=>b.onclick=()=>{$('authorityKind').value=b.dataset.source;$('authorityKind').onchange();$('guide').scrollIntoView()})
 $('method').onchange=()=>{$('expiry').disabled=$('method').value==='sam'}
 $('regForm').onsubmit=e=>{e.preventDefault();protect(async()=>{
 const fields=Object.fromEntries(new FormData(e.target))
 action='register';await sync(fields);registry(fields.kind,r)
 },e.submitter)}
 desk.querySelectorAll('[data-revoke]').forEach(b=>b.onclick=()=>protect(async()=>{
 const reason=prompt('Why is this registration no longer valid? This will invalidate linked releases.')
 if(!reason)return
 action='revoke';await sync({reason,record:b.dataset.revoke});registry(kind,r)
 },b))
}
$('registry').onclick=()=>protect(async()=>{await sync();registry()},$('registry'))
function reviewRows(r){
 const lessons=r.debriefs.length?'<h3>Prior debriefs for this buyer</h3>'+r.debriefs.map(x=>'<p><strong>'+esc(x.outcome)+' · '+esc(x.name)+'</strong><br>'+esc(x.lesson)+'</p>').join(''):''
 return lessons+(r.improvements.map(x=>'<p><b>R'+x.row+' · '+esc(x.factor)+'</b> '+(x.weight?' · weight '+x.weight+' · '+x.quality+'/5':'')+'<br>'+esc(x.actions.join(' · '))+'</p>').join('')||'<p>No automatic flags. Verify every claim against source evidence.</p>')
}
function clearBid(r){
 const prior=state.clearances[r.id]||{},kind=prior.kind||r.issuer_type
 showDesk('Submission checks',`<h3>${esc(r.title)}</h3>
 <p>Use the latest solicitation and addenda. A search result is not proof that a supplier can bid. Do not submit a test bid.</p>
 <div class="hero">${esc(r.capture.issues.join(' · ')||'Base proposal checks complete')}<br>${esc(r.registration_gaps.join(' · ')||'Access review recorded')}</div>
 <details><summary>Where to improve the response</summary>${reviewRows(r)}</details>
 <form id="bidCheck">${authorityMenu(kind)}
 <button id="manageRecords" type="button">Manage registrations</button>
 <h3>Evidence for this event</h3>
 ${state.registrations.filter(x=>!x.revoked&&x.mode!=='pending').map(x=>check('use_'+x.id,regLabel(x),prior.records?.includes(x.id))).join('')}
 ${input('exception','Only when registration is explicitly unnecessary · cite the exact exception and authority',prior.exception)}
 <div class="split">${input('company','Legal bidder',r.publication?.company||prior.company,'text',true)}
 ${input('primary','Exact primary agency and portal name from the selected record',prior.authority||r.subtitle,'text',true)}
 ${input('submitter','Named authorized submitter',prior.submitter,'text',true)}
 ${input('route','Exact portal and event ID or delivery address',prior.route||r.capture.plan.channel,'text',true)}
 ${input('reference','Current submission instructions and amendment reference',prior.reference||r.capture.plan.reference,'text',true)}</div>
 ${input('access','Access check · invitation, correct role, event visibility, deadline zone, file limits or physical delivery arrangements',prior.access,'long',true)}
 ${input('eligibility','Eligibility evidence · mandatory qualifications, pre-bid steps, partner commitments and bid security if required',prior.eligibility,'long',true)}
 ${input('challenge','Strongest reason an evaluator could reject or downgrade this response',prior.challenge,'long',true)}
 ${input('resolution','How the team resolved it · cite a response section, proof and acceptance measure',prior.resolution,'long',true)}
 <label class="check"><input type="checkbox" required>I independently verified the latest solicitation, registration evidence and submitter access. I reviewed the buyer’s scoring factors and resolved material objections.</label>
 <button class="primary">Record checks</button></form>`)
 guidance()
 $('manageRecords').onclick=()=>registry($('authorityKind').value,r)
 $('bidCheck').onsubmit=e=>{e.preventDefault();protect(async()=>{
 const f=new FormData(e.target)
 const records=state.registrations.filter(x=>f.has('use_'+x.id)).map(x=>x.id).join(',')
 action='clearance';await sync({...Object.fromEntries(f),records,id:r.id,confirmed:'yes'})
 leaveDesk()
 },e.submitter)}
}
function registrationTools(r){
 if(!r.actions.includes('sign'))return
 const info=node('details'),target=$('panel').querySelector('.actions')
 info.innerHTML='<summary>Evaluator priorities · '+r.improvements.length+'</summary><p>Unrated rows first, then weight × remaining rating points. Check the buyer’s actual evaluation method.</p>'+reviewRows(r)
 target.before(info)
 const b=node('button',state.admin?'Submission checks':'Registration guidance')
 b.onclick=()=>state.admin?clearBid(r):registry(r.issuer_type)
 target.prepend(b)
 const warning=node('p',r.registration_gaps.join(' · ')||'Submission access checked · review again after any changes')
 target.before(warning)
}
