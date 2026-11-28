"""
Testes automáticos do núcleo. Rodar a partir da pasta do projeto:
    python -m unittest discover -s testes -v
"""
import json
import sys
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# Usa o Plotly real se estiver instalado; senão, uma imitação mínima só para os testes.
try:
    import plotly  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "stub"))

from nucleo import deteccao as D  # noqa: E402
from nucleo.agente import AgenteAnalista, extrair_codigo  # noqa: E402
from nucleo.executor import executar_codigo  # noqa: E402
from nucleo.leitura import proteger  # noqa: E402
from nucleo.llm_local import ClienteOllama, ErroLLM  # noqa: E402
from nucleo.protecao import SessaoProtecao, generalizar_serie, mascarar_valor  # noqa: E402
from nucleo.validador import validar_codigo  # noqa: E402


def df_exemplo():
    return pd.DataFrame({
        "Nome": ["Ana Silva", "Bruno Lima", "Carla Dias", "Ana Silva"],
        "CPF": ["529.982.247-25", "11144477735", None, "52998224725"],
        "E-mail": ["ana@ufj.edu.br", "bruno@gmail.com", "carla@ufj.edu.br", "ana@ufj.edu.br"],
        "Curso": ["Direito", "Medicina", "Direito", "Direito"],
        "Nota": ["7,5", "8,0", "6,5", "9,0"],
        "Protocolo": ["12345678901", "98765432100", "11111111112", "22233344455"],
    })


class TestDeteccao(unittest.TestCase):
    def test_cpf_digito_verificador(self):
        self.assertTrue(D.cpf_valido("529.982.247-25"))
        self.assertFalse(D.cpf_valido("529.982.247-26"))
        self.assertFalse(D.cpf_valido("111.111.111-11"))

    def test_cnpj(self):
        self.assertTrue(D.cnpj_valido("11.222.333/0001-81"))
        self.assertFalse(D.cnpj_valido("11.222.333/0001-82"))

    def test_classificacao(self):
        r = {d.coluna: d for d in D.detectar(df_exemplo())}
        self.assertEqual(r["Nome"].categoria, D.IDENTIFICADOR)
        self.assertEqual(r["CPF"].tipo, "CPF")
        self.assertEqual(r["E-mail"].tipo, "E-mail")
        self.assertEqual(r["Curso"].categoria, D.NENHUM)
        # 11 dígitos com DV inválido NÃO é CPF
        self.assertEqual(r["Protocolo"].categoria, D.NENHUM)

    def test_sensivel_pelo_cabecalho(self):
        d = D.detectar_coluna("Possui Deficiência", pd.Series(["Sim", "Não"]))
        self.assertEqual(d.categoria, D.SENSIVEL)
        self.assertEqual(d.acao_sugerida, D.REMOVER)

    def test_cpf_como_numero(self):
        # CPF salvo como número no Excel perde o zero à esquerda
        d = D.detectar_coluna("documento", pd.Series([4567890123.0, 52998224725.0, 11144477735.0]))
        self.assertEqual(d.tipo, "CPF")


class TestProtecao(unittest.TestCase):
    def test_pseudonimo_consistente_e_dependente_da_chave(self):
        s1, s2 = SessaoProtecao(), SessaoProtecao()
        self.assertEqual(s1.pseudonimo("529.982.247-25"), s1.pseudonimo("52998224725"))
        self.assertNotEqual(s1.pseudonimo("529.982.247-25"), s2.pseudonimo("529.982.247-25"))

    def test_nomes_repetidos_mesmo_id(self):
        s = SessaoProtecao()
        self.assertEqual(s.pseudonimo("José da Silva"), s.pseudonimo("JOSE  DA SILVA"))
        df = pd.DataFrame({"Nome": ["Ana Lima", "Bia Souza", "Ana Lima", "ana lima"]})
        r = proteger(df, s)
        self.assertEqual(r.df["Nome"].nunique(), 2)
        self.assertEqual(len(set(r.df["Nome"].iloc[[0, 2, 3]])), 1)

    def test_id_aleatorio_diferente_por_linha(self):
        from nucleo.deteccao import ID_ALEATORIO
        df = pd.DataFrame({"Nome": ["daniel alves ferreira", "daniel alves ferreira", None],
                           "Twitch": ["danizin", "danizin", "outro"]})
        r = proteger(df, SessaoProtecao(), {"Nome": ID_ALEATORIO, "Twitch": ID_ALEATORIO})
        self.assertNotEqual(r.df["Nome"].iloc[0], r.df["Nome"].iloc[1])
        self.assertNotEqual(r.df["Twitch"].iloc[0], r.df["Twitch"].iloc[1])
        self.assertTrue(pd.isna(r.df["Nome"].iloc[2]))
        self.assertNotIn("danizin", r.df.to_csv())

    def test_nenhum_valor_original_sobrevive(self):
        df = df_exemplo()
        r = proteger(df, SessaoProtecao())
        texto = r.df.to_csv()
        for col in ("Nome", "CPF", "E-mail"):
            for v in df[col].dropna():
                self.assertNotIn(str(v), texto)
                self.assertNotIn(D.so_digitos(v) or "@@", texto)
        # cardinalidade preservada: a mesma pessoa continua sendo a mesma
        self.assertEqual(r.df["Nome"].nunique(), df["Nome"].nunique())
        self.assertEqual(r.df["Nota"].dtype.kind, "f")

    def test_metadados_sem_valores_pessoais(self):
        df = df_exemplo()
        r = proteger(df, SessaoProtecao())
        meta = json.dumps(r.metadados, ensure_ascii=False)
        for col in ("Nome", "CPF", "E-mail"):
            for v in df[col].dropna():
                self.assertNotIn(str(v), meta)
        self.assertIn("Direito", meta)  # categoria não pessoal pode ir

    def test_generalizacao(self):
        datas = pd.Series(["10/05/2000", "01/01/1980", None])
        g = generalizar_serie(datas, date(2026, 10, 20))
        self.assertEqual(g.iloc[:2].tolist(), ["25-34", "45-54"])
        self.assertTrue(pd.isna(g.iloc[2]))
        self.assertEqual(generalizar_serie(pd.Series(["75800-123"])).tolist(), ["75800-***"])

    def test_mascaramento(self):
        self.assertEqual(mascarar_valor("joao@ufj.edu.br"), "***@ufj.edu.br")
        self.assertEqual(mascarar_valor("(64) 99999-1234"), "(64) *****-****")


class TestValidador(unittest.TestCase):
    def test_codigo_bom(self):
        self.assertEqual(validar_codigo("t = df.groupby('Curso').size().reset_index(name='n')\n"
                                        "fig = px.bar(t, x='Curso', y='n')"), [])

    def test_bloqueios(self):
        casos = ["import os\nfig = 1", "fig = open('x').read()", "fig = df.__class__",
                 "df.to_csv('saida.csv')\nfig = 1", "fig = eval('1')", "x = 1",
                 "fig = pd.read_csv('c:/dados.csv')", "while True:\n    pass\nfig = 1",
                 "fig = getattr(df, 'x')", "fig = ().__class__.__bases__"]
        for c in casos:
            self.assertTrue(validar_codigo(c), c)

    def test_saneamento_remove_show(self):
        from nucleo.validador import sanear_codigo
        codigo, ajustes = sanear_codigo("fig = px.bar(df, x='a', y='b')\nfig.show()")
        self.assertEqual(ajustes, ["chamada .show() removida"])
        self.assertNotIn("show", codigo)
        self.assertEqual(validar_codigo(codigo), [])

    def test_colunas_usadas(self):
        from nucleo.agente import colunas_usadas
        codigo = ("t = df.groupby('Situação')['Coeficiente'].mean().reset_index(name='Desconto Médio')\n"
                  "fig = px.bar(t, x='Situação', y='Desconto Médio', title='Desconto Médio por Status')")
        self.assertEqual(colunas_usadas(codigo, ["Nome", "Situação", "Coeficiente", "Curso"]),
                         ["Situação", "Coeficiente"])
        self.assertEqual(colunas_usadas("isso não é python (", ["A"]), [])

    def test_extrair_codigo(self):
        self.assertEqual(extrair_codigo("texto\n```python\nfig = 1\n```\nfim"), "fig = 1")


class TestExecutor(unittest.TestCase):
    def test_executa_e_extrai_dados(self):
        df = pd.DataFrame({"Curso": ["A", "B", "A"]})
        r = executar_codigo("t = df.groupby('Curso').size().reset_index(name='n')\n"
                            "fig = px.bar(t, x='Curso', y='n')", df)
        self.assertTrue(r.ok, r.erro)
        self.assertEqual(r.tracos[0]["x"], ["A", "B"])
        self.assertEqual(r.tracos[0]["y"], [2, 1])

    def test_erro_volta_como_mensagem(self):
        r = executar_codigo("fig = px.bar(df, x='NaoExiste', y='n')", pd.DataFrame({"a": [1]}))
        self.assertFalse(r.ok)
        self.assertIn("NaoExiste", r.erro)

    def test_importacao_bloqueada_em_tempo_de_execucao(self):
        r = executar_codigo("import socket\nfig = 1", pd.DataFrame({"a": [1]}))
        self.assertFalse(r.ok)

    def test_tempo_limite(self):
        r = executar_codigo("x = 0\nfor i in range(10**12):\n    x += i\nfig = 1",
                            pd.DataFrame({"a": [1]}), tempo_limite=3)
        self.assertFalse(r.ok)
        self.assertIn("Tempo limite", r.erro)


class LLMSimulado:
    """Responde primeiro com código errado e depois com o certo (testa a autocorreção)."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.recebido = []

    def conversar(self, mensagens):
        self.recebido.append(mensagens)
        return self.respostas.pop(0)


class TestAgente(unittest.TestCase):
    def test_autocorrecao_e_isolamento(self):
        df = df_exemplo()
        r = proteger(df, SessaoProtecao())
        llm = LLMSimulado([
            "```python\nimport os\nfig = 1\n```",                                   # bloqueado
            "```python\nfig = px.bar(df, x='Cursoo', y='n')\n```",                   # erro de execução
            "```python\nt = df.groupby('Curso').size().reset_index(name='n')\n"
            "fig = px.bar(t, x='Curso', y='n')\n```",                                # correto
        ])
        resp = AgenteAnalista(llm).responder(r.df, r.metadados, "Quantos alunos por curso?")
        self.assertTrue(resp.sucesso)
        self.assertEqual(len(resp.tentativas), 3)
        self.assertTrue(resp.tentativas[0].problemas)
        self.assertIn("Cursoo", resp.tentativas[1].erro_execucao)
        # H2: nada do que foi enviado ao LLM contém valor pessoal original
        enviado = json.dumps(llm.recebido, ensure_ascii=False)
        for col in ("Nome", "CPF", "E-mail"):
            for v in df[col].dropna():
                self.assertNotIn(str(v), enviado)

    def test_autocorrecao_com_dica_de_coluna_e_formato(self):
        from nucleo.agente import explicar_erro
        df = pd.DataFrame({"Responsável": ["Ana Silva", "Bia Souza", "Caio Lima"],
                           "Setor ": ["TI", "PRAE", "TI"],
                           "Valor Gasto (R$)": ["R$ 1.234,56", "R$ 80,00", "R$ 2.000,10"]})
        dets = D.detectar(df)
        acoes = {d.coluna: (D.PSEUDONIMIZAR if d.coluna == "Responsável" else D.MANTER) for d in dets}
        r = proteger(df, SessaoProtecao(), acoes, dets)
        meta = {c["nome"]: c for c in r.metadados["colunas"]}
        self.assertEqual(meta["Valor Gasto (R$)"]["formatos"][0], "R$ 9.999,99")
        self.assertNotIn("1.234,56", json.dumps(r.metadados, ensure_ascii=False))
        ruim = "t = df.groupby('Setor')['Valor Gasto (R$)'].mean()\nfig = px.bar(t)"
        msg = explicar_erro("KeyError: 'Setor'", ruim, r.df, r.metadados, ruim)
        self.assertIn("df['Setor ']", msg)
        self.assertIn("repetiu", msg)
        # valor de coluna protegida em mensagem de erro não volta ao modelo
        pseud = r.df["Responsável"].iloc[0]
        msg = explicar_erro(f"ValueError: could not convert string to float: '{pseud}'", "x=1", r.df, r.metadados)
        self.assertNotIn(pseud, msg)
        bom = ("d = df.copy()\n"
               "d['v'] = pd.to_numeric(d['Valor Gasto (R$)'].str.replace('R$', '', regex=False)"
               ".str.replace('.', '', regex=False).str.replace(',', '.', regex=False).str.strip(), errors='coerce')\n"
               "t = d.groupby('Setor ')['v'].mean().reset_index(name='media')\n"
               "fig = px.bar(t, x='Setor ', y='media')")
        llm = LLMSimulado([f"```python\n{ruim}\n```", f"```python\n{bom}\n```"])
        resp = AgenteAnalista(llm).responder(r.df, r.metadados, "Valor médio por setor")
        self.assertTrue(resp.sucesso, resp.tentativas[-1].erro_execucao)
        self.assertIn("df['Setor ']", llm.recebido[1][-1]["content"])
        self.assertAlmostEqual(resp.resultado.tracos[0]["y"][0], 80.0, places=2)

    def test_repeticao_aumenta_temperatura(self):
        class LLMRepetidor(LLMSimulado):
            temperatura = 0.0
            def conversar(self, mensagens):
                self.temps = getattr(self, "temps", []) + [self.temperatura]
                return super().conversar(mensagens)
        ruim = "```python\nfig = px.bar(df, x='X', y='n')\n```"
        llm = LLMRepetidor([ruim, ruim, ruim])
        AgenteAnalista(llm).responder(pd.DataFrame({"a": [1]}), {"colunas": []}, "teste")
        self.assertEqual(llm.temps, [0.0, 0.0, 0.5])
        self.assertEqual(llm.temperatura, 0.0)

    def test_llm_remoto_recusado(self):
        with self.assertRaises(ErroLLM):
            ClienteOllama(url="https://api.exemplo.com")


class TestLeitura(unittest.TestCase):
    def test_limpa_espacos_nos_nomes_das_colunas(self):
        from nucleo.leitura import ler_planilha
        df = ler_planilha("Setor ;  Valor  Gasto ;Setor\nTI;10;x\n".encode("utf-8"), "a.csv")
        self.assertEqual(list(df.columns), ["Setor", "Valor Gasto", "Setor (2)"])


class TestPublicidade(unittest.TestCase):
    def planilha_bolsistas(self):
        return pd.DataFrame({
            "Nome do Estudante": ["Ana Silva", "Bruno Lima", "Carla Dias"],
            "CPF": ["529.982.247-25", "11144477735", "390.533.447-05"],
            "Matrícula": ["202301", "202302", "202303"],
            "E-mail": ["ana@gmail.com", "bruno@hotmail.com", "carla@ufj.edu.br"],
            "Telefone": ["(64) 99999-1234", "(64) 98888-4321", "(64) 97777-0000"],
            "Curso": ["Direito", "Medicina", "Direito"],
            "Programa": ["Bolsa Permanência", "Auxílio Alimentação", "PIBIC"],
            "Valor Mensal": ["700,00", "300,00", "700,00"],
            "Modalidade de Ingresso": ["Ampla concorrência", "Cota L2", "Cota L1"],
            "Renda Familiar per capita": ["800,00", "450,00", "1200,00"],
            "Possui Deficiência": ["Não", "Não", "Sim"],
            "Data de Nascimento": ["10/05/2000", "01/01/2010", "03/03/2001"],
        })

    def test_cpf_padrao_anpd(self):
        self.assertEqual(mascarar_valor("529.982.247-25"), "***.982.247-**")
        self.assertEqual(mascarar_valor("52998224725"), "***.982.247-**")

    def test_regras_estudantes(self):
        from nucleo import publicidade as PUB
        df = self.planilha_bolsistas()
        sug = {d.coluna: PUB.sugerir(d, df[d.coluna], PUB.ESTUDANTES)[0] for d in D.detectar(df)}
        self.assertEqual(sug["Nome do Estudante"], D.MANTER)
        self.assertEqual(sug["Matrícula"], D.MANTER)
        self.assertEqual(sug["CPF"], D.MASCARAR)
        self.assertEqual(sug["Programa"], D.MANTER)
        self.assertEqual(sug["Valor Mensal"], D.MANTER)
        self.assertEqual(sug["Modalidade de Ingresso"], D.MANTER)
        for c in ("E-mail", "Telefone", "Renda Familiar per capita", "Possui Deficiência", "Data de Nascimento"):
            self.assertEqual(sug[c], D.REMOVER, c)
        # um estudante nascido em 2010 é menor de idade -> aviso
        avisos = PUB.avisos(df, D.detectar(df), PUB.ESTUDANTES, date(2026, 11, 27))
        self.assertTrue(any("menores de 18" in a for a in avisos))

    def test_regras_agentes(self):
        from nucleo import publicidade as PUB
        df = pd.DataFrame({"Servidor": ["Ana", "Bia"], "E-mail institucional": ["a@ufj.edu.br", "b@ufj.edu.br"],
                           "SIAPE": ["1234567", "7654321"], "Lotação": ["ICET", "ICBS"]})
        sug = {d.coluna: PUB.sugerir(d, df[d.coluna], PUB.AGENTES)[0] for d in D.detectar(df)}
        self.assertEqual(set(sug.values()), {D.MANTER})

    def test_publicacao_nao_envia_nomes_ao_llm_e_exporta(self):
        from nucleo import publicidade as PUB
        from nucleo.leitura import exportar_csv, exportar_xlsx
        df = self.planilha_bolsistas()
        dets = D.detectar(df)
        acoes = {d.coluna: PUB.sugerir(d, df[d.coluna], PUB.ESTUDANTES)[0] for d in dets}
        r = proteger(df, SessaoProtecao(), acoes, dets)
        self.assertEqual(r.df["Nome do Estudante"].tolist(), df["Nome do Estudante"].tolist())
        self.assertEqual(r.df["CPF"].iloc[0], "***.982.247-**")
        self.assertNotIn("Telefone", r.df.columns)
        meta = json.dumps(r.metadados, ensure_ascii=False)
        self.assertNotIn("Ana Silva", meta)
        self.assertNotIn("202301", meta)
        xlsx = exportar_xlsx(r.df, pd.DataFrame({"Coluna": ["CPF"], "Ação": ["Mascarar"]}))
        lido = pd.read_excel(__import__("io").BytesIO(xlsx), sheet_name=None, dtype=str)
        self.assertEqual(list(lido), ["Dados protegidos", "Proteção aplicada"])
        self.assertEqual(lido["Dados protegidos"]["CPF"].iloc[0], "***.982.247-**")
        self.assertTrue(exportar_csv(r.df).decode("utf-8-sig").startswith("Nome do Estudante;"))


class TestQuestionario(unittest.TestCase):
    def test_pontuacao_sus(self):
        from nucleo.questionario import pontuacao_sus
        self.assertEqual(pontuacao_sus([5, 1] * 5), 100.0)
        self.assertEqual(pontuacao_sus([1, 5] * 5), 0.0)
        self.assertEqual(pontuacao_sus([3] * 10), 50.0)
        with self.assertRaises(ValueError):
            pontuacao_sus([3] * 9)

    def test_salva_pdf_e_csv(self):
        import csv
        import tempfile
        from nucleo.questionario import proximo_codigo, salvar_resposta
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            self.assertRegex(proximo_codigo(pasta), r"^P1-[0-9A-F]{4}$")
            r = salvar_resposta("p1", [4, 2] * 5, {"mais_facil": "Ação, gráfico (rápido)"}, pasta=pasta)
            salvar_resposta("P2", [3] * 10, pasta=pasta)
            self.assertEqual(r["sus"], 75.0)
            self.assertTrue(r["pdf"].read_bytes().startswith(b"%PDF"))
            self.assertTrue(proximo_codigo(pasta).startswith("P3-"))
            with open(pasta / "respostas_sus.csv", encoding="utf-8-sig", newline="") as f:
                linhas = list(csv.DictReader(f))
            self.assertEqual([l["participante"] for l in linhas], ["P1", "P2"])
            self.assertEqual(linhas[0]["mais_facil"], "Ação, gráfico (rápido)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
