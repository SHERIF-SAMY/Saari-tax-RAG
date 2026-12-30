# Evaluation of Saari

[النسخة العربية](EVALUATION.ar.md)

How each part of Saari was measured, with what, and what the numbers say. Every table is worked out by `python -m evaluation.report` from saved measurements, so no number in a table is typed by hand.

**Read this first.** The 61 questions were also used while building the system: rules, links and prompts were changed after reading their answers. The numbers are therefore optimistic, and they show which choice was better more than how Saari will do with new users. A set of questions that nobody has tuned on is still missing.

<!-- table:summary -->
| Part | Measure | Result |
|---|---|---|
| Reading scans | numbers read right by the local 4B model alone, before the corrections | 96.1% |
| Search | a needed source is in the first 5 | 84.9% |
| Search, links and rewriting | needed sources that reach the model (context recall) | 94.3% |
| Answers | right as a whole, marked by a stronger model, two runs | 53 and 52 of 61 |
| Answers | wrong (the others are incomplete) | 1 and 0 |
| Answers | claims that the cited sources support (faithfulness) | 98.2% |
| Refusals | refused when it must | 8 and 8 of 8 |
| Time | answer step, half of the questions / 95% of them | 7 / 13 seconds |
| Cost | model cost of 1,000 questions, answer step | $9.08 |
<!-- end -->

## 1. The golden set

61 questions in [`eval/questions.jsonl`](eval/questions.jsonl), written before the search was built. Each one has the date it is asked on, what Saari should do (answer, answer in part, ask back, refuse), the right answer, and the exact quotes that prove it.

| Kind | Questions | Why it is there |
|---|---|---|
| Direct | 13 | one fact in one article |
| A user tells their case | 10 | real users do not know the law's name, and some want a sum |
| Follow-up | 10 | "and where do I file it?" means nothing alone |
| Dates and versions | 9 | the same question has another answer on another date |
| Sources that disagree | 6 | a guide against a law |
| Must be refused | 6 | the sources do not have the answer |
| Foreign investors | 4 | English |
| Everyday Arabic | 3 | the law is in formal Arabic |

Two of the case and follow-up questions must be refused as well, so 8 in all. 53 questions have sources and count for the search. 12 of the 61 are in English.

**How it was checked.** `python -m evaluation.check_questions` fails if one quote is not on its page word for word, or if a sum does not give its result. Sherif, who builds Saari, confirmed the 61 answers. No tax expert has reviewed them.

## 2. Reading scanned pages (OCR)

**Test 1, the benchmark.** 20 pages: 10 with a real text layer, printed again with tilt, blur and noise, and 10 real scans. The right text is in `ocr_benchmark/truth`. The text of the 10 real scans is a first draft that still needs a full human check.

| Metric | How it is worked out |
|---|---|
| CER, character error rate | letters to add, remove or change (Levenshtein distance) ÷ letters in the right text. Spaces, punctuation and vowel marks are left out |
| WER, word error rate | the same with words |
| Number recall | numbers of the page that were read right ÷ numbers on the page |
| Number precision | numbers that were read right ÷ all numbers that were read. It drops when a number is invented |
| Number F1 | 2 × precision × recall ÷ (precision + recall) |

CER and WER are left out on the 3 table pages, where cells have no single order. Numbers are always counted. The tool is `rapidfuzz` for the distance, in `evaluation/measure_ocr.py`.

<!-- table:ocr-benchmark -->
| Engine | Pages | CER | WER | Numbers found, text pages | Numbers found, tables | Number recall | Number precision | Number F1 | Pages with every number right |
|---|---|---|---|---|---|---|---|---|---|
| Gemini 3.8 Flash | 20 | 0.9% | 7.6% | 100.0% | 98.7% | 99.5% | 100.0% | 99.8% | 19/20 |
| Gemini 3.8 Flash, batch, low thinking | 19 | 0.9% | 7.0% | 97.7% | 100.0% | 98.6% | 99.8% | 99.2% | 15/19 |
| Gemini 3.8 Flash, batch | 19 | 0.8% | 7.2% | 98.1% | 100.0% | 98.8% | 99.0% | 98.9% | 15/19 |
| Nuqta OCR 0.8B (local) | 20 | 0.6% | 8.2% | 97.9% | 59.1% | 84.2% | 93.6% | 88.6% | 13/20 |
| Nuqta OCR 4B (local) | 20 | 0.6% | 7.7% | 97.9% | 50.0% | 81.0% | 61.3% | 69.8% | 13/20 |
| Tesseract | 20 | 9.8% | 23.8% | 15.2% | 17.5% | 16.1% | 24.0% | 19.2% | 0/20 |
<!-- end -->

- **CER hides the real problem.** The local models have fewer wrong letters than Gemini, and lose many more numbers. In a tax law, one wrong rate matters more than ten wrong letters.
- On tables, Nuqta 4B started to repeat itself: its precision shows the invented numbers.
- Gemini in batch refused one page of a published law, so it has 19 pages.
- QARI-OCR was tried on 3 pages only, before the free quota of its demo ended. It read 13 of 37 numbers, against 37 of 37 for Nuqta 0.8B and Gemini. This is too little to put it in the table.

**Can two weak readers find each other's mistakes?**

<!-- table:ocr-pairs -->
| Two readings | Pages | Pages with an error in one of them | Errors found by comparing | Pages a person must open |
|---|---|---|---|---|
| gemini-low and nuqta-0.8b | 19 | 11 | 11/11 | 11 |
| nuqta-0.8b and nuqta-4b | 20 | 9 | 9/9 | 9 |
<!-- end -->

On these 20 pages every page with a wrong number was one where the two readings differ. This is why Saari reads with two models and a person opens only the pages that differ. Two models can still make the same mistake, so this lowers the risk and does not remove it.

**Test 2, the real documents.** Both local models read the 71 scanned pages of the tax facilitation documents. Pages that differ got a third reading or a look at the image, and the corrections are in `data/ocr_fixes.csv`. Here the two raw readings are compared with that final text.

<!-- table:ocr-corpus -->
| Engine | Pages | CER | WER | Number recall | Number precision | Number F1 | Pages with every number right |
|---|---|---|---|---|---|---|---|
| Nuqta OCR 4B (local) | 71 | 2.3% | 3.7% | 96.1% | 93.5% | 94.8% | 58/71 |
| Nuqta OCR 0.8B (local) | 71 | 5.8% | 7.2% | 93.8% | 92.8% | 93.3% | 52/71 |
<!-- end -->

The final text started from the 4B reading, so this table favours the 4B model. It also cannot show a mistake that nobody noticed.

**Decision:** two local models plus a check, because the paid route was not available then. With the paid key, Gemini with low thinking is worth another look for the 832 pages that are left: it cost $0.028 for 19 pages in the pilot.

## 3. Splitting into chunks

Saari keeps one article in one chunk. Here it is compared with the usual way, windows with a fixed number of words, on the same text (`evaluation/measure_chunks.py`).

- **Quotes that stay whole:** the 69 quotes of the golden set that are complete inside one chunk.
- **Chunks with one article only:** when a chunk mixes two articles, a citation does not know which one it comes from.

<!-- table:chunks -->
| Way to split | Chunks | Words in a chunk | Quotes that stay whole | Chunks with one article only |
|---|---|---|---|---|
| one article, one chunk (ours) | 226 | 89 | 69/69 | 100.0% |
| 100 words, 0 shared | 213 | 94 | 61/69 | 34.7% |
| 100 words, 20 shared | 256 | 97 | 69/69 | 33.2% |
| 200 words, 0 shared | 113 | 178 | 65/69 | 12.4% |
| 200 words, 40 shared | 133 | 184 | 69/69 | 8.3% |
| 400 words, 0 shared | 63 | 319 | 67/69 | 9.5% |
| 400 words, 80 shared | 72 | 332 | 69/69 | 4.2% |
<!-- end -->

Overlap keeps the quotes whole too, so this is not what decides. The difference is the citation: with windows, most chunks mix articles. The windows were not searched, so this table does not say which way finds more.

## 4. Search

53 questions, 224 chunks in the measured release. A result is one article (with all its parts), and "needed" means that it holds a quote of the golden set. The places are in [`eval/ranks.csv`](eval/ranks.csv), from `python -m evaluation.measure_search`.

| Metric | How it is worked out | What it tells |
|---|---|---|
| Hit@k | questions with at least one needed source in the first k ÷ questions | can the model say anything useful? |
| Recall@k | needed sources in the first k ÷ needed sources, mean of the questions | can it answer in full? |
| Precision@k | needed sources in the first k ÷ k | how much of what it reads is useful? |
| MRR | mean of 1 ÷ place of the first needed source | how high is the first good result? |
| nDCG@10 | each needed source is worth 1 ÷ log2(1 + place), divided by the best possible order | is the whole order good? |

Precision@5 looks low for every method. Most questions need one or two articles, so a perfect search would also stay far below 100%.

<!-- table:search -->
| Method | Hit@1 | Hit@3 | Hit@5 | Hit@10 | Recall@5 | Recall@20 | Precision@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|---|---|---|
| BM25: words as written | 20.8% | 26.4% | 39.6% | 45.3% | 33.0% | 44.8% | 7.9% | 0.27 | 0.28 |
| BM25: one spelling | 26.4% | 39.6% | 41.5% | 50.9% | 35.8% | 52.7% | 8.7% | 0.34 | 0.34 |
| BM25: light stemming | 37.7% | 43.4% | 49.1% | 64.2% | 44.3% | 62.1% | 10.6% | 0.44 | 0.43 |
| BM25: context line | 32.1% | 43.4% | 47.2% | 66.0% | 42.5% | 61.5% | 10.6% | 0.41 | 0.42 |
| BM25: turn before | 39.6% | 47.2% | 50.9% | 64.2% | 46.2% | 67.3% | 10.9% | 0.46 | 0.45 |
| e5-small: text | 30.2% | 37.7% | 47.2% | 56.6% | 40.3% | 66.2% | 10.6% | 0.38 | 0.38 |
| e5-small: context line | 35.8% | 47.2% | 52.8% | 64.2% | 47.2% | 63.8% | 11.7% | 0.45 | 0.44 |
| e5-small: hybrid | 39.6% | 49.1% | 50.9% | 66.0% | 47.2% | 75.3% | 11.3% | 0.48 | 0.48 |
| bge-m3: context line | 58.5% | 71.7% | 73.6% | 81.1% | 65.6% | 83.2% | 16.6% | 0.67 | 0.64 |
| bge-m3: hybrid | 45.3% | 73.6% | 75.5% | 84.9% | 67.0% | 80.2% | 17.0% | 0.59 | 0.61 |
| hybrid + mminilm | 49.1% | 64.2% | 77.4% | 84.9% | 65.7% | 80.2% | 16.6% | 0.60 | 0.60 |
| bge-m3 + mminilm | 52.8% | 75.5% | 84.9% | 90.6% | 70.4% | 83.2% | 18.5% | 0.66 | 0.65 |
<!-- end -->

What each name means: **one spelling** joins أ إ آ and the digits; **light stemming** removes ال and endings; **context line** adds the title of the law to each chunk; **turn before** adds the question before a follow-up; **hybrid** joins the BM25 and vector lists (reciprocal rank fusion, k = 60); **mminilm** is the reranker `mmarco-mMiniLMv2-L12-H384-v1` on the first 20.

<!-- table:search-groups -->
| Hit@5 | formal Arabic | everyday Arabic | English | follow-up |
|---|---|---|---|---|
| BM25: turn before | 20/22 | 2/12 | 1/10 | 4/9 |
| bge-m3: context line | 19/22 | 7/12 | 8/10 | 5/9 |
| bge-m3: hybrid | 22/22 | 5/12 | 9/10 | 4/9 |
| bge-m3 + mminilm | 21/22 | 8/12 | 10/10 | 6/9 |
<!-- end -->

BM25 is as good as the vectors when the user writes like the law. It fails in everyday Arabic and in English, because no word is the same.

**Is a difference real, or luck of 53 questions?** The questions are drawn again 10,000 times (paired bootstrap). When the 95% interval does not touch zero, the difference is clear.

<!-- table:search-compared -->
| Change | Metric | Points | 95% interval | Questions better / worse | Clear difference |
|---|---|---|---|---|---|
| BM25: turn before → bge-m3: context line | Hit@5 | +22.6 | +7.5 to +37.7 | 16 / 4 | yes |
| BM25: turn before → bge-m3: context line | Recall@5 | +19.3 | +6.1 to +32.5 | 19 / 4 | yes |
| bge-m3: context line → bge-m3: hybrid | Hit@5 | +1.9 | -9.4 to +13.2 | 5 / 4 | no |
| bge-m3: context line → bge-m3: hybrid | Recall@5 | +1.4 | -8.5 to +11.3 | 6 / 5 | no |
| bge-m3: context line → bge-m3 + mminilm | Hit@5 | +11.3 | +3.8 to +20.8 | 6 / 0 | yes |
| bge-m3: context line → bge-m3 + mminilm | Recall@5 | +4.9 | -1.3 to +11.8 | 8 / 3 | no |
| bge-m3 + mminilm → hybrid + mminilm | Hit@5 | -7.5 | -18.9 to +3.8 | 3 / 7 | no |
| bge-m3 + mminilm → hybrid + mminilm | Recall@5 | -4.7 | -13.2 to +3.8 | 3 / 8 | no |
<!-- end -->

- **bge-m3 over BM25: clear.** This is the largest step.
- **The reranker: clear for Hit@5**, 6 questions better and none worse. It does not improve the first place: Hit@1 and MRR are a little lower with it. It is kept because the model reads several sources, not one.
- **Hybrid: not clear**, so it was left out. It helps formal Arabic and hurts everyday Arabic.

**Time.** On the laptop CPU the reranker added about 3.5 seconds to a question, and pgvector took about 10 ms for the whole search in PostgreSQL. Both were timed when each part was built, not again today.

## 5. Links and rewriting: what reaches the model

After the search, Saari follows links between laws (this decision extends that deadline), and rewrites everyday and follow-up questions into the words of the law.

- **Context recall:** needed sources that reached the model ÷ needed sources.
- **Context precision:** needed sources ÷ all sources that were sent. More sources give more recall, and more to read and pay for.

<!-- table:context -->
| Step | Questions | Some needed source | Context recall | Every needed source (questions) | Context precision | Sources sent |
|---|---|---|---|---|---|---|
| Search and reranker, first 5 | 53 | 84.9% | 70.4% | 30 | 18.5% | 5 |
| + linked sources | 53 | 94.3% | 87.1% | 42 | 13.8% | 8.8 |
| + rewriting | 53 | 94.3% | 90.4% | 46 | 15.5% | 8.6 |
| + parts of a service together | 53 | 98.1% | 93.7% | 46 | 15.1% | 9.0 |
| Live version | 53 | 98.1% | 94.3% | 47 | 14.9% | 9.1 |
<!-- end -->

Links gave the largest gain: from 30 to 42 questions with every needed source. The person who wrote the links knew the questions, so part of this gain may not repeat. A test at the time showed that it is not only the number of sources: the first 9 results without links covered 33.

Rewriting is not perfectly stable. The live version has 47 of 53, and an earlier run had 48.

## 6. The gate for greetings

A greeting should get a friendly reply without a search, and a real question must never be lost. 26 short messages, written for this test (`evaluation/measure_gate.py`, results in [`eval/gate.csv`](eval/gate.csv)):

<!-- table:gate -->
| Message | Number | Sent the right way | Decided by code alone |
|---|---|---|---|
| Greeting, thanks or another subject | 16 | 16 | 0 |
| Short tax question | 10 | 10 | 4 |
<!-- end -->

Of the 51 evaluation questions that start a conversation, 50 go to the search without asking the model anything. The test is small, and its messages were written by someone who knew the rules of the gate.

## 7. Answers: what code can check

`python -m evaluation.ask_model` asks the 61 questions through the whole system. Code then checks what can be proved:

- **Right action:** answered, asked back or refused, as the golden set says.
- **A needed source is cited:** at least one citation is a needed source (53 questions).
- **Sum right:** the amount in the answer is the right one (8 questions with a sum).
- **Refused when it must** and **refused for nothing:** the two sides of a refusal.
- **Rejected by the checks:** the reply had a sentence number, a number or a unit that could not be proved, and the model had to write again.
- **P50 / P95:** half of the questions, and 95% of them, took this many seconds or less.

<!-- table:history -->
| Run | What changed | Right action | A needed source is cited | Sum right | Refused when it must | Refused for nothing | Replies rejected by the checks | Seconds P50 / P95 |
|---|---|---|---|---|---|---|---|---|
| 1 | First version: the model copies its quotes | 51/61 | 40/53 | 5/8 | 8/8 | 10 | 23 | 8 / 27 |
| 2 | The model gives sentence numbers, code fetches the quote | 56/61 | 46/53 | 4/8 | 8/8 | 3 | 6 | 5 / 22 |
| 3 | Run 2, with 3 rejected questions asked again after a fix | 59/61 | 47/53 | 5/8 | 8/8 | 0 | 3 | 5 / 22 |
| 4 | Everyday and follow-up questions are rewritten for the search | 57/61 | 47/53 | 6/8 | 7/8 | 2 | 2 | 6 / 31 |
| 5 | Run 4, with 2 questions asked again after a fix | 59/61 | 49/53 | 7/8 | 7/8 | 0 | 1 | 6 / 31 |
| 6 | Units and language are checked by code | 58/61 | 49/53 | 5/8 | 8/8 | 1 | 1 | 7 / 18 |
| 7 | Units are asked for in the language of the answer | 59/61 | 50/53 | 5/8 | 8/8 | 0 | 0 | 8 / 15 |
| 8 | High thinking | 60/61 | 51/53 | 7/8 | 8/8 | 0 | 1 | 8 / 35 |
| 9 | Run 8, with 5 questions asked again: all parts of a service come together | 61/61 | 51/53 | 7/8 | 8/8 | 0 | 0 | 8 / 24 |
| 10 | Formal Arabic, dates, suggestions (live) | 59/61 | 51/53 | 6/8 | 8/8 | 0 | 2 | 22 / 84 |
<!-- end -->

- Runs 1 to 10 are in time order, on the free tier. Its speed changed from hour to hour, so the seconds compare badly.
- The right action is not the right answer. That is why the next part exists.

## 8. Answers: is the meaning right?

A stronger model, Gemini 3.8 Flash, marks each answer (`evaluation/judge.py`). It gets the question, the confirmed answer, the full text of the cited sources and Saari's answer. It is not told which model wrote it.

- **Right answers:** the judge says *correct*, or the question must be refused and was refused.
- **Incomplete:** nothing wrong, but something that matters to this user is missing.
- **Wrong:** a conclusion, number, date or condition that matters is not right.
- **Faithfulness:** claims that the cited sources support ÷ all claims in the answers.
- **Relevant:** the answer deals with what was asked.

These are the usual RAG measures (the RAGAS library uses the same ideas). They are written here directly, so the prompt can be read and the rules fit tax answers.

**Who judges the judge?** 20 confirmed answers were written in other words, and 20 were given one wrong fact: another rate, a reversed exception, a wrong date.

<!-- table:judge-test -->
| Answer given to the judge | Number | Marked correct | Marked incomplete | Marked wrong | Mark as it should be |
|---|---|---|---|---|---|
| The confirmed answer in other words | 20 | 20 | 0 | 0 | 20/20 |
| The same with one fact changed | 20 | 0 | 0 | 20 | 20/20 |
<!-- end -->

The judge can see a clear mistake. These cases are easier than real answers, and it has not been compared with a person's marks yet. It also belongs to the same family as the models that it marks.

**How the answers improved:**

<!-- table:versions -->
| Version | Right answers (95% interval) | Incomplete | Wrong | Faithfulness | Relevant |
|---|---|---|---|---|---|
| First version (run 1) | 38/61 (50 to 73%) | 11 | 2 | 97.7% | 100.0% |
| With high thinking (run 9) | 56/61 (82 to 96%) | 4 | 1 | 95.9% | 100.0% |
| Live rules, paid key, run 1 | 53/61 (76 to 93%) | 7 | 1 | 98.5% | 100.0% |
| Live rules, paid key, run 2 | 52/61 (74 to 92%) | 9 | 0 | 97.8% | 100.0% |
<!-- end -->

The range in brackets is the 95% interval (Wilson) that comes only from having 61 questions.

**Which questions are still not right in the live version:**

<!-- table:types -->
| Kind of question | Questions | Right, run 1 | Right, run 2 | Not right in one or both |
|---|---|---|---|---|
| Direct | 13 | 13 | 12 | e03 |
| Everyday Arabic | 3 | 3 | 2 | l02 |
| Dates and versions | 9 | 7 | 8 | t04 t07 |
| Sources that disagree | 6 | 5 | 6 | c03 |
| Foreign investors | 4 | 4 | 4 | - |
| A user tells their case | 10 | 8 | 8 | s06 s07 |
| Follow-up | 10 | 7 | 6 | f01 f02 f06 f07 f10 |
| Must be refused | 6 | 6 | 6 | - |
<!-- end -->

What is behind them, from reading each one:

- **A needed source did not reach the model (`s06`, `f01`, `f02`, `f06`).** For `s06`, how much VAT is due on a machine, the article with the 5% rate was missing, so both runs left the rate out. For `f06` neither source arrived, and one run gave a wrong step: pay the tax so that the late payment charge stops, instead of asking the tax office for a new settlement. A better model cannot repair these. The search can.
- **The sources were there, but a condition or a step was left out (`t07`, `e03`, `f07`, `f10`, `t04`, `c03`).** The main point is right, but a minimum, a deadline or the stricter rule is missing. This is the work of the model and the rules.
- **Answer or ask back (`s07`, `l02`).** The model answers when it should ask, or asks when it could answer, and not the same way each time.

The two runs agree on 54 of 61 questions, and 49 are right in both. The model does not accept a fixed temperature, so the same question can get another answer. One run is never enough to judge a small change.

An AI assistant had read the earlier answers before the judge existed, and called about 58 of the 61 live answers good. The judge is stricter about missing conditions, so its numbers replace those. Some claims marked as not supported only say that a law is above instructions. That is true, but the judge was not shown the rank of each source, so faithfulness is a little too low.

## 9. Which language model

The model in use, Gemini 3.5 Flash-Lite with high thinking, was chosen on 2026-12-28 from the free tier: the good answers rose from about 52 to 57 when thinking went from the default to high (read by an AI assistant), and the larger models were too slow or stopped at their daily limit. The table below checks that choice again. Only the model in use was marked for meaning. The others are compared by what code can check, to save cost.

Every model got the same 61 questions, **the same sources** and the same rules, on the paid tier, four questions at a time (`evaluation/run_models.py`). Only the model differs. The seconds are for the answer step alone, without the search. Prices are the official ones on 2026-12-30, and thinking is paid as output. The price of 3.8 Flash is an offer until 2026-12-31.

<!-- table:models -->
| Model and thinking | Right action | A needed source is cited | Sum right | Refused when it must | Refused for nothing | Replies rejected by the checks | Seconds P50 / P95 | Cost of 1,000 questions |
|---|---|---|---|---|---|---|---|---|
| **3.5 Flash-Lite, high (in use)**, run 1 | 59/61 | 51/53 | 6/8 | 8/8 | 0 | 3 | 7 / 13 | $9.51 |
| **3.5 Flash-Lite, high (in use)**, run 2 | 58/61 | 50/53 | 6/8 | 8/8 | 0 | 0 | 7 / 13 | $8.65 |
| 3.5 Flash-Lite, low | 57/61 | 49/53 | 5/8 | 7/8 | 0 | 2 | 1 / 3 | $2.02 |
| 3.1 Flash-Lite, low | 56/61 | 51/53 | 5/8 | 7/8 | 0 | 0 | 2 / 5 | $2.16 |
| 3.8 Flash, low | 59/61 | 52/53 | 7/8 | 8/8 | 0 | 4 | 4 / 7 | $4.51 |
<!-- end -->

- **High thinking pays in Flash-Lite.** Low thinking is about four times cheaper and much faster, but it did not refuse one question that must be refused, and got fewer actions and sums right.
- **3.8 Flash with low thinking is worth a second look.** It costs about half as much here, is faster, and does as well on every column except the replies that the checks sent back. Its answers were not marked for meaning, and its price goes up after 2026-12-31, so nothing was changed.
- **3.1 Flash-Lite with high thinking was stopped after 5 questions.** Four of them used about 63,000 output tokens each, close to $0.10 a question.
- With 61 questions, one or two questions between two models can be luck. Two runs of the same model differ that much.

**Earlier tries on the free tier** were stopped by its limits, so they cannot be compared with the table: 3.5 Flash (9 questions), 3.6 Flash (10), 3.7 Flash (5), 3.8 Flash with high thinking (6) and Gemma 4 31B (2). Their answers are in `eval/answers/`. The first four took a median of 42 to 137 seconds for a question.

## 10. The software

Tests, not measurements, but they protect the same results. `python -m pytest` runs 137 tests on the chunks, versions, links, checks, API, accounts and the sharing of questions between employees, and `npm test` runs 12 on the website. One of them sends 16 questions at the same moment to two employees. It fails without the lock in the database.

## 11. What is not measured yet

| Missing | Why it matters | What to do |
|---|---|---|
| New questions that nobody tuned on | the largest doubt about every number here | at least 10 from real people, asked once |
| A person's marks | the judge is a model | mark 20 answers by hand and count how often the judge agrees |
| A tax expert's review of the golden set | the confirmed answers may be wrong | one expert, 61 answers |
| Full time of a question on a server | the seconds here are the answer step, or a busy free tier | load test after hosting |
| Attacks, such as orders hidden in a question | the rules and checks exist, but no test set | 20 messages that try to break the rules |
| The base laws | 832 pages with one unchecked reading | OCR check first, then measure the search again: more text makes it harder |

## 12. Run it again

```
python -m evaluation.check_questions      # the golden set is sound
python -m evaluation.measure_ocr          # needs the scanned pages, which are not in Git
python -m evaluation.measure_chunks
python -m evaluation.measure_search       # loads the search models: several GB of memory
python -m evaluation.measure_gate         # a few calls to the model
python -m evaluation.run_models NAME MODEL --thinking high --budget 1
python -m evaluation.judge NAME --budget 2
python -m evaluation.report               # writes the tables of both versions
```

`--budget` is in US dollars, and a run stops when it is reached. This evaluation cost about $2.80 in all, with the trials and the runs that were stopped.
