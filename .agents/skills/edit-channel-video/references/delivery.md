# HyperFrames and delivery

Start from the visually reviewed, user-approved `$montage/montagem.mp4` and its `registro.json`. Keep the approved media intact. The copy inside `hyperframes/` may be a hardlink to the original.

## Plan overlays

Write `$montage/overlays.json`. Use the actual montage dimensions, **seconds after cuts** for `start` and `duration`, and output pixels for rings. Check that each overlay ends within the montage. Time interventions to speech every **1 to 2 minutes**, adjusted for shorter recordings. Keep the opening signature, side camera, controls, cursor, results and bottom subtitle area clear. Match the slide palette and check contrast.

```json
{
  "width": 1920,
  "height": 1080,
  "overlays": [
    {"type": "url-pill", "start": 24.5, "duration": 5, "url": "example.org/docs", "position": "top-left"},
    {"type": "ui-zoom", "start": 106, "duration": 3, "ring": {"x": 180, "y": 260, "w": 220, "h": 52}, "label": "Salvar"},
    {"type": "progressive-list", "start": 190, "duration": 6, "title": "Etapas", "items": [{"label": "Configurar", "delay": 0}, {"label": "Testar", "delay": 2}]}
  ]
}
```

Choose from the [supported types](../../../../editing/overlays.py).

- `url-pill` shows spoken public URLs, domains, parameters and community links. Verify spelling and exclude private addresses or tokens.
- `ui-zoom` draws a focus ring with an optional label over the relevant control, flag or output. The built-in effect leaves the video scale unchanged.
- `progressive-list` reveals steps as spoken. Set each `delay` in seconds from the overlay start.
- `chapter-card` and `chapter-pill` take `number`, `total` and `title`. The card accepts `subtitle`. Use them at topic changes.
- `comparison-card` takes `columns` with `heading` and a list of `points` per column. Use it for comparisons the presenter actually makes.

## Render and finalize

```sh
python3 editor.py efeitos "$montage" --aprovar-montagem
```

Add `--burn-subtitles` only on explicit request. `efeitos` scaffolds once. For a revision, preserve prior work. If `hyperframes/` already exists, changing the JSON alone will not refresh its HTML. Generate a fresh scaffold in a temporary directory under `work/` with a copy of `registro.json`, a hardlink to the unchanged `montagem.mp4` and the revised `overlays.json`. Keep the revised spec associated with the delivery. Finalize against the original approved montage directory.

From the repository root, set `hf` to the scaffold's `hyperframes/` folder, `fps` to the measured montage rate and `render` to a fresh filename such as `version-with-effects-02.mp4`. Lint and inspect the preview before rendering. Stop the preview when done.

```sh
(cd "$hf" && npx hyperframes@0.9.107 lint)
(cd "$hf" && npx hyperframes@0.9.107 preview)
```

```sh
(cd "$hf" && npx hyperframes@0.9.107 render --fps "$fps" --output "$render")
python3 editor.py finalizar "$montage" "$hf/$render"
```

Check the rendered video matches the approved timing to within one frame. For a requested final without effects, pass `"$montage/montagem.mp4"` as the second argument to `finalizar`. The CLI copies approved AAC audio, generates SRT/VTT sidecars and embeds selectable `mov_text` when cues exist. Subtitle language defaults to `por`. Pass `--idioma-legenda eng` for English. Check for duplicate captions during playback when burning subtitles.

Use the printed `$montage/deliveries/<hash>/` destination. Complete [quality control](../SKILL.md#quality-control), recheck disk usage and deliver links to `final.mp4`, both sidecars and `qualidade.md`. Report any remaining limitations.
