# Composition before plan approval

Work in `$work/composition.json`. Use the same screen recording clock for `decisoes.json`, `segments` and `blurs`. Their times are **integer source milliseconds**. The renderer maps retained intervals to montage time. For a user timestamp on an existing delivery, walk `registro.json` → `mantidos` in order. Subtract each kept duration until the target falls inside a span, then add the remainder to that span's source start.

## Align cameras

For a new edit pass all cameras to `analisar --cameras` and use the measured offsets in `composition.json`. Use `python3 editor.py sync "$work" projects/tutorial/raw/camera.MP4` for later alignment with **all** camera paths in one call. Inspect existing settings first. Sync replaces the camera list and keeps `face_center` for matching IDs. It derives IDs from file stems. Check for duplicate stems and review offsets, drift, correlation and warnings.

- Camera time equals screen time minus `offset_ms`. Check each kept camera segment falls within the clip. Verify lip sync near the start, middle and end. The renderer applies the offset only. Resolve drift before relying on a shot.
- For a fixed `screen_pip`, choose a static `face_center` as `[cx, cy]` in native camera pixels from representative frames or use the frame center. Skip automated detection and trajectory calculation. Check the framing visually. With tracking enabled, use the center as a starting point for the measured trajectory.
- Open and close on `fullscreen_cam`. Show the entire camera image in its original orientation throughout every full-screen shot. The default `"framing": "fit"` scales the whole frame proportionally and pads mismatched aspect ratios. Even a camera shared with `screen_pip` ignores `face_center` while full-screen. Use the requested closing switch time or the transition to the sign-off. Preserve screen narration through the last sentence. If there is no usable camera, use the actual available footage and disclose the limitation.

## Frame slides

Map the entire deck to contiguous `screen_pip` segments, with a matching synchronized camera for each clip. Keep the portrait on screen during explanations and changes of slide. Reserve full-screen camera shots for passages outside the deck. Check the last frame of each camera file and the first frame of the next. If coverage is missing, report the gap.

Measure the rightmost text, diagrams, footer and cursor positions after cropping and scaling. Use the largest consistent portrait that fits the free column, leaving clear margins and space for subtitles. For a deck with about 600 px free on the right at 1920 × 1080, try `"pip_size": [570, 760]` with `"pip_corner": "bottom_right"`. Recalculate for other layouts. Inspect the presenter's headroom, chin and gaze on every distinct slide and across posture changes. Adjust the card or reserve a separate column if it would cover content.

Only when the user selected tracking, add `"face_track_x": [[10000, 2020], [12000, 2200]]` to that camera using measured positions. Points pair ascending source screen milliseconds with the horizontal face center in original camera pixels. The renderer interpolates between points during `screen_pip`. Smooth small movements, preview both extremes and check the framing across cuts. Keep the vertical center in `face_center`.

## Configure the first assembly

For a new landscape project keep a single 1920 × 1080 coordinate grid in `output` and set top-level `preview_height` to 480 before plan approval. A new `sync` configuration sets this for tutorials. For screen-only work create the composition explicitly. Keep the same grid, frame rate, masks and camera timing through delivery. The grid defines positions only. No Full HD assembly is needed.

The editor renders a lightweight 854 × 480 review using the optimized blur groups and camera seeks. It rounds mask edges outward and scales portrait size, margin and blur strength for each output. Measure masks and portrait sizes on the grid, with crop, face center and tracking measured in original pixels. Inspect small text and privacy details on the original and again in the 4K export.

Adapt this example for a 60-second recording, a 1920 × 1120 screen and a separate 4K camera. Keep the actual sync results. Measure all sample coordinates and times again for the recording.

```json
{
  "preview_height": 480,
  "output": {"width": 1920, "height": 1080, "fps": 30},
  "screen_crop": {"x": 0, "y": 40, "w": 1920, "h": 1080},
  "signature": {"enabled": true, "path": "assets/channel-signature-fellyph-cintra.mov", "duration_s": 8},
  "cameras": [
    {"id": "camera", "path": "projects/tutorial/raw/camera.MP4", "offset_ms": 0, "face_center": [1920, 980]}
  ],
  "segments": [
    {"start_ms": 0, "end_ms": 10000, "layout": "fullscreen_cam", "camera": "camera", "framing": "fit"},
    {"start_ms": 10000, "end_ms": 38000, "layout": "screen_pip", "camera": "camera", "pip_corner": "bottom_right", "pip_size": [570, 760]},
    {"start_ms": 38000, "end_ms": 52000, "layout": "fullscreen_screen"},
    {"start_ms": 52000, "end_ms": 60000, "layout": "fullscreen_cam", "camera": "camera", "framing": "fit"}
  ],
  "blurs": [
    {"start_ms": 12400, "end_ms": 17200, "x": 80, "y": 100, "w": 320, "h": 48, "sigma": 20, "reason": "Personal email"}
  ]
}
```

- Use even output dimensions. Relative asset paths resolve from the repository root. Overlay the [official alpha signature](../../../../assets/channel-signature-fellyph-cintra.mov) once, bottom left, from the first **montage** frame for eight seconds. Keep narration immediate and subtitle space clear. Check the input for an existing signature. When rebuilding from unsigned originals, include the signature even if the previous output was signed.
- Use non-overlapping segments. Gaps show `fullscreen_screen`, including gaps at the beginning or end. `screen_pip` mirrors only the portrait camera. Choose `top_right` or `bottom_right` and switch to `fullscreen_screen` for terminals or controls the card would obscure.
- `screen_crop` uses **source screen pixels**. Crop out the macOS menu bar while preserving app controls. Omit the crop when unnecessary.

## Screen changes and camera transitions

Keep the mirrored thumbnail on GitHub and throughout the application demo. Use `pip_corner: "bottom_right"` or `"top_right"` over unused space. When controls extend to the edge, use `"side_right"` to fit the entire screen beside a fixed camera column. Try `pip_size: [344, 220]` on the 1920 × 1080 grid for a wide shot. Check headroom, both lateral extremes, the active controls and the caption area. Switch to the complete uncropped camera for the user's specified full-screen intervals.

Set a sorted top-level list of unique source times in milliseconds, for example `"transitions_ms": [8000, 32500]`. Mark the first retained incoming frame of each distinct app, page or camera change. Translate user times from the approved montage through `registro.json` and its `mantidos` intervals first. If a change occurs inside a cut, use the next retained instant. Keep at least 200 ms between consecutive transitions after cuts. Skip scrolling, typing, same-view edits and uninterrupted camera-file changes.

The editor blends successive frames for about 200 ms after each marked switch. It applies the transition after privacy masks and before the signature on the 480p preview and the 4K rebuild. Audio, captions and frame counts keep their timing. Verify the last outgoing, mixed and first clear incoming frames with `qualidade --frames`. Check motion at normal speed and watch for doubled text, clipped faces or hidden results.

## Optional privacy review

The sample mask above illustrates an enabled review. If the user skips it, leave new `blurs` empty, preserve existing protections and skip the dedicated inspection below.

- `blurs` use **output pixels** on the screen after cropping, proportional scaling and centered padding, before the camera layer. For a source point, subtract the crop origin, multiply by `min(outputWidth/cropWidth, outputHeight/cropHeight)` and add the padding on each axis. Check rendered frames for rounding. A screen blur cannot protect data in the camera layer. Change the shot or cut the exposure.
- Apply the [visibility rules](../SKILL.md#visibility-rules) before adding masks. Keep prepared slide examples and approved temporary machine names and session addresses readable. Check that a mask on a neighboring username or account field leaves these details visible.
- Inspect accounts, browser tabs, private links, contact and billing details, tokens, cookies, passwords, keys and `.env` files. Expand each mask by 8–16 px at 1080p, scaled with resolution, keeping it inside the frame. Include at least two frames on either side where footage allows. Split or move masks through scrolls, tab changes and zooms. Verify unreadability frame by frame without hiding nearby controls.

When a preview opens, check the tab title and address bar separately. A temporary title may reveal the preview URL before the page loads. Inspect the first frame of the new window, its expansion, the tab switch and the first frames after the cut. Protect any lingering private address until it disappears. Recheck these locations at native resolution in the exported MP4.
