"""Bounded PCI option ROM parser; no execution or extraction of firmware code."""
import hashlib
import struct
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

LIMIT = 32 << 20


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_rom(path):
    with Path(path).open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("ROM > 32 MiB")
    return data


@dataclass(frozen=True)
class Image:
    offset: int
    size: int
    vendor: str
    device: str
    code: int
    checksum: int


def nvidia_version(data, image):
    pos = data.find(b"\xff\xb8BIT\0\0\x01", 0, image.size)
    if pos < 0 or pos + 12 > image.size:
        return None
    header, stride, count = data[pos+8:pos+11]
    if header != 12 or stride != 6 or sum(data[pos:pos+header]) % 256:
        return None
    start = pos + header
    if start + stride * count > image.size:
        return None
    for entry in range(start, start + stride * count, stride):
        token, revision, length, pointer = struct.unpack_from("<BBHH", data, entry)
        if token == 0x42 and revision in (1, 2) and length >= 5 and 0 < pointer <= image.size-length:
            version = data[pointer:pointer+4][::-1] + data[pointer+4:pointer+5]
            return ".".join(f"{n:02X}" for n in version)
    return None


def gop_evidence(data, image):
    start = image.offset
    compression = struct.unpack_from("<H", data, start+12)[0]
    if compression:
        return None
    entry = start + struct.unpack_from("<H", data, start+22)[0]
    driver = data[entry:start+image.size]
    if not driver.startswith(b"MZ") or len(driver) < 64:
        return None
    pe = struct.unpack_from("<I",driver,60)[0]
    if pe + 24 > len(driver) or driver[pe:pe+4] != b"PE\0\0":
        return None
    protocol = uuid.UUID("9042a9de-23dc-4a38-96fb-7aded080516a").bytes_le
    if protocol in driver:
        for name in ("NVIDIA GOP","AMD GOP","Intel(R) GOP"):
            if name.encode() in driver or name.encode("utf-16-le") in driver:
                return name
    return None


def analyze(data):
    if not 0 < len(data) <= LIMIT:
        raise ValueError("Invalid ROM size")
    prefix = 0
    if data.startswith(b"NVGI"):
        if len(data) < 24:
            raise ValueError("Truncated NVIDIA NVGI header")
        prefix = struct.unpack_from("<I",data,20)[0]
        if prefix < 512 or prefix % 512 or data[prefix:prefix+2] != b"\x55\xaa":
            raise ValueError("Invalid NVIDIA NVGI image offset")
    info = _analyze_pci(data[prefix:])
    if prefix:
        if any(i["vendor"] != "10DE" for i in info["images"]):
            raise ValueError("Invalid NVIDIA NVGI PCI vendor")
        for i in info["images"]:
            i["offset"] += prefix
    info.update(size=len(data),sha256=digest(data),prefix_bytes=prefix)
    return info


def _analyze_pci(data):
    images = []
    offset = 0
    while True:
        if data[offset:offset+2] != b"\x55\xaa" or offset + 26 > len(data):
            raise ValueError(f"Invalid option ROM header @ {offset:#x}")
        ptr = offset + struct.unpack_from("<H", data, offset + 24)[0]
        if ptr < offset + 26 or ptr + 22 > len(data) or data[ptr:ptr+4] != b"PCIR":
            raise ValueError(f"Invalid PCIR @ {ptr:#x}")
        vendor, device, _, header_size = struct.unpack_from("<4H", data, ptr + 4)
        size = struct.unpack_from("<H", data, ptr + 16)[0] * 512
        end = offset + size
        if header_size < 22 or ptr + header_size > end or end > len(data):
            raise ValueError("Invalid PCI image length")
        code = data[ptr+20]
        if code == 3 and (data[offset+4:offset+8] != b"\xf1\x0e\0\0" or
                          not 26 <= struct.unpack_from("<H", data, offset+22)[0] < size):
            raise ValueError("Invalid EFI header")
        images.append(Image(offset, size, f"{vendor:04X}", f"{device:04X}", code, sum(data[offset:end]) % 256))
        offset = end
        if data[ptr+21] & 128:
            break
    subsystem = None
    first = images[0]
    if first.vendor == "1002" and first.code == 0 and first.size >= 0x4a:
        atom = struct.unpack_from("<H", data, 0x48)[0]
        if atom and atom + 28 <= first.size and data[atom+4:atom+8] == b"ATOM":
            length = struct.unpack_from("<H", data, atom)[0]
            if data[atom+2] in (1, 2) and 28 <= length <= first.size - atom:
                subvendor, subdevice = struct.unpack_from("<HH", data, atom+24)
                if subvendor not in (0, 0xffff) and subdevice not in (0, 0xffff):
                    subsystem = f"{subdevice:04X}{subvendor:04X}"
    gop = next((name for i in images if i.code == 3 and (name := gop_evidence(data,i))), None)
    return dict(images=[asdict(i) for i in images],
                manufacturer={"1002":"AMD","10DE":"NVIDIA","8086":"Intel"}.get(first.vendor),
                efi_image=any(i.code == 3 for i in images), gop=gop,
                vbios=nvidia_version(data, first) if first.vendor == "10DE" else None, subsystem=subsystem,
                trailing_bytes=len(data)-offset,
                opaque_tail=any(b not in (0, 255) for b in data[offset:]))


def check(data, gpu):
    info = analyze(data)
    if info["subsystem"] and info["subsystem"] != gpu.subsystem:
        raise ValueError("Board subsystem mismatch")
    for image in info["images"]:
        if (image["vendor"], image["device"]) != (gpu.vendor, gpu.device):
            raise ValueError("PCI vendor/device mismatch")
        if image["code"] == 0 and image["checksum"]:
            raise ValueError("Invalid legacy ROM checksum")
    return info


def layout_issue(original_data, data, original, candidate):
    if original_data[:original["prefix_bytes"]] != data[:candidate["prefix_bytes"]]:
        return "NVIDIA firmware prefix differs from the adapter backup"
    if original["size"] != candidate["size"]:
        return "ROM size mismatch"
    if [image["code"] for image in original["images"]] != [image["code"] for image in candidate["images"]]:
        return "PCI image chain differs from the adapter backup"
    return ""
