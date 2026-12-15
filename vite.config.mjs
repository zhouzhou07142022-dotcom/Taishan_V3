import { defineConfig } from 'vite';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(
  new URL('.', import.meta.url)
);

const runtime = path.join(
  root,
  'local_resources/d10/runtime'
);

const allowed = new Set([
  'manifest.json',
  'inscriptions.json',
  'sites.json',
  'extant_candidates.json',
  'culture.json',
  'sites.geojson'
]);

function localRuntimePreview() {

  return {

    name: 'taishan-local-runtime-preview',

    configureServer(server) {

      server.middlewares.use(async (req, res, next) => {

        const url = (req.url || '').split('?')[0];

        if (!url.startsWith('/__d10_runtime/')) {
          return next();
        }

        res.setHeader('Cache-Control', 'no-store');

        res.setHeader(
          'X-Content-Type-Options',
          'nosniff'
        );

        if (!['GET', 'HEAD'].includes(req.method)) {

          res.statusCode = 405;
          res.end('Method not allowed');
          return;

        }

        const name = url.slice(
          '/__d10_runtime/'.length
        );

        if (!allowed.has(name)) {

          res.statusCode = 404;
          res.end('Resource not available');
          return;

        }

        try {

          const bytes = await fs.readFile(
            path.join(runtime, name)
          );

          res.statusCode = 200;

          res.setHeader(
            'Content-Type',
            'application/json; charset=utf-8'
          );

          res.setHeader(
            'Content-Length',
            bytes.length
          );

          res.end(
            req.method === 'HEAD'
              ? undefined
              : bytes
          );

        } catch (error) {

          res.statusCode =
            error.code === 'ENOENT' ? 404 : 500;

          res.end('Runtime resource unavailable');

        }

      });

    }

  };

}

export default defineConfig({

  plugins: [localRuntimePreview()],

  server: {

    host: '127.0.0.1',

    port: 5173,

    fs: {

      strict: true,

      deny: [
        '.env',
        '.env.*',
        '*.{crt,pem,key}',
        '**/.git/**',
        '**/local_resources/d10/**'
      ]

    }

  }

});
