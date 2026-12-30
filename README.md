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
        API["FastAPI<br/>login, limits"]
        WEB["Web interface<br/>Next.js"]
        ADMIN["Admin panel<br/>for new laws"]:::planned
        CLI ~~~ API ~~~ WEB ~~~ ADMIN
    end
    subgraph saari ["saari package"]
        direction LR
        ANSWER["<b>answering</b><br/>LangGraph flow,<br/>checks"]
        SEARCH["<b>retrieval</b><br/>embeddings,<br/>reranker"]
        CORPUS["<b>corpus</b><br/>versions, links,<br/>deadlines"]
        ANSWER -- "question, date" --> SEARCH -- "reads" --> CORPUS
    end
    LLM["Gemini<br/>via LangChain"]
    FILES["Files in data/<br/>prepared and reviewed"]
    DB[("<b>PostgreSQL + pgvector</b><br/>releases of the laws, vectors,<br/>users, chats, tickets")]
    EVAL["<b>evaluation</b><br/>61 questions"]
    LF["Langfuse<br/>traces (optional)"]
    users --> saari
    saari -- "sources" --> LLM
    LLM -- "proposed answer" --> saari
    FILES -- "checked release" --> DB
    saari -- "published laws,<br/>history" --> DB
    EVAL -- "measures" --> saari
    saari -- "traces" --> LF
    classDef planned stroke-dasharray: 5 5
```

Each part has one job, so it can change alone: another model is a setting, and SQLite or PostgreSQL is one line in `.env`.

## The law graph

[![Map of the laws: Law 6/2025 is selected, with the decision, instructions and guides that explain it](docs/law-map.png)](https://sherif-samy.github.io/Saari-tax-RAG/)

**[Open the interactive map](https://sherif-samy.github.io/Saari-tax-RAG/)** (in Arabic): click a law to see what amends, extends, corrects or explains it, down to the article. Dashed boxes are base laws whose full text is not a source yet.

This is the graph part of the RAG. Vector search finds articles that sound like the question, but it cannot know that another decision extended the deadline in one of them. So after the search, code follows the arrows one step from each result and adds what belongs to it, at most five more sources:

1. what changes the answer: an extended deadline or an official correction
2. the article of the law that a guide puts in simple words
3. instructions, decisions and steps about the same article
4. the other parts of the same service, such as its documents and its steps

| Sources that reached the model, 53 questions | At least one | All of them |
|---|---|---|
| Vector search and reranker | 45 | 30 |
| With the graph | 50 | 42 |

These numbers are from the day the links were added, and the links were written by someone who knew the questions, so they are optimistic. It is a small typed graph in CSV files, not a full GraphRAG system: no model extracts the relations and there is no graph database. Each link in `links.csv` has a phrase from the source as evidence, and tests check it.

## Pipeline: two paths

The system runs as two separate paths that meet only in the stored files. The offline path writes them when a document is added, and nobody waits for it. The online path reads them while a user waits, so a slow OCR job can never slow an answer. Dashed boxes are planned: today the developer adds each document and takes the decisions of the admin by hand.

```mermaid
flowchart TB
    subgraph A ["Path A: offline (a new law or amendment, nobody waits)"]
        direction TB
        subgraph A_1 [" "]
            direction LR
            A1["<b>A1 Admin uploads</b><br/>a law, amendment<br/>or decision"]:::planned --> A2["<b>A2 Read</b><br/>text layer, or OCR<br/>with several models"] --> A3["<b>A3 Chunk</b><br/>one article,<br/>one chunk"] --> A4["<b>A4 Relate</b><br/>which articles it<br/>amends or explains"]
        end
        subgraph A_2 [" "]
            direction LR
            A5{{"<b>A5 Checks</b><br/>words, dates,<br/>links"}} -- pass --> A6{{"<b>A6 Admin decides</b><br/>sees doubts, dates<br/>and links"}}:::planned
            A5 -- fail --> AX["Stop and show<br/>the reason"]:::fail
            A6 -- approve --> A7["<b>A7 Embed and<br/>publish</b><br/>as a new version"]
            A6 -- edit --> A5
            A6 -- reject --> AR["Nothing is<br/>published"]:::fail
        end
        A_1 --> A_2
    end
    subgraph S ["Database: path A writes a release, path B reads the published one"]
        direction LR
        S1[("vectors<br/>beside their text")]:::store
        S2[("chunks<br/>text and metadata")]:::store
        S3[("windows<br/>deadlines")]:::store
        S4[("links<br/>related sources")]:::store
        S5["Same embedding<br/>model in A7, B4"]:::config
        S1 ~~~ S2 ~~~ S3 ~~~ S4 ~~~ S5
    end
    subgraph B ["Path B: online (the user is waiting)"]
        direction TB
        subgraph B_1 [" "]
            direction LR
            B1["<b>B1 Message</b><br/>user and<br/>session id"] --> B2["<b>B2 Hide</b><br/>ids, phones,<br/>emails"] --> B3{{"<b>B3 Intent gate</b><br/>small talk?"}} -- "tax question" --> B4["<b>B4 Query</b><br/>rewrite if needed,<br/>then embed"]
            B3 -- "small talk" --> BS["Model replies,<br/>no search"]:::done
        end
        subgraph B_2 [" "]
            direction LR
            B5["<b>B5 Search</b><br/>top 20 chunks"] --> B6["<b>B6 Rerank</b><br/>keep the best 5"] --> B7["<b>B7 Add</b><br/>up to 5<br/>linked sources"] --> B8["<b>B8 Date</b><br/>deadlines open<br/>or closed"]
        end
        subgraph B_3 [" "]
            direction LR
            B9["<b>B9 Generate</b><br/>Gemini proposes<br/>an answer"] --> B10{{"<b>B10 Output check</b><br/>sources, numbers,<br/>units"}}
            B10 -- "wrong once" --> B9
            B10 -- pass --> B11["<b>B11 Answer</b><br/>exact quotes,<br/>calculated amounts"]:::done
            B10 -- "wrong twice or<br/>model down" --> BF["<b>Fallback</b><br/>fixed reply, offer<br/>customer service"]:::fail
            B11 -- save --> DB[("chats<br/>history, tickets")]:::store
            BF -- save --> DB
        end
        B_1 --> B_2 --> B_3
    end
    A --> S --> B
    classDef planned stroke-dasharray: 5 5
    classDef store fill:#e1d5e7,stroke:#9673a6,color:#222
    classDef config fill:#fff2cc,stroke:#d6b656,color:#222
    classDef done fill:#d5e8d4,stroke:#82b366,color:#222
    classDef fail fill:#f8cecc,stroke:#b85450,color:#222
    style A fill:#f1f8ee,stroke:#82b366,color:#222
    style S fill:#f6f1f9,stroke:#9673a6,color:#222
    style B fill:#edf3fb,stroke:#6c8ebf,color:#222
    classDef row fill:none,stroke:none
    class A_1,A_2,B_1,B_2,B_3 row
```

**Path A.** The machine prepares and a person decides: one wrong date or article number would mislead every user, so nothing reaches the users before an approval. Today `windows.csv` and `links.csv` are written by hand, and tests check the dates and the evidence for each link.

**Path B.** A reply is one of four kinds: a full answer, a partial answer, a question back to the user, or a refusal because the sources do not cover it.

The model never copies the law and never writes the result of a calculation: it points to a sentence, and code fetches the text and does the arithmetic.

What comes with an answer, and who makes it:

| Part | Made by |
|---|---|
| Answer in simple formal Arabic, or English for an English question. Egyptian Arabic is a choice of the user | model, then checked |
| The quoted sentences, and for each source the date since when it is in force. When the source does not say, neither does Saari | code |
| Deadlines of the cited sources, open or closed on the day of the question, and another way that is still open when there is one | code |
| Notice that this is guidance and not a binding opinion of the tax authority | code |
| Three next questions. One with a number that is in no source is dropped | model, then filtered |

When the user asks for a person, the employee gets the question and a short summary of the chat, and the user sees the same summary. If the model is down, or the summary has a number that nobody mentioned, the questions are listed instead.

Each user has sessions, and each session keeps its own history. When Saari declines or the model is down, the user can send the question to customer service, and the reply appears in the same session. National ids, mobile numbers and emails are hidden before a question is stored or sent to the model.

Customer service can be several people, and nobody picks from a shared list. A question goes by itself to the available employee with the fewest open questions, and on a tie to the one who has waited longest. An employee holds five at most, then the questions wait in order. One that is not opened within 10 minutes moves to a colleague who is free, and so do the questions of an employee whose screen has been closed for 30 minutes. All these numbers are in `saari/config.py`. Each change takes a lock in the database first, so questions that arrive at the same moment are dealt one after the other; a test sends 16 at once.

## Code

| Path | What it holds |
|---|---|
| `saari/config.py` | paths and settings (`.env`) |
| `saari/database.py` | the connection: PostgreSQL, or SQLite for a quick try |
| `saari/corpus/` | chunks, legal versions and deadlines, links between sources, releases in the database |
| `saari/retrieval/` | embeddings, reranker, BM25 baseline, the whole search |
| `saari/answering/` | prompts, model (LangChain), flow (LangGraph), checks |
| `saari/chats.py`, `saari/service.py` | users' sessions and support tickets, one turn of a chat |
| `saari/desk.py` | shares the questions between the employees who are free |
| `saari/team.py` | what the admin does with the employees, and the log of it |
| `saari/api.py`, `saari/users.py` | web API, accounts and roles |
| `saari/profiles.py` | what users save about their business, and which part the model may read |
| `web/` | the site: landing page, sign in, chat, tax profile, customer service, admin (Next.js) |
| `saari/tracing.py` | a trace of each question in Langfuse, with private numbers hidden |
| `evaluation/` | questions, measurements, model runs, the judge and the report. Results: [EVALUATION.md](EVALUATION.md), [بالعربية](EVALUATION.ar.md) |
| `tests/` | fast tests, no network |
| `scripts/` | data work: download, OCR, conversion to Markdown, the law map |
| `docs/` | the interactive map of the laws, built by `scripts/law_map.py` |

```bash
python -m saari.corpus.chunks          # path A: build and check the chunks
python -m saari.retrieval.embeddings bge-m3   # path A: build their vectors
python -m saari.corpus.releases add "what is new"   # path A: check it all and save a draft in the database
python -m saari.corpus.releases publish ID   # path A: answers use it from the next question; an older ID goes back
python -m scripts.law_map             # path A: rebuild the map of the laws
python -m saari                        # chat in the terminal (--sessions lists old chats)
python -m saari.api                    # web API, documented at http://127.0.0.1:8000/docs
python -m saari.users admin NAME       # make the one admin account, or give it a new password; it asks for the password
python -m saari.support                # answer tickets from the server's terminal instead
python -m evaluation.measure_search    # measure the search
python -m pytest                       # run the tests
```

### Database

Without settings the program uses a SQLite file, which is enough to try it. For PostgreSQL, copy `.env.example` to `.env`, choose a password, then:

```bash
docker compose up -d
python -m saari.corpus.releases add "first release"
python -m saari.corpus.releases publish 1
```

The laws are saved as releases. A release is checked, saved whole or not at all, and published in one step, so a user never reads half of an update, and an older release can come back. Foreign keys refuse a link to an article that does not exist. The files in `data/` are where a release is prepared and reviewed in Git; until the admin panel exists, change them and add a release, never the tables.

Each chunk is one row: its text, its article and its vector. pgvector does the search in PostgreSQL, about 10 ms for 224 chunks. It compares the question with all of them, so nothing is missed; an HNSW index can wait until the corpus is much larger. SQLite has no vector search, so there Python compares the same vectors. Both give the 61 evaluation questions the same sources.

`SAARI_RELEASE=ID` lets the evaluation read a draft before the users do. `SAARI_TEST_DATABASE=postgresql+psycopg://.../saari_test` runs the tests on PostgreSQL.

### API

A login returns a random token, sent as `Authorization: Bearer ...`. The database keeps only its hash, and passwords are hashed with bcrypt. A user reaches only their own sessions, and tickets are open only to employees.

There is one admin. The account is made by a command on the server, never through the API, and the database itself refuses a second one. The admin adds the employees at `/admin/team`: each gets a password that is shown once and opens nothing until the employee has chosen another, so the admin cannot sign in as an employee unnoticed. A stopped employee is out at once, the open questions go to the colleagues, and the answers stay. Every step is kept in a log.

A user can save a tax profile: activity, yearly sales, registrations, and the dates and papers to prepare. Every field is optional. Only the activity, the sales and the registrations go to the model, only while the user allows it, and registration numbers are not asked for because no answer needs them. Without a profile the prompts are exactly the ones that were measured. Users can rate an answer, and can delete their account with everything in it after typing the password again.

Traces start when `.env` has `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL`. They hold the questions, the answers and the business part of the profile, with ids, phones and emails hidden but not names, so tell the users before turning them on. The limits on requests are in `saari/config.py` and live in the memory of one server.

### Web interface

The site in `web/` needs Node 20.9 or later and a running API:

```bash
cd web
npm install
cp .env.example .env.local     # the address of the API
npm run dev                    # http://localhost:3002
```

The browser talks only to Next.js, and Next.js talks to the API. The login token stays in an `httpOnly` cookie, so no script in the page can read it. A question written before signing in waits in the browser tab, not in the address, because it can hold private details. `npm test`, `npm run lint` and `npm run typecheck` check the code.

## Roadmap

- [x] Collect and measure the corpus
- [ ] OCR benchmark and text extraction
- [x] Article-level chunking with validity dates (facilitation packages)
- [x] Evaluation set (first version)
- [x] Retrieval with reranking and linked sources (hybrid search was measured and not kept)
- [ ] Cited answers that decline when unsure (first version works, answers still being reviewed)
- [x] API with login, roles, limits and optional Langfuse traces
- [x] Web interface: landing page, sign in, chat
- [x] Tax profile, and feedback on answers
- [x] Customer service screen, with questions shared between employees
- [x] One admin account, and the team page
- [ ] Admin: upload, review and publish a law, and the dashboard
- [ ] Deployment
- [ ] Monitoring

## Disclaimer

Independent project, not affiliated with the Egyptian Tax Authority. Nothing here is legal or tax advice.


## Run
# add admin account:
Set-Location "$HOME\Desktop\Sherif_AiEngineer_career\tax-rag"; & "$HOME\miniconda3\python.exe" -m saari.users admin saari-admin

# run project
Set-Location "$HOME\Desktop\Sherif_AiEngineer_career\tax-rag"; $env:SAARI_PORT=8001; $env:SAARI_TIMEOUT=60; & "$HOME\miniconda3\python.exe" -m saari.api

## Author

Sherif Samy
