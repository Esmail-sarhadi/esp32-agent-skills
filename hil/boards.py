"""Board profiles: load, validate, and keep boards out of the code.

A profile is one JSON document satisfying `schemas/board-profile.schema.json`
plus the cross-field rules a schema cannot express:

- a pin appears at most once in `gpio_mapping`;
- a pin is either mapped for a function or reserved, never both;
- reserved pins are never also declared as ADC pins.

Files are named after the profile id (`boards/<id>.json`), so the pair can
never drift apart. Adding a board means adding a file here; no module in
`hil/` changes, which is exactly what `load_all` in the tests proves.

Usage:
    python -m hil.boards boards   # validate every profile in a directory
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Optional

from hil import schema as hschema

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(ROOT, "schemas", "board-profile.schema.json")
DEFAULT_DIR = os.path.join(ROOT, "boards")


class BoardProfileError(ValueError):
    pass


def _semantic_errors(profile: Dict[str, Any]) -> List[str]:
    errors: List[str] = []

    pins = [entry.get("pin") for entry in profile.get("gpio_mapping", []) or []]
    seen = set()
    duplicates = set()
    for pin in pins:
        if pin in seen:
            duplicates.add(pin)
        seen.add(pin)
    if duplicates:
        errors.append("pin(s) %s are mapped more than once in gpio_mapping"
                      % sorted(duplicates))

    reserved = set(profile.get("reserved_pins", []) or [])
    both = sorted(seen & reserved)
    if both:
        errors.append("pin(s) %s are both mapped and reserved" % both)

    adc = set((profile.get("adc") or {}).get("pins", []) or [])
    adc_reserved = sorted(adc & reserved)
    if adc_reserved:
        errors.append("ADC pin(s) %s are reserved" % adc_reserved)
    return errors


def validate_profile(profile: Dict[str, Any], *, schema: Optional[Dict[str, Any]] = None,
                     expected_id: Optional[str] = None) -> Dict[str, Any]:
    schema = schema or hschema.load_and_check(SCHEMA_PATH)
    errors = hschema.validate(profile, schema)
    if not errors and expected_id is not None and profile.get("id") != expected_id:
        errors = ["id %r does not match the file name %r"
                  % (profile.get("id"), expected_id)]
    if not errors:
        errors = _semantic_errors(profile)
    if errors:
        raise BoardProfileError("; ".join(errors))
    return profile


def load_profile(path: str, *, schema: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    stem = os.path.splitext(os.path.basename(path))[0]
    with open(path, "r", encoding="utf-8") as handle:
        profile = json.load(handle)
    return validate_profile(profile, schema=schema, expected_id=stem)


def load_all(directory: str = DEFAULT_DIR,
             *, schema: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    schema = schema or hschema.load_and_check(SCHEMA_PATH)
    if not os.path.isdir(directory):
        raise BoardProfileError("board profile directory %r does not exist" % directory)
    profiles = []
    for name in sorted(os.listdir(directory)):
        if name.endswith(".json"):
            profiles.append(load_profile(os.path.join(directory, name), schema=schema))
    if not profiles:
        raise BoardProfileError("no board profiles found in %r" % directory)
    return profiles


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    directory = argv[0] if argv else DEFAULT_DIR
    try:
        profiles = load_all(directory)
    except (BoardProfileError, json.JSONDecodeError, OSError) as error:
        print("invalid board profiles: %s" % error, file=sys.stderr)
        return 1
    print("all board profiles valid (%d): %s"
          % (len(profiles), ", ".join(profile["id"] for profile in profiles)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
