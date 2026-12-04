"""
Lê o plugin SurvivalServerPlus (YAML, código Java e docs) e monta os dados da Wiki.

Regra: tudo que aparece na Wiki vem do plugin. Se algo mudar lá, basta rodar tools/build_wiki.py de novo.
Os trechos de Java lidos aqui são enums e listas com formato fixo (ex.: "QUEEN_BEE(300, ...)"),
por isso dá para ler com expressões regulares simples.
"""
import os
import re

import yaml

from wiki_builder.minimessage import to_html, to_plain_text

JAVA_PACKAGE = os.path.join('src', 'main', 'java', 'dev', 'kainan', 'ssp')
RESOURCES = os.path.join('src', 'main', 'resources')
MENU_SIZE_SLOTS = 54  # baú grande: 6 linhas de 9

# Atributos que o próprio jogo mostra no item (Minecraft Java 1.21+).
WEAPON_ATTRIBUTES = {
    'wooden_sword': (4, 1.6), 'stone_sword': (5, 1.6), 'golden_sword': (4, 1.6), 'iron_sword': (6, 1.6),
    'diamond_sword': (7, 1.6), 'netherite_sword': (8, 1.6),
    'wooden_axe': (7, 0.8), 'stone_axe': (9, 0.8), 'golden_axe': (7, 1.0), 'iron_axe': (9, 0.9),
    'diamond_axe': (9, 1.0), 'netherite_axe': (10, 1.0),
}
ARMOR_POINTS = {
    'leather': (1, 3, 2, 1, 0), 'chainmail': (2, 5, 4, 1, 0), 'iron': (2, 6, 5, 2, 0),
    'golden': (2, 5, 3, 1, 0), 'diamond': (3, 8, 6, 3, 2), 'netherite': (3, 8, 6, 3, 3),
}
ARMOR_SLOTS = ('helmet', 'chestplate', 'leggings', 'boots')
ARMOR_SLOT_MODIFIER_KEY = {'helmet': 'head', 'chestplate': 'chest', 'leggings': 'legs', 'boots': 'feet'}


def camel_to_snake(name):
    return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()


def format_number(value):
    """1.6 vira "1,6" e 6.0 vira "6", como no jogo em português."""
    text = f'{value:g}'
    return text.replace('.', ',')


class PluginReader:

    def __init__(self, plugin_folder, assets):
        self.plugin_folder = plugin_folder
        self.assets = assets
        self.messages = self.read_yaml('messages.yml')
        self.config = self.read_yaml('config.yml')

    # ─────────────────────────────────────────
    #  Leitura de arquivos
    # ─────────────────────────────────────────

    def read_yaml(self, relative_path):
        with open(os.path.join(self.plugin_folder, RESOURCES, relative_path), encoding='utf-8') as yaml_file:
            return yaml.safe_load(yaml_file) or {}

    def read_java(self, relative_path):
        with open(os.path.join(self.plugin_folder, JAVA_PACKAGE, relative_path), encoding='utf-8') as java_file:
            return java_file.read()

    def read_doc(self, relative_path):
        with open(os.path.join(self.plugin_folder, relative_path), encoding='utf-8') as doc_file:
            return doc_file.read()

    def message(self, dotted_key, default=None):
        value = self.messages
        for part in dotted_key.split('.'):
            if not isinstance(value, dict) or part not in value:
                return default
            value = value[part]
        return value

    @staticmethod
    def java_int_array(java_source, constant_name):
        found = re.search(rf'{constant_name}\s*=\s*\{{([^}}]*)\}}', java_source)
        return [int(number) for number in re.findall(r'\d+', found.group(1))] if found else []

    @staticmethod
    def java_int(java_source, constant_name):
        found = re.search(rf'{constant_name}\s*=\s*(\d+)\s*;', java_source)
        return int(found.group(1)) if found else None

    # ─────────────────────────────────────────
    #  Itens (o que vai no tooltip)
    # ─────────────────────────────────────────

    def item(self, material, name=None, lore=None, enchantments=None, custom_enchantments=None,
             amount=1, placeholders=None, extra_lore=None, show_attributes=True):
        """
        Um item como aparece no jogo: ícone, nome colorido e as linhas do tooltip.
        name e lore em MiniMessage; enchantments = [(id_do_jogo, nível)]; custom_enchantments = [(id_do_plugin, nível)].
        """
        material = material.lower()
        enchantments = enchantments or []
        custom_enchantments = custom_enchantments or []
        is_enchanted = bool(enchantments or custom_enchantments)
        if name:
            name_html = to_html(name, placeholders)
        else:
            default_color = 'aqua' if is_enchanted else 'white'
            name_html = to_html(f'<{default_color}>{self.assets.item_name(material)}')

        tooltip_lines = []
        for enchantment_id, level in enchantments:
            tooltip_lines.append(to_html(f'<gray>{self.assets.enchantment_with_level(enchantment_id, level)}'))
        for enchantment_id, level in custom_enchantments:
            tooltip_lines.append(self.custom_enchantment_line(enchantment_id, level))
        for line in (lore or []):
            tooltip_lines.append(to_html(line, placeholders))
        for line in (extra_lore or []):
            tooltip_lines.append(to_html(line, placeholders))
        if show_attributes:
            tooltip_lines.extend(self.attribute_lines(material))

        return {
            'material': material,
            'icon': self.assets.icon(material),
            'name_html': name_html,
            'name_text': to_plain_text(name, placeholders) if name else self.assets.item_name(material),
            'lines_html': tooltip_lines,
            'amount': amount,
            'glint': is_enchanted,
        }

    def item_from_text(self, text):
        """ "DIAMOND:4" ou "COIN:32" (a moeda do servidor) viram item."""
        material, _, amount = text.partition(':')
        amount = int(amount or 1)
        if material.upper() == 'COIN':
            coin = self.message('economy.coin', {})
            return self.item('sunflower', name=coin.get('name'), lore=coin.get('lore'), amount=amount)
        return self.item(material, amount=amount)

    def attribute_lines(self, material):
        translate = self.assets.translate

        def modifier_line(value, attribute_key, is_bonus):
            """Linha verde-escura " 6 Dano de Ataque" (valor da arma) ou azul "+3 Armadura" (bônus da peça)."""
            template_key = 'attribute.modifier.plus.0' if is_bonus else 'attribute.modifier.equals.0'
            template = translate(template_key) or '%1$s %2$s'
            text = template.replace('%1$s', format_number(value)).replace('%2$s', translate(attribute_key))
            color = '<blue>' if is_bonus else '<dark_green>'
            return to_html(color + ' ' + text)

        if material in WEAPON_ATTRIBUTES:
            damage, speed = WEAPON_ATTRIBUTES[material]
            return ['', to_html(f"<gray>{translate('item.modifiers.mainhand')}"),
                    modifier_line(damage, 'attribute.name.attack_damage', False),
                    modifier_line(speed, 'attribute.name.attack_speed', False)]
        armor_material, _, slot = material.partition('_')
        if armor_material in ARMOR_POINTS and slot in ARMOR_SLOTS:
            points = ARMOR_POINTS[armor_material]
            lines = ['', to_html(f"<gray>{translate('item.modifiers.' + ARMOR_SLOT_MODIFIER_KEY[slot])}"),
                     modifier_line(points[ARMOR_SLOTS.index(slot)], 'attribute.name.armor', True)]
            if points[4]:
                lines.append(modifier_line(points[4], 'attribute.name.armor_toughness', True))
            return lines
        return []

    # ─────────────────────────────────────────
    #  Encantamentos personalizados
    # ─────────────────────────────────────────

    def custom_enchantment_list(self):
        java_source = self.read_java('modules/enchantments/CustomEnchant.java')
        found = re.findall(r'^\s+([A-Z_]+)\(Rarity\.([A-Z]+),\s*(\d+),\s*ItemGroup\.([A-Z_]+)\)', java_source, re.MULTILINE)
        return [(name.lower(), rarity.lower(), int(max_level), group.lower()) for name, rarity, max_level, group in found]

    def custom_enchantment_line(self, enchantment_id, level):
        rarity_by_id = {enchant_id: rarity for enchant_id, rarity, _, _ in self.custom_enchantment_list()}
        color = self.message(f'enchantments.rarity-color.{rarity_by_id.get(enchantment_id, "common")}', '<gray>')
        name = self.message(f'enchantments.list.{enchantment_id}.name', enchantment_id)
        roman_level = self.assets.translate(f'enchantment.level.{level}') or str(level)
        return to_html(f'{color}{name} {roman_level}')

    def enchantments(self):
        result = []
        for enchantment_id, rarity, max_level, group in self.custom_enchantment_list():
            listing = self.message(f'enchantments.list.{enchantment_id}', {})
            rarity_html = to_html(self.message(f'enchantments.rarity.{rarity}', rarity))
            group_name = self.message(f'enchantments.groups.{group}', group)
            book_lore = [line.replace('<rarity>', self.message(f'enchantments.rarity.{rarity}', rarity))
                         .replace('<group>', group_name).replace('<max>', self.assets.translate(f'enchantment.level.{max_level}') or str(max_level))
                         for line in self.message('enchantments.book.lore', [])]
            book = self.item('enchanted_book',
                             name=self.message('enchantments.book.name', '').replace('<rarity>', self.message(f'enchantments.rarity.{rarity}', '')),
                             lore=listing.get('description', []) + book_lore,
                             custom_enchantments=[(enchantment_id, max_level)])
            result.append({
                'id': enchantment_id,
                'name': listing.get('name', enchantment_id),
                'rarity': rarity,
                'rarity_html': rarity_html,
                'max_level': self.assets.translate(f'enchantment.level.{max_level}') or str(max_level),
                'group': group_name,
                'description_html': [to_html(line) for line in listing.get('description', [])],
                'book': book,
            })
        return result

    # ─────────────────────────────────────────
    #  Bosses
    # ─────────────────────────────────────────

    def boss_type_rows(self):
        """Enum BossType: id, vida padrão, música e chave, na ordem da história."""
        java_source = self.read_java('modules/bosses/BossType.java')
        pattern = r'^\s+([A-Z_]+)\((\d+),\s*BossBar\.Color\.([A-Z]+),\s*Sound\.([A-Z_0-9]+),\s*(\d+),\s*(null|Material\.[A-Z_]+),\s*new double\[\]\{([^}]*)\}\)'
        rows = []
        for name, health, bar_color, music, _, key, crystals in re.findall(pattern, java_source, re.MULTILINE):
            rows.append({
                'id': name.lower(),
                'default_health': int(health),
                'bar_color': bar_color.lower(),
                'music_disc': music.lower().replace('music_disc_', ''),
                'key_material': None if key == 'null' else key.replace('Material.', '').lower(),
                'crystals_return_at': [int(float(value) * 100) for value in re.findall(r'[\d.]+', crystals)],
            })
        return rows

    def boss_item_definitions(self):
        """
        Lê BossItems.java: cada método que monta um item único (material e encantamentos).
        Devolve {nome_do_metodo: {'id', 'material', 'enchantments'}}.
        """
        java_source = self.read_java('modules/bosses/BossItems.java')
        constants = dict(re.findall(r'public static final String ([A-Z_]+) = "([a-z_]+)";', java_source))
        definitions = {}
        for method_name, body in re.findall(r'public ItemStack (\w+)\(\)\s*\{(.*?)\n    \}', java_source, re.DOTALL):
            unique = re.search(r'unique\(Material\.([A-Z_]+),\s*([A-Z_]+)\)', body)
            if not unique:
                continue
            definitions[method_name] = {
                'id': constants[unique.group(2)],
                'material': unique.group(1).lower(),
                'enchantments': [(name.lower(), int(level)) for name, level in
                                 re.findall(r'addUnsafeEnchantment\(Enchantment\.([A-Z_]+),\s*(\d+)\)', body)],
            }
        return definitions

    def boss_armor(self, boss_id):
        """Peças da armadura do boss (BossGear.java) com os encantamentos de BossItems.armor()."""
        gear_source = self.read_java('modules/bosses/BossGear.java')
        found = re.search(rf'{boss_id.upper()}\("(\w+)",\s*"(\w+)"', gear_source)
        if not found:
            return []
        prefix, material_prefix = found.group(1), found.group(2).lower()
        items_source = self.read_java('modules/bosses/BossItems.java')
        armor_body = re.search(r'public List<ItemStack> armor\(BossType boss\)\s*\{(.*?)\n    \}', items_source, re.DOTALL).group(1)
        common_enchantments = [(name.lower(), int(level)) for name, level in
                               re.findall(r'piece\.addUnsafeEnchantment\(Enchantment\.([A-Z_]+),\s*(\d+)\)', armor_body)]
        extra_by_piece = {0: ([], []), 1: ([], []), 2: ([], []), 3: ([], [])}
        boss_block = re.search(rf'if \(boss == BossType\.{boss_id.upper()}\)\s*\{{(.*?)\n        \}}', armor_body, re.DOTALL)
        if boss_block:
            for piece, name, level in re.findall(r'pieces\.get\((\d)\)\.addUnsafeEnchantment\(Enchantment\.([A-Z_]+),\s*(\d+)\)', boss_block.group(1)):
                extra_by_piece[int(piece)][0].append((name.lower(), int(level)))
            for piece, name, level in re.findall(r'customEnchant\(pieces\.get\((\d)\),\s*"(\w+)",\s*(\d+)\)', boss_block.group(1)):
                extra_by_piece[int(piece)][1].append((name, int(level)))
        pieces = []
        for slot_index, slot in enumerate(ARMOR_SLOTS):
            item_id = f'{prefix}_{slot}'
            texts = self.message(f'bosses.items.{item_id}', {})
            vanilla_extra, custom = extra_by_piece[slot_index]
            pieces.append(self.item(f'{material_prefix}_{slot}', name=texts.get('name'), lore=texts.get('lore'),
                                    enchantments=common_enchantments + vanilla_extra, custom_enchantments=custom))
        return pieces

    def boss_behavior_files(self):
        folder = os.path.join(self.plugin_folder, JAVA_PACKAGE, 'modules', 'bosses', 'behavior')
        return {camel_to_snake(file_name[:-5]): f'modules/bosses/behavior/{file_name}'
                for file_name in os.listdir(folder) if file_name.endswith('.java') and file_name != 'BossBehavior.java'}

    def boss_rewards(self, boss_id, behavior_source, item_definitions):
        """Itens do método uniqueRewards() do comportamento do boss, na ordem em que caem."""
        body = re.search(r'uniqueRewards\(\)\s*\{(.*?)\n    \}', behavior_source, re.DOTALL).group(1)
        rewards = []
        if 'armor(BossType.' in body:
            rewards.extend(self.boss_armor(boss_id))
        for statement in body.split(';'):
            method_call = re.search(r'items\(\)\.(\w+)\(\)', statement)
            new_stack = re.search(r'new ItemStack\(Material\.([A-Z_]+)(?:,\s*(\d+))?\)', statement)
            loop = re.search(r'for \(int i = 0; i < (\d+)', statement)
            repeat = int(loop.group(1)) if loop else 1
            if method_call and method_call.group(1) == 'legendaryBook':
                rewards.append(self.item('enchanted_book', name='<gold>Livro Encantado Lendário',
                                         lore=['<gray>Um encantamento lendário sorteado.'], amount=repeat,
                                         custom_enchantments=[]))
            elif method_call and method_call.group(1) in item_definitions:
                definition = item_definitions[method_call.group(1)]
                texts = self.message(f"bosses.items.{definition['id']}", {})
                rewards.append(self.item(definition['material'], name=texts.get('name'), lore=texts.get('lore'),
                                         enchantments=definition['enchantments']))
            elif new_stack:
                rewards.append(self.item(new_stack.group(1), amount=int(new_stack.group(2) or 1)))
        return rewards

    def spec_section(self, section_title):
        spec = self.read_doc(os.path.join('docs', 'SPEC.md'))
        start = spec.index(section_title)
        end = spec.find('\n### ', start + len(section_title))
        return spec[start:end]

    def boss_table_from_spec(self):
        """Tabela 7G.1 do SPEC.md: mob, onde fica e como nasce, por id do boss."""
        table = {}
        for line in self.spec_section('### 7G.1 Sequência').splitlines():
            columns = [column.strip() for column in line.strip().strip('|').split('|')]
            boss_id = re.search(r'`([a-z_]+)`', line)
            if len(columns) >= 8 and boss_id:
                table[boss_id.group(1)] = {'mob_text': columns[2], 'where': columns[4], 'spawns_with': columns[5]}
        return table

    def boss_attacks_from_spec(self, boss_name_plain):
        """Lista 7G.4 do SPEC.md: "- Nome do boss: golpes...". Cada frase vira um item da lista."""
        for line in self.spec_section('### 7G.4 Golpes').splitlines():
            if line.startswith('- ') and line[2:].lower().startswith(boss_name_plain.lower()):
                description = line.split(':', 1)[1].strip()
                description = re.sub(r'`[^`]*`', '', description).replace('( ,', '(').replace('()', '')
                return [part.strip().rstrip('.') for part in re.split(r'(?<=\.)\s+', description) if part.strip()]
        return []

    def bosses(self):
        health_config = self.config.get('bosses', {}).get('health', {})
        behavior_files = self.boss_behavior_files()
        item_definitions = self.boss_item_definitions()
        spec_table = self.boss_table_from_spec()
        boss_rows = self.boss_type_rows()
        result = []
        for order, row in enumerate(boss_rows):
            boss_id = row['id']
            texts = self.message(f'bosses.{boss_id}', {})
            behavior_source = self.read_java(behavior_files[boss_id])
            entity_class = re.search(r'\b([A-Z][a-zA-Z]+)\.class', behavior_source).group(1)
            name_plain = to_plain_text(texts.get('name', boss_id))
            next_boss = boss_rows[order + 1] if row['key_material'] is not None or order == 0 else None
            if boss_id in ('void_creature', 'panda_master'):
                next_boss = None
            drops = []
            if next_boss and next_boss['key_material']:
                next_name = to_plain_text(self.message(f"bosses.{next_boss['id']}.name", next_boss['id']))
                key_texts = self.message('bosses.key', {})
                drops.append(self.item(next_boss['key_material'], name=key_texts.get('name'), lore=key_texts.get('lore'),
                                       placeholders={'boss': next_name}, amount=self.config.get('bosses', {}).get('keys-dropped', 3),
                                       enchantments=[]))
            drops.extend(self.boss_rewards(boss_id, behavior_source, item_definitions))
            spec_row = spec_table.get(boss_id, {})
            result.append({
                'id': boss_id,
                'order': order + 1 if boss_id != 'panda_master' else None,
                'is_secret': boss_id == 'panda_master',
                'name_html': to_html(texts.get('name', boss_id)),
                'name': name_plain,
                'subtitle_html': to_html(texts.get('subtitle', '')),
                'entity': camel_to_snake(entity_class),
                'entity_name': self.assets.entity_name(camel_to_snake(entity_class)),
                'mob_text': spec_row.get('mob_text', ''),
                'where': spec_row.get('where', ''),
                'spawns_with': spec_row.get('spawns_with', ''),
                'health': health_config.get(boss_id, row['default_health']),
                'bar_color': row['bar_color'],
                'music_name': self.assets.translate(f"jukebox_song.minecraft.{row['music_disc']}") or row['music_disc'],
                'music_icon': self.assets.icon(f"music_disc_{row['music_disc']}"),
                'key_icon': self.assets.icon(row['key_material']) if row['key_material'] else None,
                'crystals_return_at': row['crystals_return_at'],
                'runes_dropped': 2 + order // 2,
                'experience': 500 + order * 400,
                'phase_messages_html': [to_html(texts[key]) for key in ('phase-2', 'phase-3') if key in texts],
                'start_message_html': to_html(texts.get('start', '')),
                'attacks': self.boss_attacks_from_spec(name_plain),
                'drops': drops,
            })
        return result

    # ─────────────────────────────────────────
    #  Magos e lojas
    # ─────────────────────────────────────────

    def gray_pane(self):
        return self.item('gray_stained_glass_pane', name='<white> ', show_attributes=False)

    def purple_pane(self):
        return self.item('purple_stained_glass_pane', name='<white> ', show_attributes=False)

    def empty_menu(self):
        return [None] * MENU_SIZE_SLOTS

    def illusionist_menu(self):
        """Menu do Ilusionista com os itens nas mesmas posições do jogo (IllusionistMenu.java)."""
        menu_source = self.read_java('modules/magic/menu/IllusionistMenu.java')
        catalog = self.read_yaml('magic/ilusionista.yml')
        magic_item_source = self.read_java('modules/magic/item/MagicItem.java')
        spell_source = self.read_java('modules/magic/Spell.java')
        currency = to_plain_text(self.message('economy.coin.name', 'Coin'))
        illusionist_texts = self.message('magic.illusionist', {})

        artifacts, talismans = [], []
        for name, material in re.findall(r'^\s+([A-Z_]+)\(Material\.([A-Z_]+)', magic_item_source, re.MULTILINE):
            item_id = name.lower()
            is_talisman = item_id.startswith('talisman_')
            prices = (catalog.get('talismans') if is_talisman else catalog.get('artifacts', {})).get(item_id, {})
            texts = self.message(f'magic.items.{item_id}', {})
            extra_lore = []
            if not is_talisman and prices.get('xp-cost'):
                extra_lore += illusionist_texts.get('xp-cost-lore', [])
            extra_lore += illusionist_texts.get('price-lore', [])
            shown = self.item(material, name=texts.get('name'), lore=texts.get('lore'), extra_lore=extra_lore,
                              placeholders={'levels': prices.get('xp-cost', 0), 'price': prices.get('price', 0), 'currency': currency})
            shown['price'] = prices.get('price', 0)
            (talismans if is_talisman else artifacts).append(shown)

        spells = []
        for name, material in re.findall(r'^\s+([A-Z_]+)\(Material\.([A-Z_]+)', spell_source, re.MULTILINE):
            spell_id = name.lower()
            texts = self.message(f'magic.spells.{spell_id}', {})
            price = catalog.get('spells', {}).get(spell_id, {}).get('price', 0)
            shown = self.item(material, name=texts.get('name'), lore=texts.get('lore'),
                              extra_lore=illusionist_texts.get('price-lore', []),
                              placeholders={'price': price, 'currency': currency})
            shown['price'] = price
            spells.append(shown)

        slots = self.empty_menu()
        for position, slot in enumerate(self.java_int_array(menu_source, 'ARTIFACT_SLOTS')):
            if position < len(artifacts):
                slots[slot] = artifacts[position]
        for position, slot in enumerate(self.java_int_array(menu_source, 'TALISMAN_SLOTS')):
            if position < len(talismans):
                slots[slot] = talismans[position]
        first_spell_slot = self.java_int(menu_source, 'FIRST_SPELL_SLOT')
        for position, spell in enumerate(spells):
            slots[first_spell_slot + position] = spell
        for slot in self.java_int_array(menu_source, 'PURPLE_SLOTS'):
            slots[slot] = self.purple_pane()
        slots = [slot or self.gray_pane() for slot in slots]
        return {'title_html': to_html(illusionist_texts.get('title', 'Ilusionista')), 'slots': slots,
                'artifacts': artifacts, 'talismans': talismans, 'spells': spells}

    def rune_table_menu(self):
        """Mesa de runas da Bruxa (RuneTableMenu.java + magic/runas.yml)."""
        menu_source = self.read_java('modules/magic/menu/RuneTableMenu.java')
        runes_texts = self.message('magic.runes', {})
        currency = to_plain_text(self.message('economy.coin.name', 'Coin'))
        recipes = []
        for recipe in self.read_yaml('magic/runas.yml').get('recipes', {}).values():
            result = self.item_from_text(recipe['item'])
            rune_names = ', '.join(self.assets.item_name(rune) for rune in recipe['runes'])
            result['lines_html'] += [to_html(line, {'coins': recipe['coins'], 'currency': currency, 'runes': rune_names})
                                     for line in runes_texts.get('recipe-lore', [])]
            recipes.append({'result': result, 'coins': recipe['coins'],
                            'runes': [self.item(rune) for rune in recipe['runes']]})
        slots = self.empty_menu()
        slots[self.java_int(menu_source, 'BOOK_SLOT')] = self.item('book', name=runes_texts.get('book-name'), lore=runes_texts.get('book-lore'))
        first_recipe_slot = self.java_int(menu_source, 'FIRST_RECIPE_SLOT')
        for position, recipe in enumerate(recipes):
            slots[first_recipe_slot + position] = recipe['result']
        slots[self.java_int(menu_source, 'TABLE_SLOT')] = self.item('enchanting_table', name=runes_texts.get('table-name'))
        for slot in self.java_int_array(menu_source, 'PURPLE_SLOTS'):
            slots[slot] = self.purple_pane()
        rune_slots = self.java_int_array(menu_source, 'RUNE_SLOTS')
        output_slot = self.java_int(menu_source, 'OUTPUT_SLOT')
        slots = [slot or (None if index in rune_slots or index == output_slot else self.gray_pane())
                 for index, slot in enumerate(slots)]
        return {'title_html': to_html(runes_texts.get('title', 'Mesa de runas')), 'slots': slots, 'recipes': recipes}

    def evoker_trades(self):
        """Ovos que o Invocador vende (magic/invocador.yml), na tela de troca de villager."""
        trades = []
        for trade in self.read_yaml('magic/invocador.yml').get('trades', []):
            result = self.item_from_text(trade['result'])
            mob_id = result['material'].replace('_spawn_egg', '')
            trades.append({'result': result, 'ingredients': [self.item_from_text(text) for text in trade['ingredients']],
                           'mob_id': mob_id})
        return {'title_html': to_html(self.message('magic.evoker.title', 'Invocador')), 'trades': trades}

    def custom_villagers(self):
        """Modelos de villager com trocas próprias (villager/trade_custom_default.yml)."""
        villagers = []
        for template_id, template in self.read_yaml('villager/trade_custom_default.yml').items():
            if not isinstance(template, dict) or 'trades' not in template:
                continue
            villagers.append({
                'id': template_id,
                'name_html': to_html(template.get('name', template_id)),
                'profession': template.get('profession', 'NONE').lower(),
                'trades': [{'result': self.item_from_text(trade['result']),
                            'ingredients': [self.item_from_text(text) for text in trade['ingredients']]}
                           for trade in template['trades']],
            })
        return villagers

    def mages(self):
        mage_source = self.read_java('modules/magic/mage/MageType.java')
        result = []
        for name, entity_class, egg, command_name in re.findall(
                r'^\s+([A-Z_]+)\((\w+)\.class,\s*Material\.([A-Z_]+),\s*"(\w+)"', mage_source, re.MULTILINE):
            result.append({'id': name.lower(), 'entity': camel_to_snake(entity_class), 'command': command_name,
                           'egg_icon': self.assets.icon(egg)})
        return result

    # ─────────────────────────────────────────
    #  Receitas, familiares e conquistas
    # ─────────────────────────────────────────

    def crafting_recipe(self, relative_path, title):
        recipe = self.read_yaml(relative_path)
        grid = []
        for row in recipe.get('shape', []):
            for letter in row.ljust(3)[:3]:
                material = recipe.get('ingredients', {}).get(letter)
                grid.append(self.item(material) if material and letter != ' ' else None)
        result_material = 'ender_eye' if 'end' in relative_path else 'lodestone'
        return {'title': title, 'grid': grid, 'result': self.item(result_material, amount=recipe.get('amount', 1))}

    def familiars(self):
        kinds_source = self.read_java('modules/familiars/CompanionKind.java')
        result = []
        for name, entity_class, egg, movement, attack in re.findall(
                r'^\s+([A-Z_]+)\((\w+)\.class,\s*Material\.([A-Z_]+),\s*Movement\.([A-Z]+),\s*Attack\.([A-Z]+)',
                kinds_source, re.MULTILINE):
            kind_id = name.lower()
            if kind_id.endswith('_minion'):
                continue
            result.append({'id': kind_id, 'name_html': to_html(self.message(f'familiars.kinds.{kind_id}', kind_id)),
                           'entity': camel_to_snake(entity_class), 'egg': self.item(egg),
                           'movement': movement.lower(), 'attack': attack.lower()})
        return result

    def achievement_rewards(self):
        config = self.read_yaml('achievements.yml')
        currency = to_plain_text(self.message('economy.coin.name', 'Coin'))
        result = []
        for advancement_id, reward in (config.get('advancements') or {}).items():
            key = advancement_id.replace('minecraft:', '').replace('/', '.')
            result.append({
                'title': self.assets.translate(f'advancements.{key}.title') or advancement_id,
                'description': self.assets.translate(f'advancements.{key}.description') or '',
                'coins': reward.get('coins', 0),
                'currency': currency,
                'items': [self.item_from_text(text) for text in reward.get('items', [])],
            })
        defaults = config.get('defaults', {})
        return {'normal_coins': defaults.get('normal', {}).get('coins', 0),
                'secret_coins': defaults.get('secret', {}).get('coins', 0),
                'currency': currency, 'specific': result}

    # ─────────────────────────────────────────
    #  Guias em texto (README e COMANDOS)
    # ─────────────────────────────────────────

    def readme_guides(self):
        """Cada seção "## Título" do README vira uma página de guia."""
        readme = self.read_doc('README.md')
        skipped_sections = {'Instalação', 'Compilar o código', 'Permissões', 'Comandos'}
        guides = []
        for block in re.split(r'^## ', readme, flags=re.MULTILINE)[1:]:
            title, _, body = block.partition('\n')
            title = title.strip()
            if title in skipped_sections:
                continue
            slug = re.sub(r'[^a-z0-9]+', '-', to_slug(title)).strip('-')
            guides.append({'slug': slug, 'title': title, 'markdown': body.strip()})
        return guides

    def commands_markdown(self):
        commands = self.read_doc(os.path.join('docs', 'COMANDOS.md'))
        return re.sub(r'^# .*\n', '', commands, count=1).strip()


def to_slug(text):
    replacements = str.maketrans('áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc')
    return text.lower().translate(replacements)
