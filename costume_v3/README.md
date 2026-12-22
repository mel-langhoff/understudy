# Understudy desktop · Costume Department 3

Close Understudy. Run the installer from the existing desktop repository with the Costume AI release installed. The installer backs up the costumes folder and leaves Studio, your icon, themes, Backstage and wardrobe preferences alone.

    ./.venv/Scripts/python.exe costume_v3/install.py

To restore the prior module, close Understudy and run the following command from the same directory.

    ./.venv/Scripts/python.exe costume_v3/install.py --remove

## A first sitting

Open a photo in Studio, then Costume Department. Check the selected photo before generating. Background removal uses your existing local setup. Start your usual local ComfyUI for FLUX work.

Try Art Nouveau, Artistic, Illustrative, Strict. Enter a seed such as 171. Generate once with the Banjo example off. Enable it and run again with the same seed to compare the effect. An engraving style uses a related example from the 57-image poster. Check the thumbnail. One custom reference replaces the poster example. A reference may influence content, especially animals.

Transformation and identity change the written direction. They are independent prompt controls with no guarantee of preserved facial identity. View prompt shows the upcoming request. Take details shows the request that actually ran. The quick filters remain separate.

Use the photo menu above the canvas to revisit takes for this photo. Previous + take compares a refinement with its parent, or an ordinary generation with the preceding take. The first take falls back to the source. Exports and Use in Studio always use the selected artwork, never the comparison sheet.

Refine This Take reuses that take's prepared source, raw FLUX artwork, seed, style and settings. Enter one correction. For example, “Keep the crown and expression. Separate the chin from the collar with a narrow open highlight.” The previous artwork replaces the style guide for this pass. Generate with AI starts fresh using the current controls.

Stencil mode requests engravable lines and converts the returned artwork to pure black and white. Inspect Raw + finished before printing. Adjust ink locally creates a new two-tone take from any saved raw result without another generation. Check the actual print size and fine marks by eye.

## Local storage

History folder opens the current image's directory under ~/.understudy/costume-history. Each new take stores the prepared input, raw result, finished PNG, optional guide and take.json with prompt, seed, settings and parent ID. The source key uses original decoded pixels and dimensions. Reopen the same photo to see its takes. Changing its pixels creates a separate history. Earlier generations are not imported.

The archive contains private images and grows until you remove unwanted take folders with the app closed. Existing Backstage and ComfyUI copies are separate. This update does not send history to training or change model weights. No new dependencies are required.
