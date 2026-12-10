import heapq


class NetworkGraph:

    def __init__(self):
        self.graph = {}

    # Add a switch
    def add_switch(self, switch_id):

        if switch_id not in self.graph:
            self.graph[switch_id] = {}

    # Add a bidirectional link
    def add_link(self, src, src_port, dst, dst_port):

        self.add_switch(src)
        self.add_switch(dst)

        self.graph[src][dst] = {
            "port": src_port,
            "remote_port": dst_port,
            "weight": 1
        }

        self.graph[dst][src] = {
            "port": dst_port,
            "remote_port": src_port,
            "weight": 1
        }

    # Remove a link
    def remove_link(self, src, dst):

        if src in self.graph:
            self.graph[src].pop(dst, None)

        if dst in self.graph:
            self.graph[dst].pop(src, None)

    # Remove a switch
    def remove_switch(self, switch_id):

        self.graph.pop(switch_id, None)

        for neighbors in self.graph.values():
            neighbors.pop(switch_id, None)

    # Get output port between two switches
    def get_port(self, src, dst):

        if src in self.graph and dst in self.graph[src]:
            return self.graph[src][dst]["port"]

        return None

    # Dijkstra shortest path
    def shortest_path(self, source, destination):

        if source not in self.graph:
            return None

        if destination not in self.graph:
            return None

        distances = {
            switch: float("inf")
            for switch in self.graph
        }

        previous = {}

        distances[source] = 0

        queue = [(0, source)]

        while queue:

            distance, current = heapq.heappop(queue)

            if distance > distances[current]:
                continue

            if current == destination:
                break

            for neighbor, data in self.graph[current].items():

                new_distance = distance + data["weight"]

                if new_distance < distances[neighbor]:

                    distances[neighbor] = new_distance

                    previous[neighbor] = current

                    heapq.heappush(
                        queue,
                        (new_distance, neighbor)
                    )

        if distances[destination] == float("inf"):
            return None

        path = []
        current = destination

        while current != source:

            path.append(current)
            current = previous[current]

        path.append(source)

        path.reverse()

        return path

    # Display graph
    def to_dict(self):

        return self.graph
