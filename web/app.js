const $ = id => document.getElementById(id)
const time = t => new Date(t*1000).toLocaleString()
const pct = n => (100*n).toFixed(1)+'%'
let page=1,response_page=1, state, timer, version=0
const glyphs={
 home:'M3 10 12 3l9 7v11h-6v-7H9v7H3Z',
 lab:'m12 2 9 5v10l-9 5-9-5V7Zm-9 5 9 5 9-5m-9 5v10M8 5l9 5',
 traffic:'M2 12h5l3-8 4 16 3-8h5',
 responses:'M4 4v6h6M4 10a9 9 0 1 1 1 7m7-10v6l3 2',
 risk:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6ZM8 12l3 3 5-6',
 alerts:'M12 3 2 21h20L12 3Zm0 6v5m0 3v.4',
 camera:'M2 6h13v12H2ZM15 10l7-4v12l-7-4Z',
 plug:'M8 3v6m8-6v6M5 9h14v2a7 7 0 0 1-14 0Zm7 9v4',
 light:'M9 18h6m-6 3h6M9 15C9 12 5 12 5 8a7 7 0 1 1 14 0c0 4-4 4-4 7Z',
 device:'M5 5h14v14H5ZM9 9h6v6H9ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3',
 sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2M7 12a5 5 0 1 0 10 0 5 5 0 1 0-10 0',
 moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
 download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
 evaluate:'M3 3v18h18M8 16v-5m5 5V5m5 11V9'
}
const icon=k=>'<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+(glyphs[k]||glyphs.device)+'"/></svg>'
const root=document.documentElement
function theme(light){
  root.dataset.theme=light?'light':'dark'
  $('theme').innerHTML=icon(light?'moon':'sun')
  $('theme').title='Switch to '+(light?'dark':'light')+' theme'
  $('theme').setAttribute('aria-label',$('theme').title)
}
theme(false)
$('theme').onclick=async()=>{
  const light=root.dataset.theme!=='light'
  if(state&&state.role!=='viewer'){
    $('theme').disabled=true
    try{await api('theme?value='+(light?'light':'dark'),{})}
    finally{$('theme').disabled=false}
  }
  theme(light)
  if(state?.events&&$('plot').offsetWidth)plot(state)
}
for(const link of $('pages').children){
  link.insertAdjacentHTML('afterbegin',icon(link.hash.slice(1)))
}
for(const action of document.querySelectorAll('.workspaceBar a,#evaluate'))
  action.insertAdjacentHTML('afterbegin',icon(action.id||'download'))
const token=name=>getComputedStyle(root).getPropertyValue('--'+name).trim()
function toast(message) {
  $('toast').textContent=message
  $('toast').hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>$('toast').hidden=true,3500)
}
// Only a reload may reuse the tab selector. New and restored tabs start clean.
const tabKey='haven.tab'
const resetCode=location.hash.match(/^#reset=([A-Z2-9]{16})$/)?.[1]
if(resetCode)history.replaceState(null,'',location.pathname)
const reloadId=!resetCode && performance.getEntriesByType('navigation')[0]?.type==='reload'
  ? sessionStorage.getItem(tabKey) : null
if(!reloadId)sessionStorage.removeItem(tabKey)
const tabHeaders={'X-Haven-Tab':reloadId||crypto.randomUUID(),'X-Lab':'1'}
const spaceKey='haven.space'
if(!reloadId)sessionStorage.removeItem(spaceKey)
if(reloadId && sessionStorage.getItem(spaceKey))tabHeaders['X-Haven-Space']=sessionStorage.getItem(spaceKey)
function switchSpace(id){
  if(state.spaceId===id)return
  sessionStorage.setItem(spaceKey,id)
  location.reload()
}
$('discussionLab').onclick=()=>switchSpace('discussion')
let resetting=false
$('resetLab').onclick=()=>{
  $('resetText').value=''
  $('resetError').textContent=''
  $('resetConfirm').disabled=true
  $('resetDialog').showModal()
}
$('resetCancel').onclick=()=>$('resetDialog').close()
$('resetDialog').oncancel=e=>{if(resetting)e.preventDefault()}
$('resetText').oninput=()=>$('resetConfirm').disabled=resetting||$('resetText').value!=='RESET'
$('resetConfirm').onclick=async()=>{
  if(resetting||$('resetText').value!=='RESET')return
  resetting=$('resetText').disabled=$('resetConfirm').disabled=$('resetCancel').disabled=true
  try{
    await api('discussion/reset',{confirm:$('resetText').value})
    location.reload()
  }catch(err){
    resetting=$('resetText').disabled=$('resetConfirm').disabled=$('resetCancel').disabled=false
    $('resetError').textContent=err.message
  }
}
$('spaceList').onchange=e=>{if(e.target.value)switchSpace(e.target.value)}
let editingSpace=null
function openSpaceForm(mode){
  const selected=state.spaces.find(x=>x.id===state.spaceId)
  if(mode!=='create'&&!selected)return
  editingSpace={mode,id:selected?.id,title:selected?.title}
  const removing=mode==='delete'
  $('spaceForm').reset()
  $('spaceError').textContent=''
  $('newSpaceTitle').textContent=removing?'Delete workspace?':mode==='rename'?'Rename workspace':'New workspace'
  $('spaceDescription').textContent=removing?
    'Permanently delete “'+selected.title+'” and all its devices, readings, imported data, alerts and saved connections? This cannot be undone.':
    mode==='rename'?'Your devices and history will stay in this workspace.':'Start with an empty workspace. You can switch back at any time.'
  $('spaceNameLabel').hidden=$('spaceName').disabled=removing
  $('spaceName').value=mode==='rename'?selected.title:''
  $('createSpace').textContent=removing?'Delete workspace':mode==='rename'?'Save name':'Create workspace'
  $('createSpace').classList.toggle('danger',removing)
  $('spaceDialog').showModal()
  if(removing)$('cancelSpace').focus()
  else $('spaceName').select()
}
$('newSpace').onclick=()=>openSpaceForm('create')
$('renameSpace').onclick=()=>openSpaceForm('rename')
$('deleteSpace').onclick=()=>openSpaceForm('delete')
$('cancelSpace').onclick=()=>$('spaceDialog').close()
$('spaceDialog').oncancel=e=>{if($('createSpace').disabled)e.preventDefault()}
$('spaceForm').onsubmit=async e=>{
  e.preventDefault()
  const {mode,id,title}=editingSpace
  $('spaceError').textContent=''
  $('cancelSpace').disabled=$('createSpace').disabled=true
  try{
    if(mode==='delete'){
      await api('workspaces/'+id+'/delete',{title,confirmed:true})
      const remaining=state.spaces.filter(x=>x.id!==id)
      const next=remaining.find(x=>x.id==='personal')||remaining[0]
      if(next)switchSpace(next.id)
      else{sessionStorage.removeItem(spaceKey);location.reload()}
    }else if(mode==='rename'){
      await api('workspaces/'+id+'/rename',{title:$('spaceName').value})
      $('spaceDialog').close()
      await refresh()
      toast('Workspace renamed')
    }else{
      const result=await api('workspaces',{title:$('spaceName').value})
      switchSpace(result.id)
    }
  }catch(err){$('spaceError').textContent=err.message}
  finally{$('cancelSpace').disabled=$('createSpace').disabled=false}
}
let spaceSnapshot=''
function renderSpaces(s){
  $('adminSpaces').hidden=s.role==='viewer'
  $('resetLab').hidden=s.role!=='admin'||s.spaceId!=='discussion'
  $('discussionLab').hidden=s.role!=='admin'
  $('discussionLab').setAttribute('aria-pressed',String(s.spaceId==='discussion'))
  const named=s.spaces
  const snapshot=JSON.stringify(named)
  if(snapshot!==spaceSnapshot){
    spaceSnapshot=snapshot
    $('spaceList').replaceChildren(new Option('Select workspace',''),...named.map(x=>new Option(x.title,x.id)))
    $('spaceList').options[0].disabled=true
    $('spaceList').hidden=!named.length
  }
  const current=s.spaces.find(x=>x.id===s.spaceId)
  $('renameSpace').hidden=$('deleteSpace').hidden=!current
  $('spaceList').value=current?.id||''
  $('spaceList').classList.toggle('current',!!current)
  $('spaceHeading').textContent=current?.title||'Your private workspace'
  $('overview').textContent=current?.title||'Home overview'
  $('spaceHint').textContent=s.personal?'Devices, imports and reports stay in this workspace.':'Original devices, alerts and reports'
}
window.addEventListener('pagehide',()=>{
  $('spaceDialog').close()
  $('emailSettings').close()
  $('main').hidden=true
  $('modal').close()
  hidePasswords()
})
window.addEventListener('pageshow',e=>{
  if(e.persisted){sessionStorage.removeItem(tabKey);location.reload()}
})
for(const link of document.querySelectorAll('a[href^="/api/"]')){
  link.onclick=async e=>{
    e.preventDefault()
    const r=await fetch(link.href,{headers:tabHeaders})
    if(!r.ok)throw Error('Download unavailable. Check your session.')
    const a=document.createElement('a')
    a.href=URL.createObjectURL(await r.blob())
    a.download=link.pathname.split('/').pop()
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }
}
async function api(route, body) {
  const response=await fetch('/api/'+route,body===undefined?{headers:tabHeaders}:{
    method:'POST',headers:{...tabHeaders,'Content-Type':'application/json'},body:JSON.stringify(body)})
  if(response.status===401)sessionStorage.removeItem(tabKey)
  if(response.status===401 && state){location.reload();throw Error("Sign in again")}
  if(response.status===401){menu(false);$("navBox").hidden=true;wifiMode();$('login').hidden=false;$('main').hidden=$('logout').hidden=true;$('identity').textContent='';$('modal').close()}
  if(response.status===404 && route.startsWith('state?') && tabHeaders['X-Haven-Space'] && !($('spaceDialog').open && $('createSpace').disabled)){sessionStorage.removeItem(spaceKey);location.reload();throw Error('Workspace unavailable.')}
  if(!response.ok){
    const detail=(await response.json()).detail
    throw Error(typeof detail==='string'?detail:'Check the required fields and try again.')
  }
  return response.json()
}
window.onunhandledrejection=e=>toast(e.reason.message)
let signup=false
function hidePasswords(){
  $('showPassword').checked=false
  $('password').type=$('confirm').type='password'
  $('capsWarning').hidden=true
}
$('showPassword').onchange=()=>{
  $('password').type=$('confirm').type=$('showPassword').checked?'text':'password'
}
for(const event of ['keydown','keyup']){
  document.addEventListener(event,e=>{
    if(!$('recovery').hidden)$('resetCaps').hidden=!e.getModifierState('CapsLock')
    if(!$('login').hidden)$('capsWarning').hidden=!e.getModifierState('CapsLock')
  })
}
$('login').oninput=()=>{$('authError').textContent=''}
function authMode(create){
  hidePasswords()
  $('forgot').hidden=create
  $('emailLabel').hidden=$('email').disabled=!create
  if(!create)$('email').value=''
  signup=create
  $('heading').textContent=create?'Create account':'Welcome to Haven'
  $('intro').textContent=create?'Start with an empty workspace for your own devices and datasets.':'Sign in to monitor your smart home.'
  $('signupFields').hidden=$('nameHelp').hidden=$('confirm').disabled=!create
  $('password').autocomplete=create?'new-password':'current-password'
  $('password').value=$('confirm').value=$('authError').textContent=''
  $('submitAuth').textContent=create?'Create account':'Sign in'
  $('switchAuth').textContent=create?'Back to sign in':'Create account'
}
$('switchAuth').onclick=()=>authMode(!signup)
$('login').onsubmit=async e=>{
  e.preventDefault()
  const name=$('name').value.trim(), password=$('password').value
  $('authError').textContent=''
  $('forgot').disabled=$('submitAuth').disabled=$('switchAuth').disabled=true
  try{
    if(signup){
      if(!/^[a-zA-Z0-9_.-]{3,30}$/.test(name))throw Error($('nameHelp').textContent)
      if([...password].length<8 || !/[A-Z]/.test(password) || !/[\p{P}\p{S}]/u.test(password))throw Error($('rules').textContent)
      if(password!==$('confirm').value)throw Error('Passwords do not match.')
      await api('register',{name,password,email:$('email').value.trim()})
      authMode(false)
      toast('Account created. Sign in to verify your email.')
      $('password').focus()
      return
    }
    await api('login',{name,password})
    sessionStorage.setItem(tabKey,tabHeaders['X-Haven-Tab'])
    hidePasswords()
    $('password').value=''
    await refresh()
    if(state.role!=='viewer'&&state.spaceId!=='empty')scanNearby(true)
  }catch(error){$('authError').textContent=error.message}
  finally{$('forgot').disabled=$('submitAuth').disabled=$('switchAuth').disabled=false}
}
function resetStep(hasCode,notice){
  $('login').hidden=true
  $('password').value=$('confirm').value=''
  $('recovery').hidden=false
  $('resetTitle').textContent=hasCode?'Reset password':'Forgot password?'
  $('resetIntro').textContent=notice||(hasCode?'Enter the single-use code from your email. It expires in 15 minutes.':'Enter the email address linked to your account.')
  $('requestLabel').hidden=$('requestEmail').disabled=hasCode
  $('resetFields').hidden=$('resetFields').disabled=!hasCode
  $('resetSubmit').textContent=hasCode?'Change password':'Send reset email'
  $('changeStep').textContent=hasCode?'Request another code':'I have a code'
  $('resetError').textContent=$('newPassword').value=$('newConfirm').value=$('code').value=''
  $('showNew').checked=false
  $('newPassword').type=$('newConfirm').type='password'
  $('resetCaps').hidden=true
  $(hasCode?'code':'requestEmail').focus()
}
function backToLogin(){
  $('recovery').reset()
  $('recovery').hidden=true
  authMode(false)
  $('login').hidden=false
  $('name').focus()
}
$('showNew').onchange=()=>{
  $('newPassword').type=$('newConfirm').type=$('showNew').checked?'text':'password'
}
$('forgot').onclick=()=>resetStep(false)
$('backLogin').onclick=backToLogin
$('changeStep').onclick=()=>resetStep($('resetFields').hidden)
$('recovery').onsubmit=async e=>{
  e.preventDefault()
  $('resetError').textContent=''
  $('backLogin').disabled=$('changeStep').disabled=$('resetSubmit').disabled=true
  try{
    if($('resetFields').hidden){
      await api('forgot',{email:$('requestEmail').value.trim()})
      resetStep(true,'If this email is linked to an account, a code will arrive shortly. It expires in 15 minutes.')
    }else{
      const password=$('newPassword').value
      if(password!==$('newConfirm').value)throw Error('Passwords do not match.')
      await api('reset',{code:$('code').value.trim(),password})
      backToLogin()
      toast('Password changed. Sign in with your new password.')
    }
  }catch(err){$('resetError').textContent=err.message}
  finally{$('backLogin').disabled=$('changeStep').disabled=$('resetSubmit').disabled=false}
}
$('settings').onclick=()=>{resetEmailForm();$('emailSettings').showModal()}
$('closeSettings').onclick=()=>$('emailSettings').close()
function toggleChange(){
  for(const key of ['currentPass','changedPass','repeatPass']){
    $(key).type=$('revealChange').checked?'text':'password'
  }
}
$('revealChange').onchange=toggleChange
for(const event of ['keydown','keyup']){
  $('changePassword').addEventListener(event,e=>{
    $('changeCaps').hidden=!e.getModifierState('CapsLock')
  })
}
for(const details of $('emailSettings').querySelectorAll('details')){
  details.ontoggle=()=>{
    if(details.open)return
    if(details.id==='passwordDetails')clearPassForm()
    const form=details.querySelector('form')
    form.reset()
    form.querySelector('[role=alert]').textContent=''
    toggleChange()
    $('changeCaps').hidden=true
  }
}
$('emailSettings').onclose=()=>{
  $('pairCode').textContent=''
  clearPassForm()
  for(const details of $('emailSettings').querySelectorAll('details'))details.open=false
  resetEmailForm()
  $('settingsStatus').textContent=''
}
let passStage='normal',passTicket='',passRevision=0,firstAddress=''
function showPassStage(stage){
  passStage=stage
  const normal=stage==='normal',send=stage==='send',verify=stage==='verify'
  $('normalPassword').hidden=$('currentPass').disabled=!normal
  $('settingsReset').hidden=normal
  $('settingsCodeRow').hidden=$('settingsCode').disabled=!verify
  $('passwordPair').hidden=$('changedPass').disabled=$('repeatPass').disabled=send||verify
  $('forgotBack').hidden=normal
  $('forgotRestart').hidden=!verify&&stage!=='reset'
  $('passwordSubmit').textContent=send?'Send code':verify?'Verify code':'Save new password'
  $('changeError').textContent=''
  $('forgotHint').textContent=send?'Send a reset code to '+state.accountEmail+'?':
    verify?'Enter the code sent to '+firstAddress+'. It expires in 15 minutes.':'Code verified. Choose a new password.'
  $('changeCaps').hidden=true
}
function clearPassForm(){
  passRevision++
  passTicket=firstAddress=''
  $('changePassword').reset()
  toggleChange()
  $('passwordSubmit').disabled=false
  showPassStage('normal')
}
function beginRecovery(){
  if(!state.emailVerified){
    $('addressDetails').open=true
    $('settingsStatus').textContent=''
    return
  }
  clearPassForm()
  showPassStage('send')
  $('passwordSubmit').focus()
}
$('settingsForgot').onclick=$('forgotRestart').onclick=beginRecovery
$('forgotBack').onclick=clearPassForm
$('changePassword').onsubmit=async e=>{
  e.preventDefault()
  const revision=passRevision
  $('changeError').textContent=$('settingsStatus').textContent=''
  $('passwordSubmit').disabled=true
  try{
    if(passStage==='send'){
      firstAddress=state.accountEmail
      await api('account/forgot',{})
      if(revision!==passRevision)return
      showPassStage('verify')
      $('settingsCode').focus()
      return
    }
    if(passStage==='verify'){
      const result=await api('account/forgot/verify',{code:$('settingsCode').value.trim()})
      if(revision!==passRevision)return
      passTicket=result.ticket
      $('settingsCode').value=''
      showPassStage('reset')
      $('changedPass').focus()
      return
    }
    const password=$('changedPass').value
    if(password!==$('repeatPass').value)throw Error('Passwords do not match.')
    if(passStage==='reset')await api('account/forgot/reset',{ticket:passTicket,password})
    else await api('account/password',{current:$('currentPass').value,new:password})
    sessionStorage.removeItem(tabKey)
    sessionStorage.setItem('haven.changed','yes')
    location.reload()
  }catch(err){if(revision===passRevision)$('changeError').textContent=err.message}
  finally{if(revision===passRevision)$('passwordSubmit').disabled=false}
}
$('deliveryForm').onsubmit=async e=>{
  e.preventDefault()
  const form=e.target,button=form.querySelector('button'),error=form.querySelector('[role=alert]')
  error.textContent=''
  button.disabled=true
  try{
    await api('admin/mail',{deployment:$('mailSender').value.trim(),api_key:$('mailKey').value,password:$('mailConfirm').value})
    await refresh()
    $('delivery').open=false
    $('settingsStatus').textContent='Google Apps Script connected. You can now verify your account email.'
  }catch(err){error.textContent=err.message}
  finally{button.disabled=false;$('mailKey').value=$('mailConfirm').value=''}
}
async function channelChange(action){
  try{
    const result=await api('channels?action='+encodeURIComponent(action),{})
    $('pairCode').textContent=result.instruction||''
    $('settingsStatus').textContent=result.instruction?'':'Settings saved.'
  }catch(error){$('settingsStatus').textContent=error.message}
  await refresh()
}
$('aiToggle').onchange=e=>channelChange(e.target.checked?'gemini':'local')
$('tgLevel').onchange=e=>channelChange(e.target.value)
$('tgPair').onclick=()=>channelChange('pair')
$('tgConfirm').onclick=()=>channelChange('confirm')
$('tgUnlink').onclick=()=>channelChange('unlink')
$('securityEmail').onchange=async e=>{
  const input=e.target
  input.disabled=true
  try{
    await api('security-email?enabled='+input.checked,{})
    await refresh()
    $('settingsStatus').textContent=state.securityEmail?'High severity emails enabled.':'High severity emails off.'
  }catch(error){input.checked=state.securityEmail;$('settingsStatus').textContent=error.message}
  finally{input.disabled=false}
}
$('highPolicy').onchange=async e=>{
  const input=e.target
  input.disabled=true
  try{
    await api('response-policy?mode='+input.value,{})
    await refresh()
    toast('Response policy saved for this workspace')
  }catch(error){input.value=state.responseMode;toast(error.message)}
  finally{input.disabled=false}
}
let emailStep='',emailTicket='',emailRevision=0
function emailStage(step){
  emailStep=step
  const enter=step==='add'||step==='save'
  $('emailError').textContent=''
  $('passwordRow').hidden=$('bindSecret').disabled=step!=='request'
  $('codeRow').hidden=$('changeCode').disabled=step!=='verify'&&step!=='activate'
  $('emailRow').hidden=$('bindAddress').disabled=!enter
  if(step==='add')$('bindAddress').value=state.accountEmail||''
  $('emailCaption').textContent=step==='add'?'Email':'New email'
  $('restartEmail').hidden=step!=='verify'&&step!=='save'&&step!=='activate'
  $('emailHint').textContent={
    add:'Verify your email to enable password resets. Enter your email to receive a verification code.',
    activate:'Enter the 8-digit code sent to '+$('bindAddress').value+'. It expires in 10 minutes.',
    request:'Confirm your password to send a code to your current email.',
    verify:'Enter the code sent to your current email. It expires in 10 minutes.',
    save:'Enter your new address to verify it. Your old address stays active until then.'
  }[step]
  $('saveEmail').textContent={add:'Send verification code',activate:'Activate email',request:'Send verification code',verify:'Verify code',save:'Send verification code'}[step]
}
function resetEmailForm(){
  emailRevision++
  emailTicket=''
  $('bindEmail').reset()
  $('saveEmail').disabled=$('restartEmail').disabled=false
  if(state)emailStage(state.emailVerified?'request':'add')
}
$('addressDetails').addEventListener('toggle',()=>{if(!$('addressDetails').open)resetEmailForm()})
$('restartEmail').onclick=resetEmailForm
$('bindEmail').onsubmit=async e=>{
  e.preventDefault()
  const revision=emailRevision
  $('saveEmail').disabled=$('restartEmail').disabled=true
  $('settingsStatus').textContent=$('emailError').textContent=''
  try{
    if(emailStep==='activate'){
      await api('account/email/activate',{code:$('changeCode').value.trim()})
      if(revision!==emailRevision)return
      emailStep='done'
    }else if(emailStep==='request'){
      await api('account/email/request',{password:$('bindSecret').value})
      if(revision!==emailRevision)return
      emailStage('verify')
      $('changeCode').focus()
    }else if(emailStep==='verify'){
      const result=await api('account/email/verify',{code:$('changeCode').value.trim()})
      if(revision!==emailRevision)return
      emailTicket=result.ticket
      $('changeCode').value=''
      emailStage('save')
      $('bindAddress').focus()
    }else{
      const data={email:$('bindAddress').value.trim()}
      if(emailStep==='add')data.password=$('bindSecret').value
      else data.ticket=emailTicket
      await api('account/email',data)
      if(revision!==emailRevision)return
      $('changeCode').value=''
      emailStage('activate')
      $('changeCode').focus()
      return
    }
    if(emailStep==='done'){
      await refresh()
      if(revision!==emailRevision)return
      $('addressDetails').open=false
      $('settingsStatus').textContent='Email saved. Password reset codes will go to this address.'
    }
  }catch(err){
    if(revision===emailRevision){
      $('emailError').textContent=err.message
      if(err.message.startsWith('Confirm your Haven password'))$('passwordRow').hidden=$('bindSecret').disabled=false
    }
  }
  finally{
    if(revision===emailRevision){
      $('saveEmail').disabled=$('restartEmail').disabled=false
      $('bindSecret').value=''
    }
  }
}
$('logout').onclick=async()=>{await api('logout',{});sessionStorage.removeItem(tabKey);location.reload()}
$('close').onclick=()=>$('modal').close()
$('dockerLink').onclick=async()=>{
  if(state.dockerId){
    await api('docker/unlink',{})
    await refresh()
  }else{
    $('dockerForm').hidden=!$('dockerForm').hidden
    $('dockerToken').value=$('dockerError').textContent=''
  }
}
$('dockerForm').onsubmit=async e=>{
  e.preventDefault()
  $('verifyDocker').disabled=true
  try{
    await api('docker/link',{name:$('dockerName').value,password:$('dockerToken').value})
    $('dockerForm').hidden=true
    await refresh()
  }catch(err){$('dockerError').textContent=err.message}
  finally{$('dockerToken').value='';$('verifyDocker').disabled=false}
}
const desktopNav=matchMedia('(min-width:1120px)')
function menu(open){
  $('menuToggle').hidden=desktopNav.matches
  $('pages').hidden=!desktopNav.matches&&!open
  $('menuToggle').setAttribute('aria-expanded',String(open))
}
desktopNav.addEventListener('change',()=>{
  const hadFocus=$('navBox').contains(document.activeElement)
  menu(false)
  if(hadFocus)(desktopNav.matches?$('pages').querySelector('[aria-current]'):$('menuToggle'))?.focus()
})
menu(false)
$('menuToggle').onclick=()=>menu($('pages').hidden)
$('pages').onclick=()=>menu(false)
document.addEventListener('click',e=>{if(!$('navBox').contains(e.target))menu(false)})
$('navBox').onfocusout=e=>{if(e.relatedTarget&&!$('navBox').contains(e.relatedTarget))menu(false)}
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!desktopNav.matches&&!$('pages').hidden){menu(false);$('menuToggle').focus()}
})
function dateBoundary(id,next=false){
  const day=$(id).value
  if(!day)return 0
  const date=new Date(day+'T00:00:00')
  if(next)date.setDate(date.getDate()+1)
  return date.getTime()/1000
}
function logParams(){
  return {since:dateBoundary('logFrom'),until:dateBoundary('logTo',true),
    response_query:$('logSearch').value,danger:$('logDanger').value,action:$('logAction').value,oldest:$('logSort').value==='old'}
}
$('logSearch').oninput=$('logFilters').onchange=()=>{response_page=1;refresh()}
$('logClear').onclick=()=>{
  for(const el of $('logFilters').querySelectorAll('select,input'))el.value=''
  $('logSort').value='new'
  response_page=1
  refresh()
}
function showPage(){
  const links=[...$('pages').children]
  const active=links.find(a=>a.hash===location.hash&&!a.hidden)||links[0]
  for(const link of links){
    if(link===active)link.setAttribute('aria-current','page')
    else link.removeAttribute('aria-current')
  }
  const home=active.hash==='#home'
  $('overview').hidden=!home
  $('pageHeading').hidden=home
  $('pageHeading').textContent=active.textContent
  document.querySelectorAll('[data-page]').forEach(el=>el.hidden='#'+el.dataset.page!==active.hash)
  if(active.hash==='#traffic'&&state?.events)plot(state)
}
window.addEventListener('hashchange',()=>{showPage();window.scrollTo(0,0)})
window.addEventListener('resize',()=>{if(state?.events&&$('plot').offsetWidth)plot(state)})
$('trafficDevice').onchange=()=>plot(state)
function paginate(id,current,total,change){
  const box=$(id)
  const key=current+'/'+total
  if(box.dataset.key===key)return
  box.dataset.key=key
  box.replaceChildren()
  function add(label,n){
    const b=document.createElement('button')
    b.textContent=label
    b.disabled=n<1||n>total
    if(n===current)b.setAttribute('aria-current','page')
    b.onclick=async()=>{change(n);await refresh();$(id==='alertPages'?'priority':'actions').scrollIntoView({block:'nearest'})}
    box.append(b)
  }
  add('← Prev',current-1)
  const start=Math.max(1,Math.min(current-2,total-4))
  for(let i=start;i<=Math.min(total,start+4);i++)add(i,i)
  add('Next →',current+1)
  const hint=document.createElement('span')
  hint.textContent='Page '+current+' of '+total
  box.append(hint)
}
let runWatch
function checkRun(s){
  const last=runWatch?.event
  if(last&&(!s.devices.some(d=>d.device===last.device)||s.events.some(e=>e.id===last.id&&last.title&&!e.title))){
    runWatch=null
    $('scenarioResult').hidden=true
    $('scenarioReview').onclick=null
  }
  if(!runWatch||runWatch.event)return
  const e=s.events.find(e=>e.id>runWatch.after&&e.label===runWatch.name)
  if(!e&&Date.now()<runWatch.until)return
  $('run').disabled=false
  if(!e){
    $('scenarioText').textContent='No matching reading received. Check the device status and try again.'
    runWatch=null
    return
  }
  runWatch.event=e
  $('trafficDevice').value=e.device
  $('scenarioText').textContent=e.label+' · '+e.flow.rate.toFixed(1)+' packets/s · '+(e.title?e.severity+' alert #'+e.id:e.handled?'Alert #'+e.id+' · '+e.handled+' · See Response log':'No alert raised')
  const evidence=[e.result.rule&&'Signature',e.result.behavior&&'Behavior',e.result.ML&&'ML (RF + XGBoost)'].filter(Boolean)
  if(evidence.length)$('scenarioText').textContent+=' · Detected by '+evidence.join(' + ')
  const manual=s.responseMode==='manual'&&!e.handled
  if(manual)$('scenarioText').textContent+=' · Awaiting your decision.'
  $('scenarioReview').hidden=!manual&&!e.title
  $('scenarioReview').textContent=e.title?'Review alert':'Review event'
  $('scenarioReview').onclick=()=>{
    if(e.title)return reviewAlert(e)
    $('details').innerHTML=`<small>Event #${e.id}</small><h2>Manual review · ${e.device}</h2>
      <p>No detector flagged this sample. Block filters detected repeats of this attack. Isolate stops all lab traffic for this device.</p>
      <section><button data-action="blocked">Block</button><button data-action="isolated">Isolate</button></section>`
    bindResponse(e.id)
    $('modal').showModal()
  }
}
function plot(s){
  const pick=$('trafficDevice'), key=JSON.stringify(s.devices.map(d=>d.device))
  if(key!==pick.dataset.key){
    const old=pick.value
    pick.dataset.key=key
    pick.replaceChildren(new Option('All devices',''),...s.devices.map(d=>new Option(d.name,d.device)))
    pick.value=s.devices.some(d=>d.device===old)?old:''
  }
  checkRun(s)
  const rows=s.events.filter(e=>!pick.value||pick.value===e.device).reverse()
  const canvas=$('plot')
  const points=[]
  canvas.hidden=!rows.length
  $('legend').replaceChildren()
  $('feed').textContent=rows.length?time(rows[0].ts)+' → '+time(rows.at(-1).ts)+' · '+rows.length+' readings in order · last 60 observations':'Waiting for readings'
  if(!rows.length)return
  const w=canvas.width=canvas.offsetWidth*2
  canvas.height=420
  const c=canvas.getContext('2d')
  const device=s.devices.find(d=>d.device===pick.value)
  const peak=Math.max(4,Math.ceil(Math.max(device?.rate||0,...rows.map(e=>e.flow.rate))*1.1/4)*4)
  const height=rate=>386-354*rate/peak
  c.font='24px '+token('font')
  for(let i=0;i<=4;i++){
    const y=height(peak*i/4)
    c.strokeStyle=token('line');c.beginPath();c.moveTo(88,y);c.lineTo(w,y);c.stroke()
    c.fillStyle=token('mute');c.fillText(peak*i/4,4,y+7,78)
  }
  if(device){
    const y=height(device.rate)
    c.setLineDash([10,10]);c.lineWidth=3;c.strokeStyle=token('ink')
    c.beginPath();c.moveTo(88,y);c.lineTo(w,y);c.stroke();c.setLineDash([])
  }
  s.devices.forEach((d,i)=>{
    const last=rows.findLast(e=>e.device===d.device)
    if(!last)return
    const color='hsl('+((165+i*137)%360)+' 70% '+(root.dataset.theme==='light'?30:71)+'%)'
    const item=document.createElement('div'),name=document.createElement('b'),detail=document.createElement('p')
    name.textContent=d.name
    name.style.color=color
    detail.textContent='Latest '+last.flow.rate.toFixed(1)+' · Usual '+d.rate+' packets/s'
    item.append(name,detail)
    $('legend').append(item)
    c.strokeStyle=color;c.lineWidth=4;c.beginPath()
    rows.forEach((e,j)=>{
      if(e.device!==d.device)return
      const x=rows.length===1?w/2:110+(w-146)*j/(rows.length-1),y=height(e.flow.rate)
      const p={x,y,e,d,color}
      points.push(p)
      c.lineTo(x,y)
    })
    c.stroke()
  })
  points.sort((a,b)=>a.e.id-b.e.id)
  for(const {x,y,e,color} of points){
    c.fillStyle=color;c.beginPath();c.arc(x,y,6,0,Math.PI*2);c.fill()
  }
  for(const {x,y,e} of points){
    const selected=e.id===runWatch?.event?.id
    if(!e.title&&!selected)continue
    c.save();c.translate(x,y)
    if(selected){
      c.strokeStyle=token('ink');c.lineWidth=3;c.beginPath();c.arc(0,0,20,0,Math.PI*2);c.stroke()
      c.fillStyle=token('ink');c.textAlign=x>w/2?'right':'left'
      c.fillText('Run #'+e.id,x>w/2?-24:24,y<90?38:-24)
    }
    c.rotate(Math.PI/4);c.fillStyle=e.title?token('red'):token('ink');c.fillRect(-9,-9,18,18)
    c.restore()
  }

}
function render(s){
  // Polling replaces rows. Preserve keyboard focus only on the same action and record.
  const focused=document.activeElement
  const group=focused.closest('#alerts,#actions,#devices,#labDevices,#alertPages,#responsePages')
  const focusKey=focused.tagName==='BUTTON'?JSON.stringify([focused.dataset,focused.textContent]):null

  if(state && state.name!==s.name){location.reload();return}
  if(!state){
    theme(s.theme==='light')
    $('kind').replaceChildren(...Object.entries(s.kinds).map(([key,label])=>new Option(label+' · '+key,key)))
  }
  $('dockerIdentity').textContent=s.dockerId?'Docker Hub · '+s.dockerId:''
  $('dockerLink').textContent=s.dockerId?'Unlink Docker Hub':'Link Docker Hub'
  $('settings').hidden=false
  $('linkedNotice').textContent=s.accountEmail?'Account email · '+s.accountEmail:'No account email yet'
  $('delivery').hidden=s.role!=='admin'
  $('deliveryTitle').textContent=s.mailReady?'Google Apps Script · Connected':'Set up Google Apps Script email delivery'
  const ch=s.channels||{}
  $('channels').hidden=s.role==='viewer'
  $('aiToggle').checked=!!ch.ai
  $('aiToggle').disabled=!ch.available
  $('tgLevel').disabled=!ch.linked
  $('tgLevel').value=ch.linked?ch.level:'Off'
  $('tgNote').textContent=ch.linked?'Linked · All your workspaces · At most one message per minute.':ch.bot?'Link your own private chat. Keep the pairing code private.':'Telegram is not configured.'
  $('tgPair').hidden=!ch.bot||ch.linked
  $('tgConfirm').hidden=!ch.bot||ch.linked||!$('pairCode').textContent
  $('tgUnlink').hidden=!ch.linked||s.name==='admin'
  $('securityPrefs').hidden=s.role==='viewer'||!s.emailVerified||!s.mailReady
  $('securityEmail').checked=!!s.securityEmail
  $('policyControls').hidden=s.role==='viewer'||s.spaceId==='empty'
  if(document.activeElement!==$('highPolicy')||$('highPolicy').disabled)$('highPolicy').value=s.responseMode||'manual'
  $('addressTitle').textContent=s.emailVerified?'Change email':'Verify email'
  if(s.accountEmail)$('linkedNotice').textContent=(s.emailVerified?'Verified · ':'Not verified · ')+s.accountEmail
  $('routerSettings').hidden=s.role==='viewer'||s.spaceId==='empty'
  renderSpaces(s)
  state=s
  roku.sync(s)
  $('login').hidden=true
  $('main').hidden=$('logout').hidden=false
  $('navBox').hidden=s.spaceId==='empty'
  $('identity').textContent=s.name
  if(s.spaceId==='empty'){
    $('main').classList.add('emptyAccount')
    $('spaceHint').textContent='No workspaces yet. Create one to start monitoring devices.'
    return
  }
  if($('main').classList.contains('emptyAccount')){location.reload();return}
  if(s.role!=='viewer')tabHeaders['X-Haven-Space']=s.spaceId
  renderSensors(s)
  const operator=s.role==='user'
  const links=$('pages').children
  links[1].hidden=s.role!=='admin'
  links[3].hidden=operator
  links[2].setAttribute('href',operator?'#streams':'#traffic')
  links[2].lastChild.textContent=operator?'Device traffic':'Traffic & alerts'
  for(const el of document.querySelectorAll('.workspaceBar a,#evaluate,#devices'))el.hidden=operator
  $('devices').previousElementSibling.hidden=operator
  $('personal').hidden=!s.personal||s.role!=='admin'
  $('connection').textContent=s.connected===null?'Personal workspace':s.connected?'MQTT connected':'Broker offline'
  updateNearby(s)
  if(operator){
    $('spaceHint').textContent='Wi-Fi devices and readings stay in this workspace.'
    $('policyControls').hidden=$('simulate').hidden=true
    renderStreams(s.sensors)
    showPage()
    return
  }
  $('simulate').hidden=s.role==='viewer'||!s.cases.length
  if(JSON.stringify([...$('case').options].map(o=>o.value))!==JSON.stringify(s.cases)){
    const groups=[]
    for(const label of ['Lab scenarios','Attack simulations']){
      const group=document.createElement('optgroup')
      group.label=label
      for(const name of s.cases){
        const kind=s.demos?.includes(name)?'Attack simulations':'Lab scenarios'
        if(kind===label)group.append(new Option(name,name))
      }
      if(group.children.length)groups.push(group)
    }
    $('case').replaceChildren(...groups)
  }
  $('kpis').innerHTML=[['Home risk',s.risk+' / 100'],['Observations',s.total],['Alerts',s.count]].map(([name,n],i)=>
    '<div class="card">'+icon(['risk','traffic','alerts'][i])+'<span>'+name+'</span><div class="number">'+n+'</div></div>').join('')
  const wire=s.capture||{count:0,size:0,denied:0,latest:[],checks:{}}
  $('packets').querySelector('summary').textContent='Lab packets ('+wire.count+')'
  $('wireCounts').textContent=wire.count+' packets · '+wire.size+' payload bytes · '+wire.denied+' rejected by policy'
  $('wireLog').replaceChildren(...wire.latest.map(x=>{
    const line=document.createElement('p')
    line.textContent=new Date(x.ts*1000).toLocaleTimeString()+' · '+(x.role==='scenario'?'Scenario simulator':x.role)+' → '+x.device+' · '+x.size+' B · '+(x.denied?'Rejected':'Accepted')
    return line
  }))
  function posture(device){
    const checks=wire.checks[device]
    if(!checks)return ''
    const names={nonroot:'Non-root',readonly:'Read-only filesystem',noCaps:'Capabilities dropped',noPrivileges:'Privilege escalation disabled'}
    const failed=Object.keys(names).filter(k=>!checks[k])
    return '<p><b>Docker checks</b> '+(4-failed.length)+'/4 passed<br>'+(failed.length?'Review '+failed.map(k=>names[k]).join(', '):Object.values(names).join(' · '))+'</p>'
  }
  const latestRates=new Map([...s.events].reverse().map(e=>[e.device,e.flow.rate]))
  $('devices').innerHTML=s.devices.map(d=>`<div class="card"><div class="row">${icon(d.device)}<b>${d.name}</b><i></i><span class="${d.status}">${d.status==='blocked'?'Active · filtering':d.status}</span></div>
    ${d.blocks?.length?'<p>Blocked attacks · '+d.blocks.join(', ').replaceAll('&','&amp;').replaceAll('<','&lt;')+'</p>':''}
    ${latestRates.has(d.device)?'<p class="rate"><span>Latest rate</span><b>'+latestRates.get(d.device).toFixed(1)+' packets/s</b></p>':''}
    <p>${d.ip} · Baseline ${d.rate} packets/s</p><p>${d.seen?'Last seen '+time(d.seen):'Waiting for Docker'}</p>
    <p class="rate"><span>Risk</span><b>${d.risk} / 100</b></p><progress aria-label="Device risk" class="${d.risk>=70?'danger':d.risk>=40?'warn':''}" value="${d.risk}" max="100"></progress>
    <p>${d.findings.length?'Lab findings · '+d.findings.join(' / '):'Risk based on your alerts'}</p>
    ${posture(d.device)}<p><b>Assessment</b> ${d.assessment.samples} samples<br>${d.assessment.signals.join(' · ')||'No warning patterns observed'}</p>
    ${d.ip==='Docker'&&d.status!=='paused'?'<button data-stop="'+d.device+'">Stop Docker device</button>':''}
    ${s.personal&&s.role!=='viewer'?'<button data-remove="'+d.device+'">Remove device</button>':''}</div>`).join('')||'<p class="empty">No network flows yet</p>'
  $('labDevices').innerHTML=$('devices').innerHTML
  $('labHint').hidden=s.personal

  showPage()
  if(runWatch&&!$('plot').offsetWidth)checkRun(s)
  $('alerts').innerHTML=s.alerts.map(a=>`<div class="row"><span class="${a.severity}">${a.severity}</span>
    <b>${a.title}</b><span>#${a.id} · ${a.device} · ${time(a.ts)} · ${a.technique}</span><i></i>
    <button data-review="${a.id}">Review</button></div>`).join('')||'<div class="empty">No matching alerts</div>'
  page=s.page
  response_page=s.responsePage
  $('priority').textContent=s.matched+(s.matched===1?' alert':' alerts')+' · Highest severity first, then newest'
  paginate('alertPages',page,s.pages,n=>page=n)
  paginate('responsePages',response_page,s.responsePages,n=>response_page=n)
  const params=logParams()
  $('logCount').textContent=params.until&&params.since>=params.until?'Choose an end date on or after the start date.':
    s.responseCount+(s.responseCount===1?' alert':' alerts')+' · latest responses'
  $('actions').innerHTML=s.actions.map(a=>`<div class="row"><div><b>${a.device} · ${a.state==="active"?"restored":a.state}</b>
    <p>${time(a.ts)} · #${a.alert} · <span class="${a.severity}">${a.severity}</span> · ${a.title} · ${a.scenario.replaceAll('&','&amp;').replaceAll('<','&lt;')} · ${a.actor}</p>
    ${labEvidence(a.analysis)}
    ${a.detectors?.length?'<p>Alert detected by '+a.detectors.join(' + ')+'</p>':''}
    ${a.drop_count?`<p><b>${a.drop_count} blocked sample${a.drop_count===1?'':'s'}</b> · ${time(a.last_drop)}<br>Latest detector evidence · ${a.last_reason}</p>`:''}</div><i></i>
    <span class="${a.current}">Now ${a.current==='active'?'unrestricted by this response':a.current}</span>
    ${s.role==='viewer'?'':'<button data-edit="'+a.id+'">Change response</button>'}
    <button data-history="${a.alert}">History</button></div>`).join('')||'<div class="empty">No matching responses</div>'
  if(group && focusKey && !focused.isConnected && !group.closest('[hidden]')){
    const same=Array.from(group.querySelectorAll('button')).find(b=>JSON.stringify([b.dataset,b.textContent])===focusKey)
    same?.focus({preventScroll:true})
  }
}
$('actions').onclick=async e=>{
  if(e.target.dataset.history){
    const id=Number(e.target.dataset.history)
    const a=state.actions.find(x=>x.alert===id)
    if(!a)return
    const entries=await api('response/'+id+'/history')
    if($('modal').open||location.hash!=='#responses')return
    $('details').innerHTML=`<small>Alert #${id}</small><h2>Response history · ${a.device}</h2><p>${a.title} · Newest first</p>`
    entries.forEach((entry,i)=>{
      const row=document.createElement('div'),label=document.createElement('b'),info=document.createElement('span')
      row.className='row'
      label.className=entry.state
      label.textContent=({drop:'Sample blocked',active:'Restriction removed',blocked:'Blocked',isolated:'Isolated'})[entry.state]+(i===0?' · Latest':'')
      info.textContent=time(entry.ts)+' · '+entry.actor
      row.append(label,info)
      $('details').append(row)
    })
    $('modal').showModal()
    $('modal').scrollTop=0
    return
  }
  const a=state.actions.find(x=>x.id===Number(e.target.dataset.edit))
  if(!a)return
  $('details').innerHTML=`<small>Alert #${a.alert}</small><h2>Change response · ${a.device}</h2>
    <p>This response · ${a.current}. Restore removes only this restriction. ${a.device_state==='isolated'?'Device isolation overrides all attack filters.':''}</p>
    <section><button data-action="blocked">Block</button><button data-action="isolated">Isolate</button>
    ${a.current!=='active'&&a.controlling===a.alert?'<button data-action="active">Restore</button>':''}</section>`
  bindResponse(a.alert,a.current,a.device)
  $('modal').showModal()
}
function bindResponse(id,current,device){
  const buttons=[...$('details').querySelectorAll('[data-action]')]
  for(const b of buttons){
    b.disabled=b.dataset.action===current
    b.onclick=async()=>{
      buttons.forEach(x=>x.disabled=true)
      try{
        if(b.dataset.action==='active')await api('device/restore?device='+encodeURIComponent(device)+'&alert='+id,{})
        else await api('response/'+id+'?state='+b.dataset.action,{})
        $('modal').close()
        response_page=1
        if(runWatch?.event?.id===id){
          runWatch=null
          $('scenarioResult').hidden=true
          $('scenarioReview').onclick=null
        }
        toast('Response saved to Response log')
        await refresh()
      }finally{buttons.forEach(x=>x.disabled=x.dataset.action===current)}
    }
  }
}
async function refresh(){
  const id=++version
  const s=await api('state?'+new URLSearchParams({q:$('q').value,level:$('level').value,page,response_page,...logParams()}))
  if(id===version)render(s)
}
$('labDevices').onclick=$('devices').onclick=async e=>{
  const id=e.target.dataset.remove
  if(id){
    if(!confirm('Remove '+id+' and permanently delete its readings, imported rows, alerts and actions?'))return
    await api('device/remove?device='+id,{})
    return refresh()
  }
  if(!e.target.dataset.stop)return
  await api('device/stop?device='+e.target.dataset.stop,{})
  await refresh()
}
$('addDevice').onclick=async()=>{
  await api('device?device='+$('kind').value,{})
  await refresh()
  toast('Docker device started. Waiting for its first reading.')
}
$('importData').onclick=async()=>{
  const file=$('dataset').files[0]
  if(!file||file.size>200000)return toast('Choose a CSV file up to 200 KB.')
  $('importData').disabled=true
  try{
    const result=await api('import',{csv:await file.text()})
    $('dataset').value=''
    page=1
    await refresh()
    toast(result.imported+' observations imported')
  }finally{$('importData').disabled=false}
}
$('run').onclick=async()=>{
  const name=$('case').value
  $('run').disabled=true
  $('scenarioResult').hidden=false
  $('scenarioReview').hidden=true
  $('scenarioText').textContent='Waiting for '+name+'…'
  runWatch=null
  try{
    const after=state.events[0]?.id||0
    const outcome=await api('run?case='+encodeURIComponent(name),{})
    if(outcome.blocked){
      $('scenarioText').textContent='Blocked by '+outcome.reason+' · '+name+'. No new alert created.'
      $('run').disabled=false
      return refresh()
    }
    runWatch={name,after,until:Date.now()+15000}
    $('q').value=$('level').value='';page=1
    setTimeout(refresh,400)
  }catch(err){
    $('run').disabled=false
    $('scenarioText').textContent=err.message
  }
}
$('q').oninput=$('level').onchange=()=>{page=1;refresh()}
$('alerts').onclick=e=>{
  const a=state.alerts.find(v=>v.id===Number(e.target.dataset.review))
  if(a)reviewAlert(a)
}
function reviewAlert(a){
  const r=a.result
  $('details').innerHTML=`<small>Alert #${a.id}</small><h2>${a.title} · ${a.device}</h2>
    <p>${a.severity} · MITRE ATT&CK ${a.technique} · Notification: ${a.notification}</p>
    ${labEvidence(r)}
    <p>Suricata · ${r.rule||'No match'}<br>Random Forest ${pct(r.RF)} · XGBoost ${pct(r.XGB)} · ML ${r.ML?'positive':'negative'}
    <br>Deviation ${r.deviation} standard deviations · ${r.behavior?'unusual':'within range'}</p>
    <p>Block filters detected repeats of this attack on this device. Isolate stops all its lab traffic.</p><button id="explain">Explain alert in Gemini ↗</button> <button id="askRoku">Ask Roku</button>
    <p><small>Opens Gemini with the alert type, severity and detector scores. Review before sending.</small></p>
    <div id="draftNotice" role="status"></div><textarea hidden readonly id="draftText" aria-label="Alert question"></textarea>
    <details hidden id="alertInstall"><summary>Install or update the Chrome helper</summary>
    <a href="/Haven-Gemini.zip" download>Download Haven Router Draft</a> · Extract, then use Load unpacked in chrome://extensions with Developer mode enabled. Reload an existing installation after updating its files. Refresh Haven.</details>
    ${state.role!=='viewer'?'<section><button data-action="blocked">Block</button><button data-action="isolated">Isolate</button></section>':''}`
  $('modal').showModal()
  $('askRoku').onclick=()=>{$('modal').close();roku.alert(a.id)}
  $('explain').onclick=async()=>{
    const code=encodeAlert(a),question=alertQuestion(code)
    const notice=$('draftNotice'),field=$('draftText'),helper=hasDraftHelper('alert')
    if(!question){notice.textContent='Incomplete evidence. Try Ask Roku.';return}
    $('alertInstall').hidden=helper
    field.hidden=true
    let copy
    try{copy=navigator.clipboard?.writeText(question)}catch{}
    window.open('https://gemini.google.com/app'+(helper?'#haven-alert='+code:''),'_blank','noopener,noreferrer')
    try{
      if(copy){
        await copy
        notice.textContent=helper?'Review the Gemini draft. A copy is on your clipboard.':'Question copied. Paste in Gemini and review before sending.'
        return
      }
    }catch{}
    notice.textContent='Clipboard unavailable. Copy the question if the Gemini draft is empty.'
    field.value=question
    field.hidden=false
  }
  bindResponse(a.id)
}
function labEvidence(r){
  if(!r?.shap)return ''
  const rows=Object.entries(r.shap.effects).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]))
  const max=Math.max(.001,Math.abs(rows[0][1]))
  const [,source,protocol,band,size,ports,failed,binding,denied]=r.fingerprint.split('|')
  return `<details><summary>Attack fingerprint · TreeSHAP · ${r.detect_ms} ms</summary>
  <p>Simulated source ${source} · ${protocol} · ${band*50}–${band*50+49} pkt/s · size ${size}<br>
  Ports ${ports} · failed logins ${failed} · binding change ${binding} · denied ${denied}</p>
  <h3>XGBoost · ${pct(r.XGB)}</h3>
  <p>Starting log-odds ${r.shap.base.toFixed(3)}. Positive values raise the model score. Negative values lower it. These explain XGBoost only.</p>
  ${rows.map(([name,value])=>`<div class="row"><b>${name}</b><i></i><progress value="${Math.abs(value)}" max="${max}"></progress> ${value>0?'+':''}${value.toFixed(3)}</div>`).join('')}
  <p>Detection ${r.detect_ms} ms ${r.response_ms!=null?' · Through automatic decision '+r.response_ms+' ms':''}</p></details>`
}
function research(data){
  const {analysis:a,bench:b}=data
  const h=a.family
  const plot=(title,points)=>`<div><b>${title}</b><svg role="img" aria-label="${title}" width="200" viewBox="0 0 110 110"><path d="M5 5V105H105" stroke="currentColor" fill="none"/><polyline fill="none" stroke="var(--mint)" stroke-width="2" points="${points.map(([x,y])=>[5+x*100,105-y*100].join(',')).join(' ')}"/></svg></div>`
  return `<h3>Detection benchmark</h3><p>144 synthetic samples at startup · includes cold starts</p>
  <p>Median ${b.p50.toFixed(2)} ms · P95 ${b.p95.toFixed(2)} ms · ${b.rate.toFixed(1)} samples/s<br>Process CPU ${b.cpu.toFixed(1)}% of one core · peak RSS ${b.peak.toFixed()} MiB</p>
  <h3>CICIoT2023 · joint ML vote</h3><p>Held-out 25% · lower of two scores · chart axes run from 0 to 1</p>
  <div class="row">${plot('ROC · AUC '+a.auc.toFixed(4)+' (FPR → recall)',a.roc)}${plot('PR · AP '+a.ap.toFixed(4)+' (recall → precision)',a.pr)}</div>
  <label>Explore threshold (live policy stays at 85%) <select id="cut">${Object.keys(a.thresholds).map(t=>`<option value="${t}" ${t==='85'?'selected':''}>${t}%</option>`).join('')}</select></label><div id="matrix"></div><h3>Unseen family · ICMP flood</h3><p>Separate models trained without this family. Test subset from the same dataset at 85%.</p><p>Detected ${h.TP} of ${h.TP+h.FN} · False alarms ${h.FP} of ${h.FP+h.TN} · F1 ${pct(h.F1)}</p>`
}

$('evaluate').onclick=async()=>{
  const data=await api('evaluation')
  $('details').innerHTML='<h2>Detection evaluation</h2><p>Held-out observations · each scenario includes normal controls</p><select id="sample"></select><div id="scores"></div>'
  const options=Object.entries(data.lab)
  if(data.private){
    $('details').querySelector('p').textContent='Your labelled observations only, including simulations.'
    if(!Object.keys(data.lab.All).length){
      $('details').innerHTML='<h2>Detection evaluation</h2><p>No labelled observations yet.</p>'
      return $('modal').showModal()
    }
  }else options.push(['CICIoT2023 · All',{RF:data.CICIoT2023.RF.All,XGB:data.CICIoT2023.XGB.All}])
  options.forEach(([name],i)=>$('sample').add(new Option(name,i)))
  $('sample').onchange=()=>{
    const rows=options[$('sample').selectedIndex][1]
    $('scores').innerHTML='<table><tr><th>Method</th><th>Precision</th><th>Recall</th><th>F1</th><th>FPR</th><th>TP / FP / TN / FN</th></tr>'+
    Object.entries(rows).map(([name,m])=>`<tr><td>${name}</td><td>${pct(m.precision)}</td><td>${pct(m.recall)}</td><td>${pct(m.F1)}</td><td>${pct(m.FPR)}</td><td>${[m.TP,m.FP,m.TN,m.FN].join(' / ')}</td></tr>`).join('')+'</table>'
  }
  if(data.analysis){
    $('details').insertAdjacentHTML('beforeend',research(data))
    $('cut').onchange=()=>{
      const m=data.analysis.thresholds[$('cut').value]
      $('matrix').innerHTML=`<p>Precision ${pct(m.precision)} · Recall ${pct(m.recall)} · F1 ${pct(m.F1)} · FPR ${pct(m.FPR)}</p>
      <table><tr><th>Actual ↓</th><th>Flagged</th><th>Allowed</th></tr>
      <tr><th>Attack</th><td class="active">TP ${m.TP}</td><td class="High">FN ${m.FN}</td></tr>
      <tr><th>Normal</th><td class="High">FP ${m.FP}</td><td class="active">TN ${m.TN}</td></tr></table>`
    }
    $('cut').onchange()
  }
  $('sample').onchange();$('modal').showModal()
}

hidePasswords()
if(sessionStorage.getItem('haven.changed')){
  sessionStorage.removeItem('haven.changed')
  toast('Password changed. Sign in with your new password.')
}
if(resetCode){
  resetStep(true)
  $('code').value=resetCode
  $('newPassword').focus()
}else if(reloadId){
  $('login').hidden=true
  refresh().catch(error=>{
    if(error.message==='Workspace unavailable.'){sessionStorage.removeItem(spaceKey);location.reload();return}
    $('login').hidden=false
    if(error.message!=='Sign in again')$('authError').textContent=error.message
  })
}
setInterval(()=>{if(state && $('login').hidden && !$('spaceDialog').open)refresh().catch(()=>{$('connection').textContent='Reconnecting'})},2500)
