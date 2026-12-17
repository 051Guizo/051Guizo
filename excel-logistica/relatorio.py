"""Tempo de fila na separação. Execute com --demo ou informe um arquivo .xlsx."""
import argparse
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def criar_exemplo(destino):
    # A exportação fictícia tem duas linhas antes do cabeçalho.
    linhas = [
        ["001", " manhã ", "08:00", "08:10"],
        ["002", "MANHA", "08:20", "08:40"],
        ["002", "MANHA", "08:20", "08:40"],
        ["003", "Tarde", "14:00", "14:30"],
        ["004", "TARDE ", "14:15", "15:05"],
        ["005", "Manhã", "09:00", None],
        ["006", "Tarde", "16:10", "16:00"],
    ]
    for linha in linhas:
        for i in (2, 3):
            if linha[i]:
                linha[i] = "10/12/2026 " + linha[i]
    dados = pd.DataFrame(linhas, columns=[" Pedido ", "TURNO", "Entrada", "Início"])
    with pd.ExcelWriter(destino, engine="openpyxl") as arquivo:
        dados.to_excel(arquivo, index=False, startrow=2, sheet_name="Exportação")
        aba = arquivo.sheets["Exportação"]
        aba["A1"] = "Separação de pedidos • dados simulados"
        for letra in "ABCD":
            aba.column_dimensions[letra].width = 23


def tratar(bruto):
    bruto = bruto.copy()
    bruto.columns = bruto.columns.str.strip().str.lower()
    colunas = ["pedido", "turno", "entrada", "início"]
    faltam = set(colunas) - set(bruto.columns)
    if faltam:
        raise ValueError(f"Colunas ausentes na linha 3: {sorted(faltam)}")
    base = bruto[colunas].copy()
    base["pedido"] = base["pedido"].str.strip()
    base["turno"] = base["turno"].str.strip().str.capitalize().replace("Manha", "Manhã")
    for campo in ["entrada", "início"]:
        # Aceita texto brasileiro e datas nativas convertidas para ISO pelo leitor.
        texto = base[campo].str.strip()
        data = pd.to_datetime(texto, format="%d/%m/%Y %H:%M", errors="coerce")
        base[campo] = data.fillna(pd.to_datetime(texto, format="ISO8601", errors="coerce"))

    base["fila_min"] = (base["início"] - base["entrada"]).dt.total_seconds() / 60
    motivo = pd.Series("", index=base.index)
    motivo[base.duplicated(subset=colunas)] = "Linha duplicada"
    motivo[base["fila_min"] < 0] = "Início anterior à entrada"
    motivo[base["fila_min"].isna()] = "Data ausente ou inválida"
    motivo[~base["turno"].isin(["Manhã", "Tarde", "Noite"])] = "Turno inválido"
    motivo[base["pedido"].eq("") | base["pedido"].isna()] = "Pedido ausente"

    # O modelo prevê uma única entrada na fila por pedido.
    validos = base.loc[motivo.eq("")]
    conflitos = validos["pedido"].duplicated(keep=False)
    motivo.loc[validos.index[conflitos]] = "Pedido com registros divergentes"
    limpa = base.loc[motivo.eq("")].copy()
    revisar = bruto.loc[motivo.ne(""), colunas].copy()
    revisar.insert(0, "linha_excel", revisar.index + 4)
    revisar["motivo"] = motivo
    resumo = limpa.groupby("turno", as_index=False).agg(
        pedidos=("pedido", "size"), media_min=("fila_min", "mean"),
        maior_fila_min=("fila_min", "max")
    )
    return {"Resumo": resumo, "Pedidos": limpa, "Revisar": revisar}


def executar(entrada, saida):
    bruto = pd.read_excel(entrada, header=2, dtype=str, keep_default_na=False)
    tabelas = tratar(bruto)
    with saida.open("xb") as destino, pd.ExcelWriter(
        destino, engine="openpyxl", datetime_format="DD/MM/YYYY HH:MM"
    ) as arquivo:
        for nome, tabela in tabelas.items():
            tabela.to_excel(arquivo, sheet_name=nome, index=False)
            aba = arquivo.sheets[nome]
            aba.freeze_panes = "A2"
            aba.auto_filter.ref = aba.dimensions
            for celula in aba[1]:
                celula.font = Font(bold=True, color="FFFFFF")
                celula.fill = PatternFill("solid", fgColor="075B47")
                largura = 42 if celula.value == "motivo" else 23
                aba.column_dimensions[get_column_letter(celula.column)].width = largura
            for linha in aba.iter_rows(min_row=2):
                for celula in linha:
                    if celula.data_type == "f":  # Preserva texto iniciado por = como texto.
                        celula.data_type = "s"
                    if celula.is_date:
                        celula.number_format = "dd/mm/yyyy hh:mm"
                    elif str(aba.cell(1, celula.column).value).endswith("_min"):
                        celula.number_format = "0.00"
    print(tabelas["Resumo"].to_string(index=False))
    print(f"{len(tabelas['Revisar'])} linhas para revisão. Saída: {saida}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    origem = cli.add_mutually_exclusive_group(required=True)
    origem.add_argument("--demo", action="store_true", help="Cria dados fictícios")
    origem.add_argument("entrada", nargs="?", type=Path)
    cli.add_argument("--saida", type=Path, default=Path("relatorio_tratado.xlsx"))
    args = cli.parse_args()
    if args.saida.exists():
        cli.error("A saída já existe. Escolha outro nome com --saida.")
    if args.demo:
        args.entrada = Path("relatorio_bruto.xlsx")
        if args.entrada.exists():
            cli.error("relatorio_bruto.xlsx já existe. Use uma pasta vazia.")
        criar_exemplo(args.entrada)
    executar(args.entrada, args.saida)
