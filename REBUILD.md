# Rebuild Vanished Landmarks: 4D Time Machine in Blender

Extract the whole ZIP and work from its top folder. Use Blender 5.3.0 for the examples. Review Python source before running it. The commands use local files and write previews to separate paths. Choose an unused output name if you have run a command before.

Use the shared runner for the scene builders, including p009, p011 and p021. The temple in p006 uses its own exporter.

## Build p009

```sh
blender -b --factory-startup --disable-autoexec --offline-mode --threads 2 \
  --python-exit-code 1 -P tools/build_part.py -- parts/p009 --out p009-preview.gltf
```

## Export the temple

```sh
blender -b --factory-startup --disable-autoexec --offline-mode --threads 2 \
  --python-exit-code 1 -P parts/p006/build.py -- --out p006-preview.gltf
```

The local scene runner adapts the [Loopfunder towers-blender exporter](https://github.com/loopfunder/towers-blender/blob/main/tools/build_part.py) under Apache 2.0. It uses this project’s example slot and requires no second checkout.

The [source inventory](tools/blender-sources.json) lists the shared inputs. Keep the original metadata and the maker credits in CREDITS.txt and catalog.json. Preserve the licence and identify your changes when sharing a modified model.
