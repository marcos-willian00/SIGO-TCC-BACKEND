<div align="center"> 
<img src = "https://github.com/user-attachments/assets/8e30d7f8-3f17-442e-a525-ef5dd4b7ec9d" width=300px>
</div>

<br>

# SIGO-TCC (Sistema Integrado de Gestão e Orientação de TCC)

Essa é a versão BackEnd do **SIGO-TCC**

O SIGO-TCC (Sistema Integrado de Gestão e Orientação de TCC) visa facilitar a jornada do Trabalho de Conclusão de Curso. Ele oferece um ambiente digital mais organizado e colaborativo, buscando tornar o processo de desenvolvimento do TCC mais simples e produtivo para alunos e orientadores, resultando em uma experiência acadêmica mais fluida.

[FrontEnd](https://github.com/marcos-willian00/SIGO-TCC.git) do **SIGO-TCC**

[Documentação]((https://github.com/marizzxxxx/SIGOTCC-DOCUMENTOS.git)) do **SIGO-TCC**

- Python 3.11+
- FastAPI
- Uvicorn
- SQLAlchemy
- Alembic
- Pydantic
- MySQL
- Docker
- Passlib, Python-JOSE

## ▶️ Execução do SIGO-TCC

- Clone o repositório:
  
  ```
  https://github.com/marcos-willian00/SIGO-TCC-BACKEND.git
  ```
  
- Configure o arquivo .env na raiz do projeto (exemplo):

  ```
  MYSQL_ROOT_PASSWORD=root
  MYSQL_DATABASE=printdb
  MYSQL_USER=admin
  MYSQL_PASSWORD=admin

  DB_PORT=3307
  APP_PORT=8000

  # DATABASE_URL for LOCAL execution (when FastAPI runs on host, DB in Docker)
  # Pydantic's Settings will load this from the .env file.

  DATABASE_URL=mysql+asyncmy://admin:admin@localhost:3307/printdb

  SECRET_KEY=admin
  ALGORITHM=HS256
  ACCESS_TOKEN_EXPIRE_MINUTES=30

  INITIAL_ADMIN_NOME=adm
  INITIAL_ADMIN_EMAIL=admin@email.com
  INITIAL_ADMIN_SENHA=12345678
  INITIAL_ADMIN_SIAPE=000000
  INITIAL_ADMIN_DEPARTAMENTO=Sistemas
  INITIAL_ADMIN_TITULACAO=Doutor

  ```

- Suba os containers

  ```
  docker-compose up -d --build
  
  ```

- A aplicação ficará diaponível em: `http://127.0.0.1:8000`
- Documentação SWAGGER: `http://127.0.0.1:8000/docs`

## 😄 Seja um dos contribuidores

O projeto esta aberto à contribuições, se você tem ideias de como melhorar nossa ferramenta, ficaremos muito felizes com a sua contribuição! Para contribuir com a gente, siga estas etapas:

1. Bifurque este repositório.
2. Crie um branch: `git checkout -b <nome_branch>`.
3. Faça suas alterações e confirme-as: `git commit -m '<mensagem_commit>'`
4. Envie para o branch original: `git push origin <nome_do_projeto> / <local>`
5. Crie a solicitação de pull.
