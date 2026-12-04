# Search Algorithms

This directory contains pure, zero-dependency graph search algorithms implemented from scratch.

## Breadth-First Search (BFS)
- **Idea**: Expands the shallowest unvisited nodes level by level across the graph.
- **Data structure**: FIFO queue implemented with a list and head index pointer.
- **Optimal**: Yes, for unweighted graphs (guaranteed fewest path steps).
- **Why**: Explores all step-distance k nodes before any distance k+1 nodes.

## Depth-First Search (DFS)
- **Idea**: Explores as deep as possible along each branch before backtracking.
- **Data structure**: Explicit LIFO stack (list append/pop) to avoid recursion limits.
- **Optimal**: No, often produces long, winding, suboptimal paths.
- **Why**: Commits deeply down the first branch (UP first) without considering path length.

## Uniform-Cost Search (UCS)
- **Idea**: Expands the frontier node with the lowest cumulative path cost g(n).
- **Data structure**: Priority queue (MinQueue) ordered by accumulated step cost g(n).
- **Optimal**: Yes, optimal for arbitrary positive edge costs.
- **Why**: Explores paths in strict order of increasing true cost g(n).

## A* Search (Astar)
- **Idea**: Guides search toward the goal using total estimated cost f(n) = g(n) + h(n).
- **Data structure**: Priority queue (MinQueue) ordered by f(n) = g(n) + h(n).
- **Optimal**: Yes, when heuristic h(n) is admissible (never overestimates true cost).
- **Why**: Prunes exploration of unpromising branches while preserving optimality.
