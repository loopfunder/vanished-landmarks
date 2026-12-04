// glTF 2.0 loader for Vanished Landmarks using Three.js GLTFLoader for full PBR textures,
// normal maps, metallic-roughness maps, and clearcoat extensions.
import * as THREE from '../vendor/three.mjs';

const loader = new THREE.GLTFLoader();

function enhanceLoadedScene(root) {
  root.traverse((obj) => {
    if (!obj.isMesh) return;
    obj.castShadow = true;
    obj.receiveShadow = true;
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const mat of mats) {
      if (!mat) continue;
      if (typeof mat.envMapIntensity === 'number') {
        const isReflective = (mat.clearcoat && mat.clearcoat > 0.2) || (mat.metalness && mat.metalness > 0.35);
        mat.envMapIntensity = isReflective ? 1.25 : 0.9;
      }
      mat.needsUpdate = true;
    }
  });
  return root;
}

export async function loadPartModel(url) {
  const gltf = await loader.loadAsync(url);
  return enhanceLoadedScene(gltf.scene);
}

export async function parseEmbeddedGltf(jsonText) {
  const text = typeof jsonText === 'string' ? jsonText : JSON.stringify(jsonText);
  const gltf = await loader.parseAsync(text, '');
  return enhanceLoadedScene(gltf.scene);
}

export async function parseGlb(arrayBuffer) {
  const gltf = await loader.parseAsync(arrayBuffer, '');
  return enhanceLoadedScene(gltf.scene);
}
