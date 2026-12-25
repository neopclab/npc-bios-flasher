import struct
from pathlib import Path
from neopc.diagnostics import GPU
from neopc.operations import atomic
from neopc.rom import read_rom

DEMO = GPU("SIMULATOR/GPU-1", "NeoPC Virtual GPU", "10DE", "F001", "000110DE", 1, 0, 0, "SIM", "SIM")

def virtual_rom(marker=1):
    data = bytearray(512)
    data[:3] = b"\x55\xaa\x01"
    data[24] = 32
    data[32:36] = b"PCIR"
    struct.pack_into("<4H", data, 36, 0x10DE, 0xF001, 0, 24)
    data[48] = 1
    data[53] = 128
    data[96] = marker
    data[-1] = -sum(data) % 256
    return bytes(data)

class FakeEngine:
    family = "nv"
    version = "test"
    path = Path("nvflash64.exe")
    expected = "test-hash"
    help = "NeoPC Simulator 1.0"
    caps = dict(list=True, read=True, write=True, verbose=True, force=True, protection=True)

    def __init__(self, root):
        self.eeprom = root / "virtual-eeprom.rom"
        self.protection = root / "virtual-protection"
        self.protection.write_bytes(b"off")

    def protected(self, index):
        if index != 0:
            raise ValueError("Unknown virtual adapter")
        return not self.protection.exists() or self.protection.read_bytes() != b"off"

    def set_protection(self, index, enabled):
        if index != 0:
            raise ValueError("Unknown virtual adapter")
        atomic(self.protection, b"on" if enabled else b"off")

    def bind(self, gpu):
        if gpu != DEMO:
            raise ValueError("Simulator target mismatch")
        return 0

    def read(self, index, path):
        if index != 0:
            raise ValueError("Unknown virtual adapter")
        atomic(path, read_rom(self.eeprom) if self.eeprom.exists() else virtual_rom())

    def write(self, index, path, extra):
        if self.protected(index):
            raise PermissionError("Virtual EEPROM is protected")
        if index != 0 or extra not in ([], ["--verbose"], ["--force"]):
            raise ValueError("Invalid simulator arguments")
        atomic(self.eeprom, read_rom(path))
