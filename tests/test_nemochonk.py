"""Run with the source runtime using python -m unittest discover -s tests."""
import json
import shutil
import struct
import tempfile
import unittest
from compression import zstd
from pathlib import Path
from unittest.mock import patch

from app import model_files, nemochonk, strata
from app.setup_work import Plan


class PackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def pack(self, name, manifest, vision=False):
        raw = zstd.compress(json.dumps(manifest).encode())
        head = bytearray(4096)
        struct.pack_into("<8sIHH", head, 0, model_files.STRATA, 1, 3 if vision else 0, 6)
        struct.pack_into("<QQ", head, 32, 4096, len(raw) + 32)
        if not vision:
            struct.pack_into("<QQ", head, 32 + 3 * 64, 8192, 65536)
        file = self.root / name
        file.write_bytes(head + raw + bytes(73728))
        return file

    def test_renamed_and_no_vision(self):
        model = self.pack("qwen.strata", {"architecture": model_files.NEMO})
        found = model_files.look(model, {})
        self.assertEqual(found.kind, "nemochonk")
        self.assertEqual(found.files, {"model": model})

    def test_profile(self):
        model = self.pack("a.strata", {"architecture": model_files.NEMO})
        vision = self.pack("b.strata", {"architecture": model_files.NEMO_VISION}, True)
        self.assertEqual(model_files.look(model, {}).files["pictures"], vision)
        with self.assertRaisesRegex(model_files.NotAModel, "tokenizer-serve"):
            nemochonk.check(model, vision)
        tokenizer = self.root / "tokenizer-serve"
        tokenizer.mkdir()
        for name in ("tokenizer.json", "chat_template.jinja"):
            (tokenizer / name).touch()
        with patch.object(nemochonk, "runtime", return_value=(self.root, self.root / "ncx.exe")):
            values = nemochonk.program(self.root, model, vision, 32768, 47680)
        args = values["args"]
        cfg = json.loads(Path(args[args.index("--config") + 1]).read_bytes())
        self.assertEqual(cfg["args"], ["--model", str(model), "--ctx", "32768"])
        self.assertEqual(cfg["nemochonk_vision"], str(vision))
        self.assertEqual(args[args.index("--host") + 1], "127.0.0.1")
        self.assertIn("--offline", args)

    def test_qwen4(self):
        cfg = {"model_type": "qwen4_moe", "text_config": {"model_type": "qwen4_moe_text"}}
        model = self.pack("NemoChonk.strata", {"config": cfg})
        self.assertEqual(model_files.look(model, {}).kind, "strata")

    def test_unsupported(self):
        for index, manifest in enumerate(({}, {"architecture": "other"}, {"config": None})):
            model = self.pack(f"{index}.strata", manifest)
            with self.assertRaisesRegex(model_files.NotAModel, "Unsupported Strata"):
                model_files.look(model, {})

    def test_runtime_requires_a_matching_pair(self):
        components = self.root / "Strata/components"
        with patch.dict("os.environ", LOCALAPPDATA=str(self.root)):
            for version in ("0.1.9", "0.1.10", "0.1.11"):
                engine = components / "shapes/nemochonk/engine" / (version + "-windows-x86_64-cuda-cuda13")
                engine.mkdir(parents=True)
                (engine / "strata-nemochonk.exe").touch()
            with self.assertRaisesRegex(model_files.NotAModel, "Strata Desktop"):
                nemochonk.runtime()
            for version in ("0.1.9", "0.1.10"):
                control = components / "control" / version
                for file in ("python/python.exe", "serve/server.py", "serve/nemochonk_kind.py"):
                    (control / file).parent.mkdir(parents=True, exist_ok=True)
                    (control / file).touch()
            self.assertEqual(nemochonk.runtime()[0].name, "0.1.10")

            engines = self.root / "ours"
            self.assertEqual(nemochonk.runtime(engines), nemochonk.runtime())
            nemochonk.keep(engines)
            kept = nemochonk.runtime(engines)
            self.assertTrue(all(one.is_relative_to(engines) and one.exists() for one in kept))
            shutil.rmtree(components)
            nemochonk.keep(engines)
            self.assertEqual(nemochonk.runtime(engines), kept)

    def test_truncated_frame(self):
        model = self.pack("truncated.strata", {"architecture": model_files.NEMO})
        with model.open("r+b") as stream:
            stream.seek(40)
            stream.write(struct.pack("<Q", 7))
        with self.assertRaisesRegex(model_files.NotAModel, "manifest"):
            model_files.look(model, {})

    def test_no_qwen_parts_or_conversion(self):
        model = self.pack("a.strata", {"architecture": model_files.NEMO})
        plan = Plan(self.root, self.root, {}, "strata-cuda13", None, None, model, None,
                    False, False, 8, 32768, alone=True, nemo=True)
        self.assertFalse(plan.strata)
        self.assertEqual(plan.of_model({}), ())
        with self.assertRaisesRegex(strata.NotReady, "Qwen4"):
            strata.prepare(strata.Pack(model, model, model, model, (), self.root, self.root),
                           lambda: False, print)
