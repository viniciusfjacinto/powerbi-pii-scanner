"""Falhas de leitura precisam aparecer: erro não pode parecer painel limpo."""

import unittest
from pathlib import Path
from unittest import mock

from powerbi_pii_scanner import core, demo, scanner

try:
    from streamlit.testing.v1 import AppTest
except ImportError:
    AppTest = None

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def coluna(nome, categoria, gravidade="alta"):
    return {"nome": nome, "medida": False, "oculta": False,
            "categoria": categoria, "gravidade": gravidade}


def texto(at):
    return "".join(m.value for m in at.markdown)


def contexto():
    return {"api": "https://exemplo.invalid", "chave": "k", "modelo_id": 1, "nome_painel": "Teste",
            "tabelas": [{"nome": "ALUNOS", "oculta": False, "auxiliar": False, "suspeitas": 2,
                         "colunas": [coluna("NU_CPF", "identificador"),
                                     coluna("DT_NASC", "nascimento")]}]}


def amostra_com_falha(api, chave, modelo_id, tabela, nome, top=1000):
    if nome == "DT_NASC":
        raise RuntimeError("tempo esgotado")
    return ["529.982.247-25"]


class VerificarTabela(unittest.TestCase):
    def test_falha_em_uma_coluna_e_relatada_e_nao_para_as_outras(self):
        with mock.patch.object(core, "amostrar_coluna", amostra_com_falha), \
             mock.patch.object(core, "contar_distinto", return_value=1):
            cpf, nasc = scanner.verificar_tabela(contexto(), "ALUNOS")
        self.assertEqual((cpf["cpf_validos"], cpf["distintos_no_painel"]), (1, 1))
        self.assertEqual(nasc, {"coluna": "DT_NASC", "erro": "tempo esgotado"})

    def test_falha_na_contagem_preserva_a_amostra(self):
        with mock.patch.object(core, "amostrar_coluna", return_value=["529.982.247-25"]), \
             mock.patch.object(core, "contar_distinto", side_effect=RuntimeError("falhou")):
            cpf = scanner.verificar_tabela(contexto(), "ALUNOS")[0]
        self.assertEqual((cpf["cpf_validos"], cpf["erro_contagem"]), (1, "falhou"))
        self.assertNotIn("distintos_no_painel", cpf)


def resposta(formato, linhas, descritor, dicionarios=None):
    linhas = [dict(ln) for ln in linhas]
    if linhas:
        linhas[0]["S"] = formato
    return {"descriptor": {"Select": descritor},
            "dsr": {"DS": [{"PH": [{"DM0": linhas}], "ValueDicts": dicionarios or {}}]}}


class ExtrairChave(unittest.TestCase):
    PRIVADO = "https://app.powerbi.com/groups/me/reports/0000/1111?ctid=2222&experience=power-bi"

    def test_link_publico(self):
        # {"k":"abc","t":"def"}
        self.assertEqual(core.extrair_chave(
            "https://app.powerbi.com/view?r=eyJrIjoiYWJjIiwidCI6ImRlZiJ9&pageName=x"), "abc")

    def test_mensagem_diz_o_que_ha_de_errado(self):
        for link, trecho in [
                (self.PRIVADO, "painel privado"),
                (self.PRIVADO + "&filter=a", "painel privado"),
                ("", "Cole o link público"),
                ("https://exemplo.invalid", "Cole o link público"),
                ("https://app.powerbi.com/view?r=eyJrIjoi", "incompleto")]:
            with self.subTest(link=link), self.assertRaisesRegex(core.LinkInvalido, trecho):
                core.extrair_chave(link)


class LerTabela(unittest.TestCase):
    FORMATO = [{"N": "G0", "T": 1, "DN": "D0"}, {"N": "G1", "T": 7}, {"N": "G2", "T": 4}]
    # de propósito fora de ordem: c0 está em G2, e c2 em G0
    DESCRITOR = [{"Name": "c0", "Value": "G2"}, {"Name": "c1", "Value": "G1"}, {"Name": "c2", "Value": "G0"}]

    def ler(self, data):
        with mock.patch.object(core, "_executar", return_value=data):
            return core.ler_tabela("api", "k", 1, "T", ["ano", "data", "uf"])

    def test_liga_valores_as_colunas_pelo_descritor(self):
        linhas = [{"C": [0, 0, 2025]}, {"C": [1, 2026], "R": 2}, {"C": [2027], "R": 1, "Ø": 2}]
        self.assertEqual(self.ler(resposta(self.FORMATO, linhas, self.DESCRITOR, {"D0": ["DF", "GO"]})), [
            [2025, "01/01/1970", "DF"], [2026, "01/01/1970", "GO"], [2027, None, "GO"]])

    def test_sem_ligacao_segura_e_erro(self):
        linhas = [{"C": ["DF", 0, 2025]}]
        for descritor in ([], self.DESCRITOR[:2], [{**d, "Value": "G0"} for d in self.DESCRITOR]):
            with self.subTest(descritor=descritor), self.assertRaises(RuntimeError):
                self.ler(resposta(self.FORMATO, linhas, descritor))

    def test_tabela_vazia(self):
        self.assertEqual(self.ler(resposta(self.FORMATO, [], [])), [])


class VerTabela(unittest.TestCase):
    def test_mascara_pelo_nome_e_pelo_conteudo_e_mantem_o_resto(self):
        ctx = contexto()
        ctx["tabelas"][0]["colunas"] += [
            coluna("Documento", None, None), coluna("SG_UF", None, None),
            {**coluna("Total", None, None), "medida": True}]
        linhas = [["529.982.247-25", "01/02/2010", "52998224725", "DF"], [None, None, None, None]]
        with mock.patch.object(core, "ler_tabela", return_value=linhas) as ler:
            r = scanner.ver_tabela(ctx, "ALUNOS")
        self.assertEqual(ler.call_args[0][4], ["NU_CPF", "DT_NASC", "Documento", "SG_UF"])
        self.assertEqual([c["mascarada_por"] for c in r["colunas"]], ["nome", "nome", "conteudo", None])
        self.assertEqual(r["linhas"], [["***.***.***-**", "**/**/****", "***.***.***-**", "DF"], ["(vazio)"] * 4])


@unittest.skipIf(AppTest is None, "Streamlit não instalado")
class InterfaceWeb(unittest.TestCase):
    def verificar(self, amostrar):
        with mock.patch.object(core, "amostrar_coluna", amostrar), \
             mock.patch.object(core, "contar_distinto", side_effect=RuntimeError("falhou")):
            at = AppTest.from_file(APP, default_timeout=30)
            at.session_state["ctx"] = contexto()
            at.run()
            botao = next(b for b in at.button if b.label.startswith("Verificar amostra"))
            botao.click().run()
        self.assertFalse(at.exception)
        return at

    def test_mostra_colunas_que_falharam_junto_com_o_resultado(self):
        at = self.verificar(amostra_com_falha)
        self.assertIn("1 de 2", at.warning[0].value)
        self.assertIn("DT_NASC", at.warning[0].value)
        self.assertIn('class="amostra"', texto(at))
        self.assertIn("não foi possível contar", texto(at))

    def test_se_tudo_falhar_nao_mostra_tabela_vazia(self):
        at = self.verificar(mock.Mock(side_effect=RuntimeError("falhou")))
        self.assertIn("2 de 2", at.warning[0].value)
        self.assertNotIn('class="amostra"', texto(at))

    def test_demonstracao_funciona_sem_rede_e_mascarada(self):
        with mock.patch.object(core.urllib.request, "urlopen", side_effect=AssertionError("usou a rede")):
            at = AppTest.from_file(APP, default_timeout=30).run()
            next(b for b in at.button if b.label == "Ver demonstração").click().run()
            next(b for b in at.button if b.label.startswith("Verificar amostra")).click().run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertIn("Demonstração com dados fictícios", texto(at))
        self.assertIn("***.***.***-**</td>", texto(at))
        for coluna_ in ("NU_CPF", "NO_ALUNO", "DT_NASCIMENTO"):
            valor = demo.amostrar_coluna(None, None, 0, "ALUNOS", coluna_, 1)[0]
            self.assertNotIn(valor, texto(at))

    def test_ver_dados_mostra_todas_as_colunas_com_as_sensiveis_mascaradas(self):
        ctx = contexto()
        ctx["tabelas"][0]["colunas"] += [coluna("Documento", None, None), coluna("SG_UF", None, None)]
        linhas = [["529.982.247-25", "01/02/2010", "11144477735", "<b>DF</b>"]]
        with mock.patch.object(core, "ler_tabela", return_value=linhas):
            at = AppTest.from_file(APP, default_timeout=30)
            at.session_state["ctx"] = ctx
            at.run()
            next(b for b in at.button if b.label == "Ver dados da tabela").click().run()
        self.assertFalse(at.exception)
        self.assertIn("&lt;b&gt;DF&lt;/b&gt;", texto(at))
        self.assertIn("Mascaradas também pelo conteúdo", texto(at))
        for cru in ("529.982.247-25", "01/02/2010", "11144477735"):
            self.assertNotIn(cru, texto(at))
            self.assertNotIn(cru, str(at.session_state["dados"]))

    def test_mostra_o_total_de_tabelas_inclusive_as_internas(self):
        ctx = contexto()
        ctx["tabelas"] += [
            {"nome": "ESCOLAS", "oculta": False, "auxiliar": False, "suspeitas": 0, "colunas": []},
            {"nome": "LocalDateTable_1", "oculta": True, "auxiliar": True, "suspeitas": 0, "colunas": []}]
        at = AppTest.from_file(APP, default_timeout=30)
        at.session_state["ctx"] = ctx
        at.run()
        self.assertIn("3 tabelas no painel", texto(at))
        self.assertIn("1 com coluna", texto(at))
        self.assertIn("1 interna de data, fora da lista", texto(at))
        self.assertEqual(len(at.selectbox[0].options), 2)
        at.checkbox[0].check().run()
        self.assertIn("3 tabelas no painel", texto(at))
        self.assertNotIn("fora da lista", texto(at))
        self.assertEqual(len(at.selectbox[0].options), 3)

    def test_nomes_vindos_do_painel_nao_viram_html(self):
        ctx = contexto()
        ctx["nome_painel"] = ctx["tabelas"][0]["colunas"][0]["nome"] = "<img src=x>cpf"
        at = AppTest.from_file(APP, default_timeout=30)
        at.session_state["ctx"] = ctx
        at.run()
        self.assertFalse(at.exception)
        self.assertNotIn("<img", texto(at))
        self.assertIn("&lt;img", texto(at))

    def test_link_invalido_explica_o_formato(self):
        at = AppTest.from_file(APP, default_timeout=30).run()
        at.text_input[0].input("https://exemplo.invalid")
        next(b for b in at.button if b.label == "Analisar painel").click().run()
        self.assertIn("app.powerbi.com/view?r=", at.error[0].value)


if __name__ == "__main__":
    unittest.main()
