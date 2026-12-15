import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  createDatasetLoader,
  DatasetLoadError
} from '../src/data/datasetLoader.js';

const ROOT = new URL(
  '../local_resources/d10/runtime/',
  import.meta.url
);

async function localFetch(url) {

  const name = url.split('/').at(-1);

  try {

    return new Response(

      await fs.readFile(new URL(name, ROOT)),

      {
        headers: {
          'content-type': 'application/json'
        }
      }

    );

  } catch (error) {

    if (error.code === 'ENOENT') {
      return new Response('Not found', {
        status: 404
      });
    }

    throw error;

  }

}

function makeLoader(fetchImpl = localFetch) {

  return createDatasetLoader({
    baseUrl: 'https://local.test/runtime/',
    fetchImpl
  });

}

async function rejectWith(
  fetchImpl,
  code,
  method = 'loadManifest'
) {

  const loader = makeLoader(fetchImpl);

  await assert.rejects(

    () => loader[method](),

    error =>
      error instanceof DatasetLoadError &&
      error.code === code

  );

}

test('Loader 01 manifest version and policy', async () => {

  const manifest = await makeLoader().loadManifest();

  assert.equal(manifest.version, 'C_D10_runtime_v1.0');
  assert.equal(manifest.status, 'local_preview_only');
  assert.equal(manifest.public_release_approved, false);
  assert.equal(manifest.files.length, 5);

});

test('Loader 02 core dataset counts', async () => {

  const core = await makeLoader().loadCore();

  assert.equal(core.records.length, 1214);
  assert.equal(core.sites.length, 116);
  assert.equal(core.extantCandidateIds.length, 859);

});

test('Loader 03 record index and nullable identities', async () => {

  const core = await makeLoader().loadCore();

  for (const row of core.records) {
    assert.equal(core.getRecord(row.source_id), row);
  }

  assert.equal(core.getRecord('UNKNOWN_SOURCE'), null);

  assert.equal(
    core.records.filter(
      row => row.inscription_id === null
    ).length,
    99
  );

});

test('Loader 04 site and candidate indexes', async () => {

  const core = await makeLoader().loadCore();

  for (const site of core.sites) {
    assert.equal(core.getSite(site.site_id), site);
  }

  for (const id of core.extantCandidateIds) {
    assert.equal(core.isExtantCandidate(id), true);
  }

  assert.equal(core.getSite('UNKNOWN_SITE'), null);
  assert.equal(core.isExtantCandidate('UNKNOWN_SOURCE'), false);

});

test('Loader 05 immutable runtime data', async () => {

  const core = await makeLoader().loadCore();

  assert.ok(Object.isFrozen(core.records));
  assert.ok(Object.isFrozen(core.sites));
  assert.ok(Object.isFrozen(core.records[0]));

  assert.throws(() => {
    core.records[0].name = 'INVALID_MUTATION';
  }, TypeError);

});

test('Loader 06 lazy resources and request cache', async () => {

  const requests = [];

  const loader = makeLoader(async url => {

    requests.push(url.split('/').at(-1));

    return localFetch(url);

  });

  const core = await loader.loadCore();

  assert.equal(requests.length, 4);
  assert.ok(!requests.includes('culture.json'));
  assert.ok(!requests.includes('sites.geojson'));

  const culture = await loader.loadCulture();
  const geojson = await loader.loadGeoJSON();

  assert.equal(culture.records.length, 913);
  assert.equal(geojson.features.length, 111);
  assert.equal(requests.length, 6);

  assert.equal(await loader.loadCore(), core);
  assert.equal(await loader.loadCulture(), culture);
  assert.equal(await loader.loadGeoJSON(), geojson);

  assert.equal(requests.length, 6);

});

test('Loader 07 concurrent core requests share cache', async () => {

  const requests = [];

  const loader = makeLoader(async url => {

    requests.push(url);

    return localFetch(url);

  });

  const [a, b, c] = await Promise.all([
    loader.loadCore(),
    loader.loadCore(),
    loader.loadCore()
  ]);

  assert.equal(a, b);
  assert.equal(b, c);
  assert.equal(requests.length, 4);

});

test('Loader 08 network failure', async () => {

  await rejectWith(
    async () => {
      throw new Error('Simulated network error');
    },
    'NETWORK_ERROR'
  );

});

test('Loader 09 HTTP failure', async () => {

  await rejectWith(
    async () => new Response('Not found', {
      status: 404
    }),
    'HTTP_ERROR'
  );

});

test('Loader 10 HTML fallback rejection', async () => {

  await rejectWith(
    async () => new Response('<!doctype html>', {
      headers: {
        'content-type': 'text/html'
      }
    }),
    'UNEXPECTED_HTML'
  );

});

test('Loader 11 invalid JSON rejection', async () => {

  await rejectWith(
    async () => new Response('{invalid JSON'),
    'INVALID_JSON'
  );

});

test('Loader 12 unsupported manifest version', async () => {

  await rejectWith(

    async url => {

      const response = await localFetch(url);

      const data = await response.json();

      data.version = 'unsupported';

      return Response.json(data);

    },

    'VALIDATION_ERROR'

  );

});

test('Loader 13 resource size mismatch', async () => {

  await rejectWith(

    async url => url.endsWith('inscriptions.json')
      ? new Response('[]')
      : localFetch(url),

    'SIZE_MISMATCH',

    'loadCore'

  );

});

test('Loader 14 resource SHA256 mismatch', async () => {

  await rejectWith(

    async url => {

      const response = await localFetch(url);

      if (!url.endsWith('inscriptions.json')) {
        return response;
      }

      const bytes = new Uint8Array(
        await response.arrayBuffer()
      );

      bytes[0] ^= 1;

      return new Response(bytes);

    },

    'HASH_MISMATCH',

    'loadCore'

  );

});

test('Loader 15 failed manifest request can retry', async () => {

  let attempts = 0;

  const loader = makeLoader(async url => {

    if (url.endsWith('manifest.json')) {

      attempts++;

      if (attempts === 1) {

        return new Response('Unavailable', {
          status: 503
        });

      }

    }

    return localFetch(url);

  });

  await assert.rejects(
    () => loader.loadManifest(),
    error => error.code === 'HTTP_ERROR'
  );

  assert.equal(
    (await loader.loadManifest()).version,
    'C_D10_runtime_v1.0'
  );

  assert.equal(attempts, 2);

});
