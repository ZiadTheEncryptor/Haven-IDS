(() => {
  'use strict'
  const match=location.hash.match(/^#haven-router=(setup|offline|monitoring|controls)$/)
  if(!match || location.pathname!=='/app')return
  const stages={
  setup:'No compatible hub is linked. Start with identifying the router integration and prerequisites.',
  offline:'A linked hub is unavailable. Start with connectivity, HTTPS certificate and token checks.',
  monitoring:'Monitoring works but control policies are missing. Explain how to verify support and distinguish telemetry from access controls.',
  controls:'Policies are available. Explain how to verify client identity and restore the same policy without testing on live devices.'
}
  const question='Explain in English, step by step, how to connect my own router to Haven through Home Assistant. '+stages[match[1]]+
    ' Haven Settings → Router connection accepts a private Home Assistant IPv4 address and token over verified HTTPS on port 8123. Explain Check and save. Only dedicated switch.haven_block_DEVICE and switch.haven_isolate_DEVICE router policies work. ON restricts and OFF restores. Never request credentials or suggest disconnecting clients. Explain what to do if unsupported.'
  let tries=0
  const timer=setInterval(()=>{
    if(++tries>=100 || location.pathname!=='/app')clearInterval(timer)
    if(location.pathname!=='/app' || location.hash!==match[0])return
    const box=document.querySelector('rich-textarea [contenteditable=true], .ql-editor[contenteditable=true], [contenteditable=true][role=textbox]')
    if(!box || !box.getClientRects().length)return
    clearInterval(timer)
    if(box.textContent.trim() || box.querySelector('img,video'))return
    box.focus()
    if(!document.execCommand('insertText',false,question) && !box.textContent.trim()){
      box.textContent=question
      box.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:question}))
    }
    if(location.hash===match[0])history.replaceState(history.state,'',location.pathname+location.search)
  },250)
})()
