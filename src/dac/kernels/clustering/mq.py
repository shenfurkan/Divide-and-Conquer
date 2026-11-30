"""Bunch's TurboMQ: the reported quality of a partition, never the search objective.

Mitchell & Mancoridis (2006), "On the Automatic Modularization of Software Systems Using the
Bunch Tool", IEEE TSE 32(3) 193-208, §2.3: for each cluster, `CF = mu / (mu + eps/2)`, where `mu`
is the weight of edges with both ends inside the cluster and `eps` the weight of edges with one
end inside; the `1/2` splits the penalty between the two clusters an edge connects. TurboMQ is the
sum of CF over clusters; an empty cluster or one without internal edges contributes 0. MQ rewards
cohesion and penalises coupling; it is not a metric and its values are unbounded.
"""

from collections.abc import Mapping


def modularization_quality(adjacency: Mapping[str, Mapping[str, float]],
                           labels: Mapping[str, int]) -> float:
    """TurboMQ of the partition `labels` on a directed weighted graph."""
    clusters = set(labels.values())
    internal = dict.fromkeys(clusters, 0.0)
    crossing = dict.fromkeys(clusters, 0.0)
    for source, targets in adjacency.items():
        for target, weight in targets.items():
            source_label, target_label = labels[source], labels[target]
            if source_label == target_label:
                internal[source_label] += weight
            else:
                crossing[source_label] += weight
                crossing[target_label] += weight
    total = 0.0
    for cluster in clusters:
        mu, eps = internal[cluster], crossing[cluster]
        if mu > 0:
            total += mu / (mu + eps / 2)
    return total
