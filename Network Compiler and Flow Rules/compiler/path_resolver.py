
class PathResolver:

    def __init__(self, network_graph, host_resolver):
        self.network_graph = network_graph
        self.host_resolver = host_resolver

    def resolve_path(self, source, destination, required_switch=None):

        src_host = self.host_resolver.resolve(source)
        dst_host = self.host_resolver.resolve(destination)

        src_switch = src_host["switch"]
        dst_switch = dst_host["switch"]

        if src_switch is None or dst_switch is None:
            raise ValueError("Host switch information is missing")

        if required_switch is not None:
            required_switch = self._resolve_switch(required_switch)
            path = self._resolve_path_via(src_switch, dst_switch, required_switch)
        else:
            path = self.network_graph.shortest_path(
                src_switch,
                dst_switch
            )

        if path is None:
            raise ValueError("No network path exists between hosts")

        hops = []

        for index, switch_id in enumerate(path):

            if index < len(path) - 1:
                next_switch = path[index + 1]
                output_port = self.network_graph.get_port(
                    switch_id,
                    next_switch
                )
            else:
                output_port = dst_host["port"]

            hops.append({
                "switch_id": switch_id,
                "output_port": output_port
            })

        return {
            "src": source,
            "dst": destination,
            "source_host": src_host,
            "destination_host": dst_host,
            "path": path,
            "hops": hops
        }

    def _resolve_switch(self, identifier):

        if isinstance(identifier, int):
            return identifier

        value = str(identifier).strip().lower()

        if value.startswith("s") and value[1:].isdigit():
            return int(value[1:])

        if value.isdigit():
            return int(value)

        raise ValueError(f"Invalid switch identifier: {identifier}")

    def _resolve_path_via(self, src_switch, dst_switch, required_switch):
        """Compute a loop-free shortest path from src_switch to dst_switch via required_switch."""
        direct = self.network_graph.shortest_path(src_switch, dst_switch)
        if direct is not None and required_switch in direct:
            return direct

        if required_switch == src_switch or required_switch == dst_switch:
            raise ValueError(
                f"Required switch {required_switch} "
                "is not included in the calculated path"
            )

        # Try src -> via (avoiding dst) then via -> dst (avoiding first_leg[:-1]).
        first_leg = self._shortest_path_excluding(src_switch, required_switch, {dst_switch})
        if first_leg is not None:
            second_leg = self._shortest_path_excluding(
                required_switch, dst_switch, set(first_leg[:-1])
            )
            if second_leg is not None:
                return first_leg + second_leg[1:]

        # Symmetric fallback: via -> dst (avoiding src) then src -> via (avoiding second_leg[1:]).
        second_leg = self._shortest_path_excluding(required_switch, dst_switch, {src_switch})
        if second_leg is not None:
            first_leg = self._shortest_path_excluding(
                src_switch, required_switch, set(second_leg[1:])
            )
            if first_leg is not None:
                return first_leg + second_leg[1:]

        raise ValueError(
            f"Required switch {required_switch} "
            "is not included in the calculated path"
        )

    def _shortest_path_excluding(self, source, destination, excluded):
        from collections import deque

        if source not in self.network_graph.graph or destination not in self.network_graph.graph:
            return None
        queue = deque([[source]])
        visited = {source} | set(excluded)
        while queue:
            path = queue.popleft()
            node = path[-1]
            if node == destination:
                return path
            for neighbor in self.network_graph.graph.get(node, {}):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(path + [neighbor])
        return None
