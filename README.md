# AI Editor

**English** | [Português (Brasil)](README.pt-BR.md)

A local AI-assisted workflow for editing tutorials, UI demos, and presenter-led videos. `whisper.cpp` transcribes speech, FFmpeg detects pauses, applies approved edits, blurs sensitive data, and measures technical quality, and HyperFrames renders motion graphics and highlights.

The full editorial guidelines live in [EDITING-GUIDE.md](EDITING-GUIDE.md), and the ready-to-use Agent Skill lives in [`.agents/skills/edit-channel-video/SKILL.md`](.agents/skills/edit-channel-video/SKILL.md).

## Getting Started with a Recording

Open this folder in your coding agent and ask, for example: *"Analyze the video at `/path/tutorial.mov` with the Educational profile and present the cut plan."* To run directly from the terminal at the repository root:

```sh
python3 editor.py analisar "projects/tutorial/raw/screen.mkv" projects/tutorial/work --perfil Educational
```

Recommended project layout: keep untouched source recordings in `projects/<slug>/raw/` and point `editor.py` at `projects/<slug>/work/` (which holds `_technical/`, `decisoes.json`, optional `composition.json`, `plano.md`, and `assemblies/`). The final path argument to `analisar` must be a new folder. Use `--idioma en` for English or `--idioma auto` for automatic detection (default: Portuguese). For files with multiple audio tracks, pick the track to transcribe and export using `--audio 0`, `--audio 1`, etc. The first video stream containing motion footage is used as the assembly base.

New revisions go to `work/assemblies/<revision>/` and final exports to `deliveries/<hash>/` inside that revision. Existing `_tecnico/`, `montagens/` and `entregas/` directories remain readable in place. The version report includes both layouts.

### Multi-Camera Sync & Framing (`composition.json`)

When recording separate 4K camera clips alongside the screen capture, align them against the reference narration track:

```sh
python3 editor.py sync projects/tutorial/work projects/tutorial/raw/P1160613.MP4
```

This writes camera offsets, drift measurements, and correlation scores into `projects/tutorial/work/composition.json`. You can also configure `output` (`width`, `height`, `fps`), `screen_crop` (for hiding the macOS menu bar), `signature` (`assets/channel-signature-fellyph-cintra.mov`), multi-cam `segments` (`fullscreen_cam`, `screen_pip`, `fullscreen_screen`), and sensitive-data `blurs` in `composition.json`. When present, `plano`, `montar`, and `qualidade` validate and compile it automatically.

`fullscreen_cam` preserves the full camera image without zoom or mirroring. The default `"framing": "fit"` scales it proportionally and adds padding if the aspect ratios differ. Only `screen_pip` uses the camera’s `face_center` coordinates to crop and mirror the portrait view.

| Profile | Minimum candidate pause | Total breath at splice |
|---|---:|---:|
| Educational | 0.60 s | 0.20 s |
| Dynamic | 0.40 s | 0.15 s |
| Reels | 0.25 s | 0.12 s |

The default silence threshold is `-35 dB`. Adjust it with `--limiar-db -40` when analyzing a recording with a different noise floor. The detector splits the preserved breath across both ends of the pause.

For a moving presenter, a camera can also include `"face_track_x": [[10000, 2020], [12000, 2200]]`. The portrait follows the horizontal position in camera pixels, interpolated on the original screen clock in milliseconds. Use increasing timestamps and verify the framing after cuts.

## Reviewing the Edit Plan

1. Open `projects/tutorial/work/plano.md`. The table lists candidate intervals, durations, proposed removals, reasons, confidence levels, and continuity risks. All decisions start as pending.
2. Check `_technical/transcricao.json` while listening to the original audio. Each entry stores text and timestamps in milliseconds. Whisper's estimated boundaries can drift into silence—fix names, technical terms, and alignment before approving. The 16 kHz mono WAV and raw Whisper JSON are stored in `_technical/`.
3. Watch the relevant sections in the original video. In `decisoes.json`, set each candidate to `preservar` (keep) or `cortar` (cut) and fill in `justificativa`. Keep pauses that serve emphasis, reading time, or on-screen demos. Repetition alerts compare sentence openings and hesitation alerts look for filler vocalizations; picking the best take always requires listening to the context.
4. Add manual editorial decisions if needed. All timestamps refer to the original recording. To remove a retaken line, use `"tipo": "repetição"` and set boundaries between words. To attenuate a loud noise without changing the video, add an entry like:

```json
{
  "tipo": "atenuação",
  "inicio_ms": 12500,
  "fim_ms": 12680,
  "decisao": "atenuar",
  "ganho_db": -9,
  "motivo": "Loud breath close to the microphone.",
  "confianca": "alta",
  "impacto": "Check the entrance of the following word.",
  "justificativa": "Preserve cursor movement during the breath."
}
```

Generate and present the updated plan. This command validates timestamps, detects overlapping cuts, and ensures no cut slices through a word. The report shows original duration, estimated edited duration, reduction percentage, and the revision hash:

```sh
python3 editor.py plano projects/tutorial/work
```

For a screen recording with audible room tails, set `"reduzir_eco": true` in `work/_technical/fonte.json` before generating the plan. This optional setting applies a 70 Hz high-pass filter, a small low-mid cut and gentle downward expansion before loudness normalization. Compare quiet consonants and phrase endings at matched loudness. This reduces quiet reflections between phrases and cannot remove echoes that overlap speech. Omit the setting to retain the default processing.

## First Assembly

Once the presented plan is explicitly approved, replace `REVISION_CODE` with the printed hash:

```sh
python3 editor.py montar projects/tutorial/work --aprovar REVISION_CODE
```

Any change to decisions or the transcript produces a new revision hash. The editor also verifies the SHA-256 of the source file. Assembly uses the selected audio track, applies short crossfades at splices, and measures edited audio before loudness normalization (target: `-14 LUFS`, max true peak `-1 dBTP`). It re-measures the exported AAC stream and applies a follow-up adjustment if needed.

The folder `projects/tutorial/work/assemblies/REVISION_CODE/` contains:

| File | Purpose |
|---|---|
| `montagem.mp4` | First H.264/AAC assembly to watch and approve |
| `legendas.srt` and `legendas.vtt` | Reviewed subtitles with recalculated timestamps |
| `plano-aprovado.md` | Approved decisions for this revision |
| `registro.json` | Source metadata, kept intervals, subtitles, and assembly hash |
| `qualidade.md` | Audio/video durations, sync tolerance, LUFS, true peak, pauses, black frames, and geometry |

Finish the audiovisual QC checklist by watching splices, UI actions, and subtitles. Check the first and last frames of browser transitions at full size, including the tab title and address bar.

For an audio-only retry after a failed mix, keep the previous package in a separate working directory and pass its path to `montar` with `--reusar-video PATH`. The output directory must be free. The editor checks the revision code and MP4 hash before copying the video stream and rebuilding the audio from the source. Changes to cuts or masks require a fresh render.

## Visual Effects and Animations with HyperFrames

After watching and approving the first assembly, scaffold the HyperFrames composition:

```sh
montagem=projects/tutorial/work/assemblies/REVISION_CODE
python3 editor.py efeitos "$montagem" --aprovar-montagem
cd "$montagem/hyperframes"
npx hyperframes@0.9.107 lint
npx hyperframes@0.9.107 preview
```

The composition hardlinks the assembly (avoiding duplicate video copies), reads the real `montagem.mp4` dimensions, and applies the shared channel theme (`editing/templates/theme.css`). Burned-in subtitle layers are off by default (pass `--burn-subtitles` to include them). To generate reusable motion graphics from data instead of hand-writing HTML, place an `overlays.json` file inside the montage folder (or pass `--overlays path/to/overlays.json`) using any of the six built-in types: `chapter-card`, `chapter-pill`, `url-pill`, `ui-zoom`, `progressive-list`, and `comparison-card`. Render from the composition directory at the source frame rate:

```sh
npx hyperframes@0.9.107 render --fps 30 --output version-with-effects.mp4
```

For long recordings you can render just the graphics as a transparent MOV. Prepare a graphics-only composition with the non-overlapping overlays placed consecutively in JSON order, without the gaps between them. Match the montage resolution and frame rate. Each clip must occupy exactly `round(duration * fps)` frames. Use the original montage timestamps in `overlays.json`. From the repository root, run `python3 editor.py efeitos "$montagem" --aprovar-montagem --camada graphics.mov` and use the printed MP4 path for finalization. In this mode an optional `"zoom": [1.35, 960, 400]` on a clip smoothly enlarges the underlying footage around that output pixel. Place graphics in their final screen coordinates and keep zoom ranges within full-screen interface shots.

Back at the repository root, finalize the visual delivery. This step muxes the rendered video with the approved AAC audio track, exports `.srt`/`.vtt` sidecars, and embeds selectable `mov_text` soft subtitles (`--idioma-legenda por` by default; pass `--idioma-legenda eng` for English):

```sh
python3 editor.py finalizar "$montagem" "$montagem/hyperframes/version-with-effects.mp4"
```

For a 3840 × 2160 delivery from a Full HD assembly with its original cameras, render the graphics-only sequence above with `--resolution landscape-4k --format mov`. Keep the original Full HD coordinates in `overlays.json`. Run `python3 editor.py finalizar "$montagem" graphics-4k.mov --camada-4k` to recompose the original camera footage and signature over the upscaled, privacy-protected screen. This copies the approved narration and adds selectable subtitles in a separate delivery. The recording of the screen retains its source detail.

The final video, subtitles, and QC report are written to a new folder under `deliveries/`. To measure any other MP4 (including an export with an intentional new mix), run:

```sh
python3 editor.py qualidade "$montagem" /path/export.mp4
```

Higgsfield MCP is optional and credit usage requires explicit approval for each proposed effect.

## Channel Assets & Version Management

- **Channel signature:** place the official transparent opening animation in `assets/` (ProRes 4444 with alpha).
- **Privacy & sensitive data:** blur personal emails, API keys, tokens, and private notifications directly in FFmpeg from the first export (`montagem.mp4`), tracking scrolling and zooms.
- **Rolling version window:** keep up to three revisions per recording and inspect disk usage (including `hyperframes/` renders, deduplicating hardlinks) with:

```sh
python3 editor.py versoes projects/tutorial/work/assemblies
```

## Dependencies

- Python 3.11+
- FFmpeg and FFprobe 8.x with `libx264`
- `whisper-cli` (`whisper.cpp`)
- Optional (for effects): Node.js 22.19+ and [HyperFrames](https://github.com/heygen-com/hyperframes)

On macOS, install the analysis tools with Homebrew:

```sh
brew install ffmpeg whisper.cpp
```

The project defaults to `models/ggml-base.bin`. Download the official multilingual model from [whisper.cpp models](https://github.com/ggml-org/whisper.cpp/tree/master/models) and verify its SHA-1 checksum (or pass `--modelo /path/model.bin` when analyzing):

```sh
mkdir -p models
curl -fL -o models/ggml-base.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin
shasum models/ggml-base.bin
# 465707469ff3a37a2b9b8d8f89f2f99de7299dac
```
