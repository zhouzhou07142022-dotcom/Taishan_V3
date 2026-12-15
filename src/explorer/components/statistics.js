/**
 * Shared statistics component.
 *
 * All displayed numbers are derived from dataContext.
 * No research totals are hardcoded in the UI.
 */

const METRICS = Object.freeze([

  {
    key: 'catalog_records',
    label: '目录记录',
    english: 'Catalog records'
  },

  {
    key: 'stone_mapped',
    label: '石刻地图资格',
    english: 'Map eligible'
  },

  {
    key: 'reliable_elevation',
    label: '可靠参照高程',
    english: 'Reference elevation'
  },

  {
    key: 'mapped_sites',
    label: '关联景点',
    english: 'Reference sites'
  },

  {
    key: 'coordinate_groups',
    label: '唯一坐标组',
    english: 'Coordinate groups'
  },

  {
    key: 'review_required',
    label: '待复核记录',
    english: 'Review required'
  }

]);


export function renderStatistics(container, statistics) {

  if (!container ||
      typeof container.replaceChildren !== 'function') {

    throw new TypeError(
      'Invalid statistics container'
    );

  }

  const nodes = METRICS.map(metric => {

    const value = statistics[metric.key];

    if (!Number.isSafeInteger(value) || value < 0) {

      throw new TypeError(
        `Invalid statistic: ${metric.key}`
      );

    }

    const card = document.createElement('article');

    card.className = 'stat-card';

    card.dataset.metric = metric.key;

    const label = document.createElement('span');

    label.className = 'stat-label';

    label.textContent = metric.label;

    const number = document.createElement('strong');

    number.className = 'stat-value';

    number.textContent = value.toLocaleString('zh-CN');

    const english = document.createElement('small');

    english.textContent = metric.english;

    card.append(label, number, english);

    return card;

  });

  container.replaceChildren(...nodes);

}
