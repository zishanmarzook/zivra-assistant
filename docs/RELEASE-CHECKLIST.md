# Windows release checklist · 0.4.0rc1

This branch produces an unsigned **review candidate**. Publish a public release only after assessing the outstanding model, device and distribution checks. The draft PR links the CI run and artifact for its current head.

| Gate | Result for this candidate |
| --- | --- |
| A · Engineering | 129 tests pass on the local Linux runner. Check the Windows and Ubuntu jobs on the exact PR head. The Phase 3 baseline was 100 tests. |
| B · Packaging | The Windows workflow builds the portable folder, starts the EXE with `--smoke-test`, checks its embedded ProductVersion and hashes the files. Confirm the matching artifact and its archive digest before installation. |
| C · AI | **Open.** The Linux live run had no Ollama installation or service. Only the independent memory stage passed. Requires a genuine chat and successful semantic retrieval on installed models. |
| D · Security | Automated checks cover scoped reads, unexpected arguments, link and path restrictions, stale approvals, checkpoint grants, loopback pairing, origin checks, replay, expiry and revocation. LAN access and patch application are disabled. See residual risks in the threat model. |
| E · Device | **Open.** Physical Windows 11 microphone, playback, media keys, tray, DPI, startup, multiple displays, real vision inference, sleep/resume and upgrade checks remain. |
| F · Documentation | Windows portable/source install, setup diagnostics, troubleshooting, optional companion and profile recovery instructions are supplied. A clean-machine, first-time user walkthrough remains pending. |
| G · Recovery | Tests cover interrupted occurrence reconciliation, prevented replay, saved read recovery, unsupported versions, corrupt imports, duplicate records and publishing a separate restored profile. A hard-power-loss drill on Windows remains pending. |

## Verify and install

1. Open [draft PR #1](https://github.com/zishanmarzook/zivra-assistant/pull/1), follow the successful workflow run for the desired commit and download **ZIVRA-Windows**. Record the run ID, commit and archive SHA-256 shown by GitHub Actions. In PowerShell in the download folder run `Get-FileHash .\ZIVRA-Windows.zip -Algorithm SHA256` and compare with that trusted digest.
2. Extract the full folder and start the executable in a user-owned location. Keep the companion DLLs and resources beside it. To check an extracted file, compare its hash from `Get-FileHash .\ZIVRA.exe -Algorithm SHA256` with the `ZIVRA.exe` row of `SHA256SUMS.txt`. The manifest also lists every other packaged file.
3. An unsigned executable can trigger a publisher or reputation warning. Follow your organization's software approval process. The build requires no administrator rights. Windows security protections remain enabled.
4. Check first launch, display scales of 100%, 150% and 200%, reviewed voice input and Stop, launch aliases, two-instance behavior, tray restore and Quit. Check both an unavailable model and an installed one. Record the actual device, Windows build and outcomes.

## Upgrade and roll back

Quit from the tray. Keep the previous executable folder. For a full rollback point, copy the entire closed data directory (normally `%LOCALAPPDATA%\ZIVRA`) to a private user-owned backup location. Extract the new release into a different folder. Start it and verify your preferences, saved chats, tasks and searches. A logical backup can restore a separate profile while omitting permissions and schedules. To roll back, quit and start the prior executable with `ZIVRA_DATA_DIR` pointed at a **copy** of its matching pre-upgrade data. Recheck any desktop or startup shortcut that points to the old executable. A migration error should be investigated against a copy; retain the original database.

## Distribution review

The folder includes a notices directory, Python runtime license, psutil license, PyInstaller bootloader license/exception and GPL/LGPL texts for third-party components. The Python project lock pins PySide6, its Essentials/Addons packages, shiboken6 and psutil. Qt PDF includes further third-party code, including PDFium. Verify transitive native libraries, corresponding source availability, relinking rights, required notices and applicable platform redistributable terms before wider distribution. The current inventory is preliminary. A license for ZIVRA itself awaits the maintainer's approval. [Bundled notice summary](../packaging/notices/README.txt) · [Qt PDF licenses](https://doc.qt.io/qt-6/qtpdf-licensing.html) · [Qt open-source obligations](https://www.qt.io/licensing/open-source-lgpl-obligations)
