import ctypes
import json
import os
import tempfile
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .rom import analyze, check, digest, layout_issue, read_rom


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(stream.name)
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def backup_paths(root):
    return sorted({path for base in (root,root/"hardware") for path in (base/"backups").glob("*.rom")},
                  key=lambda path:path.name.casefold(),reverse=True)


def flash_history(root):
    records = {}
    for folder in (root/"unverified", root/"history"):
        for path in folder.glob("*.json"):
            try:
                record = json.loads(path.read_text("utf8"))
                if not isinstance(record,dict):
                    continue
                record["started"] = record.get("started") or path.stem.split("-")[0]
                record["status"] = record.get("status","unverified")
                backup = Path(str(record.get("backup","")))
                if not backup.is_absolute():
                    backup = root / backup
                backup = backup.resolve()
                record["backup_path"] = backup if backup.is_file() and backup.parent in (
                    (root/"backups").resolve(), (root/"hardware"/"backups").resolve()) else None
                records[path.stem] = record
            except (OSError,ValueError,RuntimeError):
                continue
    return sorted(records.values(),key=lambda record:str(record["started"]),reverse=True)


_local = threading.Lock()


@contextmanager
def hardware_lock():
    if not _local.acquire(False):
        raise RuntimeError("Another operation is active")
    handle = None
    try:
        if os.name == "nt":
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
            kernel.CreateMutexW.restype = ctypes.c_void_p
            kernel.CloseHandle.argtypes = [ctypes.c_void_p]
            handle = kernel.CreateMutexW(None, False, r"Global\NeoPC_GPU_BIOS_Flasher_Operations")
            error = ctypes.get_last_error()
            if not handle or error == 183:
                raise RuntimeError(f"Hardware lock unavailable ({error})")
        yield
    finally:
        if handle:
            kernel.CloseHandle(handle)
        _local.release()


class Operations:
    def __init__(self, root, inventory, engine, log):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.inventory = inventory
        self.engine = engine
        self.log = log

    def bind(self, gpu):
        matches = [g for g in self.inventory() if g.address == gpu.address]
        if len(matches) != 1 or matches[0] != gpu:
            raise RuntimeError("OS adapter changed or address ambiguous")
        return self.engine.bind(gpu)

    def backup(self, gpu, destination=None):
        with hardware_lock(), tempfile.TemporaryDirectory(dir=self.root) as tmp:
            if destination:
                selected = Path(destination).resolve()
                if selected.parent == (self.root/"backups").resolve():
                    if selected.suffix.lower() != ".rom" or selected.exists() or selected.with_suffix(".json").exists():
                        raise ValueError("Choose a new .rom filename to preserve the existing backup history.")
                    return self._backup(gpu,Path(tmp),selected)
            saved = self._backup(gpu, Path(tmp))
            if destination:
                try:
                    data = read_rom(saved)
                    atomic(destination,data)
                    if read_rom(destination) != data:
                        raise IOError("Export verification failed")
                except OSError as exc:
                    raise IOError(f"Backup saved in {saved}. Export failed: {exc}") from exc
                self.log(f"Exported {destination}")
            return saved

    def _backup(self, gpu, temp, target=None):
        path = temp / "read.rom"
        self.log(f"Reading VBIOS: {gpu.name} · PCI {gpu.address}")
        self.engine.read(self.bind(gpu), path)
        data = read_rom(path)
        info = check(data, gpu)
        name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12]
        folder = self.root / "backups"
        target = target or folder / (name + ".rom")
        atomic(target, data)
        if read_rom(target) != data:
            raise IOError("Backup verification failed")
        atomic(target.with_suffix(".json"), json.dumps(dict(model=gpu.name,created=datetime.now(timezone.utc).isoformat(),
               instance=gpu.instance, subsystem=gpu.subsystem,
               address=gpu.address, sha256=info["sha256"], engine=self.engine.help.splitlines()[0])).encode())
        self.log(f"Backup {target} SHA-256 {info['sha256']}")
        return target

    def verify_backup(self, gpu, path):
        path = Path(path).resolve()
        if path.parent != (self.root / "backups").resolve():
            raise ValueError("Select a backup from this history")
        meta = json.loads(path.with_suffix(".json").read_text())
        data = read_rom(path)
        if (meta["instance"],meta["address"],meta["subsystem"],meta["sha256"]) != (
                gpu.instance,gpu.address,gpu.subsystem,digest(data)):
            raise ValueError("Backup identity or hash mismatch")
        return data

    def flash(self, gpu, data, confirmed_hash, board_confirmed, extra=(), manage_protection=False):
        if not board_confirmed or digest(data) != confirmed_hash:
            raise ValueError("Missing board/memory or ROM confirmation")
        info = check(data, gpu)
        if not self.engine.caps["read"] or not self.engine.caps["write"]:
            raise ValueError("Read/write unsupported")
        if manage_protection and not self.engine.caps["protection"]:
            raise ValueError("Protection commands unavailable")
        with hardware_lock(), tempfile.TemporaryDirectory(dir=self.root) as tmp:
            temp = Path(tmp)
            saved = self._backup(gpu,temp)
            original_data = read_rom(saved)
            original = analyze(original_data)
            issue = layout_issue(original_data,data,original,info)
            if issue:
                raise ValueError(issue)
            staged = temp / "candidate.rom"
            atomic(staged, data)
            index = self.bind(gpu)
            if read_rom(staged) != data:
                raise IOError("Candidate changed")
            self.log(f"WRITE START {gpu.instance} index={index} SHA-256 {confirmed_hash}")
            pending = self.root / "unverified" / (saved.stem + ".json")
            record = dict(instance=gpu.instance, model=gpu.name, address=gpu.address,
                          backup=saved.relative_to(self.root).as_posix(), candidate_sha256=confirmed_hash,
                          started=datetime.now(timezone.utc).isoformat(), status="unverified")
            atomic(pending,json.dumps(record).encode())
            try:
                try:
                    if manage_protection:
                        self.engine.set_protection(index,False)
                        index = self.bind(gpu)
                    self.engine.write(index, staged, list(extra))
                finally:
                    if manage_protection:
                        self.engine.set_protection(self.bind(gpu),True)
                result = temp / "verify.rom"
                self.engine.read(self.bind(gpu), result)
                if read_rom(result) != data:
                    raise IOError("EEPROM readback mismatch")
            except Exception as exc:
                record["error"] = str(exc)
                try:
                    atomic(pending,json.dumps(record).encode())
                except OSError as history_error:
                    self.log(f"Could not update flash history: {history_error}")
                self.log(f"WRITE STATE UNKNOWN: {exc}")
                raise RuntimeError(f"Write unverified. Backup: {saved}. {exc}") from exc
            self.log("WRITE VERIFIED " + confirmed_hash)
            record["status"] = "verified"
            record["finished"] = datetime.now(timezone.utc).isoformat()
            try:
                atomic(self.root/"history"/pending.name,json.dumps(record).encode())
                pending.unlink()
            except OSError as exc:
                self.log(f"Could not finalize flash history: {exc}")
            return saved
