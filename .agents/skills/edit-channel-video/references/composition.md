# Composition before plan approval

Work in `$work/composition.json`. Use the same screen recording clock for `decisoes.json`, `segments` and `blurs`. Their times are **integer source milliseconds**. The renderer maps retained intervals to montage time. For a user timestamp on an existing delivery, walk `registro.json` → `mantidos` in order. Subtract each kept duration until the target falls inside a span, then add the remainder to that span's source start.

## Align cameras

For separate cameras run `python3 editor.py sync "$work" projects/tutorial/raw/camera.MP4` with **all** camera paths in one call. Inspect existing settings first. Sync replaces the camera list and keeps `face_center` for matching IDs. It derives IDs from file stems. Check for duplicate stems and review offsets, drift, correlation and warnings.

- Camera time equals screen time minus `offset_ms`. Check each kept camera segment falls within the clip. Verify lip sync near the start, middle and end. The renderer applies the offset only. Resolve drift before relying on a shot.
- For `screen_pip`, measure `face_center` as `[cx, cy]` in original camera pixels for each posture. It belongs on a **camera entry**. To use different centers within one clip, give copies of its JSON entry distinct IDs with the same path and sync data. Reference the appropriate ID from each segment. Keep a single media file.
- Open and close on `fullscreen_cam`. Show the entire camera image in its original orientation throughout every full-screen shot. The default `"framing": "fit"` scales the whole frame proportionally and pads mismatched aspect ratios. Even a camera shared with `screen_pip` ignores `face_center` while full-screen. Use the requested closing switch time or the transition to the sign-off. Preserve screen narration through the last sentence. If there is no usable camera, use the actual available footage and disclose the limitation.

## Frame slides

Map the entire deck to contiguous `screen_pip` segments, with a matching synchronized camera for each clip. Keep the portrait on screen during explanations and changes of slide. Reserve full-screen camera shots for passages outside the deck. Check the last frame of each camera file and the first frame of the next. If coverage is missing, report the gap.

Measure the rightmost text, diagrams, footer and cursor positions after cropping and scaling. Use the largest consistent portrait that fits the free column, leaving clear margins and space for subtitles. For a deck with about 600 px free on the right at 1920 × 1080, try `"pip_size": [570, 760]` with `"pip_corner": "bottom_right"`. Recalculate for other layouts. Inspect the presenter's headroom, chin and gaze on every distinct slide and across posture changes. Adjust the card or reserve a separate column if it would cover content.

When a fixed center clips a moving face, add `"face_track_x": [[10000, 2020], [12000, 2200]]` to that camera, using measured positions. Points pair ascending source screen milliseconds with the horizontal face center in original camera pixels. The renderer interpolates between points during `screen_pip`. Smooth small movements, preview both extremes and check the framing across cuts. Keep the vertical center in `face_center`.

## Configure the first assembly

Adapt this example for a 60-second recording, a 1920 × 1120 screen and a separate 4K camera. Keep the actual sync results. Measure all sample coordinates and times again for the recording.

```json
{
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
- `blurs` use **output pixels** on the screen after cropping, proportional scaling and centered padding, before the camera layer. For a source point, subtract the crop origin, multiply by `min(outputWidth/cropWidth, outputHeight/cropHeight)` and add the padding on each axis. Check rendered frames for rounding. A screen blur cannot protect data in the camera layer. Change the shot or cut the exposure.
- Apply the [visibility rules](../SKILL.md#visibility-rules) before adding masks. Keep prepared slide examples and approved temporary machine names and session addresses readable. Check that a mask on a neighboring username or account field leaves these details visible.
- Inspect accounts, browser tabs, private links, contact and billing details, tokens, cookies, passwords, keys and `.env` files. Expand each mask by 8–16 px at 1080p, scaled with resolution, keeping it inside the frame. Include at least two frames on either side where footage allows. Split or move masks through scrolls, tab changes and zooms. Verify unreadability frame by frame without hiding nearby controls.

When a preview opens, check the tab title and address bar separately. A temporary title may reveal the preview URL before the page loads. Inspect the first frame of the new window, its expansion, the tab switch and the first frames after the cut. Protect any lingering private address until it disappears. Recheck these locations at native resolution in the exported MP4.
