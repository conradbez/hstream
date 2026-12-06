// Bundles src/hs-outline.ts into ../src/hstream_outline/hs-outline.js.
// Lit and marked are not bundled: they load from these pinned CDN URLs (as
// Pico and htmx do), so the page only carries this package's own code.
// `node build.mjs --watch` rebuilds on save.
import * as esbuild from 'esbuild';
import { readFileSync } from 'node:fs';

const version = (pkg) =>
  JSON.parse(readFileSync(new URL(`./node_modules/${pkg}/package.json`, import.meta.url))).version;

const CDN = {
  // jsdelivr's +esm modules pin exact dependency versions, so 'lit' and its
  // directives share one lit-html instance.
  lit: (sub) => `https://cdn.jsdelivr.net/npm/lit@${version('lit')}${sub}/+esm`,
  marked: `https://cdn.jsdelivr.net/npm/marked@${version('marked')}/lib/marked.esm.js`,
};

const cdn = {
  name: 'cdn',
  setup(build) {
    build.onResolve({ filter: /^lit(\/directives\/.*)?$/ }, (args) => ({
      path: CDN.lit(args.path.slice('lit'.length)),
      external: true,
    }));
    build.onResolve({ filter: /^marked$/ }, () => ({ path: CDN.marked, external: true }));
  },
};

const options = {
  entryPoints: ['src/hs-outline.ts'],
  outfile: '../src/hstream_outline/hs-outline.js',
  bundle: true,
  format: 'esm',
  target: 'es2020',
  minify: true,
  legalComments: 'none',
  plugins: [cdn],
  banner: { js: '// Built from hstream-outline/frontend (npm run build). Do not edit.' },
};

if (process.argv.includes('--watch')) {
  await (await esbuild.context(options)).watch();
  console.log('watching…');
} else {
  await esbuild.build(options);
  console.log(`built ${options.outfile}`);
}
