"""Each formula against a value worked out by hand."""
import pytest

from evaluation import metrics as m


def test_search_metrics_by_hand():
    ranks = [2, 7, None]  # three needed sources: second, seventh, and never found
    assert m.recall_at(ranks, 5) == pytest.approx(1 / 3)
    assert m.hit_at(ranks, 1) == 0 and m.hit_at(ranks, 2) == 1
    assert m.all_at(ranks, 10) == 0 and m.all_at([1, 3], 3) == 1
    assert m.precision_at(ranks, 5) == 1 / 5
    assert m.reciprocal_rank(ranks) == 0.5 and m.reciprocal_rank([None]) == 0
    # (1/log2(3)) / (1 + 1/log2(3) + 1/2) = 0.6309 / 2.1309
    assert m.ndcg_at(ranks, 5) == pytest.approx(0.2961, abs=1e-4)
    assert m.ndcg_at([1, 2], 5) == pytest.approx(1)


def test_statistics_by_hand():
    assert m.percentile([5, 1, 3, 2, 4], 50) == 3 and m.percentile(range(1, 21), 95) == 19
    low, high = m.wilson(8, 8)
    assert low == pytest.approx(0.676, abs=1e-3) and high == pytest.approx(1)
    assert m.f1(0.5, 1) == pytest.approx(2 / 3) and m.f1(0, 0) == 0
    assert m.paired_interval([0, 0, 1], [0, 0, 1]) == (0, 0)
