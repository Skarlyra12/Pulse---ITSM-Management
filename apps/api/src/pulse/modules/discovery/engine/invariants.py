"""Properties every directly-follows graph must satisfy (ADR-0018).

For a projected log with N events and C non-empty cases:

1. node occurrences sum to N;
2. edge occurrences sum to N - C (each case of k events has k - 1 adjacent pairs);
3. observed starts sum to C, and so do observed ends;
4. every edge references existing nodes;
5. every node and edge occurs at least once;
6. distinct-case counts never exceed occurrences, nor the number of cases;
7. for each node, incoming transitions plus starts equal its occurrences: every
   occurrence is either a case's first event or follows another event of its case;
8. for each node, outgoing transitions plus ends equal its occurrences.

The empty log (N = C = 0) gives the empty graph, which satisfies all of them.

The pipeline checks these before publishing, so a model that breaks one is never stored.
"""

from collections import Counter

from pulse.modules.discovery.engine.model import ProcessGraph


def violations(graph: ProcessGraph) -> list[str]:
    found: list[str] = []
    node_ids = {node.id for node in graph.nodes}
    if len(node_ids) != len(graph.nodes):
        found.append("node identities are not unique")
    if len({edge.id for edge in graph.edges}) != len(graph.edges):
        found.append("edge identities are not unique")

    if sum(node.occurrences for node in graph.nodes) != graph.events:
        found.append("node occurrences do not sum to the number of events")
    if sum(edge.occurrences for edge in graph.edges) != graph.events - graph.cases:
        found.append("edge occurrences do not sum to events minus cases")
    if sum(node.starts for node in graph.nodes) != graph.cases:
        found.append("observed starts do not sum to the number of cases")
    if sum(node.ends for node in graph.nodes) != graph.cases:
        found.append("observed ends do not sum to the number of cases")

    incoming: Counter[object] = Counter()
    outgoing: Counter[object] = Counter()
    for edge in graph.edges:
        if edge.source not in node_ids or edge.target not in node_ids:
            found.append(f"edge {edge.id} references a missing node")
        if edge.occurrences < 1 or not 1 <= edge.cases <= min(edge.occurrences, graph.cases):
            found.append(f"edge {edge.id} has invalid counts")
        incoming[edge.target] += edge.occurrences
        outgoing[edge.source] += edge.occurrences

    for node in graph.nodes:
        if node.occurrences < 1 or not 1 <= node.cases <= min(node.occurrences, graph.cases):
            found.append(f"node {node.id} has invalid counts")
        if not (0 <= node.starts <= node.cases and 0 <= node.ends <= node.cases):
            found.append(f"node {node.id} has more starts or ends than cases")
        if incoming[node.id] + node.starts != node.occurrences:
            found.append(
                f"node {node.id}: incoming transitions plus starts differ from occurrences"
            )
        if outgoing[node.id] + node.ends != node.occurrences:
            found.append(f"node {node.id}: outgoing transitions plus ends differ from occurrences")
    return found
