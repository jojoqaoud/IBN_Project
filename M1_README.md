# Member 1 – Translator and Ryu Integration

## Project Overview
Member 1 translates natural-language network commands into structured JSON intents, validates them using the NetworkIntent schema, and sends them to the Ryu REST endpoint.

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

See schema.json for the complete JSON Schema and validation conditions.

## Main Files
- translator.py: Natural-language translation using Groq and sending intents to Ryu.
- intent_schema.py: Pydantic validation model.
- schema.json: Final JSON Schema.
- intent_ryu_app.py: Ryu REST integration endpoint.
- test_intents.py: 50 natural-language intent tests.
- final_test.py: Integration test for translation, validation, and Ryu communication.

## Test Results
- Schema validation: All 5 intent types passed.
- Translator tests: 50/50 passed (100%).
- Integration tests: 5/5 passed (100%).

## Setup
1. Install the required Python packages: requests, python-dotenv, and openai.
2. Set the GROQ_API_KEY environment variable or create a local .env file.
3. Start the Ryu application.
4. Run translator.py to translate and send a network intent.

## Ryu Endpoint
POST http://127.0.0.1:8080/intent

## Important Note
The current Ryu integration confirms that intents are received successfully. Actual OpenFlow rule installation and network enforcement require a separate implementation and test.
