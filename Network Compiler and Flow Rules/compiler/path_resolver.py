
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

        path = self.network_graph.shortest_path(
            src_switch,
            dst_switch
        )

        if path is None:
            raise ValueError("No network path exists between hosts")

        if required_switch is not None:
            required_switch = self._resolve_switch(required_switch)

            if required_switch not in path:
                raise ValueError(
                    f"Required switch {required_switch} "
                    "is not included in the calculated path"
                )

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
