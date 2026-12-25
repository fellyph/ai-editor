# Local editing benchmarks

The [full-length Antigravity 4K export](#full-length-antigravity-4k-export) went from **5:07 to 4:03** with identical decoded pixels. On a shorter test, preparing retimed graphics was 40.6× faster. The resulting alpha layer was byte-identical. The full composition still needs to place those graphics on the new timeline.

## Parallel plan preparation

Running the four independent analysis tasks together took **18.982 s** in the median trial, down from **28.632 s** sequentially. This saves **9.650 s (33.7%)** through the initial draft on this recording. Editorial review, face tracking, privacy review, approvals and rendering are outside this measurement.

The input was an 18 min 45.3 s recording and four camera files. Each run used a fresh temporary work folder, the same source, first audio track, Educational profile, −40 dB threshold, Portuguese Whisper base model and default acceleration. The CLI ran six alternating trials beginning with parallel mode. These times include process startup. A preliminary separate run of the previous two commands took 36.064 s and is excluded from the paired comparison.

| Mode | Wall time in seconds | Median |
|---|---|---:|
| `analisar --cameras … --sequencial` | 28.632, 28.829, 28.570 | 28.632 |
| `analisar --cameras …` | 20.468, 18.800, 18.982 | 18.982 |

All six runs matched the preliminary run on the canonical JSON for the transcript (2,949 entries), 87 pauses, 140 candidates, recovery log, source metadata and camera composition. In the median parallel trial transcription took 18.847 s, camera sync 9.270 s, silence detection 1.136 s and source hashing 0.638 s. The four tasks started within 3 ms of each other. Recovery waited for words and pauses.

Separately, the saved historical plan had 141 candidates. With two seconds of context on each side, the review tool groups them into 51 windows. Reviewing the full padded intervals individually would play 986.963 s versus 622.459 s grouped. The 364.504 s difference measures overlapping footage at normal playback speed. Actual review time depends on replays, decisions and documentation. Keep the continuous first review.

## Measured times

These wall-clock seconds are medians and ranges from five alternating trials per case. The input was a stream copy of the first 30 seconds of an approved Portuguese tutorial in `projects/` (902 video frames, 1920 × 1080 at 30 fps). Tests used an Apple M4 Pro, 12 cores, FFmpeg 8.1.1, the multilingual Whisper base model and local HyperFrames 0.9.107. The initial one-minute load average was 5.50. Measurements include local process startup. No download time is included.

| Operation | Baseline in seconds | Changed in seconds | Result |
|---|---:|---:|---|
| Whisper CLI, existing 16 kHz WAV | CPU 3.096 (2.989–7.535) | Metal 0.579 (0.567–1.131) | 5.35× |
| Full `analisar`, including decode, hash, pauses and plan | CPU 3.221 (3.197–3.557) | Metal 0.799 (0.771–0.833) | 4.03× |
| H.264 video encode with no cuts | x264 3.899 (3.631–4.192) | VideoToolbox 3.928 (3.927–3.938) | No measurable wall-time gain |
| Two-beat alpha MOV, both starts moved by 400 ms | Cold 8.724 (8.593–8.825) | Cached 0.215 (0.210–0.233) | 40.6× |
| Two-beat alpha MOV, one URL edited | Cold 8.724 (8.593–8.825) | One clip rebuilt 4.633 (4.378–4.889) | 1.88× |
| Full `efeitos --incremental`, identical request | Cold 13.142 (12.891–13.184) | Verified MP4 reuse 0.247 (0.237–0.273) | 53.2× for a repeat request |

Every reported set completed five times without errors. A separate fractional-duration check caught a one-frame overrun. After fixing duration precision, the 32-frame clip passed. An in-progress cache trial crossed that template change and was discarded. The two alpha-layer comparisons above use the complete rerun. The full repeat-request trial used whole-frame durations before that precision fix.

## Interpretation and checks

- Whisper returned the same 72 words in each paired analysis. The GPU reduced model inference time. The WAV conversion, hash and silence detector still run. Word agreement on this sample does not establish accuracy on other speech.
- A separate profiled encode used 37.65 seconds of process user CPU time for x264 and 3.19 for VideoToolbox. The hardware session limited throughput to about 230 frames per second. The speed-priority flag did not improve that result. At roughly equal file size, hardware quality 70 scored 0.99228 SSIM against the input versus 0.99526 for x264 CRF 18. Quality 80 reached 0.99535 at 34.2 MB versus 19.4 MB for x264. These single-sample SSIM checks measure similarity to the already encoded assembly. Use `--encoder libx264` for space-efficient output. Hardware acceleration frees CPU and can produce larger files.
- HyperFrames startup and rasterization dominate a cold layer. The test rendered a 2 s chapter pill and a 1.5 s URL pill, changed both timestamps, then changed the URL. The three runs produced 2, 0 and 1 new clips respectively. All layers had 105 frames and alpha. The first pair matched by SHA-256 and the changed URL gave a different hash. Each cold run had a fresh cache. Full visual builds retained 902 frames. The cold comparison measures the new workflow with an empty cache. It does not compare the previous custom animation project to the built-in renderer.
- The two-cue test mix measured −13.90 LUFS and −1.29 dBTP. Without cues the approved AAC payload matched byte for byte. A separate 3840 × 2160 test retained all 902 frames, camera and signature composition, a selectable subtitle stream and a source-anchored cue. The A/V duration difference was 51 ms against a 55 ms tolerance.
- An independent reviewer checked 121 PNGs from an existing 481.77 s delivery. The set covered 11 masks, camera transitions, the signature and seven effects. A second pass added animation samples and labels for the first and last visible screen inside each mask. No apparent unapproved disclosure or clipped effect was found in the samples. Continuous video, spoken information and caption accuracy still require playback review.

## Repeating the checks

Run `python3 -m unittest discover -s tests` for the regression suite. For local timings, use a temporary copy of a reviewed assembly. Alternate CPU and automatic analysis into fresh directories with the same model. Compare the word arrays, verify the chosen encoder in FFprobe and check decoded frame counts before comparing elapsed times. Compare `efeitos --incremental --somente-camada` in a fresh directory, after changing only timing, then after editing one label. Omit `--somente-camada` to include final video compositing. Preserve the approved project and never clear its cache for a baseline.

## Full-length Antigravity 4K export

The fresh 4K export took **4 min 03 s** on the last pass, down from **5 min 07 s**. That is 63.7 s less wall time (20.7%, or 1.26×). A tenfold speedup for fresh encodes would require 471 frames per second including all checks. The measured hardware throughput was around 60–64 fps.

### What ran

The recording is 8 min 01.767 s long, with 14,453 frames at 30 fps. The inputs were the approved Antigravity assembly, both original 3840 × 2160 cameras, the opening signature, the protected 1080p screen, 180 Portuguese captions and seven animated scenes. The first scene includes the 57 s custom 3D diagram. All runs used the same 2,790-frame UHD ProRes 4444 layer, Lanczos scaling and VideoToolbox H.264 quality 84, 8-bit 4:2:0 BT.709 on the M4 Pro. No sound effects were added.

| Full timeline operation | Elapsed seconds | What was included |
|---|---:|---|
| Initial `finalizar --camada-4k` | 307.154 | 259.245 s composing and encoding, then 45.516 s of QC |
| First pass | 254.808 | 237.553 s with concurrent black detection and camera seeks, then 11.114 s of QC |
| Second pass | 243.442 | 238.450 s with the same picture pipeline, concurrent audio measurement, then decoded audio verification and final checks |

Each row is **one actual fresh export** into an empty delivery directory, in the order shown. These observations include the export command's hashing, muxing and automatic QC. They are unsuitable for estimating run-to-run variability. The graphics render was a separate 171.39 s operation, including roughly 69.5 s of scene capture and 97.1 s of alpha encoding. Adding that one measured cost gives 7 min 59 s before and 6 min 55 s after when the graphics have to be built. Independent validation runs and human review are additional. Extracting the 121 review PNGs and repeating the checks from the finished MP4 took 49.7 s.

### Where the time went

- FFmpeg spent 34.514 s decoding the entire baseline MP4 a second time for black detection. The export now feeds the encoded H.264 packets to a loopback decoder while writing the MP4. A separate read of the final file confirmed the same result. An all-black regression fixture checks that the detector still reports real failures.
- The second camera was decoding footage across large unused gaps. The baseline stalled for 11.6 s near 05:30 and again for 4.5 s and 6.1 s near 06:08 and 07:15. Additional seeks across long gaps preserve the camera timestamp phase. The screen also skips Lanczos enlargement behind full-frame camera shots. The tradeoff was a higher peak child-process footprint, about 3.2 GiB versus 2.6 GiB before.
- The loudness pass took 10.5 s. It now runs on the encoded AAC input during video export. Before publishing, the editor compares SHA-256 checksums of the decoded floating-point audio frames, timestamps and channel layout with the MP4. Any difference aborts publication. The pause and A/V timing checks still run on the MP4.

### Hardware throughput

The 4K encoder alone took nearly all the available time. For a separate capacity check, each of five rotating trials per option encoded 180 generated solid-color 4K frames to a null muxer. All 15 runs reported the expected total frame count. These probes exclude camera decode, storage and motion graphics. They ran while a separate CPU job checked the exported pixels.

| VideoToolbox setup | Median seconds (range) | Aggregate fps |
|---|---:|---:|
| One session | 2.995 (2.992–3.005) | 60.1 |
| Two simultaneous sessions, 90 frames each | 3.049 (2.993–3.067) | 59.0 |
| One session with speed priority | 3.005 (2.988–3.010) | 59.9 |

There was no measurable advantage to splitting the job or changing speed priority. Sustained sections of the real export reached about 64 fps. At 64 fps a fresh 14,453-frame encode alone needs about 226 s. The second pass took 243 s including the other work.

### Fidelity checks

Both optimized full exports matched the baseline on **every pixel of all 14,453 decoded frames**, including all three YUV planes, with identical video packet times. The MP4 containers have different hashes. Full-file PSNR scans gave zero error on every frame. All 22,584 AAC packets and their times matched the approved narration. Subtitle packets, SRT and VTT matched the baseline. Audio measured −14.33 LUFS and −1.13 dBTP, with a 17 ms duration difference and no start offset. The independent black scan found no black intervals.

A fresh reviewer inspected all 121 sampled UHD frames, including the 11 masks, 13 switches and seven effects. They found no readable protected values or clipped graphics in those samples. At 07:36.633–07:40.500 some camera frames differed by one frame from the 1080p assembly. Matching the 117 sampled frames against the original camera gave an estimated mean absolute timing error of 10.3 ms for UHD and 23.0 ms for the 1080p export. This difference predates the optimization. The sample review does not cover continuous playback.

For a visual regression test, use `python3 editor.py qualidade "$montagem" "$final" --comparar-video "$baseline"`. Keep the old 4K reference until the check passes. The command checks video format, timing and pixels. Compare audio and captions separately.

### Full-length revisions

A subtitle reflow changed a line break in both sidecars and produced a complete new MP4 in a disposable copy of the project. Each trial started from the same verified 4K picture. The command checked the SHA-256 of every video packet and compared timestamps before publishing. The first implementation took 20.313 s median (19.073–23.341 s, five runs). An identical request, timed separately, verified and returned the existing file in 4.084 s median (4.043–5.113 s, five runs). An identical request creates no new output.

With parallel audio measurement the same full-length reflow took **15.237 s median** (15.152–15.918 s, five successful runs). That is roughly **16×** faster than the observed 243.442 s fresh encode. It applies to a revision with unchanged pictures. A change to any camera, framing, privacy masking, overlay graphics or timing invalidates video reuse. The two reflow implementations were tested in successive batches. The 16× ratio compares a five-run median to a single fresh encode.

## Remote agent tutorial · pre-assembly checks

The 24 min 17.9 s source used the Educational profile, audio track 0, −43 dB, Portuguese, ggml-base and Whisper's default Metal accelerator. These measurements cover analysis and review preparation. They exclude human decisions and rendering.

| Operation | Wall seconds | Result |
|---|---:|---|
| Single-pass analysis at a8847f5 | 26.688, 28.246 | No recognized speech after 17:35.820 |
| Separate retry of all 68 historical blocks on the existing WAV | 36.049, 35.185 | Same model and project vocabulary |
| New analysis including selective retry | 40.604, 38.085 | 23 attempts, 16 proposals, 7 retained for manual review |
| Visual check of first plan | 21.558, 21.746 | Four known exposed frames flagged |
| Visual check of corrected plan | 21.469, 22.764 | All 11 references matched, no alerts |

The sum of the mean single-pass and full retry times was 63.08 s. The new mean was 39.34 s, saving 23.74 s (37.6%) when a full retry would otherwise be needed. It added 11.88 s over the incomplete single pass. Both baseline transcripts matched the saved first passes byte for byte. Using the edited transcript as a proxy reference, word error rates were 40.40% for the first pass, 27.34% for all blocks and 24.07% for the selective workflow. This comparison excludes the first 10 seconds, normalizes case and punctuation and omits bracketed markers. The reference contains editorial changes.

The visual check used the existing local preview, native cropped coordinates and 11 manually identified regions. Runs included reference extraction, compilation and scanning. The checker inspected 28,771 visible screen frames from 43,735 decoded frames. The first plan triggered alerts at source milliseconds 863033, 1340033, 1340067 and 1340100. Detecting these before assembly could avoid another export. Neither the manual reference selection nor a repeat export was timed.

With 2 s on each side, the 234 historical candidates formed 80 windows covering every padded interval. At 1× the sum decreased from 1518.700 to 936.658 seconds. The fresh candidates also formed 80 windows, decreasing from 1488.760 to 944.581 seconds. These are potential replay savings. Keep the continuous first review. Twenty-six of the 93 approved cuts were outside the padded historical suggestions.
