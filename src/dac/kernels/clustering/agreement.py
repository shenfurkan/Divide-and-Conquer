"""Adjusted Rand index: agreement between a proposed partition and the current one.

Hubert & Arabie (1985), in the pair-counting form also stated by scikit-learn's
`adjusted_rand_score`: with `n_ij` the contingency table of the two partitions, `a_i` its row
sums, `b_j` its column sums and `n` the number of items,

    ARI = (sum_ij C(n_ij,2) - S / C(n,2)) / (0.5 * (A + B) - S / C(n,2))

where `A = sum_i C(a_i,2)`, `B = sum_j C(b_j,2)` and `S = A * B`. The index is 1 for identical
partitions (up to relabelling), about 0 for independent ones, and may be negative. When both
partitions are the same trivial partition the denominator is 0; the index is then 1 by
definition.
"""

from collections import Counter
from math import comb


def adjusted_rand_index(first: dict[str, int], second: dict[str, int]) -> float:
    """ARI of two labelings of the same keys; both must label every key."""
    if first.keys() != second.keys():
        raise ValueError("adjusted Rand index needs the same items in both partitions")
    n = len(first)
    if n < 2:
        return 1.0
    table = Counter((first[key], second[key]) for key in first)
    rows = Counter(first.values())
    columns = Counter(second.values())
    pairs = comb(n, 2)
    same_both = sum(comb(count, 2) for count in table.values())
    same_first = sum(comb(count, 2) for count in rows.values())
    same_second = sum(comb(count, 2) for count in columns.values())
    expected = same_first * same_second / pairs
    denominator = (same_first + same_second) / 2 - expected
    if denominator == 0:
        return 1.0
    return (same_both - expected) / denominator
