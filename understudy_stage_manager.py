"""Optional entry point. No modifications to the original Understudy modules."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
WORKER = ROOT / "understudy_managed_worker.py"


def process_class(mode, base):
    class ManagedProcess(base):
        def start(self, program, arguments, *args):
            # Preserve the interpreter, process environment, working directory,
            # progress signals and cancellation from the existing GUI.
            return super().start(str(program), ["-u", str(WORKER), mode, "--", *map(str, arguments)], *args)
    return ManagedProcess


def main():
    from PySide6.QtCore import QProcess
    from understudy2 import backstage_bridge, stencil_lab_ui
    backstage_bridge.QProcess = process_class("single", QProcess)
    stencil_lab_ui.QProcess = process_class("lab", QProcess)
    from understudy2.app import main as original_main
    return original_main()


if __name__ == "__main__":
    sys.exit(main())
