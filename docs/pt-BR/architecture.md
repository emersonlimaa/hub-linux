# Arquitetura

[English](../en/architecture.md)

Um mapa do código para quem quer contribuir: onde fica cada coisa, como as partes conversam e as convenções que o código
segue.

- [Organização do repositório](#organização-do-repositório)
- [O pacote Python](#o-pacote-python)
- [Funções, áreas e páginas](#funções-áreas-e-páginas)
- [O serviço em segundo plano](#o-serviço-em-segundo-plano)
- [A extensão do GNOME Shell](#a-extensão-do-gnome-shell)
- [A API remota](#a-api-remota)
- [Arquivos de dados](#arquivos-de-dados)
- [Conectores da casa inteligente](#conectores-da-casa-inteligente)
- [Testes](#testes)
- [Estilo do código](#estilo-do-código)

## Organização do repositório

```
src/mylinux/            pacote Python; o comando `mylinux`
src/mylinux/shell/extension/
                        extensão do GNOME Shell (JavaScript, GJS)
android/                app Android (Kotlin, Jetpack Compose), pacote io.github.emersonlimaa.mylinux
data/                   atalhos .desktop (MyLinux, Celular), o ícone do app e a ação do polkit do Monitor
tests/                  testes do Python (pytest)
tools/                  scripts de instalação e ajudantes de desenvolvimento
docs/                   guia de uso, integrações, arquitetura (em inglês e português)
.github/workflows/      CI no GitHub Actions: testes, pacotes, APK e releases
pyproject.toml          metadados do pacote; o extra `tuya` instala o tinytuya
```

Scripts úteis em `tools/`:

| Script | Para quê |
|---|---|
| `install-local.sh` | Instala o MyLinux para o usuário atual (pipx, atalhos, ícone, extensão do Shell, serviço) |
| `install-helper.sh` | Instala o ajudante do root do Monitor e a ação do polkit (rodar com `sudo`) |
| `headless-shell.sh` | Sobe um GNOME Shell sem janela, isolado da sua sessão, para testar a extensão |
| `make_previews.py` | Gera as prévias dos temas dentro do Shell de teste |
| `screenshot.py` | Desenha uma página da janela num PNG |
| `docs_screenshots.py` | Refaz o `docs/images` com os dados de demonstração do `docs_demo.py`: as páginas do PC num Broadway próprio, com home e D-Bus descartáveis, e as telas do celular pelos testes de tela do Android (`--pc` pula o Android; nomes de imagem escolhem imagens avulsas) |
| `test_windows.py`, `test_routines.py`, `test_screencast.py` | Conferem de ponta a ponta a posição das janelas e as rotinas no Shell de teste |
| `check_shell_css.js` | Confere se a folha de estilo da extensão é aceita pelo St (`gjs -m tools/check_shell_css.js arquivo.css`) |
| `check_css_classes.py` | Lista as classes CSS do GTK usadas em `src/mylinux` sem definição, ou definidas sem uso; não mostra nada quando está tudo certo (o `tests/test_css_classes.py` também o roda) |
| `make_icon.py` | Desenha o ícone do app |

## O pacote Python

Módulos comuns na raiz de `src/mylinux`:

| Módulo | Cuida de |
|---|---|
| `cli.py`, `__main__.py` | O comando `mylinux` (argparse). Sem comando, abre a janela |
| `app.py` | A janela: a barra de áreas no pé, o cabeçalho, as páginas das áreas, o Ctrl+K, o layout estreito |
| `features.py` | A lista de funções: id, título, subtítulo, ícone e módulo |
| `design/` | O kit visual: `areas.py` (áreas e seções), `components.py`, `icons.py` (ícones vetoriais), `style.py` (CSS, fontes, destaque), `dashboard.py` (painel lateral e painel de pedidos), `data.py` (leituras para os cartões), `sizes.py` (tamanho dos cartões do Início), `prefs.py` e `settings.py` (os Ajustes da janela) |
| `ui.py` | Pequenos ajudantes de libadwaita usados pelas páginas |
| `paths.py` | As pastas XDG (`CONFIG_DIR`, `DATA_DIR`, `CACHE_DIR`) e como chamar o `mylinux` |
| `service.py` | A unidade de usuário `mylinux.service` do systemd |
| `daemon.py` | `mylinux watch`: liga o observador de cada função num laço principal do GLib |
| `power.py` | Bloquear, suspender, reiniciar e desligar pelo gerenciador de sessão do GNOME |
| `appicons.py` | Acha os ícones dos apps no tema de ícones |

Pacotes das funções:

| Pacote | Cuida de |
|---|---|
| `home` | A página Início e os cartões |
| `looks` | Temas prontos e salvos, aplicar e desfazer, exportar e importar |
| `theme` | Cores do sistema: contas da paleta (OKLab, Material 3), GTK 4, GTK 3, Shell, ícones, Flatpak, terminal |
| `screen` | Estilo da barra superior, cantos da tela, janelas, ícones da área de trabalho, tamanho do texto |
| `dock` | Pastas da dock e aparência da Dock do Ubuntu |
| `bar` | Módulos da barra superior; observadores do uso do Claude, dos jogos da Steam e do celular |
| `widgets` | Widgets da área de trabalho e o mapa das telas |
| `wallpapers` | Galeria, fontes on-line, troca automática, papel com forma |
| `mural` | Um papel de parede por monitor, montado numa imagem só |
| `aura` | Fundo vivo: shaders, vídeos, fotos em 3D, a escuta do som |
| `webapps` | Atalhos de web apps |
| `status` | Serviços acompanhados, leituras do computador, rede |
| `monitor` | O monitor do sistema; `resources/core/helper.py` é o ajudante com privilégio, que o `tools/install-helper.sh` copia para `/usr/local/libexec/mylinux` e o app roda pelo `pkexec` |
| `routines` | Rotinas: modelo, abrir e posicionar janelas, passos da casa, atalhos na grade de apps |
| `transfer` | Histórico da área de transferência compartilhado com o celular |
| `today` | A lista do Hoje: ler as conversas, perguntar ao Ollama, o armazenamento e o resumo |
| `claude` | Sessões do Claude Code, o gancho, respostas, acordar janelas paradas, avisos e a luz âmbar |
| `downloads` | Fontes de download (qBittorrent, Transmission, aria2) atrás de uma interface só |
| `servers` | Cadastro e verificação do home lab (PCs com MyLinux, SSH, HTTP) |
| `smarthome` | O registro da casa, os conectores, a página Casa e o serviço D-Bus |
| `alexa_bridge` | A ponte Matter que põe o PC no app Alexa (`bridge/` guarda a parte em Node.js) |
| `ask` | Pedir ao PC: regras, a IA local, o Claude Code, a escuta com Whisper |
| `remote` | A API HTTPS do celular e dos outros PCs: TLS, pareamento, rotas, mDNS |
| `phone` | O celular pelo cabo: adb, espelho, o serviço D-Bus do celular, compartilhar, as "mãos" de acessibilidade (`control.py`), roteiros do celular (`scripts.py` modelo e arquivo, `script_runner.py` execução, `scripts_cli.py`; a seção da janela é `remote/phone_scripts.py`) |
| `shell` | Instalar e conversar com a extensão do Shell; o aviso de "precisa da extensão" |

## Funções, áreas e páginas

Uma função é um pacote cujo `__init__.py` tem três funções:

```python
def create_page(window): ...      # o widget da página, criado quando aparece pela primeira vez
def watcher(): ...                # um objeto com start(), rodado pelo serviço em segundo plano, ou None
def needs_service() -> bool: ...  # se o serviço precisa rodar com os ajustes atuais desta função
```

`features.FEATURES` registra cada função (id, título, subtítulo, ícone, caminho do módulo). `design/areas.py` põe as
funções nas áreas e seções; uma seção pode ter páginas internas (Papéis tem `wallpapers`, `mural` e `aura`). O
`mylinux gui <id>` e as ações do atalho abrem qualquer id. Os imports dentro dessas funções são tardios, para o comando e
o serviço abrirem rápido e não carregarem o GTK sem precisar.

Para criar uma função: faça o pacote com as três funções, acrescente um `Feature` em `FEATURES`, ponha numa área e
escreva os testes.

## O serviço em segundo plano

O `mylinux.service` é uma unidade **de usuário** do systemd que roda `mylinux watch`. O `service.sync()` instala e liga a
unidade quando o `needs_service()` de alguma função é verdadeiro, e a remove quando nenhum é; as páginas chamam quando um
ajuste muda isso.

O `mylinux watch` liga o observador de cada função num laço principal do GLib só. Entre eles estão o tema (troca de claro
e escuro, cores do papel de parede), a troca de papel de parede e o Mural, o servidor da API remota, o processo da ponte
da Alexa, a escuta de voz, a área de transferência, o Hoje, as sessões do Claude, os downloads, os dados da barra (uso do
Claude, jogos) e os serviços D-Bus que a extensão chama (`io.github.emersonlimaa.MyLinux.SmartHome` e
`io.github.emersonlimaa.MyLinux.Phone`).

**Threads.** A API remota atende cada pedido numa thread. O código que roda ali nunca pode importar nem tocar no GTK: o
serviço não tem janela, e chamadas ao GTK de outras threads travam. Quando um pedido precisa do laço principal (sinais do
GSettings, objetos D-Bus da thread principal), a API passa o trabalho para `remote.watch.run_on_main`, que roda com
`GLib.idle_add` e espera o resultado. O `tests/test_remote_without_gtk.py` falha se a API carregar o GTK.

## A extensão do GNOME Shell

`src/mylinux/shell/extension` (UUID `mylinux@emersonlimaa.github.io`, GNOME Shell 50):

| Arquivo | Faz |
|---|---|
| `extension.js` | O carregador (veja abaixo) |
| `main.js` | Liga as partes e exporta a interface D-Bus |
| `panel.js`, `corners.js` | Estilo da barra superior e cantos arredondados da tela |
| `bar.js`, `bar/*.js` | Módulos da barra (música, recursos, clima, rede, cafeína, Claude, downloads, jogos, hoje, casa, celular) |
| `folders.js` | Pastas da dock |
| `widgets.js`, `desk/*.js` | Widgets da área de trabalho |
| `aura.js`, `aura/*.js` | Fundo vivo (shaders, som, vídeo pelo mpv) |
| `clipboard.js` | Mudanças da área de transferência, para a Transferência |
| `windows.js` | Posicionar janelas de outros apps (usado pelas rotinas) |
| `screencast.js` | Mantém os apps em tela cheia visíveis no compartilhamento de tela |
| `settings.js`, `types.js`, `app.js` | Acesso aos ajustes, nomes únicos de tipos GObject, chamar o comando `mylinux` |
| `schemas/` | O esquema do GSettings `org.gnome.shell.extensions.mylinux` |

**Ajustes.** O app grava a configuração da extensão como texto JSON em chaves do GSettings (`folders`, `widgets`,
`widget-prefs`, `palette`, `bar`, `corners`, `panel`), por `mylinux.shell.write_json`. A extensão acompanha as mudanças
na hora.

**D-Bus.** A extensão exporta `/io/github/emersonlimaa/MyLinux` com a interface `io.github.emersonlimaa.MyLinux` na
conexão de sessão do Shell: `ShowFolder`, `GetWidgetSizes`, `ArrangeWindows`, `ListWindows`, `GetClipboard`,
`SetClipboard` e o sinal `ClipboardChanged`. Por exemplo:

```bash
gdbus call --session --dest org.gnome.Shell --object-path /io/github/emersonlimaa/MyLinux \
  --method io.github.emersonlimaa.MyLinux.ListWindows
```

**Arquivos em comum com o Python:** a extensão lê `~/.cache/mylinux/claude-usage.json`, `games.json`, `today.json`,
`downloads.json`, `~/.local/share/mylinux/todo.json` e `~/.config/mylinux/aura/active.json`, e grava
`~/.cache/mylinux/aura/state.json`. As capas dos álbuns ficam em `~/.cache/mylinux/covers/`.

**O carregador.** O GNOME Shell importa o `extension.js` de uma extensão uma vez por sessão. Por isso o `extension.js` é
um carregador pequeno e fixo, e o código de verdade fica em `code/<pasta>/` dentro da extensão instalada. O `mylinux
shell install` copia o código para uma pasta nova, com o nome tirado de um hash do conteúdo, e reescreve
`code/current.json` por último. O carregador vigia esse arquivo, importa o `main.js` novo (caminho novo, módulo novo),
desliga o código velho e liga o novo com a folha de estilo. Se o novo não ligar, o anterior volta a rodar e o erro
aparece no app.

Sair e entrar na sessão só é preciso na primeira instalação e quando o próprio carregador muda: suba juntos o
`LOADER_VERSION` do `extension.js` e o `mylinux-loader` do `metadata.json`. Classes GObject definidas no código precisam
usar o `typeName()` do `types.js`, porque o GJS não registra o mesmo nome de tipo duas vezes na mesma sessão.

Para testar a extensão sem mexer na sua sessão, use o `tools/headless-shell.sh` (`start`, `env`, `update`, `shot`,
`eval`, `relogin`, `stop`).

## A API remota

O `remote/server.py` é um servidor HTTPS (`ThreadingHTTPServer` dentro de TLS 1.2 ou mais novo) na porta 47380, ligado
pelo serviço quando o controle remoto está ligado. O `remote/api.py` implementa as rotas; o `remote/mdns.py` anuncia
`_mylinux._tcp` pelo Avahi, com a impressão digital do certificado e a versão no registro TXT.

**TLS.** O `remote/tls.py` cria um certificado próprio EC P-256 no primeiro uso (`~/.config/mylinux/remote/`). Os
clientes fixam o SHA-256 dele; não há autoridade certificadora.

**Pareamento.** `POST /pair/request` com o nome do aparelho cria um pedido e mostra uma notificação com um código de 6
números, que vale 3 minutos (no máximo 3 pedidos abertos). O cliente responde em `POST /pair/confirm` com uma prova:
PBKDF2-HMAC-SHA256 do código, com sal feito da impressão digital e do id do pedido, 200 000 iterações. Depois de 5 provas
erradas, o pedido cai. Se der certo, o PC devolve um token aleatório e guarda só o SHA-256 dele no `remote.json`.

**Pedidos.** Todas as outras rotas pedem `Authorization: Bearer <token>`. Corpo e resposta são JSON; os erros vêm como
`{"error": "<mensagem>"}` com um status HTTP. Grupos de rotas:

| Grupo | Rotas |
|---|---|
| Pareamento (sem token) | `GET /hello`, `POST /pair/request`, `POST /pair/confirm` |
| Painel | `GET /state` |
| Cores e temas | `/colors`, `/colors/reset`, `/mode`, `/themes`, `/themes/<id>/preview`, `/themes/<id>/apply` |
| Papéis de parede | `/wallpapers`, `/wallpapers/thumbnail`, `/wallpapers/use`, `/wallpapers/next`, `/wallpapers/auto-rotate`, `/wallpapers/upload` |
| Tarefas (widget) | `/tasks`, `/tasks/<id>/toggle`, `DELETE /tasks/<id>` |
| Música, volume, energia | `/music/<ação>`, `/music/cover`, `/volume`, `/lock`, `/pc/<ação>` |
| Rotinas | `/routines`, `/routines/options`, `/routines/<id>/edit`, `/routines/<id>/start`, `/routines/stop`, `/routines/templates/<id>/create`, `DELETE /routines/<id>`, `/apps/icon` |
| Serviços | `/services/<unidade>/<ação>` (só unidades do usuário) |
| Servidores e downloads | `/servers`, `/servers/action`, `/downloads`, `/downloads/<ação>` |
| Hoje e Claude | `/today`, `/today/<id>`, `/claude`, `/claude/alerts`, `/claude/<sessão>`, `/claude/<sessão>/reply` |
| Pedidos | `/requests`, `/requests/voice` |
| Casa | `/smarthome`, `/smarthome/action`, `/smarthome/kinds`, `/smarthome/providers`, `/smarthome/providers/add`, `/smarthome/providers/remove` |
| Área de transferência | `/transfer`, `/transfer/text`, `/transfer/image`, `/transfer/<id>/text`, `/transfer/<id>/image`, `/transfer/<id>/thumbnail`, `/transfer/<id>/pc`, `DELETE /transfer/<id>` |

Algumas rotas seguram a resposta até haver novidade (`/claude/alerts`, `/claude/<sessão>` com `wait`). As ações de
energia que encerram a sessão exigem `"confirmed": true`.

As rotas das conexões da casa (`remote/smarthome_wire.py`) passam ao celular os tipos, com os campos do formulário, e a
lista de conexões, nunca os segredos guardados. O tipo Alexa vem marcado com `signIn`: o `/smarthome/providers/add`
recusa com "Entre na conta Alexa pelo MyLinux no PC.", porque o login dela só acontece no PC.

**Criar uma rota:** registre com `route(método, padrão, função)` no `server.py`, implemente o método no `Api` sem GTK,
acrescente a chamada em `android/app/src/main/java/io/github/emersonlimaa/mylinux/net/MyLinuxClient.kt` com os modelos em
`net/*Models.kt` e teste os dois lados. As chaves do JSON são em inglês e precisam ser iguais nos dois lados.

Outros PCs com MyLinux usam a mesma API como pares (`servers/peer.py`): pareiam como um celular, leem o `/state` e chamam
`/lock` e `/pc/<ação>`.

**O app Android** (`android/app/src/main/java/io/github/emersonlimaa/mylinux`): `net/` (cliente, fixação do TLS,
descoberta, pareamento, modelos), `data/` (pareamento e preferências guardados), `ui/` (telas em Compose por área),
`alerts/` (serviço de avisos do Claude), `desk/` (a Mesa), `apps/` (o lançador mostrado no espelho), `automation/`
(`HandsService`, o serviço de acessibilidade), `share/` (preparar posts) e `ShareActivity` ("Mandar ao PC").

## Arquivos de dados

| Caminho | Conteúdo |
|---|---|
| `~/.config/mylinux/mylinux.json` | Preferências da janela (tema, destaque, tamanho dos cartões do Início) |
| `~/.config/mylinux/theme.json`, `~/.local/share/mylinux/theme-state.json` | Cores e o que foi aplicado |
| `~/.config/mylinux/looks/` | Temas salvos |
| `~/.local/share/mylinux/look-backup.json` | Estado antes do último tema, para o "Voltar ao anterior" |
| `~/.config/mylinux/wallpapers.json`, `mural.json` | Ajustes da galeria e do papel por monitor |
| `~/.config/mylinux/aura/` | Ajustes do fundo vivo, vídeos e o fundo ativo |
| `~/.config/mylinux/routines.json`, `~/.local/share/mylinux/routine-active.json` | Rotinas e a que está rodando |
| `~/.config/mylinux/status.json` | Serviços acompanhados |
| `~/.config/mylinux/transfer.json`, `~/.local/share/mylinux/transfer/` | Ajuste e itens da área de transferência |
| `~/.config/mylinux/today.json`, `~/.local/share/mylinux/today.json`, `~/.cache/mylinux/today.json` | Ajustes, itens e resumo do Hoje |
| `~/.config/mylinux/claude.json` | Pastas extras de configuração do Claude Code |
| `~/.config/mylinux/claude-alerts.json` | Ajustes da luz âmbar |
| `~/.local/share/mylinux/claude-hook.py`, `claude-inbox/` | O script do gancho e as mensagens esperando entrega |
| `~/.config/mylinux/downloads.json` (0600) | Fontes de download e as credenciais |
| `~/.config/mylinux/servers.json` (0600) | Servidores, tokens e impressões digitais dos pares |
| `~/.config/mylinux/smarthome/providers.json` (0600) | Conexões da casa e os segredos delas |
| `~/.config/mylinux/remote/` (0700) | `remote.json` (aparelhos pareados, hashes dos tokens), certificado e chave |
| `~/.config/mylinux/phone/scripts.json` (0600) | Roteiros de automação do celular |
| `~/.local/share/mylinux/alexa_bridge/`, `matter-bridge/` | Ajustes e dados Matter da ponte da Alexa; a ponte em Node.js e os pacotes dela |
| `~/.local/share/mylinux/ask/` | Pedidos e ajustes da IA local e da voz |
| `~/.local/share/mylinux/voice/` | O ambiente Python do Whisper (`venv/`) |
| `~/.local/share/mylinux/aura/` | As fotos em 3D (`photos3d/`) e o ambiente Python do modelo de profundidade (`venv/`) |
| `~/.local/share/mylinux/todo.json` | Tarefas da área de trabalho (widget e celular) |
| `~/.cache/mylinux/` | Miniaturas, prévias, capas, resumos para a extensão, registros (`window.log`, `voice-listener.log`, `alexa_bridge.log`) |

Fora dessas pastas o MyLinux só grava o que a área de trabalho precisa: atalhos e ícones em
`~/.local/share/applications` e `~/.local/share/icons`, os arquivos do GTK em `~/.config/gtk-4.0` e
`~/.local/share/themes`, a paleta do Ptyxis, a permissão do Flatpak, os ganchos no `settings.json` do Claude Code e a
unidade de usuário do systemd. O opcional `sudo tools/install-helper.sh` acrescenta o ajudante do Monitor em
`/usr/local/libexec/mylinux` e a ação dele no polkit em `/usr/share/polkit-1/actions`; o `--remove` apaga os dois.

## Conectores da casa inteligente

O `smarthome/registry.py` (`SmartHome`) guarda a lista de conexões, junta os aparelhos delas, guarda os estados, acha
aparelhos pelo nome e executa as ações. Páginas, comando, API remota, rotinas, Pedir ao PC e serviço D-Bus passam todos
por ele (`smarthome.shared()`).

Um conector é uma classe que segue o protocolo `Provider` de `smarthome/providers/base.py`:

```python
class Provider(Protocol):
    kind: ClassVar[str]                # id fixo, como "hue"
    title: ClassVar[str]               # aparece na escolha do tipo, em português
    fields: ClassVar[tuple[Field, ...]]  # o formulário
    id: str                            # o id desta conexão, dado pelo registro
    name: str                          # aparece em Conexões

    @classmethod
    def create(cls, provider_id: str, values: dict) -> Provider: ...   # confere, conecta, levanta SmartHomeError
    @classmethod
    def from_config(cls, data: dict) -> Provider: ...                  # reconstrói a partir do que foi salvo
    def to_config(self) -> dict: ...                                    # o que salvar
    def devices(self, fresh: bool = False) -> list[Device]: ...
    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]: ...
    def control(self, device: Device, action: str, value: object = None) -> None: ...
```

- `Field(name, label, kind="text"|"choice", required, choices, placeholder, secret)` descreve um campo. A janela do PC e
  a folha do celular montam o formulário a partir de `fields`; campos `secret` aparecem como senha e não voltam para o
  celular.
- `Device` diz o que o aparelho faz (`brightness`, `color`, `white`, `temperature`, `modes`); o `id` dele tem o formato
  `<id da conexão>:<id nativo>`. `State` guarda os valores atuais.
- As ações são `turn_on`, `turn_off`, `toggle`, `brightness` (1 a 100), `color` (`#rrggbb`), `white` (kelvin),
  `temperature` (°C) e `mode`. O registro confere os valores antes de chamar o `control`.
- Os erros que a pessoa deve ver são `SmartHomeError(mensagem, status)`, com a mensagem em português; o
  `DeviceUnreachable` marca o aparelho como fora do ar.
- Um `discover()` opcional, como classmethod, põe o botão de busca na rede ao lado de um campo `host`.
- `providers/values.py`, `http_json.py`, `recent.py` e `color_space.py` têm ajudantes para conferir valores, chamadas
  HTTP, cache curto e conversão de cores.

**Para criar um conector:**

1. Escreva `src/mylinux/smarthome/providers/<nome>.py` com a classe.
2. Registre em `KINDS`, no `providers/__init__.py`, como `"<tipo>": "mylinux.smarthome.providers.<nome>:<Classe>"`. Um
   tipo cujo módulo não importa simplesmente não aparece. Importe bibliotecas opcionais dentro do `create` ou de forma
   tardia, como o `tuya.py` faz com o `tinytuya`.
3. Escreva `tests/test_smarthome_<nome>.py`. O `tests/fake_http_server.py` dá um serviço HTTP falso local.
4. Documente o passo a passo da conexão nos dois arquivos `integrations.md`.

## Testes

**Python:**

```bash
python3 -m pytest -q -p no:cacheprovider
```

O `tests/conftest.py` isola cada rodada antes de qualquer import: o `HOME` e todas as pastas `XDG_*` apontam para uma
pasta descartável, o GSettings usa o backend em memória, o `CLAUDE_CONFIG_DIR` é apagado e o `PATH` perde as entradas
da sua pasta pessoal. Fixtures garantem que nenhum teste alcança as ações de energia da sessão de verdade, um Ollama de
verdade ou a ponte da Alexa. Os testes nunca tocam na sua área de trabalho, nos seus arquivos nem no seu celular.

**Android:**

```bash
cd android
./gradlew --no-daemon :app:testDebugUnitTest
```

Os testes de unidade usam o Robolectric. Alguns sobem o servidor Python de verdade (`python3 -m mylinux remote serve
--port 0 --no-mdns`) numa pasta pessoal descartável e conversam com ele de ponta a ponta, por isso precisam da pasta
`src/` do repositório.

**Extensão do Shell:** `tools/headless-shell.sh start`, depois `eval "$(tools/headless-shell.sh env)"` e rode o
`mylinux` ou os scripts `tools/test_*.py` lá dentro.

**CI:** o `.github/workflows/build.yml` roda a cada push no `main`, a cada pull request, a cada tag `v*` e à mão. Um job
roda a suíte do Python num contêiner do Ubuntu 26.04 (bibliotecas do GNOME 50, Xvfb, um usuário comum; as conferências
da folha de estilo do Shell pelo St ficam de fora lá) e gera o sdist e o wheel; outro roda os testes de unidade do
Android e gera o `mylinux-<versionName>.apk`. Numa tag, um terceiro job publica uma release no GitHub com o APK, o wheel
e o sdist; a tag precisa bater com a versão do `pyproject.toml` e do `android/app/build.gradle.kts` (mantenha o
`src/mylinux/__init__.py` igual). O APK sai assinado com a chave de release só quando os segredos do repositório
`ANDROID_KEYSTORE_BASE64` (o arquivo do keystore em base64), `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` e
`ANDROID_KEY_PASSWORD` estão definidos: o job os grava em `~/.android/mylinux-signing.properties`. Sem eles, cada
execução assina com uma chave de depuração descartável.

## Estilo do código

- **Sem comentários e sem docstrings.** Nomes e funções pequenas carregam o sentido. Mantenha `# noqa` só onde uma
  ferramenta precisa.
- **Toda classe CSS é definida e usada**: o `python3 tools/check_css_classes.py` não pode mostrar nada.
- **Identificadores em inglês em tudo**: Python, JavaScript, Kotlin, nomes de arquivo, chaves de JSON, chaves do
  GSettings, membros D-Bus, rotas.
- **Texto para a pessoa em português do Brasil**: rótulos, avisos, notificações, ajuda do comando e mensagens de erro.
  Subcomandos e opções do comando são em inglês (`mylinux smarthome on`), a ajuda deles é em português.
- Nada de trabalho que trava nas páginas: leia numa thread e atualize a tela com `GLib.idle_add`.
- Mantenha as dicas de tipo, módulos pequenos com uma tarefa só e testes junto de cada lógica nova.
