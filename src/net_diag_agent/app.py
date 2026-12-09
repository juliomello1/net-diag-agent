from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import streamlit as st
from net_diag_agent.agent import run_diagnosis
from net_diag_agent.cli import _save_reports
import streamlit as st
from net_diag_agent.agent import run_diagnosis
from net_diag_agent.cli import _save_reports

st.set_page_config(page_title="NetDiag Agent", page_icon="🌐", layout="wide")

st.title("NetDiag Agent — Diagnóstico de Rede com Tool Calling")
st.caption("Agente em Python + Gemini + Runbooks N1/N2 para investigação de conectividade e geração de laudos.")

prompt = st.text_area(
    "Descreva o problema ou verificação de rede:",
    placeholder="Ex.: Verifique DNS, ping com 4 pacotes e porta 443 para cloudflare.com; se houver falha, avalie escalonamento N2.",
    height=100,
)

if st.button("Executar Diagnóstico", type="primary"):
    if not prompt.strip():
        st.warning("Informe uma descrição ou alvo de rede antes de executar.")
    else:
        with st.spinner("Executando ferramentas de rede e consolidando laudo..."):
            report, tool_logs = run_diagnosis(prompt.strip())
            md_path, _ = _save_reports(prompt.strip(), report, tool_logs)

        st.subheader("Resumo Executivo")
        st.write(report.summary)

        if tool_logs:
            st.subheader("Ferramentas Executadas")
            st.json(tool_logs)

        if report.findings:
            st.subheader("Achados e Evidências")
            for idx, item in enumerate(report.findings, start=1):
                with st.expander(f"{idx}. {item.hypothesis} (Confiança: {item.confidence})", expanded=True):
                    st.write(f"**Evidência:** {item.evidence}")

        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Próximos Passos — Nível 1 (N1)")
            for step in report.next_steps_n1:
                st.markdown(f"- {step}")
        with col2:
            st.subheader("Próximos Passos — Nível 2 (N2)")
            for step in report.next_steps_n2:
                st.markdown(f"- {step}")

        st.download_button(
            label="Baixar Laudo em Markdown (.md)",
            data=md_path.read_text(encoding="utf-8"),
            file_name=md_path.name,
            mime="text/markdown",
        )