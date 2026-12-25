import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .rom import analyze, check, digest, read_rom


@dataclass(frozen=True)
class RomDetails:
    format: str = ""
    version: str = ""
    size: int | None = None
    sha256: str = ""
    ids: tuple = ()
    subsystem: str | None = None
    error: str = ""

    @property
    def description(self):
        if self.version:
            return f"{self.format} {self.version}"
        if self.size is not None:
            return f"{self.size:,} B · SHA-256 {self.sha256[:12]}"
        return ""


@dataclass(frozen=True)
class Entry:
    path: Path
    relative: str
    details: RomDetails
    backup_cards: frozenset = frozenset()
    modified: float = 0

    @property
    def vendor(self):
        if self.details.ids:
            return {"1002":"amd","10DE":"nvidia"}.get(self.details.ids[0][0],"")
        return Path(self.relative).parts[0].lower()

    def match_rank(self,gpu):
        if not gpu:
            return 0
        if self.details.error and self.details.ids:
            return 0
        if (gpu.instance,gpu.address,gpu.subsystem) in self.backup_cards:
            return 4
        if self.details.ids:
            if all(pair == (gpu.vendor,gpu.device) for pair in self.details.ids):
                if not self.details.subsystem:
                    return 2
                if self.details.subsystem == gpu.subsystem:
                    return 3
            return 0
        if self.vendor != {"10DE":"nvidia","1002":"amd"}.get(gpu.vendor):
            return 0
        # Unknown formats may be suggested by file/board name; strict loading still applies.
        name = re.sub(r"\b(nvidia|amd|graphics|geforce|radeon)\b"," ",gpu.name.lower())
        model = re.findall(r"[a-z]+|\d+",name)
        tokens = re.findall(r"[a-z]+|\d+",self.relative.lower())
        return int(bool(model and any(t.isdigit() for t in model) and
                    any(tokens[i:i+len(model)] == model for i in range(len(tokens)))))

    def matches(self,gpu):
        return self.match_rank(gpu) > 0

    def contains(self, query):
        details = self.details
        fields = [self.relative, details.version, details.format, details.sha256,
                  *(vendor + device for vendor, device in details.ids)]
        if details.subsystem:
            fields.append(details.subsystem)
        searchable = " ".join(re.sub(r"[\W_]+", "", f.casefold()) for f in fields)
        return all(term in searchable for term in re.findall(r"[^\W_]+", query.casefold()))


def rom_details(data, info=None):
    error = ""
    if info is None:
        try:
            info = analyze(data)
        except ValueError as exc:
            error = str(exc)
            info = {}
    if any(image["code"] == 0 and image["checksum"] for image in info.get("images",())):
        error = "Invalid legacy ROM checksum"
    version = info.get("vbios") or ""
    format_name = "NVGI" if data.startswith(b"NVGI") else "PCI Option ROM" if info else ""
    amd = re.search(rb"ATOMBIOSBK-AMD VER([0-9]{1,6}(?:\.[0-9]{1,6}){2,6})(?![0-9.])",data)
    if amd:
        format_name,version = "ATOMBIOS",amd[1].decode("ascii")
    elif format_name == "NVGI" and not version:
        found = re.search(rb"\bVersion ([0-9A-Fa-f]{2}(?:\.[0-9A-Fa-f]{2}){4})\b",data)
        if found:
            version = found[1].decode("ascii")
    ids = tuple(dict.fromkeys((image["vendor"],image["device"]) for image in info.get("images",[])))
    return RomDetails(format_name,version,len(data),info.get("sha256") or digest(data),
                      ids,info.get("subsystem"),error)


def version_key(entry):
    version = entry.details.version
    base = 10 if entry.details.format == "ATOMBIOS" else 16
    return tuple(int(part,base) for part in version.split(".")) if version else ()


def scan(root, cards=()):
    found = []
    backups = {}
    devices = {(gpu.instance,gpu.address,gpu.subsystem):gpu for gpu in cards
               if gpu.instance and gpu.address != "?" and gpu.subsystem}
    for folder in (root.parent/"backups", root.parent/"hardware"/"backups"):
        if not devices or folder.is_symlink() or folder.is_junction():
            continue
        for path in sorted(folder.glob("*.rom")):
            metadata = path.with_suffix(".json")
            if path.is_symlink() or metadata.is_symlink():
                continue
            try:
                meta = json.loads(metadata.read_text("utf8"))
                key = (meta["instance"],meta["address"],meta["subsystem"])
                if key not in devices:
                    continue
                data = read_rom(path)
                info = check(data,devices[key])
                if info["sha256"] != meta["sha256"]:
                    continue
                modified = path.stat().st_mtime
            except (KeyError,TypeError,ValueError,OSError):
                continue
            backups.setdefault(info["sha256"],set()).add(key)
            found.append(Entry(path,str(path.relative_to(root.parent)),rom_details(data,info),
                               frozenset([key]),modified))
    for vendor in ("amd","nvidia"):
        folder = root/vendor
        if folder.is_symlink() or folder.is_junction():
            continue
        for base, dirs, names in os.walk(folder):
            base = Path(base)
            dirs[:] = [d for d in dirs if not ((base/d).is_symlink() or (base/d).is_junction())]
            for name in names:
                path = base/name
                if path.suffix.lower() not in (".bin",".rom") or path.is_symlink():
                    continue
                try:
                    modified = path.stat().st_mtime
                    details = rom_details(read_rom(path))
                except (OSError,ValueError) as exc:
                    modified = 0
                    details = RomDetails(error=str(exc))
                found.append(Entry(path,str(path.relative_to(root)),details,
                                   frozenset(backups.get(details.sha256,())),modified))
    return sorted(found,key=lambda entry:entry.relative.casefold())


def backup_details(path):
    try:
        meta = json.loads(path.with_suffix(".json").read_text("utf8"))
        created = datetime.fromisoformat(meta["created"]) if meta.get("created") else datetime.strptime(path.name[:16],"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return (f"{created.astimezone():%Y-%m-%d %H:%M:%S}",str(meta.get('model') or meta['instance']),str(meta['address']))
    except (ValueError,KeyError,OSError,TypeError,AttributeError):
        return ("","","")
