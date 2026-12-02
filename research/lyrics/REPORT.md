# Multilingual timestamped lyrics: pipeline study

Branch `study/lyrics`, directory `research/lyrics/`. Test songs are in `Test/` at the repository root: two Japanese, one Korean, one Cantonese, and one Mandarin. The original development reference lyrics came from LRCLIB and are stored in the gitignored `refs/` folder. The independent review expanded the selected set to five references from LRCLIB and UtaTen; the current four firm references and provisional choir comparison appear in the Whisper section below. Only three songs had usable references during development: Rainbow (KO, time-synced), Love and Hate (JA, plain text), and 寂寞大道 (Cantonese, plain text of the original 容祖兒 lyrics; the test file is a choral cover). Per-song results are in `results/summary.md` and `results/summary.json`. The independent review is in `REVIEW.md`.

> **Hardware caveat, corrected 2026-10-08.** The original development numbers below were measured on the RTX 4070 family PC with an **8 GiB PyTorch allocator cap** in fp16. That cap does not reproduce whole-device VRAM, Turing kernels, OOM behavior or speed on an RTX 2060 Super. The new Whisper comparison uses the actual **RTX 4070 Ti SUPER (16 GB), uncapped**. No real 2060 Super was tested.

**ASR recommendation changed for this 16 GB PC:** large-v3 + MelBand/BS acoustic resolution has the lowest measured pooled MER on the four compatible references. Keep Qwen for the tested Mandarin song and for supplied-lyrics alignment; turbo has serious repetition failures. Details and the unchanged 8 GB recommendation are in **Whisper comparison (RTX 4070, uncapped)** below. The CLI default remains `qwen`.

## Recommendation for an RTX 2060 Super

**Pipeline: `hybrid-mel-bs` + `acoustic` resolver (the CLI default).**

1. Separate vocals with **both** MelBand-RoFormer (Kim) and BS-RoFormer (viperx 1297). One at a time, about 2.2 GiB maximum in the original measurements.
2. Run Qwen3-ASR-1.7B (fp16) on each vocal stem in **30 s chunks**, with the language forced from the language-ID step.
3. Diff the two transcripts at character/word level. Resolve each conflict by **teacher-forced Qwen3-ASR log-likelihood on the vocal stems**. Keep both hypotheses and mark low-margin decisions `uncertain`.
4. Align with Qwen3-ForcedAligner-0.6B on the MelBand vocals, using **overlapping 30 s windows (15 s hop)** and keeping each token's most central estimate.
5. If published lyrics exist, use **`lyrics+asr`**: lyric text anchored by the ASR timeline, then aligned on vocals. It gives the best timing and correct orthography.

The original Qwen runs peaked at **6.1–6.3 GiB allocated** (≤7.4 GiB in the original full-song experiment). The current uncapped cached-hypothesis baseline peaks at **6.344 GiB allocated / 7.051 GiB reserved**. These allocator measurements support Qwen as the 8 GB candidate; whole-device fit on an actual 2060 Super is unverified. Both measured Whisper acoustic-hybrid paths exceed 8 GiB allocated. The LLM resolver is optional and adds about 30–75 s per song. On average it did not beat acoustic rescoring (details below), so leave it off unless you want a second opinion recorded in the JSON.

## Results

**Historical development results:** the following tables retain the original three-reference subset, including the provisional choir composition reference. They are preserved for history; the new section uses the independently selected references, excludes the choir from firm aggregates, and supersedes the recommendation for the 16 GB PC.

MER is the mixed error rate over CJK characters, kana, Hangul syllables, and Latin words, lower is better. Chinese is folded to Simplified on both sides. "JA rd" is dictionary-derived CER after converting both sides to hiragana; it reduces script differences but can also hide homophone/meaning errors and includes Latin characters.

### The three primary pipelines (audio → Qwen3-ASR → ForcedAligner)

| song (language) | raw MER | MelBand MER | BS-RoFormer MER | raw → MelBand → BS line-start median abs error / ≤1 s |
|---|---|---|---|---|
| Love and Hate (JA) | 63.5% (rd 52.6%) | 54.4% (rd 39.8%) | **52.8%** (rd 37.5%) | – (plain reference) |
| Rainbow (KO) | 54.2% | 49.2% | **39.4%** | 2.76 s / 50% → **0.57 s / 73%** → 0.49 s / 67% |
| 寂寞大道 (Cantonese) | 33.1% | **27.2%** | 30.7% | – (plain reference) |
| mean | 50.3% | 43.6% | 41.0% | |

**Vocal separation helped all three original Qwen development comparisons.** It improves ASR text by 6–15 MER points, and it is essential for alignment. On the raw mix, lyrics-only alignment fails outright (13.9 s median error, vs 0.45 s on vocals). Neither separator wins consistently on text: BS-RoFormer won two of three songs, MelBand one.

### Hybrid resolution (mean MER over the three referenced songs)

| pipeline | prefer-a | prefer-b | repetition | acoustic | llm | acoustic+llm |
|---|---|---|---|---|---|---|
| raw + MelBand | 50.3 | 43.6 | 44.0 | 43.0 | 45.1 | 43.0 |
| raw + BS-RoFormer | 50.3 | 41.0 | 42.1 | 40.9 | 42.0 | 40.8 |
| **MelBand + BS-RoFormer** | 43.6 | 41.0 | 40.9 | **39.5** | 41.4 | **38.6** |

Decision accuracy against a per-conflict oracle (the side that lowers error vs the reference, in `summary.json → decisions`):

- **Acoustic rescoring on the vocal stems** picks the better side in 60–76% of decisive conflicts (56–79% for its confident decisions). In the MelBand+BS hybrid it beats always-prefer-B on two songs and ties on the third (63–69% vs 50–63%).
- **Rescoring on the raw mix is worse than always picking the separated hypothesis.** Simulated from stored scores: 18/35 and 20/31 correct for raw-mix scoring vs 26/35 and 26/31 for vocals-only. The resolver therefore decides on vocal stems only and stores raw-mix scores as evidence.
- **The LLM (qwen3.5:9b, text only) adds little on its own.** Its decision accuracy (41–76%) is at or below always-prefer-B in 8 of 9 song/pipeline pairs, and on 寂寞大道 raw+MelBand it was 41% vs 62% for prefer-B. Used only where acoustic evidence is weak (`acoustic+llm`), it gave +0.9 points on MelBand+BS, but one song moved the other way, so treat that as noise-level.
- **Deterministic `repetition` is accurate when it fires but rarely fires.** It was 100% correct on confident decisions in two songs, but it leaves 70–95% of conflicts uncertain. Its value is as a tie-breaker, not as a resolver.

**Uncertainty is preserved.** Every conflict in the `.json` keeps both texts, time span, per-audio scores, LLM reason, policy, and oracle (when a reference exists). Tokens from uncertain conflicts carry an `uncertain` flag. The LLM may only answer A/B/unsure; it can never introduce new text, and it never overrides a confident acoustic decision.

### ASR chunking: is "overlapping chunks" a good strategy?

| audio | full song | fixed 30 s (quiet cuts) | overlap 30 s / 10 s (stitched) |
|---|---|---|---|
| raw, mean MER | 78.5% | 52.3% | 50.3% |
| MelBand | 54.4% | **41.8%** | 43.6% |
| BS-RoFormer | 63.9% | 45.4% | **41.0%** |

- **In the original Qwen study, a single full-song pass is clearly bad.** The model drops large passages, and on mixed JA/EN audio it collapses into repetition loops ("I hate you. Don't forget me." ×80).
- **Chunking at about 30 s is necessary for the original Qwen study.** Overlap vs fixed is a wash on average, but either can win a single song by 10–15 points (Rainbow MelBand overlap: 33.0% with unsnapped edges, 49.2% with edges snapped to quiet points). Qwen3-ASR output on singing is highly sensitive to exactly where a chunk starts.
- That variance is why combining two hypotheses (`hybrid-mel-bs`) is more robust than tuning one segmentation.
- The overlap stitcher cuts inside a run of ≥2 units that both chunks agree on (same text within 2 s) nearest the overlap midpoint. It fell back to a time cut (flagged `chunk_boundary_unverified`) at 0–4 boundaries per song. Boundary duplicates/drops are covered by unit tests but were not audited line-by-line on real output (see `REVIEW.md`).
- Overlap costs about 1.5× the ASR time of fixed chunks. Verdict: overlapping chunks are fine but not a significant win on their own. The robust gain comes from multiple hypotheses plus acoustic resolution.

**Mixed-language songs are supported.** Forcing the song's main language (e.g. Japanese) still transcribes English hooks. Auto language ID must not be used per song: on Love and Hate it answered "English" and dropped all Japanese. The language-ID step lets any CJK evidence win over English. For Chinese it distinguishes Mandarin from Cantonese by comparing the model's confidence under each (寂寞大道: Cantonese −0.34 vs Mandarin −0.46 mean token log-prob; 誘惑的街: Mandarin −0.05 vs −0.14). Forcing Cantonese on 寂寞大道 cut MER from 40% to 29%. The aligner tokenizer is chosen per line by script (nagisa/soynlp/char), so JA/KO/ZH/EN lines can coexist.

### Timestamps (Rainbow, synced LRCLIB reference; `results/1_-_4_Rainbow/align-study.json`)

Reference text, oracle line windows, MelBand vocals:

| aligner windowing | median abs error | ≤0.5 s | ≤1 s |
|---|---|---|---|
| contiguous 20 s | 0.77 s | 40% | 55% |
| contiguous 30 s | 0.58 s | 40% | 62% |
| contiguous 60 s | 0.98 s | 42% | 53% |
| contiguous 120 s | 22.2 s | 18% | 23% |
| contiguous 170 s | 2.4 s | 23% | 35% |
| **overlapping 30 s / 15 s, keep central estimate** | **0.43 s** | **62%** | **77%** |
| same on BS-RoFormer vocals | 0.48 s | 55% | 75% |
| same on raw mix | 0.95 s | 35% | 55% |

- The aligner is speech-trained and unreliable on long sung windows and at window edges. A phrase after silence or a cut gets pulled to the edge; errors equal to the window padding were observed. Overlapping windows avoid both failure modes.
- **Lyrics-only alignment** (no ASR; lines spread over vocal activity, then three overlapping passes) reaches a 0.45 s median and 70% within 1 s on vocals.
- **`lyrics+asr`** (lyrics anchored to ASR times) reaches 0.44 s and 73%.
- **ASR-only pipelines** score 0.49–0.57 s and 67–76%, but only on the 50–58% of reference lines whose first word the ASR got right.
- **LRCLIB timestamps are external lyric cues, not independently annotated acoustic ground truth.** No human vocal-onset validation or reference-offset calibration was performed in the independent review or Whisper comparison; the observed residual errors cannot be attributed solely to a cue convention.
- Output times are made monotonic. Outlier tokens are re-interpolated between the longest non-decreasing run of anchors and flagged `time_interpolated`.

### Performance and VRAM (original 8 GiB allocator cap, fp16, RTX 4070 family)

| stage | time per ~3–5 min song | peak allocated (GiB) |
|---|---|---|
| MelBand-RoFormer separation | 46–93 s | 2.2 GiB |
| BS-RoFormer separation | ~95 s | 1.6 GiB |
| language ID (+ Mandarin/Cantonese check) | 17–33 s | 4.4 GiB |
| Qwen3-ASR, one audio variant, 30 s chunks | 7–18 s typical; 27–38 s when a chunk loops to `max_new_tokens` | 5.8 GiB (ASR + aligner resident) |
| aligner, overlapping windows | < 1 s | 5.8 GiB |
| acoustic resolution (~25–50 conflicts × 2–3 audios) | 5–10 s | 6.1–6.3 GiB |
| LLM resolution (Ollama on another host, ~20 tok/s) | 30–75 s | 0 GiB locally |
| **overall peak** | | **6.1–6.3 GiB** (7.4 GiB with full-song ASR) |

Historical unmeasured estimate, not validated in this round: on a 2060 Super the recommended pipeline should take roughly 6–8 minutes per song, about half of it in separation. Qwen3.5-9B Q4 needs ~6.6–6.9 GB, so it **cannot** share an 8 GB card with the ASR models. If it runs locally, release the ASR/aligner first (`Models.release()`) and use `--ollama-keep-alive 0`. Given its measured value, skipping it is the better trade.

Turing has no native bf16. fp16 and bf16 produced near-identical transcripts in a spot test, so fp16 is the default.

## Things that did not work, or need care

- **Qwen3-ASR auto language ID on songs**: unusable (see above). Always force a language.
- **Full-song alignment, or ≥60 s windows**: unreliable.
- **Sliding alignment of untimed text in 170 s windows**: a 5–9 s median error. It was removed in favour of the activity prior + overlapping passes.
- **Snapping token starts to vocal onsets**: no measurable effect. It was removed.
- **Ollama structured output (`format` JSON schema) with qwen3.5 and `think: false`** was ignored, and an unbounded request ran 18 minutes. Fixed with a line protocol (`<id>: A|B|unsure - reason`), batches of 12 conflicts, and `num_predict` caps. Unparseable answers count as "unsure".
- In the original Qwen Love and Hate comparison, Japanese MER stays high (≈50%) even at the best setting; the current Whisper fixed-chunk result is lower (37.4%), and AshVeit improves much more. Love and Hate is a fast, heavily produced song; the reading-level CER (35%) shows part of the error is kanji/kana orthography. Expect much better results on clearer vocals and from `lyrics+asr` when lyrics exist.
- Evaluation coverage remains small. Original development used three references and one synced song; the independent review and Whisper comparison use five references, of which four are recording-compatible and two are synced. Do not generalize small differences to other recordings.

## Possible improvements

- **Use more hypotheses with the same acoustic resolver.** For example, fixed + overlap per stem, or a third separator (e.g. a Mel-RoFormer karaoke model to strip backing vocals), combined via ROVER-style multi-way alignment instead of chained pairs. Chaining four ways was inconsistent in a quick test.
- **Constrain ASR repetition loops**: a lower `max_new_tokens` per 30 s chunk, or a repetition penalty, then re-run the affected chunk with shifted boundaries.
- **Feed published lyrics as Qwen3-ASR `context`** (biasing) before `lyrics+asr`. This is supported by the API but untested here.
- **Rate timing confidence** from the agreement of overlapping-window estimates, and flag lines where estimates disagree by more than 0.5 s.

## Whisper comparison (RTX 4070, uncapped)

Independent test addendum, 2026-10-08. The actual card is **NVIDIA GeForce RTX 4070 Ti SUPER**, 16376 MiB physical memory from NVIDIA-SMI and **15.591 GiB CUDA-visible** memory. Python 3.12.15, torch 2.11.0+cu128 / CUDA runtime 12.8, Transformers 4.57.6 and qwen-asr 0.0.6 were used; full versions are in [environment.json](review-results/whisper-addendum/environment.json). All three experiment commands used **`--vram-gb 0`**, fp16 and `--no-llm`, in separate serial GPU processes. No database, API, commits or pushes were involved; implementation, tests, dependency files and references were preserved.

**Method.** Five existing `refs/` references were used unchanged: AshVeit (Japanese), Love and Hate (Japanese/English), Rainbow (Korean/English, 74-line synced reference), 誘惑的街 (Mandarin, synced), and 寂寞大道 (Cantonese choir, provisional composition reference). Firm aggregates pool the first four and exclude the choir. These are the independently selected references documented in `REVIEW.md`, rather than the earlier three-reference development subset. Chinese script is folded to Simplified for MER; Japanese reading CER is dictionary-derived and does not prove phonetic correctness. No new human listening/onset annotation was performed.

**Implementation verified.** `WhisperEngine` calls the Transformers ASR pipeline with `openai/whisper-large-v3` or `openai/whisper-large-v3-turbo`, fp16, beam count 5, forced song language and internal `chunk_length_s=30`. Qwen3-ASR still supplies language ID and acoustic scores; Qwen3-ForcedAligner still supplies initial chunk and final overlapping-window timestamps. Only hypothesis text generation switches backend. Whisper hypothesis keys append `.<asr model>`; Qwen keys are unchanged. The implementation passes no Whisper text context, explicit repetition penalty or separate silence rejection. Transformers printed its experimental seq2seq chunking warning; the measurements describe this implementation, not Whisper's native long-form decoding.

**Cache control.** `review-results/whisper-addendum/cache/` reused original stems/models and individual Qwen/language cache files by symlink; it started with no Whisper hypotheses, including no copy of the implementer's Rainbow quick check. Every Whisper song/audio/strategy hypothesis was generated independently on this GPU. Qwen text and initial chunk alignment were cache hits; their `seconds` values are inherited measurements, **not fresh uncapped ASR times**. Final alignment, resolver decisions and evaluation were rerun for every backend. Model initialization is included in the first ASR stage of each Whisper process, with models remaining resident across songs.

**Tests.** `UV_CACHE_DIR=review-results/uv-cache uv run pytest -q`: **32 passed in 31.85 s**, including 30 unit tests and both GPU smoke tests; no failures to quote. The existing Qwen GPU smoke test itself calls `cap_vram(8)`; its process exited before the uncapped experiments. The Whisper smoke test uses turbo with one beam; the matrices use five beams. The recorded terminal outcome is in `review-results/whisper-addendum/pytest.log`.

Full per-song artifacts: [large-v3](results-whisper-large-v3/summary.md), [turbo](results-whisper-large-v3-turbo/summary.md), [Qwen uncapped runner / cached hypotheses](results-qwen-uncapped/summary.md). Independent metric recomputation, exact all-lines timing counts, profiles and diagnostics are under `review-results/whisper-addendum/`; full chunk-strategy timing is retained in [comparison.json](review-results/whisper-addendum/comparison.json). Commands are in Reproduce below.

### Findings and updated recommendation

| Backend | Pooled raw MER | Pooled MelBand MER | Pooled BS MER | Pooled Mel+BS/acoustic MER | Fresh ASR stages, 45 hypotheses | Matrix peak allocated / reserved |
| --- | --- | --- | --- | --- | --- | --- |
| Whisper large-v3 | 47.91% | 33.88% | 26.62% | **23.54%** | 1235.58 s | 10.003 / 12.143 GiB |
| Whisper large-v3-turbo | 58.75% | 32.84% | 76.24% | 74.81% | 347.41 s | 9.214 / 11.064 GiB |
| Qwen3-ASR-1.7B | 40.37% | 34.43% | 32.62% | 32.29% | cached; stored ASR sum 582.84 s | 6.344 / 7.051 GiB |

The four firm references contain **1818 MER units**; pooled Japanese reading CER uses **1306 reading characters** from the two Japanese references. All three matrices completed **45 hypothesis/strategy rows and 90 final pipeline runs per backend**, with **zero pipeline failures**. Independent recomputation found **zero text/timing metric mismatches**. Both Whisper matrices had 45 fresh ASR stages; Qwen had none. LLM resolvers were not run in this round.

- **The Rainbow quick check reproduces independently.** MelBand overlap MER is **12.94% large-v3 / 28.95% turbo / 48.46% Qwen** on the unchanged 74-line reference. Large-v3's fresh ASR time for that hypothesis was **16.74 s**. On AshVeit, the same input/strategy yields **9.22% / 14.80% / 29.33%** MER; large-v3 reading CER is **3.64%**, versus Qwen's **17.34%**.
- **There is no universal Whisper win.** 誘惑的街 MelBand overlap gives **55.44% / 18.15% / 4.64%**; large-v3's 236 insertions dominate that regression. Large-v3 BS overlap and the acoustic two-stem hybrid reduce it to **15.93% / 15.32%**, still above Qwen. Love and Hate remains difficult: large-v3 MelBand **fixed** is **37.40% MER / 23.24% reading CER**, versus **49.02% / 34.56%** for overlap. Turbo's overlap BS hypothesis reaches **204.72% MER** and its two-stem acoustic hybrid **212.40%**. Neither overlap nor a second stem consistently protects against Whisper loops.
- **Hybrids help large-v3 in aggregate, but do not guarantee a better song.** Mel+BS/acoustic pools **428/1818 errors (23.54%)**, versus Qwen's **587/1818 (32.29%)**. It is the best tested non-LLM overlap pipeline for each of those two backends. Large-v3 MelBand alone is better than its hybrid on AshVeit and Love and Hate. Turbo's best tested overlap pipeline is **raw+MelBand/acoustic, 32.67%**, rather than the two-stem hybrid; this does not remove its mixed-language failure risk. Prefer/repetition/acoustic rows below show all alternatives.
- **Timing improves mostly through coverage, rather than a different aligner.** Rainbow MelBand's large-v3 median/mean is **0.280/0.897 s** on **57/74** lines, versus Qwen's **0.310/0.706 s** on **41/74**. Its all-lines ≤1 s rate rises from **31/74 (41.9%)** to **42/74 (56.8%)** even though the conditional mean is worse. For 誘惑的街, large-v3's conditional median is lower (**0.78 vs 0.82 s**), but its all-lines ≤1 s rate is worse (**27/38 = 71.1% vs 32/38 = 84.2%**), reflecting lower coverage. These results do not establish trusted word boundaries or calibrated human vocal onsets.
- **Whisper anchors did not change the final `lyrics+asr` timing on either synced song.** Rainbow anchor match coverage is **87.5% large-v3 / 83.1% turbo / 66.2% Qwen**. Nevertheless, the final token text/start/end arrays are exactly identical across all three fresh runs for both songs: Rainbow median/mean **0.280/0.588 s**, **65/74 (87.8%)** all lines within 1 s; 誘惑的街 **0.820/1.037 s**, **35/38 (92.1%)**. Both have 100% timing coverage and no inserted repeats. Anchors select approximate alignment windows; the aligner replaces token times and runs two passes. No final timing benefit from switching these supplied-lyrics anchors to Whisper was measured.
- **Turbo is faster, with a substantial accuracy cost on some inputs.** Fresh ASR stage sums were **1235.58 vs 347.41 s** (large-v3 vs turbo, 3.56×), while full matrix stage sums were **1440.28 vs 572.18 s** (2.52×). These exclude cold separation and fresh language ID. Qwen's **174.17 s** current stage sum excludes cached ASR/chunk alignment and cannot be used as a cold speed comparison.
- **The measured Whisper acoustic-hybrid paths do not fit an 8 GiB budget.** Acoustic scoring itself reached **10.003 GiB allocated for large-v3** and **9.214 GiB for turbo**, with Whisper, Qwen ASR and the aligner co-resident; this is not solely a full-song ASR peak. Reserved maxima were **12.143 / 11.064 GiB**. CUDA context/desktop memory is excluded, and no real 8 GB/Turing card was tested. These processes ran successfully on the 16 GB PC.

**Recommendation for this PC, updated:** when lyrics are unavailable and one fixed pipeline must cover these four compatible recordings, use **`--asr whisper-large-v3 --pipeline hybrid-mel-bs --resolver acoustic --vram-gb 0`** with the default overlap strategy: it has the lowest tested pooled MER. Keep its conflicts/repetition evidence for review. **Use Qwen for the tested Mandarin song**; the choir also favors Qwen against its provisional proxy, but needs a cover-specific reference. For a fast Japanese/English track, inspect a fixed-chunk alternative before accepting overlap output. **Do not make turbo the quality default** on this evidence. With matching published lyrics, retain **Qwen + `lyrics+asr` on MelBand**: Whisper added cost and memory without changing the final timing on either synced reference. These are recommendations for this small measured set, not a universal multilingual ranking.

**RTX 2060 Super:** retain the **Qwen** recommendation above. This round changes the suggested ASR for the 16 GB PC, but does not justify replacing Qwen on an 8 GB card with either unchanged Whisper acoustic-hybrid path. Actual 2060 Super speed and whole-device fit remain unmeasured. The CLI's source default remains `qwen`; no implementation change was made.

### Whisper failure examples

All excerpts below are short; full research outputs remain in the result folders. **Error rates may exceed 100%** because insertions are divided by reference length. Japanese reading CER also counts the Latin characters in English hooks; it is not a Japanese-only gold phonetic metric.

| Probe / input | large-v3 | turbo |
| --- | --- | --- |
| 10 s exact digital silence, forced Japanese | `ご視聴ありがとうございました` | same nonempty phrase |
| same, forced Korean | subtitle/advertising boilerplate beginning `자막 제공` | beginning `한글자막 제공` |
| same, forced Chinese | `请不吝点赞` subscription boilerplate, 330 output characters | same boilerplate, 23 characters |
| same, forced Cantonese | `你是誰?` loop, 554 characters | French `Sous-titrage Société` loop, 239 characters |
| 誘惑的街 raw 0–20 s, before the reference's first lyric at 40 s | credits beginning `詞曲 李宗盛` | `Zither Harp` loop, 1221 characters |
| same 0–20 s MelBand / BS vocal stems | subscription boilerplate; 23 / 330 characters | subscription boilerplate; 23 / 23 characters |

The digital-silence inputs are exact zeros (RMS 0), so their nonempty outputs directly demonstrate hallucination. The song intro has raw RMS **0.03395**, versus **4.62×10⁻⁵ / 6.83×10⁻⁶** for the vocal stems. This is a concrete candidate for instrumental/near-silence hallucination; its instrumental status was **not human-verified**. The raw/MelBand/BS probes and full outputs are in [probes.json](review-results/whisper-addendum/probes.json); both engines used fp16, five beams and no cap.

- **Repetition survives internal chunking and hybrid scoring.** Large-v3 choir full/fixed hypotheses contain **444 consecutive `ba` units**; raw overlap contains **147 repetitions of `做乜`**. Turbo choir raw overlap contains **420 consecutive `巴` units** and MelBand overlap repeats an English two-word phrase **64 times**. Ordinary choir lyric differences remain provisional; the long repeated decoder output is inspectable independently of reference identity. On Love and Hate, turbo BS overlap repeats a two-kana unit **394 times**; the acoustic hybrid still has **853 insertions**, so Qwen likelihood rescoring is not an effective loop rejection rule here. Large-v3 also loops on full-song inputs, including Japanese and Korean; its internal 30 s chunking is not sufficient protection.
- **Script choice affects presentation and anchors.** Large-v3 誘惑的街 MelBand output mixes scripts (15 characters change under Traditional→Simplified conversion), while turbo has zero such converted characters; both choir MelBand outputs retain Traditional characters (78 / 42 converted characters). For example, reference `對` can become `对`. MER folds this difference away, but anchor matching uses the original script keys. On AshVeit both Whisper variants render reference `咎` as `とが`; reading CER also treats replacements such as `地`→`血` as equivalent despite different meaning. Reading scores therefore cannot replace orthographic/semantic review.
- **Forced language does not guarantee correct mixed-language text.** Large-v3 retains Rainbow's English `Colors`, where Qwen transliterates the hook; it also substitutes `possible` for `impossible` in one passage. On Love and Hate, large-v3 turns reference `Go My Way` into `5枚目`. Turbo's Cantonese silence result is French despite the forced Cantonese token. Its real choir output also contains English loop material. Language forcing is useful configuration, not a silence detector or an output-language guarantee.

The alignment/flag/duration concerns in `REVIEW.md` remain unresolved by this ASR-only comparison. No source, test or dependency fixes were attempted.


### Accuracy by audio input and chunk strategy

Each song cell is **MER / Japanese reading CER / ASR seconds** (non-Japanese: MER / seconds). Whisper seconds are fresh; Qwen seconds are the stored hypothesis-cache measurements. `full` is one outer song input, internally chunked by Transformers for Whisper; fixed and overlap retain the existing outer quiet-point cuts and stitcher.

#### 1 - 1 AshVeit

| Audio | Strategy | large-v3 | turbo | Qwen |
| --- | --- | --- | --- | --- |
| raw | full | 70.1% / 66.0% / 33.23 s | 19.0% / 10.7% / 11.81 s | 81.6% / 75.0% / 31.42 s |
| raw | fixed | 15.9% / 9.2% / 13.57 s | 17.6% / 9.6% / 3.44 s | 34.1% / 23.1% / 6.87 s |
| raw | overlap | 16.2% / 8.3% / 19.98 s | 20.4% / 12.4% / 4.72 s | 36.6% / 24.8% / 10.66 s |
| melband | full | 18.2% / 13.7% / 16.76 s | 18.4% / 13.1% / 3.72 s | 62.6% / 53.5% / 4.93 s |
| melband | fixed | 10.3% / 4.7% / 12.68 s | 16.8% / 10.7% / 2.88 s | 31.8% / 18.4% / 7.34 s |
| melband | overlap | 9.2% / 3.6% / 16.96 s | 14.8% / 6.9% / 3.97 s | 29.3% / 17.3% / 10.55 s |
| bsroformer | full | 22.9% / 16.1% / 17.1 s | 19.6% / 12.0% / 3.36 s | 58.7% / 43.5% / 6.4 s |
| bsroformer | fixed | 11.2% / 5.6% / 12.54 s | 16.5% / 10.1% / 2.82 s | 31.3% / 18.2% / 7.45 s |
| bsroformer | overlap | 21.2% / 13.1% / 17.31 s | 23.5% / 13.5% / 3.93 s | 33.0% / 19.3% / 10.49 s |

#### 1 - 10 Love and Hate

| Audio | Strategy | large-v3 | turbo | Qwen |
| --- | --- | --- | --- | --- |
| raw | full | 142.9% / 98.1% / 35.38 s | 100.2% / 71.5% / 7.51 s | 89.8% / 83.7% / 22.27 s |
| raw | fixed | 55.1% / 37.0% / 20.24 s | 123.8% / 144.7% / 7.1 s | 64.2% / 49.3% / 32.82 s |
| raw | overlap | 54.7% / 36.6% / 25.73 s | 146.6% / 232.8% / 9.61 s | 63.6% / 52.4% / 14.12 s |
| melband | full | 57.1% / 47.1% / 19.12 s | 61.2% / 48.1% / 5.38 s | 78.5% / 57.9% / 9.65 s |
| melband | fixed | 37.4% / 23.2% / 18.24 s | 124.6% / 77.5% / 6.18 s | 52.9% / 40.3% / 10.24 s |
| melband | overlap | 49.0% / 34.6% / 29.3 s | 63.4% / 152.9% / 14.69 s | 54.5% / 39.8% / 37.65 s |
| bsroformer | full | 62.0% / 50.7% / 19.8 s | 223.2% / 145.8% / 10.6 s | 68.1% / 52.2% / 8.76 s |
| bsroformer | fixed | 53.5% / 32.7% / 19.81 s | 304.7% / 184.5% / 8.85 s | 56.5% / 42.8% / 10.2 s |
| bsroformer | overlap | 53.7% / 36.0% / 27.04 s | 204.7% / 125.3% / 9.01 s | 52.9% / 37.5% / 15.17 s |

#### 1 - 4 Rainbow

| Audio | Strategy | large-v3 | turbo | Qwen |
| --- | --- | --- | --- | --- |
| raw | full | 23.5% / 17.28 s | 40.8% / 6.43 s | 84.7% / 10.08 s |
| raw | fixed | 28.7% / 14.07 s | 115.3% / 7.55 s | 52.6% / 10.88 s |
| raw | overlap | 36.2% / 20.42 s | 38.4% / 8.73 s | 55.5% / 15.27 s |
| melband | full | 131.1% / 39.01 s | 44.5% / 4.93 s | 56.6% / 9.72 s |
| melband | fixed | 21.5% / 14.02 s | 39.9% / 4.08 s | 46.5% / 13.24 s |
| melband | overlap | 12.9% / 16.74 s | 28.9% / 4.4 s | 48.5% / 18.43 s |
| bsroformer | full | 131.8% / 38.45 s | 29.8% / 4.54 s | 79.8% / 12.74 s |
| bsroformer | fixed | 12.7% / 13.26 s | 23.7% / 3.38 s | 43.0% / 12.62 s |
| bsroformer | overlap | 12.3% / 16.56 s | 38.4% / 6.95 s | 39.5% / 16.98 s |

#### 2 - 1 誘惑的街

| Audio | Strategy | large-v3 | turbo | Qwen |
| --- | --- | --- | --- | --- |
| raw | full | 16.1% / 24.13 s | 18.8% / 5.59 s | 9.3% / 9.04 s |
| raw | fixed | 20.6% / 23.47 s | 17.5% / 5.42 s | 5.7% / 9.25 s |
| raw | overlap | 74.6% / 42.64 s | 15.1% / 7.06 s | 5.4% / 13.51 s |
| melband | full | 84.7% / 38.08 s | 36.1% / 5.42 s | 13.3% / 8.45 s |
| melband | fixed | 127.6% / 43.43 s | 20.0% / 4.72 s | 4.4% / 9.06 s |
| melband | overlap | 55.4% / 41.7 s | 18.1% / 6.86 s | 4.6% / 14.06 s |
| bsroformer | full | 30.6% / 36.53 s | 40.5% / 5.77 s | 13.1% / 8.72 s |
| bsroformer | fixed | 27.8% / 34.91 s | 28.8% / 5.35 s | 5.7% / 9.29 s |
| bsroformer | overlap | 15.9% / 45.48 s | 17.5% / 7.3 s | 5.2% / 14.26 s |

#### 1 - 1 寂寞大道 (provisional composition reference)

| Audio | Strategy | large-v3 | turbo | Qwen |
| --- | --- | --- | --- | --- |
| raw | full | 302.8% / 36.71 s | 350.9% / 16.05 s | 61.0% / 5.84 s |
| raw | fixed | 203.8% / 22.63 s | 555.4% / 16.63 s | 41.5% / 7.07 s |
| raw | overlap | 158.5% / 63.59 s | 193.0% / 11.92 s | 33.1% / 31.41 s |
| melband | full | 258.2% / 46.14 s | 489.6% / 14.3 s | 30.0% / 5.9 s |
| melband | fixed | 123.3% / 21.93 s | 439.0% / 12.25 s | 26.5% / 6.75 s |
| melband | overlap | 38.3% / 28.47 s | 156.8% / 16.63 s | 27.2% / 9.59 s |
| bsroformer | full | 443.6% / 68.25 s | 143.9% / 6.92 s | 42.5% / 6.33 s |
| bsroformer | fixed | 189.2% / 23.29 s | 448.4% / 13.67 s | 36.9% / 27.41 s |
| bsroformer | overlap | 48.1% / 29.6 s | 60.6% / 14.99 s | 30.7% / 9.95 s |

#### Pooled chunk results (four compatible references; choir excluded)

MER pools edit counts over reference units; pooled reading CER uses only the two Japanese references.

| Audio / strategy | large-v3 MER / JA reading CER | turbo MER / JA reading CER | Qwen MER / JA reading CER |
| --- | --- | --- | --- |
| raw.full | 64.0% / 86.6% | 47.1% / 49.8% | 64.9% / 80.6% |
| raw.fixed | 31.4% / 27.0% | 71.8% / 96.4% | 39.4% / 40.0% |
| raw.overlap | 47.9% / 26.5% | 58.7% / 154.0% | 40.4% / 42.6% |
| melband.full | 75.5% / 35.1% | 41.7% / 35.6% | 52.1% / 56.4% |
| melband.fixed | 52.7% / 16.6% | 53.6% / 53.6% | 33.9% / 32.5% |
| melband.overlap | 33.9% / 23.5% | 32.8% / 100.7% | 34.4% / 31.8% |
| bsroformer.full | 63.3% / 38.3% | 84.8% / 97.9% | 54.2% / 49.1% |
| bsroformer.fixed | 27.9% / 23.0% | 102.2% / 122.1% | 34.3% / 34.0% |
| bsroformer.overlap | 26.6% / 27.8% | 76.2% / 85.3% | 32.6% / 31.0% |

### Final pipelines and hybrid resolvers

Default overlap hypotheses; cells are **MER / Japanese reading CER**. `hybrid-melband`: A=raw, B=MelBand; `hybrid-bsroformer`: A=raw, B=BS; `hybrid-mel-bs`: A=MelBand, B=BS. Acoustic decisions are still Qwen likelihoods on vocal stems. The choir column is a provisional composition proxy.

#### large-v3

| Run | AshVeit | Love and Hate | Rainbow | 誘惑的街 | Choir* | Pooled four / JA reading |
| --- | --- | --- | --- | --- | --- | --- |
| raw | 16.2% / 8.3% | 54.7% / 36.6% | 36.2% | 74.6% | 158.5% | 47.9% / 26.5% |
| melband | 9.2% / 3.6% | 49.0% / 34.6% | 12.9% | 55.4% | 38.3% | 33.9% / 23.5% |
| bsroformer | 21.2% / 13.1% | 53.7% / 36.0% | 12.3% | 15.9% | 48.1% | 26.6% / 27.8% |
| hybrid-melband.prefer-a | 16.2% / 8.3% | 54.7% / 36.6% | 36.2% | 74.6% | 158.5% | 47.9% / 26.5% |
| hybrid-melband.prefer-b | 9.2% / 3.6% | 49.0% / 34.6% | 12.9% | 55.4% | 38.3% | 33.9% / 23.5% |
| hybrid-melband.repetition | 9.2% / 3.6% | 48.4% / 33.6% | 13.2% | 55.0% | 38.0% | 33.7% / 22.9% |
| hybrid-melband.acoustic | 11.7% / 4.7% | 49.0% / 33.5% | 18.4% | 14.3% | 43.2% | 24.5% / 23.2% |
| hybrid-bsroformer.prefer-a | 16.2% / 8.3% | 54.7% / 36.6% | 36.2% | 74.6% | 158.5% | 47.9% / 26.5% |
| hybrid-bsroformer.prefer-b | 21.2% / 13.1% | 53.7% / 36.0% | 12.3% | 15.9% | 48.1% | 26.6% / 27.8% |
| hybrid-bsroformer.repetition | 21.2% / 13.1% | 53.7% / 36.0% | 12.5% | 14.7% | 47.7% | 26.3% / 27.8% |
| hybrid-bsroformer.acoustic | 13.7% / 5.8% | 49.4% / 34.8% | 15.6% | 14.9% | 51.6% | 24.5% / 24.4% |
| hybrid-mel-bs.prefer-a | 9.2% / 3.6% | 49.0% / 34.6% | 12.9% | 55.4% | 38.3% | 33.9% / 23.5% |
| hybrid-mel-bs.prefer-b | 21.2% / 13.1% | 53.7% / 36.0% | 12.3% | 15.9% | 48.1% | 26.6% / 27.8% |
| hybrid-mel-bs.repetition | 12.6% / 5.3% | 52.9% / 35.9% | 12.7% | 14.7% | 45.0% | 24.5% / 25.0% |
| hybrid-mel-bs.acoustic | 10.3% / 4.3% | 50.8% / 35.3% | 12.5% | 15.3% | 37.6% | 23.5% / 24.2% |

#### turbo

| Run | AshVeit | Love and Hate | Rainbow | 誘惑的街 | Choir* | Pooled four / JA reading |
| --- | --- | --- | --- | --- | --- | --- |
| raw | 20.4% / 12.4% | 146.6% / 232.8% | 38.4% | 15.1% | 193.0% | 58.7% / 154.0% |
| melband | 14.8% / 6.9% | 63.4% / 152.9% | 28.9% | 18.1% | 156.8% | 32.8% / 100.7% |
| bsroformer | 23.5% / 13.5% | 204.7% / 125.3% | 38.4% | 17.5% | 60.6% | 76.2% / 85.3% |
| hybrid-melband.prefer-a | 20.4% / 12.4% | 146.6% / 232.8% | 38.4% | 15.1% | 193.0% | 58.7% / 154.0% |
| hybrid-melband.prefer-b | 14.8% / 6.9% | 63.4% / 152.9% | 28.9% | 18.1% | 156.8% | 32.8% / 100.7% |
| hybrid-melband.repetition | 17.3% / 10.1% | 63.8% / 154.0% | 28.9% | 17.3% | 205.2% | 33.2% / 102.5% |
| hybrid-melband.acoustic | 15.4% / 7.5% | 62.8% / 152.9% | 34.2% | 12.9% | 203.5% | 32.7% / 100.9% |
| hybrid-bsroformer.prefer-a | 20.4% / 12.4% | 146.6% / 232.8% | 38.4% | 15.1% | 193.0% | 58.7% / 154.0% |
| hybrid-bsroformer.prefer-b | 23.5% / 13.5% | 204.7% / 125.3% | 38.4% | 17.5% | 60.6% | 76.2% / 85.3% |
| hybrid-bsroformer.repetition | 26.0% / 16.9% | 204.5% / 125.2% | 38.6% | 17.3% | 180.5% | 76.7% / 86.4% |
| hybrid-bsroformer.acoustic | 15.9% / 6.6% | 210.0% / 135.8% | 36.4% | 13.3% | 65.2% | 74.6% / 89.6% |
| hybrid-mel-bs.prefer-a | 14.8% / 6.9% | 63.4% / 152.9% | 28.9% | 18.1% | 156.8% | 32.8% / 100.7% |
| hybrid-mel-bs.prefer-b | 23.5% / 13.5% | 204.7% / 125.3% | 38.4% | 17.5% | 60.6% | 76.2% / 85.3% |
| hybrid-mel-bs.repetition | 23.5% / 13.5% | 56.7% / 140.6% | 41.7% | 16.9% | 55.0% | 35.5% / 95.2% |
| hybrid-mel-bs.acoustic | 14.2% / 5.8% | 212.4% / 135.3% | 31.6% | 17.3% | 110.1% | 74.8% / 89.0% |

#### Qwen

| Run | AshVeit | Love and Hate | Rainbow | 誘惑的街 | Choir* | Pooled four / JA reading |
| --- | --- | --- | --- | --- | --- | --- |
| raw | 36.6% / 24.8% | 63.6% / 52.4% | 55.5% | 5.4% | 33.1% | 40.4% / 42.6% |
| melband | 29.3% / 17.3% | 54.5% / 39.8% | 48.5% | 4.6% | 27.2% | 34.4% / 31.8% |
| bsroformer | 33.0% / 19.3% | 52.9% / 37.5% | 39.5% | 5.2% | 30.7% | 32.6% / 31.0% |
| hybrid-melband.prefer-a | 36.6% / 24.8% | 63.6% / 52.4% | 55.5% | 5.4% | 33.1% | 40.4% / 42.6% |
| hybrid-melband.prefer-b | 29.3% / 17.3% | 54.5% / 39.8% | 48.5% | 4.6% | 27.2% | 34.4% / 31.8% |
| hybrid-melband.repetition | 29.3% / 17.6% | 53.9% / 39.9% | 50.2% | 4.8% | 27.2% | 34.8% / 31.9% |
| hybrid-melband.acoustic | 27.1% / 15.6% | 54.5% / 40.9% | 48.9% | 5.0% | 26.1% | 34.2% / 31.9% |
| hybrid-bsroformer.prefer-a | 36.6% / 24.8% | 63.6% / 52.4% | 55.5% | 5.4% | 33.1% | 40.4% / 42.6% |
| hybrid-bsroformer.prefer-b | 33.0% / 19.3% | 52.9% / 37.5% | 39.5% | 5.2% | 30.7% | 32.6% / 31.0% |
| hybrid-bsroformer.repetition | 33.0% / 19.5% | 53.1% / 37.7% | 42.5% | 5.4% | 30.7% | 33.5% / 31.2% |
| hybrid-bsroformer.acoustic | 30.7% / 18.2% | 55.9% / 38.9% | 38.6% | 5.2% | 29.6% | 32.8% / 31.5% |
| hybrid-mel-bs.prefer-a | 29.3% / 17.3% | 54.5% / 39.8% | 48.5% | 4.6% | 27.2% | 34.4% / 31.8% |
| hybrid-mel-bs.prefer-b | 33.0% / 19.3% | 52.9% / 37.5% | 39.5% | 5.2% | 30.7% | 32.6% / 31.0% |
| hybrid-mel-bs.repetition | 33.0% / 19.5% | 52.4% / 35.8% | 45.8% | 5.0% | 24.4% | 34.0% / 29.9% |
| hybrid-mel-bs.acoustic | 29.9% / 17.6% | 51.6% / 35.5% | 42.3% | 5.0% | 24.7% | 32.3% / 29.1% |

### Lyrics supplied: ASR anchor comparison

The lyrics are supplied as input, so their text accuracy is not independent ASR recognition. Anchors and repeat handling can nevertheless change the final timing.

| Backend | Song | Lyric units matched / anchor coverage | ASR units matched | Repeat actions | Supplied-text MER | Median / mean (s) | All lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| large-v3 | 1 - 4 Rainbow | 399/456 (87.5%) | 93.9% | {} | 0.0% | 0.28 / 0.588 | 87.8% |
| large-v3 | 2 - 1 誘惑的街 | 325/496 (65.5%) | 44.6% | {'reported': 2} | 0.0% | 0.82 / 1.037 | 92.1% |
| turbo | 1 - 4 Rainbow | 379/456 (83.1%) | 76.4% | {'reported': 6} | 0.0% | 0.28 / 0.588 | 87.8% |
| turbo | 2 - 1 誘惑的街 | 302/496 (60.9%) | 56.7% | {'reported': 2} | 0.0% | 0.82 / 1.037 | 92.1% |
| Qwen | 1 - 4 Rainbow | 302/456 (66.2%) | 59.8% | {'reported': 8} | 0.0% | 0.28 / 0.588 | 87.8% |
| Qwen | 2 - 1 誘惑的街 | 325/496 (65.5%) | 65.4% | {} | 0.0% | 0.82 / 1.037 | 92.1% |

### Line-start timing on the two synced references

Median/mean are absolute errors in seconds, using the evaluator’s upper-middle median. Threshold rates are **among evaluated lines**; coverage requires a matching first unit. **All-lines ≤1 s** uses every reference line as denominator, counting unmatched lines as failures. LRC cues remain external proxies, with no fitted offset or human onset annotations. All timestamps still come from Qwen3-ForcedAligner, so changes arise through hypothesis text, its initial/stitch timing, segmentation, anchors and coverage, rather than a new timestamp model.

#### large-v3

| Run | Rainbow median / mean | Rainbow ≤0.3 / 0.5 / 1 s | Rainbow coverage | Rainbow all-lines ≤1 s | 誘惑 median / mean | 誘惑 ≤0.3 / 0.5 / 1 s | 誘惑 coverage | 誘惑 all-lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 0.82 / 2.883 | 19.6% / 37.0% / 58.7% | 46/74 (62.2%) | 36.5% | 0.86 / 3.324 | 0.0% / 12.9% / 71.0% | 31/38 (81.6%) | 57.9% |
| melband | 0.28 / 0.897 | 52.6% / 68.4% / 73.7% | 57/74 (77.0%) | 56.8% | 0.78 / 0.927 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| bsroformer | 0.36 / 1.125 | 43.6% / 56.4% / 76.4% | 55/74 (74.3%) | 56.8% | 0.76 / 0.919 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| hybrid-melband.prefer-a | 0.33 / 1.402 | 43.5% / 63.0% / 69.6% | 46/74 (62.2%) | 43.2% | 0.8 / 3.369 | 0.0% / 6.5% / 77.4% | 31/38 (81.6%) | 63.2% |
| hybrid-melband.prefer-b | 0.28 / 0.875 | 50.9% / 64.9% / 71.9% | 57/74 (77.0%) | 55.4% | 0.78 / 0.927 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| hybrid-melband.repetition | 0.28 / 0.875 | 50.9% / 64.9% / 71.9% | 57/74 (77.0%) | 55.4% | 0.78 / 0.925 | 0.0% / 6.2% / 90.6% | 32/38 (84.2%) | 76.3% |
| hybrid-melband.acoustic | 0.41 / 1.799 | 41.1% / 53.6% / 64.3% | 56/74 (75.7%) | 48.6% | 0.78 / 0.925 | 0.0% / 6.5% / 90.3% | 31/38 (81.6%) | 73.7% |
| hybrid-bsroformer.prefer-a | 0.41 / 1.395 | 39.1% / 52.2% / 73.9% | 46/74 (62.2%) | 45.9% | 0.8 / 3.369 | 0.0% / 6.5% / 77.4% | 31/38 (81.6%) | 63.2% |
| hybrid-bsroformer.prefer-b | 0.32 / 0.765 | 47.3% / 56.4% / 78.2% | 55/74 (74.3%) | 58.1% | 0.76 / 0.919 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| hybrid-bsroformer.repetition | 0.32 / 0.765 | 47.3% / 56.4% / 78.2% | 55/74 (74.3%) | 58.1% | 0.78 / 0.915 | 0.0% / 6.2% / 90.6% | 32/38 (84.2%) | 76.3% |
| hybrid-bsroformer.acoustic | 0.32 / 0.737 | 46.4% / 55.4% / 78.6% | 56/74 (75.7%) | 59.5% | 0.76 / 0.915 | 0.0% / 6.5% / 90.3% | 31/38 (81.6%) | 73.7% |
| hybrid-mel-bs.prefer-a | 0.28 / 0.897 | 52.6% / 68.4% / 73.7% | 57/74 (77.0%) | 56.8% | 0.78 / 0.927 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| hybrid-mel-bs.prefer-b | 0.28 / 0.798 | 50.9% / 67.3% / 74.5% | 55/74 (74.3%) | 55.4% | 0.76 / 0.922 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| hybrid-mel-bs.repetition | 0.28 / 0.918 | 50.9% / 65.5% / 70.9% | 55/74 (74.3%) | 52.7% | 0.76 / 0.922 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| hybrid-mel-bs.acoustic | 0.28 / 0.823 | 54.5% / 69.1% / 74.5% | 55/74 (74.3%) | 55.4% | 0.78 / 0.927 | 0.0% / 6.7% / 90.0% | 30/38 (78.9%) | 71.1% |
| lyrics.raw | 13.01 / 14.831 | 2.7% / 2.7% / 4.1% | 74/74 (100.0%) | 4.1% | 15.66 / 15.703 | 5.3% / 5.3% / 21.1% | 38/38 (100.0%) | 21.1% |
| lyrics.melband | 0.34 / 2.038 | 45.9% / 62.2% / 77.0% | 74/74 (100.0%) | 77.0% | 0.82 / 1.037 | 2.6% / 7.9% / 92.1% | 38/38 (100.0%) | 92.1% |
| lyrics+asr.melband | 0.28 / 0.588 | 54.1% / 74.3% / 87.8% | 74/74 (100.0%) | 87.8% | 0.82 / 1.037 | 2.6% / 7.9% / 92.1% | 38/38 (100.0%) | 92.1% |

#### turbo

| Run | Rainbow median / mean | Rainbow ≤0.3 / 0.5 / 1 s | Rainbow coverage | Rainbow all-lines ≤1 s | 誘惑 median / mean | 誘惑 ≤0.3 / 0.5 / 1 s | 誘惑 coverage | 誘惑 all-lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 1.27 / 2.993 | 19.5% / 31.7% / 46.3% | 41/74 (55.4%) | 25.7% | 0.8 / 0.769 | 6.7% / 20.0% / 86.7% | 30/38 (78.9%) | 68.4% |
| melband | 0.31 / 0.889 | 49.1% / 64.2% / 77.4% | 53/74 (71.6%) | 55.4% | 0.78 / 0.948 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| bsroformer | 0.34 / 1.45 | 43.5% / 56.5% / 78.3% | 46/74 (62.2%) | 48.6% | 0.79 / 0.928 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-melband.prefer-a | 0.32 / 1.745 | 43.9% / 61.0% / 75.6% | 41/74 (55.4%) | 41.9% | 0.75 / 0.844 | 0.0% / 6.7% / 93.3% | 30/38 (78.9%) | 73.7% |
| hybrid-melband.prefer-b | 0.28 / 0.736 | 50.9% / 64.2% / 79.2% | 53/74 (71.6%) | 56.8% | 0.78 / 0.948 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-melband.repetition | 0.28 / 0.736 | 50.9% / 64.2% / 79.2% | 53/74 (71.6%) | 56.8% | 0.78 / 0.942 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-melband.acoustic | 0.32 / 1.742 | 46.7% / 64.4% / 80.0% | 45/74 (60.8%) | 48.6% | 0.75 / 0.924 | 0.0% / 6.5% / 90.3% | 31/38 (81.6%) | 73.7% |
| hybrid-bsroformer.prefer-a | 0.32 / 1.806 | 43.9% / 53.7% / 68.3% | 41/74 (55.4%) | 37.8% | 0.76 / 0.844 | 0.0% / 6.7% / 93.3% | 30/38 (78.9%) | 73.7% |
| hybrid-bsroformer.prefer-b | 0.36 / 1.247 | 43.5% / 54.3% / 80.4% | 46/74 (62.2%) | 50.0% | 0.79 / 0.928 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-bsroformer.repetition | 0.33 / 1.232 | 45.7% / 56.5% / 80.4% | 46/74 (62.2%) | 50.0% | 0.79 / 0.928 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-bsroformer.acoustic | 0.36 / 1.917 | 39.5% / 53.5% / 72.1% | 43/74 (58.1%) | 41.9% | 0.78 / 0.911 | 0.0% / 6.5% / 90.3% | 31/38 (81.6%) | 73.7% |
| hybrid-mel-bs.prefer-a | 0.31 / 0.889 | 49.1% / 64.2% / 77.4% | 53/74 (71.6%) | 55.4% | 0.78 / 0.948 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-mel-bs.prefer-b | 0.31 / 1.183 | 50.0% / 67.4% / 84.8% | 46/74 (62.2%) | 52.7% | 0.78 / 0.945 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-mel-bs.repetition | 0.28 / 1.291 | 51.1% / 68.9% / 82.2% | 45/74 (60.8%) | 50.0% | 0.78 / 0.942 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| hybrid-mel-bs.acoustic | 0.32 / 0.859 | 48.1% / 63.5% / 76.9% | 52/74 (70.3%) | 54.1% | 0.78 / 0.948 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| lyrics.raw | 13.01 / 14.831 | 2.7% / 2.7% / 4.1% | 74/74 (100.0%) | 4.1% | 15.66 / 15.703 | 5.3% / 5.3% / 21.1% | 38/38 (100.0%) | 21.1% |
| lyrics.melband | 0.34 / 2.038 | 45.9% / 62.2% / 77.0% | 74/74 (100.0%) | 77.0% | 0.82 / 1.037 | 2.6% / 7.9% / 92.1% | 38/38 (100.0%) | 92.1% |
| lyrics+asr.melband | 0.28 / 0.588 | 54.1% / 74.3% / 87.8% | 74/74 (100.0%) | 87.8% | 0.82 / 1.037 | 2.6% / 7.9% / 92.1% | 38/38 (100.0%) | 92.1% |

#### Qwen

| Run | Rainbow median / mean | Rainbow ≤0.3 / 0.5 / 1 s | Rainbow coverage | Rainbow all-lines ≤1 s | 誘惑 median / mean | 誘惑 ≤0.3 / 0.5 / 1 s | 誘惑 coverage | 誘惑 all-lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| raw | 2.84 / 2.966 | 23.3% / 33.3% / 46.7% | 30/74 (40.5%) | 18.9% | 0.84 / 0.947 | 5.7% / 17.1% / 80.0% | 35/38 (92.1%) | 73.7% |
| melband | 0.31 / 0.706 | 48.8% / 65.9% / 75.6% | 41/74 (55.4%) | 41.9% | 0.82 / 0.994 | 0.0% / 5.6% / 88.9% | 36/38 (94.7%) | 84.2% |
| bsroformer | 0.3 / 0.851 | 50.0% / 65.0% / 80.0% | 40/74 (54.1%) | 43.2% | 0.8 / 0.975 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| hybrid-melband.prefer-a | 0.34 / 1.332 | 40.0% / 63.3% / 70.0% | 30/74 (40.5%) | 28.4% | 0.79 / 1.001 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| hybrid-melband.prefer-b | 0.32 / 0.751 | 46.3% / 65.9% / 78.0% | 41/74 (55.4%) | 43.2% | 0.82 / 0.994 | 0.0% / 5.6% / 88.9% | 36/38 (94.7%) | 84.2% |
| hybrid-melband.repetition | 0.32 / 0.768 | 46.2% / 64.1% / 76.9% | 39/74 (52.7%) | 40.5% | 0.82 / 0.994 | 0.0% / 5.6% / 88.9% | 36/38 (94.7%) | 84.2% |
| hybrid-melband.acoustic | 0.28 / 0.669 | 51.3% / 66.7% / 76.9% | 39/74 (52.7%) | 40.5% | 0.82 / 0.997 | 0.0% / 5.6% / 88.9% | 36/38 (94.7%) | 84.2% |
| hybrid-bsroformer.prefer-a | 0.51 / 1.304 | 40.0% / 50.0% / 70.0% | 30/74 (40.5%) | 28.4% | 0.8 / 0.978 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| hybrid-bsroformer.prefer-b | 0.33 / 0.786 | 47.5% / 57.5% / 77.5% | 40/74 (54.1%) | 41.9% | 0.8 / 0.975 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| hybrid-bsroformer.repetition | 0.32 / 0.775 | 48.7% / 59.0% / 76.9% | 39/74 (52.7%) | 40.5% | 0.8 / 0.975 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| hybrid-bsroformer.acoustic | 0.33 / 0.793 | 46.2% / 56.4% / 76.9% | 39/74 (52.7%) | 40.5% | 0.82 / 0.975 | 0.0% / 5.6% / 88.9% | 36/38 (94.7%) | 84.2% |
| hybrid-mel-bs.prefer-a | 0.31 / 0.706 | 48.8% / 65.9% / 75.6% | 41/74 (55.4%) | 41.9% | 0.82 / 0.994 | 0.0% / 5.6% / 88.9% | 36/38 (94.7%) | 84.2% |
| hybrid-mel-bs.prefer-b | 0.33 / 0.988 | 47.5% / 60.0% / 72.5% | 40/74 (54.1%) | 39.2% | 0.79 / 0.998 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| hybrid-mel-bs.repetition | 0.29 / 0.921 | 52.5% / 62.5% / 72.5% | 40/74 (54.1%) | 39.2% | 0.79 / 0.998 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| hybrid-mel-bs.acoustic | 0.29 / 0.656 | 52.3% / 68.2% / 75.0% | 44/74 (59.5%) | 44.6% | 0.79 / 0.998 | 0.0% / 5.7% / 88.6% | 35/38 (92.1%) | 81.6% |
| lyrics.raw | 13.01 / 14.831 | 2.7% / 2.7% / 4.1% | 74/74 (100.0%) | 4.1% | 15.66 / 15.703 | 5.3% / 5.3% / 21.1% | 38/38 (100.0%) | 21.1% |
| lyrics.melband | 0.34 / 2.038 | 45.9% / 62.2% / 77.0% | 74/74 (100.0%) | 77.0% | 0.82 / 1.037 | 2.6% / 7.9% / 92.1% | 38/38 (100.0%) | 92.1% |
| lyrics+asr.melband | 0.28 / 0.588 | 54.1% / 74.3% / 87.8% | 74/74 (100.0%) | 87.8% | 0.82 / 1.037 | 2.6% / 7.9% / 92.1% | 38/38 (100.0%) | 92.1% |

### Initial chunk/stitch timing by strategy

These scores are before the pipelines’ final alignment. Threshold rates again use evaluated lines; all-lines ≤1 s uses every reference line.

#### 1 - 4 Rainbow

| Backend | Audio | Strategy | Median / mean (s) | ≤0.3 / 0.5 / 1 s | Coverage | All lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- |
| large-v3 | raw | full | 10.78 / 12.417 | 6.1% / 10.2% / 12.2% | 49/74 (66.2%) | 8.1% |
| large-v3 | raw | fixed | 1.473 / 2.99 | 25.5% / 30.9% / 47.3% | 55/74 (74.3%) | 35.1% |
| large-v3 | raw | overlap | 0.77 / 1.47 | 23.9% / 37.0% / 63.0% | 46/74 (62.2%) | 39.2% |
| large-v3 | melband | full | 15.13 / 12.056 | 19.0% / 31.0% / 31.0% | 42/74 (56.8%) | 17.6% |
| large-v3 | melband | fixed | 0.665 / 1.79 | 34.6% / 46.2% / 65.4% | 52/74 (70.3%) | 45.9% |
| large-v3 | melband | overlap | 0.4 / 0.816 | 40.4% / 59.6% / 73.7% | 57/74 (77.0%) | 56.8% |
| large-v3 | bsroformer | full | 17.83 / 15.056 | 15.2% / 15.2% / 17.4% | 46/74 (62.2%) | 10.8% |
| large-v3 | bsroformer | fixed | 0.282 / 0.66 | 52.6% / 64.9% / 78.9% | 57/74 (77.0%) | 60.8% |
| large-v3 | bsroformer | overlap | 0.3 / 0.613 | 49.1% / 63.6% / 80.0% | 55/74 (74.3%) | 59.5% |
| turbo | raw | full | 13.17 / 15.178 | 12.8% / 15.4% / 20.5% | 39/74 (52.7%) | 10.8% |
| turbo | raw | fixed | 0.741 / 1.52 | 38.1% / 42.9% / 64.3% | 42/74 (56.8%) | 36.5% |
| turbo | raw | overlap | 0.77 / 1.524 | 24.4% / 36.6% / 61.0% | 41/74 (55.4%) | 33.8% |
| turbo | melband | full | 0.69 / 4.101 | 34.6% / 44.2% / 55.8% | 52/74 (70.3%) | 39.2% |
| turbo | melband | fixed | 0.565 / 0.927 | 40.0% / 50.0% / 74.0% | 50/74 (67.6%) | 50.0% |
| turbo | melband | overlap | 0.27 / 0.676 | 52.8% / 67.9% / 75.5% | 53/74 (71.6%) | 54.1% |
| turbo | bsroformer | full | 0.67 / 2.93 | 34.6% / 46.2% / 63.5% | 52/74 (70.3%) | 44.6% |
| turbo | bsroformer | fixed | 0.419 / 0.765 | 42.3% / 55.8% / 73.1% | 52/74 (70.3%) | 51.4% |
| turbo | bsroformer | overlap | 0.32 / 0.688 | 45.7% / 63.0% / 78.3% | 46/74 (62.2%) | 48.6% |
| Qwen | raw | full | 19.06 / 16.009 | 0.0% / 0.0% / 0.0% | 16/74 (21.6%) | 0.0% |
| Qwen | raw | fixed | 0.889 / 1.334 | 31.0% / 37.9% / 58.6% | 29/74 (39.2%) | 23.0% |
| Qwen | raw | overlap | 0.61 / 1.472 | 40.0% / 43.3% / 70.0% | 30/74 (40.5%) | 28.4% |
| Qwen | melband | full | 0.66 / 2.867 | 38.2% / 47.1% / 58.8% | 34/74 (45.9%) | 27.0% |
| Qwen | melband | fixed | 0.381 / 0.798 | 43.6% / 56.4% / 76.9% | 39/74 (52.7%) | 40.5% |
| Qwen | melband | overlap | 0.32 / 0.632 | 46.3% / 58.5% / 78.0% | 41/74 (55.4%) | 43.2% |
| Qwen | bsroformer | full | 0.61 / 5.787 | 39.1% / 47.8% / 52.2% | 23/74 (31.1%) | 16.2% |
| Qwen | bsroformer | fixed | 0.425 / 0.885 | 43.9% / 53.7% / 65.9% | 41/74 (55.4%) | 36.5% |
| Qwen | bsroformer | overlap | 0.41 / 0.697 | 45.0% / 57.5% / 77.5% | 40/74 (54.1%) | 41.9% |

#### 2 - 1 誘惑的街

| Backend | Audio | Strategy | Median / mean (s) | ≤0.3 / 0.5 / 1 s | Coverage | All lines ≤1 s |
| --- | --- | --- | --- | --- | --- | --- |
| large-v3 | raw | full | 28.669 / 24.728 | 6.7% / 6.7% / 20.0% | 30/38 (78.9%) | 15.8% |
| large-v3 | raw | fixed | 0.848 / 1.189 | 10.0% / 16.7% / 80.0% | 30/38 (78.9%) | 63.2% |
| large-v3 | raw | overlap | 0.84 / 1.118 | 9.7% / 16.1% / 74.2% | 31/38 (81.6%) | 60.5% |
| large-v3 | melband | full | 39.763 / 41.703 | 0.0% / 0.0% / 37.9% | 29/38 (76.3%) | 28.9% |
| large-v3 | melband | fixed | 0.792 / 0.906 | 0.0% / 6.2% / 90.6% | 32/38 (84.2%) | 76.3% |
| large-v3 | melband | overlap | 0.75 / 0.893 | 0.0% / 10.0% / 90.0% | 30/38 (78.9%) | 71.1% |
| large-v3 | bsroformer | full | 0.79 / 1.833 | 3.6% / 10.7% / 82.1% | 28/38 (73.7%) | 60.5% |
| large-v3 | bsroformer | fixed | 0.796 / 0.95 | 3.4% / 10.3% / 89.7% | 29/38 (76.3%) | 68.4% |
| large-v3 | bsroformer | overlap | 0.75 / 0.82 | 0.0% / 10.0% / 93.3% | 30/38 (78.9%) | 73.7% |
| turbo | raw | full | 20.624 / 17.942 | 6.9% / 6.9% / 31.0% | 29/38 (76.3%) | 23.7% |
| turbo | raw | fixed | 0.843 / 1.192 | 9.1% / 15.2% / 78.8% | 33/38 (86.8%) | 68.4% |
| turbo | raw | overlap | 0.8 / 0.956 | 10.0% / 16.7% / 80.0% | 30/38 (78.9%) | 63.2% |
| turbo | melband | full | 3.02 / 10.782 | 4.3% / 4.3% / 47.8% | 23/38 (60.5%) | 28.9% |
| turbo | melband | fixed | 0.78 / 0.831 | 0.0% / 6.9% / 96.6% | 29/38 (76.3%) | 73.7% |
| turbo | melband | overlap | 0.8 / 0.916 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| turbo | bsroformer | full | 29.49 / 23.842 | 0.0% / 0.0% / 13.6% | 22/38 (57.9%) | 7.9% |
| turbo | bsroformer | fixed | 0.796 / 0.972 | 3.7% / 11.1% / 88.9% | 27/38 (71.1%) | 63.2% |
| turbo | bsroformer | overlap | 0.77 / 0.922 | 0.0% / 6.9% / 89.7% | 29/38 (76.3%) | 68.4% |
| Qwen | raw | full | 18.28 / 16.088 | 6.2% / 12.5% / 40.6% | 32/38 (84.2%) | 34.2% |
| Qwen | raw | fixed | 0.848 / 1.215 | 8.6% / 14.3% / 80.0% | 35/38 (92.1%) | 73.7% |
| Qwen | raw | overlap | 0.82 / 1.009 | 8.6% / 14.3% / 80.0% | 35/38 (92.1%) | 73.7% |
| Qwen | melband | full | 0.78 / 1.126 | 0.0% / 6.2% / 87.5% | 32/38 (84.2%) | 73.7% |
| Qwen | melband | fixed | 0.766 / 0.811 | 0.0% / 5.6% / 97.2% | 36/38 (94.7%) | 92.1% |
| Qwen | melband | overlap | 0.79 / 0.878 | 0.0% / 8.3% / 91.7% | 36/38 (94.7%) | 86.8% |
| Qwen | bsroformer | full | 0.78 / 0.908 | 0.0% / 6.2% / 90.6% | 32/38 (84.2%) | 76.3% |
| Qwen | bsroformer | fixed | 0.796 / 0.918 | 2.8% / 8.3% / 91.7% | 36/38 (94.7%) | 86.8% |
| Qwen | bsroformer | overlap | 0.77 / 0.822 | 0.0% / 8.6% / 94.3% | 35/38 (92.1%) | 86.8% |

### Speed and peak VRAM

Memory values are **GiB** despite the profiler’s `_gb` field names; they include PyTorch tensors/cache, not the CUDA context or other desktop processes. Stems and language-ID results were reused. These totals cover the entire nine-hypothesis + 18-pipeline matrix per song, with no remote LLM, and are stage sums rather than whole-command wall times. Large-v3 and turbo include cold hypothesis generation; Qwen is cached and its current stage total excludes ASR generation and initial chunk alignment. Therefore the current totals are not a fair cold end-to-end speed ratio. The first large-v3/turbo ASR stage also includes model initialization; models stay resident across later songs.

| Backend | Song | ASR sum, 9 hypotheses (s) | Current total stages (s) | Peak allocated (GiB) | Peak reserved (GiB) | First raw/full ASR stage (s) |
| --- | --- | --- | --- | --- | --- | --- |
| large-v3 | 1 - 1 AshVeit | 160.13 | 202.41 | 8.983 | 9.314 | 33.23 |
| large-v3 | 1 - 10 Love and Hate | 214.66 | 257.98 | 9.931 | 12.143 | 35.38 |
| large-v3 | 1 - 4 Rainbow | 189.81 | 227.27 | 9.931 | 12.143 | 17.28 |
| large-v3 | 2 - 1 誘惑的街 | 330.37 | 372.09 | 9.931 | 12.143 | 24.13 |
| large-v3 | 1 - 1 寂寞大道 | 340.61 | 380.53 | 10.003 | 12.143 | 36.71 |
| turbo | 1 - 1 AshVeit | 40.65 | 83.78 | 7.615 | 7.836 | 11.81 |
| turbo | 1 - 10 Love and Hate | 78.93 | 144.6 | 8.855 | 11.064 | 7.51 |
| turbo | 1 - 4 Rainbow | 50.99 | 88.5 | 8.037 | 11.064 | 6.43 |
| turbo | 2 - 1 誘惑的街 | 53.49 | 95.67 | 7.878 | 11.064 | 5.59 |
| turbo | 1 - 1 寂寞大道 | 123.36 | 159.63 | 9.214 | 11.064 | 16.05 |
| Qwen | 1 - 1 AshVeit | 96.11 | 45.92 | 6.108 | 6.186 | cached |
| Qwen | 1 - 10 Love and Hate | 160.88 | 38.1 | 6.146 | 6.418 | cached |
| Qwen | 1 - 4 Rainbow | 119.96 | 36.69 | 6.307 | 6.727 | cached |
| Qwen | 2 - 1 誘惑的街 | 95.64 | 22.82 | 6.344 | 7.051 | cached |
| Qwen | 1 - 1 寂寞大道 | 110.25 | 30.64 | 6.131 | 6.418 | cached |

| Backend | Recorded ASR sum (s) | Fresh ASR stage sum (s) | Total stages, five songs (s) | Peak allocated (GiB) | Peak reserved (GiB) |
| --- | --- | --- | --- | --- | --- |
| large-v3 | 1235.58 | 1235.58 | 1440.28 | 10.003 | 12.143 |
| turbo | 347.42 | 347.41 | 572.18 | 9.214 | 11.064 |
| Qwen | 582.84 | 0 | 174.17 | 6.344 | 7.051 |


## Reproduce

```bash
cd research/lyrics
uv sync                                   # Python 3.12, torch cu128, qwen-asr, audio-separator
UV_CACHE_DIR=review-results/uv-cache uv run pytest -q  # 30 unit tests + 2 GPU smoke tests (-m "not gpu" to skip)

# one song, Qwen / RTX 2060 Super candidate → results/<song>/hybrid-mel-bs.acoustic.{lrc,txt,json}
uv run lyrics transcribe "../../Test/1 - 4 Rainbow.flac"
# with published lyrics
uv run lyrics transcribe SONG.flac --pipeline lyrics+asr --lyrics lyrics.txt
# score any output
uv run lyrics eval results/<song>/<run>.json refs/<song>.lrc

# full comparison matrix over Test/ (refs/<audio stem>.lrc|.txt are picked up automatically)
uv run lyrics experiment --test-dir ../../Test --refs refs -o results
uv run lyrics experiment ... --no-llm     # skip Ollama resolvers

# uncapped comparison commands actually run, same refs / no LLM
# This cache started without Whisper hypotheses; after this round, reruns are cached.
UV_CACHE_DIR=review-results/uv-cache PYTHONDONTWRITEBYTECODE=1 uv run lyrics experiment --test-dir ../../Test --refs refs --vram-gb 0 --no-llm --asr whisper-large-v3 --cache-dir review-results/whisper-addendum/cache -o results-whisper-large-v3
UV_CACHE_DIR=review-results/uv-cache PYTHONDONTWRITEBYTECODE=1 uv run lyrics experiment --test-dir ../../Test --refs refs --vram-gb 0 --no-llm --asr whisper-large-v3-turbo --cache-dir review-results/whisper-addendum/cache -o results-whisper-large-v3-turbo
UV_CACHE_DIR=review-results/uv-cache PYTHONDONTWRITEBYTECODE=1 uv run lyrics experiment --test-dir ../../Test --refs refs --vram-gb 0 --no-llm --asr qwen --cache-dir review-results/whisper-addendum/cache -o results-qwen-uncapped

# Fresh Whisper ASR: create a NEW cache path; use it in --cache-dir above.
# The helper reuses stems/models and Qwen/language hypotheses, excluding Whisper.
python review-results/whisper-addendum/prepare-cache.py review-results/whisper-repeat-cache

# silence/intro probes and independent metric recomputation
UV_CACHE_DIR=review-results/uv-cache PYTHONDONTWRITEBYTECODE=1 uv run python review-results/whisper-addendum/probes.py
UV_CACHE_DIR=review-results/uv-cache PYTHONDONTWRITEBYTECODE=1 uv run python review-results/whisper-addendum/compare.py

# this PC's measured ASR choice (without published lyrics)
uv run lyrics transcribe "../../Test/1 - 4 Rainbow.flac" --asr whisper-large-v3 --pipeline hybrid-mel-bs --resolver acoustic --vram-gb 0

# aligner diagnostics against a synced reference
uv run lyrics align-study "../../Test/1 - 4 Rainbow.flac" --ref "refs/1 - 4 Rainbow.lrc"
```

Options: `--asr qwen|whisper-large-v3|whisper-large-v3-turbo` (CLI default qwen; language ID/scoring/alignment stay on Qwen), `--vram-gb 8` (default cap; 0 = none), `--dtype fp16|bf16`, `--language`, `--chunk-strategy overlap|fixed|full`, `--ollama-url`, `--ollama-model`, `--ollama-keep-alive`, `--line-level` (plain LRC without word times). Stems and ASR hypotheses are cached in `.cache/` by content hash, model, and settings.

### Output format

- `.txt`: one lyric line per line.
- `.lrc`: `[mm:ss.xx]` line times with enhanced `<mm:ss.xx>` word/character times, plus `[ti]`/`[ar]`/`[al]` tags.
- `.json`: song metadata, config, language, `lines[] → {start, end, text, flags, tokens[] → {text, start, end, flags}}`, and for hybrids `hypotheses`, `agreement`, `conflicts[] → {a, b, time, choice, uncertain, evidence, oracle}`. For `lyrics+asr` it also includes `anchor` coverage and `fill` (inserted or reported repeats).

Token flags:
- `uncertain`: weak or contradictory resolution evidence.
- `unaligned`: no aligner estimate; approximate time kept.
- `time_interpolated`: an inconsistent estimate was repaired.
- `align_zero_length`: the aligner collapsed the token.
- `chunk_boundary_unverified`: an overlap stitch fell back to a time cut.
- `inserted_repeat`: a lyric line was duplicated where ASR heard a repeat the lyric sheet omits.
