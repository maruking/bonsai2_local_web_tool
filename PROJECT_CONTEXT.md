# MARU Local AI Workbench — Project Context

Project ID: `maru-local-ai-workbench`

Root: `C:\Users\maruk\Models\Bonsai-demo\projects\bonsai2-poc`

Description: Local AI Workbench and Phase C development

## Architecture

Python modular monolith with Feature Registry, Router, Service, Repository, SQLite, and vanilla JavaScript ES Modules.

## Runtime

Windows 11; Workbench dedicated Python venv; optional Bonsai 2 inference on the shared RTX 4090 through Runtime Lease.

As of 2026-11-29, the normal launcher uses Bonsai 2.5 27B PTQ1_0 with its built-in MTP head, Prism build 12178 (`03ec60072`), Windows CUDA 12.4, 16K context, and 66/66 GPU layers. `config/baseline.json` pins the model/runtime and MTP 0/3/0 settings; `config/workbench.json` selects the matching 2.5 Q8 projector. The API remains `127.0.0.1:8080/v1/chat/completions`, alias `bonsai2-27b`; Web UI remains `127.0.0.1:8765`.

The Bonsai 2 model, Q8 projector and build 10709 runtime remain in place. Task evidence and original configuration backups are in `results/bonsai25-20261129/`. Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\results\bonsai25-20261129\restore-bonsai2.ps1` from this project to restore the previous model configuration when idle. The restore retains the seven explicitly approved desktop-process path corrections in `config/services/jobs.json`. Their original configuration is also backed up. Live rollback has not been executed; the script has only been parsed for syntax.

Validation: normal-launcher Chat, Tower Manager JSON schema output and Generation QA Technical/Vision passed with a synthetic test image. MTP ON/OFF measurements are in `benchmark.json` (one measured request per workload per mode, warmed, uncached, greedy). Both modes returned the same text, including one incorrect log-summary statement interpreting `shutdown=not_requested` as a completed shutdown. Existing UI input budgeting remains conservatively limited to 8K despite the server's 16K context. No history migration, driver update or Git publication was performed.

## Repository

Branch: `codex/phase-b-11-prompt-dialects`

## Project-specific notes

ComfyUI, model files, workflow sources, and system CUDA/Driver remain separate. Step Tracker YAML is under project_control/steps/.
