"""
Execução restrita do código gerado (OE4 — segurança).

O código já validado (nucleo/validador.py) roda em um PROCESSO SEPARADO
(nucleo/sandbox.py), com:
  - acesso apenas ao DataFrame pseudonimizado (`df`) e às bibliotecas pd, np, px, go;
  - conjunto reduzido de funções embutidas e importação restrita;
  - limite de tempo (o processo é encerrado se estourar).
Devolve o gráfico em JSON e os dados efetivamente plotados (usados na avaliação
de correção do critério H3).
"""
from __future__ import annotations

import json
import os
import pickle
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

TEMPO_LIMITE_PADRAO = 30  # segundos
SANDBOX = Path(__file__).resolve().parent / "sandbox.py"


@dataclass
class ResultadoExecucao:
    ok: bool
    fig_json: str | None = None
    tracos: list = field(default_factory=list)
    erro: str | None = None


def executar_codigo(codigo: str, df, tempo_limite: float = TEMPO_LIMITE_PADRAO) -> ResultadoExecucao:
    ambiente = dict(os.environ)
    ambiente["PYTHONPATH"] = os.pathsep.join(p for p in sys.path if p)
    ambiente["PYTHONIOENCODING"] = "utf-8"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no Windows, não abre janela de console
    try:
        proc = subprocess.run([sys.executable, str(SANDBOX)], input=pickle.dumps((codigo, df.copy())),
                              capture_output=True, timeout=tempo_limite, env=ambiente,
                              cwd=str(SANDBOX.parent), creationflags=flags)
    except subprocess.TimeoutExpired:
        return ResultadoExecucao(False, erro=f"Tempo limite de {tempo_limite:.0f} s excedido.")
    try:
        dados = json.loads(proc.stdout.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        detalhe = proc.stderr.decode("utf-8", "ignore").strip().splitlines()[-1:] or ["sem detalhes"]
        return ResultadoExecucao(False, erro="Falha no processo de execução: " + detalhe[0])
    return ResultadoExecucao(dados.get("ok", False), dados.get("fig_json"),
                             dados.get("tracos") or [], dados.get("erro"))
