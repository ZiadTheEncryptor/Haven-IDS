# Haven engineering notes

See [README_AI.md](README_AI.md) for the current system, operational boundaries and release checklist. The original proposal and validation milestones are historical context.

## Delivery map

| Path | Role |
|---|---|
| app/lab.py | Device profiles, validated observation schema, three publishers and scenario process |
| app/signatures.py, app/lab.rules | Offline Suricata metadata adapter and five rule signatures |
| app/detection.py, data/cic.csv | Reproducible training, feature extraction, inference, baseline and evaluation |
| app/store.py | SQLite transactions, response audit, inventory, history and risk |
| app/security.py, app/server.py | TLS, scrypt, JWT roles, MQTT subscriber and FastAPI |
| app/services.py | ReportLab, Telegram and optional chat completions |
| web/ | HTML, CSS, JS and Canvas polling every 2.5 seconds |
| grafana/, prometheus.yml, mosquitto.conf | Data source, panels, monitoring and broker |
| compose.yaml, Dockerfile, Browser.Dockerfile, requirements.txt | Linux containers and test runtime |
| setup.ps1, setup.sh, .env.example | Randomized first-run configuration |
| tests/ | Unit, browser and recording scripts |
| showcase/ | Isolated demonstration video, screenshots and evaluation export |

## Scope and decisions

The proposal defines the hybrid system. Report chapters 1 and 3 and slides 7, 13–16 refine the design. The proposal mentions three datasets. Table 1 and section 3.5.2 choose CICIoT2023 for both classifiers, so IoT-23 and TON_IoT were omitted. The request specifies eight scenarios while section 3.5.1 and slide 16 name five families. The eight device variants below are engineering choices, not eight official categories.

| Synthetic observation | Devices | Approximate ATT&CK reference |
|---|---|---|
| Port scanning | Camera, plug | T1046 |
| Brute force | Camera, light | T1110 |
| ARP binding change | Plug | T1557.002 |
| DoS | Camera, light | T1498 |
| Unauthorized MQTT | Plug | T0855, ICS analogy for an unapproved command |

The references describe the intended scenario. They do not establish attribution. Unclassified deviations stay unmapped. No exploit, discovery, password testing, live packet interception or host firewall operation is included. The documented active vulnerability scanner is outside this implementation. The three profiles declare example weaknesses. Findings are fixed metadata, and risk varies with actual lab alerts.
The API requests samples over MQTT. Docker services reply with UDP datagrams on the internal bridge. app/gateway.py checks peer IP, request identity, device and policy before ingestion. The dashboard shows received packet metadata separately from simulated flow rates. Suricata processes one offline metadata record per new flag combination and caches decisions.

Both models are retrained at API startup. The input order is Rate, AVG, Std, Min, Max, TCP, UDP, ARP, ICMP and syn_flag_number. Lab size statistics use ten synthetic sizes. Protocol indicators are binary, ICMP and SYN are absent in lab fixtures. The label and case name never enter classification. Initial reference windows use 40 seeded clean rates per device. Update only on unflagged events and retain 80 rates. A deviation of four standard deviations triggers the behavioral detector. The ML vote requires both probabilities to reach 0.85. Any detector can raise one merged alert. A rule corroborated by ML or behavior is High. A rule or behavior alone is Medium. ML alone is Low.

Device risk is capped at 100. Declared findings are informational. Each High, Medium or Low alert within one hour adds 30, 15 or 5 respectively. Home risk is the rounded mean across inventoried devices. This is a transparent heuristic, not a calibrated probability. Approval is the default according to chapter 2. Automatic mode requires High severity. A block filters the simulated scenario source 192.0.2.50 for the selected device while allowing controller 192.0.2.1. Isolation pauses the entire simulated device. The receiver checks the current policy in the same transaction as ingestion. Restore clears that device's restriction.

The report ERD is implemented with denormalized device baselines and notification state. The account registry, discussion records and private workspace databases persist locally. The API runs one worker. Avoid multiple replicas against the same SQLite state.

## Operations and limits

Use the [current runbook](README_AI.md) and [isolated test guidance](README.md#tests-shutdown-and-troubleshooting). Preserve existing volumes and separate test data from real accounts.

## Account isolation update

Registered operators manage their own workspaces, virtual devices, CSV imports and Wi-Fi readers. The original home.db remains the admin lab and account registry. Background collection continues after the dashboard closes. Telegram and Gemini preferences are account-specific. The viewer account is read-only.

## Live device update
The personal Docker service now generates private virtual device flows independently of dashboard visits. Registration is persisted and restored at startup. Wi-Fi sensors use the adapters below.

## Wi-Fi adapters

app/wifi.py connects only to the explicit local IP and fixed protocol endpoints. Home Assistant, Shelly and MQTT run per-sensor background tasks, with encrypted settings and pause/resume state stored in the owner's database. The wifi.key file belongs to the Docker volume. No new host ports or changes to the internal Mosquitto listener are required. web/live.js uses the existing authenticated state polling and per-sensor charts for all transports. Each account can have up to 32 sensors in total.
Current release. Use the Windows DNS-SD helper and Scan again. Each new tab signs in independently. Reload preserves the current session. Private accounts can verify a Docker Hub ID and manage 17 local simulator profiles. See README for linkage and deletion scope.

Account settings support password changes, email verification and Google Apps Script configuration by the administrator.

Named workspaces are registered under the signed account in home.db. Existing database paths remain unchanged. On restart the API restores virtual devices and Wi-Fi connections across all named spaces.

Rename and confirmed deletion apply to every private workspace, including the original personal space. Discussion lab is protected. Original personal spaces are registered once without moving existing databases. Deleted spaces stay deleted after restart. Deletion retires the registry entry and stops virtual and Wi-Fi monitoring. Startup retries pending database removal.
The private workspace dropdown includes Personal workspace. Only Discussion lab has a dedicated button.
Settings → Change password → Forgot password? uses a session-bound single-use code. First-email setup requires a recent login. Configure Google Apps Script locally.

See [Google Apps Script setup](MAIL.md) for account verification and recovery.
