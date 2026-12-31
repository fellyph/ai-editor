# HyperFrames catalog

Use one idea per beat. Match the slide and keep the side camera, controls and bottom subtitle area clear. Use short, spoken wording.

Set `theme` to a shared name such as `default`, `terminal` (monospaced green) or `studio` (indigo and amber). For a custom theme save `$montage/graphics/lesson.css` and set `"theme": "lesson"` in `overlays.json`. Use a regular file and a distinct name. Shared names take precedence. Keep project files and symlinks out of `editing/templates/themes/`.

| Type | When to use it | Required content |
|---|---|---|
| `chapter-card` | Topic transition with room on the left | `title`, `number`, `total`, optional `subtitle` |
| `chapter-pill` | Small top-center progress marker | `title`, `number`, `total` |
| `url-pill` | Spoken public URL | `url`, optional `highlight` and `position` |
| `ui-zoom` | Control or command | `ring` with `x,y,w,h`, optional `label` |
| `progressive-list` | Steps revealed with speech | `title`, `items` of `label` and `delay` in seconds |
| `comparison-card` | Two options discussed together | `columns` of `heading` and `points` |

For each item supply `duration` in seconds and choose exactly one clock. `start` uses montage seconds. `source_ms` uses original milliseconds. `anchor_text` locates a unique phrase ignoring punctuation and case. A removed start, missing or ambiguous phrase, or changed working transcript requires review. Use `source_ms` to identify a specific take. Keep compact beats ordered and separate. A real camera zoom is prohibited. Use the optional compact-layer `zoom` tuple only on a full-screen interface.

Use the [local sound library](../../../../assets/sfx/index.html) for optional accents. Try `tap.wav` for a click, `confirm.wav` after a result or `brush.wav` on a transition. Omit sound by default. Keep `sfx_db` low (default −18 dB, allowed −60 to 0). Check the final AAC against −14 LUFS and −1 dBTP. Preserve the approved voice and leave real UI audio audible.

Inspect the midpoint previews and the actual animated entrance and exit. The JSON renderer handles the six built-ins. Preserve hand-authored scripts and scenes separately.
