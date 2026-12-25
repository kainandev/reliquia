"""
Preço dos vendedores, com a mesma conta do plugin (core/economy/ItemValues.java e TradePrice.java):

- prices.yml tem o valor (em coins) dos materiais básicos; "same-as" copia o valor de um item para outro.
- O valor do que se fabrica sai das receitas do jogo (lidas do jar): soma dos ingredientes dividida pelo
  que a receita entrega. Com várias receitas, vale a mais barata. Valor escrito no arquivo sempre vence.
- Villager VENDE pelo valor arredondado para cima; COMPRA por sell-percent % do valor, arredondado para baixo
  (ou a % do próprio vendedor em sell-percent-by-villager).
- Até 128 coins o preço vai em moedas; acima disso em diamante, ouro e ferro.
"""
import json
import math

RECIPE_PASSES = 12
MAX_STACK = 64
COOKING_TYPES = ('minecraft:smelting', 'minecraft:blasting', 'minecraft:smoking', 'minecraft:campfire_cooking')


def without_namespace(item_id):
    return item_id.replace('minecraft:', '')


class ItemValues:

    def __init__(self, prices_file, minecraft_jar):
        self.jar = minecraft_jar
        self.sell_percent = max(0, min(100, int(prices_file.get('sell-percent', 50))))
        self.sell_percent_by_villager = {name.lower(): max(0, min(100, int(percent)))
                                         for name, percent in (prices_file.get('sell-percent-by-villager') or {}).items()}
        self.written_in_file = {name.lower(): float(value) for name, value in (prices_file.get('values') or {}).items()}
        self.same_as = {name.lower(): str(original).lower() for name, original in (prices_file.get('same-as') or {}).items()}
        self.value_by_item = dict(self.written_in_file)
        self.items_by_tag = {}
        self.calculate_from_recipes(self.read_recipes())

    # ─────────────────────────────────────────
    #  Receitas do jogo
    # ─────────────────────────────────────────

    def tag_items(self, tag_name):
        """Itens de uma tag ("#minecraft:planks"), abrindo tags dentro de tags."""
        tag_name = without_namespace(tag_name.lstrip('#'))
        if tag_name in self.items_by_tag:
            return self.items_by_tag[tag_name]
        self.items_by_tag[tag_name] = []
        try:
            entries = json.loads(self.jar.read(f'data/minecraft/tags/item/{tag_name}.json'))['values']
        except KeyError:
            return []
        items = []
        for entry in entries:
            entry_id = entry['id'] if isinstance(entry, dict) else entry
            items.extend(self.tag_items(entry_id) if entry_id.startswith('#') else [without_namespace(entry_id)])
        self.items_by_tag[tag_name] = items
        return items

    def ingredient_options(self, ingredient):
        """Um ingrediente pode ser um item, uma tag ou uma lista de opções."""
        if isinstance(ingredient, list):
            return [option for part in ingredient for option in self.ingredient_options(part)]
        if isinstance(ingredient, dict):
            ingredient = ingredient.get('item') or ingredient.get('tag') and '#' + ingredient['tag'] or ''
        if ingredient.startswith('#'):
            return self.tag_items(ingredient)
        return [without_namespace(ingredient)]

    def read_recipes(self):
        """Cada receita vira (item_feito, quantidade, [opções de cada ingrediente])."""
        recipes = []
        for path in sorted(self.jar.namelist()):
            if not (path.startswith('data/minecraft/recipe/') and path.endswith('.json')):
                continue
            recipe = json.loads(self.jar.read(path))
            recipe_type = recipe.get('type')
            result = recipe.get('result')
            if not isinstance(result, dict) or 'id' not in result:
                continue
            if recipe_type == 'minecraft:crafting_shaped':
                letters = ''.join(recipe['pattern']).replace(' ', '')
                ingredients = [recipe['key'][letter] for letter in letters]
            elif recipe_type == 'minecraft:crafting_shapeless':
                ingredients = recipe['ingredients']
            elif recipe_type in COOKING_TYPES or recipe_type == 'minecraft:stonecutting':
                ingredients = [recipe['ingredient']]
            elif recipe_type == 'minecraft:smithing_transform':
                ingredients = [recipe['template'], recipe['base'], recipe['addition']]
            else:
                continue
            recipes.append((without_namespace(result['id']), result.get('count', 1),
                            [self.ingredient_options(ingredient) for ingredient in ingredients]))
        return recipes

    def cost_of_ingredients(self, ingredient_options):
        total = 0
        for options in ingredient_options:
            known_values = [self.value_by_item[option] for option in options if option in self.value_by_item]
            if not known_values:
                return None
            total += min(known_values)
        return total if ingredient_options else None

    def calculate_from_recipes(self, recipes):
        for _ in range(RECIPE_PASSES):
            something_changed = False
            for item, original in self.same_as.items():
                original_value = self.value_by_item.get(original)
                if original_value is not None and item not in self.written_in_file and self.value_by_item.get(item) != original_value:
                    self.value_by_item[item] = original_value
                    something_changed = True
            for result_item, result_count, ingredient_options in recipes:
                if result_item in self.written_in_file:
                    continue
                cost = self.cost_of_ingredients(ingredient_options)
                if cost is None:
                    continue
                unit_value = cost / result_count
                current = self.value_by_item.get(result_item)
                if current is None or unit_value < current - 0.0001:
                    self.value_by_item[result_item] = unit_value
                    something_changed = True
            if not something_changed:
                return

    # ─────────────────────────────────────────
    #  Preço de uma troca (TradePrice.java)
    # ─────────────────────────────────────────

    def whole_value(self, item, fallback):
        value = self.value_by_item.get(item)
        return fallback if value is None or value < 1 else math.floor(value + 0.5)  # igual ao Math.round do Java

    def denominations(self):
        return {'coin': 1, 'iron_ingot': self.whole_value('iron_ingot', 8),
                'gold_ingot': self.whole_value('gold_ingot', 64), 'diamond': self.whole_value('diamond', 256)}

    def sell_price(self, item, amount, price_multiplier=1):
        """
        Quanto o jogador paga por <amount> do item: [(material, quantidade)] com até 2 itens, ou None.
        price_multiplier: as lojas de construção cobram o valor vezes este número (VillagerTemplates.sellTrade).
        """
        unit_value = self.value_by_item.get(item)
        if unit_value is None:
            return None
        return self.payment(max(1, math.ceil(unit_value * amount * price_multiplier - 0.0001)), item)

    def payment(self, price, item_being_sold):
        value = self.denominations()
        if price <= MAX_STACK:
            return [('coin', price)]
        if price <= 2 * MAX_STACK:
            return [('coin', MAX_STACK), ('coin', price - MAX_STACK)]
        if price >= value['diamond'] and item_being_sold != 'diamond':
            biggest = 'diamond'
        elif price >= value['gold_ingot'] and item_being_sold != 'gold_ingot':
            biggest = 'gold_ingot'
        else:
            biggest = 'iron_ingot'
        biggest_count = min(MAX_STACK, price // value[biggest])
        rest = price - biggest_count * value[biggest]
        if rest == 0:
            return [(biggest, biggest_count)]
        for smaller in ('coin', 'iron_ingot', 'gold_ingot'):
            smaller_count = -(-rest // value[smaller])
            if value[smaller] < value[biggest] and smaller_count <= MAX_STACK:
                return [(biggest, biggest_count), (smaller, smaller_count)]
        return None

    def sell_percent_of(self, villager_id):
        return self.sell_percent_by_villager.get(villager_id.lower(), self.sell_percent)

    def buy_receipt(self, item, amount, sell_percent=None, price_multiplier=1):
        """
        O que o jogador recebe ao vender <amount> do item para o villager: (material, quantidade) ou None.
        Nas lojas de construção é a % do preço que a própria loja cobra (DiscoveryShop.withConstructionReceipt).
        """
        unit_value = self.value_by_item.get(item)
        if unit_value is None:
            return None
        percent = self.sell_percent if sell_percent is None else sell_percent
        paid = math.floor(unit_value * amount * price_multiplier * percent / 100 + 0.0001)
        if paid < 1:
            return None
        if paid <= MAX_STACK:
            return ('coin', paid)
        value = self.denominations()
        for denomination in ('iron_ingot', 'gold_ingot', 'diamond'):
            count = paid // value[denomination]
            if 1 <= count <= MAX_STACK:
                return (denomination, count)
        return ('diamond', MAX_STACK)
