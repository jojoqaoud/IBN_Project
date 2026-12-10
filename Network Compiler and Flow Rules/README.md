# Network Compiler and Flow Rules
**Member 3 – Intent-Based Networking Project**

## Contents
- compiler/: Five intent compilers, Flow Manager, REST API and resolvers.
- controller/: Ryu topology controller.
- topology/: Network graph.
- tests/: Unit tests.

## Supported Intents
1. Block
2. Allow
3. Isolate Host
4. Route Through Switch
5. Bandwidth Limit

## Requirements
- Python 3.10
- Ryu 4.34
- Mininet
- Open vSwitch
- OpenFlow 1.3

## Install Dependencies
From this folder:

    python3 -m venv ryu-env
    source ryu-env/bin/activate
    pip install -r requirements-compiler.txt

## Start Ryu Controller
From this folder:

    ryu-manager --ofp-tcp-listen-port 6653 --wsapi-port 8080 --observe-links controller/topology_controller.py

## Start Mininet
In another terminal:

    sudo mn --topo linear,2 --mac --switch ovs,protocols=OpenFlow13 --controller remote,ip=127.0.0.1,port=6653

## REST API
Base URL: http://127.0.0.1:8080

- GET /hosts
- POST /intent
- DELETE /intent/{id}

## Run Unit Tests

    python -m pytest -v tests/

## Check Python Syntax

    python -m compileall -q compiler controller topology
