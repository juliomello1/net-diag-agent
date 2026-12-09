import pytest
from net_diag_agent.tools.connectivity import check_tcp_port_v6
from net_diag_agent.tools.network import check_dns_v6, ping_host_v6, validate_host


def test_validate_host_aceita_ipv6():
    assert validate_host("2606:4700::6810:84e5") == "2606:4700::6810:84e5"
    assert validate_host("[2606:4700::6810:84e5]") == "2606:4700::6810:84e5"


@pytest.mark.parametrize("bad_host", ["", "   ", "host invalido!", "1.1.1.1; rm -rf /"])
def test_validate_host_rejeita_entrada_invalida(bad_host: str):
    with pytest.raises(ValueError):
        validate_host(bad_host)


def test_check_dns_v6_retorna_estrutura_esperada(monkeypatch):
    def fake_getaddrinfo(*args, **kwargs):
        return [(10, 1, 6, "", ("2606:4700::6810:84e5", 0))]

    monkeypatch.setattr("socket.getaddrinfo", fake_getaddrinfo)
    result = check_dns_v6("cloudflare.com")

    assert result["success"] is True
    assert result["supports_ipv6"] is True
    assert "2606:4700::6810:84e5" in result["ipv6_addresses"]


def test_ping_host_v6_usa_flag_menos_seis(monkeypatch):
    recorded_cmd = {}

    class DummyProc:
        returncode = 0
        stdout = ("Reply from 2606:4700::6810:84e5: time=45ms\n"
                  "Reply from 2606:4700::6810:84e5: time=46ms"
        )
        stderr = ""

    def fake_run(cmd, *args, **kwargs):
        recorded_cmd["cmd"] = cmd
        return DummyProc()

    monkeypatch.setattr("subprocess.run", fake_run)
    result = ping_host_v6("2606:4700::6810:84e5", count=2)

    assert "-6" in recorded_cmd["cmd"]
    assert result["success"] is True
    assert result["packets_received"] == 2


def test_check_tcp_port_v6_porta_invalida():
    result = check_tcp_port_v6("cloudflare.com", 70000)
    assert result["is_open"] is False
    assert "Porta TCP inválida" in result["error"]