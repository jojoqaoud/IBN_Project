
import logging
import pytest

from topology.network_graph import NetworkGraph
from compiler.block_compiler import BlockCompiler


class FakeParser:

    def OFPMatch(self, **kwargs):
        return kwargs

    def OFPActionOutput(self, port):
        return {"output": port}

    def OFPInstructionActions(self, instruction_type, actions):
        return {"instruction": instruction_type, "actions": actions}

    def OFPFlowMod(self, **kwargs):
        return kwargs


class FakeOfproto:
    OFPIT_APPLY_ACTIONS = 4
    OFPFC_ADD = 0
    OFPFC_DELETE = 3
    OFPP_ANY = 0xFFFFFFFF
    OFPG_ANY = 0xFFFFFFFF


class FakeDatapath:

    def __init__(self, dpid):
        self.id = dpid
        self.ofproto_parser = FakeParser()
        self.ofproto = FakeOfproto()
        self.sent_messages = []

    def send_msg(self, message):
        self.sent_messages.append(message)


class FakeController:

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.hosts = {
            "00:00:00:00:00:01": {
                "mac": "00:00:00:00:00:01",
                "ipv4": ["10.0.0.1"],
                "switch": 1,
                "port": 1
            },
            "00:00:00:00:00:02": {
                "mac": "00:00:00:00:00:02",
                "ipv4": ["10.0.0.2"],
                "switch": 2,
                "port": 1
            }
        }

        self.switches = {
            1: FakeDatapath(1),
            2: FakeDatapath(2)
        }

        self.network_graph = NetworkGraph()
        self.network_graph.add_link(1, 2, 2, 2)

        from compiler.flow_manager import FlowManager
        self.flow_manager = FlowManager(self)


def test_block_installs_two_directional_rules():

    controller = FakeController()

    compiler = BlockCompiler(
        controller,
        aliases={
            "h1": "10.0.0.1",
            "h2": "10.0.0.2"
        }
    )

    report = compiler.execute({
        "id": 101,
        "type": "block",
        "src": "h1",
        "dst": "h2"
    })

    assert report["execution_status"] == "SENT"
    assert len(report["applied_rules"]) == 2

    assert report["applied_rules"][0]["switch_id"] == 1
    assert report["applied_rules"][1]["switch_id"] == 2

    assert report["applied_rules"][0]["match"]["ipv4_src"] == "10.0.0.1"
    assert report["applied_rules"][1]["match"]["ipv4_src"] == "10.0.0.2"


def test_block_rules_are_tracked():

    controller = FakeController()

    compiler = BlockCompiler(
        controller,
        aliases={"h1": "10.0.0.1", "h2": "10.0.0.2"}
    )

    compiler.execute({
        "id": 102,
        "type": "block",
        "src": "h1",
        "dst": "h2"
    })

    rules = controller.flow_manager.get_intent_rules("102")

    assert len(rules) == 2


def test_block_rejects_wrong_intent_type():

    controller = FakeController()
    compiler = BlockCompiler(controller)

    with pytest.raises(ValueError):
        compiler.execute({
            "id": 103,
            "type": "allow",
            "src": "h1",
            "dst": "h2"
        })
