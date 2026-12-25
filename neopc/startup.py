"""Automatic connection to the bundled CLI for each detected PCI vendor."""
import os
import subprocess
from pathlib import Path

from .engines import DriverUnavailable, Engine
from .local_engines import FILES, verify
from .operations import hardware_lock


def install_amd(root, log):
    verify(root, "amd")
    installer = root / "amd/AMDVBFlashDriverInstaller.exe"
    log("AMDVBFlash · установка служебного драйвера через Windows UAC")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    command = (
        "$ErrorActionPreference='Stop'; "
        "$p=Start-Process -FilePath $env:NEOPC_AMD_INSTALLER -ArgumentList '--install' "
        "-WorkingDirectory ([IO.Path]::GetDirectoryName($env:NEOPC_AMD_INSTALLER)) "
        "-Verb RunAs -Wait -PassThru; exit $p.ExitCode"
    )
    result = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", command],
                            env={**os.environ,"NEOPC_AMD_INSTALLER":str(installer)},
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError(f"Windows не завершила установку драйвера AMDVBFlash (код {result.returncode}).")


def connect(cards, log, root):
    engines, errors = {}, {}
    vendors = {card.vendor for card in cards}
    for vendor, relative in (("10DE","nvidia/nvflash64.exe"), ("1002","amd/amdvbflash.exe")):
        if vendor not in vendors:
            continue
        path = root / relative
        try:
            verify(root, path.parent.name)
            with hardware_lock():
                try:
                    engine = Engine(path, FILES[relative], log)
                except DriverUnavailable:
                    if vendor != "1002":
                        raise
                    install_amd(root, log)
                    engine = Engine(path, FILES[relative], log)
            engines[vendor] = engine
            log(f"{path.name} · {engine.version}")
        except (ValueError, OSError, RuntimeError) as exc:
            errors[vendor] = str(exc)
            log(f"{path.name} · {exc}")
    return engines, errors
