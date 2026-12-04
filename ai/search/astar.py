"""A* Search (Astar) graph search algorithm.

Finds the optimal cheapest path using priority f(n) = g(n) + h(n).
Heuristic h(n) estimates cost from n to goal (must be admissible).
Zero imports except same-folder common and min_queue helpers.
"""

from .common import SearchResult, rebuild_path
from .min_queue import MinQueue


def astar(start, goal, neighbors, heuristic):
    """Find the optimal path from start to goal using A* search.

    Parameters
    ----------
    start : hashable
        Initial node.
    goal : hashable
        Target node.
    neighbors : callable
        Function returning list of (next_node, step_cost) pairs.
    heuristic : callable
        Function returning admissible estimate h(node, goal).

    Returns
    -------
    SearchResult
        Contains found, path, cost, and expanded count.
    """
    frontier = MinQueue()
    h_start = heuristic(start, goal)
    frontier.push(start, h_start)
    g_cost = {start: 0}
    came_from = {start: None}
    visited = set()
    expanded = 0

    while not frontier.is_empty():
        curr = frontier.pop()
        if curr in visited:
            continue
        visited.add(curr)
        expanded += 1

        if curr == goal:
            path = rebuild_path(came_from, goal)
            return SearchResult(found=True, path=path, cost=g_cost[goal], expanded=expanded)

        curr_g = g_cost[curr]
        for nxt, step_cost in neighbors(curr):
            new_g = curr_g + step_cost
            if nxt not in g_cost or new_g < g_cost[nxt]:
                g_cost[nxt] = new_g
                came_from[nxt] = curr
                f_cost = new_g + heuristic(nxt, goal)
                frontier.push(nxt, f_cost)

    return SearchResult(found=False, path=[], cost=None, expanded=expanded)
