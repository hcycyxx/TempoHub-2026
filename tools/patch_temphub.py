"""Patch EDIFIER TempoHub's bundled NetEase lyric adapter.

The original PyInstaller PYZ module is retained under a separate import name,
and the replacement module is installed at the original import path. The
bootloader prefix and every non-PYZ CArchive payload are copied unchanged.
"""

from __future__ import annotations

import argparse
import dis
import marshal
import struct
import tempfile
import types
import zlib
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader
from PyInstaller.archive.writers import CArchiveWriter


PYZ_MAGIC = b"PYZ\0"
WRAPPER_MODULE = "app.utils.pixel_lyrics_util"
ORIGINAL_MODULE = "app.utils.pixel_lyrics_util_orig"
WIN_CERTIFICATE_REVISION_2 = 0x0200
WIN_CERT_TYPE_PKCS_SIGNED_DATA = 0x0002
WAKEUP_MODULE = "app.utils.window_helper"
WAKEUP_SHARED_MEMORY_KEY = "start_wakeup_state"
PATCHED_WAKEUP_SHARED_MEMORY_KEY = "tempohub_lyrics_bridge"
HOME_MODEL_MODULE = "app.frame.home.home_model"
MAIN_APP_ENTRY = "app"
MAIN_APP_SHARED_MEMORY_KEY = "edifier_pc_window"
PATCHED_MAIN_APP_SHARED_MEMORY_KEY = "tempohub_lyrics_window"


def read_pyz_bytes(data: bytes):
    if data[:4] != PYZ_MAGIC:
        raise ValueError("not a PyInstaller PYZ archive")
    toc_offset = struct.unpack("!i", data[8:12])[0]
    toc = marshal.loads(data[toc_offset:])
    return data, toc


def extract_embedded_pyz(exe: Path) -> bytes:
    reader = CArchiveReader(str(exe))
    for name in ("PYZ.pyz", "PYZ-00.pyz"):
        if name in reader.toc:
            return reader.extract(name)
    raise ValueError("embedded PyInstaller PYZ archive not found")


def write_pyz(
    path: Path,
    original: bytes,
    toc,
    replacement: bytes | None,
    extra_modules: dict[str, bytes] | None = None,
):
    entries = []
    payloads = []
    seen_target = False
    data_offset = 17
    overrides = dict(extra_modules or {})

    for name, (typecode, offset, length) in toc:
        raw = original[offset : offset + length]
        if replacement is not None and name == WRAPPER_MODULE:
            seen_target = True
            original_payload = raw
            entries.append((ORIGINAL_MODULE, (typecode, data_offset, len(original_payload))))
            payloads.append(original_payload)
            data_offset += len(original_payload)
            entries.append((name, (typecode, data_offset, len(replacement))))
            payloads.append(replacement)
            data_offset += len(replacement)
        elif name in overrides:
            payload = overrides.pop(name)
            entries.append((name, (typecode, data_offset, len(payload))))
            payloads.append(payload)
            data_offset += len(payload)
        else:
            entries.append((name, (typecode, data_offset, len(raw))))
            payloads.append(raw)
            data_offset += len(raw)

    for name, payload in overrides.items():
        entries.append((name, (0, data_offset, len(payload))))
        payloads.append(payload)
        data_offset += len(payload)

    if replacement is not None and not seen_target:
        raise ValueError(f"PYZ module not found: {WRAPPER_MODULE}")

    toc_data = marshal.dumps(entries)
    header = bytearray(17)
    header[:4] = PYZ_MAGIC
    header[4:8] = bytes.fromhex("610d0d0a")
    struct.pack_into("!i", header, 8, data_offset)

    with path.open("wb") as fp:
        fp.write(header)
        for payload in payloads:
            fp.write(payload)
        fp.write(toc_data)

    with path.open("rb") as fp:
        rebuilt = fp.read()
    rebuilt_offset = struct.unpack("!i", rebuilt[8:12])[0]
    rebuilt_toc = marshal.loads(rebuilt[rebuilt_offset:])
    names = {item[0] for item in rebuilt_toc}
    if WRAPPER_MODULE not in names or ORIGINAL_MODULE not in names:
        raise ValueError("rebuilt PYZ is missing wrapper/original module entries")
    return len(rebuilt_toc)


def _replace_code_constant(code, old, new):
    if not isinstance(code, types.CodeType):
        return code
    constants = tuple(
        _replace_code_constant(value, old, new) if isinstance(value, types.CodeType)
        else new if isinstance(value, str) and value == old
        else value
        for value in code.co_consts
    )
    return code.replace(co_consts=constants)


def isolate_wakeup_module(pyz_bytes: bytes, toc, module_name=WAKEUP_MODULE):
    """Give the patched copy its own shared-memory singleton key."""
    entries = dict(toc)
    if module_name not in entries:
        raise ValueError(f"PYZ module not found: {module_name}")
    _, offset, length = entries[module_name]
    source_code = marshal.loads(zlib.decompress(pyz_bytes[offset : offset + length]))
    isolated_code = _replace_code_constant(
        source_code,
        WAKEUP_SHARED_MEMORY_KEY,
        PATCHED_WAKEUP_SHARED_MEMORY_KEY,
    )
    return zlib.compress(marshal.dumps(isolated_code), 6)


def _disable_update_timer(code):
    if not isinstance(code, types.CodeType):
        return code
    instructions = list(dis.get_instructions(code))
    for index in range(len(instructions) - 6):
        window = instructions[index : index + 7]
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
            and window[5].opname in ("CALL_METHOD", "CALL_FUNCTION")
            and window[6].opname == "POP_TOP"
        ):
            start = window[0].offset
            end = window[-1].offset + 2
            if (end - start) % 2:
                raise ValueError("unexpected bytecode layout")
            bytecode = bytearray(code.co_code)
            bytecode[start:end] = b"\x09\x00" * ((end - start) // 2)
            code = code.replace(co_code=bytes(bytecode))
    constants = tuple(_disable_update_timer(value) for value in code.co_consts)
    return code.replace(co_consts=constants)


def disable_automatic_update(pyz_bytes: bytes, toc, module_name=HOME_MODEL_MODULE):
    """Remove the delayed app-update check scheduled by HomeModel."""
    entries = dict(toc)
    if module_name not in entries:
        raise ValueError(f"PYZ module not found: {module_name}")
    _, offset, length = entries[module_name]
    source_code = marshal.loads(zlib.decompress(pyz_bytes[offset : offset + length]))
    patched_code = _disable_update_timer(source_code)
    return zlib.compress(marshal.dumps(patched_code), 6)


def isolate_main_shared_memory(payload: bytes) -> bytes:
    """Replace the launcher's global QSharedMemory key."""
    source_code = marshal.loads(payload)
    isolated_code = _replace_code_constant(
        source_code,
        MAIN_APP_SHARED_MEMORY_KEY,
        PATCHED_MAIN_APP_SHARED_MEMORY_KEY,
    )
    return marshal.dumps(isolated_code)


def _clear_authenticode_directory(image: bytearray) -> None:
    """Mark the patched image as unsigned after dropping its signature."""
    if len(image) < 0x40 or image[:2] != b"MZ":
        return
    pe_offset = struct.unpack_from("<I", image, 0x3C)[0]
    if image[pe_offset : pe_offset + 4] != b"PE\0\0":
        raise ValueError("invalid PE header")
    optional_header = pe_offset + 24
    magic = struct.unpack_from("<H", image, optional_header)[0]
    directory_base = optional_header + (112 if magic == 0x20B else 96)
    security_directory = directory_base + 4 * 8
    if security_directory + 8 > len(image):
        raise ValueError("invalid PE data directory")
    struct.pack_into("<II", image, security_directory, 0, 0)


def patch_archive(
    original_exe: Path,
    patched_pyz: Path,
    output_exe: Path,
    isolate_script=True,
):
    reader = CArchiveReader(str(original_exe))
    start = reader._start_offset
    end = reader._end_offset
    source = original_exe.read_bytes()
    if end != len(source):
        overlay = source[end:]
        if len(overlay) < 8:
            raise ValueError("unexpected overlay after the PyInstaller archive")
        certificate_length, revision, certificate_type = struct.unpack_from(
            "<IHH", overlay
        )
        if (
            certificate_length != len(overlay)
            or revision != WIN_CERTIFICATE_REVISION_2
            or certificate_type != WIN_CERT_TYPE_PKCS_SIGNED_DATA
        ):
            raise ValueError("unexpected overlay after the PyInstaller archive")
        # Modifying the archive invalidates the Authenticode signature. Keep
        # the original image bytes but intentionally omit that signature
        # overlay instead of rejecting a newly signed official executable.

    raw_entries = []
    for name, entry in reader.toc.items():
        offset, compressed_length, data_length, compress, typecode = entry
        if name == "PYZ.pyz":
            payload = patched_pyz.read_bytes()
            raw_entries.append(
                (name, payload, 0, len(payload), "z")
            )
        elif isolate_script and name == MAIN_APP_ENTRY and typecode == "s":
            payload = isolate_main_shared_memory(reader.extract(name))
            raw_entries.append(
                (name, zlib.compress(payload, 9), 1, len(payload), typecode)
            )
        else:
            payload = source[start + offset : start + offset + compressed_length]
            raw_entries.append((name, payload, compress, data_length, typecode))

    archive_path = output_exe.with_suffix(output_exe.suffix + ".pkg")
    with archive_path.open("wb") as fp:
        toc_rows = []
        for name, payload, compress, data_length, typecode in raw_entries:
            offset = fp.tell()
            fp.write(payload)
            toc_rows.append(
                (offset, len(payload), data_length, compress, typecode, name)
            )
        for option in reader.options:
            toc_rows.append((0, 0, 0, 0, "o", option))

        toc_offset = fp.tell()
        toc_data = CArchiveWriter._serialize_toc(toc_rows)
        fp.write(toc_data)
        archive_length = toc_offset + len(toc_data) + CArchiveWriter._COOKIE_LENGTH
        cookie = struct.pack(
            CArchiveWriter._COOKIE_FORMAT,
            CArchiveWriter._COOKIE_MAGIC_PATTERN,
            archive_length,
            toc_offset,
            len(toc_data),
            309,
            b"python39.dll",
        )
        fp.write(cookie)

    image_prefix = bytearray(source[:start])
    if end != len(source):
        _clear_authenticode_directory(image_prefix)

    with output_exe.open("wb") as fp:
        fp.write(image_prefix)
        with archive_path.open("rb") as archive:
            while True:
                chunk = archive.read(1024 * 1024)
                if not chunk:
                    break
                fp.write(chunk)
    archive_path.unlink()

    verify = CArchiveReader(str(output_exe))
    if "PYZ.pyz" not in verify.toc:
        raise ValueError("patched executable has no PYZ entry")
    return output_exe.stat().st_size


def replace_existing_modules(
    original_exe: Path,
    output_exe: Path,
    modules: dict[str, Path],
) -> int:
    """Replace PYZ modules in an already patched executable."""
    pyz_bytes = extract_embedded_pyz(original_exe)
    original_pyz, toc = read_pyz_bytes(pyz_bytes)
    entries = dict(toc)
    replacements = {}
    for module_name, module_path in modules.items():
        if module_name not in entries:
            raise ValueError(f"PYZ module not found: {module_name}")
        replacements[module_name] = zlib.compress(
            module_path.read_bytes()[16:],
            6,
        )
    with tempfile.TemporaryDirectory(prefix="tempo-module-patch-") as temp_dir:
        temporary_pyz = Path(temp_dir) / "PYZ-patched.pyz"
        write_pyz(
            temporary_pyz,
            original_pyz,
            toc,
            None,
            replacements,
        )
        return patch_archive(
            original_exe,
            temporary_pyz,
            output_exe,
            isolate_script=False,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument(
        "--pyz",
        type=Path,
        help="optional extracted PYZ.pyz; read from --exe when omitted",
    )
    parser.add_argument("--replacement", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--patched-pyz", required=True, type=Path)
    parser.add_argument(
        "--extra-module",
        action="append",
        default=[],
        metavar="MODULE=PATH",
        help="add or replace an additional PYZ module",
    )
    args = parser.parse_args()

    extra_modules = {}
    for item in args.extra_module:
        if "=" not in item:
            parser.error("--extra-module must use MODULE=PATH")
        name, path = item.split("=", 1)
        extra_modules[name] = zlib.compress(Path(path).read_bytes()[16:], 6)
    pyz_bytes = args.pyz.read_bytes() if args.pyz else extract_embedded_pyz(args.exe)
    original_pyz, toc = read_pyz_bytes(pyz_bytes)
    replacement = zlib.compress(args.replacement.read_bytes()[16:], 6)
    count = write_pyz(
        args.patched_pyz,
        original_pyz,
        toc,
        replacement,
        extra_modules,
    )
    size = patch_archive(args.exe, args.patched_pyz, args.output)
    print(f"patched PYZ entries: {count}")
    print(f"patched executable: {args.output} ({size} bytes)")


if __name__ == "__main__":
    main()
