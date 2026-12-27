import queue
import threading
import time
import unittest
from unittest import mock

import helpers  # noqa: F401  (sets up the import path)

from worker import Worker


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.delivered = queue.Queue()
        self.worker = Worker(self.delivered.put)
        self.results = []

    def deliver_next(self):
        """Do what the main loop does with a delivered callback."""
        return self.delivered.get(timeout=5)()

    def block(self):
        """Keep the worker busy until the returned event is set."""
        started, release = threading.Event(), threading.Event()

        def job():
            started.set()
            release.wait(5)
        self.worker.submit(job)
        self.assertTrue(started.wait(5))
        return release

    def test_result_is_delivered_and_not_repeated(self):
        self.worker.submit(threading.get_ident, self.results.append)
        # a true value would make the main loop call it again
        self.assertFalse(self.deliver_next())
        self.assertNotEqual(self.results, [threading.get_ident()])
        self.assertEqual(len(self.results), 1)

    def test_submit_does_not_wait_and_jobs_run_one_at_a_time_in_order(self):
        release = self.block()
        ran = []
        for number in range(3):
            self.worker.submit(lambda number=number: ran.append(number), self.results.append)
        self.assertEqual(ran, [])
        release.set()
        for _ in range(3):
            self.deliver_next()
        self.assertEqual(ran, [0, 1, 2])

    def test_waiting_job_is_not_queued_twice(self):
        release = self.block()
        ran = []
        for _ in range(5):
            self.worker.submit_once('read', lambda: ran.append('read'), self.results.append)
        release.set()
        self.deliver_next()
        # it is no longer waiting, so it can be queued again
        self.worker.submit_once('read', lambda: ran.append('again'), self.results.append)
        self.deliver_next()
        self.assertEqual(ran, ['read', 'again'])

    def test_job_that_is_running_can_be_queued_again(self):
        started, release = threading.Event(), threading.Event()

        def job():
            started.set()
            release.wait(5)
        self.worker.submit_once('read', job, self.results.append)
        self.assertTrue(started.wait(5))
        # the running one may have read an old value already
        self.worker.submit_once('read', lambda: 'new', self.results.append)
        release.set()
        self.deliver_next()
        self.deliver_next()
        self.assertEqual(self.results, [None, 'new'])

    def test_busy_while_a_job_runs_and_shortly_after(self):
        self.assertFalse(self.worker.busy())
        release = self.block()
        self.assertTrue(self.worker.busy())
        release.set()
        self.worker.submit(lambda: None, self.results.append)
        self.deliver_next()
        self.assertTrue(self.worker.busy())
        with mock.patch('time.monotonic', return_value=time.monotonic() + 1):
            self.assertFalse(self.worker.busy())

    def test_failing_job_does_not_stop_the_worker(self):
        with mock.patch('traceback.print_exc') as print_exc:
            self.worker.submit_once('read', lambda: 1 / 0, self.results.append)
            self.worker.submit(lambda: 'next', self.results.append)
            self.deliver_next()
        self.assertEqual(self.results, ['next'])
        print_exc.assert_called_once()


if __name__ == '__main__':
    unittest.main()
