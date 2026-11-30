"""Verify patch preservation and release contents without launching hardware."""

import argparse
import dis
import marshal
import sys
import types
import zlib
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import patch_temphub


def module_payloads(executable):
    data, toc = patch_temphub.read_pyz_bytes(patch_temphub.extract_embedded_pyz(executable))
    return {name: data[offset:offset + length] for name, (_, offset, length) in toc}


def code_values(code):
    values = [instruction.argval for instruction in dis.get_instructions(code)]
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            values.extend(code_values(constant))
    return values


def has_delayed_update_check(code):
    instructions = list(dis.get_instructions(code))
    for index in range(len(instructions) - 6):
        window = instructions[index:index + 7]
        if (
            window[0].opname == "LOAD_GLOBAL"
            and window[0].argval == "QTimer"
            and window[1].opname == "LOAD_METHOD"
            and window[1].argval == "singleShot"
            and window[2].opname == "LOAD_CONST"
            and window[2].argval == 10000
            and window[3].opname == "LOAD_FAST"
            and window[3].argval == "self"
            and window[4].opname == "LOAD_ATTR"
            and window[4].argval == "check_update"
        ):
            return True
    return any(
        has_delayed_update_check(constant)
        for constant in code.co_consts
        if isinstance(constant, types.CodeType)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--patched", type=Path, required=True)
    parser.add_argument("--installer", type=Path, required=True)
    args = parser.parse_args()
    original = module_payloads(args.original)
    patched = module_payloads(args.patched)
    target = "app.utils.pixel_lyrics_util"
    assert patched[target + "_orig"] == original[target], "Original lyrics fallback changed"
    for name, payload in original.items():
        if name not in {
            target,
            patch_temphub.WAKEUP_MODULE,
            patch_temphub.HOME_MODEL_MODULE,
        }:
            assert patched[name] == payload, "Unexpected module modification: " + name
    wakeup = marshal.loads(zlib.decompress(patched[patch_temphub.WAKEUP_MODULE]))
    wakeup_values = code_values(wakeup)
    assert patch_temphub.WAKEUP_SHARED_MEMORY_KEY not in wakeup_values
    assert patch_temphub.PATCHED_WAKEUP_SHARED_MEMORY_KEY in wakeup_values
    home_model = marshal.loads(zlib.decompress(patched[patch_temphub.HOME_MODEL_MODULE]))
    assert not has_delayed_update_check(home_model), "Automatic update check is still scheduled"
    payloads = sorted((ROOT / "payload").glob("*.cpython-39.pyc"))
    assert {path.name for path in payloads} == {"pixel_lyrics_util.cpython-39.pyc", "tempo_device_display.cpython-39.pyc"}, "Unexpected native display payload set"
    for path in payloads:
        name = path.name.removesuffix(".cpython-39.pyc")
        expected = path.read_bytes()
        assert zlib.decompress(patched["app.utils." + name]) == expected[16:], "Stale patch payload: " + name
    source_archive, target_archive = CArchiveReader(str(args.original)), CArchiveReader(str(args.patched))
    for name in source_archive.toc:
        if name not in ("PYZ.pyz", "PYZ-00.pyz", patch_temphub.MAIN_APP_ENTRY):
            assert source_archive.extract(name) == target_archive.extract(name), "Resource changed: " + name
    source_main = marshal.loads(source_archive.extract(patch_temphub.MAIN_APP_ENTRY))
    target_main = marshal.loads(target_archive.extract(patch_temphub.MAIN_APP_ENTRY))
    assert patch_temphub.MAIN_APP_SHARED_MEMORY_KEY in code_values(source_main)
    assert patch_temphub.MAIN_APP_SHARED_MEMORY_KEY not in code_values(target_main)
    assert patch_temphub.PATCHED_MAIN_APP_SHARED_MEMORY_KEY in code_values(target_main)
    installer = CArchiveReader(str(args.installer))
    entries = {name.replace("\\", "/"): name for name in installer.toc}
    for relative in ["ui/lyrics_settings_v2.py"] + ["payload/" + path.name for path in payloads]:
        assert installer.extract(entries[relative]) == (ROOT / relative).read_bytes(), "Stale installer file: " + relative
    print(f"Verified {len(original)} original modules, original resources, {len(payloads)} patch payloads and installer contents.")


if __name__ == "__main__":
    main()
