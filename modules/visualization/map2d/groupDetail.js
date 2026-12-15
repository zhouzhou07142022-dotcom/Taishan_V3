import {
  getSiteMembers,
  paginateMembers
} from './groupSelection.js';

/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.9.1
 *
 * Coordinate group inspection.
 * Does not modify shared record selection.
 */

import {
  describeGroupQuality
} from './quality.js';

import {
  LAYER_IDS
} from './layers.js';


export function createGroupDetailModel(group) {

  if (!group) {
    return null;
  }

  const quality = describeGroupQuality(group);

  return Object.freeze({

    groupId: group.group_id,

    coordinates: Object.freeze([
      ...group.coordinates
    ]),

    records: group.record_count,

    sites: group.site_count,

    qualityClass: quality.quality_class,

    reviewRecords: group.review_required_count,

    reliableElevation:
      group.reliable_elevation_count,

    siteDetails: Object.freeze(

      group.sites.map(site => Object.freeze({

        siteId: site.site_id,

        name: site.site_name,

        records: site.record_count,

        grade: site.site_coord_grade

      }))

    )

  });

}


export function createGroupInspector() {

  let selectedGroupId = null;

  let model = null;

  return Object.freeze({

    select(id, index) {

      const group = index?.getGroup(id);

      selectedGroupId = group
        ? group.group_id
        : null;

      model = createGroupDetailModel(group);

      return model;

    },

    sync(index) {

      if (selectedGroupId === null) {

        return null;

      }

      const group = index?.getGroup(
        selectedGroupId
      );

      if (!group) {

        selectedGroupId = null;

        model = null;

      } else {

        model = createGroupDetailModel(group);

      }

      return model;

    },

    clear() {

      selectedGroupId = null;

      model = null;

    },

    getSelectedGroupId() {

      return selectedGroupId;

    },

    getModel() {

      return model;

    }

  });

}


export function resolveGroupClick(event, index) {

  for (const feature of event?.features ?? []) {

    const id = feature.properties?.group_id;

    if (typeof id !== 'string') {
      continue;
    }

    const group = index?.getGroup(id);

    if (group) {

      return group.group_id;

    }

  }

  return null;

}


export function bindGroupClicks(
  map,
  getIndex,
  onSelect
) {

  let active = true;

  function handleClick(event) {

    if (!active) {
      return;
    }

    const id = resolveGroupClick(
      event,
      getIndex()
    );

    if (id !== null) {

      onSelect(id);

    }

  }

  map.on(
    'click',
    LAYER_IDS.thematicLayer,
    handleClick
  );

  return function unbind() {

    if (!active) {
      return;
    }

    active = false;

    map.off(
      'click',
      LAYER_IDS.thematicLayer,
      handleClick
    );

  };

}


const GRADE_LABELS = Object.freeze({

  A: 'A级',

  B: 'B级',

  C: 'C级',

  D: 'D级',

  MIXED: '混合等级',

  UNKNOWN: '等级未知'

});


function node(doc, tag, className, value) {

  const el = doc.createElement(tag);

  if (className) {
    el.className = className;
  }

  if (value !== undefined) {
    el.textContent = String(value);
  }

  return el;

}


export function renderGroupDetail(
  container,
  model,
  onClose,
  doc = globalThis.document,
  options = null
) {

  container.replaceChildren();

  container.hidden = !model;

  if (!model) {
    return;
  }

  const header = node(
    doc,
    'div',
    'group-detail-header'
  );

  const title = node(
    doc,
    'h3',
    '',
    '坐标组详情'
  );

  const close = node(
    doc,
    'button',
    'group-detail-close',
    '关闭'
  );

  close.type = 'button';

  close.setAttribute(
    'aria-label',
    '关闭坐标组详情'
  );

  close.addEventListener(
    'click',
    onClose
  );

  header.append(title, close);

  const coordinate = node(
    doc,
    'p',
    'group-detail-coordinate',
    `参照经纬度：${model.coordinates.join(', ')}`
  );

  const quality = node(
    doc,
    'p',
    'group-detail-quality',
    `碑刻关联坐标等级：${GRADE_LABELS[model.qualityClass]}`
  );

  const metrics = node(
    doc,
    'div',
    'group-detail-metrics'
  );

  for (const [label, value] of [

    ['关联碑刻', model.records],

    ['关联景点', model.sites],

    ['待复核成员', model.reviewRecords],

    ['可靠参照高程', model.reliableElevation]

  ]) {

    const item = node(
      doc,
      'div',
      'group-detail-metric'
    );

    item.append(

      node(doc, 'span', '', label),

      node(doc, 'strong', '', value)

    );

    metrics.append(item);

  }

  const heading = node(
    doc,
    'h4',
    '',
    '关联参照景点'
  );

  const list = node(
    doc,
    'div',
    'group-detail-sites'
  );

  for (const site of model.siteDetails) {

    const row = node(
      doc,
      'div',
      'group-detail-site'
    );

    const identity = node(
      doc,
      'div',
      'group-detail-site-identity'
    );

    identity.append(

      node(doc, 'strong', '', site.name),

      node(doc, 'small', '', site.siteId)

    );

    if (options) {

      const select = node(
        doc,
        'button',
        'group-member-site-button',
        '选择景点'
      );

      select.type = 'button';

      select.setAttribute(
        'aria-label',
        `选择景点：${site.name}`
      );

      select.setAttribute(
        'aria-pressed',
        String(options.siteId === site.siteId)
      );

      select.addEventListener('click', () => {
        options.onSite(site.siteId);
      });

      identity.append(

        node(
          doc,
          'small',
          '',
          `景点坐标等级：${site.grade ?? '未知'}`
        ),

        select

      );

    }

    row.append(

      identity,

      node(
        doc,
        'span',
        'group-detail-site-count',
        `${site.records} 条`
      )

    );

    list.append(row);

  }

  /* D10-C STEP 10.9.2 MEMBER SELECTION */

  const members = node(
    doc,
    'section',
    'group-member-list'
  );

  if (options && options.siteId) {

    const records = getSiteMembers(
      options.group,
      options.siteId
    );

    const page = paginateMembers(
      records,
      options.page,
      15
    );

    members.append(

      node(
        doc,
        'h4',
        '',
        `景点关联碑刻（${page.total}条）`
      )

    );

    for (const record of page.items) {

      const name = options.getName(record.source_id);

      const button = node(
        doc,
        'button',
        'group-member-record-button'
      );

      button.type = 'button';

      button.setAttribute(
        'aria-pressed',
        String(
          options.sourceId === record.source_id
        )
      );

      button.append(

        node(
          doc,
          'strong',
          '',
          name || record.source_id
        ),

        node(
          doc,
          'small',
          '',
          record.source_id
        )

      );

      button.addEventListener('click', () => {
        options.onSource(record.source_id);
      });

      members.append(button);

    }

    const controls = node(
      doc,
      'div',
      'group-member-pagination'
    );

    const prev = node(
      doc, 'button', '', '上一页'
    );

    const next = node(
      doc, 'button', '', '下一页'
    );

    prev.type = 'button';
    next.type = 'button';

    prev.disabled = page.page === 1;
    next.disabled = page.page === page.pages;

    prev.addEventListener('click', () => {
      options.onPage(page.page - 1);
    });

    next.addEventListener('click', () => {
      options.onPage(page.page + 1);
    });

    controls.append(

      prev,

      node(
        doc,
        'span',
        '',
        `${page.page} / ${page.pages}`
      ),

      next

    );

    members.append(controls);

  }

  const note = node(
    doc,
    'p',
    'group-detail-note',
    '以上为当前筛选范围内的关联记录。' +
    '参照坐标不代表碑刻单体实测位置。' +
    '待复核标记不等同于已确认错误。'
  );

  container.append(

    header,

    coordinate,

    quality,

    metrics,

    heading,

    list,

    members,

    note

  );

}
