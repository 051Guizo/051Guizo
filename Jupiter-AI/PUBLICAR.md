# Publicação e manutenção

## Primeira publicação

O canal definido em atualizador.py usa o repositório público 051Guizo/051Guizo, branch main, pasta Jupiter-AI. O projeto também pode ser publicado em outro repositório. Nesse caso, altere SOURCE e PREFIX no código local e na cópia a publicar antes de distribuir o instalador inicial. Para usar a raiz, adapte também a construção da URL para omitir o prefixo e a barra extra.

1. Extraia este ZIP fora da pasta instalada. Revise o código, as notas e a visibilidade do projeto.
2. Use uma cópia limpa do repositório do perfil. Coloque a pasta Jupiter-AI na raiz, incluindo .gitattributes para preservar os bytes. Não remova o README do perfil.
3. Na pasta Jupiter-AI, execute os testes descritos no README. Confira os arquivos com git status. Publique apenas os fontes, documentação, scripts, manifesto e arquivos de configuração do Git fornecidos. Nunca publique a pasta instalada, o banco de dados ou as cópias de segurança.
4. Depois de conferir a publicação da pasta completa em main, use ⚙ e Verificar atualizações no aplicativo. A mesma versão deverá retornar que não há versão mais recente. Depois ative a consulta automática se desejar.

Sugestão opcional de link no README do perfil

    [Júpiter AI](./Jupiter-AI/) — assistente local em Python com SQLite, Ollama e atualizações incrementais.

## Próxima versão

Edite os módulos na cópia de desenvolvimento. Na pasta Jupiter-AI, execute por exemplo

    py -3 preparar.py 1.3.2 "Melhora a exibição dos blocos de código"
    py -3 -m unittest testes teste_atualizador -v

O comando preparar.py também gera um ZIP incremental na pasta acima do projeto. Distribua o ZIP sem extrair para quem usa a versão imediatamente anterior. Use uma versão numérica maior que a anterior. Revise as mudanças e publique os módulos e version.json juntos no mesmo commit. Os números dos testes de atualização usam uma versão de destino simulada. O cliente 1.3 só instala a lista fixa NAMES. Novos módulos dependem de uma atualização de compatibilidade prévia. A documentação e os testes de manutenção são do repositório e não são sincronizados no cliente.

## Recuperação

Feche o aplicativo antes de usar Restaurar.bat. O backup fica em .jupiter-backups dentro da pasta do programa. Restaurar a 1.2 remove os recursos da 1.3. Em caso de interrupção do Windows, confirme que não há instalação em curso. Se existir, remova apenas a pasta vazia .jupiter-em-atualizacao e tente Restaurar.bat. Se o atualizador não abrir, recupere manualmente os arquivos do último backup completo com backup.json. Os backups são do programa. Faça cópia separada de jupiter.sqlite3 com o aplicativo fechado antes de migrações de banco futuras.
