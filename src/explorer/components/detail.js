/**
 * Taishan Cultural Explorer V3
 * D10-C Cultural Archive and Reference Site Detail
 *
 * Local preview only.
 * No unapproved themes or media are rendered.
 */

import {
  isStoneMapEligible,
  hasReliableReferenceElevation,
  hasValidCoordinates
} from '../../core/dataPolicy.js';


export function displayValue(value, fallback = '未详') {

  if (
    value === null ||
    value === undefined ||
    String(value).trim() === ''
  ) {
    return fallback;
  }

  return String(value);

}


export function describeRecordSpatial(record, site) {

  const mapped = isStoneMapEligible(
    record,
    site
  );

  const reliable = hasReliableReferenceElevation(
    record,
    site
  );

  const coordinates = Boolean(
    site && hasValidCoordinates(site)
  );

  return Object.freeze({

    mapped,

    reliable,

    coordinates,

    siteName: site
      ? displayValue(
          site.standard_name || site.name
        )
      : '暂无参照景点关联',

    longitude: coordinates
      ? site.lon
      : null,

    latitude: coordinates
      ? site.lat
      : null,

    elevation: reliable
      ? site.elevation_m
      : null,

    coordinateNotice:
      '景点参照坐标，不代表碑刻单体精确位置。',

    elevationNotice:
      '参照高程来自 DSM，不代表碑刻单体实测高程。'

  });

}


export function createArchiveRequestGate() {

  let generation = 0;

  return Object.freeze({

    begin() {
      generation++;
      return generation;
    },

    isCurrent(token) {
      return token === generation;
    },

    invalidate() {
      generation++;
    }

  });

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


function fieldTable(fields) {

  const table = element(
    'dl',
    undefined,
    'archive-fields'
  );

  for (const [label, value] of fields) {

    table.append(

      element('dt', label),

      element(
        'dd',
        displayValue(value)
      )

    );

  }

  return table;

}


function textSection(title, value) {

  const section = element(
    'section',
    undefined,
    'archive-text-section'
  );

  section.append(

    element('h4', title),

    element(
      'p',
      displayValue(
        value,
        '暂无相关文字资料。'
      )
    )

  );

  return section;

}


function createTag(text) {

  return element(
    'span',
    text,
    'archive-tag'
  );

}


export function mountDetail(container, context) {

  if (!container) {

    throw new TypeError(
      'Missing archive container'
    );

  }

  container.replaceChildren();

  container.classList.remove(
    'pending-section'
  );

  container.classList.add(
    'archive-component'
  );

  const gate = createArchiveRequestGate();

  let renderedSourceId = undefined;

  let relatedSignature = null;

  let recordRenderCount = 0;

  let cultureStatus = 'idle';

  const selectionNotice = element(
    'p',
    '',
    'archive-notice'
  );

  selectionNotice.hidden = true;

  const operationError = element(
    'p',
    '',
    'archive-error'
  );

  operationError.hidden = true;

  operationError.setAttribute(
    'role',
    'alert'
  );

  const recordPanel = element(
    'section',
    undefined,
    'archive-record'
  );

  const sitePanel = element(
    'section',
    undefined,
    'archive-site'
  );

  container.append(
    selectionNotice,
    operationError,
    recordPanel,
    sitePanel
  );


  function dispatch(type, payload) {

    try {

      operationError.hidden = true;

      context.dispatch({
        type,
        payload
      });

    } catch (error) {

      operationError.textContent =
        error.message;

      operationError.hidden = false;

    }

  }


  async function renderRecord(force = false) {

    const record =
      context.getSelectedRecord();

    const sourceId =
      record?.source_id ?? null;

    if (
      !force &&
      renderedSourceId === sourceId
    ) {

      return;

    }

    renderedSourceId = sourceId;

    recordRenderCount++;

    const token = gate.begin();

    cultureStatus = 'idle';

    recordPanel.replaceChildren();

    if (!record) {

      recordPanel.append(

        element(
          'div',
          'CULTURAL ARCHIVE',
          'archive-kicker'
        ),

        element(
          'h3',
          '一石一故事',
          'archive-title'
        ),

        element(
          'p',
          '请选择左侧碑刻目录中的一条记录，阅读其文化档案与参照位置。',
          'archive-muted'
        )

      );

      return;

    }

    const site = context.getSite(
      record.site_id
    );

    const spatial = describeRecordSpatial(
      record,
      site
    );

    const heading = element(
      'div',
      undefined,
      'archive-record-heading'
    );

    const identity = element(
      'div',
      undefined,
      'archive-kicker'
    );

    identity.textContent = record.source_id;

    const title = element(
      'h3',
      record.name,
      'archive-title'
    );

    const tags = element(
      'div',
      undefined,
      'archive-tags'
    );

    tags.append(

      createTag(
        displayValue(record.dynasty)
      ),

      createTag(
        displayValue(record.object_type)
      ),

      createTag(
        `坐标等级 ${displayValue(record.coord_grade)}`
      )

    );

    if (
      context.isExtantCandidate(sourceId)
    ) {

      tags.append(
        createTag('现存原刻候选')
      );

    }

    if (record.review_required) {

      tags.append(
        createTag('空间资料待复核')
      );

    }

    heading.append(
      identity,
      title,
      tags
    );

    recordPanel.append(

      heading,

      element(
        'h4',
        '基本档案',
        'archive-subheading'
      ),

      fieldTable([

        [
          '永久碑刻编号',
          displayValue(
            record.inscription_id,
            '尚未分配'
          )
        ],

        ['来源编号', record.source_id],

        ['朝代', record.dynasty],

        ['书体', record.script],

        ['对象类型', record.object_type],

        ['内容类别', record.content_type],

        ['原始纪年', record.date_raw],

        ['研究区域', record.study_region]

      ]),

      element(
        'h4',
        '空间参照信息',
        'archive-subheading'
      ),

      fieldTable([

        ['关联景点', spatial.siteName],

        ['景点编号', record.site_id],

        ['碑刻关联坐标等级', record.coord_grade],

        [
          '石刻地图资格',
          spatial.mapped
            ? '符合当前地图纳入规则'
            : '未纳入石刻地图'
        ],

        [
          '可靠参照高程',
          spatial.reliable
            ? `${spatial.elevation} m`
            : '不可用于可靠高程分析'
        ],

        [
          '空间复核',
          record.review_required
            ? '待复核'
            : '未标记待复核'
        ],

        ['复核说明', record.review_reason]

      ]),

      element(
        'p',
        spatial.coordinateNotice +
          spatial.elevationNotice,
        'archive-muted'
      )

    );

    const culturePanel = element(
      'div',
      undefined,
      'archive-culture'
    );

    culturePanel.setAttribute(
      'aria-live',
      'polite'
    );

    recordPanel.append(

      element(
        'h4',
        '文字与历史资料',
        'archive-subheading'
      ),

      culturePanel

    );

    if (!record.has_culture) {

      cultureStatus = 'unavailable';

      culturePanel.textContent =
        '当前记录暂无 D10-A 文化增补资料。';

      return;

    }

    cultureStatus = 'loading';

    culturePanel.textContent =
      '正在校验并加载文化档案……';

    try {

      const culture =
        await context.getCulture(sourceId);

      // A slow previous request must not overwrite
      // a more recently selected record.

      if (!gate.isCurrent(token)) {

        return;

      }

      if (!culture) {

        cultureStatus = 'unavailable';

        culturePanel.textContent =
          '当前记录暂无文化增补资料。';

        return;

      }

      culturePanel.replaceChildren(

        textSection(
          '整理原文',
          culture.original_text
        ),

        textSection(
          '官网录文',
          culture.transcription
        ),

        textSection(
          '整理者现代释读',
          culture.interpretation
        ),

        textSection(
          '历史背景',
          culture.historical_background
        ),

        fieldTable([

          [
            '文字审核状态',
            culture.review_status
          ],

          [
            '来源证据编号',
            culture.evidence_source_id
          ],

          [
            'D8 纪年差异标记',
            culture.date_conflict_d8
          ]

        ]),

        element(
          'p',
          '本地研究资料，尚未获得公开发布确认。',
          'archive-muted'
        )

      );

      cultureStatus = 'loaded';

    } catch (error) {

      if (!gate.isCurrent(token)) {

        return;

      }

      cultureStatus = 'error';

      culturePanel.replaceChildren(

        element(
          'p',
          `文化档案加载失败：${error.message}`,
          'archive-error'
        ),

        button(
          '重试文化档案',
          () => renderRecord(true),
          'archive-retry'
        )

      );

    }

  }


  function renderSite() {

    const site = context.getSelectedSite();

    const state = context.getState();

    const rows = site
      ? context.getSiteRecords(site.site_id)
      : [];

    const signature = JSON.stringify([

      site?.site_id ?? null,

      state.selectedSourceId,

      rows.map(row => row.source_id)

    ]);

    if (signature === relatedSignature) {

      return;

    }

    relatedSignature = signature;

    sitePanel.replaceChildren(

      element(
        'h4',
        '参照景点与关联碑刻',
        'archive-subheading'
      )

    );

    if (!site) {

      sitePanel.append(

        element(
          'p',
          '当前尚未选择有效的参照景点。',
          'archive-muted'
        )

      );

      return;

    }

    const validCoordinates =
      hasValidCoordinates(site);

    const reliableSite =
      site.reliable_for_elevation === true &&
      Number.isFinite(site.elevation_m);

    sitePanel.append(

      element(
        'h3',
        site.standard_name || site.name,
        'archive-site-name'
      ),

      fieldTable([

        ['景点编号', site.site_id],

        ['景点坐标等级', site.coord_grade],

        ['坐标质量', site.coord_quality],

        [
          '代理参照点',
          site.proxy_point ? '是' : '否'
        ],

        [
          '参照经度',
          validCoordinates
            ? site.lon
            : '无有效坐标'
        ],

        [
          '参照纬度',
          validCoordinates
            ? site.lat
            : '无有效坐标'
        ],

        [
          '景点参照高程',
          reliableSite
            ? `${site.elevation_m} m`
            : '不可用于可靠高程分析'
        ],

        ['垂直基准', site.vertical_datum],

        ['当前筛选范围关联记录', rows.length]

      ]),

      element(
        'p',
        '景点具备可靠参照高程，不等于每一条关联碑刻均具备可靠高程分析资格。',
        'archive-muted'
      ),

      element(
        'p',
        `当前筛选范围共有 ${rows.length} 条关联碑刻。`,
        'archive-related-count'
      )

    );

    const related = element(
      'div',
      undefined,
      'archive-related-list'
    );

    for (const row of rows) {

      const active =
        row.source_id === state.selectedSourceId;

      const item = button(

        '',

        () => dispatch(
          'SELECT_SOURCE',
          row.source_id
        ),

        'archive-related-record'

      );

      item.dataset.sourceId =
        row.source_id;

      item.classList.toggle(
        'active',
        active
      );

      item.setAttribute(
        'aria-pressed',
        String(active)
      );

      item.append(

        element('strong', row.name),

        element(
          'span',
          `${displayValue(row.dynasty)} · ${row.source_id}`
        )

      );

      related.append(item);

    }

    if (rows.length === 0) {

      related.append(

        element(
          'p',
          '该景点在当前筛选条件下没有关联记录。',
          'archive-muted'
        )

      );

    }

    sitePanel.append(related);

  }


  function render() {

    const selected =
      context.getSelectedRecord();

    const outsideResults =
      selected !== null &&
      !context.getFilteredRecords().some(
        row =>
          row.source_id === selected.source_id
      );

    selectionNotice.hidden =
      !outsideResults;

    selectionNotice.textContent =
      outsideResults
        ? '当前档案不属于筛选结果，已保留原有选择状态。'
        : '';

    const pending = renderRecord();

    renderSite();

    return pending;

  }


  function getRenderState() {

    return Object.freeze({

      renderedSourceId,

      recordRenderCount,

      cultureStatus

    });

  }

  render();

  return Object.freeze({

    render,

    getRenderState

  });

}
