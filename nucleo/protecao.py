"""
Motor de proteção (OE2): pseudonimização, mascaramento, generalização e remoção.

Enquadramento: pseudonimização (LGPD, Art. 13, §4º). Os identificadores diretos
são substituídos por HMAC-SHA256 com uma chave aleatória criada a cada sessão,
mantida só em memória e descartada ao fim. Sem a chave, não é possível montar
tabelas pré-computadas nem testar por força bruta o espaço de CPFs.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import unicodedata
from datetime import date

import pandas as pd

from .deteccao import (
    GENERALIZAR, ID_ALEATORIO, MANTER, MASCARAR, PSEUDONIMIZAR, REMOVER, cpf_valido, so_digitos,
)

FAIXAS_ETARIAS = [(0, 17, "0-17"), (18, 24, "18-24"), (25, 34, "25-34"), (35, 44, "35-44"),
                  (45, 54, "45-54"), (55, 64, "55-64"), (65, 200, "65+")]


class SessaoProtecao:
    """Guarda a chave da sessão. Uma nova instância = uma nova chave."""

    def __init__(self, chave: bytes | None = None):
        self._chave = chave if chave is not None else secrets.token_bytes(32)

    # -- pseudonimização ----------------------------------------------------
    def pseudonimo(self, valor, prefixo: str = "ID") -> str:
        normalizado = _normalizar_identificador(valor)
        digest = hmac.new(self._chave, normalizado.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{prefixo}_{digest[:12]}"

    def descartar(self):
        self._chave = None


def _normalizar_identificador(valor) -> str:
    """Mesma pessoa -> mesmo pseudônimo, mesmo com formatação diferente."""
    texto = str(valor).strip()
    digitos = so_digitos(texto)
    # documentos/telefones: compara só os dígitos (123.456.789-09 == 12345678909)
    if digitos and len(digitos) >= 8 and len(digitos) >= 0.7 * len(re.sub(r"\s", "", texto)):
        return digitos.lstrip("0") or "0"
    # nomes e textos: ignora acentos, maiúsculas/minúsculas e espaços extras
    # ("José  da Silva" == "JOSE DA SILVA")
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento).upper()


# -- mascaramento -----------------------------------------------------------
def mascarar_valor(valor) -> str:
    texto = str(valor).strip()
    if "@" in texto:                                  # e-mail: mantém só o domínio
        return "***@" + texto.split("@", 1)[1].lower()
    digitos = so_digitos(texto)
    # CPF: padrão de descaracterização do Guia ANPD/CGU (2026): oculta os três primeiros
    # e os dois últimos dígitos -> ***.456.789-**
    if len(digitos) in (9, 10, 11) and cpf_valido(digitos.zfill(11)):
        d = digitos.zfill(11)
        return f"***.{d[3:6]}.{d[6:9]}-**"
    if 10 <= len(digitos) <= 13 and not ("." in texto and "-" in texto):  # telefone: só o DDD
        ddd = digitos[-11:-9] if len(digitos) >= 11 else digitos[-10:-8]
        return f"({ddd}) *****-****"
    return "*" * min(len(texto), 8)


# -- generalização ----------------------------------------------------------
def faixa_etaria(idade) -> str | None:
    if idade is None or pd.isna(idade):
        return None
    idade = int(idade)
    for ini, fim, rotulo in FAIXAS_ETARIAS:
        if ini <= idade <= fim:
            return rotulo
    return None


def _idade_em(nascimento: pd.Timestamp, referencia: date) -> float | None:
    if pd.isna(nascimento):
        return None
    return referencia.year - nascimento.year - (
        (referencia.month, referencia.day) < (nascimento.month, nascimento.day))


def generalizar_serie(serie: pd.Series, referencia: date | None = None) -> pd.Series:
    referencia = referencia or date.today()
    s = serie
    texto = s.dropna().astype(str).str.strip()
    # CEP -> 5 primeiros dígitos
    if len(texto) and texto.str.fullmatch(r"\d{5}-?\d{3}").mean() >= 0.6:
        return s.map(lambda v: None if pd.isna(v) or not str(v).strip()
                     else so_digitos(v)[:5] + "-***")
    # idade numérica -> faixa
    numeros = pd.to_numeric(s, errors="coerce")
    if numeros.notna().sum() >= 0.6 * max(1, s.notna().sum()) and numeros.dropna().between(0, 130).all():
        return numeros.map(faixa_etaria)
    # data (ex.: nascimento) -> faixa etária
    iso = texto.str.match(r"\d{4}-\d{2}-\d{2}").mean() >= 0.6 if len(texto) else False
    datas = pd.to_datetime(s, errors="coerce", dayfirst=not iso, format="ISO8601" if iso else None)
    if datas.notna().sum() >= 0.6 * max(1, s.notna().sum()):
        return datas.map(lambda d: faixa_etaria(_idade_em(d, referencia)))
    # sem regra de generalização conhecida: suprime o valor
    return s.map(lambda v: None if pd.isna(v) else "***")


# -- aplicação --------------------------------------------------------------
def aplicar_protecao(df: pd.DataFrame, acoes: dict[str, str], sessao: SessaoProtecao,
                     referencia: date | None = None) -> pd.DataFrame:
    """Devolve um NOVO DataFrame protegido. `acoes` = {coluna: ação}."""
    protegido = df.copy()
    for coluna, acao in acoes.items():
        if coluna not in protegido.columns or acao == MANTER:
            continue
        if acao == REMOVER:
            protegido = protegido.drop(columns=[coluna])
        elif acao == PSEUDONIMIZAR:
            protegido[coluna] = protegido[coluna].map(
                lambda v: None if pd.isna(v) or not str(v).strip() else sessao.pseudonimo(v))
        elif acao == ID_ALEATORIO:
            # Cada célula recebe um identificador aleatório próprio: valores iguais em linhas
            # diferentes ficam DIFERENTES. Impede vincular linhas da mesma pessoa (e a análise
            # de frequência dos valores), mas não permite contar pessoas distintas.
            vistos: set[str] = set()

            def _novo_id(v):
                if pd.isna(v) or not str(v).strip():
                    return None
                while True:
                    ident = "ID_" + secrets.token_hex(6)
                    if ident not in vistos:
                        vistos.add(ident)
                        return ident

            protegido[coluna] = protegido[coluna].map(_novo_id)
        elif acao == MASCARAR:
            protegido[coluna] = protegido[coluna].map(
                lambda v: None if pd.isna(v) or not str(v).strip() else mascarar_valor(v))
        elif acao == GENERALIZAR:
            protegido[coluna] = generalizar_serie(protegido[coluna], referencia)
        else:
            raise ValueError(f"Ação desconhecida: {acao}")
    return protegido


def inferir_tipos(df: pd.DataFrame, colunas_protegidas: set[str]) -> pd.DataFrame:
    """Planilhas são lidas como texto (para não perder zeros de CPF).
    Depois da proteção, converte para número as colunas não protegidas que forem numéricas."""
    saida = df.copy()
    for c in saida.columns:
        if c in colunas_protegidas:
            continue
        s = saida[c]
        if pd.api.types.is_numeric_dtype(s):
            continue
        texto = s.dropna().astype(str).str.strip()
        texto = texto[texto != ""]
        if texto.empty:
            continue
        # códigos (protocolo, processo...): só dígitos, com zero à esquerda ou 9+ dígitos -> continuam texto
        if texto.str.fullmatch(r"\d+").all() and (texto.str.startswith("0").any() or texto.str.len().median() >= 9):
            continue
        # aceita vírgula decimal brasileira
        tentativa = pd.to_numeric(texto.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
                                  if texto.str.contains(",").any() else texto, errors="coerce")
        if texto.str.fullmatch(r"\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2})?").mean() >= 0.95:
            # datas (dd/mm/aaaa, aaaa-mm-dd ou como o Excel exporta) -> datetime
            if texto.iloc[0].count("/"):
                saida[c] = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
            else:
                saida[c] = pd.to_datetime(s.astype(str).str.slice(0, 10), format="%Y-%m-%d", errors="coerce")
            continue
        if tentativa.notna().mean() >= 0.95:
            convertido = s.astype(str).str.strip()
            if texto.str.contains(",").any():
                convertido = convertido.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
            saida[c] = pd.to_numeric(convertido.replace({"": None, "nan": None, "None": None}), errors="coerce")
    return saida
