"""Search by meaning. Usage: python -m saari.retrieval.embeddings e5-small|bge-m3 ["question"]

Without a question it only builds the vectors of the chunks: run it after the chunks change, so that no user waits for it.

A model turns each text into a vector, and texts with close meanings get close vectors. The score of a chunk is
the cosine between its vector and the vector of the question.
Vectors are kept in data/vectors/, one file for each model, so a text goes through the model only once.
"""
import hashlib
import os
import sys
from functools import lru_cache

import numpy as np

from saari.config import DATA, settings
from saari.corpus.store import best_units, load, with_context

MODELS = {  # name: (where it is, what the model wants before a question, and before a passage)
    'e5-small': ('intfloat/multilingual-e5-small', 'query: ', 'passage: '),
    'bge-m3': (settings.embedder_path, '', ''),
}


@lru_cache(maxsize=1)  # one model in memory at a time
def load_model(path):
    os.environ.setdefault('HF_HUB_OFFLINE', '1')
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(path, device='cpu')


def vectors(name, texts, question=False):
    """One unit vector for each text. Only texts that are not in the cache go through the model.

    A question is written to the cache only when settings.keep_questions is on."""
    path, before_question, before_passage = MODELS[name]
    texts = [(before_question if question else before_passage) + t for t in texts]
    file = DATA / 'vectors' / f'{name}.npz'
    known = dict(np.load(file)) if file.exists() else {}
    keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
    new = {k: t for k, t in zip(keys, texts) if k not in known}
    if new:
        model = load_model(path)
        longest = max(len(model.tokenizer(t)['input_ids']) for t in new.values())
        print(f'{name}: {len(new)} new texts, longest {longest} tokens, the model reads {model.max_seq_length}', file=sys.stderr)
        known.update(zip(new, model.encode(list(new.values()), batch_size=8, normalize_embeddings=True)))
        if not question or settings.keep_questions:
            file.parent.mkdir(exist_ok=True)
            np.savez(file, **known)
    return np.array([known[k] for k in keys])


if __name__ == '__main__':
    name, query = sys.argv[1], ' '.join(sys.argv[2:])
    chunks = load()
    of_chunks = vectors(name, [with_context(c) for c in chunks])
    if not query:
        raise SystemExit(f'{len(chunks)} chunks have their vectors')
    scores = of_chunks @ vectors(name, [query], question=True)[0]
    for unit in best_units(chunks, scores)[:5]:
        i = max((i for i, c in enumerate(chunks) if c['unit'] == unit), key=scores.__getitem__)
        print(f"{scores[i]:.3f}  {chunks[i]['cite']}")
