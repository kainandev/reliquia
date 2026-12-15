"""
Menus de baú do plugin com dados de exemplo, para os guias da Wiki mostrarem a tela como o jogador vê no jogo.

Cada menu usa os textos do messages.yml, os ícones e as posições (slots) do código Java do menu.
Só os dados são de exemplo (nome do teleportador, saldo, tamanho do terreno).

Jogadores de exemplo: o texto __PLAYER1__, __PLAYER2__... é trocado pelo site por jogadores de verdade
(wiki/routes.py), e __PLAYER1_URL__ pelo nick pronto para ir num endereço (cabeça do jogador).
"""
from wiki_builder.minimessage import to_html, to_plain_text

MENU_COLUMNS = 9
PLAYER_HEAD_URL = 'https://mc-heads.net/avatar/{nick}/64'


def player_token(number):
    return f'__PLAYER{number}__'


def player_head_url(number):
    return PLAYER_HEAD_URL.format(nick=f'__PLAYER{number}_URL__')


class PluginMenus:

    def __init__(self, reader, assets):
        self.reader = reader
        self.assets = assets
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

    def teleporter_destination(self, name, owner, is_warp=False, world='Mundo normal', position=(120, 70, -340)):
        teleporters = self.config.get('teleporters', {})
        icon = teleporters.get('warp-icon', 'WITHER_SKELETON_SKULL').lower() if is_warp else 'lodestone'
        level = teleporters.get('warp-min-level' if is_warp else 'min-level', 0)
        points = teleporters.get('warp-cost-points' if is_warp else 'cost-points', 0)
        return self.button(icon, 'teleporters.menu.destination-name', 'teleporters.menu.destination-lore',
                           {'name': name, 'world': world, 'x': position[0], 'y': position[1], 'z': position[2],
                            'owner': owner, 'level': level, 'points': points})

    def teleporter_menus(self):
        """As duas abas do teleportador: destinos comuns (spawn e bases dos jogadores) e Locais do servidor (arena)."""
        java_file = 'modules/teleporters/TeleporterMenu.java'
        tab_slot = self.java_slot(java_file, 'TAB_SLOT')
        warp_icon = self.config.get('teleporters', {}).get('warp-icon', 'WITHER_SKELETON_SKULL').lower()
        here_name = f'Base de {player_token(1)}'
        active_status = to_plain_text(self.reader.message('teleporters.status-active', 'Ativo'))

        common = self.empty_slots(6)
        destinations = [self.teleporter_destination('Spawn', 'Servidor', position=(0, 72, 0))]
        destinations += [self.teleporter_destination(f'Base de {player_token(number)}', player_token(number),
                                                     position=(150 * number, 64 + number, -90 * number)) for number in range(2, 6)]
        destination_slots = [slot for slot in range(45) if slot != tab_slot]
        for slot, destination in zip(destination_slots, destinations):
            common[slot] = destination
        common[tab_slot] = self.button(warp_icon, 'teleporters.menu.warps-name', 'teleporters.menu.warps-lore')
        common[self.java_slot(java_file, 'RENAME_SLOT')] = self.button('name_tag', 'teleporters.menu.rename-name', 'teleporters.menu.rename-lore')
        common[self.java_slot(java_file, 'THIS_TELEPORTER_SLOT')] = self.button(
            'ender_eye', 'teleporters.menu.here-name', 'teleporters.menu.here-lore',
            {'name': here_name, 'owner': player_token(1), 'status': active_status})
        common[self.java_slot(java_file, 'TOGGLE_SLOT')] = self.button('lime_dye', 'teleporters.menu.deactivate-name', 'teleporters.menu.deactivate-lore')

        warps = self.empty_slots(6)
        warps[0] = self.teleporter_destination('Arena', 'Servidor', is_warp=True, position=(300, 80, 300))
        warps[1] = self.teleporter_destination('Praça de encontro', 'Servidor', is_warp=True, position=(12, 72, -20))
        warps[tab_slot] = self.button('compass', 'teleporters.menu.back-to-destinations')
        warps[self.java_slot(java_file, 'THIS_TELEPORTER_SLOT')] = common[self.java_slot(java_file, 'THIS_TELEPORTER_SLOT')]

        return {'common': self.menu('teleporters.menu.title', 6, common, {'name': here_name}),
                'warps': self.menu('teleporters.menu.title-warps', 6, warps),
                'recipe': self.reader.crafting_recipe('teleporter/craft.yml', 'Magnetita do teleportador')}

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
    #  Tudo junto, por guia
    # ─────────────────────────────────────────

    def guide_visuals(self):
        return {
            'moedas': {'coin': self.coin(), 'coin_stack': self.coin(64), 'bank_menu': self.bank_menu()},
            'terrenos': {'land_menu': self.land_menu(), 'land': self.land_prices()},
            'lojas-de-placa': {'sign': self.shop_sign()},
            'teleportadores': self.teleporter_menus(),
            'skins': {'skin_menu': self.skin_menu()},
        }
