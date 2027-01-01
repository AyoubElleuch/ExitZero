from solution import eval_window_query


def test_row_number_rank_dense_rank():
    rows = [
        {"dept": "A", "score": 100},
        {"dept": "A", "score": 100},
        {"dept": "A", "score": 80},
        {"dept": "B", "score": 90},
    ]
    res = eval_window_query(
        rows,
        [
            {"as": "rn", "func": "ROW_NUMBER", "partition_by": ["dept"], "order_by": [("score", "DESC")]},
            {"as": "rk", "func": "RANK", "partition_by": ["dept"], "order_by": [("score", "DESC")]},
            {"as": "drk", "func": "DENSE_RANK", "partition_by": ["dept"], "order_by": [("score", "DESC")]},
        ],
    )
    assert [(r["rn"], r["rk"], r["drk"]) for r in res] == [(1, 1, 1), (2, 1, 1), (3, 3, 2), (1, 1, 1)]


def test_lag_and_lead_with_defaults():
    rows = [{"d": 1, "v": 10}, {"d": 2, "v": 25}, {"d": 3, "v": 40}]
    res = eval_window_query(
        rows,
        [
            {"as": "prev", "func": "LAG", "col": "v", "offset": 1, "default": 0, "partition_by": [], "order_by": [("d", "ASC")]},
            {"as": "nxt", "func": "LEAD", "col": "v", "offset": 1, "default": -1, "partition_by": [], "order_by": [("d", "ASC")]},
        ],
    )
    assert [r["prev"] for r in res] == [0, 10, 25]
    assert [r["nxt"] for r in res] == [25, 40, -1]


def test_running_and_sliding_frame_sum_avg():
    rows = [{"t": 1, "x": 10}, {"t": 2, "x": 20}, {"t": 3, "x": 30}, {"t": 4, "x": 40}]
    res = eval_window_query(
        rows,
        [
            {"as": "run_sum", "func": "SUM", "col": "x", "partition_by": [], "order_by": [("t", "ASC")]},
            {"as": "win_avg", "func": "AVG", "col": "x", "partition_by": [], "order_by": [("t", "ASC")], "frame": (-1, 1)},
        ],
    )
    assert [r["run_sum"] for r in res] == [10, 30, 60, 100]
    assert [r["win_avg"] for r in res] == [15.0, 20.0, 30.0, 35.0]


def test_multiple_windows_preserve_row_order():
    rows = [{"id": "c", "g": 2, "v": 5}, {"id": "a", "g": 1, "v": 20}, {"id": "b", "g": 1, "v": 10}]
    res = eval_window_query(
        rows,
        [{"as": "g_total", "func": "SUM", "col": "v", "partition_by": ["g"], "order_by": []}],
    )
    assert [r["id"] for r in res] == ["c", "a", "b"]
    assert [r["g_total"] for r in res] == [5, 30, 30]
    # Interleaved partitions, mixed sort directions, and two independent windows.
    data = [{"g": g, "v": v, "i": i} for i, (g, v) in enumerate(
        [("a", 3), ("b", 5), ("a", 7), ("a", 7), ("b", 1)]
    )]
    order = {"partition_by": ["g"], "order_by": [("v", "DESC"), ("i", "ASC")]}
    out = eval_window_query(data, [
        {**order, "as": "tail", "func": "SUM", "col": "v", "frame": (0, None)},
        {**order, "as": "prior", "func": "LAG", "col": "v", "offset": 2, "default": -1},
    ])
    assert [(r["tail"], r["prior"]) for r in out] == [(3, 7), (6, -1), (17, -1), (10, -1), (1, -1)]
    assert all("tail" not in r and "prior" not in r for r in data)
