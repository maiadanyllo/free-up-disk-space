# Windows

**Disco com problema** (`Full Repair Needed`, `Scan Needed`): o Windows achou erro na organização dos arquivos. Depois da cópia de segurança, a pessoa abre o Terminal como administrador, roda `chkdsk C: /f`, aceita agendar e reinicia. Pode levar de minutos a mais de uma hora, e o computador não deve ser desligado no meio. O reparo pode devolver espaço que nenhuma pasta explicava. Reapareceu depois? Suspeite do disco, da memória RAM ou de desligamentos forçados.

**Aumentou a diferença entre usado e medido?** Pontos de restauração, áreas de administrador ou o problema acima. Diga qual delas confirmou.

**Onde o espaço se esconde**
- Na raiz do disco: `pagefile.sys` (memória virtual, `manter`), `hiberfil.sys` (hibernação; `powercfg /h off` remove, junto com a inicialização rápida: `decidir`), `$Recycle.Bin`, `Windows.old`.
- Pontos de restauração e `System Volume Information`: `vssadmin list shadowstorage`, só como administrador.
- `C:\Windows\WinSxS` e `C:\Windows\Installer` parecem lixo e não são: `manter`.
- Discos virtuais: `ext4.vhdx` e `docker_data.vhdx` em `%LOCALAPPDATA%`; `.vdi`, `.vmdk`, `.vhdx` em qualquer lugar.
- Aplicativos da loja: `%LOCALAPPDATA%\Packages`. Instalações do Claude: `%APPDATA%\Claude` ou, pela loja, `%LOCALAPPDATA%\Packages\Claude_*` e `%LOCALAPPDATA%\Claude-Data`. Backups de iPhone: `%APPDATA%\Apple Computer\MobileSync` ou `%USERPROFILE%\Apple\MobileSync`.
- Caches comuns: Spotify, Discord, Notion, navegadores, G HUB, NVIDIA e AMD (sombreadores), npm, pip, uv, `.cache\huggingface`.

**Data real de uso**
- `uso.py` já lê Steam, Epic, o registro de instalados e o `UserAssist`. Quando ele mostra `-`, use a data dos arquivos de estado do programa.
- "A PASTA NÃO EXISTE MAIS": o programa já saiu e só ficou o registro. Não libera espaço; a pessoa pode remover em Aplicativos instalados.
- OneDrive sincronizando? Processo aberto e data dos registros em `%LOCALAPPDATA%\Microsoft\OneDrive\logs`.

**Remover**
- Desinstaladores: `UninstallString` nas chaves `Uninstall` de HKLM, HKCU e WOW6432Node. Steam: `steam://uninstall/<appid>`, e a pessoa confirma na janela.
- Lixeira pelo PowerShell: `[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory(caminho,'OnlyErrorDialogs','SendToRecycleBin')`, ou `DeleteFile(...)` com os mesmos argumentos para um arquivo solto, depois de `Add-Type -AssemblyName Microsoft.VisualBasic`. Item maior que a lixeira some de vez: avise antes.
- Pasta com nomes longos demais: `cmd /c rd /s /q "\\?\C:\..."`.
- WSL: apague dentro do Linux, rode `wsl --shutdown` e compacte com `diskpart` (`compact vdisk`), como administrador.
- Arquivos do Windows: Limpeza de Disco ou Configurações, Armazenamento.

**Caminhos mudam de lugar.** Antes de dizer que algo não existe, veja as variáveis `HF_HOME`, `OLLAMA_MODELS`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `PLAYWRIGHT_BROWSERS_PATH`, `CARGO_HOME`, `GRADLE_USER_HOME`.

**Pasta de outro usuário** só entra como `decidir`, e sai removendo a conta (Configurações, Contas, Outros usuários), nunca apagando a pasta.
