"""Record benchmark-client and independently sourced inference telemetry."""

from __future__ import annotations

import csv
import json
import math
import os
import platform
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import psutil

from .execution import host_command


def hardware() -> dict:
    return {
        "scope": "benchmark client",
        "system": platform.platform(),
        "machine": platform.machine(),
        "logical_cpus": psutil.cpu_count(),
        "physical_cpus": psutil.cpu_count(logical=False),
        "ram_bytes": psutil.virtual_memory().total,
    }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Telemetry:
    def __init__(self, directory: Path, settings: dict):
        self.directory = directory
        self.settings = settings
        self.interval = float(settings.get("sample_interval_seconds", 5))
        if not math.isfinite(self.interval) or self.interval < 0.1:
            raise ValueError("Telemetry interval must be at least 0.1 seconds")
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.collect, daemon=True)
        self.started = time.monotonic()
        self.summary: dict = {"scope": "benchmark client"}
        self.gpu: dict[str, tuple[float, float]] = {}
        self.nvidia = True
        self.candidate: psutil.Process | None = None
        self.strata_token_start: dict[str, int] | None = None

    def track(self, pid: int) -> None:
        try:
            self.candidate = psutil.Process(pid)
        except psutil.Error:
            self.candidate = None

    def sample_candidate(self, timestamp: float) -> None:
        process = self.candidate
        if process is None or not process.is_running():
            return
        total_rss = 0
        total_cpu = 0.0
        observed = 0
        for child in (process, *process.children(recursive=True)):
            try:
                total_rss += child.memory_info().rss
                cpu = child.cpu_times()
                total_cpu += cpu.user + cpu.system
                observed += 1
            except psutil.Error:
                continue
        if observed:
            self.row(
                "candidate.csv",
                {
                    "elapsed_seconds": timestamp,
                    "visible_processes": observed,
                    "sum_rss_bytes": total_rss,
                    "visible_cpu_seconds": total_cpu,
                },
            )
            self.summary["candidate_peak_sum_rss_bytes"] = max(
                self.summary.get("candidate_peak_sum_rss_bytes", 0), total_rss
            )

    def __enter__(self):
        if self.settings.get("enabled", True):
            self.directory.mkdir(exist_ok=True)
            remote = self.settings.get("remote", {})
            if remote.get("adapter") == "strata":
                try:
                    self.strata_token_start = self.strata_totals(remote)
                except (OSError, ValueError, urllib.error.URLError):
                    self.summary["strata_server_tokens"] = {"status": "unavailable"}
            self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout=8)
        remote = self.settings.get("remote", {})
        if remote.get("adapter") == "strata":
            try:
                end = self.strata_totals(remote)
                start = self.strata_token_start
                if start is not None:
                    keys = ("prompt_tokens", "generated_tokens")
                    self.summary["strata_server_tokens"] = {
                        "scope": "Strata server cumulative counter delta during run",
                        "input_tokens": end["prompt_tokens"] - start["prompt_tokens"],
                        "output_tokens": end["generated_tokens"] - start["generated_tokens"],
                        "counter_reset": any(end[key] < start[key] for key in keys),
                    }
                    if self.summary["strata_server_tokens"]["counter_reset"]:
                        self.summary["strata_server_tokens"].update(input_tokens=None, output_tokens=None)
                else:
                    self.summary["strata_server_tokens"] = {"status": "unavailable"}
            except (OSError, ValueError, urllib.error.URLError):
                self.summary["strata_server_tokens"] = {"status": "unavailable"}

    def strata_totals(self, config: dict) -> dict[str, int]:
        url = os.environ.get(config.get("url_env", ""), "")
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password or parts.query:
            raise ValueError("Invalid Strata metrics URL")
        token = os.environ.get(config.get("token_env", ""), "")
        if not token:
            raise ValueError("Missing Strata metrics token")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with opener.open(request, timeout=2) as response:
            sample = json.loads(response.read(65536))
        totals = sample.get("totals", {}) if isinstance(sample, dict) else {}
        values = {"prompt_tokens": totals.get("prompt_tokens"), "generated_tokens": totals.get("generated_tokens")}
        if any(type(value) is not int or value < 0 for value in values.values()):
            raise ValueError("Strata metrics response has no valid token counters")
        return values

    def row(self, filename: str, fields: dict) -> None:
        path = self.directory / filename
        new = not path.exists()
        with path.open("a", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(fields))
            if new:
                writer.writeheader()
            writer.writerow(fields)

    def collect(self) -> None:
        psutil.cpu_percent()
        while not self.stop.is_set():
            try:
                self.sample()
            except (ValueError, OSError, psutil.Error):
                self.summary["samples_failed"] = self.summary.get("samples_failed", 0) + 1
            self.stop.wait(self.interval)

    def sample(self) -> None:
        timestamp = round(time.monotonic() - self.started, 3)
        cpu, ram = psutil.cpu_percent(), psutil.virtual_memory().used
        self.row(
            "system.csv",
            {
                "elapsed_seconds": timestamp,
                "cpu_percent": cpu,
                "ram_used_bytes": ram,
                "swap_used_bytes": psutil.swap_memory().used,
                "disk_used_bytes": psutil.disk_usage(str(self.directory)).used,
            },
        )
        self.summary["peak_ram_used_bytes"] = max(self.summary.get("peak_ram_used_bytes", 0), ram)
        self.sample_candidate(timestamp)
        if self.nvidia:
            gpu = host_command(
                [
                    "nvidia-smi",
                    "--query-gpu=index,utilization.gpu,memory.used,temperature.gpu,power.draw",
                    "--format=csv,noheader,nounits",
                ],
                timeout=2,
            )
            self.nvidia = gpu is not None
            for line in (gpu or "").splitlines():
                index, util, memory, temp, power = (field.strip() for field in line.split(","))
                self.row(
                    "gpu.csv",
                    {
                        "elapsed_seconds": timestamp,
                        "gpu": index,
                        "util_percent": util,
                        "memory_mib": memory,
                        "temperature_c": temp,
                        "power_w": power,
                    },
                )
                if util.isdigit():
                    self.summary["peak_gpu_util_percent"] = max(
                        self.summary.get("peak_gpu_util_percent", 0), int(util)
                    )
                try:
                    measured = float(power)
                except ValueError:
                    continue
                if not math.isfinite(measured) or measured < 0:
                    continue
                if index in self.gpu:
                    previous, previous_power = self.gpu[index]
                    if (
                        self.settings.get("estimate_energy")
                        and timestamp - previous <= self.interval * 3
                    ):
                        energy = (timestamp - previous) * (measured + previous_power) / 2
                        self.summary["estimated_gpu_energy_joules"] = (
                            self.summary.get("estimated_gpu_energy_joules", 0) + energy
                        )
                self.gpu[index] = (timestamp, measured)
        if remote := self.settings.get("remote"):
            self.remote(remote, timestamp)

    def remote(self, config: dict, seconds: float) -> None:
        url = os.environ.get(config.get("url_env", ""), "")
        parts = urlsplit(url)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.query
        ):
            raise ValueError("Invalid telemetry collector URL")
        token = os.environ.get(config.get("token_env", ""), "")
        if not token:
            raise ValueError("Missing telemetry collector token")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with opener.open(request, timeout=2) as response:
            sample = json.loads(response.read(65536))
        if not isinstance(sample, dict):
            raise ValueError("Telemetry sample must be a JSON mapping")
        if config.get("adapter") == "strata":
            numeric = strata_sample(sample)
        else:
            fields = config.get(
                "fields", ["gpu_util_percent", "ram_used_bytes", "prompt_tokens_per_second"]
            )
            numeric = numeric_fields(sample, fields)
        with (self.directory / "inference.jsonl").open("a") as stream:
            stream.write(
                json.dumps({"scope": "inference server", "elapsed_seconds": seconds, **numeric})
                + "\n"
            )


def numeric_fields(sample: dict, fields) -> dict:
    return {
        key: value
        for key, value in sample.items()
        if key in fields and type(value) in (int, float) and math.isfinite(value)
    }


def strata_sample(sample: dict) -> dict:
    """Project the documented /metrics response onto numeric telemetry fields."""
    numeric = numeric_fields(
        sample,
        {
            "gpu_util",
            "ram_used_bytes",
            "live_tok_s",
            "last_hit_rate",
            "ram_blobs",
            "file_blobs",
            "file_mb",
            "drafts_offered",
            "drafts_accepted",
        },
    )
    if isinstance(totals := sample.get("totals"), dict):
        numeric["totals"] = numeric_fields(
            totals,
            {
                "requests",
                "prompt_tokens",
                "generated_tokens",
                "ram_blobs",
                "file_blobs",
                "file_mb",
                "drafts_offered",
                "drafts_accepted",
            },
        )
    numeric["adapter"] = "strata"
    return numeric
