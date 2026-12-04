"""Depth-First Search (DFS) graph search algorithm.

Explores as deep as possible along each branch before backtracking.
Uses an explicit LIFO stack (list with append/pop) to avoid recursion limits.
Pushes neighbors in reverse order so the first neighbor is explored first.
Zero imports except same-folder common helper.
"""

from .common import SearchResult, calculate_path_cost, rebuild_path


def dfs(start, goal, neighbors):
    """Find a path from start to goal using Depth-First Search.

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
    stack = [(start, None)]
    visited = set()
    came_from = {}
    expanded = 0

    while stack:
        curr, parent = stack.pop()
        if curr in visited:
            continue
        visited.add(curr)
        came_from[curr] = parent
        expanded += 1

        if curr == goal:
            path = rebuild_path(came_from, goal)
            cost = calculate_path_cost(path, neighbors)
            return SearchResult(found=True, path=path, cost=cost, expanded=expanded)

        # Reverse neighbors so the first neighbor (e.g. UP) is popped first
        nbs = neighbors(curr)
        for i in range(len(nbs) - 1, -1, -1):
            next_node, _ = nbs[i]
            if next_node not in visited:
                stack.append((next_node, curr))

    return SearchResult(found=False, path=[], cost=None, expanded=expanded)
