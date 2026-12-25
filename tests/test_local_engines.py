import unittest
from unittest.mock import patch

from neopc.engines import Engine, NV_5867


class LocalEngineTests(unittest.TestCase):
    def test_pinned_nv_profile(self):
        with patch("neopc.engines.sha",return_value=NV_5867), patch.object(Engine,"run") as cli:
            engine = Engine("nvflash64.exe",NV_5867,lambda line:None)
            cli.assert_not_called()
            self.assertEqual(engine.version,"5.867.0")
            self.assertTrue(engine.caps["read"])
            self.assertTrue(engine.caps["write"])
        with patch("neopc.engines.sha",return_value="different"), self.assertRaises(ValueError):
            Engine("nvflash64.exe",NV_5867,lambda line:None)

    def test_missing_amd_driver(self):
        with patch.object(Engine,"run",return_value="cannot load driver\n"), self.assertRaisesRegex(RuntimeError,"driver"):
            Engine("amdvbflash.exe","digest",lambda line:None)
