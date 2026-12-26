# Saari (ساري)

Version-aware Arabic RAG for Egyptian tax law. The goal: answers that cite the exact article and say whether it is still in force.

> **Status: work in progress.** The facilitation packages are extracted, split into article-level chunks and versioned, with a 61-question evaluation set. The base laws, retrieval and the API are not done yet.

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

## Roadmap

- [x] Collect and measure the corpus
- [ ] OCR benchmark and text extraction
- [x] Article-level chunking with validity dates (facilitation packages)
- [x] Evaluation set (first version)
- [ ] Hybrid retrieval with reranking
- [ ] Cited answers that decline when unsure
- [ ] API, web interface and deployment
- [ ] Monitoring

## Disclaimer

Independent project, not affiliated with the Egyptian Tax Authority. Nothing here is legal or tax advice.

## Author

Sherif Samy
