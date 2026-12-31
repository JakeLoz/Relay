"""Offline tests for a frozen or installed copy of Relay on Windows."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile


def check_bundle(exe, model=None, vision=None):
    exe = Path(exe).resolve(strict=True)
    base = exe.parent / "_internal"
    for name in ("assets/Relay.ico", "docs/token-audit.md", "docs/journal.md", "ThirdPartyNotices.txt",
                 "LICENSE", "llama_cpp/lib/llama.dll", "llama_cpp/lib/ggml-vulkan.dll", "llama_cpp/lib/mtmd.dll"):
        if not (base / name).is_file():
            raise RuntimeError("Missing file in package: " + name)
    for path in exe.parent.rglob("*"):
        if path.suffix.lower() in {".gguf", ".sqlite", ".sqlite3", ".db", ".env", ".key", ".pem", ".pfx"}:
            raise RuntimeError("Unexpected user file or model in package: " + path.name)
    with tempfile.TemporaryDirectory(prefix="Relay smoke ") as folder:
        work = Path(folder)
        # Remove developer Python paths. Only the Windows runtime and bundled files should be needed.
        env = {**os.environ, "LOCALAPPDATA": folder, "APPDATA": folder,
               "PATH": str(Path(os.environ["SystemRoot"]) / "System32")}
        for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "TCL_LIBRARY", "TK_LIBRARY"):
            env.pop(key, None)

        def run(*args, timeout=60):
            result = subprocess.run([exe, *args], cwd=work, env=env, stdin=subprocess.DEVNULL,
                                    capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                                    timeout=timeout)
            if result.returncode:
                raise RuntimeError(f"{args[0]} ended with {result.returncode}: {result.stderr[-1200:]!r}")
            return result.stdout

        text = work / "sample attachment.txt"
        text.write_text("Relay \u2713", encoding="utf-8")
        assert json.loads(run("--extract", text)) == {"text": "Relay \u2713", "name": text.name}
        pdf = work / "sample.pdf"
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        writer.write(str(pdf))
        assert "No selectable text" in json.loads(run("--extract", pdf))["error"]
        # A 2 x 2 bitmap: a header, then two padded rows of blue, green and red bytes.
        bitmap = work / "sample.bmp"
        bitmap.write_bytes(b"BM" + struct.pack("<IHHIIiiHHIIiiII", 70, 0, 0, 54, 40, 2, 2, 1, 24, 0, 16, 0, 0, 0, 0)
                           + bytes([255, 0, 0, 0, 255, 0, 0, 0]) * 2)
        image = json.loads(run("--extract", bitmap))
        assert (image["name"], image["width"], image["height"]) == (bitmap.name, 2, 2)
        print("PASS packaged text, PDF and image workers", flush=True)
        args = [model.resolve(strict=True)] if model else []
        if vision:
            # Left half red, right half blue.
            picture = work / "colors.bmp"
            row = bytes([0, 0, 255]) * 160 + bytes([255, 0, 0]) * 160
            picture.write_bytes(b"BM" + struct.pack("<IHHIIiiHHIIiiII", 54 + len(row) * 240, 0, 0, 54, 40, 320, 240, 1, 24,
                                                    0, len(row) * 240, 0, 0, 0, 0) + row * 240)
            args += [vision.resolve(strict=True), picture]
        output = run("--test", *args, timeout=240 if args else 90)
        checks = [b"PASS resume", b"PASS opt-in update manager"]
        if model:
            checks.append(b"PASS packaged local generation")
        if vision:
            checks.append(b"PASS packaged image reply")
        if not all(marker in output for marker in checks):
            raise RuntimeError("The packaged Relay test did not finish")
        if (work / "Relay" / "history.sqlite3").exists():
            raise RuntimeError("UI test accessed a persistent chat database")
        print("PASS packaged UI" + (" and real GGUF inspection and generation" if model else "")
              + (", with an image" if vision else ""), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--test-model", type=Path)
    parser.add_argument("--test-vision", type=Path, help="The model's vision file. Needs --test-model.")
    options = parser.parse_args()
    if options.test_vision and not options.test_model:
        parser.error("--test-vision needs --test-model.")
    check_bundle(options.exe, options.test_model, options.test_vision)
