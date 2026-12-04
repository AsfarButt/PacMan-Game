"""Uniform-Cost Search (UCS) graph search algorithm.

Finds the path with the lowest total path cost g(n) on weighted graphs.
Uses a priority queue ordered strictly by accumulated path cost.
Zero imports except same-folder common and min_queue helpers.
"""

from .common import SearchResult, rebuild_path
from .min_queue import MinQueue


def ucs(start, goal, neighbors):
    """Find the cheapest path from start to goal using Uniform-Cost Search.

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
    frontier = MinQueue()
    frontier.push(start, 0)
    best_cost = {start: 0}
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
            return SearchResult(found=True, path=path, cost=best_cost[goal], expanded=expanded)

        curr_cost = best_cost[curr]
        for nxt, step_cost in neighbors(curr):
            new_cost = curr_cost + step_cost
            if nxt not in best_cost or new_cost < best_cost[nxt]:
                best_cost[nxt] = new_cost
                came_from[nxt] = curr
                frontier.push(nxt, new_cost)

    return SearchResult(found=False, path=[], cost=None, expanded=expanded)
