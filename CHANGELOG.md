# Changelog

Todas as alterações relevantes da MAINUAN LIMPEZA.
O formato segue [Keep a Changelog](https://keepachangelog.com/pt-PT/1.1.0/) e as versões seguem [Semantic Versioning](https://semver.org/lang/pt-PT/).

## [2.0.0] - 2026-12-16

Versão refeita de raiz: novos menus, páginas e funções, com o mesmo nome, ícone, cores e estilo Mainuan.

### Adicionado
- **Resumo** com anel de saúde, espaço recuperado nos últimos 7 dias (gráfico), Limpeza rápida e Limpeza completa, "Onde está o espaço" por categoria, armazenamento depois de limpar, cartão do sistema e atividade recente.
- Risco por elemento: **Seguro**, **Rever** ou **Protegido**; os elementos a rever nunca vêm selecionados.
- Simulação com `apt-get -s` antes de remover pacotes, com bloqueio se a remoção levasse algo de que o sistema precisa.
- Novas páginas: **Pacotes órfãos**, **Configuração residual**, **Restos de programas** (vão para o lixo), **Snapshots** (Timeshift e Snapper, criar e apagar), **Documentação**, **Espaço em disco**, **Histórico** e **Avisos**.
- **Aplicações instaladas** agora junta APT, Flatpak, Snap e AppImage, com exportação de um script de reinstalação.
- **Cache APT** listada ficheiro a ficheiro.
- **Registos do sistema** com retenção por tempo (7, 14, 30, 90 dias) ou por tamanho e estimativa do que liberta.
- **Kernels**: o kernel em uso e o mais recente dos outros ficam sempre protegidos; restos de kernels removidos e ferramentas de compilação sem uso.
- **Drivers e Firmware** com deteção em camadas (dracut, PCI, USB, módulos carregados, registo do kernel, máquina virtual); uma família de firmware fica protegida enquanto o seu driver estiver instalado.
- **Idiomas** agrupados por idioma, com as variantes regionais e o conteúdo (traduções, ajuda, ajuda do KDE, manuais).
- Notas por página (conceito, o que se mantém, comando equivalente, permissões).
- Filtros Tudo / Seguro / Rever, pesquisa e colunas ordenáveis em todas as páginas.
- **Histórico** com recibo de cada limpeza (tipo, duração, comando, elementos, resultado) e exportação para CSV.
- **Avisos** opcionais por tempo e/ou tamanho, com temporizador systemd do utilizador; só notificam.
- **Versão básica** (`mainuan-limpeza --basico`): anel de saúde e uma limpeza padrão com um clique.
- Escolha de idioma e de tema na barra lateral; atalhos de teclado.
- Idioma **Português (Brasil)**.
- Manual (`man mainuan-limpeza`) e metadados AppStream.

### Alterado
- Todas as operações de administrador passam por um único helper com operações por nome, validadas de novo como root; uma palavra-passe por limpeza.
- Barra lateral organizada em grupos (Limpeza, Análise, Atividade) com o tamanho seguro de cada categoria.
- Idiomas da interface: pt-PT, pt-BR, es, fr e en.

### Removido
- Funções e páginas da versão 1.x, substituídas pelas novas.

## 🎉 Lançamento [1.0.1] - 2026-11-26

### Adicionado
- Vassoura de limpeza no ícone da aplicação (todos os tamanhos) e no cartão principal do Resumo.
- Idiomas: português de Portugal, português do Brasil, espanhol, francês e inglês, com deteção automática do idioma do sistema (outros idiomas usam inglês).
- Atalho do menu e janela de autenticação traduzidos para es e fr.

## [1.0.0] - 2026-11-23

### Adicionado
- Primeira versão da MAINUAN LIMPEZA, com o visual e a disposição de menus do MAINUAN OTIMIZADOR.
- Menu **Resumo** com cartão do espaço total recuperável e caixas com ícone para cada função (utilização do sistema, aplicações, Flatpak, cache do utilizador, lixo, drivers, firmwares, kernels, idiomas, cache APT, temporários e registos).
- Menus: Aplicações, Flatpak, Cache do utilizador, Lixo, Drivers, Firmwares, Kernels, Idiomas, Cache APT, Temporários, Registos e Acerca.
- Sessão de administrador única via `pkexec`/polkit, com validação de caminhos e nomes de pacotes.
- Compatível com Ubuntu 26.04 e mais recentes (`update-initramfs`, pacotes `linux-modules`, deteção de pacotes NVIDIA com versão).
- Proteção do kernel em uso e do mais recente.

## 👤 Autor

Desenvolvido e mantido por David Caixinha.

## 🤝 Contribuir

Para reportar erros ou pedir funcionalidades:
- **Issues**: https://github.com/mainuan/mainuan-limpeza/issues
- **Email**: info@mainuanlinux.com
