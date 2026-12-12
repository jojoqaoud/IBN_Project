
import json

from webob import Response
from ryu.app.wsgi import ControllerBase, route
from compiler.intent_adapter import validate_intent


class IntentRestController(ControllerBase):

    def __init__(self, req, link, data, **config):
        super(IntentRestController, self).__init__(
            req, link, data, **config
        )
        self.topology_controller = data["topology_api_app"]

    @route("intent_api", "/intent", methods=["POST"])
    def submit_intent(self, req, **kwargs):
        try:
            intent = req.json
            validate_intent(intent)

            intent_type = intent["type"]

            if intent_type == "block":
                report = self.topology_controller.execute_block(intent)

            elif intent_type == "allow":
                report = self.topology_controller.execute_allow(intent)

            elif intent_type == "route_via":
                report = self.topology_controller.execute_route(intent)

            elif intent_type == "limit_bandwidth":
                report = self.topology_controller.execute_bandwidth(intent)

            elif intent_type == "isolate":
                report = self.topology_controller.execute_isolate(intent)

            else:
                return self.respond({
                    "execution_status": "FAILED",
                    "error": (
                        f"Intent type '{intent_type}' "
                        "is not supported yet"
                    )
                }, 400)

            self.topology_controller.track_intent_execution(report)
            return self.respond(report, 200)

        except ValueError as error:
            return self.respond({
                "execution_status": "FAILED",
                "error": str(error)
            }, 400)

        except Exception as error:
            self.topology_controller.logger.exception(
                "Intent execution failed"
            )
            return self.respond({
                "execution_status": "ERROR",
                "error": str(error)
            }, 500)

    @route("intent_api", "/intent/{intent_id}", methods=["GET"])
    def get_intent_status(self, req, **kwargs):
        try:
            intent_id = str(int(kwargs["intent_id"]))
            report = self.topology_controller.get_intent_status(intent_id)
            if report is None:
                return self.respond({
                    "intent_id": intent_id,
                    "execution_status": "NOT_FOUND",
                    "error": f"No execution report found for intent {intent_id}",
                }, 404)
            return self.respond(report, 200)
        except Exception as error:
            self.topology_controller.logger.exception(
                "Intent status lookup failed"
            )
            return self.respond({
                "execution_status": "ERROR",
                "error": str(error),
            }, 500)

    @route("intent_api", "/intent/{intent_id}", methods=["DELETE"])
    def rollback_intent(self, req, **kwargs):
        try:
            intent_id = str(int(kwargs["intent_id"]))

            flow_manager = self.topology_controller.flow_manager
            meters = flow_manager.get_intent_meters(intent_id)
            removed = flow_manager.remove_intent_flows(intent_id)

            if not removed and not meters:
                return self.respond({
                    "intent_id": intent_id,
                    "success": False,
                    "status": "NOT_FOUND",
                    "execution_status": "NOT_FOUND",
                    "error": "No tracked flows or meters found for this intent"
                }, 404)

            affected_switches = sorted(
                {int(r["switch_id"]) for r in removed}
                | {int(m["switch_id"]) for m in meters}
            )
            for sw_id in affected_switches:
                datapath = self.topology_controller.switches.get(sw_id)
                if datapath is not None:
                    req_msg = datapath.ofproto_parser.OFPBarrierRequest(datapath)
                    datapath.send_msg(req_msg)

            flow_manager.clear_intent_tracking(intent_id)
            self.topology_controller.intent_reports.pop(intent_id, None)
            self.topology_controller.intent_barrier_xids.pop(intent_id, None)

            return self.respond({
                "intent_id": intent_id,
                "success": True,
                "status": "DELETED",
                "execution_status": "DELETED",
                "restored_switches": [f"s{sw_id}" for sw_id in affected_switches],
                "removed_rules": removed,
                "removed_rule_count": len(removed),
                "removed_meter_count": len(meters),
                "reason": (
                    f"Removed {len(removed)} flow rule(s) and "
                    f"{len(meters)} meter(s) for intent {intent_id}"
                ),
            }, 200)

        except Exception as error:
            self.topology_controller.logger.exception(
                "Rollback failed"
            )
            return self.respond({
                "execution_status": "ERROR",
                "error": str(error)
            }, 500)

    @route("intent_api", "/hosts", methods=["GET"])
    def get_hosts(self, req, **kwargs):
        return self.respond(
            self.topology_controller.hosts,
            200
        )

    def respond(self, data, status):
        return Response(
            status=status,
            content_type="application/json",
            body=json.dumps(data).encode("utf-8")
        )
