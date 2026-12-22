"""Install over the existing Costume AI release without rewriting Studio."""

import hashlib, json, sys, shutil, os, subprocess
from datetime import datetime
from pathlib import Path

here = Path(__file__).resolve().parent
root = Path.cwd()
dest = root / "understudy2" / "costumes"
backupdir = root.parent / "understudy-update-backups"


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree(d):
    return {
        p.relative_to(d).as_posix(): digest(p)
        for p in d.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.name != "receipt.json"
    }


if not (dest / "rehearsal.py").exists():
    sys.exit("Run in desktop understudy with Costume Department 3.5 installed.")
record = dest / "receipt.json"
old = json.loads(record.read_text("utf8")) if record.exists() else {}
stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
backup = backupdir / ("costume-intervention-" + stamp)
files = here / "files"
changes = tree(files)
if "--remove" in sys.argv:
    if not old.get("intervention_original"):
        sys.exit("No 3.6 installation found.")
    prior = Path(old["intervention_original"])
    if (
        prior.resolve().parent.parent != backupdir.resolve()
        or prior.name != "prior"
        or not prior.is_dir()
    ):
        sys.exit("Previous backup missing.")
    if tree(dest) != old["module"]:
        sys.exit("Local changes detected. Restore manually from " + str(prior))
    backup.mkdir(parents=True)
    dest.rename(backup / "removed")
    try:
        prior.rename(dest)
    except BaseException:
        (backup / "removed").rename(dest)
        raise
    print("Restored prior version. History retained.")
    sys.exit(0)
expected = json.loads((here / "baseline.json").read_text("utf8"))
if set(changes) != set(expected):
    sys.exit("Update files incomplete. Extract a fresh copy.")
for name, h in changes.items():
    p = dest / name
    if not p.exists() and expected[name] is not None:
        sys.exit("Missing 3.5 file " + name + ". No files changed.")
    if (
        p.exists()
        and digest(p) not in (expected[name], h)
        and not (
            name.endswith(".py")
            and hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            in (expected[name], h)
        )
    ):
        sys.exit("Local changes in " + name + " were preserved. No files changed.")
    if name.endswith(".py"):
        compile((files / name).read_bytes(), name, "exec")
if all((dest / n).is_file() and digest(dest / n) == h for n, h in changes.items()):
    print("Costume Department 3.6 is already installed.")
    sys.exit(0)
backup.mkdir(parents=True)
stage = backup / "new"
shutil.copytree(dest, stage, ignore=shutil.ignore_patterns("__pycache__"))
for n in changes:
    shutil.copy2(files / n, stage / n)
old.update(
    module=tree(stage),
    intervention_original=str(backup / "prior"),
    costume_version="3.6",
)
(stage / "receipt.json").write_text(json.dumps(old), "utf8")
dest.rename(backup / "prior")
try:
    stage.rename(dest)
    subprocess.run([sys.executable, str(here / "test_intervention.py")], check=True)
except BaseException:
    if dest.exists():
        dest.rename(backup / "failed")
    (backup / "prior").rename(dest)
    raise
print("Costume Department 3.6 installed. Backup:", backup / "prior")
