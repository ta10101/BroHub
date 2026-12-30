"""Settings on disk. Holds nothing secret: public key, names and image choices."""
from __future__ import annotations

import json
import os
import re
import secrets
import sys
import tempfile
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .unyt import KeyProblem, parse_public_key

DEFAULT_EDGE_IMAGE = "ghcr.io/holo-host/edgenode:latest"
DEFAULT_TUNNEL_IMAGE = "ghcr.io/holochain/wind-tunnel-runner:latest"

# When Holochain publishes a new version, change this and everyone is asked again.
TUNNEL_TERMS_VERSION = "0.1"
TUNNEL_TERMS_URL = "https://holochain.org/wind-tunnel-terms"
PLATFORM_TERMS_URL = "https://netzero.zone/platform-terms.html"

_LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
_IMAGE_RE = re.compile(r"^[a-z0-9][a-z0-9._/:@-]{0,254}$")


def data_dir() -> Path:
    override = os.environ.get("BROHUB_HOME")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "BroHub"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "BroHub"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "brohub"


def new_hostname() -> str:
    # Random, so the public Wind Tunnel status page does not reveal the computer's name.
    return f"nomad-client-{secrets.token_hex(4)}-01"


def check_hostname(name: str) -> str:
    name = (name or "").strip().lower()
    if not _LABEL_RE.match(name):
        raise ValueError("Node names can use letters, numbers and hyphens (up to 63, no hyphen at either end).")
    return name


def check_image(image: str) -> str:
    image = (image or "").strip()
    if not _IMAGE_RE.match(image):
        raise ValueError("That is not a valid Docker image name.")
    return image


def check_collector(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # raises ValueError when out of range
    except ValueError:
        raise ValueError("That is not a valid log collector address.") from None
    if parts.scheme != "https" or not host or parts.username or parts.password or re.search(r"\s", url):
        raise ValueError("The log collector address must start with https:// and contain no password.")
    return url


@dataclass
class Settings:
    unyt_key: str = ""
    hostname: str = ""
    collector_url: str = ""
    edge_image: str = DEFAULT_EDGE_IMAGE
    tunnel_image: str = DEFAULT_TUNNEL_IMAGE
    edge_autostart: bool = False
    # Acceptance counts for one version of the terms and one payment address.
    terms_accepted_at: str = ""
    terms_version: str = ""
    terms_key: str = ""

    def terms_accepted(self) -> bool:
        return bool(self.terms_accepted_at) and (self.terms_version, self.terms_key) == (
            TUNNEL_TERMS_VERSION, self.unyt_key)


def acceptance(key: str) -> dict[str, str]:
    """The settings to save when someone accepts the Wind Tunnel terms now."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"terms_accepted_at": now, "terms_version": TUNNEL_TERMS_VERSION, "terms_key": key}


def check_time(text: str) -> str:
    datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    return text


def load() -> Settings:
    """Read settings; anything damaged or invalid falls back to its default."""
    try:
        raw = json.loads((data_dir() / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    result = Settings()
    checks = {
        "unyt_key": lambda v: parse_public_key(v) if v else "",
        "hostname": check_hostname,
        "collector_url": check_collector,
        "edge_image": check_image,
        "tunnel_image": check_image,
        "terms_accepted_at": check_time,
        "terms_version": str,
        "terms_key": lambda v: parse_public_key(v) if v else "",
    }
    for field in fields(Settings):
        value = raw.get(field.name)
        if field.name == "edge_autostart":
            result.edge_autostart = value is True
        elif isinstance(value, str):
            try:
                setattr(result, field.name, checks[field.name](value))
            except (KeyProblem, ValueError):
                pass
    if not result.hostname:
        result.hostname = new_hostname()
    return result


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def save(settings: Settings) -> None:
    _write_private(data_dir() / "settings.json", json.dumps(asdict(settings), indent=2))


def write_tunnel_meta(key: str, terms_accepted_at: str) -> Path:
    """Nomad client metadata that attributes a Wind Tunnel runner to a Unyt agent.

    The runner's README names the field UNYT_AGENT_PUB_KEY, while the public
    status page and Holo's own node software use unyt_agent_id, so both are set.
    The time the terms were accepted has the name and format Holo's software uses.
    """
    path = data_dir() / "nomad-meta.json"
    meta = {"UNYT_AGENT_PUB_KEY": key, "unyt_agent_id": key, "wind_tunnel_terms_accepted_at": terms_accepted_at}
    _write_private(path, json.dumps({"client": {"meta": meta}}, indent=2))
    return path
