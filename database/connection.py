"""
Conexão com o banco SQLite e as três funções usadas pelo site inteiro.

Toda consulta passa parâmetros com "?" (nunca texto montado com o valor do usuário),
assim o SQLite trata o valor como dado e não como comando: é o que impede SQL Injection.
"""
from sqlite3 import connect, Error, Row

from flask import g, current_app


def open_connection(database_file):
    connection = connect(database_file)
    connection.row_factory = Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def get_db():
    """Uma conexão por requisição, guardada em flask.g e fechada no fim dela."""
    if 'db' not in g:
        g.db = open_connection(current_app.config['DATABASE_FILE'])
    return g.db


def close_db(error=None):
    connection = g.pop('db', None)
    if connection is not None:
        connection.close()


def db_q(query, params=()):
    """Roda a consulta e devolve as linhas como lista de dicionários (lista vazia se der erro)."""
    connection = get_db()
    try:
        cursor = connection.execute(query, params)
        connection.commit()
        return [dict(row) for row in cursor.fetchall()]
    except Error as error:
        connection.rollback()
        current_app.logger.error(f"Erro no banco: {error}\nConsulta: {query}")
        return []


def db_one(query, params=()):
    """Primeira linha da consulta, ou None."""
    rows = db_q(query, params)
    return rows[0] if rows else None


def db_insert(query, params=()):
    """Roda um INSERT e devolve o id criado (None se der erro)."""
    connection = get_db()
    try:
        cursor = connection.execute(query, params)
        connection.commit()
        return cursor.lastrowid
    except Error as error:
        connection.rollback()
        current_app.logger.error(f"Erro ao inserir: {error}\nConsulta: {query}")
        return None
