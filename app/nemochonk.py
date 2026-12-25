"""Use the installed Strata Terminal's offline HTTP server with its NCX component."""
import hashlib
import json
import os
import re
from pathlib import Path

from app import model_files


def runtime() -> tuple[Path, Path]:
    """Only use matching Windows CUDA builds from Strata's component store."""
    root = Path(os.environ["LOCALAPPDATA"]) / "Strata/components"
    engines = root / "shapes/nemochonk/engine"
    matches = []
    for exe in engines.glob("*/strata-nemochonk.exe"):
        build = re.fullmatch(r"(\d+\.\d+\.\d+)-windows-x86_64-cuda-cuda13", exe.parent.name)
        if build:
            control = root / "control" / build[1]
            if all((control / f).is_file() for f in (
                "python/python.exe", "serve/server.py", "serve/nemochonk_kind.py"
            )):
                matches.append((tuple(map(int, build[1].split("."))), control, exe))
    if not matches:
        raise model_files.NotAModel(
            "Install NemoChonk in Strata Desktop first. Matching Windows CUDA 13 engine "
            "and Terminal components are required."
        )
    _, control, exe = max(matches)
    return control, exe


def check(model: Path, vision: Path | None) -> Path:
    if model_files.architecture(model) != model_files.NEMO:
        raise model_files.NotAModel("Choose the main NemoChonk Nano 95B pack.")
    folder = model.parent / "tokenizer-serve"
    if not all((folder / f).is_file() for f in ("tokenizer.json", "chat_template.jinja")):
        raise model_files.NotAModel("NemoChonk needs Strata's tokenizer-serve folder beside the pack.")
    if vision and model_files.architecture(vision) != model_files.NEMO_VISION:
        raise model_files.NotAModel("Choose the NemoChonk Vision shard or leave pictures off.")
    return folder


def program(folder: Path, model: Path, vision: Path | None, context: int, port: int) -> dict:
    """Write a separate, pinned profile. Never edit the Desktop launcher's settings."""
    control, exe = runtime()
    tokenizer = check(model, vision)
    profile = {
        "arch": "nemochonk", "family": "nemochonk", "model_name": "nemochonk",
        "exe": str(exe), "cwd": str(control), "tokenizer": str(tokenizer),
        "args": ["--model", str(model), "--ctx", str(context)],
        "drafting": "off",
        "reasoning_loop_recovery": False, "reasoning_close_retry": False,
        "tool_call_recovery": False, "tool_markup_retry": False, "repeat_stop_tokens": 0,
    }
    if vision:
        profile.update(nemochonk_vision=str(vision), nemochonk_vision_device="cpu")
    raw = json.dumps(profile, sort_keys=True, indent=2).encode()
    path = folder / ("nemochonk-" + hashlib.sha256(raw).hexdigest()[:24] + ".json")
    folder.mkdir(exist_ok=True, parents=True)
    if not path.exists():
        with path.open("xb") as stream:
            stream.write(raw)
    if path.read_bytes() != raw:
        raise model_files.NotAModel("The saved NemoChonk profile has changed. Check the engine folder.")
    return {
        "program": str(control / "python/python.exe"), "folder": str(control),
        "args": ["-E", "-s", "-B", "-m", "serve.server", "--engine", "strata",
                 "--offline", "--config", str(path), "--host", "127.0.0.1", "--port", "{port}"],
        "model_file": str(model), "seconds": 300, "url": f"http://127.0.0.1:{port}/v1",
        "model": "nemochonk", "context": context, "vision": bool(vision),
    }
