from solution import RaftLog


def test_log_matching_and_append():
    log = RaftLog()
    assert log.append_entries(0, 0, [(1, "a"), (1, "b")], leader_commit=1) is True
    assert log.last_index() == 2
    assert log.commit_index() == 1
    assert log.append_entries(2, 2, [(2, "c")], leader_commit=2) is False  # prev_term mismatch
    assert log.append_entries(5, 1, [(1, "x")], leader_commit=5) is False  # gap


def test_conflict_truncation():
    log = RaftLog()
    log.append_local(1, "a")
    log.append_local(1, "b")
    log.append_local(1, "stale")
    assert log.append_entries(1, 1, [(2, "new_b"), (2, "new_c")], leader_commit=3) is True
    assert log.last_index() == 3
    assert log.term_at(2) == 2 and log.term_at(3) == 2
    assert log.commit_index() == 3


def test_stale_prefix_no_truncation():
    log = RaftLog()
    log.append_entries(0, 0, [(1, "a"), (1, "b"), (2, "c")], leader_commit=2)
    # Out-of-order older AppendEntries with matching prefix must NOT erase index 3
    assert log.append_entries(0, 0, [(1, "a"), (1, "b")], leader_commit=1) is True
    assert log.last_index() == 3
    assert log.term_at(3) == 2
    assert log.commit_index() == 2
    # A heartbeat confirms only the matching prefix, even with a higher commit.
    assert log.append_entries(2, 1, [], leader_commit=99)
    assert log.commit_index() == 2
    assert log.append_entries(3, 2, [], leader_commit=99)
    assert log.commit_index() == 3


def test_snapshot_compaction():
    log = RaftLog()
    log.append_entries(0, 0, [(1, "a"), (1, "b"), (2, "c"), (2, "d")], leader_commit=2)
    log.install_snapshot(2, 1)
    assert log.term_at(1) is None
    assert log.term_at(2) == 1
    assert log.term_at(3) == 2
    assert log.last_index() == 4
    # Conflicting snapshot clears suffix
    log.install_snapshot(3, 99)
    assert log.last_index() == 3
    assert log.term_at(3) == 99
    assert log.commit_index() == 3
