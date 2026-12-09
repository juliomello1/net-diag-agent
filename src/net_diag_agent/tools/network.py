import ipaddress
import platform
import re
import socket
import subprocess
import time
from net_diag_agent.config import settings
from net_diag_agent.schemas import DnsResult, PingResult

_HOST_PATTERN = re.compile(r"^[a-zA-Z0-9.:-]+$")


def validate_host(host: str) -> str:
    cleaned = host.strip().strip("[]")
    if not cleaned or len(cleaned) > 253 or not _HOST_PATTERN.match(cleaned):
        raise ValueError(f"Host ou IP inválido: '{host}'")
    return cleaned


def check_dns(host: str) -> dict:
    """Resolve um domínio ou valida um IP e mede o tempo de resposta em ms."""
    start = time.perf_counter()
    try:
        clean_host = validate_host(host)
        socket.setdefaulttimeout(settings.dns_timeout_sec)

        # Se já for um IP válido, não precisa de resolução de nome
        try:
            ipaddress.ip_address(clean_host)
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return DnsResult(
                host=clean_host,
                resolved_ips=[clean_host],
                latency_ms=elapsed_ms,
                success=True,
            ).model_dump()
        except ValueError:
            pass

        infos = socket.getaddrinfo(clean_host, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        ips = list(dict.fromkeys(info[4][0] for info in infos if info[4]))
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        return DnsResult(
            host=clean_host,
            resolved_ips=ips,
            latency_ms=elapsed_ms,
            success=len(ips) > 0,
            error=None if ips else "Nenhum endereço IP retornado pelo DNS.",
        ).model_dump()
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return DnsResult(
            host=host,
            resolved_ips=[],
            latency_ms=elapsed_ms,
            success=False,
            error=str(exc),
        ).model_dump()


def check_dns_v6(host: str) -> dict:
    """Verifica especificamente registros AAAA (IPv6) de um domínio ou valida um IPv6."""
    start = time.perf_counter()
    try:
        clean_host = validate_host(host)
        socket.setdefaulttimeout(settings.dns_timeout_sec)

        try:
            addr = ipaddress.ip_address(clean_host)
            is_v6 = addr.version == 6
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return {
                "host": clean_host,
                "supports_ipv6": is_v6,
                "ipv6_addresses": [clean_host] if is_v6 else [],
                "latency_ms": elapsed_ms,
                "success": is_v6,
                "error": None if is_v6 else "O endereço informado não é IPv6.",
            }
        except ValueError:
            pass

        infos = socket.getaddrinfo(clean_host, None, socket.AF_INET6, socket.SOCK_STREAM)
        ipv6_ips = list(dict.fromkeys(info[4][0] for info in infos if info[4]))
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        return {
            "host": clean_host,
            "supports_ipv6": len(ipv6_ips) > 0,
            "ipv6_addresses": ipv6_ips,
            "latency_ms": elapsed_ms,
            "success": len(ipv6_ips) > 0,
            "error": None if ipv6_ips else "Nenhum registro AAAA (IPv6) encontrado.",
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "host": host,
            "supports_ipv6": False,
            "ipv6_addresses": [],
            "latency_ms": elapsed_ms,
            "success": False,
            "error": str(exc),
        }


def _parse_ping_times(output: str) -> list[float]:
    # Captura valores como "time=14.2 ms", "tempo=15ms" ou "time<1ms"
    matches = re.findall(r"(?:time|tempo)[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", output, re.IGNORECASE)
    return [float(m.replace(",", ".")) for m in matches]


def ping_host(host: str, count: int = 4) -> dict:
    """Envia pacotes ICMP via ping e retorna perda de pacotes e latência (min/avg/max)."""
    try:
        clean_host = validate_host(host)
        safe_count = max(1, min(count, settings.max_ping_count))
        is_windows = platform.system().lower() == "windows"
        timeout_ms = int(settings.ping_timeout_sec * 1000)

        if is_windows:
            cmd = ["ping", "-n", str(safe_count), "-w", str(timeout_ms), clean_host]
        else:
            cmd = [
                "ping",
                "-c",
                str(safe_count),
                "-W",
                str(max(1, int(settings.ping_timeout_sec))),
                clean_host,
            ]

        total_timeout = safe_count * settings.ping_timeout_sec + 5.0
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            shell=False,
            timeout=total_timeout,
        )
        combined_output = f"{proc.stdout}\n{proc.stderr}"
        times = _parse_ping_times(combined_output)
        received = len(times)

        # Fallback caso o ping tenha respondido mas o regex não tenha capturado o tempo
        if received == 0 and proc.returncode == 0:
            received = safe_count

        loss_pct = round(((safe_count - received) / safe_count) * 100, 1)

        return PingResult(
            host=clean_host,
            packets_sent=safe_count,
            packets_received=received,
            packet_loss_pct=loss_pct,
            min_ms=round(min(times), 2) if times else None,
            avg_ms=round(sum(times) / len(times), 2) if times else None,
            max_ms=round(max(times), 2) if times else None,
            success=received > 0,
            error=None if received > 0 else "Sem resposta ICMP (host offline, bloqueio ICMP ou timeout).",
        ).model_dump()
    except subprocess.TimeoutExpired:
        return PingResult(
            host=host,
            packets_sent=count,
            packets_received=0,
            packet_loss_pct=100.0,
            success=False,
            error="Tempo limite esgotado durante a execução do ping.",
        ).model_dump()
    except Exception as exc:
        return PingResult(
            host=host,
            packets_sent=count,
            packets_received=0,
            packet_loss_pct=100.0,
            success=False,
            error=str(exc),
        ).model_dump()


def ping_host_v6(host: str, count: int = 4) -> dict:
    """Envia pacotes ICMPv6 (-6) e retorna perda de pacotes e latência (min/avg/max)."""
    try:
        clean_host = validate_host(host)
        safe_count = max(1, min(count, settings.max_ping_count))
        is_windows = platform.system().lower() == "windows"
        timeout_ms = int(settings.ping_timeout_sec * 1000)

        if is_windows:
            cmd = ["ping", "-6", "-n", str(safe_count), "-w", str(timeout_ms), clean_host]
        else:
            cmd = [
                "ping",
                "-6",
                "-c",
                str(safe_count),
                "-W",
                str(max(1, int(settings.ping_timeout_sec))),
                clean_host,
            ]

        total_timeout = safe_count * settings.ping_timeout_sec + 5.0
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            shell=False,
            timeout=total_timeout,
        )
        combined_output = f"{proc.stdout}\n{proc.stderr}"
        times = _parse_ping_times(combined_output)
        received = len(times)

        if received == 0 and proc.returncode == 0:
            received = safe_count

        loss_pct = round(((safe_count - received) / safe_count) * 100, 1)

        return PingResult(
            host=clean_host,
            packets_sent=safe_count,
            packets_received=received,
            packet_loss_pct=loss_pct,
            min_ms=round(min(times), 2) if times else None,
            avg_ms=round(sum(times) / len(times), 2) if times else None,
            max_ms=round(max(times), 2) if times else None,
            success=received > 0,
            error=None if received > 0 else "Sem resposta ICMPv6 (sem rota IPv6, host sem IPv6 ou bloqueio ICMPv6).",
        ).model_dump()
    except subprocess.TimeoutExpired:
        return PingResult(
            host=host,
            packets_sent=count,
            packets_received=0,
            packet_loss_pct=100.0,
            success=False,
            error="Tempo limite esgotado durante a execução do ping IPv6.",
        ).model_dump()
    except Exception as exc:
        return PingResult(
            host=host,
            packets_sent=count,
            packets_received=0,
            packet_loss_pct=100.0,
            success=False,
            error=str(exc),
        ).model_dump()