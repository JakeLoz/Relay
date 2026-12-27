# <img src="assets/relay.svg" width="34" alt=""> Relay

Relay is a Windows desktop app for trying open-weight language models. Switch models in the middle of a chat or compare two models on the same prompt.

The app uses Python and Tkinter for the interface and llama.cpp for local inference. You can run local models without a provider account.

In [Running local LLMs in Relay](https://jakelozano.dev/blog/local-llm-selector/), I walk through the model picker and share my benchmark results for Qwen3.5 4B and Qwen3-VL 8B.

![Relay’s model picker open in a new chat with three local models and Qwen3.5 4B selected.](docs/screenshots/model-picker.webp)

## Setup

These instructions use 64-bit Python 3.11 for Windows with Tcl/Tk and pip. Open PowerShell in the folder containing `relay.py`. Check that `python --version` points to Python 3.11.

### Windows x64 with Vulkan

With a Vulkan-capable GPU and driver, use the [upstream Windows wheel](https://github.com/abetlen/llama-cpp-python/releases/tag/v0.3.37-vulkan). Its SHA-256 digest is pinned in `requirements-vulkan.txt`.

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

Relay starts with an empty library. The screenshots show an example setup with three local models.

1. Open **Models → My models → Import GGUF**. Choose a trusted single-file text model with a supported embedded chat template. Relay reads the model in place, so keep the file at that path.
2. Alternatively, use **Models → Download** to list files from a public Hugging Face repository. Check the model card, license and size before downloading. Relay checks the file against the published size and SHA-256 digest.
3. Choose a context size and reply limit. For example, a 4,096-token context with a 1,024-token reply limit leaves 3,072 tokens for instructions, history and the new message. Reduce the context if you run out of memory.
4. Select **Use in chat**. Choose **Set default** to start future chats with the same model.

![Context settings for Qwen3.5 4B show 4,096 tokens split into 3,072 for input and 1,024 for the reply.](docs/screenshots/context-settings.webp)

## Switch models mid-chat

Choose a different model at the top of the chat before sending your next message. In this example, Qwen3.5 4B sorted four numbers. I switched to Qwen3-VL 8B and asked it to reverse the list without repeating the numbers.

![Qwen3.5 4B returns 4, 8, 17, 29. Qwen3-VL 8B uses the previous exchange to return 29, 17, 8, 4.](docs/screenshots/switch-models.webp)

## Compare results

In **Models → Compare & benchmark**, choose **Compare answers** to run your prompt on two local models, one at a time. **Benchmark speed** uses a fixed counting prompt and caps each reply at 64 tokens or the model's lower reply limit. Neither run includes your chat history.

![One benchmark run with 64 output tokens per model shows 90.1 tokens per second for Qwen3.5 4B and 60.9 for Qwen3-VL 8B.](docs/screenshots/benchmark.webp)

**Usage** shows the token counts and timing for saved chats. The [token audit guide](docs/token-audit.md) explains how to check an export. The [journal guide](docs/journal.md) shows how to search older conversations by date and ask questions about selected exchanges.

## Data and network access

| Feature | Where the data goes |
| --- | --- |
| Local chat | The model runs on your PC. Relay stores history, settings, extracted attachment text and token IDs in `%LOCALAPPDATA%\Relay\history.sqlite3`. This database has no app-level encryption. |
| Downloads | Listing and downloading models contacts Hugging Face and its file hosts. Downloaded models go in `%LOCALAPPDATA%\Relay\models`. |
| Optional providers | **Providers** supports OpenAI, Claude and Grok API keys through Windows Credential Manager. Testing a key contacts that provider. Before sending a cloud message, review the destination and text, including any history, instructions, journal excerpts or attachments. Provider charges may apply. |
| Exports | You choose the destination. Treat journal excerpts, token IDs and logs as private. Keep them outside the source folder. |

## Tests

Run these commands from the project folder after setup. Neither check requires a model file or API key.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -I -B relay.py --test
```

The first command runs offline checks for the model library, history, journal, cloud request preparation and token accounting. The second runs the Windows interface at four window sizes with an in-memory database and an empty test credential store.

## License

Relay is licensed under the [MIT License](LICENSE).
