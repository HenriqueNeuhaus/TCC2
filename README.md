# Ferramenta de Apoio à Análise de Dados com Agente de IA Local em Conformidade com a LAI e a LGPD

Código-fonte do Trabalho de Conclusão de Curso de **Henrique da Costa Neuhaus**, Bacharelado em
Ciência da Computação, Instituto de Ciências Exatas e Tecnológicas, Universidade Federal de Jataí (UFJ), 2026.
Orientador: **Prof. Dr. Marcelo Silva Freitas**.

Protótipo do TCC: o usuário envia uma planilha, a plataforma **detecta e protege os
dados pessoais**, e um **agente de IA executado localmente** transforma pedidos em
português em gráficos. Nenhum dado sai do computador.

```
Planilha ──► Detecção de DP ──► Confirmação ──► Pseudonimização ──► Metadados ──► LLM local (Ollama)
             (regex + DV +       pelo usuário     (HMAC-SHA256,                        │ código
              cabeçalho)                           mascaramento,                       ▼
                                                   generalização)        Validação AST ──► Execução isolada ──► Gráfico
```

## O que precisa estar instalado (uma única vez, com internet)

1. **Python 3.11 ou mais novo**: <https://www.python.org/downloads/>. Na instalação, marque
   **"Add python.exe to PATH"**.
2. **Ollama para Windows**: <https://ollama.com/download>. Depois de instalado, ele fica
   rodando na bandeja do sistema.
3. Na pasta do projeto, dê dois cliques em **`instalar.bat`**. Ele cria um ambiente Python
   isolado (`.venv`), instala as bibliotecas e baixa o modelo `qwen2.5-coder:3b` (~2 GB).

Depois disso, **a internet não é mais necessária**. Para comprovar, desligue o Wi‑Fi e use a plataforma.

## Como usar

1. Dois cliques em **`iniciar.bat`**. O navegador abre em `http://localhost:8501`.
2. Envie uma planilha CSV ou Excel. Para testar, use as planilhas fictícias da pasta `dados\`
   (`alunos.csv` e `servidores.csv`, com 1.000 linhas cada, as mesmas dos experimentos do Capítulo 5).
   Para gerá-las de novo:
   ```
   .venv\Scripts\python experimentos\gerar_dados.py --linhas 1000 --semente 42
   ```
3. Revise a tabela de colunas detectadas e a ação de cada uma; depois clique em **Aplicar proteção**.
   Em **Finalidade**, escolha:
   - **Análise com IA (uso interno)**: tudo vem marcado para proteção (padrão);
   - **Publicação (Transparência x Proteção de dados)**: escolha o tipo de planilha (agentes públicos, estudantes com
     bolsas/auxílios/cotas, beneficiários de programas sociais ou processo seletivo) e a plataforma
     desmarca o que, em regra, pode ser divulgado segundo o capítulo 5 do *Guia de Transparência e
     Proteção de Dados Pessoais* (ANPD/CGU), como nome, matrícula, programa e valor; o CPF fica no padrão
     `***.999.999-**`, e contatos, endereço, renda e dados de saúde continuam protegidos. A coluna
     "Base da sugestão" explica cada caso. Para testar: `dados\planilha_teste_bolsistas.xlsx`.
4. Baixe a planilha protegida em **Excel** (com a aba "Proteção aplicada") ou **CSV**.
   Na aba **"O que o modelo recebe"** você vê exatamente o que é enviado ao LLM. Mesmo no modo de
   publicação, o modelo nunca recebe nomes, CPFs ou outros identificadores.
5. Peça um gráfico, por exemplo: *"Faça um gráfico de barras com a quantidade de alunos por curso"*.
   Em "Ver código gerado" aparecem o código, as tentativas e os bloqueios de segurança.

### Escolhendo o modelo

| Computador | Modelo sugerido | Comando |
|---|---|---|
| Notebook sem placa de vídeo dedicada | `qwen2.5-coder:3b` (padrão) | `ollama pull qwen2.5-coder:3b` |
| Placa NVIDIA com 6 GB+ | `qwen2.5-coder:7b` | `ollama pull qwen2.5-coder:7b` |
| Modelo citado no TCC | `qwen3:4b` ou `qwen3:8b` | `ollama pull qwen3:4b` |

Todos os modelos baixados aparecem na barra lateral para escolha. Os nomes dos modelos podem mudar;
confira em <https://ollama.com/library>.

## Como cada parte responde ao TCC

| Arquivo | Objetivo | O que faz |
|---|---|---|
| `nucleo/deteccao.py` | OE1 | Regex, validação de dígito verificador (CPF/CNPJ) e heurística de cabeçalho; classifica em identificador direto, sensível e quase-identificador |
| `nucleo/protecao.py` | OE2 | HMAC-SHA256 com chave aleatória por sessão (só em memória), mascaramento, generalização (faixa etária, CEP) e remoção |
| `nucleo/metadados.py` | OE2/OE3 | Gera o único conteúdo sobre os dados que vai ao LLM: tipos, contagens e estatísticas agregadas |
| `nucleo/agente.py` | OE3 | Monta o prompt, pede o código ao LLM local e faz a autocorreção (até 3 tentativas) |
| `nucleo/llm_local.py` | — | Cliente do Ollama; **recusa endereços que não sejam desta máquina** e registra cada envio em `logs/payloads.jsonl` |
| `nucleo/validador.py` | OE4 | Análise estática (AST): bloqueia importações, `open`, `eval`, leitura/escrita de arquivos e acesso a atributos internos |
| `nucleo/sandbox.py`, `executor.py` | OE4 | Executa o código em processo separado, com funções restritas e limite de tempo |
| `app.py` | OE5 | Interface Streamlit |
| `.streamlit/config.toml` | — | Desliga a telemetria do Streamlit e aceita conexões só de `localhost` |

## Experimentos (Capítulo 5)

Rode a partir da pasta do projeto, com o ambiente ativado (`.venv\Scripts\activate`):

```
python experimentos\gerar_dados.py --linhas 1000 --semente 42   # dados sintéticos rotulados (já incluídos em dados\)
python experimentos\avaliar_deteccao.py                   # H1: precisão, revocação, F1
python experimentos\avaliar_codigo.py --modelo qwen2.5-coder:3b --repeticoes 3   # H3: correção do código
python experimentos\verificar_logs.py                     # H2: procura valores originais nos envios ao LLM
```

Os resultados ficam em `resultados\` (CSV e JSON), prontos para virar tabelas no texto.
Para comparar modelos, rode `avaliar_codigo.py` com cada `--modelo`.

- **H1**: `avaliar_deteccao.py` compara a classificação com `dados/rotulos.json`.
- **H2**: antes de testar, apague `logs\payloads.jsonl`. Depois de usar a plataforma e rodar o H3,
  `verificar_logs.py` procura todos os valores pessoais originais em todos os envios.
- **H3**: `avaliar_codigo.py` compara os dados efetivamente plotados com uma referência calculada à parte
  (12 tarefas em `experimentos/tarefas.json`; você pode acrescentar outras).
- **SUS**: depois das tarefas, o participante escolhe **Questionário de avaliação** na barra lateral,
  responde os 10 itens e clica em *Enviar*. Cada envio gera `feedback\sus_<código>_<data>.pdf` e
  acrescenta uma linha em `feedback\respostas_sus.csv`. No fim, rode:
  `.venv\Scripts\python experimentos\calcular_sus.py feedback\respostas_sus.csv`

## Testes automáticos

```
.venv\Scripts\python -m unittest discover -s testes -v
```

## Limitações conhecidas do protótipo

- Nomes próprios são detectados pelo **nome da coluna**; um nome em coluna de texto livre
  ("Observações") não é detectado. Por isso existe a etapa de confirmação.
- Rótulos de categorias com poucos valores repetidos (ex.: cursos, cargos) são enviados ao LLM para que
  ele possa filtrar e agrupar; colunas protegidas nunca têm valores enviados.
- A execução restrita reduz riscos, mas não é uma sandbox de nível de sistema operacional.
- Modelos pequenos erram mais em pedidos complexos; a autocorreção ajuda, mas não resolve tudo.

## Licença

O código deste repositório está sob a [licença MIT](LICENSE).

O modelo de linguagem **não** faz parte do repositório: ele é baixado pelo Ollama durante a instalação.
O modelo padrão, `qwen2.5-coder:3b`, é distribuído pela equipe Qwen sob a *Qwen Research License*, que
permite o uso apenas para pesquisa e avaliação. Para uso institucional, selecione na interface um modelo de
licença permissiva, como `qwen2.5-coder:1.5b` ou `qwen2.5-coder:7b` (Apache 2.0).

Todas as planilhas da pasta `dados/` são fictícias, geradas para testes; nenhum dado corresponde a pessoas reais.
