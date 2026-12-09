from net_diag_agent import knowledge


def test_retrieve_runbook_context_dns_e_porta(tmp_path, monkeypatch):
    runbook = tmp_path / "dns-e-conectividade.md"
    runbook.write_text(
        "## Diagnóstico de DNS e Porta TCP\n"
        "Verifique resolução DNS e conectividade na porta TCP 443.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(knowledge, "RUNBOOKS_DIR", tmp_path)

    context, sources = knowledge.retrieve_runbook_context(
        "Falha na resolução DNS e porta TCP 443 fechada"
    )

    assert context
    assert "dns-e-conectividade.md" in sources


def test_retrieve_runbook_context_escalonamento_n1_n2(tmp_path, monkeypatch):
    runbook = tmp_path / "escalonamento-n1-n2.md"
    runbook.write_text(
        "## Critérios de Escalonamento N1 e N2\n"
        "Defina quando resolver em N1 ou escalar para N2.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(knowledge, "RUNBOOKS_DIR", tmp_path)

    context, sources = knowledge.retrieve_runbook_context(
        "Quando escalar para N2 ou resolver em N1?"
    )

    assert context
    assert "escalonamento-n1-n2.md" in sources


def test_retrieve_runbook_context_sem_match(tmp_path, monkeypatch):
    runbook = tmp_path / "dns-e-conectividade.md"
    runbook.write_text("## DNS\nApenas texto de exemplo.\n", encoding="utf-8")
    monkeypatch.setattr(knowledge, "RUNBOOKS_DIR", tmp_path)

    context, sources = knowledge.retrieve_runbook_context("xyzqwerty12345")

    assert context == ""
    assert sources == []