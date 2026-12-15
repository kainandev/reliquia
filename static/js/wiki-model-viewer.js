/*
 * Visualizador 3D dos mobs da Wiki.
 *
 * Lê o modelo gerado por tools/build_wiki.py (static/wiki/models/<mob>.json): uma lista de ossos,
 * cada um com cubos medidos em pixels do jogo (16 pixels = 1 bloco), no formato do Minecraft Bedrock.
 * Cada cubo vira uma caixa do three.js com a textura recortada no mesmo layout de UV do jogo.
 *
 * Uso no HTML: <div class="mc-model-viewer" data-model="/static/wiki/models/bee.json"></div>
 * O modelo só é carregado quando o quadro aparece na tela.
 */
import * as THREE from '/static/vendor/three/three.module.min.js';

const DEGREES_TO_RADIANS = Math.PI / 180;
const AUTO_ROTATION_SPEED = 0.006;

function faceRectangles(cube, isMirrored) {
  /* Recorte da textura (x, y, largura, altura em pixels) de cada face, na ordem das faces da BoxGeometry:
     +x (leste), -x (oeste), +y (cima), -y (baixo), +z (sul), -z (norte). */
  const [width, height, depth] = cube.size;
  if (Array.isArray(cube.uv)) {
    const [u, v] = cube.uv;
    const east = [u, v + depth, depth, height];
    const west = [u + depth + width, v + depth, depth, height];
    const faces = {
      east: isMirrored ? west : east,
      west: isMirrored ? east : west,
      up: [u + depth, v, width, depth],
      down: [u + depth + width, v, width, depth],
      south: [u + 2 * depth + width, v + depth, width, height],
      north: [u + depth, v + depth, width, height],
    };
    return [faces.east, faces.west, faces.up, faces.down, faces.south, faces.north];
  }
  const perFace = cube.uv || {};
  return ['east', 'west', 'up', 'down', 'south', 'north'].map((name) => {
    const face = perFace[name];
    if (!face) return null;
    return [face.uv[0], face.uv[1], face.uv_size ? face.uv_size[0] : 0, face.uv_size ? face.uv_size[1] : 0];
  });
}

function applyTextureCoordinates(geometry, cube, isMirrored, textureWidth, textureHeight) {
  const uvAttribute = geometry.getAttribute('uv');
  faceRectangles(cube, isMirrored).forEach((rectangle, faceIndex) => {
    if (!rectangle) return;
    let [x, y, width, height] = rectangle;
    let left = x / textureWidth;
    let right = (x + width) / textureWidth;
    let top = 1 - y / textureHeight;
    let bottom = 1 - (y + height) / textureHeight;
    if (isMirrored) [left, right] = [right, left];
    if (faceIndex === 3) [top, bottom] = [bottom, top]; // a face de baixo é desenhada de cabeça para baixo no jogo
    const firstVertex = faceIndex * 4;
    uvAttribute.setXY(firstVertex, left, top);
    uvAttribute.setXY(firstVertex + 1, right, top);
    uvAttribute.setXY(firstVertex + 2, left, bottom);
    uvAttribute.setXY(firstVertex + 3, right, bottom);
  });
  uvAttribute.needsUpdate = true;
}

function rotationFromBedrock(rotation) {
  /* O Bedrock usa o eixo X invertido em relação ao three.js, por isso X e Y mudam de sinal. */
  const [x, y, z] = rotation || [0, 0, 0];
  return new THREE.Euler(-x * DEGREES_TO_RADIANS, -y * DEGREES_TO_RADIANS, z * DEGREES_TO_RADIANS, 'ZYX');
}

function bedrockPoint(point) {
  return new THREE.Vector3(-point[0], point[1], point[2]);
}

function buildCube(cube, bone, model, material) {
  const inflate = cube.inflate || 0;
  const [width, height, depth] = cube.size;
  const geometry = new THREE.BoxGeometry(
    Math.max(width + inflate * 2, 0.001), Math.max(height + inflate * 2, 0.001), Math.max(depth + inflate * 2, 0.001));
  const isMirrored = cube.mirror !== undefined ? cube.mirror : bone.mirror;
  applyTextureCoordinates(geometry, cube, isMirrored, model.texture_width, model.texture_height);

  const mesh = new THREE.Mesh(geometry, material);
  const center = bedrockPoint([cube.origin[0] + width / 2, cube.origin[1] + height / 2, cube.origin[2] + depth / 2]);
  if (!cube.rotation) {
    mesh.position.copy(center);
    return mesh;
  }
  /* Cubo girado sem "pivot" gira em volta do próprio centro (regra do formato do Bedrock). */
  const cubeCenter = [cube.origin[0] + width / 2, cube.origin[1] + height / 2, cube.origin[2] + depth / 2];
  const cubePivot = new THREE.Group();
  cubePivot.position.copy(bedrockPoint(cube.pivot || cubeCenter));
  cubePivot.rotation.copy(rotationFromBedrock(cube.rotation));
  mesh.position.copy(center.sub(cubePivot.position));
  cubePivot.add(mesh);
  return cubePivot;
}

function buildModel(model, texture) {
  const material = new THREE.MeshLambertMaterial({ map: texture, transparent: true, alphaTest: 0.1, side: THREE.DoubleSide });
  const root = new THREE.Group();
  const groupsByBoneName = {};

  model.bones.forEach((bone) => {
    const group = new THREE.Group();
    group.userData.pivot = bedrockPoint(bone.pivot || [0, 0, 0]);
    group.rotation.copy(rotationFromBedrock(bone.rotation));
    groupsByBoneName[bone.name] = group;
    /* "Nunca desenhar" esconde só os cubos do próprio osso; os ossos filhos (ex.: tronco do zumbi, filho da cintura) aparecem. */
    const cubesToDraw = bone.hidden ? [] : (bone.cubes || []);
    cubesToDraw.forEach((cube) => {
      const cubeObject = buildCube(cube, bone, model, material);
      cubeObject.position.sub(group.userData.pivot);
      group.add(cubeObject);
    });
  });

  model.bones.forEach((bone) => {
    const group = groupsByBoneName[bone.name];
    const parent = groupsByBoneName[bone.parent];
    if (parent) {
      group.position.copy(group.userData.pivot).sub(parent.userData.pivot);
      parent.add(group);
    } else {
      group.position.copy(group.userData.pivot);
      root.add(group);
    }
  });
  return root;
}

class ModelViewer {
  constructor(container) {
    this.container = container;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(35, 1, 0.1, 2000);
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.appendChild(this.renderer.domElement);

    this.scene.add(new THREE.AmbientLight(0xffffff, 2.2));
    const sunlight = new THREE.DirectionalLight(0xffffff, 1.6);
    sunlight.position.set(-40, 80, 60);
    this.scene.add(sunlight);

    this.turntable = new THREE.Group();
    this.scene.add(this.turntable);
    this.isDragging = false;
    this.lastPointerX = 0;
    this.lastPointerY = 0;
    this.listenToDrag();
    new ResizeObserver(() => this.resize()).observe(container);
    this.resize();
    this.renderer.setAnimationLoop(() => this.renderFrame());
  }

  async load(modelUrl) {
    const model = await (await fetch(modelUrl)).json();
    const texture = await new THREE.TextureLoader().loadAsync(model.texture);
    texture.magFilter = THREE.NearestFilter;
    texture.minFilter = THREE.NearestFilter;
    texture.colorSpace = THREE.SRGBColorSpace;

    this.turntable.clear();
    this.turntable.rotation.set(0.15, -0.6, 0);
    const mob = buildModel(model, texture);
    const bounds = new THREE.Box3().setFromObject(mob);
    const center = bounds.getCenter(new THREE.Vector3());
    mob.position.sub(center);
    this.turntable.add(mob);

    const size = bounds.getSize(new THREE.Vector3()).length();
    this.camera.position.set(0, size * 0.15, size * 1.45);
    this.camera.lookAt(0, 0, 0);
  }

  listenToDrag() {
    const canvas = this.renderer.domElement;
    canvas.addEventListener('pointerdown', (event) => {
      this.isDragging = true;
      this.lastPointerX = event.clientX;
      this.lastPointerY = event.clientY;
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener('pointermove', (event) => {
      if (!this.isDragging) return;
      this.turntable.rotation.y += (event.clientX - this.lastPointerX) * 0.01;
      this.turntable.rotation.x = Math.max(-1.2, Math.min(1.2, this.turntable.rotation.x + (event.clientY - this.lastPointerY) * 0.01));
      this.lastPointerX = event.clientX;
      this.lastPointerY = event.clientY;
    });
    canvas.addEventListener('pointerup', () => { this.isDragging = false; });
  }

  resize() {
    const width = this.container.clientWidth || 1;
    const height = this.container.clientHeight || 1;
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
  }

  renderFrame() {
    if (!this.isDragging) this.turntable.rotation.y += AUTO_ROTATION_SPEED;
    this.renderer.render(this.scene, this.camera);
  }
}

function startViewerWhenVisible(container) {
  const observer = new IntersectionObserver((entries) => {
    if (!entries[0].isIntersecting) return;
    observer.disconnect();
    const viewer = new ModelViewer(container);
    container.modelViewer = viewer;
    viewer.load(container.dataset.model);
  });
  observer.observe(container);
}

document.querySelectorAll('.mc-model-viewer[data-model]').forEach(startViewerWhenVisible);

/* Lista de mobs: clicar num mob troca o modelo do visualizador da página (um só, para não abrir dezenas de WebGL). */
document.addEventListener('click', (event) => {
  const button = event.target.closest('[data-show-model]');
  if (!button) return;
  const target = document.querySelector(button.dataset.viewer);
  if (!target) return;
  if (!target.modelViewer) target.modelViewer = new ModelViewer(target);
  target.modelViewer.load(button.dataset.showModel);
  document.querySelectorAll('[data-show-model].active').forEach((active) => active.classList.remove('active'));
  button.classList.add('active');
  const title = document.querySelector(button.dataset.titleTarget || '#mob-viewer-title');
  if (title) title.textContent = button.dataset.mobName || '';
});
