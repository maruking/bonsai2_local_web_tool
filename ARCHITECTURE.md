# MARU Local AI Workbench — Phase A architecture

## Phase A-2: Image → Video Prompt

`webui/video_prompt.py` separates image observations, editable Motion Plan, and config-driven target rendering. The independent `video-prompt.js` / `.css` panel is under 02 IMAGE / VIDEO. Only its Analyze action calls the existing `workbench.completion`; all other video-prompt operations remain CPU-only and use the existing Manager/Auto Unload lifecycle.

Shared infrastructure: `source-upload.js` and `workbench.upload` serve Image → Prompt and Image → Video Prompt. `prompt_assets.save_with_job` copies original/preview/optional WD14 assets and delegates to the existing versioned Prompt Library for both modules. `character_manager.prompt_relation` resolves current authoritative LOCK attributes and explicit Reference ownership; `reference_job` passes those relations through the same upload/job storage. No image similarity search, additional model runtime, or additional DB was added.

`config/video_prompt_presets/*.json` supplies templates, negative support, duration notes and source/version provenance. New dialects require preset files, not planner changes. Library `Video` records store editable analysis, the complete plan/timeline, preset snapshot, character/reference relations and extensible video metadata; asset copies survive original job removal. Saved records can be reopened in the video panel or edited/versioned in the existing Library with Bonsai OFF. See `IMAGE_TO_VIDEO_PROMPT.md` for fields and limitations.

The Web UI runs in the dedicated project venv on `127.0.0.1:8765`. Bonsai/llama.cpp is loaded only by inference actions. Character CRUD, reference copying, coverage, dataset counts, and deterministic prompt assembly run while Bonsai is OFF.

`webui/character_manager.py` owns Character records, attributes, references, methods, analysis proposals, coverage, and the Character → Prompt bridge. It uses the existing `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`; no separate DB. New tables: `characters`, `character_attributes`, `character_references`, `character_methods`, `character_dataset_items`, `character_analyses`. Existing `prompt_library.py` stores linked prompts with `metadata.character_id`, `reference_id`, `consistency_method`, and `workflow`.

Character images are copied byte for byte under `C:\Users\maruk\Models\Bonsai-demo\data\characters\<id>\{original,sheets,synthetic,generated,other}`. Rows store relative assets and immutable UUID identifiers. A Character rename does not move files. Reclassification copies the bytes to the new provenance folder; it never modifies the previous original. The Prompt Library receives its own thumbnail copy.

Vision calls the existing `workbench.completion` using the attached mmproj. Its JSON output becomes a pending candidate set in `character_analyses`. The UI displays differences and asks which fields to Apply. USER_DEFINED fields are protected even when an older proposal is submitted. The result's source identifies the reference provenance; the confidence is a model estimate, not a measured truth score.

Coverage is deterministic from manually assigned reference metadata. It reports each required view/framing slot and status; its percentage counts registered slots, not image quality or identity similarity. The method registry has editable availability, workflow name, required models, and arbitrary properties. All methods default to UNKNOWN; no capability is inferred from model names. No ComfyUI Workflow Library or Model Registry exists in this Workbench yet, so Phase A stores their names for later linking rather than asserting READY or launching ComfyUI.

`webui/app.py` also starts a small HTTP bridge on `127.0.0.1:80`, accepting only loopback clients and `Host: bonsai_local.net`. It forwards to 8765 and preserves the same-origin checks. Both listeners bind loopback only. Windows hosts mapping requires administrator permission; see `scripts/register_bonsai_local_host.ps1`.
