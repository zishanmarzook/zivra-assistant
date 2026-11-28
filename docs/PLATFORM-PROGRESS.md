# Platform branch handoff

Current Phase 2 status, additional features, evaluation results and device checks are in [the developer handoff](PHASE-2.md). The sections below record the first platform milestone.

Base 8858a68. Branch `codex/zivra-ai-platform`. [Draft PR #1](https://github.com/zishanmarzook/zivra-assistant/pull/1).

## Windows quick start

Install Git and 64-bit Python 3.12. In PowerShell in a parent directory:

```powershell
git clone --branch codex/zivra-ai-platform https://github.com/zishanmarzook/zivra-assistant.git
cd zivra-assistant
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
.\.venv\Scripts\python.exe -m zivra
```

This opens the dashboard. Commands and Automation work independently of Ollama. If the app restores an older window, quit the existing process from its tray menu, then launch again. If dependency installation fails, check Python version, the error's package name and network access to PyPI before retrying. Preserve the lock file.

Install and start [Ollama for Windows](https://ollama.com/download/windows) for AI chat. In PowerShell run `ollama list`. Choose an already installed local chat model if available. If the command is missing, reopen PowerShell after installation. If the service is unavailable, start the Ollama desktop app. To inspect the discovery response directly, run `Invoke-RestMethod http://127.0.0.1:11434/api/tags`.

A small trial for basic conversation is [qwen2.5:0.5b](https://ollama.com/library/qwen2.5:0.5b). The catalog lists a 398 MB model blob. Runtime memory and additional disk usage depend on Ollama and context length. Check free RAM and disk in System Monitor. If you accept this download, run `ollama pull qwen2.5:0.5b`, wait for completion, then refresh models. This is a size-based starting point. Tool reliability and performance on your laptop have not been measured. Use a local chat model with native tool support when testing approvals.

## Manual acceptance checklist

1. Open AI Chat, click Refresh models and select an installed model. Ask a question, continue with a follow-up, check its model label and measured timing. Stop a longer answer and retry.
2. Create another session, rename it, switch back, copy an answer, then delete the test session.
3. Save a UTF-8 text file containing “Robotics club meets on Thursday at noon.” In Knowledge import that file. Search for “robotics”, inspect the passage, and ask “When does robotics club meet?” Compare the citation and answer to the displayed text. Try an absent term and inspect the no-match state. Remove the imported copy.
4. In an ordinary AI chat enable one tool proposal. Ask for system status. With a tool-capable model, review system_get_status(), reject it, then repeat and approve. Compare the real report to System Monitor. If the model gives prose, no action has been proposed. media_next() changes the active media session only after approval. Check with a real player on Windows.
5. Open Commands, submit “system status”, then run System report from Automation. Test supported Windows launch shortcuts, media, tray restore/quit, startup toggle, DPI and speech input on the target device.
6. Disconnect Ollama, refresh, check the diagnostic, then verify Commands still responds. Quit while a response is streaming. Reopen and confirm chat sessions are empty while intended settings and indexed documents persist.

## Validation and evidence

On Linux/Python 3.12 the baseline passed 44 tests and the platform suite passed 58. A restricted sandbox initially blocked the local IPC test. Allowing local sockets let the original suite pass without modifications. The HTTP fixture tests require loopback sockets. Source and PyInstaller Linux folder smoke tests passed, and pip check found no broken requirements. The checked-in screenshot shows the running Linux offscreen desktop before model discovery.

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
QT_QPA_PLATFORM=offscreen ZIVRA_DATA_DIR=/tmp/zivra-source .venv/bin/python -m zivra --smoke-test
.venv/bin/python -m PyInstaller --noconfirm packaging/ZIVRA.spec
QT_QPA_PLATFORM=offscreen ZIVRA_DATA_DIR=/tmp/zivra-package dist/ZIVRA/ZIVRA --smoke-test
```

No local Ollama service or weights were available on the development machine. HTTP fixtures validate transport, context, UI transitions, denial and approved dispatch. They cannot establish language quality, citation accuracy or model compatibility. For a real-model evaluation record Ollama version, model tag, CPU/RAM, question, expected source passage, observed answer and reported latency. Use synthetic notes. Compare repeated runs before drawing quality conclusions.

## Scope and next work

| Area | Current branch | Next work |
|---|---|---|
| Inference | Native Ollama discovery, streaming and abort, elapsed time, first text, optional counts, session controls | Validate a real model on Windows, expose capabilities, consider other providers |
| Knowledge | Selected UTF-8 TXT, MD, CSV, PY, JS and RS, bounded import, digest deduplication, FTS5 ranked passages | PDFs/DOCX, embeddings, atomic reindex, retrieval evaluation corpus |
| Memory | Ephemeral bounded chats and separate durable knowledge | Consent-based chat persistence, explicit editable personal memories and export |
| Execution | Two validated one-shot proposals with review and approval, existing trusted handlers and manual workflow | Agent registry, task lifecycle, per-tool budgets and structured event history |
| Desktop | Separate Commands, AI Chat and Knowledge; existing tray, voice input and system monitor | Voice preview/output, compact window, session search and rich formatting |
| Release | Existing CI, unchanged dependency lock, Linux package smoke | Review Windows CI, run hardware checklist, decide license before distribution |

Recommended next milestone: verify one real installed model on Windows with the checklist above. Record failures and evidence, then build conversation persistence and retrieval evaluations before adding agents. No license was present at audit. MIT is proposed for owner review.
