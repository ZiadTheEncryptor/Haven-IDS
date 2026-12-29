(() => {
  'use strict'
  const match=location.hash.match(/^#haven-router=(setup|offline|monitoring|controls)$/)
  const alertMatch=location.hash.match(/^#haven-alert=([0-9-]{1,48})$/)
  const marker=location.hash
  if((!match && !alertMatch) || location.pathname!=='/app')return
  const question=match?havenRouterPrompt(match[1]):alertQuestion(alertMatch[1])
  if(!question)return
  let tries=0
  const timer=setInterval(()=>{
    if(++tries>=100 || location.pathname!=='/app')clearInterval(timer)
    if(location.pathname!=='/app' || location.hash!==marker)return
    const box=document.querySelector('rich-textarea [contenteditable=true], .ql-editor[contenteditable=true], [contenteditable=true][role=textbox]')
    if(!box || !box.getClientRects().length)return
    clearInterval(timer)
    if(box.textContent.trim() || box.querySelector('img,video'))return
    box.focus()
    if(!document.execCommand('insertText',false,question) && !box.textContent.trim()){
      box.textContent=question
      box.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:question}))
    }
    if(location.hash===marker)history.replaceState(history.state,'',location.pathname+location.search)
  },250)
})()
