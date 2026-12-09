from typing import Literal
from pydantic import BaseModel, Field


class DnsResult(BaseModel):
    host: str
    resolved_ips: list[str] = Field(default_factory=list)
    latency_ms: float | None = None
    success: bool
    error: str | None = None


class PingResult(BaseModel):
    host: str
    packets_sent: int
    packets_received: int
    packet_loss_pct: float
    min_ms: float | None = None
    avg_ms: float | None = None
    max_ms: float | None = None
    success: bool
    error: str | None = None


class TcpPortResult(BaseModel):
    host: str
    port: int
    is_open: bool
    latency_ms: float | None = None
    error: str | None = None


class TracerouteHop(BaseModel):
    hop: int
    target: str
    latency_ms: float | None = None


class TracerouteResult(BaseModel):
    host: str
    max_hops: int
    hops: list[TracerouteHop] = Field(default_factory=list)
    completed: bool
    error: str | None = None


class Finding(BaseModel):
    hypothesis: str
    evidence: str
    confidence: Literal["baixa", "media", "alta"]


class DiagnosisReport(BaseModel):
    summary: str
    tools_executed: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    next_steps_n1: list[str] = Field(default_factory=list)
    next_steps_n2: list[str] = Field(default_factory=list)