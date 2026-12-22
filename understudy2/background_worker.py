"""Offline U2-Net inference, in a separate process from the editor."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

from PIL import Image, ImageOps


def validate_isolated(original, isolated):
    if isolated.mode != "RGBA" or isolated.size != original.size:
        raise ValueError("Background removal did not return a full-size transparent image.")
    if isolated.getchannel("A").getbbox() is None:
        raise ValueError("No foreground detected. Your original is unchanged.")
    return isolated


def remove_background(photo):
    # Reuse the installed model; never let rembg's downloader fetch weights.
    from rembg import new_session, remove
    from rembg.sessions.u2net import U2netSession

    # Modern rembg puts weights in .rembg/models/u2net; older versions
    # use .u2net. Ask the installed version to resolve its existing cache.
    resolver = getattr(U2netSession, "resolve_existing", None)
    if resolver is not None:
        cached = resolver("u2net.onnx")
        model = Path(cached).expanduser() if cached else None
        expected = Path(U2netSession.model_dir()) / "u2net.onnx"
    else:
        expected = Path(U2netSession.u2net_home()).expanduser() / "u2net.onnx"
        model = expected
    if model is None or not model.is_file() or model.stat().st_size == 0:
        raise FileNotFoundError(f"Existing U2-Net model not found (expected {expected}). No download attempted.")
    with patch.object(U2netSession, "download_models",
                      classmethod(lambda cls, *args, **kwargs: str(model))):
        session = new_session("u2net", providers=["CPUExecutionProvider"])
    return validate_isolated(photo, remove(photo.convert("RGB"), session=session))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        with Image.open(args.source) as image:
            photo = ImageOps.exif_transpose(image).convert("RGB")
        result = remove_background(photo)
        result.save(args.destination, "PNG")
    except Exception as error:
        # Last line is the actionable error for the GUI.
        print(f"Understudy background eraser: {error}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
