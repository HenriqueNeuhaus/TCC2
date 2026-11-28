"""
Motor de identificação e classificação de dados pessoais (OE1).

Abordagem determinística, replicável e auditável, combinando três estratégias:
  (a) padrões sintáticos (expressões regulares) aplicados aos VALORES;
  (b) validação por dígitos verificadores (CPF e CNPJ), para reduzir falsos positivos;
  (c) heurística sobre o NOME da coluna, para dados sem formato previsível
      (nomes próprios, endereços) e para quase-identificadores.

Nenhum modelo de linguagem é usado aqui: o dado pessoal nunca passa pelo LLM.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, asdict

import pandas as pd

# ---------------------------------------------------------------------------
# Categorias
# ---------------------------------------------------------------------------
IDENTIFICADOR = "identificador_direto"   # identifica o titular sozinho
SENSIVEL = "dado_sensivel"                # LGPD, Art. 5º, II
QUASE = "quase_identificador"             # identifica quando combinado
NENHUM = "nenhum"

ROTULOS_CATEGORIA = {
    IDENTIFICADOR: "Identificador direto",
    SENSIVEL: "Dado pessoal sensível",
    QUASE: "Quase-identificador",
    NENHUM: "Sem dado pessoal detectado",
}

# Ações possíveis (aplicadas em nucleo/protecao.py)
PSEUDONIMIZAR = "pseudonimizar"
MASCARAR = "mascarar"
GENERALIZAR = "generalizar"
REMOVER = "remover"
MANTER = "manter"
ID_ALEATORIO = "id_aleatorio"   # um identificador diferente em cada linha, sem vínculo entre elas
ACOES = [PSEUDONIMIZAR, ID_ALEATORIO, MASCARAR, GENERALIZAR, REMOVER, MANTER]

# Limiar mínimo de valores compatíveis com um padrão para rotular a coluna.
# Tolera valores nulos, em branco ou mal formatados.
LIMIAR_PADRAO = 0.6
TAMANHO_AMOSTRA = 1000


def normalizar_texto(texto: str) -> str:
    """minúsculas, sem acentos, separadores trocados por '_'."""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-zA-Z0-9]+", "_", texto.lower()).strip("_")
    return texto


# ---------------------------------------------------------------------------
# Validação por dígito verificador
# ---------------------------------------------------------------------------
def so_digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor))


def cpf_valido(valor) -> bool:
    d = so_digitos(valor)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        dv = (soma * 10) % 11 % 10
        if dv != int(d[n]):
            return False
    return True


def cnpj_valido(valor) -> bool:
    d = so_digitos(valor)
    if len(d) != 14 or d == d[0] * 14:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6] + pesos1
    for pesos, pos in ((pesos1, 12), (pesos2, 13)):
        soma = sum(int(d[i]) * pesos[i] for i in range(len(pesos)))
        resto = soma % 11
        dv = 0 if resto < 2 else 11 - resto
        if dv != int(d[pos]):
            return False
    return True


# ---------------------------------------------------------------------------
# Padrões sobre os valores
# ---------------------------------------------------------------------------
RE_CPF = re.compile(r"^\d{3}\.?\d{3}\.?\d{3}-?\d{2}$")
RE_CNPJ = re.compile(r"^\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}$")
RE_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
# DDD obrigatório, para não confundir com códigos internos de 8 dígitos
RE_TELEFONE = re.compile(r"^(\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}$")

# Padrões "fortes" (validados ou inequívocos) vencem o cabeçalho; os "fracos"
# (telefone, CEP) só valem quando o cabeçalho não indica outra coisa.
PADROES_FORTES = {"CPF", "CNPJ", "E-mail"}
RE_CEP = re.compile(r"^\d{5}-?\d{3}$")

# (nome, regex, validador, categoria, ação sugerida)
PADROES_VALOR = [
    ("CPF", RE_CPF, cpf_valido, IDENTIFICADOR, PSEUDONIMIZAR),
    ("CNPJ", RE_CNPJ, cnpj_valido, IDENTIFICADOR, PSEUDONIMIZAR),
    ("E-mail", RE_EMAIL, None, IDENTIFICADOR, PSEUDONIMIZAR),
    ("Telefone", RE_TELEFONE, None, IDENTIFICADOR, PSEUDONIMIZAR),
    ("CEP", RE_CEP, None, QUASE, GENERALIZAR),
]

# ---------------------------------------------------------------------------
# Heurística sobre o nome da coluna (já normalizado)
# A ordem importa: a primeira regra que casar vence.
# ---------------------------------------------------------------------------
PADROES_CABECALHO = [
    # ações afirmativas (cotas): antes da regra de sensíveis, pois "cota racial" contém "raca"
    (r"(cota|cotista|acao_afirmativa|reserva_de_vaga|modalidade_de_(ingresso|concorrencia|vaga)|"
     r"modalidade_vaga|ampla_concorrencia)", "Ação afirmativa", QUASE, MANTER),
    # sensíveis (LGPD, Art. 5º, II)
    (r"(raca|cor_pele|etnia|religi|saude|doenca|deficien|\bcid\b|laudo|orientacao_sexual|"
     r"partido|filiacao|sindica|biometr|genetic)", "Dado sensível", SENSIVEL, REMOVER),
    # identificadores diretos
    (r"(^|_)cpf($|_)", "CPF", IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(^|_)cnpj($|_)", "CNPJ", IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(^|_)(nis|pis|pasep|nit)($|_)", "NIS", IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(^|_)(rg|identidade|passaporte|cnh|titulo_eleitor|cns|sus)($|_)",
     "Documento", IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(e_?mail|correio_eletronico)", "E-mail", IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(telefone|celular|fone|whats|contato)", "Telefone", IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(endereco|logradouro|(^|_)rua($|_)|residencia|complemento)", "Endereço",
     IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(inscricao|(^|_)inscr($|_))", "Inscrição", IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(matricula|siape|registro_academico|(^|_)ra($|_)|prontuario)", "Matrícula",
     IDENTIFICADOR, PSEUDONIMIZAR),
    (r"(nome|name|servidor|aluno|discente|docente|estudante|titular|responsavel|"
     r"paciente|cliente|funcionario|colaborador)", "Nome", IDENTIFICADOR, PSEUDONIMIZAR),
    # situação socioeconômica: pode gerar estigmatização (Guia ANPD/CGU, cap. 5)
    (r"(renda|socioecon|vulnerab|composicao_familiar|cadunico|cad_unico)",
     "Dado socioeconômico", QUASE, REMOVER),
    # texto livre: pode conter nomes e outros dados sem formato previsível
    (r"(observ|coment|anotac|justificativ|descricao|historico|parecer|texto_livre|relato|motivo)",
     "Texto livre", QUASE, REMOVER),
    # quase-identificadores
    (r"(nascimento|data_nasc|dt_nasc|(^|_)nasc($|_)|birth)", "Data de nascimento",
     QUASE, GENERALIZAR),
    (r"(^|_)idade($|_)", "Idade", QUASE, GENERALIZAR),
    (r"(^|_)cep($|_)", "CEP", QUASE, GENERALIZAR),
    (r"(bairro)", "Bairro", QUASE, MANTER),
    (r"(^|_)(sexo|genero)($|_)", "Sexo/gênero", QUASE, MANTER),
    (r"(cargo|funcao|lotacao|setor|unidade)", "Cargo/lotação", QUASE, MANTER),
    (r"(admissao|ingresso|posse)", "Data de ingresso", QUASE, MANTER),
]


@dataclass
class DeteccaoColuna:
    coluna: str
    categoria: str          # IDENTIFICADOR, SENSIVEL, QUASE ou NENHUM
    tipo: str               # ex.: "CPF", "Nome"
    origem: str             # "valores", "cabeçalho" ou "-"
    proporcao: float        # fração da amostra compatível com o padrão (0 se pelo cabeçalho)
    acao_sugerida: str

    def como_dict(self) -> dict:
        return asdict(self)


def _amostra_texto(serie: pd.Series) -> pd.Series:
    s = serie.dropna()
    if pd.api.types.is_float_dtype(s):
        # CPF salvo como número no Excel: 12345678909.0 -> "12345678909"
        s = s[s == s.round()].astype("int64").astype(str)
    else:
        s = s.astype(str)
    s = s.str.strip()
    s = s[s != ""]
    if len(s) > TAMANHO_AMOSTRA:
        s = s.sample(TAMANHO_AMOSTRA, random_state=0)
    return s


def _por_valores(serie: pd.Series):
    amostra = _amostra_texto(serie)
    if amostra.empty:
        return None
    melhor = None
    for nome, regex, validador, categoria, acao in PADROES_VALOR:
        casa = amostra.str.match(regex)
        if nome == "CPF":
            # CPF salvo como número perde zeros à esquerda
            preenchida = amostra.where(~amostra.str.fullmatch(r"\d{9,10}"),
                                       amostra.str.zfill(11))
            casa = preenchida.str.match(regex)
            amostra_ok = preenchida[casa]
        else:
            amostra_ok = amostra[casa]
        if validador is not None:
            n_ok = sum(1 for v in amostra_ok.tolist() if validador(v))
        else:
            n_ok = int(casa.sum())
        proporcao = n_ok / len(amostra)
        if proporcao >= LIMIAR_PADRAO and (melhor is None or proporcao > melhor[0]):
            melhor = (proporcao, nome, categoria, acao)
    return melhor


def _por_cabecalho(coluna: str):
    nome = normalizar_texto(coluna)
    for padrao, tipo, categoria, acao in PADROES_CABECALHO:
        if re.search(padrao, nome):
            return tipo, categoria, acao
    return None


def detectar_coluna(coluna: str, serie: pd.Series) -> DeteccaoColuna:
    por_valor = _por_valores(serie)
    por_cab = _por_cabecalho(coluna)

    # Valores estruturados validados têm prioridade (mais confiáveis que o nome),
    # exceto quando o cabeçalho indica dado sensível.
    if por_cab and por_cab[1] == SENSIVEL:
        return DeteccaoColuna(coluna, SENSIVEL, por_cab[0], "cabeçalho", 0.0, por_cab[2])
    if por_valor:
        proporcao, tipo, categoria, acao = por_valor
        if tipo in PADROES_FORTES or por_cab is None or por_cab[0] == tipo:
            return DeteccaoColuna(coluna, categoria, tipo, "valores", round(proporcao, 3), acao)
    if por_cab:
        tipo, categoria, acao = por_cab
        return DeteccaoColuna(coluna, categoria, tipo, "cabeçalho", 0.0, acao)
    return DeteccaoColuna(coluna, NENHUM, "-", "-", 0.0, MANTER)


def detectar(df: pd.DataFrame) -> list[DeteccaoColuna]:
    """Classifica todas as colunas do DataFrame."""
    return [detectar_coluna(str(c), df[c]) for c in df.columns]


def contem_dado_pessoal(d: DeteccaoColuna) -> bool:
    return d.categoria in (IDENTIFICADOR, SENSIVEL)
