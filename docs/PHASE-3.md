# Phase 3 engineering handoff

For current recovery behavior and model acceptance, see [Phase 4](PHASE-4.md). This historical milestone used `codex/zivra-ai-platform`. The baseline was `e809e47` with 76 passing tests. The branch preserves the desktop entry point, deterministic commands, SQLite stores, opted-in memory, local document index, agent pages, voice review and Windows packaging recipe. Review and download the Windows artifact under the checks for the branch head. [Draft PR](https://github.com/zishanmarzook/zivra-assistant/pull/1) · [Windows and Ubuntu CI](https://github.com/zishanmarzook/zivra-assistant/actions/workflows/checks.yml)

## Run a reviewable objective

1. Open **Command Centre**. Choose a small Python or JavaScript repository with **Choose project folder**.
2. Enter `Review the project architecture and suggest tests` and select **Preview plan**. Check the tools and permissions shown. **Run plan** inspects the folder. The evidence pane includes relative paths, symbols, selected source lines and any findings.
3. For a generated report, first discover and select an installed model in **AI Chat**, then enable **Use selected local chat model** and preview the new plan. Compare its evidence IDs with the collected text. An existing ID alone does not establish that a claim is supported.
4. To test an effect, clear the read selections and model checkbox, enter `create task: Review parser tests`, preview and run. Decline at the approval dialog and check Tasks. Preview again and approve to create one task. Completed and rejected steps cannot be replayed on that plan.
5. In Automation, save a named report workflow. In Command Centre, enter `run workflow: <saved name>` using its exact name. Inspect the ordered steps before approving. Changing the workflow after preview invalidates approval.

![Command Centre showing evidence from a synthetic project in the running Linux desktop](images/command-centre-linux.png)

## Implementation and boundaries

| Area | Behavior and limits |
| --- | --- |
| Coordination | A typed request carries the objective, source grants, temporary mode and optional model. A deterministic planner creates a finite sequence. Each selected source contributes at most one read. A request can add one reviewed action or a named workflow preview and run, plus one synthesis. The 120-second deadline starts at preview. One explicit retry is available for a failed read. There is no recursive delegation. |
| Collaboration | Developer, Research, Productivity and System roles contribute labeled evidence to one objective. The final local generation can use those bounded excerpts. The timeline records real starts, completions, failures and retries. Objective state is session-local. |
| Developer inspection | Traversal examines up to 600 entries and 48 supported files with a 32 KiB per-file limit. It reads package manifests and README excerpts, extracts Python top-level symbols and approximate JavaScript declarations, and flags bare Python exception handlers. A small AST-equivalent whitespace diff may appear for review. Model suggestions remain text. Source files and tests are never executed by inspection. Select the repository root to honor its ignore rules. Linked Git metadata and unsupported ignore syntax can require individual file selection in Agents. |
| Context | Select Project, Knowledge, Memory or System per request. Temporary mode excludes saved memory, including inside a saved workflow. Disabling personal memory revokes its use. Named workflow approval covers the specific steps displayed. Ordinary chat history stays in AI Chat. Command Centre knowledge reads use keyword search. The Knowledge page also supports explicit embedding indexing and hybrid retrieval. |
| Automation | Edit, reorder, validate, duplicate, save, run and stop up to six ordered report steps. Queries and open-task conditions are validated. Templates cover morning briefing, system health and research. Once, daily and weekly schedules claim a due occurrence in a SQLite transaction. Replacing a saved definition disables its schedules until reviewed. Read-only reports can write local execution history. |
| Search | The Search page queries current tasks, saved workflows, knowledge documents/passages and optionally enabled personal records, including saved chat checkpoints. Open a result in its owning page. Temporary conversations and past agent runs are outside the search corpus. |
| Desktop | The dashboard and tray can open an optional compact chat window. Reviewed voice input can go to Chat or Commands. Screen capture requires manual activation, preview and a separate submission to a discovered, vision-capable loopback model. Select a display and discard a capture or leave the page to clear it. Whole-display captures can include other windows. |
| Lab and extensions | Compare up to two installed chat models sequentially, adjust generation controls and optionally check for a JSON object. Measurements show elapsed time and provider-supplied counts when available. Security displays current local controls. Integrations distinguishes launch capability from account access. The bundled Runtime information plugin demonstrates the versioned in-process contract. |

![Editable report workflow in the running Linux application](images/workflow-editor-linux.png)

The coordinator, screen analysis, model comparison and ordinary chat share the provider generation limit. Embedding work has a separate worker. Timeouts on Python reads are cooperative. Closing to tray keeps the process alive. Quit exits and stops the poller. Schedules are evaluated in local wall time while the app runs. After sleep or downtime an overdue schedule can run once and skip the backlog. If the app exits after claiming an occurrence, history can retain a started entry and the occurrence will not replay. Schedule history is bounded to 100 entries. There is no Windows Task Scheduler registration for these reports.

## Install on Windows 11

For the packaged desktop, download **ZIVRA-Windows** from the workflow run for the desired commit, extract the complete archive to a user-owned folder, open PowerShell in the folder containing the executable and run:

```powershell
.\ZIVRA.exe
```

For development and live acceptance, install Git and Python 3.12, then run in PowerShell:

```powershell
git clone --branch codex/zivra-ai-platform https://github.com/zishanmarzook/zivra-assistant.git
cd zivra-assistant
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
.\.venv\Scripts\python.exe -m zivra
```

The dashboard and deterministic tools work without installing a model. If startup fails, run `.\.venv\Scripts\python.exe -m zivra --diagnose` from the checkout. For dependency errors check the Python version and rerun the hash-verified installation. To build locally after setup, run `.\scripts\Build-Windows.ps1`. [Packaging instructions](../README.md#windows-packaging-and-installation)

## Verification and live-model acceptance

Local validation of this phase ran 100 pytest cases with zero failures, the source UI smoke check and the Linux PyInstaller executable smoke check. The hash lock is unchanged. The baseline had 76 cases. The deterministic evaluation selected 14 passing parameterized cases in 12 categories. These small fixtures exercise application behavior. They cannot estimate model accuracy, real generation speed or reliability on unfamiliar repositories. [Evaluation runner](../scripts/evaluate.py) · [CI and package recipe](../.github/workflows/checks.yml)

From the checkout with the project environment active:

```console
python -m pytest -q
python scripts/evaluate.py > behavior-report.json
python -m zivra --smoke-test
```

On headless Linux set `QT_QPA_PLATFORM=offscreen` first. Model acceptance is a separate opt-in run. The development machine had no Ollama service or installed model available. The live probe stopped at discovery and no weights were downloaded. On Windows, start Ollama with a locally installed **tool-capable chat model** and **embedding model**, then run the following in PowerShell in the source checkout:

```powershell
ollama list
$chat = Read-Host 'Installed local tool-capable chat model (exact tag)'
$embedding = Read-Host 'Installed local embedding model (exact tag)'
.\.venv\Scripts\python.exe -m zivra.ai.acceptance --chat $chat --embedding $embedding > "$env:TEMP\zivra-live-report.json"
$LASTEXITCODE
```

Exit 0 means every stage passed. Exit 1 records the first failed stage. Inspect `Get-Content "$env:TEMP\zivra-live-report.json"`. For discovery errors verify the local service and exact model tags. For missing tool calls or citations inspect the model's capabilities and recorded stage before retrying. The probe uses synthetic records in a temporary directory and runs a read-only system report. It checks discovery, two turns, cancellation after the first text, memory retrieval, native embeddings, a cited answer, separate rejected and approved native proposals, a multi-source objective and cleanup. It does not validate microphone, screen capture, vision accuracy or tray behavior. [Live probe](../zivra/ai/acceptance.py)

## Device acceptance still required

- [ ] Run the packaged EXE on Windows 11. Check tray restore and Quit, window sizing at the laptop's display scale and shutdown during inference.
- [ ] Run the live probe above. Record model tags, embedding identity, result and failing stage if any. In AI Chat verify first response, follow-up and Stop with those models.
- [ ] Inspect a small, non-sensitive repository and compare the reported paths with its ignores. Test denying a task, changing a workflow between preview and execution, and clearing project access.
- [ ] Schedule a harmless one-time report, sleep past its due time and resume. Inspect its single history record. Repeat across a restart and a local time-zone change. Check recurring reminder notifications with the app running.
- [ ] With a non-sensitive screen visible, preview and discard a capture. Submit a second capture only to a local vision model and assess its explanation. Test with two monitors or different DPI where available.
- [ ] Record one utterance, edit the transcript and submit it intentionally. Check SAPI voice selection, speed, mute and stop. Verify compact chat and optional always-on-top with a foreground Windows application.

## Open work

Prioritize a recorded passing live-model run and Windows device acceptance before extending execution authority. Current limits include cooperative cancellation during blocking OS reads, conservative ignore handling, approximate JavaScript symbol extraction, and no recovery of interrupted agent tasks. Project modifications, repository test execution, per-window capture, operating-system scheduling, OAuth service connections and isolated third-party plugins need separate designs. The available editor templates do not launch a developer workspace or start a study timer. The reviewer detects missing or unknown evidence IDs; checking substantive support remains a reader task. [Extension guide](EXTENDING-ZIVRA.md) · [Privacy and retention](PRIVACY.md)
