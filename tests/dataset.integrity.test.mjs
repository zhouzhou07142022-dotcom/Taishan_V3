import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import crypto from 'node:crypto';

import {
  createDataContext
} from '../src/data/dataContext.js';

const LOCAL = new URL(
  '../local_resources/d10/',
  import.meta.url
);

async function read(relative) {

  return JSON.parse(
    await fs.readFile(
      new URL(relative, LOCAL),
      'utf8'
    )
  );

}

async function hash(url) {

  return crypto.createHash('sha256')
    .update(await fs.readFile(url))
    .digest('hex');

}

async function verifyManifest(directory, version) {

  const manifest = await read(
    `${directory}/manifest.json`
  );

  assert.equal(manifest.version, version);

  const names = new Set();

  for (const item of manifest.files) {

    assert.ok(
      /^[a-zA-Z0-9_.-]+$/.test(item.path)
    );

    assert.ok(!names.has(item.path));

    names.add(item.path);

    const url = new URL(
      `${directory}/${item.path}`,
      LOCAL
    );

    const bytes = await fs.readFile(url);

    assert.equal(bytes.length, item.bytes);

    assert.equal(
      crypto.createHash('sha256')
        .update(bytes)
        .digest('hex'),
      item.sha256
    );

  }

  return manifest;

}

async function makeContext() {

  return createDataContext({

    baseUrl: 'https://local.test/runtime/',

    fetchImpl: async url => {

      const name = url.split('/').at(-1);

      return new Response(

        await fs.readFile(
          new URL(`runtime/${name}`, LOCAL)
        ),

        {
          headers: {
            'content-type': 'application/json'
          }
        }

      );

    }

  });

}

test('Integrity 01 D9 fixture frozen hash', async () => {

  const actual = await hash(new URL(
    '../local_resources/d9-fixtures.json',
    import.meta.url
  ));

  assert.equal(

    actual,

    '7e84e3ab5afd19ebbe7eb1943219f0786222206e749e9733baab0085aa0d5708'

  );

});

test('Integrity 02 normalized manifest and all files', async () => {

  const manifest = await verifyManifest(
    'normalized',
    'C_D10_dataset_v1.0'
  );

  assert.equal(manifest.files.length, 11);

});

test('Integrity 03 runtime manifest and provenance', async () => {

  const manifest = await verifyManifest(
    'runtime',
    'C_D10_runtime_v1.0'
  );

  assert.equal(manifest.files.length, 5);

  assert.equal(

    manifest.source_manifest_sha256,

    await hash(new URL(
      'normalized/manifest.json',
      LOCAL
    ))

  );

});

test('Integrity 04 audit baseline unchanged', async () => {

  const audit = await read(
    'audit/C_D10_normalized_audit.json'
  );

  assert.equal(
    audit.status,
    'technical_validation_passed'
  );

  assert.equal(

    audit.dataset_manifest_sha256,

    await hash(new URL(
      'normalized/manifest.json',
      LOCAL
    ))

  );

  assert.equal(

    audit.data_policy_sha256,

    await hash(new URL(
      '../src/core/dataPolicy.js',
      import.meta.url
    ))

  );

});

test('Integrity 05 full record identity and foreign keys', async () => {

  const records = await read(
    'runtime/inscriptions.json'
  );

  const sites = await read(
    'runtime/sites.json'
  );

  assert.equal(records.length, 1214);
  assert.equal(sites.length, 116);

  assert.equal(
    new Set(records.map(r => r.source_id)).size,
    records.length
  );

  const ids = new Set(sites.map(s => s.site_id));

  assert.equal(ids.size, sites.length);

  for (const row of records) {

    assert.ok(
      row.site_id === null ||
      ids.has(row.site_id)
    );

  }

});

test('Integrity 06 full scope statistics', async () => {

  const context = await makeContext();

  const audit = await read(
    'audit/C_D10_normalized_audit.json'
  );

  context.dispatch({
    type: 'SET_SCOPE',
    payload: 'full'
  });

  assert.deepEqual(
    context.getStatistics(),
    audit.statistics.full
  );

});

test('Integrity 07 central scope statistics', async () => {

  const context = await makeContext();

  const audit = await read(
    'audit/C_D10_normalized_audit.json'
  );

  assert.deepEqual(
    context.getStatistics(),
    audit.statistics.central
  );

});

test('Integrity 08 candidate scope statistics', async () => {

  const context = await makeContext();

  const audit = await read(
    'audit/C_D10_normalized_audit.json'
  );

  context.dispatch({
    type: 'SET_SCOPE',
    payload: 'extant_candidates'
  });

  assert.deepEqual(
    context.getStatistics(),
    audit.statistics.extant_candidates
  );

});

test('Integrity 09 cultural membership and identity', async () => {

  const context = await makeContext();

  const records = context.getScopeRecords('full');

  let available = 0;
  let unavailable = 0;

  for (const row of records) {

    const culture = await context.getCulture(
      row.source_id
    );

    if (row.has_culture) {

      assert.ok(culture);

      assert.equal(
        culture.source_id,
        row.source_id
      );

      assert.equal(
        culture.inscription_id,
        row.inscription_id
      );

      available++;

    } else {

      assert.equal(culture, null);

      unavailable++;

    }

  }

  assert.equal(available, 913);
  assert.equal(unavailable, 301);

});

test('Integrity 10 GeoJSON reference coordinates', async () => {

  const context = await makeContext();

  const geojson = await context.loadGeoJSON();

  assert.equal(geojson.features.length, 111);

  for (const feature of geojson.features) {

    const site = context.getSite(
      feature.properties.site_id
    );

    assert.ok(site);

    assert.deepEqual(

      feature.geometry.coordinates,

      [site.lon, site.lat]

    );

  }

});

test('Integrity 11 unpublished resource isolation', async () => {

  const manifest = await read(
    'runtime/manifest.json'
  );

  assert.equal(
    manifest.public_release_approved,
    false
  );

  const records = await read(
    'runtime/inscriptions.json'
  );

  for (const row of records) {

    assert.deepEqual(row.themes, []);

    assert.ok(!Object.hasOwn(row, 'raw_catalog'));
    assert.ok(!Object.hasOwn(row, 'raw_spatial'));

  }

  assert.deepEqual(

    await read('normalized/public_media.json'),

    []

  );

  const names = await fs.readdir(
    new URL('runtime/', LOCAL)
  );

  assert.deepEqual(

    names.sort(),

    [
      'manifest.json',
      'inscriptions.json',
      'sites.json',
      'extant_candidates.json',
      'culture.json',
      'sites.geojson'
    ].sort()

  );

});

test('Integrity 12 runtime field projection', async () => {

  const normalized = await read(
    'normalized/inscriptions.json'
  );

  const runtime = await read(
    'runtime/inscriptions.json'
  );

  const index = new Map(
    normalized.map(row => [row.source_id, row])
  );

  assert.equal(runtime.length, normalized.length);

  for (const row of runtime) {

    const original = index.get(row.source_id);

    assert.ok(original);

    for (const [key, value] of Object.entries(row)) {

      assert.deepEqual(
        value,
        original[key],
        `${row.source_id}.${key}`
      );

    }

  }

});
