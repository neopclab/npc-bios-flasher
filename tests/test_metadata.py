import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from neopc.integrations import stage_update
from neopc.rom import analyze
from fixtures import virtual_rom


class MetadataTests(unittest.TestCase):
    def test_bit_version(self):
        data = bytearray(virtual_rom())
        data[128:140] = b"\xff\xb8BIT\0\0\x01\x0c\x06\x01\x00"
        data[139] = -sum(data[128:140])%256
        data[140:146] = b"B\x02\x06\x00\xa0\x00"
        data[160:165] = bytes.fromhex("0017048601")
        self.assertEqual(analyze(data)["vbios"],"86.04.17.00.01")
        data[139] ^= 1
        self.assertIsNone(analyze(data)["vbios"])

    def test_signed_update_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/"incoming.exe"
            source.write_bytes(b"fixture")
            with patch("neopc.integrations.verify_update",return_value={"version":"1.0.0"}):
                dest = stage_update(source,root/"updates","fixture","1.0.0rc1")
                self.assertEqual(dest.read_bytes(),source.read_bytes())
                with self.assertRaisesRegex(ValueError,"newer"):
                    stage_update(source,root/"updates","fixture","1.0.0")

    def test_reject_untrusted_update(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/"incoming.exe"
            source.write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError,"signer"):
                stage_update(source,root/"updates","","1.0.0rc1")
            self.assertEqual(list((root/"updates").iterdir()),[])
