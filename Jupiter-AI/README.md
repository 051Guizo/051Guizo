# Júpiter AI

Assistente de conversa local em português para Windows. A interface é feita em Python com Tkinter, as mensagens são geradas pelo Ollama e as conversas ficam em SQLite.

**Versão 1.4.3** · Python 3.10+ · Tkinter · SQLite · Ollama

## Tela inicial
 
Os seis botões da tela inicial têm formato de cápsula e reflexos simulados em Python. Use Tab para navegar e Enter ou Espaço para ativar.

A Júpiter abre com uma apresentação e permite iniciar uma conversa ou continuar de onde você parou. Os atalhos Escrever, Organizar e Programar preenchem um rascunho editável. Nada é enviado até você pressionar Enter. Durante a sessão, use Início ou Ctrl+Home para voltar à apresentação. O botão de voltar ao rascunho preserva o texto digitado enquanto o aplicativo está aberto.

## Conversa e histórico

O chat, a barra de histórico e o campo de mensagem usam painéis arredondados em verde, com reflexos simulados. A borda do campo fica mais clara ao receber o foco. Os botões aceitam Tab, Enter e Espaço. O menu ☰ alterna o histórico em janelas estreitas.

## Atalho para Windows

Em Ajustes, escolha **Criar atalho na área de trabalho**. O aplicativo usa o Windows PowerShell e o componente WScript.Shell para criar um atalho local para pythonw.exe. O ícone é desenhado pelo Python em sete tamanhos e fica na pasta de dados do usuário. Se mover a instalação de lugar, refaça o atalho. A abertura direta pelo atalho dispensa o console. O iniciador em lote ainda pode exibir o terminal brevemente. Para diagnosticar problemas use `py -3 jupiter.py` no PowerShell dentro da pasta do projeto.

## O problema

Queria evoluir uma assistente no meu notebook sem substituir a pasta inteira a cada versão. O projeto separa o código do aplicativo, o modelo de linguagem e os dados do usuário. Assim, trocar uma parte da interface não exige baixar novamente o modelo nem exportar o histórico.

## Como experimentar

1. Instale [Python para Windows](https://www.python.org/downloads/windows/) com Tcl/Tk e o [Ollama](https://ollama.com/download/windows).
2. Com o Ollama aberto, execute `ollama pull qwen2.5:1.5b` no PowerShell ou use o botão de download do aplicativo.
3. Abra a pasta Jupiter-AI e execute `Iniciar.bat`. Para personalizar o nome de tratamento, use `$env:JUPITER_APELIDO = "Alex"` e `py -3 jupiter.py` no mesmo PowerShell.
4. Faça uma pergunta, abra outro chat com Ctrl+N e volte à primeira conversa pelo menu ☰. Use Esc para interromper a geração e Ctrl+0 para restaurar o zoom.

## Organização do código

| Módulo | Responsabilidade |
| --- | --- |
| jupiter.py | Interface, streaming por HTTP local, cancelamento e contexto recente |
| conversas.py | Conversas agrupadas por data, preferências e importação do histórico anterior |
| formato.py | Markdown básico e trechos de código |
| painel.py | Consulta em segundo plano, confirmação e reinício |
| atualizador.py | Downloads incrementais, verificação SHA-256 e restauração |
| preparar.py | Geração do manifesto a partir dos arquivos da versão |

## Atualização incremental

Abra **Iniciar.bat → ⚙** e escolha **Verificar no GitHub** ou **Instalar atualização local (.zip)**. Selecione o ZIP incremental sem extrair. Use somente pacotes de origem confiável. A opção de restauração fica disponível depois da primeira atualização nessa pasta.

Quem usa a versão 1.3.0 ou 1.3.1 pode verificar atualizações pelo GitHub para receber a versão 1.4.3. A versão 1.2 precisa do instalador incremental inicial.

A consulta automática vem desligada. Quando ativada em ⚙, consulta o ramo main do repositório público configurado. Cada verificação lê a revisão e o manifesto. O aplicativo solicita confirmação e baixa somente os módulos alterados daquela revisão. Verifica o conteúdo e a sintaxe Python antes de gravar. Um backup local permite desfazer a última troca.

O canal confia em quem controla o repositório. SHA-256 verifica integridade, sem assinatura independente de autoria. Consulte [PUBLICAR.md](PUBLICAR.md) antes de habilitar a função. O aplicativo funciona para conversa local mesmo sem um canal publicado.

## Testes

Execute `py -3 -m unittest testes teste_atualizador -v`. Os testes usam dados temporários e simulam a interface, o Ollama e as chamadas ao GitHub. Cobrem importação, isolamento de mensagens, Markdown, alterações locais, download de um único módulo, conteúdo corrompido, nomes de arquivos indevidos, regressão de versão e recuperação após falha de gravação.

## Dados e limitações

O chat envia texto ao Ollama em 127.0.0.1 na porta 11434. Conversas e preferências ficam sem criptografia em `%LOCALAPPDATA%\JupiterAI`. O aplicativo mostra as últimas 100 mensagens e envia apenas contexto recente ao modelo. As respostas podem conter erros. O recurso de atualização só solicita arquivos do projeto ao GitHub. Não envie bancos de dados, credenciais ou backups ao repositório.

Projeto pessoal desenvolvido com assistência de IA. A validação da interface no Windows é uma etapa separada dos testes simulados.
