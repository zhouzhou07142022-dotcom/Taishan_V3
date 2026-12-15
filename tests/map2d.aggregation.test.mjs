/**
 * D10-C Step 10.8.1
 * Exact-coordinate aggregation validation.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';

import {
  createDataContext
} from '../src/data/dataContext.js';

import {
  isStoneMapEligible,
  hasReliableReferenceElevation
} from '../src/core/dataPolicy.js';

import {
  coordinateGroupId,
  buildCoordinateGroups,
  summarizeCoordinateGroups,
  createCoordinateGroupIndex,
  createAggregatedGeoJSON
} from '../modules/visualization/map2d/aggregation.js';


const ROOT = new URL(
  '../local_resources/d10/runtime/',
  import.meta.url
);


async function makeContext() {

  return createDataContext({

    baseUrl: 'https://local.test/runtime/',

    fetchImpl: async url => {

      const name = url.split('/').at(-1);

      return new Response(

        await fs.readFile(
          new URL(name, ROOT)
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


function build(context) {

  return buildCoordinateGroups(

    context.getMapRecords(),

    id => context.getSite(id)

  );

}


function verify(context) {

  const records = context.getMapRecords();

  const groups = build(context);

  const summary =
    summarizeCoordinateGroups(groups);

  const statistics = context.getStatistics();

  assert.equal(
    summary.records,
    statistics.stone_mapped
  );

  assert.equal(
    summary.sites,
    statistics.mapped_sites
  );

  assert.equal(
    summary.coordinateGroups,
    statistics.coordinate_groups
  );

  assert.equal(
    summary.reliableElevation,
    statistics.reliable_elevation
  );

  assert.equal(

    summary.reviewRequired,

    records.filter(
      row => row.review_required === true
    ).length

  );

  const originalIds = records
    .map(row => row.source_id)
    .sort();

  const aggregatedIds = groups
    .flatMap(group => group.source_ids)
    .sort();

  assert.deepEqual(
    aggregatedIds,
    originalIds
  );

  assert.equal(

    new Set(aggregatedIds).size,

    originalIds.length

  );

  const originalSites = [

    ...new Set(
      records.map(row => row.site_id)
    )

  ].sort();

  const groupedSites = groups
    .flatMap(group => group.site_ids)
    .sort();

  assert.deepEqual(
    groupedSites,
    originalSites
  );

  const recordIndex = new Map(

    records.map(record => [

      record.source_id,

      record

    ])

  );

  for (const group of groups) {

    assert.equal(

      group.group_id,

      coordinateGroupId(
        group.coordinates
      )

    );

    assert.equal(

      group.sites.length,

      group.site_count

    );

    assert.equal(

      group.source_ids.length,

      group.record_count

    );

    let actualReliable = 0;

    let actualReview = 0;

    const actualGrades = new Map();

    const nestedIds = [];

    for (const siteSummary of group.sites) {

      const site = context.getSite(
        siteSummary.site_id
      );

      assert.ok(site);

      assert.deepEqual(

        group.coordinates,

        [site.lon, site.lat]

      );

      assert.equal(

        siteSummary.record_count,

        siteSummary.records.length

      );

      for (const record of siteSummary.records) {

        const original = recordIndex.get(
          record.source_id
        );

        assert.ok(original);

        assert.equal(

          original.site_id,

          siteSummary.site_id

        );

        assert.equal(
          record.site_id,
          original.site_id
        );

        assert.equal(

          record.inscription_id,

          original.inscription_id

        );

        assert.equal(

          record.coord_grade,

          original.coord_grade ?? null

        );

        assert.equal(

          record.reliable_elevation,

          hasReliableReferenceElevation(
            original,
            site
          )

        );

        assert.equal(

          record.review_required,

          original.review_required === true

        );

        assert.ok(

          isStoneMapEligible(
            original,
            site
          )

        );

        const grade = record.coord_grade === null
          ? 'UNKNOWN'
          : String(record.coord_grade);

        actualGrades.set(

          grade,

          (actualGrades.get(grade) || 0) + 1

        );

        actualReliable +=
          Number(record.reliable_elevation);

        actualReview +=
          Number(record.review_required);

        nestedIds.push(record.source_id);

      }

    }

    assert.deepEqual(

      nestedIds.sort(),

      [...group.source_ids].sort()

    );

    assert.deepEqual(

      Object.fromEntries(actualGrades),

      group.grade_counts

    );

    assert.equal(

      actualReliable,

      group.reliable_elevation_count

    );

    assert.equal(

      actualReview,

      group.review_required_count

    );

  }

  return { groups, summary };

}


test('Aggregation 01 stable coordinate identity', () => {

  const first = coordinateGroupId([
    117.123456789,
    36.123456789
  ]);

  const second = coordinateGroupId([
    117.123456789,
    36.123456789
  ]);

  assert.equal(first, second);

});


test('Aggregation 02 no coordinate rounding', () => {

  assert.notEqual(

    coordinateGroupId([
      117.123456789,
      36.2
    ]),

    coordinateGroupId([
      117.123456788,
      36.2
    ])

  );

});


test('Aggregation 03 invalid coordinate rejection', () => {

  for (const position of [

    null,

    [],

    [181, 36],

    [117, 91],

    ['117', 36],

    [117, NaN]

  ]) {

    assert.throws(

      () => coordinateGroupId(position),

      TypeError

    );

  }

});


test('Aggregation 04 empty result', () => {

  const groups =
    buildCoordinateGroups([], () => null);

  assert.deepEqual(groups, []);

  assert.deepEqual(

    summarizeCoordinateGroups(groups),

    {

      records: 0,

      sites: 0,

      coordinateGroups: 0,

      reliableElevation: 0,

      reviewRequired: 0

    }

  );

});


test('Aggregation 05 duplicate source rejection', async () => {

  const context = await makeContext();

  const record = context.getMapRecords()[0];

  assert.throws(

    () => buildCoordinateGroups(

      [record, record],

      id => context.getSite(id)

    ),

    /duplicate source identity/

  );

});


test('Aggregation 06 missing site rejection', async () => {

  const context = await makeContext();

  const record = context.getMapRecords()[0];

  assert.throws(

    () => buildCoordinateGroups(

      [record],

      () => null

    ),

    /Invalid reference site/

  );

});


test('Aggregation 07 invalid site coordinate rejection', async () => {

  const context = await makeContext();

  const record = context.getMapRecords()[0];

  const site = context.getSite(
    record.site_id
  );

  assert.throws(

    () => buildCoordinateGroups(

      [record],

      () => ({

        ...site,

        lon: null

      })

    ),

    /Invalid reference site/

  );

});


test('Aggregation 08 ineligible record rejection', async () => {

  const context = await makeContext();

  const record = context.getScopeRecords()
    .find(row => {

      const site = context.getSite(
        row.site_id
      );

      return site &&

        Number.isFinite(site.lon) &&

        Number.isFinite(site.lat) &&

        !isStoneMapEligible(row, site);

    });

  assert.ok(record);

  assert.throws(

    () => buildCoordinateGroups(

      [record],

      id => context.getSite(id)

    ),

    /not map eligible/

  );

});


test('Aggregation 09 central baseline and identity conservation', async () => {

  const context = await makeContext();

  const { summary } = verify(context);

  assert.equal(summary.records, 890);

  assert.equal(summary.sites, 63);

  assert.equal(summary.coordinateGroups, 46);

  assert.equal(summary.reliableElevation, 671);

});


test('Aggregation 10 full baseline and identity conservation', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  const { summary } = verify(context);

  assert.equal(summary.records, 1167);

  assert.equal(summary.sites, 103);

  assert.equal(summary.coordinateGroups, 70);

  assert.equal(summary.reliableElevation, 882);

});


test('Aggregation 11 candidate baseline and identity conservation', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'extant_candidates'

  });

  const { summary } = verify(context);

  assert.equal(summary.records, 838);

  assert.equal(summary.sites, 62);

  assert.equal(summary.coordinateGroups, 45);

  assert.equal(summary.reliableElevation, 632);

});


test('Aggregation 12 multiple distinct sites at same coordinates', async () => {

  const context = await makeContext();

  const { groups } = verify(context);

  const shared = groups.filter(

    group => group.site_count > 1

  );

  assert.ok(shared.length > 0);

  for (const group of shared) {

    assert.equal(

      new Set(group.site_ids).size,

      group.site_count

    );

    for (const id of group.site_ids) {

      const site = context.getSite(id);

      assert.deepEqual(

        [site.lon, site.lat],

        group.coordinates

      );

    }

  }

});


test('Aggregation 13 input order independence', async () => {

  const context = await makeContext();

  const records = context.getMapRecords();

  const original = build(context);

  const reversed = buildCoordinateGroups(

    [...records].reverse(),

    id => context.getSite(id)

  );

  assert.deepEqual(original, reversed);

});


test('Aggregation 14 nullable permanent identity preserved', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_SCOPE',

    payload: 'full'

  });

  const groups = build(context);

  const records = groups.flatMap(

    group => group.sites.flatMap(

      site => site.records

    )

  );

  const original = context.getMapRecords();

  const expected = original.filter(

    row => row.inscription_id === null

  ).length;

  assert.ok(expected > 0);

  assert.equal(

    records.filter(

      row => row.inscription_id === null

    ).length,

    expected

  );

});


test('Aggregation 15 shared Qing filter', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清']

    }

  });

  const { summary } = verify(context);

  assert.equal(summary.records, 293);

  assert.equal(summary.sites, 38);

  assert.equal(summary.coordinateGroups, 29);

});


test('Aggregation 16 reliable elevation filter', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      elevationRange: [500, 1000]

    }

  });

  const { summary } = verify(context);

  assert.equal(summary.records, 189);

  assert.equal(summary.reliableElevation, 189);

});


test('Aggregation 17 empty shared filter', async () => {

  const context = await makeContext();

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      search: 'NO_SUCH_RECORD_999999'

    }

  });

  const { groups } = verify(context);

  assert.deepEqual(groups, []);

});


test('Aggregation 18 reset restores group identities', async () => {

  const context = await makeContext();

  const original = build(context);

  context.dispatch({

    type: 'SET_FILTERS',

    payload: {

      periods: ['清']

    }

  });

  const filtered = build(context);

  assert.notDeepEqual(filtered, original);

  const originalIds = new Set(

    original.map(group => group.group_id)

  );

  assert.ok(

    filtered.every(

      group => originalIds.has(
        group.group_id
      )

    )

  );

  context.dispatch({

    type: 'RESET_FILTERS'

  });

  assert.deepEqual(

    build(context),

    original

  );

});


test('Aggregation 19 three-way reverse index', async () => {

  const context = await makeContext();

  const groups = build(context);

  const index = createCoordinateGroupIndex(
    groups
  );

  for (const group of groups) {

    assert.equal(

      index.getGroup(group.group_id),

      group

    );

    for (const id of group.site_ids) {

      assert.equal(

        index.getGroupBySite(id),

        group

      );

    }

    for (const id of group.source_ids) {

      assert.equal(

        index.getGroupBySource(id),

        group

      );

    }

  }

  assert.equal(

    index.getGroup('UNKNOWN'),

    null

  );

  assert.equal(

    index.getGroupBySite('UNKNOWN'),

    null

  );

  assert.equal(

    index.getGroupBySource('UNKNOWN'),

    null

  );

});


test('Aggregation 20 aggregated GeoJSON projection', async () => {

  const context = await makeContext();

  const groups = build(context);

  const geojson =
    createAggregatedGeoJSON(groups);

  assert.equal(

    geojson.type,

    'FeatureCollection'

  );

  assert.equal(

    geojson.features.length,

    46

  );

  const index =
    createCoordinateGroupIndex(groups);

  for (const feature of geojson.features) {

    const group = index.getGroup(
      feature.id
    );

    assert.ok(group);

    assert.deepEqual(

      feature.geometry.coordinates,

      group.coordinates

    );

    assert.equal(

      feature.properties.record_count,

      group.record_count

    );

    assert.equal(

      feature.properties.site_count,

      group.site_count

    );

    assert.equal(

      feature.properties.coordinate_semantics,

      'reference_site'

    );

    assert.ok(

      !Object.hasOwn(
        feature.properties,
        'source_ids'
      )

    );

  }

});


test('Aggregation 21 immutable groups and original dataset', async () => {

  const context = await makeContext();

  const original = JSON.stringify(

    context.getMapRecords()

  );

  const groups = build(context);

  assert.ok(Object.isFrozen(groups));

  assert.ok(Object.isFrozen(groups[0]));

  assert.ok(

    Object.isFrozen(
      groups[0].coordinates
    )

  );

  assert.ok(

    Object.isFrozen(
      groups[0].sites[0].records[0]
    )

  );

  assert.throws(() => {

    groups[0].coordinates[0] = 0;

  }, TypeError);

  const geojson =
    createAggregatedGeoJSON(groups);

  geojson.features[0]
    .geometry.coordinates[0] = 0;

  assert.notEqual(

    groups[0].coordinates[0],

    0

  );

  assert.equal(

    JSON.stringify(
      context.getMapRecords()
    ),

    original

  );

});


test('Aggregation 22 view mode preserves grouping', async () => {

  const context = await makeContext();

  const original = build(context);

  context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '3d'

  });

  assert.deepEqual(

    build(context),

    original

  );

  context.dispatch({

    type: 'SET_VIEW_MODE',

    payload: '2d'

  });

  assert.deepEqual(

    build(context),

    original

  );

});
