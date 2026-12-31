# Video Editing Style Guide

## Goal

Produce clear, professional, dynamic, and natural videos that prioritize comprehension while preserving the presenter's personality.

Apply these rules to every project unless specific instructions override them.

Before a new edit, [check the channel assets](.agents/skills/edit-channel-video/SKILL.md#set-up-channel-assets). Offer to create the creator’s own design system, transitions and opening name label when missing. Group these choices with the [tracking and privacy questions](.agents/skills/edit-channel-video/SKILL.md#ask-before-editing). Wait for any missing answers and reuse the choices for the project. Omit the tracking question for projects without a side portrait.

## 1. Transcription

- Transcribe locally using `whisper.cpp`.
- Convert a copy of the audio to 16 kHz mono WAV exclusively for transcription.
- Generate word-level timestamps whenever available.
- Validate temporal alignment.
- Preserve the original audio track for final editing.
- Store technical transcripts and artifacts in `_technical/`.

## 2. Pause Removal

Use FFmpeg to detect silence intervals.

Three rhythm profiles are supported:

| Profile | Minimum candidate pause | Splice breath |
|---|---|---|
| Educational | 0.60 s | 0.20 s |
| Dynamic | 0.40 s | 0.15 s |
| Reels | 0.25 s | 0.12 s |

Never cut in the middle of a word.

Preserve pauses that:

- Aid comprehension of a concept.
- Create intentional emphasis.
- Accompany a visual demonstration.
- Let viewers follow an on-screen interaction.
- Belong to the natural cadence of speech.

Use thresholds as criteria for detecting cut candidates, never as blanket permission to remove every silence.

## 3. Mistakes and Retakes

When the presenter makes a mistake and repeats a sentence:

- Identify every attempt.
- Prioritize the last complete, accurate take.
- Remove earlier attempts.
- Preserve the surrounding explanation context.
- Confirm no unique, important information from earlier takes was lost.

Remove redundant phrasing when it adds no educational value. Never alter the original meaning of the message.

## 4. Hesitations and Noise

Identify and remove when possible:

- Filler vocalizations ("uhh...", "hmm...", repetitive "né...").
- Hesitations without semantic value.
- False sentence starts.
- Mouth clicks and isolated noises.
- Excessively loud breaths.
- Reduce repetitive transition fillers ("so" / "então").

Preserve natural breaths and genuine confirmation questions. Check for audible fillers omitted by Whisper, cutting audio and video in sync and updating subtitles accordingly. Use localized audio attenuation whenever a noise can be reduced without cutting the video.

## 5. Talking Head & Retention Animations

When enabled, overlay the selected opening label in the bottom-left corner during the first 8 seconds of the full-screen opening camera. Use the [official channel signature](assets/channel-signature-fellyph-cintra.mov) for Fellyph. Preserve alpha transparency and leave space below for subtitles. Narration starts immediately with the video.

Alternate framings according to the content:

- Full-screen presenter for openings, concepts, and closings.
- Picture-in-Picture (portrait card on the right) for slides and demos.
- Split-screen for comparisons.
- Full-screen interface capture for technical details and terminals.
- Smooth zooms on the screen recording to emphasize interface details.

On slides and demos with the presenter on the right, mirror the side camera horizontally so gaze points toward the content. With fixed framing, choose a static portrait center from representative frames. When tracking is requested, follow the face in the side portrait using native camera coordinates. Keep interfaces, text and slides in their original orientation.

For every full-screen camera shot, show the entire recorded frame in its original orientation. Scale it proportionally to fit the output and add padding if the aspect ratios differ. Skip automatic zoom, cropping and face centering, including when the same camera also feeds a portrait card.

At the closing, return to full-screen camera with the original framing and synced screen-capture narration.

Distribute HyperFrames animations and highlights every **1 to 2 minutes** (scaled to video length and speech beats), combining these patterns:
1. **Code and command pointers:** glowing frames, pointer tags, or smooth zooms highlighting mentioned flags, commands, or outputs.
2. **URL labels and address tags:** clean, high-contrast animated URL tags/pills whenever a URL, domain, query parameter, or community link is mentioned aloud.
3. **UI action zooms and graphics:** smooth zooms into the active UI region paired with graphic callouts (focus rings, arrows, highlight badges, or step labels) for demonstrated UI actions.
4. **Progressive item lists:** cards, chips, or checklists entering item by item in sync with narration.
5. **Dynamic slides:** animated hero stats and progressive block highlights matching the deck's visual palette while keeping cursors, controls, the side camera, and subtitles unobstructed.

Preserve the presenter's real voice and appearance. Never use facial manipulation or voice cloning without authorization.

## 6. Interface Demonstrations & Privacy

Inspect the screen recording before finalizing cuts.

When demonstrating Antigravity on macOS, hide the macOS menu bar (including status icons and clock) while keeping app window controls visible.

When privacy review is selected, inspect recordings for personal emails, API keys, tokens, passwords, `.env` files, billing or account details, phone numbers, internal URLs and notifications. Apply localized FFmpeg blur (`gblur`) starting in the first assembly (`montagem.mp4`) with enough margin across scrolling or zooms. Keep essential controls and results visible.

When skipped, omit the dedicated search, reference scan and automatic creation of new masks. Retain existing protections and report any incidental exposure by time and category only. Keep known spoken secrets out of the audio and subtitles. Record the scope in the plan and QC report.

Preserve important clicks, relevant typing, action results, state changes, confirmation messages, and every step required to reproduce the workflow. Never use generative AI to alter real UI buttons, labels, or behavior.

## 7. Narrative Rhythm

Maintain a clear progression:
1. Hook / Introduction
2. Context
3. Explanation or demonstration
4. Concrete result
5. Conclusion

Eliminate overly long intros, prioritize visible outcomes, avoid excessive effects, and never introduce claims not present in the original recording without approval.

## 8. Audio Processing

When screen and camera are recorded separately, use the screen-capture narration track for transcription and for the entire edited audio (including full-screen camera segments). Use camera audio only for synchronization.

Target loudness with two-pass FFmpeg normalization:
- Integrated loudness: `-14 LUFS`
- Maximum true peak: `-1 dBTP`

Measure the exported audio and adjust if needed so speech stays clear and natural.

## 9. Edit Plan

Before cutting, present:
- Start and end timestamps
- Cut reason and removed duration
- Confidence level and continuity impact
- Selected framing and privacy options, skipped checks and any sensitive-data findings (time range, category and treatment only)
- Original duration, estimated edited duration, and percentage reduction

Wait for explicit approval before executing the first assembly.

For landscape tutorials use a single 1920 × 1080 layout grid with `"preview_height": 480` in `composition.json`. Review the 854 × 480 first assembly with the approved cuts, framing, privacy masks, opening signature and subtitles. Check small details against the originals.

## 10. Animations and Effects

Only after the first assembly is approved, add HyperFrames animations (titles, lower thirds, zooms, highlights, pointers, diagrams, explanatory cards, and motion graphics) synced to narration.

Render the 4K graphics layer and combine it with the original screen and camera footage in a single 3840 × 2160 export. Keep the approved timing and narration. Skip intermediate Full HD video and recheck all masks at delivery resolution.

Use Higgsfield MCP only when generative animation adds genuine value, and always request approval before spending credits.

## 11. Subtitles

Generate subtitles from the reviewed transcript, recalculate timestamps after cuts, preserve technical terms and proper nouns, avoid overlapping key UI areas, maintain legible contrast, and export SRT and VTT sidecars alongside the selectable track.

## 12. Quality Control

Before delivering any version:
- Measure video and audio durations separately and verify A/V sync within codec tolerance.
- Confirm no clipped words and verify demo continuity.
- Check pauses above threshold and justify preserved pauses.
- Measure LUFS and true peak.
- Verify subtitle accuracy and detect unexpected black frames.
- Verify layout, overlays and existing masks through motion. When privacy review is enabled check for other sensitive material in the image, audio and subtitles.
- Confirm resolution and aspect ratio.

Never modify or overwrite original source recordings.

## 13. YouTube Thumbnails

For standalone videos with one presenter, start with **a named tool, model or technology and a short headline**. This combination showed higher median click-through rates in the channel's 90-day review ending December 22, 2026, including among recent uploads. Use it as a starting point for testing.

- Aim for **two to four words** in the main Brazilian Portuguese headline. Make one problem, benefit or choice concrete, as in “GPT-6 Astra • Limite esgotado” or “Astra ou Fable?”. Let the title supply the wider context. Keep an extra word when it makes the promise clearer.
- Put the presenter's real photo on one side and the headline on the other. Use strong contrast and one visual cue, such as a low battery for an exhausted limit. For a comparison, show only the two subjects being compared. Use authentic logos and verify claims, numbers and UI against the reviewed edit.
- Check the thumbnail at phone size with the video duration covering the bottom right. The subject and the main point should still be clear. Remove competing labels and any private details.
- Preserve the established layout for lessons and interviews. For a lesson, emphasize what the viewer will do and keep the episode number secondary. Judge each format against comparable videos in its own series.
- When proposing variants, keep the title fixed and change one element at a time. Test a specific headline against a general one, or a pointing pose against a neutral pose. Treat gestures, colors and face placement as design choices pending a controlled test.

When reviewing results, compare median impressions CTR per video with group sizes and impression counts. Separate Search from Browse, recent uploads from older videos, and regular videos from Shorts and live streams. Check watch time and retention alongside CTR. Keep private Studio data in the project's ignored `work/_technical/` folder.
