"""Which engine a PC and a model get. The PCs here are made up: nothing asks for a real card."""
import json
import struct
import tempfile
import unittest
from compression import zstd
from pathlib import Path
from unittest.mock import patch

from app import hardware, model_files, nemochonk, strata
from app.setup_work import Plan

LIST = json.loads(Path(hardware.__file__).with_name("parts.json").read_text("utf-8"))
PARTS = {part["id"]: part for part in LIST["parts"]}


def card(vendor="NVIDIA", *, cuda="13.5", compute=12.0, driver="621.47", memory=15.9):
    return {"vendor": vendor, "name": f"{vendor} card", "cuda": cuda, "compute": compute,
            "driver": driver, "memory_gb": memory, "free_gb": memory, "shared": False}


class LlamaCpp(unittest.TestCase):
    """hardware.engine_parts: the build of llama.cpp, by the card and its driver."""

    def picked(self, *cards):
        return hardware.engine_parts(list(cards))[-1]

    def test_by_card(self):
        self.assertEqual(self.picked(), "llama-cpu")
        self.assertEqual(self.picked(card()), "llama-cuda13")
        self.assertEqual(self.picked(card("AMD", cuda=None, compute=None)), "llama-vulkan")

    def test_by_driver_and_age(self):
        self.assertEqual(self.picked(card(cuda="13.0", compute=7.5)), "llama-cuda13")
        self.assertEqual(self.picked(card(cuda="13.5", compute=6.1)), "llama-cuda12")
        self.assertEqual(self.picked(card(cuda="12.4")), "llama-cuda12")
        self.assertEqual(self.picked(card(cuda="12.3")), "llama-vulkan")
        self.assertEqual(self.picked(card(cuda=None, compute=None)), "llama-vulkan")

    def test_versions_are_numbers_not_text(self):
        self.assertEqual(self.picked(card(cuda="9.10")), "llama-vulkan")

    def test_each_part_exists_with_its_runtime(self):
        for found in (card(), card(cuda="12.4"), card("AMD", cuda=None)):
            for name in hardware.engine_parts([found]):
                self.assertTrue(name in PARTS, name)


class Strata(unittest.TestCase):
    """strata.runs_on: Strata's own builds, only for NVIDIA cards with a driver new enough."""

    def setUp(self):
        self.builds = {name: part["card"] for name, part in PARTS.items() if strata.is_one(name)}

    def test_no_card_or_another_maker(self):
        for cards in ([], [card("AMD", cuda=None, compute=None)]):
            name, why = strata.runs_on({"graphics": cards}, PARTS)
            self.assertIsNone(name)
            self.assertIn("only for an NVIDIA graphics card", why)

    def test_a_new_card_gets_the_first_build(self):
        self.assertEqual(strata.runs_on({"graphics": [card()]}, PARTS), (next(iter(self.builds)), ""))

    def test_each_build_at_its_own_limits(self):
        for name, needs in self.builds.items():
            limit = card(driver=needs["driver"], compute=needs["compute"])
            self.assertIsNotNone(strata.runs_on({"graphics": [limit]}, PARTS)[0], name)

    def test_an_old_driver_is_told(self):
        name, why = strata.runs_on({"graphics": [card(driver="400.0")]}, PARTS)
        self.assertIsNone(name)
        self.assertIn("newer NVIDIA driver", why)

    def test_a_small_card_is_not_proposed_but_allowed(self):
        looks = {"graphics": [card(memory=6.0)]}
        self.assertIsNone(strata.fitting(looks, PARTS)[0])
        self.assertIsNotNone(strata.runs_on(looks, PARTS)[0])


class ByModel(unittest.TestCase):
    """What is inside the file decides, not its name."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def pack(self, name, manifest):
        raw = zstd.compress(json.dumps(manifest).encode())
        head = bytearray(4096)
        struct.pack_into("<8sIHH", head, 0, model_files.STRATA, 1, 0, 6)
        struct.pack_into("<QQ", head, 32, 4096, len(raw) + 32)
        struct.pack_into("<QQ", head, 32 + 3 * 64, 8192, 65536)
        file = self.root / name
        file.write_bytes(head + raw + bytes(73728))
        return file

    def gguf(self, name, tensors, kind="qwen4exp", each=128):
        def text(value):
            return struct.pack("<Q", len(value)) + value.encode()

        values = text("general.architecture") + struct.pack("<I", 8) + text(kind)
        values += text(f"{kind}.embedding_length_per_layer_input") + struct.pack("<II", 4, each)
        places = b"".join(text(one) + struct.pack("<IQIQ", 1, 8, 0, at * 32)
                          for at, one in enumerate(tensors))
        head = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), 2) + values + places
        file = self.root / name
        file.write_bytes(head + bytes(-len(head) % 32) + bytes(32 * len(tensors)))
        return file

    def test_a_model_without_its_word_table_is_refused_at_once(self):
        file = self.gguf("trunk40-Q8_0.gguf", ["blk.0.attn_q.weight"])
        with self.assertRaisesRegex(model_files.NotAModel, "word table is in another file"):
            model_files.look(file, {})

    def test_a_word_table_in_the_file_or_a_later_piece_is_enough(self):
        whole = self.gguf("whole.gguf", ["blk.0.attn_q.weight", model_files.WORDS])
        self.assertEqual(model_files.look(whole, {}).kind, "gguf")
        first = self.gguf("two-00001-of-00002.gguf", ["blk.0.attn_q.weight"])
        self.gguf("two-00002-of-00002.gguf", [model_files.WORDS])
        self.assertEqual(model_files.look(first, {}).kind, "gguf")

    def test_other_models_need_no_word_table(self):
        for name, given in (("a.gguf", {"kind": "llama"}), ("b.gguf", {"each": 0})):
            file = self.gguf(name, ["blk.0.attn_q.weight"], **given)
            self.assertEqual(model_files.look(file, {}).kind, "gguf")

    def plan(self, engine, *, nemo=False):
        return Plan(self.root, self.root, {}, engine, None, None, self.root / "model", None,
                    False, False, 8, 32768, alone=True, nemo=nemo)

    def test_packs(self):
        qwen = {"model_type": "qwen4_moe", "text_config": {"model_type": "qwen4_moe_text"}}
        self.assertEqual(model_files.look(self.pack("a.strata", {"config": qwen}), {}).kind, "strata")
        nemo = self.pack("qwen4.strata", {"architecture": model_files.NEMO})
        self.assertEqual(model_files.look(nemo, {}).kind, "nemochonk")

    def test_plan(self):
        build = next(name for name in PARTS if strata.is_one(name))
        self.assertTrue(self.plan(build).strata)
        self.assertFalse(self.plan(build, nemo=True).strata)
        self.assertFalse(self.plan("llama-cuda13").strata)
        self.assertFalse(self.plan(None).strata)

    def installed(self, *versions, engine="windows-x86_64-cuda-cuda13"):
        components = self.root / "Strata/components"
        for version in versions:
            control = components / "control" / version
            build = components / "shapes/nemochonk/engine" / f"{version}-{engine}"
            for file in (build / "strata-nemochonk.exe", control / "python/python.exe",
                         control / "serve/server.py", control / "serve/nemochonk_kind.py"):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()

    def test_nemochonk_takes_the_newest_installed_strata(self):
        self.installed("0.1.94", "0.1.100", "0.1.9")
        with patch.dict("os.environ", LOCALAPPDATA=str(self.root)):
            control, program = nemochonk.runtime()
        self.assertEqual(control.name, "0.1.100")
        self.assertEqual(program.parent.name, "0.1.100-windows-x86_64-cuda-cuda13")

    def test_nemochonk_refuses_other_builds(self):
        self.installed("0.1.94", engine="windows-x86_64-cuda-cuda12")
        self.installed("0.1.95", engine="linux-x86_64-cuda-cuda13")
        with patch.dict("os.environ", LOCALAPPDATA=str(self.root)):
            with self.assertRaisesRegex(model_files.NotAModel, "Strata Desktop"):
                nemochonk.runtime()


if __name__ == "__main__":
    unittest.main()
