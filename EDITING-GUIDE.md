# Video Editing Style Guide

## Goal

Produce clear, professional, dynamic, and natural videos that prioritize comprehension while preserving the presenter's personality.

Apply these rules to every project unless specific instructions override them.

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

Overlay the [official channel signature](assets/channel-signature-fellyph-cintra.mov) in the bottom-left corner during the first 8 seconds of the full-screen opening camera. Preserve alpha transparency and leave space below for subtitles. Narration starts immediately with the video.

Alternate framings according to the content:

- Full-screen presenter for openings, concepts, and closings.
- Picture-in-Picture (portrait card on the right) for slides and demos.
- Split-screen for comparisons.
- Full-screen interface capture for technical details and terminals.
- Smooth zooms on the screen recording to emphasize interface details.

On slides and demos with the presenter on the right, mirror the side camera horizontally so gaze points toward the content. Measure the face coordinates in each 4K segment to center the presenter in the portrait card. Keep interfaces, text and slides in their original orientation.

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

Proactively inspect recordings for sensitive data—personal emails, API keys, tokens, passwords, `.env` files, billing/account info, phone numbers, internal URLs, and personal notifications. Apply localized FFmpeg blur (`gblur`) starting in the very first assembly (`montagem.mp4`) with enough margin and tracking across scrolling or zooms, without covering controls or results needed to follow the demo. If sensitive data is also spoken aloud, cut or mute it and remove it from subtitles.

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
- Sensitive-data findings (time range, data type, and blur/cut plan, without exposing raw secrets)
- Original duration, estimated edited duration, and percentage reduction

Wait for explicit approval before executing the first assembly.

## 10. Animations and Effects

Only after the first assembly is approved, add HyperFrames animations (titles, lower thirds, zooms, highlights, pointers, diagrams, explanatory cards, and motion graphics) synced to narration.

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
- Verify layout/overlays and confirm all sensitive data stays blurred across entrance, scrolling, and exit and absent from audio/subtitles.
- Confirm resolution and aspect ratio.

Never modify or overwrite original source recordings.
