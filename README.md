# Minhas Finanças — Controle Financeiro Pessoal

Aplicação local de controle financeiro: Flask + SQLite no back-end, HTML5/CSS3/JS puro
no front-end (sem framework, sem build step). Interface mobile-first, com tema claro e escuro.

## Como o código está organizado

| Arquivo | O que faz |
| --- | --- |
| `app.py` | As rotas: cada função é uma página do site. |
| `db.py` | Tudo que fala com o banco SQLite. |
| `utils.py` | Valida o que foi digitado, formata valores e datas, faz as somas. |
| `categorias.py` | Listas de categorias e os cinco módulos do hexágono. |
| `templates/` | As páginas HTML. |
| `static/style.css` | O visual. As cores ficam no começo do arquivo. |
| `static/app.js` | Animação do hexágono e formatação de valor; o app funciona sem ele. |

O caminho de uma página: a rota em `app.py` busca os dados com `db.py`, prepara os
textos com `utils.py` e envia tudo para um arquivo de `templates/`.

**Criar uma categoria:** escreva o nome na lista certa de `categorias.py`.

**Mudar a cor de um módulo:** altere as variáveis `--hex-...` no começo do `style.css`.
No HTML, a classe `cor-entradas` (ou `cor-saidas`, `cor-metas`...) aplica a cor.

## Como rodar

```bash
pip install -r requirements.txt
python app.py
```

Rode os comandos dentro da pasta do projeto e abra <http://127.0.0.1:5001>.

Versão publicada: <https://app-finan-as-pessoais.onrender.com>

Variáveis de ambiente opcionais:

| Variável | Efeito |
| --- | --- |
| `FINANCAS_SECRET_KEY` | Chave de sessão. Sem ela, uma chave é gerada em `instance/secret_key.txt`. |
| `FINANCAS_DB` | Caminho do arquivo SQLite (padrão `instance/financas.sqlite`). |
| `FINANCAS_PORT` | Porta (padrão `5001`). |
| `FINANCAS_DEBUG` | `1` liga o modo debug (padrão desligado). |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Previstas para a futura integração Google. |

## Testes

```bash
python -m unittest discover -s tests -v
```

33 testes cobrem as páginas, a criação de cada tipo de lançamento, valores inválidos,
categoria fora da lista, CSRF, contas do comparativo e exportação CSV. Eles usam um
banco temporário e não mexem nos seus dados.

## Segurança

- `SECRET_KEY` fora do código, debug desligado por padrão, bind em `127.0.0.1`.
- Sessão com cookie `HttpOnly` e `SameSite=Lax`.
- CSRF em todos os formulários POST, comparado com `secrets.compare_digest`.
- CSP `script-src 'self'` (sem `unsafe-inline` para scripts); `style-src` aceita
  `unsafe-inline` porque as barras usam larguras inline calculadas no servidor.
- `X-Content-Type-Options: nosniff`, `Referrer-Policy`,
  `Permissions-Policy`.
- Sem segredo no repositório; `instance/` guarda banco e chave local.
- Só responde a `127.0.0.1` e `localhost` (outros em `FINANCAS_HOSTS`, separados por espaço).
- Senha em `FINANCAS_SENHA` (mínimo de 12 caracteres), com tela de login e saída. Na Vercel ela é
  **obrigatória**: sem ela o app não abre. A Vercel também
  exige `FINANCAS_SECRET_KEY` (mínimo de 32 caracteres). O login vale 12 horas. Cinco erros bloqueiam por 5 minutos (em cada servidor),
  então use uma senha longa.

## Testar sem login

A tela de entrada tem o botão **Testar sem login**. Cada visitante ganha um espaço vazio e
separado (arquivo próprio no SQLite ou `demo/<id>` no Firestore), sem acesso aos seus dados,
ao Perfil ou à Segurança. Limites: 30 lançamentos por teste, 100 testes ao mesmo tempo e
3 por hora por endereço. O acesso vence em 24 horas; os dados vencidos são apagados quando
alguém inicia um teste ou pela tarefa diária da Vercel (`/limpar-demo`). Sair apaga na hora.

## Banco permanente (Firebase)

Na Vercel o SQLite é temporário. Para guardar os lançamentos, crie um banco Firestore
(modo de produção) e uma conta de serviço com o papel **Cloud Datastore User**, e coloque o
conteúdo do arquivo JSON da chave na variável `FIREBASE_CREDENTIALS` da Vercel.
Nunca salve esse arquivo na pasta do projeto. Sem a variável, o app usa SQLite.

## Limitações conhecidas (honestas)

- **Login Google não implementado**: o botão tem a identidade visual e uma página
  explicando o que falta. Não há simulação de login.
- **Exportação PDF pendente**: o botão está desabilitado na interface e a rota
  `/exportar/pdf` responde `501` com mensagem clara. Só o CSV funciona de verdade.
- **Notificações**: a preferência é salva, mas nenhum aviso é enviado.
- **Tema**: escuro é o padrão; o claro é ativado no botão do topo ou em Configurações.
- **Sem autenticação real**: o app é local e de usuário único; o "perfil" é apenas
  um nome e e-mail salvos. Não use em rede pública sem adicionar autenticação.
- **Sem multi-moeda**: apenas BRL.
- **Sem edição/exclusão** de lançamentos nesta versão; apenas criação e leitura.

## Prazo dos lançamentos

Todo lançamento é apagado 24 horas depois de criado, inclusive os do dono, sem volta.
Use "Exportar CSV" em Relatórios para guardar uma cópia. O prazo está em
`HORAS_ATE_APAGAR`, no `app.py`.
