import time
from google import genai
from google.genai import types
from google.genai.errors import ServerError
from net_diag_agent.config import settings
from net_diag_agent.knowledge import retrieve_runbook_context
from net_diag_agent.schemas import DiagnosisReport
from net_diag_agent.tools.connectivity import (
    check_tcp_port,
    check_tcp_port_v6,
    trace_route,
    trace_route_v6,
)
from net_diag_agent.tools.network import (
    check_dns,
    check_dns_v6,
    ping_host,
    ping_host_v6,
)

SYSTEM_INSTRUCTION = """
Você é um especialista sênior em diagnóstico de redes e suporte técnico (Service Desk N1/N2).
Seu trabalho é investigar problemas de conectividade, latência, resolução de nomes, portas e rotas
usando exclusivamente as ferramentas disponíveis.

Regras obrigatórias:
1. Colete evidências reais com as ferramentas antes de tirar conclusões.
2. Nunca invente IPs, latências, perda de pacotes, portas abertas/fechadas ou saltos de rota.
3. Se uma ferramenta retornar erro ou timeout, registre isso como evidência objetiva.
4. O campo 'hypothesis' deve refletir fielmente o resultado real da evidência: use títulos de falha ou bloqueio apenas quando o teste realmente falhar ou estiver bloqueado; quando o teste for bem-sucedido, descreva o estado confirmado/saudável (ex.: "Resolução DNS funcional", "Conectividade ICMP estável", "Porta TCP 443 acessível").
5. Diferencie claramente falhas de DNS, alcançabilidade (ICMP/ping), bloqueio/serviço em porta TCP e roteamento/saltos.
6. Em testes IPv6, diferencie claramente se o domínio não possui registro AAAA, se a porta TCP IPv6 está aberta/fechada ou se o ICMPv6/rota IPv6 falhou por ausência de rota/firewall.
7. Ao concluir a investigação, responda estritamente no formato estruturado solicitado (DiagnosisReport), em português claro e técnico.
"""


def _build_client() -> genai.Client:
    if not settings.gemini_api_key:
        raise RuntimeError(
            "GEMINI_API_KEY não encontrada. Configure a variável no arquivo .env antes de rodar o agente."
        )
    return genai.Client(api_key=settings.gemini_api_key)


def _generate_with_retry(
    client: genai.Client,
    *,
    model: str,
    contents: list[types.Content],
    config: types.GenerateContentConfig,
    max_attempts: int = 4,
    base_delay: float = 1.5,
):
    """Chama generate_content com nova tentativa em caso de sobrecarga temporária (503)."""
    for attempt in range(1, max_attempts + 1):
        try:
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except ServerError as exc:
            is_retryable = getattr(exc, "code", None) in (429, 500, 502, 503, 504)
            if not is_retryable or attempt == max_attempts:
                raise
            time.sleep(base_delay * (2 ** (attempt - 1)))


def run_diagnosis(prompt: str) -> tuple[DiagnosisReport, list[dict]]:
    """Executa o loop do agente com tool calling e retorna o laudo estruturado e o log das chamadas."""
    client = _build_client()

    tools_map = {
        "check_dns": check_dns,
        "check_dns_v6": check_dns_v6,
        "ping_host": ping_host,
        "ping_host_v6": ping_host_v6,
        "check_tcp_port": check_tcp_port,
        "check_tcp_port_v6": check_tcp_port_v6,
        "trace_route": trace_route,
        "trace_route_v6": trace_route_v6,
    }

    tool_declarations = list(tools_map.values())
    tools_executed: list[str] = []
    tool_logs: list[dict] = []

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=tool_declarations,
        temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(
            disable=True,
        ),
    )

    contents: list[types.Content] = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)],
        )
    ]

    for _ in range(settings.max_agent_iterations):
        response = _generate_with_retry(
            client,
            model=settings.gemini_model,
            contents=contents,
            config=config,
        )

        candidate = response.candidates[0] if response.candidates else None
        if not candidate or not candidate.content:
            break

        model_content = candidate.content
        contents.append(model_content)

        function_calls = [
            part.function_call
            for part in model_content.parts
            if part.function_call is not None
        ]

        # Se o modelo não pediu novas ferramentas, encerramos o loop de coleta
        if not function_calls:
            break

        response_parts: list[types.Part] = []
        for fn_call in function_calls:
            fn_name = fn_call.name
            fn_args = dict(fn_call.args) if fn_call.args else {}

            tools_executed.append(fn_name)

            func = tools_map.get(fn_name)
            if func is None:
                result = {"error": f"Ferramenta desconhecida: {fn_name}"}
            else:
                try:
                    result = func(**fn_args)
                except Exception as exc:
                    result = {"error": f"Falha ao executar '{fn_name}': {str(exc)}"}

            tool_logs.append(
                {
                    "tool": fn_name,
                    "args": fn_args,
                    "result": result,
                }
            )

            response_parts.append(
                types.Part.from_function_response(
                    name=fn_name,
                    response={"result": result},
                )
            )

        contents.append(types.Content(role="user", parts=response_parts))

    # Solicita a consolidação final estritamente no schema DiagnosisReport com runbooks
    runbook_context, _ = retrieve_runbook_context(prompt)
    runbook_block = (
        f"\n\nProcedimentos operacionais (Runbooks) aplicáveis:\n{runbook_context}"
        if runbook_context
        else ""
    )

    evidence_context = (
        "Com base exclusivamente nas evidências coletadas na conversa acima "
        "e seguindo as diretrizes dos runbooks abaixo quando aplicáveis, "
        f"gere o laudo técnico final estruturado.{runbook_block}"
    )
    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=evidence_context)],
        )
    )

    structured_response = _generate_with_retry(
        client,
        model=settings.gemini_model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=DiagnosisReport,
        ),
    )

    if structured_response.parsed:
        report = structured_response.parsed
        if not isinstance(report, DiagnosisReport):
            report = DiagnosisReport.model_validate(structured_response.parsed)
    else:
        report = DiagnosisReport.model_validate_json(structured_response.text or "{}")

    if not report.tools_executed and tools_executed:
        report.tools_executed = tools_executed

    return report, tool_logs