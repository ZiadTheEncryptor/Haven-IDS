# Haven contributor instructions

Read [README_AI.md](README_AI.md) before changing Haven. Read [README.md](README.md) for installation and operation. If an owner-maintained AGENTS.local.md is present in this trusted workspace, read it before working and follow its machine-specific instructions subject to the current user's authorization. Never commit or package that file. Do not infer publishing or account permissions from this public guide.

## Keep the handoff current

For every project change, update the relevant sections of README_AI.md and append a dated change-log entry in the same commit. Include what changed, affected files or services, actual checks, unresolved work and any migration or rollback requirements. Correct stale statements instead of accumulating contradictory notes. Update README.md, TESTING.md and MAIL.md when their scope changes. A new assistant should understand current behavior without previous chat history. Verify implementation details before editing.

Keep documentation in English. Match the user's preferred language in chat. Include admin and regular operator coverage. Keep the viewer read-only, maintain account isolation, and preserve all accounts, Discussion lab history, local configuration and academic documents. Test mutations in an isolated environment. Never commit secrets, personal data, sensor readings, database snapshots or private transfer utilities to public history.

## Optional Git reminder on another checkout

The local pre-commit check requires README_AI.md in the staged changes for project commits. It checks file inclusion, not accuracy. Git does not copy active hooks when cloning. On a trusted new clone inspect [the hook](tools/check-handoff.sh) before installing. If a pre-commit hook or core.hooksPath already exists, integrate the check into that workflow instead of overwriting it.

On Windows PowerShell in a standard checkout with no custom hooks path:

```powershell
$hook = git rev-parse --git-path hooks/pre-commit
if ($LASTEXITCODE -ne 0) { throw "Open a Git checkout first" }
if (git config --get core.hooksPath) { throw "Custom hooks path already configured" }
if (Test-Path -LiteralPath $hook) { throw "Existing hook found" }
Copy-Item -LiteralPath tools/check-handoff.sh -Destination $hook
```

On POSIX systems also mark the copied hook executable. The handoff rule applies even without Git or a hook. Do not invent results or record credentials.
