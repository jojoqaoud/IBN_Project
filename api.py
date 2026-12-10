"""REST API for the Compiler and the dashboard.

POST   /validate      check an intent without storing it
POST   /intents       validate and store (201 if accepted, 422 if rejected)
GET    /intents       list active intents
DELETE /intents/<id>  remove an active intent
"""
from flask import Flask, jsonify, request

from validator import Validator

app = Flask(__name__)
validator = Validator()


def _body():
    data = request.get_json(silent=True)
    if data is None:
        return None
    return data


@app.post("/validate")
def validate():
    data = _body()
    if data is None:
        return jsonify({"valid": False, "errors": ["SCHEMA: body is not valid JSON"], "conflicts": [], "warnings": []}), 400
    return jsonify(validator.validate(data))


@app.post("/intents")
def add_intent():
    data = _body()
    if data is None:
        return jsonify({"valid": False, "errors": ["SCHEMA: body is not valid JSON"], "conflicts": [], "warnings": []}), 400
    result = validator.apply(data)
    return jsonify(result), (201 if result["valid"] else 422)


@app.get("/intents")
def list_intents():
    return jsonify(validator.active)


@app.delete("/intents/<int:intent_id>")
def delete_intent(intent_id):
    if validator.remove(intent_id):
        return jsonify({"removed": intent_id})
    return jsonify({"error": "not found"}), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
