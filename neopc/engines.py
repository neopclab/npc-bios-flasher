"""Fixed CLI grammars. Available operations are gated by the imported tool's help."""
import hashlib
import re
import subprocess
from pathlib import Path

FAMILIES = {"nvflash":"nv", "nvflash64":"nv", "nvflashk":"nv", "amdvbflash":"amd",
            "amdvbflashwin":"amd", "atiflash":"amd"}

NV_5867 = "c0620a7be0ffdad3782d9ddf238d1a19c31b587cbcfee7036819c8a50e2d89cd"
# Normalized from the paginated help printed by this exact Windows binary.
NV_5867_PROFILE = """NVIDIA Firmware Update Utility (Version 5.867.0)
nvflash [options] <filename>
--index=<index>
--list
--save <filename>
--auto  When possible, execute the specified command without user intervention.
--protecton
--protectoff"""


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def capabilities(family, help_text):
    def option(flag):
        return bool(re.search(r"(?<![\w-])" + re.escape(flag) + r"(?=[\s,=\[<]|$)", help_text, re.I))
    if family == "nv":
        indexed = option("--index") and option("--list")
        update = re.search(r"nvflash(?:64|k)?(?:\.exe)?\s+\[options\]\s+<filename>", help_text, re.I)
        save = re.search(r"(?i)--save\s+<(?:file|filename)>", help_text)
        auto = re.search(r"(?im)^\s*(?:\S+\s+)?--auto\b[^\n]*(?:without user intervention|without prompting|non.interactive)", help_text)
        return dict(list=indexed, read=bool(indexed and save),
                    write=bool(indexed and update and auto),
                    force=False, verbose=option("--verbose"),
                    protection=bool(indexed and option("--protecton") and option("--protectoff")))
    listed = option("-i")
    return dict(list=listed, read=listed and bool(re.search(r"(?im)^\s*-s\s+<num>\s+<file", help_text)),
                write=listed and bool(re.search(r"(?im)^\s*-p\s+<num>\s+<file", help_text)),
                force=bool(re.search(r"(?im)^\s*-f\s+force (?:flashing|programming) (?:an? )?(?:identical|same) (?:bios|image)\b",help_text)),
                verbose=False, protection=False)


def resolve_index(family, listing, gpu):
    matches = []
    indices = set()
    if gpu.address == "?":
        raise ValueError("Missing PCI address")
    for line in listing.splitlines():
        if family == "nv":
            row = re.search(r"^\s*<(\d+)>.*?\(([\da-f]{4}),\s*([\da-f]{4}),\s*([\da-f]{4}),\s*([\da-f]{4})\).*?S:([\da-f]+),\s*B:([\da-f]+),\s*D:([\da-f]+),\s*F:([\da-f]+)", line, re.I)
            if not row:
                continue
            idx, ven, dev, subven, subdev, segment, bus, slot, fn = row.groups()
            if int(idx) in indices:
                raise ValueError("Duplicate adapter index")
            indices.add(int(idx))
            if (ven.upper(), dev.upper(), (subdev+subven).upper()) != (gpu.vendor,gpu.device,gpu.subsystem) or int(segment,16):
                continue
        else:
            if gpu.vendor != "1002" or not re.search(r"(?im)^\s*adapter\s+bn\s+dn\s+fn\s+dID\b", listing):
                continue
            row = re.match(r"^\s*(\d+)\s+([\da-f]{2})\s+([\da-f]{2})\s+([0-7]{1,2})\s+([\da-f]{4})\s+", line,re.I)
            if not row:
                continue
            idx,bus,slot,fn,dev = row.groups()
            if int(idx) in indices:
                raise ValueError("Duplicate adapter index")
            indices.add(int(idx))
            if dev.upper() != gpu.device:
                continue
        if tuple(int(x,16) for x in (bus,slot,fn)) == (gpu.bus,gpu.slot,gpu.function):
            matches.append(int(idx))
    if len(matches) != 1:
        raise ValueError("No unique matching engine adapter")
    return matches[0]


class DriverUnavailable(RuntimeError):
    pass


class Engine:
    def __init__(self, path, expected, log):
        self.path = Path(path).resolve()
        self.expected = expected
        self.family = FAMILIES[self.path.stem.lower()]
        self.log = log
        if self.family == "nv" and expected == NV_5867:
            if sha(self.path) != expected:
                raise ValueError("Engine SHA-256 changed")
            self.help = NV_5867_PROFILE
            self.log("NVFlash 5.867.0 · SHA-256 verified · built-in CLI profile")
        else:
            self.help = self.run(["--help" if self.family == "nv" else "-h"])
        if self.family == "amd" and "cannot load driver" in self.help.lower():
            raise DriverUnavailable("AMDVBFlash: cannot load driver. Требуется служебный драйвер AMDVBFlash и запуск с правами администратора.")
        if not self.help.strip():
            raise ValueError("Empty CLI help")
        version = re.search(r"(?i)\b(?:version\s*[:(]?\s*|v)(\d+\.\d+(?:\.\d+)*)",self.help)
        self.version = version[1] if version else "?"
        self.caps = capabilities(self.family, self.help)
        if self.path.stem.lower() == "nvflashk":
            self.caps["write"] = False
            self.caps["protection"] = False

    def run(self, args):
        if sha(self.path) != self.expected:
            raise ValueError("Engine SHA-256 changed")
        self.log(f"{self.path.name} {subprocess.list2cmdline(args)}")
        startup = None
        flags = getattr(subprocess,"CREATE_NO_WINDOW",0)
        if self.family == "nv" and hasattr(subprocess,"CREATE_NEW_CONSOLE"):
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
            flags = subprocess.CREATE_NEW_CONSOLE
        with subprocess.Popen([str(self.path), *args], cwd=self.path.parent, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                              creationflags=flags, startupinfo=startup) as process:
            lines = []
            for line in process.stdout:
                self.log(line.rstrip())
                lines.append(line)
            if process.wait():
                detail = next((line.strip() for line in reversed(lines) if line.strip()),"")
                raise RuntimeError(f"{self.path.name}: exit 0x{process.returncode & 0xffffffff:08X}. {detail}")
        return "".join(lines)

    def bind(self, gpu):
        if not self.caps["list"]:
            raise ValueError("Adapter listing unsupported")
        return resolve_index(self.family, self.run(["--list" if self.family == "nv" else "-i"]), gpu)

    def read(self, index, path):
        if not self.caps["read"]:
            raise ValueError("Read unsupported")
        self.run([f"--index={index}", "--save", str(path)] if self.family == "nv" else ["-s",str(index),str(path)])

    def set_protection(self, index, enabled):
        if not self.caps["protection"]:
            raise ValueError("Indexed protection commands unavailable")
        self.run([f"--index={index}","--protecton" if enabled else "--protectoff"])

    def write(self, index, path, extra):
        allowed = [[]]
        if self.caps["verbose"]:
            allowed.append(["--verbose"])
        if self.caps["force"]:
            allowed.append(["-f"])
        if not self.caps["write"] or extra not in allowed:
            raise ValueError("Unsupported write options")
        self.run([f"--index={index}", *extra, "--auto", str(path)] if self.family == "nv" else [*extra,"-p",str(index),str(path)])
