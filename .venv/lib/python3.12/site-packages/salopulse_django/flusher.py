"""Background flusher thread — mirrors Ruby Salopulse::Flusher."""

import threading
import time


class Flusher:
    def __init__(self, buffer, transport, interval, batch_size, logger=None):
        self._buffer = buffer
        self._transport = transport
        self._interval = interval
        self._batch_size = batch_size
        self._logger = logger
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="salopulse-flusher", daemon=True
        )
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                self.flush_once()
            except Exception as exc:  # noqa: BLE001 - never crash the thread
                if self._logger is not None:
                    self._logger.error(
                        "[Salopulse] flusher error: {0}: {1}".format(
                            type(exc).__name__, exc
                        )
                    )
            # Interruptible sleep.
            self._stop.wait(self._interval)

    def flush_once(self):
        events = self._buffer.drain(max=self._batch_size)
        if not events:
            return 0
        self._transport.send_batch(events)
        return len(events)

    def flush_all(self, timeout=5):
        deadline = time.monotonic() + timeout
        total = 0
        while not self._buffer.empty() and time.monotonic() < deadline:
            total += self.flush_once()
        return total

    def stop(self, timeout=5):
        self._stop.set()
        self.flush_all(timeout=timeout)
        if self._thread is not None:
            self._thread.join(timeout)

    def alive(self):
        return self._thread is not None and self._thread.is_alive()
