"""Leitura do disco, comum aos scripts da skill. Só lê: nada aqui grava, move ou apaga.

Mede o espaço realmente ocupado (alocado), não o tamanho aparente:
- arquivo que está só na nuvem, comprimido ou esparso conta o que ocupa de fato;
- hardlink conta uma vez; atalho de pasta (link, junction, bind mount) não é seguido;
- a varredura não sai do volume, exceto para outro que divida o mesmo espaço (APFS, btrfs, ZFS).
"""
import ctypes
import fnmatch
import functools
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import threading
import unicodedata

WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
# Finder mostra GB decimal; o Explorer e a maioria das ferramentas do Linux, binário.
GB = 10**9 if MAC else 2**30

# Nomes impossíveis em UTF-8 existem nos dois mundos, com representações diferentes no Python.
NOMES_RUINS = "surrogatepass" if WINDOWS else "surrogateescape"

# Abaixo disso a diferença entre tamanho e alocação não muda o resultado, e consultar cada arquivo dobra o tempo.
CONSULTAR_ACIMA_DE = 256 * 1024
# esparso, comprimido, offline, recall on open, recall on data access
ATRIBUTOS_ESPECIAIS = 0x200 | 0x800 | 0x1000 | 0x40000 | 0x400000
LINK_DE_NOME = 0x20000000  # bit "name surrogate": junction ou link, diferente das pastas do OneDrive

if WINDOWS:
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _tamanho_real = _k32.GetCompressedFileSizeW
    _tamanho_real.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
    _tamanho_real.restype = ctypes.c_ulong
elif MAC:
    try:  # sem isto, listar uma pasta que está só no iCloud baixa a lista dela (Apple TN3150)
        ctypes.CDLL(None).setiopolicy_np(3, 0, 1)
    except (OSError, AttributeError):
        pass


def bloco(raiz):
    """Tamanho do cluster do volume no Windows."""
    v = [ctypes.c_ulong() for _ in range(4)]
    ok = _k32.GetDiskFreeSpaceW(ctypes.c_wchar_p(os.path.splitdrive(raiz)[0] + "\\"), *map(ctypes.byref, v))
    return v[0].value * v[1].value if ok else 4096


def rodar(comando, prazo=30, falha=""):
    """Saída de um comando de consulta do sistema, ou `falha` se ele faltar, demorar ou der erro."""
    try:
        r = subprocess.run(comando, capture_output=True, timeout=prazo, stdin=subprocess.DEVNULL)
        return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else falha
    except (OSError, subprocess.SubprocessError):
        return falha


def powershell(texto, prazo=60):
    preparo = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ErrorActionPreference='SilentlyContinue';"
    return rodar(["powershell", "-NoProfile", "-NonInteractive", "-Command", preparo + texto + ";exit 0"], prazo)


def longo(caminho):
    """Prefixo que libera caminhos com mais de 260 caracteres no Windows."""
    if not WINDOWS or caminho.startswith("\\\\"):
        return caminho
    return "\\\\?\\" + os.path.abspath(caminho)


def curto(caminho):
    return caminho[4:] if caminho.startswith("\\\\?\\") else caminho


def chave(caminho):
    """Forma única de um caminho, para comparar e procurar."""
    limpo = os.path.normcase(os.path.abspath(os.path.expanduser(curto(caminho))))
    if MAC:  # o disco do Mac trata "É" composto e decomposto, maiúscula e minúscula, como o mesmo nome
        limpo = unicodedata.normalize("NFC", limpo).casefold()
    return limpo if limpo == os.path.dirname(limpo) else limpo.rstrip("\\/")


def dentro(filho, pai):
    """Recebe chaves. Verdadeiro se filho está dentro de pai, sem ser ele mesmo."""
    return filho != pai and filho.startswith(pai if pai.endswith(os.sep) else pai + os.sep)


def alocado(caminho, st, cluster=4096):
    if not WINDOWS:
        return st.st_blocks * 512
    especial = st.st_file_attributes & ATRIBUTOS_ESPECIAIS
    if st.st_size < CONSULTAR_ACIMA_DE and not especial:
        return 0 if st.st_size < 700 else -(-st.st_size // cluster) * cluster  # minúsculos moram na MFT
    alto = ctypes.c_ulong(0)
    baixo = _tamanho_real(caminho, ctypes.byref(alto))
    if baixo == 0xFFFFFFFF and ctypes.get_last_error():
        return 0 if especial else st.st_size
    return (alto.value << 32) + baixo


def eh_link(st):
    if stat.S_ISLNK(st.st_mode):
        return True
    return WINDOWS and bool(getattr(st, "st_reparse_tag", 0) & LINK_DE_NOME)


def montagens():
    """Linux: {ponto: (origem, tipo)}. Vazio nos outros sistemas."""
    tabela = {}
    try:
        with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
            for linha in f:
                origem, ponto, tipo = linha.split()[:3]
                tabela[re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), ponto)] = (origem, tipo)
    except OSError:
        pass
    return tabela


def _reserva(origem, tipo):
    """O que identifica um espaço em disco: o conjunto, no ZFS; o dispositivo, no resto."""
    return origem.split("/")[0] if tipo == "zfs" else origem


def _montagens_a_pular(raiz):
    """Pontos onde começa outro disco, ou onde o mesmo conteúdo aparece de novo."""
    if WINDOWS:
        return set()
    if MAC:
        # /Users e /Applications já chegam ao volume Data; Update pode ter uma cópia do sistema.
        return {"/System/Volumes/Data", "/System/Volumes/Update", "/dev"}
    tabela = montagens()
    base = max((p for p in tabela if raiz == p or raiz.startswith(p.rstrip("/") + "/")), key=len, default="/")
    minha = _reserva(*tabela.get(base, ("", "")))
    return {p for p, dados in tabela.items() if p != base and _reserva(*dados) != minha}


class Varredura:
    """Percorre uma raiz em paralelo e guarda o total por pasta e os arquivos grandes."""

    def __init__(self, raiz, arquivo_min=10 * 2**20, threads=8):
        self.raiz = longo(raiz)
        self.arquivo_min = arquivo_min
        self.pastas = {}  # caminho -> [ocupado, arquivos, modificado, pasta mãe]
        self.arquivos = []  # (caminho, ocupado, aparente, modificado)
        self.sem_acesso = []
        self.desvios = []  # junctions do Windows: um apagador descuidado segue e leva a pasta de destino
        self._pilha = [(self.raiz, None)]
        self._pendentes = 1
        self._cond = threading.Condition()
        self._vistos = set()
        self._pular = _montagens_a_pular(raiz)
        self._volume = os.stat(self.raiz).st_dev
        self._pool = self._espaco(self.raiz) if MAC else None
        self._cluster = bloco(raiz) if WINDOWS else 0
        os.scandir(self.raiz).close()  # raiz ilegível é erro de quem chamou, não uma pasta negada
        trabalhadores = [threading.Thread(target=self._trabalhar, daemon=True) for _ in range(threads)]
        for t in trabalhadores:
            t.start()
        for t in trabalhadores:
            t.join()
        self._somar()

    @staticmethod
    def _espaco(caminho):
        v = os.statvfs(caminho)
        return v.f_blocks * v.f_frsize, v.f_bfree * v.f_frsize

    def _mesmo_espaco(self, caminho, st):
        if WINDOWS or st.st_dev == self._volume:
            return True
        if not MAC:
            # Outro disco já ficou de fora pela tabela de montagens; sobra subvolume btrfs ou ZFS.
            # Snapshot repete os mesmos blocos do original: somá-lo inventaria espaço.
            return not re.search(r"/(\.snapshots|timeshift-btrfs|\.zfs)(/|$)", caminho)
        try:
            total, livre = self._espaco(caminho)
        except OSError:
            return False
        # O livre oscila durante a varredura; o total identifica o conjunto.
        return total == self._pool[0] and abs(livre - self._pool[1]) < total * 0.02

    def _primeira_vez(self, st):
        ident = (st.st_dev, st.st_ino)
        with self._cond:
            if ident in self._vistos:
                return False
            self._vistos.add(ident)
            return True

    def _trabalhar(self):
        while True:
            with self._cond:
                while not self._pilha and self._pendentes:
                    self._cond.wait()
                if not self._pendentes:
                    return
                pasta, mae = self._pilha.pop()
            novas = []
            try:
                novas = self._ler(pasta, mae)
            except Exception:  # qualquer erro que escapasse mataria a thread e deixaria as outras esperando para sempre
                self.sem_acesso.append(curto(pasta))
                self.pastas.setdefault(pasta, [0, 0, 0, mae])
            with self._cond:
                self._pilha.extend(novas)
                self._pendentes += len(novas) - 1
                self._cond.notify_all()

    def _ler(self, pasta, mae):
        ocupado = quantos = recente = 0
        novas = []
        with os.scandir(pasta) as entradas:
            while True:
                try:
                    e = next(entradas, None)
                except OSError:  # a listagem falhou no meio: vale o que já foi lido
                    self.sem_acesso.append(curto(pasta))
                    break
                if e is None:
                    break
                if e.path in self._pular:  # antes do stat, que travaria numa rede fora do ar
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                    if eh_link(st):
                        if WINDOWS and st.st_file_attributes & 0x10:
                            self.desvios.append(curto(e.path))
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if self._mesmo_espaco(e.path, st) and (WINDOWS or self._primeira_vez(st)):
                            novas.append((e.path, pasta))
                        continue
                    tam = self._sem_repetir(e.path, st, alocado(e.path, st, self._cluster))
                except (OSError, ValueError):
                    continue
                ocupado += tam
                quantos += 1
                recente = max(recente, st.st_mtime)
                if tam >= self.arquivo_min:
                    self.arquivos.append((curto(e.path), tam, st.st_size, st.st_mtime))
        self.pastas[pasta] = [ocupado, quantos, recente, mae]
        return novas

    def _sem_repetir(self, caminho, st, tam):
        """Zero se o arquivo é outro nome (hardlink) de um que já foi contado."""
        if WINDOWS:
            # A listagem do Windows não traz hardlinks; vale abrir só os que pesam.
            if tam < CONSULTAR_ACIMA_DE:
                return tam
            try:
                st = os.stat(caminho, follow_symlinks=False)
            except OSError:
                return tam  # travado pelo sistema, como a memória virtual: existe e ocupa
        return tam if st.st_nlink < 2 or self._primeira_vez(st) else 0

    def _somar(self):
        for caminho in sorted(self.pastas, key=lambda c: c.count(os.sep), reverse=True):
            ocupado, quantos, recente, mae = self.pastas[caminho]
            if mae in self.pastas and mae != caminho:
                m = self.pastas[mae]
                m[0] += ocupado
                m[1] += quantos
                m[2] = max(m[2], recente)

    @property
    def total(self):
        return self.pastas[self.raiz][0]


def medir(caminho):
    """(existe, ocupado, arquivos, modificado) de uma pasta ou de um arquivo, agora."""
    alvo = longo(caminho)
    try:
        st = os.stat(alvo, follow_symlinks=False)
    except OSError:
        return False, 0, 0, 0
    if not stat.S_ISDIR(st.st_mode) or eh_link(st):
        return True, 0 if eh_link(st) else alocado(alvo, st), 1, st.st_mtime
    try:
        v = Varredura(caminho)
    except OSError:  # existe, mas o sistema não deixa ver
        return True, 0, 0, st.st_mtime
    ocupado, quantos, recente, _ = v.pastas[v.raiz]
    return True, ocupado, quantos, recente


def discos_internos():
    if WINDOWS:
        letras = _k32.GetLogicalDrives()
        raizes = [f"{chr(65 + i)}:\\" for i in range(26) if letras >> i & 1]
        return [r for r in raizes if _k32.GetDriveTypeW(ctypes.c_wchar_p(r)) == 3 and not _virtual(r)]  # 3 = disco fixo
    if MAC:
        return ["/"]
    raizes = {}
    for ponto, (origem, tipo) in sorted(montagens().items(), key=lambda x: len(x[0])):
        fora = ponto.startswith(("/boot", "/snap", "/media", "/run", "/mnt/wslg")) or origem.startswith("/dev/loop")
        if (origem.startswith("/dev/") or tipo == "zfs" or ponto == "/") and not fora and os.path.isdir(ponto):
            raizes.setdefault(_reserva(origem, tipo), ponto)
    return list(raizes.values()) or ["/"]


def _virtual(raiz):
    """Letra que não é espaço próprio: criada com subst, ou o disco do Google Drive."""
    texto = ctypes.create_unicode_buffer(1024)
    if _k32.QueryDosDeviceW(ctypes.c_wchar_p(raiz[:2]), texto, 1024) and texto.value.startswith("\\??\\"):
        return True
    return bool(_k32.GetVolumeInformationW(ctypes.c_wchar_p(raiz), texto, 1024, None, None, None, None, 0)) and texto.value == "Google Drive"


def espaco(raiz):
    """(total, livre, usado) em bytes. Livre é o que o usuário pode usar.

    No Linux, total - livre não é o usado: o sistema reserva uma parte (5% no ext4) para o administrador.
    """
    u = shutil.disk_usage(raiz)
    return u.total, u.free, (u.total - u.free if WINDOWS or MAC else u.used)


def saude(raiz):
    """Problema que o próprio sistema já registrou no disco, ou vazio. Não faz teste nenhum."""
    if WINDOWS:
        letra = os.path.splitdrive(raiz)[0][:1]
        d = powershell(f"$v=Get-Volume -DriveLetter {letra};\"$($v.HealthStatus)|$($v.OperationalStatus)\"")
        estado, _, detalhe = d.partition("|")
        return "" if estado in ("", "Healthy") else f"o Windows marcou o volume {letra}: como {estado} ({detalhe})"
    if MAC:
        m = re.search(r"SMART Status:\s*(.+)", rodar(["diskutil", "info", "disk0"]))
        return f"o disco informa SMART {m[1]}" if m and m[1].strip() not in ("Verified", "Not Supported") else ""
    base = max((p for p in montagens() if raiz == p or raiz.startswith(p.rstrip("/") + "/")), key=len, default="/")
    nome = os.path.basename(os.path.realpath(montagens().get(base, ("", ""))[0]))
    try:
        with open(f"/sys/fs/ext4/{nome}/errors_count", encoding="ascii") as f:
            erros = int(f.read())
    except (OSError, ValueError):
        return ""
    return f"o Linux registrou {erros} erros no sistema de arquivos de {base}" if erros else ""


def maquina():
    return (rodar(["scutil", "--get", "ComputerName"]) if MAC else "") or platform.node() or "este computador"


def identidade():
    """Marca estável do sistema. O nome não serve: no Mac muda com a rede, e o WSL repete o do Windows."""
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
                bruto = winreg.QueryValueEx(k, "MachineGuid")[0]
        except OSError:
            bruto = ""
    elif MAC:
        m = re.search(r'IOPlatformUUID" = "([^"]+)', rodar(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"]))
        bruto = m[1] if m else ""
    else:
        try:
            with open("/etc/machine-id", encoding="ascii") as f:
                bruto = f.read().strip()
        except OSError:
            bruto = ""
    return hashlib.sha256(f"{sys.platform}:{bruto or platform.node()}".encode()).hexdigest()[:12]


# --- Proteção: o que nenhuma limpeza pode ter como alvo ---

_SISTEMA = ["C:/Windows"] if WINDOWS else ["/System", "/usr", "/bin", "/sbin", "/etc", "/boot", "/lib", "/lib64", "/private/etc", "/dev", "/proc", "/sys"]
_SISTEMA_LIBERADO = ["C:/Windows/Temp", "C:/Windows/SoftwareDistribution/Download", "C:/Windows/Logs", "C:/Windows/Minidump",
                     "C:/Windows/MEMORY.DMP", "C:/Windows/LiveKernelReports"] if WINDOWS else ["/usr/local", "/usr/share/ollama"]
_PASTAS_MESTRAS = ["C:/Program Files", "C:/Program Files (x86)", "C:/ProgramData", "/Applications", "/Library", "/opt", "/var", "/var/lib",
                   "/usr/local", "/private/var", "/srv", "~/AppData", "~/AppData/Local", "~/AppData/Roaming", "~/AppData/LocalLow",
                   "~/Library", "~/Library/Application Support", "~/Library/Containers", "~/Library/Mobile Documents",
                   "~/Library/CloudStorage", "~/.config", "~/.local", "~/.local/share", "~/.claude", "~/.codex",
                   "~/Documents", "~/Desktop", "~/Pictures", "~/Downloads", "~/Videos", "~/Movies", "~/Music"]
_SEGREDOS = ["~/.ssh", "~/.gnupg", "~/.aws", "~/.kube", "~/Library/Keychains", "~/.local/share/keyrings", "~/AppData/Roaming/Microsoft/Protect",
             "~/AppData/Roaming/Microsoft/Credentials", "~/AppData/Local/Microsoft/Credentials", "~/AppData/Local/Microsoft/Vault"]
_PERFIS = ["C:/Users"] if WINDOWS else ["/Users"] if MAC else ["/home"]


OUTRO_USUARIO = "é a pasta de outro usuário"


def _chaves(caminhos):
    unidade = os.environ.get("SystemDrive") or "C:"
    return [chave(unidade + c[2:] if c.startswith("C:") else c) for c in caminhos]


@functools.lru_cache(maxsize=None)
def _pessoais():
    """Documentos, Fotos, Downloads etc. onde estão de verdade: mudam de nome com o idioma e de lugar com o OneDrive."""
    achadas = []
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                for nome in ("Desktop", "Personal", "My Pictures", "My Video", "My Music", "{374DE290-123F-4565-9164-39C4925E467B}"):
                    try:
                        achadas.append(os.path.expandvars(winreg.QueryValueEx(k, nome)[0]))
                    except OSError:
                        pass
        except OSError:
            pass
    elif not MAC:
        try:
            with open(os.path.expanduser("~/.config/user-dirs.dirs"), encoding="utf-8") as f:
                achadas = [c.replace("$HOME", "~", 1) for c in re.findall(r'^XDG_\w+_DIR="([^"]+)"', f.read(), re.M)]
        except OSError:
            pass
    return frozenset(map(chave, achadas))


def sincronizada(caminho):
    """Verdadeiro para a pasta principal de um serviço de nuvem."""
    k, casa = chave(caminho), chave("~")
    mae, nome = os.path.dirname(k), os.path.basename(k).lower()
    if mae == casa:
        return nome in ("onedrive", "dropbox", "iclouddrive", "google drive", "googledrive") or nome.startswith("onedrive - ")
    return mae == chave("~/Library/CloudStorage") or k == chave("~/Library/Mobile Documents")


def protegido(caminho):
    """Motivo pelo qual o caminho não pode ser apagado inteiro, ou vazio."""
    k, casa = chave(caminho), chave("~")
    if os.path.dirname(k) == k:
        return "é a raiz do disco"
    if k == casa or dentro(casa, k):
        return "contém a pasta de usuário inteira"
    for p in _chaves(_PERFIS):
        if k == p or os.path.dirname(k) == p:
            return OUTRO_USUARIO
    for s in _chaves(_SEGREDOS):
        if k == s or dentro(k, s):
            return "guarda senhas ou chaves de acesso"
    if k in _chaves(_PASTAS_MESTRAS) or k in _pessoais() or sincronizada(caminho):
        return "é uma pasta-mãe: aponte o que sai de dentro dela"
    if any(dentro(s, k) and os.path.exists(s) for s in _chaves(_SEGREDOS)):
        return "contém senhas ou chaves de acesso: aponte o que sai de dentro dela"
    sistema, liberado = _chaves(_SISTEMA), _chaves(_SISTEMA_LIBERADO)
    if any(k == s or dentro(k, s) for s in sistema) and not any(k == s or dentro(k, s) for s in liberado):
        return "é parte do sistema"
    return ""


def recusa(caminho, decisao):
    """Motivo para o caminho não poder ter esta decisão, ou vazio."""
    motivo = protegido(caminho)
    if decisao == "manter" or not motivo:
        return ""
    # Reduzir uma pasta de nuvem é tirar só a cópia local, pelo próprio serviço. Remover outra conta é escolha da pessoa.
    if (decisao == "reduzir" and sincronizada(caminho)) or (decisao == "decidir" and motivo == OUTRO_USUARIO):
        return ""
    return motivo


# --- Catálogo: pista para investigar, não prova ---

NAO_VOLTA = {"nao", "parte", "manter"}


@functools.lru_cache(maxsize=None)
def _regras():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "conhecidos.json"), encoding="utf-8") as f:
        return [(r[0].split("/"), tuple(r[1:])) for r in json.load(f)["regras"]]


def conhecido(caminho):
    """(nome, volta, dica) do catálogo assets/conhecidos.json para este caminho exato, ou None."""
    partes = curto(caminho).replace("\\", "/").lower().rstrip("/").split("/")
    for regra, dados in _regras():
        if regra[0] == "":
            if len(partes) == len(regra) and partes[1:] == regra[1:]:
                return dados
            continue
        fim = partes[-len(regra):]
        if len(fim) == len(regra) and all(map(fnmatch.fnmatchcase, fim, regra)):
            return dados
    return None


def regra_vigente(caminho):
    """Regra do próprio caminho ou, se não houver, a da pasta mais próxima acima dele."""
    c = os.path.abspath(os.path.expanduser(curto(caminho)))
    while True:
        achada = conhecido(c)
        if achada or os.path.dirname(c) == c:
            return achada
        c = os.path.dirname(c)


def insubstituiveis(caminho, candidatos, exceto=()):
    """Dos candidatos dentro do caminho, os que o catálogo diz que não voltam e nenhuma exceção cobre."""
    k, fora, achados = chave(caminho), [chave(e) for e in exceto], []
    for c in candidatos:
        regra = conhecido(c)
        if regra and regra[1] in NAO_VOLTA:
            kc = chave(c)
            if dentro(kc, k) and not any(kc == e or dentro(kc, e) for e in fora):
                achados.append((curto(c), regra[0]))
    return achados


def programas_abertos():
    """Linhas "nome<tab>comando" dos processos, para achar quem usa uma pasta agora."""
    if WINDOWS:
        return powershell('Get-CimInstance Win32_Process|%{"$($_.Name)`t$($_.ExecutablePath) $($_.CommandLine)"}').splitlines()
    return [f"{os.path.basename(l.split()[0])}\t{l}" for l in rodar(["ps", "-Aww", "-o", "args="]).splitlines() if l.strip()]
