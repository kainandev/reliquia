"""
Lê o plugin SurvivalServerPlus (YAML, código Java e docs) e monta os dados da Wiki.

Regra: tudo que aparece na Wiki vem do plugin. Se algo mudar lá, basta rodar tools/build_wiki.py de novo.
Os trechos de Java lidos aqui são enums e listas com formato fixo (ex.: "QUEEN_BEE(300, ...)"),
por isso dá para ler com expressões regulares simples.
"""
import math
import os
import re

import yaml

from wiki_builder.minimessage import to_html, to_plain_text

JAVA_PACKAGE = os.path.join('src', 'main', 'java', 'dev', 'kainan', 'ssp')
RESOURCES = os.path.join('src', 'main', 'resources')
MENU_SIZE_SLOTS = 54  # baú grande: 6 linhas de 9
ROWS_IN_MAIN_ILLUSIONIST_MENU = 3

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
        if not found:
            return []
        without_comments = re.sub(r'//[^\n]*', '', found.group(1))  # ex.: "0, 9, 18,  // coluna 0, descendo"
        return [int(number) for number in re.findall(r'\d+', without_comments)]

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
        if material.upper().startswith('BACKPACK_'):
            return self.backpack_item(int(material.split('_')[1]), amount)
        return self.item(material, amount=amount)

    def backpack_item(self, level_number, amount=1):
        """Mochila vazia (BACKPACK_1 a BACKPACK_3 nos arquivos do plugin), com material e espaços de BackpackLevel.java."""
        level_source = self.read_java('modules/backpacks/BackpackLevel.java')
        for number, material, slots in re.findall(r'LEVEL_\d+\((\d+), Material\.([A-Z_]+), (\d+)', level_source):
            if int(number) == level_number:
                texts = self.message(f'backpacks.items.level-{level_number}', {})
                return self.item(material, name=texts.get('name'), lore=texts.get('lore'), amount=amount,
                                 placeholders={'level': level_number, 'used': 0, 'slots': slots}, show_attributes=False)
        return self.item('bundle', amount=amount)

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

    def boss_files(self):
        """Um arquivo por boss em bosses/<id>.yml (o nome do arquivo é o id)."""
        folder = os.path.join(self.plugin_folder, RESOURCES, 'bosses')
        return {file_name[:-4]: self.read_yaml(f'bosses/{file_name}')
                for file_name in sorted(os.listdir(folder)) if file_name.endswith('.yml')}

    @staticmethod
    def bosses_in_story_order(boss_files):
        """
        A história segue o "next-boss" de cada arquivo: começa no boss que ninguém aponta e que aponta para outro.
        Boss fora dessa corrente (ex.: o Mestre Panda) é secreto e vai para o fim.
        """
        pointed_by_someone = {boss['next-boss'] for boss in boss_files.values() if boss.get('next-boss')}
        story = []
        for boss_id, boss in boss_files.items():
            if boss_id in pointed_by_someone or not boss.get('next-boss'):
                continue
            current_id = boss_id
            while current_id and current_id in boss_files and current_id not in story:
                story.append(current_id)
                current_id = boss_files[current_id].get('next-boss')
        secrets = [boss_id for boss_id in boss_files if boss_id not in story]
        return story, secrets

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
        # Blocos "if (boss == BossType.X || boss == BossType.Y) { ... }" que valem para este boss.
        for condition, block in re.findall(r'if \(([^)]*)\)\s*\{(.*?)\n        \}', armor_body, re.DOTALL):
            if f'BossType.{boss_id.upper()}' not in condition:
                continue
            for piece, name, level in re.findall(r'pieces\.get\((\d)\)\.addUnsafeEnchantment\(Enchantment\.([A-Z_]+),\s*(\d+)\)', block):
                extra_by_piece[int(piece)][0].append((name.lower(), int(level)))
            for piece, name, level in re.findall(r'customEnchant\(pieces\.get\((\d)\),\s*"(\w+)",\s*(\d+)\)', block):
                extra_by_piece[int(piece)][1].append((name, int(level)))
            # Método chamado com as peças (ex.: makeBestArmorOfTheGame): encantamento dele vale nas 4 peças e troca o nível.
            for method_name in re.findall(r'(\w+)\(pieces\);', block):
                method = re.search(rf'void {method_name}\(List<ItemStack> pieces\)\s*\{{(.*?)\n    \}}', items_source, re.DOTALL)
                if method:
                    for name, level in re.findall(r'piece\.addUnsafeEnchantment\(Enchantment\.([A-Z_]+),\s*(\d+)\)', method.group(1)):
                        common_enchantments = [(old, lvl) for old, lvl in common_enchantments if old != name.lower()]
                        common_enchantments.append((name.lower(), int(level)))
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

    @staticmethod
    def key_material(boss_file):
        return 'ominous_trial_key' if boss_file.get('spawn', {}).get('ominous') else 'trial_key'

    def bosses(self):
        behavior_files = self.boss_behavior_files()
        item_definitions = self.boss_item_definitions()
        spec_table = self.boss_table_from_spec()
        boss_files = self.boss_files()
        story, secrets = self.bosses_in_story_order(boss_files)
        result = []
        for boss_id in story + secrets:
            boss_file = boss_files[boss_id]
            behavior_id = boss_file.get('behavior', boss_id)
            behavior_source = self.read_java(behavior_files[behavior_id])
            entity_class = re.search(r'\b([A-Z][a-zA-Z]+)\.class', behavior_source).group(1)
            name_plain = to_plain_text(boss_file.get('name', boss_id))
            messages = boss_file.get('messages', {})
            rewards = boss_file.get('rewards', {})
            spawn = boss_file.get('spawn', {})
            next_boss_id = boss_file.get('next-boss') or None

            drops = []
            if next_boss_id in boss_files and boss_file.get('keys-dropped', 0):
                next_boss_file = boss_files[next_boss_id]
                key_texts = self.message('bosses.key', {})
                drops.append(self.item(self.key_material(next_boss_file), name=key_texts.get('name'), lore=key_texts.get('lore'),
                                       placeholders={'boss': to_plain_text(next_boss_file.get('name', next_boss_id))},
                                       amount=boss_file.get('keys-dropped'), enchantments=[]))
            if rewards.get('unique-items', True):
                drops.extend(self.boss_rewards(behavior_id, behavior_source, item_definitions))
            drops.extend(self.item_from_text(text) for text in rewards.get('items') or [])

            music_disc = str(boss_file.get('music', '')).lower().replace('music_disc_', '')
            spec_row = spec_table.get(boss_id, spec_table.get(behavior_id, {}))
            is_secret = boss_id in secrets
            starts_with_key = str(spawn.get('trigger', '')).upper() == 'KEY'
            result.append({
                'id': boss_id,
                'order': None if is_secret else story.index(boss_id) + 1,
                'is_secret': is_secret,
                'name_html': to_html(boss_file.get('name', boss_id)),
                'name': name_plain,
                'subtitle_html': to_html(boss_file.get('subtitle', '')),
                'entity': camel_to_snake(entity_class),
                'entity_name': self.assets.entity_name(camel_to_snake(entity_class)),
                'mob_text': spec_row.get('mob_text', ''),
                'where': spec_row.get('where', ''),
                'spawns_with': ('chave sombria' if spawn.get('ominous') else 'chave') if starts_with_key else 'proximidade',
                'key_icon': self.assets.icon(self.key_material(boss_file)) if starts_with_key else None,
                'health': boss_file.get('health'),
                'bar_color': str(boss_file.get('bar-color', 'purple')).lower(),
                'music_disc': music_disc,
                'music_name': self.assets.translate(f'jukebox_song.minecraft.{music_disc}') or music_disc,
                'music_icon': self.assets.icon(f'music_disc_{music_disc}'),
                'music_url': self.assets.music_disc_audio(music_disc),
                'crystals_return_at': boss_file.get('crystals-return-at') or [],
                'runes_dropped': rewards.get('runes', 0),
                'experience': rewards.get('experience', 0),
                'phase_messages_html': [to_html(messages[key].replace('<prefix>', ''))
                                        for key in ('phase-2', 'phase-3') if messages.get(key)],
                'start_message_html': to_html((messages.get('start') or '').replace('<prefix>', '')),
                'attacks': self.boss_attacks_from_spec(to_plain_text(boss_files.get(behavior_id, boss_file).get('name', name_plain))),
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
        """
        Ilusionista por categorias, como no jogo: menu principal (IllusionistMenu.java) com um botão por categoria,
        e cada categoria (IllusionistCategoryMenu.java) com os itens nas posições de ITEM_SLOTS e moldura roxa.
        """
        main_menu_source = self.read_java('modules/magic/menu/IllusionistMenu.java')
        category_source = self.read_java('modules/magic/menu/IllusionistCategory.java')
        category_menu_source = self.read_java('modules/magic/menu/IllusionistCategoryMenu.java')
        illusionist_texts = self.message('magic.illusionist', {})
        items_by_category = self.illusionist_items_by_category()

        main_slots = self.empty_menu()[:ROWS_IN_MAIN_ILLUSIONIST_MENU * 9]
        for slot in self.java_int_array(main_menu_source, 'PURPLE_SLOTS'):
            main_slots[slot] = self.purple_pane()

        item_slots = self.java_int_array(category_menu_source, 'ITEM_SLOTS')
        icon_slot = self.java_int(category_menu_source, 'ICON_SLOT')
        back_slot = self.java_int(category_menu_source, 'BACK_SLOT')
        previous_page_slot = self.java_int(category_menu_source, 'PREVIOUS_PAGE_SLOT')
        next_page_slot = self.java_int(category_menu_source, 'NEXT_PAGE_SLOT')
        categories = []
        for category_name, main_slot, icon_material in re.findall(
                r'^\s+([A-Z]+)\((\d+), Material\.([A-Z_]+)', category_source, re.MULTILINE):
            category_id = category_name.lower()
            texts = illusionist_texts.get('categories', {}).get(category_id, {})
            button = self.item(icon_material, name=texts.get('name'), lore=texts.get('lore'), show_attributes=False)
            main_slots[int(main_slot)] = button

            items = items_by_category.get(category_id, [])
            page_count = max(1, math.ceil(len(items) / len(item_slots)))
            pages = []
            for page in range(page_count):
                slots = self.empty_menu()
                for slot in range(MENU_SIZE_SLOTS):
                    is_frame = slot < 9 or slot >= 45 or slot % 9 in (0, 8)
                    if is_frame:
                        slots[slot] = self.purple_pane()
                slots[icon_slot] = self.item(icon_material, name=texts.get('name'), lore=texts.get('lore'), show_attributes=False)
                slots[back_slot] = self.item('arrow', name=illusionist_texts.get('back'), show_attributes=False)
                if page > 0:
                    slots[previous_page_slot] = self.item('spectral_arrow', name=illusionist_texts.get('previous-page'), show_attributes=False)
                if page < page_count - 1:
                    slots[next_page_slot] = self.item('spectral_arrow', name=illusionist_texts.get('next-page'), show_attributes=False)
                items_on_page = items[page * len(item_slots):(page + 1) * len(item_slots)]
                for item, slot in zip(items_on_page, item_slots):
                    slots[slot] = item
                pages.append([slot or self.gray_pane() for slot in slots])
            categories.append({'id': category_id, 'name_text': button['name_text'], 'title_html': button['name_html'],
                               'pages': pages, 'items': items})

        main_slots = [slot or self.gray_pane() for slot in main_slots]
        return {'title_html': to_html(illusionist_texts.get('title', 'Ilusionista')), 'slots': main_slots,
                'categories': categories}

    def illusionist_items_by_category(self):
        """O que cada categoria vende, na ordem do jogo (MagicItem.java, Spell.java e magic/illusioner.yml → tools)."""
        catalog = self.read_yaml('magic/illusioner.yml')
        magic_item_source = self.read_java('modules/magic/item/MagicItem.java')
        spell_source = self.read_java('modules/magic/Spell.java')
        currency = to_plain_text(self.message('economy.coin.name', 'Coin'))
        illusionist_texts = self.message('magic.illusionist', {})
        price_lore = illusionist_texts.get('price-lore', [])
        items_by_category = {'wands': [], 'weapons': [], 'tools': [], 'talismans': [], 'spells': [], 'familiars': []}
        weapon_ids, familiar_item_ids = self.illusionist_category_rules(magic_item_source)

        for name, material in re.findall(r'^\s+([A-Z0-9_]+)\(Material\.([A-Z_]+)', magic_item_source, re.MULTILINE):
            item_id = name.lower()
            is_talisman = item_id.startswith('talisman_')
            prices = (catalog.get('talismans') if is_talisman else catalog.get('artifacts', {})).get(item_id, {})
            texts = self.message(f'magic.items.{item_id}', {})
            extra_lore = []
            if not is_talisman and prices.get('xp-cost'):
                extra_lore += illusionist_texts.get('xp-cost-lore', [])
            extra_lore += price_lore
            shown = self.item(material, name=texts.get('name'), lore=texts.get('lore'), extra_lore=extra_lore,
                              placeholders={'levels': prices.get('xp-cost', 0), 'price': prices.get('price', 0), 'currency': currency})
            shown['price'] = prices.get('price', 0)
            if item_id.startswith('beast_tamer') or item_id in familiar_item_ids:
                category_id = 'familiars'
            elif is_talisman:
                category_id = 'talismans'
            elif item_id in weapon_ids:
                category_id = 'weapons'
            else:
                category_id = 'wands'
            items_by_category[category_id].append(shown)

        for tool_id, tool in (catalog.get('tools') or {}).items():
            texts = self.message(f'magic.tools.{tool_id}', {})
            vanilla_enchantments, custom_enchantments = [], []
            for enchantment_text in tool.get('enchantments', []):
                name, _, level = enchantment_text.rpartition(':')
                if name.lower().startswith('ssp:'):
                    custom_enchantments.append((name[4:].lower(), int(level)))
                else:
                    vanilla_enchantments.append((name.lower(), int(level)))
            shown = self.item(tool['item'], name=texts.get('name'), lore=texts.get('lore'), extra_lore=price_lore,
                              enchantments=vanilla_enchantments, custom_enchantments=custom_enchantments,
                              placeholders={'price': tool.get('price', 0), 'currency': currency})
            shown['price'] = tool.get('price', 0)
            items_by_category['tools'].append(shown)

        for name, material in re.findall(r'^\s+([A-Z_]+)\(Material\.([A-Z_]+)', spell_source, re.MULTILINE):
            spell_id = name.lower()
            texts = self.message(f'magic.spells.{spell_id}', {})
            price = catalog.get('spells', {}).get(spell_id, {}).get('price', 0)
            shown = self.item(material, name=texts.get('name'), lore=texts.get('lore'), extra_lore=price_lore,
                              placeholders={'price': price, 'currency': currency})
            shown['price'] = price
            items_by_category['spells'].append(shown)
        return items_by_category

    def illusionist_category_rules(self, magic_item_source):
        """
        Mesma regra de IllusionistCategory.of() no plugin: as armas estão no "case ... -> WEAPONS" e os itens de
        familiares em MagicItem.needsFamiliarsModule() ("this == ZOMBIE_WAND || ...", além dos Domadores de Feras).
        """
        category_source = self.read_java('modules/magic/menu/IllusionistCategory.java')
        weapons_case = re.search(r'case ([A-Z0-9_, ]+) -> WEAPONS', category_source)
        weapon_ids = {name.strip().lower() for name in weapons_case.group(1).split(',')} if weapons_case else set()
        familiars_method = re.search(r'needsFamiliarsModule\(\) \{(.*?)\}', magic_item_source, re.DOTALL)
        familiar_item_ids = {name.lower() for name in re.findall(r'this == ([A-Z0-9_]+)', familiars_method.group(1))} if familiars_method else set()
        return weapon_ids, familiar_item_ids

    def rune_table_menu(self):
        """Mesa de runas da Bruxa (RuneTableMenu.java + magic/runes.yml)."""
        menu_source = self.read_java('modules/magic/menu/RuneTableMenu.java')
        runes_texts = self.message('magic.runes', {})
        currency = to_plain_text(self.message('economy.coin.name', 'Coin'))
        recipes = []
        for recipe in self.read_yaml('magic/runes.yml').get('recipes', {}).values():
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
        """Ovos que o Invocador vende (magic/evoker.yml), na tela de troca de villager."""
        trades = []
        for trade in self.read_yaml('magic/evoker.yml').get('trades', []):
            result = self.item_from_text(trade['result'])
            mob_id = result['material'].replace('_spawn_egg', '')
            trades.append({'result': result, 'ingredients': [self.item_from_text(text) for text in trade['ingredients']],
                           'mob_id': mob_id})
        return {'title_html': to_html(self.message('magic.evoker.title', 'Invocador')), 'trades': trades}

    def payment_items(self, payment):
        return [self.item_from_text(f'{material}:{amount}') for material, amount in payment]

    def split_in_stacks(self, material, amount):
        first_stack = min(amount, 64)
        stacks = [self.item(material, amount=first_stack)]
        if amount > first_stack:
            stacks.append(self.item(material, amount=amount - first_stack))
        return stacks

    def villager_trades(self, template, item_values, sell_percent, multiplier_of=lambda material: 1):
        """
        Trocas escritas à mão ("trades"), as que o villager vende ("sells") e as que ele compra ("buys").
        multiplier_of: multiplicador de preço de cada item (lojas de construção: liberado para todos ou precisa liberar).
        """
        trades = [{'result': self.item_from_text(trade['result']),
                   'ingredients': [self.item_from_text(text) for text in trade['ingredients']]}
                  for trade in template.get('trades') or []]
        for text in template.get('sells') or []:
            material, _, amount = text.partition(':')
            material, amount = material.lower(), int(amount or 1)
            payment = item_values.sell_price(material, amount, multiplier_of(material))
            if payment:
                trades.append({'result': self.item(material, amount=amount), 'ingredients': self.payment_items(payment)})
        for text in template.get('buys') or []:
            material, _, amount = text.partition(':')
            material, amount = material.lower(), int(amount or 1)
            receipt = item_values.buy_receipt(material, amount, sell_percent, multiplier_of(material))
            if receipt:
                trades.append({'result': self.payment_items([receipt])[0], 'ingredients': self.split_in_stacks(material, amount),
                               'is_purchase': True})
        return trades

    def custom_villagers(self, item_values):
        """
        Vendedores prontos (villager/ready/<nome>.yml, um arquivo por vendedor) e modelos do servidor (villager/templates.yml).
        Modelo com o mesmo nome nos dois lugares: vale o do templates.yml, como no plugin.
        """
        ready_folder = os.path.join(self.plugin_folder, RESOURCES, 'villager', 'ready')
        templates = {file_name[:-4]: self.read_yaml(f'villager/ready/{file_name}')
                     for file_name in sorted(os.listdir(ready_folder)) if file_name.endswith('.yml')}
        templates.update(self.read_yaml('villager/templates.yml'))
        shop_rules = self.config.get('villagers', {}).get('construction-shops', {})
        construction_shops = set(shop_rules.get('shops', [])) if shop_rules.get('enabled') else set()
        free_multiplier = max(1, shop_rules.get('price-multiplier', 1))
        unlocked_multiplier = max(1, shop_rules.get('unlocked-price-multiplier', 1))
        always_unlocked = [re.compile(re.escape(str(name).upper()).replace(r'\*', '.*')) for name in shop_rules.get('always-unlocked', [])]

        def construction_multiplier(material):
            is_free = any(pattern.fullmatch(material.upper()) for pattern in always_unlocked)
            return free_multiplier if is_free else unlocked_multiplier

        villagers = []
        for template_id, template in templates.items():
            if not isinstance(template, dict):
                continue
            is_construction_shop = template_id in construction_shops
            trades = self.villager_trades(template, item_values, item_values.sell_percent_of(template_id),
                                          construction_multiplier if is_construction_shop else (lambda material: 1))
            if not trades and not template.get('bank'):
                continue
            villagers.append({
                'id': template_id,
                'name_html': to_html(template.get('name', template_id)),
                'name': to_plain_text(template.get('name', template_id)),
                'profession': str(template.get('profession', 'NONE')).lower(),
                'is_bank': bool(template.get('bank')),
                'is_construction_shop': is_construction_shop,
                'price_multiplier': free_multiplier if is_construction_shop else 1,
                'unlocked_price_multiplier': unlocked_multiplier if is_construction_shop else 1,
                'sell_percent': item_values.sell_percent_of(template_id),
                'trades': trades,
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
    #  Bosses selvagens (bosses.wild no config.yml e WildBossGear.java)
    # ─────────────────────────────────────────

    def wild_boss_best_enchantments(self):
        """Encantamentos do lendário por tipo de peça, lidos de WildBossGear.bestEnchantments()."""
        source = self.read_java('modules/bosses/wild/WildBossGear.java')
        body = re.search(r'private static ItemStack bestEnchantments\(ItemStack item\)\s*\{(.*?)\n    \}', source, re.DOTALL).group(1)
        enchant = r'addUnsafeEnchantment\(Enchantment\.([A-Z_]+),\s*(\d+)\)'
        first_branch = body.find('if (')
        every_piece = [(name.lower(), int(level)) for name, level in re.findall(enchant, body[:first_branch])]
        by_suffix = {}
        armor_common = []
        for suffix, branch in re.findall(r'name\.endsWith\("_([A-Z]+)"\)\)\s*\{(.*?)\}', body, re.DOTALL):
            by_suffix[suffix.lower()] = [(name.lower(), int(level)) for name, level in re.findall(enchant, branch)]
        armor_block = re.search(r'\} else \{(.*?)if \(name\.endsWith\("_HELMET"\)\)', body, re.DOTALL)
        if armor_block:
            armor_common = [(name.lower(), int(level)) for name, level in re.findall(enchant, armor_block.group(1))]
        return every_piece, armor_common, by_suffix

    def wild_boss_gear(self, rarity, legendary_material='diamond'):
        """
        Peças de exemplo que cada raridade veste e deixa cair (WildBossGear.materialPrefix no plugin).
        O lendário usa os melhores encantamentos: diamante no mundo normal e netherite no Nether.
        """
        parts = ['helmet', 'chestplate', 'leggings', 'boots', 'sword', 'pickaxe', 'axe']
        if rarity == 'legendary':
            every_piece, armor_common, by_suffix = self.wild_boss_best_enchantments()
            gear = []
            for part in parts:
                extra = by_suffix.get(part, [])
                is_armor = part in ('helmet', 'chestplate', 'leggings', 'boots')
                gear.append(self.item(f'{legendary_material}_{part}', enchantments=every_piece + (armor_common if is_armor else []) + extra))
            return gear
        prefixes = ['copper', 'iron'] if rarity == 'common' else ['diamond']
        gear = []
        for prefix in prefixes:
            for part in parts:
                shown = self.item(f'{prefix}_{part}')
                shown['glint'] = True  # sai encantado como na mesa de encantamento
                gear.append(shown)
        return gear

    def wild_bosses(self):
        config = self.config.get('bosses', {}).get('wild', {})
        currency = to_plain_text(self.message('economy.coin.name', 'Coin'))
        rare_chance = config.get('rare-chance-percent', 25)
        legendary_chance = config.get('legendary-chance-percent', 5)
        chances = {'common': max(0, 100 - rare_chance - legendary_chance), 'rare': rare_chance, 'legendary': legendary_chance}
        colors = {'common': 'gray', 'rare': 'aqua', 'legendary': 'gold'}  # WildBossRarity.java
        book_rarities = {'common': [], 'rare': ['rare'], 'legendary': ['epic', 'legendary']}  # WildBosses.customEnchantBook()
        enchant_levels = {'common': 'encantamento de mesa fraco (10 níveis)', 'rare': 'encantamento de mesa forte (30 níveis)',
                          'legendary': 'os melhores encantamentos normais'}
        rarities = []
        for rarity in ('common', 'rare', 'legendary'):
            numbers = config.get(rarity, {})
            rarities.append({
                'id': rarity,
                'color': colors[rarity],
                'name_html': to_html(self.message(f'bosses.wild.names.{rarity}', rarity).replace('<mob>', '')),
                'chance': chances[rarity],
                'health': numbers.get('health-multiplier', 1),
                'damage': numbers.get('damage-multiplier', 1),
                'speed': numbers.get('speed-multiplier', 1),
                'both_buffs': rarity != 'common',
                'mount_chance': numbers.get('mount-chance-percent', 0),
                'experience': numbers.get('experience', 0),
                'coins': numbers.get('coins', 0),
                'currency': currency,
                'gear_drops': numbers.get('gear-drops', 0),
                'book_chance': numbers.get('book-chance-percent', 0),
                'book_rarities_html': [to_html(self.message(f'enchantments.rarity.{book}', book)) for book in book_rarities[rarity]],
                'enchant_level': enchant_levels[rarity],
                'gear': self.wild_boss_gear(rarity),
                'nether_gear': self.wild_boss_gear(rarity, legendary_material='netherite') if rarity == 'legendary' else [],
                'coin': self.item_from_text(f"COIN:{min(64, max(1, numbers.get('coins', 1)))}"),
            })
        armored = {'zombie', 'husk', 'drowned', 'skeleton', 'stray', 'bogged', 'wither_skeleton', 'zombie_villager', 'piglin_brute'}

        def mob_list(mob_ids, world_name):
            return [{'id': mob, 'name': self.assets.entity_name(mob), 'armored': mob in armored, 'world': world_name,
                     'egg': self.item(f'{mob}_spawn_egg')} for mob in mob_ids]

        mobs = mob_list(config.get('mobs', []), 'Mundo normal') + mob_list(config.get('nether-mobs', []), 'Nether')
        return {'enabled': config.get('enabled', False),
                'spawn_chance': config.get('spawn-chance-percent', 3),
                'spawn_interval_seconds': config.get('spawn-interval-seconds', 60),
                'spawn_min_distance': config.get('spawn-min-distance', 24),
                'spawn_max_distance': config.get('spawn-max-distance', 48),
                'nether_reward_multiplier': config.get('nether-reward-multiplier', 1.5),
                'vanish_minutes': config.get('vanish-minutes', 10), 'max_alive': config.get('max-alive', 8),
                'min_distance': config.get('min-distance', 128),
                'rarities': rarities, 'mobs': mobs}

    # ─────────────────────────────────────────
    #  Receitas, familiares e conquistas
    # ─────────────────────────────────────────

    def crafting_recipe(self, relative_path, title, result_text=None):
        """
        Receita da bancada (crafts/*.yml). Ingrediente com lista de opções (ex.: baús de cobre de toda oxidação)
        mostra a primeira. result_text troca o resultado quando o item da receita vira outro (ex.: "BACKPACK_1").
        """
        recipe = self.read_yaml(relative_path)
        grid = []
        for row in recipe.get('shape', []):
            for letter in row.ljust(3)[:3]:
                ingredient = recipe.get('ingredients', {}).get(letter)
                if isinstance(ingredient, list):
                    ingredient = ingredient[0] if ingredient else None
                grid.append(self.item_from_text(str(ingredient)) if ingredient and letter != ' ' else None)
        result_amount = recipe.get('amount', 1)
        result = self.item_from_text(f"{result_text or recipe.get('item', 'barrier')}:{result_amount}")
        return {'title': title, 'grid': grid, 'result': result}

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
                           'movement': movement.lower(), 'attack': attack.lower(),
                           'tamer_level': self.familiar_tamer_level(kinds_source, name),
                           'supports': self.familiar_supports(kinds_source, name)})
        return result

    @staticmethod
    def familiar_tamer_level(kinds_source, kind_name):
        """Nível do Domador de Feras que doma o tipo (CompanionKind.tamerLevel(): "case A, B -> 2;", o resto 1)."""
        method = re.search(r'int tamerLevel\(\)\s*\{(.*?)\n    \}', kinds_source, re.DOTALL)
        if method:
            for names, level in re.findall(r'case ([A-Z_, ]+) -> (\d+);', method.group(1)):
                if kind_name in [name.strip() for name in names.split(',')]:
                    return int(level)
        return 1

    def familiar_supports(self, kinds_source, kind_name):
        """Efeitos que o dono ganha perto do familiar (new Support(PotionEffectType.X, nível) no CompanionKind.java)."""
        start = re.search(rf'^    {kind_name}\(', kinds_source, re.MULTILINE)
        if not start:
            return []
        next_constant = re.search(r'^    (?:[A-Z_]+\(|//|/\*\*)', kinds_source[start.end():], re.MULTILINE)
        block = kinds_source[start.end():start.end() + next_constant.start()] if next_constant else kinds_source[start.end():]
        roman = ['I', 'II', 'III', 'IV', 'V']
        effects = []
        for effect, amplifier in re.findall(r'Support\(PotionEffectType\.([A-Z_]+),\s*(\d+)\)', block):
            effect_name = self.assets.translate(f'effect.minecraft.{effect.lower()}') or effect.lower()
            effects.append(f'{effect_name} {roman[int(amplifier)]}')
        return effects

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
        # Login de operadores fica de fora: é manual do dono do servidor e explica como a proteção dos admins funciona.
        skipped_sections = {'Instalação', 'Compilar o código', 'Permissões', 'Comandos', 'Login de operadores'}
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
