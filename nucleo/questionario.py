"""
Questionário SUS aplicado dentro da plataforma (critério H3 — usabilidade).

Itens: versão em português do Brasil de Lourenço, Carmona e Lopes (2022),
"Translation and Cross-Cultural Adaptation of the System Usability Scale to
Brazilian Portuguese", Aquichan 22(2), e2228.

Cada resposta é anônima (só um código, ex.: P1) e é salva na pasta `feedback/`:
  - feedback/respostas_sus.csv  (uma linha por participante; formato aceito por
    experimentos/calcular_sus.py)
  - feedback/sus_<código>_<data>.pdf  (comprovante individual da resposta)
"""
from __future__ import annotations

import csv
import os
import re
import secrets
from datetime import datetime
from pathlib import Path

from .pdf_simples import DocumentoPDF

PASTA_FEEDBACK = Path(os.environ.get("PASTA_FEEDBACK", Path(__file__).resolve().parent.parent / "feedback"))
ARQUIVO_CSV = "respostas_sus.csv"

ITENS_SUS = [
    "Eu acho que gostaria de usar esse sistema frequentemente.",
    "Eu achei esse sistema desnecessariamente complexo.",
    "Eu achei esse sistema fácil de usar.",
    "Eu achei que precisaria de ajuda de uma pessoa técnica para ser capaz de usar esse sistema.",
    "Eu achei que as várias funções desse sistema foram bem integradas.",
    "Eu acho que o sistema apresenta muita inconsistência.",
    "Eu imagino que a maioria das pessoas pode aprender a usar esse sistema rapidamente.",
    "Eu achei esse sistema muito pesado para usar.",
    "Eu me senti muito seguro usando o sistema.",
    "Eu precisei aprender muitas coisas antes que pudesse utilizar esse sistema.",
]
ESCALA = {1: "Discordo totalmente", 2: "Discordo", 3: "Neutro", 4: "Concordo", 5: "Concordo totalmente"}
PERGUNTAS_ABERTAS = {
    "mais_facil": "O que foi mais fácil?",
    "mais_dificil": "O que foi mais difícil?",
    "usaria": "Você usaria esta ferramenta no trabalho ou nos estudos? Para quê?",
}
CAMPOS_CSV = ["participante", "data_hora"] + [f"q{i}" for i in range(1, 11)] + ["sus"] + list(PERGUNTAS_ABERTAS)


def pontuacao_sus(respostas: list[int]) -> float:
    if len(respostas) != 10 or any(r not in (1, 2, 3, 4, 5) for r in respostas):
        raise ValueError("São necessárias 10 respostas de 1 a 5.")
    impares = sum(respostas[i] - 1 for i in range(0, 10, 2))   # itens 1, 3, 5, 7, 9
    pares = sum(5 - respostas[i] for i in range(1, 10, 2))     # itens 2, 4, 6, 8, 10
    return (impares + pares) * 2.5


def normalizar_codigo(codigo: str) -> str:
    codigo = re.sub(r"[^A-Za-z0-9_-]", "", (codigo or "").strip().upper())
    return codigo or "SEM_CODIGO"


def codigos_existentes(pasta: Path = PASTA_FEEDBACK) -> list[str]:
    arquivo = pasta / ARQUIVO_CSV
    if not arquivo.exists():
        return []
    with open(arquivo, encoding="utf-8-sig", newline="") as f:
        return [linha["participante"] for linha in csv.DictReader(f)]


def proximo_codigo(pasta: Path = PASTA_FEEDBACK) -> str:
    """P1, P2, ... nesta máquina, mais um sufixo aleatório (ex.: P1-7F3A) para não haver
    códigos repetidos quando as respostas de computadores diferentes forem juntadas."""
    numeros = [int(m.group(1)) for c in codigos_existentes(pasta) if (m := re.match(r"P(\d+)", c))]
    return f"P{max(numeros, default=0) + 1}-{secrets.token_hex(2).upper()}"


def gerar_pdf(codigo: str, momento: datetime, respostas: list[int], sus: float,
              abertas: dict[str, str], caminho: Path, modelo: str | None = None) -> Path:
    doc = DocumentoPDF()
    doc.titulo("Questionário de usabilidade (SUS)")
    doc.texto(f"Participante: {codigo}    Data: {momento.strftime('%d/%m/%Y %H:%M')}"
              + (f"    Modelo: {modelo}" if modelo else ""))
    doc.texto("Plataforma de análise visual de dados com proteção de dados pessoais (TCC).", tamanho=9)
    doc.linha_horizontal()
    doc.texto("Escala: 1 = discordo totalmente ... 5 = concordo totalmente", tamanho=9)
    doc.espaco(4)
    for i, (item, r) in enumerate(zip(ITENS_SUS, respostas), 1):
        doc.texto(f"{i}. {item}", negrito=True)
        marcas = "   ".join(f"[{n}]" if n == r else f" {n} " for n in range(1, 6))
        doc.texto(f"Resposta: {marcas}   ({ESCALA[r]})", recuo=14)
        doc.espaco(3)
    doc.linha_horizontal()
    doc.texto(f"Pontuação SUS: {sus:.1f} de 100", tamanho=12, negrito=True)
    doc.texto("Cálculo: itens ímpares (resposta - 1) + itens pares (5 - resposta), soma x 2,5.", tamanho=9)
    doc.linha_horizontal()
    doc.texto("Comentários", tamanho=12, negrito=True)
    for chave, pergunta in PERGUNTAS_ABERTAS.items():
        doc.texto(pergunta, negrito=True)
        doc.texto(abertas.get(chave, "").strip() or "(sem resposta)", recuo=14)
        doc.espaco(3)
    doc.espaco(10)
    doc.texto("Resposta anônima: nenhum nome ou dado pessoal do participante foi registrado.", tamanho=8)
    return doc.salvar(caminho)


def salvar_resposta(codigo: str, respostas: list[int], abertas: dict[str, str] | None = None,
                    pasta: Path = PASTA_FEEDBACK, modelo: str | None = None) -> dict:
    """Calcula a pontuação, acrescenta uma linha ao CSV e gera o PDF individual."""
    abertas = abertas or {}
    codigo = normalizar_codigo(codigo)
    sus = pontuacao_sus(respostas)
    momento = datetime.now()
    pasta.mkdir(parents=True, exist_ok=True)

    arquivo_csv = pasta / ARQUIVO_CSV
    novo = not arquivo_csv.exists()
    with open(arquivo_csv, "a", encoding="utf-8-sig" if novo else "utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=CAMPOS_CSV)
        if novo:
            escritor.writeheader()
        linha = {"participante": codigo, "data_hora": momento.isoformat(timespec="seconds"), "sus": sus}
        linha.update({f"q{i}": r for i, r in enumerate(respostas, 1)})
        linha.update({k: " ".join(abertas.get(k, "").split()) for k in PERGUNTAS_ABERTAS})
        escritor.writerow(linha)

    pdf = gerar_pdf(codigo, momento, respostas, sus, abertas,
                    pasta / f"sus_{codigo}_{momento.strftime('%Y-%m-%d_%H%M%S')}.pdf", modelo)
    return {"codigo": codigo, "sus": sus, "csv": arquivo_csv, "pdf": pdf}
