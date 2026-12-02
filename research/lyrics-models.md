# Which model should we use for lyrics?

**If a recording already has synced lyrics, start with those cues.** If it has only a matching lyric sheet, use MelBand to isolate the vocals, Qwen3-ASR to locate the sung phrases, and Qwen3-ForcedAligner-0.6B to time the lines. If the words are unknown, the choice depends on the song and GPU.

## Transcribing from audio

Four of the five recordings had matching lyric sheets. They were *AshVeit* (Japanese), *Love and Hate* (Japanese/English), *Rainbow* (Korean/English), and *誘惑的街* (Mandarin studio cover). The only sheet found for *寂寞大道* belonged to the original singer, so the Cantonese choir cover was excluded from the scores. English appeared in mixed-language songs only.

The table shows pooled mixed error rate (MER) across 1,818 reference units. Each inserted, missing, or substituted unit counts as one error. A unit is one Latin word or one CJK, kana, or Hangul character. Lower is better. All rows used roughly 30-second chunks with 10 seconds of overlap. The last column combines two vocal transcripts by scoring disagreements against the audio.

| Transcription model | Original mix | MelBand vocals | BS-RoFormer vocals | Both vocal tracks |
| --- | ---: | ---: | ---: | ---: |
| Qwen3-ASR-1.7B | 40.4% | 34.4% | 32.6% | 32.3% |
| Whisper large-v3 | 47.9% | 33.9% | 26.6% | **23.5%** |
| Whisper large-v3-turbo | 58.7% | 32.8% | 76.2% | 74.8% |

**On the 16 GB RTX 4070 Ti SUPER**, Whisper large-v3 with both vocal tracks made 428 edits across the four references. The Mandarin song favored Qwen on MelBand vocals (4.6% MER versus 55.4% for large-v3 on the same input). Both Whisper models produced words on digital silence, and turbo sometimes repeated a phrase hundreds of times.

**For an 8 GB RTX 2060 Super**, Qwen with BS-RoFormer is the candidate to test. It came within 0.3 percentage points of Qwen with both tracks. The Qwen study peaked at 6.34 GiB allocated and 7.05 GiB reserved by PyTorch on the larger card. The Whisper acoustic comparisons peaked at 10.00 GiB allocated for large-v3 and 9.21 GiB for turbo. Whole-device fit and speed on the 2060 Super remain unmeasured.

Overlap helped Qwen on BS-RoFormer (34.3% fixed chunks → 32.6% with overlap). On MelBand, fixed chunks gave 33.9% and overlap gave 34.4%. The full-song Qwen run used a different output limit, so it cannot isolate the effect of chunk length. MelBand was the faster separator on *Rainbow* (55 seconds versus 114 for BS-RoFormer).

## Timing a matching lyric sheet

The pipeline received the lyric text with its timestamps stripped. All reference lines were scored against published LRC line starts. On MelBand vocals, adding Qwen transcription anchors gave these results.

| Recording | Median absolute error | Mean absolute error | Within 0.5 s | Within 1 s |
| --- | ---: | ---: | ---: | ---: |
| Rainbow | 0.28 s | 0.59 s | 55/74 | 65/74 |
| 誘惑的街 | 0.81 s | 1.04 s | 3/38 | 35/38 |

On *Rainbow*, half the lines landed within 0.28 seconds of their cue, yet nine missed by more than a second. Without transcription anchors, mean error rose to 2.04 seconds. On *誘惑的街*, adding anchors left the timing unchanged. Its median averages the two middle errors here. The original report used the upper middle error (0.82 s). Switching the transcription model to Whisper produced identical final timestamps on both songs.

These results support a first draft for line-by-line display. The reference cues came from LRCLIB. Word boundaries have no listening-based validation, and the review found incorrect warning flags and some repaired token ends past the end of the recording. A karaoke-quality claim would need word onsets checked against the vocals. [Rainbow reference](https://lrclib.net/api/get/2271648) · [誘惑的街 reference](https://lrclib.net/api/get/16387252)

The original report includes the Whisper comparison. The independent review documents the reference selection and timing issues. Some links in the original report point to raw experiment files held in the old worktree. [Original report](lyrics/REPORT.md) · [Independent review](lyrics/REVIEW.md) · [Archived measurements](#read-the-measurements)

The model experiments and independent review are in [Build Multilingual Lyrics Transcription Pipeline](t3-thread://v2/d541c28d-7f1f-4311-9d7a-639ae5d34b90/b1ab3b57-dd28-406f-9b21-7a8a3573a78c). The recording checks and timing discussion are in [Monitor Thread and Subagent](t3-thread://v2/d541c28d-7f1f-4311-9d7a-639ae5d34b90/48369a7d-c106-4f51-8604-f109a6bf7cd9).

## Run the archived pipeline

From the repository root, use Python 3.12, uv, FFmpeg and a CUDA-capable GPU for transcription. The example uses an original lyric line and illustrative timings generated with the pipeline's output writer. Its JSON includes a repaired word time. Scoring it against its own LRC checks the file formats. [Sample LRC](lyrics/examples/paper-moon.lrc) · [Diagnostic JSON](lyrics/examples/paper-moon.json)

```bash
cd research/lyrics
uv sync --locked
uv run --locked pytest -q
uv run --locked lyrics eval examples/paper-moon.json examples/paper-moon.lrc
```

To repeat the uncapped, fp16 comparison, put the five matching recordings in the repository's local `Test/` folder and the identified reference files in `research/lyrics/refs/`. Run the following from `research/lyrics`. The original run reused stems for every model and cached Qwen hypotheses. A fresh cache changes runtime. Weight revisions were not pinned. The recording manifest gives the filenames, reference URLs, checksums and exact software versions. [Recording manifest](lyrics/measurements/study.json)

```bash
for model in whisper-large-v3 whisper-large-v3-turbo qwen
do
  uv run --locked lyrics experiment --test-dir ../../Test --refs refs \
    --vram-gb 0 --no-llm --asr "$model" \
    --cache-dir review-results/whisper-addendum/cache -o "results-$model"
done
```

The checkpoints were `Qwen/Qwen3-ASR-1.7B`, `Qwen/Qwen3-ForcedAligner-0.6B`, `openai/whisper-large-v3`, `openai/whisper-large-v3-turbo`, `vocals_mel_band_roformer.ckpt` and `model_bs_roformer_ep_317_sdr_12.9755.ckpt`. The archived code defaults optional Ollama calls to localhost. Use `--ollama-url` for a different host.

## Read the measurements

Each JSONL row identifies a model and recording. To reproduce a pooled MER, select the four recordings marked `included_in_pooled_mer` in the manifest, sum `sub + del + ins` for one pipeline, then divide by the sum of `ref_units`. For timed references, the signed errors give predicted minus reference line start in milliseconds, in the order of evaluated lines. Use `reference_lines` as the denominator when reporting success across all lines. [Pipeline results](lyrics/measurements/pipelines.jsonl) · [Chunking results](lyrics/measurements/chunking.jsonl)

The runtime rows give the sum of measured stage times and PyTorch peak allocated and reserved memory for each recording's experiment matrix. Qwen's cached ASR work is excluded from these stage totals. The chunking rows retain the original recorded hypothesis times. [Runtime measurements](lyrics/measurements/runtime.jsonl)

## Replay the reviewer’s diagnostics

The alignment studies record 27 combinations of audio input and alignment method for each timed reference. Rows marked `oracle` used the published cue times to choose the alignment windows. [Rainbow alignment study](lyrics/measurements/alignment/Rainbow.json) · [誘惑的街 alignment study](lyrics/measurements/alignment/誘惑的街.json)

Run these commands from `research/lyrics` after installing the locked environment. The first two exercise timestamp repair and the loss of untimed words where two chunks overlap. The last feeds ten seconds of digital silence to both Whisper models with each of four language settings. It requires CUDA. To also evaluate the original Mandarin intro, omit `--silence-only` and supply the matching recording in `../../Test/` and its two vocal stems in the pipeline cache.

```bash
mkdir -p review-results
uv run --locked python diagnostics/code-probes.py
uv run --locked python diagnostics/stitch-untimed.py
uv run --locked python diagnostics/whisper-probes.py --silence-only
```

The scripts write their observations under `review-results/`. Compare the JSON values with the findings in the [independent review](lyrics/REVIEW.md) and the [Whisper comparison](lyrics/REPORT.md#whisper-comparison-rtx-4070-uncapped).
