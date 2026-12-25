import json
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from fixtures import DEMO, FakeEngine, virtual_rom
from neopc.catalog import backup_details,scan
from neopc.operations import Operations
from neopc.rom import check,digest


class BugReportTests(unittest.TestCase):
    def test_damaged_checksum_is_never_a_pci_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/"nvidia"
            folder.mkdir()
            damaged = bytearray(virtual_rom())
            damaged[-1] ^= 1
            (folder/"broken.rom").write_bytes(damaged)
            entry, = scan(root,[DEMO])
            self.assertEqual(entry.details.ids,((DEMO.vendor,DEMO.device),))
            self.assertIn("checksum",entry.details.error)
            self.assertEqual(entry.match_rank(DEMO),0)

    def test_nvgi_container_keeps_all_bytes(self):
        header=bytearray(2560)
        header[:4]=b"NVGI"
        header[20:24]=(2560).to_bytes(4,"little")
        image=bytes(header)+virtual_rom()
        info=check(image,DEMO)
        self.assertEqual(info["sha256"],digest(image))
        self.assertEqual(info["images"][0]["offset"],2560)
        with self.assertRaises(ValueError):
            check(image[:128],DEMO)

    def test_nested_library_uses_content_then_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"nvidia"/"GeForce GTX1080"
            folder.mkdir(parents=True)
            (folder/"board.ROM").write_bytes(virtual_rom())
            (folder/"unknown.bin").write_bytes(b"opaque")
            (folder/"notes.txt").write_text("notes")
            gpu=replace(DEMO,name="NVIDIA GeForce GTX 1080")
            entries=scan(root)
            self.assertEqual(len(entries),2)
            self.assertTrue(all(e.matches(gpu) for e in entries))
            self.assertFalse(any(e.matches(replace(gpu,vendor="1002")) for e in entries))

    def test_backup_archive_and_user_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ops=Operations(root,lambda:[DEMO],FakeEngine(root),lambda _:None)
            export=root/"my backup.rom"
            archived=ops.backup(DEMO,export)
            self.assertEqual(export.read_bytes(),ops.verify_backup(DEMO,archived))
            info=json.loads(archived.with_suffix(".json").read_text())
            self.assertIn(DEMO.name,backup_details(archived))
            self.assertIn("created",info)
            with self.assertRaises(ValueError):
                ops.backup(DEMO,archived)

    def test_library_check_mark_requires_intact_backup_for_selected_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root/"vbios"
            folder = library/"nvidia"
            folder.mkdir(parents=True)
            copied = folder/"original.rom"
            archived = Operations(root,lambda:[DEMO],FakeEngine(root),lambda _:None).backup(DEMO,copied)
            other = replace(DEMO,instance="second-card",bus=2)
            def entry():
                return next(e for e in scan(library,[DEMO,other]) if e.path == copied)
            self.assertEqual(entry().match_rank(DEMO),4)
            self.assertLess(entry().match_rank(other),4)
            saved = copied.read_bytes()
            copied.write_bytes(virtual_rom(77))
            self.assertLess(entry().match_rank(DEMO),4)
            copied.write_bytes(saved)
            archived.write_bytes(b"broken")
            self.assertLess(entry().match_rank(DEMO),4)
