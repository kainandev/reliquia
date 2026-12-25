"""
Menus de baú do plugin com dados de exemplo, para os guias da Wiki mostrarem a tela como o jogador vê no jogo.

Cada menu usa os textos do messages.yml, os ícones e as posições (slots) do código Java do menu.
Só os dados são de exemplo (nome do teleportador, saldo, tamanho do terreno).

Jogadores de exemplo: o texto __PLAYER1__, __PLAYER2__... é trocado pelo site por jogadores de verdade
(wiki/routes.py), e __PLAYER1_URL__ pelo nick pronto para ir num endereço (cabeça do jogador).
"""
import os
import re

from wiki_builder.minimessage import to_html, to_plain_text

MENU_COLUMNS = 9
PLAYER_HEAD_URL = 'https://mc-heads.net/avatar/{nick}/64'


def player_token(number):
    return f'__PLAYER{number}__'


def player_head_url(number):
    return PLAYER_HEAD_URL.format(nick=f'__PLAYER{number}_URL__')


class PluginMenus:

    def __init__(self, reader, assets, skin_cache_folder):
        self.reader = reader
        self.assets = assets
        self.skin_cache_folder = skin_cache_folder
        self.config = reader.config
        self.currency = to_plain_text(reader.message('economy.coin.name', 'Coin'))

    # ─────────────────────────────────────────
    #  Peças comuns
    # ─────────────────────────────────────────

    def button(self, material, name_key, lore_key=None, placeholders=None, amount=1):
        """Item de menu com nome e descrição vindos do messages.yml."""
        return self.reader.item(material, name=self.reader.message(name_key, name_key),
                                lore=self.reader.message(lore_key, []) if lore_key else [],
                                placeholders=placeholders, amount=amount, show_attributes=False)

    def menu(self, title_key, rows, slots, title_placeholders=None, fill_with_glass=True):
        if fill_with_glass:
            slots = [slot or self.reader.gray_pane() for slot in slots]
        return {'title_html': to_html(self.reader.message(title_key, title_key), title_placeholders), 'rows': rows, 'slots': slots}

    @staticmethod
    def empty_slots(rows):
        return [None] * (rows * MENU_COLUMNS)

    def java_slot(self, java_file, constant_name):
        return self.reader.java_int(self.reader.read_java(java_file), constant_name)

    # ─────────────────────────────────────────
    #  Moedas: banco
    # ─────────────────────────────────────────

    def bank_menu(self):
        java_file = 'modules/economy/BankMenu.java'
        source = self.reader.read_java(java_file)
        money = {'bank': 1250, 'hand': 37, 'currency': self.currency}
        slots = self.empty_slots(3)
        slots[self.java_slot(java_file, 'BALANCE_SLOT')] = self.button('gold_block', 'economy.bank.balance-name', 'economy.bank.balance-lore', money)
        slots[self.java_slot(java_file, 'DEPOSIT_ALL_SLOT')] = self.button('chest', 'economy.bank.deposit-name', 'economy.bank.deposit-lore', money)
        quick_slots = self.reader.java_int_array(source, 'QUICK_WITHDRAW_SLOTS')
        quick_amounts = self.reader.java_int_array(source, 'QUICK_WITHDRAW_AMOUNTS')
        for slot, amount in zip(quick_slots, quick_amounts):
            slots[slot] = self.button('sunflower', 'economy.bank.withdraw-name', 'economy.bank.withdraw-lore', {'amount': amount}, amount=amount)
        slots[self.java_slot(java_file, 'OTHER_AMOUNT_SLOT')] = self.button('writable_book', 'economy.bank.other-name', 'economy.bank.other-lore')
        slots[self.java_slot(java_file, 'ACTION_BAR_SLOT')] = self.button('lime_dye', 'economy.bank.action-bar-name', 'economy.bank.action-bar-on')
        return self.menu('economy.bank.title', 3, slots)

    def coin(self, amount=1):
        return self.reader.item_from_text(f'COIN:{amount}')

    # ─────────────────────────────────────────
    #  Terrenos
    # ─────────────────────────────────────────

    def land_menu(self):
        java_file = 'modules/claims/menu/LandMainMenu.java'
        mode_name = to_plain_text(self.reader.message('claims.modes.privado.name', 'Privado'))
        pvp_off = self.reader.message('claims.pvp-state.off', 'Desligado')
        claims = self.config.get('claims', {})
        land = {'owner': player_token(1), 'size': 4, 'max': claims.get('max-chunks', 36), 'mode': mode_name,
                'pvp': to_plain_text(pvp_off), 'members': 2}
        slots = self.empty_slots(3)
        slots[self.java_slot(java_file, 'INFO_SLOT')] = self.button('filled_map', 'claims.menu.info-name', 'claims.menu.info-lore', land)
        slots[self.java_slot(java_file, 'PLAYER_PERMISSIONS_SLOT')] = self.button('player_head', 'claims.menu.players-name', 'claims.menu.players-lore')
        slots[self.java_slot(java_file, 'MOB_RULES_SLOT')] = self.button('creeper_head', 'claims.menu.mobs-name', 'claims.menu.mobs-lore')
        slots[self.java_slot(java_file, 'GLOBAL_MODE_SLOT')] = self.button('iron_door', 'claims.menu.mode-name', 'claims.menu.mode-lore', land)
        slots[self.java_slot(java_file, 'PVP_SLOT')] = self.button('iron_sword', 'claims.menu.pvp-name', 'claims.menu.pvp-lore', land)
        slots[self.java_slot(java_file, 'DELETE_SLOT')] = self.button('tnt', 'claims.menu.delete-name', 'claims.menu.delete-lore')
        return self.menu('claims.menu.title', 3, slots)

    def java_enum_icons(self, java_file):
        """Enum do tipo NOME(Material.ICONE, ...): [(nome em minúsculas, ícone)], na ordem do código."""
        source = self.reader.read_java(java_file)
        return [(name.lower(), icon.lower()) for name, icon in re.findall(r'^\s+([A-Z_]+)\(Material\.([A-Z_]+)', source, re.MULTILINE)]

    def player_permissions_menu(self):
        """Permissões de um jogador no terreno: ele pode construir e abrir baús; o resto negado (exemplo)."""
        java_file = 'modules/claims/menu/PlayerPermsMenu.java'
        allowed_in_example = {'construir', 'baus'}
        slots = self.empty_slots(4)
        head = self.reader.item('player_head', name=f'<white>{player_token(2)}', show_attributes=False)
        head['icon'] = player_head_url(2)
        slots[self.java_slot(java_file, 'HEAD_SLOT')] = head
        first_icon, first_status = self.java_slot(java_file, 'FIRST_ICON_SLOT'), self.java_slot(java_file, 'FIRST_STATUS_SLOT')
        for column, (flag, icon) in enumerate(self.java_enum_icons('modules/claims/model/ClaimFlag.java')):
            allowed = flag in allowed_in_example
            lore = self.reader.message(f'claims.flags.{flag}.description', []) + self.reader.message(
                'claims.menu.flag-allowed' if allowed else 'claims.menu.flag-denied', [])
            flag_item = self.reader.item(icon, name=self.reader.message(f'claims.flags.{flag}.name', flag), lore=lore, show_attributes=False)
            flag_item['glint'] = allowed
            slots[first_icon + column] = flag_item
            slots[first_status + column] = self.button('lime_stained_glass_pane' if allowed else 'red_stained_glass_pane',
                                                       'claims.menu.yes' if allowed else 'claims.menu.no')
        slots[self.java_slot(java_file, 'BACK_SLOT')] = self.button('arrow', 'claims.menu.back-to-players')
        menu = self.menu('claims.menu.title', 4, slots)
        menu['title_html'] = to_html(f'<dark_gray>{player_token(2)}')
        return menu

    def mob_rules_menu(self):
        """Mobs e explosões com o padrão do config.yml: explosões e mobs que quebram bloco vêm bloqueados."""
        java_file = 'modules/claims/menu/MobRulesMenu.java'
        source = self.reader.read_java(java_file)
        protection = self.config.get('claims', {}).get('protection', {})
        default_by_rule = dict(re.findall(r'^\s+([A-Z_]+)\(Material\.[A-Z_]+,\s*DefaultSource\.([A-Z_]+)', 
                                          self.reader.read_java('modules/claims/model/MobRule.java'), re.MULTILINE))
        slots = self.empty_slots(4)
        rule_slots = self.reader.java_int_array(source, 'RULE_SLOTS')
        for slot, (rule, icon) in zip(rule_slots, self.java_enum_icons('modules/claims/model/MobRule.java')):
            source_of_default = default_by_rule.get(rule.upper(), 'ALWAYS_ALLOWED')
            allowed = (source_of_default == 'ALWAYS_ALLOWED'
                       or (source_of_default == 'EXPLOSIONS_CONFIG' and not protection.get('explosions', True))
                       or (source_of_default == 'MOB_GRIEFING_CONFIG' and not protection.get('mob-griefing', True)))
            lore = self.reader.message(f'claims.mobs.rules.{rule}.description', []) + self.reader.message(
                'claims.mobs.state-allowed' if allowed else 'claims.mobs.state-blocked', [])
            rule_item = self.reader.item(icon, name=self.reader.message(f'claims.mobs.rules.{rule}.name', rule), lore=lore,
                                         show_attributes=False)
            rule_item['glint'] = allowed
            slots[slot] = rule_item
        slots[self.java_slot(java_file, 'BACK_SLOT')] = self.button('arrow', 'claims.menu.back')
        return self.menu('claims.mobs.title', 4, slots)

    def global_mode_menu(self):
        java_file = 'modules/claims/menu/GlobalModeMenu.java'
        source = self.reader.read_java(java_file)
        slots = self.empty_slots(3)
        for slot, (mode, icon) in zip(self.reader.java_int_array(source, 'MODE_SLOTS'),
                                      self.java_enum_icons('modules/claims/model/GlobalMode.java')):
            is_current = mode == 'privado'
            lore = self.reader.message(f'claims.modes.{mode}.description', []) + self.reader.message(
                'claims.menu.mode-current' if is_current else 'claims.menu.mode-choose', [])
            mode_item = self.reader.item(icon, name=self.reader.message(f'claims.modes.{mode}.name', mode), lore=lore,
                                         show_attributes=False)
            mode_item['glint'] = is_current
            slots[slot] = mode_item
        slots[self.java_slot(java_file, 'BACK_SLOT')] = self.button('arrow', 'claims.menu.back')
        return self.menu('claims.menu.mode-title', 3, slots)

    def delete_land_menu(self):
        """Confirmação de apagar o terreno (ConfirmMenu.java): lã azul cancela, lã vermelha apaga."""
        java_file = 'core/gui/ConfirmMenu.java'
        source = self.reader.read_java(java_file)
        slots = self.empty_slots(3)
        slots[self.reader.java_int(source, 'QUESTION_SLOT')] = self.button('paper', 'claims.menu.delete-confirm-question', None, {'size': 4})
        slots[self.reader.java_int(source, 'CANCEL_SLOT')] = self.button('blue_wool', 'general.confirm.cancel-name', 'general.confirm.cancel-lore')
        slots[self.reader.java_int(source, 'CONFIRM_SLOT')] = self.button('red_wool', 'general.confirm.confirm-name', 'general.confirm.confirm-lore')
        return self.menu('claims.menu.delete-confirm-title', 3, slots)

    def land_prices(self):
        """Quanto custa cada chunk: o primeiro grátis e os outros pela quantidade que a pessoa já tem (config.yml)."""
        claims = self.config.get('claims', {})
        price = claims.get('price', {})
        prices = []
        for owned_chunks in range(6):
            if not price.get('enabled', True):
                cost = 0
            elif owned_chunks == 0 and price.get('first-chunk-free', True):
                cost = 0
            else:
                cost = price.get('base', 0) + price.get('per-owned-chunk', 0) * owned_chunks
            prices.append({'chunk_number': owned_chunks + 1, 'cost': cost})
        return {'prices': prices, 'max_chunks': claims.get('max-chunks', 36),
                'must_touch': claims.get('require-adjacent', True), 'currency': self.currency,
                'grass_tile': self.assets.grass_tile('chunk_grass'), 'tool': self.reader.item(claims.get('tool-material', 'STICK').lower())}

    # ─────────────────────────────────────────
    #  Lojas de placa
    # ─────────────────────────────────────────

    def shop_sign(self):
        """A placa de exemplo do README (16, B 10:5 S, stone): como se escreve e como ela fica depois de criada."""
        sign = self.reader.message('shops.sign', {})

        def coins(amount):
            return to_plain_text(sign.get('price-coins', '$<amount>'), {'amount': amount})

        price_line = sign.get('buy-and-sell', '<buy> - <sell>')
        return {
            'typed_lines': ['', '16', 'B 10:5 S', 'stone'],
            'shown_lines_html': [
                to_html(sign.get('owner-player', '<owner>'), {'owner': player_token(1)}),
                to_html(sign.get('quantity', '<amount>'), {'amount': 16}),
                to_html(price_line, {'buy': coins(10), 'sell': coins(5)}),
                to_html(sign.get('item', '<item>'), {'item': 'stone'}),
            ],
            'sign_icon': self.assets.icon('oak_sign'),
            'sign_board': self.sign_board(),
            'chest': self.reader.item('chest', show_attributes=False),
            'stone': self.reader.item('stone', amount=16, show_attributes=False),
        }

    def sign_board(self):
        """Frente da tábua da placa de carvalho: o recorte que o modelo do jogo usa na face sul da tábua (o cubo mais largo)."""
        sign_model = self.assets.item_icons.model('block/template_sign_rot_0')
        board = max(sign_model['elements'], key=lambda element: element['to'][0] - element['from'][0])
        return self.assets.texture_piece('sign_board_oak', 'block/oak_sign', board['faces']['south']['uv'])

    # ─────────────────────────────────────────
    #  Teleportador
    # ─────────────────────────────────────────

    def teleporter_destination(self, name, owner, icon='lodestone', is_warp=False, world='Mundo normal', position=(120, 70, -340),
                               name_key='teleporters.menu.destination-name', free=False):
        teleporters = self.config.get('teleporters', {})
        level = 0 if free else teleporters.get('warp-min-level' if is_warp else 'min-level', 0)
        points = 0 if free else teleporters.get('warp-cost-points' if is_warp else 'cost-points', 0)
        return self.button(icon, name_key, 'teleporters.menu.destination-lore',
                           {'name': name, 'world': world, 'x': position[0], 'y': position[1], 'z': position[2],
                            'owner': owner, 'level': level, 'points': points})

    @staticmethod
    def centered_positions(count):
        """Mesma regra do TeleporterMenu.java: ímpar fica junto no meio; par deixa a casa do meio vazia."""
        middle = MENU_COLUMNS // 2
        half = count // 2
        positions = [middle - offset for offset in range(half, 0, -1)]
        if count % 2 == 1:
            positions.append(middle)
        positions += [middle + offset for offset in range(1, half + 1)]
        return positions

    def boss_destinations(self, count):
        """Teleportadores de boss de exemplo, na ordem dos bosses, com o ícone de cada boss (BossType.java)."""
        icons = dict(self.java_enum_icons('modules/bosses/BossType.java'))
        boss_files = self.reader.boss_files()
        story, _ = self.reader.bosses_in_story_order(boss_files)
        destinations = []
        for boss_id in story[:count]:
            boss_file = boss_files[boss_id]
            destinations.append(self.teleporter_destination(to_plain_text(boss_file.get('name', boss_id)), 'Servidor',
                                                            icon=icons.get(boss_id, 'lodestone'), is_warp=True,
                                                            position=(400, 64, 400)))
        return destinations

    def teleporter_menus(self):
        """O menu do teleportador numa tela só: locais do servidor, bosses e jogadores, com os botões do dono embaixo."""
        java_file = 'modules/teleporters/TeleporterMenu.java'
        here_name = f'Base de {player_token(1)}'
        active_status = to_plain_text(self.reader.message('teleporters.status-active', 'Público'))
        slots = self.empty_slots(6)

        server_row = self.java_slot(java_file, 'SERVER_ROW_FIRST_SLOT')
        server_places = [self.teleporter_destination('Spawn', 'Servidor', icon='nether_star', is_warp=True, position=(0, 72, 0)),
                         self.teleporter_destination('Mercado', 'Servidor', icon='emerald', is_warp=True, position=(40, 70, 12)),
                         self.teleporter_destination('Arena', 'Servidor', icon='iron_sword', is_warp=True, position=(300, 80, 300))]
        for position, destination in zip(self.centered_positions(len(server_places)), server_places):
            slots[server_row + position] = destination

        boss_row = self.java_slot(java_file, 'BOSS_ROW_FIRST_SLOT')
        bosses = self.boss_destinations(4)
        for position, destination in zip(self.centered_positions(len(bosses)), bosses):
            slots[boss_row + position] = destination

        separator = self.reader.item('black_stained_glass_pane', name='<white> ', show_attributes=False)
        for first_slot in (self.java_slot(java_file, 'FIRST_SEPARATOR_ROW_FIRST_SLOT'), self.java_slot(java_file, 'SECOND_SEPARATOR_ROW_FIRST_SLOT')):
            for column in range(MENU_COLUMNS):
                slots[first_slot + column] = separator

        players_row = self.java_slot(java_file, 'PLAYERS_ROW_FIRST_SLOT')
        your_base = self.teleporter_destination(here_name, player_token(1), position=(150, 65, -90),
                                                name_key='teleporters.menu.base-destination-name', free=True)
        your_base['glint'] = True
        players = [your_base] + [self.teleporter_destination(f'Base de {player_token(number)}', player_token(number),
                                                             position=(150 * number, 64 + number, -90 * number)) for number in range(2, 6)]
        for column, destination in enumerate(players):
            slots[players_row + column] = destination

        slots[self.java_slot(java_file, 'BASE_SLOT')] = self.button('red_bed', 'teleporters.menu.unmark-base-name', 'teleporters.menu.unmark-base-lore')
        slots[self.java_slot(java_file, 'BASE_SLOT')]['glint'] = True
        slots[self.java_slot(java_file, 'RENAME_SLOT')] = self.button('name_tag', 'teleporters.menu.rename-name', 'teleporters.menu.rename-lore')
        slots[self.java_slot(java_file, 'THIS_TELEPORTER_SLOT')] = self.button(
            'lodestone', 'teleporters.menu.here-name', 'teleporters.menu.here-lore',
            {'name': here_name, 'owner': player_token(1), 'status': active_status})
        slots[self.java_slot(java_file, 'ICON_SLOT')] = self.button('item_frame', 'teleporters.menu.icon-name', 'teleporters.menu.icon-lore')
        slots[self.java_slot(java_file, 'TOGGLE_SLOT')] = self.button('lime_dye', 'teleporters.menu.deactivate-name', 'teleporters.menu.deactivate-lore')
        purple = to_plain_text(self.reader.message('teleporters.beam.colors.purple', 'Roxo'))
        slots[self.java_slot(java_file, 'BEAM_SLOT')] = self.button('purple_dye', 'teleporters.menu.beam-name', 'teleporters.menu.beam-lore',
                                                                     {'color': purple})

        return {'common': self.menu('teleporters.menu.title', 6, slots, {'name': here_name}),
                'beam': self.beam_menu(here_name),
                'recipe': self.reader.crafting_recipe('crafts/lodestone.yml', 'Magnetita do teleportador')}

    def beam_menu(self, here_name):
        """Janela da cor do feixe de luz: as 16 cores de tinta e Sem feixe; a cor atual (roxo) brilha."""
        colors = ['white', 'orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink', 'gray', 'light_gray', 'cyan',
                  'purple', 'blue', 'brown', 'green', 'red', 'black']  # ordem do DyeColor do jogo
        slots = self.empty_slots(3)
        for slot, color in enumerate(colors):
            item = self.button(f'{color}_dye', f'teleporters.beam.colors.{color}', 'teleporters.beam.color-lore')
            item['glint'] = color == 'purple'
            slots[slot] = item
        slots[self.java_slot('modules/teleporters/TeleporterBeamMenu.java', 'NO_BEAM_SLOT')] = self.button(
            'barrier', 'teleporters.beam.none-name', 'teleporters.beam.none-lore')
        return self.menu('teleporters.beam.title', 3, slots, {'name': here_name})

    # ─────────────────────────────────────────
    #  Skins
    # ─────────────────────────────────────────

    def skin_head(self, label, icon, lore_key):
        head = self.button('player_head', 'skins.menu.head-name', lore_key, {'name': label})
        head['icon'] = icon
        return head

    def skin_menu(self, site_player_count=20):
        """Steve e Alex primeiro, depois os jogadores (no site: os jogadores cadastrados), como no /skin."""
        java_file = 'modules/skins/SkinMenu.java'
        slots = self.empty_slots(6)
        slots[0] = self.skin_head('Steve', self.assets.head_icon('skin_steve', 'entity/player/wide/steve'), 'skins.menu.preset-lore')
        slots[1] = self.skin_head('Alex', self.assets.head_icon('skin_alex', 'entity/player/slim/alex'), 'skins.menu.preset-lore')
        for number in range(1, site_player_count + 1):
            slots[1 + number] = self.skin_head(player_token(number), player_head_url(number), 'skins.menu.player-lore')
        slots[self.java_slot(java_file, 'BACK_TO_OWN_SLOT')] = self.button('barrier', 'skins.menu.back-to-own', 'skins.menu.back-to-own-lore')
        return self.menu('skins.menu.title', 6, slots, {'page': 1}, fill_with_glass=False)

    # ─────────────────────────────────────────
    #  Cabeças (/cabeca)
    # ─────────────────────────────────────────

    def head_shop_menu(self):
        java_file = 'modules/heads/HeadShopMenu.java'
        catalog = self.reader.read_yaml('heads.yml')
        default_price = catalog.get('price', 20)
        slots = self.empty_slots(6)
        heads = list((catalog.get('heads') or {}).values())[:self.java_slot(java_file, 'HEADS_PER_PAGE')]
        for slot, head in enumerate(heads):
            item = self.button('player_head', 'heads.menu.head-name', 'heads.menu.head-lore',
                               {'name': head.get('name', ''), 'price': head.get('price', default_price), 'currency': self.currency})
            item['icon'] = self.assets.custom_head_icon(str(head.get('texture', '')), self.skin_cache_folder)
            slots[slot] = item
        slots[self.java_slot(java_file, 'BALANCE_SLOT')] = self.button('sunflower', 'heads.menu.balance', None,
                                                                         {'balance': 1250, 'currency': self.currency})
        return self.menu('heads.menu.title', 6, slots, {'page': 1}, fill_with_glass=False)

    # ─────────────────────────────────────────
    #  Familiares (/familiares)
    # ─────────────────────────────────────────

    def familiars_menu(self):
        """Exemplo: quatro tipos de familiar, o primeiro fora com o dono e aberto mostrando cada um."""
        java_file = 'modules/familiars/FamiliarsMenu.java'
        source = self.reader.read_java(java_file)
        group_slots = self.reader.java_int_array(source, 'GROUP_SLOTS')
        first_member_slot = self.java_slot(java_file, 'FIRST_MEMBER_SLOT')
        group_hint = self.reader.message('familiars.menu.group-hint', [])
        slots = self.empty_slots(6)
        for position, familiar in enumerate(self.reader.familiars()[:4]):
            is_out = position == 0
            kind_name = self.reader.message(f"familiars.kinds.{familiar['id']}", familiar['id'])
            lore = self.reader.message('familiars.menu.active' if is_out else 'familiars.menu.stored', []) + group_hint
            counts = {'count': 2 if is_out else 1, 'limit': 3, 'resting': 1 if is_out else 0}
            group = self.reader.item(familiar['egg']['material'], name=kind_name, lore=lore, placeholders=counts,
                                     show_attributes=False)
            group['glint'] = is_out  # no jogo o grupo que está fora com o dono brilha
            slots[group_slots[position]] = group
            if is_out:
                member_hint = self.reader.message('familiars.menu.member-hint', [])
                ready = self.reader.message('familiars.menu.member-ready', []) + member_hint
                resting = self.reader.message('familiars.menu.member-resting', []) + member_hint
                member_name = self.reader.message('familiars.menu.member-name', '<kind> #<number>').replace('<kind>', kind_name)
                slots[first_member_slot] = self.reader.item(familiar['egg']['material'], name=member_name, lore=ready,
                                                            placeholders={'number': 1}, show_attributes=False)
                slots[first_member_slot + 1] = self.reader.item(familiar['egg']['material'], name=member_name, lore=resting,
                                                                placeholders={'number': 2, 'minutes': 4, 'seconds': 30},
                                                                show_attributes=False)
        return self.menu('familiars.menu.title', 6, slots)

    # ─────────────────────────────────────────
    #  Missões (cada personagem em missions/*.yml)
    # ─────────────────────────────────────────

    def mission_reward_text(self, reward):
        parts = []
        if reward.get('coins'):
            parts.append(f"{reward['coins']} {self.currency}")
        for text in reward.get('items') or []:
            item = self.reader.item_from_text(text)
            parts.append(f"{item['amount']} {item['name_text']}")
        return ', '.join(parts)

    def mission_objective_text(self, objective):
        if str(objective.get('type', '')).upper() == 'DELIVER':
            names = []
            for text in objective.get('items') or []:
                material, _, amount = text.partition(':')
                if material.upper().startswith('BOSS_KEY_'):
                    boss_file = self.reader.boss_files().get(material[len('BOSS_KEY_'):].lower(), {})
                    names.append(f"{amount or 1} Chave: {to_plain_text(boss_file.get('name', material))}")
                else:
                    names.append(f"{amount or 1} {self.assets.item_name(material.lower())}")
            return ', '.join(names)
        mob = str(objective.get('mob', '')).lower()
        return f"{objective.get('amount', 1)} {self.assets.entity_name(mob)}"

    def mission_icon(self, mission, state):
        """Uma missão no caminho: concluída, em andamento ou trancada (vidro preto), como no MissionsMenu.java."""
        title = mission.get('title', '')
        if state == 'locked':
            return self.reader.item('black_stained_glass_pane', name=title, lore=self.reader.message('missions.menu.locked', []),
                                    show_attributes=False)
        lore = list(mission.get('description') or [])
        lore += self.reader.message('missions.menu.reward', [])
        objective = mission.get('objective', {})
        is_kill_mission = str(objective.get('type', '')).upper() != 'DELIVER'
        state_lore = {'done': 'missions.menu.done', 'available': 'missions.menu.available',
                      'active': 'missions.menu.active-kill' if is_kill_mission else 'missions.menu.active-deliver'}[state]
        lore += self.reader.message(state_lore, [])
        icon = self.reader.item(str(mission.get('icon', 'paper')).lower(), name=title, lore=lore, show_attributes=False,
                                placeholders={'reward': self.mission_reward_text(mission.get('reward', {})),
                                              'objective': self.mission_objective_text(objective),
                                              'kills': 0, 'amount': objective.get('amount', 1),
                                              'mob': self.assets.entity_name(str(objective.get('mob', '')).lower())})
        icon['glint'] = state == 'done'
        return icon

    def missions_menus(self):
        java_file = 'modules/missions/menu/MissionsMenu.java'
        source = self.reader.read_java(java_file)
        path_slots = self.reader.java_int_array(source, 'PATH_SLOTS')
        link_slots = self.reader.java_int_array(source, 'LINK_SLOTS')
        per_column = self.java_slot(java_file, 'MISSIONS_PER_COLUMN')
        folder = os.path.join(self.reader.plugin_folder, 'src', 'main', 'resources', 'missions')
        menus = []
        for file_name in sorted(os.listdir(folder)):
            character = self.reader.read_yaml(f'missions/{file_name}')
            missions = list((character.get('missions') or {}).values())[:len(path_slots)]
            slots = self.empty_slots(6)
            for position, mission in enumerate(missions):
                state = 'done' if position == 0 else 'active' if position == 1 else 'locked'
                slots[path_slots[position]] = self.mission_icon(mission, state)
                ends_a_column = (position + 1) % per_column == 0
                if ends_a_column and position < len(missions) - 1:
                    link = 'lime_stained_glass_pane' if state == 'done' else 'gray_stained_glass_pane'
                    slots[link_slots[position // per_column]] = self.reader.item(link, name='<white> ', show_attributes=False)
            slots[self.java_slot(java_file, 'CLOSE_SLOT')] = self.button('barrier', 'missions.menu.close')
            menus.append(self.menu('missions.menu.title', 6, slots, {'name': to_plain_text(character.get('name', file_name))}))
        return menus

    # ─────────────────────────────────────────
    #  Tudo junto, por guia
    # ─────────────────────────────────────────

    def guide_visuals(self):
        return {
            'moedas': {'coin': self.coin(), 'coin_stack': self.coin(64), 'bank_menu': self.bank_menu()},
            'terrenos': {'land_menu': self.land_menu(), 'land': self.land_prices(),
                         'land_submenus': [self.player_permissions_menu(), self.global_mode_menu(),
                                           self.mob_rules_menu(), self.delete_land_menu()]},
            'lojas-de-placa': {'sign': self.shop_sign()},
            'teleportadores': self.teleporter_menus(),
            'skins': {'skin_menu': self.skin_menu()},
            'cabecas': {'head_shop_menu': self.head_shop_menu()},
            'familiares': {'familiars_menu': self.familiars_menu()},
            'missoes': {'missions_menus': self.missions_menus()},
        }
