"""Resident inspection processes launched through the native-library safe launcher."""
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool
import os
from pathlib import Path
import queue
import signal
import sys
import threading
import time

import orjson

from app.shared import subprocess_safe as subprocess

from app.shared.runtime_configuration import get as runtime_value


class _Worker:
    def __init__(self, closed):
        self.closed = closed
        self.process = None
        self.tasks = 0
        self.lock = threading.Lock()

    def _start(self):
        with self.lock:
            if self.closed.is_set():
                raise BrokenProcessPool('Inspection pool is closed')
            if self.process is None or self.process.poll() is not None:
                if self.process is not None:
                    for stream in (self.process.stdin, self.process.stdout):
                        if stream:
                            stream.close()
                self.process = subprocess.Popen(
                    [sys.executable, '-m', 'app.adapters.source_inspection_worker'],
                    cwd=Path(__file__).resolve().parents[2],
                    env={**os.environ, 'PYTHONFAULTHANDLER': '1'},
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    start_new_session=True,
                )
                self.tasks = 0
            return self.process

    def stop(self):
        with self.lock:
            process, self.process = self.process, None
        if process is None:
            return
        if process.poll() is None:
            try:
                if os.name == 'posix':
                    os.killpg(process.pid, signal.SIGTERM)
                else:
                    process.terminate()
            except ProcessLookupError:
                process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for stream in (process.stdin, process.stdout):
            if stream:
                stream.close()

    def run(self, args, deadline):
        process = self._start()
        reply = queue.Queue(maxsize=1)

        def read():
            try:
                reply.put(process.stdout.readline((runtime_value('parsing.maxReplyMiB') * 1024 * 1024) + 2))
            except (OSError, ValueError) as error:
                reply.put(error)

        try:
            process.stdin.write(orjson.dumps(args) + b'\n')
            process.stdin.flush()
        except (OSError, ValueError) as error:
            self.stop()
            raise BrokenProcessPool('Inspection worker input closed') from error
        reader = threading.Thread(target=read, name='source-inspection-reply', daemon=True)
        reader.start()
        try:
            line = reply.get(timeout=max(.001, deadline - time.monotonic()))
        except queue.Empty as error:
            self.stop()
            from .source_inspection import InspectionWorkerUnavailable
            raise InspectionWorkerUnavailable('文档解析超时，该文件未完成解析，请检查文件内容后重新上传') from error
        if isinstance(line, Exception) or not line:
            self.stop()
            raise BrokenProcessPool('Inspection worker output closed')
        if len(line) > (runtime_value('parsing.maxReplyMiB') * 1024 * 1024) or not line.endswith(b'\n'):
            self.stop()
            raise ValueError(f"文档解析结果超过{runtime_value('parsing.maxReplyMiB')}MiB，或返回内容不完整")
        self.tasks += 1
        if self.tasks >= runtime_value('parsing.recycleTasks'):
            self.stop()
        if line[:1] == b'O':
            return line[1:-1]
        if line[:1] == b'E':
            raise ValueError(orjson.loads(line[1:])['message'])
        self.stop()
        raise BrokenProcessPool('Invalid inspection worker response')


class InspectionProcessPool:
    def __init__(self, max_workers):
        self.closed = threading.Event()
        self.executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix='source-inspection')
        self.workers = [_Worker(self.closed) for _ in range(max_workers)]
        self.available = queue.Queue()
        for worker in self.workers:
            self.available.put(worker)

    def submit(self, function, *args):
        return self.executor.submit(self._run, args, time.monotonic() + runtime_value('parsing.requestSeconds'))

    def _run(self, args, deadline):
        worker = self.available.get()
        try:
            return worker.run(args, deadline)
        finally:
            self.available.put(worker)

    def shutdown(self, wait=True, cancel_futures=False):
        self.closed.set()
        for worker in self.workers:
            worker.stop()
        self.executor.shutdown(wait=wait, cancel_futures=cancel_futures)
