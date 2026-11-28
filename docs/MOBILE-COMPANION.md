# Companion browser preview

The release candidate includes a responsive PWA shell for the **same computer** as ZIVRA. Network access from an Android or iOS phone is unavailable. This release deliberately uses the loopback fallback until LAN TLS, certificate enrollment and physical-device pairing can be verified.

1. Open **Companion** in the desktop and choose **Enable loopback companion**.
2. Copy the displayed `http://127.0.0.1:<port>` into a browser on the same computer. Select **Issue 2-minute code** on the desktop, enter a device name and paste the code into the pairing form.
3. Home shows the selected desktop chat model, open task count, and sampled CPU and RAM. Tasks lists priority, due date and completion. Run history lists actual workflow results. Use Refresh for another reading.
4. Disconnect in the browser, revoke access in the desktop or turn the service off. Desktop Quit stops the listener. Closing into the tray preserves the running session.

The origin can change every time the service starts. Use the current desktop address after a restart. The manifest and service worker cache only the public shell, icons and styles. The browser keeps the bearer token in memory. Reloading or closing the page requires pairing again. The server keeps hashed credentials in process memory. Issuing a new code invalidates the old code; successful pairing replaces the previous session. Device readiness, home-screen installation and long-term offline behavior have not been tested on iOS or Android.

| Endpoint | Access and result |
| --- | --- |
| `GET /api/v1/health` | Public local API version. The root and allowlisted static assets are public. |
| `POST /api/v1/pair` | Exact origin, JSON code and device name, single-use code valid for 120 seconds. |
| `GET /api/v1/home` | Authenticated session. Selected model, CPU, RAM and open task count. |
| `GET /api/v1/tasks` | Authenticated session. Titles, due dates, priority and status. |
| `GET /api/v1/history` | Authenticated session. Up to 50 local workflow run summaries. |
| `POST /api/v1/disconnect` | Authenticated session, exact origin and empty JSON object. |

The service binds exclusively to IPv4 loopback. It accepts up to four simultaneous handlers, caps POST bodies at 512 bytes, limits API requests to 120/minute and pairing attempts to six/minute. Sessions expire after 15 minutes. No browser operation can open files, approve an action or proxy a request to Ollama. Future LAN work must introduce trusted HTTPS and test certificate enrollment, revocation, expiry and mobile installability before enabling a network bind. Chat and conversation synchronization remain desktop features.

Chromium on Linux exercised real pairing, reads, disconnect, worker registration and layout at 390 × 844 and 360 × 800 CSS pixels with synthetic tasks. The screenshots show the running browser. [Home screenshot](images/companion-home-linux.png) · [Tasks screenshot](images/companion-tasks-linux.png) · [Server and protocol](../zivra/companion/server.py)
