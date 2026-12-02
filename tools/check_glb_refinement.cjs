/** Check actual MSFT_lod geometry selection with Babylon.js and a local NullEngine. */
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { createRequire } = require("node:module");
const { resolve } = require("node:path");

async function main() {
  const [packageDirectory, file] = process.argv.slice(2);
  if (!packageDirectory || !file) {
    throw new Error("Usage: node tools/check_glb_refinement.cjs NPM_DIRECTORY VERIFIED.glb");
  }
  const dependency = createRequire(resolve(packageDirectory, "package.json"));
  const babylon = dependency("babylonjs");
  dependency("babylonjs-loaders");
  const bytes = readFileSync(file);
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  assert.equal(sha256, "b6068bed408e739f598265b3832efea44bc10ebff67d1315438f941e20656503",
    "This offline trial expects the synthetic self-contained relief GLB.");
  const validation = await dependency("gltf-validator").validateBytes(new Uint8Array(bytes));
  assert.equal(validation.issues.numErrors, 0);
  assert.equal(validation.issues.numWarnings, 0);
  const selections = [];
  for (const [limit, level, vertices, triangles] of [[1, "coarse", 4, 2], [2, "fine", 9, 8]]) {
    const engine = new babylon.NullEngine();
    const scene = new babylon.Scene(engine);
    const events = [];
    let complete;
    const observer = babylon.SceneLoader.OnPluginActivatedObservable.add(loader => {
      if (loader.name === "gltf") {
        complete = loader.whenCompleteAsync();
        loader.onExtensionLoadedObservable.add(extension => {
          if (extension.name === "MSFT_lod") {
            extension.maxLODsToLoad = limit;
            extension.onNodeLODsLoadedObservable.add(index => events.push(index));
          }
        });
      }
    });
    try {
      const data = "data:application/octet-stream;base64," + bytes.toString("base64");
      await babylon.SceneLoader.ImportMeshAsync("", "", data, scene, null, ".glb");
      assert.ok(complete);
      await complete;
      const meshes = scene.meshes.filter(mesh => mesh.getTotalIndices() > 0);
      assert.equal(meshes.length, 1);
      const mesh = meshes[0];
      assert.deepEqual(events, limit === 1 ? [0] : [0, 1]);
      assert.equal(mesh.name, level);
      assert.equal(mesh.getTotalVertices(), vertices);
      assert.equal(mesh.getTotalIndices() / 3, triangles);
      selections.push({limit, level, vertices, triangles, loadedStages: events});
    } finally {
      babylon.SceneLoader.OnPluginActivatedObservable.remove(observer);
      scene.dispose();
      engine.dispose();
    }
  }
  console.log(JSON.stringify({
    bytes: bytes.length, sha256,
    gltfValidator: {errors: validation.issues.numErrors, warnings: validation.issues.numWarnings,
                    infoCodes: validation.issues.messages.map(issue => issue.code)},
    babylonVersion: babylon.Engine.Version, selections
  }));
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
