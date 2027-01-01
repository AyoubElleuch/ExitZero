import pytest
from solution import get_path, merge_configs


def test_deep_merge_and_immutability():
    base = {"db": {"host": "localhost", "port": 5432}, "debug": False}
    over = {"db": {"port": 5433, "ssl": True}}
    res = merge_configs(base, over)
    assert res == {"db": {"host": "localhost", "port": 5433, "ssl": True}, "debug": False}
    assert base["db"]["port"] == 5432
    assert "ssl" not in base["db"]


def test_list_policy_replace_vs_extend():
    base = {"tags": ["a", "b"]}
    over = {"tags": ["c"]}
    assert merge_configs(base, over, list_policy="replace") == {"tags": ["c"]}
    assert merge_configs(base, over, list_policy="extend") == {"tags": ["a", "b", "c"]}
    with pytest.raises(ValueError):
        merge_configs(base, over, list_policy="merge")
    base = {"db": {"replicas": [{"id": 1}]}}
    over = {"db": {"replicas": [{"id": 2}]}}
    merged = merge_configs(base, over, list_policy="extend")
    assert merged["db"]["replicas"] == [{"id": 1}, {"id": 2}]
    for replica in merged["db"]["replicas"]:
        replica.clear()
    assert base["db"]["replicas"] == [{"id": 1}]
    assert over["db"]["replicas"] == [{"id": 2}]


def test_delete_sentinel_and_nested_delete():
    base = {"a": 1, "nested": {"x": 10, "y": 20}}
    over = {"a": {"__delete__": True}, "nested": {"x": {"__delete__": True}}, "ghost": {"__delete__": True}}
    assert merge_configs(base, over) == {"nested": {"y": 20}}


def test_get_path_with_list_indices_and_defaults():
    cfg = {"servers": [{"host": "s1", "ports": [80, 443]}, {"host": "s2"}]}
    assert get_path(cfg, "servers.0.ports.1") == 443
    assert get_path(cfg, "servers.1.host") == "s2"
    assert get_path(cfg, "servers.5.host", default="none") == "none"
    assert get_path(cfg, "servers.0.ports.bad", default=-1) == -1
    assert get_path(cfg, "") == cfg
