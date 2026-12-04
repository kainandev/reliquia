"""
Modelos 3D dos mobs, tirados do repositório oficial da Mojang (github.com/Mojang/bedrock-samples).

Para cada mob: lê a definição da entidade (qual geometria e qual textura ela usa), acha a geometria,
resolve a herança entre geometrias e grava em static/wiki/models/<mob>.json um formato simples
que o static/js/wiki-model-viewer.js desenha com three.js. A textura vai junto em <mob>.png.

Os arquivos baixados ficam em tools/cache/ para não baixar de novo a cada execução.
"""
import io
import json
import os
import re
import urllib.request

from PIL import Image

REPOSITORY_RAW_URL = 'https://raw.githubusercontent.com/Mojang/bedrock-samples/main/'
REPOSITORY_TREE_URL = 'https://api.github.com/repos/Mojang/bedrock-samples/git/trees/main?recursive=1'

# Mobs que não existem no Bedrock: usam a geometria de um parecido e a textura do Java.
JAVA_ONLY_MOBS = {
    'illusioner': ('evocation_illager', 'assets/minecraft/textures/entity/illager/illusioner.png'),
}
# Mobs com nome diferente no Java e no Bedrock (Java: Bedrock).
BEDROCK_NAMES = {
    'evoker': 'evocation_illager',
    'zombified_piglin': 'zombie_pigman',
    'snowman': 'snow_golem',
    'tropical_fish': 'tropicalfish',
    'mooshroom': 'mooshroom',
}


class EntityModels:

    def __init__(self, cache_folder, output_folder, public_url, assets):
        self.cache_folder = cache_folder
        self.output_folder = output_folder
        self.public_url = public_url
        self.assets = assets
        os.makedirs(cache_folder, exist_ok=True)
        os.makedirs(output_folder, exist_ok=True)
        self.repository_files = self.list_repository_files()
        self.geometry_files = [path for path in self.repository_files
                               if path.startswith('resource_pack/models/entity/') and path.endswith('.json')]
        self.generated = {}
        self.entity_files_by_id = None
        self.geometries_by_id = None
        self.animations_by_id = None

    # ─────────────────────────────────────────
    #  Download com cache
    # ─────────────────────────────────────────

    def download(self, url, cache_name):
        cache_file = os.path.join(self.cache_folder, cache_name.replace('/', '__'))
        if not os.path.exists(cache_file):
            request = urllib.request.Request(url, headers={'User-Agent': 'reliquia-wiki-builder'})
            with urllib.request.urlopen(request, timeout=60) as response:
                content = response.read()
            with open(cache_file, 'wb') as cached:
                cached.write(content)
        with open(cache_file, 'rb') as cached:
            return cached.read()

    def repository_file(self, path):
        return self.download(REPOSITORY_RAW_URL + path, path)

    def list_repository_files(self):
        tree = json.loads(self.download(REPOSITORY_TREE_URL, 'repository_tree.json'))
        return {entry['path'] for entry in tree['tree']}

    @staticmethod
    def parse_json_with_comments(raw_bytes):
        text = raw_bytes.decode('utf-8-sig')
        text = re.sub(r'^\s*//.*$', '', text, flags=re.MULTILINE)
        return json.loads(text)

    # ─────────────────────────────────────────
    #  Modelo de um mob
    # ─────────────────────────────────────────

    def model_url(self, entity_id):
        """Endereço do modelo do mob (gera na primeira vez); None se o mob não tem modelo no repositório."""
        if entity_id in self.generated:
            return self.generated[entity_id]
        try:
            url = self.build_model(entity_id)
        except Exception as error:
            print(f'  Sem modelo 3D para {entity_id}: {error}')
            url = None
        self.generated[entity_id] = url
        return url

    def build_model(self, entity_id):
        bedrock_entity_id, java_texture = JAVA_ONLY_MOBS.get(entity_id, (BEDROCK_NAMES.get(entity_id, entity_id), None))
        geometry_id, texture_path, pose_animation_ids = self.entity_definition(bedrock_entity_id)
        geometry = self.find_geometry(geometry_id)
        self.apply_pose_animations(geometry['bones'], pose_animation_ids)

        texture_file = os.path.join(self.output_folder, f'{entity_id}.png')
        if java_texture:
            self.assets.copy_texture(java_texture, texture_file)
        else:
            self.texture_image(texture_path).save(texture_file)

        model = {
            'texture': f'{self.public_url}/{entity_id}.png',
            'texture_width': geometry['texture_width'],
            'texture_height': geometry['texture_height'],
            'bones': geometry['bones'],
        }
        with open(os.path.join(self.output_folder, f'{entity_id}.json'), 'w') as model_file:
            json.dump(model, model_file, separators=(',', ':'))
        return f'{self.public_url}/{entity_id}.json'

    def entity_definition(self, entity_id):
        """Definição da entidade "minecraft:<mob>": geometria e textura padrão."""
        if self.entity_files_by_id is None:
            self.entity_files_by_id = self.index_entity_files()
        if entity_id not in self.entity_files_by_id:
            raise ValueError('definição da entidade não encontrada')
        description = self.entity_files_by_id[entity_id]
        geometries, textures = description['geometry'], description['textures']
        geometry_id = geometries.get('default') or next(iter(geometries.values()))
        texture_path = textures.get('default') or next(iter(textures.values()))
        pose_animation_ids = [animation_id for short_name, animation_id in description.get('animations', {}).items()
                              if isinstance(animation_id, str) and is_pose_animation(short_name)]
        return geometry_id, texture_path, pose_animation_ids

    def index_entity_files(self):
        """Lê todas as definições de entidade do repositório e indexa pelo id (sem o "minecraft:")."""
        index = {}
        for path in sorted(self.repository_files):
            if not (path.startswith('resource_pack/entity/') and path.endswith('.json')):
                continue
            try:
                description = self.parse_json_with_comments(self.repository_file(path))['minecraft:client_entity']['description']
            except (KeyError, ValueError):
                continue
            if 'geometry' not in description or 'textures' not in description:
                continue
            entity_id = description['identifier'].replace('minecraft:', '')
            index.setdefault(entity_id, description)
        return index

    def texture_image(self, texture_path):
        for extension in ('.png', '.tga'):
            path = f'resource_pack/{texture_path}{extension}'
            if path in self.repository_files:
                return Image.open(io.BytesIO(self.repository_file(path))).convert('RGBA')
        raise ValueError(f'textura {texture_path} não encontrada')

    # ─────────────────────────────────────────
    #  Pose parada (ex.: pernas abertas da aranha)
    # ─────────────────────────────────────────

    def index_animations(self):
        animations = {}
        for path in sorted(self.repository_files):
            if not (path.startswith('resource_pack/animations/') and path.endswith('.json')):
                continue
            try:
                animations.update(self.parse_json_with_comments(self.repository_file(path)).get('animations', {}))
            except ValueError:
                continue
        return animations

    def apply_pose_animations(self, bones, pose_animation_ids):
        """
        No jogo a pose parada vem de animações como "default_leg_pose". Aqui só os valores fixos são usados:
        "45.0 - this" quer dizer "a rotação passa a ser 45" e um número sozinho soma à rotação do osso.
        Expressões que dependem do jogo rodando (query.*, math.*) são ignoradas.
        """
        if not pose_animation_ids:
            return
        if self.animations_by_id is None:
            self.animations_by_id = self.index_animations()
        bones_by_name = {bone['name']: bone for bone in bones}
        for animation_id in pose_animation_ids:
            for bone_name, channels in self.animations_by_id.get(animation_id, {}).get('bones', {}).items():
                rotation = channels.get('rotation') if isinstance(channels, dict) else None
                if bone_name not in bones_by_name or not isinstance(rotation, list) or len(rotation) != 3:
                    continue
                bone = bones_by_name[bone_name]
                new_rotation = list(bone['rotation'])
                for axis, value in enumerate(rotation):
                    replaces_current, number = fixed_rotation_value(value)
                    if number is None:
                        continue
                    new_rotation[axis] = number if replaces_current else new_rotation[axis] + number
                bone['rotation'] = new_rotation

    # ─────────────────────────────────────────
    #  Geometria
    # ─────────────────────────────────────────

    def find_geometry(self, geometry_id):
        if self.geometries_by_id is None:
            self.geometries_by_id = {}
            for path in self.geometry_files:
                try:
                    self.geometries_by_id.update(self.geometries_in_file(path))
                except ValueError:
                    continue
        if geometry_id not in self.geometries_by_id:
            raise ValueError(f'geometria {geometry_id} não encontrada')
        return self.resolve_inheritance(geometry_id, self.geometries_by_id)

    def geometries_in_file(self, path):
        """Lê os dois formatos de arquivo de geometria e devolve {id: {pai, largura, altura, ossos}}."""
        content = self.parse_json_with_comments(self.repository_file(path))
        found = {}
        for geometry in content.get('minecraft:geometry', []):
            description = geometry['description']
            found[description['identifier']] = {
                'parent': None,
                'texture_width': description.get('texture_width', 64),
                'texture_height': description.get('texture_height', 64),
                'bones': geometry.get('bones', []),
            }
        for key, geometry in content.items():
            if not key.startswith('geometry.') or not isinstance(geometry, dict):
                continue
            identifier, _, parent = key.partition(':')
            found[identifier] = {
                'parent': parent or None,
                'texture_width': geometry.get('texturewidth'),
                'texture_height': geometry.get('textureheight'),
                'bones': geometry.get('bones', []),
            }
        return found

    def resolve_inheritance(self, geometry_id, all_geometries):
        """Geometria filha herda os ossos da mãe; osso com o mesmo nome é substituído pelo da filha."""
        geometry = all_geometries[geometry_id]
        if not geometry['parent']:
            bones = geometry['bones']
            return {'texture_width': geometry['texture_width'] or 64, 'texture_height': geometry['texture_height'] or 64,
                    'bones': [self.simplify_bone(bone) for bone in bones]}
        parent = self.resolve_inheritance(geometry['parent'], all_geometries)
        bones_by_name = {bone['name']: bone for bone in parent['bones']}
        for bone in geometry['bones']:
            bones_by_name[bone['name']] = self.simplify_bone(bone)
        return {'texture_width': geometry['texture_width'] or parent['texture_width'],
                'texture_height': geometry['texture_height'] or parent['texture_height'],
                'bones': list(bones_by_name.values())}

    @staticmethod
    def simplify_bone(bone):
        """Só o que o visualizador usa (ossos invisíveis e de efeito ficam de fora)."""
        kept_cube_keys = ('origin', 'size', 'uv', 'inflate', 'mirror', 'rotation', 'pivot')
        return {
            'name': bone.get('name'),
            'parent': bone.get('parent'),
            'pivot': bone.get('pivot', [0, 0, 0]),
            'rotation': bone.get('rotation') or bone.get('bind_pose_rotation') or [0, 0, 0],
            'mirror': bone.get('mirror', False),
            'hidden': bool(bone.get('neverRender')),
            'cubes': [{key: cube[key] for key in kept_cube_keys if key in cube} for cube in bone.get('cubes', [])],
        }


def is_pose_animation(short_name):
    name = short_name.lower()
    return any(word in name for word in ('default', 'pose', 'setup')) and not any(
        word in name for word in ('look', 'walk', 'move', 'attack'))


def fixed_rotation_value(value):
    """Devolve (substitui_a_rotação_atual, número) ou (False, None) se o valor não for fixo."""
    if isinstance(value, (int, float)):
        return False, float(value)
    if not isinstance(value, str):
        return False, None
    text = value.replace(' ', '')
    replaces_current = text.endswith('-this')
    if replaces_current:
        text = text[:-len('-this')]
    try:
        return replaces_current, float(text)
    except ValueError:
        return False, None
