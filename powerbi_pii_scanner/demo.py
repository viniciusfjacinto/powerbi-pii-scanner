"""
Painel de demonstração: estrutura e valores FICTÍCIOS, sem acesso à rede.

Oferece as mesmas funções de leitura do core (amostrar_coluna,
ler_tabela e contar_distinto), então passa pelas mesmas regras de detecção, validação e
mascaramento de um painel real.
"""

import sys

from . import scanner

_DISTINTOS = {"NU_CPF": 48213, "NO_ALUNO": 47902, "NO_MAE": 45118, "NO_RESPONSAVEL": 39540}


def _cpf(base):
    c = f"{base:09d}"
    for n in (9, 10):
        c += str(sum(int(c[i]) * (n + 1 - i) for i in range(n)) * 10 % 11 % 10)
    return c


def _ciclo(*valores):
    return lambda i: valores[i % len(valores)]


# tabela -> (oculta, {coluna: (oculta, gerador do i-ésimo valor)}, medidas)
_MODELO = {
    "ALUNOS": (False, {
        "NU_CPF": (True, lambda i: _cpf(100000007 + i * 7919)),
        "NO_ALUNO": (False, _ciclo("Aluna Exemplo Um", "Aluno Exemplo Dois")),
        "NO_MAE": (True, _ciclo("Mãe Exemplo Um", "Mãe Exemplo Dois")),
        "DT_NASCIMENTO": (False, _ciclo("2010-01-01", "2011-02-02")),
        "TP_COR_RACA": (False, _ciclo("Categoria A", "Categoria B", None)),
        "IN_DEFICIENCIA": (True, _ciclo("Sim", "Não")),
        "TP_SEXO": (False, _ciclo("F", "M")),
        "DS_EMAIL": (True, _ciclo("exemplo@example.com", None)),
        "NO_ESCOLA": (False, _ciclo("Escola Exemplo")),
        "SG_UF": (False, _ciclo("DF")),
        "NU_ANO": (False, _ciclo(2026)),
    }, ["Total de alunos", "Taxa de aprovação"]),
    "RESPONSAVEIS": (True, {
        "NO_RESPONSAVEL": (False, _ciclo("Pessoa Exemplo")),
        "NU_TELEFONE": (False, _ciclo("(00) 00000-0000")),
        "VL_RENDA_FAMILIAR": (False, _ciclo(1000, 2000, 3000)),
        "CO_CEP": (False, _ciclo("00000-000")),
    }, []),
    "ESCOLAS": (False, {
        "NO_ESCOLA": (False, _ciclo("Escola Exemplo")),
        "NO_MUNICIPIO": (False, _ciclo("Município Exemplo")),
        "SG_UF": (False, _ciclo("DF")),
        "QT_TURMAS": (False, _ciclo(12, 18)),
    }, ["Total de escolas"]),
}


def amostrar_coluna(api, chave, modelo_id, tabela, coluna, top=1000):
    gerar = _MODELO[tabela][1][coluna][1]
    return [gerar(i) for i in range(top)]


def ler_tabela(api, chave, modelo_id, tabela, colunas, top=100):
    return [[_MODELO[tabela][1][c][1](i) for c in colunas] for i in range(top)]


def contar_distinto(api, chave, modelo_id, tabela, coluna):
    return _DISTINTOS[coluna]


def contexto():
    """Mesmo formato devolvido por scanner.inspecionar."""
    tabelas = []
    for nome, (oculta, colunas, medidas) in _MODELO.items():
        tabelas.append({
            "nome": nome, "oculta": oculta, "auxiliar": False,
            "colunas": [{"nome": c, "medida": False, "oculta": o} for c, (o, _) in colunas.items()]
                       + [{"nome": m, "medida": True, "oculta": False} for m in medidas],
        })
    return {
        "api": None, "chave": None, "modelo_id": 0,
        "nome_painel": "Painel de Matrículas",
        "tabelas": scanner.marcar_suspeitas(tabelas),
        "fonte": sys.modules[__name__],
        "demo": True,
    }
