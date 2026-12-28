# Linux

**É WSL?** (`uname -r` contém `microsoft`) O Linux mora num arquivo dentro do Windows. Se a pessoa quer espaço no computador, rode a skill pelo Windows: apagar aqui não devolve nada até compactar o disco virtual.

**Disco com problema:** cópia de segurança, depois `fsck` com o disco desmontado (pelo pendrive de instalação, se for o disco do sistema).

**Medição**
- Sem root, `/var/lib` e `/root` ficam em `sem-acesso.txt`. A reserva de até 5% do ext4 já é descontada pelo medidor.
- btrfs e ZFS: snapshots e reflinks compartilham blocos, então apagar pode não liberar nada. Use `btrfs filesystem usage /`, `btrfs filesystem du -s CAMINHO`, `zfs list -o space`; snapshots com `snapper list` ou `timeshift --list`.
- Arquivo apagado e ainda aberto ocupa espaço sem aparecer: `lsof +L1`. Reiniciar o programa libera.

**Onde o espaço se esconde**
- Pacotes: `/var/cache/apt`, `/var/cache/pacman/pkg`, revisões antigas do snap (`snap list --all`), Flatpak sem uso (`flatpak uninstall --unused` pergunta antes).
- Registros: `journalctl --disk-usage`, `/var/log`, `/var/lib/systemd/coredump`.
- Docker e Podman: `docker system df -v`, por item. Volume é `decidir`, sempre: descubra o contêiner e o projeto com `docker ps -a --filter volume=NOME`.
- Usuário: `~/.cache`, `~/.local/share/Trash`, `~/.local/share/Steam`, `~/.var/app`, `~/.cargo`, `~/.rustup`, `~/go/pkg`.
- Kernels antigos em `/boot` e `/usr/lib/modules`: na página ficam em `manter`. Na mensagem, ofereça o comando do gerenciador de pacotes (`sudo apt autoremove --purge`, `sudo dnf remove --oldinstallonly`), que a pessoa roda.

**Data real de uso:** `uso.py` lê a Steam. `atime` só vale se o disco não estiver com `noatime` (`findmnt -no OPTIONS CAMINHO`); com `relatime`, a precisão é de um dia. Prefira o registro do programa.

**Remover:** pacotes pelo gerenciador, que mostra o que sai junto. Lixeira: `gio trash CAMINHO`. Em servidor sem lixeira, diga na tabela que some de vez.

**Caminhos mudam de lugar.** Antes de dizer que algo não existe, veja as variáveis `HF_HOME`, `OLLAMA_MODELS`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `PLAYWRIGHT_BROWSERS_PATH`, `CARGO_HOME`, `GRADLE_USER_HOME`.

**Pasta de outro usuário** só entra como `decidir`, e sai removendo a conta (`sudo userdel -r NOME`, que a pessoa roda), nunca apagando a pasta.
