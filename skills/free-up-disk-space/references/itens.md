# Formato do itens.json

```json
{
 "meta_gb": 300,
 "avisos": [{"titulo": "O projeto Loja só existe neste PC", "texto": "Copie a pasta Projetos/loja para um pendrive antes de limpar."}],
 "porques": [{"titulo": "O OBS grava 13 GB por hora", "texto": "Em Configurações, Saída, Gravação, troque CBR por CQP."}],
 "itens": [
  {"id": "spotify", "nome": "Cache do Spotify", "curto": "Spotify", "tipo": "Caches e temporários", "decisao": "apagar",
   "resumo": "Músicas que você já ouviu, guardadas para tocar mais rápido.",
   "uso": "Aberto em 30/11",
   "sai": "A pasta Data do Spotify.", "fica": "Login e playlists.",
   "perde": "Músicas baixadas para ouvir offline.", "volta": "Sozinho, conforme você ouve.",
   "prova": "A pasta só tem arquivos .file do cache, e nenhum projeto cita o caminho.",
   "caminhos": ["C:/Users/ana/AppData/Local/Spotify/Data"]},
  {"id": "jogo-x", "nome": "Jogo X", "tipo": "Jogos", "decisao": "decidir", "voto": "apagar",
   "resumo": "O maior jogo do disco.", "uso": "Jogado em 08/12, 41 h no total",
   "recomendacao": "Eu apagaria", "duvida": "Você ainda pretende jogar?",
   "sai": "O jogo.", "fica": "Seu progresso, salvo na nuvem da loja.",
   "perde": "Precisa baixar 140 GB de novo.", "volta": "Pela Steam, de graça.",
   "caminhos": ["C:/Program Files (x86)/Steam/steamapps/common/JogoX"]},
  {"id": "programas", "nome": "Windows e programas instalados", "curto": "Windows", "tipo": "Sistema", "decisao": "manter",
   "resumo": "Apagar à mão quebra atualizações e desinstalações.",
   "caminhos": ["C:/Windows", "C:/Program Files", "C:/Program Files (x86)", "C:/ProgramData"]}
 ]
}
```

- **Tamanho não se escreve.** `montar.py` calcula pela medição. Só `reduzir` leva `ganho_gb`, estimado por uma amostra.
- **Caminhos podem ficar um dentro do outro.** O espaço vai para o mais específico: no exemplo, Jogo X sai da conta dos programas. Por isso, cubra primeiro as pastas grandes com itens `manter` e recorte os outros de dentro delas. A soma fecha sozinha.
- **Um item, um disco.** Use `/` nos caminhos, também no Windows. Conjunto de arquivos soltos: liste cada arquivo.
- **Obrigatórios:** `id`, `nome`, `tipo`, `decisao`, `resumo`, `caminhos`; mais, por decisão:
  - `apagar`: `sai`, `perde`, `volta`, `prova`
  - `reduzir`: os de `apagar` e `ganho_gb`
  - `decidir`: `sai`, `perde`, `volta`, `duvida`, `recomendacao`
- **`voto`** (`apagar` ou `manter`) diz ao botão "Chegar à meta" o que você recomenda em `decidir`. Com `manter`, o item nunca é marcado sozinho.
- **`tipo`:** Jogos · Vídeos e gravações · Fotos e documentos · Programas · Projetos · Ferramentas de IA · Caches e temporários · Instaladores e downloads · Máquinas virtuais · Sistema.
- **`meta_gb`:** espaço livre desejado no primeiro disco. Sem pedido do usuário, omita, e a página sugere 20%.
- **`avisos`:** no máximo dois, só para risco de perda; o de disco com problema entra sozinho. **`porques`:** o que cresce sozinho e o ajuste que resolve.
- **Mantenha os `id`** da análise anterior para o mesmo item.

Escreva para quem não programa: `nome` com até 5 palavras, frases curtas, caminho técnico só em `caminhos`. `curto` é o rótulo dos blocos pequenos do mapa.
