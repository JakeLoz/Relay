"""Offline checks for images. The model and vision file here are tiny, random and built by the tests."""

import ctypes as ct
import hashlib
import io
import json
from pathlib import Path
import queue
import struct
import tempfile
import threading
import time
import unittest
from unittest import mock

import numpy as np

import relay
import relay_images as images


def gradient(width, height, shade=0):
    x, y = np.meshgrid(np.arange(width), np.arange(height))
    return np.stack((x * 3 + shade, y * 5, x + y), axis=2).astype("u1")


def sample(width=60, height=40, name="chart.png", shade=0):
    png = images.encode_png(gradient(width, height, shade))
    return images.picture(name, width, height, png, png)


def bmp(rgb):
    height, width = rgb.shape[:2]
    rows = np.zeros((height, (width * 3 + 3) // 4 * 4), "u1")
    rows[:, :width * 3] = rgb[::-1, :, ::-1].reshape(height, -1)
    head = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, rows.size, 0, 0, 0, 0)
    return b"BM" + struct.pack("<IHHI", 54 + rows.size, 0, 0, 54) + head + rows.tobytes()


def gguf(path, meta, tensors=()):
    """Write a GGUF file. Metadata types follow the Python values."""
    def text(value):
        data = value.encode()
        return struct.pack("<Q", len(data)) + data

    def value(item):
        if isinstance(item, bool):
            return 7, struct.pack("<?", item)
        if isinstance(item, np.uint16):
            return 2, struct.pack("<H", item)
        if isinstance(item, int):
            return 4, struct.pack("<I", item)
        if isinstance(item, float):
            return 6, struct.pack("<f", item)
        if isinstance(item, str):
            return 8, text(item)
        if isinstance(item, np.ndarray):
            return 9, struct.pack("<IQ", 5, len(item)) + item.astype("<i4").tobytes()
        packed = [value(x) for x in item]
        return 9, struct.pack("<IQ", packed[0][0], len(item)) + b"".join(x[1] for x in packed)

    head, body = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(meta)), b""
    for key, item in meta.items():
        kind, data = value(item)
        head += text(key) + struct.pack("<I", kind) + data
    random = np.random.default_rng(3)
    for name, *dims in tensors:
        head += text(name) + struct.pack(f"<I{len(dims)}QIQ", len(dims), *dims, 0, len(body))
        data = (random.standard_normal(int(np.prod(dims))) * .3).astype("<f4").tobytes()
        body += data + bytes(-len(data) % 32)
    path.write_bytes(head + bytes(-len(head) % 32) + (body or bytes(64)))


def tiny_model(path, width=8, parts=None):
    names = ["<unk>", "<bos>", "<eos>", "<start_of_turn>", "<end_of_turn>"]
    names += [f"<0x{n:02X}>" for n in range(256)]
    gguf(path, {
        "general.architecture": "llama", "llama.context_length": 2048, "llama.embedding_length": width,
        "llama.block_count": 1, "llama.feed_forward_length": 16, "llama.attention.head_count": 1,
        "llama.attention.layer_norm_rms_epsilon": 1e-5, "tokenizer.ggml.model": "llama",
        "tokenizer.ggml.tokens": names, "tokenizer.ggml.scores": [0.0] * len(names),
        "tokenizer.ggml.token_type": np.array([2] + [3] * 4 + [6] * 256),
        "tokenizer.ggml.unknown_token_id": 0, "tokenizer.ggml.bos_token_id": 1, "tokenizer.ggml.eos_token_id": 2,
        "tokenizer.chat_template": "{{ '<start_of_turn>' }}{{ '<end_of_turn>' }}",
        **({} if parts is None else {"split.no": np.uint16(0), "split.count": np.uint16(parts)}),
    }, [("token_embd.weight", width, len(names)), ("output_norm.weight", width), ("output.weight", width, len(names)),
        *((f"blk.0.attn_{n}.weight", width, width) for n in ("q", "k", "v", "output")),
        ("blk.0.attn_norm.weight", width), ("blk.0.ffn_norm.weight", width),
        ("blk.0.ffn_gate.weight", width, 16), ("blk.0.ffn_up.weight", width, 16), ("blk.0.ffn_down.weight", 16, width)])


def tiny_vision(path, width=8):
    """A LLaVA layout: every image becomes four tokens."""
    pairs = lambda name, a, b: [(name + ".weight", a, b), (name + ".bias", b)]
    norm = lambda name: [(name + ".weight", 32), (name + ".bias", 32)]
    gguf(path, {
        "general.architecture": "clip", "general.type": "mmproj", "clip.has_vision_encoder": True,
        "clip.projector_type": "mlp", "clip.use_gelu": True, "clip.vision.image_size": 28,
        "clip.vision.patch_size": 14, "clip.vision.embedding_length": 32, "clip.vision.feed_forward_length": 64,
        "clip.vision.projection_dim": width, "clip.vision.block_count": 1, "clip.vision.attention.head_count": 2,
        "clip.vision.attention.layer_norm_epsilon": 1e-5,
        "clip.vision.image_mean": [.5] * 3, "clip.vision.image_std": [.5] * 3,
    }, [("v.class_embd", 32), ("v.patch_embd.weight", 14, 14, 3, 32), ("v.position_embd.weight", 32, 5),
        *norm("v.pre_ln"), *norm("v.blk.0.ln1"), *norm("v.blk.0.ln2"),
        *(t for n in ("q", "k", "v", "out") for t in pairs(f"v.blk.0.attn_{n}", 32, 32)),
        *pairs("v.blk.0.ffn_up", 32, 64), *pairs("v.blk.0.ffn_down", 64, 32),
        *pairs("mm.0", 32, width), *pairs("mm.2", width, width)])


class DecodeTests(unittest.TestCase):
    def folder(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Path(folder.name)

    def test_saved_copy_keeps_every_pixel(self):
        for shape in ((1, 1), (3, 200), (57, 33)):
            rgb = np.random.default_rng(1).integers(0, 256, (*shape, 3), "u1")
            self.assertTrue((images.decode_png(images.encode_png(rgb)) == rgb).all())

    def test_only_relays_own_files_are_read_back(self):
        good = images.encode_png(gradient(20, 10))
        huge = good[:16] + struct.pack(">II", 60000, 60000) + good[24:]
        grey = good[:25] + b"\0" + good[26:]
        for bad in (b"", b"\x89PNG", good[:70], huge, grey, good[:50] + bytes(20) + good[70:]):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                images.decode_png(bad)

    def test_file_is_decoded_in_a_worker(self):
        folder, rgb = self.folder(), gradient(61, 40)
        (folder / "chart.bmp").write_bytes(bmp(rgb))
        (folder / "broken.png").write_bytes(b"not an image")
        results = queue.Queue()
        relay.extract_in_worker([folder / "chart.bmp", folder / "broken.png"], results)
        files, errors = results.get_nowait()
        self.assertEqual([(f.name, f.width, f.height) for f in files], [("chart.bmp", 61, 40)])
        self.assertTrue((images.decode_png(files[0].png) == rgb).all())
        self.assertEqual(errors, ["broken.png — Could not read this image."])

    def test_large_images_are_resized_and_oversized_ones_refused(self):
        folder = self.folder()
        (folder / "wide.bmp").write_bytes(bmp(gradient(4000, 1500)))
        item = images.unpack(images.extract(folder / "wide.bmp"))
        self.assertLessEqual(item.width * item.height, images.KEPT_PIXELS)
        self.assertAlmostEqual(item.width / item.height, 4000 / 1500, places=2)
        with mock.patch.object(images, "MAX_SOURCE_PIXELS", 1000), self.assertRaisesRegex(ValueError, "megapixels"):
            images.extract(folder / "wide.bmp")
        with mock.patch.object(images, "MAX_BYTES", 1000), self.assertRaisesRegex(ValueError, "32 MiB"):
            images.extract(folder / "wide.bmp")

    def test_copied_bitmap_is_read(self):
        # Goes straight to the bitmap, so the tests never touch the real clipboard.
        rgb = gradient(16, 9)
        gdi32 = ct.WinDLL("gdi32")
        gdi32.CreateBitmap.restype = ct.c_void_p
        pixels = np.dstack((rgb[:, :, ::-1], np.zeros((9, 16), "u1"))).tobytes()
        handle = gdi32.CreateBitmap(16, 9, 1, 32, pixels)
        self.addCleanup(gdi32.DeleteObject, ct.c_void_p(handle))
        with images.Decoder() as gdi:
            image = gdi.bitmap(handle)
            self.assertEqual(gdi.size(image), (16, 9))
            self.assertTrue((gdi.draw(image, 16, 9) == rgb).all())
            gdi.lib.GdipDisposeImage(image)

    def test_display_size_never_grows(self):
        item = sample(60, 40)
        self.assertIs(images.for_screen(item.png, 100, 100), item.png)
        self.assertTrue(images.for_screen(item.png, 30, 100).startswith(b"P6 30 20 255\n"))
        flat = np.full((90, 70, 3), 123, "u1")
        self.assertTrue((images.shrink(flat, 31, 17) == 123).all())


class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "history.sqlite3"
        self.history = relay.History(self.path)

    def tearDown(self):
        self.history.db.close()

    def answered(self, chat=None, turns=(), question="What is this?", files=()):
        chat, turn = self.history.start(chat, list(turns), "Sample", question, files=files)
        turn.update(answer="A chart", state="complete")
        self.history.save(turn)
        return chat, turn

    def test_images_are_stored_beside_the_message(self):
        note = {"name": "notes.txt", "text": "Totals"}
        chat, turn = self.answered(files=[sample(), note, sample(name="second.png", shade=9)])
        saved = self.history.load(chat["id"])[0]
        self.assertEqual(saved["pictures"], turn["pictures"])
        self.assertEqual([p.name for p in saved["pictures"]], ["chart.png", "second.png"])
        self.assertEqual(saved["details"]["files"], [note])
        self.assertEqual(relay.conversation([saved])[0], [("What is this?", "A chart", saved["pictures"])])

    def test_branch_keeps_images_and_deleting_a_chat_erases_them(self):
        item = sample(200, 150)
        chat, turn = self.answered(files=[item])
        branch, _ = self.history.start(chat, [turn], "Sample", "Again", branch="Edited", files=[item])
        self.assertEqual([len(t["pictures"]) for t in self.history.load(branch["id"])], [1, 1])
        self.assertIn(item.png[100:140], self.path.read_bytes())
        for cid in (chat["id"], branch["id"]):
            self.history.delete(cid)
        self.assertEqual(self.history.db.execute("SELECT count(*) FROM turn_images").fetchone()[0], 0)
        self.assertNotIn(item.png[100:140], self.path.read_bytes())

    def test_older_relay_can_still_open_the_library(self):
        library = relay.ModelLibrary(self.history.db)
        spec = relay.ModelSpec("Sample", "a.gguf", "a" * 64, "sample", 8192, 4096, vision="v.gguf", vision_sha256="b" * 64)
        item = library.add(spec)
        self.assertEqual((library.models[item.name].vision, library.models[item.name].vision_sha256), ("v.gguf", "b" * 64))
        config = json.loads(self.history.db.execute("SELECT config FROM local_models").fetchone()[0])
        self.assertFalse([key for key in config if "vision" in key])
        library.save(library.models[item.name].limits(2048, 512))
        self.assertEqual(library.models[item.name].vision, "v.gguf")
        library.set_vision(library.models[item.name]._replace(vision="", vision_sha256=""))
        self.assertEqual(library.models[item.name].vision, "")


class PromptTests(unittest.TestCase):
    def test_an_image_is_reused_whole_or_not_at_all(self):
        part = images.Part([-1] * 6, 3, "chunk", "sun:0")
        prompt = images.Prompt([images.Part([1, 2], 2), part, images.Part([7, 8, 9], 3)])
        self.assertEqual(list(prompt), [1, 2, -1, -1, -1, -1, -1, -1, 7, 8, 9])
        self.assertEqual(prompt.layout, [1, 2, "sun:0", "sun:0", "sun:0", 7, 8, 9])
        for held, keep in (([], 0), ([1, 5], 1), ([1, 2, "moon:0"], 2), ([1, 2, "sun:0", "sun:0"], 2),
                           ([1, 2, "sun:0", "sun:0", "sun:0", 7, 4], 6), (prompt.layout, 7), (prompt.layout + [3], 7)):
            with self.subTest(held=held):
                self.assertEqual(prompt.reusable(held), keep)

    def test_estimate_respects_the_limit(self):
        self.assertEqual(len(images.estimate(sample(56, 28))[0].ids), 6)
        self.assertEqual(len(images.estimate(sample(1920, 1080), 700)[0].ids), 704)

    def test_usage_check_counts_images(self):
        usage = dict(prompt_tokens=4, fresh_prompt=4, cached_prompt=0, output_tokens=1, total_tokens=5, eog_tokens=0,
                     prompt_eval_ms=1.0, decode_eval_ms=1.0, image_ms=2.5, image_tokens=2, compute_ms=4.5)
        turn = dict(usage=usage, ids=dict(prompt=[1, -1, -1, 2], output=[3], eog=[]))
        self.assertEqual(relay.verify(turn), "pass")
        for change in (dict(image_tokens=1), dict(image_ms=0)):
            self.assertEqual(relay.verify(dict(turn, usage=usage | change)), "review")


class EarlyCheckTests(unittest.TestCase):
    """Judge a published file from its first part. The runtime is real and the server is not."""
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name)
        tiny_model(cls.path / "text.gguf")
        tiny_vision(cls.path / "mmproj.gguf")
        cls.model = (cls.path / "text.gguf").read_bytes()

    def check(self, data, **entry):
        self.served = io.BytesIO(data)
        entry = dict(repo="a/b", revision="c" * 40, name="M.gguf", sha256="d" * 64, size=len(data), altered=False) | entry
        with mock.patch.object(relay, "hub_open", lambda url: self.served), \
                mock.patch.object(relay, "DATA_DIR", self.path):
            return relay.check_remote(entry, lambda message: None, threading.Event())

    def test_verdict_matches_the_whole_file(self):
        self.assertEqual(self.check(self.model), ("", False))
        header = relay.Header(io.BytesIO(self.model), threading.Event())
        self.assertEqual(header.formats, {0})
        start = self.path / "start.gguf"
        relay.write_stand_in(start, header.settings, header.formats)
        self.assertEqual(relay.inspect_gguf(start), relay.inspect_gguf(self.path / "text.gguf"))

    def test_only_the_start_is_read(self):
        source = io.BytesIO(self.model + bytes(8 * 1024**2))
        relay.Header(source, threading.Event())
        self.assertLessEqual(source.tell(), 512 * 1024)

    def test_models_the_runtime_cannot_run(self):
        self.assertEqual(self.check(self.model.replace(b"llama", b"novel")), (relay.NEWER_RUNTIME, False))
        self.assertIn("vision file", self.check((self.path / "mmproj.gguf").read_bytes())[0])
        self.assertIn("chat template", self.check(self.model.replace(b"tokenizer.chat_template", b"tokenizer.some_template"))[0])
        # Format 31 was withdrawn and 99 does not exist. The first weight's format follows its two dimensions.
        at = self.model.index(b"token_embd.weight") + len(b"token_embd.weight") + 4 + 16
        for kind in (31, 99):
            changed = self.model[:at] + struct.pack("<I", kind) + self.model[at + 4:]
            self.assertEqual(self.check(changed)[0], relay.OTHER_FORMAT)

    def test_rejoined_files_are_accepted_and_parts_are_not(self):
        for parts in (0, 1, 2):
            path = self.path / f"parts-{parts}.gguf"
            tiny_model(path, parts=parts)
            with self.subTest(parts=parts):
                self.assertEqual(self.check(path.read_bytes())[0] == "", parts < 2)

    def test_damaged_files_are_refused(self):
        for data in (b"", b"<html>", self.model[:900]):
            with self.subTest(size=len(data)):
                self.assertTrue(self.check(data)[0])
        # Impossible lengths are not followed. The check after the download still refuses the file.
        self.assertEqual(self.check(self.model[:60] + b"\xff" * 900), ("", False))

    def test_label_inside_the_file_is_found(self):
        name = lambda text: struct.pack("<Q", 12) + b"general.name" + struct.pack("<IQ", 8, len(text)) + text
        settings = struct.unpack_from("<Q", self.model, 16)[0]
        named = self.model[:16] + struct.pack("<Q", settings + 1) + name(b"Tiny Uncensored") + self.model[24:]
        self.assertEqual(self.check(named), ("", True))
        self.assertEqual(self.check(self.model, altered=True), ("", True))

    def test_cancel_and_known_files(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            relay.Header(io.BytesIO(self.model), cancel)
        (self.path / "models").mkdir()
        (self.path / "models" / ("e" * 64 + ".gguf")).write_bytes(b"")
        for digest in ("e" * 64, relay.TESTED[0].sha256):
            self.assertEqual(self.check(b"not read", sha256=digest), ("", False))
            self.assertEqual(self.served.tell(), 0)

    def test_design_named_on_the_page(self):
        relay.runtime_knows.cache_clear()
        self.addCleanup(relay.runtime_knows.cache_clear)
        for design, problem in (("llama", ""), ("novel", relay.NEWER_RUNTIME), (None, "")):
            page = dict(sha="c" * 40, gguf=dict(architecture=design), siblings=[
                dict(rfilename="M-Q4_K_M.gguf", lfs=dict(sha256="d" * 64, size=9))])
            with self.subTest(design=design), \
                    mock.patch.object(relay, "hub_open", lambda url: io.BytesIO(json.dumps(page).encode())):
                self.assertEqual(relay.hub_files("a/b")[0]["problem"], problem)


class EngineTests(unittest.TestCase):
    """Run Relay's real loading, prompt and reply code on the CPU."""
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.path = Path(cls.folder.name)
        tiny_model(cls.path / "text.gguf")
        tiny_vision(cls.path / "mmproj-tiny.gguf")
        tiny_vision(cls.path / "mmproj-wrong.gguf", width=16)
        digest = lambda name: hashlib.sha256((cls.path / name).read_bytes()).hexdigest()
        cls.spec = relay.ModelSpec("Tiny", str(cls.path / "text.gguf"), digest("text.gguf"), "llama", 2048, 64, 1024, 8,
                                   str(cls.path / "mmproj-tiny.gguf"), digest("mmproj-tiny.gguf"))
        cpu = mock.patch("llama_cpp.llama_supports_gpu_offload", return_value=False)
        cpu.start()
        cls.addClassCleanup(cpu.stop)
        cls.engine = relay.Engine()
        cls.addClassCleanup(lambda: (cls.engine.jobs.put(None), cls.engine.thread.join(30)))

    def ask(self, question, pictures=(), turns=(), chat=1, spec=None, stop=False, partial=""):
        spec = spec or self.spec
        prior, memory = relay.conversation(turns)
        memory = dict(memory, files=[], pictures=pictures, has_pictures=any(t["pictures"] for t in turns),
                      partial=partial)
        self.engine.stop.clear()
        self.engine.jobs.put((spec, chat, prior, question, time.perf_counter(), memory))
        answer, details, room = "", {}, None
        while True:
            event, data = self.engine.output.get(timeout=60)
            room = data if event == "room" else room
            if event == "text":
                answer += data
            elif event == "details":
                details.update(data)
            elif event == "phase" and stop and data.startswith("Reading image"):
                self.engine.stop.set()
            elif event == "finish":
                state, error, usage, ids = data
                return dict(room=room, question=question, answer=answer or "Reply", state="complete" if not error else state,
                            ended=state, error=error, usage=usage, ids=ids, pictures=pictures,
                            # Random bytes can stop mid-character. The runtime then adds a token or two.
                            details=details | {"run": spec.snapshot() | {"reply_limit": spec.reply + 8}})

    def test_image_is_read_once_and_reused(self):
        first = self.ask("Look", (sample(),))
        self.assertEqual(first["error"], "")
        self.assertEqual((first["usage"]["image_tokens"], first["usage"]["cached_prompt"]), (4, 0))
        self.assertGreater(first["usage"]["image_ms"], 0)
        self.assertEqual(relay.verify(first), "pass")
        after = self.ask("More", turns=[first])
        self.assertEqual((after["usage"]["image_tokens"], after["usage"]["image_ms"]), (4, 0))
        self.assertGreater(after["usage"]["cached_prompt"], 4)
        self.assertEqual(relay.verify(after), "pass")
        other = self.ask("Look", (sample(shade=70),))
        self.assertGreater(other["usage"]["image_ms"], 0)
        text = self.ask("Words only", chat=2)
        self.assertNotIn("image_tokens", text["usage"])
        self.assertEqual(relay.verify(text), "pass")

    def test_a_rejoined_file_can_be_imported_and_answers(self):
        path = self.path / "rejoined.gguf"
        tiny_model(path, parts=0)
        spec = relay.inspect_local(path, lambda message: None, threading.Event()).limits(2048, 64)
        turn = self.ask("Hello", chat=9, spec=spec)
        self.assertEqual(turn["error"], "")
        self.assertEqual(relay.verify(turn), "pass")

    def test_a_reply_continues_from_its_own_text(self):
        for pictures in ((), (sample(shade=9),)):
            with self.subTest(pictures=len(pictures)):
                first = self.ask("Hello", pictures, chat=20)
                more = self.ask("Hello", pictures, chat=20, partial="Once upon a time")
                self.assertEqual((more["error"], relay.verify(more)), ("", "pass"))
                # Everything up to the start of the reply is the same, and comes from memory.
                start = first["ids"]["prompt"]
                self.assertEqual(more["ids"]["prompt"][:len(start)], start)
                self.assertGreater(more["usage"]["prompt_tokens"], len(start))
                self.assertGreaterEqual(more["usage"]["cached_prompt"], len(start) - 1)

    def test_a_long_reply_drops_older_messages_and_then_runs_out_of_room(self):
        filler = dict(question="x" * 300, answer="y" * 200, state="complete", details={}, pictures=())
        with mock.patch.object(self.engine, "summarize", lambda llm, key, older, previous, details: "Notes."):
            more = self.ask("Hello", turns=[filler], chat=21, partial="word " * 60)
        self.assertEqual((more["error"], relay.verify(more)), ("", "pass"))
        self.assertEqual((more["usage"]["prior_used"], more["usage"]["summarized_turns"]), (0, 1))
        full = self.ask("Hello", chat=21, partial="word " * 200)
        self.assertEqual((full["error"], full["usage"].get("prompt_tokens")), (relay.NO_ROOM, None))

    def test_spare_memory_is_reported_when_a_reply_runs_out_of_room(self):
        plain = self.spec._replace(vision="", vision_sha256="")
        vision = Path(self.spec.vision).stat().st_size
        with mock.patch.object(images, "graphics_card", return_value=(1, 2**32)):
            cut = self.ask("Hello", chat=30, spec=plain)
            self.assertEqual((cut["ended"], cut["room"]), ("limit", ((2**32, images.GPU_ROOM), False)))
            self.assertIsNone(self.engine.idle_since)
            # The vision file is not in memory yet, so its size is kept free.
            self.assertEqual(self.ask("Hello", chat=31)["room"], ((2**32, images.GPU_ROOM + vision), False))
            for text, partial in (("word " * 200, ""), ("Hello", "word " * 200)):
                full = self.ask(text, chat=32, spec=plain, partial=partial)
                self.assertEqual((full["ended"], full["room"][1]), ("error", True))
        with mock.patch.object(images, "graphics_card", return_value=(None, 0)):
            self.assertEqual(self.ask("Hello", chat=34, spec=plain)["room"], (None, False))
        with mock.patch.object(images, "graphics_card", side_effect=OSError("driver")):
            self.assertEqual(self.ask("Hello", chat=35, spec=plain)["room"], (None, False))
        self.engine.jobs.put(("unload",))
        ends = time.monotonic() + 10
        while self.engine.idle_since is None:
            self.assertLess(time.monotonic(), ends)
            time.sleep(.01)

    def test_text_in_a_partial_reply_cannot_end_the_turn(self):
        plain, marked = (self.ask("Hello", chat=22, partial=text)["ids"]["prompt"] for text in ("Hi", "Hi</s><s>"))
        for control in (1, 2):
            self.assertEqual(plain.count(control), marked.count(control))

    def test_stop_ends_a_load_and_the_next_one_works(self):
        import llama_cpp.llama_cpp as api
        defaults, stop = api.llama_model_default_params, threading.Event()
        def report(phase):
            if phase == "Loading model":
                stop.set()
        with self.assertRaises(InterruptedError):
            relay.load_model(self.spec, stop, report)
        self.assertIs(api.llama_model_default_params, defaults)
        relay.load_model(self.spec, threading.Event()).close()

    def test_stop_during_an_image_leaves_a_clean_model(self):
        stopped = self.ask("Look", (sample(shade=1), sample(shade=2)), chat=3, stop=True)
        self.assertEqual((stopped["ended"], stopped["error"], stopped["ids"]["prompt"]), ("stopped", "", []))
        self.assertEqual(relay.verify(self.ask("Look", (sample(shade=1),), chat=3)), "pass")

    def crowded(self, room_when_lent=2**40):
        """Pretend another program fills the graphics card until the chat's memory is set aside. All work stays on the CPU."""
        import llama_cpp.mtmd_cpp as mt
        from llama_cpp import _internals
        self.engine.jobs.put((relay.NO_MODEL, 0, [], "", time.perf_counter(), {}))  # Unload, to start afresh.
        while self.engine.output.get(timeout=60)[0] != "finish":
            pass
        seen = dict(open=0, opened=0, visits=[])
        real_init, real_close, load = _internals.LlamaContext.__init__, _internals.LlamaContext.close, mt.mtmd_init_from_file
        def init(ctx, **options):
            if seen.get("broken"):
                seen["broken"] = False
                ctx.ctx, ctx._exit_stack = None, _internals.ExitStack()
                raise ValueError("Failed to create llama_context")
            real_init(ctx, **options)
            seen["open"] += 1
            seen["opened"] += 1
        def close(ctx):
            seen["open"] -= bool(getattr(ctx, "ctx", None))
            real_close(ctx)
        def load_on_cpu(path, model, params):
            seen["visits"].append(params.use_gpu)
            params.use_gpu, params.device = False, None
            return load(path, model, params)
        for patch in (mock.patch.object(_internals.LlamaContext, "__init__", init),
                      mock.patch.object(_internals.LlamaContext, "close", close),
                      mock.patch.object(mt, "mtmd_init_from_file", load_on_cpu),
                      mock.patch.object(images, "graphics_card", lambda: (1, 0 if seen["open"] else room_when_lent))):
            patch.start()
            self.addCleanup(patch.stop)
        return seen

    def test_busy_graphics_card_borrows_the_chat_memory(self):
        seen = self.crowded()
        first = self.ask("Look", (sample(),), chat=11)
        self.assertEqual((first["error"], first["usage"]["image_device"], relay.verify(first)), ("", "GPU", "pass"))
        self.assertEqual((seen["visits"], seen["opened"], seen["open"]), ([False, True], 2, 1))
        after = self.ask("More", turns=[first], chat=11)
        self.assertGreater(after["usage"]["cached_prompt"], 4)
        self.assertEqual((after["usage"]["image_ms"], seen["opened"]), (0, 2))
        # A second image makes room again. The first one is placed from memory and not read twice.
        both = self.ask("Now this", (sample(shade=90),), turns=[first, after], chat=11)
        self.assertEqual((both["usage"]["image_tokens"], both["usage"]["cached_prompt"], relay.verify(both)), (8, 0, "pass"))
        self.assertEqual((seen["visits"], seen["opened"]), ([False, True, True], 3))
        # Another chat, then back: nothing is read again.
        self.ask("Words", chat=12)
        back = self.ask("Again", turns=[first, after, both], chat=11)
        self.assertEqual((back["usage"]["image_ms"], relay.verify(back), seen["opened"]), (0, "pass", 3))

    def test_stop_while_borrowing_gives_the_memory_back(self):
        seen = self.crowded()
        stopped = self.ask("Look", (sample(shade=3), sample(shade=4)), chat=13, stop=True)
        self.assertEqual((stopped["ended"], stopped["error"], seen["open"]), ("stopped", "", 1))
        self.assertEqual(relay.verify(self.ask("Words", chat=13)), "pass")

    def test_cpu_reads_the_image_when_borrowing_is_not_enough(self):
        seen = self.crowded(room_when_lent=1)
        reply = self.ask("Look", (sample(shade=5),), chat=14)
        self.assertEqual((reply["error"], reply["usage"]["image_device"], relay.verify(reply)), ("", "CPU", "pass"))
        self.assertEqual((seen["visits"], seen["open"]), ([False], 1))

    def test_failed_rebuild_reports_it_and_loads_again(self):
        seen = self.crowded()
        self.assertEqual(self.ask("Words", chat=15)["error"], "")
        seen["broken"] = True
        self.assertIn("ran out of memory", self.ask("Look", (sample(shade=6),), chat=15)["error"])
        self.assertEqual(relay.verify(self.ask("Look", (sample(shade=6),), chat=15)), "pass")

    def test_without_a_graphics_card_the_chat_memory_stays(self):
        with mock.patch("llama_cpp._internals.LlamaContext.close") as close:
            reply = self.ask("Look", (sample(shade=7),), chat=16)
        self.assertEqual((reply["error"], reply["usage"]["image_device"], close.called), ("", "CPU", False))

    def test_older_image_is_read_again_if_memory_cannot_be_trimmed(self):
        first = self.ask("Look", (sample(shade=8),), chat=17)
        with mock.patch("llama_cpp._internals.LlamaContext.kv_cache_seq_rm", return_value=False), \
                mock.patch.object(images, "READINGS_KEPT", 0):
            self.ask("Other", (sample(shade=9),), chat=18)
            reply = self.ask("More", turns=[first], chat=17)
        self.assertEqual((reply["error"], relay.verify(reply)), ("", "pass"))
        self.assertGreater(reply["usage"]["image_ms"], 0)

    def test_model_without_a_vision_file(self):
        plain = self.spec._replace(vision="", vision_sha256="")
        self.assertIn("vision file", self.ask("Look", (sample(),), spec=plain)["error"])
        earlier = dict(question="Look", answer="Done", state="complete", details={}, pictures=(sample(name="plan.png"),))
        reply = self.ask("Next", turns=[earlier], spec=plain)
        self.assertEqual(reply["error"], "")
        sent = bytes(n - 5 for n in reply["ids"]["prompt"] if n >= 5).decode().replace("\u2581", " ")
        self.assertIn("[Image: plan.png]\nLook", sent)

    def test_typed_marker_cannot_stand_in_for_an_image(self):
        reply = self.ask(f"Hi {relay.IMAGE_MARK} there", (sample(),), chat=5)
        self.assertEqual((reply["error"], reply["usage"]["image_tokens"]), ("", 4))

    def test_older_images_become_notes_when_the_chat_is_summarized(self):
        filler = dict(question="x" * 700, answer="y" * 200, state="complete", details={}, pictures=(sample(name="plan.png"),))
        prompts = []
        encode = relay.encode_messages
        def watch(llm, key, messages, *rest):
            prompts.append(messages[-1][1])
            return encode(llm, key, messages, *rest)
        with mock.patch.object(relay, "encode_messages", watch):
            reply = self.ask("Next", turns=[filler], chat=6)
        self.assertEqual(reply["error"], "")
        self.assertTrue(any("User: [Image: plan.png]\nxxx" in text for text in prompts))
        self.assertNotIn(-1, reply["ids"]["prompt"])

    def test_vision_file_must_match_the_model(self):
        report, cancel = lambda message: None, threading.Event()
        plain = self.spec._replace(vision="", vision_sha256="")
        item = relay.inspect_vision(self.path / "mmproj-tiny.gguf", plain, report, cancel)
        self.assertEqual(item, self.spec._replace(vision=item.vision))
        for name in ("mmproj-wrong.gguf", "text.gguf"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                relay.inspect_vision(self.path / name, plain, report, cancel)

    def test_download_adds_the_matching_vision_file(self):
        repo, revision = "example/tiny-GGUF", "c" * 40
        listed = []
        for name in ("text.gguf", "mmproj-tiny.gguf", "mmproj-wrong.gguf"):
            data = (self.path / name).read_bytes()
            size = len(data) + (10**9 if "wrong" in name else 0)
            listed.append(dict(rfilename=name, lfs=dict(sha256=hashlib.sha256(data).hexdigest(), size=size)))
        opened = []
        def fake(url):
            opened.append(url)
            if "/api/" in url:
                return io.BytesIO(json.dumps(dict(sha=revision, siblings=listed)).encode())
            return io.BytesIO((self.path / url.rsplit("/", 1)[1]).read_bytes())
        reports, cancel = [], threading.Event()
        report = reports.append
        # The trial run in a worker has its own test above.
        accept = lambda path, item, report, cancel, digest: item._replace(vision=str(path), vision_sha256=digest)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(relay, "hub_open", fake), \
                mock.patch.object(relay, "inspect_vision", accept), mock.patch.object(relay, "DATA_DIR", Path(folder)):
            entries = relay.hub_files(repo)
            self.assertEqual([(e["name"], e["vision"]["name"]) for e in entries], [("text.gguf", "mmproj-tiny.gguf")])
            item = relay.download_model(entries[0], report, cancel)
            self.assertEqual(item.vision, "")
            item = relay.download_vision(entries[0]["vision"], item, report, cancel)
            self.assertEqual(item.vision_sha256, self.spec.vision_sha256)
            self.assertTrue(Path(item.vision).is_file() and Path(item.path).is_file())
            relay.download_vision(entries[0]["vision"], item, report, cancel)
            self.assertEqual(len(opened), 3)
            # The saved copy must also advance the combined progress bar.
            model_size = entries[0]["size"]
            image_size = entries[0]["vision"]["size"]
            self.assertEqual([msg for msg in reports if isinstance(msg, relay.Transfer)], [
                relay.Transfer(model_size, model_size), relay.Transfer(image_size, image_size),
                relay.Transfer(image_size, image_size)])
            Path(item.vision).write_bytes(b"GGUF changed")
            with self.assertRaisesRegex(ValueError, "has changed"):
                relay.download_vision(entries[0]["vision"], item, report, cancel)


if __name__ == "__main__":
    unittest.main()
