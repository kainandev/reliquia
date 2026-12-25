"""
Páginas da Wiki do SurvivalServerPlus. Só leitura: todo o conteúdo vem de wiki/data/wiki.json.
"""
import json
from urllib.parse import quote

import markdown2
from flask import Blueprint, render_template, abort
from markupsafe import escape

from database.connection import db_q

from wiki.data_loader import wiki_data, find_by_id

wiki_blueprint = Blueprint('wiki', __name__, url_prefix='/wiki')

# Mago do plugin → qual tela ele abre e o nome em português.
MAGE_PAGES = {
    'witch': {'slug': 'bruxa', 'name': 'Bruxa', 'shop': 'rune_table'},
    'evoker': {'slug': 'invocador', 'name': 'Invocador', 'shop': 'evoker'},
    'illusioner': {'slug': 'ilusionista', 'name': 'Ilusionista', 'shop': 'illusionist'},
}


def guide_html(markdown_text):
    return markdown2.markdown(markdown_text, safe_mode='escape', extras=['tables', 'fenced-code-blocks', 'header-ids'])


# Quantos jogadores de exemplo os menus dos guias usam (__PLAYER1__ até __PLAYER20__, ver tools/wiki_builder/plugin_menus.py).
EXAMPLE_PLAYER_SLOTS = 20
# Os menus de exemplo precisam de pelo menos 5 jogadores (spawn e bases do teleportador, permissões do terreno).
# Se o site tiver menos, completa com estes nomes, sem repetir.
MINIMUM_EXAMPLE_PLAYERS = 5
FALLBACK_PLAYER_NICKS = ['Notch', 'Jeb_', 'Dinnerbone', 'Grumm', 'Herobrine']
NO_PLAYER = '__NO_PLAYER__'


def site_players():
    """
    Quem joga no servidor: contas do site com nick e jogadores antigos, sem repetir.
    Cada um vem com o nick (mostrado) e a skin (nick da conta original usada na cabeça; jogador antigo pode ter outra).
    """
    rows = db_q("""SELECT minecraft_nick AS nick, minecraft_nick AS skin FROM users WHERE banned=0 AND minecraft_nick != ''
                   UNION SELECT minecraft_nick, COALESCE(NULLIF(skin_nick, ''), minecraft_nick) FROM former_players
                   ORDER BY 1 COLLATE NOCASE""")
    players_by_nick = {}
    for row in rows:
        players_by_nick.setdefault(row['nick'].lower(), (row['nick'], row['skin']))
    return list(players_by_nick.values())[:EXAMPLE_PLAYER_SLOTS]


def visuals_with_site_players(visuals):
    """
    Troca os jogadores de exemplo dos menus pelos jogadores do site.
    O nick entra escapado para HTML (texto) e para endereço (cabeça do jogador), nunca cru.
    """
    if not visuals:
        return visuals
    players = site_players()
    for fallback_nick in FALLBACK_PLAYER_NICKS:
        if len(players) >= MINIMUM_EXAMPLE_PLAYERS:
            break
        if fallback_nick.lower() not in (nick.lower() for nick, _ in players):
            players.append((fallback_nick, fallback_nick))
    text = json.dumps(visuals)
    for number in range(EXAMPLE_PLAYER_SLOTS, 0, -1):
        nick, skin = players[number - 1] if number <= len(players) else (NO_PLAYER, NO_PLAYER)
        text = text.replace(f'__PLAYER{number}_URL__', quote(skin, safe=''))
        text = text.replace(f'__PLAYER{number}__', json.dumps(str(escape(nick)))[1:-1])
    visuals = json.loads(text)
    remove_slots_without_player(visuals)
    return visuals


def remove_slots_without_player(value):
    """Esvazia os slots de jogadores de exemplo que sobraram (ex.: cabeças a mais no /skin), em qualquer menu."""
    if isinstance(value, list):
        for item in value:
            remove_slots_without_player(item)
    elif isinstance(value, dict):
        if 'slots' in value:
            value['slots'] = [None if slot and NO_PLAYER in slot.get('name_html', '') else slot for slot in value['slots']]
        for item in value.values():
            remove_slots_without_player(item)


def mage_by_slug(slug):
    for mage in wiki_data()['mages']:
        page = MAGE_PAGES.get(mage['id'])
        if page and page['slug'] == slug:
            return mage, page
    return None, None


@wiki_blueprint.context_processor
def wiki_navigation():
    """A árvore lateral aparece em toda página da Wiki."""
    data = wiki_data()
    mages = [dict(mage, **MAGE_PAGES[mage['id']]) for mage in data['mages'] if mage['id'] in MAGE_PAGES]
    return dict(wiki=data, wiki_mages=mages)


@wiki_blueprint.route('/')
def index():
    return render_template('wiki/index.html')


@wiki_blueprint.route('/bosses/<boss_id>')
def boss(boss_id):
    found = find_by_id(wiki_data()['bosses'], boss_id)
    if not found:
        abort(404)
    return render_template('wiki/boss.html', boss=found)


@wiki_blueprint.route('/magos/<slug>')
def mage(slug):
    found, page = mage_by_slug(slug)
    if not found:
        abort(404)
    return render_template('wiki/mage.html', mage=found, page=page, shop=wiki_data()[page['shop']])


@wiki_blueprint.route('/mobs')
def mobs():
    return render_template('wiki/mobs.html')


@wiki_blueprint.route('/bosses-comuns')
def wild_bosses():
    return render_template('wiki/wild_bosses.html')


@wiki_blueprint.route('/familiares')
def familiars():
    return render_template('wiki/familiars.html')


@wiki_blueprint.route('/encantamentos')
def enchantments():
    return render_template('wiki/enchantments.html')


@wiki_blueprint.route('/villagers-e-receitas')
def villagers_and_recipes():
    return render_template('wiki/villagers.html')


@wiki_blueprint.route('/conquistas')
def achievements():
    return render_template('wiki/achievements.html')


@wiki_blueprint.route('/comandos')
def commands():
    return render_template('wiki/article.html', title='Comandos', article_html=guide_html(wiki_data()['commands_markdown']))


@wiki_blueprint.route('/guia/<slug>')
def guide(slug):
    found = find_by_id(wiki_data()['guides'], slug, key='slug')
    if not found:
        abort(404)
    visuals = visuals_with_site_players(wiki_data().get('guide_visuals', {}).get(slug))
    return render_template('wiki/article.html', title=found['title'], article_html=guide_html(found['markdown']),
                           guide=found, visuals=visuals)
