(() => {
  'use strict'
  const match=location.hash.match(/^#haven-router=(setup|offline|monitoring|controls)$/)
  if(!match || location.pathname!=='/app')return
  const question=havenRouterPrompt(match[1])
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
