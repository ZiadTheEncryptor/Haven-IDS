// In-memory only. A new chat discards pending replies and the selected alert.
const roku = (() => {
  const el = id => document.getElementById('roku'+id)
  let generation=0, alertId=null, previous='', scope='', enabled=false, busy=false
  const reduced=matchMedia('(prefers-reduced-motion: reduce)')
  let lastHigh=0,warnings=new Set(),until=0
  function observe(s,initial){
    const high=s.role==='user'?null:s.priority
    const warned=(s.sensors||[]).filter(item=>item.audit?.some(a=>/^(Credential on a plaintext|Unencrypted link|Configuration unreadable)/.test(a)))
    const added=warned.find(item=>!warnings.has(item.id))
    const fresh=high&&high.id>lastHigh
    warnings=new Set(warned.map(i=>i.id))
    lastHigh=Math.max(lastHigh,high?.id||0)
    const notice=el('Notice')
    if(!el('Panel').hidden||!el('Notify').checked||initial){notice.hidden=true;return}
    if(!notice.hidden && (notice.dataset.high?String(high?.id)!==notice.dataset.high:!warnings.has(notice.dataset.sensor)))notice.hidden=true
    if(Date.now()<until||(!fresh&&!added))return
    until=Date.now()+60000
    notice.dataset.high=fresh?String(high.id):''
    notice.dataset.sensor=fresh?'':added.id
    notice.textContent=fresh?'High alert · '+high.device+' — Investigate':'New connection warning · Review devices'
    notice.hidden=false
    notice.onclick=()=>{
      reset(fresh?high.id:null)
      open(true)
      ask(fresh?'Investigate this device':'Investigate my devices')
    }
  }
  function navigate(result){
    const dest=result.page
    if(dest==='pdf'){
      const link=document.querySelector('a[href="/api/report.pdf"]')
      if(link&&!link.hidden)link.click()
      return
    }
    if(dest==='alerts'){
      document.getElementById('q').value=''
      const level=document.getElementById('level')
      level.value=result.level
      level.dispatchEvent(new Event('change'))
    }
    const hash=dest==='alerts'?'traffic':dest==='traffic'&&state.role==='user'?'streams':dest
    if(['traffic','streams','responses','lab','home'].includes(hash)){
      location.hash=hash
      open(false)
    }
  }
  function proposal(box,item,current){
    const confirm=document.createElement('button'),cancel=document.createElement('button')
    confirm.dataset.proposal='yes'
    cancel.dataset.proposal='yes'
    confirm.textContent='Confirm '+item.label+' · #'+item.id
    cancel.textContent='Cancel'
    cancel.onclick=()=>{confirm.remove();cancel.remove()}
    confirm.onclick=async()=>{
      if(generation!==current||state.role!=='admin')return
      confirm.disabled=cancel.disabled=true
      try{
        if(item.action==='active'){
          await api('device/restore?device='+encodeURIComponent(item.device)+'&alert='+item.id+'&expected='+item.revision,{})
        }else{
          const a=await api('roku/review?aid='+item.id)
          if(generation!==current||a.device!==item.device)return
          await api('response/'+item.id+'?state='+item.action+'&pending_only=true',{})
        }
        if(generation!==current)return
        message('Roku',item.label+' · #'+item.id+' saved to Response log.')
        alertId=null
        el('Context').hidden=true
        await refresh()
      }catch(err){if(generation===current)message('Roku',err.message)}
      finally{confirm.remove();cancel.remove()}
    }
    box.append(confirm,cancel)
  }
  async function typeReply(box,text){
    const body=box.lastElementChild,log=el('Log')
    const words=text.match(/\s*\S+\s*/gu)||[]
    const start=performance.now(),duration=Math.min(2200,words.length*46)
    box.classList.remove('rokuThinking')
    box.classList.add('rokuWriting')
    let shown=0
    while(box.isConnected){
      const follow=log.scrollHeight-log.scrollTop-log.clientHeight<42
      const done=reduced.matches||document.hidden||el('Panel').hidden||performance.now()-start>=duration
      const count=done?words.length:Math.ceil(words.length*(performance.now()-start)/duration)
      if(done||count>shown){
        body.textContent=done?text:words.slice(0,count).join('')
        shown=count
        if(follow)log.scrollTop=log.scrollHeight
      }
      if(done)break
      await new Promise(resolve=>setTimeout(resolve,30))
    }
    box.classList.remove('rokuWriting')
    box.removeAttribute('aria-busy')
  }
  function message(label,text,mine=false){
    const box=document.createElement('div'),tag=document.createElement('b'),body=document.createElement('div')
    box.className=mine?'rokuMine':'rokuReply'
    tag.textContent=label
    body.dir='auto'
    body.textContent=text
    box.append(tag,body)
    el('Log').append(box)
    el('Log').scrollTop=el('Log').scrollHeight
    return box
  }
  function pending(value){
    busy=value
    el('Send').disabled=value
    el('Ideas').querySelectorAll('button').forEach(b=>b.disabled=value)
  }
  function reset(id=null){
    generation++
    previous=''
    alertId=id
    pending(false)
    el('Input').value=''
    el('Log').replaceChildren()
    el('Context').hidden=!id
    el('Context').textContent=id?'Alert #'+id+' · New chat clears this context':''
    const prompts=id?['Explain this alert','Why this severity?','Investigate this device']:['Riskiest device?','My devices','How does Haven work?']
    el('Ideas').querySelectorAll('button').forEach((b,i)=>b.textContent=prompts[i])
    if(!id){
      const hint=document.createElement('div')
      hint.id='rokuHint'
      hint.textContent='Ask about anything'
      el('Log').append(hint)
    }
  }
  function note(){
    el('Note').textContent=enabled?'Local first · Gemini may receive complex questions and selected alert summaries. Keep private details out.':'Local answers · Gemini unavailable.'
  }
  function sync(s){
    const key=JSON.stringify([s.name,s.spaceId])
    const on=!!s.channels?.available && s.role!=='viewer'
    const initial=scope!==key||on!==enabled
    if(initial){
      lastHigh=until=0
      el('Notify').checked=localStorage.getItem('rokuNotice:'+key)!=='off'
      scope=key
      enabled=on
      reset()
      note()
    }
    observe(s,initial)
  }
  el('Notify').onchange=()=>localStorage.setItem('rokuNotice:'+scope,el('Notify').checked?'on':'off')
  function open(show){
    el('Notice').hidden=true
    el('Panel').hidden=!show
    el('Launch').hidden=show
    el('Launch').setAttribute('aria-expanded',String(show))
    el(show?'Input':'Launch').focus()
    el('Log').scrollTop=el('Log').scrollHeight
  }
  async function ask(question,stage=null){
    question=question.trim()
    if(!question||busy)return
    const current=generation
    el('Input').value=''
    el('Hint')?.remove()
    el('Log').querySelectorAll('[data-proposal]').forEach(b=>b.remove())
    message('You',question,true)
    const thinking=message('Roku','')
    thinking.classList.add('rokuThinking')
    el('Log').scrollTop=el('Log').scrollHeight
    thinking.setAttribute('aria-busy','true')
    thinking.lastElementChild.setAttribute('aria-label','Thinking')
    const pause=new Promise(resolve=>setTimeout(resolve,reduced.matches?0:440))
    pending(true)
    try{
      const request={question,alert:alertId,previous}
      let result=stage
        ? {source:'Router',answer:(await api('router/guide?stage='+stage,{})).text.replace(/^Gemini · /,'')}
        : await api('roku',request)
      for(let attempt=0;result.retryMs&&attempt<2;attempt++){
        if(generation!==current)return
        await new Promise(resolve=>setTimeout(resolve,result.retryMs))
        if(generation!==current)return
        result=await api('roku',request)
      }
      if(generation!==current)return
      await pause
      if(generation!==current)return
      thinking.lastElementChild.removeAttribute('aria-label')
      previous=result.focus || ''
      if(result.focus && !stage && !alertId && !result.focus.startsWith('guide:')){
        const ideas=['Why?',result.focus.startsWith('sensor:')?'My devices':'Should I isolate it?','Last hour summary']
        el('Ideas').querySelectorAll('button').forEach((b,i)=>b.textContent=ideas[i])
      }
      await typeReply(thinking,result.answer)
      if(current!==generation)return
      if(result.page)navigate(result)
      if(result.retryable||result.retryMs){
        const retry=document.createElement('button')
        retry.textContent=/[ء-ي]/.test(question)?'جرّب تاني':'Try again'
        retry.onclick=()=>{
          if(current!==generation||busy)return
          retry.remove()
          ask(question)
        }
        thinking.append(retry)
      }
      if(result.proposal)proposal(thinking,result.proposal,current)
      if(result.reference){
        const source=document.createElement('small')
        source.textContent=result.reference
        thinking.append(source)
      }
      if(result.review){
        const button=document.createElement('button')
        button.textContent='Review alert #'+result.review
        button.onclick=async()=>{
          try{
            const alert=await api('roku/review?aid='+result.review)
            if(generation===current){open(false);reviewAlert(alert)}
          }catch(err){if(generation===current)toast(err.message)}
        }
        thinking.append(button)
      }
      el('Log').scrollTop=el('Log').scrollHeight
    }catch(err){
      if(generation===current){thinking.remove();message('Roku',err.message)}
    }finally{if(generation===current)pending(false)}
  }
  el('Form').onsubmit=e=>{e.preventDefault();ask(el('Input').value)}
  el('Ideas').onclick=e=>{if(e.target.tagName==='BUTTON')ask(e.target.textContent)}
  el('Launch').onclick=()=>open(true)
  el('Close').onclick=()=>open(false)
  el('Clear').onclick=()=>{reset();el('Input').focus()}
  el('Panel').onkeydown=e=>{if(e.key==='Escape')open(false)}
  return {sync,router(stage){
    reset()
    open(true)
    return ask('How do I connect my router to Haven through Home Assistant? Walk me through it step by step.',stage)
  },alert(id){
    reset(id)
    open(true)
    return ask('Why did this alert fire and what should I do next?')
  }}
})()
