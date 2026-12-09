import platform
import re
import socket
import subprocess
import time
from net_diag_agent.config import settings
from net_diag_agent.schemas import TcpPortResult, TracerouteHop, TracerouteResult
from net_diag_agent.tools.network import validate_host


def check_tcp_port(host: str, port: int) -> dict:
    """Testa conectividade TCP em um host e porta específicos (ex.: 80, 443, 22)."""
    start = time.perf_counter()
    try:
        clean_host = validate_host(host)
        if not isinstance(port, int) or port < 1 or port > 65535:
            raise ValueError(f"Porta TCP inválida: {port}. Use um valor entre 1 e 65535.")

        with socket.create_connection((clean_host, port), timeout=settings.tcp_timeout_sec):
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            return TcpPortResult(
                host=clean_host,
                port=port,
                is_open=True,
                latency_ms=latency_ms,
                error=None,
            ).model_dump()
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return TcpPortResult(
            host=host,
            port=port,
            is_open=False,
            latency_ms=latency_ms,
            error=str(exc),
        ).model_dump()


def check_tcp_port_v6(host: str, port: int) -> dict:
    """Testa conectividade TCP exclusivamente via IPv6 (AF_INET6) na porta informada."""
    start = time.perf_counter()
    try:
        clean_host = validate_host(host)
        if not isinstance(port, int) or port < 1 or port > 65535:
            raise ValueError(f"Porta TCP inválida: {port}. Use um valor entre 1 e 65535.")

        infos = socket.getaddrinfo(
            clean_host,
            port,
            family=socket.AF_INET6,
            type=socket.SOCK_STREAM,
        )
        if not infos:
            raise OSError(f"Nenhum endereço IPv6 encontrado para '{clean_host}'.")

        target_ip = infos[0][4][0]
        scope_id = infos[0][4][3] if len(infos[0][4]) > 3 else 0

        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as sock:
            sock.settimeout(settings.tcp_timeout_sec)
            sock.connect((target_ip, port, 0, scope_id))

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "host": clean_host,
            "ipv6_address": target_ip,
            "port": port,
            "is_open": True,
            "latency_ms": latency_ms,
            "error": None,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "host": host,
            "port": port,
            "is_open": False,
            "latency_ms": latency_ms,
            "error": str(exc),
        }


def _parse_hops(output: str, max_hops: int) -> list[TracerouteHop]:
    hops: list[TracerouteHop] = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        # Exemplos: "  1    4 ms     3 ms     4 ms  192.168.0.1" ou " 2  10.0.0.1  12.4 ms"
        match = re.match(r"^(\d{1,3})\s+(.+)$", stripped)
        if not match:
            continue

        hop_num = int(match.group(1))
        if hop_num > max_hops:
            continue

        rest = match.group(2)
        ip_or_host_match = re.search(
            r"([a-zA-Z0-9.-]+\.[a-zA-Z]{2,}|(?:\d{1,3}\.){3}\d{1,3}|[0-9a-fA-F:]{3,})",
            rest,
        )
        target = ip_or_host_match.group(1) if ip_or_host_match else "*"

        ms_matches = re.findall(r"(\d+(?:[.,]\d+)?)\s*ms", rest, re.IGNORECASE)
        if ms_matches:
            values = [float(v.replace(",", ".")) for v in ms_matches]
            avg_ms: float | None = round(sum(values) / len(values), 2)
        else:
            avg_ms = None

        hops.append(
            TracerouteHop(
                hop=hop_num,
                target=target,
                latency_ms=avg_ms,
            )
        )
    return hops


def trace_route(host: str, max_hops: int = 15) -> dict:
    """Executa traceroute/tracert para mapear os saltos de rede até o destino."""
    try:
        clean_host = validate_host(host)
        safe_hops = max(1, min(max_hops, 30))
        is_windows = platform.system().lower() == "windows"

        if is_windows:
            cmd = ["tracert", "-d", "-h", str(safe_hops), "-w", "1500", clean_host]
        else:
            cmd = ["traceroute", "-n", "-m", str(safe_hops), "-w", "1.5", clean_host]

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            shell=False,
            timeout=settings.traceroute_timeout_sec,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        hops = _parse_hops(combined, safe_hops)

        return TracerouteResult(
            host=clean_host,
            max_hops=safe_hops,
            hops=hops,
            completed=len(hops) > 0,
            error=None if hops else "Nenhum salto capturado ou comando indisponível no sistema.",
        ).model_dump()
    except subprocess.TimeoutExpired:
        return TracerouteResult(
            host=host,
            max_hops=max_hops,
            hops=[],
            completed=False,
            error="Tempo limite esgotado durante o traceroute.",
        ).model_dump()
    except Exception as exc:
        return TracerouteResult(
            host=host,
            max_hops=max_hops,
            hops=[],
            completed=False,
            error=str(exc),
        ).model_dump()


def trace_route_v6(host: str, max_hops: int = 15) -> dict:
    """Executa traceroute/tracert em IPv6 (-6) para mapear os saltos até o destino."""
    try:
        clean_host = validate_host(host)
        safe_hops = max(1, min(max_hops, 30))
        is_windows = platform.system().lower() == "windows"

        if is_windows:
            cmd = ["tracert", "-6", "-d", "-h", str(safe_hops), "-w", "1500", clean_host]
        else:
            cmd = ["traceroute", "-6", "-n", "-m", str(safe_hops), "-w", "1.5", clean_host]

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            shell=False,
            timeout=settings.traceroute_timeout_sec,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        hops = _parse_hops(combined, safe_hops)

        return TracerouteResult(
            host=clean_host,
            max_hops=safe_hops,
            hops=hops,
            completed=len(hops) > 0,
            error=None if hops else "Nenhum salto IPv6 capturado ou sem rota IPv6.",
        ).model_dump()
    except subprocess.TimeoutExpired:
        return TracerouteResult(
            host=host,
            max_hops=max_hops,
            hops=[],
            completed=False,
            error="Tempo limite esgotado durante o traceroute IPv6.",
        ).model_dump()
    except Exception as exc:
        return TracerouteResult(
            host=host,
            max_hops=max_hops,
            hops=[],
            completed=False,
            error=str(exc),
        ).model_dump()