"""Builds and runs the Docker commands. No shell is ever involved."""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlencode

from .config import Settings, check_collector, check_hostname, check_image, write_tunnel_meta
from .unyt import parse_public_key

EDGE = "brohub-edgenode"
TUNNEL = "brohub-wind-tunnel"
EDGE_VOLUME = "brohub-edgenode-data"
LABEL = "io.github.ta10101.brohub"
STATUS_ORIGIN = "https://wind-tunnel-runner-status.holochain.org"

Log = Callable[[str], None]


class NodeError(RuntimeError):
    """Something went wrong. The message is written for the person using the app."""


@dataclass
class NodeState:
    exists: bool = False
    running: bool = False
    image: str = ""
    managed: bool = True


def find_docker() -> str | None:
    found = shutil.which("docker")
    if found:
        return found
    # Apps opened from Finder or a desktop launcher do not get the shell's PATH.
    names = {
        "win32": [r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"],
        "darwin": [
            "/usr/local/bin/docker",
            "/opt/homebrew/bin/docker",
            "/Applications/Docker.app/Contents/Resources/bin/docker",
        ],
    }.get(sys.platform, ["/usr/bin/docker", "/usr/local/bin/docker"])
    return next((n for n in names if os.path.isfile(n)), None)


def _child_env(docker: str) -> dict[str, str]:
    env = dict(os.environ)
    # Docker's credential helper lives beside the docker program.
    env["PATH"] = os.path.dirname(docker) + os.pathsep + env.get("PATH", "")
    # A packaged Linux build points this at its own libraries; docker must not use them.
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if original:
            env["LD_LIBRARY_PATH"] = original
    return env


def explain(error: str) -> str:
    low = error.lower()
    if "permission denied" in low and "docker" in low and "sock" in low:
        return "Your user is not allowed to use Docker. See Docker's Linux post-install steps, then log out and in."
    if any(s in low for s in ("cannot connect to the docker", "failed to connect to the docker", "daemon running")):
        return "Docker is not running. Open Docker Desktop, wait until it is ready, then try again."
    if "no matching manifest" in low:
        return "This program is not available for this computer's processor."
    return error.strip()[-600:] or "Docker reported an unknown error."


def edge_args(s: Settings) -> list[str]:
    args = [
        "run", "-d", "--name", EDGE,
        "--hostname", check_hostname(s.hostname),
        "--label", f"{LABEL}=edge",
        "--security-opt", "no-new-privileges",
        "-v", f"{EDGE_VOLUME}:/data",
    ]  # No ports are published, so nothing on the network can reach the node's admin API.
    if s.edge_autostart:
        args += ["--restart", "unless-stopped"]
    if s.unyt_key:
        args += ["-e", f"LOG_SENDER_UNYT_PUB_KEY={parse_public_key(s.unyt_key)}"]
        if s.collector_url:
            args += ["-e", f"LOG_SENDER_ENDPOINT={check_collector(s.collector_url)}"]
    return args + [check_image(s.edge_image)]


def tunnel_args(s: Settings, meta: Path | None) -> list[str]:
    # --privileged and host networking are required by the Wind Tunnel runner.
    # There is no restart policy: it only ever runs because someone pressed Start.
    args = [
        "run", "-d", "--name", TUNNEL,
        "--hostname", check_hostname(s.hostname),
        "--label", f"{LABEL}=tunnel",
        "--cgroupns=host", "--net=host", "--privileged",
    ]
    if meta:
        args += ["--mount", f"type=bind,source={meta},target=/etc/nomad.d/meta.json,readonly"]
    return args + [check_image(s.tunnel_image)]


def status_url(hostname: str) -> str:
    return f"{STATUS_ORIGIN}/status?{urlencode({'hostname': hostname})}"


def parse_status_page(page: str) -> tuple[str, str]:
    """Return (connection status, attributed Unyt agent) from the public page."""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", page)
    lines = [html.unescape(t).strip() for t in re.split(r"<[^>]*>", text)]
    lines = [t for t in lines if t]

    def after(heading: str) -> str:
        return lines[lines.index(heading) + 1] if heading in lines[:-1] else ""

    return after("Status"), after("Attributed Unyt Agent")


def fetch_status(hostname: str) -> tuple[str, str]:
    try:
        import certifi

        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = ssl.create_default_context()
    request = urllib.request.Request(status_url(hostname), headers={"User-Agent": "BroHub"})
    with urllib.request.urlopen(request, timeout=15, context=context) as response:
        return parse_status_page(response.read(200_000).decode("utf-8", "replace"))


class Docker:
    def __init__(self, program: str | None = None):
        self._program = program

    def _command(self, args: list[str]) -> tuple[list[str], dict]:
        program = self._program or find_docker()
        if not program:
            raise NodeError("Docker is not installed. Install Docker Desktop (or Docker Engine on Linux) first.")
        options: dict = {
            "stdin": subprocess.DEVNULL, "text": True, "encoding": "utf-8", "errors": "replace",
            "env": _child_env(program),
        }
        if sys.platform == "win32":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        return [program, *args], options

    def run(self, *args: str, timeout: int = 30) -> str:
        command, options = self._command(list(args))
        try:
            done = subprocess.run(command, capture_output=True, timeout=timeout, **options)
        except subprocess.TimeoutExpired:
            raise NodeError("Docker did not answer in time. Check that it is running properly.") from None
        except OSError as err:
            raise NodeError(f"Could not run Docker: {err}") from None
        if done.returncode:
            raise NodeError(explain(done.stderr or done.stdout))
        return done.stdout.strip()

    def version(self) -> str:
        return self.run("version", "--format", "{{.Server.Version}}", timeout=15)

    def state(self, name: str) -> NodeState:
        names = self.run("ps", "-a", "--filter", f"name=^/?{name}$", "--format", "{{.Names}}")
        if name not in names.split():
            return NodeState()
        info = json.loads(self.run("container", "inspect", name))[0]
        return NodeState(
            exists=True,
            running=bool(info["State"]["Running"]),
            image=info["Config"]["Image"],
            managed=LABEL in (info["Config"].get("Labels") or {}),
        )

    def other_running(self) -> list[str]:
        return [n for n in self.run("ps", "--format", "{{.Names}}").split() if n not in (EDGE, TUNNEL)]

    def has_image(self, image: str) -> bool:
        try:
            self.run("image", "inspect", "--format", "{{.Id}}", image)
            return True
        except NodeError as err:
            if "no such image" in str(err).lower():
                return False
            raise

    def pull(self, image: str, log: Log) -> None:
        command, options = self._command(["pull", check_image(image)])
        log(f"Downloading {image}. The first time can take several minutes.")
        tail = ""
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options) as proc:
            assert proc.stdout
            for line in proc.stdout:
                tail = (tail + line)[-1000:]
                if re.search(r"Pull complete|Status:|Digest:|rror", line):
                    log(line.strip())
        if proc.returncode:
            raise NodeError(explain(tail))

    def _replace(self, name: str, args: list[str]) -> None:
        """Start fresh with the current settings. Edge node data is in a volume, so it is kept."""
        state = self.state(name)
        if state.exists:
            self.remove(name)
        try:
            self.run(*args, timeout=120)
        except NodeError:
            # 'docker run' can create the container and then fail to start it.
            if self.state(name).exists:
                self.remove(name)
            raise

    def start_edge(self, s: Settings, log: Log, update: bool = False) -> None:
        # Only an explicit update replaces the image: a new Holochain version may not read old data.
        args = edge_args(s)
        if update or not self.has_image(s.edge_image):
            self.pull(s.edge_image, log)
        self._replace(EDGE, args)
        log("Edge node started.")

    def start_tunnel(self, s: Settings, log: Log) -> None:
        if not s.terms_accepted():
            raise NodeError("Accept the Wind Tunnel terms before starting it.")
        meta = write_tunnel_meta(parse_public_key(s.unyt_key), s.terms_accepted_at) if s.unyt_key else None
        args = tunnel_args(s, meta)
        self.pull(s.tunnel_image, log)
        self._replace(TUNNEL, args)
        log("Wind Tunnel runner started.")

    def remove(self, name: str) -> None:
        """Stop and remove a container, but only one this app created."""
        state = self.state(name)
        if not state.exists:
            return
        if not state.managed:
            raise NodeError(f"A container called {name} exists but was not made by this app, so it was left alone.")
        if state.running:
            self.run("stop", "-t", "60", name, timeout=90)
        self.run("rm", "-v", name)  # -v drops unnamed volumes only; the edge node's named one stays

    def delete_edge_data(self) -> None:
        self.remove(EDGE)
        self.run("volume", "rm", "--force", EDGE_VOLUME)

    def logs(self, name: str) -> str:
        command, options = self._command(["logs", "--tail", "100", name])
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30, **options)
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", done.stdout)

    def edge_details(self) -> tuple[str, bool, bool]:
        """Return (Holochain version, conductor answers, joined a network)."""
        version = self.run("exec", EDGE, "holochain", "--version").replace("holochain ", "")
        try:
            out = self.run("exec", "-u", "nonroot", EDGE, "hc", "client", "call", "-p", "4444", "dump-network-stats")
        except NodeError:
            return version, self._old_conductor_ready(), False
        match = re.search(r"\{.*\}", out, re.S)
        try:
            stats = json.loads(match.group(0)) if match else {}
        except ValueError:
            stats = {}
        return version, True, bool(stats.get("transport_stats", stats).get("peer_urls"))

    def _old_conductor_ready(self) -> bool:
        # Holochain 0.6 has a different command line, so fall back to its startup message.
        return "Conductor ready" in self.logs(EDGE)
