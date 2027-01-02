"""
Gera os dados da Wiki a partir do plugin SurvivalServerPlus.

Uso (na pasta do site):
    .venv/bin/python tools/build_wiki.py
    .venv/bin/python tools/build_wiki.py --plugin ../SurvivalServerPlus --minecraft ~/.minecraft --version 26.3

Gera:
    wiki/data/wiki.json      textos, itens, lojas e bosses (lido pelo site)
    static/wiki/icons/       ícone de cada item
    static/wiki/models/      modelo 3D e textura de cada mob
    static/wiki/music/       música (disco) da luta de cada boss

Depois de rodar, confira o site e faça commit desses arquivos: o servidor não precisa do plugin nem do Minecraft.
Precisa de: pyyaml e pillow (requirements.txt).
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime

TOOLS_FOLDER = os.path.dirname(os.path.abspath(__file__))
SITE_FOLDER = os.path.dirname(TOOLS_FOLDER)
sys.path.insert(0, TOOLS_FOLDER)

from wiki_builder.entity_models import EntityModels  # noqa: E402
from wiki_builder.item_values import ItemValues  # noqa: E402
from wiki_builder.minecraft_assets import MinecraftAssets  # noqa: E402
from wiki_builder.plugin_menus import PluginMenus  # noqa: E402
from wiki_builder.plugin_reader import PluginReader  # noqa: E402

ICONS_FOLDER = os.path.join(SITE_FOLDER, 'static', 'wiki', 'icons')
MODELS_FOLDER = os.path.join(SITE_FOLDER, 'static', 'wiki', 'models')
MUSIC_FOLDER = os.path.join(SITE_FOLDER, 'static', 'wiki', 'music')
DATA_FILE = os.path.join(SITE_FOLDER, 'wiki', 'data', 'wiki.json')
CACHE_FOLDER = os.path.join(TOOLS_FOLDER, 'cache')
# Ícones usados no menu e nas páginas do site, além dos itens do plugin.
SITE_ICONS = ['book', 'paper', 'writable_book', 'enchanted_book', 'emerald', 'diamond', 'nether_star', 'sunflower',
              'zombie_spawn_egg', 'allay_spawn_egg', 'grass_block', 'compass', 'filled_map', 'crafting_table',
              'golden_apple', 'iron_sword', 'diamond_sword', 'ender_pearl', 'bricks', 'shield']


def read_arguments():
    parser = argparse.ArgumentParser(description='Gera os dados da Wiki a partir do plugin.')
    parser.add_argument('--plugin', default=os.path.join(os.path.dirname(SITE_FOLDER), 'SurvivalServerPlus'))
    parser.add_argument('--minecraft', default=os.path.expanduser('~/.minecraft'))
    parser.add_argument('--version', default='26.3')
    return parser.parse_args()


def plugin_version(plugin_folder):
    with open(os.path.join(plugin_folder, 'build.gradle.kts'), encoding='utf-8') as build_file:
        for line in build_file:
            if line.strip().startswith('version'):
                return line.split('=')[1].strip().strip('"')
    return '?'


def recreate_folder(folder):
    """Apaga os arquivos gerados antes, para não sobrar ícone de item que saiu do plugin."""
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)


def main():
    arguments = read_arguments()
    jar_path = os.path.join(arguments.minecraft, 'versions', arguments.version, f'{arguments.version}.jar')
    recreate_folder(ICONS_FOLDER)
    recreate_folder(MODELS_FOLDER)
    recreate_folder(MUSIC_FOLDER)

    assets = MinecraftAssets(jar_path, arguments.minecraft, ICONS_FOLDER, '/static/wiki/icons',
                             MUSIC_FOLDER, '/static/wiki/music')
    plugin = PluginReader(arguments.plugin, assets)
    models = EntityModels(CACHE_FOLDER, MODELS_FOLDER, '/static/wiki/models', assets)

    for material in SITE_ICONS:
        assets.icon(material)

    print('Lendo bosses...')
    bosses = plugin.bosses()
    for boss in bosses:
        boss['model'] = models.model_url(boss['entity'])
        boss['icon'] = assets.icon(f"{boss['entity']}_spawn_egg")

    print('Lendo magos, lojas e receitas...')
    mages = plugin.mages()
    for mage in mages:
        mage['model'] = models.model_url(mage['entity'])
        mage['entity_name'] = assets.entity_name(mage['entity'])
        mage['icon'] = assets.icon(f"{mage['entity']}_spawn_egg") if mage['entity'] != 'illusioner' else mage['egg_icon']
    evoker = plugin.evoker_trades()
    illusionist = plugin.illusionist_menu()
    rune_table = plugin.rune_table_menu()

    print('Lendo mobs e familiares (modelos 3D)...')
    mobs = []
    for trade in evoker['trades']:
        mob_id = trade['mob_id']
        mobs.append({'id': mob_id, 'name': assets.entity_name(mob_id), 'egg': trade['result'], 'icon': trade['result']['icon'],
                     'price': trade['ingredients'], 'model': models.model_url(mob_id)})
    familiars = plugin.familiars()
    for familiar in familiars:
        familiar['model'] = models.model_url(familiar['entity'])
    knight_horse_model = models.model_url('skeleton_horse')
    print('Lendo bosses selvagens...')
    wild_bosses = plugin.wild_bosses()
    for mob in wild_bosses['mobs']:
        mob['model'] = models.model_url(mob['id'])

    data = {
        'generated_at': datetime.now().strftime('%d/%m/%Y %H:%M'),
        'plugin_version': plugin_version(arguments.plugin),
        'minecraft_version': arguments.version,
        'bosses': bosses,
        'black_knight_horse_model': knight_horse_model,
        'mages': mages,
        'illusionist': illusionist,
        'rune_table': rune_table,
        'evoker': evoker,
        'mobs': sorted(mobs, key=lambda mob: mob['name']),
        'familiars': familiars,
        'wild_bosses': wild_bosses,
        'custom_villagers': plugin.custom_villagers(ItemValues(plugin.read_yaml('prices.yml'), assets.jar)),
        'enchantments': plugin.enchantments(),
        'recipes': [
            plugin.crafting_recipe('crafts/ender_eye.yml', 'Olho do Ender'),
            plugin.crafting_recipe('crafts/lodestone.yml', 'Magnetita do teleportador'),
            plugin.crafting_recipe('crafts/enchanted_golden_apple.yml', 'Maçã Dourada Encantada'),
            plugin.crafting_recipe('crafts/backpack_1.yml', 'Mochila', 'BACKPACK_1'),
            plugin.crafting_recipe('crafts/backpack_2.yml', 'Mochila de Cobre', 'BACKPACK_2'),
            plugin.crafting_recipe('crafts/backpack_3.yml', 'Mochila do Ender', 'BACKPACK_3'),
        ],
        'achievements': plugin.achievement_rewards(),
        'guides': plugin.readme_guides(),
        'guide_visuals': PluginMenus(plugin, assets, os.path.join(CACHE_FOLDER, 'skins')).guide_visuals(),
        'commands_markdown': plugin.commands_markdown(),
    }
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, 'w', encoding='utf-8') as data_file:
        json.dump(data, data_file, ensure_ascii=False, indent=1)
    if assets.icons_without_model:
        print(f'Ícones sem modelo no jogo (ficaram como barreira): {", ".join(sorted(set(assets.icons_without_model)))}')
    model_count = len([name for name in os.listdir(MODELS_FOLDER) if name.endswith('.json')])
    print(f'Pronto: {len(bosses)} bosses, {len(mobs)} mobs, {len(assets.generated_icons)} ícones, {model_count} modelos 3D.')
    print(f'Dados em {os.path.relpath(DATA_FILE, SITE_FOLDER)}')


if __name__ == '__main__':
    main()
