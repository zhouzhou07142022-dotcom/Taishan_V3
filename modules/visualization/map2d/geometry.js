/**
 * Geographic utilities for reference site coordinates.
 * No synthetic positions or coordinate displacement.
 */

export function isValidPosition(position) {

  return Array.isArray(position) &&
    position.length >= 2 &&
    Number.isFinite(position[0]) &&
    Number.isFinite(position[1]) &&
    position[0] >= -180 &&
    position[0] <= 180 &&
    position[1] >= -90 &&
    position[1] <= 90;

}


export function prepareReferenceFeatures(geojson) {

  if (
    !geojson ||
    geojson.type !== 'FeatureCollection' ||
    !Array.isArray(geojson.features)
  ) {

    throw new TypeError(
      'Invalid reference site FeatureCollection'
    );

  }

  const ids = new Set();

  const features = geojson.features.map(feature => {

    const id = feature.properties?.site_id;

    if (
      feature.type !== 'Feature' ||
      feature.geometry?.type !== 'Point' ||
      !isValidPosition(feature.geometry.coordinates)
    ) {

      throw new TypeError(
        `Invalid reference site geometry: ${id}`
      );

    }

    if (
      typeof id !== 'string' ||
      !id.trim() ||
      ids.has(id)
    ) {

      throw new TypeError(
        `Invalid or duplicate site identity: ${id}`
      );

    }

    ids.add(id);

    return {

      type: 'Feature',

      id,

      geometry: {

        type: 'Point',

        coordinates:
          feature.geometry.coordinates.slice(0, 2)

      },

      properties: {

        site_id: id

      }

    };

  });

  return {

    type: 'FeatureCollection',

    features

  };

}


export function calculateBounds(geojson) {

  const features = geojson.features;

  if (!features.length) {

    return null;

  }

  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;

  for (const feature of features) {

    const position = feature.geometry.coordinates;

    if (!isValidPosition(position)) {

      throw new TypeError('Invalid bounds position');

    }

    const [lon, lat] = position;

    west = Math.min(west, lon);
    south = Math.min(south, lat);
    east = Math.max(east, lon);
    north = Math.max(north, lat);

  }

  return [

    [west, south],

    [east, north]

  ];

}


export function calculateCenter(bounds) {

  if (!bounds) {

    return null;

  }

  return [

    (bounds[0][0] + bounds[1][0]) / 2,

    (bounds[0][1] + bounds[1][1]) / 2

  ];

}


export function countUniquePositions(geojson) {

  return new Set(

    geojson.features.map(feature =>

      JSON.stringify(
        feature.geometry.coordinates.slice(0, 2)
      )

    )

  ).size;

}
