# AGENTS.md — AI開発全般 / MARU Local AI Workbench

## Purpose

This file defines persistent working rules for Codex when operating on the **AI開発全般** project, including the **MARU Local AI Workbench**, ComfyUI-related utilities, model/workflow management, local LLM integration, image/video AI tooling, and maintenance scripts.

Codex must treat these rules as repository-level instructions for all work under this project, unless a more specific `AGENTS.md` exists in a subdirectory or a direct ★maru instruction overrides them.

---

## Project Overview

- Project scope: **AI開発全般**
- Main application: **MARU Local AI Workbench**
- Primary OS: Windows
- Main AI machine: **R4 = RTX 4090 PC**
- Secondary machine: **SB = Surface Book 3**
- Cloud/archive storage: **GD = Google Drive**
- Main local LLM runtime: Bonsai 2 / llama.cpp
- Main UI architecture: HTML / CSS / vanilla JavaScript ES Modules
- Backend: Python modular monolith
- Database: SQLite
- AI generation ecosystem: ComfyUI and related local tools
- Primary goal: build a practical local AI workbench while minimizing Codex credit consumption and unnecessary autonomous investigation

The Workbench is expected to grow over time. New capabilities must be added as independent Feature Modules rather than being appended to large central files.

---

# 1. Primary Development Principle

The most important rule for this project is:

> **Do not make Codex perform expensive deterministic work that existing local scripts, BAT files, PowerShell scripts, scanners, or local utilities can perform more cheaply.**

Codex should primarily be used for:

- architecture;
- implementation;
- debugging;
- integration;
- code review;
- UI/backend changes;
- interpreting already-produced reports;
- creating or modifying scripts;
- connecting existing deterministic tools into the Workbench.

Codex should **not** be used as the execution engine for expensive bulk maintenance when a local script can do the same job.

---

# 2. Credit / Token Efficiency

Credit efficiency is a first-class project requirement.

For every task:

- inspect only files directly related to the requested change;
- do not scan the entire repository unless genuinely necessary;
- do not scan entire drives unless explicitly requested;
- do not repeatedly inspect the same large folders;
- do not re-read hundreds of workflow/model files when cached or generated registry data already exists;
- reuse existing reports, CSV, SQLite records, JSON reports, BAT, PowerShell, and maintenance outputs;
- prefer deterministic local execution over Codex reasoning for bulk work;
- stop once the requested implementation and minimum validation are complete.

Default cycle:

```text
Focused inspection
↓
Small implementation
↓
Minimum validation
↓
Commit
↓
Stop
```

Avoid autonomous:

```text
scan everything
↓
recalculate everything
↓
investigate everything
↓
modify
↓
retest everything
↓
repeat
```

If the direct cause cannot be identified with a small investigation, report to ★maru before expanding the scope.

---

# 3. Expensive File Operations — Mandatory Rule

## 3.1 Never hash large model collections with Codex unless explicitly authorized

**Codex must not autonomously calculate SHA-256 / SHA-1 / MD5 for large AI model files or entire model directories.**

This includes:

- `.safetensors`
- `.gguf`
- `.ckpt`
- `.pt`
- `.pth`
- `.bin`
- large model archives
- large ComfyUI model trees

Reason:

- model files can be tens of GB;
- hashing many models is I/O-heavy;
- repeated agent orchestration wastes Codex credits;
- this project already has local maintenance BAT / PowerShell tooling intended for this work.

### Required behavior

If duplicate detection or model identity requires a hash:

1. Look for the existing model-maintenance BAT / PowerShell flow.
2. Run or integrate that local script if the task authorizes execution.
3. Read the resulting CSV / JSON / report / registry output.
4. Do **not** independently hash the same model set from Codex code unless ★maru explicitly requests it.

If no existing hash output exists, report that the maintenance script should be run.

---

## 3.2 Reuse existing drive/model maintenance tools

Existing model-maintenance assets are the preferred execution layer.

Look for existing assets such as:

- `run_model_maintenance.bat`
- PowerShell maintenance scripts
- `model_registry.csv`
- workflow usage reports
- SHA256 reports
- duplicate reports
- archive candidate reports
- maintenance logs

Do not recreate equivalent bulk scanning logic without first checking whether it already exists.

---

## 3.3 Full maintenance vs quick refresh

Distinguish between:

### Quick Refresh
Low-cost filesystem checks such as:

- storage online/offline;
- file existence;
- size;
- mtime;
- new/changed/last-seen status;
- cached registry refresh.

### Full Maintenance
Potentially expensive operations such as:

- hashing;
- duplicate detection;
- workflow usage analysis;
- archive candidate calculation;
- deep model inventory.

Full Maintenance should normally be delegated to the existing BAT / PowerShell flow and should **not** automatically run when a page is opened.

---

# 4. Model Registry Rules

Model Registry manages models across:

- `R4` = RTX 4090 PC
- `SB` = Surface Book 3
- `GD` = Google Drive

Use these exact logical storage codes in new implementation unless ★maru explicitly changes them.

## 4.1 Storage semantics

`OFFLINE` does not mean `MISSING`.

If SB or GD is unavailable:

- keep the last cached registry information;
- show the storage as OFFLINE;
- do not conclude that models are absent.

## 4.2 Directory-based classification

Prefer deterministic path-based classification.

Examples:

```text
models/checkpoints/flux2/
→ type = checkpoint
→ family = flux2

models/checkpoints/krea2/
→ type = checkpoint
→ family = krea2

models/loras/h3/
→ type = lora
→ family = h3
```

Do not use Bonsai / LLM inference merely to decide obvious filesystem categories.

## 4.3 Last Used

Do not treat file modified time as Last Used.

Keep separate fields for:

- Modified Time
- Last Used
- Last Used Source
- Last Used Confidence

Preferred Last Used sources:

1. execution history;
2. explicit recent-result history;
3. workflow usage/reference;
4. manual override;
5. unknown.

Existing drive-maintenance output should be preferred over re-deriving Last Used in Codex.

## 4.4 Duplicate detection

Duplicate identity should prefer existing SHA256 results produced by maintenance tools.

Rules:

- same filename ≠ same model;
- same SHA256 = same bytes;
- different filename + same SHA256 may still be duplicate;
- if hash is unavailable, show identity as provisional/unknown;
- do not trigger full rehash automatically.

## 4.5 Archive candidates

Archive Candidate is diagnostic only.

Do not automatically:

- delete;
- move;
- archive;
- overwrite;
- deduplicate

model files unless ★maru explicitly authorizes a dedicated operation.

---

# 5. Workflow Library Rules

Primary ComfyUI workflow directory:

`C:\Users\maruk\Documents\ComfyUI\user\default\workflows`

Workflow JSON is treated as **read-only source data** unless ★maru explicitly asks for editing.

Do not automatically:

- rewrite;
- reformat;
- rename;
- move;
- delete

workflow JSON.

Workflow Library should prefer:

```text
Filesystem
↓
deterministic JSON parser
↓
structured SQLite records
↓
Search / UI
```

Workflow JSON itself should not be sent into RAG merely because it contains text.

Use RAG later only for long-form documentation such as:

- README;
- notes;
- workflow knowledge;
- test records;
- explanatory documents.

---

# 6. MARU Local AI Workbench Architecture

Architecture Migration Stage 0–6 established the following direction:

```text
Frontend Shell / ES Modules
↓
Feature Registry
↓
Feature Router / Public Services
↓
Repositories / Database / Assets
↓
Persistent Jobs
↓
Runtime / GPU Lease
↓
Search / Knowledge / RAG
```

New features must fit this architecture.

## 6.1 Feature Modules

New functionality should be implemented as Feature Modules.

Normal feature addition should not require feature-specific edits to:

- central `index.html`;
- `app.py`;
- central backend routing;
- central Search Service;
- central Navigation list.

Use manifest/registry-based integration.

## 6.2 Do not return to giant central files

Do not reintroduce large monolithic:

- HTML;
- JavaScript;
- Python;
- utility files

for new work.

Do not create a new `utils.py` or `utilities.js` that becomes the dumping ground for unrelated feature logic.

---

# 7. Frontend Rules

Current strategy:

- vanilla JavaScript;
- native ES Modules;
- no React/Vue required;
- no npm/build pipeline required unless separately approved.

Feature frontend should follow the existing contract:

```js
export async function mount(context) {}
export async function unmount() {}
export function canLeave() {}
export function saveDraft() {}
```

Feature DOM operations must stay within the provided root.

Do not add new global `window.*` bridges for feature-to-feature communication.

Use the Navigation/Public Service contracts instead.

---

# 8. Backend Rules

Use:

```text
Feature Router
↓
Feature/Public Service
↓
Repository
↓
Database Service
```

Do not put feature-specific SQL, filesystem logic, or model startup logic directly into routers.

Do not introduce new `import app` dependencies.

Do not directly access another Feature's Repository or private storage path.

Use Public Services / shared contracts.

---

# 9. Job / Worker Rules

Long-running or bulk operations should use the existing persistent Job Service.

Examples:

- model scan;
- workflow scan;
- RAG indexing;
- batch image operations;
- downloader jobs;
- maintenance BAT execution;
- expensive reporting.

Do not create new independent background-thread systems for every feature.

Use the existing Job Service / Worker / Tool Adapter where practical.

## 9.1 Do not convert every tiny action into a Job

Small synchronous operations may remain synchronous.

Use Jobs where operations are:

- long-running;
- cancellable;
- bulk;
- persistent;
- external-process based;
- likely to survive UI navigation.

---

# 10. External Tool / BAT Execution

When Workbench needs to run existing BAT or PowerShell:

```text
Workbench
↓
Job Service
↓
Tool Adapter
↓
Existing BAT / PowerShell
↓
Output report
↓
Registry / UI
```

Do not duplicate the BAT logic inside the Feature unless the existing script is being intentionally refactored into a shared deterministic module.

Keep direct CLI execution usable where practical.

---

# 11. GPU / VRAM Rules

R4 RTX 4090 is shared by:

- Bonsai;
- ComfyUI;
- image/video generation;
- upscalers;
- other GPU tools.

Do not assume Bonsai may permanently occupy VRAM.

Use the existing Runtime Lease / GPU Resource Manager.

Do not:

- kill ComfyUI automatically;
- stop unknown GPU processes;
- infer ownership from PID alone;
- force model switching without explicit design.

When unsure about external GPU use, prefer waiting/reporting over destructive action.

---

# 12. Bonsai Rules

Bonsai is a local assistant/runtime, not the execution engine for deterministic bulk work.

Good Bonsai uses:

- chat;
- image understanding;
- prompt generation;
- semantic explanation;
- RAG answer generation;
- structured analysis.

Poor Bonsai uses:

- hashing thousands of GB;
- filesystem inventory that Python/BAT can do exactly;
- duplicate detection when hashes already exist;
- deterministic directory classification;
- moving/deleting model files.

---

# 13. RAG Rules

Current Chat Archive RAG source folder:

`C:\Users\maruk\Documents\ai_doc`

RAG is for unstructured/semi-structured knowledge.

Appropriate:

- Markdown conversations;
- notes;
- explanations;
- design documents;
- long knowledge pages.

Do not use RAG as the primary storage/query mechanism for:

- Model Registry;
- Workflow JSON graph structure;
- exact filesystem state;
- SHA256 identity;
- deterministic relations.

Those belong in structured DB/Repository logic.

---

# 14. ComfyUI Model / Workflow Safety

Do not modify ComfyUI model files or workflow JSON unless the task explicitly asks for modification.

Default operations are read/inspect/index/report.

Do not:

- move models automatically;
- delete duplicate models automatically;
- archive models automatically;
- rewrite workflows automatically.

Recommendations may be displayed to ★maru for manual decision.

---

# 15. Read-Only First Principle

For drive/model/workflow maintenance, prefer this order:

```text
Discover
↓
Inspect
↓
Index
↓
Report
↓
Recommend
↓
★maru decision
↓
Optional explicit file operation
```

Do not jump from discovery directly to deletion/movement.

---

# 16. Testing / Validation

Use the smallest validation that proves the requested change.

Examples:

- one unit test;
- one targeted integration test;
- one fixture scan;
- one UI route test;
- one report import.

Do not repeatedly run:

- all model hashes;
- all workflow parses;
- all drives;
- full GPU tests;
- all browser features

unless the change genuinely affects them.

For architecture-wide changes, broader regression is appropriate.

For small changes, keep validation narrow.

---

# 17. Source Data Protection

Original user assets and source files must be preserved.

Do not overwrite:

- original images;
- original model files;
- original workflow JSON;
- source Markdown;
- existing Prompt/Character records

unless explicitly requested.

Derived assets should have separate IDs/paths.

---

# 18. Git Rules

Before modifying:

- inspect current branch;
- inspect uncommitted changes;
- preserve changes from other agents;
- do not blindly reset or clean.

After completing an implementation and minimum validation:

- create a local commit;
- use a concise descriptive message.

Do not push automatically.

Push only when ★maru explicitly requests it.

Do not create a remote repository automatically.

Do not create PRs unless explicitly requested.

If the repository already has a project-specific branch convention, follow it.

Do not invent a new branch strategy merely because a different project uses one.

---

# 19. Multi-Agent Safety

Codex, Copilot, and other agents may work on related code.

Before editing:

- inspect current repository state;
- inspect recent commits;
- do not assume previous session state;
- do not overwrite unexplained changes.

If unexpected modifications exist, preserve and inspect them before proceeding.

---

# 20. User Instructions

Whenever Codex needs ★maru to perform an action, prefix the instruction with:

`★maru`

Examples:

- `★maru 既存のrun_model_maintenance.batを実行してください。`
- `★maru SBを起動して共有パスへアクセスできる状態にしてください。`
- `★maru このモデルを指定ディレクトリへ配置してください。`

If no user action is required, do not add unnecessary ★maru instructions.

---

# 21. When to Stop and Ask ★maru

Stop and report before expanding scope if:

- the requested task would require scanning entire drives;
- a full model hash pass appears necessary;
- no existing maintenance script can be found;
- an operation would move/delete model files;
- SB/GD connectivity requires new network configuration;
- Google Drive API/auth would need to be added;
- a new package/framework is needed;
- an unknown model/runtime must be downloaded;
- external GPU processes would need to be stopped;
- a schema migration is destructive;
- the direct cause cannot be found with focused investigation.

---

# 22. Model Maintenance Preferred Flow

For Model Registry work, preferred execution flow is:

```text
Existing BAT / PowerShell
↓
CSV / JSON / reports / logs
↓
Model Registry import
↓
Workbench DB
↓
Web UI
```

Not:

```text
Codex
↓
walk every drive
↓
hash every model
↓
reimplement duplicate logic
↓
spend credits repeatedly
```

This rule is mandatory unless ★maru explicitly requests a one-off Codex-side scan.

---

# 23. Workflow Maintenance Preferred Flow

Preferred:

```text
Workflow directory
↓
Incremental deterministic parser
↓
Workflow Library DB
↓
Search / UI
```

Do not reparse every unchanged workflow on every page load.

Do not invoke Bonsai simply to classify obvious fields already available from JSON/path data.

---

# 24. Definition of Done

A task is complete when:

1. the requested change is implemented;
2. the smallest relevant validation succeeds;
3. existing source data is preserved;
4. no unnecessary expensive scan/hash/model inference was performed;
5. known limitations are reported;
6. implementation is committed locally.

Then stop.

---

# 25. Final Reminder

The project deliberately separates:

### AI reasoning work
from
### deterministic machine work

Use Codex / Bonsai where reasoning is valuable.

Use BAT / PowerShell / Python / SQLite / existing scanners where deterministic execution is cheaper and more reliable.

**Do not spend AI credits doing work the PC can do locally without AI.**
