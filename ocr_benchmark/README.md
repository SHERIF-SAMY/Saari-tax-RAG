# OCR benchmark

Which OCR engine can be trusted with numbers in Egyptian tax laws? 903 of the 1,021 core pages need OCR.

**Status: provisional.** The ground truth of the 10 hard pages is a first draft and still needs a full human check.

## Setup

- 20 pages (`pages.csv`): 10 with a clean text layer, re-rendered with mild tilt, blur and noise, and 10 real scans (1980 print, watermarks, tables).
- Numbers are scored separately from characters. A page can look readable and still have the wrong tax rate.
- CER ignores spaces, punctuation and diacritics. It is skipped on the 3 table pages, where cell order differs between engines.

## Results

| Engine | CER, text pages | Numbers found, text (282) | Numbers found, tables (154) | Seconds per text page |
|---|---|---|---|---|
| Gemini 3.8 Flash | 1.0% | 100% | 98.7% | 90 (free tier, includes retries) |
| Nuqta OCR 0.8B (Q8) | 0.7% | 97.9% | 59.1% | 22 |
| Nuqta OCR 4B (Q4_K_M) | 0.5% | 97.9% | 50.0% | 88 |
| Tesseract (`ara`, best) | 11.0% | 15.2% | 17.5% | 2 |

Most of Gemini's CER comes from letterheads and repeated table headers that the ground truth leaves out.

## Findings

- **CER hides the real problem.** Tesseract has 6% CER on the clean pages but reads 2.5% as 77.5.
- **Nuqta is not safe on dense tables.** On the income tax brackets the 4B model turned 600,000 into 6,000,000 and then looped.
- **Gemini corrects the source.** In the errata notice (h06) it "fixed" a typo that the notice was quoting as an error, and it dropped the small ٣ in "٤٦ مكرراً ٣", which is a different article.
- **Digits need normalising.** Gemini mixes Persian (۲) and Arabic-Indic (٢) digits on the same page.
- **Check the runtime before judging a model.** The Nuqta vision encoder gave garbled text on Vulkan with an RTX 3050 and 0.3% CER on the CPU, so `run.py` keeps it on the CPU.

## Batch pilot

Same 20 pages through the Batch API (`scripts/ocr_batch.py`) with a stricter prompt and default thinking:

- Finished in about 4 minutes and cost $0.15. 87% of the output tokens were thinking.
- Both dropped digits on the errata page came back, but the quoted typo was still "fixed".
- Text pages fell from 100% to 98.1% of numbers: a clearly printed 2026 became 2020 on two pages, and article 43 became 42.
- One page of published law was blocked with `RECITATION`, so a fallback engine is needed.
- Every text page Gemini got wrong here was right in Nuqta 0.8B, and the other way round. Comparing the two engines would have caught each of these errors.

### Low thinking and voting

The same batch with `thinkingLevel: low` cost $0.028 instead of $0.154, with similar accuracy (97.7% of numbers on text pages, 100% on tables). The errors are different, and some are serious: 100% became 1%, and two item numbers disappeared. The same page was blocked with `RECITATION` again.

On the 16 text pages that every run returned:

- Gemini low and Nuqta 0.8B disagree on 8 pages. Every page with a wrong number is among them.
- A three-way vote with the default-thinking run gets 262 of 263 numbers right. The one miss is a printed page number.

Planned pipeline: Gemini low and Nuqta 0.8B on every page, Gemini default only where their numbers disagree, and a person for what is left. The sample is small, so error rates need to be checked again on the full corpus.

## Why not QARI-OCR

QARI-OCR was considered and dropped. The project continues with Nuqta.

- **Results were far lower.** Qari-OCR 0.2.2.1 (2B, full precision, on a public Hugging Face demo) read 13 of 37 numbers correctly. Nuqta 0.8B and Gemini both read 37 of 37 on the same pages. One page was a loop of a single digit, and on the 1980 scan article 65 became 25.
- **It was trained on different data.** The model cards list a set of digital Arabic fonts for the 2B model and Islamic books for the 4B model (0.4.0), not scanned official gazettes. This is the likely reason for the gap, but it was not tested.

Limits: the demo's free quota ended after 3 of 20 pages, so QARI is not in the results table, and the 4B model was not run.

## Run

```
python ocr_benchmark/prepare.py
python ocr_benchmark/run.py tesseract      # or nuqta-0.8b, nuqta-4b, gemini
python ocr_benchmark/score.py
python ocr_benchmark/review.py             # side-by-side page for checking the ground truth
```
