# macOS

**Antes de medir, avise:** o Mac pode abrir várias janelas pedindo acesso a Mesa, Documentos, Downloads, iCloud e dados de outros apps. Negar é seguro; a pasta só fica sem medir.

**Disco com problema** (SMART diferente de `Verified`): cópia de segurança já, e troca do disco. Erro na organização dos arquivos: Utilitário de Disco, Primeiros Socorros.

**Medição**
- Sem Acesso Total ao Disco para o terminal, Mail, Mensagens, Fotos e backups aparecem em `sem-acesso.txt`. Explique o ganho e deixe a pessoa decidir se libera em Ajustes, Privacidade e Segurança.
- Os volumes APFS dividem o mesmo espaço, e clones (cópias feitas no Finder) compartilham blocos: a soma pode passar do usado, e apagar um clone pode não liberar nada. Meça o livre depois de cada um.
- A diferença costuma ser snapshot do Time Machine: `tmutil listlocalsnapshots /`. O sistema apaga sozinho quando precisa; o Finder mostra esse espaço como disponível.

**Onde o espaço se esconde**
- `~/Library/Caches`, `~/Library/Developer` (Xcode: `DerivedData` volta sozinho; `Archives` pode ser a única cópia de um app publicado), `~/Library/Containers` e `Group Containers`.
- Backups de iPhone: `~/Library/Application Support/MobileSync/Backup`, `decidir`.
- Docker e máquinas: `~/Library/Containers/com.docker.docker`, `~/.orbstack`, `.utm`, `.vmwarevm`, `.pvm`. O arquivo do Docker é esparso: vale o ocupado, não o aparente.
- Homebrew: `brew cleanup -n` mostra o que sairia. `/System/Volumes/VM` é memória virtual, `manter`. Simuladores do Xcode: `xcrun simctl delete unavailable`.
- Fototeca (`.photoslibrary`) é um pacote único: nunca apague pedaços de dentro.

**Data real de uso:** `uso.py` já lê a dos apps. Para outros arquivos, `mdls -name kMDItemLastUsedDate -raw CAMINHO`. Vazio significa desconhecido, não "nunca usado".

**iCloud:** arquivo só na nuvem ocupa zero. Apagar em `~/Library/Mobile Documents`, ou em Mesa e Documentos sincronizados, apaga em todos os aparelhos. Use "Remover download" no Finder.

**Remover:** app pelo desinstalador próprio ou para o Lixo; restos em `~/Library` só com o nome exato do app. Lixo pelo terminal: `osascript -e 'tell application "Finder" to delete POSIX file "CAMINHO"'`.

**Caminhos mudam de lugar.** Antes de dizer que algo não existe, veja as variáveis `HF_HOME`, `OLLAMA_MODELS`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `PLAYWRIGHT_BROWSERS_PATH`, `CARGO_HOME`, `GRADLE_USER_HOME`.

**Pasta de outro usuário** só entra como `decidir`, e sai removendo a conta (Ajustes, Usuários e Grupos), nunca apagando a pasta.
