import copy


def merge_configs(
    base: dict[str, object],
    override: dict[str, object],
    list_policy: str = "replace",
) -> dict[str, object]:
    if list_policy not in ("replace", "extend"):
        raise ValueError("list_policy must be 'replace' or 'extend'")
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and v == {"__delete__": True}:
            out.pop(k, None)
            continue
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = merge_configs(out[k], v, list_policy=list_policy)
        elif k in out and isinstance(out[k], list) and isinstance(v, list):
            if list_policy == "extend":
                out[k] = out[k] + copy.deepcopy(v)
            else:
                out[k] = copy.deepcopy(v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def get_path(cfg: dict[str, object], path: str, default: object = None) -> object:
    if path == "":
        return cfg
    cur: object = cfg
    for seg in path.split("."):
        if isinstance(cur, dict):
            if seg not in cur:
                return default
            cur = cur[seg]
        elif isinstance(cur, list):
            if not seg.isdigit():
                return default
            idx = int(seg)
            if idx < 0 or idx >= len(cur):
                return default
            cur = cur[idx]
        else:
            return default
    return cur
