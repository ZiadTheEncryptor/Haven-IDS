const units={temperature:'°C',humidity:'%',battery:'%',power:'W',voltage:'V',pressure:'Pa',light:'lx',state:''}
Object.assign(units,{energy:'kWh',current:'A',co2:'ppm',pm25:'µg/m³',pm10:'µg/m³',moisture:'%',brightness:'%',speed:'%',motion:'',door:'',leak:'',smoke:'',distance:'m',rssi:'dBm',gas:'ppm'})
const sensorEl=id=>document.getElementById(id)
Object.assign(units,{lock:'',camera:'',valve:'',presence:'',cleaning:''})
function openNetworkControl(sensor,enabled){
  const dialog=sensorEl('networkDialog'), apply=sensorEl('networkApply')
  const title=enabled?(sensor.control==='block'?'Block network access':'Isolate device'):'Restore network access'
  sensorEl('networkTitle').textContent=title
  sensorEl('networkTarget').textContent=sensor.name+' · '+sensor.entity
  sensorEl('networkMessage').textContent=''
  const password=sensorEl('networkPassword')
  const cancel=sensorEl('networkCancel')
  cancel.onclick=()=>dialog.close()
  dialog.onclose=()=>{password.value=''}
  dialog.oncancel=e=>{if(apply.disabled)e.preventDefault()}
  sensorEl('networkForm').onsubmit=async e=>{
    e.preventDefault()
    if(apply.disabled)return
    cancel.disabled=apply.disabled=true
    try{
      await api('router/'+encodeURIComponent(sensor.id),{enabled,password:password.value,target:sensor.policyTarget||''})
      dialog.close()
      toast('Home Assistant reports the policy switch '+(enabled?'ON':'OFF')+'.')
      await refresh()
    }catch(err){sensorEl('networkMessage').textContent=err.message}
    finally{password.value='';cancel.disabled=apply.disabled=false}
  }
  dialog.showModal()
}
let routerCheck=0,routerVersion=0
async function refreshRouter(force=false){
  if(!state||state.role==='viewer'||state.spaceId==='empty')return
  if(!force&&Date.now()<routerCheck)return
  const version=++routerVersion
  routerCheck=Date.now()+60000
  const cards=sensorEl('policyCards')
  try{
    const result=await api('router')
    if(version!==routerVersion)return
    sensorEl('routerForget').hidden=!result.saved
    sensorEl('routerSave').textContent=result.saved?'Check and replace':'Check and save'
    routerMode=result.controls.length?'controls':result.connected?'monitoring':result.saved?'offline':'setup'
    const n=result.controls.length
    const trackers=result.devices.filter(x=>x.present===true)
    const presence=sensorEl('presenceSummary')
    presence.hidden=!trackers.length
    presence.textContent='Reported home by your hub · '+trackers.map(x=>x.name||x.id).join(' · ')
    const message=n?'Connected · '+n+' router policies available':result.connected?
      'Monitoring connected · no network control policies available.':result.saved?
      'Saved hub unavailable or no compatible policies. Check the connection.':
      'No supported connection found. Open Settings → Router connection.'
    sensorEl('routerState').textContent=sensorEl('routerSummary').textContent=message
    await refreshHubs(state,result.devices)
    cards.replaceChildren()
    for(const item of result.controls){
      if(state.sensors.some(s=>s.entity===item.id&&s.id===item.hub))continue
      const card=document.createElement('article')
      card.className='card'
      const title=document.createElement('h3')
      title.textContent=item.name||item.id
      const label=document.createElement('p')
      label.textContent=item.id
      card.append(title,label)
      for(const enabled of [true,false]){
        const button=document.createElement('button')
        button.textContent=enabled?(item.control==='block'?'Block network access':'Isolate device'):'Restore network access'
        button.onclick=()=>openNetworkControl({id:item.hub,name:title.textContent,entity:item.id,policyTarget:item.id,control:item.control},enabled)
        card.append(button)
      }
      cards.append(card)
    }
  }catch(err){
    if(version!==routerVersion)return
    cards.replaceChildren()
    sensorEl('routerState').textContent=sensorEl('routerSummary').textContent='Router connection unavailable.'
  }
}
sensorEl('routerSettings').addEventListener('toggle',()=>{
  if(!sensorEl('routerSettings').open)return
  const hosts=(state.nearby||[]).filter(x=>x.mode==='Home Assistant').map(x=>x.host)
  sensorEl('routerHosts').replaceChildren(...hosts.map(x=>new Option(x,x)))
  refreshRouter(true)
})
async function saveRouter(forget){
  const form=sensorEl('routerSetup'),error=form.querySelector('[role=alert]')
  const token=sensorEl('routerToken')
  error.textContent=''
  sensorEl('routerSave').disabled=sensorEl('routerForget').disabled=true
  try{
    await api(forget?'router/forget':'router',forget?{}:{mode:'Home Assistant',tls:true,
      host:sensorEl('routerHost').value.trim(),secret:token.value.trim()})
    form.reset()
    await refreshRouter(true)
  }catch(err){error.textContent=err.message}
  finally{token.value='';sensorEl('routerSave').disabled=sensorEl('routerForget').disabled=false}
}
sensorEl('routerSetup').onsubmit=e=>{e.preventDefault();saveRouter(false)}
sensorEl('routerForget').onclick=()=>saveRouter(true)
function renderSensors(s){
  refreshRouter()
  sensorEl('routerInfo').textContent=!s.router?'Waiting for Windows discovery':
    !s.router.connected?'No supported gateway detected':
    [s.router.medium,s.router.model||'Gateway detected · model not advertised',s.router.ap?'Access point · '+s.router.ap:''].filter(Boolean).join(' · ')
  sensorEl('physical').hidden=s.role==='viewer'
  const cards=sensorEl('sensorCards')
  cards.replaceChildren()
  for(const sensor of s.sensors){
    const card=document.createElement('div')
    card.className='card'
    const add=(tag,text)=>{
      const el=document.createElement(tag)
      el.textContent=text
      card.append(el)
      return el
    }
    const latest=sensor.history[0], streaming=latest && Date.now()/1000-latest.ts<15
    add('b',sensor.name)
    const wifi=sensor.enabled!==undefined
    const status=wifi?(sensor.connection==='Receiving'?(streaming?'Live':'Last reading'):sensor.connection):(streaming?'Live':latest?'Last reading':'Waiting')
    add('p',sensor.transport+' · '+status)
    if(sensor.audit)add('p','Connection review · '+sensor.audit.join(' · '))
    if(latest){
      for(const [key,value] of Object.entries(latest.values)){
        const binary={state:['Off','On'],motion:['Clear','Motion'],door:['Closed','Open'],leak:['Dry','Wet'],smoke:['Clear','Detected'],
          lock:['Unlocked','Locked'],camera:['Idle','Active'],valve:['Closed','Open'],presence:['Away','Home'],cleaning:['Idle','Cleaning']}
        add('div',key+'  '+(binary[key]?.[value]??Number(value.toFixed(3))+' '+units[key])).className='reading'
      }
      add('p',time(latest.ts))
      const key=Object.keys(latest.values)[0]
      const values=sensor.history.map(r=>r.values[key]).filter(Number.isFinite).reverse()
      if(values.length>1){
        const low=Math.min(...values),high=Math.max(...values)
        const canvas=add('canvas','')
        canvas.width=480;canvas.height=90
        const ctx=canvas.getContext('2d')
        ctx.strokeStyle=getComputedStyle(document.documentElement).getPropertyValue('--mint').trim();ctx.lineWidth=3;ctx.beginPath()
        values.forEach((v,i)=>ctx.lineTo(4+472*i/(values.length-1),high===low?45:84-78*(v-low)/(high-low)))
        ctx.stroke()
        add('p',key+' · '+low+' – '+high+' '+units[key]+' · '+values.length+' samples')
      }
    }
    if(sensor.control){
      add('p','Router policy · '+sensor.entity)
      add('button',sensor.control==='block'?'Block network access':'Isolate device').onclick=()=>openNetworkControl(sensor,true)
      add('button','Restore network access').onclick=()=>openNetworkControl(sensor,false)
    }
    add('button',s.role==='user'?(sensor.enabled?'Block readings':'Restore readings'):(sensor.enabled?'Pause':'Resume')).onclick=async()=>{
      await api('wifi/'+sensor.id+'/'+(sensor.enabled?'pause':'resume'),{})
      await refresh()
    }
    add('button','Remove').onclick=async()=>{
      if(!confirm('Remove this sensor and its saved readings?'))return
      await api('sensors/'+sensor.id+'/remove',{})
      await refresh()
    }
    cards.append(card)
  }
}

for(const [metric,unit] of Object.entries(units)){
  sensorEl('wifiMetric').add(new Option(metric+(unit?' ('+unit+')':''),metric))
}
function clearEntities(){
  sensorEl('entities').replaceChildren(new Option('Choose an entity',''))
}
let nearbySnapshot=''
async function refreshHubs(s,devices){
  const linked=s.sensors.some(x=>x.enabled&&x.transport==='Wi-Fi · Home Assistant')
  const row=sensorEl('savedHub'),select=sensorEl('savedEntities')
  if(!linked&&!devices.length){row.hidden=true;select.replaceChildren();return}
  const items=[...devices]
  if(linked){
    const known=new Set(devices.map(x=>x.hub+'/'+x.id))
    for(const x of await api('wifi/saved')){
      if(!known.has(x.hub+'/'+x.id)&&!x.id.startsWith('switch.haven_'))items.push(x)
    }
  }
  if(state.name!==s.name)return
  const selected=select.value
  select.replaceChildren(...items.map(x=>new Option((x.name||x.id)+' ('+x.id+')',x.hub+'/'+x.id)))
  if([...select.options].some(o=>o.value===selected))select.value=selected
  row.hidden=!items.length
}
sensorEl('linkSaved').onclick=async()=>{
  const [uid,entity]=sensorEl('savedEntities').value.split('/')
  await api('wifi/saved/'+uid+'/link?target='+encodeURIComponent(entity),{})
  await refresh()
  toast('Device linked')
}
async function scanNearby(automatic=false){
  const button=sensorEl('scan')
  button.disabled=true
  button.textContent='Scanning…'
  routerCheck=0
  try{
    await api('wifi/scan',{})
    await new Promise(resolve=>setTimeout(resolve,8000))
    nearbySnapshot=''
    if(state && sensorEl('login').hidden)await refresh()
  }catch(error){if(automatic===true)sensorEl('nearStatus').textContent=error.message;else toast(error.message)}
  finally{button.disabled=false;button.textContent='Scan again'}
}
sensorEl('scan').onclick=scanNearby
sensorEl('cancelPair').onclick=()=>{wifiMode();sensorEl('wifiPanel').hidden=true}
function updateNearby(s){
  const snapshot=JSON.stringify(s.nearby)
  if(snapshot===nearbySnapshot)return
  nearbySnapshot=snapshot
  const list=sensorEl('nearList')
  list.replaceChildren()
  sensorEl('nearStatus').textContent=s.nearby===null?'Wi-Fi helper unavailable. Check Windows startup.':
    s.nearby.length?'Choose your device to link it.':
    'Listening for compatible announcements. No devices announced yet.'
  for(const device of s.nearby||[]){
    const button=document.createElement('button')
    button.textContent=device.mode+' · '+device.host
    button.onclick=()=>{
      sensorEl('wifiMode').value=device.mode
      wifiMode()
      sensorEl('wifiHost').value=device.host
      sensorEl('wifiName').value=device.mode+' '+device.host.split('.').at(-1)
      sensorEl('wifiPanel').hidden=false
      sensorEl('pairTitle').textContent='Link '+button.textContent
      sensorEl('wifiStatus').textContent=device.mode==='Home Assistant'?'Enter a token and load your devices.':
        device.mode==='MQTT'?'Enter your exact state topic.':'Confirm the switch channel and connect.'
      sensorEl('wifiPanel').scrollIntoView({block:'nearest'})
    }
    list.append(button)
  }
}
function wifiHint(){
  const mode=sensorEl('wifiMode').value,tls=sensorEl('wifiTls').checked
  const port=mode==='MQTT'?(tls?8883:1883):mode==='Shelly'?(tls?443:80):8123
  sensorEl('wifiHint').textContent='Port '+port+' · '+(tls?'The certificate must be trusted and match the IP.':'Unencrypted connection. Use only on a trusted private network. Credentials may be exposed.')
}
function wifiMode(){
  const mode=sensorEl('wifiMode').value,ha=mode==='Home Assistant',mqtt=mode==='MQTT'
  sensorEl('wifiUserLabel').hidden=sensorEl('fieldLabel').hidden=!mqtt
  sensorEl('haRow').hidden=!ha
  sensorEl('metricLabel').hidden=!ha&&!mqtt
  sensorEl('hostHint').textContent=ha?'Home Assistant IP':mqtt?'MQTT broker IP':'Shelly device IP'
  sensorEl('secretHint').textContent=ha?'Home Assistant access token':'Password (optional)'
  sensorEl('targetHint').textContent=ha?'Entity ID':mqtt?'Exact MQTT state topic':'Switch channel (0–3)'
  sensorEl('wifiTarget').placeholder=ha?'sensor.bedroom_temperature':mqtt?'home/livingroom/status':'0'
  for(const key of ['wifiSecret','wifiUser','wifiField','wifiTarget','wifiHost','wifiName'])sensorEl(key).value=''
  if(mode==='Shelly')sensorEl('wifiTarget').value='0'
  sensorEl('wifiMetric').value='auto'
  sensorEl('wifiTls').checked=mode!=='Shelly'
  sensorEl('wifiStatus').textContent=''
  clearEntities()
  wifiHint()
}
function settings(){
  const field=id=>sensorEl('wifi'+id).value.trim()
  return {name:field('Name'),mode:field('Mode'),host:field('Host'),target:field('Target'),
          username:field('User'),secret:sensorEl('wifiSecret').value,metric:field('Metric'),
          field:field('Field'),tls:sensorEl('wifiTls').checked}
}
sensorEl('wifiMode').onchange=wifiMode
sensorEl('wifiTls').onchange=wifiHint
sensorEl('wifiHost').oninput=()=>{clearEntities();sensorEl('wifiSecret').value=''}
sensorEl('wifiSecret').oninput=clearEntities
sensorEl('entities').onchange=e=>{
  sensorEl('wifiTarget').value=e.target.value
  if(e.target.value)sensorEl('wifiName').value=e.target.selectedOptions[0].dataset.display.slice(0,48)
}
async function wifiAction(button,listing){
  const status=sensorEl('wifiStatus')
  button.disabled=true
  status.textContent='Connecting…'
  try{
    const data=settings()
    const result=await api(listing?'wifi/list':'wifi',data)
    if(listing){
      clearEntities()
      for(const item of result){
        const option=new Option(item.name+' ('+item.id+')',item.id)
        option.dataset.display=item.name||item.id
        sensorEl('entities').add(option)
      }
      status.textContent=result.length+' entities found'
    }else{
      wifiMode()
      sensorEl('wifiPanel').hidden=true;toast('Device saved')
      await refresh()
    }
  }catch(e){status.textContent=e.message.includes('object Object')?'Check the settings and field lengths.':e.message}
  finally{button.disabled=false}
}
sensorEl('loadEntities').onclick=e=>wifiAction(e.target,true)
sensorEl('wifiLink').onclick=e=>wifiAction(e.target,false)
wifiMode()

function renderStreams(sensors){
  const active=sensors.filter(x=>x.enabled)
  const rate=x=>x.history.filter(r=>r.ts>Date.now()/1000-60).length
  const stats=[['Linked devices',sensors.length],['Monitoring enabled',active.length],
    ['Readings · last minute',sensors.reduce((n,x)=>n+rate(x),0)]]
  sensorEl('kpis').innerHTML=stats.map(([label,n])=>
    '<div class="card"><span>'+label+'</span><div class="number">'+n+'</div></div>').join('')
  const target=sensorEl('streams')
  target.replaceChildren()
  if(!sensors.length)target.textContent='Connect a Wi-Fi device from Home to see its readings.'
  for(const x of sensors){
    const card=document.createElement('article')
    card.className='card'
    const title=document.createElement('h3')
    title.textContent=x.name
    const summary=document.createElement('p')
    summary.textContent=(x.enabled?x.connection:'Blocked in Haven')+' · '+rate(x)+' readings in the last minute'
    const button=document.createElement('button')
    button.textContent=x.enabled?'Block readings':'Restore readings'
    button.onclick=async()=>{
      await api('wifi/'+x.id+'/'+(x.enabled?'pause':'resume'),{})
      await refresh()
    }
    card.append(title,summary,button)
    for(const r of x.history.slice(0,5)){
      const row=document.createElement('p')
      row.textContent=time(r.ts)+' · '+Object.entries(r.values).map(([key,value])=>key+' '+value+(units[key]||'')).join(' · ')
      card.append(row)
    }
    target.append(card)
  }
}

let routerMode='setup'
const stages={
  setup:'No compatible hub is linked. Start with identifying the router integration and prerequisites.',
  offline:'A linked hub is unavailable. Start with connectivity, HTTPS certificate and token checks.',
  monitoring:'Monitoring works but control policies are missing. Explain how to verify support and distinguish telemetry from access controls.',
  controls:'Policies are available. Explain how to verify client identity and restore the same policy without testing on live devices.'
}
sensorEl('openGemini').onclick=async()=>{
  const prompt='Explain in Egyptian Arabic, step by step, how to connect my own router to Haven through Home Assistant. '+stages[routerMode]+
    ' Haven Settings → Router connection accepts a private Home Assistant IPv4 address and token over verified HTTPS on port 8123. Only dedicated switch.haven_block_DEVICE and switch.haven_isolate_DEVICE router policies work. ON restricts and OFF restores. Never request credentials or suggest disconnecting clients. Ask for model only if needed. Explain what to do if unsupported.'
  const out=sensorEl('guideAnswer')
  try{
    await navigator.clipboard.writeText(prompt)
    out.textContent='Prompt copied. Paste it in Gemini and press Send.'
  }catch{out.textContent=prompt}
  window.open('https://gemini.google.com/app','_blank','noopener,noreferrer')
}
sensorEl('routerGuide').onclick=async()=>{
  const btn=sensorEl('routerGuide'),out=sensorEl('guideAnswer')
  btn.disabled=true
  out.textContent='Preparing setup instructions…'
  try{out.textContent=(await api('router/guide?stage='+routerMode,{})).text}
  catch(err){out.textContent=err.message}
  finally{btn.disabled=false}
}
