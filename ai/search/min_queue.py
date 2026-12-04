"""Tiny hand-written priority queue.

A binary heap is asymptotically faster (O(log N)), but for frontiers of a few
hundred nodes in this grid, a sorted list with binary insertion is completely
deterministic, simple, and requires zero library imports.
A tie-breaking insertion counter ensures equal-priority items preserve FIFO order.
"""


class MinQueue:
    """Hand-written priority queue using insertion-order tie-breaking."""

    def __init__(self):
        self._items = []
        self._counter = 0

    def push(self, item, priority):
        """Insert an item with priority. Equal priorities maintain FIFO order."""
        self._counter += 1
        entry = (priority, self._counter, item)

        # Pure Python binary insertion without importing bisect
        low = 0
        high = len(self._items)
        while low < high:
            mid = (low + high) // 2
            if self._items[mid][0] > priority or (
                self._items[mid][0] == priority and self._items[mid][1] > self._counter
            ):
                high = mid
            else:
                low = mid + 1
        self._items.insert(low, entry)

    def pop(self):
        """Pop and return the item with lowest priority."""
        if not self._items:
            raise IndexError("pop from empty priority queue")
        return self._items.pop(0)[2]

    def is_empty(self):
        """Return True if queue contains no items."""
        return len(self._items) == 0

    def __len__(self):
        return len(self._items)

    def __bool__(self):
        return len(self._items) > 0
