import argparse
from datetime import datetime
import json
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from net_diag_agent.agent import run_diagnosis
from net_diag_agent.config import settings
from net_diag_agent.schemas import DiagnosisReport

console = Console()


def _save_reports(prompt: str, report: DiagnosisReport, tool_logs: list[dict]) -> tuple[Path, Path]:
    reports_dir: Path = settings.reports_dir
    reports_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = f"diagnostico_{timestamp}"
    md_path = reports_dir / f"{base_name}.md"
    json_path = reports_dir / f"{base_name}.json"

    md_lines = [
        "# Laudo Técnico de Diagnóstico de Rede",
        "",
        f"**Data/Hora:** {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        f"**Solicitação:** {prompt}",
        f"**Ferramentas executadas:** {', '.join(report.tools_executed) or 'Nenhuma'}",
        "",
        "## Resumo Executivo",
        report.summary,
        "",
        "## Achados e Evidências",
    ]

    if report.findings:
        for idx, item in enumerate(report.findings, start=1):
            md_lines.extend(
                [
                    f"### {idx}. {item.hypothesis} (Confiança: {item.confidence})",
                    f"- **Evidência:** {item.evidence}",
                    "",
                ]
            )
    else:
        md_lines.append("- Nenhum achado adicional registrado.")
        md_lines.append("")

    md_lines.append("## Próximos Passos — Nível 1 (N1)")
    for step in report.next_steps_n1:
        md_lines.append(f"- {step}")
    if not report.next_steps_n1:
        md_lines.append("- Nenhuma ação adicional exigida em N1.")
    md_lines.append("")

    md_lines.append("## Próximos Passos — Nível 2 / Escalonamento (N2)")
    for step in report.next_steps_n2:
        md_lines.append(f"- {step}")
    if not report.next_steps_n2:
        md_lines.append("- Sem necessidade de escalonamento no momento.")
    md_lines.append("")

    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    payload = {
        "timestamp": datetime.now().isoformat(),
        "prompt": prompt,
        "report": report.model_dump(),
        "tool_logs": tool_logs,
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return md_path, json_path


def _render_output(report: DiagnosisReport, tool_logs: list[dict], md_path: Path) -> None:
    if tool_logs:
        tools_table = Table(title="Ferramentas Executadas", show_header=True, header_style="bold cyan")
        tools_table.add_column("#", style="dim", width=4)
        tools_table.add_column("Ferramenta", style="bold")
        tools_table.add_column("Argumentos")
        tools_table.add_column("Status")

        for idx, entry in enumerate(tool_logs, start=1):
            res = entry.get("result", {})
            if isinstance(res, dict) and "success" in res:
                status = "[green]OK[/green]" if res["success"] else "[red]FALHA[/red]"
            elif isinstance(res, dict) and "is_open" in res:
                status = "[green]ABERTA[/green]" if res["is_open"] else "[yellow]FECHADA[/yellow]"
            elif isinstance(res, dict) and "completed" in res:
                status = "[green]CONCLUÍDA[/green]" if res["completed"] else "[red]INCOMPLETA[/red]"
            else:
                status = "[cyan]EXECUTADA[/cyan]"

            tools_table.add_row(
                str(idx),
                str(entry.get("tool", "")),
                json.dumps(entry.get("args", {}), ensure_ascii=False),
                status,
            )
        console.print(tools_table)

    console.print(Panel(report.summary, title="[bold green]Resumo Executivo[/bold green]", expand=False))

    if report.findings:
        for idx, f in enumerate(report.findings, start=1):
            console.print(
                Panel(
                    f"[bold]Evidência:[/bold] {f.evidence}\n[bold]Confiança:[/bold] {f.confidence}",
                    title=f"Achado {idx}: {f.hypothesis}",
                    expand=False,
                )
            )

    if report.next_steps_n1:
        console.print("\n[bold cyan]Próximos Passos (N1):[/bold cyan]")
        for step in report.next_steps_n1:
            console.print(f"  • {step}")

    if report.next_steps_n2:
        console.print("\n[bold yellow]Próximos Passos (N2 / Escalonamento):[/bold yellow]")
        for step in report.next_steps_n2:
            console.print(f"  • {step}")

    console.print(f"\n[dim]Relatório Markdown salvo em:[/dim] [bold]{md_path}[/bold]")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="netdiag",
        description="Agente autônomo de diagnóstico de rede com Tool Calling",
    )
    parser.add_argument(
        "prompt",
        nargs="?",
        help="Descrição do problema ou verificação de rede em linguagem natural",
    )
    args = parser.parse_args()

    prompt = args.prompt
    if not prompt:
        console.print("[bold cyan]NetDiag Agent[/bold cyan] — Descreva o diagnóstico de rede desejado:")
        prompt = console.input("> ").strip()

    if not prompt:
        console.print("[red]Nenhuma solicitação informada. Encerrando.[/red]")
        return

    with console.status("[bold cyan]Coletando evidências de rede e analisando...[/bold cyan]"):
        report, tool_logs = run_diagnosis(prompt)

    md_path, _ = _save_reports(prompt, report, tool_logs)
    _render_output(report, tool_logs, md_path)


if __name__ == "__main__":
    main()