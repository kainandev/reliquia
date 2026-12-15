"""
Lê o jar do Minecraft (texturas) e os arquivos de idioma (nomes oficiais em português).

Gera os ícones dos itens em static/wiki/icons/ seguindo os modelos do próprio jogo (wiki_builder/item_icons.py).
"""
import io
import json
import os
import re
import shutil
import urllib.request
import zipfile

from PIL import Image

from wiki_builder.item_icons import ItemIcons


# O escudo no jogo é desenhado pelo modelo da entidade; o ícone usa a frente dele (recorte da textura do jar).
SPECIAL_ICONS = {
    'shield': ('assets/minecraft/textures/entity/shield/shield_base_nopattern.png', (2, 2, 14, 24)),
}
class MinecraftAssets:

    def __init__(self, jar_path, minecraft_folder, icons_output_folder, icons_public_url,
                 music_output_folder=None, music_public_url=None):
        self.jar = zipfile.ZipFile(jar_path)
        self.minecraft_folder = minecraft_folder
        self.music_output_folder = music_output_folder
        self.music_public_url = music_public_url
        self.files_in_jar = set(self.jar.namelist())
        self.icons_output_folder = icons_output_folder
        self.icons_public_url = icons_public_url
        self.generated_icons = {}
        self.icons_without_model = []
        self.item_icons = ItemIcons(self.jar)
        version_info_file = jar_path.replace('.jar', '.json')
        self.asset_objects = self.load_asset_index(minecraft_folder, version_info_file)
        self.portuguese = self.read_language('pt_br')
        self.english = json.loads(self.jar.read('assets/minecraft/lang/en_us.json'))
        os.makedirs(icons_output_folder, exist_ok=True)

    # ─────────────────────────────────────────
    #  Nomes oficiais
    # ─────────────────────────────────────────

    @staticmethod
    def load_asset_index(minecraft_folder, version_info_file):
        """Idiomas e sons ficam fora do jar, em assets/objects, achados pelo índice da versão."""
        with open(version_info_file) as version_info:
            index_id = json.load(version_info)['assetIndex']['id']
        with open(os.path.join(minecraft_folder, 'assets', 'indexes', f'{index_id}.json')) as index_file:
            return json.load(index_file)['objects']

    def asset_object_path(self, asset_name):
        file_hash = self.asset_objects[asset_name]['hash']
        return os.path.join(self.minecraft_folder, 'assets', 'objects', file_hash[:2], file_hash)

    def read_language(self, language):
        with open(self.asset_object_path(f'minecraft/lang/{language}.json'), encoding='utf-8') as language_file:
            return json.load(language_file)

    def music_disc_audio(self, disc_id):
        """Copia a música do disco (sounds/records/<disco>.ogg) para o site. None se o disco não tiver áudio."""
        asset_name = f'minecraft/sounds/records/{disc_id}.ogg'
        if not disc_id or not self.music_output_folder or asset_name not in self.asset_objects:
            return None
        os.makedirs(self.music_output_folder, exist_ok=True)
        output_file = os.path.join(self.music_output_folder, f'{disc_id}.ogg')
        shutil.copyfile(self.asset_object_path(asset_name), output_file)
        return f'{self.music_public_url}/{disc_id}.ogg'

    def translate(self, key):
        return self.portuguese.get(key) or self.english.get(key)

    def item_name(self, material_id):
        material_id = material_id.lower()
        return (self.translate(f'item.minecraft.{material_id}')
                or self.translate(f'block.minecraft.{material_id}')
                or material_id.replace('_', ' ').capitalize())

    def entity_name(self, entity_id):
        return self.translate(f'entity.minecraft.{entity_id.lower()}') or entity_id.replace('_', ' ').capitalize()

    def enchantment_with_level(self, enchantment_id, level):
        name = self.translate(f'enchantment.minecraft.{enchantment_id.lower()}') or enchantment_id.title()
        if level <= 1 and enchantment_id.lower() in ('mending', 'aqua_affinity', 'silk_touch', 'infinity', 'flame', 'channeling', 'multishot'):
            return name
        return f"{name} {self.translate(f'enchantment.level.{level}') or level}"

    def effect_name(self, effect_id):
        return self.translate(f'effect.minecraft.{effect_id.lower()}') or effect_id.title()

    # ─────────────────────────────────────────
    #  Ícones
    # ─────────────────────────────────────────

    def icon(self, material_id):
        """Endereço público do ícone do item (gera o arquivo na primeira vez)."""
        material_id = material_id.lower()
        if material_id in self.generated_icons:
            return self.generated_icons[material_id]
        image = self.build_icon_image(material_id)
        image.save(os.path.join(self.icons_output_folder, f'{material_id}.png'))
        url = f'{self.icons_public_url}/{material_id}.png'
        self.generated_icons[material_id] = url
        return url

    def build_icon_image(self, material_id):
        """Ícone desenhado pelo modelo do próprio jogo; itens de modelo especial (cabeças, escudo) pela textura da entidade."""
        image = self.item_icons.icon(material_id)
        if image is not None:
            return image
        if material_id in SPECIAL_ICONS:
            texture_path, crop_box = SPECIAL_ICONS[material_id]
            return self.item_icons.flat_icon_from_image(self.read_image(texture_path).crop(crop_box))
        self.icons_without_model.append(material_id)
        return self.item_icons.icon('barrier')

    def head_icon(self, icon_name, skin_texture_id):
        """Cabeça de jogador com uma skin do jar (ex.: Steve e Alex no menu do /skin), desenhada como no inventário."""
        if icon_name not in self.generated_icons:
            display = self.item_icons.inventory_display('item/template_skull')
            self.item_icons.head_icon(skin_texture_id, display).save(os.path.join(self.icons_output_folder, f'{icon_name}.png'))
            self.generated_icons[icon_name] = f'{self.icons_public_url}/{icon_name}.png'
        return self.generated_icons[icon_name]

    def custom_head_icon(self, texture_hash, cache_folder):
        """
        Cabeça da loja do /cabeca: a skin vem do servidor oficial de texturas da Mojang pelo código do heads.yml
        (só letras de a até f e números, conferido antes de ir no endereço). Fica guardada em cache_folder.
        """
        if not re.fullmatch(r'[0-9a-f]{32,80}', texture_hash or ''):
            return self.icon('player_head')
        icon_name = f'head_{texture_hash[:16]}'
        if icon_name not in self.generated_icons:
            cached_file = os.path.join(cache_folder, f'skin_{texture_hash}.png')
            if not os.path.exists(cached_file):
                os.makedirs(cache_folder, exist_ok=True)
                request = urllib.request.Request(f'https://textures.minecraft.net/texture/{texture_hash}',
                                                 headers={'User-Agent': 'reliquia-wiki-builder'})
                with urllib.request.urlopen(request, timeout=30) as response:
                    skin_bytes = response.read()
                with open(cached_file, 'wb') as cached:
                    cached.write(skin_bytes)
            self.item_icons.register_texture(f'custom_heads/{texture_hash}', Image.open(cached_file))
            return self.head_icon(icon_name, f'custom_heads/{texture_hash}')
        return self.generated_icons[icon_name]

    def grass_tile(self, icon_name):
        """Grama vista de cima (textura do jar com a cor da grama), usada no desenho dos chunks do guia de terrenos."""
        if icon_name not in self.generated_icons:
            grass = self.item_icons.texture('block/grass_block_top')
            color = self.item_icons.tint_color({'type': 'grass', 'temperature': 0.8, 'downfall': 0.4})
            self.item_icons.apply_color(grass, color).resize((32, 32), Image.NEAREST).save(
                os.path.join(self.icons_output_folder, f'{icon_name}.png'))
            self.generated_icons[icon_name] = f'{self.icons_public_url}/{icon_name}.png'
        return self.generated_icons[icon_name]

    def texture_piece(self, icon_name, texture_id, uv, scale=8):
        """Pedaço de uma textura do jar pelo "uv" de um modelo (0 a 16), ampliado (ex.: a frente da placa)."""
        if icon_name not in self.generated_icons:
            texture = self.item_icons.texture(texture_id)
            pixels_per_unit = texture.width / 16
            piece = texture.crop(tuple(round(value * pixels_per_unit) for value in uv))
            piece.resize((piece.width * scale, piece.height * scale), Image.NEAREST).save(
                os.path.join(self.icons_output_folder, f'{icon_name}.png'))
            self.generated_icons[icon_name] = f'{self.icons_public_url}/{icon_name}.png'
        return self.generated_icons[icon_name]

    def read_image(self, path_in_jar):
        return Image.open(io.BytesIO(self.jar.read(path_in_jar))).convert('RGBA')

    def copy_texture(self, path_in_jar, output_file):
        self.read_image(path_in_jar).save(output_file)
