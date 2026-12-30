"""The formulas of the evaluation, without models or files. EVALUATION.md explains each one."""
import math
import random


def recall_at(ranks, k):
    """Share of the needed sources that are in the first k. ranks: the place of each needed source, None when it was not found."""
    return sum(r is not None and r <= k for r in ranks) / len(ranks)


def hit_at(ranks, k):
    return float(recall_at(ranks, k) > 0)


def all_at(ranks, k):
    return float(recall_at(ranks, k) == 1)


def precision_at(ranks, k):
    """Share of the first k results that are needed. With one needed source the best possible value is 1 / k."""
    return len({r for r in ranks if r is not None and r <= k}) / k


def reciprocal_rank(ranks):
    return max((1 / r for r in ranks if r), default=0.0)


def ndcg_at(ranks, k):
    """Every needed source is worth 1 / log2(1 + its place), compared with the best order that is possible."""
    gain = sum(1 / math.log2(1 + r) for r in {r for r in ranks if r is not None and r <= k})
    return gain / sum(1 / math.log2(1 + r) for r in range(1, min(len(ranks), k) + 1))


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float('nan')


def percentile(values, p):
    """The smallest value that at least p percent of the values do not pass (nearest rank)."""
    values = sorted(values)
    return values[max(0, math.ceil(p / 100 * len(values)) - 1)]


def wilson(good, n, z=1.96):
    """95% interval of a share: how far the true value may be from good / n, only because the sample is small."""
    p, d = good / n, 1 + z * z / n
    middle, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return middle - half, middle + half


def paired_interval(a, b, times=10000, seed=1):
    """95% interval of mean(b) - mean(a) on the same questions, from drawing the questions again many times (bootstrap)."""
    diff, draw = [y - x for x, y in zip(a, b)], random.Random(seed)
    means = sorted(mean(draw.choices(diff, k=len(diff))) for _ in range(times))
    return means[int(0.025 * times)], means[int(0.975 * times) - 1]


def f1(precision, recall):
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0
