"""Each box's report links its own board (4 December 2026, failover tranche 5): the unit writes
`QV4_BOARD_URL=http://{host}:8420/` and the host is the one the browser asked this report on."""
from __future__ import annotations

import os

from products.report import server

UNIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "units", "qv4-report.service")


def test_the_unit_names_no_box_address():
    text = open(UNIT, encoding="utf-8").read()
    assert "10.0.0." not in text and "QV4_BOARD_URL=http://{host}:8420/" in text


def test_the_board_link_follows_the_box_asked(monkeypatch):
    monkeypatch.setattr(server, "BOARD_URL", "http://{host}:8420/")
    server._REQUEST.host = "node1:8440"
    assert server.board_url() == "http://node1:8420/"
    server._REQUEST.host = "[fd7a::1]:8440"
    assert server.board_url() == "http://[fd7a::1]:8420/"
    monkeypatch.setattr(server, "BOARD_URL", "")
    assert server.board_url() == ""
