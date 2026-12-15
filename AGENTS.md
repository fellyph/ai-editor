# Video Editing Instructions

The editorial style guide for this repository is [EDITING-GUIDE.md](EDITING-GUIDE.md). Apply it to every recording alongside any user-specific instructions. Local CLI commands are documented in [README.md](README.md).

When editing or re-editing channel videos, use the [channel video editing skill](.agents/skills/edit-channel-video/SKILL.md). It covers the animated opening signature (`assets/channel-signature-fellyph-cintra.mov`), sensitive-data blur, 4K face centering for the side camera, HyperFrames retention animations, and the three-version rolling disk-space check.

- Treat source recordings (kept under `projects/<slug>/raw/`) as read-only media. Store analyses, `composition.json`, `overlays.json`, and builds under `projects/<slug>/work/` using `_technical/`, `assemblies/<revision>/` and nested `deliveries/<hash>/`. Read legacy `edicao/`, `_tecnico/`, `montagens/` and `entregas/` in place.
- Use `editor.py` commands (`analisar`, `sync`, `plano`, `montar`, `efeitos`, `finalizar`, `qualidade`, `versoes`) instead of ad-hoc FFmpeg or HTML boilerplate.
- Before proposing cuts, audit splices in audio and watch the screen recording across the relevant intervals. Compare transcript, audio, and visual state, and correct words and timestamps in `_technical/transcricao.json`. For retakes, keep the last complete, accurate take along with any unique information from earlier takes.
- Document cut decisions, preserved pause reasons, and sensitive-data findings (without raw secrets). Present the updated plan and wait for explicit approval before executing the first assembly.
- Encode multi-cam framing, 4K face centering for the side camera, macOS menu bar cropping, the opening signature (`assets/channel-signature-fellyph-cintra.mov`), and localized privacy blurs in `composition.json` so `editor.py montar` applies them in `montagem.mp4`. Keep the full camera frame without zoom or cropping in every `fullscreen_cam` segment. Remove spoken sensitive data from audio and subtitles.
- Deliver the first assembly with sidecar subtitles and QC report, and review it visually before generating HyperFrames overlays (`overlays.json`) every **1 to 2 minutes** without covering the side camera or subtitle safe zone.
- Use Higgsfield MCP only when generative animation adds real value. Present purpose, model, and cost, and wait for authorization before spending credits. Always preserve the presenter's real voice, likeness, and real UI.
