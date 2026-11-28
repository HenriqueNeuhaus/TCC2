"""
Plataforma de análise visual de dados com proteção automática de dados pessoais.
Protótipo do TCC — execução 100% local.

Para iniciar (na pasta do projeto):
    python -m streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import plotly.io as pio
import streamlit as st

from nucleo import deteccao as D
from nucleo.agente import AgenteAnalista, colunas_usadas
from nucleo.leitura import exportar_csv, exportar_xlsx, ler_planilha, proteger
from nucleo.llm_local import MODELO_PADRAO, ClienteOllama, ErroLLM, listar_modelos
from nucleo.protecao import SessaoProtecao
from nucleo import publicidade as PUB
from nucleo.graficos import formatar_padrao_brasileiro
from nucleo import questionario as Q

st.set_page_config(page_title="Análise Visual Protegida", page_icon="🔒", layout="wide")

ROTULO_ACAO = {
    D.PSEUDONIMIZAR: "Pseudonimizar (HMAC)",
    D.ID_ALEATORIO: "ID aleatório por linha",
    D.MASCARAR: "Mascarar (CPF: padrão ANPD)",
    D.GENERALIZAR: "Generalizar",
    D.REMOVER: "Remover coluna",
    D.MANTER: "Manter",
}
ACAO_POR_ROTULO = {v: k for k, v in ROTULO_ACAO.items()}


# ---------------------------------------------------------------------------
# Estado da sessão
# ---------------------------------------------------------------------------
def nova_sessao():
    if "sessao" in st.session_state:
        st.session_state.sessao.descartar()
    for chave in ("arquivo_id", "df_original", "deteccoes", "protegido", "historico",
                  "relatorio_protecao", "finalidade_aplicada"):
        st.session_state.pop(chave, None)
    st.session_state.sessao = SessaoProtecao()   # nova chave HMAC, só em memória


if "sessao" not in st.session_state:
    nova_sessao()
st.session_state.setdefault("historico", [])


# ---------------------------------------------------------------------------
# Barra lateral: modelo local
# ---------------------------------------------------------------------------
with st.sidebar:
    tela = st.radio("Tela", ["Análise de dados", "Questionário de avaliação"],
                    help="Ao terminar as tarefas, abra o questionário para avaliar a plataforma.")
    st.divider()
    st.header("🔒 Execução local")
    st.caption("Os dados não saem deste computador. O modelo de linguagem roda no Ollama, "
               "nesta máquina, e recebe apenas metadados do conjunto já protegido.")
    try:
        modelos = listar_modelos()
    except ErroLLM as e:
        modelos = []
        st.error(str(e))
    if modelos:
        indice = modelos.index(MODELO_PADRAO) if MODELO_PADRAO in modelos else 0
        modelo = st.selectbox("Modelo local", modelos, index=indice)
        st.success(f"Ollama conectado · {len(modelos)} modelo(s)")
    else:
        modelo = None
        st.warning(f"Nenhum modelo disponível. Rode o arquivo **1 - INSTALAR** novamente, com internet "
                   f"(ou, no terminal: `ollama pull {MODELO_PADRAO}`).")
    tentativas = st.slider("Tentativas de autocorreção", 1, 5, 3)
    st.divider()
    if st.button("Encerrar sessão e descartar chave"):
        nova_sessao()
        st.rerun()


# ---------------------------------------------------------------------------
# Questionário de avaliação (SUS) — salvo em feedback/ como PDF + CSV
# ---------------------------------------------------------------------------
def tela_questionario():
    st.title("Questionário de avaliação da plataforma")
    if "sus_enviado" in st.session_state:
        r = st.session_state.sus_enviado
        st.success("Obrigado! Suas respostas foram registradas.")
        st.caption(f"Comprovante salvo em `{r['pdf']}`")
        st.info("Se você está testando no seu próprio computador, envie ao pesquisador a pasta "
                "**respostas_questionario** (ela fica junto dos arquivos INSTALAR e ABRIR).")
        if st.button("Nova resposta (próximo participante)"):
            del st.session_state["sus_enviado"]
            st.rerun()
        return

    st.write("Indique o quanto você concorda com cada afirmação sobre a plataforma que acabou de usar. "
             "Responda pela primeira impressão; não há resposta certa ou errada.")
    st.caption("Resposta anônima: nenhum nome ou dado pessoal é registrado. "
               "Escala: 1 = discordo totalmente · 5 = concordo totalmente.")
    with st.form("form_sus"):
        respostas = []
        for i, item in enumerate(Q.ITENS_SUS, 1):
            respostas.append(st.radio(f"**{i}.** {item}", [1, 2, 3, 4, 5], index=None, horizontal=True,
                                      format_func=lambda n: f"{n} – {Q.ESCALA[n]}" if n in (1, 5) else str(n),
                                      key=f"sus_q{i}"))
        st.divider()
        st.markdown("**Comentários (opcional)**")
        abertas = {k: st.text_area(p, key=f"sus_{k}", height=80) for k, p in Q.PERGUNTAS_ABERTAS.items()}
        enviar = st.form_submit_button("Enviar respostas", type="primary")

    if enviar:
        faltando = [str(i) for i, r in enumerate(respostas, 1) if r is None]
        if faltando:
            st.error("Responda todos os itens. Faltam: " + ", ".join(faltando))
            return
        # numeração automática e anônima (P1, P2, ...), só para separar as respostas
        st.session_state.sus_enviado = Q.salvar_resposta(Q.proximo_codigo(), respostas, abertas, modelo=modelo)
        st.rerun()


if tela == "Questionário de avaliação":
    tela_questionario()
    st.stop()


st.title("Análise visual de dados com proteção de dados pessoais")

# ---------------------------------------------------------------------------
# 1. Upload
# ---------------------------------------------------------------------------
st.subheader("1. Envie a planilha")
arquivo = st.file_uploader("Arquivo CSV ou Excel", type=["csv", "xlsx", "xls"])
if arquivo is None:
    st.info("Dica: gere planilhas de teste com `python experimentos/gerar_dados.py` "
            "(ficam na pasta `dados/`).")
    st.stop()

arquivo_id = f"{arquivo.name}-{arquivo.size}"
if st.session_state.get("arquivo_id") != arquivo_id:
    try:
        df = ler_planilha(arquivo.getvalue(), arquivo.name)
    except Exception as e:  # noqa: BLE001
        st.error(f"Não foi possível ler o arquivo: {e}")
        st.stop()
    st.session_state.update(arquivo_id=arquivo_id, df_original=df, deteccoes=D.detectar(df),
                            historico=[])
    for chave in ("protegido", "relatorio_protecao", "finalidade_aplicada"):
        st.session_state.pop(chave, None)

df_original: pd.DataFrame = st.session_state.df_original
deteccoes = st.session_state.deteccoes
st.caption(f"{len(df_original)} linhas · {len(df_original.columns)} colunas")

# ---------------------------------------------------------------------------
# 2. Revisão das colunas detectadas
# ---------------------------------------------------------------------------
st.subheader("2. Confira as colunas com dados pessoais")
st.caption("A detecção é automática, mas pode errar. Revise a ação de cada coluna antes de continuar: "
           "nada é enviado ao modelo antes desta confirmação.")

FINALIDADES = ["Análise com IA (uso interno)", "Publicação (Transparência x Proteção de dados)"]
finalidade = st.radio(
    "Finalidade", FINALIDADES, horizontal=True, key=f"finalidade-{arquivo_id}",
    help="Uso interno: protege tudo por padrão antes da análise. Publicação: sugere o que pode ser "
         "divulgado segundo o Guia de Transparência e Proteção de Dados Pessoais (ANPD/CGU), "
         "por exemplo, nomes de bolsistas e servidores.")
publicacao = finalidade == FINALIDADES[1]
contexto = PUB.INTERNO
if publicacao:
    contexto = st.selectbox("O que a planilha contém?", list(PUB.CONTEXTOS),
                            format_func=PUB.CONTEXTOS.get, key=f"contexto-{arquivo_id}")

TECNICAS = [ROTULO_ACAO[a] for a in (D.PSEUDONIMIZAR, D.ID_ALEATORIO, D.MASCARAR, D.GENERALIZAR, D.REMOVER)]
linhas_tabela = []
for d in deteccoes:
    if publicacao:
        acao, base = PUB.sugerir(d, df_original[d.coluna], contexto)
    else:
        acao, base = (d.acao_sugerida if d.acao_sugerida != D.MANTER else D.PSEUDONIMIZAR), ""
    linha = {
        "Proteger": acao != D.MANTER,          # uso interno: tudo marcado (proteção por padrão)
        "Coluna": d.coluna,
        "Classificação": D.ROTULOS_CATEGORIA[d.categoria],
        "Tipo detectado": d.tipo,
        "Detectado por": d.origem if d.origem == "-" else
        (f"valores ({d.proporcao:.0%})" if d.origem == "valores" else d.origem),
        "Técnica": ROTULO_ACAO[acao if acao != D.MANTER else
                               (d.acao_sugerida if d.acao_sugerida != D.MANTER else D.PSEUDONIMIZAR)],
    }
    if publicacao:
        linha["Base da sugestão"] = base
    linhas_tabela.append(linha)
tabela = pd.DataFrame(linhas_tabela)

if publicacao:
    st.caption("**Modo publicação:** as colunas desmarcadas são dados que, em regra, **podem ser divulgados** "
               "neste tipo de planilha, segundo o capítulo 5 do Guia de Transparência e Proteção de Dados "
               "Pessoais (ANPD/CGU). As marcadas continuam protegidas (o CPF fica no padrão ***.999.999-**). "
               "Mesmo assim, o modelo de IA nunca recebe nomes, CPFs ou outros identificadores.")
    for aviso in PUB.AVISOS_GERAIS + PUB.avisos(df_original, deteccoes, contexto):
        st.info(aviso)
else:
    st.caption("**Todas as colunas vêm marcadas para proteção** (proteção por padrão). Para as colunas com dados "
               "pessoais detectados, a técnica sugerida já vem escolhida. **Desmarque as colunas sem dados pessoais "
               "que você precisa analisar** (por exemplo, curso, situação ou valores numéricos), senão elas também "
               "serão transformadas.  \n"
               "**Pseudonimizar (HMAC):** valores iguais recebem o mesmo ID (permite contar pessoas e cruzar linhas).  \n"
               "**ID aleatório por linha:** cada linha recebe um ID diferente, mesmo para valores iguais "
               "(mais proteção, mas não permite contar pessoas distintas).")
editada = st.data_editor(
    tabela, hide_index=True,
    height=35 * (len(tabela) + 1) + 3,           # mostra todas as colunas, sem rolagem
    disabled=["Coluna", "Classificação", "Tipo detectado", "Detectado por", "Base da sugestão"],
    column_config={
        "Proteger": st.column_config.CheckboxColumn("Proteger", help="Marque para proteger esta coluna"),
        "Técnica": st.column_config.SelectboxColumn("Técnica (se marcada)", options=TECNICAS, required=True,
                                                    help="Usada apenas se a coluna estiver marcada"),
        "Base da sugestão": st.column_config.TextColumn("Base da sugestão", width="large"),
    },
    key=f"editor-{arquivo_id}-{contexto}",
)

quase = [d.coluna for d in deteccoes if d.categoria == D.QUASE]
if quase and not publicacao:
    st.warning("**Quase-identificadores:** " + ", ".join(quase) + ". Sozinhos não identificam ninguém, "
               "mas combinados podem permitir a reidentificação. Considere generalizar ou remover os "
               "que não forem necessários para a análise.")

# Dados pessoais que ficarão SEM proteção (balão vermelho + confirmação)
sugestao_por_coluna = {}
if publicacao:
    sugestao_por_coluna = {d.coluna: PUB.sugerir(d, df_original[d.coluna], contexto)[0] for d in deteccoes}
categoria_por_coluna = {d.coluna: d.categoria for d in deteccoes}
expostos = []
for _, linha in editada.iterrows():
    if linha["Proteger"]:
        continue
    cat = categoria_por_coluna.get(linha["Coluna"])
    if cat == D.SENSIVEL:
        expostos.append((linha["Coluna"], "dado pessoal sensível (LGPD, art. 5º, II)"))
    elif cat == D.IDENTIFICADOR and not (publicacao and sugestao_por_coluna.get(linha["Coluna"]) == D.MANTER):
        expostos.append((linha["Coluna"], "identificador direto"))

if expostos:
    st.error("🔴 **Atenção: dados pessoais ficarão SEM proteção.** "
             + "; ".join(f"**{c}** ({motivo})" for c, motivo in expostos)
             + ". Essas colunas irão sem alteração para a prévia e para o arquivo baixado. "
               "Se não for intencional, marque-as na coluna **Proteger**.")


@st.dialog("Dados pessoais sem proteção")
def confirmar_sem_protecao(lista):
    st.write("As colunas abaixo contêm dados pessoais e estão **desmarcadas**, ou seja, ficarão "
             "sem nenhuma proteção na planilha:")
    for c, motivo in lista:
        st.markdown(f"- **{c}**: {motivo}")
    st.write("Dados sensíveis (saúde, deficiência, raça, religião etc.) têm tratamento restrito pela LGPD "
             "(art. 11). Deseja continuar mesmo assim?")
    voltar, seguir = st.columns(2)
    if voltar.button("Voltar e revisar"):
        st.rerun()
    if seguir.button("Aplicar mesmo assim", type="primary"):
        st.session_state.confirmou_sem_protecao = True
        st.rerun()


clicou = st.button("Aplicar proteção", type="primary")
if clicou and expostos:
    confirmar_sem_protecao(expostos)
if (clicou and not expostos) or st.session_state.pop("confirmou_sem_protecao", False):
    acoes = {linha["Coluna"]: (ACAO_POR_ROTULO[linha["Técnica"]] if linha["Proteger"] else D.MANTER)
             for _, linha in editada.iterrows()}
    st.session_state.protegido = proteger(df_original, st.session_state.sessao, acoes, deteccoes)
    bases = dict(zip(tabela["Coluna"], tabela["Base da sugestão"])) if publicacao else {}
    st.session_state.relatorio_protecao = pd.DataFrame([{
        "Coluna": d.coluna,
        "Classificação": D.ROTULOS_CATEGORIA[d.categoria],
        "Tipo detectado": d.tipo,
        "Ação aplicada": ROTULO_ACAO[acoes[d.coluna]],
        "Base da sugestão": bases.get(d.coluna, ""),
    } for d in deteccoes])
    st.session_state.finalidade_aplicada = (PUB.CONTEXTOS[contexto] if publicacao else FINALIDADES[0])
    st.session_state.historico = []

if "protegido" not in st.session_state:
    st.stop()

protegido = st.session_state.protegido

# ---------------------------------------------------------------------------
# 3. Resultado da proteção
# ---------------------------------------------------------------------------
st.subheader("3. Dados protegidos")
aba_dados, aba_meta = st.tabs(["Prévia dos dados protegidos", "O que o modelo recebe"])
with aba_dados:
    st.caption(f"{len(protegido.df)} linhas · {len(protegido.df.columns)} colunas "
               "(role a tabela para ver todas as linhas).")
    st.dataframe(protegido.df, height=600)

pseudonimizadas = [c for c, a in protegido.acoes.items() if a == D.PSEUDONIMIZAR and c in protegido.df.columns]
if pseudonimizadas:
    with st.expander("Verificação de consistência dos pseudônimos"):
        st.caption("Um mesmo valor recebe sempre o mesmo pseudônimo nesta sessão, ignorando acentos, "
                   "maiúsculas e espaços extras. Esta verificação usa a planilha original e é exibida "
                   "apenas aqui, no seu computador; ela não é enviada ao modelo.")
        linhas = []
        for c in pseudonimizadas:
            pares = pd.DataFrame({"orig": df_original[c], "pseud": protegido.df[c]}).dropna()
            ids_por_valor = pares.groupby("orig")["pseud"].nunique()
            repetidos = pares["orig"].value_counts()
            linhas.append({
                "Coluna": c,
                "Valores distintos (original)": int(pares["orig"].nunique()),
                "Pseudônimos distintos": int(pares["pseud"].nunique()),
                "Valores que se repetem": int((repetidos > 1).sum()),
                "Valor com mais de um ID": int((ids_por_valor > 1).sum()),
            })
        st.dataframe(pd.DataFrame(linhas), hide_index=True)
        coluna_ex = st.selectbox("Ver exemplos de valores repetidos na coluna", pseudonimizadas)
        pares = pd.DataFrame({"Valor original": df_original[coluna_ex],
                              "Pseudônimo": protegido.df[coluna_ex]}).dropna()
        cont = pares["Valor original"].value_counts()
        exemplos = (pares[pares["Valor original"].isin(cont[cont > 1].index)]
                    .groupby(["Valor original", "Pseudônimo"]).size().reset_index(name="Ocorrências")
                    .sort_values("Ocorrências", ascending=False).head(20))
        if exemplos.empty:
            st.info("Nenhum valor se repete nesta coluna.")
        else:
            st.dataframe(exemplos, hide_index=True)
            st.caption("Atenção: homônimos (pessoas diferentes com o mesmo nome) também recebem o mesmo "
                       "pseudônimo. Para contar pessoas, use uma coluna de identificador único, como CPF ou matrícula.")
st.markdown("**Baixar a planilha protegida**")
st.caption(f"Finalidade: {st.session_state.get('finalidade_aplicada', FINALIDADES[0])}. O arquivo Excel traz "
           "também a aba \"Proteção aplicada\", com o que foi feito em cada coluna. Os pseudônimos usam a chave "
           "desta sessão: em outra sessão, o mesmo valor recebe outro código, e não é possível revertê-los.")
nome_base = arquivo.name.rsplit(".", 1)[0] + "_protegida"
relatorio = st.session_state.get("relatorio_protecao")
col_xlsx, col_csv, _ = st.columns([1, 1, 2])
col_xlsx.download_button("Baixar Excel (.xlsx)", exportar_xlsx(protegido.df, relatorio),
                         file_name=f"{nome_base}.xlsx", type="primary",
                         mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
col_csv.download_button("Baixar CSV (.csv)", exportar_csv(protegido.df),
                        file_name=f"{nome_base}.csv", mime="text/csv")

with aba_meta:
    st.caption("Este é todo o conteúdo sobre os dados que é enviado ao modelo de linguagem local. "
               "Cada envio também fica registrado em `logs/payloads.jsonl`.")
    st.json(protegido.metadados, expanded=False)

# ---------------------------------------------------------------------------
# 4. Conversa com o agente
# ---------------------------------------------------------------------------
st.subheader("4. Peça um gráfico")


def mostrar_resposta(item):
    resp = item["resposta"]
    if resp["ok"]:
        st.plotly_chart(formatar_padrao_brasileiro(pio.from_json(resp["fig_json"])))
        usadas = item.get("colunas_usadas")
        if usadas:
            st.caption("📋 **Colunas da planilha usadas neste gráfico:** " + ", ".join(usadas)
                       + ". Confira se correspondem ao que você pediu: a IA pode usar outra coluna "
                         "quando a pedida não existe.")
        elif usadas is not None:
            st.caption("📋 O código não cita nenhuma coluna da planilha pelo nome. Confira o resultado.")
    else:
        st.error("Não consegui gerar o gráfico. " + (resp.get("erro") or ""))
    with st.expander(f"Ver código gerado ({len(item['tentativas'])} tentativa(s), "
                     f"{item['segundos']:.1f} s)"):
        for i, t in enumerate(item["tentativas"], 1):
            st.markdown(f"**Tentativa {i}**")
            st.code(t["codigo"], language="python")
            if t.get("ajustes"):
                st.info("Ajuste automático: " + "; ".join(t["ajustes"]))
            if t["problemas"]:
                st.warning("Bloqueado pela validação: " + "; ".join(t["problemas"]))
            if t["erro_execucao"]:
                st.warning("Erro ao executar: " + t["erro_execucao"])


for item in st.session_state.historico:
    with st.chat_message("user"):
        st.write(item["pedido"])
    with st.chat_message("assistant"):
        mostrar_resposta(item)

pedido = st.chat_input("Ex.: Faça um gráfico de barras com a quantidade de alunos por curso",
                       disabled=modelo is None)
if pedido:
    with st.chat_message("user"):
        st.write(pedido)
    with st.chat_message("assistant"):
        with st.spinner("O modelo local está gerando o gráfico..."):
            try:
                agente = AgenteAnalista(ClienteOllama(modelo), max_tentativas=tentativas)
                r = agente.responder(protegido.df, protegido.metadados, pedido)
                item = {
                    "pedido": pedido,
                    "segundos": r.segundos,
                    "tentativas": [{"codigo": t.codigo, "problemas": t.problemas,
                                    "erro_execucao": t.erro_execucao, "ajustes": t.ajustes} for t in r.tentativas],
                    "colunas_usadas": (colunas_usadas(r.tentativas[-1].codigo, protegido.df.columns)
                                       if r.sucesso else None),
                    "resposta": {"ok": r.sucesso,
                                 "fig_json": r.resultado.fig_json if r.resultado else None,
                                 "erro": None if r.sucesso else
                                 (r.tentativas[-1].erro_execucao or "; ".join(r.tentativas[-1].problemas))},
                }
            except ErroLLM as e:
                item = {"pedido": pedido, "segundos": 0.0, "tentativas": [],
                        "resposta": {"ok": False, "erro": str(e)}}
        mostrar_resposta(item)
    st.session_state.historico.append(item)
