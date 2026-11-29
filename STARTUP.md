# Windows sign-in startup

The current Windows user starts Workbench through:
`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MARU Local AI Workbench.lnk`

Target root: W:\AI\apps\bonsai2-web. Runs the dedicated `.venv\Scripts\pythonw.exe` with `scripts\start_workbench_at_logon.py`.
Starts only the local Web UI on 127.0.0.1:8765, without opening a browser or loading Bonsai.
An existing listener is left untouched. Startup diagnostics: `data\startup.log`.
Disable through Task Manager > Startup apps, or remove this shortcut from `shell:startup`.
Verified shortcut target/arguments, duplicate-launch prevention and existing Web UI health (Bonsai OFF).
The sign-in launcher can be exercised directly with the shortcut’s target and arguments.

## Chrome (manual setting; not changed by Codex)

Open `chrome://settings/onStartup` in Chrome. Select the option to open a specific page or set of pages.
Add `http://127.0.0.1:8765/` as a new page, retaining existing URLs as desired.
Applies to that Chrome profile's startup, not every new tab/window while Chrome is already running.
If Chrome opens before Windows finishes starting the server, reload after a few seconds.
The browser automation tool blocked Chrome internal settings. No workaround or policy override was applied.
Official instructions: https://support.google.com/chrome/answer/95314?hl=ja
