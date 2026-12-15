# Site do Relíquia

Registro do que acontece no servidor Relíquia (fórum, história por versão e jogadores) e a Wiki do plugin SurvivalServerPlus.
Só jogadores (cargo Jogador ou acima) publicam; quem acabou de criar conta entra como Forasteiro e pode comentar e reagir.

## Rodar no computador

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
RELIQUIA_AMBIENTE=local .venv/bin/python app.py
```

Abre em http://localhost:4589. No ambiente local existe o usuário `exemple@exemple.com`, senha `123456789`, com cargo Master.

## Variáveis de ambiente

| Variável | Para que serve |
| --- | --- |
| `RELIQUIA_AMBIENTE` | `local` liga o modo de desenvolvimento e o usuário de demonstração. Em produção não defina. |
| `SECRET_KEY` | Chave que assina o login. Se não tiver, o site cria uma em `instance/secret_key.txt`. |
| `DB_FILE` | Caminho do banco SQLite (padrão: `database.db`). |
| `UPLOAD_ENDPOINT` | Endereço S3 do R2: `https://<id-da-conta>.r2.cloudflarestorage.com` |
| `UPLOAD_ACCESS_KEY` | Access Key ID do token do R2. |
| `UPLOAD_SECRET_KEY` | Secret Access Key do token do R2. |
| `UPLOAD_BUCKET` | Nome do bucket. |
| `UPLOAD_PUBLIC_URL` | Endereço público do bucket (domínio próprio ou `r2.dev`). |

Sem as variáveis `UPLOAD_*`, as imagens ficam em `static/uploads/`.

## Banco de dados

O schema completo está em `database/database.sql`. Toda vez que o site inicia, `database/migration.py` compara esse arquivo
com o banco e cria a tabela ou coluna que faltar. Para mudar o banco, altere só o `database.sql`.

## Testes

`tests/test_form_fields.py` confere se todo campo que uma rota lê do formulário existe na tela que envia esse formulário
(assim um campo renomeado na tela não chega vazio e apaga dado sem ninguém ver). Rota nova que lê formulário entra
na lista `FORMS_OF_EACH_ROUTE` do teste.

```bash
.venv/bin/python -m unittest discover tests
```

O `Dockerfile` roda os testes ao montar a imagem: se algum falhar, o deploy não sai.

## Atualizar a Wiki

A Wiki é gerada a partir do plugin. Depois de mudar algo no SurvivalServerPlus:

```bash
.venv/bin/python tools/build_wiki.py
```

Ele lê `../SurvivalServerPlus` e o Minecraft instalado em `~/.minecraft` (versão 26.3) e regrava `wiki/data/wiki.json`,
`static/wiki/icons/` e `static/wiki/models/`. Confira no site e faça commit desses arquivos. O servidor não precisa do plugin nem do Minecraft.

Os modelos 3D vêm do repositório oficial `Mojang/bedrock-samples` (baixados uma vez para `tools/cache/`).
