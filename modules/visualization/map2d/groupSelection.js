/**
 * Taishan V3 — D10-C Step 10.9.2
 * Group member selection using the existing shared state.
 */

export function createGroupSelection(context, getGroup) {

  function selectSite(siteId) {

    const group = getGroup();

    if (!group?.site_ids.includes(siteId)) {
      return false;
    }

    context.dispatch({
      type: 'SELECT_SITE',
      payload: siteId
    });

    return true;
  }

  function selectSource(sourceId) {

    const group = getGroup();

    if (!group?.source_ids.includes(sourceId)) {
      return false;
    }

    context.dispatch({
      type: 'SELECT_SOURCE',
      payload: sourceId
    });

    return true;
  }

  return Object.freeze({
    selectSite,
    selectSource
  });
}

export function getSiteMembers(group, siteId) {

  const site = group?.sites.find(
    item => item.site_id === siteId
  );

  return Object.freeze(
    site ? [...site.records] : []
  );
}

export function paginateMembers(records, page = 1, size = 15) {

  if (!Array.isArray(records)) {
    throw new TypeError('Invalid member collection');
  }

  if (
    !Number.isSafeInteger(page) ||
    !Number.isSafeInteger(size) ||
    size < 1
  ) {
    throw new TypeError('Invalid member pagination');
  }

  const pages = Math.max(
    1, Math.ceil(records.length / size)
  );

  const current = Math.max(
    1, Math.min(page, pages)
  );

  return Object.freeze({
    page: current,
    pages,
    total: records.length,
    items: Object.freeze(
      records.slice(
        (current - 1) * size,
        current * size
      )
    )
  });
}
