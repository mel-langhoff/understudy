# Understudy · Desktop preview 0.1

A separate, offline Windows-first desktop workspace for hand engraving and pyrography. Nothing in this package modifies Backstage, its models, ComfyUI, or your existing Understudy repository.

## Start

Extract the ZIP at your repository root and double-click desktop/launch.cmd. First launch installs PySide6 Essentials and Pillow in a private virtual environment (internet required once). Later launches work offline.

The editor opens with a blank project. For an optional private demo, copy demo_photo.webp and demo_stencil.webp from the old prototype into desktop/assets/. Git ignores both files. File > New project opens an independent tab.

## The Studio
- Drag a source image onto the left canvas and an existing stencil onto the right canvas, or use the import buttons.
- Copy photo to editor for traditional filters.
- Zoom by scrolling and pan by dragging. Fit resets both views.
- Preview brightness, contrast and threshold. Apply commits changes to the undo stack.
- Invert, mirror, rotate, crop white borders, expand or thin dark lines.
- Save a self-contained .understudy project with Ctrl+S; open it with Ctrl+O.
- Export PNG or exact-size PDF at 300 DPI with 0.15-inch margins. Print at Actual Size (100%).
- Each tab has independent images, controls and undo history.

## Layer Lab
- Import up to 20 individual pane images, or use File > Send current stencil to Layer Lab.
- Reorder panes front-to-back, add blanks, set viewing angle and spacing.
- Default size is 4 × 6 inches, default spacing is 3.175 mm (1/8 inch).
- Dark ink is previewed as light engravings, with white transparent.
- Export the current composition as PNG.

## Current limitations
This version does not generate AI images. Generate stencils in your existing Backstage setup, then import the output. No network calls or GPUs are used by the editor itself.
Layer Lab uses a 2.5D orthographic approximation, not a physical light simulation. Its stack is not yet persisted between sessions; export its preview before closing.
Project saves are manual, with confirmation on close. Undo history is session-only.
The archive contains the crowned U logo and no user photographs or sample stencils.
No changes to your original logo or AI model.

## Tests
From your repository root in Git Bash after first launch, run the following commands.

```bash
desktop/.venv/Scripts/python.exe -m desktop
desktop/.venv/Scripts/python.exe -m unittest discover -s desktop/tests -v
```

GUI smoke tests use Qt's offscreen backend when no display is available.
