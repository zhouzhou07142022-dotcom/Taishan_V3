/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.7.3
 *
 * Filter-driven reference site features.
 *
 * Every feature represents a reference site,
 * not an individually surveyed inscription.
 */

import {
  isValidPosition,
  countUniquePositions
} from './geometry.js';


export const LAYER_IDS = Object.freeze({

  referenceSource: 'reference-sites',

  referenceLayer: 'reference-site-points',

  thematicSource: 'thematic-sites',

  thematicLayer: 'thematic-site-points'

});


export function buildThematicFeatures(records, getSite) {

  if (
    !Array.isArray(records) ||
    typeof getSite !== 'function'
  ) {

    throw new TypeError(
      'Invalid thematic layer inputs'
    );

  }

  const seen = new Set();

  const groups = new Map();

  for (const record of records) {

    const sourceId = record.source_id;

    if (
      typeof sourceId !== 'string' ||
      !sourceId ||
      seen.has(sourceId)
    ) {

      throw new TypeError(
        `Invalid or duplicate source identity: ${sourceId}`
      );

    }

    seen.add(sourceId);

    const site = getSite(record.site_id);

    if (
      !site ||
      site.site_id !== record.site_id ||
      !isValidPosition([site.lon, site.lat])
    ) {

      throw new Error(
        `Map eligible record has no valid reference site: ${sourceId}`
      );

    }

    if (!groups.has(site.site_id)) {

      groups.set(site.site_id, {

        site,

        records: []

      });

    }

    groups.get(site.site_id)
      .records.push(sourceId);

  }

  const features = [];

  for (const [siteId, group] of groups) {

    features.push({

      type: 'Feature',

      id: siteId,

      geometry: {

        type: 'Point',

        coordinates: [

          group.site.lon,

          group.site.lat

        ]

      },

      properties: {

        site_id: siteId,

        site_name:
          group.site.standard_name ||
          group.site.name ||
          siteId,

        record_count: group.records.length,

        coordinate_semantics: 'reference_site'

      }

    });

  }

  return {

    type: 'FeatureCollection',

    features

  };

}


export function summarizeThematicFeatures(data) {

  return Object.freeze({

    records: data.features.reduce(

      (sum, feature) =>

        sum + feature.properties.record_count,

      0

    ),

    sites: data.features.length,

    coordinateGroups: countUniquePositions(data)

  });

}


export function spatialFilterSignature(state) {

  return JSON.stringify([

    state.datasetScope,

    state.filters

  ]);

}


export function addThematicLayer(map, data) {

  map.addSource(

    LAYER_IDS.thematicSource,

    {

      type: 'geojson',

      data

    }

  );

  map.addLayer({

    id: LAYER_IDS.thematicLayer,

    type: 'circle',

    source: LAYER_IDS.thematicSource,

    paint: {

      'circle-radius': [

        'interpolate',

        ['linear'],

        ['get', 'record_count'],

        1, 5,

        10, 8,

        50, 12,

        100, 15

      ],

      'circle-color': '#315746',

      'circle-opacity': 0.9,

      'circle-stroke-color': '#fffdf7',

      'circle-stroke-width': 1.5

    }

  });

}


export function updateThematicLayer(map, data) {

  const source = map.getSource(
    LAYER_IDS.thematicSource
  );

  if (
    !source ||
    typeof source.setData !== 'function'
  ) {

    throw new Error(
      'Thematic GeoJSON source is not initialized'
    );

  }

  source.setData(data);

}


export function setReferenceVisibility(map, visible) {

  map.setLayoutProperty(

    LAYER_IDS.referenceLayer,

    'visibility',

    visible ? 'visible' : 'none'

  );

}
