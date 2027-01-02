from flask import (Flask, render_template, request, redirect, url_for,
                   session, jsonify, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import os, re, json, secrets, html
from urllib.parse import urlencode, urlsplit, parse_qsl
from functools import wraps

from database.connection import db_q, db_one, db_insert, close_db
from database.migration import migrate
from security import csrf_token, check_csrf_token, safe_redirect_target, detect_image_format
from util.upload_image import UploadImage
from util.post_markdown import (render_post_markdown, is_safe_image_address, images_in_markdown,
                                summary_by_whole_paragraphs)
from wiki.routes import wiki_blueprint

# ─────────────────────────────────────────
#  CONFIGURAÇÃO
#  RELIQUIA_AMBIENTE=local liga o modo de desenvolvimento e o usuário de demonstração.
#  Em produção não defina essa variável.
# ─────────────────────────────────────────

IS_LOCAL_ENVIRONMENT = os.environ.get('RELIQUIA_AMBIENTE', '') == 'local'
PROJECT_FOLDER = os.path.dirname(os.path.abspath(__file__))
INSTANCE_FOLDER = os.path.join(PROJECT_FOLDER, 'instance')
MAX_UPLOAD_MEGABYTES = 8
MAX_COMMENT_LENGTH = 5000
MAX_POST_LENGTH = 100000
TIMELINE_MILESTONE_SUMMARY_LENGTH = 400
TIMELINE_SUMMARY_LENGTH = 250


def load_secret_key():
    """Chave que assina a sessão. Vem do ambiente; se não tiver, é criada uma vez e guardada em instance/."""
    from_environment = os.environ.get('SECRET_KEY')
    if from_environment:
        return from_environment
    os.makedirs(INSTANCE_FOLDER, exist_ok=True)
    key_file = os.path.join(INSTANCE_FOLDER, 'secret_key.txt')
    if not os.path.exists(key_file):
        with open(key_file, 'w') as new_key_file:
            new_key_file.write(secrets.token_hex(32))
        os.chmod(key_file, 0o600)
    with open(key_file) as existing_key_file:
        return existing_key_file.read().strip()


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    DATABASE_FILE=os.environ.get('DB_FILE', os.path.join(PROJECT_FOLDER, 'database.db')),
    MAX_CONTENT_LENGTH=MAX_UPLOAD_MEGABYTES * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=not IS_LOCAL_ENVIRONMENT,
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)
app.teardown_appcontext(close_db)
app.before_request(check_csrf_token)
app.jinja_env.globals['csrf_token'] = csrf_token

migrate(app.config['DATABASE_FILE'], IS_LOCAL_ENVIRONMENT)
app.register_blueprint(wiki_blueprint)



# ─────────────────────────────────────────
#  PERMISSIONS
# ─────────────────────────────────────────

PERMISSION_LABELS = {
    'comment':              'Comentar / Reviews',
    'react':                'Reagir a posts',
    'create_post':          'Criar posts',
    'upload_photos':        'Publicar fotos',
    'post_timeline':        'Publicar na timeline da história',
    'archive_posts':        'Arquivar posts',
    'ban_users':            'Banir usuários',
    'manage_roles':         'Elevar / rebaixar cargos',
    'soft_delete_comments': 'Remover reviews',
    'pin_posts':            'Fixar posts',
    'view_admin':           'Acessar painel de admin',
    'manage_versions':      'Gerenciar versões',
    'manage_settings':      'Gerenciar configurações',
    'manage_featured':      'Gerenciar posts em destaque',
    'full_admin':           'Permissão total (Master)',
}

ROLES_ORDER = ['Forasteiro', 'Jogador', 'Moderador', 'Master']

REACTION_EMOJIS = {
    'like':    ('👍', 'Gostei'),
    'love':    ('❤️', 'Amei'),
    'fire':    ('🔥', 'Fogo'),
    'diamond': ('💎', 'Diamante'),
    'sword':   ('⚔️', 'Espada'),
    'creeper': ('😈', 'Creeper'),
}

MC_ITEMS = [
    'diamond','emerald','nether_star','golden_apple','ender_pearl',
    'iron_sword','golden_sword','diamond_sword','bow',
    'diamond_pickaxe','iron_pickaxe','wooden_pickaxe',
    'shield','book','compass','map','arrow',
    'bricks','oak_log','grass_block',
]


def get_role_permissions(role_name):
    r = db_one("SELECT permissions FROM role_permissions WHERE role_name=?", (role_name,))
    return json.loads(r['permissions']) if r else {}


def has_permission(permission):
    if 'user_id' not in session:
        return False
    user = db_one("SELECT role,banned FROM users WHERE id=?", (session['user_id'],))
    if not user or user['banned']:
        return False
    perms = get_role_permissions(user['role'])
    return bool(perms.get('full_admin') or perms.get(permission))


def login_required(f):
    @wraps(f)
    def deco(*a, **kw):
        if 'user_id' not in session:
            flash('Você precisa estar logado.', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*a, **kw)
    return deco


# ─────────────────────────────────────────
#  CONTEXT PROCESSOR
# ─────────────────────────────────────────

@app.context_processor
def inject_globals():
    current_user = None
    user_perms = {}
    if 'user_id' in session:
        current_user = db_one(
            "SELECT id,username,minecraft_nick,role,banned FROM users WHERE id=?",
            (session['user_id'],))
        if current_user:
            user_perms = get_role_permissions(current_user['role'])
    site = {r['key']: r['value'] for r in db_q("SELECT key,value FROM site_settings")}
    versions = db_q("SELECT * FROM server_versions ORDER BY id DESC")
    return dict(current_user=current_user, user_perms=user_perms,
                has_perm=has_permission, site=site,
                server_versions=versions, now=datetime.now(),
                mc_items=MC_ITEMS)


# ─────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────

def fmt_date(s):
    if not s: return ''
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try: return datetime.strptime(s, fmt).strftime('%d/%m/%Y às %H:%M')
        except ValueError: pass
    return s

def parse_images(raw):
    try:
        addresses = json.loads(raw or '[]') if raw else []
    except ValueError:
        return []
    if not isinstance(addresses, list):
        return []
    return [address for address in addresses if is_safe_image_address(address)]

def images_outside_the_text(raw_image_list, content):
    """Imagens antigas da galeria que não foram colocadas no corpo do texto (essas aparecem no fim do post)."""
    return [address for address in parse_images(raw_image_list) if address not in (content or '')]

def get_post_reactions(post_id):
    rows = db_q("SELECT reaction,COUNT(*) as c FROM reactions WHERE post_id=? GROUP BY reaction", (post_id,))
    return {r['reaction']: r['c'] for r in rows}

def get_user_reactions(post_id, user_id):
    if not user_id: return []
    return [r['reaction'] for r in db_q(
        "SELECT reaction FROM reactions WHERE post_id=? AND user_id=?", (post_id, user_id))]

app.jinja_env.filters['md']      = render_post_markdown
app.jinja_env.filters['fmtdate'] = fmt_date


# ─────────────────────────────────────────
#  AUTH
# ─────────────────────────────────────────

@app.route('/login', methods=['GET','POST'])
def login():
    if 'user_id' in session: return redirect(url_for('index'))
    if request.method == 'POST':
        ident = request.form.get('username','').strip()
        pwd   = request.form.get('password','')
        user  = db_one("SELECT * FROM users WHERE username=? OR email=?", (ident,ident))
        if user and check_password_hash(user['password_hash'], pwd):
            if user['banned']:
                flash(f'Conta banida. Motivo: {user["ban_reason"]}', 'danger')
                return redirect(url_for('login'))
            session.clear()
            session.permanent = True
            session.update(user_id=user['id'], username=user['username'], role=user['role'])
            flash(f'Bem-vindo de volta, {user["username"]}! ⚔️', 'success')
            return redirect(safe_redirect_target(request.args.get('next'), url_for('index')))
        flash('Usuário ou senha incorretos.', 'danger')
    return render_template('auth/login.html')


@app.route('/register', methods=['GET','POST'])
def register():
    if 'user_id' in session: return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username','').strip()
        email    = request.form.get('email','').strip()
        pwd      = request.form.get('password','')
        confirm  = request.form.get('confirm_password','')
        mc_nick  = request.form.get('minecraft_nick','').strip()
        if len(username) < 3:
            flash('Username precisa ter pelo menos 3 caracteres.', 'danger')
        elif len(pwd) < 6:
            flash('Senha precisa ter pelo menos 6 caracteres.', 'danger')
        elif pwd != confirm:
            flash('As senhas não coincidem.', 'danger')
        elif db_one("SELECT id FROM users WHERE username=?", (username,)):
            flash('Username já em uso.', 'danger')
        elif db_one("SELECT id FROM users WHERE email=?", (email,)):
            flash('E-mail já em uso.', 'danger')
        else:
            uid = db_insert(
                "INSERT INTO users (username,email,password_hash,minecraft_nick) VALUES (?,?,?,?)",
                (username, email, generate_password_hash(pwd), mc_nick))
            session.update(user_id=uid, username=username, role='Forasteiro')
            flash(f'Conta criada! Bem-vindo, {username}! 🎮', 'success')
            return redirect(url_for('index'))
    return render_template('auth/register.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Você saiu. Até logo! 👋', 'info')
    return redirect(url_for('index'))


@app.route('/profile/<username>')
def profile(username):
    u = db_one("SELECT id,username,minecraft_nick,role,created_at FROM users WHERE username=?", (username,))
    if not u: abort(404)
    posts = db_q("""
        SELECT p.*,u2.username as author FROM posts p
        JOIN users u2 ON p.author_id=u2.id
        WHERE p.author_id=? AND p.post_type='forum' AND p.status!='archived'
        ORDER BY p.created_at DESC LIMIT 10
    """, (u['id'],))
    timeline_posts = db_q("""
        SELECT p.*,t.event_date FROM posts p
        JOIN timeline t ON t.post_id=p.id
        WHERE p.author_id=? AND p.status!='archived'
        ORDER BY t.event_date DESC LIMIT 5
    """, (u['id'],))
    achievements = db_q("""
        SELECT a.* FROM user_achievements ua
        JOIN achievements a ON ua.achievement_id=a.id
        WHERE ua.user_id=? ORDER BY ua.awarded_at ASC
    """, (u['id'],))
    return render_template('auth/profile.html', profile_user=u,
                           posts=posts, timeline_posts=timeline_posts,
                           achievements=achievements)


# ─────────────────────────────────────────
#  INDEX
# ─────────────────────────────────────────

@app.route('/')
def index():
    featured = db_q("""
        SELECT p.*,u.username as author,u.minecraft_nick,
               COUNT(DISTINCT r.id) as comment_count
        FROM posts p JOIN users u ON p.author_id=u.id
        LEFT JOIN post_reviews r ON r.post_id=p.id
        WHERE p.featured=1 AND p.status='open' AND p.post_type='forum'
        GROUP BY p.id ORDER BY p.created_at DESC LIMIT 3
    """)
    recent = db_q("""
        SELECT p.*,u.username as author,u.minecraft_nick,
               COUNT(DISTINCT r.id) as comment_count
        FROM posts p JOIN users u ON p.author_id=u.id
        LEFT JOIN post_reviews r ON r.post_id=p.id
        WHERE p.status='open' AND p.post_type='forum'
        GROUP BY p.id ORDER BY p.created_at DESC LIMIT 5
    """)
    stats = {
        'users':    (db_one("SELECT COUNT(*) as c FROM users") or {'c':0})['c'],
        'posts':    (db_one("SELECT COUNT(*) as c FROM posts WHERE status!='archived' AND post_type='forum'") or {'c':0})['c'],
        'comments': (db_one("SELECT COUNT(*) as c FROM post_reviews") or {'c':0})['c'],
    }
    current_ver = db_one("SELECT * FROM server_versions WHERE is_current=1 ORDER BY id DESC")
    return render_template('index.html', featured=featured, recent=recent,
                           stats=stats, current_ver=current_ver)


# ─────────────────────────────────────────
#  FORUM
# ─────────────────────────────────────────

@app.route('/forum')
def forum():
    page     = request.args.get('page', 1, type=int)
    per_page = 20
    offset   = (page-1)*per_page
    status   = request.args.get('status','open')
    ver_f    = request.args.get('version','')
    search   = request.args.get('q','')

    conds  = ["p.post_type='forum'"]
    params = []
    if status in ('open','closed','archived'):
        conds.append("p.status=?"); params.append(status)
    if ver_f:
        conds.append("p.version_tag=?"); params.append(ver_f)
    if search:
        conds.append("(p.title LIKE ? OR p.content LIKE ?)")
        params += [f'%{search}%', f'%{search}%']
    where = " AND ".join(conds)

    posts = db_q(f"""
        SELECT p.*,u.username as author,u.minecraft_nick,
               COUNT(DISTINCT r.id) as comment_count
        FROM posts p JOIN users u ON p.author_id=u.id
        LEFT JOIN post_reviews r ON r.post_id=p.id
        WHERE {where} GROUP BY p.id
        ORDER BY p.pinned DESC, p.created_at DESC
        LIMIT ? OFFSET ?
    """, params+[per_page, offset])

    total    = (db_one(f"SELECT COUNT(*) as c FROM posts p WHERE {where}", params) or {'c':0})['c']
    versions = db_q("SELECT name FROM server_versions ORDER BY id DESC")
    return render_template('forum/index.html', posts=posts, page=page,
                           per_page=per_page, total=total, status=status,
                           ver_f=ver_f, search=search, versions=versions,
                           reaction_emojis=REACTION_EMOJIS)


@app.route('/forum/<int:pid>')
def forum_post(pid):
    post = db_one("""
        SELECT p.*,u.username as author,u.minecraft_nick,u.role as author_role
        FROM posts p JOIN users u ON p.author_id=u.id
        WHERE p.id=? AND p.post_type='forum'
    """, (pid,))
    if not post: abort(404)
    post['parsed_images'] = images_outside_the_text(post.get('image_urls'), post.get('content'))
    reviews = comments_of_post(pid)
    reactions  = get_post_reactions(pid)
    user_reacs = get_user_reactions(pid, session.get('user_id'))
    return render_template('forum/post.html', post=post, reviews=reviews,
                           reactions=reactions, user_reacs=user_reacs,
                           reaction_emojis=REACTION_EMOJIS)


@app.route('/forum/new', methods=['GET','POST'])
@login_required
def forum_new():
    if not has_permission('create_post'):
        flash('Sem permissão para criar posts.', 'danger'); abort(403)
    versions = db_q("SELECT name FROM server_versions ORDER BY id DESC")
    if request.method == 'POST':
        title   = request.form.get('title','').strip()
        content = request.form.get('content','').strip()
        ver_tag = request.form.get('version_tag','')
        imgs    = request.form.get('image_urls','[]')
        if not title or not content:
            flash('Título e conteúdo são obrigatórios.', 'danger')
        else:
            pid = db_insert("""
                INSERT INTO posts (author_id,title,content,post_type,version_tag,image_urls)
                VALUES (?,?,?,'forum',?,?)
            """, (session['user_id'], title, content, ver_tag, imgs))
            flash('Post criado! ✅', 'success')
            return redirect(url_for('forum_post', pid=pid))
    return render_template('forum/create.html', versions=versions, post=None)


@app.route('/forum/<int:pid>/edit', methods=['GET','POST'])
@login_required
def forum_edit(pid):
    post = db_one("SELECT * FROM posts WHERE id=? AND post_type='forum'", (pid,))
    if not post: abort(404)
    if post['author_id'] != session['user_id'] and not has_permission('full_admin'):
        abort(403)
    versions = db_q("SELECT name FROM server_versions ORDER BY id DESC")
    if request.method == 'POST':
        title   = request.form.get('title','').strip()
        content = request.form.get('content','').strip()
        ver_tag = request.form.get('version_tag','')
        imgs    = request.form.get('image_urls','[]')
        if not title or not content:
            flash('Título e conteúdo são obrigatórios.', 'danger')
        else:
            db_q("""UPDATE posts SET title=?,content=?,version_tag=?,image_urls=?,
                    updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                 (title, content, ver_tag, imgs, pid))
            flash('Post atualizado! ✅', 'success')
            return redirect(url_for('forum_post', pid=pid))
    return render_template('forum/create.html', versions=versions, post=post)


@app.route('/forum/<int:pid>/react', methods=['POST'])
@login_required
def forum_react(pid):
    if not has_permission('react'):
        return jsonify({'error':'Sem permissão'}), 403
    reaction = (request.json or {}).get('reaction')
    if reaction not in REACTION_EMOJIS:
        return jsonify({'error':'Reação inválida'}), 400
    existing = db_one("SELECT id FROM reactions WHERE post_id=? AND user_id=? AND reaction=?",
                      (pid, session['user_id'], reaction))
    if existing:
        db_q("DELETE FROM reactions WHERE id=?", (existing['id'],))
        added = False
    else:
        db_insert("INSERT OR IGNORE INTO reactions (post_id,user_id,reaction) VALUES (?,?,?)",
                  (pid, session['user_id'], reaction))
        added = True
    count = (db_one("SELECT COUNT(*) as c FROM reactions WHERE post_id=? AND reaction=?",
                    (pid, reaction)) or {'c':0})['c']
    return jsonify({'added':added, 'count':count, 'reaction':reaction})


def comments_of_post(post_id):
    return db_q("""
        SELECT pr.*,u.username,u.minecraft_nick,u.role
        FROM post_reviews pr JOIN users u ON pr.user_id=u.id
        WHERE pr.post_id=? ORDER BY pr.created_at ASC
    """, (post_id,))


def save_comment(post_id, accepted_post_types, page_of_the_post):
    """Comentário de post do fórum ou de evento da timeline. Fica na tabela post_reviews (nome antigo), sempre com review_type 'comment'."""
    page_after_saving = page_of_the_post + '#comments'
    if not has_permission('comment'):
        flash('Você não tem permissão para comentar.', 'danger')
        return redirect(page_after_saving)
    type_placeholders = ','.join('?' for _ in accepted_post_types)
    if not db_one(f"SELECT id FROM posts WHERE id=? AND post_type IN ({type_placeholders})", (post_id, *accepted_post_types)):
        abort(404)
    body = request.form.get('body', '').strip()
    if not body:
        flash('Escreva algo antes de comentar.', 'warning')
        return redirect(page_after_saving)
    if len(body) > MAX_COMMENT_LENGTH:
        flash(f'O comentário pode ter até {MAX_COMMENT_LENGTH} caracteres.', 'warning')
        return redirect(page_after_saving)
    db_insert("INSERT INTO post_reviews (post_id,user_id,review_type,body) VALUES (?,?,'comment',?)",
              (post_id, session['user_id'], body))
    return redirect(page_after_saving)


@app.route('/forum/<int:pid>/comment', methods=['POST'])
@login_required
def forum_comment(pid):
    return save_comment(pid, ('forum',), url_for('forum_post', pid=pid))


@app.route('/forum/<int:pid>/status', methods=['POST'])
@login_required
def forum_status(pid):
    post = db_one("SELECT * FROM posts WHERE id=? AND post_type='forum'", (pid,))
    if not post: abort(404)
    new_status = request.form.get('status')
    if new_status == 'archived' and not has_permission('archive_posts'):
        flash('Sem permissão para arquivar.', 'danger')
        return redirect(url_for('forum_post', pid=pid))
    if post['author_id'] != session['user_id'] and not has_permission('archive_posts'):
        abort(403)
    if new_status in ('open','closed','archived'):
        db_q("UPDATE posts SET status=? WHERE id=?", (new_status, pid))
    return redirect(url_for('forum_post', pid=pid))


# ─────────────────────────────────────────
#  HISTORY / TIMELINE  (completamente separado do fórum)
# ─────────────────────────────────────────

def images_of_each_version_folder():
    """Fotos antigas ficam em static/img/<número da versão>/ (ex: static/img/2/ para a versão 2.0)."""
    base = os.path.join(app.root_path, 'static', 'img')
    version_images = {}
    if os.path.exists(base):
        for folder in sorted(os.listdir(base)):
            folder_path = os.path.join(base, folder)
            if os.path.isdir(folder_path) and folder.isdigit():
                version_images[folder] = [f"/static/img/{folder}/{file_name}" for file_name in sorted(os.listdir(folder_path))
                                          if file_name.lower().endswith(('.png','.jpg','.jpeg','.webp','.gif'))]
    return version_images


def image_folder_of_version(version_name):
    return (version_name or '').split('.')[0]


def choose_entry_that_shows_each_version(timeline):
    """
    A galeria e os jogadores de cada versão aparecem uma vez só: no Marco Principal da versão
    ou, se a versão não tiver marco, no evento mais antigo dela (o começo da história).
    Devolve {id da versão: evento escolhido}.
    """
    entry_that_shows_version = {}
    oldest_first = reversed(timeline)
    for entry in oldest_first:
        version_id = entry['version_id']
        if not version_id:
            continue
        already_chosen = entry_that_shows_version.get(version_id)
        if already_chosen is None or (entry['is_version_milestone'] and not already_chosen['is_version_milestone']):
            entry_that_shows_version[version_id] = entry
    return entry_that_shows_version


def players_of_each_version():
    """{id da versão: jogadores}. Junta quem tem conta no site com os jogadores antigos (sem conta)."""
    players_by_version = {}
    players_with_account = db_q("""
        SELECT vp.version_id,u.username,u.minecraft_nick
        FROM version_players vp JOIN users u ON vp.user_id=u.id
        ORDER BY u.username COLLATE NOCASE
    """)
    former_players = db_q("""
        SELECT vfp.version_id, fp.minecraft_nick AS username, 1 AS is_former_player,
               COALESCE(NULLIF(fp.skin_nick, ''), fp.minecraft_nick) AS minecraft_nick
        FROM version_former_players vfp JOIN former_players fp ON fp.id=vfp.former_player_id
        ORDER BY fp.minecraft_nick COLLATE NOCASE
    """)
    for player in players_with_account + former_players:
        players_by_version.setdefault(player['version_id'], []).append(player)
    return players_by_version


@app.route('/history')
def history():
    chosen_version_id = request.args.get('versao', type=int)
    timeline = db_q("""
        SELECT p.*,u.username as author,u.minecraft_nick,u.role as author_role,
               t.id as timeline_id, t.event_date,t.is_version_milestone,t.version_id,
               sv.name as version_name,
               COUNT(DISTINCT r.id) as reaction_count,
               COUNT(DISTINCT c.id) as comment_count
        FROM posts p JOIN users u ON p.author_id=u.id
        LEFT JOIN timeline t ON t.post_id=p.id
        LEFT JOIN server_versions sv ON sv.id=t.version_id
        LEFT JOIN reactions r ON r.post_id=p.id
        LEFT JOIN post_reviews c ON c.post_id=p.id
        WHERE p.post_type IN ('history','version') AND p.status!='archived'
          AND (? IS NULL OR t.version_id=?)
        GROUP BY p.id
        ORDER BY COALESCE(t.event_date, p.created_at) DESC
    """, (chosen_version_id, chosen_version_id))
    for entry in timeline:
        summary_limit = TIMELINE_MILESTONE_SUMMARY_LENGTH if entry['is_version_milestone'] else TIMELINE_SUMMARY_LENGTH
        entry['summary'] = summary_by_whole_paragraphs(entry['content'], summary_limit)
        entry['is_summary_cut'] = len(entry['summary']) < len(entry['content'] or '')
        all_images = parse_images(entry.get('image_urls')) + [
            address for address in images_in_markdown(entry['content']) if is_safe_image_address(address)]
        entry['parsed_images'] = [address for address in dict.fromkeys(all_images) if address not in entry['summary']]

    version_images = images_of_each_version_folder()
    players_by_version = players_of_each_version()
    entry_that_shows_version = choose_entry_that_shows_each_version(timeline)
    for entry in timeline:
        entry['version_gallery'] = []
        entry['version_players'] = []
    for version_id, entry in entry_that_shows_version.items():
        entry['version_gallery'] = version_images.get(image_folder_of_version(entry['version_name']), [])
        entry['version_players'] = players_by_version.get(version_id, [])

    versions = db_q("SELECT * FROM server_versions ORDER BY id DESC")
    versions_without_events = []
    for version in versions:
        is_hidden_by_filter = chosen_version_id is not None and version['id'] != chosen_version_id
        images = version_images.get(image_folder_of_version(version['name']), [])
        players = players_by_version.get(version['id'], [])
        has_something_to_show = images or players
        if has_something_to_show and not is_hidden_by_filter and version['id'] not in entry_that_shows_version:
            versions_without_events.append({'name': version['name'], 'images': images, 'players': players})

    return render_template('history/index.html', timeline=timeline, versions=versions,
                           chosen_version_id=chosen_version_id,
                           versions_without_events=versions_without_events)


@app.route('/history/<int:hid>')
def history_view(hid):
    post = db_one("""
        SELECT p.*,u.username as author,u.minecraft_nick,u.role as author_role,
               t.event_date,t.is_version_milestone,t.version_id,sv.name as version_name
        FROM posts p JOIN users u ON p.author_id=u.id
        LEFT JOIN timeline t ON t.post_id=p.id
        LEFT JOIN server_versions sv ON sv.id=t.version_id
        WHERE p.id=? AND p.post_type IN ('history','version')
    """, (hid,))
    if not post: abort(404)
    post['parsed_images'] = images_outside_the_text(post.get('image_urls'), post.get('content'))
    reactions  = get_post_reactions(hid)
    user_reacs = get_user_reactions(hid, session.get('user_id'))
    return render_template('history/post.html', post=post, reviews=comments_of_post(hid),
                           reactions=reactions, user_reacs=user_reacs,
                           reaction_emojis=REACTION_EMOJIS)


@app.route('/history/<int:hid>/comment', methods=['POST'])
@login_required
def history_comment(hid):
    return save_comment(hid, ('history', 'version'), url_for('history_view', hid=hid))


@app.route('/history/new', methods=['GET','POST'])
@login_required
def history_new():
    if not has_permission('post_timeline'):
        flash('Sem permissão para publicar na timeline.', 'danger'); abort(403)
    versions = db_q("SELECT * FROM server_versions ORDER BY id DESC")
    if request.method == 'POST':
        title      = request.form.get('title','').strip()
        content    = request.form.get('content','').strip()
        event_date = request.form.get('event_date','').strip()
        version_id = request.form.get('version_id') or None
        imgs       = request.form.get('image_urls','[]')
        if not all([title, content, event_date]):
            flash('Título, conteúdo e data são obrigatórios.', 'danger')
        else:
            ver_tag = ''
            if version_id:
                v = db_one("SELECT name FROM server_versions WHERE id=?", (version_id,))
                if v: ver_tag = v['name']
            pid = db_insert("""
                INSERT INTO posts (author_id,title,content,post_type,version_tag,image_urls)
                VALUES (?,?,?,'history',?,?)
            """, (session['user_id'], title, content, ver_tag, imgs))
            db_insert("INSERT INTO timeline (post_id,event_date,version_id) VALUES (?,?,?)",
                      (pid, event_date, version_id))
            flash('Evento adicionado à timeline! 📅', 'success')
            return redirect(url_for('history_view', hid=pid))
    return render_template('history/create.html', versions=versions, post=None)


@app.route('/history/<int:hid>/edit', methods=['GET','POST'])
@login_required
def history_edit(hid):
    post = db_one("""
        SELECT p.*,t.event_date,t.version_id
        FROM posts p LEFT JOIN timeline t ON t.post_id=p.id
        WHERE p.id=? AND p.post_type IN ('history','version')
    """, (hid,))
    if not post: abort(404)
    if post['author_id'] != session['user_id'] and not has_permission('full_admin'):
        abort(403)
    versions = db_q("SELECT * FROM server_versions ORDER BY id DESC")
    if request.method == 'POST':
        title      = request.form.get('title','').strip()
        content    = request.form.get('content','').strip()
        event_date = request.form.get('event_date','').strip()
        version_id = request.form.get('version_id') or None
        imgs       = request.form.get('image_urls','[]')
        if not all([title, content, event_date]):
            flash('Título, conteúdo e data são obrigatórios.', 'danger')
        else:
            ver_tag = ''
            if version_id:
                v = db_one("SELECT name FROM server_versions WHERE id=?", (version_id,))
                if v: ver_tag = v['name']
            db_q("""UPDATE posts SET title=?,content=?,version_tag=?,image_urls=?,
                    updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                 (title, content, ver_tag, imgs, hid))
            db_q("UPDATE timeline SET event_date=?,version_id=? WHERE post_id=?",
                 (event_date, version_id, hid))
            flash('Evento atualizado! ✅', 'success')
            return redirect(url_for('history_view', hid=hid))
    return render_template('history/create.html', versions=versions, post=post)


@app.route('/history/<int:hid>/react', methods=['POST'])
@login_required
def history_react(hid):
    if not has_permission('react'):
        return jsonify({'error':'Sem permissão'}), 403
    reaction = (request.json or {}).get('reaction')
    if reaction not in REACTION_EMOJIS:
        return jsonify({'error':'Reação inválida'}), 400
    existing = db_one("SELECT id FROM reactions WHERE post_id=? AND user_id=? AND reaction=?",
                      (hid, session['user_id'], reaction))
    if existing:
        db_q("DELETE FROM reactions WHERE id=?", (existing['id'],))
        added = False
    else:
        db_insert("INSERT OR IGNORE INTO reactions (post_id,user_id,reaction) VALUES (?,?,?)",
                  (hid, session['user_id'], reaction))
        added = True
    count = (db_one("SELECT COUNT(*) as c FROM reactions WHERE post_id=? AND reaction=?",
                    (hid, reaction)) or {'c':0})['c']
    return jsonify({'added':added,'count':count,'reaction':reaction})


# ─────────────────────────────────────────
#  PLAYERS
# ─────────────────────────────────────────

@app.route('/players')
def players():
    role_filter = request.args.get('role','')
    search      = request.args.get('q','')
    conds  = ["banned=0"]
    params = []
    if role_filter and role_filter in ROLES_ORDER:
        conds.append("role=?"); params.append(role_filter)
    if search:
        conds.append("(username LIKE ? OR minecraft_nick LIKE ?)")
        params += [f'%{search}%', f'%{search}%']
    where   = " AND ".join(conds)
    players_list = db_q(f"""
        SELECT id,username,minecraft_nick,role,created_at FROM users
        WHERE {where}
        ORDER BY CASE role
            WHEN 'Master' THEN 1 WHEN 'Moderador' THEN 2
            WHEN 'Jogador' THEN 3 ELSE 4 END, created_at ASC
    """, params)
    post_counts = {r['author_id']: r['c'] for r in db_q(
        "SELECT author_id,COUNT(*) as c FROM posts WHERE status!='archived' AND post_type='forum' GROUP BY author_id")}
    for p in players_list:
        p['post_count'] = post_counts.get(p['id'], 0)
    former_players = [] if role_filter else former_players_with_versions(search)
    return render_template('players.html', players=players_list, former_players=former_players,
                           roles=ROLES_ORDER, role_filter=role_filter, search=search)


# ─────────────────────────────────────────
#  MAPAS DAS SEEDS
# ─────────────────────────────────────────

CHUNKSCAN_EMBED_ADDRESS = 'https://chunkscan.com/embed/'


def is_valid_seed(seed):
    """Seed do Minecraft é um número inteiro (Java vai até 19 dígitos, com ou sem sinal de menos)."""
    return re.fullmatch(r'-?\d{1,20}', seed) is not None


def embed_address_from_pasted_text(pasted_text):
    """Aceita o código <iframe> inteiro que o ChunkScan dá para copiar, ou só o endereço dele."""
    iframe_source = re.search(r'src="([^"]+)"', pasted_text)
    address = iframe_source.group(1) if iframe_source else pasted_text
    return html.unescape(address).strip()


def checked_seed_and_map(typed_seed, pasted_map):
    """
    Confere a seed e o mapa embutido digitados na criação ou na edição de uma versão.
    Devolve (seed, endereço do mapa, None) quando está tudo certo, ou (None, None, mensagem de erro).
    """
    seed = typed_seed.strip()
    seed_map_url = embed_address_from_pasted_text(pasted_map)
    if seed and not is_valid_seed(seed):
        return None, None, 'Seed inválida: use só o número da seed (pode começar com sinal de menos).'
    if seed_map_url and not seed_map_url.startswith(CHUNKSCAN_EMBED_ADDRESS):
        return None, None, 'Mapa embutido inválido: cole o código de embed do ChunkScan (Share > Embed).'
    return seed, seed_map_url, None


def map_embed_address(version):
    """Usa o mapa embutido cadastrado; sem ele, monta o mapa Java da seed."""
    if version['seed_map_url']:
        return version['seed_map_url']
    return f"{CHUNKSCAN_EMBED_ADDRESS}map?" + urlencode({'seed': version['seed'], 'edition': 'java'})


def map_page_address(embed_address, seed):
    """Página do mapa no site do ChunkScan, aberta na mesma edição e posição do mapa embutido."""
    embed_options = dict(parse_qsl(urlsplit(embed_address).query))
    edition = 'bedrock' if embed_options.get('edition') == 'bedrock' else 'java'
    position = {option: embed_options[option] for option in ('x', 'z', 'zoom') if option in embed_options}
    page_address = f"https://chunkscan.com/seed-map/{edition}/{seed}"
    return page_address + ('#' + urlencode(position) if position else '')


@app.route('/seeds')
def seeds():
    versions_with_seed = db_q("""SELECT id, name, is_current, seed, seed_map_url
                                 FROM server_versions WHERE seed != '' ORDER BY id DESC""")
    if not versions_with_seed:
        return render_template('seeds.html', versions=[], shown_version=None)

    chosen_version_id = request.args.get('versao', type=int)
    current_version = next((version for version in versions_with_seed if version['is_current']), versions_with_seed[0])
    shown_version = next((version for version in versions_with_seed if version['id'] == chosen_version_id), current_version)
    shown_version['embed_address'] = map_embed_address(shown_version)
    shown_version['page_address'] = map_page_address(shown_version['embed_address'], shown_version['seed'])
    return render_template('seeds.html', versions=versions_with_seed, shown_version=shown_version)


# ─────────────────────────────────────────
#  REVIEW / MODERATION
# ─────────────────────────────────────────

@app.route('/review/<int:rid>/delete', methods=['POST'])
@login_required
def delete_review(rid):
    rev = db_one("SELECT * FROM post_reviews WHERE id=?", (rid,))
    if not rev: abort(404)
    if rev['user_id'] != session['user_id'] and not has_permission('soft_delete_comments'):
        abort(403)
    db_q("DELETE FROM post_reviews WHERE id=?", (rid,))
    flash('Review removida.', 'success')
    return redirect(request.referrer or url_for('forum'))


# ─────────────────────────────────────────
#  IMAGE UPLOAD
# ─────────────────────────────────────────

@app.route('/upload', methods=['POST'])
@login_required
def upload_image():
    if not has_permission('upload_photos'):
        return jsonify({'error': 'Sem permissão'}), 403
    sent_file = request.files.get('file')
    if not sent_file:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    image_format = detect_image_format(sent_file)
    if not image_format:
        return jsonify({'error': 'Envie uma imagem PNG, JPG, GIF ou WEBP'}), 400
    uploader = UploadImage(local_folder=os.path.join(app.root_path, 'static', 'uploads'))
    try:
        url = uploader.save(sent_file.read(), image_format, session['user_id'])
    except Exception as error:
        app.logger.error(f"Falha ao guardar imagem: {error}")
        return jsonify({'error': 'Não foi possível guardar a imagem agora'}), 500
    return jsonify({'url': url})


@app.route('/markdown-preview', methods=['POST'])
@login_required
def markdown_preview():
    """Pré-visualização do editor: o mesmo HTML que o post vai ter depois de publicado (com imagens e vídeos)."""
    text = (request.json or {}).get('text', '')
    if not isinstance(text, str):
        return jsonify({'error': 'Texto inválido'}), 400
    return jsonify({'html': render_post_markdown(text[:MAX_POST_LENGTH])})


# ─────────────────────────────────────────
#  ADMIN
# ─────────────────────────────────────────

@app.route('/admin')
@login_required
def admin_dashboard():
    if not has_permission('view_admin'): abort(403)
    stats = {
        'users':   (db_one("SELECT COUNT(*) as c FROM users") or {'c':0})['c'],
        'posts':   (db_one("SELECT COUNT(*) as c FROM posts WHERE post_type='forum'") or {'c':0})['c'],
        'comments': (db_one("SELECT COUNT(*) as c FROM post_reviews") or {'c':0})['c'],
        'banned':  (db_one("SELECT COUNT(*) as c FROM users WHERE banned=1") or {'c':0})['c'],
    }
    recent_users = db_q("SELECT * FROM users ORDER BY created_at DESC LIMIT 8")
    recent_posts = db_q("""
        SELECT p.*,u.username as author FROM posts p
        JOIN users u ON p.author_id=u.id
        WHERE p.post_type='forum'
        ORDER BY p.created_at DESC LIMIT 8
    """)
    return render_template('admin/dashboard.html', stats=stats,
                           recent_users=recent_users, recent_posts=recent_posts)


@app.route('/admin/users')
@login_required
def admin_users():
    if not has_permission('view_admin'): abort(403)
    q = request.args.get('q','')
    users = db_q("SELECT * FROM users WHERE username LIKE ? OR email LIKE ? ORDER BY created_at DESC",
                 (f'%{q}%',f'%{q}%')) if q else db_q("SELECT * FROM users ORDER BY created_at DESC")
    return render_template('admin/users.html', users=users, search=q, roles=ROLES_ORDER)


@app.route('/admin/users/<int:uid>/ban', methods=['POST'])
@login_required
def admin_ban(uid):
    if not has_permission('ban_users'): abort(403)
    target = db_one("SELECT * FROM users WHERE id=?", (uid,))
    if not target: abort(404)
    if target['role'] == 'Master':
        flash('Não é possível banir um Master.','danger')
        return redirect(url_for('admin_users'))
    if uid == session['user_id']:
        flash('Você não pode se banir.','danger')
        return redirect(url_for('admin_users'))
    if not has_permission('full_admin') and target['role'] not in ('Forasteiro','Jogador'):
        flash('Sem permissão para banir este cargo.','danger')
        return redirect(url_for('admin_users'))
    db_q("UPDATE users SET banned=1,ban_reason=?,banned_by=? WHERE id=?",
         (request.form.get('reason',''), session['user_id'], uid))
    flash(f'{target["username"]} banido.','success')
    return redirect(url_for('admin_users'))


@app.route('/admin/users/<int:uid>/unban', methods=['POST'])
@login_required
def admin_unban(uid):
    if not has_permission('ban_users'): abort(403)
    db_q("UPDATE users SET banned=0,ban_reason='' WHERE id=?", (uid,))
    flash('Usuário desbanido.','success')
    return redirect(url_for('admin_users'))


@app.route('/admin/users/<int:uid>/role', methods=['POST'])
@login_required
def admin_change_role(uid):
    if not has_permission('manage_roles'): abort(403)
    target = db_one("SELECT * FROM users WHERE id=?", (uid,))
    if not target: abort(404)
    new_role = request.form.get('role')
    if new_role not in ROLES_ORDER:
        flash('Cargo inválido.','danger'); return redirect(url_for('admin_users'))
    if new_role == 'Master' and not has_permission('full_admin'):
        flash('Apenas Masters podem promover Masters.','danger')
        return redirect(url_for('admin_users'))
    db_q("UPDATE users SET role=? WHERE id=?", (new_role, uid))
    flash(f'Cargo de {target["username"]} → {new_role}.','success')
    return redirect(url_for('admin_users'))


@app.route('/admin/versions')
@login_required
def admin_versions():
    if not has_permission('manage_versions'): abort(403)
    versions = db_q("SELECT * FROM server_versions ORDER BY id DESC")
    all_users = db_q("SELECT id,username,minecraft_nick FROM users WHERE banned=0 ORDER BY username")
    vp_rows = db_q("SELECT version_id,user_id FROM version_players")
    version_player_map = {}
    for row in vp_rows:
        version_player_map.setdefault(row['version_id'], []).append(row['user_id'])
    all_former_players = db_q("""SELECT id, minecraft_nick, COALESCE(NULLIF(skin_nick, ''), minecraft_nick) AS skin_source
                                 FROM former_players ORDER BY minecraft_nick COLLATE NOCASE""")
    former_players_of_each_version = {}
    for row in db_q("SELECT version_id, former_player_id FROM version_former_players"):
        former_players_of_each_version.setdefault(row['version_id'], []).append(row['former_player_id'])
    return render_template('admin/versions.html', versions=versions,
                           all_users=all_users, version_player_map=version_player_map,
                           all_former_players=all_former_players,
                           former_players_of_each_version=former_players_of_each_version)


@app.route('/admin/versions/new', methods=['POST'])
@login_required
def admin_version_new():
    if not has_permission('manage_versions'): abort(403)
    name        = request.form.get('name','').strip()
    description = request.form.get('description','').strip()
    start_date  = request.form.get('start_date','').strip()
    end_date    = request.form.get('end_date','').strip()
    is_current  = 1 if request.form.get('is_current') else 0
    if not name:
        flash('Nome é obrigatório.','danger'); return redirect(url_for('admin_versions'))
    seed, seed_map_url, seed_error = checked_seed_and_map(request.form.get('seed', ''), request.form.get('seed_map_url', ''))
    if seed_error:
        flash(f'A versão não foi criada. {seed_error}', 'danger')
        return redirect(url_for('admin_versions'))
    if is_current:
        db_q("UPDATE server_versions SET is_current=0")
    vid = db_insert("""
        INSERT INTO server_versions (name,description,start_date,end_date,is_current,seed,seed_map_url)
        VALUES (?,?,?,?,?,?,?)
    """, (name, description, start_date, end_date, is_current, seed, seed_map_url))
    if vid:
        post_content = f"# 🎮 Versão {name} — Servidor Reliquia\n\n{description}\n\n---\n*Post oficial de lançamento da versão {name}.*"
        pid = db_insert("""
            INSERT INTO posts (author_id,title,content,post_type,version_tag,pinned,featured)
            VALUES (?,?,?,'version',?,1,1)
        """, (session['user_id'], f"🎮 Versão {name} — Servidor Reliquia", post_content, name))
        if pid:
            db_insert("INSERT INTO timeline (post_id,event_date,is_version_milestone,version_id) VALUES (?,?,1,?)",
                      (pid, start_date or datetime.now().strftime('%Y-%m-%d'), vid))
            db_q("UPDATE server_versions SET post_id=? WHERE id=?", (pid, vid))
    flash(f'Versão {name} criada! 🎉','success')
    return redirect(url_for('admin_versions'))


@app.route('/admin/versions/<int:vid>/edit', methods=['POST'])
@login_required
def admin_version_edit(vid):
    if not has_permission('manage_versions'): abort(403)
    if not db_one("SELECT id FROM server_versions WHERE id=?", (vid,)): abort(404)
    fields_of_the_edit_form = ['name', 'description', 'start_date', 'end_date', 'map_zip', 'map_mcworld',
                               'seed', 'seed_map_url']
    missing_fields = [field for field in fields_of_the_edit_form if field not in request.form]
    if missing_fields:
        flash('A versão não foi salva: o formulário chegou incompleto. Recarregue a página e tente de novo.', 'danger')
        return redirect(url_for('admin_versions'))

    seed, seed_map_url, seed_error = checked_seed_and_map(request.form['seed'], request.form['seed_map_url'])
    if seed_error:
        flash(seed_error, 'danger')
        return redirect(url_for('admin_versions'))

    is_current = 1 if request.form.get('is_current') else 0
    if is_current: db_q("UPDATE server_versions SET is_current=0")
    db_q("""UPDATE server_versions SET name=?,description=?,start_date=?,end_date=?,
            is_current=?,map_zip=?,map_mcworld=?,seed=?,seed_map_url=? WHERE id=?""",
         (request.form['name'], request.form['description'],
          request.form['start_date'], request.form['end_date'],
          is_current, request.form['map_zip'], request.form['map_mcworld'], seed, seed_map_url, vid))
    flash('Versão atualizada.','success')
    return redirect(url_for('admin_versions'))


@app.route('/admin/versions/<int:vid>/players', methods=['POST'])
@login_required
def admin_version_players(vid):
    """Quem jogou a versão: contas do site (player_ids) e jogadores antigos sem conta (former_player_ids)."""
    if not has_permission('manage_versions'): abort(403)
    if not db_one("SELECT id FROM server_versions WHERE id=?", (vid,)): abort(404)
    # Checkbox desmarcado não vem no formulário; este campo escondido prova que as duas listas vieram da tela.
    if request.form.get('player_lists_sent') != '1':
        flash('Os jogadores não foram salvos: o formulário chegou incompleto. Recarregue a página e tente de novo.', 'danger')
        return redirect(url_for('admin_versions'))
    existing_user_ids = {row['id'] for row in db_q("SELECT id FROM users")}
    existing_former_player_ids = {row['id'] for row in db_q("SELECT id FROM former_players")}
    chosen_user_ids = [int(uid) for uid in request.form.getlist('player_ids') if uid.isdigit() and int(uid) in existing_user_ids]
    chosen_former_player_ids = [int(fid) for fid in request.form.getlist('former_player_ids')
                                if fid.isdigit() and int(fid) in existing_former_player_ids]

    db_q("DELETE FROM version_players WHERE version_id=?", (vid,))
    for user_id in chosen_user_ids:
        db_insert("INSERT OR IGNORE INTO version_players (version_id,user_id) VALUES (?,?)", (vid, user_id))
    db_q("DELETE FROM version_former_players WHERE version_id=?", (vid,))
    for former_player_id in chosen_former_player_ids:
        db_insert("INSERT OR IGNORE INTO version_former_players (version_id,former_player_id) VALUES (?,?)",
                  (vid, former_player_id))
    flash('Jogadores da versão atualizados!','success')
    return redirect(url_for('admin_versions'))


@app.route('/admin/versions/<int:vid>/delete', methods=['POST'])
@login_required
def admin_version_delete(vid):
    if not has_permission('manage_versions'): abort(403)
    db_q("DELETE FROM version_players WHERE version_id=?", (vid,))
    db_q("DELETE FROM version_former_players WHERE version_id=?", (vid,))
    db_q("DELETE FROM server_versions WHERE id=?", (vid,))
    flash('Versão removida.','success')
    return redirect(url_for('admin_versions'))


# ─────────────────────────────────────────
#  JOGADORES ANTIGOS (passaram pelo servidor sem conta no site)
# ─────────────────────────────────────────

MINECRAFT_NICK_PATTERN = re.compile(r'^[A-Za-z0-9_]{1,16}$')
FORMER_PLAYERS_PER_PAGE = 30


def nicks_typed_in_the_form(typed_text):
    """Aceita um nick por linha ou vários separados por vírgula, sem repetir."""
    nicks = [nick.strip() for nick in re.split(r'[\n,;]+', typed_text or '') if nick.strip()]
    return list(dict.fromkeys(nicks))


def chosen_version_ids():
    existing_ids = {version['id'] for version in db_q("SELECT id FROM server_versions")}
    chosen = [int(version_id) for version_id in request.form.getlist('version_ids') if version_id.isdigit()]
    return [version_id for version_id in chosen if version_id in existing_ids]


def save_former_player_versions(former_player_id, version_ids):
    db_q("DELETE FROM version_former_players WHERE former_player_id=?", (former_player_id,))
    for version_id in version_ids:
        db_insert("INSERT OR IGNORE INTO version_former_players (version_id,former_player_id) VALUES (?,?)",
                  (version_id, former_player_id))


def former_players_with_versions(search='', limit=None, offset=0):
    """Jogadores antigos com a lista de versões de cada um (uma consulta só para as versões)."""
    query = """SELECT id, minecraft_nick, skin_nick, created_at,
                      COALESCE(NULLIF(skin_nick, ''), minecraft_nick) AS skin_source
               FROM former_players"""
    params = []
    if search:
        query += " WHERE minecraft_nick LIKE ?"
        params.append(f'%{search}%')
    query += " ORDER BY minecraft_nick COLLATE NOCASE"
    if limit:
        query += " LIMIT ? OFFSET ?"
        params += [limit, offset]
    former_players = db_q(query, params)
    versions_by_player = {}
    for row in db_q("""SELECT vfp.former_player_id, sv.id AS version_id, sv.name AS version_name
                       FROM version_former_players vfp JOIN server_versions sv ON sv.id=vfp.version_id
                       ORDER BY sv.id"""):
        versions_by_player.setdefault(row['former_player_id'], []).append(row)
    for former_player in former_players:
        former_player['versions'] = versions_by_player.get(former_player['id'], [])
        former_player['version_ids'] = [version['version_id'] for version in former_player['versions']]
    return former_players


@app.route('/admin/former-players')
@login_required
def admin_former_players():
    if not has_permission('manage_versions'): abort(403)
    search = request.args.get('q', '').strip()
    page = max(request.args.get('page', 1, type=int), 1)
    count_query = "SELECT COUNT(*) AS c FROM former_players" + (" WHERE minecraft_nick LIKE ?" if search else "")
    total = db_one(count_query, [f'%{search}%'] if search else [])['c']
    former_players = former_players_with_versions(search, FORMER_PLAYERS_PER_PAGE, (page - 1) * FORMER_PLAYERS_PER_PAGE)
    versions = db_q("SELECT id,name,is_current FROM server_versions ORDER BY id")
    return render_template('admin/former_players.html', former_players=former_players, versions=versions,
                           search=search, page=page, total=total, per_page=FORMER_PLAYERS_PER_PAGE)


@app.route('/admin/former-players/new', methods=['POST'])
@login_required
def admin_former_players_new():
    if not has_permission('manage_versions'): abort(403)
    version_ids = chosen_version_ids()
    added, invalid, with_account, already_listed = [], [], [], []
    for nick in nicks_typed_in_the_form(request.form.get('nicks')):
        if not MINECRAFT_NICK_PATTERN.match(nick):
            invalid.append(nick)
        elif db_one("SELECT id FROM users WHERE minecraft_nick=? COLLATE NOCASE", (nick,)):
            with_account.append(nick)
        elif db_one("SELECT id FROM former_players WHERE minecraft_nick=?", (nick,)):
            already_listed.append(nick)
        else:
            former_player_id = db_insert("INSERT INTO former_players (minecraft_nick) VALUES (?)", (nick,))
            save_former_player_versions(former_player_id, version_ids)
            added.append(nick)
    if added:
        flash(f'Adicionados: {", ".join(added)}.', 'success')
    if already_listed:
        flash(f'Já estavam na lista: {", ".join(already_listed)}.', 'info')
    if with_account:
        flash(f'Têm conta no site (marque na versão): {", ".join(with_account)}.', 'warning')
    if invalid:
        flash(f'Nick inválido (até 16 letras, números ou _): {", ".join(invalid)}.', 'danger')
    return redirect(url_for('admin_former_players'))


@app.route('/admin/former-players/<int:former_player_id>/edit', methods=['POST'])
@login_required
def admin_former_player_edit(former_player_id):
    """Skin (nick de uma conta original) e versões em que o jogador antigo jogou."""
    if not has_permission('manage_versions'): abort(403)
    former_player = db_one("SELECT minecraft_nick FROM former_players WHERE id=?", (former_player_id,))
    if not former_player: abort(404)
    skin_nick = request.form.get('skin_nick', '').strip()
    if skin_nick and not MINECRAFT_NICK_PATTERN.match(skin_nick):
        flash(f'Skin inválida: "{skin_nick}". Use o nick de uma conta original (até 16 letras, números ou _).', 'danger')
        return redirect(url_for('admin_former_players', q=request.form.get('q', ''), page=request.form.get('page', 1)))
    db_q("UPDATE former_players SET skin_nick=? WHERE id=?", (skin_nick, former_player_id))
    save_former_player_versions(former_player_id, chosen_version_ids())
    flash(f'{former_player["minecraft_nick"]} salvo.', 'success')
    return redirect(url_for('admin_former_players', q=request.form.get('q', ''), page=request.form.get('page', 1)))


@app.route('/admin/former-players/<int:former_player_id>/delete', methods=['POST'])
@login_required
def admin_former_player_delete(former_player_id):
    if not has_permission('manage_versions'): abort(403)
    db_q("DELETE FROM version_former_players WHERE former_player_id=?", (former_player_id,))
    db_q("DELETE FROM former_players WHERE id=?", (former_player_id,))
    flash('Jogador removido da lista.', 'success')
    return redirect(url_for('admin_former_players'))


@app.route('/admin/settings', methods=['GET','POST'])
@login_required
def admin_settings():
    if not has_permission('manage_settings'): abort(403)
    if request.method == 'POST':
        keys = ['server_name','server_ip','server_ip_visible','home_title',
                'home_subtitle','home_description','discord_url','maintenance_mode']
        for k in keys:
            v = '1' if request.form.get(k) else '0' if k in ('server_ip_visible','maintenance_mode') else request.form.get(k,'')
            db_q("INSERT OR REPLACE INTO site_settings (key,value) VALUES (?,?)", (k,v))
        flash('Configurações salvas! ✅','success')
        return redirect(url_for('admin_settings'))
    settings = {r['key']:r['value'] for r in db_q("SELECT key,value FROM site_settings")}
    return render_template('admin/settings.html', settings=settings)


@app.route('/admin/posts')
@login_required
def admin_posts():
    if not has_permission('view_admin'): abort(403)
    posts = db_q("""
        SELECT p.*,u.username as author FROM posts p
        JOIN users u ON p.author_id=u.id
        WHERE p.post_type='forum'
        ORDER BY p.created_at DESC
    """)
    return render_template('admin/posts.html', posts=posts)


@app.route('/admin/posts/<int:pid>/toggle-featured', methods=['POST'])
@login_required
def toggle_featured(pid):
    if not has_permission('manage_featured'): abort(403)
    post = db_one("SELECT featured FROM posts WHERE id=?", (pid,))
    if post: db_q("UPDATE posts SET featured=? WHERE id=?", (0 if post['featured'] else 1, pid))
    return redirect(request.referrer or url_for('admin_posts'))


@app.route('/admin/posts/<int:pid>/toggle-pinned', methods=['POST'])
@login_required
def toggle_pinned(pid):
    if not has_permission('pin_posts'): abort(403)
    post = db_one("SELECT pinned FROM posts WHERE id=?", (pid,))
    if post: db_q("UPDATE posts SET pinned=? WHERE id=?", (0 if post['pinned'] else 1, pid))
    return redirect(request.referrer or url_for('admin_posts'))


@app.route('/admin/permissions', methods=['GET','POST'])
@login_required
def admin_permissions():
    if not has_permission('full_admin'): abort(403)
    if request.method == 'POST':
        role = request.form.get('role_name')
        if role in ROLES_ORDER:
            perms = {k: (k in request.form) for k in PERMISSION_LABELS}
            db_q("INSERT OR REPLACE INTO role_permissions (role_name,permissions) VALUES (?,?)",
                 (role, json.dumps(perms)))
            flash(f'Permissões de {role} atualizadas! ✅','success')
        return redirect(url_for('admin_permissions'))
    roles_perms = {r: get_role_permissions(r) for r in ROLES_ORDER}
    return render_template('admin/permissions.html', roles_perms=roles_perms,
                           permission_labels=PERMISSION_LABELS, roles=ROLES_ORDER)


@app.route('/admin/achievements', methods=['GET','POST'])
@login_required
def admin_achievements():
    if not has_permission('full_admin'): abort(403)
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'create':
            db_insert("INSERT INTO achievements (name,description,icon,color) VALUES (?,?,?,?)",
                      (request.form['name'], request.form.get('description',''),
                       request.form.get('icon','nether_star'), request.form.get('color','#FFAA00')))
            flash('Conquista criada!','success')
        elif action == 'award':
            uid = request.form.get('user_id')
            aid = request.form.get('achievement_id')
            if uid and aid:
                db_insert("INSERT OR IGNORE INTO user_achievements (user_id,achievement_id,awarded_by) VALUES (?,?,?)",
                          (uid, aid, session['user_id']))
                flash('Conquista concedida!','success')
        elif action == 'revoke':
            db_q("DELETE FROM user_achievements WHERE user_id=? AND achievement_id=?",
                 (request.form['user_id'], request.form['achievement_id']))
            flash('Conquista removida.','success')
        elif action == 'delete_ach':
            db_q("DELETE FROM user_achievements WHERE achievement_id=?", (request.form['achievement_id'],))
            db_q("DELETE FROM achievements WHERE id=?", (request.form['achievement_id'],))
            flash('Conquista deletada.','success')
        return redirect(url_for('admin_achievements'))
    achievements = db_q("SELECT * FROM achievements ORDER BY name")
    users        = db_q("SELECT id,username FROM users WHERE banned=0 ORDER BY username")
    awarded      = db_q("""
        SELECT ua.*,u.username,a.name as ach_name,a.icon,a.color
        FROM user_achievements ua
        JOIN users u ON ua.user_id=u.id
        JOIN achievements a ON ua.achievement_id=a.id
        ORDER BY ua.awarded_at DESC
    """)
    return render_template('admin/achievements.html',
                           achievements=achievements, users=users, awarded=awarded,
                           mc_items=MC_ITEMS)


# ─────────────────────────────────────────
#  ERRORS
# ─────────────────────────────────────────

@app.errorhandler(403)
def err_403(e): return render_template('errors/403.html'), 403
@app.errorhandler(404)
def err_404(e): return render_template('errors/404.html'), 404
@app.errorhandler(500)
def err_500(e): return render_template('errors/500.html'), 500


@app.errorhandler(400)
def err_400(e): return render_template('errors/400.html', message=e.description), 400


if __name__ == '__main__':
    app.run(debug=IS_LOCAL_ENVIRONMENT, host='0.0.0.0', port=4589)
