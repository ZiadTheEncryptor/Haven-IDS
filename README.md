# Haven · Smart Home Intrusion Detection

**A local security lab for exploring how smart devices behave, why an alert fires and what happens after a response.**

**Continuing this project with Codex or another AI?** Read the [AI handoff](README_AI.md) and [contributor instructions](AGENTS.md) first. They explain the current build, data boundaries, verification and what to update after each change.

[Watch the walkthrough · English captions](showcase/walkthrough.webm) · [Install Haven](#install-on-another-computer) · [Evaluation](TESTING.md) · [Engineering notes](DEVELOPMENT_STATE.md)

![Home dashboard with three simulated devices and their usual packet rates](showcase/preview.png)

## Console appearance

The sun or moon in the header switches between light and dark palettes on this browser. Page links appear once, in the header on wide screens or in a menu on narrower screens. The inventory shows current and usual rates, risk and container checks. Expand **Lab packets** under Traffic & alerts for recent datagrams. The chart shows simulated sample rates. Keyboard users can open the navigation with Enter and return to its trigger with Escape.

## Start a fresh Discussion lab run

As admin, select **Discussion lab**, click **Reset lab** beside it then type **RESET** in the dialog and click **Reset lab** to confirm. Cancel to keep the current run. Export any reports you need first. This permanently removes simulated observations, alerts, explanations, response history and learned device baselines. Device risk and Home risk start at zero. Only alerts from the last hour contribute to risk. Static lab findings remain visible for reference. The three simulators resume automatically, so fresh observations appear within seconds. Accounts, settings, physical sensor readings and private workspaces are preserved. The lab itself stays in place.

## Follow one incident

[Watch the 39-second walkthrough with English captions](showcase/walkthrough.webm). All readings come from simulated devices in a disposable workspace.

![Traffic and alerts showing the simulated camera spike at 1,200 packets per second](showcase/traffic.png)

1. **Observe** the camera, light and plug returning UDP samples on the private Docker network.
2. **Simulate** a camera traffic spike in *Traffic & alerts*. Haven adds a labelled observation inside the lab.
3. **Investigate** the alert using the matched rule, device baseline and model scores.
4. **Respond** by isolating the simulated camera. Open *Response log → Change response → Restore* to restore it. History keeps the earlier decision.

![Alert review in a disposable demonstration account](showcase/alert-preview.png)

## How it works

```mermaid
flowchart LR
  A[FastAPI] -->|Requests| M[Mosquitto]
  M --> D[Docker devices]
  M --> S[Scenario simulator]
  D -->|UDP| G[Workspace policy gate]
  S -->|UDP| G
  G --> A
  A --> R[Offline Suricata rules]
  A --> B[Device baseline]
  A --> P[Random Forest and XGBoost]
  R --> H[Hybrid decision]
  B --> H
  P --> H
  H --> Q[(SQLite)]
  Q --> U[Haven dashboard]
  U -->|Lab response| A
  A -->|Device policy| G
  A --> O[Prometheus and Grafana]
```

Each account can organize devices in separate workspaces. Compatible Wi-Fi devices supply live readings through MQTT, Shelly or Home Assistant. These readings appear separately from the classifier inputs. Response controls affect simulated devices only.

## What the tests showed

Across **144 controlled lab observations**, the hybrid detector flagged all 96 simulated incidents and none of the 48 normal observations. Signatures alone also matched every deliberately constructed case. The earlier detector flagged three short bursts. Moderate rate-only TCP bursts now require confirmation, so a one-off anomaly can pass.

| Lab detector | Precision | Recall | F1 | False positive rate |
| --- | ---: | ---: | ---: | ---: |
| Signatures | 100% | 100% | 100% | 0% |
| Behavioral baseline | 100% | 62.50% | 76.92% | 0% |
| Hybrid | 100% | 100% | 100% | 0% |

These results describe the fixtures only. See [test methodology and limitations](TESTING.md) for the separate public-data evaluation and the impact of class imbalance.

**Dataset credit** · The ten-feature sample in `data/cic.csv` comes from the Canadian Institute for Cybersecurity, University of New Brunswick, [CICIoT2023](https://www.unb.ca/cic/datasets/iotdataset-2023.html). See Neto et al., [CICIoT2023: A Real-Time Dataset and Benchmark for Large-Scale Attacks in IoT Environment](https://doi.org/10.3390/s23135941), Sensors (2023).

## Install on another computer

Open the repository on GitHub, choose **Code → Download ZIP** and extract it. Open a terminal in the extracted folder containing `compose.yaml`. For development use a Git clone. In an owner clone, setup automatically installs the documentation check unless you have a custom hook or hooks path. An extracted ZIP has no Git hooks. See [contributor instructions](AGENTS.md).

Each new computer starts with a separate local database and new credentials. The original Discussion lab history, saved passwords, Google Apps Script key and sensor readings stay on the original computer. Keep your original installation intact. Configure email delivery separately on a new installation if needed.

## Run on Windows with Docker Desktop

Use Linux containers, WSL2 integration with Ubuntu and at least 8 GB host RAM. Docker Compose v2 or later is required. Allow several GB for image builds. No host Python or Node installation is required.

PowerShell from the delivered folder

```powershell
if (!(Test-Path .env)) { ./setup.ps1 }
docker compose config -q
docker compose build api broker grafana
docker compose up -d --wait
docker compose ps
```

Equivalent commands in Ubuntu with Docker Desktop integration enabled

```bash
test -f .env || sh setup.sh
docker compose config -q
docker compose build api broker grafana
docker compose up -d --wait
docker compose ps
```

The first build downloads Python, Debian packages including Suricata, Python dependencies and service images. Ubuntu setup uses openssl. The public training sample is included. The database and local certificate persist in the state volume.

- Open [Haven](https://127.0.0.1:8443) in a browser. The local certificate is self-signed. Compare its SHA-256 fingerprint with the command below before accepting the warning for this local site.
- Use `admin` with ADMIN_PASSWORD or `viewer` with VIEWER_PASSWORD from the local .env. The built-in viewer is read-only in a separate empty workspace. Only admin controls the Docker lab.
- [Grafana](http://127.0.0.1:3000) uses admin and GRAFANA_PASSWORD on first launch. It uses HTTP on loopback. Grafana persists its own password after initialization.
- Keep .env private. Never include it in your submission. The setup scripts create random credentials once. Avoid sharing screenshots of the file or expanded Compose configuration.

```bash
docker compose exec api python -c "import ssl,hashlib; print(hashlib.sha256(ssl.PEM_cert_to_DER_cert(open('/state/localhost.crt').read())).hexdigest())"
```

## Local HTTPS address

Haven publishes HTTPS on loopback ports 443 and 8443. On Windows, run `./enable-haven-name.ps1` once from an administrator PowerShell prompt in the project folder. The script adds a local hosts entry for `127.0.0.1 haven.local` and refuses conflicting entries. On Linux, configure the same entry in `/etc/hosts`. Confirm the name resolves to loopback before using [https://haven.local](https://haven.local) or the startup shortcut. The original [loopback address](https://127.0.0.1:8443) works independently of the name. Sign in again when changing addresses.

The server generates a self-signed certificate covering both addresses and localhost. Verify the fingerprint using the command above. To trust it on Windows, copy only the public certificate using `docker compose cp api:/state/localhost.crt ./haven.crt` and convert it with `certutil -decode haven.crt haven.der`. Compare `certutil -hashfile haven.der SHA256` with the fingerprint above. Import the verified certificate for the current user only. Each new installation or certificate renewal requires verification again. Never share the private key.

## Automatic startup on Windows

Enable Docker Desktop at Windows sign-in on each new PC. After the first Compose startup the nine lab containers use `restart: always`. Docker starts them again when its engine restarts. The test browser stays off.

For Chrome at sign-in, create a Windows Startup shortcut targeting chrome.exe with the full path to Haven-Start.html as its quoted argument. It uses no command shell. The page opens the local dashboard when the browser can reach it. If certificate checks prevent a direct probe it waits 20 seconds after the local Grafana icon loads, or two minutes overall, then opens the dashboard. Browser certificate checks and manual login still apply. On a new PC, put a shortcut to Haven-Start.html in the Windows Startup folder. Keep the file in place.

Use `docker compose down` to keep the lab off across restarts. This removes the containers and preserves the named volumes. Run `docker compose up -d --wait` once to restore automatic startup. A manual container stop lasts until the engine restarts. The dashboard is unavailable while the PC sleeps or Docker is closed.

## Demonstration

1. Allow four seconds for device heartbeats. Show the three cards, baseline rates, simulated findings, home risk and live chart.
2. Run **DoS · camera**. A single labelled observation represents the incident. Review the newest High alert, Suricata result, ATT&CK reference, model probabilities and baseline deviation.
3. Review detector evidence, then choose **Isolate**. Watch the camera timestamp stop while other devices continue. Open **Response log → Change response → Restore**. Show the action log.
4. Run **Unauthorized MQTT**. Choose Block and replay. Hybrid detection drops the flagged sample. Restore via Response log → Change response to generate alerts again.
5. Search by device or technique, change severity, export PDF and Labels. Use Evaluation to compare methods and switch to CICIoT2023. Explain why the controlled fixtures favor the rules and why public results differ.
6. In **Attack simulations**, start with an active device and manual response mode. Run one case, review its detector evidence, choose Block and replay. Compare the original decision with the dropped sample in Response log → History. Try another case on the same device to see a separate decision.

| Simulated observation | Expected signal with the default baseline |
| --- | --- |
| Uniform UDP payloads · camera | Both ML models at a normal rate |
| Telemetry surge · light | Behavior |
| Rejected command · plug | Signature |
| Abnormal video burst · camera | Behavior + ML |
| Suspicious command payload · plug | Signature + ML |
| Login failure spike · light | Signature + behavior |
| Multi-signal flood · camera | All three |

These seven synthetic examples illustrate detector combinations. Each sends one summary, with no real attack. The models and device baseline determine the verdict. An anomaly alone does not prove compromise. The original eight cases still define the benchmark.

Attack simulations also includes three additional examples, bringing the total to 18. Choose Ask me first and use an active device. Restore an existing restriction only after reviewing it. Run Camera stream overload, Repeated login failures or Rejected command burst. Inspect the signature, behavior and model votes, then select Block or Isolate from Review. All ten Attack simulations follow the same Auto response policy. They are outside the benchmark.

7. Show the three Grafana panels. Use [the recorded demonstration](showcase/walkthrough.webm) as a backup.

## Architecture

```text
Docker services -> UDP receiver on lab bridge -> workspace policy -> SQLite
                                             -> offline Suricata signatures
                                             -> Random Forest + XGBoost
                                             -> per-device rate history
FastAPI -> MQTT sample requests -> device and scenario services
FastAPI -> authenticated HTTPS dashboard / PDF / CSV
FastAPI -> optional Telegram and chat completions provider
FastAPI metrics <- Prometheus <- Grafana
```

Only the API and Grafana have host bindings and a second bridge. The broker, devices, scenario publisher, Prometheus and browser tests use an internal network. The internal MQTT broker requires a dedicated password. Do not expose the broker or attach unrelated containers. Only the API handles optional external integrations. Device addresses displayed are logical lab identities. Response changes simulated publishing and ingestion, leaving host networking untouched.

### Inspecting the lab network

Open **Traffic & alerts → Lab packets**. Each MQTT request carries a fresh single-use ID. The receiving socket binds to the internal lab interface on UDP 38861. Haven matches the replying Compose IP and request ID to a workspace before processing a sample. A rolling window shows the last minute (up to 240 records) including payload sizes and policy decisions. No capture port is published to Windows. The monitor observes requested application datagrams, not arbitrary LAN packets.

The scenario container returns one labelled record for each supported simulation. For example, a DoS rate of 1,200 packets/s describes the input to the detector. The simulator does not produce a flood. Suricata still processes offline metadata. In Discussion lab, Block evaluates each validated sample against signatures, behavior and the combined RF/XGB vote. A detected repeat on the same device matching a blocked flow fingerprint is dropped before storage, baseline updates and notification. Scenario names are descriptive. Matching patterns can share a restriction. Changed patterns may require another decision. False positives can interrupt legitimate bursts. Isolation also stops regular sampling. The receiver rechecks policy inside the database transaction to reject in-flight samples. Restoration resumes sampling without reopening handled alerts. These controls apply at the Haven receiver and do not change host or router rules.

**Home → Device inventory** shows recent self-reported container checks for effective user, read-only root, effective capabilities and no-new-privileges. **Live IoT devices** checks the saved connection settings for TLS and credentials without displaying any secret. These are configuration indicators, not firmware or CVE coverage. Restart the API and all simulator services together when upgrading.

## Configuration

Choose **Create account** on the login page to create a private user workspace. Usernames are case-insensitive and use 3–30 English letters, digits, dots, hyphens or underscores. New passwords require at least eight characters, an uppercase A–Z and a punctuation mark or symbol. Self-registration never grants administrator access. Each signed-in user sees only their own SQLite workspace. Operators use Home for discovery and Device traffic for recent readings. Block readings stops collection for that connection in Haven. Restore readings resumes it. These controls do not filter network packets or change router access. Only admins can use simulations, CSV imports and lab reports. As admin, open **Private lab** and choose Start Docker device or Import CSV. Docker devices publish independently of browser polling. Use web/template.csv with any of the 17 device keys in the selector. Each key has one history. Remove device deletes that history, including CSV rows, events, alerts and responses. Stop preserves it.

Refreshing the page preserves sign-in. New tabs require login. Only a reload reuses the random selector from sessionStorage for the secure HttpOnly cookie. Sign out clears both. The server enforces a two-hour expiration. Local Docker simulations continue while signed out. Link Docker Hub optionally verifies a Docker ID with a read-only personal access token at https://hub.docker.com/v2/auth/token. Only the ID persists. Unlink clears that ID. Images and containers stay on the local Docker host. Use 2–32 packet sizes separated by semicolons, a rate above zero up to 5000 packets/s, and optional Normal or Suspicious labels. Limits are 500 rows and 200 KB. Explanations follow the operator’s AI preference. Personal evaluations cover labelled records, including simulations. Registered accounts persist in SQLite as individual salts and scrypt hashes. The two built-in accounts still use .env.

See [.env.example](.env.example). The five generated secrets are required. MQTT_PASSWORD authenticates the internal broker. METRICS_KEY authorizes the Prometheus scrape. AUTO_ISOLATE defaults to false. Set it to true to default to isolation for all detected lab scenarios regardless of severity.

### Notifications & AI

Settings lets each operator choose local explanations or Gemini, and a Telegram severity threshold across their own workspaces. On a provisioned installation the admin starts with Gemini and High alerts. Other accounts start offline and must pair their own private chat. Send the exact pairing message shown in Settings to the bot and confirm within five minutes. Keep it private. Telegram is limited to one alert per minute per account. Explain alert in Gemini opens an external draft and copies the English question. The v1.2 helper uses a numeric URL fragment for category, severity, votes, model scores and deviation. These may be visible to Google and browser history. Review before sending. Without the helper paste the copied question. If copying fails a selectable version appears. Google may use free-tier prompts and responses for training.

### Research tools

Discussion lab Evaluation compares individual and paired detectors with the hybrid on 144 synthetic examples. The CICIoT2023 joint score is the lower model probability. ROC and PR charts sample up to 180 points, while AUC and AP use all test scores. Threshold exploration never changes the 85% policy. Separate clones exclude ICMP flood during fitting and test on that family plus benign controls from the same dataset. This is not external validation.

Review or Response log on new detections shows the fingerprint and XGBoost TreeSHAP contributions in log-odds. Detection timing excludes explanations. Automatic response timing includes detection through policy write before commit. Notification timing measures adapter calls only. Startup benchmarks include fixture generation in throughput, process CPU relative to one core and peak process RSS. See Evaluation, PDF and Grafana via haven_bench_* gauges. No router rules are changed.

### Roku assistant

Try “Riskiest device?” → “Why?” → “Should I isolate it?” or “What changed in the last hour?”. Roku remembers the current subject in this chat, rechecks the selected workspace and can open a pending alert for admin review. The review button never applies a response. Compare suggested containment with expected activity first. Last-hour figures cover stored samples and response actions, including revisions. Live connections use retained reading counts and connection warnings, without a lab risk score.

Ask “Explain TreeSHAP” or “Explain the CICIoT dataset” for a local answer with a source label. The bilingual guide uses reviewed extracts and summaries. Private academic documents are not uploaded. These features require no paid service.

Open the smiling Roku shield at the bottom right after signing in, or choose Review → Ask Roku on a lab alert. Ask Roku on an alert automatically posts a question about its cause and next steps. The local reply includes detector evidence and guidance. Reopening the shield keeps the conversation without resending. Roku animates incoming replies word by word. Enable reduced motion on your device for immediate display. Ask follow-up questions in Arabic or English. New chat clears the selected alert and conversation. Switching workspaces, signing out or reloading also clears chat. Try “Investigate camera” for a one-hour timeline with the five most recent detections, detector signals and decisions. For linked sensors Roku summarizes retained readings and connection checks. “Open Response log”, “Show High alerts”, “Show high-risk devices” (70 or above) and “Generate a security report” use existing role permissions. In a lab, “Block alert #12”, “Isolate camera” and “Restore last blocked attack” offer an admin confirmation. Verify the alert and target first. Physical network controls still require their dedicated UI.

Smart notices appear above the closed shield for a new pending High alert or new connection warning, at most once per minute while Haven is open. They default to on. Change them in Settings per browser, account and workspace. Admins can ask directly without changing modes, for example “Why hybrid detection?”, “Limitations?” or “Quiz me”.

Roku matches Arabic or English per question, answers dashboard and common questions locally. Ask which device needs attention. Lab scores reflect the last hour including handled alerts. For live devices, connection warnings guide review without assigning a numeric risk. Unresolved questions automatically use Gemini when provisioned, independently of the router guidance preference. General questions can go to Google with only the question. For Haven support Google may receive the question, role and optional alert category, severity, detector flags and model scores. Never enter secrets or personal information. Free-tier content may be used for training. During the shared ten-second cooldown the chat waits and retries automatically up to twice. New chat cancels pending retries. Roku retries a transient connection failure once. It can use a matching local reference or offer a retry button. Missing credentials, quota and provider errors may still limit cloud answers. The viewer uses local help only.

The local installation uses Fernet-encrypted files under /state (gemini.fernet and telegram.fernet) and channels.sqlite for account preferences. They are excluded from Git and transfers. Use a dedicated free-tier Gemini project without billing and a dedicated BotFather bot. Never share credentials or commit your state volume.

For legacy Discussion lab integrations without these encrypted files, set TELEGRAM_TOKEN and TELEGRAM_CHAT_ID for a bot and chat you control. Enabled notifications send severity, device name, title and technique for each alert. Delivery status is visible in Review. For optional AI explanations provide LLM_URL as a full HTTPS chat completions endpoint, LLM_MODEL and LLM_API_KEY. Only the alert category, severity and a short description go to the provider when requested. A labelled local summary is available offline. The assistant cannot trigger actions. Apply changes with `docker compose up -d --wait`.

## Tests, shutdown and troubleshooting

```bash
docker run --rm --network none -v "${PWD}/tests:/lab/tests:ro" homeids:local python -m unittest discover -s tests -v
docker compose build browser
docker compose run --rm --no-deps browser
docker compose logs --tail 50 api broker scenario
docker compose down
```

Run browser tests only in an isolated disposable installation with active devices, default settings and external integrations disabled. They add labelled observations and action history to this lab. The test image includes Chromium, Playwright and FFmpeg. See [TESTING.md](TESTING.md) for results, exports and limits. Start again with `docker compose up -d --wait`. A normal shutdown preserves named volumes.

- If Docker is unreachable, start Docker Desktop and verify `docker version` shows a Linux server. Enable Ubuntu under Resources → WSL Integration.
- For a port conflict free 443, 8443 or 3000, or change only the host port in compose.yaml. Use the corresponding URL.
- If the dashboard is empty, check broker logs, wait for subscriptions and restore isolated devices from Response log → Change response. An active device without telemetry for 15 seconds appears offline.
- A restart invalidates JWTs. Sign in again. After a source change rebuild api and run Compose up again. If a provider fails check the environment values and network access without printing secrets.
- This prototype keeps local history until removed by the operator. Shut it down when the demonstration is finished to avoid continuous database growth.

See [DEVELOPMENT_STATE.md](DEVELOPMENT_STATE.md) for implementation choices and [the evaluation export](showcase/evaluation.json) for the detailed counts.


## Personal Docker devices

Start Docker device activates one instance of each supported type per account. New flow summaries arrive every four seconds even with the dashboard closed. Stop Docker device pauses that stream without deleting history.

## Nearby Wi-Fi

#### Wi-Fi router and real access controls

On Windows the helper checks the preferred IPv4 route at startup, after address changes, on Scan again and every minute. It matches a UPnP Internet Gateway presentation host to the active Ethernet or Wi-Fi gateway. On Windows x64 it also reads manufacturer and model fields from cached WPS information for the current access point when available. A mesh access point may differ from the router. Missing announcements, restricted location access or a VPN may prevent identification. The result expires after 100 seconds. This describes the Haven host network. Detection neither grants control nor requires opening router management to the internet.

Home shows compatible announcements and authorized Home Assistant entities. Device trackers report presence, not verified IoT identity. The router model appears only in Settings when advertised. No manual profile or router administration links are used. Choose Ask Roku under Settings → Router connection for English guidance based on the connection stage. If the provider is unavailable, local instructions remain available. Open Gemini checks the local helper at click time. If absent, Haven requests a clipboard copy and opens Gemini, with a manual text fallback if denied. Download Haven-Gemini.zip from the installation option in Router connection and extract it. To prefill the draft once per browser profile, enable Developer mode in Chrome Extensions and use Load unpacked on the reviewed Haven-Gemini folder. Keep the folder in place. The helper inserts a fixed stage-specific question in an empty Gemini editor only. Review it and press Enter yourself. Explain alert includes response and recovery steps for the lab.

To use a compatible router, first authorize its integration in Home Assistant. Configure a dedicated, reversible policy for one client, exposed as **switch.haven_block_DEVICE** or **switch.haven_isolate_DEVICE**. Replace DEVICE with a unique lowercase identifier. ON must apply the restriction and OFF must restore access. Invert allow-access switches with a Home Assistant template if needed. Internet denial alone does not isolate a client from the LAN. Never use a power switch, the gateway or your management client. Keep independent recovery access.

Haven automatically looks for compatible switches on enabled HTTPS Home Assistant links in this workspace. If none are available, open **Settings → Router connection**. Choose a discovered Home Assistant address or enter its private IPv4 address and a Home Assistant access token once. Use a trusted HTTPS endpoint on port 8123 with a certificate valid for its IP. Check and save verifies hub access and encrypts the connection locally. Monitoring works without policy switches. Only dedicated policies expose network controls. Repeat per workspace. The router admin password cannot be used here. **Forget saved hub** removes this settings entry only. Independently linked sensors can still supply controls. Connecting and forgetting do not issue router actions. Use a narrowly authorized account. Haven checks the entity name, not the underlying firewall mapping. Review the target and confirm with your Haven password. A successful response verifies the Home Assistant switch state only. Verify connectivity independently. Restore the policy before removing or pausing the link. Block readings does not change router policy.

Run discovery/enable.ps1 once on Windows to compile the included helper and start it at sign-in. At sign-in and on Scan again, a local Windows helper browses Shelly, Home Assistant and MQTT services through DNS-SD on wireless interfaces. It also listens for announcements. The API reads the results through a read-only mount and writes a signal in a separate requests mount. Results expire after five minutes. Matching advertisements are hints, not proof of identity. Check the endpoint before sharing any device credentials. Unannounced, sleeping, isolated or proprietary devices may be absent. The list is shared by local operators on this machine. Connected readings and credentials remain private to the account. No firewall settings are changed.

## Home Wi-Fi telemetry

Choose a service under **Live IoT devices → Nearby on Wi-Fi**. The computer running Docker needs a route to the specified private IPv4 address. Haven does not scan the network, change devices, join a wireless network, provide camera video or collect Wi-Fi passwords. Pick a device or hub you own and can access. A device that only speaks a proprietary cloud protocol needs a compatible integration in your own Home Assistant installation or an MQTT gateway first. A Wi-Fi connection alone is insufficient.

1. **Home Assistant**. Select your Home Assistant instance on port 8123. Paste a token for a dedicated account restricted to the intended devices. Load my devices requests the [states list](https://developers.home-assistant.io/docs/api/rest/) and displays supported entity IDs and names. Select an entity or type its ID, set the measurement if necessary, and click Connect Wi-Fi device. Add another entity for a separate reading. States are refreshed every five seconds. Automatic matching handles common numeric device classes, light brightness, fan percentage, climate current temperature, open/closed, locks, motion, wet/dry, camera activity and other basic binary states. Unsupported states or units need a compatible Home Assistant template sensor. Use the units shown in the selector. Climate temperature assumes Celsius unless the entity supplies a Fahrenheit attribute.
2. **MQTT**. Select your broker and enter a read-only subscriber account and one exact state topic, e.g. home/livingroom/power. Ports are 8883 with TLS or 1883 without. Pick power for a plain numeric value in watts. Automatic mode accepts ON/OFF or JSON such as {"temperature":22.6,"humidity":50}. For nested payloads select the field path, e.g. ENERGY.Power, and the power metric. State, battery, occupancy, contact, water_leak and illuminance are supported for common gateway payloads. Retained messages are ignored to avoid presenting old data as live. The internal simulation broker is separate and should never be exposed.
3. **Shelly**. For compatible Gen2+ switches and plugs select the device and switch channel, typically 0, and its device password if configured. The [Switch.GetStatus](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/) adapter reads available relay state, power, voltage, current and energy. HTTP uses port 80 and HTTPS uses 443. This is a read-only status integration.

Use TLS whenever supported. Certificates must match the supplied IP and be trusted by the API container. Plain HTTP and MQTT are unencrypted. Never send credentials over an untrusted network. Haven stores encrypted connection settings in the owner's database and the encryption key separately in the persistent Docker state volume. Protect access to the volume. Pause stops a subscription while retaining settings. Remove deletes its settings and saved readings. To correct a saved address or credential, remove and reconnect that source. No sensor credentials are included in exports.

Wi-Fi readers continue while the browser is closed and resume with the API. The latest 60 readings per device are stored in the private workspace. The chart uses the first metric. A Live label indicates recent reception, not proof of a physical change. Slow publishers may show Last reading. If no data arrives, check that your PC can reach the hub, that the selected address, port, topic, token and TLS setting match its configuration and that the device publishes supported values. These measurements are separate from simulated IDS traffic and are not fed into the lab classifier.

## Email recovery

See [Google Apps Script setup](MAIL.md) for account verification and recovery.

The sender is independent of every account email, including the administrator's. Under Settings → Account email or Verify email, enter an address and request a code. Enter the eight-digit code within ten minutes in the same signed-in tab. Existing and newly registered emails require activation before use for password resets. For a first activation more than ten minutes after sign-in, confirm the current Haven password. To change a verified address, confirm your Haven password, enter the code sent to the old address and verify the new address. The old address stays active until completion.

Choose Forgot password? on the login screen. On the Haven PC use the emailed link. For email read on another device, copy the code into Haven on the PC. A code expires in 15 minutes. Requests within 60 seconds do not resend. Issuing a replacement invalidates the previous code. Resetting a password invalidates that account's previous browser sessions. Built-in admin and viewer passwords reset this way take precedence over the original environment defaults in the persistent database. Logging in still uses a username. Self-service recovery is unavailable until the sender and the account email are configured.

## Forgot password in Settings

Open Settings → Change password → Forgot password? and choose Send code. Haven sends a single-use code only to your saved address. Verify it in the requesting tab and save a new password within 15 minutes. Signing in again is required after success.

If you do not have a verified address, Settings directs you to activate one before requesting a separate password reset code.

## Account settings

Open Settings beside Sign out to change your own password. Enter your current password, then enter the new password twice. Saving invalidates previous sessions and outstanding recovery codes. Sign in again with the new password. This works without email delivery. The sender configuration is visible only to the administrator.

## Named workspaces

Registered users and administrators can choose + New workspace and enter a unique name with up to 48 characters, including Arabic. The new workspace opens empty. Use the dropdown to switch between all private workspaces, including Personal workspace. Discussion lab retains its own admin button. Each tab keeps its own selection on reload. A fresh login opens Discussion lab for administrators. Other accounts open the original personal space or their oldest remaining space.

Each named space has its own devices, imported data, Wi-Fi connections, Docker Hub link, alerts, actions, reports and evaluations. The nearby list still reflects the Wi-Fi network of the host PC. Connecting a device saves it only in the active space. Password and email settings apply to the account. The built-in viewer stays read-only.

### Rename or delete a workspace

Select any private workspace, including Personal workspace, then choose Rename to change its name without moving its devices or history. Delete opens a confirmation dialog showing the workspace name. Cancel leaves everything in place. Confirming permanently removes that workspace's stored data and stops its monitoring. It does not delete physical devices, external accounts or files previously downloaded. Haven switches to a remaining private workspace when available. After deleting the last private workspace, administrators return to Discussion lab and users can create a new space from their empty dashboard. Only Discussion lab is protected from renaming and deletion.

## Admin workspaces

A fresh admin login opens Discussion lab with its original Docker services and history. Select Personal workspace for private simulations, Docker Hub linking, imports, Wi-Fi devices and reports. A refresh retains this choice in the current tab. Both workspaces share the admin login and email. Personal device removal cannot delete the discussion lab's simulated devices. Background collection continues across workspace switches.


## Dashboard navigation

At 1120 CSS pixels and above, select a page in the header. Below that width, open the menu beside Haven.

- **Home** shows risk, observation totals, Wi-Fi connections and device inventory.
- **Private lab** (admin only) manages Docker devices, CSV imports. Switch from Discussion lab to a private workspace to add devices.
- **Traffic & alerts** runs scenarios and compares the latest packet rate with the usual rate. Filtering the chart selects one device within the newest 60 readings. Alerts lists only items awaiting a response. Pages show five alerts, highest severity first and newest first on ties.
- **Response log** shows up to five alerts per page, each with its latest response. History shows changes and each new blocked sample with its detector evidence. The row summarizes the latest drop and total. Dates and sorting include drop activity. Filter by local response date, danger level and action. Sort newest or oldest first. Change response edits one decision and preserves history. Use Change response → Restore on the selected restriction. Removing isolation leaves independent attack filters in force. This records the restoration in History without reopening the alert or replacing its response. Controls apply to the lab, not a physical network firewall.

### Updating a previous installation

Keep the existing .env file. If MQTT_PASSWORD is missing, append a fresh random 48-character hexadecimal password with a password manager. Keep this password separate from account and metrics credentials. Rebuild api, broker and grafana together. The API and simulators run as UID 10001 with a read-only root filesystem.

For a previous root-owned installation, stop the stack and migrate only the Haven state volume once before starting the updated API. Keep a protected local backup and confirm the Compose project name first.

```sh
docker compose stop
docker compose run --rm --no-deps --user 0:0 --cap-add CHOWN --cap-add DAC_OVERRIDE --entrypoint sh api -ec 'chmod 700 /state && chown -Rh 10001:10001 /state'
docker compose up -d --wait
```

Login allows 15 attempts per account per ten minutes, resetting the account counter after successful login. The installation also permits 100 login requests and ten registrations per ten minutes. The internal MQTT broker requires credentials and has no host port.

### Monitoring and response controls

- In Settings, expand Verify email to see how verification enables password resets. Verified users can opt in to [high severity email notifications](MAIL.md).
- On Traffic & alerts, choose Auto response for the selected workspace. The default is manual unless the discussion lab has AUTO_ISOLATE enabled. Block and Isolate apply to new detected scenarios at Low, Medium and High. Ask me first leaves every decision to the operator. When a scenario produces no alert, Review event allows a manual restriction with zero risk points. Switching modes leaves existing restrictions in place. CSV imports remain reviewable and never alter device policy automatically.
- Device inventory distinguishes static lab findings from warning patterns in the most recent 60 stored observations for each device. These checks review metadata and do not inspect firmware or probe physical devices. The PDF summarizes risk, next steps, up to 30 alerts to review by priority, five recent responses and a separate synthetic test summary. Detailed assessments remain in Device inventory.
- Ask Roku explains evidence in Haven. Explain alert in Gemini opens the external site. Search Response log by device, alert, technique or actor. The dashboard keeps handled alerts out of the pending queue.

Signed-in admin and operator accounts save their own theme on the server across workspaces. Sign-in and read-only viewer theme changes are temporary. Mail delivery and discovery infrastructure are site-wide. A locally retired viewer is unavailable even if its bootstrap password remains configured.
