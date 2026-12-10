"""Network model used by the validator: hosts, switches, groups and a NetworkX graph."""
import json
from pathlib import Path

import networkx as nx

BASE = Path(__file__).parent


class Network:
    def __init__(self, topology_path=None, groups_path=None):
        with open(topology_path or BASE / "topology.json") as f:
            topo = json.load(f)
        with open(groups_path or BASE / "groups.json") as f:
            self.groups = json.load(f)

        self.capacity = topo["link_capacity_mbps"]
        self.host_switch = dict(topo["hosts"])
        self.hosts = set(self.host_switch)
        self.switches = set(topo["switches"])

        self.graph = nx.Graph()
        self.graph.add_nodes_from(self.switches)
        self.graph.add_edges_from(topo["links"])
        for host, sw in self.host_switch.items():
            self.graph.add_edge(host, sw)
        if not nx.is_connected(self.graph):
            raise ValueError("topology graph is not connected")

    def is_endpoint(self, name):
        """host, group or 'all'."""
        return name == "all" or name in self.groups or name in self.hosts

    def is_switch(self, name):
        return name in self.switches

    def resolve(self, name):
        """Name -> set of hosts. Switch names resolve to the hosts attached to them."""
        if name == "all":
            return set(self.hosts)
        if name in self.groups:
            return set(self.groups[name])
        if name in self.hosts:
            return {name}
        if name in self.switches:
            return {h for h, s in self.host_switch.items() if s == name}
        return set()
