function assistant(row){
 const dialog=$('assistant'),body=$('assistBody')
 const button=(text,handler)=>{const b=node('button',text);b.type='button';b.onclick=handler;return b}
 const select=(entries)=>{const s=node('select');for(const [id,title] of entries)s.add(new Option(title,id));return s}
 const field=(name,control)=>{const l=node('label',name);l.append(control);return l}
 const number=select(row.matrix.map((x,i)=>[String(i+1),(i+1)+' · '+x.body.slice(0,80)]))
 const options=node('section')
 let generation=0,timer
 dialog.onclose=()=>{clearTimeout(timer);generation++}
 body.replaceChildren(field('Requirement',number),options)
 dialog.showModal()
 async function api(path,data){
  const res=await fetch('/advisor'+path,{method:data?'POST':'GET',headers:{'Content-Type':'application/json'},body:data?JSON.stringify(data):undefined,cache:'no-store'})
  if(!res.ok)throw Error(({402:'An active plan is required.',403:'Check model access and consent.',409:'The workspace changed. Refresh and try again.',422:'Verify the solicitation and load its current requirements first.',429:'Daily workspace limit reached.'})[res.status]||'Assistance unavailable.')
  return res.json()
 }
 async function load(){
  const gen=++generation
  options.replaceChildren(node('p','Reading workspace sources…'))
  try{
   const data=await api('?subject='+encodeURIComponent(row.id)+'&number='+number.value)
   if(gen!==generation)return
   if(data.rev!==state.rev)throw Error('Refresh the workspace before requesting a draft.')
   const provider=select(Object.entries(data.providers))
   const mode=select([['draft','Draft a response'],['critique','Review a draft'],['questions','Clarification questions'],['translate_en','Translate requirement to English'],['translate_fr','Translate requirement to French'],['translate_pt','Translate requirement to Portuguese'],['translate_ar','Translate requirement to Arabic']])
   options.replaceChildren(field('Model',provider),field('Task',mode),node('p',data.remaining+' of '+data.limit+' requests remaining today. Only checked text is included.'))
   const inputs=[]
   for(const [id,value] of Object.entries(data.sources)){
    const input=node('input');input.type='checkbox';input.value=id;input.checked=input.disabled=id==='R'
    const label=node('label');label.append(input,document.createTextNode(' '+id+' · '+value));options.append(label);inputs.push(input)
   }
   const confirm=node('input');confirm.type='checkbox'
   const consent=node('label');consent.append(confirm,document.createTextNode(' I am authorized to send the checked sources to this model.'))
   const status=node('div')
   const reset=()=>{confirm.checked=false}
   for(const element of [...inputs,mode,provider])element.onchange=reset
   mode.onchange=()=>{reset();for(const i of inputs)if(i.value!=='R'){i.disabled=mode.value.startsWith('translate_');if(i.disabled)i.checked=false}}
   const submit=button('Request assistance',async()=>{
    if(!confirm.checked){status.textContent='Confirm the source selection first.';return}
    const sources=inputs.filter(x=>x.checked).map(x=>x.value)
    if(mode.value==='critique'&&!sources.includes('D')){status.textContent='Select an existing response (D) for critique.';return}
    for(const x of [number,provider,mode,confirm,submit,...inputs])x.disabled=true
    try{
     const task=await api('',{subject:row.id,number:Number(number.value),provider:provider.value,mode:mode.value,sources,rev:data.rev,consent:true})
     async function poll(){
      try{
       const item=await api('?job='+task.job)
       if(generation!==gen)return
       status.textContent=({queued:'Queued for the model worker…',running:'Waiting for the model…',stale:'Workspace or access changed. Refresh first.',unavailable:'Endpoint unavailable after retries.',withheld:'No usable answer. Check model output and source quotations.',expired:'The draft expired.'})[item.state]||''
       if(['running','queued'].includes(item.state)){timer=setTimeout(poll,1500);return}
       if(item.result){
        status.append(node('h3','Review before use'),node('p',item.model+' · Quotes matched. Check each claim yourself.'),node('pre',item.result.answer))
        for(const ref of item.result.citations)status.append(node('p',ref.source+' · '+ref.quote))
        if(item.mode==='draft')status.append(button('Open in response editor',()=>{
         if(selected!==row.id||state.rev!==data.rev){status.textContent='Refresh first.';return}
         dialog.close();document.querySelector('.actions [data-act=evidence]').click()
         const n=form.elements.namedItem('number');n.value=number.value;n.dispatchEvent(new Event('input'))
         form.elements.namedItem('response').value=item.result.answer
         form.elements.namedItem('proof').value=''
         const link=node('input');link.type='hidden';link.name='assistance';link.value=task.job
         $('inputs').append(link)
         n.readOnly=true
        }))
       }
       number.disabled=false
       status.append(button('New request',load))
      }catch(e){status.textContent=e.message}
     }
     if(generation===gen)await poll()
    }catch(e){status.textContent=e.message;number.disabled=false;status.append(button('Start over',load))}
   })
   options.append(consent,submit,status)
  }catch(e){options.textContent=e.message}
 }
 number.onchange=load
 load()
}
