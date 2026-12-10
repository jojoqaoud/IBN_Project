# Network Compiler and Flow Rules

## Requirements
- Python 3.10
- Ryu 4.34
- Mininet
- Open vSwitch
- OpenFlow 1.3

## Install Python dependencies

Create a virtual environment:

    python3 -m venv ryu-env
    source ryu-env/bin/activate

Install dependencies:

    pip install -r requirements-compiler.txt

## Start the Ryu Controller

From the project root:

    ryu-manager --ofp-tcp-listen-port 6653 --wsapi-port 8080 --observe-links controller/topology_controller.py

## Start Mininet

    sudo mn --topo linear,2 --mac --switch ovs,protocols=OpenFlow13 --controller remote,ip=127.0.0.1,port=6653

## REST API

Base URL: http://127.0.0.1:8080

Endpoints:
- GET /hosts
- POST /intent
- DELETE /intent/{id}

## Supported Intent Types

- block
- allow
- isolate
- route_via
- limit_bandwidth

## Run tests

    python -m pytest -v tests/

## Check Python syntax

    python -m compileall -q compiler controller topology
