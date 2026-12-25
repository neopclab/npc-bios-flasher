"""Extract the bundled engines and create the library next to the executable."""
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .local_engines import FILES, location, verify
from .operations import hardware_lock


def app_directory():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def _directory(path):
    if path.is_symlink() or path.is_junction():
        raise ValueError(f"Unexpected directory link: {path}")
    path.mkdir(exist_ok=True)


def verify_directory(directory):
    if directory.is_symlink() or directory.is_junction():
        raise ValueError(f"Unexpected engine directory link: {directory}")
    for path in directory.rglob("*"):
        if path.is_symlink() or path.is_junction() or (
            path.is_file() and path.relative_to(directory).as_posix() not in FILES
        ):
            raise ValueError(f"Unexpected file in engine directory: {path.name}")
    verify(directory)


def prepare(root):
    destination = root / "engines"
    legacy = root / "engines-75d76cff0472316c"
    with hardware_lock():
        for name in ("vbios", "vbios/amd", "vbios/nvidia", "backups"):
            _directory(root / name)
        if destination.is_symlink() or destination.is_junction():
            raise ValueError(f"Unexpected engine directory link: {destination}")
        if not destination.exists() and legacy.is_dir():
            verify_directory(legacy)
            legacy.rename(destination)
        if not destination.exists():
            source = location()
            with TemporaryDirectory(dir=root, prefix=".engine-install-") as temp:
                stage = Path(temp) / "engines"
                for name in FILES:
                    target = stage / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source / name, target)
                verify(stage)
                stage.rename(destination)
        verify_directory(destination)
    return destination
