from solution import validate_schema


def test_types_and_bool_distinction():
    assert validate_schema(True, {"type": "integer"}) != []
    assert validate_schema(False, {"type": "number"}) != []
    assert validate_schema(1, {"type": "boolean"}) != []
    assert validate_schema(1, {"type": "integer", "minimum": 0, "maximum": 5}) == []


def test_object_array_constraints():
    sch = {
        "type": "object",
        "required": ["name", "tags"],
        "properties": {
            "name": {"type": "string", "minLength": 2},
            "tags": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        },
        "additionalProperties": False,
    }
    assert validate_schema({"name": "ez", "tags": ["a"]}, sch) == []
    assert validate_schema({"name": "ez", "tags": ["a"], "extra": 1}, sch) != []
    assert validate_schema({"name": "e", "tags": []}, sch) != []
    schema = {
        "type": "object", "properties": {"id": {"type": "string"}},
        "additionalProperties": {"type": "array", "items": {"type": "integer", "minimum": 1}},
    }
    assert validate_schema({"id": "a", "b": [1, 2]}, schema) == []
    assert validate_schema({"id": "a", "b": [1, 0]}, schema)
    assert validate_schema({"id": "a", "b": [True]}, schema)


def test_combinators_all_any_one_not():
    sch = {
        "oneOf": [
            {"type": "integer", "minimum": 10},
            {"type": "integer", "maximum": 20},
        ]
    }
    assert validate_schema(5, sch) == []
    assert validate_schema(25, sch) == []
    assert validate_schema(15, sch) != []  # matches BOTH -> invalid for oneOf
    assert validate_schema(5, {"not": {"enum": [1, 2, 3]}}) == []
    assert validate_schema(2, {"not": {"enum": [1, 2, 3]}}) != []


def test_recursive_local_ref():
    tree_schema = {
        "$defs": {
            "Node": {
                "type": "object",
                "required": ["val"],
                "properties": {
                    "val": {"type": "integer"},
                    "children": {"type": "array", "items": {"$ref": "#/$defs/Node"}},
                },
                "additionalProperties": False,
            }
        },
        "$ref": "#/$defs/Node",
    }
    ok = {"val": 1, "children": [{"val": 2}, {"val": 3, "children": [{"val": 4}]}]}
    bad = {"val": 1, "children": [{"val": "oops"}]}
    assert validate_schema(ok, tree_schema) == []
    assert validate_schema(bad, tree_schema) != []
