# Independent review: multilingual timestamped lyrics pipeline

Review date: 2026-10-08. Worktree: `study/lyrics`, `research/lyrics`. Code and tests were not edited. No database or development API server was used. No commits or pushes were made.

## Verdict

Useful research scaffold with real separation gains, reproducible cached comparisons, constrained A/B LLM resolution and inspectable conflict evidence. It is **not ready to produce trusted automatic word timestamps**: alignment status flags are inconsistent, monotonic repair can produce implausible durations, and lyric-only alignment often locks onto the wrong part of a song. Published lyrics plus ASR anchors is the most promising path when the lyric sheet matches the recording; otherwise use one separator with short ASR chunks and review the uncertain output. The combined acoustic+LLM resolver gives a small aggregate accuracy gain, but that gain varies by recording and carries substantial remote latency.

Across the four recording-compatible references (excluding the choir), pooled MER is **40.37% raw → 34.43% MelBand → 32.62% BS-RoFormer**; the best two-stem acoustic+LLM run reaches **31.52%**. For Rainbow, verified lyrics with MelBand ASR anchors yield **0.28 s median line-start error**, **74.3% within 0.5 s**, and **100% line coverage**. The maximum main-matrix PyTorch peaks are **6.344 GiB allocated / 7.051 GiB reserved**, excluding CUDA context and the remote LLM.

## Environment and checks actually run

- `uv sync`: passed; 145 packages resolved, 141 packages checked. The sandbox initially denied uv cache writes; the authorized run used `UV_CACHE_DIR=review-results/uv-cache`.

- `uv run pytest -q`: **31 passed in 19.69 s**, including the CUDA smoke test. No test failure to quote. Full captured output: `review-results/pytest.log`.

- `uv run lyrics experiment --test-dir ../../Test --refs refs -o review-results`: reran final alignment, acoustic scoring and remote LLM decisions over the existing stem/hypothesis cache. Each song has 24 pipelines; text/timing metrics were recomputed against the researched references. Detailed outputs and profiles: `review-results/summary.json`, `summary.md`, and song directories.

- Synced-reference `align-study`: Rainbow and 誘惑的街, all default audio variants and window sizes; wall times 29.69 s and 34.66 s respectively, captured in their song directories and `align-study-*.log`.

- Independent isolated cold benchmark: fresh overlap hypotheses for all 5 songs × 3 audio variants, with original stems reused; fresh MelBand and BS-RoFormer separation on Rainbow. Original `.cache/hyp` was preserved. Cold benchmark wall time: 476.16 s.

- Actual hardware: **NVIDIA GeForce RTX 4070 Ti SUPER**, CUDA-visible total 15.591 GiB, Python 3.12.15, torch 2.11.0+cu128, CUDA runtime 12.8. Configured cap is 8 **GiB** of the PyTorch allocator, not an 8 GB whole-device/process measurement. Installed versions: qwen-asr 0.0.6, transformers 4.57.6, audio-separator 0.47.0, rapidfuzz 3.14.6, pykakasi 2.3.0, opencc 1.4.2.

- Compiled CUDA architectures: `['sm_75', 'sm_80', 'sm_86', 'sm_90', 'sm_100', 'sm_120']`. This is evidence about the installed build, not an actual Turing execution test.

- The supplemental cold benchmark harness initially had an import typo; it was corrected only under `review-results/`. The initial failure is preserved verbatim in `cold-benchmark.initial-error.log`, and the successful retry is recorded in `gpu-job-times.json`.

- Independent bounded correctness probes and structural JSON/LRC audits: `review-results/code-probes.py`, `code-probes.json`, `repetition-probe.json`, `stitch-untimed-probe.json`, `analyze.py`, `independent-analysis.json`. Source/test/project hashes are captured and rechecked.

- Pipeline failures: 0. GPU jobs ran serially. No smoke/experiment API startup or database access was needed.

## References and recording identity

Reference files use exact audio stems. Original supplied references and alternate candidates were preserved in `review-results/reference-search/`; URLs, full SHA-256 hashes and ffprobe recording metadata are in `reference-manifest.json`. Matching is based on published title/artist/album/duration, source text and captured audio-model hypotheses. **I did not perform a human listening session**, so sung wording/onset validation beyond those checks remains unverified, particularly for the choir. Reference times are external lyric cue times, not independently annotated acoustic boundaries.

| Audio / file duration | Reference / source | Recording match / limitation |
| --- | --- | --- |
| 1 - 1 AshVeit / 184.560 s | `refs/1 - 1 AshVeit.txt` — [source](https://utaten.com/lyric/sz26031828/); plain | matching studio title, artist, HEXMAGIA and 184.56 s duration; text corroborated against published source and hypotheses; no synced LRC found |
| 1 - 10 Love and Hate / 194.667 s | `refs/1 - 10 Love and Hate.txt` — [source](https://utaten.com/lyric/mi24013040/); plain | Kiss and Cry recording: LRCLIB duration 194.666667 s exactly matches file; UtaTen wording used; no synced LRC found |
| 1 - 4 Rainbow / 232.445 s | `refs/1 - 4 Rainbow.lrc` — [source](https://lrclib.net/api/get/2271648); synced | GFRIEND repackage studio Korean recording, 232 s vs file 232.444898 s; 74 nonempty Hangul lines; more complete than original supplied 60-line LRC; 233.706667 s alternative rejected as shifted |
| 1 - 1 寂寞大道 / 210.733 s | `refs/1 - 1 寂寞大道.txt` — [source](https://lrclib.net/api/get/15712412); plain | PROVISIONAL composition reference only: original Joey Yung 206.733061 s does not match 210.733333 s 人來人往 live choir; preserved supplied text, no cover-specific verified lyric sheet or LRC found |
| 2 - 1 誘惑的街 / 318.187 s | `refs/2 - 1 誘惑的街.lrc` — [source](https://lrclib.net/api/get/16387252); synced | Mandarin 2021 studio cover The Brightest Darkness, 318 s vs file 318.186667 s; traditional and simplified LRC timing agree closely; 382 s live metadata entry has identical LRC, so live entry not used; timing bias remains uncalibrated |

AshVeit was obtained from [UtaTen](https://utaten.com/lyric/sz26031828/), corroborated with [Uta-Net](https://www.uta-net.com/song/389491/) and [the 3:04 HEXMAGIA release listing](https://open.spotify.com/track/42I3qtC9ofpQGRPt2O3Cvp). Direct HTTP retrieval of Uta-Net returned 403; the separate accessible UtaTen source was used. Love and Hate was cross-checked with [Uta-Net](https://www.uta-net.com/song/349426/) and the [official video](https://www.youtube.com/watch?v=cZ_stbqAjGU).

Rainbow: the supplied [60-line LRC](https://lrclib.net/api/get/3674556) has 439 comparison units; the selected [74-line Hangul LRC](https://lrclib.net/api/get/2271648) has 456. The [alternative 233.707 s LRC](https://lrclib.net/api/get/15678008) has the same text as the selected reference but systematically later cues (roughly 0.86–1.21 s at the first/last lines). Against the same supplied MelBand output its signed mean error changes from −0.298 s to −1.366 s, consistent with a roughly +1.07 s reference shift. It was not used. A romanized candidate was also rejected. [Apple Music](https://music.apple.com/us/song/1754046906) corroborates the 2017 repackage identity.

誘惑的街: studio duration matches within 0.19 s, and [traditional](https://lrclib.net/api/get/16387252) and [simplified](https://lrclib.net/api/get/18674123) candidates have practically identical cues. A [382 s live entry](https://lrclib.net/api/get/27272130) contains an identical traditional LRC, so title/artist alone is insufficient to choose a version. The tested file is the 2021 Mandarin studio cover, despite its `GENRE=Cantonese` tag; [Apple Music](https://music.apple.com/se/song/1546808451) and [the artist-channel recording](https://www.youtube.com/watch?v=655PlDfJb30) support that release. The approximately 0.8 s median errors below are not a proven constant offset: signed errors and individual lines vary. No offset was fitted to improve the scores.

寂寞大道: [the original-singer reference](https://lrclib.net/api/get/15712412) is **not a verified cover transcript**. The [3:31 live cover listing](https://trackify.am/track/1Ft8sxt62diNWT8iSOaLPi) is compatible with the file duration, but supplies no verified lyrics. All choir accuracy/oracle figures are therefore composition-reference proxies. Exclude that song from firm aggregate conclusions and obtain a cover-specific human reference before treating its substitutions/insertions as ASR errors.

## Accuracy: all pipelines

Each cell is **MER / normalized character CER**, with Japanese **reading CER** as a third value. MER uses one unit per CJK/kana/Hangul character and one per Latin word. The independent character CER concatenates the same normalized unit keys, then uses individual characters; both drop whitespace and most punctuation using the implementation’s units, and fold Chinese to Simplified. Lower is better. Reading CER is dictionary-derived, not a gold phonetic score. Choir* is provisional. Lyric-input rows are alignment experiments: zero text error mostly reflects feeding the reference in as input, not successful recognition.

| Pipeline | AshVeit (JA) | Love and Hate (JA) | Rainbow (KO) | 誘惑的街 (ZH) | Choir* (YUE) |
| --- | --- | --- | --- | --- | --- |
| raw | 36.6% / 36.6% / 24.8% | 63.6% / 64.4% / 52.4% | 55.5% / 43.4% | 5.4% / 5.4% | 33.1% / 33.1% |
| melband | 29.3% / 29.3% / 17.3% | 54.5% / 53.1% / 39.8% | 48.5% / 44.5% | 4.6% / 4.6% | 27.2% / 27.2% |
| bsroformer | 33.0% / 33.0% / 19.3% | 52.9% / 49.9% / 37.5% | 39.5% / 35.1% | 5.2% / 5.2% | 30.7% / 30.7% |
| hybrid-melband.prefer-a | 36.6% / 36.6% / 24.8% | 63.6% / 64.4% / 52.4% | 55.5% / 43.4% | 5.4% / 5.4% | 33.1% / 33.1% |
| hybrid-melband.prefer-b | 29.3% / 29.3% / 17.3% | 54.5% / 53.1% / 39.8% | 48.5% / 44.5% | 4.6% / 4.6% | 27.2% / 27.2% |
| hybrid-melband.repetition | 29.3% / 29.3% / 17.6% | 53.9% / 52.7% / 39.9% | 50.2% / 45.8% | 4.8% / 4.8% | 27.2% / 27.2% |
| hybrid-melband.acoustic | 27.1% / 27.1% / 15.6% | 54.5% / 54.2% / 40.9% | 48.9% / 42.7% | 5.0% / 5.0% | 26.1% / 26.1% |
| hybrid-melband.llm | 29.9% / 29.9% / 19.1% | 55.3% / 53.7% / 40.5% | 48.5% / 44.5% | 4.6% / 4.6% | 31.0% / 31.0% |
| hybrid-melband.acoustic+llm | 27.4% / 27.4% / 16.5% | 54.5% / 54.2% / 40.8% | 48.9% / 42.7% | 4.8% / 4.8% | 26.1% / 26.1% |
| hybrid-bsroformer.prefer-a | 36.6% / 36.6% / 24.8% | 63.6% / 64.4% / 52.4% | 55.5% / 43.4% | 5.4% / 5.4% | 33.1% / 33.1% |
| hybrid-bsroformer.prefer-b | 33.0% / 33.0% / 19.3% | 52.9% / 49.9% / 37.5% | 39.5% / 35.1% | 5.2% / 5.2% | 30.7% / 30.7% |
| hybrid-bsroformer.repetition | 33.0% / 33.0% / 19.5% | 53.1% / 50.1% / 37.7% | 42.5% / 38.0% | 5.4% / 5.4% | 30.7% / 30.7% |
| hybrid-bsroformer.acoustic | 30.7% / 30.7% / 18.2% | 55.9% / 51.4% / 38.9% | 38.6% / 31.9% | 5.2% / 5.2% | 29.6% / 29.6% |
| hybrid-bsroformer.llm | 33.2% / 33.2% / 21.2% | 53.1% / 50.1% / 37.7% | 39.9% / 36.1% | 5.2% / 5.2% | 33.1% / 33.1% |
| hybrid-bsroformer.acoustic+llm | 30.2% / 30.2% / 17.6% | 55.9% / 51.5% / 39.2% | 38.4% / 31.8% | 5.2% / 5.2% | 29.6% / 29.6% |
| hybrid-mel-bs.prefer-a | 29.3% / 29.3% / 17.3% | 54.5% / 53.1% / 39.8% | 48.5% / 44.5% | 4.6% / 4.6% | 27.2% / 27.2% |
| hybrid-mel-bs.prefer-b | 33.0% / 33.0% / 19.3% | 52.9% / 49.9% / 37.5% | 39.5% / 35.1% | 5.2% / 5.2% | 30.7% / 30.7% |
| hybrid-mel-bs.repetition | 33.0% / 33.0% / 19.5% | 52.4% / 48.2% / 35.8% | 45.8% / 43.0% | 5.0% / 5.0% | 24.4% / 24.4% |
| hybrid-mel-bs.acoustic | 29.9% / 29.9% / 17.6% | 51.6% / 47.9% / 35.5% | 42.3% / 39.9% | 5.0% / 5.0% | 24.7% / 24.7% |
| hybrid-mel-bs.llm | 29.9% / 29.9% / 18.0% | 52.6% / 49.6% / 37.2% | 40.8% / 36.4% | 5.2% / 5.2% | 31.0% / 31.0% |
| hybrid-mel-bs.acoustic+llm | 29.3% / 29.3% / 17.6% | 51.0% / 47.4% / 35.0% | 40.4% / 37.8% | 5.0% / 5.0% | 24.7% / 24.7% |
| lyrics.raw | 0.0% / 0.0% / 0.0% | 0.0% / 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% |
| lyrics.melband | 0.0% / 0.0% / 0.0% | 0.0% / 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% |
| lyrics+asr.melband | 0.0% / 0.0% / 0.0% | 0.0% / 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 0.0% |

### Three primary pipelines

| Primary | Macro MER, 4 recording-compatible refs | Pooled MER, same 4 refs | AshVeit reading CER | Love and Hate reading CER |
| --- | --- | --- | --- | --- |
| raw | 40.3% | 40.4% | 24.8% | 52.4% |
| melband | 34.2% | 34.4% | 17.3% | 39.8% |
| bsroformer | 32.7% | 32.6% | 19.3% | 37.5% |

Both vocal stems improve overlap-ASR MER over raw on all five proxy/reference comparisons. MelBand wins AshVeit and Mandarin (and the provisional choir); BS-RoFormer wins Love and Hate and Rainbow, and has the best aggregate primary-pipeline MER on the four recording-compatible references. The remaining 29–55% Japanese/Korean primary error rates are too high for unattended final lyrics. On Mandarin, all three are close; the absolute separation gain is under one percentage point.

## ASR chunk strategy study

These are the existing cached hypotheses rescored against the new references. ASR/initial alignment seconds are the **original cached measurements**, not new wall times. Initial per-chunk alignment is part of getting a stitched hypothesis. Full rows have the generation-budget inconsistency described in the code findings; none should be treated as a controlled unlimited-output test.

### 1 - 1 AshVeit.flac

| Audio | Strategy | MER | JA reading CER | ASR s (cached) | Initial align s (cached) | Unverified stitch boundaries |
| --- | --- | --- | --- | --- | --- | --- |
| raw | full | 81.6% | 75.0% | 31.42 | 6.3 | 0 |
| raw | fixed | 34.1% | 23.1% | 6.87 | 0.32 | 0 |
| raw | overlap | 36.6% | 24.8% | 10.66 | 0.41 | 0 |
| melband | full | 62.6% | 53.5% | 4.93 | 1.69 | 0 |
| melband | fixed | 31.8% | 18.4% | 7.34 | 0.32 | 0 |
| melband | overlap | 29.3% | 17.3% | 10.55 | 0.41 | 0 |
| bsroformer | full | 58.7% | 43.5% | 6.4 | 1.55 | 0 |
| bsroformer | fixed | 31.3% | 18.2% | 7.45 | 0.31 | 0 |
| bsroformer | overlap | 33.0% | 19.3% | 10.49 | 0.41 | 0 |

### 1 - 1 寂寞大道.flac

| Audio | Strategy | MER | JA reading CER | ASR s (cached) | Initial align s (cached) | Unverified stitch boundaries |
| --- | --- | --- | --- | --- | --- | --- |
| raw | full | 61.0% | — | 5.84 | 1.71 | 0 |
| raw | fixed | 41.5% | — | 7.07 | 0.32 | 0 |
| raw | overlap | 33.1% | — | 31.41 | 0.48 | 2 |
| melband | full | 30.0% | — | 5.9 | 1.9 | 0 |
| melband | fixed | 26.5% | — | 6.75 | 0.33 | 0 |
| melband | overlap | 27.2% | — | 9.59 | 0.44 | 4 |
| bsroformer | full | 42.5% | — | 6.33 | 1.78 | 0 |
| bsroformer | fixed | 36.9% | — | 27.41 | 0.32 | 0 |
| bsroformer | overlap | 30.7% | — | 9.95 | 0.45 | 4 |

### 1 - 10 Love and Hate.flac

| Audio | Strategy | MER | JA reading CER | ASR s (cached) | Initial align s (cached) | Unverified stitch boundaries |
| --- | --- | --- | --- | --- | --- | --- |
| raw | full | 89.8% | 83.7% | 22.27 | 1.49 | 0 |
| raw | fixed | 64.2% | 49.3% | 32.82 | 0.34 | 0 |
| raw | overlap | 63.6% | 52.4% | 14.12 | 0.43 | 3 |
| melband | full | 78.5% | 57.9% | 9.65 | 1.8 | 0 |
| melband | fixed | 52.9% | 40.3% | 10.24 | 0.33 | 0 |
| melband | overlap | 54.5% | 39.8% | 37.65 | 0.47 | 2 |
| bsroformer | full | 68.1% | 52.2% | 8.76 | 1.76 | 0 |
| bsroformer | fixed | 56.5% | 42.8% | 10.2 | 0.32 | 0 |
| bsroformer | overlap | 52.9% | 37.5% | 15.17 | 0.49 | 1 |

### 1 - 4 Rainbow.flac

| Audio | Strategy | MER | JA reading CER | ASR s (cached) | Initial align s (cached) | Unverified stitch boundaries |
| --- | --- | --- | --- | --- | --- | --- |
| raw | full | 84.7% | — | 10.08 | 1.98 | 0 |
| raw | fixed | 52.6% | — | 10.88 | 0.36 | 0 |
| raw | overlap | 55.5% | — | 15.27 | 0.46 | 2 |
| melband | full | 56.6% | — | 9.72 | 2.05 | 0 |
| melband | fixed | 46.5% | — | 13.24 | 0.37 | 0 |
| melband | overlap | 48.5% | — | 18.43 | 0.46 | 1 |
| bsroformer | full | 79.8% | — | 12.74 | 2.01 | 0 |
| bsroformer | fixed | 43.0% | — | 12.62 | 0.34 | 0 |
| bsroformer | overlap | 39.5% | — | 16.98 | 0.46 | 1 |

### 2 - 1 誘惑的街.flac

| Audio | Strategy | MER | JA reading CER | ASR s (cached) | Initial align s (cached) | Unverified stitch boundaries |
| --- | --- | --- | --- | --- | --- | --- |
| raw | full | 9.3% | — | 9.04 | 2.69 | 0 |
| raw | fixed | 5.7% | — | 9.25 | 0.41 | 0 |
| raw | overlap | 5.4% | — | 13.51 | 0.62 | 2 |
| melband | full | 13.3% | — | 8.45 | 2.41 | 0 |
| melband | fixed | 4.4% | — | 9.06 | 0.48 | 0 |
| melband | overlap | 4.6% | — | 14.06 | 0.68 | 2 |
| bsroformer | full | 13.1% | — | 8.72 | 2.4 | 0 |
| bsroformer | fixed | 5.7% | — | 9.29 | 0.47 | 0 |
| bsroformer | overlap | 5.2% | — | 14.26 | 0.68 | 2 |

Overlap improves the raw choir and the BS-RoFormer choir and improves BS-RoFormer Love and Hate/Rainbow in the study, but adds repeated audio work and sometimes requires midpoint fallbacks. Fixed is better for raw AshVeit and MelBand Love and Hate; compare the exact table for the small script/reading tradeoffs. There is no evidence for making overlap universal. Use fixed ~30 s as an economical option; use overlap when its measured gain or boundary errors justify the extra work. Avoid full-song ASR as the default on this sample.

## Timestamp scores against both synced references

All values come from `summary.json`; lower errors and higher tolerance/coverage values are better. Percentages ≤0.3/0.5/1.0 s use **evaluated lines only**. “All lines ≤1 s” is their product with coverage (from rounded reported values), so omitted/unmatched starts count as failures. Plain-text references cannot produce honest timing accuracy scores; those songs are covered by structural inspection below. These are line-start comparisons, not a word-timing gold benchmark.

### 1 - 4 Rainbow.flac

| Pipeline | Evaluated | Coverage | Median abs s | Mean abs s | Mean signed s | ≤0.3 s | ≤0.5 s | ≤1.0 s | All lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 30/74 | 40.5% | 2.84 | 2.966 | -0.27 | 23.3% | 33.3% | 46.7% | 18.9% |
| melband | 41/74 | 55.4% | 0.31 | 0.706 | -0.298 | 48.8% | 65.9% | 75.6% | 41.9% |
| bsroformer | 40/74 | 54.1% | 0.3 | 0.851 | 0.418 | 50.0% | 65.0% | 80.0% | 43.3% |
| hybrid-melband.prefer-a | 30/74 | 40.5% | 0.34 | 1.332 | -0.156 | 40.0% | 63.3% | 70.0% | 28.3% |
| hybrid-melband.prefer-b | 41/74 | 55.4% | 0.32 | 0.751 | -0.237 | 46.3% | 65.9% | 78.0% | 43.2% |
| hybrid-melband.repetition | 39/74 | 52.7% | 0.32 | 0.768 | -0.26 | 46.2% | 64.1% | 76.9% | 40.5% |
| hybrid-melband.acoustic | 39/74 | 52.7% | 0.28 | 0.669 | -0.202 | 51.3% | 66.7% | 76.9% | 40.5% |
| hybrid-melband.llm | 41/74 | 55.4% | 0.32 | 0.751 | -0.237 | 46.3% | 65.9% | 78.0% | 43.2% |
| hybrid-melband.acoustic+llm | 39/74 | 52.7% | 0.28 | 0.669 | -0.202 | 51.3% | 66.7% | 76.9% | 40.5% |
| hybrid-bsroformer.prefer-a | 30/74 | 40.5% | 0.51 | 1.304 | 1.043 | 40.0% | 50.0% | 70.0% | 28.3% |
| hybrid-bsroformer.prefer-b | 40/74 | 54.1% | 0.33 | 0.786 | 0.327 | 47.5% | 57.5% | 77.5% | 41.9% |
| hybrid-bsroformer.repetition | 39/74 | 52.7% | 0.32 | 0.775 | 0.287 | 48.7% | 59.0% | 76.9% | 40.5% |
| hybrid-bsroformer.acoustic | 39/74 | 52.7% | 0.33 | 0.793 | 0.349 | 46.2% | 56.4% | 76.9% | 40.5% |
| hybrid-bsroformer.llm | 39/74 | 52.7% | 0.33 | 0.803 | 0.332 | 43.6% | 56.4% | 76.9% | 40.5% |
| hybrid-bsroformer.acoustic+llm | 39/74 | 52.7% | 0.33 | 0.793 | 0.349 | 46.2% | 56.4% | 76.9% | 40.5% |
| hybrid-mel-bs.prefer-a | 41/74 | 55.4% | 0.31 | 0.706 | -0.298 | 48.8% | 65.9% | 75.6% | 41.9% |
| hybrid-mel-bs.prefer-b | 40/74 | 54.1% | 0.33 | 0.988 | 0.036 | 47.5% | 60.0% | 72.5% | 39.2% |
| hybrid-mel-bs.repetition | 40/74 | 54.1% | 0.29 | 0.921 | 0.029 | 52.5% | 62.5% | 72.5% | 39.2% |
| hybrid-mel-bs.acoustic | 44/74 | 59.5% | 0.29 | 0.656 | -0.211 | 52.3% | 68.2% | 75.0% | 44.6% |
| hybrid-mel-bs.llm | 42/74 | 56.8% | 0.32 | 0.923 | 0.027 | 50.0% | 66.7% | 76.2% | 43.3% |
| hybrid-mel-bs.acoustic+llm | 45/74 | 60.8% | 0.29 | 0.656 | -0.21 | 51.1% | 68.9% | 75.6% | 46.0% |
| lyrics.raw | 74/74 | 100.0% | 13.01 | 14.831 | -4.929 | 2.7% | 2.7% | 4.1% | 4.1% |
| lyrics.melband | 74/74 | 100.0% | 0.34 | 2.038 | 0.1 | 45.9% | 62.2% | 77.0% | 77.0% |
| lyrics+asr.melband | 74/74 | 100.0% | 0.28 | 0.588 | 0.069 | 54.1% | 74.3% | 87.8% | 87.8% |

### 2 - 1 誘惑的街.flac

| Pipeline | Evaluated | Coverage | Median abs s | Mean abs s | Mean signed s | ≤0.3 s | ≤0.5 s | ≤1.0 s | All lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 35/38 | 92.1% | 0.84 | 0.947 | 0.386 | 5.7% | 17.1% | 80.0% | 73.7% |
| melband | 36/38 | 94.7% | 0.82 | 0.994 | 0.314 | 0.0% | 5.6% | 88.9% | 84.2% |
| bsroformer | 35/38 | 92.1% | 0.8 | 0.975 | 0.325 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-melband.prefer-a | 35/38 | 92.1% | 0.79 | 1.001 | 0.301 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-melband.prefer-b | 36/38 | 94.7% | 0.82 | 0.994 | 0.314 | 0.0% | 5.6% | 88.9% | 84.2% |
| hybrid-melband.repetition | 36/38 | 94.7% | 0.82 | 0.994 | 0.314 | 0.0% | 5.6% | 88.9% | 84.2% |
| hybrid-melband.acoustic | 36/38 | 94.7% | 0.82 | 0.997 | 0.316 | 0.0% | 5.6% | 88.9% | 84.2% |
| hybrid-melband.llm | 36/38 | 94.7% | 0.82 | 0.994 | 0.314 | 0.0% | 5.6% | 88.9% | 84.2% |
| hybrid-melband.acoustic+llm | 37/38 | 97.4% | 0.82 | 0.994 | 0.332 | 0.0% | 5.4% | 89.2% | 86.9% |
| hybrid-bsroformer.prefer-a | 35/38 | 92.1% | 0.8 | 0.978 | 0.328 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-bsroformer.prefer-b | 35/38 | 92.1% | 0.8 | 0.975 | 0.325 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-bsroformer.repetition | 35/38 | 92.1% | 0.8 | 0.975 | 0.325 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-bsroformer.acoustic | 36/38 | 94.7% | 0.82 | 0.975 | 0.343 | 0.0% | 5.6% | 88.9% | 84.2% |
| hybrid-bsroformer.llm | 35/38 | 92.1% | 0.8 | 0.975 | 0.325 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-bsroformer.acoustic+llm | 36/38 | 94.7% | 0.82 | 0.975 | 0.343 | 0.0% | 5.6% | 88.9% | 84.2% |
| hybrid-mel-bs.prefer-a | 36/38 | 94.7% | 0.82 | 0.994 | 0.314 | 0.0% | 5.6% | 88.9% | 84.2% |
| hybrid-mel-bs.prefer-b | 35/38 | 92.1% | 0.79 | 0.998 | 0.298 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-mel-bs.repetition | 35/38 | 92.1% | 0.79 | 0.998 | 0.298 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-mel-bs.acoustic | 35/38 | 92.1% | 0.79 | 0.998 | 0.298 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-mel-bs.llm | 35/38 | 92.1% | 0.79 | 0.998 | 0.298 | 0.0% | 5.7% | 88.6% | 81.6% |
| hybrid-mel-bs.acoustic+llm | 35/38 | 92.1% | 0.79 | 0.998 | 0.298 | 0.0% | 5.7% | 88.6% | 81.6% |
| lyrics.raw | 38/38 | 100.0% | 15.66 | 15.703 | -14.461 | 5.3% | 5.3% | 21.1% | 21.1% |
| lyrics.melband | 38/38 | 100.0% | 0.82 | 1.037 | 0.337 | 2.6% | 7.9% | 92.1% | 92.1% |
| lyrics+asr.melband | 38/38 | 100.0% | 0.82 | 1.037 | 0.337 | 2.6% | 7.9% | 92.1% | 92.1% |

### Forced-aligner isolation studies

“Oracle” means the reference times chose windows, so it isolates alignment and is optimistic compared with finding the right passage without timestamps. It must not be advertised as end-to-end transcription performance. Lyric-only activity-prior rows do not use the reference timing to place windows. The current CLI does not include coverage explicitly in align-study output; evaluated/total reference lines is reported here.

#### 1 - 4 Rainbow.flac

| Audio | Method | Evaluated / total | Median abs s | Mean abs s | Signed mean s | ≤0.3 s | ≤0.5 s | ≤1.0 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| melband | oracle contiguous 20s | 74/74 | 0.5 | 1.738 | 0.956 | 39.2% | 51.4% | 63.5% |
| melband | oracle contiguous 30s | 74/74 | 0.4 | 1.475 | 0.879 | 41.9% | 58.1% | 73.0% |
| melband | oracle contiguous 60s | 74/74 | 0.84 | 5.78 | -3.758 | 35.1% | 41.9% | 54.1% |
| melband | oracle contiguous 120s | 74/74 | 17.83 | 23.462 | -4.941 | 14.9% | 17.6% | 21.6% |
| melband | oracle contiguous 170s | 74/74 | 2.44 | 4.833 | -0.05 | 21.6% | 27.0% | 35.1% |
| melband | oracle overlapping 30/15s | 74/74 | 0.28 | 0.589 | 0.07 | 54.1% | 74.3% | 87.8% |
| melband | lyrics-only activity prior, 1 pass(es) | 74/74 | 0.66 | 3.069 | 0.995 | 27.0% | 47.3% | 56.8% |
| melband | lyrics-only activity prior, 2 pass(es) | 74/74 | 0.41 | 2.661 | 0.756 | 39.2% | 54.1% | 68.9% |
| melband | lyrics-only activity prior, 3 pass(es) | 74/74 | 0.34 | 2.038 | 0.1 | 45.9% | 62.2% | 77.0% |
| bsroformer | oracle contiguous 20s | 74/74 | 0.67 | 1.945 | 1.223 | 33.8% | 44.6% | 60.8% |
| bsroformer | oracle contiguous 30s | 74/74 | 0.32 | 1.415 | 1.036 | 47.3% | 67.6% | 78.4% |
| bsroformer | oracle contiguous 60s | 74/74 | 0.31 | 1.78 | 0.441 | 48.6% | 58.1% | 67.6% |
| bsroformer | oracle contiguous 120s | 74/74 | 15.9 | 27.694 | -25.447 | 17.6% | 20.3% | 21.6% |
| bsroformer | oracle contiguous 170s | 74/74 | 2.84 | 9.799 | -9.492 | 23.0% | 25.7% | 32.4% |
| bsroformer | oracle overlapping 30/15s | 74/74 | 0.36 | 0.733 | 0.482 | 43.2% | 62.2% | 83.8% |
| bsroformer | lyrics-only activity prior, 1 pass(es) | 74/74 | 0.76 | 3.705 | 0.424 | 29.7% | 41.9% | 59.5% |
| bsroformer | lyrics-only activity prior, 2 pass(es) | 74/74 | 0.46 | 2.569 | -0.208 | 36.5% | 52.7% | 73.0% |
| bsroformer | lyrics-only activity prior, 3 pass(es) | 74/74 | 0.41 | 1.836 | -1.027 | 41.9% | 58.1% | 79.7% |
| raw | oracle contiguous 20s | 74/74 | 1.33 | 1.753 | 0.516 | 18.9% | 32.4% | 40.5% |
| raw | oracle contiguous 30s | 74/74 | 1.153 | 1.923 | 1.061 | 21.6% | 33.8% | 48.6% |
| raw | oracle contiguous 60s | 74/74 | 2.19 | 5.899 | -1.984 | 17.6% | 27.0% | 36.5% |
| raw | oracle contiguous 120s | 74/74 | 2.86 | 5.933 | 3.302 | 18.9% | 24.3% | 35.1% |
| raw | oracle contiguous 170s | 74/74 | 6.9 | 10.084 | 0.372 | 10.8% | 13.5% | 21.6% |
| raw | oracle overlapping 30/15s | 74/74 | 0.99 | 3.175 | 2.279 | 25.7% | 36.5% | 51.4% |
| raw | lyrics-only activity prior, 1 pass(es) | 74/74 | 13.51 | 13.844 | -5.708 | 6.8% | 9.5% | 12.2% |
| raw | lyrics-only activity prior, 2 pass(es) | 74/74 | 15.07 | 14.467 | -5.383 | 4.1% | 6.8% | 12.2% |
| raw | lyrics-only activity prior, 3 pass(es) | 74/74 | 13.01 | 14.831 | -4.929 | 2.7% | 2.7% | 4.1% |

#### 2 - 1 誘惑的街.flac

| Audio | Method | Evaluated / total | Median abs s | Mean abs s | Signed mean s | ≤0.3 s | ≤0.5 s | ≤1.0 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| melband | oracle contiguous 20s | 38/38 | 0.78 | 0.894 | 0.362 | 0.0% | 5.3% | 84.2% |
| melband | oracle contiguous 30s | 38/38 | 0.84 | 0.944 | 0.292 | 2.6% | 10.5% | 84.2% |
| melband | oracle contiguous 60s | 38/38 | 0.84 | 1.056 | 0.128 | 0.0% | 2.6% | 76.3% |
| melband | oracle contiguous 120s | 38/38 | 0.84 | 1.268 | 0.053 | 0.0% | 2.6% | 81.6% |
| melband | oracle contiguous 170s | 38/38 | 0.82 | 1.519 | -0.302 | 2.6% | 15.8% | 84.2% |
| melband | oracle overlapping 30/15s | 38/38 | 0.8 | 1.06 | 0.26 | 2.6% | 7.9% | 89.5% |
| melband | lyrics-only activity prior, 1 pass(es) | 38/38 | 0.8 | 0.959 | 0.647 | 2.6% | 7.9% | 89.5% |
| melband | lyrics-only activity prior, 2 pass(es) | 38/38 | 0.8 | 0.86 | 0.548 | 2.6% | 7.9% | 94.7% |
| melband | lyrics-only activity prior, 3 pass(es) | 38/38 | 0.82 | 1.037 | 0.337 | 2.6% | 7.9% | 92.1% |
| bsroformer | oracle contiguous 20s | 38/38 | 0.79 | 0.894 | 0.362 | 2.6% | 5.3% | 84.2% |
| bsroformer | oracle contiguous 30s | 38/38 | 0.82 | 0.883 | 0.332 | 2.6% | 10.5% | 84.2% |
| bsroformer | oracle contiguous 60s | 38/38 | 0.81 | 1.004 | 0.208 | 2.6% | 5.3% | 81.6% |
| bsroformer | oracle contiguous 120s | 38/38 | 0.8 | 1.234 | 0.096 | 0.0% | 5.3% | 86.8% |
| bsroformer | oracle contiguous 170s | 38/38 | 0.82 | 1.169 | 0.102 | 5.3% | 13.2% | 89.5% |
| bsroformer | oracle overlapping 30/15s | 38/38 | 0.79 | 1.018 | 0.352 | 2.6% | 7.9% | 92.1% |
| bsroformer | lyrics-only activity prior, 1 pass(es) | 38/38 | 0.84 | 1.063 | 0.607 | 2.6% | 5.3% | 81.6% |
| bsroformer | lyrics-only activity prior, 2 pass(es) | 38/38 | 0.79 | 0.85 | 0.596 | 2.6% | 5.3% | 92.1% |
| bsroformer | lyrics-only activity prior, 3 pass(es) | 38/38 | 0.79 | 0.85 | 0.596 | 2.6% | 5.3% | 92.1% |
| raw | oracle contiguous 20s | 38/38 | 0.91 | 1.021 | 0.134 | 2.6% | 10.5% | 63.2% |
| raw | oracle contiguous 30s | 38/38 | 0.89 | 1.063 | 0.079 | 0.0% | 7.9% | 68.4% |
| raw | oracle contiguous 60s | 38/38 | 0.86 | 0.915 | 0.299 | 10.5% | 15.8% | 81.6% |
| raw | oracle contiguous 120s | 38/38 | 0.84 | 1.86 | -0.611 | 7.9% | 18.4% | 76.3% |
| raw | oracle contiguous 170s | 38/38 | 0.85 | 1.427 | 0.079 | 5.3% | 15.8% | 78.9% |
| raw | oracle overlapping 30/15s | 38/38 | 0.87 | 1.442 | -0.157 | 5.3% | 10.5% | 76.3% |
| raw | lyrics-only activity prior, 1 pass(es) | 38/38 | 18.328 | 17.699 | -14.347 | 0.0% | 0.0% | 15.8% |
| raw | lyrics-only activity prior, 2 pass(es) | 38/38 | 18.65 | 16.393 | -14.468 | 2.6% | 2.6% | 23.7% |
| raw | lyrics-only activity prior, 3 pass(es) | 38/38 | 15.66 | 15.703 | -14.461 | 5.3% | 5.3% | 21.1% |

The isolation studies support the importance of finding the correct lyric passage: oracle overlapping MelBand windows reach about 0.28 s median on Rainbow, whereas raw lyric-only alignment remains far off. On Mandarin, the best MelBand isolation windows still have roughly 0.78 s median error, close to the anchored end-to-end result; improving transcription alone will not remove the reference-cue/alignment discrepancy. These comparisons do not establish that either reference provides accurate word boundaries.

## Hybrid and resolver decisions

The table pools the four recording-compatible references, excluding the choir. Correct/decisive counts are reconstructed from the reported decision accuracy and denominator; confident counts are the implementation’s labels, whose calibration problems are noted below. The resolver-dependent oracle is a marginal edit-distance comparison and can change its denominator between policies.

| Hybrid / resolver | Pooled MER | Correct / decisive | Decision accuracy | Correct / confident | Confident accuracy | Uncertain conflicts |
| --- | --- | --- | --- | --- | --- | --- |
| hybrid-melband.prefer-a | 40.4% | 33/106 | 31.1% | 33/106 | 31.1% | 0 |
| hybrid-melband.prefer-b | 34.4% | 72/105 | 68.6% | 72/105 | 68.6% | 0 |
| hybrid-melband.repetition | 34.8% | 70/106 | 66.0% | 4/14 | 28.6% | 116 |
| hybrid-melband.acoustic | 34.2% | 72/106 | 67.9% | 67/98 | 68.4% | 13 |
| hybrid-melband.llm | 34.8% | 68/105 | 64.8% | 68/105 | 64.8% | 0 |
| hybrid-melband.acoustic+llm | 34.2% | 72/106 | 67.9% | 55/76 | 72.4% | 37 |
| hybrid-bsroformer.prefer-a | 40.4% | 35/111 | 31.5% | 35/111 | 31.5% | 0 |
| hybrid-bsroformer.prefer-b | 32.6% | 73/109 | 67.0% | 73/109 | 67.0% | 0 |
| hybrid-bsroformer.repetition | 33.5% | 70/110 | 63.6% | 2/9 | 22.2% | 117 |
| hybrid-bsroformer.acoustic | 32.8% | 74/110 | 67.3% | 65/92 | 70.7% | 24 |
| hybrid-bsroformer.llm | 32.8% | 74/109 | 67.9% | 74/109 | 67.9% | 0 |
| hybrid-bsroformer.acoustic+llm | 32.6% | 75/110 | 68.2% | 58/77 | 75.3% | 36 |
| hybrid-mel-bs.prefer-a | 34.4% | 43/80 | 53.8% | 43/80 | 53.8% | 0 |
| hybrid-mel-bs.prefer-b | 32.6% | 37/80 | 46.2% | 37/80 | 46.2% | 0 |
| hybrid-mel-bs.repetition | 34.0% | 35/80 | 43.8% | 8/17 | 47.1% | 84 |
| hybrid-mel-bs.acoustic | 32.3% | 51/80 | 63.7% | 48/70 | 68.6% | 13 |
| hybrid-mel-bs.llm | 32.2% | 44/80 | 55.0% | 44/80 | 55.0% | 1 |
| hybrid-mel-bs.acoustic+llm | 31.5% | 55/80 | 68.8% | 28/41 | 68.3% | 53 |

Prefer-a/b is an essential baseline: an added resolver should beat choosing the stronger source wholesale. Acoustic rescoring can help some songs, but the candidates and teacher scorer come from the same ASR model and are correlated; it can still choose grammatical acoustic hallucinations. Repetition is inexpensive but usually falls back, and its confident support has the contiguity bug. On the four recording-compatible references, MelBand+BS acoustic has pooled MER 32.29%, LLM-only 32.23%, and acoustic+LLM 31.52%, versus single BS-RoFormer 32.62%. The combined policy improves the pooled metric by 0.77 percentage points over acoustic and 1.10 points over single BS, but is not a consistent per-song winner and adds substantial remote time. Combined policies often preserve the acoustic wording and mainly change uncertainty labels.

## Structural LRC/JSON spot checks

Every output was checked structurally; the three primaries and lyrics-input variants are shown to make several actual LRC spot checks concrete. “LRC regressions” counts descending timestamps across all line and word/end tags, which can arise from overlapping line ends despite nondecreasing token starts. A long token is a diagnostic, not proof of error on a sustained note. Zero-duration tokens and flags should be interpreted using the confirmed flag-propagation bug.

### 1 - 1 AshVeit.flac

| Run | Tokens | Zero duration | Zero missing flag | Stale zero flag | Interpolated flags | Unaligned flags | Order flags | Ends after audio | Tokens >3 s | LRC regressions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 353 | 149 | 79 | 80 | 22 | 0 | 0 | 0 | 5 | 4 |
| melband | 359 | 106 | 65 | 53 | 1 | 0 | 0 | 0 | 2 | 2 |
| bsroformer | 363 | 103 | 73 | 52 | 3 | 0 | 0 | 0 | 0 | 1 |
| lyrics.raw | 358 | 217 | 217 | 0 | 54 | 0 | 0 | 0 | 5 | 3 |
| lyrics.melband | 358 | 103 | 103 | 0 | 17 | 0 | 0 | 0 | 5 | 1 |
| lyrics+asr.melband | 358 | 102 | 102 | 0 | 3 | 0 | 0 | 0 | 3 | 1 |

### 1 - 1 寂寞大道.flac

| Run | Tokens | Zero duration | Zero missing flag | Stale zero flag | Interpolated flags | Unaligned flags | Order flags | Ends after audio | Tokens >3 s | LRC regressions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 295 | 133 | 53 | 60 | 43 | 0 | 0 | 0 | 6 | 6 |
| melband | 306 | 57 | 29 | 30 | 2 | 0 | 0 | 0 | 0 | 0 |
| bsroformer | 324 | 102 | 46 | 33 | 4 | 0 | 0 | 0 | 4 | 0 |
| lyrics.raw | 287 | 136 | 136 | 0 | 102 | 0 | 0 | 0 | 4 | 3 |
| lyrics.melband | 287 | 51 | 51 | 0 | 29 | 0 | 0 | 0 | 2 | 0 |
| lyrics+asr.melband | 287 | 54 | 54 | 0 | 1 | 0 | 0 | 0 | 1 | 0 |

### 1 - 10 Love and Hate.flac

| Run | Tokens | Zero duration | Zero missing flag | Stale zero flag | Interpolated flags | Unaligned flags | Order flags | Ends after audio | Tokens >3 s | LRC regressions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 438 | 147 | 84 | 70 | 12 | 0 | 0 | 0 | 4 | 3 |
| melband | 514 | 136 | 74 | 79 | 15 | 0 | 0 | 0 | 2 | 1 |
| bsroformer | 517 | 110 | 46 | 56 | 6 | 0 | 0 | 0 | 1 | 0 |
| lyrics.raw | 508 | 212 | 212 | 0 | 151 | 0 | 0 | 0 | 7 | 4 |
| lyrics.melband | 508 | 153 | 153 | 0 | 106 | 0 | 0 | 0 | 6 | 3 |
| lyrics+asr.melband | 508 | 115 | 115 | 0 | 19 | 0 | 0 | 0 | 6 | 2 |

### 1 - 4 Rainbow.flac

| Run | Tokens | Zero duration | Zero missing flag | Stale zero flag | Interpolated flags | Unaligned flags | Order flags | Ends after audio | Tokens >3 s | LRC regressions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 434 | 189 | 96 | 83 | 28 | 0 | 0 | 0 | 10 | 5 |
| melband | 505 | 179 | 102 | 79 | 16 | 0 | 0 | 0 | 2 | 2 |
| bsroformer | 482 | 146 | 85 | 77 | 7 | 0 | 0 | 0 | 1 | 1 |
| lyrics.raw | 456 | 263 | 263 | 0 | 92 | 0 | 0 | 13 | 9 | 3 |
| lyrics.melband | 456 | 153 | 153 | 0 | 41 | 0 | 0 | 0 | 4 | 0 |
| lyrics+asr.melband | 456 | 135 | 135 | 0 | 3 | 0 | 0 | 0 | 3 | 0 |

### 2 - 1 誘惑的街.flac

| Run | Tokens | Zero duration | Zero missing flag | Stale zero flag | Interpolated flags | Unaligned flags | Order flags | Ends after audio | Tokens >3 s | LRC regressions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 496 | 62 | 29 | 39 | 4 | 0 | 0 | 0 | 7 | 5 |
| melband | 497 | 27 | 15 | 11 | 1 | 0 | 0 | 0 | 5 | 2 |
| bsroformer | 497 | 25 | 12 | 8 | 1 | 0 | 0 | 0 | 6 | 2 |
| lyrics.raw | 496 | 204 | 204 | 0 | 157 | 0 | 0 | 0 | 7 | 6 |
| lyrics.melband | 496 | 44 | 44 | 0 | 6 | 0 | 0 | 0 | 2 | 1 |
| lyrics+asr.melband | 496 | 44 | 44 | 0 | 6 | 0 | 0 | 0 | 2 | 1 |

Across all new output JSONs: backward_starts=0, negative_duration=0, beyond_audio=13, lrc_seconds_60=0. Monotonic starts are partly guaranteed by interpolation, so they do not demonstrate correct placement. The JSON preserves conflicts/evidence even when selected text is empty; LRC itself has no uncertainty annotation and can omit wholly untimed lines. Use JSON for review rather than assuming the playable LRC is complete/confident.

## Performance and 8 GiB feasibility

Stage peaks below are **absolute PyTorch process allocator peaks**, not extra VRAM added by the stage. They exclude CUDA context/non-PyTorch allocations and remote Ollama memory. Reserved memory includes the allocator cache. Cache hits make the main matrix faster than a cold end-to-end workflow; the cold benchmark supplies actual primary ASR/initial-align and separator measurements without deleting the implementer’s data.

| Song | Recorded stage total s | Peak allocated GiB | Peak reserved GiB |
| --- | --- | --- | --- |
| 1 - 1 AshVeit.flac | 331.69 | 6.108 | 6.186 |
| 1 - 1 寂寞大道.flac | 257.06 | 6.131 | 6.418 |
| 1 - 10 Love and Hate.flac | 396.42 | 6.146 | 6.418 |
| 1 - 4 Rainbow.flac | 336.43 | 6.307 | 6.727 |
| 2 - 1 誘惑的街.flac | 69.3 | 6.344 | 7.051 |

### All pipelines: fresh resolution/final-alignment cost in the cached matrix

This table excludes cached ASR, cached stem creation, language ID, audio decoding and file/metric writes. It is **not standalone pipeline wall time**. Min–max spans five songs; all remote request latency is included in the resolver stage. Model residency depends on earlier runs, so these peaks cannot be used to infer an intrinsic memory advantage for an earlier pipeline.

| Pipeline | Fresh resolver + final-align s | Max allocated GiB | Max reserved GiB |
| --- | --- | --- | --- |
| raw | 0.57–9.24 | 5.751 | 6.727 |
| melband | 0.54–0.84 | 5.751 | 6.727 |
| bsroformer | 0.56–0.84 | 5.751 | 6.727 |
| hybrid-melband.prefer-a | 0.54–0.77 | 5.751 | 6.727 |
| hybrid-melband.prefer-b | 0.55–0.81 | 5.751 | 6.727 |
| hybrid-melband.repetition | 0.54–0.82 | 5.751 | 6.727 |
| hybrid-melband.acoustic | 1.65–10.82 | 6.307 | 6.727 |
| hybrid-melband.llm | 9.44–68.63 | 5.751 | 6.727 |
| hybrid-melband.acoustic+llm | 9.76–74.88 | 6.306 | 6.727 |
| hybrid-bsroformer.prefer-a | 0.54–0.75 | 5.751 | 6.727 |
| hybrid-bsroformer.prefer-b | 0.54–0.81 | 5.751 | 6.727 |
| hybrid-bsroformer.repetition | 0.55–0.81 | 5.751 | 6.727 |
| hybrid-bsroformer.acoustic | 1.84–7.37 | 6.343 | 7.051 |
| hybrid-bsroformer.llm | 7.74–49.64 | 5.751 | 7.051 |
| hybrid-bsroformer.acoustic+llm | 8.31–55.65 | 6.342 | 7.051 |
| hybrid-mel-bs.prefer-a | 0.53–0.86 | 5.751 | 7.051 |
| hybrid-mel-bs.prefer-b | 0.55–0.89 | 5.751 | 7.051 |
| hybrid-mel-bs.repetition | 0.54–0.89 | 5.751 | 7.051 |
| hybrid-mel-bs.acoustic | 1.91–9.55 | 6.344 | 7.051 |
| hybrid-mel-bs.llm | 5.92–52.50 | 5.751 | 7.051 |
| hybrid-mel-bs.acoustic+llm | 6.27–60.42 | 6.344 | 7.051 |
| lyrics.raw | 1.64–2.64 | 5.751 | 7.051 |
| lyrics.melband | 1.62–2.39 | 5.751 | 7.051 |
| lyrics+asr.melband | 1.10–1.54 | 5.751 | 7.051 |

### Main matrix stage measurements

| Stage | Occurrences | Seconds min–max | Max allocated GiB | Max reserved GiB |
| --- | --- | --- | --- | --- |
| separate:melband | 5 | 0.01–0.05 | 5.53 | 6.727 |
| separate:bsroformer | 5 | 0.01–0.05 | 5.53 | 6.727 |
| final-align:raw | 5 | 0.57–9.24 | 5.751 | 6.727 |
| final-align:melband | 5 | 0.54–0.84 | 5.751 | 6.727 |
| final-align:bsroformer | 5 | 0.56–0.84 | 5.751 | 6.727 |
| resolve:prefer-a | 15 | 0.00–0.00 | 5.53 | 7.051 |
| final-align:hybrid-melband | 30 | 0.54–0.82 | 5.751 | 6.727 |
| resolve:prefer-b | 15 | 0.00–0.00 | 5.53 | 7.051 |
| resolve:repetition | 15 | 0.00–0.00 | 5.53 | 7.051 |
| resolve:acoustic | 15 | 0.87–10.25 | 6.344 | 7.051 |
| resolve:llm | 15 | 4.79–68.02 | 5.53 | 7.051 |
| resolve:acoustic+llm | 15 | 5.43–74.29 | 6.344 | 7.051 |
| final-align:hybrid-bsroformer | 30 | 0.54–0.81 | 5.751 | 7.051 |
| final-align:hybrid-mel-bs | 30 | 0.53–1.13 | 5.751 | 7.051 |
| align-lyrics:raw | 5 | 1.64–2.64 | 5.751 | 7.051 |
| align-lyrics:melband | 5 | 1.62–2.39 | 5.751 | 7.051 |
| final-align:lyrics+asr | 5 | 1.10–1.54 | 5.751 | 7.051 |

### Cold primary hypotheses: ASR and initial alignment

Known languages were forced to avoid benchmarking language identification twice. Cached stems were reused, fresh hypotheses went to `review-results/cold-cache/hyp`, and models were released between songs. ASR model load is included in each song’s first ASR stage; aligner load in its first alignment stage. JSON also records whether each regenerated transcript exactly matched the original cache.
| Song | Cold stage | Seconds | Allocated GiB | Reserved GiB |
| --- | --- | --- | --- | --- |
| 1 - 1 AshVeit.flac | asr:raw:overlap | 19.91 | 4.381 | 4.541 |
| 1 - 1 AshVeit.flac | align-chunks:raw:overlap | 5.47 | 5.774 | 6.193 |
| 1 - 1 AshVeit.flac | asr:melband:overlap | 10.45 | 5.819 | 6.32 |
| 1 - 1 AshVeit.flac | align-chunks:melband:overlap | 0.4 | 5.774 | 6.32 |
| 1 - 1 AshVeit.flac | asr:bsroformer:overlap | 10.49 | 5.819 | 6.447 |
| 1 - 1 AshVeit.flac | align-chunks:bsroformer:overlap | 0.4 | 5.774 | 6.447 |
| 1 - 1 寂寞大道.flac | asr:raw:overlap | 36.32 | 4.39 | 4.543 |
| 1 - 1 寂寞大道.flac | align-chunks:raw:overlap | 5.36 | 5.774 | 5.986 |
| 1 - 1 寂寞大道.flac | asr:melband:overlap | 9.47 | 5.821 | 6.111 |
| 1 - 1 寂寞大道.flac | align-chunks:melband:overlap | 0.46 | 5.774 | 6.111 |
| 1 - 1 寂寞大道.flac | asr:bsroformer:overlap | 9.87 | 5.836 | 6.111 |
| 1 - 1 寂寞大道.flac | align-chunks:bsroformer:overlap | 0.45 | 5.774 | 6.111 |
| 1 - 10 Love and Hate.flac | asr:raw:overlap | 19.4 | 4.39 | 4.543 |
| 1 - 10 Love and Hate.flac | align-chunks:raw:overlap | 5.31 | 5.774 | 6.389 |
| 1 - 10 Love and Hate.flac | asr:melband:overlap | 37.01 | 5.835 | 6.516 |
| 1 - 10 Love and Hate.flac | align-chunks:melband:overlap | 0.48 | 5.774 | 6.516 |
| 1 - 10 Love and Hate.flac | asr:bsroformer:overlap | 15.07 | 5.826 | 6.516 |
| 1 - 10 Love and Hate.flac | align-chunks:bsroformer:overlap | 0.48 | 5.774 | 6.516 |
| 1 - 4 Rainbow.flac | asr:raw:overlap | 20.44 | 4.39 | 4.543 |
| 1 - 4 Rainbow.flac | align-chunks:raw:overlap | 5.43 | 5.774 | 6.402 |
| 1 - 4 Rainbow.flac | asr:melband:overlap | 18.15 | 5.821 | 6.402 |
| 1 - 4 Rainbow.flac | align-chunks:melband:overlap | 0.46 | 5.752 | 6.402 |
| 1 - 4 Rainbow.flac | asr:bsroformer:overlap | 16.75 | 5.818 | 6.402 |
| 1 - 4 Rainbow.flac | align-chunks:bsroformer:overlap | 0.45 | 5.768 | 6.402 |
| 2 - 1 誘惑的街.flac | asr:raw:overlap | 18.92 | 4.39 | 4.541 |
| 2 - 1 誘惑的街.flac | align-chunks:raw:overlap | 5.55 | 5.773 | 6.373 |
| 2 - 1 誘惑的街.flac | asr:melband:overlap | 13.74 | 5.826 | 6.627 |
| 2 - 1 誘惑的街.flac | align-chunks:melband:overlap | 0.68 | 5.774 | 6.627 |
| 2 - 1 誘惑的街.flac | asr:bsroformer:overlap | 13.84 | 5.827 | 6.627 |
| 2 - 1 誘惑的街.flac | align-chunks:bsroformer:overlap | 0.66 | 5.774 | 6.627 |

### Cold separators, Rainbow 232.445 s

| Stage | Seconds | Peak allocated GiB | Peak reserved GiB |
| --- | --- | --- | --- |
| separate:melband | 54.65 | 2.155 | 3.344 |
| separate:bsroformer | 114.02 | 1.537 | 3.355 |

Cold Rainbow separation took **54.65 s for MelBand versus 114.02 s for BS-RoFormer**: BS was about 2.1× slower at this stage. Its pooled primary MER advantage over MelBand was 1.82 percentage points on the four recording-compatible references. MelBand is therefore a useful speed/accuracy choice, particularly on the Japanese AshVeit and Mandarin examples; these timings are from the actual 4070 Ti SUPER, not the target Turing card.
Cold transcript equality: **15/15** regenerated overlap hypotheses exactly matched the original cached text. This is a limited repeatability check on the same installed models/hardware/settings, not proof of cross-GPU reproducibility.

The configured remote Ollama model was `qwen3.5:9b`, `9.7B`, `Q4_K_M`, stored size 6.594 GB (6.142 GiB). Its digest is saved in `ollama-model.json`. Model-file size is not peak runtime VRAM; KV cache/context add memory. The PyTorch peaks in this report do not include that host.

Device-wide memory snapshots after the three cold hypotheses (not device peaks):
| Song | Cold-hypothesis wall s | Device used GiB after |
| --- | --- | --- |
| 1 - 1 AshVeit.flac | 47.12 | 9.112 |
| 1 - 1 寂寞大道.flac | 61.94 | 8.776 |
| 1 - 10 Love and Hate.flac | 77.76 | 9.18 |
| 1 - 4 Rainbow.flac | 61.7 | 9.067 |
| 2 - 1 誘惑的街.flac | 53.41 | 9.292 |

These device-wide snapshots reached about 8.8–9.3 GiB on this desktop, including display/driver/context allocations. GPU process inspection showed the review Python process and desktop applications, not another model inference job. This is additional evidence that an 8 GiB PyTorch cap on a larger desktop GPU does not reproduce whole-card 8 GiB availability. Allocated/reserved peaks and actual total-device headroom must be assessed separately.

An RTX 2060 Super should use **fp16**: [NVIDIA’s Turing guide](https://docs.nvidia.com/cuda/archive/11.8.0/turing-tuning-guide/index.html) documents FP16 Tensor Cores; [NVIDIA’s architecture table](https://docs.nvidia.com/cuda/archive/11.0/ampere-tuning-guide/) introduces BF16 Tensor Core support with Ampere. The 4070 Ti SUPER cap checks a PyTorch allocation budget, not Turing speed, total-device memory pressure, kernel behavior, or numerical equivalence. [PyTorch’s documented cap](https://docs.pytorch.org/docs/stable/generated/torch.cuda.memory.set_per_process_memory_fraction.html) applies to its caching allocator and notes that free memory can be less than capacity. Leave context/display/non-PyTorch headroom; test on the real 2060 Super before promising fit or latency. Do not extrapolate these seconds by a simple GPU-spec ratio.

Remote Ollama avoids local GPU contention. Moving the current model onto the same 8 GiB GPU would require explicit model unload/reload sequencing or substantial CPU/offload/quantization tradeoffs; `keep_alive=0` alone is insufficient with this orchestration. Given the small and recording-dependent measured quality gain, keeping the LLM remote or omitting it is the better default for this target.

## Concrete error examples

Short excerpts only; full lyrics are not reproduced here. The raw AshVeit substitution `あ` → `汗` and Love and Hate fragment `ター` → `ジャ` are visible in the edit alignment against the researched Japanese sources. The choir raw substitution `寂寞` → `期望` is an example against the provisional composition reference, not proof of cover-specific wording. Japanese orthographic and reading CER are therefore both needed.
Timing examples from supplied artifacts: AshVeit raw token `踏` is 31.160–31.320 s but retains `align_zero_length`; another raw token has 0.000–0.000 s with no warning. Rainbow MelBand has an English token spanning 8.240–15.040 s, while many other tokens collapse to one instant. Mandarin MelBand has token `我` spanning 84.660–96.180 s after interpolation. These illustrate why plausible starts, actual duration, and warnings must be checked together.
New-run timestamp/flag counts and reference scores are shown above; cited supplied artifacts are `results/1_-_1_AshVeit/raw.json`, `results/1_-_4_Rainbow/melband.json`, and `results/2_-_1_誘惑的街/melband.json`. The structural audit can reproduce those checks, and the new primary outputs use the same cached text/alignment inputs.

## Independent code-review findings

Severity is relative to a research implementation; no production deployment was tested. These are read-only findings, not patches.

### High — final alignment loses and retains the wrong warning flags

`src/lyrics_pipeline/aligner.py:200`, `:212`, `:217` and `:218`: window alignment runs on deep copies, but `best` stores only centrality/start/end. New `align_zero_length` flags are never transferred back, while earlier flags on the originals survive even when the new times have positive duration. This affects normal runs and all lyrics-input runs, not just synthetic edge cases. The structural-audit table gives actual zero-duration tokens, missing warnings and stale warnings. Fix by carrying the winning estimate's alignment status, replacing current-status flags on each pass while preserving separate provenance/history. Flag counts are currently unsuitable as confidence estimates.

### High — monotonic repair can create implausible ends outside the recording

`src/lyrics_pipeline/aligner.py:267` and `:272`: an out-of-order trailing token is moved after the previous token's **end**, and the old token duration is preserved; neither the moved token nor its end is bounded by the window/audio or the next anchor. The resulting starts can be monotonic while durations and line ends remain invalid. Independent probe: starts `0, 10, 1` with the middle token ending at `100` become a token spanning `0.5–90.5` despite a following token at `1.0`. The supplied Rainbow `lyrics.raw` output contains 13 tokens ending beyond its 232.445 s recording; new-run counts are in the structural-audit table. Constrain repairs to valid neighboring/audio bounds and mark fallback durations explicitly. `flag_order` (`:294`) runs **after** repair, so zero order violations is not evidence of good acoustic alignment.

### Medium — a valid overlap configuration can hang indefinitely

`src/lyrics_pipeline/chunking.py:44` and `:56`: checking only `hop > 0` does not ensure that snapping advances the start. With 60 s of silence, `chunk_sec=30`, `overlap_sec=29` (both accepted by the CLI), the quiet-point search returns `0.05` repeatedly and the loop never finishes. The subprocess probe timed out after 3 s and was killed. Validate parameters and enforce strict forward progress after snapping. The default 30/10 configuration advanced normally on these five files.

### Medium — grammar-only LLM choices are reported as confident

`src/lyrics_pipeline/resolve.py:228`–`:236`: every parseable A/B choice leaves `uncertain=False`; there is no acoustic corroboration or calibrated confidence. `:250` also clears uncertainty when weak acoustic evidence and the text-only LLM agree, even though both are derived from the same ASR family/hypotheses and agreement is not independent confirmation. Baseline `prefer-*` policies likewise mark choices confident by convention (`:125`). The parser does constrain choices to requested IDs and A/B/unsure (`src/lyrics_pipeline/llm.py:102`), so free-form lyric invention is blocked. Keep text-only choices weak/uncertain, retain weak acoustic margins on agreement, and reserve “confident” for validated evidence. Resolver decision tables show the actual wrong-choice rates.

### Medium — the documented same-GPU LLM memory plan is not implemented

`src/lyrics_pipeline/pipeline.py:300`, `:302`, `:304` and `:311`: `_resolve` invokes Ollama with the ASR and aligner still resident. The documentation says to release these models first, but the only normal releases occur around uncached separation and after the experiment. `--ollama-keep-alive 0` releases Ollama **after** the response and does not free the already-loaded PyTorch models before inference. This is safe for the configured remote Ollama host, but a local 9B model would compete with roughly 5.5 GiB of persistent PyTorch allocations plus transient/context memory on an 8 GiB card. Explicitly sequence release → local LLM → unload → reload aligner, or keep Ollama remote/CPU. The PyTorch cap does not cap another process.

### Medium — repetition support includes phrases that never occurred

`src/lyrics_pipeline/resolve.py:137`–`:141`: removing every conflict and concatenating all agreed tokens manufactures n-grams across conflicts and song locations. The independent probe has agreed `甲乙`, a disagreement, then agreed `丙丁`; a later `甲乙丙丁` candidate receives support `0.5` and is chosen confidently although that sequence was never agreed anywhere. Count n-grams within contiguous agreed passages, with occurrence locations, and exclude the current passage rather than only context-only n-gram values.

### Medium — generation budget is inconsistent across the “full” study and cache reuse

`src/lyrics_pipeline/pipeline.py:91`: the model's generation budget is selected from the runner-wide `cfg.chunk_strategy`, not the strategy argument to `hypothesis`. `src/lyrics_pipeline/cli.py:205` runs full/fixed/overlap hypotheses through that same model under the default overlap config. Full study rows therefore use 1,024 tokens, whereas a standalone `--chunk-strategy full` uses 2,048. The cache key (`pipeline.py:177`) does not include `max_new_tokens`, so either run can reuse the other's output. This invalidates a clean comparison when generation is truncated. This review did not establish that any specific song hit that cap. Select the budget from the actual hypothesis strategy and include all output-affecting settings in the cache identity.

### Medium — display text is normalized and punctuation is discarded

`src/lyrics_pipeline/text.py:100`, `:107` and `:116`: `tokenize` stores NFKC-normalized units and discards gaps/trailing punctuation; `render` cannot recover original display text. Probe `ＡＢＣ，こんにちは！` becomes `ABCこんにちは`; `Hello—world` becomes `Hello world`. This contradicts the module's “Display text is never rewritten” claim and the existing-lyrics wording/orthography contract. It also makes literal preservation impossible even when text metrics report zero error. Retain original spans and punctuation separately from comparison keys. Precomposed Korean and canonically decomposed Hangul were handled in the probe, and Japanese prolonged vowel marks survived.

### Medium — accepted Latin text can crash timestamp character mapping

`src/lyrics_pipeline/aligner.py:88`, `:90` and `:96`: the word-to-character ownership map uses the original word length, while the compared word string is NFKC-normalized and lowercased. Unicode case conversion can change length. With normal `tokenize('İ')`, the real aligner processor returns word `İ`; lowercasing creates two code points (`i` plus combining dot), but the ownership map has only one entry. `_assign_times` raises `IndexError('list index out of range')`. This was reproduced through the actual CPU `_words`/processor path, without loading another GPU model. It does not occur in the five selected lyric sheets, but the tokenizer accepts the input. Build ownership maps and interpolation denominators from the exact normalized strings being aligned; preserve display text separately. See `unicode-case-probe.json`.

### Low — LRC minute-boundary rounding produces seconds equal to 60

`src/lyrics_pipeline/output.py:51`–`:55`: minute division occurs before centisecond rounding. `fmt_time(59.999)` returns `00:60.00`, and `119.999` returns `01:60.00`. Round to integer centiseconds before splitting minutes/seconds. No occurrence in the reviewed generated LRCs is necessary for the reproducible formatting bug.

### Low — LRC global offsets are ignored

`src/lyrics_pipeline/lyrics.py:39`: `[offset:...]` is dropped with metadata, so a reference with a declared offset is scored/aligned using unadjusted times. The probe with `[offset:1000]` preserves a 10 s tag as 10 s. Honor the chosen LRC offset convention and save the adjustment in reference provenance. The references selected here have no offset tag, so this did not alter their current scores.

### Conditional robustness issue — untimed tokens can disappear at a stitching fallback

`src/lyrics_pipeline/chunking.py:84` and `:127`: an unknown timestamp is treated as time zero; midpoint filtering can silently discard every untimed token from the later chunk. The isolated probe merges a timed `甲` with untimed `丙丁戊` and outputs only `甲`. This was reproduced at the stitch function boundary, not observed as an entire untimed ASR chunk in the five-song run. Preserve/report unplaced text and uncertainty explicitly; do not use zero as an unknown-time sentinel. No confirmed anchor-stitch duplication/drop was established for the default, fully timed chunks.

## Evaluation and reproducibility limits

- `src/lyrics_pipeline/evaluate.py:75`–`:95` filters untimed hypothesis tokens and evaluates only reference line-start tokens aligned by an exact unit match. Percentages within a tolerance are conditional on that subset; coverage and an all-reference-line success rate must accompany them. A matched repeated character can still be mapped to the wrong occurrence. These are text-anchored proxy scores, not independent onset annotations or word-boundary accuracy.

- `evaluate.py:99` holds other conflicts at the current resolver's choices. Consequently the “oracle” and even its decisive denominator can change between resolvers. Decision accuracy is useful marginal edit-distance evidence, not a common human-annotated conflict test set or a global minimum-error oracle. It also measures orthographic MER, not Japanese reading CER.

- Japanese reading CER uses dictionary conversion (`evaluate.py:60`), not a gold sung-pronunciation reference. Uncommon/poetic kanji and Latin hooks can be misread by the converter. MER and reading CER should both remain visible.

- Hypothesis cache identity (`pipeline.py:177`) omits model/checkpoint revisions, generation budget, aligner-window/pass settings and library versions; language-ID cache (`:161`) lacks version/settings identity. Hugging Face model loads (`asr.py:32`, `aligner.py:30`) do not pin revisions. Ollama uses a mutable model tag and raw responses are retained only on the temporary resolver object (`llm.py:42`, `:95`, `:98`), not as complete run artifacts. Dependency locking helps, but does not fully reproduce model/cache/remote state. Capture revisions/digests, effective generation settings, raw LLM responses, cache provenance, and seeds/backend settings.

- `Profiler` measures process-wide allocator peaks, including models retained from earlier pipelines, not incremental cost attributable to one stage. Cached separation is still named `separate:*` and can show a high resident ASR baseline despite doing no separation. `total_seconds` is the sum of recorded stages, not end-to-end wall time; it omits many cache reads, audio decoding and metric-writing work. “nvml_used_gb” actually uses CUDA's device-wide free-memory query (`gpu.py:36`) and is not recorded by `Profiler`. Treat those numbers as explicitly scoped measurements.

- `pipeline.py:164` uses MelBand separation for automatic language ID even in the `raw` pipeline. For a known language, pass `--language` to compare a genuinely separation-free raw path and avoid that startup cost.


## Improvements and recommended workflow

1. Fix final-status flag propagation and constrain timestamps/durations to valid neighbor/window/audio bounds before tuning accuracy. Preserve raw estimates separately from repaired output so the reviewer can identify how much was interpolated.

2. Obtain exact-recording lyric sheets and human line-onset annotations, particularly for the choir. Preserve cue offsets and distinguish externally provided lyrics from ASR-only recognition in every score.

3. For known songs with verified lyrics, separate vocals, obtain short-chunk ASR anchors, then align the published lyrics. The lyric-only activity prior is unreliable on a mix and may drift even on stems. Where a matching synced LRC is already available, use its times to choose local alignment windows rather than pretending the lyrics-only method independently discovered them.

4. For ASR-only operation on an RTX 2060 Super: one separator, fp16, batch size 1, known language where possible, ~30 s chunks. For an accuracy-oriented general baseline, use the tested 30/10 overlap strategy with BS-RoFormer; for a cheaper pass or recordings where fixed wins, use fixed. BS-RoFormer is the stronger aggregate primary baseline on these four verified-recording references; MelBand is better for AshVeit/Mandarin and the provisional choir. If a language-specific prior is available, choose from those results. Retain overlap as an optional boundary-recovery pass, with progress validation and unplaced-text preservation.

5. Use an acoustic two-stem hybrid only when the extra separation/scoring cost is justified by a specific song’s gain; do not assume it beats the stronger single stem. Treat all conflicts as reviewable evidence, with honest uncertainty. Repetition needs contiguous-passage support fixed. LLM-only should remain optional text evidence, never a confidence oracle.

6. Pin model/checkpoint revisions, cache output-affecting configuration and remote model digest/response, distinguish cold/cache timings, and record process/device memory alongside allocator peaks. Confirm compatibility, total memory headroom and performance on the actual 2060 Super.

## Remaining limitations and artifact integrity

No actual RTX 2060 Super execution, human listening session, exact choir gold transcript, or word-boundary gold benchmark was available/performed. These limitations are material; this report does not claim a fully independent listening-based validation. Reference searches found lyric sheets for all compositions but no verified choir-specific sheet or synced lyrics for the two Japanese songs. No timestamps were invented for those references.
Source/test/project hash recheck: 0 changed files. `src/`, `tests/`, `pyproject.toml`, and `uv.lock` remained unchanged since the captured baseline.
All review scripts, logs, intermediate evidence and outputs are under `review-results/`; researched inputs are under `refs/`; this report is `REVIEW.md`. No commits or pushes were made.

## Whisper addendum (RTX 4070 Ti SUPER, uncapped; 2026-10-08)

32 tests passed (both GPU smoke tests); all three five-song/no-LLM matrices completed with zero pipeline failures and zero recomputed metric mismatches. Same four firm references: Mel+BS/acoustic pooled MER **23.54% large-v3 / 74.81% turbo / 32.29% Qwen**. Rainbow MelBand overlap independently reproduces **12.94% / 28.95% / 48.46%**. Whisper has major silence/repetition failures and regresses on Mandarin; all eight exact-silence probes returned text. Large-v3/turbo matrix peaks **10.003/12.143 and 9.214/11.064 GiB allocated/reserved**, exceeding an 8 GiB budget even at acoustic-scoring stages. Qwen's uncapped cached-hypothesis baseline is **6.344/7.051 GiB**; its ASR timings remain cached.

Supplied-lyrics final token timelines are exactly identical across backends on both synced references despite different anchor coverage. The prior alignment/flag/duration findings remain unresolved. See `REPORT.md` → **Whisper comparison (RTX 4070, uncapped)** and `review-results/whisper-addendum/verification.json` for the full measured comparison. Source, tests, dependencies and refs were unchanged; no database/API, commit or push was used.
