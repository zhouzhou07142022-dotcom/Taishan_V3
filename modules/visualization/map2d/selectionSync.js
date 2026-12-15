/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.9.4
 *
 * Coordination between shared business identity
 * and local coordinate group inspection.
 */

import {
  resolveSelectionGroup
} from './selectionHighlight.js';

export function selectionSnapshot(state) {

  return Object.freeze({

    scope: state.datasetScope,

    sourceId: state.selectedSourceId ?? null,

    siteId: state.selectedSiteId ?? null

  });

}

export function sameSelection(a, b) {

  return Boolean(

    a && b &&

    a.scope === b.scope &&

    a.sourceId === b.sourceId &&

    a.siteId === b.siteId

  );

}

export function createRenderGuard() {

  let revision = 0;

  return Object.freeze({

    begin() {

      const current = ++revision;

      return () => current === revision;

    },

    invalidate() {

      revision++;

    }

  });

}

export function memberPageForSource(
  group,
  siteId,
  sourceId,
  pageSize = 15
) {

  if (
    !Number.isSafeInteger(pageSize) ||
    pageSize < 1
  ) {

    throw new TypeError('Invalid page size');

  }

  const site = group?.sites.find(
    item => item.site_id === siteId
  );

  if (!site || sourceId == null) {

    return 1;

  }

  const index = site.records.findIndex(
    record => record.source_id === sourceId
  );

  return index < 0
    ? 1
    : Math.floor(index / pageSize) + 1;

}

export function clampMemberPage(
  group,
  siteId,
  page,
  size = 15
) {

  if (
    !Number.isSafeInteger(size) ||
    size < 1
  ) {

    throw new TypeError('Invalid page size');

  }

  const site = group?.sites.find(
    item => item.site_id === siteId
  );

  const pages = Math.max(

    1,

    Math.ceil(
      (site?.records.length ?? 0) / size
    )

  );

  return Math.max(

    1,

    Math.min(

      Number.isSafeInteger(page) ? page : 1,

      pages

    )

  );

}

/**
 * Pure reconciliation decision.
 * Never dispatches shared selection events.
 */
export function reconcileInspection({

  previous,

  state,

  inspectedGroupId,

  index

}) {

  const current = selectionSnapshot(state);

  const decision = (action, fields = {}) =>
    Object.freeze({

      action,

      snapshot: current,

      ...fields

    });

  // Scope changes invalidate old local inspection,
  // even if an identical coordinate exists.
  if (
    previous &&
    previous.scope !== current.scope
  ) {

    return decision('clear');

  }

  if (state.viewMode !== '2d') {

    return decision('defer');

  }

  // Do not forcibly open a closed panel.
  if (!inspectedGroupId) {

    return decision('keep');

  }

  const inspected = index?.getGroup(
    inspectedGroupId
  );

  // Same identity: keep manual local browsing,
  // provided the coordinate group still exists.
  if (sameSelection(previous, current)) {

    return decision(
      inspected ? 'keep' : 'clear'
    );

  }

  // Explicit shared selection clearing.
  if (
    current.sourceId === null &&
    current.siteId === null
  ) {

    if (
      previous?.sourceId != null ||
      previous?.siteId != null
    ) {

      return decision('clear');

    }

    return decision(
      inspected ? 'keep' : 'clear'
    );

  }

  const group = resolveSelectionGroup(
    state,
    index
  );

  // A missing source must not fall back to
  // another inscription at the same site.
  if (!group) {

    return decision('clear');

  }

  const siteId = group.site_ids.includes(
    current.siteId
  ) ? current.siteId : null;

  return decision('follow', {

    groupId: group.group_id,

    siteId,

    page: memberPageForSource(

      group,

      siteId,

      current.sourceId

    )

  });

}
