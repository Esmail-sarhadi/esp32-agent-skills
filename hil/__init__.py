"""HIL 2.0 platform package.

This package is new in the Hardware-in-the-Loop evolution. It may import the
checkers in `tools/`; nothing in `tools/` imports this package, so every
existing entry point keeps working from a bare checkout.

Layout by phase:

- `hil/schema.py`   minimal JSON Schema validator (stdlib only)
- `hil/states.py`   job state machine contract
- later phases add: `controllers/`, `orchestrator/`, `safety/`,
  `evidence/`, `measurement/`, `serial/`, `api/`
"""
