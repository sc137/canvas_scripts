"""Start each course command in the user's shared Canvas environment."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

VENV = Path.home() / ".venvs" / "canvas-scripts"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = Path(__file__).resolve().parent.parent / "requirements.txt"


def _supported_python():
    # The current dependency pins need Python 3.11+ and predate 3.15 wheels.
    return (3, 11) <= sys.version_info[:2] <= (3, 14)


def _in_shared_venv():
    # A venv's executable can be a symlink to the base Python.
    return sys.prefix != sys.base_prefix and Path(sys.prefix).resolve() == VENV.resolve()


def _base_python():
    if _supported_python():
        return sys.executable
    for name in ("python3.13", "python3.14", "python3.12", "python3.11"):
        executable = shutil.which(name)
        if executable:
            return executable
    sys.exit("Install Python 3.11–3.14 and run setup_course.py --venv-only again.")


def _usable_python():
    if not (VENV / "pyvenv.cfg").is_file() or not PYTHON.is_file():
        return False
    try:
        result = subprocess.run(
            [str(PYTHON), "-I", __file__, "--probe"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0 and result.stdout.strip() == b"ready"
    except OSError:
        return False


def _create_venv():
    python = _base_python()
    if VENV.exists() or VENV.is_symlink():
        backup = VENV.with_name(f"{VENV.name}.broken-{uuid4().hex[:8]}")
        VENV.rename(backup)
        print(f"Saved unusable environment at {backup}", file=sys.stderr)
    print(f"Creating {VENV} with {python}", file=sys.stderr)
    subprocess.check_call([python, "-I", "-m", "venv", str(VENV)])
    if not _usable_python():
        sys.exit(f"Could not start the shared Python at {PYTHON}.")


def _check_packages(requirements):
    from importlib import import_module
    from importlib.metadata import PackageNotFoundError, version

    # This repository uses exact pins with matching lowercase import names.
    for line in requirements:
        pin = line.partition("#")[0].strip()
        if not pin:
            continue
        name, separator, expected = pin.partition("==")
        if not separator or not expected:
            sys.exit(f"Expected a name==version pin in {REQUIREMENTS}: {pin}")
        try:
            if version(name) != expected:
                return False
        except PackageNotFoundError:
            return False
        import_module(name.lower())
    return True


def _ensure_venv():
    requirements = REQUIREMENTS.read_text(encoding="utf-8").splitlines()
    if not _in_shared_venv() or not _supported_python():
        if not _usable_python():
            _create_venv()
        os.execv(str(PYTHON), [str(PYTHON), *sys.argv])

    python = [sys.executable, "-I", "-m"]
    pip_check = [*python, "pip", "--version"]
    if subprocess.run(pip_check, capture_output=True).returncode:
        subprocess.check_call([*python, "ensurepip", "--upgrade"])
        subprocess.check_call(pip_check, stdout=subprocess.DEVNULL)

    repaired = os.environ.pop("_CANVAS_SCRIPTS_REPAIRED", None)
    install = [*python, "pip", "install", "--quiet", "-r", str(REQUIREMENTS)]
    try:
        if _check_packages(requirements):
            return
    except Exception as exc:
        # A damaged installation can still have correct package metadata.
        if repaired:
            sys.exit(f"Cannot import Canvas dependencies after repair: {exc}")
        install.append("--force-reinstall")
    if repaired:
        sys.exit(f"Installed packages still do not match {REQUIREMENTS}.")

    print(f"Installing Canvas dependencies in {VENV}", file=sys.stderr)
    subprocess.check_call(install)
    # Restart once to discard any modules loaded before the repair.
    os.environ["_CANVAS_SCRIPTS_REPAIRED"] = "1"
    os.execv(sys.executable, [sys.executable, *sys.argv])


if __name__ == "__main__" and sys.argv[1:] == ["--probe"]:
    if _in_shared_venv() and _supported_python():
        print("ready")
    sys.exit()

try:
    _ensure_venv()
except (OSError, subprocess.CalledProcessError) as exc:
    sys.exit(f"Could not prepare {VENV}: {exc}\nRetry with setup_course.py --venv-only.")
