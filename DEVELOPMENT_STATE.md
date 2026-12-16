# Development state · 13 December 2026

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
| demo/ | Actual video, screenshot, PDF, labels and evaluation export |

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

The publisher sends one MQTT observation every four seconds. Scenario commands accept an enumerated case only. The API subscribes at QoS 1 and deduplicates by event ID. The subscriber validates the flow, then extracts rates and size statistics. The isolated lab uses metadata rather than Kali tools, Zeek or CICFlowMeter. Python thresholds convert counts and flags to a bounded vocabulary. Suricata processes a one-record offline PCAP for each new flag combination, with cached decisions thereafter. It never reads host traffic. This tests metadata correlation, not raw packet detection. The broker and devices require no host network privileges.

Both models are retrained at API startup. The input order is Rate, AVG, Std, Min, Max, TCP, UDP, ARP, ICMP and syn_flag_number. Lab size statistics use ten synthetic sizes. Protocol indicators are binary, ICMP and SYN are absent in lab fixtures. The label and case name never enter classification. Initial reference windows use 40 seeded clean rates per device. Update only on unflagged events and retain 80 rates. A deviation of four standard deviations triggers the behavioral detector. The ML vote requires both probabilities to reach 0.85. Any detector can raise one merged alert. A rule corroborated by ML or behavior is High. A rule or behavior alone is Medium. ML alone is Low.

Device risk is capped at 100. Each declared finding adds 15 and each High, Medium or Low alert within one hour adds 30, 15 or 5 respectively. Home risk is the rounded mean across inventoried devices. This is a transparent heuristic, not a calibrated probability. Approval is the default according to chapter 2. Automatic mode requires High severity. A block filters the simulated scenario source 192.0.2.50 for the selected device while allowing controller 192.0.2.1. Isolation pauses the entire simulated device. The database enforces policy even while the retained MQTT state propagates. Restore clears that device's restriction.

The report ERD is implemented with denormalized device baselines and notification state. Static users come from configuration, with password hashes in process memory. Actor names are persisted on actions, reports and explanations. No raw credentials go into SQLite. The two-hour session key rotates at restart. There is one API worker. Never scale replicas against the same SQLite file.

## Operations and limits

From the project root with .env configured

```bash
docker compose build api
docker compose up -d --wait
docker compose exec api python -m unittest discover -s tests -v
docker compose build browser
docker compose run --rm --no-deps browser
docker compose down
```

All six tests and the browser workflow passed on Docker Desktop. See [TESTING.md](TESTING.md) for measured results. External provider validation remains pending credentials. The service is designed for a trusted single-machine lab. Self-signed TLS, environment secrets, internal anonymous MQTT, persistent unbounded history and best-effort notification delivery are prototype constraints. The signed-in demo contains synthetic observations only. The original academic files are preserved in the workspace.

## Account isolation update

Self-registered users manage private virtual devices and CSV data. The original home.db remains the admin lab and credential registry. Each other account uses a separate workspace database keyed by a digest of the signed session subject. Only the admin workspace publishes policy to MQTT or uses configured external services. The reserved viewer account has a separate read-only workspace. Virtual devices generate observations on dashboard refresh. CSV-only devices receive observations on import. No physical device pairing is performed.

## Live device update
The personal Docker service now generates private virtual device flows independently of dashboard visits. Registration is persisted and restored at startup. Wi-Fi sensors use the adapters below.

## Wi-Fi adapters

app/wifi.py connects only to the explicit local IP and fixed protocol endpoints. Home Assistant, Shelly and MQTT run per-sensor background tasks, with encrypted settings and pause/resume state stored in the owner's database. The wifi.key file belongs to the Docker volume. No new host ports or changes to the internal Mosquitto listener are required. web/live.js uses the existing authenticated state polling and per-sensor charts for all transports. Each account can have up to 32 sensors in total.
Current release. Use the Windows DNS-SD helper and Scan again. Each new tab signs in independently. Reload preserves the current session. Private accounts can verify a Docker Hub ID and manage 17 local simulator profiles. See README for linkage and deletion scope.

Recovery requires Gmail configuration by the local administrator. No sender secret ships in the archive. Existing accounts add their account email after login.

Settings next to Sign out contains account password changes, account email changes and admin-only Gmail setup.
Windows Startup now opens Haven-Start.html via a regular Edge shortcut. Keep this file at the workspace root. No shell command runs from the dashboard shortcut.

The single Account email section also configures Gmail delivery for admin. Existing email changes require the current password followed by a code to the old address.

Named workspaces are registered under the signed account in home.db. Existing database paths remain unchanged. On restart the API restores virtual devices and Wi-Fi connections across all named spaces.

Rename and confirmed deletion apply to every private workspace, including the original personal space. Discussion lab is protected. Original personal spaces are registered once without moving existing databases. Deleted spaces stay deleted after restart. Deletion retires the registry entry and stops virtual and Wi-Fi monitoring. Startup retries pending database removal.
The private workspace dropdown includes Personal workspace. Only Discussion lab has a dedicated button.
Settings → Change password → Forgot password? uses a session-bound single-use code. First-email setup requires a recent login. SMTP credentials must be configured locally.

Brevo supersedes the earlier Gmail setup. Configure once as admin. All recipients including admin verify account addresses independently before requesting a reset. No service credentials ship in the archive.
