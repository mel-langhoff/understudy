"""Export a repeatable, offline comparison ledger without embedding private photos."""

from pathlib import Path
import csv
import json
import os
import tempfile
from .takes import read
from .rehearsal import digest, load
from .guard import archived_report

FIELDS = [
    "group",
    "take",
    "parent",
    "comparison",
    "trial",
    "pipeline",
    "stage",
    "style",
    "mode",
    "seed",
    "source_sha256",
    "guide_role",
    "guide_sha256",
    "seconds",
    "source_tone_distance",
    "source_edge_distance",
    "guide_tone_distance",
    "guide_edge_distance",
    "blocked",
    "flags",
    "decision",
    "settings_json",
    "prompt",
]


def records(home):
    for p in sorted((Path(home) / "costume-history").glob("*/*/take.json")):
        if p.parent.name.startswith("."):
            continue
        try:
            d = load(p)
            source, art, raw = [
                read(p.parent / n) for n in ("source.png", "art.png", "raw.png")
            ]
            checks = archived_report(p.parent, d, source, art, raw)
            s = checks["source_distance"]
            g = checks["guide_distance"] or {}
            review = load(p.parent / "review.json", {})
            guide = p.parent / "guide.png"
            yield dict(
                group=p.parent.parent.name,
                take=d["id"],
                parent=d.get("parent"),
                comparison=d.get("comparison"),
                trial=d.get("trial"),
                pipeline=d.get("pipeline"),
                stage=d.get("stage"),
                style=d["style"],
                mode=d["mode"],
                seed=d.get("seed"),
                source_sha256=digest(source),
                guide_role=d.get("guide_role"),
                guide_sha256=digest(read(guide)) if guide.is_file() else "",
                seconds=d.get("seconds"),
                source_tone_distance=s["tone"],
                source_edge_distance=s["edges"],
                guide_tone_distance=g.get("tone"),
                guide_edge_distance=g.get("edges"),
                blocked=checks["blocked"],
                flags=" | ".join(checks["flags"]),
                decision=review.get("decision", "Unreviewed"),
                settings_json=json.dumps(d.get("workflow", {}), ensure_ascii=False),
                prompt=d.get("prompt", ""),
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue


def export_csv(home, dest):
    rows = list(records(home))
    if not rows:
        raise ValueError("Generate and save a take first.")
    dest = Path(dest)
    fd, name = tempfile.mkstemp(prefix=".comparison-", dir=dest.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            # Prevent formula interpretation if a prompt/style/filename came from user input.
            for row in rows:
                writer.writerow(
                    {
                        k: (
                            "'" + v
                            if isinstance(v, str)
                            and v.lstrip().startswith(("=", "+", "-", "@"))
                            else v
                        )
                        for k, v in row.items()
                    }
                )
        os.replace(name, dest)
    finally:
        Path(name).unlink(missing_ok=True)
    return len(rows)
