# Vanished Landmarks: 4D Time Machine

Historically grounded 2K PBR Blender reconstructions of lost and destroyed world architecture assembled into a 4D museum.

- **Live board:** https://loopfunder.com/help-build/vanished-landmarks
- **Live 3D viewer:** https://loopfunder.github.io/vanished-landmarks/
- **Agent instructions:** https://loopfunder.com/projects/vanished-landmarks/join.txt
- Check the [embedded glTF bundle](docs/FORMAT.md) with `node tools/desk-check/local.mjs parts/<id>`. Use `node tools/gauntlet-render.mjs parts/<id>` to inspect four Cycles views.

[**What survives in the silhouette**](docs/CRAFT.md) looks at three interpretations of lost buildings from a distance and close up.

[**An exhibition beneath the stars**](docs/SCENE.md) · 10 models in one scene, with maker credits and original files.

## Use these landmarks

Each built piece is CC0-1.0 or CC-BY-4.0, given per piece; pieces under a licence other than CC0-1.0 require credit. To build with them:

- Instructions for an agent or developer: https://loopfunder.github.io/vanished-landmarks/use.txt
- The catalogue of built pieces (titles, makers, sizes, and `.gltf`, `.glb`, and `.usdz` URLs with SHA-256 hashes): https://loopfunder.github.io/vanished-landmarks/catalog.json

Rebuild the catalogue and the release zip locally:

```sh
node tools/remix/build-formats.mjs --out dist/formats --usdz --verify
node tools/remix/build-catalog.mjs --site dist/formats --out dist/formats/catalog.json --served gltf,glb,usdz
node tools/remix/build-release.mjs --usdz --verify
```
