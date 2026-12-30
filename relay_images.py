"""Images for Relay. Decode them in a worker, keep a clean copy and let a vision model read them."""
import base64
from contextlib import contextmanager
import ctypes as ct
import hashlib
import math
from pathlib import Path
import struct
import time
from typing import NamedTuple
import zlib

EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff")
MAX_BYTES = 32 * 1024**2
MAX_SOURCE_PIXELS = 64_000_000
MAX_SIDE = 30_000
KEPT_PIXELS = 1920 * 1080
PREVIEW = (320, 200)
# One token covers at least 28 x 28 pixels in the models Relay has been checked against.
CELL = 28
TOKEN_LIMIT = 1024
# Room beside the vision file when it stays on the graphics card: its working memory and the reply that follows.
GPU_ROOM = 512 * 1024**2
# Room beside it when it only visits, while the chat's own memory is set aside.
VISIT_ROOM = 256 * 1024**2
# Images already read are kept in ordinary memory up to this size, so rebuilding a chat does not read them again.
READINGS_KEPT = 256 * 1024**2


class Picture(NamedTuple):
    """A decoded image. `png` is Relay's own encoding and never the original file."""
    name: str
    width: int
    height: int
    png: bytes
    preview: bytes
    sha256: str

    @property
    def note(self):
        return f"[Image: {self.name}]"


def picture(name, width, height, png, preview):
    return Picture(name, width, height, png, preview, hashlib.sha256(png).hexdigest())


def fit(width, height, room_width, room_height):
    scale = min(1, room_width / width, room_height / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


# --- Relay's PNG files. One row filter per image, so numpy can undo it in a single step.

def encode_png(rgb):
    import numpy as np
    height, width = rgb.shape[:2]
    left, up = rgb.copy(), rgb.copy()
    left[:, 1:] -= rgb[:, :-1]
    up[1:] -= rgb[:-1]

    def pack(kind, rows):
        marks = np.full((height, 1), kind, "u1")
        return zlib.compress(np.hstack((marks, rows.reshape(height, -1))).tobytes(), 6)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    body = min(pack(1, left), pack(2, up), key=len)
    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", body) + chunk(b"IEND", b"")


def decode_png(data):
    """Read a PNG written by encode_png. Any other file is refused."""
    import numpy as np
    problem = ValueError("This saved image is damaged.")
    if data[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" or data[37:41] != b"IDAT":
        raise problem
    width, height, *kind = struct.unpack(">IIBBBBB", data[16:29])
    if kind != [8, 2, 0, 0, 0] or not 0 < width * height <= KEPT_PIXELS * 1.01:
        raise problem
    size = struct.unpack(">I", data[33:37])[0]
    row = width * 3 + 1
    try:
        raw = zlib.decompressobj().decompress(data[41:41 + size], height * row + 1)
    except zlib.error:
        raise problem from None
    if len(raw) != height * row:
        raise problem
    rows = np.frombuffer(raw, "u1").reshape(height, row)
    if not (rows[:, 0] == rows[0, 0]).all() or rows[0, 0] not in (1, 2):
        raise problem
    axis = 1 if rows[0, 0] == 1 else 0
    return np.cumsum(rows[:, 1:].reshape(height, width, 3), axis=axis, dtype="u1")


def shrink(rgb, width, height):
    """Average the pixels under each new one. Used for display only."""
    import numpy as np
    out = rgb
    for axis, size in ((0, height), (1, width)):
        count = out.shape[axis]
        pad = [(1, 0) if i == axis else (0, 0) for i in range(3)]
        total = np.pad(np.cumsum(out, axis=axis, dtype="f8"), pad)
        edges = np.linspace(0, count, size + 1)
        low = np.minimum(edges.astype(int), count - 1)
        part = (edges - low).reshape([-1 if i == axis else 1 for i in range(3)])
        start = total.take(low, axis)
        out = np.diff(start + part * (total.take(low + 1, axis) - start), axis=axis) * size / count
    return np.clip(np.rint(out), 0, 255).astype("u1")


def for_screen(png, room_width, room_height):
    """Return image data that Tk can show, no larger than the room available."""
    full = struct.unpack(">II", png[16:24])
    size = fit(*full, room_width, room_height)
    if size == full:
        return png
    return b"P6 %d %d 255\n" % size + shrink(decode_png(png), *size).tobytes()


# --- Windows' own decoder. This runs in a short-lived worker, away from chats and the model.

class Decoder:
    def __enter__(self):
        class Startup(ct.Structure):
            _fields_ = [("version", ct.c_uint32), ("callback", ct.c_void_p),
                        ("no_thread", ct.c_int), ("no_codecs", ct.c_int)]
        self.lib = ct.WinDLL("gdiplus")
        self.token = ct.c_size_t()
        self.call("GdiplusStartup", ct.byref(self.token), ct.byref(Startup(1)), None)
        return self

    def __exit__(self, *error):
        self.lib.GdiplusShutdown(self.token)

    def call(self, name, *args):
        if getattr(self.lib, name)(*args):
            raise ValueError("Could not read this image.")

    def open(self, path):
        image = ct.c_void_p()
        self.call("GdipCreateBitmapFromFile", ct.c_wchar_p(str(path)), ct.byref(image))
        return image

    def bitmap(self, handle):
        image = ct.c_void_p()
        self.call("GdipCreateBitmapFromHBITMAP", ct.c_void_p(handle), None, ct.byref(image))
        return image

    def clipboard(self):
        user = ct.WinDLL("user32")
        user.GetClipboardData.restype = ct.c_void_p
        for _ in range(20):
            if user.OpenClipboard(None):
                break
            time.sleep(.05)
        else:
            raise ValueError("The clipboard is busy. Try again.")
        try:
            handle = user.GetClipboardData(2)
            if not handle:
                raise ValueError("The clipboard has no image.")
            return self.bitmap(handle)
        finally:
            user.CloseClipboard()

    def size(self, image):
        width, height = ct.c_uint(), ct.c_uint()
        self.call("GdipGetImageWidth", image, ct.byref(width))
        self.call("GdipGetImageHeight", image, ct.byref(height))
        return width.value, height.value

    def upright(self, image):
        """Phones store photos sideways with a note about which way is up."""
        size = ct.c_uint()
        if self.lib.GdipGetPropertyItemSize(image, 0x0112, ct.byref(size)) or not 24 < size.value < 200:
            return
        item = ct.create_string_buffer(size.value)
        if self.lib.GdipGetPropertyItem(image, 0x0112, size, item):
            return
        # The value follows a header of two integers, a short and a pointer.
        turn = {2: 4, 3: 2, 4: 6, 5: 5, 6: 1, 7: 7, 8: 3}.get(struct.unpack_from("<H", item, 24)[0])
        if turn:
            self.call("GdipImageRotateFlip", image, turn)

    def draw(self, image, width, height):
        """Redraw on white at the new size. Only pixels survive: no metadata, palette or transparency."""
        import numpy as np
        source_width, source_height = self.size(image)
        stride = (width * 3 + 3) // 4 * 4
        pixels = (ct.c_ubyte * (stride * height))()
        canvas, graphics, edges = ct.c_void_p(), ct.c_void_p(), ct.c_void_p()
        self.call("GdipCreateBitmapFromScan0", width, height, stride, 0x21808, pixels, ct.byref(canvas))
        try:
            self.call("GdipGetImageGraphicsContext", canvas, ct.byref(graphics))
            self.call("GdipGraphicsClear", graphics, ct.c_uint32(0xFFFFFFFF))
            self.call("GdipSetInterpolationMode", graphics, 7)
            self.call("GdipSetPixelOffsetMode", graphics, 4)
            self.call("GdipCreateImageAttributes", ct.byref(edges))
            self.call("GdipSetImageAttributesWrapMode", edges, 3, ct.c_uint32(0), 0)
            self.call("GdipDrawImageRectRectI", graphics, image, 0, 0, width, height,
                      0, 0, source_width, source_height, 2, edges, None, None)
        finally:
            if edges:
                self.lib.GdipDisposeImageAttributes(edges)
            if graphics:
                self.lib.GdipDeleteGraphics(graphics)
            self.lib.GdipDisposeImage(canvas)
        rows = np.frombuffer(pixels, "u1").reshape(height, stride)
        return rows[:, :width * 3].reshape(height, width, 3)[:, :, ::-1].copy()


def extract(path=None):
    """Decode one file, or the clipboard, into JSON for the main process."""
    if path is not None and Path(path).stat().st_size > MAX_BYTES:
        raise ValueError("The image exceeds 32 MiB.")
    with Decoder() as gdi:
        image = gdi.open(path) if path is not None else gdi.clipboard()
        try:
            width, height = gdi.size(image)
            if not width or not height or width * height > MAX_SOURCE_PIXELS or max(width, height) > MAX_SIDE:
                raise ValueError("Choose an image with at most 64 megapixels.")
            gdi.upright(image)
            width, height = gdi.size(image)
            scale = min(1, math.sqrt(KEPT_PIXELS / (width * height)))
            kept = max(1, int(width * scale)), max(1, int(height * scale))
            png = encode_png(gdi.draw(image, *kept))
            preview = encode_png(gdi.draw(image, *fit(*kept, *PREVIEW)))
        finally:
            gdi.lib.GdipDisposeImage(image)
    return {"name": Path(path).name if path is not None else "Pasted image.png",
            "width": kept[0], "height": kept[1],
            "png": base64.b64encode(png).decode(), "preview": base64.b64encode(preview).decode()}


def unpack(data):
    return picture(data["name"], data["width"], data["height"],
                   base64.b64decode(data["png"]), base64.b64decode(data["preview"]))


def clipboard_has_image():
    try:
        user = ct.WinDLL("user32")
        return bool(user.IsClipboardFormatAvailable(2) or user.IsClipboardFormatAvailable(8))
    except (AttributeError, OSError):
        return False


# --- The vision file. llama.cpp's mtmd library turns an image into tokens for the text model.

class Part(NamedTuple):
    """A run of a prompt. Text has token IDs. An image has -1 for each token and a native chunk."""
    ids: list
    positions: int
    chunk: object = None
    key: str = ""
    owner: object = None


class Prompt(list):
    """Token IDs in order, with -1 for each image token. `parts` says how to evaluate them."""
    def __init__(self, parts):
        super().__init__(token for part in parts for token in part.ids)
        self.parts = parts

    @property
    def layout(self):
        """One entry per position in the model's memory. Some models give an image fewer positions than tokens."""
        out = []
        for part in self.parts:
            out.extend([part.key] * part.positions if part.key else part.ids)
        return out

    def reusable(self, held):
        """Count the positions already in memory. The last one is always read again, to start the reply."""
        keep = 0
        for old, new in zip(held, self.layout[:-1]):
            if old != new:
                break
            keep += 1
        at = 0
        for part in self.parts:
            if part.key and at < keep < at + part.positions:
                return at  # An image is reused whole or not at all.
            at += part.positions
        return keep


def estimate(item, limit=TOKEN_LIMIT):
    """Reserve space for an image before its vision file is loaded."""
    count = min(limit, math.ceil(item.width / CELL) * math.ceil(item.height / CELL)) + 4
    return [Part([-1] * count, count)]


def graphics_card():
    """Return the card the runtime uses and its free memory in bytes."""
    import llama_cpp
    if not llama_cpp.llama_supports_gpu_offload():
        return None, 0
    folder = Path(llama_cpp.__file__).parent / "lib"
    try:
        find = ct.CDLL(str(folder / "ggml.dll")).ggml_backend_dev_by_type
        memory = ct.CDLL(str(folder / "ggml-base.dll")).ggml_backend_dev_memory
    except (AttributeError, OSError):
        return None, 0
    find.restype, find.argtypes = ct.c_void_p, [ct.c_int]
    memory.restype, memory.argtypes = None, [ct.c_void_p, ct.POINTER(ct.c_size_t), ct.POINTER(ct.c_size_t)]
    device = find(1) or find(2)
    free, total = ct.c_size_t(), ct.c_size_t()
    if device:
        memory(device, ct.byref(free), ct.byref(total))
    return device, free.value


_silence = None


def _library(verbose):
    global _silence
    import llama_cpp
    import llama_cpp.mtmd_cpp as mt
    if not verbose:
        _silence = _silence or llama_cpp.llama_log_callback(lambda level, text, data: None)
        mt.mtmd_log_set(_silence, None)
        mt.mtmd_helper_log_set(_silence, None)
    return mt


class _Prepared:
    """One image cut into chunks. The library's memory is freed when nothing uses it."""
    def __init__(self, vision, item):
        mt = self.mt = vision.mt
        rgb = decode_png(item.png)
        pixels = (ct.c_uint8 * rgb.size).from_buffer_copy(rgb.tobytes())
        bitmap = mt.mtmd_bitmap_init(item.width, item.height, pixels)
        self.chunks = mt.mtmd_input_chunks_init()
        mark = mt.mtmd_default_marker()
        try:
            code = mt.mtmd_tokenize(vision.ctx, self.chunks,
                                    ct.byref(mt.mtmd_input_text(mark, len(mark), False, True)),
                                    (mt.mtmd_bitmap_p_ctypes * 1)(bitmap), 1)
        finally:
            mt.mtmd_bitmap_free(bitmap)
        if code:
            raise ValueError(f"The vision file could not prepare {item.name}.")
        self.parts = []
        for i in range(mt.mtmd_input_chunks_size(self.chunks)):
            chunk = mt.mtmd_input_chunks_get(self.chunks, i)
            count = mt.mtmd_input_chunk_get_n_tokens(chunk)
            if mt.mtmd_input_chunk_get_type(chunk) == 0:
                size = ct.c_size_t()
                tokens = mt.mtmd_input_chunk_get_tokens_text(chunk, ct.byref(size))
                self.parts.append(Part([int(tokens[n]) for n in range(size.value)], size.value))
            else:
                self.parts.append(Part([-1] * count, mt.mtmd_input_chunk_get_n_pos(chunk), chunk,
                                       f"{item.sha256}:{i}", self))

    def __del__(self):
        if getattr(self, "chunks", None):
            self.mt.mtmd_input_chunks_free(self.chunks)
            self.chunks = None


class Vision:
    def __init__(self, model, path, limit=TOKEN_LIMIT, gpu=None, verbose=False):
        mt = self.mt = _library(verbose)
        device, free = graphics_card()
        # A full card would spill into shared memory and slow the text model too.
        self.size = Path(path).stat().st_size
        self.gpu = bool(device and free >= self.size + GPU_ROOM) if gpu is None else gpu
        self.model, self.path, self.limit, self.verbose = model, path, limit, verbose
        self.width = mt.llama_cpp.llama_model_n_embd_inp(model)
        self.read_on = "GPU" if self.gpu else "CPU"
        self.prepared, self.readings = {}, {}
        self.ctx = None
        while not self.ctx:
            params = mt.mtmd_context_params_default()
            params.use_gpu, params.print_timings, params.n_threads = self.gpu, False, 6
            params.image_max_tokens = limit
            if self.gpu:
                params.device = device
            self.ctx = mt.mtmd_init_from_file(str(path).encode(), model, params)
            if not self.ctx:
                if gpu or not self.gpu:
                    raise ValueError("The vision file does not match this model.")
                self.gpu = False

    def parts(self, item):
        if item.sha256 not in self.prepared:
            while len(self.prepared) >= 8:
                self.prepared.pop(next(iter(self.prepared)))
            self.prepared[item.sha256] = _Prepared(self, item)
        return self.prepared[item.sha256].parts

    def fits(self):
        """Is there room on the graphics card for the vision file to visit? None means there is no card."""
        device, free = graphics_card()
        return free >= self.size + VISIT_ROOM if device else None

    @contextmanager
    def reader(self):
        """Yield the quickest copy of the vision file: this one, or a short-lived one on the graphics card."""
        visitor = None
        if not self.gpu and self.fits():
            try:
                visitor = Vision(self.model, self.path, self.limit, gpu=True, verbose=self.verbose)
            except ValueError:
                pass
        try:
            yield visitor or self
        finally:
            if visitor:
                visitor.close()

    def unread(self, prompt, keep):
        """Images in the prompt that neither the chat's memory nor `readings` holds."""
        found, at = {}, 0
        for part in prompt.parts:
            at += part.positions
            if part.chunk and at > keep and part.key not in self.readings:
                found[part.key] = part
        return list(found.values())

    def encode(self, part):
        """Read one image. Returns the numbers that stand for it in the text model."""
        if self.mt.mtmd_encode_chunk(self.ctx, part.chunk):
            raise RuntimeError("The vision file could not read this image.")
        reading = (ct.c_float * (self.width * len(part.ids)))()
        ct.memmove(reading, self.mt.mtmd_get_output_embd(self.ctx), ct.sizeof(reading))
        return reading

    def keep(self, part, reading, prompt):
        """Remember a reading. Drop the oldest ones that this prompt does not use."""
        self.readings[part.key] = reading
        used = {p.key for p in prompt.parts}
        for key in [k for k in self.readings if k not in used]:
            if sum(map(ct.sizeof, self.readings.values())) <= READINGS_KEPT:
                break
            del self.readings[key]

    def place(self, llama, part, position, batch):
        """Give an image that was read to the text model. Returns the next free position."""
        after = ct.c_int32()
        if self.mt.mtmd_helper_decode_image_chunk(self.ctx, llama, part.chunk, self.readings[part.key], position, 0,
                                                  batch, ct.byref(after), self.mt.mtmd_helper_post_decode_callback(), None):
            raise RuntimeError("The model could not take this image. Start a new chat or raise Context in Models.")
        return after.value

    def close(self):
        self.prepared.clear()
        self.readings.clear()
        if self.ctx:
            self.mt.mtmd_free(self.ctx)
            self.ctx = None


def inspect_vision(path, model_path):
    """Check a vision file against its text model on the CPU. Runs in a worker."""
    import llama_cpp
    from llama_cpp._internals import LlamaModel
    params = llama_cpp.llama_model_default_params()
    params.n_gpu_layers = 0
    model = LlamaModel(path_model=str(model_path), params=params, verbose=False)
    try:
        vision = Vision(model.model, path, gpu=False)
        try:
            if not vision.mt.mtmd_support_vision(vision.ctx):
                raise ValueError("This file does not add image support.")
            import numpy as np
            sample = encode_png(np.full((64, 64, 3), 200, "u1"))
            tokens = sum(len(p.ids) for p in vision.parts(picture("sample", 64, 64, sample, sample)))
            return {"tokens": tokens}
        finally:
            vision.close()
    finally:
        model.close()
