import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode



def collection_url(model="", manufacturer="", memory="", size=""):
    fields = dict(model=model, manufacturer=manufacturer, memType=memory, memSize=size)
    return "https://www.techpowerup.com/vgabios/?" + urlencode({k:v.strip() for k,v in fields.items() if v.strip()})


def verify_update(path, thumbprint):
    if not thumbprint:
        raise ValueError("No release signer configured")
    script = (
        "$ErrorActionPreference='Stop'; $s=Get-AuthenticodeSignature -LiteralPath $env:NEOPC_UPDATE; "
        "[pscustomobject]@{status=[string]$s.Status; signer=$s.SignerCertificate.Thumbprint;"
        "version=(Get-Item -LiteralPath $env:NEOPC_UPDATE).VersionInfo.ProductVersion;"
        "product=(Get-Item -LiteralPath $env:NEOPC_UPDATE).VersionInfo.ProductName} | ConvertTo-Json -Compress"
    )
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    res = subprocess.run([str(exe),"-NoProfile","-NonInteractive","-Command",script],
                         env={**os.environ,"NEOPC_UPDATE":str(path)},capture_output=True,timeout=45,
                         creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    data = json.loads(res.stdout)
    if (data.get("status"),data.get("signer"),data.get("product")) != ("Valid",thumbprint,"NeoPC GPU BIOS Flasher"):
        raise ValueError("Invalid publisher signature or product")
    return data


def stage_update(source, folder, signer, current):
    def order(version):
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:rc(\d+))?", version)
        if not match:
            raise ValueError("Unknown release version format")
        major, minor, patch, candidate = match.groups()
        return int(major), int(minor), int(patch), candidate is None, int(candidate or 0)

    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        staged = Path(temp) / "update.exe"
        shutil.copyfile(source,staged)
        version = verify_update(staged,signer)["version"]
        if order(version) <= order(current):
            raise ValueError("Update version must be newer")
        target = folder / f"NeoPC-GPU-BIOS-Flasher-{version}.exe"
        staged.replace(target)
        return target
