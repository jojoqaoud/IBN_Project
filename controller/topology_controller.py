from ryu.app.wsgi import WSGIApplication
from ryu.base import app_manager
from ryu.lib import hub
from ryu.controller import ofp_event
from ryu.controller.handler import (
    CONFIG_DISPATCHER,
    MAIN_DISPATCHER,
    set_ev_cls,
)
from ryu.ofproto import ofproto_v1_3
from ryu.topology import event
from ryu.topology.api import get_switch, get_link
from ryu.lib.packet import packet, ethernet, ether_types, ipv4, arp

from topology.network_graph import NetworkGraph
from compiler.rest_api import IntentRestController
from compiler.block_compiler import BlockCompiler
from compiler.allow_compiler import AllowCompiler
from compiler.flow_manager import FlowManager
from compiler.isolate_compiler import IsolateCompiler
from compiler.route_compiler import RouteCompiler
from compiler.bandwidth_compiler import BandwidthCompiler

class TopologyController(app_manager.RyuApp):
    _CONTEXTS = {
        "wsgi": WSGIApplication,
    }
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(TopologyController, self).__init__(*args, **kwargs)

        wsgi = kwargs["wsgi"]
        wsgi.register(
            IntentRestController,
            {"topology_api_app": self},
        )

        self.switches = {}
        self.links = []
        self.hosts = {}
        self.network_graph = NetworkGraph()
        self.flow_manager = FlowManager(self)
        aliases = {
            "h1": {
                "mac": "00:00:00:00:00:01",
                "ip": "10.0.0.1",
            },
            "h2": {
                "mac": "00:00:00:00:00:02",
                "ip": "10.0.0.2",
            },
        }

        self.block_compiler = BlockCompiler(self, aliases=aliases)
        self.allow_compiler = AllowCompiler(self, aliases=aliases)
        self.isolate_compiler = IsolateCompiler(self, aliases=aliases)
        self.route_compiler = RouteCompiler(self, aliases=aliases)
        self.bandwidth_compiler = BandwidthCompiler(self, aliases=aliases)
        # MAC learning table: switch_id -> {mac_address: port_number}
        self.mac_to_port = {}

        self.logger.info("Custom Topology Controller Started!")
        self.monitor_thread = hub.spawn(self._monitor_topology)

    # --------------------------------
    # INTENT EXECUTION
    # --------------------------------

    def execute_block(self, intent):
        return self.block_compiler.execute(intent)
    def execute_allow(self, intent):
        return self.allow_compiler.execute(intent)
    def execute_isolate(self, intent):
        return self.isolate_compiler.execute(intent)
    def execute_route(self, intent):
        return self.route_compiler.execute(intent)
    def execute_bandwidth(self, intent):
        return self.bandwidth_compiler.execute(intent)
    # --------------------------------
    # FLOW INSTALLATION
    # --------------------------------

    def add_flow(self, datapath, priority, match, actions):
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto

        instructions = [
            parser.OFPInstructionActions(
                ofproto.OFPIT_APPLY_ACTIONS,
                actions,
            )
        ]

        flow_mod = parser.OFPFlowMod(
            datapath=datapath,
            priority=priority,
            match=match,
            instructions=instructions,
        )

        datapath.send_msg(flow_mod)

    # --------------------------------
    # SWITCH CONNECTION
    # --------------------------------

    @set_ev_cls(
        ofp_event.EventOFPSwitchFeatures,
        CONFIG_DISPATCHER,
    )
    def switch_features_handler(self, ev):
        datapath = ev.msg.datapath
        dpid = datapath.id

        self.switches[dpid] = datapath
        self.network_graph.add_switch(dpid)

        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto

        # Send table-miss packets to the controller.
        match = parser.OFPMatch()
        actions = [
            parser.OFPActionOutput(
                ofproto.OFPP_CONTROLLER,
                ofproto.OFPCML_NO_BUFFER,
            )
        ]

        self.add_flow(datapath, 0, match, actions)
        self.logger.info("Switch connected: %s", dpid)

    @set_ev_cls(event.EventSwitchEnter)
    def switch_enter_handler(self, ev):
        switch = ev.switch
        dpid = switch.dp.id

        self.switches[dpid] = switch.dp
        self.network_graph.add_switch(dpid)
        self.logger.info("Topology: Switch %s discovered", dpid)

    @set_ev_cls(event.EventSwitchLeave)
    def switch_leave_handler(self, ev):
        dpid = ev.switch.dp.id

        self.switches.pop(dpid, None)
        self.network_graph.remove_switch(dpid)
        self.mac_to_port.pop(dpid, None)

        # Remove hosts attached to the disconnected switch.
        stale_hosts = [
            mac for mac, host in self.hosts.items()
            if host.get("switch") == dpid
        ]
        for mac in stale_hosts:
            self.hosts.pop(mac, None)

        self.logger.info("Topology: Switch %s disconnected", dpid)

    # --------------------------------
    # LINK DISCOVERY
    # --------------------------------

    @set_ev_cls(event.EventLinkAdd)
    def link_add_handler(self, ev):
        src = ev.link.src
        dst = ev.link.dst

        link = (
            src.dpid,
            src.port_no,
            dst.dpid,
            dst.port_no,
        )

        if link not in self.links:
            self.links.append(link)

        self.logger.info(
            "Link discovered: S%s:%s <--> S%s:%s",
            src.dpid,
            src.port_no,
            dst.dpid,
            dst.port_no,
        )

        self.network_graph.add_link(
            src.dpid,
            src.port_no,
            dst.dpid,
            dst.port_no,
        )

    @set_ev_cls(event.EventLinkDelete)
    def link_delete_handler(self, ev):
        src = ev.link.src
        dst = ev.link.dst

        link = (
            src.dpid,
            src.port_no,
            dst.dpid,
            dst.port_no,
        )

        self.logger.info(
            "Link deletion event received: %s. "
            "Waiting for topology monitor confirmation.",
            link,
        )

        # Do not remove the graph link immediately.
        # The periodic monitor will confirm the current topology.

    # --------------------------------
    # HOST DISCOVERY
    # --------------------------------

    @set_ev_cls(event.EventHostAdd)
    def host_add_handler(self, ev):
        host = ev.host
        if host.port is None:
            return

        mac = host.mac
        existing = self.hosts.get(mac, {})
        known_ips = existing.get("ipv4", [])

        if isinstance(known_ips, str):
            known_ips = [known_ips]
        else:
            known_ips = list(known_ips or [])

        discovered_ips = getattr(host, "ipv4", []) or []
        if isinstance(discovered_ips, str):
            discovered_ips = [discovered_ips]

        for ip_address in discovered_ips:
            if ip_address and ip_address != "0.0.0.0" and ip_address not in known_ips:
                known_ips.append(ip_address)

        self.hosts[mac] = {
            "mac": mac,
            "ipv4": known_ips,
            "switch": host.port.dpid,
            "port": host.port.port_no,
        }

        self.logger.info(
            "Host discovered: MAC=%s IPs=%s connected to S%s port %s",
            mac,
            known_ips,
            host.port.dpid,
            host.port.port_no,
        )

    # --------------------------------
    # PACKET FORWARDING / MAC LEARNING
    # --------------------------------

    @set_ev_cls(
        ofp_event.EventOFPPacketIn,
        MAIN_DISPATCHER,
    )
    def packet_in_handler(self, ev):
        msg = ev.msg
        datapath = msg.datapath

        dpid = datapath.id
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        in_port = msg.match["in_port"]

        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocol(ethernet.ethernet)

        if eth is None:
            return

        # Ignore LLDP packets used for switch-link discovery.
        if eth.ethertype == ether_types.ETH_TYPE_LLDP:
            return

        src = eth.src
        dst = eth.dst

        # Learn source MAC address on this switch.
        self.mac_to_port.setdefault(dpid, {})
        self.mac_to_port[dpid][src] = in_port

        # A port appearing in the graph is a switch-to-switch port.
        switch_links = self.network_graph.graph.get(dpid, {})
        is_switch_port = any(
            link_data.get("port") == in_port
            for link_data in switch_links.values()
        )

        # Learn/update hosts only on host-facing ports.
        if not is_switch_port:
            ipv4_pkt = pkt.get_protocol(ipv4.ipv4)
            arp_pkt = pkt.get_protocol(arp.arp)
            source_ip = None

            if ipv4_pkt and ipv4_pkt.src != "0.0.0.0":
                source_ip = ipv4_pkt.src
            elif arp_pkt and arp_pkt.src_ip != "0.0.0.0":
                source_ip = arp_pkt.src_ip

            # Keep previously learned addresses when this packet has no IP.
            previous_host = self.hosts.get(src, {})
            known_ips = previous_host.get("ipv4", [])
            if isinstance(known_ips, str):
                known_ips = [known_ips]
            else:
                known_ips = list(known_ips or [])

            if source_ip and source_ip not in known_ips:
                known_ips.append(source_ip)

            self.hosts[src] = {
                "mac": src,
                "ipv4": known_ips,
                "switch": dpid,
                "port": in_port,
            }

            self.logger.info(
                "Host learned: MAC=%s IPs=%s Switch=%s Port=%s",
                src,
                known_ips,
                dpid,
                in_port,
            )

        # Find the output port for the destination MAC.
        out_port = self.mac_to_port[dpid].get(dst)

        if out_port is None:
            # Unknown destination: flood to the other ports.
            out_port = ofproto.OFPP_FLOOD
        elif out_port != in_port:
            # Known destination: install a forwarding rule.
            match = parser.OFPMatch(
                in_port=in_port,
                eth_dst=dst,
            )
            actions = [parser.OFPActionOutput(out_port)]

            self.add_flow(
                datapath,
                1,
                match,
                actions,
            )

        # Forward the packet that triggered this PacketIn.
        actions = [parser.OFPActionOutput(out_port)]
        data = (
            msg.data
            if msg.buffer_id == ofproto.OFP_NO_BUFFER
            else None
        )

        out = parser.OFPPacketOut(
            datapath=datapath,
            buffer_id=msg.buffer_id,
            in_port=in_port,
            actions=actions,
            data=data,
        )
        datapath.send_msg(out)

    # --------------------------------
    # CONTINUOUS TOPOLOGY MONITORING
    # --------------------------------

    def _monitor_topology(self):
        while True:
            hub.sleep(5)

            try:
                switches = get_switch(self, None)
                links = get_link(self, None)

                new_graph = NetworkGraph()

                for switch in switches:
                    new_graph.add_switch(switch.dp.id)

                for link in links:
                    src = link.src
                    dst = link.dst

                    new_graph.add_link(
                        src.dpid,
                        src.port_no,
                        dst.dpid,
                        dst.port_no,
                    )

                if links:
                    # Accept a topology snapshot containing links.
                    self.network_graph.graph = new_graph.graph
                    self.links = [
                        (
                            link.src.dpid,
                            link.src.port_no,
                            link.dst.dpid,
                            link.dst.port_no,
                        )
                        for link in links
                    ]

                elif not any(self.network_graph.graph.values()):
                    # No previous links exist yet.
                    self.network_graph.graph = new_graph.graph
                    self.links = []

                else:
                    # Preserve the last known connected topology.
                    self.logger.warning(
                        "Empty link snapshot received. "
                        "Keeping the last known topology."
                    )

                self.logger.info(
                    "CURRENT TOPOLOGY: %s",
                    self.network_graph.to_dict(),
                )

            except Exception as error:
                self.logger.exception(
                    "Topology monitoring error: %s",
                    error,
                )
