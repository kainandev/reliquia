"""
Migração automática: roda toda vez que o site inicia, antes de atender qualquer requisição.

1. Tabelas do site antigo (2025) com formato incompatível são guardadas com o prefixo "legacy_"
   (nada é apagado; os dados continuam no banco para consulta).
2. Compara o database.sql com o banco e cria o que falta: tabela nova ou coluna nova.
   Nunca muda tipo, renomeia ou remove coluna sozinha.
3. Grava os valores padrão (cargos, configurações, versões e conquistas) que ainda não existem.
4. No ambiente local, garante o usuário de demonstração.
"""
import json
import os
from sqlite3 import connect

from werkzeug.security import generate_password_hash

from database.connection import open_connection

SCHEMA_FILE = os.path.join(os.path.dirname(__file__), 'database.sql')

DEMO_USER_EMAIL = 'exemple@exemple.com'
DEMO_USER_PASSWORD = '123456789'


def migrate(database_file, is_local_environment):
    connection = open_connection(database_file)
    try:
        set_aside_legacy_tables(connection)
        create_missing_tables_and_columns(connection)
        insert_default_values(connection)
        if is_local_environment:
            ensure_demo_user(connection)
        connection.commit()
    finally:
        connection.close()


# ─────────────────────────────────────────
#  1. Tabelas do site antigo
# ─────────────────────────────────────────

def column_names(connection, table_name):
    return [column['name'] for column in connection.execute(f"PRAGMA table_info({table_name})")]


def table_exists(connection, table_name):
    found = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,)).fetchone()
    return found is not None


def set_aside_legacy_tables(connection):
    """
    O site de 2025 tinha "users" com a coluna "nickname" e "posts" com "user_id" e status
    limitado a draft/published/deleted. Esse formato não funciona com o site atual, então
    essas tabelas viram "legacy_users" e "legacy_posts" e as novas são criadas no lugar.
    """
    legacy_tables = {
        'users': 'nickname',
        'posts': 'user_id',
    }
    # Sem isto, o SQLite muda as chaves estrangeiras das outras tabelas (comentários, linha do tempo...)
    # para apontar para "legacy_users" e "legacy_posts", e nada novo consegue ser gravado nelas.
    # Com foreign_keys ligado o SQLite atualiza as referências mesmo no modo legacy, então desliga durante a troca.
    connection.execute("PRAGMA foreign_keys = OFF")
    connection.execute("PRAGMA legacy_alter_table = ON")
    try:
        rename_legacy_tables(connection, legacy_tables)
    finally:
        connection.execute("PRAGMA legacy_alter_table = OFF")
        connection.execute("PRAGMA foreign_keys = ON")


def rename_legacy_tables(connection, legacy_tables):
    for table_name, column_only_in_old_format in legacy_tables.items():
        if not table_exists(connection, table_name):
            continue
        if column_only_in_old_format not in column_names(connection, table_name):
            continue
        new_name = f"legacy_{table_name}"
        if table_exists(connection, new_name):
            continue
        connection.execute(f"ALTER TABLE {table_name} RENAME TO {new_name}")
        print(f"Migração: tabela antiga '{table_name}' guardada como '{new_name}'.")


# ─────────────────────────────────────────
#  2. Tabelas e colunas novas
# ─────────────────────────────────────────

def read_expected_schema():
    """Monta o database.sql num banco em memória para saber quais tabelas e colunas deveriam existir."""
    expected = connect(':memory:')
    with open(SCHEMA_FILE, encoding='utf-8') as schema_file:
        expected.executescript(schema_file.read())
    tables = {}
    for name, create_sql in expected.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        columns = expected.execute(f"PRAGMA table_info({name})").fetchall()
        tables[name] = {'create_sql': create_sql, 'columns': columns}
    expected.close()
    return tables


def column_definition_for_alter_table(column):
    """
    O SQLite só aceita adicionar coluna NOT NULL se ela tiver valor padrão,
    e não aceita adicionar coluna UNIQUE. Por isso a coluna nova entra sem essas travas.
    """
    _, name, column_type, not_null, default_value, _ = column
    definition = f"{name} {column_type}"
    if default_value is not None:
        definition += f" DEFAULT {default_value}"
    elif not_null:
        definition += " DEFAULT ''" if 'TEXT' in column_type.upper() else " DEFAULT 0"
    return definition


def create_missing_tables_and_columns(connection):
    for table_name, expected in read_expected_schema().items():
        if not table_exists(connection, table_name):
            connection.execute(expected['create_sql'])
            print(f"Migração: tabela '{table_name}' criada.")
            continue
        existing_columns = column_names(connection, table_name)
        for column in expected['columns']:
            column_name = column[1]
            if column_name in existing_columns:
                continue
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN {column_definition_for_alter_table(column)}")
            print(f"Migração: coluna '{table_name}.{column_name}' criada.")


# ─────────────────────────────────────────
#  3. Valores padrão
# ─────────────────────────────────────────

ALL_PERMISSIONS_OFF = dict(
    comment=False, react=False, create_post=False, upload_photos=False, post_timeline=False,
    archive_posts=False, ban_users=False, manage_roles=False, soft_delete_comments=False,
    pin_posts=False, view_admin=False, manage_versions=False, manage_settings=False,
    manage_featured=False, full_admin=False)

DEFAULT_ROLE_PERMISSIONS = {
    'Forasteiro': {**ALL_PERMISSIONS_OFF, 'comment': True, 'react': True},
    'Jogador': {**ALL_PERMISSIONS_OFF, 'comment': True, 'react': True, 'create_post': True,
                'upload_photos': True, 'post_timeline': True},
    'Moderador': {**ALL_PERMISSIONS_OFF, 'comment': True, 'react': True, 'create_post': True,
                  'upload_photos': True, 'post_timeline': True, 'archive_posts': True,
                  'ban_users': True, 'manage_roles': True, 'soft_delete_comments': True,
                  'pin_posts': True, 'view_admin': True},
    'Master': {name: True for name in ALL_PERMISSIONS_OFF},
}

DEFAULT_SITE_SETTINGS = {
    'server_name': 'Relíquia',
    'server_ip': '',
    'server_ip_visible': '1',
    'home_title': 'Relíquia',
    'home_subtitle': 'Servidor de Minecraft entre amigos',
    'home_description': 'O registro de tudo que aconteceu em cada versão do servidor.',
    'discord_url': 'https://discord.gg/5tNdasxqJ8',
    'maintenance_mode': '0',
}

DEFAULT_ACHIEVEMENTS = [
    ('O Explorador', 'Jogou em pelo menos 2 versões do servidor', 'ender_pearl', '#58c8c0'),
    ('Cupim de Montanha', 'Construiu nas alturas máximas do mundo', 'diamond_pickaxe', '#8b949e'),
    ('Veterano', 'Membro do servidor desde o início', 'golden_sword', '#d29922'),
    ('Arquiteto', 'Construiu estruturas que marcaram o servidor', 'bricks', '#3fb950'),
    ('Sobrevivente', 'Sobreviveu à primeira noite no servidor', 'shield', '#a371f7'),
    ('Comerciante', 'Realizou trocas com outros jogadores', 'emerald', '#3fb950'),
    ('Lendário', 'Jogador que deixou sua marca na Relíquia', 'nether_star', '#FFAA00'),
    ('Corajoso', 'Nunca recuou de um desafio no servidor', 'iron_sword', '#f85149'),
]

DEFAULT_SERVER_VERSIONS = ['1.0', '2.0', '3.0', '4.0', '5.0', '6.0']
CURRENT_SERVER_VERSION = '6.0'


def insert_default_values(connection):
    for role_name, permissions in DEFAULT_ROLE_PERMISSIONS.items():
        connection.execute(
            "INSERT OR IGNORE INTO role_permissions (role_name, permissions) VALUES (?, ?)",
            (role_name, json.dumps(permissions)))

    for key, value in DEFAULT_SITE_SETTINGS.items():
        connection.execute(
            "INSERT OR IGNORE INTO site_settings (key, value) VALUES (?, ?)", (key, value))

    for name, description, icon, color in DEFAULT_ACHIEVEMENTS:
        already_exists = connection.execute(
            "SELECT id FROM achievements WHERE name=?", (name,)).fetchone()
        if not already_exists:
            connection.execute(
                "INSERT INTO achievements (name, description, icon, color) VALUES (?, ?, ?, ?)",
                (name, description, icon, color))

    any_version_marked_current = connection.execute(
        "SELECT id FROM server_versions WHERE is_current=1").fetchone()
    for version_name in DEFAULT_SERVER_VERSIONS:
        connection.execute(
            "INSERT OR IGNORE INTO server_versions (name) VALUES (?)", (version_name,))
    if not any_version_marked_current:
        connection.execute(
            "UPDATE server_versions SET is_current=1 WHERE name=?", (CURRENT_SERVER_VERSION,))


# ─────────────────────────────────────────
#  4. Usuário de demonstração (só no ambiente local)
# ─────────────────────────────────────────

def ensure_demo_user(connection):
    already_exists = connection.execute(
        "SELECT id FROM users WHERE email=?", (DEMO_USER_EMAIL,)).fetchone()
    if already_exists:
        connection.execute("UPDATE users SET role='Master', banned=0 WHERE email=?", (DEMO_USER_EMAIL,))
        return
    connection.execute(
        "INSERT INTO users (username, email, password_hash, minecraft_nick, role) VALUES (?, ?, ?, ?, ?)",
        ('exemple', DEMO_USER_EMAIL, generate_password_hash(DEMO_USER_PASSWORD), 'Steve', 'Master'))
    print(f"Usuário de demonstração criado: {DEMO_USER_EMAIL} / {DEMO_USER_PASSWORD}")
