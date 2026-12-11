# Member 1 – Intent Translator and Ryu Integration

## Project Overview
Member 1 is responsible for translating natural-language network commands into structured JSON intents, validating them using the NetworkIntent schema, and sending them to the Ryu REST endpoint.

## Supported Intent Types
- block
- allow
- isolate
- route_via
- limit_bandwidth

## JSON Fields
- id
- type
- src
- dst
- target
- via
- mbps
- explicit

See `schema.json` for the complete JSON Schema and validation conditions.

## Main Files
- `translator.py`: Natural-language translation using Groq and sending intents to Ryu.
- `intent_schema.py`: Pydantic validation model.
- `schema.json`: Final JSON Schema.
- `intent_ryu_app.py`: Ryu REST integration endpoint.
- `test_intents.py`: 50 natural-language intent tests.
- `final_test.py`: Integration test for translation, validation, and Ryu communication.

## Test Results
- Schema validation: All 5 intent types


# Intent Validator & Safety (Member 2)

Gatekeeper between the LLM Translator and the Compiler. Only intents that pass reach the Compiler.

## Run
```bash
pip install jsonschema networkx flask pytest matplotlib
pytest -v              # unit tests
python evaluate.py     # experiment: 5 runs -> results.json, results.md, results.png
python api.py          # REST API on port 5001
```

## Files
- `schema.json` – intent JSON Schema (agree on it with Member 1)
- `topology.json`, `groups.json` – 10 switches, 10 hosts, groups (replace with the real core topology)
- `adapter.py` – accepts Member 1's Translator format (`intent_type`, `source`, `destination`, ...) and converts it
- `validator.py` – schema check, entity check, orchestration, `classify()`
- `conflicts.py` – duplicate, block/allow, bandwidth, route_via, isolate conflicts
- `safety.py` – partition check (NetworkX), server protection, bandwidth <= link capacity
- `api.py` – `POST /validate`, `POST /intents`, `GET /intents`, `DELETE /intents/<id>`
- `testset.py`, `tests/test_validator.py`, `evaluate.py` – tests and experiment

## Output
```json
{"valid": false, "errors": [], "conflicts": [], "warnings": []}
```
Error prefixes: `SCHEMA`, `UNKNOWN_ENTITY`, `INVALID`, `UNSAFE`.
