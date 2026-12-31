# <img src="assets/relay.svg" width="34" alt=""> Relay

Relay is a Windows desktop app for running open-weight GGUF models on your PC. Pick a model, switch mid-conversation, or compare two models on the same prompt. Vision models can also read images you attach.

**[Download Relay v0.2.0 for Windows x64](https://github.com/JakeLoz/Relay/releases/download/v0.2.0/Relay-Setup-0.2.0-x64.exe)** · [SHA-256 checksum](https://github.com/JakeLoz/Relay/releases/download/v0.2.0/Relay-Setup-0.2.0-x64.exe.sha256) · [Latest release](https://github.com/JakeLoz/Relay/releases/latest)

Relay uses Python and Tkinter for the interface and llama.cpp for inference. Chat, summaries, journal recall and benchmarks all run locally.

In [Running local LLMs in Relay](https://jakelozano.dev/blog/local-llm-selector/), I walk through the model picker and share my benchmark results for Qwen3.5 4B and Qwen3-VL 8B.

![Relay’s start screen lists three local vision-ready models (Gemma 4 E4B, Qwen3-VL 8B Instruct, and Qwen3.5 4B) with file sizes, context windows, and reply limits. Qwen3.5 4B is selected as default.](docs/screenshots/model-picker.webp)

## Install on Windows

Relay targets Windows 10 and 11 x64 with a Vulkan-capable GPU and driver. The installer includes Python and the inference runtime.

1. Download the installer and matching `.sha256` file above. Relay v0.2.0 is unsigned, so Windows may show an unknown publisher. [Verify the checksum](docs/windows-installer.md#verify-a-download) before opening the installer.
2. Open setup. Review the install folder, shortcuts and system checks before selecting **Install**. The desktop shortcut is optional. If a required Visual C++ library is missing, setup asks before downloading Microsoft's verified x64 installer.
3. Follow the live file list. Choose **Open the full setup log in Notepad** on the last page to inspect the details. Logs can contain personal Windows paths.
4. Launch Relay from the Start menu. Select **Import GGUF** for a file you already have, or **Download** to pick a tested model or paste a Hugging Face link. Model downloads are separate and can take several gigabytes.

See the [installer guide](docs/windows-installer.md) for updates, uninstall behavior and build instructions.

### Update Relay

Open **Updates** in the sidebar or press **Ctrl+U** and choose **Check now**. Automatic checks are off by default. You can opt into a single check each time Relay starts.

When a newer stable version is available, review the notes and installer size. Choose **Download** to see progress and the SHA-256 result. **Open setup** asks you to confirm before Relay closes. The regular Windows setup wizard shows the installation steps and offers a detailed log.

## Run from source

These instructions use 64-bit Python 3.11 for Windows with Tcl/Tk and pip. Open PowerShell in the folder containing `relay.py`. Check that `python --version` points to Python 3.11.

### Windows x64 with Vulkan

With a Vulkan-capable GPU and driver, use the [upstream Windows wheel](https://github.com/abetlen/llama-cpp-python/releases/tag/v0.3.37-vulkan). Its SHA-256 digest is pinned in `requirements-vulkan.txt`. The other packages are locked by version and hash in `requirements-base.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-vulkan.txt
.\.venv\Scripts\python.exe -I -B relay.py
```

On later launches, run just the last command.

### CPU or custom build

For a CPU build, install CMake and Visual Studio Build Tools with **Desktop development with C++**. In a Developer PowerShell, use a fresh environment and install from `requirements.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -I -B relay.py
```

Relay uses the pinned llama-cpp-python version for model inspection and token accounting. It requests GPU offload when the runtime supports it. GPU and VRAM readings require NVIDIA's NVML library and cover the whole adapter.

## Try a local model

On first launch, Relay opens an empty model library. The screenshots show an example setup with three models.

1. Select **Import GGUF** on the opening screen. Choose a trusted single-file text model with a supported embedded chat template. Relay reads the model in place, so keep the file at that path.
2. You can also use **Download**. Choose **View files** on a model tested with Relay, or paste a public Hugging Face link. Select a GGUF file to see the total download size and estimated GPU memory at a 4,096-token context. Both estimates update when you toggle **Include image support**. Review the model page and license, then select **Download selected**. Relay checks compatibility before asking for confirmation and verifies the published size and SHA-256 digest of each downloaded file.

   "Tested" means that exact file answered text and image questions correctly in Relay. It does not mean the model is always right. Models labelled as uncensored, abliterated or similar are marked **Altered**, because they can also give unsafe advice. Relay can only recognize the ones that say so.

![Relay’s Download tab lists four tested vision models (Qwen3.5 4B, Qwen3-VL 8B, Gemma 4 E4B, and Qwen3.5 9B) with download sizes including image support and GPU memory fit estimates.](docs/screenshots/download-models.webp)

3. In **My models**, choose a model and adjust **Context** and **Max reply**. The bar shows how many tokens remain for input as you type. A 4,096-token context with a 1,024-token reply limit leaves 3,072 tokens for instructions, history and the new message. Reduce the context if you run out of memory. If your graphics card has room for more, Relay shows higher limits here. **Use these** fills them in.
4. Choose **Set default** if you want to start future chats with this model. **Use in chat** saves your limits and switches to the model. **Save limits** keeps the current chat on its existing model.

If a reply stops at the limit, or you stop it, choose **Continue** under it. The new text joins the same message. When the graphics card has room, **Raise limits** also appears. It raises this model's context and reply limits, up to a 16,384-token context. Long chats then take longer to read before each reply. On NVIDIA cards, Relay also counts the memory other apps are using.

If you close Relay during a reply, it saves the text that has arrived.

On the start screen, click a model row to select it, then type in the prompt box. Open **Models** with **Ctrl+M** and press **Ctrl+F** to search your library by name or architecture. To pick up where you left off, choose **Resume last chat** (**Ctrl+R**) or open **History** (**Ctrl+H**).

![Context settings for Qwen3.5 4B in My models show 4,096 tokens split into 3,072 for input and 1,024 for the reply, with a live VRAM estimate and vision file controls.](docs/screenshots/context-settings.webp)

## Ask about an image

Image support needs two files: the model and the vision file published with it, usually named `mmproj`. Every model listed under **Tested with Relay** can read images.

1. In **Models → Download**, list the files for a vision model and keep **Include image support** checked. The progress bar covers both files. If you cancel during the second file, the text model stays in **My models**. To add image support later, select that model and choose **Add vision file**. Relay checks that the two files match.
2. Select **Attach**, or copy a screenshot and press **Ctrl+V** in the prompt box. PNG, JPEG, BMP, GIF and TIFF files work, up to 32 MiB each. An animated GIF uses its first frame. You can attach up to four files to a message.
3. Send your question. Images stay in the chat, so you can ask follow-ups without attaching them again.

An image can use up to 1,024 input tokens, or a third of the model's input budget if that's less. Fine print may be lost, so crop to the part that matters.

The vision file needs its own graphics memory. If other apps are using too much of it, Relay sets the chat's working memory aside, reads the image on the GPU and rebuilds the chat. That adds a few seconds. If there still isn't room, Relay reads the image on the CPU and says so, which can take most of a minute for a large image. Closing other apps that use the GPU can help.

## Switch models mid-chat

Choose a different model at the top of the chat before sending your next message. In this example, Qwen3.5 4B sorted four numbers. I switched to Qwen3-VL 8B and asked it to reverse the list without repeating the numbers.

![Qwen3.5 4B returns 4, 8, 17, 29. Qwen3-VL 8B uses the previous exchange to return 29, 17, 8, 4.](docs/screenshots/switch-models.webp)

## Compare results

Open **Compare** (**Ctrl+K**) to bring your current draft into the comparison window. Edit the prompt and select two models, then choose **Compare answers** to run them one at a time. **Benchmark speed** uses a fixed counting prompt and caps each reply at 64 tokens or the model's lower reply limit. Neither run includes your chat history.

![One benchmark run with 64 output tokens per model shows 77.8 tokens per second for Qwen3.5 4B and 54.6 for Qwen3-VL 8B.](docs/screenshots/benchmark.webp)

**Usage** shows the token counts and timing for saved chats. The [token audit guide](docs/token-audit.md) explains how to check an export. The [journal guide](docs/journal.md) shows how to search older conversations by date and ask questions about selected exchanges.

## Data and network access

| Feature | Where the data goes |
| --- | --- |
| Local chat | The model runs on your PC. Relay stores history, settings, extracted attachment text, attached images and token IDs in `%LOCALAPPDATA%\Relay\history.sqlite3`. It saves a resized copy of each image without the original's metadata, such as location. This database has no app-level encryption. Deleting a chat overwrites its text and images in the file. Exports, backups and copied branches keep theirs. |
| Installation and updates | Setup asks before fetching a missing Visual C++ runtime from Microsoft. Update checks read the public GitHub release metadata. Relay downloads the checksum and installer only when you request them. No chat or model data is included. |
| Downloads | Listing and downloading models contacts Hugging Face and its file hosts. Downloaded models go in `%LOCALAPPDATA%\Relay\models`. Relay checks a model's SHA-256 before its first load and again when the file changes. It keeps the results in `file-checks.json` in the Relay folder. |
| Exports | You choose the destination. Treat journal excerpts, token IDs and logs as private. Keep them outside the source folder. |

On upgrade, previous conversations stay in History. If the original model is unavailable, Relay selects the local default for the next reply. Relay leaves any credentials saved by older versions in Windows Credential Manager untouched.

## Tests

Run these commands from the project folder after setup. Both checks work offline without a model file.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -I -B relay.py --test
```

The first command checks the model library, history, journal, upgrades, token accounting, update verification, image handling, continued replies and recovery from failures. The image tests build a tiny random model, so they check the steps and not the quality of an answer. The second checks the Windows interface at four window sizes, model selection, comparison setup, chat recovery and draft restoration using an in-memory database.

## License

Relay is licensed under the [MIT License](LICENSE).
