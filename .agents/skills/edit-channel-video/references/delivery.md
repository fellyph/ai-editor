# HyperFrames and delivery

Start from the visually reviewed, user-approved `$montage/montagem.mp4` and its `registro.json`. Keep the approved media intact. The copy inside `hyperframes/` may be a hardlink to the original.

## Plan overlays

For portrait 4K, use **1080 × 1920** for the approved assembly and the `overlays.json` grid. Omit `preview_height`. The incremental render uses `portrait-4k` for the **2160 × 3840** delivery. Check title width, captions and the opening label on a phone.

For landscape 4K, write `$montage/overlays.json` on the **1920 × 1080 layout grid**. Convert positions and sizes measured on the 480p preview with `x × 1920/854` and `y × 1080/480`. Use grid pixels for rings and zoom centers. Verify them against original detail. Give each beat a duration in seconds and exactly one of `start` (seconds after cuts), `source_ms` (original milliseconds) or `anchor_text` (unique phrase in the approved transcript). Recheck placement after cuts. See the [HyperFrames catalog](catalog.md) for styling, sound and timing. Check that each overlay ends within the montage. Time interventions to speech every **1 to 2 minutes**, adjusted for shorter recordings. Keep the opening signature, side camera, controls, cursor, results and bottom subtitle area clear. Match the slide palette and check contrast.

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

Keep graphics clear of the [channel transitions](composition.md#screen-changes-and-camera-transitions) listed in `registro.json` under `transicoes`. The preview already includes them and `finalizar --camada-4k` reuses the approved MOVs. Leave them out of `overlays.json`.

## Optional 3D scenes

- Inspect the approved montage frame by frame at both ends of a slide. Record the first visible frame and the first frame of the following slide. Use the difference divided by the montage frame rate for a full-slide effect. Keep short cues tied to the relevant phrase. Count a sustained scene as one intervention and avoid stacking unrelated cues over it.
- Measure the relevant diagram area in output pixels. Replace its icons and arrows together, retaining their meaning and labels. Leave the slide title, supporting text, presenter and subtitle area readable. Never replace a live demonstration with invented UI.
- Build original geometry with perspective, lighting and restrained motion, for example with local Three.js inside the HyperFrames scaffold. Drive it from a seekable timeline so a frame looks the same when previewed or rendered out of order. Use the slide palette. For long scenes, change the focus at spoken milestones such as connection, authentication and reply.
- Use a supported overlay type for scheduling. Store custom scene data such as bounds and narration beats in the revision's JSON. The scaffold does not render custom fields automatically. Read them from that JSON when adapting the generated clips. Keep the editable scene files and the exact spec with the revision.
- Preview the entrance, each change of state and the exit over real footage at delivery size. Check for clipped geometry, moving elements crossing text, exposed original icons and spill onto the next slide. A hard slide change can cut directly from the last animated frame.

## Render and finalize

After montage approval, use the built-in graphics workflow for ordinary interventions. Inspect `storyboard.html` at full size before rendering. For custom 3D scenes use the editable scaffold below and review the actual scene.

```sh
python3 editor.py storyboard "$montage"
python3 editor.py efeitos "$montage" --aprovar-montagem --incremental --uhd
# Set layer to the exact MOV path printed above.
python3 editor.py finalizar "$montage" "$layer" --camada-4k
```

Keep the approved montage and its record in place. The editor checks source hashes, rebuilds the picture directly from the original screen and camera files, applies the approved cuts, crop, blurs, portrait and signature, and composites the native 4K layer in the same encode. The preview supplies timing and approved AAC narration. Never upscale the preview or create an intermediate Full HD video. If an original fails verification, restore the approved file or revise the plan. Re-run effects after edits to reuse unchanged transparent clips. Prefer `--encoder libx264` when output size matters. `auto` tries VideoToolbox on macOS and falls back to software.

For custom HTML, run `python3 editor.py efeitos "$montage" --aprovar-montagem`. Use the printed scaffold directory. Repeated scaffolds preserve hand-edited files. Add `--burn-subtitles` only on explicit request.

Keep the native 4K layer and its matching spec for subsequent subtitle or audio revisions. With the same encoder, `finalizar --camada-4k` can verify and copy the existing 4K video. It checks the decoded AAC samples and their timing against the measured track before publication. For an optimization that should preserve every pixel, verify the result with `python3 editor.py qualidade "$montage" "$final" --comparar-video "$baseline"` using the previous UHD MP4. This video comparison is separate from editorial and privacy review.

From the repository root, set `hf` to the printed scaffold folder and `fps` to the measured montage rate. Lint and inspect the preview before rendering. Stop the preview when done.

```sh
(cd "$hf" && npx hyperframes@0.9.107 lint)
(cd "$hf" && npx hyperframes@0.9.107 preview)
```

For custom scenes keep the original montage times in `$spec`. In the scaffold, remove the base video and audio, set a transparent background and place the clips consecutively in spec order. Match the root duration to the sum of their frame counts divided by the frame rate. The layer must contain exactly the sum of `round(duration * fps)` for the individual clips. Check alpha, frame rate and dimensions before applying the layer. The example uses landscape 3840 × 2160. For 2160 × 3840 use `--resolution portrait-4k`.

```sh
(cd "$hf" && npx hyperframes@0.9.107 render --fps "$fps" --resolution 4k --format mov --output graphics.mov)
python3 editor.py finalizar "$montage" "$hf/graphics.mov" --overlays "$spec" --camada-4k
```

Check the frame count and rate against the approved preview. Inspect the 4K masks, animation transitions and signature at native size. The CLI copies approved AAC audio unless explicit WAV cues request a new mix, generates SRT/VTT sidecars and embeds selectable `mov_text` when cues exist. Subtitle language defaults to `por`. Pass `--idioma-legenda eng` for English. Check for duplicate captions during playback when burning subtitles. Use the [same-size workflow](../../../../README.md#editable-scaffold-and-custom-renders) only for an explicitly requested export at the assembly resolution.

Use the printed `$montage/deliveries/<hash>/` destination. Complete [quality control](../SKILL.md#quality-control), recheck disk usage and deliver links to `final.mp4`, both sidecars and `qualidade.md`. Report any remaining limitations.
