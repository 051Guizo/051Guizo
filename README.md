![Guilherme Ribeiro — Dados e logística](./perfil.svg)

Sou formado em **Análise e Desenvolvimento de Sistemas (ADS)** e atuei como **supervisor de operações logísticas** em um centro de distribuição. Liderei equipes, acompanhei indicadores de produtividade e apresentei resultados mensais. No dia a dia, usei o **Manhattan WMS** para acompanhar a movimentação de estoque, do recebimento à expedição.

Hoje, estudo como aplicar **SQL e Python** a perguntas que surgem na rotina de uma operação logística.

[Vamos conversar no LinkedIn](https://www.linkedin.com/in/guilherme-ribeiro-408445229/)

### Do Excel bruto ao tempo de fila por turno

[Ver o script em Python](https://github.com/051Guizo/051Guizo/blob/main/excel-logistica/relatorio.py) · pandas e openpyxl

Quanto tempo um pedido espera até começar a separação? Neste exemplo, o Python lê uma exportação de Excel com duas linhas de título, padroniza os turnos e calcula a diferença entre a entrada na fila e o início da separação.

Dos **7 registros simulados**, 4 entraram no cálculo. O script separou uma duplicata, um pedido sem horário de início e outro com início anterior à entrada. A aba **Revisar** mostra o motivo e a linha de origem de cada ocorrência.

| Turno | Pedidos válidos | Espera média | Maior espera |
| --- | ---: | ---: | ---: |
| Manhã | 2 | 15 min | 20 min |
| Tarde | 2 | 40 min | 50 min |

Na amostra, a espera média foi **25 minutos maior à tarde**. Para investigar a causa, o próximo passo seria comparar o volume de pedidos e a equipe disponível em cada faixa horária.

<details>
<summary><strong>Como o Python transforma os dados e como executar</strong></summary>

O pedido `001` entra às 08:00 e começa a separação às 08:10. O script mantém os zeros do código, transforma ` manhã ` em `Manhã` e registra 10 minutos de espera.

```python
# O cabeçalho está na terceira linha da primeira aba.
bruto = pd.read_excel(entrada, header=2, dtype=str, keep_default_na=False)
tabelas = tratar(bruto)
```

Dentro de `tratar`, após converter as datas, o cálculo usa o intervalo completo, inclusive quando o pedido atravessa a meia-noite.

```python
base["fila_min"] = (base["início"] - base["entrada"]).dt.total_seconds() / 60
```

**Para reproduzir**, baixe o arquivo `relatorio.py` em uma pasta vazia. Com Python 3.11, execute nessa pasta:

```bash
python -m pip install pandas==2.2.3 openpyxl==3.1.5
python relatorio.py --demo
```

A demonstração cria `relatorio_bruto.xlsx` e gera `relatorio_tratado.xlsx` com as abas **Resumo**, **Pedidos** e **Revisar**.

**Para usar outra exportação**, mantenha na linha 3 as colunas Pedido, Turno, Entrada e Início. Use códigos em texto, turnos Manhã, Tarde ou Noite e datas com hora no formato `DD/MM/AAAA HH:MM`. O exemplo pressupõe uma entrada na fila por pedido. Registros válidos com o mesmo código e horários divergentes vão para revisão.

```bash
python relatorio.py minha_exportacao.xlsx --saida analise.xlsx
```

O arquivo de saída precisa ter um nome novo. Mantenha dados operacionais reais fora do repositório público.

</details>
