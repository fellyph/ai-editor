# AI Editor

**English** | [Português (Brasil)](README.pt-BR.md)

A local AI-assisted workflow for editing tutorials, UI demos, and presenter-led videos. `whisper.cpp` transcribes speech, FFmpeg detects pauses, applies approved edits, blurs sensitive data, and measures technical quality, and HyperFrames renders motion graphics and highlights.

The full editorial guidelines live in [EDITING-GUIDE.md](EDITING-GUIDE.md), and the ready-to-use Agent Skill lives in [`.agents/skills/edit-channel-video/SKILL.md`](.agents/skills/edit-channel-video/SKILL.md).

## Getting Started with a Recording

Ask the [channel editing skill](.agents/skills/edit-channel-video/SKILL.md#set-up-channel-assets) to **set up your channel** even before you record. It suggests building your own design system, transitions and animated opening label. Create each one, supply your existing work or skip it. The skill uses your [channel name, colors, typography and motion preferences](.agents/skills/edit-channel-video/SKILL.md#channel-identity-for-hyperframes) across the assets you choose.

The editable design guide and CSS tokens live in `assets/design-system/<channel-slug>/`. The channel profile in `assets/branding/` and the transition library in `assets/transitions/` also stay local. Back them up separately. To check local assets, run `python3 .agents/skills/edit-channel-video/scripts/check_assets.py`. The [music catalog](assets/music/index.html) lists 16 tracks with [source and license information](assets/music/LICENSES.md).

Before a new edit, the [channel skill](.agents/skills/edit-channel-video/SKILL.md#ask-before-editing) groups any missing asset choices with side-portrait tracking and dedicated privacy review. Answer independently for each project. For a screen-only project omit the camera and tracking options. This example selects fixed framing and a dedicated privacy review.

```sh
python3 editor.py analisar "projects/tutorial/raw/screen.mkv" projects/tutorial/work --perfil Educational \
  --cameras projects/tutorial/raw/camera.MP4 --rastreamento-facial nao --privacidade sim
```

The CLI records these optional choices (`sim` or `nao`) in `_technical/fonte.json` and the plan. The skill performs the selected visual work during composition. Fixed portraits use a static center. Skipping dedicated privacy review can leave sensitive information exposed. Existing protections stay in place.

Source hashing, transcription, silence detection and camera sync run concurrently. Speech recovery waits for the transcript and pauses. Supply all cameras in one command. See `_technical/analysis-timings.json` for start offsets and elapsed times. Use `--sequencial` to compare performance or reduce disk contention. See [parallel plan preparation](BENCHMARKS.md#parallel-plan-preparation).

Use `--idioma en` for English or `--idioma auto` for automatic detection. The default is Portuguese. For files with multiple audio tracks, select one with `--audio 0`, `--audio 1`, etc. The first video stream containing motion footage is the assembly base.

### Project folders

Use English folder names and lowercase hyphenated slugs such as `screen-tutorial`. Keep reusable code, tests, documentation, models, channel assets and shared themes outside `projects/`. Store everything specific to a recording in its project. Git ignores `projects/`, so include it in your media backups.

```text
projects/<slug>/
├── raw/                         Original recordings, read-only
└── work/                        Decisions, composition and plan
    ├── _technical/              Analysis, review proxy, scripts and thumbnail work
    └── assemblies/<revision>/   Approved montage, record, captions and overlays.json
        ├── graphics/            Custom CSS and editable artwork
        ├── hyperframes/         Composition, layers and cache
        ├── storyboards/         Overlay previews
        ├── qc-frames/           Inspection frames and indexes
        └── deliveries/<hash>/   Final MP4, subtitles, receipt and QC report
```

In this repository, `analisar` requires a new `projects/<slug>/work` folder or a new subfolder such as `work/shorts`. External destinations remain supported. Leave existing sources and legacy `projetos/`, `edicao/`, `_tecnico/`, `montagens/` and `entregas/` paths in place. Approved records can refer to their exact locations.

### Multi-Camera Sync & Framing (`composition.json`)

If you already passed all cameras to `analisar`, review the saved alignment. For a separate sync pass use the following command with all camera paths.

```sh
python3 editor.py sync projects/tutorial/work projects/tutorial/raw/P1160613.MP4
```

This writes camera offsets, drift measurements, and correlation scores into `projects/tutorial/work/composition.json`. You can also configure `output` (`width`, `height`, `fps`), `screen_crop` (for hiding the macOS menu bar), `signature` (`assets/channel-signature-fellyph-cintra.mov`), multi-cam `segments` (`fullscreen_cam`, `screen_pip`, `fullscreen_screen`), and sensitive-data `blurs` in `composition.json`. When present, `plano`, `montar`, and `qualidade` validate and compile it automatically.

New `sync` configurations for Educational and Dynamic use top-level `"preview_height": 480`. For screen-only tutorials add it to [the composition](.agents/skills/edit-channel-video/references/composition.md#configure-the-first-assembly) before plan approval. Keep `output` at 1920 × 1080 as a layout grid. `montar` projects portrait sizes and mask rectangles to 854 × 480 and stores the original grid in the revision. Crops and face coordinates stay in native pixels. Existing configurations without the field still render at their specified size. The CLI reports elapsed seconds on stderr and separates audio extraction from alignment in `sync`.

`fullscreen_cam` preserves the full camera image without zoom or mirroring. The default `"framing": "fit"` scales it proportionally and adds padding if the aspect ratios differ. Only `screen_pip` uses the camera’s `face_center` coordinates to crop and mirror the portrait view.

| Profile | Minimum candidate pause | Total breath at splice |
|---|---:|---:|
| Educational | 0.60 s | 0.20 s |
| Dynamic | 0.40 s | 0.15 s |
| Reels | 0.25 s | 0.12 s |

The default silence threshold is `-35 dB`. Adjust it with `--limiar-db -40` when analyzing a recording with a different noise floor. The detector splits the preserved breath across both ends of the pause.

With tracking selected, a camera can include `"face_track_x": [[10000, 2020], [12000, 2200]]`. The portrait follows the horizontal position in camera pixels, interpolated on the original screen clock in milliseconds. Use increasing timestamps and verify the framing after cuts. Explicit fixed framing ignores this trajectory.

### Acceleration and local review

Whisper tries hardware acceleration by default. A recognized GPU initialization or allocation failure switches the remaining analysis to CPU. Use `analisar --cpu` to force it. Check `whisper` in `_technical/analysis-timings.json` for backend, timing and sanitized failure categories. For an experimental restart, `--reiniciar-apos-pausa` processes both parts separately, splitting two seconds before the end of the first pause of at least 15 seconds ending in the first minute. It preserves all samples and source times. Review both sides of the split and keep selective recovery enabled. Video encoding in `montar`, compact `efeitos` and UHD `finalizar` accepts `--encoder auto|videotoolbox|libx264`. The default `auto` tries hardware H.264 on macOS and falls back to libx264. Explicit hardware selection reports failures. Ordinary finalization copies the video stream. Use `libx264` when file size matters. See [measurements and limitations](BENCHMARKS.md).

```sh
python3 editor.py revisar projects/tutorial/work
python3 editor.py revisar projects/tutorial/work/assemblies/REVISION_CODE
```

The player binds to a private loopback URL until Ctrl+C. Use `--sem-navegador` to print the URL without opening it. A work folder plays the original timeline with word timestamps. For incompatible sources or multiple audio tracks the player prepares a local MP4 under `_technical/` using the selected narration. Treat this preview and its transcript as sensitive. An assembly or delivery folder plays its MP4 with reviewed cues and post-cut markers. Notes go to `review-notes.json` in the reviewed folder. The player can download proposed decisions as JSON or explicitly save validated changes to the working `decisoes.json`. Saving requires matching decisions and leaves the approved record intact. Generate and present a new plan for approval after changes.

### Speech recovery and review windows

New analyses keep the raw first pass in `_technical/words-initial.json`. Long gaps, markers and stretched words with non-silent audio trigger local retries. Use `analisar ... --vocabulario "Antigravity CLI, GitHub"` for public terms or `--sem-recuperacao` for one pass. Check every interval in `_technical/recovery.json` against the audio. A `proposta` has been incorporated into the draft. A `revisar` or `falha` keeps the original for manual correction. Existing projects are untouched.

Play the whole recording first. Press N to take notes. In **Decisões**, replay overlapping checks together or use **Ouvir junção** to simulate one cut on the source. Browser seeking is approximate. Verify actual splices on the montage. Focus a decision and press C or P, then enter the reason and save. Use `revisar projects/tutorial/work --listar-janelas` for JSON timing totals and zero-based decision indices. Set the margin on each side with `--contexto-ms 2000`.

### Visual privacy check

Use this check for the requested privacy review. Otherwise skip the dedicated search and leave existing masks intact.

On macOS with Swift and AVFoundation, select a high-contrast field at least 30 pixels wide from the local source preview. Store only coordinates in `work/_technical/privacy.json`. Use source milliseconds and native pixels relative to the **cropped screen**, before output scaling. Include each horizontal position, size or theme separately.

```json
{"regions":[{"ms":15000,"x":120,"y":48,"w":220,"h":24}]}
```

```sh
work=projects/tutorial/work
python3 editor.py privacidade "$work" --referencias "$work/_technical/privacy.json"
```

The same flag works with the skill's `check_plan.py`. Complete the decisions and composition first. The check uses the local player preview and may create it. It searches vertically on kept screen frames, including picture-in-picture, and checks mask positions and times. Uncovered samples, missing references and incomplete scans return a nonzero exit code. Supported geometry requires square pixels, an even crop and matching crop/output aspect ratios. Inspect alerts and nearby frames manually. Unknown fields, horizontal motion, changes in scale and differences between preview and output can escape detection. Always review speech, subtitles and the rendered MP4.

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

### Caption timing, mobile review and screen zooms

On a new analysis, repeat `--termo-legenda "Product Name"` for names to keep together. For a short with a known target, add `--duracao-alvo-ms 30000`. The plan shows the difference in milliseconds without making cuts. It lists camera, mask, transition and zoom intervals on the edited timeline. Check the smallest interface label at phone size and hide floating controls before recording.

New assemblies balance caption lines and reading time. QC flags cues shorter than one second, above 20 characters per second or beyond two 38-character lines. Open the assembly or delivery with `revisar` and toggle **Prévia de celular** and **Legendas da revisão** to check line breaks and face clearance. Use `qualidade --guia-silencioso` only for an intentionally silent voice-over guide. This check flags unexpected audio. Narrated masters retain normal loudness and peak checks.

To revise timing or breaks, pass `--legendas-revisadas path/to/reviewed.srt` to `finalizar`. Words, order and punctuation must match. Cues must be in bounds and may not overlap. The new delivery includes SRT, VTT and a selectable track. Both the player and QC verify the delivery receipt. With the same picture and encoder, UHD can reuse verified video packets.

Use top-level `screen_zooms` in `composition.json` for the first preview. Add only **new** curves to `overlays.json` after assembly approval. Each point is `[source_ms, scale, anchor_x, anchor_y]`. Scale runs from 1 to 3, with 1 at each end. Anchors are fractions from 0 to 1 of the protected screen, before inserting the camera. Each curve needs at least three distinct frames in one retained screen segment. Avoid overlapping curves, cuts, full-camera shots and simultaneous whole-picture zooms.

```json
{
  "width": 1920, "height": 1080, "overlays": [],
  "screen_zooms": [[[5000, 1, 0.3, 0.4], [5600, 2, 0.3, 0.4],
                    [7100, 2, 0.3, 0.4], [7700, 1, 0.3, 0.4]]]
}
```

With this zoom-only `overlays.json`, run `python3 editor.py storyboard "$montagem"`, then `python3 editor.py finalizar "$montagem" --camada-4k`. With graphics, supply the UHD layer as usual. Keep originals and any recorded transition MOVs available for verification. A legacy assembly without camera or signature hashes may need a new approved assembly before adding a zoom. Check motion, masks and the side portrait in playback as well as the deduplicated frames from `qualidade --frames`.

### Automatic channel transitions

`plano` lists the locally available channel MOVs and the source and montage times for each splice. `montar` centers **Barras** on a switch from screen or picture-in-picture to full-screen camera. **Pixels** covers other internal cuts that remove at least 5 seconds. The editor selects the horizontal or vertical clip and preserves narration, subtitles and duration. Open the assembly with `revisar` and use **Efeitos** to jump to each animation.

With no local library, editing uses ordinary cuts. Missing automatic clips are skipped. Explicit overrides require their MOVs. The [setup guide](.agents/skills/edit-channel-video/references/composition.md#save-and-configure-channel-assets) covers filenames, formats and timing. To change them, add this optional entry to `composition.json`. Use the source time in milliseconds of the first retained instant after a cut or at a segment boundary.

```json
{
  "channel_transitions": {
    "long_cut_ms": 8000,
    "overrides": [
      {"source_ms": 32500, "effect": "colchetes"},
      {"source_ms": 48000, "effect": "none"}
    ]
  }
}
```

Choose `barras`, `pixels`, `colchetes`, `assinatura` or `none`. Use `"channel_transitions": {"enabled": false}` to disable the channel MOVs. The opening signature stays separate. Explicit choices take priority, followed by camera switches and then long cuts. Automatic clips that cannot fit are skipped. MOVs suppress overlapping `transitions_ms` dissolves. Run `plano` again after changes. The 4K rebuild verifies the approved clips in `registro.json` and applies them once. Leave them out of `overlays.json`.

## Visual Effects and Animations with HyperFrames

### Storyboard and incremental rendering

After the first assembly is approved, put `overlays.json` in its directory. See the [catalog](.agents/skills/edit-channel-video/references/catalog.md) for all six built-ins. Choose `default` or a [shared theme](editing/templates/themes/). For a custom theme save `graphics/lesson.css` beside the assembly's `overlays.json` and set `"theme": "lesson"`. Shared names take precedence. The storyboard, HTML preview and incremental render all read the same local file. Use regular files and keep paths out of the theme name.

Each item takes one timing field. `start` is in post-cut seconds, `source_ms` is in original milliseconds, and `anchor_text` locates a unique phrase in the revision-verified working transcript. The last two project through kept intervals. Resolve a missing, repeated or removed anchor before rendering. Reuse the original spec across revisions and keep durations in seconds.

```json
{
  "width": 1920, "height": 1080, "theme": "terminal",
  "overlays": [
    {"type": "chapter-pill", "source_ms": 32000, "duration": 4,
     "number": 1, "total": 2, "title": "Configuração"},
    {"type": "url-pill", "anchor_text": "documentação oficial", "duration": 5,
     "url": "example.org/docs", "sfx": "tap.wav", "sfx_db": -20}
  ]
}
```

```sh
montagem=projects/tutorial/work/assemblies/REVISION_CODE
python3 editor.py storyboard "$montagem"
python3 editor.py efeitos "$montagem" --aprovar-montagem --incremental --uhd
# Set layer to the MOV path printed by efeitos.
python3 editor.py finalizar "$montagem" "$layer" --camada-4k
python3 editor.py qualidade "$montagem" "$final" --frames
```

Inspect `storyboard.html` before rendering. Use the same 1920 × 1080 layout grid for overlays and zoom centers, even on a 480p preview. Set `final` to the delivered MP4. Pass `--overlays PATH` for a different spec. The CLI runs HyperFrames 0.9.107 via npx, or the executable specified by `HYPERFRAMES_BIN`. Keep compact beats ordered, within bounds and non-overlapping. Every MOV is checked for alpha, dimensions, fps and frame count, then reused by content hash. Moving a beat reuses its animation. A title change rerenders that clip and stream-copies the compact layer before recompositing. Reruns preserve existing hand-edited HTML.

Preview the [12 original sound cues](assets/sfx/index.html) locally. Optional `sfx` values are WAV filenames in `assets/sfx/`. `sfx_db` defaults to −18 and accepts −60 through 0. Each cue starts at its beat. Finalization mixes into mono or stereo narration, normalizes the mix and reports measured AAC loudness and peak. With no cues the original AAC is copied. To revise audio alone, pass `finalizar --overlays PATH` with the existing visual MP4. Preserve all visual settings and timing. For generated effects the associated snapshot is used by default.

`qualidade --frames` creates a hashed directory under `qc-frames/` with PNGs and a timestamped `frames.json`. Ask an independent read-only reviewer to inspect the frames before delivery. Listen to splices and check motion, privacy and subtitles during playback too. See the [review checklist](.agents/skills/edit-channel-video/SKILL.md#quality-control).

### Editable scaffold and custom renders

For custom 4K scenes use the [graphics-only workflow](.agents/skills/edit-channel-video/references/delivery.md#render-and-finalize). The MP4 instructions below apply to same-size outputs. After watching and approving the first assembly, scaffold the HyperFrames composition:

```sh
montagem=projects/tutorial/work/assemblies/REVISION_CODE
python3 editor.py efeitos "$montagem" --aprovar-montagem
cd "$montagem/hyperframes"  # On a repeat run, use the printed preview directory.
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

For 3840 × 2160 delivery from the approved 480p assembly, `finalizar --camada-4k` verifies the original media and rebuilds the screen, cameras, signature, privacy masks and effects in a single encode. The approved assembly supplies timing and edited narration. There is no intermediate Full HD video. Legacy 1080p assemblies without channel transitions retain their protected screen background for compatibility.

The 4K export skips unused camera footage across long gaps, omits screen scaling behind full-screen camera shots and runs black-frame detection on the encoded H.264 stream during export. For custom canvas or WebGL scenes, use double-resolution canvas backing buffers with the original CSS layout. Keep the approved native transparent MOV and its matching JSON together.

For vertical video, use 1080 × 1920 for the assembly and the `overlays.json` grid. The same `efeitos --incremental --uhd` and `finalizar --camada-4k` steps render a 2160 × 3840 delivery from the originals. To use the shorter caption groups reviewed on a phone, add `--legendas-revisadas "$montagem/montagem.srt"` to `finalizar`. The subtitle track and both sidecars keep the revised timings and line breaks. The text must match the approved words in order.

### Revising a 4K export

Run the same `finalizar --camada-4k` command again after a subtitle line-break, language or sound-cue change. Keep the same encoder selection. The editor hashes the camera files, opening signature, assembly and graphics layer, and checks the visual specification, composition and kept intervals. A matching verified 4K delivery supplies the video stream. The new package gets the revised text and audio, a packet-by-packet comparison of H.264 payloads and timestamps, and fresh audio and sync checks. The existing black-frame results apply to the verified identical video. An unchanged request returns the checked package. Changes to the image trigger a new encode. Existing deliveries remain intact.

For a complete independent measurement, use `qualidade "$montagem" "$final" --frames`. It reads the final MP4 and generates inspection frames. The optional frame audit runs separately from the automatic export checks. See [full-length Antigravity timings](BENCHMARKS.md#full-length-antigravity-4k-export).

To check a performance change against a previous 4K encode, run the following command with both MP4s on the same timeline.

```sh
python3 editor.py qualidade "$montagem" "$final" --comparar-video "$baseline"
```

This strict video comparison checks format, color metadata, presentation times and every decoded pixel. It reports the first differing frame, starting at zero. Use it when the two exports should produce exactly the same images. Intentional visual edits or a switch to a different encoder will usually fail this check. Audio and captions are outside this comparison. The usual audio and sync measurements still run on the new MP4.

The final video, subtitles, and QC report are written to a new folder under `deliveries/`. To measure any other MP4 (including an export with an intentional new mix), run:

```sh
python3 editor.py qualidade "$montagem" /path/export.mp4
```

Higgsfield MCP is optional and credit usage requires explicit approval for each proposed effect.

## Channel Assets & Version Management

- **Channel signature:** place the official transparent opening animation in `assets/` (ProRes 4444 with alpha).
- **Privacy** · Apply planned masks from the first assembly and verify coverage during scrolling and zooms.

### Post-export cleanup checks

`finalizar` prints a read-only report on export and on verified UHD reuse. After the audiovisual and independent reviews, complete the checklist in the delivery's `qualidade.md` and rerun the report.

```sh
python3 editor.py versoes projects/tutorial/work/assemblies
```

The inventory includes legacy folders and counts hardlinks once per revision. At three revisions the report flags the oldest for review. Above three it flags the revisions older than the newest three. Adjust this reminder with `--limite`.

Cleanup checks run even for one revision. They require a recorded review and matching SHA-256 hashes for the assembly, final MP4 and both subtitles for every delivery of that revision. Keep `delivery.json` for same-size exports and `exportacao-4k.json` for UHD. An incomplete or unverifiable delivery blocks suggestions for that revision.

Only the reproducible review proxy and complete, verified `qc-frames/<hash>/` packages count toward recoverable space. Removing a package also removes its index and breaks review links until you regenerate it with `qualidade --frames`. Preserve originals, approved montages, deliveries, project files, storyboards and HyperFrames layers, including cached MOVs. **Nothing is deleted automatically.** Each removal requires explicit approval.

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
