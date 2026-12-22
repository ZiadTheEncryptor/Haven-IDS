// Standalone Apps Script. Keep the project and its properties private.
function setup() {
  const props = PropertiesService.getScriptProperties();
  if (!props.getProperty('HAVEN_SECRET')) {
    props.setProperty('HAVEN_SECRET', (Utilities.getUuid()+Utilities.getUuid()).replace(/-/g,''));
  }
  MailApp.getRemainingDailyQuota();
}

function reply_(value) {
  return ContentService.createTextOutput(JSON.stringify(value)).setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  try {
    if (e.postData.contents.length > 1600) throw Error();
    const {payload,signature} = JSON.parse(e.postData.contents);
    const props = PropertiesService.getScriptProperties();
    const key = props.getProperty('HAVEN_SECRET');
    if (!key || typeof payload !== 'string' || typeof signature !== 'string' || signature.length !== 64) throw Error();
    const expected = Array.from(Utilities.computeHmacSha256Signature(payload,key))
      .map(b => ('0'+(b&255).toString(16)).slice(-2)).join('');
    let mismatch = 0;
    for (let i=0;i<64;i++) mismatch |= expected.charCodeAt(i)^signature.charCodeAt(i);
    if (mismatch) throw Error();
    const {ts,nonce,kind,to,code} = JSON.parse(payload);
    const now = Math.floor(Date.now()/1000);
    if (!Number.isInteger(ts) || Math.abs(ts-now)>120 || !/^[a-f0-9]{32}$/.test(nonce)) throw Error();
    if (MailApp.getRemainingDailyQuota()<1) throw Error();
    if (kind==='check') return reply_({ok:true,nonce});
    const alert = kind==='alert';
    if (alert && MailApp.getRemainingDailyQuota()<=20) throw Error();
    const templates = new Map([
      ['alert', [/^(TEST|[1-9][0-9]{0,18})$/, 'Haven high severity alert'+(code==='TEST'?' (test)':''),0]],
      ['verify', [/^\d{8}$/, 'Verify your Haven email',10]],
      ['change', [/^[A-F0-9]{10}$/, 'Confirm your Haven email change',10]],
      ['settings', [/^[A-F0-9]{12}$/, 'Reset your Haven password',15]],
      ['forgot', [/^[A-HJ-NP-Z2-9]{16}$/, 'Reset your Haven password',15]]
    ]);
    const [pattern,subject,minutes] = templates.get(kind);
    if (typeof code!=='string' || !pattern.test(code) || typeof to!=='string' ||
        to.length>254 || !/^[a-z0-9_+%.'-]+@[a-z0-9.-]+\.[a-z]+$/.test(to)) throw Error();
    const lock = LockService.getScriptLock();
    lock.waitLock(5000);
    try {
      const bucket = alert?'ALERT_OUTBOX':'OUTBOX';
      const log = JSON.parse(props.getProperty(bucket) || '[]').filter(r=>r[0]>now-86400);
      const dest = Utilities.base64Encode(Utilities.computeHmacSha256Signature(to,key)).slice(0,24);
      const recent = log.filter(r=>r[2]===dest);
      if (log.length>=(alert?15:60) || recent.length>=(alert?3:6) || recent.some(r=>now-r[0]<(alert?600:60)) ||
          log.some(r=>r[1]===nonce)) throw Error();
      log.push([now,nonce,dest]);
      props.setProperty(bucket,JSON.stringify(log));
    } finally {
      lock.releaseLock();
    }
    MailApp.sendEmail({to,subject,name:'Haven',
      body:alert?(code==='TEST'?'This is a Haven delivery test. No incident occurred.':
        'Haven recorded a high severity alert (#'+code+'). Open Haven and check Alerts or Response log. This message contains no login links.'):subject+'. Enter this code in Haven within '+minutes+' minutes.\n\n'+code+
        '\n\nNever share this code. If you did not request it, ignore this email.'});
    return reply_({ok:true,nonce});
  } catch (_) {
    return reply_({ok:false});
  }
}
