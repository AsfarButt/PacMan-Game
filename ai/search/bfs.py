"""Breadth-First Search (BFS) graph search algorithm.

Finds the path with the fewest steps on unweighted graphs.
Uses a plain Python list with an index pointer as a FIFO queue (O(1) pop).
Zero imports except same-folder common helper.
"""

from .common import SearchResult, calculate_path_cost, rebuild_path


def bfs(start, goal, neighbors):
    """Find a shortest-step path from start to goal.

    Parameters
    ----------
    start : hashable
        Initial node.
    goal : hashable
        Target node.
    neighbors : callable
        Function returning list of (next_node, step_cost) pairs.

    Returns
    -------
    SearchResult
        Contains found, path, cost, and expanded count.
    """
    queue = [start]
    head = 0
    visited = {start: None}
    expanded = 0

    while head < len(queue):
        curr = queue[head]
        head += 1
        expanded += 1

        if curr == goal:
            path = rebuild_path(visited, goal)
            # BFS ignores step costs during search; compute total cost along path
            cost = calculate_path_cost(path, neighbors)
            return SearchResult(found=True, path=path, cost=cost, expanded=expanded)

        for next_node, _ in neighbors(curr):
            if next_node not in visited:
                visited[next_node] = curr
                queue.append(next_node)

    return SearchResult(found=False, path=[], cost=None, expanded=expanded)
