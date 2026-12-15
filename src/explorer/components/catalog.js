/**
 * Taishan V3
 * Shared inscription catalog component.
 *
 * Catalog membership is independent of map eligibility.
 * All record selections use source_id.
 */

const PAGE_SIZES = Object.freeze([10, 20, 50]);

const SORT_MODES = Object.freeze([
  'default',
  'name',
  'source_id'
]);

const collator = new Intl.Collator('zh-CN', {
  numeric: true
});


export function sortCatalog(rows, mode = 'default') {

  if (!Array.isArray(rows)) {
    throw new TypeError('Invalid catalog rows');
  }

  if (!SORT_MODES.includes(mode)) {
    throw new RangeError('Unknown catalog sort mode');
  }

  const result = [...rows];

  if (mode === 'default') {
    return result;
  }

  result.sort((a, b) => {

    if (mode === 'name') {

      return collator.compare(a.name, b.name) ||
        collator.compare(a.source_id, b.source_id);

    }

    return collator.compare(
      a.source_id,
      b.source_id
    );

  });

  return result;

}


export function paginateCatalog(
  rows,
  page = 1,
  pageSize = 20
) {

  if (!Array.isArray(rows)) {
    throw new TypeError('Invalid catalog rows');
  }

  if (!PAGE_SIZES.includes(pageSize)) {
    throw new RangeError('Invalid page size');
  }

  if (!Number.isSafeInteger(page)) {
    throw new RangeError('Invalid page number');
  }

  const total = rows.length;

  const totalPages = Math.max(
    1,
    Math.ceil(total / pageSize)
  );

  const currentPage = Math.min(
    totalPages,
    Math.max(1, page)
  );

  const start = (currentPage - 1) * pageSize;

  const end = Math.min(
    start + pageSize,
    total
  );

  return {

    items: rows.slice(start, end),

    total,

    page: currentPage,

    pageSize,

    totalPages,

    from: total === 0 ? 0 : start + 1,

    to: end,

    hasPrevious: currentPage > 1,

    hasNext: currentPage < totalPages

  };

}


export function catalogFilterSignature(state) {

  return JSON.stringify([
    state.datasetScope,
    state.filters
  ]);

}


function element(tag, text, className) {

  const node = document.createElement(tag);

  if (text !== undefined) {

    node.textContent = String(text);

  }

  if (className) {

    node.className = className;

  }

  return node;

}


function button(text, handler, className) {

  const node = element(
    'button',
    text,
    className
  );

  node.type = 'button';

  node.addEventListener(
    'click',
    handler
  );

  return node;

}


export function mountCatalog(container, context) {

  if (!container) {

    throw new TypeError(
      'Missing catalog container'
    );

  }

  container.replaceChildren();

  container.classList.remove(
    'pending-section'
  );

  container.classList.add(
    'catalog-component'
  );

  let page = 1;

  let pageSize = 20;

  let sortMode = 'default';

  let previousSignature = null;

  let previousSelected = undefined;

  let visibleIds = [];

  const heading = element(
    'div',
    undefined,
    'catalog-heading'
  );

  const title = element(
    'h3',
    '碑刻目录'
  );

  const count = element(
    'span',
    '',
    'catalog-count'
  );

  count.id = 'catalog-count';

  heading.append(title, count);


  // Sorting and page size controls.

  const toolbar = element(
    'div',
    undefined,
    'catalog-toolbar'
  );

  const sort = element('select');

  sort.setAttribute(
    'aria-label',
    '目录排序'
  );

  for (const [value, label] of [
    ['default', '默认目录顺序'],
    ['name', '按名称排序'],
    ['source_id', '按来源编号']
  ]) {

    const option = element(
      'option',
      label
    );

    option.value = value;

    sort.append(option);

  }

  const size = element('select');

  size.setAttribute(
    'aria-label',
    '每页记录数量'
  );

  for (const value of PAGE_SIZES) {

    const option = element(
      'option',
      `${value} 条/页`
    );

    option.value = String(value);

    size.append(option);

  }

  sort.value = sortMode;

  size.value = String(pageSize);

  sort.addEventListener('change', () => {

    sortMode = sort.value;

    page = 1;

    render();

  });

  size.addEventListener('change', () => {

    pageSize = Number(size.value);

    page = 1;

    render();

  });

  toolbar.append(sort, size);


  const notice = element(
    'p',
    '',
    'catalog-notice'
  );

  notice.hidden = true;

  notice.setAttribute(
    'aria-live',
    'polite'
  );

  const list = element(
    'div',
    undefined,
    'catalog-list'
  );

  list.setAttribute(
    'aria-label',
    '碑刻目录记录'
  );

  const summary = element(
    'p',
    '',
    'catalog-summary'
  );

  summary.setAttribute(
    'aria-live',
    'polite'
  );

  const pagination = element(
    'div',
    undefined,
    'catalog-pagination'
  );

  const first = button(
    '«',
    () => {

      page = 1;

      render();

    }
  );

  first.setAttribute(
    'aria-label',
    '第一页'
  );

  const previous = button(
    '‹',
    () => {

      page--;

      render();

    }
  );

  previous.setAttribute(
    'aria-label',
    '上一页'
  );

  const pageInfo = element(
    'span',
    '',
    'catalog-page-info'
  );

  const next = button(
    '›',
    () => {

      page++;

      render();

    }
  );

  next.setAttribute(
    'aria-label',
    '下一页'
  );

  const last = button(
    '»',
    () => {

      page = Math.max(
        1,
        Math.ceil(
          context.getFilteredRecords().length /
          pageSize
        )
      );

      render();

    }
  );

  last.setAttribute(
    'aria-label',
    '最后一页'
  );

  pagination.append(
    first,
    previous,
    pageInfo,
    next,
    last
  );

  container.append(
    heading,
    toolbar,
    notice,
    list,
    summary,
    pagination
  );


  function selectRecord(sourceId) {

    try {

      context.dispatch({

        type: 'SELECT_SOURCE',

        payload: sourceId

      });

    } catch (error) {

      notice.textContent =
        `记录选择失败：${error.message}`;

      notice.hidden = false;

    }

  }


  function makeRecord(record, selectedId, mappedIds) {

    const selected =
      record.source_id === selectedId;

    const item = button(

      '',

      () => selectRecord(record.source_id),

      'catalog-record'

    );

    item.dataset.sourceId =
      record.source_id;

    item.classList.toggle(
      'active',
      selected
    );

    item.setAttribute(
      'aria-pressed',
      String(selected)
    );

    const name = element(
      'strong',
      record.name,
      'catalog-record-name'
    );

    const meta = element(
      'span',
      [
        record.dynasty || '朝代未详',
        record.object_type || '类型未详'
      ].join(' · '),
      'catalog-record-meta'
    );

    const identity = element(
      'span',
      record.inscription_id === null
        ? `来源编号：${record.source_id}`
        : `碑刻编号：${record.inscription_id}`,
      'catalog-record-meta'
    );

    const site = context.getSite(
      record.site_id
    );

    const location = element(
      'span',
      site
        ? `参照景点：${site.standard_name || site.name}`
        : '暂无景点关联',
      'catalog-record-meta'
    );

    const tags = element(
      'div',
      undefined,
      'catalog-record-tags'
    );

    const grade = element(
      'span',
      `坐标等级 ${record.coord_grade || '未详'}`,
      'catalog-tag'
    );

    const eligibility = element(
      'span',
      mappedIds.has(record.source_id)
        ? '具有地图资格'
        : '未纳入石刻地图',
      'catalog-tag'
    );

    tags.append(
      grade,
      eligibility
    );

    if (record.review_required === true) {

      tags.append(

        element(
          'span',
          '待复核',
          'catalog-tag review'
        )

      );

    }

    item.append(
      name,
      meta,
      identity,
      location,
      tags
    );

    return item;

  }


  function render() {

    const state = context.getState();

    const signature =
      catalogFilterSignature(state);

    const filtersChanged =
      signature !== previousSignature;

    if (filtersChanged) {

      page = 1;

    }

    const rows = sortCatalog(
      context.getFilteredRecords(),
      sortMode
    );

    const selectedId =
      state.selectedSourceId;

    const selectedIndex = selectedId === null
      ? -1
      : rows.findIndex(
          row => row.source_id === selectedId
        );

    // When a future map component selects a record,
    // move to its page if it belongs to current results.
    // Do not silently change any active filters.

    if (
      !filtersChanged &&
      selectedId !== previousSelected &&
      selectedIndex >= 0
    ) {

      page = Math.floor(
        selectedIndex / pageSize
      ) + 1;

    }

    previousSignature = signature;

    previousSelected = selectedId;

    const result = paginateCatalog(
      rows,
      page,
      pageSize
    );

    page = result.page;

    count.textContent =
      `${result.total.toLocaleString('zh-CN')} 条`;

    const mappedIds = new Set(

      context.getMapRecords().map(
        row => row.source_id
      )

    );

    const nodes = result.items.map(
      record => makeRecord(
        record,
        selectedId,
        mappedIds
      )
    );

    if (nodes.length === 0) {

      const empty = element(
        'div',
        undefined,
        'catalog-empty'
      );

      empty.append(

        element(
          'strong',
          '未找到符合条件的碑刻'
        ),

        element(
          'p',
          '请调整关键词、研究范围或分类条件。'
        )

      );

      nodes.push(empty);

    }

    list.replaceChildren(...nodes);

    visibleIds = result.items.map(
      row => row.source_id
    );

    summary.textContent = result.total === 0
      ? '当前没有目录记录'
      : `显示 ${result.from}—${result.to} 条，共 ${result.total} 条`;

    pageInfo.textContent =
      `${result.page} / ${result.totalPages}`;

    first.disabled = !result.hasPrevious;
    previous.disabled = !result.hasPrevious;

    next.disabled = !result.hasNext;
    last.disabled = !result.hasNext;

    if (selectedId !== null && selectedIndex < 0) {

      notice.textContent =
        '当前选中碑刻不在筛选结果中，已保留选择状态。';

      notice.hidden = false;

    } else {

      notice.textContent = '';

      notice.hidden = true;

    }

  }


  function getPageState() {

    return Object.freeze({

      page,

      pageSize,

      sortMode,

      visibleIds: [...visibleIds]

    });

  }

  render();

  return Object.freeze({

    render,

    getPageState

  });

}
