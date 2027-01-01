-- Schema completo e atual do site Relíquia (SQLite).
-- Este arquivo é a fonte da verdade: a migração (database/migration.py) compara este arquivo
-- com o banco toda vez que o site inicia e cria o que estiver faltando (tabela ou coluna nova).
-- Nunca crie arquivo de update separado: altere aqui e a migração aplica sozinha.

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    minecraft_nick TEXT DEFAULT '',
    role TEXT DEFAULT 'Forasteiro',
    banned INTEGER DEFAULT 0,
    ban_reason TEXT DEFAULT '',
    banned_by INTEGER DEFAULT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_name TEXT PRIMARY KEY,
    permissions TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    author_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    post_type TEXT DEFAULT 'forum',
    version_tag TEXT DEFAULT '',
    status TEXT DEFAULT 'open',
    pinned INTEGER DEFAULT 0,
    featured INTEGER DEFAULT 0,
    image_urls TEXT DEFAULT '[]',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (author_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS timeline (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    event_date TEXT NOT NULL,
    is_version_milestone INTEGER DEFAULT 0,
    version_id INTEGER DEFAULT NULL,
    FOREIGN KEY (post_id) REFERENCES posts(id)
);

CREATE TABLE IF NOT EXISTS post_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    review_type TEXT NOT NULL,
    body TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (post_id) REFERENCES posts(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS reactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER DEFAULT NULL,
    user_id INTEGER NOT NULL,
    reaction TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(post_id, user_id, reaction)
);

CREATE TABLE IF NOT EXISTS server_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    start_date TEXT DEFAULT '',
    end_date TEXT DEFAULT '',
    is_current INTEGER DEFAULT 0,
    post_id INTEGER DEFAULT NULL,
    map_zip TEXT DEFAULT '',
    map_mcworld TEXT DEFAULT '',
    seed TEXT DEFAULT '',
    seed_map_url TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS version_players (
    version_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (version_id, user_id),
    FOREIGN KEY (version_id) REFERENCES server_versions(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    icon TEXT DEFAULT 'nether_star',
    color TEXT DEFAULT '#FFAA00',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    achievement_id INTEGER NOT NULL,
    awarded_by INTEGER,
    awarded_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, achievement_id)
);

CREATE TABLE IF NOT EXISTS site_settings (
    key TEXT PRIMARY KEY,
    value TEXT DEFAULT ''
);

-- Jogadores que passaram pelo servidor e não têm conta no site (só o nick e as versões em que jogaram).
-- skin_nick: conta original da Mojang com a skin que o jogador usava (quem jogava pirata não tem skin pelo próprio nick).
CREATE TABLE IF NOT EXISTS former_players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    minecraft_nick TEXT NOT NULL UNIQUE COLLATE NOCASE,
    skin_nick TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS version_former_players (
    version_id INTEGER NOT NULL,
    former_player_id INTEGER NOT NULL,
    PRIMARY KEY (version_id, former_player_id),
    FOREIGN KEY (version_id) REFERENCES server_versions(id),
    FOREIGN KEY (former_player_id) REFERENCES former_players(id)
);
