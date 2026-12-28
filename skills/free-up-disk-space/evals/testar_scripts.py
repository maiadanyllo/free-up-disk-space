#!/usr/bin/env python3
"""Confere os scripts da skill nesta máquina, em segundos. Só mexe numa pasta temporária que ele mesmo cria.

  testar_scripts.py       saída 0 se tudo passou

Rode ao instalar num sistema novo e depois de mudar qualquer script.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, SCRIPTS)
sys.dont_write_bytecode = True
import disco
import uso

MB = 2**20


def rodar(script, *args, **x):
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script), *args], capture_output=True, timeout=120, **x)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def gravar(caminho, mb):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "wb") as f:
        f.write(os.urandom(MB) * mb)


class Base(unittest.TestCase):
    def setUp(self):
        # Na pasta de usuário: a temporária pode ser um disco de memória.
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="teste-disco-", dir=os.path.expanduser("~")))
        self.casa, self.saida = os.path.join(self.dir, "casa"), os.path.join(self.dir, "saida")
        os.makedirs(self.casa)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def em(self, *partes):
        return os.path.join(self.casa, *partes)


class Medicao(Base):
    def test_hardlink_conta_uma_vez(self):
        gravar(self.em("a.bin"), 20)
        os.link(self.em("a.bin"), self.em("b.bin"))
        self.assertAlmostEqual(disco.Varredura(self.casa).total / MB, 20, delta=1)

    @unittest.skipIf(disco.WINDOWS, "no Windows exige marcar o arquivo como esparso")
    def test_esparso_conta_o_ocupado(self):
        with open(self.em("vazio.img"), "wb") as f:
            f.truncate(50 * 1024 * MB)
        self.assertLess(disco.Varredura(self.casa).total, MB)

    def test_erro_inesperado_nao_trava(self):
        os.makedirs(self.em("x", "y"))
        gravar(self.em("bom.bin"), 5)
        original = disco.Varredura._ler

        def com_defeito(v, pasta, mae):
            if pasta.endswith("x"):
                raise RuntimeError("defeito de teste")
            return original(v, pasta, mae)
        disco.Varredura._ler = com_defeito
        achado = []
        try:
            t = threading.Thread(target=lambda: achado.append(disco.Varredura(self.casa)), daemon=True)
            t.start()
            t.join(20)
        finally:
            disco.Varredura._ler = original
        self.assertTrue(achado, "a varredura travou")
        self.assertEqual(len(achado[0].sem_acesso), 1)
        self.assertGreater(achado[0].total, 4 * MB)

    def test_link_nao_e_seguido(self):
        fora = os.path.join(self.dir, "fora")
        gravar(os.path.join(fora, "grande.bin"), 20)
        ligar(fora, self.em("atalho"))
        self.assertLess(disco.Varredura(self.casa).total, MB)

    def test_nomes_estranhos(self):
        gravar(self.em("ação é ü 日本 🎬.bin"), 12)
        os.makedirs(self.em(*["pasta-com-nome-bem-comprido-para-passar-do-limite"] * 3))
        if not disco.WINDOWS:
            gravar(self.em("tab\te\nlinha\r.bin"), 12)
        codigo, texto = rodar("varrer.py", "medir", "--raiz", self.casa, "--saida", self.saida)
        self.assertEqual(codigo, 0, texto)
        codigo, texto = rodar("varrer.py", "abrir", "--saida", self.saida, self.casa, "--min-mb", "1")
        self.assertEqual(codigo, 0, texto)
        self.assertIn("ação é ü 日本 🎬.bin", texto)

    @unittest.skipIf(disco.WINDOWS or not shutil.which("du"), "sem du")
    def test_bate_com_du(self):
        for n in range(30):
            gravar(self.em(f"p{n % 5}", f"{n}.bin"), 1)
        du = int(subprocess.run(["du", "-sk", self.casa], capture_output=True, text=True).stdout.split()[0]) * 1024
        self.assertAlmostEqual(disco.Varredura(self.casa).total / du, 1, delta=0.02)

    def test_sistema(self):
        raizes = disco.discos_internos()
        self.assertTrue(raizes)
        total, livre, usado = disco.espaco(raizes[0])
        self.assertTrue(0 < usado <= total and 0 <= livre < total)
        self.assertEqual(disco.identidade(), disco.identidade())
        self.assertIsInstance(disco.saude(raizes[0]), str)
        self.assertTrue(disco.programas_abertos(), "não listou os programas abertos")
        self.assertEqual(rodar("uso.py")[0], 0)


class Uso(unittest.TestCase):
    def test_vdf_com_aspas_e_raiz_de_disco(self):
        texto = r'''"a" { "nome" "diz \"oi\"" "path" "D:\\" "apps" { "10" { "LastPlayed" "99" } } } "b" { "path" "E:\\Jogos" }'''
        d = uso.vdf(texto)
        self.assertEqual(disco.os.path.normpath(d["a"]["path"]) if disco.WINDOWS else d["a"]["path"], "D:\\")
        self.assertEqual(d["a"]["apps"]["10"]["lastplayed"], "99")
        self.assertEqual(d["b"]["path"], "E:\\Jogos")


def ligar(alvo, nome):
    if disco.WINDOWS:
        subprocess.run(["cmd", "/c", "mklink", "/J", nome, alvo], capture_output=True, check=True)
    else:
        os.symlink(alvo, nome)


class Travas(Base):
    def test_protegidos(self):
        for c in ("~", os.path.dirname(os.path.expanduser("~")), "~/.ssh/id", "~/Documents", os.path.abspath(os.sep),
                  "~/Downloads", "~/OneDrive", "~/OneDrive - Empresa", "~/Library/CloudStorage/GoogleDrive-x",
                  os.path.join(os.path.dirname(os.path.expanduser("~")), "vizinho") if os.path.expanduser("~") != "/root" else "/home/vizinho",
                  "C:/Windows/System32" if disco.WINDOWS else "/usr/lib"):
            self.assertTrue(disco.protegido(c), c)
        for c in disco._pessoais():
            self.assertTrue(disco.protegido(c), c)
        self.assertTrue(disco.recusa("~/OneDrive", "apagar"))
        self.assertFalse(disco.recusa("~/OneDrive", "reduzir"))
        self.assertTrue(disco.recusa("~", "decidir"))
        for c in (self.em("qualquer"), "~/Documents/video.mp4", "~/AppData/Local/npm-cache"):
            self.assertFalse(disco.protegido(c), c)

    def test_catalogo_vale_para_dentro(self):
        def volta(*p):
            regra = disco.regra_vigente(self.em(*p))
            return regra and regra[1]
        for p in ((".codex", "sessions", "2026"), ("OneDrive", "Fotos"), ("Chrome", "User Data", "Default"), ("vm", "disco.vdi"), (".ollama", "models")):
            self.assertIn(volta(*p), disco.NAO_VOLTA, p)
        self.assertEqual(volta("Chrome", "User Data", "Default", "Cache"), "sozinho")
        self.assertIsNone(volta("Projetos", "site"))
        with open(os.path.join(SCRIPTS, "..", "assets", "conhecidos.json"), encoding="utf-8") as f:
            for regra in json.load(f)["regras"]:
                self.assertIn(regra[2], {"sozinho", "baixando"} | disco.NAO_VOLTA, regra)
                self.assertEqual(regra[0], regra[0].lower())

    def analisar(self, *itens):
        """Mede e monta; devolve a saída de montar.py já aprovada."""
        self.assertEqual(rodar("varrer.py", "medir", "--raiz", self.casa, "--saida", self.saida)[0], 0)
        codigo, texto = self.montar(*itens)
        self.assertEqual(codigo, 0, texto)

    def conferir(self, *args, **x):
        return rodar("conferir.py", "--saida", self.saida, *args, **x)

    def test_pasta_de_cima_nao_esconde_o_que_nao_volta(self):
        gravar(self.em("app", "Cursor", "User", "globalStorage", "estado.db"), 12)
        gravar(self.em("app", "lixo.bin"), 12)
        rodar("varrer.py", "medir", "--raiz", self.casa, "--saida", self.saida)
        codigo, texto = self.montar(self.item(caminhos=[self.em("app")]))
        self.assertEqual(codigo, 1)
        self.assertIn("Conversas e estado do Cursor", texto)
        codigo, texto = self.montar(self.item(caminhos=[self.em("app")], decisao="decidir"))
        self.assertEqual(codigo, 0, texto)
        self.assertIn("dentro há Conversas e estado do Cursor", self.conferir("a")[1])

    def test_limpeza_com_excecao_e_pagina_depois(self):
        gravar(self.em("cache", "a.bin"), 30)
        gravar(self.em("cache", "guardar", "unico.bin"), 20)
        gravar(self.em("pequeno.exe"), 2)
        self.analisar(self.item(caminhos=[self.em("cache")]), self.item(id="p", nome="P", caminhos=[self.em("pequeno.exe")]),
                      self.item(id="b", nome="B", decisao="manter", caminhos=[self.em("cache", "guardar")]))
        os.remove(self.em("cache", "a.bin"))
        os.remove(self.em("pequeno.exe"))
        codigo, texto = self.conferir("--depois", "a", "p")
        self.assertEqual(codigo, 0, texto)
        self.assertIn("saiu, exceções mantidas", texto)
        codigo, texto = rodar("montar.py", "--saida", self.saida)
        self.assertEqual(codigo, 0, texto)
        with open(os.path.join(self.saida, "calculado.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual({i["id"] for i in d["sairam"]}, {"a", "p"})
        self.assertAlmostEqual(next(i for i in d["itens"] if i["id"] == "b")["bytes"] / MB, 20, delta=1)

    def test_reduzir(self):
        gravar(self.em("fotos.bin"), 40)
        self.analisar(self.item(decisao="reduzir", ganho_gb=30 * MB / disco.GB, caminhos=[self.em("fotos.bin")]))
        self.assertEqual(self.conferir("--depois", "a")[0], 1)
        gravar(self.em("fotos.bin"), 5)
        codigo, texto = self.conferir("--depois", "a")
        self.assertEqual(codigo, 0, texto)
        self.assertEqual(rodar("montar.py", "--saida", self.saida)[0], 0)

    @unittest.skipIf(not disco.WINDOWS and os.geteuid() == 0, "o administrador vê tudo")
    def test_sem_acesso_nunca_e_saiu(self):
        gravar(self.em("cache", "a.bin"), 12)
        gravar(self.em("cache", "negada", "b.bin"), 3)
        self.analisar(self.item(caminhos=[self.em("cache")]))
        negada = self.em("cache", "negada")
        negar, devolver = ((["icacls", negada, "/deny", "*S-1-1-0:(RD)"], ["icacls", negada, "/remove:d", "*S-1-1-0"]) if disco.WINDOWS
                           else (["chmod", "000", negada], ["chmod", "700", negada]))
        subprocess.run(negar, check=True, capture_output=True)
        try:
            os.remove(self.em("cache", "a.bin"))
            codigo, texto = self.conferir("--depois", "a")
            self.assertEqual(codigo, 1)
            self.assertIn("NÃO SEI", texto)
            self.assertIn("NÃO CONSEGUI VER TUDO", self.conferir("a")[1])
        finally:
            subprocess.run(devolver, check=True, capture_output=True)

    @unittest.skipUnless(shutil.which("git"), "sem git")
    def test_git(self):
        repo = self.em("site")

        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", repo, *args], check=True, capture_output=True)
        gravar(os.path.join(repo, "a.bin"), 12)
        git("init", "-q")
        for nome, texto in ((".gitignore", "*.env\nnode_modules/\n"), ("unico.env", "x"), ("node_modules/p.js", "x")):
            os.makedirs(os.path.dirname(os.path.join(repo, nome)), exist_ok=True)
            with open(os.path.join(repo, nome), "w") as f:
                f.write(texto)
        git("add", ".")
        git("commit", "-qm", "um")
        self.analisar(self.item(decisao="decidir", caminhos=[repo]))
        indice = os.path.join(repo, ".git", "index")
        os.utime(os.path.join(repo, "a.bin"), (1, 1))  # obrigaria o git status comum a regravar o índice
        antes = os.stat(indice).st_mtime_ns
        texto = self.conferir("a")[1]
        self.assertIn("1 commits que só existem aqui", texto)
        self.assertIn("1 arquivos fora do Git, como unico.env", texto)
        self.assertEqual(os.stat(indice).st_mtime_ns, antes, "a conferência gravou no projeto")

        marca = os.path.join(self.dir, "executou")
        with open(os.path.join(repo, ".git", "config"), "a") as f:
            f.write(f'[core]\n\tfsmonitor = "touch \'{marca.replace(os.sep, "/")}\'"\n')
        self.conferir("a")
        self.assertFalse(os.path.exists(marca), "rodou um programa do projeto")
        with open(os.path.join(repo, ".git", "config"), "a") as f:
            f.write('[filter "x"]\n\tclean = cat\n')
        self.assertIn("NÃO CONFERIDO", self.conferir("a")[1])

    def test_em_uso_nao_acusa_o_vizinho(self):
        import conferir
        k = self.em("cena").replace(os.sep, "/")
        self.assertEqual(conferir.quem_usa(self.em("cena"), [f"blender\tblender {k}2/a.blend"]), [])
        self.assertEqual(conferir.quem_usa(self.em("cena"), [f"blender\tblender {k}/a.blend"]), ["blender"])

    def test_til_na_saida(self):
        gravar(self.em("a.bin"), 12)
        relativa = "~/" + os.path.relpath(self.saida, os.path.expanduser("~")).replace(os.sep, "/")
        self.assertEqual(rodar("varrer.py", "medir", "--raiz", self.casa, "--saida", relativa, cwd=self.dir)[0], 0)
        self.assertTrue(os.path.exists(os.path.join(self.saida, "medicao.json")))

    def item(self, **x):
        return dict(dict(id="a", nome="A", tipo="Projetos", decisao="apagar", resumo="r", sai="s", perde="p", volta="v", prova="x",
                         duvida="d", recomendacao="m"), **x)

    def montar(self, *itens):
        with open(os.path.join(self.saida, "itens.json"), "w", encoding="utf-8") as f:
            json.dump({"itens": list(itens)}, f)
        return rodar("montar.py", "--saida", self.saida)

    def test_do_comeco_ao_fim(self):
        gravar(self.em("cache", "a.bin"), 30)
        gravar(self.em("cache", "guardar", "unico.bin"), 20)
        gravar(self.em(".claude", "projects", "conversa.jsonl"), 15)
        fora = os.path.join(self.dir, "fora")
        gravar(os.path.join(fora, "b.bin"), 1)
        self.assertEqual(rodar("varrer.py", "medir", "--raiz", self.casa, "--saida", self.saida)[0], 0)
        codigo, texto = rodar("varrer.py", "panorama", "--saida", self.saida, "--min-mb", "10")
        self.assertEqual(codigo, 0, texto)
        self.assertIn("Conversas e memória do Claude Code", texto)

        codigo, texto = self.montar(self.item(caminhos=[self.em(".claude", "projects")]))
        self.assertEqual(codigo, 1)
        self.assertIn("não volta sozinho", texto)

        cache = self.item(caminhos=[self.em("cache")])
        guardar = self.item(id="b", nome="B", decisao="manter", caminhos=[self.em("cache", "guardar")])
        codigo, texto = self.montar(cache, guardar)
        self.assertEqual(codigo, 0, texto)
        with open(os.path.join(self.saida, "calculado.json"), encoding="utf-8") as f:
            a = next(i for i in json.load(f)["itens"] if i["id"] == "a")
        self.assertAlmostEqual(a["bytes"] / MB, 30, delta=1)
        self.assertEqual(len(a["exceto"]), 1)

        if disco.WINDOWS:
            ligar(fora, self.em("cache", "atalho"))
            self.assertIn("levam para fora", rodar("conferir.py", "--saida", self.saida, "a")[1])
            os.rmdir(self.em("cache", "atalho"))
        if shutil.which("git"):
            subprocess.run(["git", "init", "-q", self.em("cache")], check=True)
            self.assertIn("alterações sem commit", rodar("conferir.py", "--saida", self.saida, "a")[1])
        aberto = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(60)", self.em("cache", "a.bin")])
        try:
            self.assertIn("EM USO", rodar("conferir.py", "--saida", self.saida, "a")[1])
        finally:
            aberto.kill()
            aberto.wait()

        os.remove(self.em("cache", "a.bin"))
        self.assertEqual(rodar("conferir.py", "--saida", self.saida, "--depois", "a")[0], 1, "ainda há arquivos")
        shutil.rmtree(self.em("cache"), ignore_errors=True)
        codigo, texto = rodar("conferir.py", "--saida", self.saida, "--depois", "a")
        self.assertIn("EXCEÇÃO SUMIU", texto)

    def test_analise_de_outra_maquina(self):
        gravar(self.em("a.bin"), 12)
        rodar("varrer.py", "medir", "--raiz", self.casa, "--saida", self.saida)
        self.montar(self.item(caminhos=[self.em("a.bin")]))
        c = os.path.join(self.saida, "calculado.json")
        with open(c, encoding="utf-8") as f:
            d = json.load(f)
        d["identidade"] = "outra"
        with open(c, "w", encoding="utf-8") as f:
            json.dump(d, f)
        codigo, texto = rodar("conferir.py", "--saida", self.saida, "a")
        self.assertEqual(codigo, 1)
        self.assertIn("outro sistema", texto)


if __name__ == "__main__":
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    print(disco.platform.platform(), "| Python", disco.platform.python_version())
    unittest.main(verbosity=2)
