# Phase 2 developer handoff

Continue on `codex/zivra-ai-platform` in [draft PR #1](https://github.com/zishanmarzook/zivra-assistant/pull/1). The branch retains the existing hash-verified dependencies and Windows installation instructions in [the platform setup guide](PLATFORM-PROGRESS.md). No model weights are bundled.

## Desktop acceptance

1. Start from a fresh data directory. Enable Memory, complete a temporary chat, choose **Propose from chat**, edit the candidate and save. Capture an ordinary conversation and save the reviewed checkpoint. Restart, reopen the checkpoint and continue. Export, delete, import, then reset the test records. Confirm that disabling memory prevents writes. The rule-based extractor recognizes a few explicit first-person phrases. Other text opens as a note draft.
2. In Knowledge, import a selected document up to 512 KiB. PDF text extraction supports up to 64 pages. DOCX extracts main-body text. Image-only PDFs need OCR elsewhere. Search in one document or across the library. Replace from file reindexes the selected copy atomically and invalidates its vectors. Remove deletes its passages and vectors.
3. To test semantic retrieval, inspect `ollama list` and enter the exact tag of an installed local embedding model. Select a document and press **Embed next 12 passages** until the index is current. Search with a related term lacking a literal match. Compare to a search with the embedding field blank. Disconnect Ollama and verify keyword fallback. The cap is 4096 indexed passage/model pairs. Changes to the model digest require new vectors.
4. Run each agent with synthesis unchecked to inspect actual evidence. For a generated report, select a local chat model in AI Chat and enable report generation in Agents. Developer accepts up to eight selected source files and reads bounded excerpts. Research uses lexical cross-document retrieval. Productivity searches approved memory. System uses the existing live report including top resident-memory processes. Files examines up to 200 direct entries and marks same-size candidates. Compare the model's report to displayed evidence and test Cancel. Model-generated patches remain plain text for human review.
5. Try a task-create proposal in ordinary AI Chat. Reject and confirm no task appears. Repeat and approve. Check the exact title. Create a subtask in Tasks, set a priority/category, enter a local due time and explicitly select a reminder. Reminders are polled once per minute while the app runs. Test completion, search, and parent deletion. Create a named report workflow in Automation, preview steps, run, and cancel between steps.
6. On Windows 11, test a microphone transcription, edit the preview and submit it. Enable Windows speech output, select a real installed voice, change speed, speak a chat answer, mute and stop. Test Calculator and Notepad proposals with aliases configured. Check tray reminders, close/restore and shutdown during generation.
7. Open Laboratory after a request or agent task. Check measured elapsed times, selected model, provider-reported counts when present, retrieval mode and live resource samples. Source passages remain available for inspection in Knowledge and Agents.

## Reproducible checks

Run from the checkout using its activated virtual environment:

```sh
python -m pytest -q
python -m pytest -q tests/test_semantic.py tests/test_personal.py tests/test_agent.py tests/test_scoped_tools.py
python -m zivra --smoke-test
python -m PyInstaller --noconfirm packaging/ZIVRA.spec
```

The synthetic synonym dataset pairs plants/botany, money/finance and stars/astronomy. The deterministic fixture embeds topics as three orthogonal vectors. Across the three queries it produced 3/3 correct first results with vectors and 0/3 keyword hits. This exercises ranking, model identity, fallback paths and indexing mechanics. It does not estimate the accuracy of a learned embedding model. The local HTTP fixture checks the actual Ollama request format, malformed batches and remote-model exclusion. The fake chat server separately tests failure, cancellation and forbidden proposals. No installed Ollama service was available in the development environment.

For real-model evaluation record exact model tags/digests, hardware, selected documents, expected passages, top results, citations and latency. Test a malicious instruction inside a document and confirm the UI never offers a tool in that session. Record results separately from CI.

## Remaining engineering boundaries

- Restored sessions are editable working copies. Persistence requires another explicit checkpoint. Source-grounded chats are excluded from conversation capture.
- Search scores are relative rankings. Passage citations use document names and passage numbers. Model answers can miscite. Multi-file developer reports receive a bounded excerpt budget. There is no repository-wide index or autonomous patch application.
- Cancellation is cooperative around synchronous local reads and workflow steps. Existing synchronous Windows adapters cannot forcibly interrupt an OS operation already dispatched. Model generation supports network abort.
- PDF parsing uses Qt in-process. Test hostile-file isolation separately before treating the app as a hardened document viewer. No OCR, DOCX embedded objects or macro execution.
- Reminders are in-process and local-time based. Scheduled state-changing computer actions are unavailable. Speech voice availability depends on the target Windows installation.
- Memory exports and databases are unencrypted. Credential-pattern checks have limited coverage. Back up all data files while the app is closed before testing upgrades. See [privacy](PRIVACY.md).

![A completed System agent task on Linux](images/agents-linux.png)

![A reviewed synthetic memory in the Linux desktop application](images/memory-linux.png)
