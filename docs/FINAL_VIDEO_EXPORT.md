# Final video export

The final **H3 Stream AV Extensions to VHS** (`MiniMaxH3StreamLiveExtensionAVToVHS`) and **H3 Stream Final Music Video to VHS** (`MiniMaxH3StreamLiveMusicVideoToVHS`) nodes now have two additional controls, at the end of their existing settings:

| Control | Choices | Default |
| --- | --- | --- |
| `output_format` | `h264-mp4`, `prores-mov` | `h264-mp4` |
| `prores_profile` | `lt`, `standard`, `hq`, `4444`, `4444xq` | `4444` |

For grading and editing in Resolve, select **prores-mov / 4444**. In a branching workflow, set this separately on each final A/B output node. The preview Video Combine nodes can keep their existing encoding.

## Encoding

| Output | Image path | Audio | Container |
| --- | --- | --- | --- |
| H.264 | Existing VHS H.264 preset; `pix_fmt` and `crf` apply | VHS AAC | MP4 |
| ProRes LT / Standard / HQ | 16-bit RGB input, then `prores_ks` with `yuv422p10le` | PCM 16-bit | MOV |
| ProRes 4444 / 4444 XQ | 16-bit RGB input, then `prores_ks` with `yuv444p10le` | PCM 16-bit | MOV |

The bundled `video_formats/H3-ProRes-16bit.json` sets VHS's **input_color_depth to 16bit**. Setting an output pixel format alone would still allow VHS to quantize the decoded RGB frames to 8 bits before encoding. This preset feeds the encoder 10-bit YUV; it does not provide a 12-bit source path. A decoder/probe can still describe ProRes 4444 as a 12-bit format.

H3 frames have three RGB channels; choosing 4444 does not create transparency. The preset also supports actual alpha input when used with VHS. ProRes keeps VHS's BT.709 tagging/conversion convention; it does not perform a creative grade or infer HDR. There is no resize in this export path.

`prores_profile` applies only to ProRes. `pix_fmt` and `crf` retain their existing roles in the legacy output path. For compatibility with old saved workflows, `output_format=h264-mp4` plus the existing `pix_fmt=lossless_ffv1` sentinel still selects the existing FFV1 path. An explicit ProRes selection takes precedence over that sentinel.

`filename_prefix`, `save_metadata`, `trim_to_audio`, and `save_output` keep their existing roles. VHS allocates numbered filenames. MOV/ProRes and FFV1/MKV generally cannot play in the browser's video element; use the saved file in Resolve or a compatible player. H.264 previews remain available in the generation workflow.

## Install this fork

Keep **one** installed copy of the H3 Motion Context MultiRef pack. For an existing Git checkout, switch its remote from upstream to this fork and update it after the change is merged:

```bash
cd /path/to/ComfyUI/custom_nodes/ComfyUI-H3-Motion-Context-MultiRef
git status --short
git remote set-url origin https://github.com/socasanta/ComfyUI-H3-Motion-Context-MultiRef.git
git fetch origin
git switch main
git pull --ff-only origin main
```

If `git status` shows local modifications, preserve them before updating. For a ZIP installation, replace the existing pack with this fork rather than adding another pack with the same node types. Restart ComfyUI and refresh the browser. The new controls appear on existing final streaming nodes; their old settings and connections remain in place. No model files or additional Python dependencies are needed. VHS and an FFmpeg build with `prores_ks` are required.

The bundled preset is registered through ComfyUI's `VHS_video_formats` folder mechanism when ProRes export runs. No files are copied into VHS, no installed VHS presets are overwritten, and no shell installation script runs.

## What the export choice affects

Only final encoding changes. The existing latent decode, bounded frame stream, context removal, optional video overlap blend, and audio timeline assembly run as before. Music Video still muxes the original master audio. Sampler settings and generation quality are independent of this choice. While ComfyUI retains the upstream results in its cache, changing only these output settings can re-export without resampling; this is not disk resume after a restart.
