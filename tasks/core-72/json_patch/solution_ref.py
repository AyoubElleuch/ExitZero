import copy


def _parse_pointer(path: str) -> list[str]:
    if path == "":
        return []
    if not path.startswith("/"):
        raise ValueError(f"invalid JSON pointer: {path!r}")
    return [seg.replace("~1", "/").replace("~0", "~") for seg in path[1:].split("/")]


def _parse_index(seg: str) -> int:
    if seg == "0":
        return 0
    if not seg.isdigit() or seg.startswith("0"):
        raise IndexError(f"invalid array index: {seg!r}")
    return int(seg)


def apply_patch(doc: object, ops: list[dict[str, object]]) -> object:
    cur = copy.deepcopy(doc)
    for op_obj in ops:
        op = op_obj.get("op")
        if op not in ("add", "remove", "replace"):
            raise ValueError(f"unsupported op: {op!r}")
        if "path" not in op_obj or not isinstance(op_obj["path"], str):
            raise ValueError("missing string path")
        if op in ("add", "replace") and "value" not in op_obj:
            raise ValueError(f"op {op!r} requires value")

        tokens = _parse_pointer(op_obj["path"])
        if not tokens:
            if op in ("add", "replace"):
                cur = copy.deepcopy(op_obj["value"])
                continue
            raise ValueError("cannot remove root")

        parent = cur
        for seg in tokens[:-1]:
            if isinstance(parent, dict):
                if seg not in parent:
                    raise KeyError(seg)
                parent = parent[seg]
            elif isinstance(parent, list):
                idx = _parse_index(seg)
                if idx >= len(parent):
                    raise IndexError(idx)
                parent = parent[idx]
            else:
                raise KeyError(seg)

        last = tokens[-1]
        if isinstance(parent, dict):
            if op == "add":
                parent[last] = copy.deepcopy(op_obj["value"])
            elif op == "replace":
                if last not in parent:
                    raise KeyError(last)
                parent[last] = copy.deepcopy(op_obj["value"])
            else:
                if last not in parent:
                    raise KeyError(last)
                del parent[last]
        elif isinstance(parent, list):
            if op == "add":
                val = copy.deepcopy(op_obj["value"])
                if last == "-":
                    parent.append(val)
                else:
                    idx = _parse_index(last)
                    if idx > len(parent):
                        raise IndexError(idx)
                    parent.insert(idx, val)
            elif op == "replace":
                idx = _parse_index(last)
                if idx >= len(parent):
                    raise IndexError(idx)
                parent[idx] = copy.deepcopy(op_obj["value"])
            else:
                idx = _parse_index(last)
                if idx >= len(parent):
                    raise IndexError(idx)
                del parent[idx]
        else:
            raise KeyError(last)
    return cur
