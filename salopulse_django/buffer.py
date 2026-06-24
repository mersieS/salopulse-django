"""Bounded event buffer — mirrors Ruby Salopulse::Buffer."""

import queue
import threading

DEFAULT_MAX_SIZE = 10_000


class Buffer:
    def __init__(self, max_size=DEFAULT_MAX_SIZE):
        self._queue = queue.Queue()
        self._max_size = max_size
        self._lock = threading.Lock()
        self._dropped = 0

    def push(self, event):
        if self._queue.qsize() >= self._max_size:
            with self._lock:
                self._dropped += 1
            return False
        self._queue.put(event)
        return True

    def push_many(self, events):
        for event in events:
            self.push(event)

    def drain(self, max=100):
        events = []
        for _ in range(max):
            try:
                events.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return events

    def size(self):
        return self._queue.qsize()

    def empty(self):
        return self._queue.empty()

    def dropped_count(self):
        with self._lock:
            return self._dropped

    def reset_dropped(self):
        with self._lock:
            self._dropped = 0
