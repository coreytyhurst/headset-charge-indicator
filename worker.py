"""Runs slow commands one after the other in the background, so they never block the menu. No GTK in here."""

import queue
import threading
import time
import traceback

# seconds; an answer to a command can still arrive this long after it
QUIET_TIME = 0.5


class Worker:
    def __init__(self, deliver):
        """deliver gets a function to call in the main thread, e.g. GLib.idle_add."""
        self.deliver = deliver
        self.jobs = queue.Queue()
        self.waiting = set()
        self.lock = threading.Lock()
        self.running = False
        self.last_end = float('-inf')
        # a daemon thread does not keep the application running on exit
        threading.Thread(target=self.run, daemon=True).start()

    def submit(self, job, done=None):
        """Run job in the background, then done with its result in the main thread, unless job failed."""
        self.jobs.put((None, job, done))

    def submit_once(self, name, job, done=None):
        """Like submit, but do nothing if a job with this name is waiting to start already."""
        with self.lock:
            if name in self.waiting:
                return
            self.waiting.add(name)
        self.jobs.put((name, job, done))

    def busy(self):
        """Whether a job is running, or was a moment ago."""
        return self.running or time.monotonic() - self.last_end < QUIET_TIME

    def run(self):
        while True:
            name, job, done = self.jobs.get()
            with self.lock:
                self.waiting.discard(name)
            self.running = True
            try:
                result = job()
            except Exception:
                traceback.print_exc()
                continue
            finally:
                self.last_end = time.monotonic()
                self.running = False
            if done is not None:
                self.deliver(self.callback(done, result))

    @staticmethod
    def callback(done, result):
        def call():
            done(result)
            # GLib calls an idle function again if it returns a true value
            return False
        return call
