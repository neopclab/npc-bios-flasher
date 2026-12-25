import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fixtures import DEMO
from neopc.engines import Engine
from neopc.operations import Operations
from neopc.rom import digest
from fixtures import virtual_rom


class ScriptedCliTests(unittest.TestCase):
    def test_nv_targeted_roundtrip(self):
        calls = []
        contents = virtual_rom()
        def cli(engine, args):
            nonlocal contents
            calls.append(args)
            if args == ["--help"]:
                return ("NVFlash Version 1.2\nnvflash [options] <filename>\n--index=<n>\n"
                        "--list\n--auto Run without user intervention\n--save <filename>\n--protecton\n--protectoff")
            if args == ["--list"]:
                return "<7> GPU (10DE,F001,10DE,0001) S:00,B:01,D:00,F:00"
            self.assertEqual(args[0],"--index=7")
            if args[1] == "--save":
                Path(args[2]).write_bytes(contents)
            elif args[1] == "--auto":
                contents = Path(args[2]).read_bytes()
            else:
                self.assertIn(args[1],("--protectoff","--protecton"))
            return ""
        with tempfile.TemporaryDirectory() as temp, patch.object(Engine,"run",cli):
            root = Path(temp)
            engine = Engine(root/"nvflash64.exe","fixture",lambda s:None)
            data = virtual_rom(3)
            ops = Operations(root,lambda:[DEMO],engine,lambda s:None)
            backup = ops.flash(DEMO,data,digest(data),True,manage_protection=True)
            self.assertEqual(contents,data)
            self.assertEqual(backup.read_bytes(),virtual_rom())
            actions = [args[1] for args in calls if len(args)>1]
            self.assertEqual(actions,["--save","--protectoff","--auto","--protecton","--save"])

    def test_amd_arguments(self):
        help_text = "-i\n-s <Num> <File>\n-p <Num> <File>"
        with patch.object(Engine,"run",return_value=help_text) as run:
            engine = Engine("amdvbflash.exe","fixture",lambda s:None)
            engine.read(4,Path("test image.rom"))
            run.assert_called_with(["-s","4","test image.rom"])
            engine.write(4,Path("test image.rom"),[])
            run.assert_called_with(["-p","4","test image.rom"])
            with self.assertRaises(ValueError):
                engine.write(4,Path("test image.rom"),["-p","0"])
