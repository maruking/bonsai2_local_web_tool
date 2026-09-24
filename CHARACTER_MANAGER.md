# Character Manager

Open **Character Manager** beside Image Tools. Create a Character, add original references, and choose a main image. The Character ID keeps the image relation intact even when the display name changes.

**Profile** is the editable source of truth: named attributes in categories such as FACE, HAIR, EYES, BODY and CLOTHING. `LOCK` keeps an attribute in scene prompts; `VARIABLE` permits scene overrides. Source and confidence are stored per attribute. `USER_DEFINED` values are never silently replaced by a Vision reanalysis.

A **Character Sheet** is one type of Character Reference. An **ORIGINAL** is an image the user registered as their original material. A **SYNTHETIC** is an AI generated supplement, shown with a distinct badge and kept separate in the asset directory. Classifying an image as ORIGINAL depends on the user's knowledge of its provenance; the Workbench cannot prove this from pixels.

Use **Analyze Character [VRAM]** only when needed. Review the suggested attributes, uncheck uncertain guesses, then **Apply Selected**. The raw model response is shown for audit. Character creation, Profile editing and Reference classification work with Bonsai OFF.

**Coverage** shows registered front, 45°, profile, bust, cowboy, full body, back and clothing view slots as ORIGINAL, CHARACTER_SHEET, SYNTHETIC, GENERATED_RESULT, OTHER or MISSING. It also lists missing views. **Prepare Generation** assembles LOCK attributes, Original references, a prompt, and a method/workflow only when one is registered READY. It does not generate an image.

**Consistency** stores methods such as Qwen Image Edit, PuLID and Character LoRA. You may edit purpose, workflow, required model names, availability and arbitrary JSON properties. The app does not rank them or claim installed models exist. A stored workflow name is metadata, not an executable link until a Workflow Library is installed.

**Dataset** counts references flagged for inclusion, retaining each asset's ORIGINAL/SYNTHETIC provenance. It lists angle and framing counts. Training, automatic augmentation, image quality scoring, and FaceSwap are future phases.

**Character → Prompt** uses the selected target's existing prompt style (`SDXL`, `Pony`, `FLUX`, `Krea2`, or `Generic`). Locked attributes remain in the Identity block. Scene, action and clothing override go in separate blocks. If clothing is LOCK, an override is refused. You can edit the final text and save it to Prompt Library with Character and main reference links. This deterministic draft requires no GPU. ComfyUI remains responsible for image generation.

Files: `C:\Users\maruk\Models\Bonsai-demo\data\characters`. DB: `C:\Users\maruk\Models\Bonsai-demo\data\maru_workbench.db`. Tests: `.venv\Scripts\python.exe tests\test_character_manager.py`.
