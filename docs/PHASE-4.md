# Phase 4 handoff · ZIVRA AI 0.4.0rc1

Use `codex/zivra-ai-platform` and [draft PR #1](https://github.com/zishanmarzook/zivra-assistant/pull/1). Phase 4 started from `aa38226`. The baseline reproduced all 100 tests and both previous CI jobs were green. The application entry point, command router, Linux/Windows test matrix, hash-verified dependency lock, original stores and existing desktop features remain in use.

## Start on Windows 11

Download the **ZIVRA-Windows** artifact for the PR head and verify its archive digest. In PowerShell in the download folder:

```powershell
Get-FileHash .\ZIVRA-Windows.zip -Algorithm SHA256
Expand-Archive .\ZIVRA-Windows.zip -DestinationPath .\ZIVRA-0.4.0rc1
.\ZIVRA-0.4.0rc1\ZIVRA.exe
```

If the destination already exists, extract into a fresh directory. The folder is portable; data defaults to `%LOCALAPPDATA%\ZIVRA`. To keep data in a separate user-owned profile, set `$env:ZIVRA_DATA_DIR = "$env:LOCALAPPDATA\ZIVRA-review"` before launch. A model is optional for Commands, document import and keyword retrieval, tasks, backups and local system reports. [Package verification, upgrade and rollback](RELEASE-CHECKLIST.md)

For development or live acceptance, install Git and Python 3.12, then run:

```powershell
git clone --branch codex/zivra-ai-platform https://github.com/zishanmarzook/zivra-assistant.git
cd zivra-assistant
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
.\.venv\Scripts\python.exe -m zivra
```

The expected result is the dashboard. If launch fails, run `.\.venv\Scripts\python.exe -m zivra --diagnose` from the checkout and check the active profile directory permissions. An older executable can reject newer database schemas. Restore or inspect a copy before attempting a downgrade.

## Model setup and acceptance

Open **Model Lab → Setup guide** for OS, available RAM, free space on the data volume, CLI presence and candidate sizes. **Discover local models** checks the service. Select an installed tag and press **Capabilities** to inspect its advertised metadata. In AI Chat, refresh and select the desired local tag separately. A CLI on PATH and a reachable server are independent checks.

| Candidate | Intended trial | Registry layer bytes |
| --- | --- | ---: |
| `qwen2.5:0.5b` | Low-resource conversation; try native proposals only if the installed tag advertises tools | 397,820,829 |
| `qwen2.5-coder:1.5b` | Programming questions | 986,061,602 |
| `all-minilm:latest` | Embedding and retrieval | 45,960,589 |
| `qwen2.5vl:3b` | Screen understanding on a machine with more available memory | 3,200,626,601 |

Sizes were read from official Ollama registry manifests during this phase. Tags can change. Runtime, context buffers and OS overhead increase RAM and disk requirements. Compare the model storage volume with the data volume shown in the app. The guide does not benchmark GPU support or promise that a candidate will fit at runtime. [Chat model](https://ollama.com/library/qwen2.5) · [Coding model](https://ollama.com/library/qwen2.5-coder) · [Embeddings](https://ollama.com/library/all-minilm) · [Vision](https://ollama.com/library/qwen2.5vl)

This Linux environment had an 8 GiB container memory limit, three available CPUs and 6.6 GiB free disk at audit time. No Ollama binary, responding loopback daemon or local weights were found. The two smallest candidates total 443,781,418 bytes before runtime overhead. The environment could accommodate a trial of those weights. Installation and weight downloads require the owner's approval. The recorded live run passed the independent memory check and failed the other 12 stages at provider or embedding connectivity. It generated no model answers. [Machine-readable live report](validation/phase4-live-linux.json)

On a Windows machine with Ollama running and installed model tags, run this from the checkout:

```powershell
ollama list
.\scripts\Test-LocalModels.ps1
```

Enter exact locally installed chat and embedding tags. To diagnose a subset with the same environment:

```powershell
.\scripts\Test-LocalModels.ps1 -Chat 'qwen2.5:0.5b' -Embedding 'all-minilm:latest' -Stage chat,embeddings
Get-Content "$env:TEMP\zivra-live-report.json"
```

Exit 0 means all **selected** stages passed. Check `ai_gate.verified` independently. Gate C requires both actual chat and semantic retrieval. Each selected stage runs with fresh synthetic data and performs its own prerequisites. The full run exercises follow-up, cancellation after first text, a non-lexical query against two indexed documents, citations, structured JSON, a small Python question, native proposal rejection and approval, an objective and recovery after an invalid provider request. Each stage cleans up its provider and assistant. Source and packaged smoke tests separately exercise desktop shutdown. This probe is deliberately small. Native tool calling, embedding and vision each require a compatible model.

If discovery fails, start Ollama and verify that `Invoke-RestMethod http://127.0.0.1:11434/api/tags` returns a model list. If the service responds but the tag is absent, check the exact local tag. A remote-backed catalog entry is filtered. A model that answers text can still fail the native-tool stage. Review the failing stage and advertised capabilities. Device-specific microphone, tray and physical-screen checks are listed in the [release checklist](RELEASE-CHECKLIST.md).

![Model setup guide in the running Linux desktop](images/model-setup-phase4-linux.png)

## Persistence, recovery and evidence

- **Automation.** After acquiring the exclusive instance lock, startup marks previously started or running workflow occurrences as Interrupted. It retains the original claim. Open Automation → Local schedules → Run history; review the saved definition and start a new manual run if appropriate. A schedule change now revalidates the exact reviewed steps at commit. A previously spent occurrence cannot be dispatched again.
- **Command Centre.** For a read-only objective, turn off Temporary, choose sources, preview and choose **Save checkpoint**. The dialog explains retention. Each completed step updates the snapshot. Saved objectives can display evidence, delete a snapshot or start a new plan from the original text. To resume, select the original sources and project again, preview the new plan, open the snapshot and choose **Resume in previewed plan**. A new ID and deadline apply. Saved evidence is labeled as historical and may be stale. Use a new plan to collect it again. Personal-memory, workflow and state-changing plans are ineligible for checkpoint persistence. No saved permission or approval can authorize an operation.
- **Evidence review.** The report shows evidence IDs beside claims, with the original excerpts in the same view. It flags missing or unknown IDs and checks literal quotes against the cited excerpts. A simple lexical check marks claims with no meaningful word overlap for inspection. Paraphrases and negation need human review.
- **Resource bounds.** The desktop pool has three workers and allows up to 12 active or queued jobs. Additional work returns an error so the user can retry. Snapshots are limited to 20 records and 128,000 bytes per serialized snapshot.

## Backup, restore and deletion

In **Security and privacy**, use **Export profile** to save a new plaintext JSON archive. Memories and saved chats require explicit selection and enabled memory. Knowledge content is optional. Backups also contain safe presentation preferences, tasks/subtasks with due dates and completion, and validated workflow definitions. CLI, desktop and tests use the same validators.

**Preview and restore** validates the checksum and reconstructs the records in an isolated temporary directory. The dialog shows counts before the user chooses a parent directory. A successful restore publishes a separate `ZIVRA-restored-…\profile` and shows its exact path. Existing profiles stay available. Duplicate memory fingerprints, workflow names, document digests, invalid task relationships and incompatible versions fail the restore. Staging is discarded on a validation failure. Equivalent task titles are allowed when the tasks have distinct IDs.

Startup acquires exclusive profile ownership before settings migration. A malformed existing table rolls back the migration; an unreadable profile yields recovery guidance. The logical format excludes command history, temporary chats, automatic notification/schedule grants, executable aliases, saved objective snapshots, model vectors, credentials and plugin permissions. Re-enable personal memory in the restored profile, review reminders and schedules, and re-embed documents as needed. A closed-directory copy preserves the entire profile for rollback. Different stores are captured in separate transactions during logical export. For a coordinated full copy, quit the application first.

```powershell
.\.venv\Scripts\python.exe -m zivra.backup export --memory --knowledge .\review-backup.json
.\.venv\Scripts\python.exe -m zivra.backup preview .\review-backup.json
```

To restore from the CLI, pass `restore .\review-backup.json --parent . --sha256 <digest-from-preview>`. Set `ZIVRA_DATA_DIR` to the returned absolute directory before starting ZIVRA. If validation fails, preserve the source archive and use the error message to identify the unsupported version or record. To delete all recognized stores, quit the app, check the profile path in Settings and run `python -m zivra.backup erase --confirm-profile "<absolute profile directory>"` in the activated environment with that same profile selected. Deletion requires the desktop lock. External copies, startup registration and unrelated files have their own lifetimes.

![Recovery controls in the running Linux desktop](images/recovery-phase4-linux.png)

## Engineering evidence and roadmap

The final local suite passed **129 tests** with zero failures. Source and packaged Linux smoke checks passed. The deterministic evaluation passed **28 cases in 21 categories**. It includes six retrieval/quote cases using three synthetic documents, recovery, authorization and structured responses. The Windows CI workflow separately verifies PE metadata, executable startup and the distribution checksum manifest. Use the PR checks for exact final-commit results. [Behavior report](validation/phase4-behavior-linux.json) · [Evaluation dataset](../tests/fixtures/evidence-v2.json)

From the installed development environment, run `python -m pytest -q`, `python scripts/evaluate.py`, `python -m scripts.measure` and `python -m zivra --smoke-test`. Set `QT_QPA_PLATFORM=offscreen` for headless Linux. The storage benchmark on this Linux machine measured a median 1.067 ms counting 1,000 synthetic tasks via full row materialization and 0.076 ms using an SQL count. The same fixture indexed 93,600 bytes in 0.0042 seconds; the median keyword lookup took 0.312 ms. These are warm single-machine SQLite measurements. They do not measure real inference, Windows latency or long-duration idle performance. [Measured results](validation/phase4-storage-linux.json)

| Status | Scope |
| --- | --- |
| Exercised in CI | Trusted command routing, Qt workflows, grant and transport validation, migrations, backup validation, local pairing and portable Windows packaging. Platform adapters use fixtures where hardware is required. |
| Experimental | Live-model quality and hardware fit, evidence heuristics, inspected project summaries, desktop-only PWA, Windows audio and physical display interactions. |
| Next milestone | Run the full real-model probe on the target laptop, record accepted model tags and complete Windows sleep/resume, speech, DPI, tray and shutdown checks. Review third-party redistribution obligations before public release. |
| Deferred | LAN TLS enrollment, phone-to-desktop chat, remote approvals, patch application, OS scheduling, installer and code signing. Code reviews and diff previews remain read-only. |

The companion protocol and screenshots, security review and release gates each have their own handoff. [Companion](MOBILE-COMPANION.md) · [Threat model](THREAT-MODEL.md) · [Release checklist](RELEASE-CHECKLIST.md) · [Extension contracts](EXTENDING-ZIVRA.md)
