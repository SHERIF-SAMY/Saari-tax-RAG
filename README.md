# Saari (ساري)

Version-aware Arabic RAG for Egyptian tax law. The goal: answers that cite the exact article and say whether it is still in force.

> **Status: work in progress.** The facilitation packages are extracted, split into article-level chunks and versioned, with a 61-question evaluation set. Search and checked answers work on them from the terminal. The base laws, the API and the web interface are not done yet.

*Saari* is the Arabic word for a law that is "in force".

## The problem

Egyptian tax law changes through amendments, renewals and corrections. A plain RAG system can quote an article that has expired or been replaced. Saari aims to track the status of each article and to decline when the sources do not cover a question.

## Corpus

| Group | Files | Pages | Need OCR |
|---|---|---|---|
| 2025 and 2026 tax facilitation packages | 22 | 105 | 71 |
| Base laws and executive regulations | 12 | 665 | 630 |
| Amendments (2005 to 2025) | 41 | 251 | 202 |
| **Core total** | **75** | **1021** | **903** |

Details, known gaps and extraction pitfalls are in [data/README.md](data/README.md) (Arabic).

## Get the data

The PDFs are not stored in this repository. `inventory.py` also needs `pdftotext` on your PATH.

```bash
pip install -r requirements.txt
python scripts/download.py data/raw
python scripts/inventory.py data/raw
```

## Architecture

Solid boxes work today. Dashed boxes are planned.

```mermaid
flowchart TB
    subgraph users ["Who uses it"]
        direction LR
        CLI["Terminal chat"]
        API["FastAPI +<br/>web interface"]:::planned
        ADMIN["Admin panel<br/>for new laws"]:::planned
        CLI ~~~ API ~~~ ADMIN
    end
    subgraph saari ["saari package"]
        direction LR
        ANSWER["<b>answering</b><br/>LangGraph flow,<br/>checks"]
        SEARCH["<b>retrieval</b><br/>embeddings,<br/>reranker"]
        CORPUS["<b>corpus</b><br/>versions, links,<br/>deadlines"]
        ANSWER -- "question, date" --> SEARCH -- "reads" --> CORPUS
    end
    LLM["Gemini<br/>via LangChain"]
    FILES[("chunks, CSV<br/>tables, vectors")]
    CHATS[("chats.db<br/>users, sessions,<br/>support tickets")]
    EVAL["<b>evaluation</b><br/>61 questions"]
    LF["Langfuse<br/>traces, ratings"]:::planned
    users --> saari
    saari -- "sources" --> LLM
    LLM -- "proposed answer" --> saari
    saari -- "loads" --> FILES
    saari -- "history" --> CHATS
    EVAL -- "measures" --> saari
    saari -.-> LF
    classDef planned stroke-dasharray: 5 5
```

Each part has one job, so it can change alone: another model is a setting, and a database would replace only `saari/corpus/store.py`.

## Data pipeline

This runs when a document is added, not when a question is asked.

```mermaid
flowchart TB
    subgraph read ["1. Read"]
        direction LR
        PDF["Official<br/>PDF"] --> TYPE{{"Usable<br/>text layer?"}}
        TYPE -- yes --> LAYER["Put the text in<br/>reading order"]
        TYPE -- no --> OCR["OCR with<br/>several models"] --> FIX["Check differences<br/>against the scan"]
        LAYER --> MD["Markdown with<br/>page numbers"]
        FIX --> MD
    end
    subgraph split ["2. Split and check"]
        direction LR
        CHUNK["One article,<br/>one chunk"] --> ERR["Apply official<br/>corrections"] --> CHECK{{"Words, quotes,<br/>corrections OK?"}}
        CHECK -- no --> STOP["The build<br/>stops"]
        CHECK -- yes --> JSON[("chunks.jsonl")]
    end
    subgraph ready ["3. Ready to search"]
        direction LR
        VEC[("bge-m3<br/>vectors")]
        WIN[("windows.csv<br/>deadlines")]
        LINK[("links.csv<br/>related sources")]
        VEC ~~~ WIN ~~~ LINK
    end
    read --> split --> ready
```

`windows.csv` and `links.csv` are written by hand. Tests check the dates, and that the evidence for each link is in the source.

## Answer pipeline

```mermaid
flowchart TB
    subgraph understand ["1. Understand"]
        direction LR
        Q["Message"] --> GATE{{"Greeting or<br/>small talk?"}}
        GATE -- yes --> HI["Model replies,<br/>no search"]
        GATE -- no --> B{{"Follow-up or<br/>everyday Arabic?"}}
        B -- yes --> R["Model rewrites it<br/>for the search"] --> READY["Search<br/>queries"]
        B -- no --> READY
    end
    subgraph find ["2. Find the sources"]
        direction LR
        S["Embeddings:<br/>top 20"] --> K["Reranker:<br/>best 5"] --> L["Linked sources:<br/>up to 5 more"] --> T["Deadlines: open or<br/>closed on that date"]
    end
    subgraph answer ["3. Answer and check"]
        direction LR
        G["Model proposes,<br/>points to sentences"] --> V{{"Code checks<br/>sources, numbers"}}
        V -- "wrong once" --> G
        V -- good --> A["Exact quotes and<br/>calculated amounts"]
        V -- "wrong twice" --> N["Decline"]
    end
    understand --> find --> answer
```

A reply is one of four kinds: a full answer, a partial answer, a question back to the user, or a refusal because the sources do not cover it.

The model never copies the law and never writes the result of a calculation: it points to a sentence, and code fetches the text and does the arithmetic.

Each user has sessions, and each session keeps its own history. When Saari declines or the model is down, the user can send the question to customer service, and the reply appears in the same session. National ids, mobile numbers and emails are hidden before a question is stored or sent to the model.

## Code

| Path | What it holds |
|---|---|
| `saari/config.py` | paths and settings (`.env`) |
| `saari/corpus/` | chunks, legal versions and deadlines, links between sources |
| `saari/retrieval/` | embeddings, reranker, BM25 baseline, the whole search |
| `saari/answering/` | prompts, model (LangChain), flow (LangGraph), checks |
| `saari/chats.py`, `saari/service.py` | users' sessions and support tickets, one turn of a chat |
| `evaluation/` | questions, search measurement, model runs |
| `tests/` | fast tests, no network |
| `scripts/` | one-time data work: download, OCR, conversion to Markdown |

```bash
python -m saari.corpus.chunks          # build the chunks
python -m saari                        # chat in the terminal (--sessions lists old chats)
python -m saari.support                # questions sent to customer service
python -m evaluation.measure_search    # measure the search
python -m pytest                       # run the tests
```

## Roadmap

- [x] Collect and measure the corpus
- [ ] OCR benchmark and text extraction
- [x] Article-level chunking with validity dates (facilitation packages)
- [x] Evaluation set (first version)
- [x] Retrieval with reranking and linked sources (hybrid search was measured and not kept)
- [ ] Cited answers that decline when unsure (first version works, answers still being reviewed)
- [ ] API, web interface and deployment
- [ ] Monitoring

## Disclaimer

Independent project, not affiliated with the Egyptian Tax Authority. Nothing here is legal or tax advice.

## Author

Sherif Samy
