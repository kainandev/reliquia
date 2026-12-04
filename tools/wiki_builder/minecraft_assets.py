"""
Lê o jar do Minecraft (texturas) e os arquivos de idioma (nomes oficiais em português).

Gera os ícones dos itens em static/wiki/icons/. Item usa a textura dele; bloco vira um cubo
desenhado em perspectiva (como aparece no inventário do jogo).
"""
import io
import json
import os
import zipfile

from PIL import Image, ImageDraw, ImageEnhance

ICON_SIZE = 64
TEXTURE_SIZE = 16

# Itens que no jogo são desenhados por modelo especial (não têm textura simples de item).
SPECIAL_ICONS = {
    'shield': ('assets/minecraft/textures/entity/shield/shield_base_nopattern.png', (2, 2, 14, 24)),
    'wither_skeleton_skull': ('assets/minecraft/textures/entity/skeleton/wither_skeleton.png', (8, 8, 16, 16)),
    'skeleton_skull': ('assets/minecraft/textures/entity/skeleton/skeleton.png', (8, 8, 16, 16)),
}
# Blocos cujas faces têm nomes diferentes do próprio bloco.
BLOCK_FACE_NAMES = {
    'sniffer_egg': ('sniffer_egg_not_cracked_top', 'sniffer_egg_not_cracked_east', 'sniffer_egg_not_cracked_north'),
    'spawner': ('spawner', 'spawner', 'spawner'),
    'trial_spawner': ('trial_spawner_top_inactive', 'trial_spawner_side_inactive', 'trial_spawner_side_inactive'),
    'vault': ('vault_top', 'vault_side_off', 'vault_front_off'),
    'suspicious_gravel': ('suspicious_gravel_0', 'suspicious_gravel_0', 'suspicious_gravel_0'),
    'suspicious_sand': ('suspicious_sand_0', 'suspicious_sand_0', 'suspicious_sand_0'),
}


class MinecraftAssets:

    def __init__(self, jar_path, minecraft_folder, icons_output_folder, icons_public_url):
        self.jar = zipfile.ZipFile(jar_path)
        self.files_in_jar = set(self.jar.namelist())
        self.icons_output_folder = icons_output_folder
        self.icons_public_url = icons_public_url
        self.generated_icons = {}
        version_info_file = jar_path.replace('.jar', '.json')
        self.portuguese = self.load_language(minecraft_folder, version_info_file, 'pt_br')
        self.english = json.loads(self.jar.read('assets/minecraft/lang/en_us.json'))
        os.makedirs(icons_output_folder, exist_ok=True)

    # ─────────────────────────────────────────
    #  Nomes oficiais
    # ─────────────────────────────────────────

    @staticmethod
    def load_language(minecraft_folder, version_info_file, language):
        """Os idiomas ficam fora do jar, em assets/objects, achados pelo índice da versão."""
        with open(version_info_file) as version_info:
            index_id = json.load(version_info)['assetIndex']['id']
        with open(os.path.join(minecraft_folder, 'assets', 'indexes', f'{index_id}.json')) as index_file:
            objects = json.load(index_file)['objects']
        file_hash = objects[f'minecraft/lang/{language}.json']['hash']
        with open(os.path.join(minecraft_folder, 'assets', 'objects', file_hash[:2], file_hash), encoding='utf-8') as language_file:
            return json.load(language_file)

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
        item_texture = f'assets/minecraft/textures/item/{material_id}.png'
        if item_texture in self.files_in_jar:
            return self.scaled_flat_icon(self.first_animation_frame(self.read_image(item_texture)))
        first_frame_texture = f'assets/minecraft/textures/item/{material_id}_00.png'  # bússola e relógio são quadros soltos
        if first_frame_texture in self.files_in_jar:
            return self.scaled_flat_icon(self.read_image(first_frame_texture))
        if material_id in SPECIAL_ICONS:
            texture_path, crop_box = SPECIAL_ICONS[material_id]
            return self.scaled_flat_icon(self.read_image(texture_path).crop(crop_box))
        if material_id.endswith('_stained_glass_pane'):
            glass_texture = f"assets/minecraft/textures/block/{material_id.replace('_pane', '')}.png"
            return self.scaled_flat_icon(self.read_image(glass_texture))
        if material_id.endswith('_banner_pattern'):
            return self.scaled_flat_icon(self.read_image('assets/minecraft/textures/item/flower_banner_pattern.png'))
        block_faces = self.block_faces(material_id)
        if block_faces:
            return self.isometric_block_icon(*block_faces)
        return self.scaled_flat_icon(self.read_image('assets/minecraft/textures/item/barrier.png'))

    def read_image(self, path_in_jar):
        return Image.open(io.BytesIO(self.jar.read(path_in_jar))).convert('RGBA')

    @staticmethod
    def first_animation_frame(image):
        """Textura animada é uma tira vertical de quadros; o ícone usa o primeiro."""
        width, height = image.size
        return image.crop((0, 0, width, width)) if height > width else image

    @staticmethod
    def scaled_flat_icon(image):
        canvas = Image.new('RGBA', (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
        scale = ICON_SIZE // max(image.size)
        resized = image.resize((image.width * scale, image.height * scale), Image.NEAREST)
        canvas.paste(resized, ((ICON_SIZE - resized.width) // 2, (ICON_SIZE - resized.height) // 2), resized)
        return canvas

    def block_faces(self, material_id):
        """Texturas de cima, da esquerda e da direita do bloco; None se não for bloco."""
        def texture(name):
            path = f'assets/minecraft/textures/block/{name}.png'
            if path not in self.files_in_jar:
                return None
            image = self.first_animation_frame(self.read_image(path))
            return image.resize((TEXTURE_SIZE, TEXTURE_SIZE), Image.NEAREST)

        if material_id in BLOCK_FACE_NAMES:
            return tuple(texture(name) for name in BLOCK_FACE_NAMES[material_id])
        side = texture(material_id) or texture(f'{material_id}_side') or texture(f'{material_id}_front')
        if side is None:
            return None
        top = texture(f'{material_id}_top') or side
        return top, side, side

    @staticmethod
    def isometric_block_icon(top, left, right):
        """
        Cubo visto de cima, como no inventário. Cada face é deformada (transformação afim)
        para ocupar seu losango; as laterais ficam mais escuras para dar volume.
        """
        canvas = Image.new('RGBA', (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
        half, quarter = ICON_SIZE // 2, ICON_SIZE // 4
        unit = ICON_SIZE / 32  # tamanho de 1 pixel da textura no desenho
        faces = [
            # textura, origem (canto da textura no desenho), passo em u, passo em v, brilho, polígono
            (top, (half, 0), (2 * unit, unit), (-2 * unit, unit), 1.0,
             [(half, 0), (ICON_SIZE, quarter), (half, half), (0, quarter)]),
            (left, (0, quarter), (2 * unit, unit), (0, 2 * unit), 0.75,
             [(0, quarter), (half, half), (half, ICON_SIZE), (0, ICON_SIZE - quarter)]),
            (right, (half, half), (2 * unit, -unit), (0, 2 * unit), 0.55,
             [(half, half), (ICON_SIZE, quarter), (ICON_SIZE, ICON_SIZE - quarter), (half, ICON_SIZE)]),
        ]
        for texture, origin, step_u, step_v, brightness, polygon in faces:
            # Para cada ponto do desenho, a transformação afim diz de qual pixel da textura ele vem.
            determinant = step_u[0] * step_v[1] - step_v[0] * step_u[1]
            a, b = step_v[1] / determinant, -step_v[0] / determinant
            d, e = -step_u[1] / determinant, step_u[0] / determinant
            c = -(a * origin[0] + b * origin[1])
            f = -(d * origin[0] + e * origin[1])
            face = texture.transform((ICON_SIZE, ICON_SIZE), Image.AFFINE, (a, b, c, d, e, f), resample=Image.NEAREST)
            face = ImageEnhance.Brightness(face).enhance(brightness)
            mask = Image.new('L', (ICON_SIZE, ICON_SIZE), 0)
            ImageDraw.Draw(mask).polygon(polygon, fill=255)
            face_alpha = Image.composite(face, Image.new('RGBA', face.size, (0, 0, 0, 0)), mask)
            canvas = Image.alpha_composite(canvas, face_alpha)
        return canvas

    def copy_texture(self, path_in_jar, output_file):
        self.read_image(path_in_jar).save(output_file)
