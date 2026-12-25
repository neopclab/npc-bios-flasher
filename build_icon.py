"""Build the Windows ICO directly from the application's vector mark."""
from pathlib import Path
from struct import pack

from PySide6.QtCore import QBuffer, QIODevice

from neopc.branding import ICON_SIZES, brand_image


def make_icon():
    directory = bytearray(pack("<HHH", 0, 1, len(ICON_SIZES)))
    offset = 6 + 16 * len(ICON_SIZES)
    pixels = bytearray()
    for size in ICON_SIZES:
        buffer = QBuffer()
        if not buffer.open(QIODevice.WriteOnly) or not brand_image(size).save(buffer, "PNG"):
            raise OSError(f"Could not render the {size}px icon")
        png = bytes(buffer.data())
        # An ICO directory stores 256 pixels as zero in its one-byte dimensions.
        dim = size % 256
        directory.extend(pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(pixels)))
        pixels.extend(png)
    return directory + pixels


if __name__ == "__main__":
    target = Path(__file__).parent / "build" / "neopc.ico"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(make_icon())
