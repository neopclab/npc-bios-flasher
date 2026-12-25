import os
import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fixtures import DEMO
from neopc.engines import Engine, capabilities, resolve_index, sha
from neopc.integrations import collection_url
from neopc.rom import analyze, check
from fixtures import virtual_rom


class IntegrationTests(unittest.TestCase):
    def test_amd_table(self):
        gpu = replace(DEMO,vendor="1002")
        table = "adapter bn dn fn dID asic\n 4 01 00 00 F001 gpu"
        self.assertEqual(resolve_index("amd",table,gpu),4)
        with self.assertRaises(ValueError):
            resolve_index("amd",table.replace("adapter bn","other bn"),gpu)

    def test_nv_cli_evidence(self):
        help_text = "nvflash [options] <filename>\n --auto Run without user intervention\n --list\n --index=<n>\n --save <filename>"
        self.assertTrue(capabilities("nv",help_text)["write"])
        self.assertFalse(capabilities("nv",help_text.replace("without user intervention","reboot"))["write"])

    def test_changed_binary(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"nvflash.exe"
            path.write_bytes(b"fixture")
            with patch.object(Engine,"run",return_value="--list"):
                engine = Engine(path,sha(path),lambda s:None)
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                engine.bind(DEMO) if engine.caps["list"] else engine.run(["--help"])

    def test_chained_rom(self):
        a,b = bytearray(virtual_rom()),bytearray(virtual_rom())
        a[53] = 0
        a[-1] = (a[-1]-sum(a))%256
        b[52] = 3
        b[4:8] = b"\xf1\x0e\0\0"
        b[22] = 128
        info = analyze(a+b)
        self.assertEqual(len(info["images"]),2)
        self.assertTrue(info["efi_image"])
        self.assertIsNone(info["gop"])

    def test_atom_subsystem(self):
        a = bytearray(virtual_rom())
        struct.pack_into("<H",a,36,0x1002)
        a[0x48] = 128
        struct.pack_into("<HBB4s",a,128,36,1,1,b"ATOM")
        struct.pack_into("<HH",a,152,0x1002,0x1234)
        a[-1] = (a[-1]-sum(a))%256
        gpu = replace(DEMO,vendor="1002",subsystem="12341002")
        self.assertEqual(check(a,gpu)["subsystem"],gpu.subsystem)
        with self.assertRaisesRegex(ValueError,"subsystem"):
            check(a,replace(gpu,subsystem="11111002"))

    def test_collection_url(self):
        self.assertEqual(collection_url("RX & X","AMD","GDDR6","8192"),
            "https://www.techpowerup.com/vgabios/?model=RX+%26+X&manufacturer=AMD&memType=GDDR6&memSize=8192")
