# Relay for Windows

## Verify a download

Download the Windows x64 installer and its matching `.exe.sha256` file from the same [Relay release](https://github.com/JakeLoz/Relay/releases). In PowerShell, open the download folder and replace the example version with the one you downloaded.

```powershell
$file = "Relay-Setup-0.1.1-x64.exe"
$expected = ((Get-Content -LiteralPath "$file.sha256" -Raw) -split '\s+')[0]
if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) {
    throw "The installer and checksum do not match. Stop here."
}
```

The checksum detects a mismatch with the release asset. It cannot authenticate the publisher. The installer is unsigned, so Windows may report an unknown publisher. If you cannot verify the source, stop and review the [source instructions](../README.md#run-from-source).

## What setup changes

- **Before copying files**, setup shows the destination, shortcuts, prerequisite checks, app data location and the full path to the log. The Windows x64 build needs a graphics driver with Vulkan support. Setup checks for the Vulkan loader, which alone cannot establish GPU compatibility.
- **Prerequisites** include Microsoft Visual C++ x64. If required DLLs are missing, setup asks before downloading the redistributable directly from Microsoft. It checks the pinned SHA-256 digest before opening the Microsoft installer. That separate installer may ask for administrator approval. Declining leaves the prerequisite uninstalled. You can also install the [runtime from Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) separately and retry. Relay setup never installs GPU drivers.
- **During installation**, the progress bar and scrolling list show actual files copied into `%LOCALAPPDATA%\Programs\Relay` by default. The bundle includes Relay.exe, a private Python runtime, Tk, llama.cpp with Vulkan, PDF and Markdown support, help, and licenses. No global Python, PATH changes, services, scheduled tasks or model downloads are needed.
- **At completion**, setup creates a Start menu entry, the selected shortcuts and an uninstall entry for the current Windows user. Use the final checkboxes to launch Relay or read the detailed log. Setup logs are written to the Windows temporary folder. If setup fails, look for the latest `Setup Log*` file in `%TEMP%`. Check for private paths before sharing a log.
- **On first launch**, choose a trusted GGUF file or open **Download**, choose a tested model or paste a Hugging Face link, and review the size and license before downloading. Choose **Use in chat** to select a model and **Set default** to keep it selected for future chats.

## Update Relay

1. Select **Updates** or press **Ctrl+U**. **Check now** looks up the [latest stable release](https://github.com/JakeLoz/Relay/releases/latest). The manager shows your version, the result and the time of the last successful check in this session.
2. Read the release notes and check the download size. Choose **Later** to keep working or **Download** to request the checksum and installer. The manager shows the current stage, percentage and MiB transferred. **Cancel** stops the request and discards the partial file once any network read finishes.
3. After the download, Relay compares the file size and SHA-256 with the release data and checksum. A mismatch blocks installation. Review the digest in the manager. Choosing **Later** keeps the verified download available until you close Relay.
4. Finish any active reply and save or copy drafts in other chats. Choose **Open setup**. Relay asks for confirmation and rechecks the file before opening the interactive Windows installer. If the file changed or setup fails to open, Relay stays open. A successful handoff closes Relay. The installer shows file activity and offers a log. Leave **Launch Relay** selected to reopen the app at the end.

**Automatically check GitHub when Relay starts** is off by default. Enabling it saves your choice in the local settings database. It checks once per app launch. The sidebar reports progress or an available update without opening a dialog. Turn the checkbox off to stop future startup checks. No scheduled task or separate updater service runs.

Checks send an HTTPS request to GitHub for public release information. The version comparison is local. GitHub receives ordinary request information such as your IP address. Chats, models, credentials and settings are excluded. GitHub release files may be served by GitHub's download hosts. Setup runs from a fresh Windows temporary folder, where a launched installer may remain until temporary files are cleared.

If you run Relay from source, opening setup installs the Windows edition separately and leaves the checkout unchanged. Use **Releases** to open GitHub in your browser for manual downloads.

## Remove Relay

Use **Settings → Apps → Installed apps → Relay → Uninstall** to remove the program and its shortcuts. Setup keeps downloaded models and chat history under `%LOCALAPPDATA%\Relay`. Imported files stay in their original locations. The shared Visual C++ runtime stays installed. To back up chats, close Relay and copy `history.sqlite3` from the data folder to a private location. Keep the data folder separate from the program folder.

## Build the installer

Use a clean Windows x64 environment with Python 3.13 including Tcl/Tk, pip, and [Inno Setup 7](https://jrsoftware.org/isinfo.php). The first build used CPython 3.13.18 and Inno Setup 7.1.1. Run in the repo root. Use the full path to your compiler and a trusted local GGUF for the optional generation test.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r installer\requirements-build.txt
.\.venv\Scripts\python.exe -B installer\build.py --iscc "C:\Tools\Inno Setup 7\ISCC.exe" --test-model "D:\Models\example.gguf"
```

Every package is locked by version and SHA-256 hash, including indirect ones, so pip stops if a download differs. To update one, change its version and hashes together. The hashes are listed with each file on PyPI. numpy has separate lines for Python 3.11 and 3.13 because its current releases need Python 3.12 or later.

Omit `--test-model` to run without weights. Add `--test-vision` with the model's vision file to check image replies too. The build runs unit tests, bundles Relay with PyInstaller, checks binary origins, runs the frozen executable against temporary test data, then compiles [Relay.iss](../installer/Relay.iss). The model test exercises the packaged GGUF reader, inference and token accounting. The GGUF stays outside the build. License notices are collected from the build environment and the [llama.cpp revision used by the pinned wheel](https://github.com/ggml-org/llama.cpp/blob/a956a852c9c8bc1fb07206364838ddef299178c0/LICENSE).

## Release checklist

1. Set `APP_VERSION` in `relay.py` to a new three-part version and run the full build with a model. Review the changes and the dependency versions.
2. Test an install and an upgrade on a Windows test account. Check the file list, setup log, Start menu shortcut, model selection, a reply and uninstall. Check the missing-prerequisite case on a clean system. To retest an installed copy without opening the personal database, run `.\.venv\Scripts\python.exe installer\smoke.py "$env:LOCALAPPDATA\Programs\Relay\Relay.exe" --test-model "D:\Models\example.gguf"`.
3. Create the latest stable GitHub release for the matching source commit. Use a three-part tag such as `v0.1.0`. Attach `Relay-Setup-0.1.0-x64.exe` and `Relay-Setup-0.1.0-x64.exe.sha256` from `dist`, substituting the new version in both names. Keep the generated filenames intact. Drafts and prereleases are excluded from in-app checks. If signing the installer, regenerate the checksum after signing. Keep build directories, logs, databases and weights private.
4. Once the release is public, update the versioned download links in the README and on the Relay project page. Check that the links download the same installer and that its SHA-256 matches the published checksum.
