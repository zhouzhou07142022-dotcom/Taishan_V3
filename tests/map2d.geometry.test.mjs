import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  isValidPosition,
  prepareReferenceFeatures,
  calculateBounds,
  calculateCenter,
  countUniquePositions
} from '../modules/visualization/map2d/geometry.js';

const ROOT = new URL(
  '../local_resources/d10/runtime/',
  import.meta.url
);

async function read(name) {

  return JSON.parse(
    await fs.readFile(
      new URL(name, ROOT),
      'utf8'
    )
  );

}

function collection(...features) {

  return {
    type: 'FeatureCollection',
    features
  };

}

function point(id, coordinates) {

  return {

    type: 'Feature',

    properties: {
      site_id: id
    },

    geometry: {
      type: 'Point',
      coordinates
    }

  };

}


test('Geometry 01 valid geographic position', () => {

  assert.ok(isValidPosition([117.1, 36.2]));

  assert.ok(isValidPosition([0, 0]));

  assert.ok(isValidPosition([180, 90]));

});


test('Geometry 02 invalid coordinates rejected', () => {

  for (const position of [

    null,

    [],

    [181, 36],

    [117, 91],

    [NaN, 36],

    ['117', 36],

    [117, Infinity]

  ]) {

    assert.equal(
      isValidPosition(position),
      false
    );

  }

});


test('Geometry 03 invalid collection rejected', () => {

  assert.throws(

    () => prepareReferenceFeatures({}),

    TypeError

  );

});


test('Geometry 04 duplicate site identity rejected', () => {

  assert.throws(

    () => prepareReferenceFeatures(

      collection(

        point('G001', [117, 36]),

        point('G001', [117.1, 36.1])

      )

    ),

    TypeError

  );

});


test('Geometry 05 distinct sites at identical coordinates', () => {

  const result = prepareReferenceFeatures(

    collection(

      point('G001', [117, 36]),

      point('G002', [117, 36])

    )

  );

  assert.equal(result.features.length, 2);

  assert.equal(countUniquePositions(result), 1);

});


test('Geometry 06 bounds from actual positions', () => {

  const result = calculateBounds(

    collection(

      point('G001', [117, 36]),

      point('G002', [118, 37]),

      point('G003', [116, 35])

    )

  );

  assert.deepEqual(result, [

    [116, 35],

    [118, 37]

  ]);

});


test('Geometry 07 bounds center', () => {

  assert.deepEqual(

    calculateCenter([

      [116, 35],

      [118, 37]

    ]),

    [117, 36]

  );

});


test('Geometry 08 empty collection', () => {

  const empty = collection();

  assert.equal(calculateBounds(empty), null);

  assert.equal(calculateCenter(null), null);

  assert.equal(countUniquePositions(empty), 0);

});


test('Geometry 09 original coordinates preserved', () => {

  const original = collection(

    point('G001', [117.12345678, 36.12345678])

  );

  const result = prepareReferenceFeatures(
    original
  );

  assert.deepEqual(

    result.features[0].geometry.coordinates,

    original.features[0].geometry.coordinates

  );

  assert.notEqual(

    result.features[0].geometry.coordinates,

    original.features[0].geometry.coordinates

  );

});


test('Geometry 10 all 111 real site features', async () => {

  const result = prepareReferenceFeatures(

    await read('sites.geojson')

  );

  assert.equal(result.features.length, 111);

  assert.equal(

    new Set(
      result.features.map(f => f.id)
    ).size,

    111

  );

});


test('Geometry 11 site coordinate cross-validation', async () => {

  const features = prepareReferenceFeatures(

    await read('sites.geojson')

  );

  const sites = await read('sites.json');

  const index = new Map(

    sites.map(site => [
      site.site_id,
      site
    ])

  );

  for (const feature of features.features) {

    const site = index.get(
      feature.properties.site_id
    );

    assert.ok(site);

    assert.deepEqual(

      feature.geometry.coordinates,

      [site.lon, site.lat]

    );

  }

});


test('Geometry 12 real geographic extent', async () => {

  const features = prepareReferenceFeatures(

    await read('sites.geojson')

  );

  const bounds = calculateBounds(features);

  const [[west, south], [east, north]] = bounds;

  assert.ok(west <= east);
  assert.ok(south <= north);

  for (const feature of features.features) {

    const [lon, lat] =
      feature.geometry.coordinates;

    assert.ok(lon >= west && lon <= east);

    assert.ok(lat >= south && lat <= north);

  }

  console.log('Actual reference bounds:', bounds);

  console.log(
    'Unique reference positions:',
    countUniquePositions(features)
  );

});
