---
name: edit-channel-video
description: Plan, edit, review or revise Fellyph’s channel recordings with editor.py, including parallel analysis, camera sync, optional facial tracking and privacy review, subtitles, HyperFrames and version checks. Also use for YouTube copy based on a channel edit.
---

# Channel video editing

Apply the [editorial guide](../../../EDITING-GUIDE.md) and the user's directions. Run [editor.py](../../../editor.py) from the repository root using the [CLI guide](../../../README.md). Keep original media read-only and preserve the presenter's real voice, likeness and UI. Use the CLI for analysis, assembly, effects and exports.

For new landscape tutorials, use **plan approval → optimized 854 × 480 assembly → montage approval → 3840 × 2160 delivery with HyperFrames from the originals**. Skip intermediate Full HD video. Respect an explicitly requested format and keep existing approved revisions intact.

## Start at the requested stage

- **New recording** — Identify the screen capture, narration track, camera clips and project. Use lowercase English folder names with hyphens, including the project slug. Use `projects/<slug>/raw/` for originals and `projects/<slug>/work/` for all working files. Leave originals supplied elsewhere in place. Keep only reusable channel assets and templates outside `projects/`. Store one-off CSS in `$montage/graphics/`, scripts and thumbnail work in `$work/_technical/`.
- **Resume or review** — Locate the requested revision and inspect its `registro.json`, `plano-aprovado.md` and `qualidade.md`. Respect legacy `edicao/` or `projetos/` layouts. Read existing `_tecnico/`, `montagens/` and `entregas/` in place. Create new folders only with English names. For a review, report findings with timestamps and the checks actually performed. A review, version check or copy request needs no export.
- **Revision** — Use the specified approved base. Keep its cuts, narration and timing for visual changes. For changes to cuts, captions, framing or privacy, compare the working files with the approved record first. Update the plan for changes to assembly inputs. For effects alone, reuse the approved montage.
- **YouTube copy** — Go directly to [YouTube copy](#youtube-copy).

In the commands below, set `work` to the analysis folder and `rev` to the selected revision code. Use `montage="$work/assemblies/$rev"` for the **directory** containing `registro.json`. For an older assembly, set `montage` to its actual directory.

## Ask before editing

Before starting a new edit, identify the available sources and read any existing choices. **Ask both applicable questions together and wait for the answers before running analysis or editing.** Let the user choose each item independently. Adapt the following Brazilian Portuguese questions to the user's language.

1. **Quer que a câmera lateral acompanhe seu rosto ou prefere um enquadramento fixo, mais rápido?** Offer “Fixo” and “Acompanhar o rosto”. Omit this question if no side camera will be used. Both options preserve the full frame in full-screen shots.
2. **Quer que eu procure dados sensíveis na tela, na fala e nas legendas e aplique as proteções desde a prévia?** Offer “Sim, revisar e proteger” and “Não, pular a revisão de privacidade”. Recommend the review for live demos, terminals and account screens. Explain that skipping it can leave private information visible or audible.

Ask only for missing choices. Explicit directions for this recording take precedence. Carry the answers through revisions and the final export. Never infer consent from silence. Skip this intake for review-only, metadata, thumbnail, performance or maintenance tasks. On a resumed edit read `_technical/fonte.json` and the approved record first. For a requested change, update the working boolean fields and affected composition before planning again. Preserve earlier revisions.

With fixed framing, use one static portrait center per camera and skip detector runs and `face_track_x`. With tracking selected, measure motion only in planned `screen_pip` intervals. With privacy review off, skip the dedicated search, reference scan and automatic creation of new masks. Keep existing protections. Flag any obvious exposure noticed during ordinary review by timestamp and category only. Keep known spoken secrets out of audio and captions. State that the dedicated review was skipped.

## Analyze and audit the recording

For new recordings pass the answers to `analisar`. The example assumes fixed portrait framing and privacy review enabled. Substitute the actual choices. Omit `--cameras` and `--rastreamento-facial` for a screen-only project.

```sh
work=projects/tutorial/work
python3 editor.py analisar projects/tutorial/raw/screen.mkv "$work" --perfil Educational \
  --cameras projects/tutorial/raw/camera.MP4 --rastreamento-facial nao --privacidade sim
```

When a duration is specified, pass `--duracao-alvo-ms` for that clip and check the difference in the plan. Use repeated `--termo-legenda` options for public names to keep together. If advising on capture, check small labels at phone size and dismiss floating player controls before recording.

### Prepare the plan in parallel

- Supply **all cameras once**. The editor runs source hashing, transcription, pause detection and camera sync concurrently. It stores sync results in `composition.json`. Inspect offsets, drift, correlation and warnings. Avoid repeating `sync`. The flags record the choices in `_technical/fonte.json` and the plan. The later visual passes still require the editor's attention.
- Speech recovery needs both words and pauses. After analysis, review grouped splice windows alongside the screen and narration. During that review, prepare slide bounds, camera coverage and any enabled tracking or privacy references independently. Keep measurements on the source clock in separate technical files. Merge them once into the working composition, with a single writer for each project file.
- Check privacy coverage on the retained footage only after decisions, masks and layouts are stable, when requested. Recheck changed inputs before presenting the plan. Keep both approval gates.
- Read `_technical/analysis-timings.json` for start offsets, elapsed seconds and total analysis time. Never sum concurrent durations. The `revisao_inicial` section compares individual and grouped playback lengths. Recalculate with `revisar --listar-janelas` after decisions change. Keep separate entries in `_technical/timings.md` for review, tracking, privacy, approval waits, rendering and QC. Include the revision, encoder and cache use when known. Report unmeasured intervals as unknown. Use `--sequencial` for comparison or storage contention.

`analisar` creates a **new** directory. Resume an existing analysis in place. Choose `Educational`, `Dynamic` or `Reels` for the requested pacing. For multiple audio tracks specify `--audio N` using the zero-based **audio** index. Language defaults to `pt`, with `--idioma en` or `--idioma auto` available. Use the original screen narration throughout, including camera shots. Reserve the 16 kHz WAV for transcription. The camera audio is for sync only.

Check the start, middle and end against audio immediately. For new analyses, add public project terms with `--vocabulario "Antigravity CLI, GitHub"`. Keep `_technical/words-initial.json` local. Inspect every interval in `_technical/recovery.json` and both boundaries. The editor retries long markers, gaps and stretched words with non-silent audio. Verify proposed words in `transcricao.json` and resolve failed or uncertain intervals manually. Check real music, typing and quiet on-screen actions. Use `--sem-recuperacao` for a single-pass baseline. Never overwrite manual decisions or an approved transcript with a fresh analysis.

Run `python3 editor.py revisar "$work"` for local playback, synchronized words, timestamped notes and cut toggles. Reopen with `"$montage"` or a delivery directory for post-cut timing. A save changes only working decisions. Re-run the checks and approval flow after every change. Notes stay local and must omit private values. Whisper switches to CPU for the rest of the analysis on a recognized GPU initialization or allocation error. Check `whisper` in the analysis timings and use `--cpu` for explicit CPU runs. For a difficult opening with a long pause, try `--reiniciar-apos-pausa` on a separate analysis. Check both sides of the restart and all recovery intervals before using the transcript.

First watch and listen continuously with markers, including material outside suggestions. Press N to take a timestamped note. In Decisões use grouped windows for follow-up checks. Each candidate keeps its own index, decision and rationale. Use C or P with a decision focused, then enter its justification. Use Ouvir junção to preview a single splice and check it again on the rendered montage. `revisar "$work" --listar-janelas` prints only timing and indices. The default `--contexto-ms 2000` applies on each side.

Before proposing cuts, listen across both boundaries of each candidate and watch the corresponding screen interval. Compare speech, transcript and visible actions. If the media cannot be checked, identify the unverified intervals and leave decisions open.

### Presenter, voice and pacing

- Keep a mirrored presenter thumbnail visible while showing GitHub and demonstrating the application, including tab changes and loading screens. Explicit full-camera time ranges take priority. For a fixed portrait, sample the extremes of the presenter's movement and allow room on both sides. If the interface fills the width, use the separate right column described in [composition](references/composition.md).
- Add a brief visual dissolve when switching between screens or between camera and screen. Mark the first incoming frame in `composition.json` using `transitions_ms`. Use the source clock and verify each transition in the first assembly and the final export. Keep the narration, captions and duration unchanged. Skip ordinary scrolling, typing, cuts within the same view and camera-file boundaries with no visual change.

- Keep the presenter's real camera visible throughout every slide, including diagrams, concepts, transitions between slides and camera-file boundaries. Use a large mirrored portrait on the right. Fill the available column while leaving the text, graphics and subtitle area clear. Measure the layout and check each distinct slide as described in [composition](references/composition.md).
- Use only the selected screen-capture narration across the entire program. Check for duplicate tracks and audible room reflections. When reducing room echo, compare quiet consonants, breaths and phrase endings at matched loudness. For quiet reverb tails the CLI supports `"reduzir_eco": true` in `_technical/fonte.json` before planning. Recheck the sound after normalization.
- Scan the whole narration for stretched thinking sounds such as “ahhh”, “ééé” and “umm”, repeated articles, pronouns and false starts, including those omitted by Whisper. Listen in context to tell a hesitation from a meaningful vowel, emphasis, a question or a technical name. Keep the clean take, trim between words, leave natural breathing room and audition the splice. Document any hesitation kept to protect speech or a visible action.

1. Correct words, names, technical terms and word boundaries in `_technical/transcricao.json`. Use original recording milliseconds. Recheck candidate boundaries after corrections.
2. Keep the last complete, accurate take and any unique material from previous attempts. Listen for missed fillers such as isolated “né”. Preserve genuine questions and names like “Neon”. Keep reading time, natural breaths, clicks, typing, transitions and visible results needed to follow the demo.
3. In `decisoes.json` resolve each candidate with `cortar` or `preservar`. Record `motivo`, `confianca`, `impacto` and a specific `justificativa`, including why each retained pause matters. Consolidate overlapping cuts, cut between words and keep speech out of `pausa` cuts. For noise over a useful action, use `tipo: atenuação` with `decisao: atenuar` and negative `ganho_db`.
4. **When privacy review is enabled**, apply the [visibility rules](#visibility-rules) when checking screen changes, terminals, settings, logins, notifications and spoken content. Log only the interval, region, data category and treatment. Locate spoken secrets before redacting the reviewed transcript. Plan a synchronized cut between words, using a non-pause decision for speech. If that loses an essential action, look for a safe alternate take. The CLI has no true mute. If no safe edit preserves the action, flag the conflict and leave it open. Always keep raw analysis local and exclude secrets from reports, subtitles, overlays and chat.
5. Before generating the plan, use the [composition instructions](references/composition.md) for sync, layout, side-camera face centering, menu bar crop, opening signature and localized blurs. Set `"preview_height": 480` in `composition.json` for landscape tutorials, including screen-only recordings. Keep the full camera frame in every `fullscreen_cam` shot. Apply face-centered cropping only to `screen_pip`. All privacy protections must be effective in `montagem.mp4`.

### Visibility rules

- **Slides.** Leave the prepared slide content visible, including example emails, machine names, URLs and terminal examples. Check separately for incidental notifications, account menus or other live content that appears over the slides.
- **Live demos.** Show the machine name and remote session addresses when the presenter confirms they are temporary and safe to display for that recording. Apply this across scrolling, selections and reconnections. In a shell prompt, mask only the private username if the machine name can be shown.
- **Private data.** Continue protecting real account emails, credentials, tokens and unrelated private data. Mask uncertain personal identifiers unless the presenter confirms they can be shown.

## Present the plan and wait for approval

Check [disk usage](#versions-and-disk-space) and run both commands after the last edit. When the requested privacy review has references, use the reference-aware helper below in place of the first command. Resolve validation errors before presenting the plan.

```sh
python3 .agents/skills/edit-channel-video/scripts/check_plan.py "$work"
python3 editor.py plano "$work"
```

The default helper checks decisions and geometry and maps cut and blur times without printing speech. **Only for the requested privacy review**, inspect moving private fields through scrolls, reloads, terminal and app switches. For known patterns use the [local reference format](../../../README.md#visual-privacy-check) on macOS and run the visual check after each mask or timeline change.

```sh
python3 .agents/skills/edit-channel-video/scripts/check_plan.py "$work" --referencias "$work/_technical/privacy.json"
```

Check flagged source frames and neighboring frames, adjust masks and rerun. Missing matches, incomplete scans or unsupported layouts require manual inspection. Report only times and categories. A clear scan covers only supplied patterns at the sampled horizontal position and scale. Still check the whole screen and narration, inspect the rendered MP4 and retain independent review.

`plano` alone accepts pending decisions and regenerates `plano.md`. Keep supplemental review notes separately in `work/` and associate them with the printed revision.

Present the updated plan with the revision code, original and estimated durations, percentage reduction, source cut ranges, time removed, resulting splice times, adjacent safe words, reasons, confidence and continuity impact. Include retained pause reasons, framing choices, the two selected options, sanitized findings and any skipped checks. Record actual coverage separately from what was requested.

**Wait for explicit user approval of that plan before the first assembly.** If metadata, transcript, decisions or composition change the code, regenerate and present the updated plan for approval. Reuse approval already given for the unchanged revision.

## Assemble and review

```sh
python3 editor.py montar "$work" --aprovar "$rev"
montage="$work/assemblies/$rev"
```

Reuse an existing matching assembly. Verify the 854 × 480 review file, cuts, narration, framing and masks. Check fine details against the originals. Complete [quality control](#quality-control) and deliver links to `montagem.mp4`, `legendas.srt`, `legendas.vtt` and `qualidade.md`. Keep `registro.json` and `plano-aprovado.md` with the revision.

Use the player’s 360 px preview and review captions to check vertical titles, line breaks and face clearance. Review the strongest lean in fixed framing and both sides of each camera transition. Validate the planned screen zooms against protected UI. For approved timing and line-break revisions pass `--legendas-revisadas` to `finalizar` with an SRT that preserves every approved word. See the [caption and screen zoom workflow](../../../README.md#caption-timing-mobile-review-and-screen-zooms).

**Review the assembly visually and wait for the user's approval of the montage before creating overlays or running `efeitos`.** Plan approval covers assembly only. After approval, follow [HyperFrames and delivery](references/delivery.md) on this same revision. Render the graphics with `efeitos --aprovar-montagem --incremental --uhd` and pass the MOV to `finalizar --camada-4k`. Never rerun `montar` just to increase resolution or use the preview as a picture source. Space interventions every **1 to 2 minutes**, aligned with narration. Use Higgsfield MCP only for a clear benefit. Present each proposed effect's purpose, model and cost and wait for authorization before spending credits.

### Optional 3D animation

Use local 3D animation when requested or when depth and movement help explain a concept. A brief cue can highlight a command or change of state. For a diagram that explains a whole slide, the animation can fill the diagram area from the slide entrance to the next slide. Match changes in the scene to the narration. Keep the presenter, essential text, real controls, results and subtitle area clear. Follow the [3D workflow](references/delivery.md#optional-3d-scenes) for rendering and checks.

## Quality control

Review every assembly and final export. Set `video` to the actual MP4 and run the following command. Pass `--overlays` for a nonstandard spec.

```sh
python3 editor.py qualidade "$montage" "$video" --frames
```

**Before delivery, dispatch a fresh read-only verifier subagent** who did not author the edit. Give it the returned directory, the visibility rules, and the framing and layout requirements. Have it inspect every PNG listed in `frames.json`, including mask edges and visible-screen intervals, camera changes, opening signature and animation samples. Request timestamped findings about disclosure, clipping, face position and subtitle clearance, plus coverage and unresolved checks. Never include secret values. If an independent review is unavailable or incomplete, flag it as pending and withhold delivery. Resolve issues, regenerate samples for changed media and repeat the independent check. Still samples cannot verify moving masks, audio or caption timing.

Read `qualidade.md` and record manual results there. For another export run `python3 editor.py qualidade "$montage" "$video"` with `video` set to the exported MP4. This prints a report. Automatic measurements leave audiovisual checks open.

- Check every rapid or short caption in context. Review each screen zoom at entry, hold, pan and exit with masks and portrait visible. Use `qualidade --guia-silencioso` only for a requested silent voice-over guide.
- Verify resolution, aspect ratio, separate track start times and durations, sync within the reported tolerance, loudness near −14 LUFS and true peak at or below −1 dBTP. Investigate black frames and pauses above threshold.
- Listen across every splice and watch lip sync, UI continuity and results. Check subtitle wording, timing and readability. Verify the approved audio is unchanged on visual revisions. For requested SFX mixes, listen to each cue against the original narration and recheck AAC loudness, true peak and sync.
- Inspect signature entrance, full banner and exit. Compare full-screen shots with the uncropped camera source, including the chin and headroom. Check camera switches, side-camera face position and orientation, effect entrances and exits, the frame before the closing switch, the first closing frame and the last frame.
- Give reviewers the selected scope. Inspect every existing protection at entry, throughout motion and at exit. With privacy review enabled check image, audio and captions for other exposures. Otherwise skip the dedicated search and mark it as skipped. Log sanitized results, flag incidental exposures and report any pending checks.

## Versions and disk space

Run `python3 editor.py versoes "$work/assemblies"` when planning if either assembly folder exists, after assembly and after completing final QC. `finalizar` prints a read-only check on export and on UHD reuse. Complete the checklist in the delivery's `qualidade.md` only after the actual reviews. Then rerun `versoes` to check the receipts and estimate recoverable space.

Count a montage and its nested deliveries as one revision, including legacy folders. At three revisions, flag the oldest for review. Above three, flag those older than the newest three. Record the approved base for each visual revision. Report only the verified review proxy and complete QC frame packages listed by the command as cleanup candidates. Removing a package also removes its frame index and affects links from review notes. Preserve originals, approved montages, delivery folders, captions, reports, plans, transcripts, graphics, storyboards and HyperFrames layers, including MOVs in the cache. **Delete only files explicitly authorized by the user.**

## YouTube copy

Use the requested delivery's reviewed subtitles and verify names, actions, results and chapter timestamps against the video. Label script-only copy as a draft. Default to Brazilian Portuguese unless requested otherwise. For titles, offer three options emphasizing task, result and feature, and recommend one. Give only the strongest if asked for one. For descriptions, open with the viewer outcome, summarize demonstrated steps in the presenter's voice and include supplied public links. Deliver in chat or save `youtube.md` in the requested revision when a file is requested.
