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

The model experiments and independent review are in [Build Multilingual Lyrics Transcription Pipeline](t3-thread://v2/d541c28d-7f1f-4311-9d7a-639ae5d34b90/b1ab3b57-dd28-406f-9b21-7a8a3573a78c). The recording checks and timing discussion are in [Monitor Thread and Subagent](t3-thread://v2/d541c28d-7f1f-4311-9d7a-639ae5d34b90/48369a7d-c106-4f51-8604-f109a6bf7cd9).
