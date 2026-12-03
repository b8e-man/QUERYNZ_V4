"""Each box's board links its own report, scan and site preview (4 December 2026, failover tranche 5): the unit
writes `http://{host}:<port>` and the host is the one the browser asked this board on. Until then the unit named
node2's cable address, so a board running on node1 sent every report to node2."""
from __future__ import annotations

import os

from products.board import server, uses

UNIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "units", "qv4-board.service")


def test_the_unit_names_no_box_address_and_writes_host():
    text = open(UNIT, encoding="utf-8").read()
    assert "10.0.0." not in text
    for k, port in (("QV4_REPORT_URL", 8440), ("QV4_SCAN_URL", 8450), ("QV4_SITE_URL", 8430)):
        assert f"{k}=http://{{host}}:{port}" in text, k


def test_host_is_the_request_host_without_its_port():
    env = {"QV4_SCAN_URL": "http://{host}:8450", "QV4_SITE_URL": "http://{host}:8430"}
    got = uses.bases("node1:8420", env)
    assert got["scan"] == "http://node1:8450" and got["site"] == "http://node1:8430" and got["report"] == "http://node1:8440"
    assert uses.bases("[fd7a::1]:8420", env)["scan"] == "http://[fd7a::1]:8450"
    assert uses.host_name("localhost:8420") == "localhost"


def test_the_report_link_follows_the_box_asked(monkeypatch):
    monkeypatch.setattr(server, "REPORT_URL", "http://{host}:8440")
    for host, want in (("node1:8420", "http://node1:8440"), ("10.0.0.2:8420", "http://10.0.0.2:8440")):
        server._REQUEST.host = host
        assert server.report_url() == want
    monkeypatch.setattr(server, "REPORT_URL", "")
    assert server.report_url() == "", "unset still means no pane offers a report"
