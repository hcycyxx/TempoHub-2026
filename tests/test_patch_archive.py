"""Regression checks for rebuilding signed TempoHub executables."""

import struct
import sys
import types
import unittest
from dis import get_instructions
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import patch_temphub


class PatchArchiveTests(unittest.TestCase):
    def test_replaces_wakeup_key_only(self):
        def function_code():
            first = "start_wakeup_state"
            second = "unrelated"
            return first, second

        patched = patch_temphub._replace_code_constant(
            function_code.__code__,
            patch_temphub.WAKEUP_SHARED_MEMORY_KEY,
            patch_temphub.PATCHED_WAKEUP_SHARED_MEMORY_KEY,
        )

        self.assertIn(
            patch_temphub.PATCHED_WAKEUP_SHARED_MEMORY_KEY,
            patched.co_consts,
        )
        self.assertNotIn(patch_temphub.WAKEUP_SHARED_MEMORY_KEY, patched.co_consts)
        self.assertIn("unrelated", patched.co_consts)

    def test_main_script_uses_independent_instance_key(self):
        def entry():
            shared = QSharedMemory()
            shared.setKey("edifier_pc_window")

        payload = patch_temphub.isolate_main_shared_memory(
            patch_temphub.marshal.dumps(entry.__code__)
        )
        patched = patch_temphub.marshal.loads(payload)
        values = [instruction.argval for instruction in get_instructions(patched)]

        self.assertNotIn(patch_temphub.MAIN_APP_SHARED_MEMORY_KEY, values)
        self.assertIn(patch_temphub.PATCHED_MAIN_APP_SHARED_MEMORY_KEY, values)

    def test_disables_delayed_update_check(self):
        source = """
class HomeModel:
    def init_data(self):
        QTimer.singleShot(1000, self.check_login_state)
        QTimer.singleShot(10000, self.check_update)
"""
        module = compile(source, "home_model.py", "exec")
        patched = patch_temphub._disable_update_timer(module)
        init_data = next(
            item
            for item in patched.co_consts
            if isinstance(item, types.CodeType)
            for item in item.co_consts
            if isinstance(item, types.CodeType) and item.co_name == "init_data"
        )

        values = [instruction.argval for instruction in get_instructions(init_data)]
        self.assertNotIn("check_update", values)
        self.assertIn("check_login_state", values)

    def test_clears_authenticode_directory(self):
        image = bytearray(512)
        image[:2] = b"MZ"
        pe_offset = 0x80
        struct.pack_into("<I", image, 0x3C, pe_offset)
        image[pe_offset : pe_offset + 4] = b"PE\0\0"
        optional_header = pe_offset + 24
        struct.pack_into("<H", image, optional_header, 0x20B)
        security_directory = optional_header + 112 + 4 * 8
        struct.pack_into("<II", image, security_directory, 0x1234, 0x56)

        patch_temphub._clear_authenticode_directory(image)

        self.assertEqual(struct.unpack_from("<II", image, security_directory), (0, 0))


if __name__ == "__main__":
    unittest.main()
