// In-memory only. A new chat discards pending replies and the selected alert.
const roku = (() => {
  const el = id => document.getElementById('roku'+id)
  let generation=0, alertId=null, previous='', scope='', enabled=false, busy=false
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
    const prompts=id?['Explain this alert','Why this severity?','What should I check?']:['How does Haven work?','Risk scores','Connect devices']
    el('Ideas').querySelectorAll('button').forEach((b,i)=>b.textContent=prompts[i])
    message('Roku',id?'Ask about this alert, its severity or the next safe step.':'Hi, I’m Roku. Ask me about Haven, your devices or an alert. I can explain actions but can’t change anything.')
  }
  function note(){
    el('Note').textContent=el('Cloud').checked?'Google receives your question, last Gemini question and selected alert summary. Never include secrets or personal details.':enabled?'Local answers only. No data sent to Google.':'Local help · Enable Gemini in Settings if available.'
  }
  function sync(s){
    const key=JSON.stringify([s.name,s.spaceId])
    const on=!!s.channels?.ai && s.role!=='viewer'
    if(scope!==key||on!==enabled){
      scope=key
      enabled=on
      el('Cloud').disabled=!on
      el('Cloud').checked=on
      reset()
      note()
    }
  }
  function open(show){
    el('Panel').hidden=!show
    el('Launch').hidden=show
    el('Launch').setAttribute('aria-expanded',String(show))
    el(show?'Input':'Launch').focus()
    el('Log').scrollTop=el('Log').scrollHeight
  }
  async function ask(question){
    question=question.trim()
    if(!question||busy)return
    const current=generation,cloud=el('Cloud').checked
    el('Input').value=''
    message('You',question,true)
    const thinking=message('Roku','Thinking…')
    pending(true)
    try{
      const result=await api('roku',{question,alert:alertId,cloud,previous:cloud?previous:''})
      if(generation!==current)return
      thinking.remove()
      previous=result.source==='Gemini'&&el('Cloud').checked?question:''
      message('Roku · '+result.source,result.answer)
    }catch(err){
      if(generation===current){thinking.remove();message('Roku',err.message)}
    }finally{if(generation===current)pending(false)}
  }
  el('Cloud').onchange=()=>{previous='';note()}
  el('Form').onsubmit=e=>{e.preventDefault();ask(el('Input').value)}
  el('Ideas').onclick=e=>{if(e.target.tagName==='BUTTON')ask(e.target.textContent)}
  el('Launch').onclick=()=>open(true)
  el('Close').onclick=()=>open(false)
  el('Clear').onclick=()=>{reset();el('Input').focus()}
  el('Panel').onkeydown=e=>{if(e.key==='Escape')open(false)}
  return {sync,alert(id){reset(id);open(true)}}
})()
