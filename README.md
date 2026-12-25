# VRoid Avatar for Subnautica 2, version 1.1.1

`VRoidAvatarSubnautica-1.1.1.zip` is the original 1.0.0 mod with only `VRoidAvatar.dll` changed.
Install it over the old version the same way as before.

**Not yet tested in the game.** The mod came without source, so the changes are patches to the DLL. They pass a test
under Wine that runs the DLL's own avatar loader, menu, settings and material code with a stand-in for the game engine.

## What changed

- **Water crash.** The likely cause was textures being cleared from memory while the mod still held on to them. Textures
  are now listed in the game instance's `ReferencedObjects`, which the engine's garbage collector follows, and removed
  when the mod releases them. Each material also uses a single texture, wet or dry.
- **Water height call is checked.** `GetWaterLine` is only called if its parameter size is exactly what the mod
  expects. Otherwise the mod uses its own fallback height.
- **All 14 fabrics react to water, and move, the same way.** They differ only in how they look when dry. Skin, hair and
  solid materials (leather, rubber, plastic, metal) are as before.

## If it still crashes

Look at `VRoidAvatar.log` in the mod folder (its first line should say version 1.1.1) and the newest crash folder.

## Rebuild and test

Needs `python3-pefile`, `x86_64-w64-mingw32-gcc` and, for the test, `wine` with a display (or `xvfb-run`).

```bash
python3 patch/build_patch.py original.dll patched.dll
python3 patch/make_zip.py original.zip patched.dll out.zip
x86_64-w64-mingw32-gcc -shared -o UE4SS.dll test/ue4ss_mock.c test/ue4ss_mock.def
x86_64-w64-mingw32-gcc -o test.exe test/test.c -lgdi32
mkdir -p Avatars && python3 test/make_vrm.py Avatars/test.vrm
wine test.exe patched.dll
```
