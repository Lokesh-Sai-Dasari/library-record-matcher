from recordmatch.cluster import UnionFind, cluster_pairs, labels_from_keys


def test_union_find_merges_transitively():
    uf = UnionFind(5)
    assert uf.union(0, 1)
    assert uf.union(1, 2)
    assert not uf.union(0, 2)  # already together
    assert uf.find(0) == uf.find(2)
    assert uf.find(3) != uf.find(4)


def test_cluster_pairs_gives_one_label_per_group():
    labels = cluster_pairs(6, [(0, 1), (1, 2), (4, 5)])
    assert labels[0] == labels[1] == labels[2]
    assert labels[4] == labels[5]
    assert len(set(labels)) == 3


def test_labels_from_keys():
    assert labels_from_keys(["x", "y", "x", "z"]) == [0, 1, 0, 2]


def test_guarded_clustering_refuses_groups_with_different_authors():
    from recordmatch.cluster import cluster_pairs_guarded

    # 0: Poems by Frost, 1: Poems (no author), 2: Poems by Yeats
    family_names = [{"frost"}, set(), {"yeats"}]
    links = [(0.9, 0, 1), (0.8, 1, 2)]
    labels, refused = cluster_pairs_guarded(3, links, family_names, lambda i, j: False)
    assert labels[0] == labels[1] != labels[2]
    assert refused == 1
    # the stronger link wins the authorless record
    labels, _ = cluster_pairs_guarded(3, [(0.6, 0, 1), (0.8, 1, 2)], family_names, lambda i, j: False)
    assert labels[1] == labels[2] != labels[0]
