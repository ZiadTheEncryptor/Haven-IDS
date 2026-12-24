# Haven | AI handoff

**Last reviewed 2026-12-23.** Read this first on a new chat, account or machine. No old conversation is required. This is a guide to the current design and verified behavior. Check the running environment before relying on installation-specific state. Inspect the relevant implementation and tests before editing.

## Resume in two minutes

1. Read [project instructions](AGENTS.md) and any trusted, local owner instructions. Check `git status -sb`, `git log -3 --oneline`, `docker compose config -q` and `docker compose ps`. The release ZIP has no Git metadata. Treat the device's existing working tree and persistent data as authoritative. Preserve unrelated edits.
2. The application baseline is the December 2026 UDP gateway release. The latest local change is the console redesign. No migration is required. External publication was explicitly excluded from this task. Do not publish this revision without authorization. Later changes belong in the log below. Check the actual HEAD and staged diff for newer work.
3. On an existing installation, keep the original project name `homeids`, Compose file, volume and configuration. Open [Haven](https://haven.local) or [loopback](https://127.0.0.1:8443). A different origin requires a new login. Never turn off certificate checking for a real user. For first install, use [README](README.md) and create local configuration once. A clean clone starts empty.
4. The reference installation runs locally on Windows with Docker Desktop Linux containers. Chrome startup uses Haven-Start.html if the sign-in shortcut is installed. Docker, local name resolution, certificate trust, Windows discovery and shortcuts are machine-specific. The computer must be awake for monitoring and alerts.
5. A new Codex account needs access to this folder and separately authorized GitHub access for publishing. Existing app accounts are independent of ChatGPT. Do not request tokens, passwords, codes or private data in chat. Never copy them into docs, logs or release files.

## What the user sees

| Area | Behavior and constraints |
|---|---|
| Sign-in | Registration requires an email and at least eight password characters including an uppercase letter and a symbol. Password reveal and Caps Lock feedback are available. Refresh preserves the session. A new tab requires sign-in. Sessions expire after two hours and API restarts can require sign-in. |
| Accounts | Admin owns the protected Discussion lab and can also use private spaces. Registered operators have their own data and controls. Viewer is read-only. Apply new features to admin and regular operators unless explicitly scoped otherwise. Test each separately. |
| Workspaces | The original Personal workspace uses the same selector as other private spaces. Users may rename or delete with confirmation, including Personal. Discussion lab cannot be renamed or deleted. Admin alone can reset its simulation via Reset lab, typing RESET in the in-page dialog and clicking the confirmation button. POST /api/discussion/reset checks the selected role. Store.reset_discussion clears simulation rows transactionally and retains the last event ID in lab_reset to prevent stale alert references. API clears recent lab packet history. Normal Docker traffic repopulates devices automatically. Preserve settings, physical readings and private spaces. Never exercise reset on production during testing. Never seed a new account with discussion data. |
| Home | Device inventory, status, baseline, risk, checks and restore. Use only #pages. It is inline at 1120 CSS pixels and above and collapses into #menuToggle below that breakpoint. Keep desktopNav and the CSS breakpoint aligned. Theme selection uses the local haven-theme preference, independent of authorization. Keep the chart and sensor colors aligned with CSS tokens. Risk is a lab heuristic. Profile findings are informational. Reset clears device and home risk to zero. Recent High, Medium and Low alerts add 30, 15 and 5 for one hour. Cap at 100 and average across devices. |
| Private lab | Add or remove local Docker profiles, import validated CSV or link supported Wi-Fi devices. Docker Hub identity is optional. It does not provision a remote Docker host. The 17 profiles share one history per type per workspace. |
| Traffic & alerts | Lab packets reports received UDP payloads. The separate chart displays sample rates. Run a scenario here and review the matched event. Alerts shows unhandled items, ordered by danger then newest, five per page. Explain is advisory only. |
| Response log | One current decision per alert, editable with History. Filter by date, danger, action or text. Restore a device in inventory, never reopen a handled alert. High-severity policy is per workspace. Manual is the default unless configured otherwise. CSV imports do not auto-isolate. |
| Settings | Email verification and changes, change password, forgotten password, email alerts, Telegram and Gemini. Verification messaging belongs inside Settings. Changing a verified address requires password confirmation and a code to the old address. Do not reset a real password to test email. |

## How a sample becomes an alert

Nine normal services run under Compose. The API issues one-time MQTT requests through Mosquitto (broker). The camera, light, plug, personal and scenario services send UDP replies to the API on the internal lab bridge. Prometheus and Grafana provide monitoring. The optional browser service is for testing only.

- A request ties a random ID to one workspace, device, case and expected Docker peer. The API binds UDP 38861 to the lab interface. It checks source IP, ID, device and policy, then writes an accepted event to the selected SQLite database. The receiver keeps up to 240 packet summaries per workspace for the 60-second view in memory. An API restart clears this view. Sampling normally runs about every four seconds.
- A scenario sends one bounded synthetic record in a real datagram. Eight original device variants cover port scanning, repeated login failures, ARP spoofing, denial of service and unauthorized MQTT. Extra private profiles have spike scenarios. No real attack traffic is generated. A simulated rate of 1,200 packets/s is not a measured packet count.
- Suricata reads an offline metadata record. Random Forest and XGBoost train at startup on a CICIoT2023 sample. Both probabilities must reach 0.85 for the ML vote. Behavioral detection uses a four-standard-deviation rate change. Reference windows start with 40 seeded values, retain 80 and learn only from unflagged events.
- Any detector may raise one alert. A rule plus ML or behavior is High, a rule or behavior alone is Medium, ML alone is Low. Known signatures map to MITRE ATT&CK. Unknown anomalies can be unmapped. Evaluation exposes precision, recall, F1 and false-positive rate. Do not generalize lab scores to real networks.
- Block rejects scenario traffic for that device while normal telemetry continues. Isolation stops normal requests and rejects in-flight samples. The receiver enforces this inside Haven. The router, host firewall and other workspaces are untouched. Post-commit callbacks queue notifications. Never notify on a rolled-back event.
- Container checks are self-reported effective user, read-only root, dropped effective capabilities and no-new-privileges. The Wi-Fi connection review checks saved TLS and credential settings. Static profile findings and recent behavior are shown separately. These checks do not establish firmware or CVE status. Haven does not capture arbitrary home LAN traffic.

## Integrations and data boundaries

- Wi-Fi discovery uses the Windows DNS-SD helper and Scan again. Only advertised, supported devices are discoverable. MQTT, Shelly and Home Assistant supply readings, independent of IDS classification. No USB or Bluetooth workflow. Pause or remove a reader to stop ingestion. This does not isolate physical hardware.
- Google Apps Script handles verification, reset and optional High email alerts. See [mail operations](MAIL.md). Delivery requires verified recipients and working deployment credentials. The reference admin opted in. Do not reintroduce retired providers or ask users for Gmail app passwords.
- Telegram uses a dedicated bot and private pairing per operator. Admin starts on High when provisioned. Other users opt in. One message per minute per account maximum. A pairing message expires after five minutes. Confirm the selected account and use disposable tests. Do not broadcast.
- Gemini is optional and on demand. The reference project used the free tier, with no billing enabled. Send only the alert category, severity and fixed description. No raw records or identifiers. Free prompts may be used for training. Local explanation remains available on throttling, outage or missing credentials. Never enable billing implicitly. Other operators start local.
- Docker state lives under /state. home.db holds accounts, workspace registry, email configuration and discussion records. Private databases are separate. channels.sqlite holds preferences. wifi.key protects encrypted configuration, including gemini.fernet and telegram.fernet. Protect the entire volume and local .env. Built-in credentials may have stored overrides. Never regenerate keys or run setup over a working install.
- Git and release archives carry code only. A separate authorized encrypted transfer is required to move account data and discussion history to another machine. Reconfigure integrations, certificates and sensor connections locally. A ChatGPT account change on the same computer requires no data transfer.

## Find the right files

| Work | Start here |
|---|---|
| Routes, lifecycle, dispatch, workspace selection | app/server.py, app/security.py, app/workspaces.py |
| SQLite, events, risk, responses, transaction callbacks | app/store.py |
| MQTT control, UDP receiver, Docker fixtures | app/gateway.py, app/lab.py, compose.yaml, mosquitto.conf |
| Detection and metrics | app/detection.py, app/signatures.py, app/lab.rules, data/cic.csv |
| Wi-Fi and readings | app/wifi.py, app/live.py, discovery/, web/live.js |
| Mail, Telegram, Gemini, PDF | app/recovery.py, HavenMail.gs, app/channels.py, app/services.py |
| UI and logo | web/index.html, web/app.js, web/style.css, web/haven.svg |
| Deployment and observability | Dockerfile, Services.Dockerfile, Browser.Dockerfile, prometheus.yml, grafana/, setup.ps1, setup.sh |

The browser polls /api/state and supplies the selected workspace through X-Haven-Space. Derive the owner from authentication on the server. Keep the single API worker, workspace checks, CSRF controls, deduplication and post-commit delivery. Do not log raw credentials or full Telegram API URLs.

## Verify and release

The README links three captioned PNGs and a silent English-captioned WebM in showcase/. Run tests/tour.py only in a disposable Compose project with a fresh state volume, no host discovery mount or external integrations, and a writable /demo output directory in the browser container. It registers a synthetic operator, runs a camera scenario, isolates and restores the virtual camera, and opens response history. Review frames and metadata before publishing. The evaluation export is separate.

- Use disposable data for anything that creates alerts, users, device policies or messages. Isolate Compose project name, image tags, volumes, host port mappings, discovery mounts and credentials. Disable actual integrations. A different project name alone still shares local image tags and host ports. Never remove production volumes.
- Unit tests run with the tests folder mounted into the built image. Browser checks require an isolated running stack. See [testing notes](TESTING.md). Exercise admin, two separate users and viewer restrictions. Check mobile navigation, pending alerts, response history, restoration, policy enforcement, PDF/CSV, login and integrations affected by the change. Never run a scenario in the real Discussion lab without permission.
- For a verified runtime update rebuild the affected services together. The API and five simulator services share an image. Verify nine services, fresh samples for active devices, HTTPS assets, database integrity and unchanged account and discussion records. Do not restart for docs-only edits.
- Review exact files, scan outgoing history for secrets and follow the local owner release instructions when available. Keep private tooling and runtime data out of public history. A fresh clone does not authorize publishing. Avoid destructive Git or Docker cleanup. Preserve academic originals.
- Update this document in the same commit as each project change. Correct the relevant section and append a dated entry describing behavior, checks actually run, limitations and remaining work. Update user-facing docs when needed. Never paste logs or personal details. In an authorized owner clone, setup installs the Git check automatically. For a preconfigured clone follow AGENTS.md before editing. Git does not activate hooks during clone.

### Maintainer release workflow

On the authorized owner checkout, follow AGENTS.local.md. The public branch is main. Integrate verified shared changes **from main into private-install**, never in reverse. Preserve private-only transfer tooling. Verify both destinations and visibility before publishing, scan commits for secrets, avoid force pushes and match each remote main SHA to its own local branch. Check shared files for equality. Verify the one local release ZIP from the private branch file list. Do not include machine instructions, secrets, databases, actual backups or academic files. The private repository tracks reviewed AGENTS.local.md separately. Exclude it and the transfer helpers when comparing shared files. A fresh private clone points origin at the private repository. Verify branch and remote mappings before publishing. Never push private history to a public ref.

For handoff, record blockers and test gaps explicitly. A future assistant can use this starting prompt:

> Read AGENTS.md, any trusted local owner instructions, README_AI.md and the latest Git changes. Summarize the current state and any incomplete work. Preserve existing data, test in isolation, then update this handoff with what you actually verified.

## Change log and evidence

| Date | Change and evidence |
|---|---|
| Through 2026-12-23 | Local HTTPS and startup, account isolation, editable private workspaces, email verification and recovery, Wi-Fi readers, navigation, risk, response history and device restoration. Older development and test notes are historical. |
| 2026-12-23 | Free-tier Gemini explanation and Telegram delivery were verified with a synthetic case. Recheck credentials and quota on any new installation. |
| 2026-12-23 | UDP gateway, Docker posture and connection reviews. 26 unit tests passed. Isolated browser tests covered admin and regular users, scenarios, mobile, exports and metrics. Two-account test confirmed automatic isolation, restore and independent data. No physical device testing was claimed. |
| 2026-12-23 | Added portable AI onboarding, corrected obsolete architecture notes and added the staged documentation check. Local links passed. The hook rejected a missing staged handoff and accepted the updated one. Nine services were running and HTTPS returned 200. No runtime or database migration. |
| 2026-12-23 | Private owner instructions now travel with the private Git checkout. Setup and Windows restore install the handoff check in standard owner clones. Verified Windows and Linux hook acceptance, rejection and preservation of existing hooks. Existing checkouts can run the installer independently. No data migration. |
| 2026-12-23 | Local UI redesign in web/index.html, style.css, app.js and live.js. Auth, themes, navigation, device cards, alerts, packet details, dialogs, charts and responsive controls updated. No API, data or auth changes. Verified nine services, HTTPS assets and unchanged saved discussion and account fingerprint. See TESTING.md for isolated checks and rollback. No external push. |
| 2026-12-23 | Unified desktop and mobile navigation in web/index.html, app.js and style.css. Removed duplicate links and adapted browser tests and demo scripts to the responsive menu. Isolated Chromium passed at nine widths (320 to 1920 including 1119 and 1120) for admin, viewer and operator. Dashboard page regression suite passed. No data migration or external publication. |
| 2026-12-23 | Refreshed README.md, tests/tour.py and four showcase assets for the redesigned dashboard. Ran the isolated Chromium tour, checked visible text and reviewed three screenshots and sampled video frames. No runtime changes, migration or pending application work. Revert the media commit to roll back. |
| 2026-12-24 | Admin Discussion lab reset in server.py, store.py and dashboard. New lab_reset table created automatically. Verified 26 unit tests, JS syntax and isolated tests/reset_lab.py (Chromium, all roles, cancel and replay). Rebuilt API and simulators, verified unchanged account, alert, response and space counts, nine services and served button. No live reset performed. Roll back code before use if needed. Cleared history requires a prior backup. |
| 2026-12-24 | Replaced the unsupported browser prompt in web/app.js and web/index.html with a labelled dialog. JS syntax and isolated Chromium tests/reset_lab.py passed for role restrictions, incorrect input, cancel, reopen, reset and replay. No database changes or known migration steps. Revert UI changes to roll back. |
| 2026-12-24 | app/store.py now scores recent alerts only. Updated risk documentation and tests. All 26 unit tests passed. Isolated Chromium verified access, cancellation, zero inventory and home risk after reset and positive risk on replay. No migration or live reset required. Revert scoring code to restore the previous calculation. |
