"""Windows PnP inventory. PCI address fields come from device properties."""
import json
import ctypes
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GPU:
    instance: str
    name: str
    vendor: str
    device: str
    subsystem: str
    bus: int | None = None
    slot: int | None = None
    function: int | None = None
    driver: str = ""
    status: str = ""
    memory_bytes: int | None = None

    @property
    def address(self):
        if None not in (self.bus, self.slot, self.function):
            return f"{self.bus:02x}:{self.slot:02x}.{self.function}"
        return "?"


SCRIPT = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$items = @(Get-PnpDevice -PresentOnly | Where-Object {
    $_.InstanceId -like 'PCI\VEN_*' -and ($_.Class -eq 'Display' -or -not $_.Class -or $_.Status -ne 'OK')
} | ForEach-Object {
    $p = @{}
    Get-PnpDeviceProperty -InstanceId $_.InstanceId | ForEach-Object { $p[$_.KeyName]=$_.Data }
    if ($_.Class -eq 'Display' -or ($p['DEVPKEY_Device_CompatibleIds'] -match 'CC_03')) {
        $video = $null
        $key = $p['DEVPKEY_Device_Driver']
        if ($key) {
            $video = Get-ItemProperty -LiteralPath ("HKLM:\SYSTEM\CurrentControlSet\Control\Class\" + $key) -ErrorAction SilentlyContinue
        }
        [pscustomobject]@{id=$_.InstanceId; name=$_.FriendlyName; status=$_.Status;
        bus=$p['DEVPKEY_Device_BusNumber']; address=$p['DEVPKEY_Device_Address'];
        driver=$p['DEVPKEY_Device_DriverVersion']; memory=$video.'HardwareInformation.qwMemorySize'}
    }
})
ConvertTo-Json -Compress -InputObject $items
"""


def parse_inventory(rows):
    cards = []
    for row in rows:
        m = re.match(r"PCI\\VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})(?:&SUBSYS_([0-9A-F]{8}))?", row["id"], re.I)
        if not m:
            continue
        address = row.get("address")
        slot, function = divmod(address, 65536) if isinstance(address, int) else (None, None)
        bus = row.get("bus")
        if not (isinstance(bus, int) and 0 <= bus <= 255 and slot is not None and slot < 32 and function < 8):
            bus = slot = function = None
        cards.append(GPU(row["id"], row.get("name") or "PCI Display", m[1].upper(), m[2].upper(),
                         (m[3] or "").upper(), bus, slot, function, row.get("driver") or "", row.get("status") or "",
                         row.get("memory") if isinstance(row.get("memory"), int) else None))
    return cards


def discover():
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                            capture_output=True, timeout=45, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        message = result.stderr.decode("utf-8", "replace")
        if "\ufffd" in message:
            message = result.stderr.decode(f"cp{ctypes.windll.kernel32.GetOEMCP()}", "replace")
        raise RuntimeError(message)
    return parse_inventory(json.loads(result.stdout.decode("utf-8-sig")))
