import json

import pytest

from brohub import config, nodes
from brohub.config import Settings
from brohub.unyt import KeyProblem, parse_public_key

KEY = "uhCAkDM-p0oBsRJn5Ebpk8c_TNkrp2NEwF9C5ppJq8cE77I-n3qfO"  # public test key from the edgenode repo


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("BROHUB_HOME", str(tmp_path))
    return tmp_path


def settings(**kw):
    return Settings(**{"hostname": "test-node", **kw})


def test_accepts_real_key_with_spaces_around():
    assert parse_public_key(f"  {KEY}\n") == KEY


@pytest.mark.parametrize("bad", [
    "", KEY[:-1], KEY + "A", KEY[:-1] + "P", KEY[:20] + "A" + KEY[21:], KEY.replace("-", "+"),
    "uhC0kwt7jPKYfLc2MxVm03SQoBptI2bjzPBu2Bgk-emx2aMLGyysQ", "abandon ability able about above absent", "hunter2secret",
])
def test_rejects_and_never_echoes(bad):
    with pytest.raises(KeyProblem) as err:
        parse_public_key(bad)
    assert not bad or bad not in str(err.value)


def test_settings_round_trip():
    s = settings(unyt_key=KEY, edge_autostart=True)
    config.save(s)
    assert config.load() == s


def test_damaged_settings_fall_back(home):
    (home / "settings.json").write_text("{nope")
    assert config.load().edge_image == config.DEFAULT_EDGE_IMAGE
    (home / "settings.json").write_text(json.dumps(
        {"unyt_key": "x", "edge_image": "--privileged", "hostname": "-v", "collector_url": 4, "edge_autostart": "yes"}))
    s = config.load()
    assert (s.unyt_key, s.edge_image, s.collector_url, s.edge_autostart) == ("", config.DEFAULT_EDGE_IMAGE, "", False)
    assert config.check_hostname(s.hostname)


@pytest.mark.parametrize("url", [
    "http://x.com", "https://u:p@x.com", "https://", "https://x.com:99999", "ftp://x", "https://x .com"])
def test_collector_must_be_safe(url):
    with pytest.raises(ValueError):
        config.check_collector(url)


@pytest.mark.parametrize("name", ["", "-a", "a-", "a b", "a;b", "$(x)", "a" * 64])
def test_bad_hostnames(name):
    with pytest.raises(ValueError):
        config.check_hostname(name)


def test_edge_is_never_privileged_or_exposed():
    args = nodes.edge_args(settings(unyt_key=KEY, collector_url="https://collector.example"))
    assert not {"--privileged", "--net=host", "-p", "--publish", "-P"} & set(args)
    assert "no-new-privileges" in args and "--restart" not in args
    assert f"LOG_SENDER_UNYT_PUB_KEY={KEY}" in args
    assert "LOG_SENDER_ENDPOINT=https://collector.example" in args
    assert args[-1] == config.DEFAULT_EDGE_IMAGE


def test_no_key_means_no_unyt_settings():
    assert not any("LOG_SENDER" in a for a in nodes.edge_args(settings(collector_url="https://c.example")))
    assert "--mount" not in nodes.tunnel_args(settings(), None)


def test_tunnel_links_key_under_both_names():
    meta = config.write_tunnel_meta(KEY, "2026-12-30T20:00:00Z")
    assert json.loads(meta.read_text())["client"]["meta"] == {
        "UNYT_AGENT_PUB_KEY": KEY, "unyt_agent_id": KEY, "wind_tunnel_terms_accepted_at": "2026-12-30T20:00:00Z"}
    args = nodes.tunnel_args(settings(unyt_key=KEY), meta)
    assert "--restart" not in args and any(a.endswith("readonly") for a in args)


def test_tunnel_needs_accepted_terms(monkeypatch):
    docker, calls = nodes.Docker("docker"), []
    monkeypatch.setattr(docker, "pull", lambda i, log: calls.append("pull"))
    monkeypatch.setattr(docker, "_replace", lambda n, a: calls.append("run"))
    with pytest.raises(nodes.NodeError):
        docker.start_tunnel(settings(unyt_key=KEY), lambda m: None)
    assert calls == []
    docker.start_tunnel(settings(unyt_key=KEY, **config.acceptance(KEY)), lambda m: None)
    assert calls == ["pull", "run"]


def test_terms_are_asked_again_when_key_or_version_changes(monkeypatch):
    accepted = settings(unyt_key=KEY, **config.acceptance(KEY))
    config.save(accepted)
    assert config.load() == accepted and accepted.terms_accepted()
    assert not settings(unyt_key="", **config.acceptance(KEY)).terms_accepted()
    monkeypatch.setattr(config, "TUNNEL_TERMS_VERSION", "0.2")
    assert not accepted.terms_accepted()


def test_damaged_acceptance_does_not_count(home):
    (home / "settings.json").write_text(json.dumps({"terms_accepted_at": "yes", "terms_version": "0.1"}))
    assert not config.load().terms_accepted()


def test_refuses_to_remove_someone_elses_container(monkeypatch):
    docker, calls = nodes.Docker("docker"), []
    monkeypatch.setattr(docker, "state", lambda n: nodes.NodeState(True, True, "x", managed=False))
    monkeypatch.setattr(docker, "run", lambda *a, **k: calls.append(a) or "")
    with pytest.raises(nodes.NodeError):
        docker.remove(nodes.EDGE)
    assert calls == []


def test_start_edge_only_downloads_when_missing_or_updating(monkeypatch):
    docker, pulls = nodes.Docker("docker"), []
    monkeypatch.setattr(docker, "has_image", lambda i: True)
    monkeypatch.setattr(docker, "pull", lambda i, log: pulls.append(i))
    monkeypatch.setattr(docker, "_replace", lambda n, a: None)
    docker.start_edge(settings(), lambda m: None)
    assert pulls == []
    docker.start_edge(settings(), lambda m: None, update=True)
    assert len(pulls) == 1


def test_status_page():
    page = ('<style>x</style><h2>Status</h2><div style="a">Not connected</div>'
            '<h2>Attributed Unyt Agent</h2><div>a&amp;b</div>')
    assert nodes.parse_status_page(page) == ("Not connected", "a&b")
    assert nodes.parse_status_page("<p>changed</p>") == ("", "")
    assert nodes.status_url("a&b").endswith("hostname=a%26b")
