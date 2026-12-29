function havenRouterPrompt(stage){
  const stages={
  setup:'No compatible hub is linked. Start with identifying the router integration and prerequisites.',
  offline:'A linked hub is unavailable. Start with connectivity, HTTPS certificate and token checks.',
  monitoring:'Monitoring works but control policies are missing. Explain how to verify support and distinguish telemetry from access controls.',
  controls:'Policies are available. Explain how to verify client identity and restore the same policy without testing on live devices.'
}
  return 'Explain in English, step by step, how to connect my own router to Haven through Home Assistant. '+stages[stage]+
    ' Haven Settings → Router connection accepts a private Home Assistant IPv4 address and token over verified HTTPS on port 8123. Explain Check and save. Only dedicated switch.haven_block_DEVICE and switch.haven_isolate_DEVICE router policies work. ON restricts and OFF restores. Never request credentials or suggest disconnecting clients. Explain what to do if unsupported.'
}

// Only bounded numbers cross the link. No free text, identifiers or raw events.
const alertTypes=['Anomaly','Port scanning','Brute force','ARP spoofing','DoS','Unauthorized MQTT','Unusual traffic rate','ML anomaly']
const levels=['Unknown','Low','Medium','High']
function encodeAlert(a){
  const r=a.result
  const score=x=>Math.round(x*10000)
  return [Math.max(0,alertTypes.indexOf(a.title)),Math.max(0,levels.indexOf(a.severity)),
    +!!r.rule,+!!r.behavior,+!!r.ML,score(r.RF),score(r.XGB),Math.round(r.deviation*100)].join('-')
}
function alertQuestion(code){
  if(!/^[0-7]-[0-3]-[01]-[01]-[01]-\d{1,5}-\d{1,5}-\d{1,8}$/.test(code))return ''
  const [kind,level,rule,behavior,ml,rf,xgb,z]=code.split('-').map(Number)
  if(rf>10000||xgb>10000)return ''
  const vote=x=>x?'positive':'negative'
  return 'Explain this Haven smart home IDS lab alert in plain English, step by step. '+
    alertTypes[kind]+', severity '+levels[level]+'. Rule '+vote(rule)+', behavior '+vote(behavior)+
    ', absolute rate deviation '+z/100+' standard deviations, ML vote '+vote(ml)+
    ', Random Forest '+rf/100+'%, XGBoost '+xgb/100+'%. Both models must reach 85% for a positive ML vote. '+
    'A rule with behavior or ML is High. A rule alone or behavior without a rule is Medium. ML alone is Low. '+
    'Explain what happened, why each signal matters, why this severity fits, one possible benign cause and what evidence to check. '+
    'Explain when an authorized operator should use Review > Block (detected repeats matching this device and fingerprint) or Isolate (all lab samples for the device), and how to verify recovery before Response log > Change response > Restore. '+
    'Avoid assuming compromise or inventing details. Do not ask for secrets or recommend disconnecting real devices.'
}
