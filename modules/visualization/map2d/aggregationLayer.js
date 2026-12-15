/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.8.2
 *
 * Exact-coordinate aggregate symbols.
 * Counts represent associated catalog records,
 * not measured physical inscription density.
 */

import {
  buildCoordinateGroups,
  summarizeCoordinateGroups,
  createCoordinateGroupIndex,
  createAggregatedGeoJSON
} from './aggregation.js';

import {
  LAYER_IDS
} from './layers.js';

/* D10-C STEP 10.8.3 QUALITY ENCODING */

import {
  enrichQualityGeoJSON,
  summarizeSpatialQuality,
  createQualityColorExpression,
  createReviewColorExpression,
  createReviewWidthExpression
} from './quality.js';


export const SYMBOL_ENCODING = Object.freeze({

  minRadius: 5,

  maxRadius: 26,

  scale: 2.3,

  color: '#315746'

});


export function calculateSymbolRadius(count) {

  if (
    !Number.isSafeInteger(count) ||
    count < 1
  ) {

    throw new TypeError(
      'Record count must be a positive integer'
    );

  }

  return Math.min(

    SYMBOL_ENCODING.maxRadius,

    Math.max(

      SYMBOL_ENCODING.minRadius,

      SYMBOL_ENCODING.scale *
        Math.sqrt(count)

    )

  );

}


export function createRadiusExpression() {

  return [

    'min',

    SYMBOL_ENCODING.maxRadius,

    [

      'max',

      SYMBOL_ENCODING.minRadius,

      [

        '*',

        SYMBOL_ENCODING.scale,

        [

          '^',

          ['get', 'record_count'],

          0.5

        ]

      ]

    ]

  ];

}


export function buildAggregatedLayerData(context) {

  const groups = buildCoordinateGroups(

    context.getMapRecords(),

    id => context.getSite(id)

  );

  const summary =
    summarizeCoordinateGroups(groups);

  const index =
    createCoordinateGroupIndex(groups);

  const geojson = enrichQualityGeoJSON(

    createAggregatedGeoJSON(groups),

    index

  );

  const qualitySummary =
    summarizeSpatialQuality(groups);

  return Object.freeze({

    groups,

    summary,

    qualitySummary,

    index,

    geojson

  });

}


export function addAggregatedLayer(map, geojson) {

  map.addSource(

    LAYER_IDS.thematicSource,

    {

      type: 'geojson',

      data: geojson

    }

  );

  map.addLayer({

    id: LAYER_IDS.thematicLayer,

    type: 'circle',

    source: LAYER_IDS.thematicSource,

    layout: {

      // Smaller symbols render above larger symbols.
      'circle-sort-key': [

        '*',

        -1,

        ['get', 'record_count']

      ]

    },

    paint: {

      'circle-radius':
        createRadiusExpression(),

      'circle-color':
        createQualityColorExpression(),

      'circle-opacity': 0.86,

      'circle-stroke-color':
        createReviewColorExpression(),

      'circle-stroke-width':
        createReviewWidthExpression()

    }

  });

}


export function updateAggregatedLayer(map, geojson) {

  const source = map.getSource(

    LAYER_IDS.thematicSource

  );

  if (
    !source ||
    typeof source.setData !== 'function'
  ) {

    throw new Error(
      'Aggregated GeoJSON source is not initialized'
    );

  }

  source.setData(geojson);

}


export function createSymbolLegend() {

  return [

    1,

    10,

    30,

    60,

    123

  ].map(count => ({

    count,

    radius: calculateSymbolRadius(count)

  }));

}
