"""
Páginas da Wiki do SurvivalServerPlus. Só leitura: todo o conteúdo vem de wiki/data/wiki.json.
"""
import markdown2
from flask import Blueprint, render_template, abort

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
    return render_template('wiki/article.html', title=found['title'], article_html=guide_html(found['markdown']), guide=found)
