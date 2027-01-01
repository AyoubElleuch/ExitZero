import pytest
from solution import apply_patch


def test_add_replace_remove_and_immutability():
    orig = {"a": 1, "b": {"c": 2}}
    res = apply_patch(
        orig,
        [
            {"op": "add", "path": "/b/d", "value": 3},
            {"op": "replace", "path": "/a", "value": 10},
            {"op": "remove", "path": "/b/c"},
        ],
    )
    assert res == {"a": 10, "b": {"d": 3}}
    assert orig == {"a": 1, "b": {"c": 2}}


def test_json_pointer_unescape_order():
    doc = {"a/b": {"~0": 1, "~1": 2}}
    # "~01" -> replace ~1 first (none) -> replace ~0 -> "~1"
    res = apply_patch(doc, [{"op": "replace", "path": "/a~1b/~01", "value": 99}])
    assert res["a/b"]["~1"] == 99
    assert res["a/b"]["~0"] == 1


def test_array_append_and_sequential_shift():
    doc = {"arr": ["x", "y"]}
    res = apply_patch(
        doc,
        [
            {"op": "add", "path": "/arr/-", "value": "z"},
            {"op": "remove", "path": "/arr/0"},
            {"op": "replace", "path": "/arr/0", "value": "Y"},
        ],
    )
    assert res == {"arr": ["Y", "z"]}
    assert apply_patch(doc, [
        {"op": "add", "path": "/arr/1", "value": "middle"},
        {"op": "add", "path": "/arr/3", "value": "end"},
    ]) == {"arr": ["x", "middle", "y", "end"]}


def test_missing_path_and_invalid_op_errors():
    with pytest.raises(KeyError):
        apply_patch({"a": 1}, [{"op": "remove", "path": "/missing"}])
    with pytest.raises(KeyError):
        apply_patch({"a": 1}, [{"op": "replace", "path": "/missing", "value": 2}])
    with pytest.raises(IndexError):
        apply_patch({"arr": [1]}, [{"op": "remove", "path": "/arr/-"}])
    with pytest.raises(ValueError):
        apply_patch({}, [{"op": "bogus", "path": "/a"}])
    doc = {"arr": [1]}
    with pytest.raises(IndexError):
        apply_patch(doc, [
            {"op": "remove", "path": "/arr/0"},
            {"op": "add", "path": "/arr/1", "value": 3},
        ])
    assert doc == {"arr": [1]}
