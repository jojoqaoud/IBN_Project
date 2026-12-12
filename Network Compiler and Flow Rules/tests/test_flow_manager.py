import logging

from compiler.flow_manager import FlowManager


class FakeParser:

    def OFPMatch(self, **kwargs):
        return kwargs

    def OFPActionOutput(self, port):
        return {"output": port}

    def OFPInstructionActions(self, instruction_type, actions):
        return {
            "instruction": instruction_type,
            "actions": actions
        }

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
        self.switches = {
            1: FakeDatapath(1)
        }


def test_install_flow():
    controller = FakeController()
    manager = FlowManager(controller)

    record = manager.install_flow(
        controller.switches[1],
        "INTENT_1",
        100,
        {"eth_type": 0x0800},
        [{"type": "output", "port": 2}]
    )

    assert record["status"] == "SENT"
    assert record["switch_id"] == 1
    assert len(manager.get_intent_rules("INTENT_1")) == 1


def test_unique_cookies():
    controller = FakeController()
    manager = FlowManager(controller)

    first = manager._generate_cookie()
    second = manager._generate_cookie()

    assert first != second


def test_remove_intent_flows():
    controller = FakeController()
    manager = FlowManager(controller)

    manager.install_flow(
        controller.switches[1],
        "INTENT_2",
        100,
        {"eth_type": 0x0800},
        [{"type": "drop"}]
    )

    removed = manager.remove_intent_flows("INTENT_2")

    assert len(removed) == 1
    assert len(controller.switches[1].sent_messages) == 2


def test_unknown_intent_returns_empty():
    manager = FlowManager(FakeController())

    assert manager.remove_intent_flows("UNKNOWN") == []
