/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.8.3
 *
 * Spatial quality presentation only.
 * Does not modify original grades or spatial eligibility.
 */

export const QUALITY_COLORS = Object.freeze({

  A: '#315746',

  B: '#568c83',

  C: '#b49a63',

  D: '#87918a',

  MIXED: '#826b9e',

  UNKNOWN: '#b8b9b2'

});

export const REVIEW_STYLE = Object.freeze({

  normalColor: '#fffdf7',

  reviewColor: '#a34e38',

  normalWidth: 1.6,

  reviewWidth: 3

});


export function normalizeQualityGrade(value) {

  return ['A', 'B', 'C', 'D'].includes(value)
    ? value
    : 'UNKNOWN';

}


export function classifyCoordinateQuality(gradeCounts) {

  if (

    !gradeCounts ||

    typeof gradeCounts !== 'object' ||

    Array.isArray(gradeCounts)

  ) {

    throw new TypeError('Invalid grade counts');

  }

  const grades = new Set();

  for (const [grade, count] of Object.entries(gradeCounts)) {

    if (!Number.isSafeInteger(count) || count < 0) {

      throw new TypeError('Invalid grade count');

    }

    if (count > 0) {

      grades.add(normalizeQualityGrade(grade));

    }

  }

  if (grades.size === 0) {

    return 'UNKNOWN';

  }

  if (grades.size > 1) {

    return 'MIXED';

  }

  return [...grades][0];

}


export function describeGroupQuality(group) {

  const count = group.record_count;

  const review = group.review_required_count;

  const reliable = group.reliable_elevation_count;

  if (

    !Number.isSafeInteger(count) ||

    count < 1 ||

    !Number.isSafeInteger(review) ||

    review < 0 ||

    review > count ||

    !Number.isSafeInteger(reliable) ||

    reliable < 0 ||

    reliable > count

  ) {

    throw new TypeError('Invalid group quality statistics');

  }

  const gradeClass = classifyCoordinateQuality(
    group.grade_counts
  );

  const gradeTotal = Object.values(
    group.grade_counts
  ).reduce((sum, n) => sum + n, 0);

  if (gradeTotal !== count) {

    throw new Error('Grade count conservation failure');

  }

  return Object.freeze({

    quality_class: gradeClass,

    has_review: review > 0,

    review_ratio: review / count,

    reliable_elevation_ratio: reliable / count

  });

}


export function enrichQualityGeoJSON(geojson, index) {

  return {

    type: 'FeatureCollection',

    features: geojson.features.map(feature => {

      const group = index.getGroup(
        feature.properties.group_id
      );

      if (!group) {

        throw new Error(
          'Missing coordinate group for quality projection'
        );

      }

      return {

        ...feature,

        geometry: {

          ...feature.geometry,

          coordinates: [...feature.geometry.coordinates]

        },

        properties: {

          ...feature.properties,

          ...describeGroupQuality(group)

        }

      };

    })

  };

}


export function summarizeSpatialQuality(groups) {

  const groupClasses = Object.fromEntries(

    Object.keys(QUALITY_COLORS).map(
      grade => [grade, 0]
    )

  );

  const recordGrades = {

    A: 0,

    B: 0,

    C: 0,

    D: 0,

    UNKNOWN: 0

  };

  let records = 0;

  let reviewRecords = 0;

  let reviewGroups = 0;

  let reliableElevation = 0;

  for (const group of groups) {

    const quality = describeGroupQuality(group);

    groupClasses[quality.quality_class]++;

    records += group.record_count;

    reviewRecords += group.review_required_count;

    reliableElevation +=
      group.reliable_elevation_count;

    if (quality.has_review) {

      reviewGroups++;

    }

    for (

      const [grade, count]

      of Object.entries(group.grade_counts)

    ) {

      recordGrades[
        normalizeQualityGrade(grade)
      ] += count;

    }

  }

  return Object.freeze({

    groups: groups.length,

    records,

    groupClasses: Object.freeze(groupClasses),

    recordGrades: Object.freeze(recordGrades),

    reviewGroups,

    reviewRecords,

    reliableElevation

  });

}


export function createQualityColorExpression() {

  return [

    'match',

    ['get', 'quality_class'],

    'A', QUALITY_COLORS.A,

    'B', QUALITY_COLORS.B,

    'C', QUALITY_COLORS.C,

    'D', QUALITY_COLORS.D,

    'MIXED', QUALITY_COLORS.MIXED,

    QUALITY_COLORS.UNKNOWN

  ];

}


export function createReviewColorExpression() {

  return [

    'case',

    ['==', ['get', 'has_review'], true],

    REVIEW_STYLE.reviewColor,

    REVIEW_STYLE.normalColor

  ];

}


export function createReviewWidthExpression() {

  return [

    'case',

    ['==', ['get', 'has_review'], true],

    REVIEW_STYLE.reviewWidth,

    REVIEW_STYLE.normalWidth

  ];

}


export function createQualityLegend() {

  return [

    { key: 'A', label: 'A级' },

    { key: 'B', label: 'B级' },

    { key: 'C', label: 'C级' },

    { key: 'D', label: 'D级' },

    { key: 'MIXED', label: '混合等级' },

    { key: 'UNKNOWN', label: '等级未知' }

  ].map(item => ({

    ...item,

    color: QUALITY_COLORS[item.key]

  }));

}
