"""Regras de detecção, validação e mascaramento. Todos os valores são fictícios."""

import random
import unittest

from powerbi_pii_scanner import pii


def gerar_cpf(base):
    c = f"{base:09d}"
    for n in (9, 10):
        c += str(sum(int(c[i]) * (n + 1 - i) for i in range(n)) * 10 % 11 % 10)
    return c


class ClassificarColuna(unittest.TestCase):
    def conferir(self, categoria, gravidade, nomes):
        for nome in nomes:
            with self.subTest(coluna=nome):
                self.assertEqual(pii.classificar_coluna(nome), (categoria, gravidade))

    def test_identificadores(self):
        self.conferir("identificador", "alta", [
            "CPF", "cpf", "CPFs", "CPF_ALUNO", "NU_CPF", "NO_CPF", "CPF do aluno", "cpfAluno",
            "CPFAluno", "Nº CPF", "CPF_MAE", "CNPJ_ESCOLA", "NU_RG", "RG_ALUNO", "NU_NIS",
            "PIS_PASEP", "TITULO_ELEITOR", "Título de Eleitor"])
        self.conferir("identificador", "media", [
            "ID_MATRICULA", "Matrícula", "ID_ALUNO", "idAluno", "cod_aluno", "CO_PESSOA_FISICA",
            "id_pessoa", "sk_beneficiario", "MATRICULAS_ALUNO"])

    def test_nomes_de_pessoa(self):
        self.conferir("nome", "alta", [
            "NOME", "Nome", "NO_ALUNO", "NO_PESSOA", "NM_ALUNO", "Nome do Aluno", "NomeAluno",
            "NOME_MAE", "Nome da Mãe", "NOME_SOCIAL", "NOME_COMPLETO", "NO_BENEFICIARIO",
            "NOME_DIRETOR_ESCOLA", "Nome dos pais", "NO_BENEFIC", "NO_ORIENTADOR",
            "NOME_GRUPO_FAMILIAR"])

    def test_prefixo_no_sem_dizer_de_quem_fica_como_media(self):
        self.conferir("nome", "media", ["NO_COMPLETO", "NO_SOCIAL"])

    def test_demais_categorias(self):
        self.conferir("contato", "alta", ["DS_EMAIL", "E-mail", "TELEFONE1", "NU_FONE"])
        self.conferir("endereco", "alta", ["CEP_ALUNO", "CO_CEP", "Endereço", "NO_BAIRRO"])
        self.conferir("nascimento", "alta", ["DT_NASCIMENTO", "dt_nasc", "dataNasc", "DataDerivadaNasc"])
        self.conferir("sensivel_lgpd", "alta", [
            "TP_COR_RACA", "RACACOR", "Raças", "Raça", "Cor", "Cor/Raça", "Cor do aluno", "IN_DEFICIENCIA",
            "Orientação Sexual", "CID", "Saúde", "Filiação", "Gravidez"])
        self.conferir("sensivel_lgpd", "media", ["ORIENTACAO", "Orientação do aluno"])
        self.conferir("socioeconomico", "media", ["RENDA_FAMILIAR", "VL_SALARIO", "Benefício"])
        self.conferir("sexo_genero", "media", ["TP_SEXO", "Sexo", "Gênero", "Nacionalidade"])

    def test_nao_sinaliza_o_que_nao_e_dado_pessoal(self):
        self.conferir(None, None, [
            "NOME_ESCOLA", "NO_ENTIDADE", "NOME_MUNICIPIO", "NO_MUNICIPIO", "NM_UF", "Nome do Curso",
            "ORIENTACAO_PEDAGOGICA", "GRACA", "PLACA", "GRAVIDADE", "COR_FUNDO", "NOMEACAO",
            "ARRENDAMENTO", "No prazo", "Nº de turmas", "ANO", "QT_TURMAS", ""])


    def test_contagens_nao_sao_dado_pessoal(self):
        self.conferir(None, None, [
            "qtd_matricula", "QT_MATRICULAS", "QTDE_MATRICULA", "qtdMatricula", "Qtd. Matrículas",
            "Quantidade de matrículas", "matricula_qtd", "QT_BENEFICIARIOS", "QTD_ALUNOS_DEFICIENCIA",
            "QTD_CPF", "Total de matrículas", "Nº de matrículas", "Total de beneficiários"])

    def test_parece_contagem_mas_e_da_pessoa(self):
        self.conferir("identificador", "media", ["NU_MATRICULA", "num_matricula", "Nº Matrícula"])
        self.conferir("identificador", "alta", ["NU_CPF", "NUMERO_CPF"])
        self.conferir("socioeconomico", "media", ["QTD_SALARIOS_MINIMOS", "TOTAL_RENDA"])


class ValidarDocumentos(unittest.TestCase):
    def test_cpf(self):
        for v in ("529.982.247-25", "52998224725", 52998224725, 52998224725.0):
            self.assertTrue(pii.cpf_valido(v), v)
        for v in ("52998224724", "11111111111", "123456", "", None):
            self.assertFalse(pii.cpf_valido(v), v)

    def test_cnpj(self):
        self.assertTrue(pii.cnpj_valido("11.222.333/0001-81"))
        for v in ("11222333000180", "00000000000000", "52998224725"):
            self.assertFalse(pii.cnpj_valido(v), v)

    def test_ids_curtos_nao_viram_cpf(self):
        rnd = random.Random(1)
        ids = [rnd.randint(100000, 999999) for _ in range(1000)]
        # garante que o caso é real: completando com zeros, alguns passariam
        self.assertTrue(any(pii.cpf_valido(str(i).zfill(11)) for i in ids))
        resumo = pii.verificar_coluna(ids, "identificador")
        self.assertEqual((resumo["cpf_validos"], resumo["cnpj_validos"]), (0, 0))

    def test_cpf_numerico_que_perdeu_zeros_ainda_conta(self):
        # a amostra pode vir ordenada, só com os menores CPFs da coluna
        cpfs = [int(gerar_cpf(b)) for b in range(1000, 1100)]
        self.assertTrue(all(len(str(c)) < 11 for c in cpfs))
        self.assertEqual(pii.verificar_coluna(cpfs, "identificador")["cpf_validos"], 100)

    def test_coluna_misturada(self):
        valores = ["529.982.247-25", "11.222.333/0001-81", "abc", None, ""]
        resumo = pii.verificar_coluna(valores, "identificador")
        self.assertEqual((resumo["amostra"], resumo["preenchidos"]), (5, 3))
        self.assertEqual((resumo["cpf_validos"], resumo["cnpj_validos"]), (1, 1))


class DetectarConteudo(unittest.TestCase):
    def test_encontra_dado_pessoal_em_coluna_de_nome_neutro(self):
        casos = [
            ("Documento", ["529.982.247-25", "x"], "identificador"),
            ("chave", [52998224725], "identificador"),
            ("chave", [52998224725.0], "identificador"),
            ("chave", [int(gerar_cpf(b)) for b in range(1000, 1050)], "identificador"),
            ("OBS", ["nada", "falar com 529.982.247-25 amanhã"], "identificador"),
            ("OBS", ["CNPJ 11.222.333/0001-81"], "identificador"),
            ("OBS", ["ok", "ana@exemplo.com"], "contato"),
            ("OBS", ["(61) 99999-1234"], "contato"),
            ("ALUNO", ["Ana Li", "Ana Li", "Ana Li"], "nome"),
            ("coluna1", ["Ana Li", "José D'Ávila", "Rui de Sá"], "nome"),
            ("DIRETOR_ESCOLA", ["Ana Li", "Rui Sá"], "nome"),
        ]
        for nome, valores, esperado in casos:
            with self.subTest(coluna=nome, valores=valores[:2]):
                self.assertEqual(pii.detectar_conteudo(nome, valores), esperado)

    def test_deixa_passar_dado_comum(self):
        casos = [
            ("ESCOLA", ["Escola Azul", "Escola Verde"]),
            ("SG_UF", ["DF", "GO"]),
            ("SITUACAO", ["Em curso"] * 5 + ["Não informado"] * 5),
            ("NU_ANO", [2025, 2026]),
            ("CO_ENTIDADE", list(range(53000000, 53000100))),
            ("DATA", ["01/02/2026", "2026-02-01"]),
            ("PERIODO", ["2025-2026"]),
            ("VL", [1412.5, None, ""]),
            ("vazia", [None, ""]),
        ]
        for nome, valores in casos:
            with self.subTest(coluna=nome):
                self.assertIsNone(pii.detectar_conteudo(nome, valores))


class Mascarar(unittest.TestCase):
    def test_formatos(self):
        casos = [
            ("529.982.247-25", "identificador", "***.***.***-**"),
            ("11222333000181", "identificador", "**.***.***/****-**"),
            ("123456", "identificador", "***"),
            ("Ana Li", "nome", "A*** L***"),
            ("ana@exemplo.com", "contato", "a***"),
            ("(61) 99999-1234", "contato", "*** ***"),
            ("Rua Azul 12", "endereco", "R*** A*** ***"),
            ("1990-05-17", "nascimento", "**/**/****"),
            (642988800000, "nascimento", "**/**/****"),
            ("Deficiência visual", "sensivel_lgpd", "***"),
            (1412.0, "socioeconomico", "***"),
            ("Feminino", "sexo_genero", "***"),
            (None, "nome", "(vazio)"),
            ("   ", "nome", "***"),
        ]
        for valor, categoria, esperado in casos:
            with self.subTest(categoria=categoria, valor=valor):
                self.assertEqual(pii.mascarar(valor, categoria), esperado)

    def test_nenhuma_categoria_devolve_o_valor_real(self):
        categorias = {c for c, _, _ in pii.REGRAS} | {"nome", "categoria_nova", None}
        for categoria in categorias:
            for valor in ("Segredo", "1990-05-17", 1412.0, 7, True):
                with self.subTest(categoria=categoria, valor=valor):
                    self.assertNotIn(str(valor), pii.mascarar(valor, categoria))
                    self.assertNotIn(str(valor), str(
                        pii.verificar_coluna([valor], categoria)["exemplo_mascarado"]))


if __name__ == "__main__":
    unittest.main()
