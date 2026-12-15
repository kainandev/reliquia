"""
Ícone de cada item do jeito que o próprio jogo desenha no inventário, usando só o que está no jar do Minecraft:

1. assets/minecraft/items/<item>.json diz qual modelo o item usa (e as cores, como couro e grama).
2. O modelo (assets/minecraft/models/...) herda de um "parent" e diz as texturas e os cubos ("elements").
3. Item comum (parent item/generated) = as camadas layer0, layer1... uma por cima da outra.
   Bloco = cada cubo do modelo desenhado no ângulo do inventário ("display" → "gui", ex.: 30° e 225°),
   com o sombreado das faces que o jogo usa (cima clara, laterais mais escuras).

Nada é desenhado à mão: escada, laje, cerca e todo bloco diferente saem com o formato do modelo do jogo.
"""
import io
import json
import math

from PIL import Image, ImageChops, ImageDraw

ICON_SIZE = 64
PIXELS_PER_UNIT = ICON_SIZE / 16  # o slot do inventário tem 16 unidades de modelo
FLAT_ITEM_PARENTS = ('builtin/generated', 'item/generated', 'item/handheld')
# Sombreado de cada face no inventário (o mesmo do jogo com "gui_light": "side").
FACE_BRIGHTNESS = {'up': 1.0, 'down': 0.5, 'north': 0.8, 'south': 0.8, 'east': 0.6, 'west': 0.6}
# Cor de cada tinta no tecido (DyeColor do jogo; essa tabela fica no código do jogo, não no jar).
DYE_COLORS = {
    'white': (0xF9, 0xFF, 0xFE), 'orange': (0xF9, 0x80, 0x1D), 'magenta': (0xC7, 0x4E, 0xBD), 'light_blue': (0x3A, 0xB3, 0xDA),
    'yellow': (0xFE, 0xD8, 0x3D), 'lime': (0x80, 0xC7, 0x1F), 'pink': (0xF3, 0x8B, 0xAA), 'gray': (0x47, 0x4F, 0x52),
    'light_gray': (0x9D, 0x9D, 0x97), 'cyan': (0x16, 0x9C, 0x9C), 'purple': (0x89, 0x32, 0xB8), 'blue': (0x3C, 0x44, 0xAA),
    'brown': (0x83, 0x54, 0x32), 'green': (0x5E, 0x7C, 0x16), 'red': (0xB0, 0x2E, 0x26), 'black': (0x1D, 0x1D, 0x21),
}
HEAD_TEXTURES = {
    'skeleton': 'entity/skeleton/skeleton', 'wither_skeleton': 'entity/skeleton/wither_skeleton',
    'zombie': 'entity/zombie/zombie', 'creeper': 'entity/creeper/creeper', 'piglin': 'entity/piglin/piglin',
}
FACE_NORMALS = {'up': (0, 1, 0), 'down': (0, -1, 0), 'north': (0, 0, -1), 'south': (0, 0, 1),
                'east': (1, 0, 0), 'west': (-1, 0, 0)}


def without_namespace(identifier):
    return identifier.replace('minecraft:', '')


def color_from_integer(value):
    """Cor no formato do jogo (inteiro ARGB, às vezes negativo) para (r, g, b)."""
    value &= 0xFFFFFF
    return (value >> 16) & 255, (value >> 8) & 255, value & 255


def rotate_point(point, axis, angle_degrees, origin, rescale):
    """Gira um ponto em volta do eixo (x, y ou z) passando pela origem, como o "rotation" dos cubos do modelo."""
    angle = math.radians(angle_degrees)
    cosine, sine = math.cos(angle), math.sin(angle)
    x, y, z = (point[index] - origin[index] for index in range(3))
    if axis == 'x':
        y, z = y * cosine - z * sine, y * sine + z * cosine
    elif axis == 'y':
        x, z = x * cosine + z * sine, -x * sine + z * cosine
    else:
        x, y = x * cosine - y * sine, x * sine + y * cosine
    if rescale and cosine:
        stretch = 1 / cosine
        if axis != 'x':
            x *= stretch
        if axis != 'y':
            y *= stretch
        if axis != 'z':
            z *= stretch
    return x + origin[0], y + origin[1], z + origin[2]


def face_corners(face_name, start, end):
    """Cantos da face na ordem da textura: cima-esquerda, cima-direita, baixo-direita, baixo-esquerda."""
    x0, y0, z0 = start
    x1, y1, z1 = end
    return {
        'up': [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
        'down': [(x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0)],
        'north': [(x1, y1, z0), (x0, y1, z0), (x0, y0, z0), (x1, y0, z0)],
        'south': [(x0, y1, z1), (x1, y1, z1), (x1, y0, z1), (x0, y0, z1)],
        'west': [(x0, y1, z0), (x0, y1, z1), (x0, y0, z1), (x0, y0, z0)],
        'east': [(x1, y1, z1), (x1, y1, z0), (x1, y0, z0), (x1, y0, z1)],
    }[face_name]


def default_face_uv(face_name, start, end):
    """Recorte padrão da textura quando o modelo não diz o "uv" (mesma regra do jogo)."""
    x0, y0, z0 = start
    x1, y1, z1 = end
    return {
        'up': [x0, z0, x1, z1], 'down': [x0, 16 - z1, x1, 16 - z0],
        'north': [16 - x1, 16 - y1, 16 - x0, 16 - y0], 'south': [x0, 16 - y1, x1, 16 - y0],
        'west': [z0, 16 - y1, z1, 16 - y0], 'east': [16 - z1, 16 - y1, 16 - z0, 16 - y0],
    }[face_name]


class ItemIcons:

    def __init__(self, minecraft_jar):
        self.jar = minecraft_jar
        self.files_in_jar = set(minecraft_jar.namelist())
        self.models = {}
        self.textures = {}

    # ─────────────────────────────────────────
    #  Leitura do jar
    # ─────────────────────────────────────────

    def read_json(self, path):
        return json.loads(self.jar.read(path))

    def register_texture(self, texture_id, image):
        """Textura que não está no jar (ex.: skin de uma cabeça baixada da Mojang), para ser usada como as outras."""
        self.textures[f'assets/minecraft/textures/{texture_id}.png'] = image.convert('RGBA')

    def texture(self, texture_id):
        """Textura do jar (só o primeiro quadro das animadas)."""
        path = f'assets/minecraft/textures/{without_namespace(texture_id)}.png'
        if path not in self.textures:
            if path not in self.files_in_jar:
                self.textures[path] = None
            else:
                image = Image.open(io.BytesIO(self.jar.read(path))).convert('RGBA')
                if image.height > image.width:
                    image = image.crop((0, 0, image.width, image.width))
                self.textures[path] = image
        return self.textures[path]

    def model(self, model_id):
        """Modelo com a herança resolvida: texturas somadas, cubos e "display" do mais próximo."""
        model_id = without_namespace(model_id)
        if model_id in self.models:
            return self.models[model_id]
        path = f'assets/minecraft/models/{model_id}.json'
        raw = self.read_json(path) if path in self.files_in_jar else {}
        resolved = {'parents': [model_id], 'textures': {}, 'elements': None, 'display': {}}
        if raw.get('parent'):
            parent = self.model(raw['parent'])
            resolved['parents'] += parent['parents']
            resolved['textures'] = dict(parent['textures'])
            resolved['elements'] = parent['elements']
            resolved['display'] = dict(parent['display'])
        resolved['textures'].update(raw.get('textures', {}))
        if 'elements' in raw:
            resolved['elements'] = raw['elements']
        resolved['display'].update(raw.get('display', {}))
        self.models[model_id] = resolved
        return resolved

    @staticmethod
    def texture_reference(textures, reference, depth=0):
        """"#side" aponta para outra chave das texturas; segue até achar o caminho da textura."""
        while depth < 10:
            if isinstance(reference, dict):  # versões novas: {"sprite": "block/...", "force_translucent": true}
                reference = reference.get('sprite')
            if not reference or not reference.startswith('#'):
                return reference
            reference = textures.get(reference[1:])
            depth += 1
        return None

    def item_model_and_tints(self, item_id):
        """Qual modelo o inventário mostra para o item (o caso padrão de cada escolha) e as cores das camadas."""
        path = f'assets/minecraft/items/{item_id}.json'
        if path not in self.files_in_jar:
            return None, [], None
        definition = self.read_json(path)['model']
        while True:
            kind = without_namespace(definition.get('type', 'model'))
            if kind == 'model':
                return definition['model'], definition.get('tints', []), None
            if kind == 'special':
                return definition.get('base'), [], definition.get('model', {})
            if kind == 'select':
                definition = self.case_for_inventory(definition)
            elif kind == 'condition':
                definition = definition.get('on_false') or definition['on_true']
            elif kind == 'range_dispatch':
                definition = definition.get('fallback') or definition['entries'][0]['model']
            elif kind == 'composite':
                definition = definition['models'][0]
            else:
                return None, [], None

    @staticmethod
    def case_for_inventory(select_definition):
        """Na escolha por "onde o item aparece" vale o caso "gui" (inventário); nas outras, o padrão."""
        for case in select_definition.get('cases', []):
            when = case['when'] if isinstance(case['when'], list) else [case['when']]
            if 'gui' in when:
                return case['model']
        return select_definition.get('fallback') or select_definition['cases'][0]['model']

    def tint_color(self, tint):
        if not tint:
            return None
        kind = without_namespace(tint.get('type', ''))
        if kind in ('grass', 'foliage'):
            colormap = self.texture(f'colormap/{kind}')
            temperature = max(0.0, min(1.0, tint.get('temperature', 0.5)))
            downfall = max(0.0, min(1.0, tint.get('downfall', 1.0))) * temperature
            x = int((1 - temperature) * (colormap.width - 1))
            y = int((1 - downfall) * (colormap.height - 1))
            return colormap.getpixel((x, y))[:3]
        value = tint.get('default', tint.get('value'))
        return color_from_integer(value) if isinstance(value, int) else None

    @staticmethod
    def apply_color(image, color, brightness=1.0):
        red, green, blue = color or (255, 255, 255)
        multiplier = (red / 255 * brightness, green / 255 * brightness, blue / 255 * brightness)
        bands = image.split()
        tinted = [band.point(lambda value, factor=factor: int(value * factor)) for band, factor in zip(bands[:3], multiplier)]
        return Image.merge('RGBA', (*tinted, bands[3]))

    # ─────────────────────────────────────────
    #  Desenho
    # ─────────────────────────────────────────

    def icon(self, item_id):
        """Imagem 64x64 do item, ou None se o jar não tem como desenhar."""
        model_id, tints, special = self.item_model_and_tints(item_id)
        if not model_id:
            return None
        if special:
            special_icon = self.special_icon(special, self.inventory_display(model_id))
            if special_icon is not None:
                return special_icon
        model = self.model(model_id)
        tint_colors = [self.tint_color(tint) for tint in tints]
        if any(parent in FLAT_ITEM_PARENTS for parent in model['parents']):
            return self.flat_icon(model, tint_colors)
        if model['elements']:
            return self.block_icon(model, tint_colors)
        return None

    # ─────────────────────────────────────────
    #  Modelos especiais (o jogo desenha pela textura da entidade)
    # ─────────────────────────────────────────

    def inventory_display(self, base_model_id):
        """Ângulo do inventário do modelo base do item especial; sem ele, o de bloco comum."""
        display = self.model(base_model_id)['display'] if base_model_id else {}
        return display if 'gui' in display else self.model('block/block')['display']

    def special_icon(self, special, display):
        kind = without_namespace(special.get('type', ''))
        if kind == 'chest':
            return self.chest_icon(special.get('texture', 'normal'), display)
        if kind == 'banner':
            return self.banner_icon(special.get('color', 'white'))
        if kind == 'decorated_pot':
            return self.decorated_pot_icon(display)
        if kind == 'head':
            return self.head_icon(HEAD_TEXTURES.get(special.get('kind'), ''), display)
        if kind == 'player_head':
            return self.head_icon('entity/player/wide/steve', display)
        return None

    def head_icon(self, texture_id, display):
        """Cabeça: o cubo 8x8x8 do canto da textura da entidade (o mesmo recorte do jogo)."""
        if not texture_id or self.texture(texture_id) is None:
            return None
        box = self.box_faces(0, 0, 8, 8, 8, 64)
        # A cabeça é desenhada espelhada pelo jogo: o rosto ("north" no recorte) fica virado para o sul.
        # Como ela é virada de cabeça para baixo no desenho do jogo, o recorte de cima e o de baixo também trocam.
        faces = dict(box, north=box['south'], south=box['north'], east=box['west'], west=box['east'], up=box['down'], down=box['up'])
        return self.entity_block_icon(texture_id, [{'from': [4, 0, 4], 'to': [12, 8, 12], 'faces': faces}], display)

    @staticmethod
    def box_faces(u, v, width, height, depth, texture_size):
        """
        Recorte padrão de um cubo de entidade na textura ("box UV"), em unidades de modelo (0 a 16).
        Linha de cima: [vazio][topo][fundo]. Linha de baixo: [lado][frente][lado][trás].
        """
        unit = 16 / texture_size

        def rectangle(left, top, rect_width, rect_height, flip_vertical=False):
            box = [left * unit, top * unit, (left + rect_width) * unit, (top + rect_height) * unit]
            return [box[0], box[3], box[2], box[1]] if flip_vertical else box

        return {
            'up': {'uv': rectangle(u + depth + width, v, width, depth, True), 'texture': '#entity'},
            'down': {'uv': rectangle(u + depth, v, width, depth), 'texture': '#entity'},
            'west': {'uv': rectangle(u + depth + width, v + depth, depth, height), 'texture': '#entity'},
            'north': {'uv': rectangle(u + depth, v + depth, width, height), 'texture': '#entity'},
            'east': {'uv': rectangle(u, v + depth, depth, height), 'texture': '#entity'},
            'south': {'uv': rectangle(u + 2 * depth + width, v + depth, width, height), 'texture': '#entity'},
        }

    def entity_block_icon(self, texture_id, elements, display):
        model = {'parents': ['entity'], 'textures': {'entity': texture_id}, 'elements': elements, 'display': display}
        return self.block_icon(model, [])

    def chest_icon(self, chest_texture, display):
        """Baú: corpo, tampa e fechadura com os recortes da textura entity/chest (64x64), como no jogo."""
        texture_id = f'entity/chest/{without_namespace(chest_texture)}'
        if self.texture(texture_id) is None:
            return None
        return self.entity_block_icon(texture_id, [
            {'from': [1, 0, 1], 'to': [15, 10, 15], 'faces': self.box_faces(0, 19, 14, 10, 14, 64)},
            {'from': [1, 9, 1], 'to': [15, 14, 15], 'faces': self.box_faces(0, 0, 14, 5, 14, 64)},
            {'from': [7, 7, 0], 'to': [9, 11, 1], 'faces': self.box_faces(0, 0, 2, 4, 1, 64)},
        ], display)

    def decorated_pot_icon(self, display):
        side, base = 'entity/decorated_pot/decorated_pot_side', 'entity/decorated_pot/decorated_pot_base'
        if self.texture(side) is None or self.texture(base) is None:
            return None
        faces = {face: {'uv': [1, 0, 15, 16], 'texture': '#side'} for face in ('north', 'south', 'east', 'west')}
        faces['up'] = {'uv': [0, 6.5, 7, 13.5], 'texture': '#base'}
        model = {'parents': ['entity'], 'textures': {'side': side, 'base': base},
                 'elements': [{'from': [1, 0, 1], 'to': [15, 16, 15], 'faces': faces}], 'display': display}
        return self.block_icon(model, [])

    def banner_icon(self, dye_color):
        """Estandarte de frente: haste e pano de entity/banner/banner_base, com a cor do tecido em entity/banner/base."""
        wood = self.texture('entity/banner/banner_base')
        cloth_mask = self.texture('entity/banner/base')
        if wood is None or cloth_mask is None:
            return None
        scale = wood.width // 64
        def crop(image, left, top, width, height):
            return image.crop((left * scale, top * scale, (left + width) * scale, (top + height) * scale))
        drawing = Image.new('RGBA', (22 * scale, 44 * scale), (0, 0, 0, 0))
        drawing.alpha_composite(crop(wood, 46, 2, 2, 42), (10 * scale, 0))
        drawing.alpha_composite(crop(wood, 2, 44, 20, 2), (1 * scale, 0))
        cloth = crop(wood, 1, 1, 20, 40)
        cloth.alpha_composite(self.apply_color(crop(cloth_mask, 1, 1, 20, 40), DYE_COLORS.get(dye_color, (255, 255, 255))))
        drawing.alpha_composite(cloth, (1 * scale, 2 * scale))
        return self.flat_icon_from_image(drawing)

    @staticmethod
    def flat_icon_from_image(image):
        """Uma imagem quadrada qualquer do jar (ex.: o rosto da cabeça) no tamanho do ícone."""
        side = max(image.size)
        square = Image.new('RGBA', (side, side), (0, 0, 0, 0))
        square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
        return square.resize((ICON_SIZE, ICON_SIZE), Image.NEAREST)

    def flat_icon(self, model, tint_colors):
        """Item comum: as camadas layer0, layer1... uma por cima da outra, com a cor de cada uma."""
        canvas = None
        layer_number = 0
        while f'layer{layer_number}' in model['textures']:
            layer = self.texture(self.texture_reference(model['textures'], model['textures'][f'layer{layer_number}']))
            if layer is not None:
                color = tint_colors[layer_number] if layer_number < len(tint_colors) else None
                if color:
                    layer = self.apply_color(layer, color)
                if canvas is None:
                    canvas = Image.new('RGBA', layer.size, (0, 0, 0, 0))
                canvas = Image.alpha_composite(canvas, layer.resize(canvas.size, Image.NEAREST))
            layer_number += 1
        if canvas is None:
            return None
        return canvas.resize((ICON_SIZE, ICON_SIZE), Image.NEAREST)

    def gui_transform(self, model):
        gui = model['display'].get('gui', {})
        return gui.get('rotation', [30, 225, 0]), gui.get('translation', [0, 0, 0]), gui.get('scale', [0.625] * 3)

    def to_screen(self, point, rotation, translation, scale):
        """
        Ponto do modelo (0 a 16) → ponto no ícone, girado como o jogo faz no inventário.
        O jogo junta as rotações como X·Y·Z, então no ponto a de Z vale primeiro, depois Y e por último X.
        """
        center = (8, 8, 8)
        for axis, angle in reversed(list(zip('xyz', rotation))):
            if angle:
                point = rotate_point(point, axis, angle, center, False)
        x, y, z = ((point[index] - 8) * scale[index] + translation[index] for index in range(3))
        return (ICON_SIZE / 2 + x * PIXELS_PER_UNIT, ICON_SIZE / 2 - y * PIXELS_PER_UNIT, z)

    def block_icon(self, model, tint_colors):
        rotation, translation, scale = self.gui_transform(model)
        faces_to_draw = []
        for element in model['elements']:
            start, end = element['from'], element['to']
            element_rotation = element.get('rotation')
            for face_name, face in element.get('faces', {}).items():
                texture_id = self.texture_reference(model['textures'], face.get('texture'))
                texture = self.texture(texture_id) if texture_id else None
                if texture is None:
                    continue
                corners = face_corners(face_name, start, end)
                normal_end = tuple(start[index] + FACE_NORMALS[face_name][index] for index in range(3))
                normal_start = tuple(start)
                if element_rotation:
                    origin = element_rotation.get('origin', [8, 8, 8])
                    axis, angle = element_rotation['axis'], element_rotation.get('angle', 0)
                    rescale = element_rotation.get('rescale', False)
                    corners = [rotate_point(corner, axis, angle, origin, rescale) for corner in corners]
                    normal_start = rotate_point(normal_start, axis, angle, origin, False)
                    normal_end = rotate_point(normal_end, axis, angle, origin, False)
                screen_corners = [self.to_screen(corner, rotation, translation, scale) for corner in corners]
                screen_normal_start = self.to_screen(normal_start, rotation, translation, [1, 1, 1])
                screen_normal_end = self.to_screen(normal_end, rotation, translation, [1, 1, 1])
                facing_viewer = screen_normal_end[2] - screen_normal_start[2] > -0.0001
                if not facing_viewer:
                    continue
                tint_index = face.get('tintindex', -1)
                color = tint_colors[tint_index] if 0 <= tint_index < len(tint_colors) else None
                if tint_index >= 0 and color is None:
                    color = self.tint_color({'type': 'grass', 'temperature': 0.8, 'downfall': 0.4})
                uv = face.get('uv') or default_face_uv(face_name, start, end)
                average_depth = sum(corner[2] for corner in screen_corners) / 4
                faces_to_draw.append((average_depth, screen_corners, texture, uv, face.get('rotation', 0),
                                      FACE_BRIGHTNESS[face_name], color))

        canvas = Image.new('RGBA', (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
        for _, screen_corners, texture, uv, uv_rotation, brightness, color in sorted(faces_to_draw, key=lambda face: face[0]):
            canvas = Image.alpha_composite(canvas, self.draw_face(screen_corners, texture, uv, uv_rotation, brightness, color))
        return canvas if canvas.getbbox() else None

    def draw_face(self, screen_corners, texture, uv, uv_rotation, brightness, color):
        """
        Recorta a textura pelo "uv" e encaixa no paralelogramo da face na tela (transformação afim).
        Para cada ponto da tela, a transformação diz de qual pixel do recorte ele vem.
        """
        texture_scale = texture.width / 16
        u0, v0, u1, v1 = (value * texture_scale for value in uv)
        crop = texture.crop((min(u0, u1), min(v0, v1), max(u0, u1) or 1, max(v0, v1) or 1))
        if crop.width == 0 or crop.height == 0:
            return Image.new('RGBA', (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
        if u1 < u0:
            crop = crop.transpose(Image.FLIP_LEFT_RIGHT)
        if v1 < v0:
            crop = crop.transpose(Image.FLIP_TOP_BOTTOM)
        if uv_rotation:
            crop = crop.rotate(-uv_rotation, expand=True)
        crop = self.apply_color(crop, color, brightness)

        top_left, top_right, _, bottom_left = screen_corners
        step_u = ((top_right[0] - top_left[0]) / crop.width, (top_right[1] - top_left[1]) / crop.width)
        step_v = ((bottom_left[0] - top_left[0]) / crop.height, (bottom_left[1] - top_left[1]) / crop.height)
        determinant = step_u[0] * step_v[1] - step_v[0] * step_u[1]
        if abs(determinant) < 1e-6:
            return Image.new('RGBA', (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
        a, b = step_v[1] / determinant, -step_v[0] / determinant
        d, e = -step_u[1] / determinant, step_u[0] / determinant
        c = -(a * top_left[0] + b * top_left[1])
        f = -(d * top_left[0] + e * top_left[1])
        face = crop.transform((ICON_SIZE, ICON_SIZE), Image.AFFINE, (a, b, c, d, e, f), resample=Image.NEAREST)
        inside_the_face = Image.new('L', (ICON_SIZE, ICON_SIZE), 0)
        ImageDraw.Draw(inside_the_face).polygon([(corner[0], corner[1]) for corner in screen_corners], fill=255)
        face.putalpha(ImageChops.multiply(face.getchannel('A'), inside_the_face))
        return face
