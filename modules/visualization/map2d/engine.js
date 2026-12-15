/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.7.1
 *
 * Local MapLibre engine entry.
 * No remote map style or CDN dependency.
 */

import * as maplibregl from 'maplibre-gl';

export const MAP_ENGINE = Object.freeze({
  name: 'MapLibre GL JS',
  version: maplibregl.getVersion()
});


export function createLocalMapStyle() {

  return {

    version: 8,

    name: 'Taishan Local Research Map',

    sources: {},

    layers: [

      {

        id: 'local-background',

        type: 'background',

        paint: {
          'background-color': '#e9ece2'
        }

      }

    ]

  };

}


export function createMapEngine(container, options = {}) {

  if (!container) {

    throw new TypeError(
      'Map container is required'
    );

  }

  const {
    style = createLocalMapStyle(),
    ...rest
  } = options;

  return new maplibregl.Map({

    ...rest,

    container,

    style,

    pitch: 0,

    maxPitch: 0,

    bearing: 0

  });

}


export function addMapControls(map, api = maplibregl) {

  map.addControl(

    new api.NavigationControl({
      showCompass: true,
      showZoom: true
    }),

    'top-right'

  );

  map.addControl(

    new api.ScaleControl({
      maxWidth: 120,
      unit: 'metric'
    }),

    'bottom-left'

  );

}


export function getMapEngineVersion() {

  return MAP_ENGINE.version;

}
