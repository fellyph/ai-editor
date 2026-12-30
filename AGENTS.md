# Video Editing Instructions

The editorial style guide for this repository is [EDITING-GUIDE.md](EDITING-GUIDE.md). Apply it to every recording alongside any user-specific instructions. Local CLI commands are documented in [README.md](README.md).

When editing or re-editing channel videos, use the [channel video editing skill](.agents/skills/edit-channel-video/SKILL.md). Before a new edit ask together about optional side-camera face tracking and a dedicated privacy review. Wait for the applicable answers, reuse existing choices and record them per project. Run `analisar --cameras` with all available cameras for parallel analysis.

When creating or reviewing YouTube thumbnails, including standalone thumbnail requests, follow the [channel thumbnail guidelines](EDITING-GUIDE.md#13-youtube-thumbnails).

- Treat source recordings (kept under `projects/<slug>/raw/`) as read-only media. Store analyses, `composition.json`, `overlays.json`, and builds under `projects/<slug>/work/` using `_technical/`, `assemblies/<revision>/` and nested `deliveries/<hash>/`. Read legacy `edicao/`, `_tecnico/`, `montagens/` and `entregas/` in place.
- Use English folder names and lowercase hyphenated project slugs. Keep only reusable resources outside `projects/`. Store custom themes in the assembly's `graphics/` directory and recording-specific scripts and thumbnail work under `work/_technical/`.
- Review the read-only report from `finalizar`. Complete the delivery QC checklist after the actual reviews and run `versoes` again. Report recoverable space and candidate paths. Only remove files with explicit user approval.
- Use `editor.py` commands (`analisar`, `sync`, `plano`, `montar`, `efeitos`, `finalizar`, `qualidade`, `versoes`) instead of ad-hoc FFmpeg or HTML boilerplate.
- Before proposing cuts, audit splices in audio and watch the screen recording across the relevant intervals. Compare transcript, audio, and visual state, and correct words and timestamps in `_technical/transcricao.json`. For retakes, keep the last complete, accurate take along with any unique information from earlier takes.
- Document cut decisions, preserved pause reasons, and sensitive-data findings (without raw secrets). Present the updated plan and wait for explicit approval before executing the first assembly.
- For landscape tutorials, set `"preview_height": 480` in `composition.json` before planning. Review the optimized 854 × 480 assembly and wait for montage approval. Render HyperFrames in 4K and finalize that revision at 3840 × 2160 from the originals. Skip the intermediate Full HD assembly.
- Encode multi-cam framing, the selected fixed or tracked side portrait, macOS menu bar cropping, the opening signature (`assets/channel-signature-fellyph-cintra.mov`) and applicable privacy masks in `composition.json` from the first assembly. Keep the full camera frame without zoom or cropping in every `fullscreen_cam` segment. When privacy review is skipped, retain existing safeguards, flag incidental exposures without revealing values and keep known spoken secrets out of audio and subtitles.
- Deliver the first assembly with sidecar subtitles and QC report, and review it visually before generating HyperFrames overlays (`overlays.json`) every **1 to 2 minutes** without covering the side camera or subtitle safe zone.
- Use Higgsfield MCP only when generative animation adds real value. Present purpose, model, and cost, and wait for authorization before spending credits. Always preserve the presenter's real voice, likeness, and real UI.
