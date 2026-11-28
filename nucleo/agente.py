"""
Agente de IA analista (OE3).

Fluxo (inspirado no ciclo raciocinar-agir do ReAct, simplificado):
  1. monta o prompt com instruções + METADADOS do DataFrame protegido + pedido;
  2. o LLM local devolve um bloco de código Python/Plotly;
  3. o código é validado (AST) e executado em processo isolado;
  4. se falhar, o erro volta ao LLM para autocorreção (tentativas limitadas).
"""
from __future__ import annotations

import difflib
import json
import re
import time
from dataclasses import dataclass, field

from .executor import ResultadoExecucao, executar_codigo
from .validador import sanear_codigo, validar_codigo

MAX_TENTATIVAS = 3

INSTRUCOES = """Você é um analista de dados que escreve código Python para gerar gráficos.
Regras obrigatórias:
1. Já existe um DataFrame pandas chamado `df`. NÃO leia arquivos e NÃO crie dados fictícios.
2. Já estão disponíveis: `pd` (pandas), `np` (numpy), `px` (plotly.express), `go` (plotly.graph_objects).
   Não importe nenhum outro módulo.
3. O gráfico final DEVE ser atribuído à variável `fig` (uma figura Plotly). Não chame fig.show().
4. Use SOMENTE as colunas listadas nos metadados, com os nomes exatamente como aparecem.
5. Colunas protegidas contêm pseudônimos (ex.: ID_3fa9...). Use-as só para contar ou agrupar,
   nunca tente revelar o valor original.
6. Títulos e rótulos dos eixos em português.
7. Responda APENAS com um bloco ```python ... ``` contendo o código, sem explicações."""

# Versão 2 (após a primeira rodada de experimentos): regras gerais de agregação,
# motivadas pelos padrões de erro observados (gráficos sem agregação, uso de coluna
# protegida no eixo y, conversão indevida de categorias já generalizadas).
REGRAS_V2 = """
7. Perguntas de QUANTIDADE ("quantos", "quantidade", "número de", "distribuição") exigem contagem:
   agregue antes de plotar, por exemplo t = df.groupby('<coluna>').size().reset_index(name='Quantidade').
   Nunca coloque no eixo y uma coluna de texto ou uma coluna protegida.
8. Para MÉDIA, SOMA ou outra estatística por categoria, calcule explicitamente com
   df.groupby('<coluna>')['<valor>'].mean() (ou .sum()) e plote o resultado agregado.
   Não deixe o gráfico empilhar os valores individuais.
9. Use as categorias exatamente como aparecem nos metadados. Se uma coluna já traz faixas
    (ex.: "18-24"), agrupe por ela diretamente, sem convertê-la.
10. Faça um único gráfico que responda somente ao pedido. Defina títulos e rótulos com
    fig.update_layout(...), não como argumentos de go.Bar ou go.Scatter."""

PROMPTS = {"v1": INSTRUCOES, "v2": INSTRUCOES.replace(
    "7. Responda APENAS", REGRAS_V2.strip("\n") + "\n11. Responda APENAS")}
PROMPT_PADRAO = "v2"


def montar_mensagens(metadados: dict, pedido: str, versao_prompt: str = PROMPT_PADRAO) -> list[dict]:
    contexto = ("Metadados do DataFrame `df` (não há valores individuais):\n"
                + json.dumps(metadados, ensure_ascii=False, indent=1))
    return [
        {"role": "system", "content": PROMPTS[versao_prompt]},
        {"role": "user", "content": f"{contexto}\n\nPedido do usuário: {pedido}"},
    ]


def _colunas_sem_valores(metadados: dict) -> set[str]:
    """Colunas cujos valores o modelo não conhece (não vieram como categorias nos metadados)."""
    return {c["nome"] for c in metadados.get("colunas", []) if "categorias" not in c}


def explicar_erro(erro: str, codigo: str, df, metadados: dict, codigo_anterior: str | None = None) -> str:
    """Prepara a mensagem de erro que volta ao LLM na autocorreção.

    1. Privacidade: trechos entre aspas que sejam VALORES de colunas cujos valores o modelo não
       conhece (ex.: um nome que apareceu em "could not convert string to float: 'Ana Silva'")
       são ocultados. Nomes de colunas e textos escritos pelo próprio modelo são mantidos.
    2. Dica de coluna: se o erro cita uma coluna que não existe, informa o nome exato mais
       parecido (ex.: 'Setor ' com espaço no final), pois só a mensagem KeyError não basta.
    3. Repetição: avisa quando o modelo devolve o mesmo código da tentativa anterior.
    """
    colunas = [str(c) for c in df.columns]
    ocultar = set()
    for c in _colunas_sem_valores(metadados):
        if c in df.columns:
            ocultar |= {str(v).strip() for v in df[c].dropna().unique()[:100000]}

    def _trocar(m):
        trecho = m.group(2)
        if trecho in colunas or trecho in codigo or trecho.strip() not in ocultar:
            return m.group(0)
        return f"{m.group(1)}<valor oculto>{m.group(1)}"

    texto = re.sub(r"(['\"])(.{1,200}?)\1", _trocar, erro)[:800]

    dicas = []
    citadas = re.findall(r"KeyError: ['\"](.+?)['\"]", texto) + \
        re.findall(r"[Cc]olumn[s]? ['\"]?\[?['\"](.+?)['\"]", texto)
    for nome in dict.fromkeys(citadas):
        if nome in colunas:
            continue
        normal = {re.sub(r"\s+", " ", c).strip().lower(): c for c in colunas}
        exata = normal.get(re.sub(r"\s+", " ", nome).strip().lower())
        parecidas = [exata] if exata else difflib.get_close_matches(nome, colunas, n=1, cutoff=0.6)
        if parecidas:
            dicas.append(f"A coluna '{nome}' não existe. O nome exato é {parecidas[0]!r} "
                         f"(copie exatamente, inclusive espaços e acentos): df[{parecidas[0]!r}].")
        else:
            dicas.append(f"A coluna '{nome}' não existe. Colunas disponíveis: {colunas!r}.")
    agregacao_sem_coluna = re.search(
        r"groupby\([^()]*\)\s*\.\s*(mean|sum|median|max|min|std)\s*\(", codigo)
    if agregacao_sem_coluna and re.search(r"does not support|could not convert|agg function failed|"
                                          r"unsupported operand|no numeric", texto, re.I):
        f = agregacao_sem_coluna.group(1)
        dicas.append(f"Você aplicou .{f}() à tabela inteira, que tem colunas de texto. Selecione a coluna "
                     f"numérica antes da agregação, assim: df.groupby('coluna_do_grupo')['coluna_numérica']"
                     f".{f}().reset_index(name='resultado').")
    if "reset_index() got an unexpected keyword argument 'name'" in texto:
        dicas.append("reset_index(name=...) só existe para uma coluna (Series). Selecione a coluna antes de "
                     "agregar (df.groupby('g')['col'].mean()) ou use .reset_index() sem name.")
    if codigo_anterior is not None and codigo.strip() == codigo_anterior.strip():
        dicas.append("Você repetiu exatamente o mesmo código da tentativa anterior. Mude o código para "
                     "resolver o erro.")
    return texto + ("\n\nDicas:\n- " + "\n- ".join(dicas) if dicas else "")


def colunas_usadas(codigo: str, colunas) -> list[str]:
    """Colunas da planilha citadas no código gerado (textos entre aspas iguais a um nome de coluna),
    na ordem em que aparecem. Mostradas ao usuário para que ele perceba quando a IA usou uma
    coluna diferente da que foi pedida (ex.: pediu "desconto" e o gráfico usa "Coeficiente")."""
    import ast
    nomes = {str(c) for c in colunas}
    try:
        arvore = ast.parse(codigo)
    except SyntaxError:
        return []
    primeira = {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and no.value in nomes:
            posicao = (getattr(no, "lineno", 0), getattr(no, "col_offset", 0))
            primeira[no.value] = min(primeira.get(no.value, posicao), posicao)
    return sorted(primeira, key=primeira.get)


def extrair_codigo(resposta: str) -> str:
    blocos = re.findall(r"```(?:python|py)?\s*\n(.*?)```", resposta, flags=re.S | re.I)
    if blocos:
        return max(blocos, key=len).strip()
    return resposta.strip()


@dataclass
class Tentativa:
    codigo: str
    problemas: list[str] = field(default_factory=list)
    ajustes: list[str] = field(default_factory=list)
    erro_execucao: str | None = None


@dataclass
class RespostaAgente:
    sucesso: bool
    resultado: ResultadoExecucao | None
    tentativas: list[Tentativa]
    segundos: float

    @property
    def codigo_final(self) -> str | None:
        return self.tentativas[-1].codigo if self.tentativas else None


class AgenteAnalista:
    def __init__(self, cliente_llm, max_tentativas: int = MAX_TENTATIVAS, tempo_limite: float = 30,
                 versao_prompt: str = PROMPT_PADRAO):
        self.versao_prompt = versao_prompt
        self.llm = cliente_llm
        self.max_tentativas = max_tentativas
        self.tempo_limite = tempo_limite

    def responder(self, df_protegido, metadados: dict, pedido: str) -> RespostaAgente:
        inicio = time.perf_counter()
        mensagens = montar_mensagens(metadados, pedido, self.versao_prompt)
        tentativas: list[Tentativa] = []
        resultado = None
        codigo_anterior = None
        for _ in range(self.max_tentativas):
            # Com temperatura 0 o modelo pode repetir o mesmo código para o mesmo erro. Se isso
            # acontecer, a próxima chamada usa um pouco de aleatoriedade para sair da repetição.
            repetiu = (len(tentativas) >= 2 and tentativas[-1].codigo.strip() == tentativas[-2].codigo.strip())
            temperatura_original = getattr(self.llm, "temperatura", None)
            if repetiu and temperatura_original is not None:
                self.llm.temperatura = max(temperatura_original, 0.5)
            try:
                resposta = self.llm.conversar(mensagens)
            finally:
                if temperatura_original is not None:
                    self.llm.temperatura = temperatura_original
            codigo, ajustes = sanear_codigo(extrair_codigo(resposta))
            tentativa = Tentativa(codigo)
            tentativas.append(tentativa)

            tentativa.ajustes = ajustes
            tentativa.problemas = validar_codigo(codigo)
            if tentativa.problemas:
                retorno = "O código foi BLOQUEADO pela validação de segurança:\n- " + \
                          "\n- ".join(tentativa.problemas)
            else:
                resultado = executar_codigo(codigo, df_protegido, self.tempo_limite)
                if resultado.ok:
                    return RespostaAgente(True, resultado, tentativas, time.perf_counter() - inicio)
                tentativa.erro_execucao = resultado.erro
                retorno = ("O código gerou um erro ao executar:\n"
                           + explicar_erro(resultado.erro, codigo, df_protegido, metadados, codigo_anterior))

            if tentativa.problemas and codigo_anterior is not None and codigo.strip() == codigo_anterior.strip():
                retorno += "\nVocê repetiu exatamente o mesmo código da tentativa anterior. Mude o código."
            codigo_anterior = codigo
            mensagens = mensagens + [
                {"role": "assistant", "content": f"```python\n{codigo}\n```"},
                {"role": "user", "content": retorno + "\nCorrija e responda novamente apenas com o bloco de código."},
            ]
        return RespostaAgente(False, resultado, tentativas, time.perf_counter() - inicio)
