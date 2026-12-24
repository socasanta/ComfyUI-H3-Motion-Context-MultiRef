"""Export controls, preset registration, and forwarding without ComfyUI/GPU."""

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
import types

import pytest
import torch

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = spec_from_file_location("_h3_prores_test", ROOT / "h3_streaming_vhs.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def folder_mock(monkeypatch, initial=None):
    folder = types.ModuleType("folder_paths")
    folder.folder_names_and_paths = {} if initial is None else initial

    def register(key, path):
        paths, _extensions = folder.folder_names_and_paths[key]
        # Match ComfyUI's list-mutation contract, including VHS's tuple trap.
        if path not in paths:
            paths.append(path)

    folder.add_model_folder_path = register
    monkeypatch.setitem(sys.modules, "folder_paths", folder)
    return folder


def capture_vhs(module, monkeypatch):
    calls = []

    class VHS:
        def combine_video(self, **kwargs):
            calls.append(kwargs)
            return {
                "ui": {"gifs": [{"filename": "test_00001.mov", "type": "output"}]},
                "result": ((True, []),),
            }

    monkeypatch.setattr(module, "_resolve_vhs_video_combine", lambda: VHS)
    return calls


def run_output(module, **options):
    return module._run_vhs_h264(
        frames=object(), audio=object(), filename_prefix="video/test",
        pix_fmt=options.pop("pix_fmt", "yuv420p"), crf=19,
        save_metadata=True, trim_to_audio=False, save_output=True,
        prompt={"test": True}, extra_pnginfo=None, unique_id="export", **options,
    )


@pytest.mark.parametrize("cls_name", [
    "MiniMaxH3StreamLiveExtensionAVToVHS", "MiniMaxH3StreamLiveMusicVideoToVHS",
])
def test_new_widgets_are_optional_and_follow_legacy_widgets(cls_name):
    module = load()
    schema = getattr(module, cls_name).INPUT_TYPES()
    assert list(schema["required"])[-6:] == [
        "filename_prefix", "pix_fmt", "crf", "save_metadata", "trim_to_audio", "save_output",
    ]
    assert list(schema["optional"])[-2:] == ["output_format", "prores_profile"]
    assert schema["optional"]["output_format"][1]["default"] == "h264-mp4"
    assert schema["optional"]["prores_profile"][1]["default"] == "4444"


@pytest.mark.parametrize("initial", [
    {}, {"VHS_video_formats": ((), set())},
    {"VHS_video_formats": (["other-presets"], {".json", ".custom"})},
])
def test_registration_is_load_order_safe_preserves_paths_and_is_idempotent(monkeypatch, initial):
    module = load()
    folder = folder_mock(monkeypatch, initial)
    module._register_vhs_export_formats()
    module._register_vhs_export_formats()
    paths, extensions = folder.folder_names_and_paths["VHS_video_formats"]
    assert paths.count(str(ROOT / "video_formats")) == 1
    assert ".json" in extensions
    if "other-presets" in paths:
        assert paths[0] == "other-presets" and ".custom" in extensions


@pytest.mark.parametrize("profile", ["lt", "standard", "hq", "4444", "4444xq"])
def test_prores_uses_bundled_16bit_preset_and_forwards_only_relevant_options(monkeypatch, profile):
    module = load()
    folder = folder_mock(monkeypatch)
    calls = capture_vhs(module, monkeypatch)
    result = run_output(module, output_format="prores-mov", prores_profile=profile)
    call = calls[0]
    assert call["format"] == "video/H3-ProRes-16bit.json"
    assert call["profile"] == profile
    assert "pix_fmt" not in call and "crf" not in call
    assert call["save_metadata"] is True and call["trim_to_audio"] is False
    assert call["frame_rate"] == 24 and call["save_output"] is True
    assert result["ui"]["images"][0]["filename"].endswith(".mov")
    paths = folder.folder_names_and_paths["VHS_video_formats"][0]
    preset = next(Path(path) / "H3-ProRes-16bit.json" for path in paths)
    data = json.loads(preset.read_text())
    assert data["input_color_depth"] == "16bit" and data["extension"] == "mov"
    assert data["audio_pass"] == ["-c:a", "pcm_s16le"]


def test_explicit_prores_overrides_legacy_ffv1_sentinel(monkeypatch):
    module = load()
    folder_mock(monkeypatch)
    calls = capture_vhs(module, monkeypatch)
    run_output(module, output_format="prores-mov", pix_fmt="lossless_ffv1")
    assert calls[0]["format"] == "video/H3-ProRes-16bit.json"


def test_legacy_ffv1_sentinel_retains_its_existing_encoding_arguments(monkeypatch):
    module = load()
    calls = capture_vhs(module, monkeypatch)
    run_output(module, pix_fmt="lossless_ffv1")
    assert calls[0]["format"] == "video/ffv1-mkv"
    assert calls[0]["pix_fmt"] == "rgb48le" and calls[0]["crf"] == 19


@pytest.mark.parametrize("options, message", [
    ({"output_format": "typo"}, "unknown output_format"),
    ({"output_format": "prores-mov", "prores_profile": "typo"}, "unknown prores_profile"),
])
def test_invalid_export_selection_fails_before_encoder_receives_frames(monkeypatch, options, message):
    module = load()
    calls = capture_vhs(module, monkeypatch)
    with pytest.raises(ValueError, match=message):
        run_output(module, **options)
    assert calls == []


@pytest.mark.parametrize("kind", ["av", "music"])
def test_final_stream_nodes_pass_export_controls_without_changing_timeline(monkeypatch, kind):
    module = load()
    folder_mock(monkeypatch)
    calls = capture_vhs(module, monkeypatch)
    video = torch.zeros((1, 24, 27, 2, 2))
    monkeypatch.setattr(module, "_streams_from_latent", lambda latent: (video, None))
    monkeypatch.setattr(module, "_pixel_frames", lambda steps: 90)
    monkeypatch.setattr(module, "_snap_av_context_length", lambda *args: 39)
    monkeypatch.setattr(module, "_snap_music_context_length", lambda *args: 39)
    monkeypatch.setattr(module, "_assemble_av_audio", lambda *args: {"assembled": True})
    options = dict(output_format="prores-mov", prores_profile="hq", video_overlap_frames=0)
    if kind == "av":
        module.MiniMaxH3StreamLiveExtensionAVToVHS().stream_to_vhs(
            video_vae=object(), audio_vae=object(), start_mode="t2v",
            starter_latent=object(), extension_1=object(), **options,
        )
        assert calls[0]["audio"] == {"assembled": True}
    else:
        master = {"waveform": torch.zeros((1, 2, 188000)), "sample_rate": 32000}
        module.MiniMaxH3StreamLiveMusicVideoToVHS().stream_to_vhs(
            video_vae=object(), master_audio=master,
            clip_1=object(), clip_2=object(), **options,
        )
        assert torch.equal(calls[0]["audio"]["waveform"], master["waveform"])
    assert calls[0]["format"] == "video/H3-ProRes-16bit.json"
    assert calls[0]["profile"] == "hq"
    assert isinstance(calls[0]["images"], module._OneShotFrameSequence)
    assert len(calls[0]["images"]) == 90 + 90 - 39
