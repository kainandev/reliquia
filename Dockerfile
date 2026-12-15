# Imagem do site Relíquia. O banco, a chave secreta e os uploads ficam no volume /app/data.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_FILE=/app/data/database.db

WORKDIR /app

COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

COPY . .

# A imagem não é montada se uma rota ler um campo que não existe no formulário da tela (tests/).
RUN python -m unittest discover tests

# Usuário sem privilégio para rodar o site
RUN useradd --create-home reliquia \
    && mkdir -p /app/data /app/instance /app/static/uploads \
    && chown -R reliquia:reliquia /app/data /app/instance /app/static/uploads
USER reliquia

EXPOSE 4589
CMD ["gunicorn", "--bind", "0.0.0.0:4589", "--workers", "1", "--threads", "4", "app:app"]
