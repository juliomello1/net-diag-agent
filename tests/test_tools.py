import pytest
from net_diag_agent.tools.connectivity import check_tcp_port
from net_diag_agent.tools.network import check_dns, ping_host, validate_host


def test_validate_host_valid():
    assert validate_host("  google.com  ") == "google.com"
    assert validate_host("8.8.8.8") == "8.8.8.8"


@pytest.mark.parametrize("bad_host", ["", "   ", "google.com; rm -rf /", "host$(whoami)", "a" * 260])
def test_validate_host_invalid(bad_host: str):
    with pytest.raises(ValueError):
        validate_host(bad_host)


def test_check_dns_ip_literal():
    res = check_dns("8.8.8.8")
    assert res["success"] is True
    assert res["resolved_ips"] == ["8.8.8.8"]
    assert res["error"] is None


def test_check_dns_invalid_host():
    res = check_dns("invalido;comando")
    assert res["success"] is False
    assert res["error"] is not None


def test_ping_host_count_clamped():
    res = ping_host("8.8.8.8", count=99)
    assert res["packets_sent"] == 10


def test_check_tcp_port_invalid_port():
    res = check_tcp_port("8.8.8.8", port=70000)
    assert res["is_open"] is False
    assert res["error"] is not None