"""Build a self-contained Windows x64 release in an isolated Python environment."""
import argparse
import ast
import hashlib
from importlib import metadata
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = ROOT / "build" / "windows"
OUTPUT = ROOT / "dist"
BUNDLE = WORK / "Relay"
EXE = BUNDLE / "Relay.exe"
RUNTIME_PACKAGES = (
    "llama-cpp-python", "numpy", "diskcache", "Jinja2", "MarkupSafe", "typing_extensions",
    "markdown-it-py", "mdurl", "pypdf", "packaging", "pyinstaller",
)


def app_version():
    code = ast.parse((ROOT / "relay.py").read_text(encoding="utf-8"))
    version = next(node.value.value for node in code.body if isinstance(node, ast.Assign)
                   and getattr(node.targets[0], "id", None) == "APP_VERSION")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("APP_VERSION must have the form X.Y.Z")
    return version


def notices():
    # Collect the actual license texts from the distributions being frozen.
    parts = []
    def add(name, path):
        parts.append(name + "\n" + "=" * len(name) + "\n" + path.read_text(encoding="utf-8-sig", errors="replace"))

    base = Path(sys.base_prefix)
    add("CPython " + sys.version.split()[0], base / "LICENSE.txt")
    add("Tcl/Tk", base / "tcl" / "tk8.6" / "license.terms")
    add("llama.cpp and ggml", HERE / "llama.cpp-LICENSE.txt")
    for name in RUNTIME_PACKAGES:
        dist = metadata.distribution(name)
        files = [p for p in dist.files if ".dist-info" in p.parts[0]
                 and (p.name.lower().startswith(("license", "copying", "notice"))
                      or "licenses" in p.parts)]
        if not files:
            raise RuntimeError("Missing license for " + name)
        for file in files:
            add(f"{name} {dist.version} - {file.name}", Path(dist.locate_file(file)))
    target = WORK / "ThirdPartyNotices.txt"
    target.write_text("\n\n".join(parts), encoding="utf-8")
    return target


def freeze(version):
    # Only the entry point, static assets, licenses and packages from this
    # interpreter are inputs. No user model or profile directory is scanned.
    version_info = WORK / "version.txt"
    numbers = tuple(map(int, version.split("."))) + (0,)
    version_info.write_text(f"""VSVersionInfo(
        ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, fileType=1),
        kids=[StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Relay'),
            StringStruct('ProductName', 'Relay'),
            StringStruct('OriginalFilename', 'Relay.exe'),
            StringStruct('FileVersion', '{version}'),
            StringStruct('ProductVersion', '{version}')])]),
            VarFileInfo([VarStruct('Translation', [1033, 1200])])])""", encoding="utf-8")
    args = [sys.executable, "-I", "-B", "-m", "PyInstaller", "--noconfirm", "--clean",
            "--name", "Relay", "--onedir", "--windowed", "--noupx",
            "--distpath", WORK, "--workpath", WORK / "freeze", "--specpath", WORK,
            "--version-file", version_info, "--icon", ROOT / "assets/Relay.ico",
            "--collect-binaries", "llama_cpp"]
    for source, dest in [(ROOT / "assets/Relay.ico", "assets"), (ROOT / "docs/token-audit.md", "docs"),
                         (ROOT / "docs/journal.md", "docs"), (ROOT / "LICENSE", "."), (notices(), ".")]:
        args.extend(["--add-data", f"{source}{os.pathsep}{dest}"])
    # Do not collect DLLs from a developer's PATH (editors, GPU tools, etc.).
    system = Path(os.environ["SystemRoot"])
    env = {**os.environ, "PATH": os.pathsep.join(map(str, (
        Path(sys.executable).parent, sys.base_prefix, system / "System32", system)))}
    subprocess.run([*args, ROOT / "relay.py"], cwd=ROOT, env=env, check=True)
    check_origins(system)


def check_origins(system):
    # Setup handles system prerequisites. Never redistribute a copy from System32.
    trusted = [Path(p).resolve() for p in (ROOT, sys.base_prefix, sys.prefix)]
    collection = WORK / "freeze" / "Relay" / "COLLECT-00.toc"
    entries, = ast.literal_eval(collection.read_text(encoding="utf-8"))
    for target, origin, kind in entries:
        if (target.lower() in {"msvcp140.dll", "vcomp140.dll"} and
                Path(origin).resolve().parent == (system / "System32").resolve()):
            (BUNDLE / "_internal" / target).unlink()
            continue
        if kind in {"BINARY", "EXTENSION", "EXECUTABLE"}:
            if not any(Path(origin).resolve().is_relative_to(root) for root in trusted):
                raise RuntimeError(f"Unexpected binary outside the build environment: {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", type=Path, help="Inno Setup 7 ISCC.exe")
    parser.add_argument("--test-model", type=Path, help="Optional local GGUF to test. Never included in setup.")
    parser.add_argument("--test-vision", type=Path, help="Optional vision file for the test model. Never included in setup.")
    args = parser.parse_args()
    if args.test_vision and not args.test_model:
        parser.error("--test-vision needs --test-model.")
    if sys.platform != "win32" or sys.maxsize <= 2**32 or sys.prefix == sys.base_prefix:
        parser.error("Use a clean Windows x64 Python virtual environment.")
    compiler = args.iscc or shutil.which("ISCC.exe")
    if not compiler or not Path(compiler).is_file():
        parser.error("Pass --iscc with the path to Inno Setup 7's ISCC.exe.")
    version = app_version()
    WORK.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT, check=True)
    freeze(version)
    from smoke import check_bundle
    check_bundle(EXE, args.test_model, args.test_vision)
    subprocess.run([compiler, f"/DRelayVersion={version}", f"/DSourceDir={BUNDLE}",
                    f"/O{OUTPUT}", HERE / "Relay.iss"], check=True)
    setup = OUTPUT / f"Relay-Setup-{version}-x64.exe"
    with setup.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    setup.with_suffix(".exe.sha256").write_text(f"{digest}  {setup.name}\n", encoding="ascii")
    print(f"\n{setup}\nSHA-256  {digest}")


if __name__ == "__main__":
    main()
