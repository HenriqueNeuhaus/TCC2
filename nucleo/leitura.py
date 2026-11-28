"""Leitura de planilhas e fluxo padrão de proteção (usado pela interface e pelos experimentos)."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

import pandas as pd

from .deteccao import IDENTIFICADOR, MANTER, SENSIVEL, DeteccaoColuna, detectar
from .metadados import extrair_metadados
from .protecao import SessaoProtecao, aplicar_protecao, inferir_tipos


def limpar_nomes_colunas(df: pd.DataFrame) -> pd.DataFrame:
    """Remove espaços sobrando nos nomes das colunas ("Setor " -> "Setor"), comuns em planilhas
    reais e fonte frequente de erro no código gerado. Nomes que ficarem repetidos ganham sufixo."""
    novos, vistos = [], {}
    for c in df.columns:
        nome = re.sub(r"\s+", " ", str(c)).strip() or "Coluna"
        if nome in vistos:
            vistos[nome] += 1
            nome = f"{nome} ({vistos[nome]})"
        else:
            vistos[nome] = 1
        novos.append(nome)
    return df.set_axis(novos, axis=1)


def ler_planilha(conteudo: bytes, nome_arquivo: str) -> pd.DataFrame:
    """Lê CSV ou XLSX como TEXTO (preserva zeros à esquerda de CPF, CEP etc.)."""
    if nome_arquivo.lower().endswith((".xlsx", ".xlsm", ".xls")):
        return limpar_nomes_colunas(pd.read_excel(io.BytesIO(conteudo), dtype=str))
    for codificacao in ("utf-8-sig", "latin-1"):
        try:
            return limpar_nomes_colunas(pd.read_csv(io.BytesIO(conteudo), dtype=str, sep=None,
                                                    engine="python", encoding=codificacao,
                                                    keep_default_na=True))
        except UnicodeDecodeError:
            continue
    raise ValueError("Não foi possível ler o arquivo CSV.")


@dataclass
class DadosProtegidos:
    df: pd.DataFrame
    deteccoes: list[DeteccaoColuna]
    acoes: dict[str, str]
    colunas_sem_valores: set[str]
    metadados: dict


def proteger(df: pd.DataFrame, sessao: SessaoProtecao, acoes: dict[str, str] | None = None,
             deteccoes: list[DeteccaoColuna] | None = None) -> DadosProtegidos:
    deteccoes = deteccoes if deteccoes is not None else detectar(df)
    if acoes is None:
        acoes = {d.coluna: d.acao_sugerida for d in deteccoes}
    protegido = aplicar_protecao(df, acoes, sessao)
    # Colunas transformadas nunca têm valores enviados ao LLM. Quase-identificadores
    # mantidos (ex.: cargo, sexo) podem ter os RÓTULOS das categorias enviados, pois o
    # LLM não vê linhas, apenas a lista de categorias possíveis.
    transformadas = {c for c, a in acoes.items() if a != MANTER} & set(protegido.columns)
    # Identificadores e dados sensíveis MANTIDOS (ex.: nomes no modo de publicação) também
    # nunca têm valores enviados ao LLM: a decisão de publicar não muda o que o modelo recebe.
    pessoais_mantidas = {d.coluna for d in deteccoes
                         if d.categoria in (IDENTIFICADOR, SENSIVEL) and d.coluna in protegido.columns} \
        - transformadas
    sem_valores = transformadas | pessoais_mantidas
    protegido = inferir_tipos(protegido, sem_valores)
    metadados = extrair_metadados(protegido, sem_valores, pessoais_mantidas)
    return DadosProtegidos(protegido, deteccoes, acoes, sem_valores, metadados)


# ---------------------------------------------------------------------------
# Exportação da planilha protegida
# ---------------------------------------------------------------------------
def exportar_csv(df: pd.DataFrame) -> bytes:
    """CSV com ';' e BOM, que o Excel em português abre corretamente."""
    return df.to_csv(index=False, sep=";", date_format="%d/%m/%Y").encode("utf-8-sig")


def exportar_xlsx(df: pd.DataFrame, relatorio: pd.DataFrame | None = None) -> bytes:
    """Planilha Excel com os dados protegidos e, opcionalmente, uma aba com o que foi feito em cada coluna."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl", datetime_format="DD/MM/YYYY", date_format="DD/MM/YYYY") as w:
        df.to_excel(w, index=False, sheet_name="Dados protegidos")
        if relatorio is not None:
            relatorio.to_excel(w, index=False, sheet_name="Proteção aplicada")
        for ws in w.sheets.values():
            ws.freeze_panes = "A2"
            for coluna in ws.columns:
                largura = max(len(str(c.value)) if c.value is not None else 0 for c in coluna[:200])
                ws.column_dimensions[coluna[0].column_letter].width = max(10, min(60, largura + 2))
    return buffer.getvalue()
