import { build } from 'esbuild';
import { readFile, writeFile } from 'node:fs/promises';
await build({entryPoints:['assets/js/piano-processor.mjs'], bundle:true, format:'esm', platform:'browser', target:'es2022', minify:true, legalComments:'eof', outfile:'assets/vendor/piano-worklet.js'});
const notices=['Bundled locally with tools/build-piano.mjs. SoundFont audio is NOT included.'];
for(const name of ['spessasynth_core','stb-vorbis','fflate']){
  const pkg=JSON.parse(await readFile(`node_modules/${name}/package.json`,'utf8'));
  notices.push(`\n${name} ${pkg.version}\n${await readFile(`node_modules/${name}/LICENSE`,'utf8')}`);
}
await writeFile('assets/vendor/piano-worklet.LICENSE.txt',notices.join('\n'));
