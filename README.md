<p align="center">
  <img src="usr/share/icons/hicolor/256x256/apps/mainuan-limpeza.png" width="128" alt="MAINUAN LIMPEZA">
</p>

<h1 align="center">MAINUAN LIMPEZA</h1>

<p align="center">
  Limpeza e manutenção do sistema para Ubuntu, Kubuntu e Debian, com uma pré-visualização clara de tudo antes de remover seja o que for.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/versão-2.0.0-0CCFD9" alt="Versão 2.0.0">
  <img src="https://img.shields.io/badge/licença-GPL--3.0--or--later-018993" alt="GPL-3.0-or-later">
  <img src="https://img.shields.io/badge/Qt-PySide6-06ADB7" alt="PySide6">
</p>

![Resumo](screenshots/resumo.png)

## O que faz

A MAINUAN LIMPEZA analisa o sistema, mostra o que encontrou e o que é cada coisa, e só remove o que confirmar.
Cada elemento tem um risco:

| Risco | Significado |
|---|---|
| **Seguro** | Pode ir sem preocupações. Vem selecionado por omissão. |
| **Rever** | Pode ser removido, mas vale a pena ver primeiro. Nunca vem selecionado nem entra nas limpezas rápida ou completa. |
| **Protegido** | Não pode ser removido (por exemplo, o kernel em uso ou o seu idioma ativo). |

Antes de remover pacotes, é feita uma simulação com `apt-get -s` que mostra tudo o que sairia com eles; a limpeza é bloqueada se removesse algo de que o sistema precisa.

### Páginas

**Resumo** — anel de saúde, espaço recuperado nos últimos 7 dias, Limpeza rápida e Limpeza completa, onde está o espaço por categoria, armazenamento depois de limpar, informação do sistema e atividade recente.

**Limpeza**

| Página | O que trata |
|---|---|
| Lixo | Esvazia o lixo do utilizador |
| Cache do utilizador | Pastas de `~/.cache` (as que estão em uso ficam protegidas) |
| Flatpak não usado | Runtimes que nenhuma aplicação instalada usa |
| Aplicações instaladas | APT, Flatpak, Snap e AppImage, com exportação de um script de reinstalação |
| Ficheiros temporários | `/tmp` e `/var/tmp` (os alterados no último dia ficam para rever) |
| Cache de pacotes APT | Os `.deb` descarregados, ficheiro a ficheiro |
| Pacotes órfãos | O que o `apt autoremove` removeria |
| Configuração residual | Pacotes removidos que deixaram configuração (estado `rc`) |
| Restos de programas | Pastas da pasta pessoal de programas já desinstalados (vão para o lixo) |
| Registos do sistema | Retenção do journald por tempo ou por tamanho |
| Kernels | Kernels antigos; o kernel em uso e o mais recente dos outros ficam sempre |
| Snapshots | Pontos de restauro do Timeshift e do Snapper; o mais recente fica sempre |
| Drivers | Pacotes para hardware que não existe neste computador e compilações DKMS órfãs |
| Firmware | Famílias de `/lib/firmware` que nenhum hardware detetado usa |
| Idiomas | Traduções, ajuda e manuais de idiomas que não usa |
| Documentação | Pastas de `/usr/share/doc` e repositórios de documentação (o copyright fica sempre) |

**Análise** — Espaço em disco: para onde vai o espaço, pasta a pasta, do utilizador ou do sistema (só mostra, não apaga).

**Atividade** — Histórico com recibo de cada limpeza e exportação para CSV; Avisos opcionais por tempo ou por tamanho (só notificam, nunca limpam sozinhos).

**Acerca** — versão, autor, licença e atalhos de teclado.

### Versão básica

Uma janela simples com o anel de saúde e uma limpeza padrão com um clique, que só toca no que é seguro.
Abre-se com o botão direito no ícone do menu → **Versão básica**, ou com `mainuan-limpeza --basico`.

## Capturas

| Idiomas | Confirmação com simulação APT |
|---|---|
| ![Idiomas](screenshots/idiomas.png) | ![Confirmação](screenshots/confirmacao.png) |

| Tema claro | Ficheiros temporários |
|---|---|
| ![Tema claro](screenshots/resumo-claro.png) | ![Temporários](screenshots/temporarios.png) |

## Instalação

Descarregue o `.deb` da página [Releases](../../releases) e instale:

```bash
sudo apt install ./mainuan-limpeza_2.0.0_all.deb
```

No Kubuntu também pode abrir o ficheiro com o Discover.

### Dependências

- `python3` (≥ 3.10) e `python3-pyside6` (qtcore, qtgui, qtwidgets, qtnetwork) — ou `python3-pyqt5`
- `pkexec`, `apt`, `dpkg`, `systemd`, `pciutils`, `usbutils`, `kmod`
- Recomendadas: `flatpak`, `libglib2.0-bin`, `libnotify-bin`, `iso-codes`
- Sugeridas: `timeshift` ou `snapper`, `dkms`

## Utilização

```text
mainuan-limpeza              versão avançada (todas as páginas)
mainuan-limpeza --basico     versão básica
mainuan-limpeza --check      verificação dos avisos (usada pelo temporizador)
mainuan-limpeza --version    mostra a versão
```

### Atalhos de teclado

| Tecla | Ação |
|---|---|
| F1 | Acerca |
| Ctrl+Q | Sair |
| Ctrl+Tab / Ctrl+Shift+Tab | Secção seguinte ou anterior |
| F5 / Ctrl+R | Analisar de novo |
| Ctrl+A | Selecionar tudo ou nada |
| Ctrl+Shift+A | Selecionar só o que é seguro |
| Ctrl+Enter | Limpar seleção |
| Ctrl+I | Mostrar ou ocultar as notas |
| Ctrl+E | Exportar o histórico para CSV |

## Idiomas

Português (Portugal), Português (Brasil), Español, Français e English.
O idioma segue o sistema e pode ser mudado na barra lateral. Temas claro e escuro, que seguem o ambiente de trabalho.

## Segurança

A janela nunca corre como root. Tudo o que precisa de administrador passa por um único helper protegido pelo Polkit (`/usr/lib/mainuan-limpeza/helper.py`), que recebe operações com nome — nunca comandos ou scripts — e volta a validar cada uma como root antes de a executar. Várias operações seguem numa só chamada, por isso uma palavra-passe chega para uma limpeza inteira.

## Ficheiros

| Caminho | Conteúdo |
|---|---|
| `~/.local/share/mainuan-limpeza/stats.json` | Histórico e estatísticas |
| `~/.config/mainuan-limpeza/settings.json` | Idioma e tema escolhidos |
| `~/.config/mainuan-limpeza/alerts.json` | Avisos (só existe com os avisos ligados) |
| `~/.config/systemd/user/mainuan-limpeza-alerts.*` | Temporizador dos avisos |

## Estrutura do repositório

```text
mainuan-limpeza/
├── build-deb.sh                  constrói o .deb
├── debian/                       control, postinst, postrm, preinst
├── screenshots/
└── usr/
    ├── bin/mainuan-limpeza
    ├── lib/mainuan-limpeza/      código Python e locales/*.json
    └── share/                    .desktop, ícones, polkit, metainfo, manual
```

## Contribuir

Sugestões, relatos de erros e pedidos de melhoria são bem-vindos na secção [Issues](../../issues). Ao reportar um erro, indique a sua distribuição, a versão do pacote e o ambiente de trabalho.

## Autor

**David Caixinha** — tugatechlaDC

## 🤝 Contribuição

Para reportar erros ou pedir funcionalidades, abre um [Issue](https://github.com/mainuan/mainuan-limpeza/issues). Para propor alterações, envia um pull request para o ramo `main` e regista qualquer alteração visível no [CHANGELOG.md](CHANGELOG.md).

## Licença

[GPL-3.0-or-later](LICENSE) — ver também o [CHANGELOG](CHANGELOG.md).
