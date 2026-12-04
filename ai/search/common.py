"""Common search data structures and path reconstruction helper.

Zero external imports.
"""


class SearchResult:
    """Outcome of a graph search algorithm.

    Attributes
    ----------
    found : bool
        True if a path from start to goal was found.
    path : list
        List of nodes from start to goal inclusive ([] if not found).
    cost : int | None
        Total sum of step costs along path (None if not found).
    expanded : int
        Number of nodes popped from the frontier and processed.
    """

    def __init__(self, found, path, cost, expanded):
        self.found = found
        self.path = path
        self.cost = cost
        self.expanded = expanded

    def __repr__(self):
        return (
            f"SearchResult(found={self.found}, "
            f"path_len={len(self.path)}, "
            f"cost={self.cost}, "
            f"expanded={self.expanded})"
        )


def rebuild_path(came_from, goal):
    """Walk back from goal to start using parent pointers."""
    path = []
    curr = goal
    while curr is not None:
        path.append(curr)
        curr = came_from.get(curr)
    path.reverse()
    return path


def calculate_path_cost(path, neighbors):
    """Compute total step cost along a reconstructed path.

    Parameters
    ----------
    path : list
        Sequence of nodes from start to goal.
    neighbors : callable
        Function returning list of (next_node, step_cost) pairs.

    Returns
    -------
    int
        Sum of edge costs between consecutive nodes.
    """
    cost = 0
    for i in range(len(path) - 1):
        u = path[i]
        v = path[i + 1]
        for nxt, step_cost in neighbors(u):
            if nxt == v:
                cost += step_cost
                break
    return cost


