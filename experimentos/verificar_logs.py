"""
Experimento H2 — isolamento: verifica se ALGUM valor original de dado pessoal
aparece no conteúdo enviado ao modelo de linguagem (logs/payloads.jsonl).

Para cada planilha em dados/rotulos.json, coleta os valores originais das colunas
rotuladas como identificador direto ou dado sensível (com e sem pontuação) e
procura cada um deles em cada requisição registrada.

Uso:
    python experimentos/verificar_logs.py
    python experimentos/verificar_logs.py --log logs/payloads.jsonl --minimo 4
Meta H2: 0 requisições com valores originais.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from nucleo.leitura import ler_planilha  # noqa: E402

POSITIVAS = {"identificador_direto", "dado_sensivel"}
VALORES_GENERICOS = {"sim", "não", "nao", "s", "n", "true", "false"}


def valores_sensiveis(pasta: Path, minimo: int) -> dict[str, str]:
    """{valor: 'arquivo/coluna'} — valores originais que não podem aparecer nos logs."""
    rotulos = json.loads((pasta / "rotulos.json").read_text(encoding="utf-8"))
    valores = {}
    for arquivo, cols in rotulos.items():
        df = ler_planilha((pasta / arquivo).read_bytes(), arquivo)
        for coluna, categoria in cols.items():
            if categoria not in POSITIVAS or coluna not in df.columns:
                continue
            for v in df[coluna].dropna().astype(str):
                v = v.strip()
                if len(v) >= minimo and v.lower() not in VALORES_GENERICOS:
                    valores[v] = f"{arquivo}/{coluna}"
                # forma só com dígitos (ex.: CPF sem pontuação). Exige 7+ dígitos para
                # não confundir com números comuns que aparecem nas estatísticas.
                digitos = re.sub(r"\D", "", v)
                if len(digitos) >= 7 and len(digitos) >= 0.7 * len(re.sub(r"\s", "", v)):
                    valores[digitos] = f"{arquivo}/{coluna}"
    return valores


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=str(RAIZ / "logs" / "payloads.jsonl"))
    ap.add_argument("--dados", default=str(RAIZ / "dados"))
    ap.add_argument("--minimo", type=int, default=4, help="tamanho mínimo do valor procurado")
    a = ap.parse_args()

    log = Path(a.log)
    if not log.exists():
        print(f"Arquivo de log não encontrado: {log}. Use a plataforma ou rode avaliar_codigo.py antes.")
        return
    valores = valores_sensiveis(Path(a.dados), a.minimo)
    requisicoes = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    vazamentos = []
    for i, req in enumerate(requisicoes, 1):
        texto = json.dumps(req["payload"], ensure_ascii=False)
        achados = [(v, origem) for v, origem in valores.items() if v in texto]
        if achados:
            vazamentos.append({"requisicao": i, "momento": req.get("momento"), "achados": achados[:10]})
    print(f"Requisições analisadas: {len(requisicoes)}")
    print(f"Valores pessoais originais procurados: {len(valores)}")
    print(f"Requisições com algum valor original: {len(vazamentos)}")
    print("Meta H2 (0 requisições com valores originais):", "ATINGIDA" if not vazamentos else "NÃO ATINGIDA")
    for v in vazamentos[:20]:
        print(" -", v)
    print("\nObs.: os valores das planilhas atuais em dados/ são comparados com TODO o log. "
          "Se você gerou novas planilhas depois de testar, apague logs/payloads.jsonl e repita os testes.")


if __name__ == "__main__":
    main()
