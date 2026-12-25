import unittest
from neopc.diagnostics import parse_inventory


class InventoryTests(unittest.TestCase):
    def test_binding(self):
        gpu, = parse_inventory([dict(id=r"PCI\VEN_1002&DEV_ABCD&SUBSYS_12345678\1", bus=16, address=65537)])
        self.assertEqual((gpu.address, gpu.subsystem), ("10:01.1", "12345678"))

    def test_missing_address(self):
        gpu, = parse_inventory([dict(id=r"PCI\VEN_1002&DEV_ABCD")])
        self.assertEqual(gpu.address, "?")
