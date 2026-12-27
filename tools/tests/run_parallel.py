"""Run the unit tests in several processes at once. Run: python tools/tests/run_parallel.py [--jobs N]"""
from __future__ import annotations

import argparse
import io
import os
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

MAX_DEFAULT_JOBS = 8   # Each job keeps about one core busy; more jobs gain little and slow down everything else on the machine.


def test_ids(suite: unittest.TestSuite) -> Iterator[str]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from test_ids(item)
        else:
            yield item.id()


def use_temp_folder(folder: str) -> None:
    """Put the temporary folders of a job under one that the main process deletes, also after a job that crashed."""
    tempfile.tempdir = folder


def run_test(test_id: str) -> tuple[bool, bool, float, str]:
    """Whether the test passed, whether it was skipped, its seconds, and what unittest printed."""
    stream = io.StringIO()
    started = time.perf_counter()
    result = unittest.TextTestRunner(stream).run(unittest.defaultTestLoader.loadTestsFromName(test_id))
    passed = result.testsRun == 1 and result.wasSuccessful()
    return passed, bool(result.skipped), time.perf_counter() - started, stream.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the unit tests in several processes at once.")
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, MAX_DEFAULT_JOBS),
                        help="number of processes (default: one per core, at most %(default)s here)")
    jobs = parser.parse_args().jobs
    if jobs < 1:
        parser.error("--jobs must be 1 or more")
    sys.stdout.reconfigure(errors="backslashreplace")   # A failure may show text that the console's encoding lacks.

    started = time.perf_counter()
    loader = unittest.defaultTestLoader
    ids = list(test_ids(loader.discover(str(Path(__file__).resolve().parent))))
    if loader.errors or not ids:
        print("\n".join(loader.errors) or "error: no tests found")
        return 1
    failures: list[str] = []
    skipped = 0
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(jobs, initializer=use_temp_folder,
                                                                      initargs=(folder,)) as pool:
        futures = {pool.submit(run_test, test_id): test_id for test_id in ids}
        for future in as_completed(futures):
            passed, skip, seconds, output = future.result()
            print(f"{'skipped' if skip else 'ok' if passed else 'FAILED':7} {seconds:6.2f}s  {futures[future]}", flush=True)
            skipped += skip
            if not passed:
                failures.append(output)
    print("\n" + "\n".join([*failures, f"{len(ids)} tests in {time.perf_counter() - started:.1f}s with {jobs} job(s): "
                                       f"{len(failures)} failed, {skipped} skipped"]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
