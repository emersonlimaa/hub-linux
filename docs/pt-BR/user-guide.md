# Guia de uso do MyLinux

[English](../en/user-guide.md)

Este guia passa por todas as áreas e páginas do MyLinux. O que precisa de conta, aparelho ou programa de fora está
explicado em [Integrações](integrations.md).

- [Como a janela funciona](#como-a-janela-funciona)
- [Início](#início)
- [PC](#pc): Monitor, Status, Rotinas, Tela, Transferência
- [Casa](#casa): Aparelhos, Alexa
- [Trabalho](#trabalho): Hoje, Sessões
- [Servidores](#servidores): No ar, Downloads
- [Visual](#visual): Temas, Cores, Barra e dock, Widgets, Papéis, Web apps
- [Acesso](#acesso): Celular, Pedir e voz
- [O app no celular](#o-app-no-celular)
- [Linha de comando](#linha-de-comando)
- [Para quem vem do Windows ou do macOS](#para-quem-vem-do-windows-ou-do-macos)
- [Dicas](#dicas)

## Como a janela funciona

Uma barra flutuante no pé da janela traz as áreas: **Início**, **PC**, **Casa**, **Trabalho**, **Servidores**,
**Visual** e **Acesso**, e no fim os **Ajustes**. O botão de Trabalho mostra quantas sessões do Claude esperam você.
Com a janela mais estreita que 1120 pixels, só a área aberta mantém o nome; as outras ficam só com o ícone.

No alto ficam o título da área e as suas seções, como botões, e à direita:

- o resumo do PC ("O PC agora"), que abre a página Status;
- **"Pedir…"**, que abre a caixa de pedidos. **Ctrl+K** faz o mesmo de qualquer lugar da janela.

Os **Ajustes** mexem só na janela do MyLinux: **"Tema"** ("Do sistema", "Escuro", "Claro") e **"Cor de destaque"**.
Ali também ficam o botão para mudar o tamanho dos cartões do Início e a versão.

As páginas que dependem da extensão do GNOME Shell mostram um aviso quando ela falta, está desligada ou espera você sair
e entrar na sessão, com o botão que resolve ("Instalar", "Ligar", "Sair da sessão").

Algumas funções seguem rodando com a janela fechada: o serviço em segundo plano (`mylinux.service`) liga sozinho quando
alguma função precisa dele, como o controle remoto, a ponte da Alexa, a troca automática de papel de parede, as cores que
seguem o papel de parede ou a lista do Hoje.

Toda página abre direto com `mylinux gui <id>`:

| Área | Seção | id |
|---|---|---|
| Início | | `home` |
| PC | Monitor, Status, Rotinas, Tela, Transferência | `monitor`, `status`, `routines`, `screen`, `transfer` |
| Casa | Aparelhos, Alexa | `smarthome`, `alexa_bridge` |
| Trabalho | Hoje, Sessões | `today`, `claude` |
| Servidores | No ar, Downloads | `servers`, `downloads` |
| Visual | Temas, Cores, Barra, Dock, Widgets, Galeria, Por monitor, Vivo, Web apps | `looks`, `theme`, `bar`, `dock`, `widgets`, `wallpapers`, `mural`, `aura`, `webapps` |
| Acesso | Celular, Pedir e voz | `remote`, `ask` |

## Início

![Início](../images/home.png)

A primeira tela junta, em cartões, o que o MyLinux já sabe:

- **"Precisa de você"**: aparece só quando um servidor de Servidores cai, com **"Ver o servidor"**.
- A **barra de pedidos** ("Peça ao PC ou à casa…"), com um botão de microfone que liga a escuta do PC.
- **PC**: anéis do processador, da placa de vídeo NVIDIA (quando há `nvidia-smi`), da memória e do armazenamento, há
  quanto tempo o PC está ligado, a rotina ativa e os botões de bloquear, suspender, reiniciar e desligar. Suspender,
  reiniciar e desligar pedem um segundo clique em poucos segundos.
- **"Tocando no PC"**: capa, anterior, tocar ou pausar, próxima, mudo e volume, para qualquer player com MPRIS (Spotify,
  navegador, Rhythmbox…).
- **Casa**: o ar-condicionado ("Ar") e cada luz. Um clique acende ou apaga; o menu abre o brilho e a cor. Sem
  nenhum aparelho, o cartão mostra **"Adicionar dispositivo"** (ou **"Abrir a Casa"**, se já houver uma conexão).
- **"Servidores"**, **"Cenas"** (até quatro rotinas, com começar e parar), **"Para hoje"** (as primeiras tarefas do
  Hoje) e **"Baixando"** (só enquanto algo baixa).

**Tamanho dos cartões:** clique em **"Editar"** no alto e escolha **"Pequeno"**, **"Médio"**, **"Grande"** ou
**"Inteiro"** em cada cartão. **"Pronto"** termina e **"Voltar ao padrão"** desfaz tudo. O aviso e a barra de pedidos
ocupam sempre a largura toda.

## PC

### Monitor

Um monitor do sistema em cinco abas. **F5** ou **Ctrl+R** atualiza.

- **"Recursos"**: processador e cada núcleo, memória e swap, discos, rede e dados do sistema. A lista "Quem está
  consumindo agora" deixa encerrar programas seus.
- **"Componentes"**: as peças do PC, com um botão que copia a lista inteira. Ler os pentes de memória pede a sua senha.
- **"Aplicativos"**: tudo o que está instalado, filtrado por aplicativos, todos os pacotes, Snap, Flatpak ou componentes
  do sistema, por tamanho ou nome, com desinstalar. O que é parte do sistema não pode ser removido.
- **"Disco"**: o que ocupa espaço na pasta pessoal, num disco ou numa pasta que você escolher.
- **"Limpeza"**: lixeira, miniaturas de imagens, caches de aplicativos, instaladores já usados, dependências sem uso,
  versões antigas de Snap, registros antigos do sistema (ficam 200 MB), relatórios de falhas e bibliotecas Flatpak sem
  uso, cada um com o tamanho. **"Otimizar o SSD agora"** roda o TRIM.

O que mexe no sistema (remover pacotes, limpeza do sistema, TRIM, pentes de memória, ler pastas do sistema) pede a sua
senha pelo polkit e precisa do ajudante, instalado com `sudo tools/install-helper.sh` na pasta que você clonou. Rode de
novo depois de atualizar o MyLinux; `sudo tools/install-helper.sh --remove` tira o ajudante. Sem ele, esses botões
explicam como instalar.

### Status

Um painel ao vivo, atualizado a cada poucos segundos enquanto está à vista:

- **"Agora"**: a rotina ativa (com **"Parar"**), o estado da extensão do MyLinux e quantos celulares estão pareados.
- **"Serviços"**: os serviços do systemd que você acompanha, com o estado e desde quando. Ligue, desligue e reinicie,
  abra a página quando a descrição traz um endereço, veja o registro ("Ver registro") ou tire da lista. O **+**
  acrescenta serviços do usuário ou do sistema; os do sistema pedem a sua senha. De início a lista traz os serviços
  conhecidos que existem no PC (como Docker, Ollama, Tailscale, SSH, Syncthing, Jellyfin).
- **"Computador"**: processador e temperatura, memória, disco do sistema, tempo ligado com o menu de energia e as
  atualizações disponíveis, com atalho para o Atualizador de Programas.
- **"Rede"**: se há internet e os seus endereços na rede de casa e no Tailscale, cada um com copiar.

`mylinux status` mostra o mesmo resumo no terminal.

### Rotinas

Uma rotina abre o que você precisa num momento e devolve o PC como estava quando você para. Comece por um modelo ("Modo
gamer", "Cinema", "Dormir", "Trabalho", "Estudo") ou do zero ("Em branco").

Cada rotina tem nome, ícone e cor, e uma lista do que abrir:

- **"App"**: qualquer app instalado, se quiser com uma pasta ou arquivo. No Cursor e no VS Code existe **"Abrir o
  Claude junto"**.
- **"Sites no navegador"**: um site por linha, no navegador padrão ou num escolhido, num perfil do navegador (família
  Chromium) e, se quiser, cada site como janela de app.
- **"Comando"**: um comando do shell.

Em cada item, **"Onde a janela fica"** escolhe o monitor e o pedaço da tela (inteira, metades, terços, quartos). O
MyLinux espera a janela abrir e a coloca no lugar, o que precisa da extensão do Shell.

**"Ao começar"** pode ligar o Não perturbe e mudar o perfil de energia. **"Luzes e ar"** acerta as luzes (acesa,
apagada, brilho, cor ou branco) e o ar-condicionado (ligado, temperatura, modo). **"Atalho na grade de aplicativos"**
põe a rotina na grade de apps, com uma ação no botão direito para parar.

**Parar** a rotina devolve o Não perturbe, o perfil de energia e as luzes e o ar que ela mexeu. Ela não fecha apps nem
janelas. Começar outra rotina para a ativa antes.

No terminal: `mylinux routine list`, `mylinux routine start <id ou nome>`, `mylinux routine stop`.

### Tela

- **"Barra superior"**: estilo ("Padrão do Ubuntu", na cor do tema, transparente, flutuante ou vidro, que desfoca o
  que está atrás), opacidade do fundo, segundos, dia da semana e data no relógio, porcentagem da bateria e canto ativo.
- **"Cantos da tela"**: cantos arredondados, o tamanho deles e se somem em tela cheia.
- **"Janelas"**: a posição dos botões das janelas, abrir janelas novas no centro, animações.
- **"Área de trabalho"** (quando os ícones da área de trabalho do Ubuntu estão instalados): tamanho dos ícones e mostrar
  a pasta pessoal, a lixeira e os discos.
- **"Texto"**: tamanho do texto.

### Transferência

Ligue **"Guardar o que eu copio no PC"** (vem desligado) e tudo o que você copia (texto e imagem) entra numa lista
compartilhada com o celular pareado. Da lista dá para copiar de novo, apagar um item ou limpar tudo nos dois lados. Senhas copiadas de
gerenciadores de senha e arquivos copiados no Arquivos nunca são guardados. A lista guarda até 100 itens. Precisa da
extensão do Shell.

No celular, a área PC tem **"Mandar o que copiei"** e a opção de mandar sozinho tudo o que você copiar.

## Casa

### Aparelhos

![Casa](../images/smarthome.png)

A página lista as lâmpadas, tomadas, interruptores, ventiladores e aparelhos de ar-condicionado de todas as conexões,
com as luzes primeiro. Cada aparelho mostra o que ele aceita: liga e desliga, brilho, cor (da paleta ou qualquer uma),
tom do branco, temperatura e modo, no caso do ar.

Em **"Conexões"** ficam as contas e os aparelhos ligados ao MyLinux. **"Adicionar dispositivo"** abre a janela para
conectar um:

![Adicionar dispositivo](../images/add-device.png)

| Tipo | O que você precisa |
|---|---|
| **Conta Alexa** | Entrar na sua conta da Amazon |
| **Home Assistant** | O endereço e um token de acesso de longa duração |
| **Philips Hue** | O IP da ponte (no PC há um botão de busca) e apertar o botão da ponte |
| **Tuya / Smart Life** | ID do dispositivo, IP, chave local e versão do protocolo, um aparelho por vez |
| **Webhook** | Os endereços que ligam e desligam o aparelho e, se houver, um que diz o estado |

Cada conexão pode ser removida; a conta Alexa também tem sair e entrar de novo. O passo a passo de cada tipo está em
[Integrações](integrations.md#casa-inteligente).

No celular, Casa › "Conexões" › **"Adicionar"** abre o mesmo **"Adicionar dispositivo"**, com os tipos e os campos que o
PC oferece, e lá também dá para remover cada conexão. As diferenças:

- A conta Alexa não entra pelo celular. Ao escolhê-la, o celular mostra "Entre na conta Alexa pelo MyLinux no PC",
  porque a página de login da Amazon abre no PC.
- O Hue não tem busca na rede pelo celular: digite o IP da ponte.
- O que você digita vai para o PC e fica guardado só nele. Senhas, tokens e chaves nunca voltam para o celular.

Os mesmos aparelhos aparecem:

- no módulo **Casa** da barra superior (liga, desliga, brilho, temperatura e modo pelo menu);
- nas **rotinas** ("Luzes e ar");
- no **Pedir ao PC** ("acende a luz da sala", "deixa a luz do quarto em 30%", "põe o ar em 22 graus");
- no **app do celular**;
- no terminal: `mylinux smarthome list`, `mylinux smarthome on "luz da sala"`, `mylinux smarthome brightness "luz da
  sala" 40`, `mylinux smarthome color "luz da sala" blue`, `mylinux smarthome white "luz da sala" warm_white`. Um
  pedaço do nome basta.

### Alexa (PC na Alexa)

Esta página faz o caminho inverso da anterior: o PC aparece como aparelhos no app Alexa, e um Echo passa a comandá-lo.
Uma pequena ponte Matter roda no próprio PC, sem skill na nuvem.

Ligue **"Deixar a Alexa controlar o PC"**. Na primeira vez o MyLinux prepara a ponte (precisa do Node.js 20 ou mais novo
e baixa uns 150 MB do npm). Depois é parear no app Alexa com o QR ou o código de 11 números da página. Os detalhes estão
em [Integrações › Alexa → PC](integrations.md#alexa--pc-ponte-matter).

Cada comando vira um aparelho na Alexa:

| Comando | Você fala |
|---|---|
| "Som do PC" (sempre existe) | "Alexa, desliga o Som do PC" (muta) |
| Volume | "Alexa, coloca o Volume do PC em 30%" |
| Música | "Alexa, liga a Música do PC" (toca ou pausa) |
| Uma rotina | "Alexa, liga o Modo gamer" / "desliga" para |
| Abrir um app ou site, bloquear a tela, suspender, um pedido escrito | "Alexa, liga o \<nome\>" |

**"Novo comando"** cria comandos: uma rotina, um app, um site, um pedido do Pedir ao PC, volume, música, bloquear ou
suspender. A Alexa só entende ligar, desligar e porcentagem, por isso cada comando tem um nome próprio. Para falar de
outro jeito, crie uma rotina no app Alexa que liga um desses aparelhos.

## Trabalho

### Hoje

![Hoje](../images/today.png)

O Hoje transforma as suas sessões do Claude Code numa lista de tarefas. A cada dois minutos, o serviço em segundo plano
lê as últimas respostas nas pastas de projeto que você escolheu e manda cada resposta que terminou para um modelo local
no Ollama, que anota o que ainda falta: abrir o pull request, fazer o merge, o deploy, testar a versão nova, publicar,
responder a uma pergunta. O que depende de outra pessoa vai para "Esperando outra pessoa".

A página mostra:

- **"Esperando você"**: perguntas que uma sessão deixou para você.
- **"Esperando o seu ok"**: projetos com commits que ainda não foram para o remoto.
- as tarefas por projeto, as novas de hoje e o que foi resolvido ou feito hoje.

Cada tarefa pode ser marcada como **"Feita"**, dispensada ou copiada como comando, quando é um. **"Ler as conversas
agora"** lê na hora.

Em **"Ajustes"** escolha as pastas dos projetos, o endereço e o modelo do Ollama (com **"Testar"**) e palavras para
esconder da lista, da barra e do celular. Veja [Integrações › Ollama](integrations.md#ollama).

Quando o Ollama não responde no **"Endereço do Ollama"** (ou não está instalado neste PC), o alto da página e o cartão
**"Para hoje"** do Início avisam que a lista de tarefas precisa dele: instale o Ollama ou aponte o endereço para outro
PC. Os commits sem push continuam aparecendo.

O Hoje também aparece no módulo **Hoje** da barra superior e no celular. No terminal: `mylinux today`, `mylinux today
collect`, `mylinux today done <id>`.

### Sessões

![Sessões](../images/claude.png)

Lista as sessões do Claude Code: **"Esperando você"**, **"Trabalhando agora"** e **"Rodadas que terminaram"** (rodadas
sem janela, com `claude -p`, guardadas por 24 horas). Abra uma para ler a conversa e:

- **"Responder"** (Ctrl+Enter) manda uma mensagem que a sessão recebe no próximo passo;
- **"Mandar seguir para outra coisa"** pede que ela largue o que está fazendo e passe para a sua mensagem.

Se a janela ficou parada, o MyLinux consegue acordá-la para entregar a mensagem, e rodadas sem janela que terminaram
podem continuar. Isso precisa do gancho do MyLinux no Claude Code: `mylinux claude install-hook`.

**"Avisos"** liga a luz âmbar: as lâmpadas coloridas que você escolher em Casa ficam âmbar enquanto uma sessão espera a
sua permissão ou resposta, e voltam como estavam depois. **"Testar a luz"** acende por 4 segundos. O app do celular
também pode mostrar uma notificação. A configuração está em [Integrações › Claude Code](integrations.md#claude-code).

## Servidores

### No ar

![Servidores](../images/servers.png)

O seu home lab numa lista, atualizada a cada 30 segundos. **"Adicionar servidor"** oferece três tipos:

- **"PC com MyLinux"**: outro PC com o MyLinux e o controle remoto ligado, pareado com um código de 6 números, como um
  celular. Mostra processador, memória, disco, carga e tempo ligado, e deixa bloquear, suspender, reiniciar ou desligar
  (com confirmação).
- **"Servidor SSH"**: qualquer máquina que você acessa com chave SSH. Mostra carga, memória, disco, tempo ligado e os
  contêineres Docker.
- **"Site ou serviço web"**: um endereço HTTP ou HTTPS e o código de status que quer dizer "no ar".

Clique num servidor para ver os detalhes. **"Remover servidor"** só tira da lista. Quando um servidor cai, o Início
mostra o cartão "Precisa de você". A configuração está em [Integrações › Servidores do home lab](integrations.md#servidores-do-home-lab).

### Downloads

![Downloads](../images/downloads.png)

Mostra os downloads do **qBittorrent**, do **Transmission** e do **aria2**, neste PC ou em outro da rede: **"Baixando"**,
**"Na fila"** e **"Terminados"**, com progresso, velocidade e quanto falta. Cada item pode ser pausado, continuado ou
tirado da lista (os arquivos ficam). **"Abrir a pasta"** funciona quando a pasta está neste PC.

**"Adicionar gerenciador"** conecta um programa; veja [Integrações › Gerenciadores de download](integrations.md#gerenciadores-de-download).
O módulo **Downloads** da barra mostra quantos estão baixando e a velocidade, e some quando nada baixa.

## Visual

### Temas

![Temas](../images/themes.png)

Um tema muda várias coisas de uma vez. Abra um para escolher o que aplicar: **"Cores"**, **"Barra superior e janelas"**,
**"Dock"**, **"Widgets"** e **"Papel de parede"** (temas com widget de clima também pedem a cidade).

- **"Temas prontos"**: Mac, Oceano, Material, Meia-noite e Estúdio, e **"Padrão do Ubuntu"** para voltar ao original.
  Os temas desenham o próprio papel de parede; nada é copiado de outros sistemas.
- **"Voltar ao anterior"** desfaz o último tema: antes de aplicar, o MyLinux guarda as cores, a barra, a dock, as
  janelas, os cantos, os widgets e o papel de parede.
- **"Seus temas"**: **"Salvar o visual atual"** guarda o que está na tela como um tema, com a posição exata dos widgets
  e os papéis de cada monitor. Os seus temas podem ser exportados num `.zip` e importados em outro PC.

### Cores

Escolha as cores e clique em **"Aplicar"**. **"Restaurar"** volta ao padrão do Ubuntu.

- **"Paletas prontas"**: Ubuntu, Uva, Oceano, Meia-noite, Floresta, Menta, Âmbar, Vinho, Rosa, Grafite, Catppuccin,
  Dracula, Everforest, Gruvbox, Nord, One Dark, Rosé Pine e Tokyo Night.
- **"Cores do papel de parede"**: com **"Seguir o papel de parede"**, as cores saem do papel de parede e acompanham cada
  troca, como no Material You. **"Estilo das cores"** escolhe o esquema (Automático, Tonal, Vibrante, Expressivo, Fiel à
  imagem, Conteúdo, Salada de frutas, Arco-íris, Neutro, Monocromático) e **"Cor de partida"**, uma das cores principais
  da imagem.
- **"Cores"**: cor de destaque, tom do fundo e intensidade do tom, e o modo escuro.
- **"Onde aplicar"**: apps GTK 4 e libadwaita, apps GTK 3, GNOME Shell (precisa da extensão User Themes), ícones e cor
  do sistema, apps Flatpak e o terminal (Ptyxis).

Os apps GTK 4 pegam as cores novas ao reabrir; GTK 3, Shell e ícones mudam na hora. O claro e o escuro ganham cada um a
sua versão, e o serviço em segundo plano troca quando o modo muda.

No terminal: `mylinux theme presets`, `mylinux theme apply --preset nord`, `mylinux theme apply --accent '#2ec27e'
--tone '#2190a4' --amount 20`, `mylinux theme apply --wallpaper --variant vibrant`, `mylinux theme reset`.

### Barra e dock

**"Barra"** (barra superior): ligue os módulos, escolha onde ficam (esquerda, centro ao lado do relógio, direita) e a
ordem.

| Módulo | Mostra |
|---|---|
| "Música" | A música tocando, com a letra sincronizada na barra ou no menu |
| "Recursos" | Processador, memória e temperatura do processador |
| "Clima" | A temperatura agora e a previsão no menu |
| "Rede" | Velocidade de download e upload |
| "Cafeína" | Um clique impede a tela de apagar e o PC de suspender |
| "Uso do Claude" | Tokens do Claude Code na janela de 5 horas, ou a porcentagem de um limite que você define |
| "Downloads" | Quantos downloads estão em andamento e a velocidade |
| "Jogos" | O jogo da Steam aberto e os downloads da Steam; os jogos recentes no menu |
| "Hoje" | Quantas tarefas há no Hoje; o menu lista e marca feito |
| "Casa" | Luzes, tomadas e ar-condicionado, comandados pelo menu |
| "Celular" | A bateria do celular no cabo; volume, música, brilho, Não perturbe, Wi-Fi, Bluetooth e espelho no menu |

**"Dock"**:

- **"Pastas"**: junte apps numa pasta que fica na dock. O clique abre um menu com os apps. Escolha se os apps saem da
  dock ao entrar na pasta.
- **"Aparência"** (com a Dock do Ubuntu): posição, tamanho dos ícones, quando aparece, borda toda, fundo e opacidade,
  o que o clique faz, lixeira e discos na dock, botão de aplicativos no começo, dock em todas as telas.

### Widgets

Acrescente widgets pelo **+**: **"Relógio"**, **"Relógios do mundo"**, **"Calendário"**, **"Nota"**, **"Tarefas"**,
**"Cronômetro"** (pomodoro, cronômetro ou contagem regressiva), **"Música"** (com letra), **"Sistema"**, **"Clima"**,
**"Usuário"**, **"Foto"** (numa forma: círculo, flor, coração e outras) e **"Texto"**.

Posicione no mapa das telas ou com as setas de posição rápida, escolha o estilo ("Cores do tema", escuro, claro, vidro
ou só o conteúdo) e o tamanho. Com **"Travar no lugar"** desligado, também dá para arrastar na própria área de trabalho.
As tarefas são a mesma lista de "Tarefas" do celular.

### Papéis

![Papéis de parede](../images/wallpapers.png)

A **"Galeria"** tem quatro abas:

- **"Meus"**: as imagens da sua pasta de papéis de parede (por padrão, "Papéis de parede" dentro de Imagens). Um clique
  põe em todas as telas.
- **"On-line"**: Wallhaven (mais populares, aleatórios, mais novos ou busca em inglês; só imagens seguras) e duas
  coleções do GitHub. O clique baixa a imagem para a sua pasta e aplica.
- **"Automático"**: troca o papel de parede a cada N minutos, em ordem aleatória ou de nome.
- **"Com forma"**: uma imagem recortada numa forma, centralizada sobre uma cor tirada dela.

**"Por monitor"**: clique em cada tela no mapa e escolha a imagem; o MyLinux monta tudo num papel de parede só, que se
estende pelas telas. **"Refazer ao mudar o arranjo de telas"** refaz quando você liga ou muda os monitores. No terminal:
`mylinux mural status`, `mylinux mural set DP-1 ~/Imagens/a.jpg`, `mylinux mural apply`.

**"Vivo"** (fundo vivo), desenhado pela extensão do Shell:

- **"Animados"**: animações que seguem o mouse (Aurora, Horizonte, Partículas, Céu do dia, Ondas).
- **"Música"**: animações que reagem ao som que toca (Aurora sonora, Pulso). O GNOME mostra o ícone de gravação enquanto
  ouve.
- **"Vídeos"**: os seus vídeos, tocados pelo `mpv`.
- **"Fotos em 3D"**: uma foto com profundidade que se mexe com o mouse. A profundidade sai do modelo Depth Anything V2
  Small, rodando neste PC (na placa de vídeo quando o PyTorch consegue usá-la, senão no processador). Na primeira vez,
  **"Preparar"** (ou `mylinux aura prepare`) cria um ambiente Python à parte em `~/.local/share/mylinux/aura/venv`, com
  o PyTorch e o Transformers, e baixa o modelo: é um download grande, de alguns GB, e precisa do `uv`. Depois disso
  funciona sem internet.
- **"Ajustes"**: quadros por segundo, força do mouse e pausar com janela maximizada ou jogo da Steam aberto.

**"Parar"** volta ao papel de parede comum. No terminal: `mylinux aura list`, `mylinux aura use <id>`, `mylinux aura
stop`, `mylinux aura prepare`, `mylinux aura photo3d <foto> --use`, `mylinux aura video <arquivo>`.

### Web apps

Dê um nome e um endereço, escolha o navegador e clique em **"Criar web app"**. O site ganha atalho, janela e ícone
próprios (o ícone do site, ou a inicial do nome). Navegadores aceitos: Chrome, Chromium, Brave, Edge e Vivaldi, e as
versões Flatpak do Chrome, Chromium, Brave e Edge. O Firefox não tem modo de app, por isso não aparece.

## Acesso

### Celular

Esta página (com o título "Controle remoto") liga o controle remoto e lista os celulares pareados:

- **"Deixar o celular controlar este PC"**: o interruptor.
- **"Endereço na rede"** e **"Impressão digital"**: o endereço e a impressão digital que o celular vai mostrar ao parear.
- **"Pedido de pareamento"**: o código de um celular que está pareando agora.
- **"Firewall"**: com o `ufw` ligado, o comando que libera a porta para a rede de casa, com botão de copiar.
- **"Aparelhos pareados"**: cada celular, com a última vez que apareceu, e **"Esquecer"** para desparear.

**"Roteiros do celular"**: roteiros curtos de automação que o PC roda no celular do cabo USB, pelo serviço de
acessibilidade "Mãos do MyLinux". O MyLinux não traz nenhum pronto; a lista vazia sugere um exemplo, como abrir o app de
câmera e tirar uma foto.

- **"Novo roteiro"** abre um formulário: **"Nome"** e os **"Passos"**, que rodam na ordem. **"Adicionar passo"** oferece
  **"Abrir app"** (pelo nome do pacote, como `com.android.camera`), **"Tocar"** (um texto da tela, uma descrição de
  acessibilidade ou um id de elemento, e qual deles quando houver vários), **"Digitar texto"** (no campo em foco),
  **"Esperar"** (de 0,1 a 60 segundos), **"Esperar aparecer"** (até um texto aparecer, por no máximo 1 a 60 segundos),
  **"Deslizar"** (para cima, para baixo, para a esquerda ou para a direita), **"Voltar"** e **"Tela inicial"**. Cada
  passo pode subir, descer, ser editado (clique nele) ou tirado. Um roteiro tem de 1 a 100 passos.
- Cada roteiro da lista mostra quantos passos tem, com os botões **"Rodar"**, editar e apagar. Enquanto ele roda, a
  linha mostra o passo atual e um botão **"Parar"**; no fim, um aviso diz que terminou, ou em que passo parou e por quê.
- Antes de rodar, o MyLinux confere se há um celular no cabo, se o app MyLinux está instalado e se as "Mãos do MyLinux"
  respondem, e diz o que está faltando. Só um roteiro roda por vez.

No terminal: `mylinux phone scripts`. Veja
[Integrações › Roteiros de automação do celular](integrations.md#roteiros-de-automação-do-celular).

### Pedir e voz

Escreva o que quer em **"O que fazer no PC?"** (ou aperte Ctrl+K em qualquer lugar):

- "abre o YouTube", "abre o Spotify", um endereço de site ou o nome de um app;
- "muta o PC", "volume em 30", "próxima música", "bloqueia a tela", "suspende";
- "começa a rotina Modo gamer", "para a rotina";
- "acende a luz da sala", "deixa a luz do quarto em 20%", "põe o ar em 23 graus".

Como o pedido é entendido:

1. Frases sobre a casa vão direto para a Casa.
2. Um endereço, um domínio ou o nome exato de um app abre na hora.
3. Com a **"IA do PC"** ligada, regras fixas resolvem os comandos comuns e um modelo local no Ollama resolve o resto. Se
   o pedido precisa de uma busca na internet (achar a live de um canal, por exemplo), ele vai para o Claude Code quando
   **"Pesquisar na internet pelo Claude"** está ligado.
4. Com a "IA do PC" desligada, quem entende é o Claude Code, que só abre apps e sites.

Sem o Ollama e sem o Claude Code, os passos 1 e 2 e os comandos fixos (mudo, volume, música, bloquear, suspender,
rotinas) continuam valendo: escreva `youtube.com` em vez de "abre o YouTube". Quando o Ollama não está instalado, a
resposta e a linha **"Modelo"** dizem isso.

**"Pedidos"** guarda os pedidos recentes, do PC e do celular.

**"Voz"**: **"Preparar"** instala o Whisper num ambiente à parte (uma vez só); num PC com o driver da NVIDIA, instala
também as bibliotecas CUDA com que o Whisper usa a placa de vídeo. Depois, **"Ouvir o microfone do PC"** deixa o PC
ouvindo o tempo todo e transforma em pedido o que começa com a palavra de chamada definida em **"Nome da chamada"**:
"PC", se você não mudar. Falar só o nome faz o PC esperar alguns segundos pelo pedido.
"Para de ouvir" desliga. **"Reconhecimento"** escolhe o modelo preciso (`large-v3-turbo`, melhor com placa de vídeo)
ou o leve (`small`). Detalhes em [Integrações › Voz com Whisper](integrations.md#voz-com-whisper).

## O app no celular

![O app no celular: Início](../images/phone-home.png)

O app segue as mesmas áreas da janela:

- **Início**: barra de pedidos, uso e energia do PC (suspender, reiniciar, desligar, bloquear), a música tocando com
  letra e volume, ar-condicionado, luzes, servidores, cenas e as tarefas de hoje. Os cartões mudam de tamanho.
- **PC**: "Agora" (som, processador, serviços, energia), "Rotinas" (começar, parar, criar de um modelo, editar) e
  "Arquivos" (a área de transferência e mandar o que você copiou).
- **Casa**: cenas e aparelhos, e adicionar ou remover conexões.
- **Trabalho**: Hoje, as sessões do Claude com resposta, e a lista de tarefas da área de trabalho.
- **Servidores**: servidores e downloads.
- **Visual**: temas, cores e papéis de parede, inclusive mandar uma foto do celular como papel de parede do PC.
- **Acesso**: "Avisos do Claude" (notificação quando uma sessão espera você), "Mandar ao PC" (pelo Compartilhar de
  qualquer app), mandar sozinho o que você copiar, "Mesa", "Mãos do MyLinux" e o PC pareado, com "Desparear este PC".

![O app no celular: Casa](../images/phone-smarthome.png)

O botão de busca abre o "Pedir": escreva, toque em **"Falar o pedido"** para usar o reconhecimento de voz do celular,
ou ligue e desligue o microfone do PC.

A **Mesa** é um relógio em tela cheia com os controles de música (do PC ou do celular), que mantém a tela acesa. É
pensada para o celular apoiado na mesa, ao lado do PC.

Pelo celular não dá para ligar o PC de novo depois de desligá-lo.

## Linha de comando

`mylinux` sem nada abre a janela. Os comandos principais:

| Comando | Faz |
|---|---|
| `mylinux gui [página]` | Abre a janela, se quiser numa página |
| `mylinux status` | Serviços, computador, rede e rotina ativa |
| `mylinux theme status\|presets\|apply\|reset` | Cores do sistema |
| `mylinux mural status\|set\|clear\|apply\|auto` | Papel de parede por monitor |
| `mylinux aura list\|use\|stop\|state\|prepare\|photo3d\|video` | Fundo vivo |
| `mylinux routine list\|start\|stop` | Rotinas |
| `mylinux smarthome list\|on\|off\|toggle\|brightness\|color\|white` | Aparelhos da casa |
| `mylinux smarthome sign-in\|sign-out` | Conta Alexa |
| `mylinux alexa status\|on\|off\|prepare\|forget\|commands\|add\|remove` | O PC no app Alexa |
| `mylinux ask <texto>` | Um pedido, como se fosse escrito no Pedir ao PC |
| `mylinux ai status\|on\|off\|model\|search\|parse` | A IA local dos pedidos |
| `mylinux voice status\|on\|off\|prepare\|name\|model` | A escuta do microfone do PC |
| `mylinux today [list\|collect\|done\|dismiss\|reopen]` | A lista do Hoje |
| `mylinux claude status\|install-hook\|remove-hook\|alerts\|test-light` | Sessões e gancho do Claude Code |
| `mylinux remote status\|on\|off` | Controle remoto |
| `mylinux phone [open]` | Celular no cabo: ligação pelo cabo, Mesa e espelho |
| `mylinux phone scripts [list]\|show\|run\|delete\|import\|export` | Roteiros de automação do celular |
| `mylinux shell status\|install` | A extensão do GNOME Shell |
| `mylinux service status\|sync\|uninstall` | O serviço em segundo plano |

`mylinux <comando> --help` mostra as opções.

## Para quem vem do Windows ou do macOS

| Você está acostumado com | No MyLinux |
|---|---|
| Gerenciador de Tarefas / Monitor de Atividade | PC › Monitor › "Recursos" |
| Aplicativos e recursos / arrastar o app para o Lixo | PC › Monitor › "Aplicativos" |
| Limpeza de Disco, Sensor de Armazenamento / Armazenamento | PC › Monitor › "Disco" e "Limpeza" |
| Serviços do Windows | PC › Status › "Serviços" |
| Personalização, cor de destaque / Aparência | Visual › Cores, Visual › Temas |
| Uma área de trabalho com cara de Mac | Visual › Temas › "Mac": barra transparente, dock de vidro, botões à esquerda |
| Widgets / widgets da Central de Notificações | Visual › Widgets, na área de trabalho |
| Pastas e pilhas na barra de tarefas ou no Dock | Visual › Dock › "Pastas" |
| Papel de parede diferente em cada monitor | Visual › Papéis › "Por monitor" |
| Instalar um site como app | Visual › Web apps |
| Snap Layouts, voltar a um ambiente de trabalho | PC › Rotinas, com "Onde a janela fica" |
| Vincular ao Celular / Continuidade, Área de Transferência Universal | O app no celular, PC › Transferência |
| Buscar qualquer coisa por atalho | Ctrl+K, "Pedir ao PC" |
| Google Home ou app Alexa no computador | Casa |

Algumas diferenças do GNOME que vale conhecer:

- Os apps abrem pela grade de aplicativos (tecla **Super**), não por atalhos na área de trabalho. Em PC › Tela ›
  "Área de trabalho" você escolhe se a pasta pessoal, a lixeira e os discos aparecem na área de trabalho.
- No Wayland, um app não move a janela de outro. Por isso quem posiciona as janelas das rotinas é a extensão do MyLinux
  no Shell.
- As extensões do Shell carregam quando você entra na sessão, então a primeira instalação pede sair e entrar uma vez.

## Dicas

- **Desfazer está sempre a um clique**: Temas › "Voltar ao anterior" e Cores › "Restaurar".
- **Guarde antes de experimentar**: Temas › "Salvar o visual atual" guarda o seu visual, com a posição dos widgets.
- **Uma rotina para cada momento**: um "Cinema" que diminui as luzes, acerta o ar e abre o app de vídeo; um "Dormir" que
  apaga tudo e põe o PC em economia de energia.
- **Rotina como atalho**: "Atalho na grade de aplicativos", e depois fixe na dock.
- **Assuntos fora do Hoje**: Hoje › "Ajustes" › "Esconder" tira palavras da lista, da barra e do celular.
- **Servidor caiu?** O Início mostra primeiro; o painel de detalhes tem o endereço e, nos PCs com MyLinux, as ações de
  energia.
- **Firewall ligado?** As páginas Celular e Alexa mostram o comando `ufw` exato para copiar.
- **Registros**: a janela grava avisos em `~/.cache/mylinux/window.log`; o registro do serviço sai em
  `journalctl --user -u mylinux.service`.
