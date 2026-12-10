# Deploy Django / Vercel

## Driver do banco

O projeto usa `mysql-connector-python==9.7.0` com o backend
`sao_gabriel.db.backends.mysql` (baseado em `mysql.connector.django`) e `use_pure=True`. Não depende de `mysqlclient`,
`PyMySQL` ou bibliotecas nativas de MySQL/MariaDB para compilação.

O driver foi instalado em Python 3.12 com Django 5.2.8, e a inicialização
WSGI e as verificações do Django foram executadas localmente.

## Configuração na Vercel

Em **Settings > Environment Variables**, configure para Production:

- `DB_HOST`: endereço de um banco acessível pela aplicação hospedada.
- `DB_PORT`: porta do banco, geralmente `3306`.
- `DB_NAME`: nome do banco existente.
- `DB_USER`: usuário do banco.
- `DB_PASSWORD`: senha do banco.
- `DB_SSL_CA`: `ca.pem` (certificado CA público baixado da Aiven e incluído no deploy).
- `DJANGO_DEBUG`: `False`.
- `DJANGO_ALLOWED_HOSTS`: `sao-gabriel-blue.vercel.app` ou uma lista de hosts separados por vírgula.

O certificado habilita TLS com validação da CA e da identidade do servidor.
O `.env` local é carregado automaticamente, mas variáveis do ambiente da hospedagem
têm prioridade. Não envie o `.env` ao GitHub.

O host de preview em `VERCEL_URL` também é aceito quando fornecido pela Vercel.
O servidor de banco deve permitir conexões do ambiente hospedado. `localhost`
na Vercel não aponta para o banco da sua máquina.

Depois de enviar o código ao GitHub, acompanhe o novo deployment e os Runtime Logs.
Alterar apenas variáveis de ambiente exige um novo deployment para aplicá-las.
Se houver `pyproject.toml` e `uv.lock` em outra branch/pasta configurada como Root
Directory, alinhe as dependências e regenere o lockfile nessa origem; este checkout
usa `requirements.txt` e não contém esses arquivos.

Não execute migrações automaticamente no build ou a cada requisição. A aplicação
precisa de um banco com as migrações aplicadas em uma etapa de administração separada.

## Verificação local

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py check
```

Esses checks validam a inicialização e a configuração do Django, não a conexão
com o banco de produção, os pagamentos ou o funcionamento completo do site.

Documentação do backend: https://dev.mysql.com/doc/connector-python/en/connector-python-django-backend.html

O backend local corrige a citação de literais no editor de schema do Connector/Python
9.7.0, necessária para a constraint de UID não vazio do social-auth. As migrações
de terceiros não são alteradas ou marcadas artificialmente como aplicadas.

## Catálogo demonstrativo

Execute `.venv/bin/python manage.py popular_catalogo` para cadastrar quatro cafés,
dois kits e três opções do clube. O comando preserva produtos existentes e pode
ser executado novamente sem duplicar os nomes cadastrados. Categorias: 1 = cafés,
2 = kits, 3 = clube. Os itens e preços são demonstrativos; a compra de um plano
no carrinho representa um ciclo e não ativa cobrança recorrente.


## Autenticação e permissões da loja

A autenticação da loja preserva a tabela `users` e os hashes de senha existentes.
As sessões anteriores à proteção por hash precisam de um novo login.
O painel Django `/admin/` continua usando as próprias contas Django; o painel
`/app_admin/` usa a permissão explícita `users.is_admin` da loja.

Antes de publicar esta versão, configure no ambiente da hospedagem:

- `DJANGO_SECRET_KEY`: chave aleatória, estável e exclusiva de produção. Não reutilize
  a chave antiga que estava no código. Alterar a chave encerra as sessões anteriores.
- `DJANGO_DEBUG=False`: HTTPS e cookies seguros ficam ativos em produção.
- `MP_ACCESS_TOKEN`: somente se for habilitar o provedor de pagamento. O token antigo
  estava no código e deve ser revogado/substituído no provedor. Sem token, a
  integração permanece desativada; esta alteração não conclui o checkout.
- `DJANGO_TRUST_PROXY_HTTPS=True`: somente quando o proxy confiável da hospedagem
  sobrescreve `X-Forwarded-Proto`. Isso evita redirecionamentos de HTTPS em loop
  atrás desse proxy. Não aceite esse cabeçalho diretamente de uma conexão pública.

Para gerar a chave, sem colocá-la no código:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

No banco correto de produção, aplique a migration revisada e conceda a permissão
somente ao e-mail de uma conta administrativa já cadastrada:

```bash
python manage.py migrate users
python manage.py set_store_admin email-da-conta-administrativa
```

Para remover a permissão:

```bash
python manage.py set_store_admin email-da-conta-administrativa --revoke
```

Nenhum usuário, incluindo o de ID 1, recebe permissão automaticamente. Não
conceda essa permissão a partir de formulários públicos ou dados enviados pelo navegador.
Depois da migration e das configurações, reinicie os processos da aplicação.

As tentativas são contadas em `users_authratelimit`, compartilhada entre os processos:
5 tentativas por combinação IP/e-mail, 30 por IP para login e 8 cadastros por IP,
em janelas de 15 minutos. Um login válido limpa o contador daquela combinação.
A origem é `REMOTE_ADDR`; não confiamos em cabeçalhos de IP enviados pelo cliente.
Confira se a hospedagem preenche esse campo com o IP real antes de publicar,
para não agrupar usuários diferentes no mesmo limite. Os identificadores são HMACs.

O preview de design em loopback usa SQLite isolado e HTTP. Não copie essa
configuração de preview para produção. Os testes `users.tests` usam banco de teste.

Se ainda não existe uma conta da loja para administrar, execute no terminal do
projeto (fora do MySQL), com o ambiente conectado ao banco correto:

```bash
python manage.py create_store_admin
```

O comando informa o banco de destino e solicita nome, e-mail, CPF, nascimento,
telefone opcional e senha oculta com confirmação. Reutiliza a validação de
cadastro e cria a conta com permissão administrativa explícita. Não aceita senha
como argumento de linha de comando nem altera uma conta já existente.
