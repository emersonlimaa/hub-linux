# MyLinux

[English](README.md) · **Português (Brasil)**

O MyLinux é uma central para o Ubuntu com GNOME no Wayland. Numa janela só ficam o visual da área de trabalho, o que o
PC está fazendo, a casa inteligente, os servidores do seu home lab e os downloads, as sessões do Claude Code e um app
Android para comandar o PC do sofá.

São três partes que trabalham juntas:

- **O app e o comando `mylinux`** (Python, GTK 4, libadwaita): a janela, a linha de comando e um pequeno serviço em
  segundo plano.
- **Uma extensão do GNOME Shell** para o que precisa rodar dentro do Shell: módulos da barra superior, pastas na dock,
  widgets na área de trabalho, cantos arredondados da tela, fundo vivo, posição das janelas e a área de transferência
  compartilhada.
- **Um app Android** (Kotlin, Jetpack Compose) que conversa com o PC por HTTPS na rede de casa ou pelo cabo USB.

> A interface do app no PC, da extensão e do app no celular é em português, e a escuta de voz do PC entende português.
> Esta documentação existe em português e em inglês.

![A tela Início](docs/images/home.png)

## O que ele faz

Uma barra no pé da janela troca entre as sete áreas e os **Ajustes**. Cada área tem suas seções no alto. Em qualquer
lugar, **Ctrl+K** abre o Pedir ao PC.

### Início

Uma tela com o PC e o seu dia: anéis de processador, placa de vídeo NVIDIA, memória e armazenamento, há quanto tempo o
PC está ligado e a rotina ativa, a música tocando, o ar-condicionado e as luzes, os servidores no ar, as rotinas como
cenas de um clique, as tarefas de hoje e o que está baixando. Quando um servidor cai, aparece um aviso no topo. Dá para
mudar o tamanho de cada cartão.

### PC

- **Monitor**: monitor do sistema com recursos, componentes do computador, aplicativos instalados (deb, Snap e Flatpak)
  com desinstalação, uso do disco e uma aba de limpeza (lixeira, caches, versões antigas de Snap, registros antigos,
  bibliotecas Flatpak sem uso, TRIM do SSD).
- **Status**: os serviços que você acompanha (ligar, desligar, reiniciar, ver o registro), um resumo do computador, as
  atualizações disponíveis e os seus endereços na rede de casa e no Tailscale.
- **Rotinas**: um clique abre um conjunto de apps e sites, cada janela no monitor e no pedaço da tela que você escolheu,
  e ajusta o Não perturbe, o perfil de energia, as luzes e o ar. Ao parar a rotina, esses ajustes voltam ao que eram.
- **Tela**: estilo da barra superior, cantos arredondados, relógio, botões das janelas, ícones da área de trabalho,
  animações e tamanho do texto.
- **Transferência**: o histórico do que você copia, compartilhado entre o PC e o celular.

### Casa

![Casa](docs/images/smarthome.png)

- **Aparelhos**: lâmpadas, tomadas, interruptores, ventiladores e ar-condicionado de uma conta Alexa, do Home Assistant,
  do Philips Hue, do Tuya / Smart Life (na rede local) e de aparelhos simples por webhook. Liga e desliga, brilho, cor,
  tom do branco, temperatura e modo. Os mesmos aparelhos aparecem na barra superior, nas rotinas, no Pedir ao PC e no
  celular, que também adiciona conexões (menos a conta Alexa, que só se conecta pelo PC).
- **Alexa** ("PC na Alexa"): o PC vira aparelhos Matter no app Alexa, por uma ponte que roda no próprio PC. Assim dá para
  dizer "Alexa, desliga o som do PC" ou começar uma rotina pela voz, sem skill na nuvem.

### Trabalho

- **Hoje**: uma lista de tarefas tirada das suas sessões do Claude Code. Um modelo local no Ollama lê cada resposta que
  termina e anota o que falta: abrir o pull request, fazer o deploy, testar, responder. Também mostra os projetos com
  commits esperando o push.
- **Sessões**: o que cada sessão do Claude Code está fazendo, quais esperam você e uma caixa para responder ou mudar o
  rumo de uma sessão pelo PC ou pelo celular. Se quiser, uma lâmpada fica âmbar quando uma sessão precisa de você.

### Servidores

- **No ar**: o seu home lab numa lista só: outros PCs com MyLinux (com bloquear, suspender, reiniciar e desligar),
  máquinas que você acessa por SSH (carga, memória, disco, tempo ligado, contêineres Docker) e verificações HTTP de
  serviços web.
- **Downloads**: qBittorrent, Transmission e aria2, neste PC ou em outro, com pausar, continuar e tirar da lista.

### Visual

![Temas](docs/images/themes.png)

- **Temas**: visuais prontos que mudam cores, barra, dock, widgets e papel de parede de uma vez, com "Voltar ao
  anterior". Salve os seus e compartilhe como arquivo `.zip`.
- **Cores**: cor de destaque e tom do fundo no GTK 4, no GTK 3, no GNOME Shell, nos ícones, nos apps Flatpak e no
  terminal. As cores podem ser escolhidas à mão, vir de uma paleta (Catppuccin, Dracula, Nord, Gruvbox e outras) ou
  sair do papel de parede, no estilo do Material You.
- **Barra e dock**: módulos da barra superior (música com letra sincronizada, recursos, clima, velocidade da rede,
  cafeína, uso do Claude, downloads, jogos da Steam, hoje, casa, bateria do celular) e pastas de apps dentro da dock.
- **Widgets**: relógio, relógios do mundo, calendário, nota, tarefas, cronômetro, música, sistema, clima, usuário, foto
  com forma e texto, em cada monitor.
- **Papéis**: a sua pasta, o Wallhaven e duas coleções, troca automática, imagem recortada numa forma, um papel por
  monitor ("Por monitor") e fundo vivo ("Vivo": animações, animações que seguem a música, vídeos e fotos em 3D).
- **Web apps**: um site vira app, com janela e ícone próprios.

### Acesso

- **Celular**: liga o controle remoto, pareia celulares e mostra os pareados.
- **Pedir e voz**: escreva ou fale o que quer ("abre o YouTube", "muta o PC", "acende a luz da sala") e o PC faz. O
  pedido passa primeiro por regras fixas e depois por um modelo local no Ollama; o Claude Code pode entrar para
  pesquisas na internet. O microfone do PC pode ficar ouvindo uma palavra de chamada, com o Whisper rodando no próprio
  PC. Sem o Ollama e sem o Claude Code, ele ainda abre endereços (`youtube.com`) e apps pelo nome exato, controla a casa
  e faz os comandos fixos (mudo, volume, música, bloquear, suspender, rotinas).

### O app no celular

![O app no celular](docs/images/phone-home.png)

O app Android segue as áreas da janela: Início, PC, Casa, Trabalho, Servidores, Visual e Acesso. Ele também aparece no
menu Compartilhar ("Mandar ao PC"), mostra os avisos do Claude como notificação, tem uma tela de relógio e música em
tela cheia ("Mesa") e um serviço de acessibilidade ("Mãos do MyLinux") com o qual o PC opera o celular pelo cabo USB.
Os roteiros de automação do celular usam esse serviço: listas de passos (abrir um app, tocar, digitar, esperar,
deslizar, voltar, tela inicial) que você escreve em "Roteiros do celular", na página Celular do PC, e roda de lá ou com
`mylinux phone scripts run`.

## No dia a dia

- **Menos caça às configurações**: o que no GNOME costuma pedir várias ferramentas (cores, barra, dock, ícones da área
  de trabalho, papel de parede por monitor) fica numa janela só, e um tema aplicado pode ser desfeito.
- **O trabalho começa num clique**: uma rotina abre o editor, o terminal e os sites certos nos monitores certos e cala as
  notificações até você parar.
- **A casa e o PC no mesmo lugar**: luzes e ar pela barra superior, por rotina, por um pedido escrito ou pelo celular.
- **Tudo à vista**: servidores, serviços, downloads e atualizações sem abrir o terminal.
- **Celular e PC juntos**: copie num e cole no outro; música, volume e energia do PC pelo celular; o celular espelhado
  numa tela à parte pelo cabo.

## Requisitos

- **Ubuntu 26.04 LTS** ou outra distribuição com **GNOME Shell 50** no Wayland (é a versão que a extensão declara).
  Algumas partes contam com o Ubuntu: os temas de cor feitos a partir do Yaru, as opções da Dock do Ubuntu, os ícones
  da área de trabalho e a contagem de atualizações.
- **Python 3.10 ou mais novo** com PyGObject (GTK 4 e libadwaita), Pillow e cryptography, e o **pipx**.

Opcionais, só para as funções que usam:

| Função | Precisa de |
|---|---|
| Entrar na conta Alexa numa janela | `gir1.2-webkit2-4.1` (sem ele, o login abre no navegador e você cola o endereço do fim) |
| Aparelhos Tuya / Smart Life | `pipx inject mylinux tinytuya` |
| O PC no app Alexa | Node.js 20 ou mais novo, com npm, e um Echo compatível com Matter |
| IA local (Pedir ao PC, Hoje) | [Ollama](https://ollama.com), neste PC ou em outro |
| Sessões do Claude, pesquisas, uso do Claude | [Claude Code](https://docs.anthropic.com/en/docs/claude-code) |
| Voz do PC | `uv` (ele instala o Whisper num ambiente à parte) e um microfone; com o driver da NVIDIA instalado, ela roda na placa de vídeo |
| Fotos em 3D (fundo vivo) | `uv` (ele instala o PyTorch e o modelo de profundidade num ambiente à parte, alguns GB) |
| Celular pelo cabo | `adb`, e o `scrcpy` 3.0 ou mais novo para espelhar |
| Vídeo como fundo vivo | `mpv` (e `ffmpeg` para as miniaturas) |
| Cores no GNOME Shell | A extensão User Themes (`gnome-shell-extension-user-theme`) |
| Web apps | Um navegador baseado no Chromium (Chrome, Chromium, Brave, Edge, Vivaldi) |
| Anel da placa de vídeo no Início | `nvidia-smi` |
| Perfil de energia nas rotinas | `power-profiles-daemon` |

## Downloads

Cada versão tem uma página em [Releases](https://github.com/emersonlimaa/hub-linux/releases) com o app Android
(`mylinux-<versão>.apk`) e os pacotes Python (wheel e sdist). O GitHub Actions também compila cada push no `main` e
cada pull request: abra uma execução em [Actions](https://github.com/emersonlimaa/hub-linux/actions) e baixe o APK e
os pacotes dela (ficam 30 dias; é preciso estar logado no GitHub). No PC, instale pela pasta clonada como mostrado
abaixo, para vir junto com os atalhos, a extensão do Shell e o serviço. Se o Android recusar instalar um APK mais novo
por cima de um mais antigo, os dois foram assinados com chaves diferentes: desinstale o app antes.

## Instalação

```bash
sudo apt install git pipx python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 python3-pil python3-cryptography
git clone https://github.com/emersonlimaa/hub-linux.git
cd hub-linux
tools/install-local.sh
```

O `tools/install-local.sh` instala o MyLinux com o `pipx` (usando o PyGObject do sistema), põe os atalhos **MyLinux** e
**Celular** e o ícone, instala e liga a extensão do GNOME Shell e liga o serviço em segundo plano (`mylinux.service`, uma
unidade de usuário do systemd) quando alguma função precisa dele. Num sistema novo, o `pipx` avisa que o `~/.local/bin`
não está no PATH: pode ignorar, porque o Ubuntu põe essa pasta no PATH quando você entra na sessão, e o comando
`mylinux` passa a funcionar depois do próximo passo.

**Saia e entre na sessão uma vez** depois da primeira instalação: o GNOME Shell só carrega uma extensão nova quando a
sessão começa. Nas atualizações seguintes, o código da extensão é trocado com a sessão aberta.

Depois é só abrir o **MyLinux** na grade de aplicativos ou rodar `mylinux`. O `mylinux gui <página>` abre direto numa
página, como `mylinux gui smarthome`.

**Opcional:** a página Monitor sabe remover pacotes, limpar caches e registros do sistema, rodar o TRIM e ler os pentes
de memória. Essas ações passam por um pequeno ajudante que pertence ao root e por uma ação do polkit. Na pasta que você
clonou, instale os dois com:

```bash
sudo tools/install-helper.sh
```

Sem o ajudante, esses botões explicam como instalar. O resto funciona sem root.

### Configurar com o Claude Code

Se você usa o [Claude Code](https://docs.anthropic.com/en/docs/claude-code), abra no terminal e cole o prompt abaixo.
Ele instala o MyLinux junto com você e depois ajuda a conectar o que você quiser, um passo de cada vez, pedindo
licença antes de qualquer comando com `sudo`.

```text
Instale e configure o MyLinux (https://github.com/emersonlimaa/hub-linux) neste computador, passo a passo, comigo.

1. Confira se este computador usa GNOME com Wayland e me diga a versão do GNOME Shell. Se não for o GNOME Shell 50,
   me avise o que pode não funcionar antes de continuar.
2. Instale com apt os requisitos das seções "Requisitos" e "Instalação" do README.pt-BR.md. Me mostre o comando e
   peça licença antes de rodar qualquer coisa com sudo.
3. Clone o repositório em ~/hub-linux (ou atualize com git pull, se já existir) e rode tools/install-local.sh.
   Se algo der erro, leia a mensagem, me explique e corrija.
4. Me peça para sair e entrar de novo na sessão uma vez, para o GNOME carregar a extensão do MyLinux, e espere eu
   avisar que voltei.
5. Confira se está funcionando: rode `mylinux status` e abra o MyLinux com `mylinux`.
6. Me pergunte quais destes eu quero e configure só esses, um de cada vez, seguindo docs/pt-BR/integrations.md:
   aparelhos da casa (conta Alexa, Home Assistant, Philips Hue, Tuya / Smart Life, webhook), o Ollama para o
   "Pedir ao PC" e o "Hoje", o gancho do Claude Code (`mylinux claude install-hook`), gerenciadores de download
   (qBittorrent, Transmission, aria2), servidores do home lab (outro PC com MyLinux, SSH, serviços web), o ajudante
   opcional do Monitor (`sudo tools/install-helper.sh`) e o pareamento do app Android.
7. Nunca digite minhas senhas ou tokens por mim e nunca mude nada fora do MyLinux sem me perguntar antes.
   No fim, resuma o que ficou instalado e o que ainda é opcional.
```

### Atualizar

```bash
git pull
tools/install-local.sh
```

Feche a janela do MyLinux antes de atualizar, ou abra de novo depois, para ela rodar a versão nova. Se você instalou o
ajudante do Monitor, rode `sudo tools/install-helper.sh` de novo a cada atualização, para ele acompanhar a versão nova.
Só é preciso sair e entrar de novo se o carregador da extensão mudou; o MyLinux avisa quando for o caso.

### Desinstalar

Antes, desfaça o que mudou (Cores › "Restaurar", Temas › "Voltar ao anterior"). Depois, na pasta que você clonou:

```bash
sudo tools/install-helper.sh --remove
mylinux service uninstall
gnome-extensions uninstall mylinux@emersonlimaa.github.io
pipx uninstall mylinux
rm ~/.local/share/applications/io.github.emersonlimaa.MyLinux*.desktop
rm ~/.local/share/icons/hicolor/*/apps/mylinux.png
rm -r ~/.config/mylinux ~/.local/share/mylinux ~/.cache/mylinux
dconf reset -f /org/gnome/shell/extensions/mylinux/
```

Pastas da dock, web apps e atalhos de rotinas são arquivos `.desktop` que começam com `mylinux-` em
`~/.local/share/applications`. Apague-os pelo app antes de desinstalar, ou apague esses arquivos.

## O app Android

### Compilar e instalar

Um APK pronto fica na página de [Releases](https://github.com/emersonlimaa/hub-linux/releases) (veja
[Downloads](#downloads)). Para compilar você mesmo, precisa do JDK 17 e do Android SDK (com a plataforma 37), com o
`ANDROID_HOME` definido ou o `sdk.dir` em `android/local.properties`.

```bash
cd android
./gradlew :app:assembleRelease
adb install -r app/build/outputs/apk/release/app-release.apk
```

O app roda no Android 8.0 ou mais novo. Sem o arquivo `~/.android/mylinux-signing.properties` (com `storeFile`,
`storePassword`, `keyAlias` e `keyPassword`), o APK de release sai assinado com a sua chave de depuração local, o que
basta para o seu próprio celular. O build de depuração (`./gradlew :app:assembleDebug`) tem um id de pacote próprio,
que termina em `.debug`, então pode ficar instalado junto com o de release. As funções pelo cabo (Mesa, espelho,
serviço de acessibilidade, roteiros do celular) funcionam com qualquer um dos dois e usam o de release quando os dois
estão instalados.

### Parear o celular

1. No PC, abra **Acesso › Celular** e ligue **"Deixar o celular controlar este PC"**.
2. Se a página mostrar a linha **Firewall**, rode uma vez o comando `ufw` que ela dá (ele libera a porta TCP 47380 só
   para a rede de casa).
3. No celular, toque no PC em **"PCs na rede"** ou digite o endereço dele em **"Endereço do PC"**.
4. O PC mostra uma notificação com um código de 6 números, que vale 3 minutos. Digite no celular e confira se a
   impressão digital que o celular mostra é a mesma da linha **"Impressão digital"** no PC.

Depois disso o celular acha o PC sozinho, mesmo se o endereço dele mudar. Com o celular no cabo USB, o `mylinux phone`
também faz o app passar pelo cabo. Veja [Integrações › O celular](docs/pt-BR/integrations.md#o-celular).

## Privacidade

O MyLinux não tem conta nem telemetria. Configurações e dados ficam em `~/.config/mylinux`, `~/.local/share/mylinux` e
`~/.cache/mylinux`. Senhas, tokens e chaves que você digita (conexões da casa, gerenciadores de download, servidores)
ficam em arquivos que só o seu usuário lê (modo 0600). Dos celulares pareados, o PC guarda só um hash de cada token.

O **histórico da área de transferência** (PC › Transferência) fica desligado até você ligar. Ligado, o que você copia
no PC fica em `~/.local/share/mylinux/transfer`, até 100 itens, e só vai para os celulares pareados.

O **controle remoto** fica desligado até você ligar. Ligado, ele escuta na porta TCP 47380 com TLS (um certificado
próprio, que o celular fixa no pareamento), se anuncia na rede de casa por mDNS e só responde a celulares pareados.

**O que vai para a internet, e quando:**

| Quando | Para onde |
|---|---|
| Clima na barra, nos widgets e nos temas | Open-Meteo (sem chave) |
| Letra sincronizada da música | lrclib.net |
| Capa do álbum | O endereço da imagem que o player informa |
| Aba "On-line" dos papéis de parede | Wallhaven e GitHub (raw.githubusercontent.com) |
| Criar um web app | O serviço de favicons do Google, para o ícone do site |
| Conta Alexa | A Amazon, para entrar e para ler e comandar os seus aparelhos |
| Procurar a ponte Hue | O serviço de descoberta da Philips Hue, só se ela não aparecer na rede de casa |
| Pedir ao PC com o Claude, sessões do Claude | O Claude Code, com o seu próprio login do Claude |
| Preparar a voz do PC | Os downloads do `uv` (o Python 3.12, se faltar, o pacote do Whisper e, com driver da NVIDIA, as bibliotecas CUDA, do PyPI) e o Hugging Face (o modelo), uma vez |
| Preparar as fotos em 3D | Os downloads do `uv` (o Python 3.12, se faltar, o PyTorch e o Transformers, do PyPI) e o Hugging Face (o modelo Depth Anything), uma vez |
| Preparar a ponte da Alexa | O registro do npm, uma vez |

Home Assistant, Hue, Tuya, webhooks, Ollama, gerenciadores de download e servidores só são acessados nos endereços que
você digita, em geral dentro da sua rede. No celular, **"Falar o pedido"** usa o reconhecimento de voz do próprio
Android.

## Documentação

- [Guia de uso](docs/pt-BR/user-guide.md): cada área e página, com dicas, e uma seção para quem vem do Windows ou do
  macOS.
- [Integrações](docs/pt-BR/integrations.md): passo a passo da Alexa, Home Assistant, Hue, Tuya, webhooks, Claude Code,
  Ollama, voz, gerenciadores de download, servidores e do celular.
- [Arquitetura](docs/pt-BR/architecture.md): para quem quer contribuir.

## Licença

[PolyForm Noncommercial 1.0.0](LICENSE). Você pode usar, estudar, modificar e compartilhar o MyLinux para qualquer
fim não comercial: uso pessoal, projetos por hobby, pesquisa, ensino e instituições sem fins lucrativos.
O uso comercial não é permitido: vender, incluir num produto ou serviço pago ou usar para ganhar dinheiro.

A fonte Plus Jakarta Sans que vem junto mantém a licença dela (SIL Open Font License 1.1), e as dependências npm da
ponte Matter mantêm as delas.
