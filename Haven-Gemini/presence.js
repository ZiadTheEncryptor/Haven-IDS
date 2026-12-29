// Reply only to a local availability check. Never read page content.
window.addEventListener('haven:check-draft',()=>{
  if(chrome.runtime?.id) window.dispatchEvent(new Event('haven:draft-ready'))
})

window.addEventListener('haven:check-alert',()=>{
  if(chrome.runtime?.id) window.dispatchEvent(new Event('haven:alert-ready'))
})
