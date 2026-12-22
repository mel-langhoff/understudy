"""Install the Understudy U icon into the existing desktop application."""
import ast
import base64
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MARKER = "# Understudy Windows icon"
APP_ID = "Understudy.TechnicallyArt.Desktop"


def patch_app(source):
    ast.parse(source)
    if MARKER in source:
        return source
    anchor = "    app = QApplication(sys.argv)\n"
    if source.count(anchor) != 1:
        raise ValueError("Could not locate the expected QApplication startup in app.py. No code changed.")
    old_icon = 'self.setWindowIcon(QIcon(str(ASSETS / "logo.png")))'
    if source.count(old_icon) > 1:
        raise ValueError("Unexpected window icon layout. No code changed.")
    source = source.replace(old_icon, 'self.setWindowIcon(QIcon(str(ASSETS / "understudy.ico")))')
    source = source.replace(anchor, '''    # Understudy Windows icon
    import ctypes
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Understudy.TechnicallyArt.Desktop"
        )
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ASSETS / "understudy.ico")))
''', 1)
    ast.parse(source)
    return source


def install_files(root, icon):
    app = root / "understudy2" / "app.py"
    if not app.is_file():
        raise FileNotFoundError(f"Understudy application missing: {app}")
    original = app.read_bytes()
    source = original.decode("utf-8-sig")
    patched = patch_app(source.replace("\r\n", "\n"))
    assets = app.parent / "assets"
    destination = assets / "understudy.ico"
    if not icon.is_file() or icon.read_bytes()[:4] != b"\x00\x00\x01\x00":
        raise ValueError("The included Windows icon is missing or damaged.")
    if source.replace("\r\n", "\n") != patched or (destination.exists() and destination.read_bytes() != icon.read_bytes()):
        backup = root.parent / "understudy-update-backups" / datetime.now().strftime("icon-%Y%m%d-%H%M%S-%f")
        backup.mkdir(parents=True)
        shutil.copy2(app, backup / "app.py")
        if destination.exists():
            shutil.copy2(destination, backup / "understudy.ico")
        print(f"Backup: {backup}")
    assets.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icon, destination)
    if MARKER not in source:
        # Retain the source file's existing newline style and UTF-8 BOM.
        if b"\r\n" in original:
            patched = patched.replace("\n", "\r\n")
        encoding = "utf-8-sig" if original.startswith(b"\xef\xbb\xbf") else "utf-8"
        temp = app.with_name("app.py.icon-tmp")
        temp.write_bytes(patched.encode(encoding))
        os.replace(temp, app)
    return destination


def shortcuts(root):
    # Passing paths via an environment variable also handles spaces and Unicode.
    script = r"""
$ErrorActionPreference = 'Stop'
$root = $env:UNDERSTUDY_ICON_ROOT
$shell = New-Object -ComObject WScript.Shell
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
$icon = Join-Path $root 'understudy2\assets\understudy.ico'
$locations = @(
    [Environment]::GetFolderPath('Desktop'),
    [Environment]::GetFolderPath('Programs')
)
foreach ($folder in $locations) {
    if (-not $folder) { throw 'Could not locate Windows shortcut folder.' }
    $path = Join-Path $folder 'Understudy.lnk'
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $python
    $link.Arguments = '-m understudy2'
    $link.WorkingDirectory = $root
    $link.IconLocation = "$icon,0"
    $link.Description = 'Understudy - Technically Art'
    $link.Save()
    Write-Output "Created $path"
}
"""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    env = dict(os.environ, UNDERSTUDY_ICON_ROOT=str(root))
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded], env=env, check=True)


def main():
    if sys.platform != "win32":
        raise SystemExit("Run this installer on your Windows Understudy computer.")
    pythonw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.is_file():
        raise SystemExit(f"Understudy Python missing: {pythonw}")
    dest = install_files(ROOT, HERE / "Understudy.ico")
    print(f"Installed icon: {dest}")
    shortcuts(ROOT)
    print("Done. Reopen Understudy. If an old taskbar pin remains, unpin it and pin the new running app.")


if __name__ == "__main__":
    main()
