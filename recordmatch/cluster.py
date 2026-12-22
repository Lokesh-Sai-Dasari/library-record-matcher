"""Union-find clustering: turn "these two records match" links into groups."""

from __future__ import annotations


class UnionFind:
    """Disjoint sets with path compression and union by size."""

    def __init__(self, n):
        self.parent = list(range(n))
        self.size = [1] * n

    def find(self, x):
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:  # path compression
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        return True


def cluster_pairs(n, matched_pairs):
    """Return a list of cluster labels (one per record) from matched (i, j) pairs."""
    uf = UnionFind(n)
    for i, j in matched_pairs:
        uf.union(i, j)
    return [uf.find(i) for i in range(n)]


def cluster_pairs_guarded(n, scored_pairs, family_names, same_author):
    """Union-find with one extra check: do not merge groups that name different authors.

    Plain union-find chains matches: "Poems" with no author matches Frost's
    "Poems" and also Yeats's "Poems", and all three end up in one group. Here
    every group remembers the family names of the authors seen in it, links
    are applied strongest first, and a link is refused when both groups
    already name authors and share none of them.

    scored_pairs : iterable of (score, i, j)
    family_names : per record, a set of author family names (empty if unknown)
    same_author  : function (i, j) -> True if the two records themselves name
                   the same person (covers spelling variants of one name)
    Returns (labels, number_of_refused_links).
    """
    uf = UnionFind(n)
    names = [set(x) for x in family_names]
    refused = 0
    for _score, i, j in sorted(scored_pairs, reverse=True):
        ri, rj = uf.find(i), uf.find(j)
        if ri == rj:
            continue
        if names[ri] and names[rj] and not (names[ri] & names[rj]) and not same_author(i, j):
            refused += 1
            continue
        uf.union(ri, rj)
        root = uf.find(ri)
        names[root] = names[ri] | names[rj]
    return [uf.find(i) for i in range(n)], refused


def labels_from_keys(keys):
    """Cluster records that have exactly the same key (used by the baseline)."""
    seen = {}
    return [seen.setdefault(key, len(seen)) for key in keys]
