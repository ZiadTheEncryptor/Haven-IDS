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
