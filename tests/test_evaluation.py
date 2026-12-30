"""Both versions of EVALUATION.md must say what the saved measurements say."""
import re

import pytest

from evaluation import report
from saari.config import DATA


@pytest.mark.skipif(not (DATA / 'chunks.jsonl').exists() or not (report.ROOT / 'ocr_benchmark/work/out').exists(), reason='the corpus and the scans are not in Git')
def test_the_tables_are_up_to_date():
    tables, order = {name: f() for name, f in report.TABLES.items()}, []
    for doc, words in report.DOCS.items():
        found = re.findall(r'<!-- table:([\w-]+) -->\n(.*?)\n?<!-- end -->', doc.read_text(encoding='utf-8'), flags=re.S)
        order.append([n for n, _ in found])
        assert sorted(order[-1]) == sorted(tables), doc.name
        for name, written in found:
            assert written == words(tables[name]), (doc.name, name)
    assert order[0] == order[1], 'the two versions show the tables in a different order'
