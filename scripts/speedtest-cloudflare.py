#!/usr/bin/env python3
"""Omarchy's speed test, measured against Cloudflare instead of speed.omarchy.org.

A drop-in for /usr/lib/omarchy/speedtest: omarchy-network-speedtest runs
whatever OMARCHY_SPEEDTEST_BINARY names, so pointing that variable here moves
the speed test panel and `omarchy network speedtest` to speed.cloudflare.com.

  speedtest-cloudflare.py down|up [--json]

Like the original it prints the running rate in Mbps about four times a
second and the final rate last, one number per line (the panel reads this),
or with --json one record: {"bytes": ..., "seconds": ..., "mbps": ..., "connections": ...}.
Exit status: 0 with a result, 1 when the test fails, 2 for a usage error.

Each of 8 connections (OMARCHY_SPEEDTEST_CONNECTIONS, 1-16) keeps one
HTTPS connection open. One second of warm-up fills the link and the socket
buffers, then a five-second window counts payload bytes only.
"""

import ctypes
import http.client
import json
import os
import signal
import sys
import threading
import time

HOST = os.environ.get("OMARCHY_DEBLOAT_SPEEDTEST_HOST", "speed.cloudflare.com")
WARMUP = 1.0
WINDOW = 5.0
REPORT_EVERY = 0.25
FIRST_BYTE_TIMEOUT = 10.0
DOWN_BYTES = 50_000_000
UP_BYTES = 4_000_000
CHUNK = 64 * 1024
USER_AGENT = "omarchy-debloat-speedtest/1.0"


class Counter:
    """Payload bytes seen by every connection, and when the first one arrived."""

    def __init__(self):
        self.total = 0
        self.first = None
        self.lock = threading.Lock()
        self.errors = []

    def add(self, n):
        with self.lock:
            if self.first is None:
                self.first = time.monotonic()
            self.total += n


class CountingBody:
    """An upload body that counts bytes as http.client hands them to the socket."""

    def __init__(self, size, counter):
        self.left = size
        self.counter = counter
        self.block = b"\0" * CHUNK

    def read(self, n=-1):
        if self.left <= 0:
            return b""
        n = CHUNK if n is None or n < 0 else min(n, CHUNK)
        n = min(n, self.left)
        self.left -= n
        self.counter.add(n)
        return self.block[:n]


def download(counter, stop):
    try:
        conn = http.client.HTTPSConnection(HOST, timeout=15)
        while not stop.is_set():
            conn.request("GET", f"/__down?bytes={DOWN_BYTES}",
                         headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
            response = conn.getresponse()
            if response.status != 200:
                raise OSError(f"{HOST} answered {response.status}")
            while not stop.is_set():
                data = response.read1(CHUNK)
                if not data:
                    break
                counter.add(len(data))
    except Exception as error:  # noqa: BLE001 - every failure ends this connection
        if not stop.is_set():
            counter.errors.append(str(error))


def upload(counter, stop):
    try:
        conn = http.client.HTTPSConnection(HOST, timeout=15)
        while not stop.is_set():
            conn.request("POST", "/__up", body=CountingBody(UP_BYTES, counter),
                         headers={"User-Agent": USER_AGENT, "Content-Type": "application/octet-stream",
                                  "Content-Length": str(UP_BYTES)})
            response = conn.getresponse()
            response.read()
            if response.status != 200:
                raise OSError(f"{HOST} answered {response.status}")
    except Exception as error:  # noqa: BLE001
        if not stop.is_set():
            counter.errors.append(str(error))


def die_with_parent():
    """Stop when the panel that started us goes away, as the original does."""
    try:
        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass
    parent = os.environ.get("OMARCHY_SPEEDTEST_PARENT_PID", "")
    if parent.isdigit():
        def watch():
            while True:
                if os.getppid() != int(parent):
                    os._exit(1)
                time.sleep(0.5)
        threading.Thread(target=watch, daemon=True).start()


def mbps(n, seconds):
    return n * 8 / seconds / 1_000_000 if seconds > 0 else 0.0


def main():
    args = sys.argv[1:]
    if args == ["--server"]:
        print(HOST)  # omarchy-debloat-netaudit asks where tests go
        return 0
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if len(args) != 1 or args[0] not in ("down", "up"):
        print("Usage: speedtest-cloudflare.py down|up [--json]", file=sys.stderr)
        return 2
    try:
        connections = max(1, min(16, int(os.environ.get("OMARCHY_SPEEDTEST_CONNECTIONS", "8"))))
    except ValueError:
        connections = 8
    die_with_parent()

    counter, stop = Counter(), threading.Event()
    worker = download if args[0] == "down" else upload
    for _ in range(connections):
        threading.Thread(target=worker, args=(counter, stop), daemon=True).start()

    started = time.monotonic()
    while counter.first is None:
        if len(counter.errors) == connections or time.monotonic() - started > FIRST_BYTE_TIMEOUT:
            reason = counter.errors[0] if counter.errors else "no data within 10 seconds"
            print(f"Speed test against {HOST} failed: {reason}", file=sys.stderr)
            return 1
        time.sleep(0.05)

    time.sleep(max(0.0, counter.first + WARMUP - time.monotonic()))
    window_start, base = time.monotonic(), counter.total
    while True:
        time.sleep(REPORT_EVERY)
        elapsed = time.monotonic() - window_start
        done = counter.total - base
        if elapsed >= WINDOW:
            break
        if not as_json:
            print(f"{mbps(done, elapsed):.2f}", flush=True)
    stop.set()

    if len(counter.errors) == connections:
        print(f"Speed test against {HOST} failed: {counter.errors[0]}", file=sys.stderr)
        return 1
    result = mbps(done, elapsed)
    if as_json:
        print(json.dumps({"bytes": done, "seconds": round(elapsed, 3), "mbps": round(result, 2),
                          "connections": connections, "server": HOST}))
    else:
        print(f"{result:.2f}", flush=True)
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)  # don't wait for connections still mid-transfer
