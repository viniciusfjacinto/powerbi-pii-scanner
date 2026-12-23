#!/usr/bin/env python3
"""
Linha de comando do powerbi-pii-scanner.

Uso:
    python cli.py "<link do painel>"                 # lista tabelas e colunas suspeitas
    python cli.py "<link>" --tabela NOME_DA_TABELA   # verifica (mascarado) uma tabela
    python cli.py "<link>" --verificar-tudo          # verifica todas as tabelas suspeitas

Os valores exibidos são sempre MASCARADOS. A ferramenta serve para você
auditar o SEU painel, não para extrair dados de terceiros.
"""

import argparse
import sys

from powerbi_pii_scanner import core, scanner

GRAV = {"alta": "ALTA", "media": "média"}


def _cor(txt, grav):
    cores = {"alta": "\033[91m", "media": "\033[93m"}
    fim = "\033[0m"
    return f"{cores.get(grav,'')}{txt}{fim}" if sys.stdout.isatty() else txt


def listar(ctx, mostrar_auxiliares):
    print(f"\nPainel : {ctx['nome_painel'] or '(sem nome)'}")
    print(f"Servidor: {ctx['api']}")
    print(f"Modelo : {ctx['modelo_id']}\n")
    total_susp = 0
    for t in ctx["tabelas"]:
        if t["auxiliar"] and not mostrar_auxiliares:
            continue
        marca = f"  [{t['suspeitas']} suspeita(s)]" if t["suspeitas"] else ""
        print(f"• {t['nome']}{_cor(marca,'alta')}")
        for c in t["colunas"]:
            if c["categoria"] and not c["medida"]:
                total_susp += 1
                print(f"     - {c['nome']}  ->  "
                      f"{_cor(c['categoria'] + ' (' + GRAV[c['gravidade']] + ')', c['gravidade'])}")
    print(f"\nColunas suspeitas de dado pessoal: {total_susp}")
    if total_susp:
        print("Use  --tabela <nome>  para confirmar (amostra mascarada).")


def verificar(ctx, tabela):
    print(f"\n== Verificação (mascarada) da tabela: {tabela} ==")
    for a in scanner.verificar_tabela(ctx, tabela):
        if a.get("erro"):
            print(f"  {a['coluna']}: erro ({a['erro']})")
            continue
        linha = (f"  {a['coluna']} [{a['categoria']}/{GRAV[a['gravidade']]}]: "
                 f"{a['preenchidos']}/{a['amostra']} preenchidos  "
                 f"exemplo: {a['exemplo_mascarado']}")
        if a.get("cpf_validos"):
            linha += f"  | CPFs válidos na amostra: {a['cpf_validos']}"
        if a.get("cnpj_validos"):
            linha += f"  | CNPJs válidos: {a['cnpj_validos']}"
        if a.get("distintos_no_painel") is not None:
            linha += f"  | distintos no painel: {a['distintos_no_painel']:,}".replace(",", ".")
        if a.get("erro_contagem"):
            linha += "  | distintos no painel: não foi possível contar"
        print(_cor(linha, a["gravidade"]))


def main():
    p = argparse.ArgumentParser(description="Audita um painel Power BI público em busca de dados pessoais.")
    p.add_argument("link", help="link público do painel (app.powerbi.com/view?r=...)")
    p.add_argument("--tabela", help="verifica (amostra mascarada) uma tabela específica")
    p.add_argument("--verificar-tudo", action="store_true", help="verifica todas as tabelas com colunas suspeitas")
    p.add_argument("--auxiliares", action="store_true", help="mostra também tabelas internas de data")
    args = p.parse_args()

    print("Inspecionando estrutura do painel (sem ler dados)...")
    try:
        ctx = scanner.inspecionar(args.link)
    except core.LinkInvalido as e:
        sys.exit(f"Erro: {e}")
    listar(ctx, args.auxiliares)

    if args.tabela:
        verificar(ctx, args.tabela)
    elif args.verificar_tudo:
        for t in ctx["tabelas"]:
            if t["suspeitas"]:
                verificar(ctx, t["nome"])


if __name__ == "__main__":
    main()
