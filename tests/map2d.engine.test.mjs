import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  MAP_ENGINE,
  createLocalMapStyle,
  getMapEngineVersion,
  createMapEngine,
  addMapControls
} from '../modules/visualization/map2d/engine.js';


test('Map engine 01 installed version matches package', async () => {

  const packageData = JSON.parse(

    await fs.readFile(

      new URL('../package.json', import.meta.url),

      'utf8'

    )

  );

  assert.equal(
    getMapEngineVersion(),
    packageData.dependencies['maplibre-gl']
  );

  assert.equal(
    MAP_ENGINE.name,
    'MapLibre GL JS'
  );

});


test('Map engine 02 local style specification', () => {

  const style = createLocalMapStyle();

  assert.equal(style.version, 8);

  assert.deepEqual(style.sources, {});

  assert.equal(style.layers.length, 1);

  assert.equal(
    style.layers[0].type,
    'background'
  );

});


test('Map engine 03 no external style resources', () => {

  const style = createLocalMapStyle();

  const serialized = JSON.stringify(style);

  assert.ok(!serialized.includes('http://'));
  assert.ok(!serialized.includes('https://'));

  assert.ok(!Object.hasOwn(style, 'sprite'));
  assert.ok(!Object.hasOwn(style, 'glyphs'));

});


test('Map engine 04 independent style instances', () => {

  const first = createLocalMapStyle();
  const second = createLocalMapStyle();

  assert.notEqual(first, second);
  assert.notEqual(first.layers, second.layers);

  first.layers[0].paint['background-color'] = '#fff';

  assert.equal(

    second.layers[0].paint['background-color'],

    '#e9ece2'

  );

});


test('Map engine 05 missing container rejection', () => {

  assert.throws(
    () => createMapEngine(null),
    TypeError
  );

});


test('Map engine 06 control registration', () => {

  const controls = [];

  class MockNavigationControl {

    constructor(options) {
      this.options = options;
    }

  }

  class MockScaleControl {

    constructor(options) {
      this.options = options;
    }

  }

  const mockApi = {

    NavigationControl: MockNavigationControl,

    ScaleControl: MockScaleControl

  };

  const map = {

    addControl(control, position) {

      controls.push({
        control,
        position
      });

    }

  };

  addMapControls(map, mockApi);

  assert.equal(controls.length, 2);

  assert.ok(
    controls[0].control instanceof MockNavigationControl
  );

  assert.equal(
    controls[0].position,
    'top-right'
  );

  assert.deepEqual(
    controls[0].control.options,
    {
      showCompass: true,
      showZoom: true
    }
  );

  assert.ok(
    controls[1].control instanceof MockScaleControl
  );

  assert.equal(
    controls[1].position,
    'bottom-left'
  );

  assert.deepEqual(
    controls[1].control.options,
    {
      maxWidth: 120,
      unit: 'metric'
    }
  );

});


test('Map engine 07 immutable engine metadata', () => {

  assert.ok(Object.isFrozen(MAP_ENGINE));

});
