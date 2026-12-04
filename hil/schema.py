"""Minimal JSON Schema validator for the HIL 2.0 contracts.

The repository is stdlib-only; jsonschema is not available and is not going
to be added for validation alone. This module implements the subset of
draft 2020-12 that the schemas in `schemas/` use:

    type, const, enum, required, properties, additionalProperties,
    pattern, minLength, maxLength, minimum, maximum,
    exclusiveMinimum, exclusiveMaximum, minItems, maxItems, uniqueItems,
    items, allOf, anyOf, oneOf, not, and local $ref (#/$defs/...).

Annotation keywords ($schema, $id, $title, description, default, examples,
deprecated, format) are accepted and ignored, per the specification's
"annotations do not affect validation" rule. Unknown keywords raise
ValueError during check_schema() so a schema can never silently lose a
constraint.

Usage:

    errors = validate(instance, schema)
    check_schema(schema)          # structural walk, raises ValueError
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

_ANNOTATIONS = {
    "$schema", "$id", "$comment", "$defs", "$ref", "title", "description",
    "default", "examples", "deprecated", "format",
}
_KEYWORDS = _ANNOTATIONS | {
    "type", "const", "enum", "required", "properties",
    "additionalProperties", "pattern", "minLength", "maxLength", "minimum",
    "maximum", "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems",
    "uniqueItems", "items", "allOf", "anyOf", "oneOf", "not",
}
_TYPE_NAMES = {"object", "array", "string", "integer", "number", "boolean", "null"}
_DEPTH_LIMIT = 64


def load_schema(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _is_type(value: Any, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "null":
        return value is None
    raise ValueError("unknown type %r" % (name,))


def _describe(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _json_equal(left: Any, right: Any) -> bool:
    # JSON Schema distinguishes true from 1; Python does not.
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    return left == right


def _as_path(path: str, part: Any) -> str:
    token = str(part).replace("~", "~0").replace("/", "~1")
    return path + "/" + token


def _resolve_ref(root: Dict[str, Any], ref: str) -> Any:
    if not ref.startswith("#/"):
        raise ValueError("unsupported $ref %r: only local #/ refs are supported" % (ref,))
    node: Any = root
    for raw in ref[2:].split("/"):
        part = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            raise ValueError("unresolvable $ref %r" % (ref,))
        node = node[part]
    return node


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def validate(instance: Any, schema: Any) -> List[str]:
    """Return a list of human-readable errors; an empty list means valid."""
    errors: List[str] = []
    _validate(instance, schema, schema, "", errors, 0)
    return errors


def _validate(value: Any, schema: Any, root: Any, path: str,
              errors: List[str], depth: int) -> None:
    if depth > _DEPTH_LIMIT:
        raise ValueError("schema recursion limit exceeded (possible $ref cycle)")
    if schema is True:
        return
    if schema is False:
        errors.append("%s: schema is false" % (path or "/"))
        return
    if not isinstance(schema, dict):
        raise ValueError("schema at %s is not an object" % (path or "/",))

    if "$ref" in schema:
        _validate(value, _resolve_ref(root, schema["$ref"]), root, path, errors, depth + 1)

    expected = schema.get("type")
    if expected is not None:
        names = [expected] if isinstance(expected, str) else list(expected)
        if not any(_is_type(value, name) for name in names):
            errors.append("%s: expected %s, got %s"
                          % (path or "/", " or ".join(names), _describe(value)))
            return

    if "const" in schema and not _json_equal(value, schema["const"]):
        errors.append("%s: expected const %r" % (path or "/", schema["const"]))

    if "enum" in schema:
        if not any(_json_equal(value, option) for option in schema["enum"]):
            errors.append("%s: %r is not one of %r" % (path or "/", value, schema["enum"]))

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append("%s: %r < minimum %r" % (path or "/", value, schema["minimum"]))
        if "maximum" in schema and value > schema["maximum"]:
            errors.append("%s: %r > maximum %r" % (path or "/", value, schema["maximum"]))
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append("%s: %r <= exclusiveMinimum %r"
                          % (path or "/", value, schema["exclusiveMinimum"]))
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append("%s: %r >= exclusiveMaximum %r"
                          % (path or "/", value, schema["exclusiveMaximum"]))

    if isinstance(value, str):
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append("%s: %r does not match %r" % (path or "/", value, schema["pattern"]))
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append("%s: string shorter than %d" % (path or "/", schema["minLength"]))
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append("%s: string longer than %d" % (path or "/", schema["maxLength"]))

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append("%s: fewer than %d items" % (path or "/", schema["minItems"]))
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append("%s: more than %d items" % (path or "/", schema["maxItems"]))
        if "uniqueItems" in schema and schema["uniqueItems"]:
            seen = set()
            for item in value:
                key = _canonical(item)
                if key in seen:
                    errors.append("%s: duplicate item %s" % (path or "/", key))
                    break
                seen.add(key)
        if "items" in schema:
            items = schema["items"]
            if isinstance(items, list):
                for index, (item, item_schema) in enumerate(zip(value, items)):
                    _validate(item, item_schema, root, _as_path(path, index), errors, depth + 1)
            else:
                for index, item in enumerate(value):
                    _validate(item, items, root, _as_path(path, index), errors, depth + 1)

    if isinstance(value, dict):
        required = schema.get("required", [])
        for name in required:
            if name not in value:
                errors.append("%s: missing required property %r" % (path or "/", name))
        properties = schema.get("properties", {})
        for name, item in value.items():
            if name in properties:
                _validate(item, properties[name], root, _as_path(path, name), errors, depth + 1)
            elif "additionalProperties" in schema:
                extra = schema["additionalProperties"]
                if extra is False:
                    errors.append("%s: unexpected property %r" % (path or "/", name))
                elif extra is not True:
                    _validate(item, extra, root, _as_path(path, name), errors, depth + 1)

    if "allOf" in schema:
        for sub in schema["allOf"]:
            _validate(value, sub, root, path, errors, depth + 1)
    if "anyOf" in schema:
        if not any(not validate_sub(value, sub, root) for sub in schema["anyOf"]):
            errors.append("%s: does not match anyOf" % (path or "/"))
    if "oneOf" in schema:
        matches = sum(1 for sub in schema["oneOf"] if not validate_sub(value, sub, root))
        if matches != 1:
            errors.append("%s: matches %d of oneOf (exactly 1 required)"
                          % (path or "/", matches))
    if "not" in schema:
        if not validate_sub(value, schema["not"], root):
            errors.append("%s: matches 'not' schema" % (path or "/"))


def validate_sub(value: Any, schema: Any, root: Any) -> List[str]:
    errors: List[str] = []
    _validate(value, schema, root, "", errors, 0)
    return errors


def check_schema(schema: Any, path: str = "") -> None:
    """Walk a schema document and raise ValueError on anything unsupported."""
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise ValueError("schema at %s is not an object" % (path or "/",))
    unknown = set(schema) - _KEYWORDS
    if unknown:
        raise ValueError("schema at %s has unsupported keywords: %s"
                         % (path or "/", ", ".join(sorted(unknown))))
    if "$ref" in schema and not isinstance(schema["$ref"], str):
        raise ValueError("$ref at %s is not a string" % (path or "/",))
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        for name in names:
            if name not in _TYPE_NAMES:
                raise ValueError("unknown type %r at %s" % (name, path or "/"))
    if "enum" in schema:
        if not isinstance(schema["enum"], list) or not schema["enum"]:
            raise ValueError("enum at %s must be a non-empty array" % (path or "/",))
    if "required" in schema:
        if not isinstance(schema["required"], list):
            raise ValueError("required at %s must be an array" % (path or "/",))
    if "pattern" in schema:
        re.compile(schema["pattern"])
    if "properties" in schema:
        for name, sub in schema["properties"].items():
            check_schema(sub, path + "/properties/" + name)
    if "additionalProperties" in schema and isinstance(schema["additionalProperties"], dict):
        check_schema(schema["additionalProperties"], path + "/additionalProperties")
    if "items" in schema:
        if isinstance(schema["items"], list):
            for index, sub in enumerate(schema["items"]):
                check_schema(sub, path + "/items/%d" % index)
        else:
            check_schema(schema["items"], path + "/items")
    for keyword in ("allOf", "anyOf", "oneOf"):
        if keyword in schema:
            for index, sub in enumerate(schema[keyword]):
                check_schema(sub, path + "/" + keyword + "/%d" % index)
    if "not" in schema:
        check_schema(schema["not"], path + "/not")
    if "$defs" in schema:
        for name, sub in schema["$defs"].items():
            check_schema(sub, path + "/$defs/" + name)


def load_and_check(path: str) -> Dict[str, Any]:
    schema = load_schema(path)
    check_schema(schema)
    return schema


if __name__ == "__main__":
    import sys

    failures = 0
    for argument in sys.argv[1:]:
        try:
            load_and_check(argument)
            print("ok   %s" % os.path.basename(argument))
        except ValueError as error:
            failures += 1
            print("FAIL %s: %s" % (os.path.basename(argument), error))
    sys.exit(1 if failures else 0)
