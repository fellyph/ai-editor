---
name: edit-channel-video
description: Use when editing, reviewing, or re-editing Fellyph's channel tutorials and recordings; blurring or hiding sensitive data (such as email addresses, API keys, tokens, and personal notifications); syncing screen captures with camera footage; applying the animated channel signature; tightening speech rhythm and subtitles; managing versions in projects/; or generating YouTube titles and descriptions.
---

# Channel Video Editing

Work inside the recording's folder under `projects/` (or legacy `projetos/`). Consult the [editorial guide](../../../EDITING-GUIDE.md) for cutting, audio, framing, privacy, and highlight criteria. The [README](../../../README.md) documents `editor.py` commands.

## From Recording to Delivery

1. Place read-only source recordings in `projects/<slug>/raw/` (or the recording folder) and store analysis/working files in `projects/<slug>/work/` (legacy `edicao/` still works). Run `python3 editor.py analisar <screen-video> projects/<slug>/work` to transcribe the narration track, and run `python3 editor.py sync projects/<slug>/work <camera-clips...>` to measure multi-camera offsets and drift into `composition.json`. Inspect the screen recording and transcript for sensitive data even when the user does not mention privacy in the prompt. Log findings in the project folder.
2. Present the edit plan with source and montage timestamps, words at each splice, reasons for preserved pauses, sensitive-data occurrences (time range, data type, and proposed treatment), and estimated duration. Wait for explicit approval before assembling. For a visual-only revision on an already approved version, use that version as the base and preserve its cuts.
3. Encode multi-cam framing, 4K `face_center` coordinates, macOS menu bar `screen_crop`, `signature`, and sensitive-data `blurs` in `composition.json` so `python3 editor.py montar` applies them deterministically in `montagem.mp4` (never postpone privacy blur to the effects stage). For the opening, show the presenter in full-screen camera and overlay the signature below. On slides and app demos, mirror only the side camera (`screen_pip`) and hide the macOS menu bar without covering app controls. Whenever the side area contains important interface content, switch to `fullscreen_screen`.
4. After the base montage is approved, define HyperFrames interventions in `overlays.json` (supported types: `chapter-card`, `chapter-pill`, `url-pill`, `ui-zoom`, `progressive-list`, `comparison-card`) and run `python3 editor.py efeitos <montagem> --aprovar-montagem` (pass `--burn-subtitles` only when burned-in captions are explicitly requested). Distribute interventions every **1 to 2 minutes** (scaled to video duration and speech beats) to sustain viewer attention. When finalizing, `python3 editor.py finalizar` preserves the approved narration audio, exports `.srt`/`.vtt` sidecars, and embeds selectable `mov_text` subtitles (`--idioma-legenda por` by default).
5. Check the opening signature over the real footage, all splices, effect entrances/exits, every blurred interval, and the closing. Verify the duration of each track, A/V sync, and subtitle wording and timing. On visual-only revisions, verify that the exported audio matches the approved version.

## Sensitive Data and Blur

Proactively inspect frames showing logins, settings, terminals, `.env` files, account dashboards, browsers, and window switches to detect:

- **Personal and account data:** personal email addresses (such as the presenter's email), phone numbers, addresses, IDs, billing/card info, and personal notifications or browser tabs.
- **Technical secrets:** API keys, tokens, passwords, authorization headers, cookies, private URLs, and internal IPs.

Handling rules:

- **Log in the plan without leaking the secret:** list each occurrence in the plan with time range, screen region, and type (`personal email`, `API key`, `notification`), without copying raw secrets or full values into Markdown/JSON files. If it is unclear whether an email or handle is public for the channel, flag it in the plan and confirm with the user before leaving it visible.
- **Blur directly in `montagem.mp4`:** protect the image from the very first export using FFmpeg on the exact region with an 8 to 16 px margin around the text, strong enough to prevent frame-by-frame reading (scaled to 1080p or 4K), with at least 2 frames of lead-in and lead-out padding while preserving nearby cursors, buttons, and labels needed for the demo:

```ffmpeg
[base]split=2[clean][area];
[area]crop=W:H:X:Y,gblur=sigma=18:steps=3[blurred];
[clean][blurred]overlay=X:Y:enable='between(t,START,END)'[v]
```

- **Scrolling, movement, and zoom:** when the screen scrolls, switches tabs, or receives zoom/highlights in HyperFrames, split or reposition the mask per interval so no intermediate frame exposes the data.
- **Audio and subtitles:** if sensitive data is spoken aloud, propose cutting or muting that segment and remove it from `transcricao.json`, `legendas.srt`, and `legendas.vtt`.
- **Verification:** check the frame before appearance, the first blurred frame, frames during scrolling/motion, and the frame after exit, recording all protected intervals in `qualidade.md`.

## Camera Framing and Retention Animations

- **Face centering:** measure the actual face center (`cx, cy`) in the 4K camera files for each camera segment rather than reusing one fixed `crop_x` across the entire video. For full-screen camera (opening and closing), gently crop from 4K (e.g., `3456 × 1944` scaled to `1920 × 1080`) so the face sits on the horizontal center axis (`50%`) with balanced headroom, preserving original orientation. For the mirrored side camera, compute `X = clamp(face_cx - crop_width/2, 0, source_width - crop_width)` before `hflip` so the face stays centered inside the portrait card even when the presenter leans toward the monitor.
- **Animation cadence (1 to 2 minutes):** distribute visual interventions in HyperFrames every **1 to 2 minutes**, adapting to total video length and topic transitions to avoid long static stretches on slides or terminals.
- **Animation types on slides and screen sharing:**
  1. **Code and command pointers:** use glowing frames, pointer tags, animated underlines, or smooth zoom (`scale` + `x/y`) on the exact flag, line, or output mentioned in the narration, without covering text or blurred regions.
  2. **URL labels and address tags:** whenever the presenter mentions a URL, domain, query parameter, or community link (such as a docs link, Playground parameter, GlotPress path, or Slack channel), display a clean, high-contrast animated URL tag/pill synced to the spoken address so viewers can read and copy it effortlessly.
  3. **UI action zooms and graphics:** smoothly zoom into the active UI region and pair it with targeted graphic callouts (focus rings, arrows, highlight badges, or step labels) whenever demonstrating a concrete UI action (typing in an address bar, opening a modal, clicking a filter, editing a field, or clicking Save), without covering the side camera or subtitle safe zone.
  4. **Progressive item lists:** display cards, chips, or checklists entering item by item in sync with the voice whenever the presenter enumerates options, models, plans, flags, or steps.
  5. **Dynamic slides:** animate hero numbers, progressively highlight command blocks as they are explained, and match the deck's visual palette without overlapping the side camera card or bottom subtitle safe zone.

## Speech Rhythm and Closing

During review, search for standalone filler words (such as isolated "né" in Portuguese) and compare each occurrence against the capture audio, since transcription can miss audible fillers. Remove repetitive fillers that splice naturally between neighboring words. Keep genuine confirmation questions and proper nouns (such as "Neon"). Verify each splice with audio and video, update subtitles to match the resulting speech, and record removed timestamps in the reference version. Apply the same criterion to long breaths between sentences while preserving reading time or on-screen actions.

For the closing, return to the original full-screen camera in the same orientation as the opening. Use the timestamp indicated by the presenter on the delivery clock or, if none is given, the transition from the demo to the sign-off. Keep the synced screen-capture narration through the final sentence. Verify the frame before the switch, the first full-screen camera frame, and the last frame of the video.

## Channel Signature

Use the [official channel animation](../../../assets/channel-signature-fellyph-cintra.mov) in `assets/` at the repository root (ProRes 4444 `1920 × 1080`, 8 seconds at 30 fps with alpha channel). Overlay it starting from the first camera frame while keeping the narration start intact. The [FFmpeg filter](../../../assets/signature.ffscript) takes the opening footage on input 0 and the signature on input 1, producing video output `[v]`. The graphic already occupies the bottom-left area of its canvas; the filter scales it and reserves space below for subtitles.

Apply the signature only once. When revising an already signed version, check its manifest before compositing the opening. Verify an entrance frame, a full-banner frame, and a frame after exit. Preserve the original alpha channel. For any future artwork with an opaque black background, confirm first whether black belongs to the background or the artwork and use a localized mask only if needed.

## YouTube Titles and Descriptions

When the user asks for YouTube copy, base it on the delivery revision they specify. Consult the reviewed subtitles and verify tool names, demonstrated actions, and outcomes in the video or manifest. If only a pre-montage script is available, label the text as a draft.

- **Titles:** by default, suggest three concise options in Brazilian Portuguese (or the language requested by the user), varying focus across the audience's target task, the visible outcome, and the demonstrated feature. Indicate which option best represents the video. If the user asks for one title, deliver the strongest option.
- **Description:** write ready-to-paste copy in the presenter's voice. Open with what the viewer will learn or achieve, then list the core steps or examples shown in the video. Include channel-provided links. When chapters are included, verify every timestamp against the delivered video.

Deliver the requested copy in chat. If the user asks for a file, save or update `youtube.md` in the corresponding revision folder. Title or description tweaks reuse the same montage.

## Versions and Disk Space

- Keep a rolling window of three revisions per recording. Export one playable version per approved change. Conversations, inspections, and technical tests reuse the existing version—never create duplicate copies of the same edit.
- For a visual revision of a delivery, write the new `final.mp4` into a sibling folder under the project's `montagens/` directory (`projects/<recording>/edicao/montagens/` or `projects/<recording>/montagens/`), along with its manifest, QC report, and subtitles. A montage and its delivery inside the same revision folder count as one version. Record the source of reused compositions so working videos are not duplicated.
- Use a temporary directory for experiments and segments. For a localized change (such as the opening or adding a blur to an already delivered version), re-encode only the affected segment between compatible keyframes and copy the remaining video and approved tracks. Publish the package after validating the output.
- When planning and after finishing an export, run `python3 editor.py versoes <montagens-folder>` from the repository root (the legacy script `.agents/skills/edit-channel-video/scripts/versions.py` delegates to the same module). Starting at the third version, report the oldest candidate, its size, and what could be freed. If more than three exist, list everything older than the three most recent. Deletion always requires explicit user authorization of the specific files. Protect raw sources, signature assets, edit plans, transcripts, and compositions referenced by retained versions.
