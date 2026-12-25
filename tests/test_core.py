import unittest
from fixtures import DEMO
from neopc.engines import capabilities, resolve_index
from neopc.rom import analyze, check
from fixtures import virtual_rom


class CoreTests(unittest.TestCase):
    def test_sim_image(self):
        self.assertIsNone(check(virtual_rom(), DEMO)["gop"])

    def test_reject_damage(self):
        for rom in (b"", bytes(512), virtual_rom()[:-1], virtual_rom()[:-1]+b"\x00"):
            with self.subTest(length=len(rom)), self.assertRaises(ValueError):
                check(rom, DEMO)

    def test_cli(self):
        row = "<2> Virtual (10DE,F001,10DE,0001) S:00,B:01,D:00,F:00"
        self.assertEqual(resolve_index("nv",row,DEMO),2)
        with self.assertRaises(ValueError):
            resolve_index("nv",row+"\n"+row,DEMO)
        self.assertFalse(capabilities("nv","--save --listmore --index")["read"])
        self.assertTrue(capabilities("amd","-i\n-s <Num> <File>\n-p <Num> <File>")["write"])
