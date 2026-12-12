"""Bounded store for resolved answers.

An answer is named by the query name, the type and the moment it was answered,
so a verdict may be reused only for a later question that asks the same thing
at the same moment.  The store keeps the most recent verdicts and retires the
oldest one when it is full.

Verdicts go in and come out as deep copies: a caller that edits an answer or a
path can never reach back into the store.
"""

from __future__ import annotations

import copy
from collections import OrderedDict

DEFAULT_CAPACITY = 6


class Cache:
    """A small key/value store with a resident cap."""

    def __init__(self, capacity=DEFAULT_CAPACITY):
        self.capacity = int(capacity)
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def take(self, key):
        key = (key[0], key[1], key[2])
        if key in self._data:
            self.hits += 1
            self._data.move_to_end(key)
            return copy.deepcopy(self._data[key])
        self.misses += 1
        return None

    def hold(self, key, verdict):
        if self.capacity <= 0:
            return
        key = (key[0], key[1], key[2])
        self._data[key] = copy.deepcopy(verdict)
        self._data.move_to_end(key)
        while len(self._data) > self.capacity:
            self._data.popitem(last=False)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return list(self._data)
