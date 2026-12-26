def _check_type(val: object, typ: str) -> bool:
    if typ == "null":
        return val is None
    if typ == "boolean":
        return isinstance(val, bool)
    if typ == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if typ == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if typ == "string":
        return isinstance(val, str)
    if typ == "array":
        return isinstance(val, list)
    if typ == "object":
        return isinstance(val, dict)
    return False


def _resolve_ref(root: dict, ref: str) -> dict:
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported $ref: {ref}")
    cur: object = root
    for part in ref[2:].split("/"):
        if not isinstance(cur, dict) or part not in cur:
            raise ValueError(f"Unresolvable $ref: {ref}")
        cur = cur[part]
    if not isinstance(cur, dict):
        raise ValueError(f"$ref target is not a schema: {ref}")
    return cur


def validate_schema(instance: object, schema: dict) -> list[str]:
    def _val(inst: object, sch: dict, path: str) -> list[str]:
        errs: list[str] = []
        if "$ref" in sch:
            target = _resolve_ref(schema, sch["$ref"])
            errs.extend(_val(inst, target, path))

        if "type" in sch:
            t = sch["type"]
            allowed = t if isinstance(t, list) else [t]
            if not any(_check_type(inst, x) for x in allowed):
                errs.append(f"{path}: expected type {t}")
                return errs

        if "enum" in sch:
            # Strict equality distinguishing bool vs int
            if not any(inst == e and type(inst) is type(e) for e in sch["enum"]):
                errs.append(f"{path}: value not in enum")

        if isinstance(inst, str):
            if "minLength" in sch and len(inst) < sch["minLength"]:
                errs.append(f"{path}: len < minLength")
            if "maxLength" in sch and len(inst) > sch["maxLength"]:
                errs.append(f"{path}: len > maxLength")

        if isinstance(inst, (int, float)) and not isinstance(inst, bool):
            if "minimum" in sch and inst < sch["minimum"]:
                errs.append(f"{path}: < minimum")
            if "maximum" in sch and inst > sch["maximum"]:
                errs.append(f"{path}: > maximum")

        if isinstance(inst, list):
            if "minItems" in sch and len(inst) < sch["minItems"]:
                errs.append(f"{path}: < minItems")
            if "maxItems" in sch and len(inst) > sch["maxItems"]:
                errs.append(f"{path}: > maxItems")
            if "items" in sch and isinstance(sch["items"], dict):
                for idx, item in enumerate(inst):
                    errs.extend(_val(item, sch["items"], f"{path}[{idx}]"))

        if isinstance(inst, dict):
            for req in sch.get("required", []):
                if req not in inst:
                    errs.append(f"{path}: missing required '{req}'")
            props = sch.get("properties", {})
            add_p = sch.get("additionalProperties", True)
            for k, v in inst.items():
                if k in props:
                    errs.extend(_val(v, props[k], f"{path}.{k}"))
                elif add_p is False:
                    errs.append(f"{path}: additional property '{k}' not allowed")
                elif isinstance(add_p, dict):
                    errs.extend(_val(v, add_p, f"{path}.{k}"))

        if "allOf" in sch:
            for sub in sch["allOf"]:
                errs.extend(_val(inst, sub, path))
        if "anyOf" in sch:
            if not any(len(_val(inst, sub, path)) == 0 for sub in sch["anyOf"]):
                errs.append(f"{path}: failed anyOf")
        if "oneOf" in sch:
            matches = sum(1 for sub in sch["oneOf"] if len(_val(inst, sub, path)) == 0)
            if matches != 1:
                errs.append(f"{path}: expected exactly 1 match for oneOf, got {matches}")
        if "not" in sch:
            if len(_val(inst, sch["not"], path)) == 0:
                errs.append(f"{path}: matched forbidden 'not' schema")
        return errs

    return _val(instance, schema, "$")
