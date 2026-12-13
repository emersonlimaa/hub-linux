# Integrações

[English](../en/integrations.md)

Tudo no MyLinux que precisa ser conectado a uma conta, um aparelho, outro programa ou outra máquina, passo a passo.

- [Casa inteligente](#casa-inteligente)
  - [Conta Alexa](#conta-alexa)
  - [Home Assistant](#home-assistant)
  - [Philips Hue](#philips-hue)
  - [Tuya / Smart Life](#tuya--smart-life)
  - [Aparelhos por webhook](#aparelhos-por-webhook)
- [Alexa → PC (ponte Matter)](#alexa--pc-ponte-matter)
- [Claude Code](#claude-code)
- [Ollama](#ollama)
- [Voz com Whisper](#voz-com-whisper)
- [Gerenciadores de download](#gerenciadores-de-download)
- [Servidores do home lab](#servidores-do-home-lab)
- [O celular](#o-celular)

## Casa inteligente

As conexões da casa entram em **Casa › Aparelhos › "Conexões" › "Adicionar dispositivo"**. Escolha o tipo, preencha o
formulário e clique em **"Conectar"**. O MyLinux conversa com o aparelho ou serviço antes de salvar (no webhook, só
quando há endereço de estado), então um endereço ou chave errados dão erro na hora.

![Adicionar dispositivo](../images/add-device.png)

Dá para ter quantas conexões quiser, de qualquer tipo. Os aparelhos de todas aparecem juntos na Casa, no módulo **Casa**
da barra superior, nas rotinas, no Pedir ao PC, no app do celular e no `mylinux smarthome`.

O app do celular tem o mesmo **"Adicionar dispositivo"** (Casa › "Conexões" › "Adicionar"), com os tipos e os campos
que o PC oferece, e lista as conexões para remover. As exceções:

- **Conta Alexa**: o login abre a página da Amazon no PC, então o celular só avisa "Entre na conta Alexa pelo MyLinux no
  PC".
- **Philips Hue**: não há busca na rede pelo celular; digite o IP da ponte.

O celular manda o que você digita para o PC, que testa e salva a conexão. Senhas, tokens e chaves ficam no PC e nunca
são enviados ao celular.

As conexões ficam em `~/.config/mylinux/smarthome/providers.json`, um arquivo que só o seu usuário lê. Ele guarda os
tokens e as chaves que você digitou, em texto, então trate-o como um arquivo de senhas.

### Conta Alexa

Lê e comanda os aparelhos da sua conta Alexa: lâmpadas, tomadas, ar-condicionado e outros que ligam e desligam (com
brilho, cor, branco, temperatura e modo quando o aparelho tem).

1. Em **"Adicionar dispositivo"**, escolha **"Conta Alexa"** e clique em **"Entrar"**.
2. Abre uma janela com a página de login da Amazon. Entre como sempre, com o código de verificação se a Amazon pedir. A
   senha e o código vão só para a Amazon.
3. Quando a janela fecha, o MyLinux fica registrado como um aparelho da sua conta (aparece como "MyLinux" nos seus
   aparelhos da Amazon) e os seus aparelhos aparecem na lista. O país da conta é reconhecido sozinho.

A janela de login precisa do WebKitGTK (`sudo apt install gir1.2-webkit2-4.1`). Sem ele, o MyLinux abre a página no
navegador: entre na conta e, no fim, a Amazon mostra uma página em branco. Copie o endereço dela (tem `/ap/maplanding`)
e cole no campo que aparece na janela. O mesmo caminho funciona no terminal com `mylinux smarthome sign-in`.

Se a Amazon deixar de aceitar o acesso guardado (você trocou a senha ou removeu o aparelho), a conexão mostra **"Conta
Alexa: entre de novo"** com **"Entrar de novo"**. **"Sair"** (ou `mylinux smarthome sign-out`) esquece o acesso neste
PC; para tirar de vez, remova também o "MyLinux" dos seus aparelhos no site da Amazon.

> Essa conexão usa o mesmo serviço web do app Alexa, que a Amazon não documenta para terceiros. Se a Amazon mudar algo,
> ela pode parar de funcionar até o MyLinux ser atualizado.

### Home Assistant

Traz as entidades `light`, `switch`, `input_boolean`, `fan` e `climate` do seu Home Assistant.

1. No Home Assistant, abra o seu **perfil** (clique no seu nome no pé da barra lateral), vá na aba **Segurança** e, em
   **Tokens de acesso de longa duração**, clique em **Criar token**. Dê um nome como "MyLinux" e copie o token: o Home
   Assistant mostra uma vez só.
2. No MyLinux, escolha **"Home Assistant"** e preencha:
   - **"Endereço"**: por exemplo `http://homeassistant.local:8123`, ou o IP e a porta do seu Home Assistant.
   - **"Token de acesso"**: o token que você copiou.
3. Clique em **"Conectar"**.

Para esconder entidades do MyLinux, tire-as do Home Assistant ou crie o token com outro usuário.

### Philips Hue

Traz as lâmpadas e tomadas de uma ponte Hue (liga, desliga, brilho, cor e branco, nas lâmpadas que têm).

1. Escolha **"Philips Hue"**.
2. Em **"IP da ponte"**, digite o IP da ponte ou clique no botão de busca (**"Procurar na rede"**). A busca usa mDNS
   (`avahi-browse`, do pacote `avahi-utils`) e, se não achar nada, o serviço de descoberta da Philips Hue na internet.
   A busca só existe no PC; no celular, digite o IP.
3. **Aperte o botão redondo em cima da ponte** e clique em **"Conectar"** em até uns 30 segundos.

Se clicar antes de apertar o botão, o MyLinux avisa "Aperte o botão da ponte Hue e tente de novo". Se a ponte for
resetada e esquecer o MyLinux, remova a conexão e adicione de novo.

### Tuya / Smart Life

Comanda lâmpadas e tomadas Tuya (vendidas com várias marcas e usadas pelos apps Smart Life ou Tuya Smart) direto na rede
de casa, sem passar pela nuvem. Cada aparelho entra separado.

**1. Instale a biblioteca opcional** no ambiente do MyLinux:

```bash
pipx inject mylinux tinytuya
```

Sem ela, o formulário avisa que falta o `tinytuya`.

**2. Descubra o ID e a chave local.** Os aparelhos Tuya cifram a conversa local com uma "chave local" de cada aparelho,
que só a nuvem da Tuya conhece. O jeito comum de pegá-la é o assistente do [tinytuya](https://github.com/jasonacox/tinytuya),
uma vez:

1. Crie uma conta grátis na [Tuya IoT Platform](https://iot.tuya.com), crie um projeto de nuvem na sua região e, nele,
   vincule a conta do app Smart Life / Tuya Smart (lendo o QR com o app).
2. Copie o **Access ID** e o **Access Secret** do projeto.
3. No PC, em qualquer ambiente Python com o tinytuya (um ambiente virtual só para isso, por exemplo), rode
   `python -m tinytuya wizard` e responda com o Access ID, o secret e a região. Ele grava um `devices.json` com o `id` e
   a `key` (a chave local) de cada aparelho.
4. `python -m tinytuya scan` lista os aparelhos da rede com o IP e a versão do protocolo.

A chave local muda se você tirar o aparelho do app e parear de novo; se ele parar de responder depois disso, rode o
assistente de novo.

**3. Adicione o aparelho no MyLinux.** Escolha **"Tuya / Smart Life"** e preencha:

| Campo | O que pôr |
|---|---|
| "Nome" | O nome que quiser, como "Luz da sala" |
| "ID do dispositivo" | O `id` do aparelho |
| "IP do dispositivo" | O IP dele na rede. Reserve um IP fixo no roteador para ele não mudar |
| "Chave local" | A `key` (chave local) |
| "Versão do protocolo" | 3.3, 3.4 ou 3.5, como mostrou o scan |
| "Tipo" | "Lâmpada" ou "Tomada" |

Nas lâmpadas, o MyLinux lê o aparelho ao conectar e só liga brilho, cor e branco se a lâmpada tiver.

### Aparelhos por webhook

Para qualquer coisa que liga e desliga abrindo um endereço: aparelhos Shelly, Tasmota e ESPHome, um script num
Raspberry Pi, um relé feito em casa, um fluxo do Node-RED.

| Campo | O que pôr |
|---|---|
| "Nome" | O nome do aparelho |
| "Tipo" | "Lâmpada", "Tomada", "Interruptor", "Ventilador" ou "Outro" |
| "Endereço para ligar" | O endereço que liga |
| "Endereço para desligar" | O endereço que desliga |
| "Método" | `GET` ou `POST` |
| "Corpo do pedido (só POST)" | Corpo opcional do POST. Se for JSON válido vai como `application/json`; se não, como texto |
| "Endereço do estado" (opcional) | Um endereço que diz se está ligado |
| "Chave do estado no JSON" (opcional) | A chave da resposta que traz o estado |

O endereço do estado pode responder em JSON ou texto. Com uma chave, o MyLinux lê essa chave de um objeto JSON; sem
chave, lê a resposta inteira. `true`, qualquer número diferente de zero e os textos `on`, `true`, `1` e `yes` (com
maiúscula ou não) contam como ligado. Sem endereço de estado, o MyLinux mostra o último estado que ele mesmo mandou.

Teste os endereços com o `curl` antes; se funcionarem ali, funcionam no MyLinux. Alguns aparelhos comuns (confira a
documentação do seu, as versões de firmware mudam):

**Shelly (primeira geração), relé 0:**

```bash
curl "http://shelly-plug.local/relay/0?turn=on"
curl "http://shelly-plug.local/relay/0?turn=off"
curl "http://shelly-plug.local/relay/0"          # {"ison": true, ...}
```

Método `GET`, endereço do estado `http://shelly-plug.local/relay/0`, chave `ison`.

**Tasmota:**

```bash
curl "http://tasmota-lamp.local/cm?cmnd=Power%20On"
curl "http://tasmota-lamp.local/cm?cmnd=Power%20Off"
curl "http://tasmota-lamp.local/cm?cmnd=Power"     # {"POWER": "ON"}
```

Método `GET`, endereço do estado `http://tasmota-lamp.local/cm?cmnd=Power`, chave `POWER`.

**ESPHome com o componente web server, um switch com id `relay`:**

```bash
curl -X POST "http://esphome-device.local/switch/relay/turn_on"
curl -X POST "http://esphome-device.local/switch/relay/turn_off"
curl "http://esphome-device.local/switch/relay"   # {"id": "switch-relay", "value": true, "state": "ON"}
```

Método `POST` com corpo vazio, endereço do estado `http://esphome-device.local/switch/relay`, chave `value`.

**Um endpoint seu, com corpo JSON:**

```bash
curl -X POST -H "Content-Type: application/json" -d '{"on": true}' "http://raspberrypi.local:8000/ventilador"
```

Método `POST`, corpo `{"on": true}`. Como o corpo é o mesmo para os dois endereços, use caminhos diferentes (como
`/ventilador/ligar` e `/ventilador/desligar`) quando o seu endpoint precisa distinguir um do outro.

## Alexa → PC (ponte Matter)

Casa › **Alexa** transforma o PC em aparelhos no app Alexa, e um Echo passa a mutar o PC, mudar o volume, tocar ou pausar
a música, começar rotinas, abrir apps e sites, bloquear a tela ou suspender. Tudo vai pelo Matter, na rede de casa: o
Echo fala direto com o PC, sem skill e sem a conta Alexa da seção anterior.

**O que você precisa:**

- Um Echo (ou outro aparelho com Alexa) que funcione como **controlador Matter**, na mesma rede do PC.
- **Node.js 20 ou mais novo, com npm**, no PC (`sudo apt install nodejs npm`, ou o Node do `nvm` no seu usuário).

**Passos:**

1. Abra Casa › **Alexa** e ligue **"Deixar a Alexa controlar o PC"**. Na primeira vez, o MyLinux prepara a ponte: copia
   a ponte para `~/.local/share/mylinux/matter-bridge` e instala as dependências do npm (uns 150 MB). No terminal:
   `mylinux alexa prepare` e depois `mylinux alexa on`.
2. Se a página mostrar **"Firewall"**, copie o comando e rode uma vez. Ele libera a porta UDP 5540 na interface de rede
   da sua rota padrão, por exemplo:

   ```bash
   sudo ufw allow in on wlp3s0 to any port 5540 proto udp comment 'MyLinux: Alexa'
   ```

   O Matter também usa mDNS (UDP 5353) para ser encontrado. Se o seu firewall barra multicast, libere o mDNS na rede de
   casa também.
3. No app Alexa do celular: **Dispositivos › + › Adicionar dispositivo**, escolha **Matter** (ou role até "Outro" ›
   Matter) e diga que o aparelho tem o logo Matter.
4. Aponte a câmera para o QR da página do MyLinux, ou toque em "Tentar de outra forma" e digite o código de 11 números.
5. A Alexa acha todos os comandos de uma vez ("Som do PC", "Volume do PC", "Música do PC", um por rotina). Deixe os nomes
   como estão: são o que você fala.

Quando o pareamento dá certo, a página mostra **"Pareado com a Alexa"**.

**Comandos.** A Alexa só entende ligar, desligar e porcentagem, por isso cada comando é um aparelho com nome. Crie mais
em **"Novo comando"** (ou `mylinux alexa add TIPO NOME [ALVO]`):

| Tipo (`add`) | O que faz | Você fala |
|---|---|---|
| `routine` | Começa uma rotina do MyLinux; "desliga" para | "Alexa, liga o Modo gamer" |
| `app` | Abre um app | "Alexa, liga o \<nome\>" |
| `site` | Abre um site | "Alexa, liga o \<nome\>" |
| `request` | Roda um texto como pedido do Pedir ao PC | "Alexa, liga o \<nome\>" |
| `volume` | Muda o volume | "Alexa, coloca o Volume do PC em 30%" |
| `music` | Toca ou pausa | "Alexa, liga a Música do PC" |
| `lock` | Bloqueia a tela | "Alexa, liga o Bloqueio do PC" |
| `suspend` | Suspende o PC | "Alexa, liga o Descanso do PC" |

O "Som do PC" (mudo) existe sempre. Os comandos de um toque só (app, site, pedido, bloquear, suspender) voltam a
desligado sozinhos logo depois. Um comando novo aparece na Alexa em instantes; se não aparecer, diga "Alexa, descobrir
dispositivos".

Para falar do seu jeito ("Alexa, abre o Spotify"), crie uma rotina no app Alexa: **Mais › Rotinas › +**, quando: **Voz**,
ação: **Casa inteligente** › o comando.

**Tirar.** Tirar um comando faz o PC parar de responder a ele; apague o aparelho no app Alexa também. **"Esquecer o
pareamento"** (`mylinux alexa forget`) tira o PC da Alexa e gera um código novo; apague os aparelhos do PC no app Alexa
também.

Os dados do Matter ficam em `~/.local/share/mylinux/alexa_bridge/`; o registro da ponte, em
`~/.cache/mylinux/alexa_bridge.log`.

## Claude Code

O MyLinux lê as suas sessões do [Claude Code](https://docs.anthropic.com/en/docs/claude-code) para **Trabalho ›
Sessões**, para o **Hoje**, para o módulo **"Uso do Claude"** da barra e para as telas do Claude no celular. Ele também
roda o Claude Code em alguns pedidos do Pedir ao PC.

**1. Instale o Claude Code** e entre na sua conta, seguindo as instruções da Anthropic. O MyLinux procura o Claude Code em
`~/.local/bin/claude` (onde o instalador nativo põe) ou dentro da extensão do VS Code ou do Cursor.

**2. Instale o gancho do MyLinux:**

```bash
mylinux claude install-hook
```

Isso acrescenta os ganchos do MyLinux ao `settings.json` do Claude Code e guarda uma cópia com data do arquivo anterior
ao lado (`settings.json.before-mylinux-…`). O script do gancho é copiado para `~/.local/share/mylinux/claude-hook.py`.
Com o gancho:

- as respostas que você manda do PC ou do celular chegam à sessão no próximo passo dela;
- uma janela de sessão que ficou parada pode ser acordada para ler a sua mensagem (o MyLinux roda uma chamada curta do
  Claude Code sem janela, com o modelo Haiku, para cutucá-la);
- os avisos (luz âmbar e notificação no celular) sabem quando uma sessão espera permissão ou resposta.

`mylinux claude status` mostra se o gancho está ligado em cada pasta de configuração; `mylinux claude remove-hook` tira.

**3. Outras pastas de configuração.** Por padrão o MyLinux usa o `$CLAUDE_CONFIG_DIR` ou o `~/.claude`. Se você roda o
Claude Code com outras pastas de configuração (uma por conta, por exemplo), liste-as em `~/.config/mylinux/claude.json`:

```json
{"config_dirs": ["~/.claude-trabalho", "~/.claude-pessoal"]}
```

Só as pastas que existem contam. Rode `mylinux claude install-hook` de novo depois, para pôr o gancho nelas também.

**4. Uso na barra.** Ligue **"Uso do Claude"** em Visual › Barra. A cada minuto, o serviço em segundo plano soma os
tokens (entrada, saída e criação de cache) da janela de 5 horas atual, lendo as conversas da pasta de configuração
padrão. Em **"Limite da janela (mil tokens)"**, ponha um limite para ver a porcentagem em vez do total.

**5. Luz âmbar.** Em Sessões › **"Avisos"**, ligue **"Acender quando o Claude espera você"** e escolha lâmpadas coloridas
da Casa. **"Testar a luz"** (ou `mylinux claude test-light`) experimenta.

O **Hoje** precisa das pastas dos projetos e de um modelo local; veja [Ollama](#ollama).

## Ollama

O [Ollama](https://ollama.com) roda modelos de linguagem na sua própria máquina. O MyLinux usa em dois lugares:

| Onde | Ajuste | Modelo padrão |
|---|---|---|
| Pedir ao PC ("IA do PC") | Acesso › Pedir e voz › "Endereço do Ollama", "Modelo" | `gemma4:e4b-it-qat` |
| Hoje | Trabalho › Hoje › "Ajustes" › "IA local (Ollama)" | `gemma4:12b-it-qat` |

O endereço padrão é `http://127.0.0.1:11434` (o Ollama neste PC), mas ele pode apontar para outra máquina. Qualquer
modelo que você baixou pode ser escolhido.

Quando o endereço é deste PC e o Ollama não responde, o Pedir ao PC só o liga se houver uma unidade **de usuário** do
systemd para ele (`ollama.service` no `systemctl --user`). Senão, o erro diz para você ligar: `sudo systemctl start
ollama` (o serviço que o instalador do Ollama cria) ou `ollama serve` num terminal. O Hoje não liga o Ollama:
enquanto ele não responde, a página Hoje e o cartão "Para hoje" do Início mostram um aviso com o que fazer.

**Neste PC:**

1. Instale o Ollama seguindo as instruções do site dele.
2. Baixe os modelos: `ollama pull gemma4:e4b-it-qat` e `ollama pull gemma4:12b-it-qat` (ou outros que preferir).
3. Em Hoje › "Ajustes", clique em **"Testar"**. Se faltar o modelo, o MyLinux mostra o comando `ollama pull`.

**Em outra máquina** (um desktop com placa de vídeo maior, por exemplo):

1. Nessa máquina, faça o Ollama escutar na rede, por exemplo com `sudo systemctl edit ollama` e
   `Environment="OLLAMA_HOST=0.0.0.0"`, e reinicie. O Ollama não tem senha: faça isso só numa rede em que você confia.
2. No MyLinux, ponha o endereço `http://<máquina>:11434` nos dois lugares.

Com o Ollama neste PC, o Hoje não lê enquanto um jogo da Steam está aberto, para não disputar a placa de vídeo com o
jogo.

**No terminal:** `mylinux ai status`, `mylinux ai model` (lista os modelos), `mylinux ai model <nome>`,
`mylinux ai search on|off` e `mylinux ai parse "muta o PC"` (mostra o que o modelo faria, sem fazer).

Com a **"IA do PC"** desligada, o Pedir ao PC manda para o Claude Code os pedidos que não resolve sozinho, e ele só abre
apps e sites. Com ela ligada, o Claude Code entra só nos pedidos que precisam de busca na internet, e só se **"Pesquisar
na internet pelo Claude"** estiver ligado.

## Voz com Whisper

O PC pode ouvir o próprio microfone e transformar o que você fala em pedidos, com o
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) rodando no PC. Ele entende português.

1. Instale o `uv`, o instalador de Python que o MyLinux usa para montar o Whisper, por exemplo com `pipx install uv`.
2. Em Acesso › Pedir e voz › **"Voz"**, clique em **"Preparar"** (ou rode `mylinux voice prepare`). O MyLinux cria um
   ambiente Python 3.12 em `~/.local/share/mylinux/voice/venv` e instala o `faster-whisper` nele. Quando o PC tem o
   driver da NVIDIA e o sistema não tem as bibliotecas CUDA, ele instala também o `nvidia-cublas-cu12` e o
   `nvidia-cudnn-cu12` nesse ambiente. O modelo é baixado do Hugging Face na primeira vez que a escuta começa.
3. Ligue **"Ouvir o microfone do PC"** (ou `mylinux voice on`).
4. Fale a palavra de chamada e depois o pedido: "PC, abre o YouTube". "PC" é o padrão; **"Nome da chamada"** (ou
   `mylinux voice name <nome>`) troca por um nome seu (de 2 a 24 letras). Falar só o nome faz o PC esperar alguns
   segundos pelo pedido. "Para de ouvir" desliga.

**"Reconhecimento"** escolhe o modelo:

- **"Preciso"** (`large-v3-turbo`): o melhor; na placa de vídeo responde em bem menos de um segundo, no processador leva
  uns segundos por frase.
- **"Leve"** (`small`): mais rápido no processador, mas erra mais.

Para usar uma placa NVIDIA, o Whisper precisa das bibliotecas cuBLAS do CUDA 12 e do cuDNN 9. O MyLinux usa as que o
"Preparar" instalou no ambiente da voz ou, se não estiverem lá, as do próprio sistema (as que o `ldconfig` conhece). Sem
elas, roda no processador. Se a placa falhar, ele volta para o processador.

O microfone é lido com o `pw-record` (PipeWire), então o GNOME mostra o indicador de microfone enquanto ele ouve. O
registro da escuta fica em `~/.cache/mylinux/voice-listener.log`.

## Gerenciadores de download

Servidores › **Downloads** › **"Adicionar gerenciador"**. Escolha o **"Programa"**, preencha os campos e clique em
**"Testar"** (a resposta é "Conectado. N downloads na lista.") ou em **"Adicionar"**, que também testa antes. Cada
gerenciador pode rodar neste PC ou em outra máquina da rede. Senhas e segredos ficam em
`~/.config/mylinux/downloads.json`, que só o seu usuário lê.

| Programa | "Endereço" (padrão) | Credenciais |
|---|---|---|
| qBittorrent | `http://127.0.0.1:8080` | "Usuário" e "Senha" da interface web |
| Transmission | `http://127.0.0.1:9091` (sem caminho, o MyLinux completa com `/transmission/rpc`) | "Usuário" e "Senha", se a autenticação do RPC estiver ligada |
| aria2 | `http://127.0.0.1:6800/jsonrpc` | "Segredo (rpc-secret)" |

**qBittorrent:** no app, abra **Ferramentas › Opções › Interface de usuário da web (Web UI)**, ligue a interface web,
mantenha ou troque a porta e defina usuário e senha. O `qbittorrent-nox` já vem com ela ligada.

**Transmission:** no app GTK, **Editar › Preferências › Remoto** › "Permitir acesso remoto". No `transmission-daemon`, o
RPC já vem ligado na porta 9091; defina `rpc-username`, `rpc-password` e, para outra máquina, `rpc-whitelist` no
`settings.json` dele (com o daemon parado).

**aria2:** rode com o RPC ligado, por exemplo:

```bash
aria2c --enable-rpc --rpc-secret=escolha-um-segredo --dir ~/Downloads
```

Acrescente `--rpc-listen-all=true` para acessar de outra máquina.

As ações são **"Pausar"**, **"Continuar"** e **"Tirar da lista (os arquivos ficam)"**. O MyLinux nunca apaga arquivos.
**"Tirar este gerenciador"** remove a conexão.

## Servidores do home lab

Servidores › **No ar** › **"Adicionar servidor"** › **"Tipo"**.

### Outro PC com MyLinux

Mostra processador, memória, disco, carga e tempo ligado do outro PC, e deixa bloquear, suspender, reiniciar ou desligar.

1. No **outro** PC, abra Acesso › Celular e ligue **"Deixar o celular controlar este PC"** (e rode o comando do firewall,
   se a página mostrar).
2. **Neste** PC, escolha **"PC com MyLinux"**, digite o endereço do outro PC em **"Endereço do outro PC"** (porta 47380
   se você não disser) e clique em **"Parear"**.
3. O outro PC mostra uma notificação com um código de 6 números. Digite em **"Código de 6 números"** e clique em
   **"Confirmar"**.

Este PC passa a aparecer entre os aparelhos pareados do outro, onde pode ser esquecido. Suspender, reiniciar e desligar
pedem confirmação; só aparecem as ações que a sessão do outro PC permite.

### Servidor SSH

Mostra carga, memória, disco, tempo ligado e, quando há Docker, os contêineres. O MyLinux roda o `ssh` em modo batch,
então o login precisa funcionar **com chave e sem pedir senha**:

```bash
ssh-keygen -t ed25519                  # uma vez, se você não tem chave
ssh-copy-id usuario@servidor.local     # copia a chave para o servidor
ssh usuario@servidor.local             # uma vez, para aceitar a chave do servidor
```

Depois escolha **"Servidor SSH"** e preencha **"Endereço"**, **"Porta"** (22), **"Usuário"** e, se não for a sua chave
padrão, **"Chave SSH (opcional, ex.: ~/.ssh/id_ed25519)"**. Se a chave tem senha, carregue-a no agente SSH (o chaveiro do
GNOME costuma fazer isso ao entrar na sessão).

O MyLinux só lê: `/proc/loadavg`, `/proc/meminfo`, `/proc/uptime`, o `df` da raiz e o `docker ps`. Para os contêineres
aparecerem, o usuário precisa poder rodar o `docker` (normalmente, estando no grupo `docker`).

### Site ou serviço web

Escolha **"Site ou serviço web"**, digite o endereço (`http://` ou `https://`) e o **"Status esperado"** (200 por
padrão). O serviço conta como no ar quando a resposta vem exatamente com esse código; o tempo de resposta aparece junto.
Use um código 3xx para conferir um redirecionamento sem segui-lo.

## O celular

### Parear pelo Wi-Fi

1. No PC: Acesso › **Celular** › ligue **"Deixar o celular controlar este PC"**.
2. Se a página mostrar **"Firewall"**, rode uma vez o comando que ela dá. Ele libera a porta TCP 47380 só para a rede de
   casa, por exemplo:

   ```bash
   sudo ufw allow from 192.168.1.0/24 to any port 47380 proto tcp comment 'MyLinux'
   ```

3. Abra o app no celular. O PC aparece em **"PCs na rede"**: o app procura por mDNS (`_mylinux._tcp`, anunciado pelo
   Avahi) e varrendo a rede local. Se não aparecer, digite o endereço em **"Endereço do PC"** (`ip` ou `ip:porta`).
4. O PC mostra uma notificação com um código de 6 números, que vale 3 minutos. Digite no celular.
5. Confira se a impressão digital que o celular mostra é a mesma de **"Impressão digital"** na página do PC. Se não for,
   não pareie.

O código em si não passa pela rede: o celular prova que conhece o código, amarrado ao certificado do PC. Depois de 5
códigos errados, o pedido é cancelado. Pareado, o celular guarda um token e fixa o certificado do PC; se o certificado
mudar um dia, o app avisa e para. Para desparear, use **"Esquecer"** no PC ou **"Desparear este PC"** no celular.

O celular funciona onde quer que alcance o endereço do PC: no mesmo Wi-Fi ou por uma VPN como o Tailscale (com o
firewall ligado, libere a porta 47380 nessa rede também).

### Pelo cabo USB

O `mylinux phone` (ou o atalho **Celular** na grade de aplicativos) conecta um celular no cabo USB:

1. No celular, ligue a **depuração USB**: Configurações › Sobre o telefone › toque sete vezes em **Número da versão**;
   depois Configurações › Opções do desenvolvedor › **Depuração USB**. Ligue o cabo e permita o PC quando o celular
   perguntar.
2. Instale o `adb` e, para espelhar, o `scrcpy` 3.0 ou mais novo: `sudo apt install adb scrcpy`.
3. Rode `mylinux phone`. Ele:
   - faz o app conversar com o PC pelo cabo (`adb reverse`), então o app funciona até sem Wi-Fi; o app mostra "pelo
     cabo";
   - abre a **Mesa** no celular (um relógio em tela cheia com os controles de música);
   - abre o espelho do celular numa janela chamada "Celular", numa tela virtual separada, com o lançador do app ("Apps
     do celular"), para você usar apps do celular no PC enquanto a Mesa fica no celular.

`mylinux phone --no-mirror` faz os dois primeiros passos, sem o espelho. Com o cabo ligado, o módulo **Celular** da
barra mostra a bateria do celular e tem volume, música, brilho, Não perturbe, Wi-Fi, Bluetooth, tela, Mesa e espelho.

Essas funções aceitam o build de release do app (pacote `io.github.emersonlimaa.mylinux`) ou o de depuração
(`io.github.emersonlimaa.mylinux.debug`); quando os dois estão instalados, usam o de release. Veja o
[README](../../README.pt-BR.md#compilar-e-instalar).

### "Mãos do MyLinux" (acessibilidade)

O app tem um serviço de acessibilidade, **"Mãos do MyLinux"**, com o qual o PC lê a tela do celular, toca, digita,
desliza e volta. Só valem os comandos que o PC manda pelo cabo USB (adb); outros apps do celular não conseguem usá-lo.

Para ligar: no app, **Acesso › "Mãos do MyLinux" › "Ligar"** abre as configurações de acessibilidade do Android; escolha
"Mãos do MyLinux" e ligue. Se o Android deixar a chave cinza (Android 13 em diante, com o app instalado por arquivo),
abra as **Informações do app**, toque em **⋮ › Permitir configurações restritas** e tente de novo.

### Roteiros de automação do celular

Com o celular no cabo e as "Mãos do MyLinux" ligadas, o PC roda roteiros curtos no celular. Escreva e rode os roteiros
na seção **"Roteiros do celular"** da página **Celular** do PC, ou no terminal:

```bash
mylinux phone scripts                          # lista: id, nome e número de passos
mylinux phone scripts show <id>                # os passos de um roteiro
mylinux phone scripts run <id>                 # roda, uma linha por passo; Ctrl+C para
mylinux phone scripts delete <id>
mylinux phone scripts import camera.json       # acrescenta um roteiro de um arquivo JSON
mylinux phone scripts export <id> camera.json  # grava um roteiro em JSON
```

Os roteiros ficam em `~/.config/mylinux/phone/scripts.json` (`{"scripts": [...]}`). O MyLinux não traz nenhum pronto.
Um arquivo exportado ou importado tem um roteiro só, com um nome (até 80 letras) e de 1 a 100 passos; o `id` é opcional
na importação, e um novo é feito a partir do nome quando falta ou já existe:

```json
{
  "id": "camera",
  "name": "Tirar uma foto",
  "steps": [
    {"type": "open_app", "package": "com.android.camera"},
    {"type": "wait_for", "text": "Foto", "timeout": 10},
    {"type": "tap", "description": "Tirar foto"}
  ]
}
```

| `type` do passo | Campos | O que faz |
|---|---|---|
| `open_app` | `package` | Abre o app pelo nome do pacote |
| `tap` | um de `text`, `description`, `resource_id`; `index` opcional (a partir de 0) | Toca no item cujo texto, descrição de acessibilidade ou id de elemento contém o valor; `index` escolhe entre vários. Espera até 5 s ele aparecer |
| `type_text` | `text` | Digita no campo em foco (até 2000 letras) |
| `wait` | `seconds` (de 0,1 a 60) | Faz uma pausa |
| `wait_for` | `text`; `timeout` (de 1 a 60 s, 15 se faltar) | Espera o texto, ou uma descrição que o contenha, aparecer na tela |
| `swipe` | `direction`: `up`, `down`, `left` ou `right` | Desliza pelo meio da tela |
| `back` | | Aperta Voltar |
| `home` | | Vai para a tela inicial |

Os textos valem como foram escritos, sem diferenciar maiúsculas. Os passos rodam na ordem, com uma pausa curta entre
eles. O roteiro para no primeiro passo que falhar e diz qual passo e por quê. **"Parar"** na janela cancela entre um
passo e outro ou durante uma espera; Ctrl+C para o `run` no terminal. Só um roteiro roda por vez, da janela ou do
terminal. Antes de rodar, o MyLinux confere se há um celular no cabo (com a depuração USB permitida), se o app MyLinux
está instalado e se as "Mãos do MyLinux" respondem, e diz o que está faltando.

Os roteiros servem para automatizar toques repetidos em apps que não têm outro jeito de ser comandados. Eles rodam na
tela de verdade do celular, então deixe o celular desbloqueado enquanto um roda.

### Outras funções do celular

- **"Avisos do Claude"** (Acesso): notificação quando uma sessão do Claude espera você. O Android pede a permissão de
  notificações na primeira vez.
- **"Mandar ao PC"**: compartilhe texto ou imagem de qualquer app para a lista da área de transferência do PC.
- **A música da Mesa** comanda também o player do próprio celular depois que você permite o acesso às notificações
  (**"Permitir"**).
- **Preparar um post**: `mylinux phone share video.mp4 --network instagram --caption "texto" --account @nome` (ou
  `--photos a.jpg b.jpg` para um carrossel, `--network tiktok`) copia a mídia para o celular, abre o editor do Instagram
  ou do TikTok com ela e copia a legenda para a área de transferência do celular. Você confere a conta, cola a legenda e
  publica.
