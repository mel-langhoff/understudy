# Understudy • Costume Department 3.6 — The Intervention

This is a source-only desktop upgrade to Costume Department 3.5. Close Understudy before installing. It updates only the seven Python files in understudy2/costumes. Existing skins (including Trap Barbie), Studio, Layer Lab, Backstage, standalone Rehearsal, photos and saved takes are untouched.

From Git Bash in the existing desktop repository, extract this ZIP into the repository and run:

    ./.venv/Scripts/python.exe intervention/install.py

The installer checks the expected 3.5 files, refusing to overwrite unrecognized local changes, compiles the update, backs up the installed module and runs offline regression tests. If any test fails it restores the previous module. Roll back with the application closed:

    ./.venv/Scripts/python.exe intervention/install.py --remove

The application still launches through your existing shortcut, or:

    ./.venv/Scripts/python.exe -m understudy2

Use your existing local ComfyUI instance (the comfy shell shortcut) for AI generation. No new model, online service, account, API key, dependency install or network connection is required by this update. The workflow validator expects the existing node layout from flux_audition.py; it stops instead of silently using a different output or conditioning path.

## First benchmark: the photo of the two kids

1. Open the original in Studio and then open Costume Department.
2. Select "Two people", Art Nouveau, Artistic, Illustrative and Strict. Check the prepared source preview, including faces, hands and overlap. If background removal cut out anything important, turn it off or disable framing and reset the crop.
3. Enter seed 171. Leave image references off initially. Select Single pass. Generate one take. The existing FLUX image model processes the selected subject.
4. Enable the selected Banjo style guide, keeping "Style description only (safe)". The guide is analyzed locally for palette and mark density; only the resulting text is added to the prompt. Banjo's image is never submitted in this mode.
5. Select "A/B • without and with guide" and run the comparison. Both final takes use the exact same prepared photo and seed. A has the preset direction alone; B adds guide statistics. Select Previous + take to compare. For each, inspect likeness and composition. Use The Director to approve or reject.
6. Next select "A/B • single vs two-stage". This generates three jobs total: A (single pass), a neutral structure drawing, and B (styled drawing anchored to the original photo, with the same-subject drawing as image 2). When prompted, check the drawing. Choose No if it is poor; the draft is saved and the style job is skipped. Leave "Inspect structure draft before styling" checked unless running an unattended experiment.

Alternatively, use Two-stage (structure then style) with Single take to generate just the draft and final. Two sequential jobs generally take longer than one. No change is made to your existing FLUX checkpoint, resolution, sampling steps, or VRAM requirements per job. The initial stage deliberately omits any external guide and LoRA. The final stage uses the same seed, original image 1 and draft image 2. A failing or canceled style stage does not erase the first completed draft.

Full-image guidance is an explicit experiment and can still borrow the wrong subject, accessories or composition. It requires confirmation and is disabled on the two-stage route. A/B comparisons are experiments, not automatically chosen winners. The LoRA comparison still requires a locally installed compatible adapter.

## The Director

Use Source + take and Guide / draft + take to compare images. Under Take details you can inspect the actual prompt, reference role, seed, staged image SHA-256 hashes, sampler settings and stage. The image comparison uses normalized grayscale and edges to flag near-exact copies of the source or an external guide. Almost-flat images and very close external-reference copies are blocked from training, including previously approved takes when collected for export. Structural drafts are also excluded. The tool is conservative: it cannot reliably identify a copied accessory, a changed person's identity, anatomical errors, or subtle composition drift. A low difference score is not a likeness or intelligence score. Look at both images and explicitly confirm subject count, likeness, pose, props, and style before approving. Reject or mark Rework and add feedback.

Use Import correction and the local ink controls for manual correction. Refine This Take retains the original image anchor and uses the prior take as a separate edit input.

## Benchmarks and the road to training

The Benchmark CSV button exports a local CSV across saved takes. The ledger includes group, source/guide hashes, seed, stage, parent, comparison ID, runtime, role, prompt, workflow settings, coarse image distances, and review decision. Use the A/B comparison ID to match runs and judge the final takes, ignoring draft rows. The CSV is private: it includes prompts and local generation metadata. It contains no images.

Recommended independent benchmark subjects:
- Biggie: crown angle and face/jaw.
- Two children: count, smiles, anatomy, hand placement, embrace.
- Banjo: likeness, original coat and props only.
- Cowboy: body pose, the bird and hand positioning.
- Outdoor landscape: horizon, silhouette and composition without invented subjects.

Reserve each independent benchmark photo in The Director; do not include it in training. Keep approved, corrected examples for the next phase. The old bright/contrast ink classifier and reviewed dataset export still work. Phase 3.6 changes conditioning, art direction and review safeguards; it does not train FLUX or prove improved artistic results. Measure actual results on local hardware before choosing the winning workflow or training an adapter.

## Validation

Installer checks cover 7 regression tests, including 228 style/mode prompts, stale reference removal, conditioning route validation, role validation, duplicate rejection, training exclusion, CSV export and adapter wiring. Development smoke tests used the previous 3.5 desktop build with both existing theme identifiers and a simulated local ComfyUI API. They exercised generation, comparisons, two-stage persistence on second-stage failure, reference handling, applying to Studio and undo. No actual FLUX weights/GPU or latest Windows installation were available here; final quality and the current Trap Barbie installation must be confirmed on your machine.
