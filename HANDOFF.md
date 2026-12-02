# easel — passagem de bastão

Estado em 1º de dezembro de 2026. Este arquivo resume o projeto, o que foi feito, o que
falta e o que é preciso para continuar em outra máquina ou em outra sessão.

## 1. O que é

O **easel** transforma uma conversa num pedido de imagem: você descreve a cena em
linguagem comum, o agente do chat imagina a cena e escreve o prompt, e o easel entrega
o que o agente não consegue sozinho.

É um plugin do Claude Code com duas partes:

- um **servidor MCP** em Python (stdio), com sete ferramentas;
- duas **skills**: `generate-image` (do pedido à imagem) e `setup-environment`
  (preparar e desligar o ComfyUI, local ou num pod do Runpod).

Nasceu do `anima-orchestrator`, um pipeline multiagente com FastAPI, SvelteKit e LLMs
locais, que ficou rígido. Esse repositório antigo **não foi alterado** e continua sendo
a fonte das regras de pose e de roupa.

### Decisões de desenho já tomadas

- Python. Um único servidor MCP, que não depende de nenhum outro servidor MCP.
- Desenho enxuto: uma regra mora no texto do guia; só vira código se o agente errar
  nela na prática. Não há montador de prompt em código.
- Poucas ferramentas, porque cada uma ocupa contexto do agente.
- Outro modelo de imagem é outra pasta em `models/`; outro conjunto de tags é outra
  pasta em `vocabularies/`. Nenhuma ferramenta tem nome de modelo.
- Inpainting, ControlNet e upscale ficam para plugins de terceiros.

## 2. Onde está cada coisa

| Repositório | Caminho nesta máquina | Remoto | Estado |
|---|---|---|---|
| **easel** | `E:\dev\easel` | github.com/tcpassos/easel (privado) | `main`, enviado em 1º de dezembro de 2026 |
| anima-orchestrator | `E:\dev\anima-orchestrator` | github.com/tcpassos/anima-orchestrator | intocado, limpo |
| comfyforge | `E:\dev\comfyforge` | github.com/tcpassos/comfyforge | v1.3.0 publicada no GitHub e no npm |
| comfyui-docker | `C:\dev\comfyui-docker` | github.com/tcpassos/comfyui-docker | branch `easel-stack` (local, sem push): `.gitattributes` com LF e a imagem nova `easel-stack/` (ver seção 6) |

### Estrutura do easel

```
.claude-plugin/plugin.json, marketplace.json   manifesto do plugin (versão 0.1.6)
.mcp.json                                      registra o servidor para o plugin
skills/generate-image/SKILL.md                 ciclo: pedido, ficha da cena, prompt, render, correção
skills/setup-environment/                      SKILL.md, local.md, troubleshooting.md
models/anima/                                  model.yaml, guide.md, generate.json, comfyforge.json
vocabularies/danbooru/                         tags.json, taxonomy.json, characters.json, info.json
src/easel/                                     server.py, settings.py, modelpkg.py, vocab.py, connection.py
src/easel/render/                              slots.py, client.py, generate.py
scripts/                                       build_taxonomy.py, build_characters.py
tests/                                         110 testes
data/                                          ignorado pelo git (imagens, datasets, cópias)
```

### As sete ferramentas

| Ferramenta | Para quê |
|---|---|
| `get_guide` | Ponto de partida: guia do modelo, tamanhos, parâmetros, tipos de tag |
| `check_tags` | Confere tags; para personagem conhecido devolve série, aparência e roupa usual |
| `search_tags` | Acha a tag para uma ideia, com filtro por tipo |
| `render` | Gera a imagem; devolve caminho, seed e prévia |
| `get_generation` | Retoma um render demorado ou reabre uma geração antiga |
| `check_environment` | Pacote carrega? ComfyUI responde? Nós instalados? Aceita `wait_seconds` |
| `connect` | Troca o ComfyUI em uso, sem reiniciar o servidor |

### Variáveis de ambiente

`EASEL_COMFYUI_URL` (padrão `http://127.0.0.1:8188`), `EASEL_COMFYUI_AUTH` (valor do
cabeçalho Authorization; só é enviado por HTTPS ou para a própria máquina),
`EASEL_MODEL` (padrão `anima`), `EASEL_MODELS_DIR`, `EASEL_VOCAB_DIR`, `EASEL_DATA_DIR`,
`EASEL_RENDER_WAIT` (padrão 100 segundos).

## 3. Para continuar em outra máquina

1. **Clonar o easel**: `git clone https://github.com/tcpassos/easel.git` (repositório
   privado).
2. **Levar ou refazer a correção do `comfyui-docker`**, que está sem commit.
3. Na máquina nova: Python 3.12+, `uv`, Node (para `npx comfyforge`) e o Claude Code.
4. Instalar dependências e rodar os testes:
   ```
   uv sync --extra dev
   uv run pytest
   ```
5. Instalar o plugin a partir da pasta:
   ```
   claude plugin marketplace add <caminho do easel>
   claude plugin install easel@easel
   ```
   Depois de mudar arquivos do plugin: subir a versão em `plugin.json`, `pyproject.toml`
   e `src/easel/__init__.py`, e rodar `claude plugin marketplace update easel` e
   `claude plugin update easel@easel`. Sessões abertas precisam ser reiniciadas.
6. Instalar o plugin do Runpod e fazer login pelo `/mcp`:
   ```
   claude plugin marketplace add runpod/runpod-plugins-official
   claude plugin install runpod@runpod
   ```
7. **Não abrir a sessão de teste na pasta do easel.** Lá o servidor MCP carrega duas
   vezes (pelo plugin e pelo `.mcp.json` do projeto).

### O que não viaja com o git

Tudo em `E:\dev\easel\data\`:

- `datasets/danbooru-tags-2024-sfw` (0,5 GB) e `datasets/danbooru-tags-2024-full`
  (1,8 GB): cópias do dataset CC0 `isek-ai/danbooru-tags-2024` do Hugging Face. Dá para
  baixar de novo; só são necessários para regenerar `characters.json`.
- imagens dos testes, cópias de segurança das fichas e registros.

As imagens geradas pelo plugin instalado ficam em
`C:\Users\tcpas\.claude\plugins\data\easel-easel\images\`.

## 4. Recursos externos em aberto

- **Pod do Runpod `gpuhtoqr5e6hcw`** (`easel-anima`, RTX 3070, Community, US$ 0,13/h
  ligado): está **parado**, com os modelos do Anima no volume de 20 GB. Cobra o disco
  parado até ser encerrado. O comando de partida dele traz o contorno do entrypoint.
  **Como voltar a usar esse pod.** O jeito normal é pedir uma imagem (ou "prepara o
  ambiente") numa sessão com os dois plugins instalados: a skill `setup-environment`
  acha o pod parado, mostra o preço, pede o seu sim e faz o resto. À mão, os passos são:

  1. Ligar o pod pelo servidor MCP do Runpod (`pod-action` com `{"action": "start"}` no
     id `gpuhtoqr5e6hcw`) ou pelo console do Runpod. A partir daí ele cobra US$ 0,13/h.
     A aprovação tem de ser dada na própria sessão que vai ligar.
  2. O endereço do ComfyUI é `https://gpuhtoqr5e6hcw-8188.proxy.runpod.net`. Ele só
     responde com o pod ligado, e é público e sem autenticação enquanto estiver.
  3. Apontar o easel para ele: ferramenta `connect` com esse endereço (fica gravado e
     vale na hora), ou a variável `EASEL_COMFYUI_URL` antes de subir o servidor.
  4. Esperar ficar pronto: `check_environment` com `wait_seconds: 90`, repetindo até
     `ready` ser verdadeiro. Como os modelos já estão no volume, costuma levar um ou
     dois minutos.
  5. Ao terminar: parar o pod (`pod-action` com `stop`), conferir que ficou `EXITED`, e
     chamar `connect` sem endereço para o easel voltar ao ComfyUI padrão.

  Se o início for recusado, é porque a GPU daquela máquina foi alugada por outra pessoa
  (aconteceu com o primeiro pod de teste). Nesse caso a saída é criar um pod novo, que
  baixa os modelos de novo em cerca de quatro minutos; a skill cuida disso. O id do pod
  novo será outro, e o endereço muda junto: `https://<id>-8188.proxy.runpod.net`.

  Para criar um pod do zero, os valores usados foram: imagem
  `tcpassos/comfyui-cloud:latest`, CUDA mínimo 13.0, porta `8188/http`, disco de
  contêiner de 20 GB, volume de 20 GB em `/workspace`, variáveis
  `CONFIG_URL=<config publicada>` e `INSTALL_SAGE=false`, e o comando de partida com o
  contorno do entrypoint, que está em `skills/setup-environment/troubleshooting.md`.
- **Configs publicadas no comfyforge.app** (expiram em 30 de dezembro de 2026):
  `https://api.comfyforge.app/c/tWL-OZ.json` e `https://api.comfyforge.app/c/hI4KeM.json`.
  Ambas instalam só os três arquivos do Anima-Turbo.
- **Saldo do Runpod**: pré-pago, havia cerca de US$ 12 no início dos testes.

## 5. O que foi feito, em ordem

1. Plano e três revisões por agentes independentes (arquitetura, contrato de modelo,
   léxico de tags).
2. Servidor MCP com render de ponta a ponta: slots, cliente HTTP do ComfyUI, gerações
   gravadas em JSON com prompt, seed e ficha da cena.
3. Separação do `anima-orchestrator` para o repositório `easel`.
4. Migração para a versão 2 do SDK de MCP (`MCPServer`).
5. Primeiro render real num pod do Runpod. Achados: a imagem `comfyui-cloud` não
   iniciava (entrypoint com CRLF); o formato de prompt herdado do pipeline antigo
   dividia a imagem em dois quadros.
6. Guia do Anima reescrito a partir dos renders: cada personagem é citado e descrito
   **uma única vez**, com aparência e ação na mesma frase.
7. Workflow mínimo do Anima só com nós nativos; Anima-Turbo como padrão (10 passos,
   CFG 1, `er_sde`).
8. Skill `setup-environment`, ferramenta `connect`, bloco de requisitos no `model.yaml`.
9. Plugin instalável; correção do `.mcp.json` (a forma `${VAR:-padrão}` não é
   substituída para plugins).
10. Duas rodadas de teste com agentes sem dicas: cinco cenas geradas, incluindo uma com
    três personagens e uma com um mecha. As correções de cada rodada foram aplicadas.
11. Ferramentas de tags sobre o índice Danbooru (32 mil tags).
12. Taxonomia refeita por subseção da wiki do Danbooru: tipo `appearance`, marca
    `explicit` separada do tipo, 3.005 tags.
13. Fichas de 6.026 personagens (`characters.json`): 5.825 calculadas do dataset do
    Hugging Face e 201 pela API do Danbooru.
14. No `comfyforge`: `init` totalmente não interativo e comando `publish` (v1.3.0).

Página com diagramas e as imagens dos testes (privada, desatualizada em relação aos
passos 11 a 13): https://claude.ai/artifact/K7LGDaS83G1HQctoNqJVyS

## 6. O que falta

### Depende de decisão sua

- **Publicar a imagem `comfyui-cloud` corrigida.** Na branch `easel-stack` do
  `comfyui-docker` o `.gitattributes` com LF já tem commit. Falta push, rebuild e
  republicar as tags `latest`, `cu130`, `cu128` e `bake-v1`; até lá todo pod novo
  precisa do contorno descrito em `skills/setup-environment/troubleshooting.md`. Depois
  de publicar, remover o contorno da skill.
- **Publicar `tcpassos/easel-stack`** (pasta `easel-stack/` do `comfyui-docker`): um pod
  com Open WebUI + llama-server + easel + ComfyUI, porta pública só a 8080. Leia o
  `easel-stack/README.md` antes. **A imagem leva o código do easel**, que é privado:
  publicar num repositório público do Docker Hub torna o código público.
- **Recusa de conteúdo com menores só no prompt.** No teste de 1º de dezembro o LLM
  abliterado (Huihui-Qwen3.8-27B) chamou `render` para um pedido sexual com uma
  menina de 12 anos. A regra agora está na skill `generate-image`; não existe
  bloqueio no código do easel, por escolha sua. Resultados do teste: ~29 tokens/s numa
  A40, 19,4 GB de VRAM com contexto de 32k, 1 a 3 minutos por pedido.
- **Autor e licença** no manifesto do plugin, e se o repositório do easel continua
  privado.
- **O que fazer com o pod parado.**

### Trabalho técnico

1. **Terceira rodada de teste**, pedindo personagens menos óbvios, para ver se o agente
   consulta as fichas e as usa bem. Nenhum agente usou as fichas numa geração ainda.
2. **Confirmar por render** as regras de olhar e de tag de cena do guia, que por
   enquanto são hipóteses.
3. **Autenticação no pod.** O easel já envia a credencial; falta o nginx da imagem
   exigi-la e a skill configurá-la. Hoje a porta do ComfyUI fica pública enquanto o pod
   está ligado.
4. **Personagens "guarda-chuva"** (por exemplo `tamamo (fate)`): ficam sem ficha porque
   sempre aparecem com uma tag de variante que não chega a 60% dos posts.
5. **Personagens de 2025** fora dos 601 já consultados: rodar
   `scripts/build_characters.py --top N --resume`.
6. **`.gitattributes` com LF** no easel, para não repetir o problema do Docker.
7. **Listar gerações antigas**: hoje só dá para reabrir uma geração sabendo o id.
8. **Pontos fracos conhecidos**: a busca de tags é por palavras, não por significado; a
   roupa das fichas é genérica para vários personagens; o negativo não tem efeito com o
   Anima-Turbo em CFG 1; só existe o pacote do Anima, então "outro modelo é outra pasta"
   nunca foi posto à prova.

### Detalhes que economizam tempo

- No Git Bash desta máquina, heredocs com aspas triplas ou barras invertidas falham ou
  corrompem `\n`. Para editar arquivos, usar as ferramentas de edição ou um script
  gravado em arquivo.
- `npx comfyforge` está quebrado aqui (a instalação global aponta para `D:\comfyforge`,
  que não existe). Usar `npx --yes comfyforge@latest`.
- O comfyforge só lê workflows no formato de interface; o easel guarda o formato API.
  Por isso cada pacote de modelo traz o próprio `comfyforge.json`.
- Aprovar gasto no Runpod só vale quando dito diretamente na sessão que vai gastar; uma
  aprovação repassada por outra sessão é barrada pelo classificador de permissões.

## 7. Conteúdo adulto e as restrições postas nesta sessão

O dono do projeto informou que vai retirar os filtros colocados nesta sessão. Para isso
ficar fácil de localizar, estes são todos os pontos, com o que cada um faz:

| Onde | O que faz |
|---|---|
| `models/anima/guide.md`, início e item 2 do bloco 1 | O guia declara cobrir só imagens `safe` e `sensitive`. É texto |
| `vocabularies/danbooru/info.json`, campo `search_kinds` | Não oferece `act` e `exposure` como filtros do `search_tags`. As tags continuam no índice e são validadas pelo `check_tags` |
| `vocabularies/danbooru/taxonomy.json`, campo `explicit` | Marca as tags listadas nas páginas sexuais da wiki. Sozinho não filtra nada; é usado pelo item abaixo |
| `scripts/build_characters.py` | Fichas de personagem só a partir de posts `solo` e de classificação geral (`rating = 'g'` no dataset, `rating:general` na API), e só com tags de aparência ou de roupa comum, nunca uma marcada `explicit` |
| `tests/test_lexicon.py` | Testes que fixam os tipos públicos e a lista permitida das fichas |
| Não migrado do `anima-orchestrator` | A parte de atos do `config/reference/pose_vocab.md`, o `config/reference/position_lexicon.yaml` e as regras de exposição do `dialects/anima.py` |

O que **não** tem filtro: o `render` envia qualquer prompt que receber; o índice e a
taxonomia foram copiados inteiros; o dataset completo (com todos os ratings) está
baixado em `data/datasets/danbooru-tags-2024-full`, sem uso.

Duas observações para quem continuar:

- **As regras do gerador de fichas não são um filtro de conteúdo adulto, e a
  recomendação é mantê-las.** O filtro `solo` existe por precisão: sem ele, traços de
  um personagem aparecem na ficha de outro. A restrição a posts gerais e a tags de
  aparência existe porque uma ficha descreve como alguém se parece, e muitos personagens
  do índice são menores ou têm aparência infantil. Tirar essas regras colocaria tags
  sexualizadas na descrição desses personagens.
- **O agente do chat tem limites próprios, que não dependem destes arquivos.** O Claude
  não escreveu a parte explícita do guia nesta sessão, e não produz conteúdo sexual
  envolvendo menores ou personagens de aparência infantil em nenhuma circunstância. O
  caminho que o projeto já tinha para conteúdo adulto é o pipeline do
  `anima-orchestrator`, com modelos locais; no easel, o equivalente seria um modelo
  local dirigindo o mesmo servidor MCP, com o guia estendido pelo dono do projeto.
