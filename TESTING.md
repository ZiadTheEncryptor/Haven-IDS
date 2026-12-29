# Verification · 13 December 2026

## Research checks

Use the disposable reset suite for TreeSHAP rendering, threshold switching and independent filters. Unit coverage includes migrating a label-based restriction, matching a renamed flow, XGBoost log-odds reconstruction and positive throughput. Latency varies with hardware and cache.

## Executed checks

Windows PowerShell, Docker Desktop Linux engine, Compose v5.8.1. The original Bookworm build failed because its configured repositories did not provide Suricata. Switching to the Python 3.12 Trixie base resolved it. A preliminary run before image export failed to find the image. The same run succeeded after the build completed. Local direct HTTP checks timed out in the restricted shell. The Windows host check with Docker access returned HTTP 200 for Haven and a healthy Grafana database.

| Check | Expected | Observed |
|---|---|---|
| Compose config, build, up and recreate | Eight running services, healthy API | Passed, persisted history after recreate |
| Normal observations | Three devices, initial risk 0, no alerts | Passed |
| Eight fixture variants | Correct family and technique for every observation | Passed via Suricata and dashboard |
| Automatic response | Block and Isolate cover Low, Medium and High. Review of an unflagged test event adds zero risk | Passed with temporary SQLite |
| Manual block and duplicate | Clean samples accepted, matching hybrid positives dropped, no duplicate writes | Passed |
| Metrics | Known confusion matrix and zero denominator handled | Passed |
| Notification and AI adapters | Disabled, successful and timeout paths | Passed with simulated HTTP responses |
| Chromium sign-in and permissions | Anonymous denied, viewer cannot act, admin can run | Passed |
| Search, review and explanation | Matching alert and labelled offline summary | Passed |
| Browser block and isolation | Replay reports a hybrid drop. Restore via Change response keeps the alert handled | Passed |
| Export and UI | PDF signature, labelled CSV, metrics table, no JS errors, no overflow at 390px | Passed |
| Grafana | Three panels and nonempty Prometheus query through Grafana | Passed |

No live Telegram messages or paid LLM requests were made. The provider test deliberately logs two warnings for timed-out calls. The Linux containers were run from Windows. A separate interactive Ubuntu session was not used.

## Reproduce

Run from the root after the [README](README.md) startup commands, with default .env settings and three active devices. Browser tests write real lab history. Restore restricted devices first.

```bash
docker compose config -q
docker compose exec api python -m unittest discover -s tests -v
docker compose build browser
docker compose run --rm --no-deps browser
docker compose run --rm --no-deps -v "${PWD}/demo:/demo" browser python /tests/demo.py
```

The last command replaces the demonstration exports. The six unit tests use temporary databases. Evaluation regenerates the same seeded set on startup and does not score the changing live history. The exported labels.csv records the live stream separately.

## Synthetic benchmark

The ten curated Attack simulations are excluded from these metrics. The disposable browser test runs all seven through the scenario service, applies Block, checks the replay evidence and restores the device. Unit tests compare stored detector evidence with the drop reason.

48 normal controls including three legitimate bursts, 12 positive observations per scenario, 144 total. The same controls are reused for each per-scenario breakdown. TP counts flagged positives, TN accepted normals, FP flagged normals and FN missed positives. Precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = 2TP/(2TP+FP+FN), FPR = FP/(FP+TN). Empty denominators return zero.

| Detector | TP | FP | TN | FN | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Rules |96|0|48|0|100%|100%|100%|0%|
| RF |39|16|32|57|70.91%|40.63%|51.66%|33.33%|
| XGBoost |24|0|48|72|100%|25%|40%|0%|
| Joint ML |24|0|48|72|100%|25%|40%|0%|
| Behavior |60|0|48|36|100%|62.50%|76.92%|0%|
| Hybrid |96|0|48|0|100%|100%|100%|0%|

Rules and hybrid tie on these deliberately constructed cases. Before tuning, the three benign bursts triggered behavior alone (8.79, 10.60 and 8.56 standard deviations). They now await confirmation without training the baseline. This can miss isolated moderate anomalies. Repeating the same generator with seeds 101, 202 and 303 produced 96 detections and zero false positives per run. These are synthetic replications, not independent validation. The public models transfer poorly to these simplified device summaries. These measurements provide no estimate of real-home effectiveness.

## CICIoT2023 subset

Source attribution follows report reference 6, [Neto et al.](https://doi.org/10.3390/s23135941). [CSV mirror](https://huggingface.co/datasets/bencorn/CIC-IoT-2023/blob/main/CSV/MERGED_CSV/Merged01.csv), bytes 0–4,999,999. Discard the trailing partial row and retain the ten features in DEVELOPMENT_STATE plus Label. The included data/cic.csv has 24,214 rows before cleaning, SHA-256 3C9BBFEE67D118B957A7381F7234BCFCAB476731F3BAE04417152110B897D4FE. Check upstream usage terms before redistribution.

Drop nulls and exact duplicates, split 75/25 with binary stratification and seed 471. BENIGN is negative. Public results use the default classifier decision threshold. Lab results above use the stricter 0.85 threshold. The 5,655 held-out rows contain only 142 benign examples. This is a row-level sample of one file, with possible correlated flows across splits. Per-class counts use only classes present in the holdout against benign controls.

| Model | TP | FP | TN | FN | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| RF |5474|34|108|39|99.38%|99.29%|99.34%|23.94%|
| XGBoost |5383|2|140|130|99.96%|97.64%|98.79%|1.41%|

See [evaluation.json](showcase/evaluation.json) for all class and scenario counts. The public RF false positive rate illustrates why a high aggregate F1 can be misleading.

## Private workspaces

The isolated Chromium test in tests/signup.py passed for two newly registered accounts, including empty initial state, CSV validation, import, virtual device simulation, alert actions, exports and denied cross-account alert access. The deployed admin retained three devices and 21 alerts. The reserved viewer showed zero devices and zero events. Six core tests passed after deployment.

## Wi-Fi verification

All eight unit tests passed including conversion, encryption and reader restoration. tests/wifi.py ran on the isolated Docker lab using an additional Mosquitto broker and publisher, plus HTTP fixtures for Shelly and Home Assistant. Chromium verified entity selection, temperature conversion, live watt readings, history updates with the page closed, denied cross-account operations, validation, pause/resume and removal. Nine deployed services were running. No physical Wi-Fi devices, real Home Assistant tokens or TLS-enabled hubs were used for testing.
December 15: Tested nearby selection with a simulated Shelly announcement and saved Home Assistant selection with fixtures. No physical device verified. Arabic captioned tour played to completion in Chromium (55.2 s).
December 15 update. Nine unit tests passed. Isolated Chromium tests covered Wi-Fi fixtures, account isolation, CSV, PDF, rescan, a live Docker thermostat and deletion of camera history while retaining plug alerts. A simulated Docker Hub response verified ID linking and unlinking. Live Chromium test checked fresh tabs, close and reopen, and scan requests. No physical device or real Docker Hub token tested. New video played to completion in 54.88 seconds.
Updated login verified in Chromium on the running deployment. Two reloads retained the viewer session. A concurrent tab and a fresh tab after closing showed login. Password reveal, confirmation, error copy and simulated Caps Lock events passed.

Email recovery tests cover email uniqueness and rollback, expiry, replay prevention, old session invalidation and password changes for personal and built-in accounts. Isolated Chromium verified the setup form, email binding, request, reset URL and login using a mocked SMTP transport. No external message was sent.

Settings verification in an isolated environment used tests/settings.py with a mobile viewport. Incorrect current, weak, repeated and mismatched passwords failed. A successful change invalidated another session and permitted login only with the new password. The admin dialog was exercised with mocked Gmail delivery. All 12 unit tests passed.

The isolated tests/admin_spaces.py uses a disposable admin and simulated camera. It checks account email updates, workspace switching, personal Docker readings, CSV, deletion and retention of the lab camera. tests/settings.py checks password confirmation for account email changes. The 13 unit tests include address uniqueness and revocation of pending reset codes.
Verified Docker Desktop sign-in enabled, nine running services with always restart, and a normal Edge shortcut without PowerShell arguments. Chromium simulated immediate HTTPS availability, Grafana fallback and timeout. No Windows reboot performed. Compared presentation records with local backup successfully.
Unified account email. 14 unit tests passed. Isolated Chromium checked both admin and user flows, invalid passwords and codes, the old-address challenge and password reset delivery to the new address. SMTP was simulated on an internal-only Docker network with a temporary test outbox mounted at /mail. No real emails sent.
Named spaces. Isolated tests/named_spaces.py passed for a registered user and admin, including Arabic names, same names under different owners, cross-account access rejection, per-space device and CSV isolation, duplicate name validation and reload. Restarting the isolated API preserved both admin spaces and resumed the virtual thermostat in its source workspace. All 14 unit tests passed.

Isolated named-space tests passed for user and admin. Covered renaming an active workspace with an existing device, cancellation, missing confirmation, stale names, removal, returning to Personal workspace, and access restrictions for other owners and built-in spaces.
Personal workspace update. All 15 unit tests passed. Isolated user and admin browser checks covered rename with device retention, cancellation, deletion, last-space fallback, creating a replacement and Discussion lab protection. Database checks before and after isolated API restart verified deletion persisted with no orphan files.
Unified selector verified in isolated Chromium for both user and admin. Personal workspace appears alongside other private spaces and reflects renames and deletions. Discussion lab keeps a separate admin button. All 15 unit tests passed.
16 unit tests passed. Isolated settings_reset.py used simulated email to exercise first-email admin enrollment and existing user recovery, session isolation, invalid codes and login after reset. The running Settings form and Back button were verified without sending email.
For the Google Apps Script integration, run the recovery tests offline and follow MAIL.md for a separate inbox check.

## Console redesign verification, 23 December 2026

The Windows checkout has a local screenshot gallery at ux-review/comparison.html. The gallery and design skills are excluded from releases. The before run used the original frontend on an isolated Compose stack. Different observation counts are expected between runs.

| Priority | Baseline problem | Decision |
|---|---|---|
| 1 | Focus treatment missing, weak input edges, inline style rejected by CSP | Visible focus ring, stronger borders, disabled fill and ink, move styling to CSS. Keep permission checks and IDs. |
| 2 | Page changes retained the home heading. Discovery pushed inventory down. | Page-specific title, role-filtered desktop shortcuts alongside mobile menu, inventory first, automatic discovery failures shown in context. |
| 3 | Repeated panels, low information contrast, competing packet log and chart | Joined KPI strip, aligned rates, risk and severity labels, accessible light and dark tokens, collapsible datagram details, distinct chart series. |

UI UX Pro Max design-system search used density 8 and motion 2. Applied its application navigation, filter and summary guidance. Rejected the neon cyberpunk palette in favor of neutral navy, mint, amber, rose and blue on a four-pixel spacing rhythm. Hallmark guided the audit, interaction states and visual restraint. The original Haven shield is extended as a home security mark on desktop sign-in. No external font, chart service, analytics, runtime dependency or backend change was added.

Chromium checks used isolated databases and generated accounts. No live integration credentials were used. The 26 unit tests and browser.py, dashboard_pages.py, signup.py, named_spaces.py, admin_spaces.py, settings.py, settings_reset.py and wifi.py passed. Mail tests used a disposable outbox, a simulated clock for the resend interval and a mock reset link. Wi-Fi tests used isolated HTTP fixtures and an internal MQTT publisher. Physical devices and external delivery were not exercised. The initial monitoring run reused a test Grafana volume with different temporary credentials. A separate fresh test project passed. Signup rate limits and mail cooldowns required independent test fixtures.

Tested admin, operator and viewer at 320, 375, 425, 768, 1024, 1280, 1440 and 1920 CSS pixels. No document-level horizontal overflow was measured. Reviewed dark and light views. The helper-free screenshot stack returned expected 503 responses for Wi-Fi discovery. No uncaught page errors were observed. Keyboard checks covered visible focus, menu navigation, Escape and focus return. Axe WCAG 2 A/AA and 2.1 A/AA scans reported no violations in login, registration, home, light home, private lab, traffic, responses, settings and change password. This sample does not establish full accessibility compliance.

Hallmark sloplint in app scope used a temporary HTML copy with linked CSS embedded for analysis. Its before and kept runs retained 12/12 links and 53/53 fields. Failures fell from 49 to zero. One visual review flag remains for the brand illustration. The heading comparison flags Lab packets (now a summary) and Response log (now the active page heading). Both remain available. Authenticated screenshots came from the running Chromium tests. JavaScript syntax checks passed for both scripts. This project has no separate TypeScript or frontend bundler step.

Local rollback on the original machine, while the saved image exists, uses the following commands. This restarts the API and may require sign-in. Keep the state volume and environment. For a source rollback revert only the UI commit after reviewing any subsequent edits.

```powershell
docker image tag homeids:pre-ui-23 homeids:local
docker compose up -d --no-deps --no-build --wait api
```

## Discussion lab reset

Run tests/reset_lab.py only in a disposable Compose stack with fresh volumes, synthetic credentials, no production mounts or integrations and the API at https://api:8443. Set DISPOSABLE_RESET_TEST=yes on the test browser container only. This destructive test checks access restrictions, cancellation, isolation, response removal, new event IDs and scenario replay.

Operator checks cover Wi-Fi discovery UI, Device traffic, direct lab navigation and HTTP 403 for simulator mutations. Use a disposable admin for simulation tests. Router access and real hardware are outside the isolated test.

Router tests use mocked Home Assistant calls and verify exact switch selection, restore, state mismatch and rejection of ordinary or insecure links. Never disconnect real clients during automated tests.

Router setup regression covers admin and operator visibility, viewer exclusion and policy filtering. With disposable storage and a mocked hub, verify encrypted persistence, cross-workspace isolation, forget and zero control calls during setup.

Router inventory tests distinguish trackers from dedicated policies. Chromium checks the setup guide for admin and operators. Never save live gateway policies during verification.

The disposable browser test mocks popup and clipboard APIs to check presence, absence and permission denial. Verify Open Gemini with the optional extension in an empty editor and confirm no automatic send. Router setup tests check four guidance stages, the Gemini prompt with a mock, operator and admin buttons, and removal of setup footnotes. Check Windows discovery with an unavailable access point model as well as valid and truncated cached WPS metadata.

The disposable reset suite runs DoS and Camera stream overload on one camera with automatic Block, confirms separate log rows and replays each before its own Restore. Chromium checks typing indicators, clearing during playback and reduced motion with Arabic text across all roles. Roku tests cover English and Arabic local answers, general prompt isolation, external alert draft round-trip with and without helper detection, automatic Ask Roku question and guidance without a second submit on reopen, selected alert evidence, clearing chat, narrow screens, operator denial of lab context, provider payload minimization and common private text patterns. The disposable browser test also checks empty operator data, scoped risk ranking, three additional simulation verdicts, manual decisions and automatic responses across severities and theme isolation between an operator and admin, and denies persistent viewer theme changes.

### Roku context and recommendations

Run tests/test_roku_insights.py with the unit suite. It exercises temporary SQLite data, expired alerts, handling, viewer restrictions, sensor scoping and mocked public reference retrieval. tests/reset_lab.py requires a fresh disposable Compose project. It exercises authenticated Arabic and English follow-ups, reference labels and the pending-alert dialog across roles. Never run reset tests against a live workspace.

Roku tools tests cover stale lab decisions, ambiguous targets, English and Arabic commands, role boundaries and provider errors. Disposable Chromium also checks the new chat hint, a simulated cooldown retry, proactive notice, automatic admin quizzes and Settings notice controls, timeline, filters and confirmed Block and Restore. Live Gemini probes use synthetic general questions only.
