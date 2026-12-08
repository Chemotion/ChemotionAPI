"""Shared helpers of the MCP tests: render a tool and run its snippet."""
import re
from typing import Any

from chemotion_api.mcp import catalog


def run_snippet(source: str, instance: Any) -> Any:
    """Run a rendered snippet as a caller would, with ``instance`` in scope; return its ``result``."""
    scope: dict[str, Any] = {"instance": instance}
    exec(compile(source, "<mcp snippet>", "exec"), scope)
    return scope["result"]


def run_tool(name: str, arguments: dict[str, Any], instance: Any) -> Any:
    """Render tool ``name`` for ``arguments`` and run the snippet against ``instance``."""
    return run_snippet(catalog.call(name, arguments), instance)


# --- minimal valid arguments from a tool's JSON schema ---------------------------------------

_FORMATS = {
    "uuid": "00000000-0000-4000-8000-000000000000",
    "date": "2026-01-01",
    "date-time": "2026-01-01T00:00:00Z",
    "email": "a@example.org",
    "uri": "https://example.org/x",
}
_CANDIDATE_STRINGS = ("x", "a", "1", "A", "x1", "a_b", "1.0", "doc.pdf", "10.1000/x", "C", "CCO", "64-17-5",
                      "2026-01-01", "https://example.org/x")


def _string_for(schema: dict[str, Any], valid: Any) -> str:
    if schema.get("format") in _FORMATS:
        return _FORMATS[schema["format"]]
    low, high = schema.get("minLength", 0), schema.get("maxLength", 10 ** 6)
    for base in _CANDIDATE_STRINGS:
        text = (base * max(1, -(-low // len(base))))[:max(low, 1)] if low else base
        if len(text) <= high and valid(text):
            return text
    raise ValueError(f"no sample string for {schema}")


def minimal_instance(schema: dict[str, Any]) -> Any:
    """A minimal valid instance of a tool's input schema (required properties only).

    Integers sit at their minimum, strings respect ``minLength``, ``pattern`` (tried against a few
    candidates), ``format`` and ``enum``, ``const`` is used as is, arrays get ``minItems`` items,
    ``if``/``then`` is honoured for the values chosen (the first ``enum`` value of a selector), and
    ``oneOf``/``anyOf`` take the first branch that yields a valid instance.

    :raises ValueError: if the schema is too complex for it (the result is checked against the schema)
    """
    from jsonschema import Draft202012Validator, ValidationError
    try:
        instance = _gen(schema)
        Draft202012Validator(schema).validate(instance)
    except ValidationError as e:
        raise ValueError(str(e.message)) from e
    return instance


def _merge(schema: dict[str, Any]) -> dict[str, Any]:
    """Flatten ``allOf`` into one schema (properties and required are united)."""
    merged = dict(schema)
    for part in schema.get("allOf", []):
        part = {k: v for k, v in _merge(part).items() if k != "allOf"}
        for key, value in part.items():
            if key == "properties":
                props = dict(merged.get("properties", {}))
                for name, spec in value.items():  # combine a property's specs, `{minItems: 1}` keeps `type: array`
                    old = props.get(name)
                    props[name] = {**old, **spec} if isinstance(old, dict) and isinstance(spec, dict) else spec
                merged["properties"] = props
            elif key == "required":
                merged["required"] = [*merged.get("required", []), *value]
            elif key in ("if", "then", "else"):
                continue  # conditions stay in `allOf`, where _conditions finds them
            elif key not in merged:
                merged[key] = value
    return merged


def _gen(schema: dict[str, Any]) -> Any:
    from jsonschema import Draft202012Validator
    schema = _merge(schema)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    for key in ("oneOf", "anyOf"):
        if key in schema:
            base = {k: v for k, v in schema.items() if k != key}
            # _merge lifted this oneOf/anyOf out of `allOf`; drop it there too, or every branch would merge it
            # in again and the recursion grows exponentially (it once filled the machine's memory)
            if "allOf" in base:
                base["allOf"] = [p for p in base["allOf"] if not (isinstance(p, dict) and key in p)]
            for branch in schema[key]:
                try:
                    candidate = _gen({**base, **branch} if "type" not in base else _merge({"allOf": [base, branch]}))
                    Draft202012Validator(schema).validate(candidate)
                    return candidate
                except Exception:  # noqa: BLE001 - try the next branch
                    continue
            raise ValueError(f"no branch of {key} is satisfiable")
    kind = schema.get("type")
    if isinstance(kind, list):
        kind = kind[0]
    if kind == "string":
        pattern = schema.get("pattern")
        return _string_for(schema, lambda t: pattern is None or re.search(pattern, t) is not None)
    if kind == "integer":
        if "minimum" in schema:
            return int(schema["minimum"])
        return int(schema["exclusiveMinimum"]) + 1 if "exclusiveMinimum" in schema else 0
    if kind == "number":
        if "exclusiveMinimum" in schema:
            return float(schema["exclusiveMinimum"]) + 1
        return float(schema.get("minimum", 0))
    if kind == "boolean":
        return False
    if kind == "null":
        return None
    if kind == "array":
        items = schema.get("items", {})
        return [_gen(items) for _ in range(schema.get("minItems", 0))]
    return _gen_object(schema)


def _conditions(schema: dict[str, Any]) -> list[dict[str, Any]]:
    """Every schema with an ``if`` in ``schema`` or its ``allOf`` parts (nested ``allOf`` included)."""
    found = [schema] if "if" in schema else []
    for part in schema.get("allOf", []):
        found.extend(_conditions(part))
    return found


def _gen_object(schema: dict[str, Any]) -> dict[str, Any]:
    """Required properties only; the enum selectors are tried in turn until the schema accepts the result.

    ``if``/``then`` (and ``else``) are honoured: a property their active branch requires is added.
    """
    from itertools import islice, product

    from jsonschema import Draft202012Validator
    props = schema.get("properties", {})
    required = list(schema.get("required", []))
    validator = Draft202012Validator(schema)
    conditions = _conditions(schema)

    def candidates(name: str) -> list[Any]:
        spec = props.get(name, {})
        return list(spec["enum"]) if "enum" in spec else [_gen(spec)]

    def branch_props(name: str) -> dict[str, Any]:
        merged = dict(props.get(name, {}))
        for cond in conditions:
            for branch in ("then", "else"):
                spec = _merge(cond.get(branch, {})).get("properties", {}).get(name, {})
                if isinstance(spec, dict):  # a boolean sub-schema (`true`) adds nothing
                    merged.update(spec)
        return merged

    last: Exception | None = None
    for combo in islice(product(*(candidates(n) for n in required)), 3000):
        out = dict(zip(required, combo))
        for _ in range(4):
            added = False
            for cond in conditions:
                active = cond.get("then" if Draft202012Validator(cond["if"]).is_valid(out) else "else", {})
                for name in _merge(active).get("required", []):
                    if name not in out:
                        out[name] = _gen(branch_props(name))
                        added = True
            if not added:
                break
        extra = schema.get("additionalProperties", True)
        while len(out) < schema.get("minProperties", 0) and extra is not False:
            out[f"x{len(out)}"] = _gen(extra) if isinstance(extra, dict) else "x"
        if validator.is_valid(out):
            return out
        last = next(iter(validator.iter_errors(out)))
    raise ValueError(f"no valid minimal instance found ({last})")
