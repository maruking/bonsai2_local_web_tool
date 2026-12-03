# MARU Local AI Workbench — Project Context

Project ID: `maru-local-ai-workbench`

Root: `W:\AI\apps\bonsai2-web`

Description: Local AI Workbench and Phase C development

## Architecture

Python modular monolith with Feature Registry, Router, Service, Repository, SQLite, and vanilla JavaScript ES Modules.

## Storage

Application-local jobs, exports, legacy Chat database and result files are under the application root. The model/runtime and shared roots both point to `W:\AI\apps\bonsai2-web-data`, which contains the shared SQLite, Character and Prompt assets, backups and inference logs. Set these roots in `config/storage/locations.json`; `config/storage/roots.json` controls individual storage locations.

## Runtime

Windows 11; Workbench dedicated Python venv; optional Bonsai 2 inference on the shared RTX 4090 through Runtime Lease.

As of 2026-11-29, the normal launcher uses Bonsai 2.5 27B PTQ1_0 with its built-in MTP head, Prism build 12178 (`03ec60072`), Windows CUDA 12.4, 16K context, and 66/66 GPU layers. `config/baseline.json` pins the model/runtime and MTP 0/3/0 settings; `config/workbench.json` selects the matching 2.5 Q8 projector. The API remains `127.0.0.1:8080/v1/chat/completions`, alias `bonsai2-27b`; Web UI remains `127.0.0.1:8765`.

The Bonsai 2 model, Q8 projector and build 10709 runtime remain under the configured model/runtime root. Original configuration backups and evidence are in results/bonsai25-20261129/. To revert the model while idle, stop Workbench and restore only config/baseline.json and config/workbench.json from original/ in that directory; the current launchers resolve the independent roots. The old backup launchers require the former directory layout.

Validation: normal-launcher Chat, Tower Manager JSON schema output and Generation QA Technical/Vision passed with a synthetic test image. MTP ON/OFF measurements are in `benchmark.json` (one measured request per workload per mode, warmed, uncached, greedy). Both modes returned the same text, including one incorrect log-summary statement interpreting `shutdown=not_requested` as a completed shutdown. Existing UI input budgeting remains conservatively limited to 8K despite the server's 16K context. No history migration, driver update or Git publication was performed.

## Repository

Branch: `main`

## Project-specific notes

ComfyUI, model files, workflow sources, and system CUDA/Driver remain separate. Step Tracker YAML is under project_control/steps/.
