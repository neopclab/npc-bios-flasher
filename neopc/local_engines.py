"""Hash-pinned tools for the owner's optional local Windows build."""
import sys
from pathlib import Path

from .engines import NV_5867, sha

FILES = {
    "nvidia/nvflash64.exe": NV_5867,
    "amd/amdvbflash.exe": "cb04893e48312e2aa23436d21dd3caacf8fec2339373eef3f3875b7c359b1a3c",
    "amd/ULPSCtrl.dll": "adb1263529d619013cac2173829a8d7bb94677e3d6114abc90dfa2e07a977514",
    "amd/AMDVBFlashDriverInstaller.exe": "14d533782fac0c6deb1fcfb759049be82852e50bfde711b9e8d8db0585cb76b8",
    "amd/readme.txt": "05f4d1d317a219197648705ca3ee31d12e337218e657f63a4344dd71eedfcb5e",
}
def location():
    if getattr(sys,"frozen",False):
        return Path(sys._MEIPASS) / "local-engines"
    return Path(__file__).resolve().parents[1] / ".local-engines"


def verify(root, family=None):
    for name, expected in FILES.items():
        if family is None or Path(name).parts[0] == family:
            if sha(Path(root)/name) != expected:
                raise ValueError(f"Local engine SHA-256 mismatch: {name}")


if __name__ == "__main__":
    verify(location())
