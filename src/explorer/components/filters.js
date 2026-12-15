/**
 * Taishan V3
 * Shared multi-dimensional filter component.
 */

const DIMENSIONS = Object.freeze([
  ['periods', '朝代'],
  ['scripts', '书体'],
  ['objectTypes', '对象类型'],
  ['contentTypes', '内容类别'],
  ['regions', '研究区域'],
  ['coordGrades', '坐标等级']
]);

export function toggleChoice(values, value) {
  return values.includes(value)
    ? values.filter(item => item !== value)
    : [...values, value];
}

export function parseElevationRange(min, max) {

  if (min === '' && max === '') {
    return null;
  }

  if (
    String(min).trim() === '' ||
    String(max).trim() === ''
  ) {
    throw new RangeError('请输入完整的高程范围。');
  }

  const lower = Number(min);
  const upper = Number(max);

  if (
    !Number.isFinite(lower) ||
    !Number.isFinite(upper) ||
    lower > upper
  ) {
    throw new RangeError('请输入有效的高程范围。');
  }

  return [lower, upper];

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
    'button', text, className
  );

  node.type = 'button';
  node.addEventListener('click', handler);

  return node;

}

export function mountFilters(container, context) {

  if (!container) {
    throw new TypeError('Missing filter container');
  }

  container.replaceChildren();

  container.classList.remove('pending-section');
  container.classList.add('filter-component');

  const heading = element(
    'div', undefined, 'filter-heading'
  );

  const title = element('h3', '多维共享筛选');

  const error = element(
    'p', '', 'filter-error'
  );

  error.setAttribute('role', 'alert');
  error.hidden = true;

  function showError(message = '') {

    error.textContent = message;
    error.hidden = !message;

  }

  function dispatch(type, payload) {

    try {

      showError();

      context.dispatch({
        type,
        payload
      });

      return true;

    } catch (cause) {

      showError(cause.message);

      return false;

    }

  }

  function patch(filters) {

    return dispatch(
      'SET_FILTERS',
      filters
    );

  }

  const reset = button(
    '重置',
    () => dispatch('RESET_FILTERS'),
    'filter-reset'
  );

  heading.append(title, reset);

  const searchLabel = element(
    'label', '关键词'
  );

  searchLabel.htmlFor = 'explorer-search';

  const search = element('input');

  search.id = 'explorer-search';
  search.type = 'search';
  search.placeholder = '名称、编号或参照景点';
  search.autocomplete = 'off';

  let composing = false;

  search.addEventListener(
    'compositionstart',
    () => { composing = true; }
  );

  search.addEventListener(
    'compositionend',
    () => {

      composing = false;

      patch({
        search: search.value
      });

    }
  );

  search.addEventListener(
    'input',
    () => {

      if (!composing) {

        patch({
          search: search.value
        });

      }

    }
  );

  const groups = element(
    'div', undefined, 'filter-groups'
  );

  const groupNodes = new Map();

  for (const [key, label] of DIMENSIONS) {

    const details = element(
      'details', undefined, 'filter-group'
    );

    details.open = key === 'periods';

    const summary = element(
      'summary', label
    );

    const options = element(
      'div', undefined, 'filter-options'
    );

    details.append(summary, options);
    groups.append(details);

    groupNodes.set(key, {
      summary,
      options,
      label,
      signature: null
    });

  }

  const elevationLabel = element(
    'label', '可靠参照高程（米）'
  );

  elevationLabel.htmlFor = 'explorer-elevation-min';

  const elevation = element(
    'div', undefined, 'filter-elevation'
  );

  const min = element('input');
  const max = element('input');

  min.id = 'explorer-elevation-min';
  max.id = 'explorer-elevation-max';

  for (const field of [min, max]) {

    field.type = 'number';
    field.step = 'any';

  }

  min.placeholder = '最低';
  max.placeholder = '最高';

  min.setAttribute(
    'aria-label', '最低参照高程'
  );

  max.setAttribute(
    'aria-label', '最高参照高程'
  );

  elevation.append(min, max);

  const apply = button(
    '应用高程筛选',
    () => {

      try {

        patch({
          elevationRange: parseElevationRange(
            min.value, max.value
          )
        });

      } catch (cause) {

        showError(cause.message);

      }

    },
    'filter-apply'
  );

  const note = element(
    'p',
    '仅使用可靠景点参照高程，非碑刻单体实测海拔。',
    'filter-note'
  );

  const themeNote = element(
    'p',
    '文化主题正在审核，本阶段暂不开放主题筛选。',
    'filter-note'
  );

  const activeTitle = element(
    'h4', '已选条件'
  );

  const active = element(
    'div', undefined, 'active-filters'
  );

  const result = element(
    'p', '', 'filter-result'
  );

  result.setAttribute(
    'aria-live', 'polite'
  );

  container.append(
    heading,
    searchLabel,
    search,
    groups,
    elevationLabel,
    elevation,
    apply,
    note,
    themeNote,
    error,
    activeTitle,
    active,
    result
  );

  let previousRange = undefined;
  let previousScope = undefined;

  function render() {

    const state = context.getState();
    const filters = state.filters;
    const options = context.getFilterOptions();

    if (!composing &&
        search.value !== filters.search) {

      search.value = filters.search;

    }

    for (const [key, group] of groupNodes) {

      const selected = filters[key];

      // Preserve selected options even when the
      // research scope changes.

      const values = [...new Set([
        ...options[key],
        ...selected
      ])];

      const signature = JSON.stringify([
        values, selected
      ]);

      group.summary.textContent =
        group.label +
        (selected.length
          ? ` (${selected.length})`
          : '');

      if (group.signature !== signature) {

        group.signature = signature;

        const nodes = values.map(value => {

          const checked = selected.includes(value);

          const item = button(
            value,
            () => {

              const current =
                context.getState().filters[key];

              patch({
                [key]: toggleChoice(
                  current, value
                )
              });

            },
            'filter-chip'
          );

          item.classList.toggle(
            'active', checked
          );

          item.setAttribute(
            'aria-pressed', String(checked)
          );

          return item;

        });

        group.options.replaceChildren(...nodes);

        if (!nodes.length) {

          group.options.append(
            element('small', '暂无可用分类')
          );

        }

      }

    }

    const range = filters.elevationRange;

    const rangeKey = JSON.stringify(range);

    if (
      previousRange !== rangeKey ||
      previousScope !== state.datasetScope
    ) {

      min.value = range?.[0] ?? '';
      max.value = range?.[1] ?? '';

      previousRange = rangeKey;
      previousScope = state.datasetScope;

    }

    const tags = [];

    if (filters.search) {

      tags.push(button(
        `搜索：${filters.search} ×`,
        () => patch({ search: '' }),
        'active-filter'
      ));

    }

    for (const [key, label] of DIMENSIONS) {

      for (const value of filters[key]) {

        tags.push(button(
          `${label}：${value} ×`,
          () => patch({
            [key]: context.getState()
              .filters[key]
              .filter(item => item !== value)
          }),
          'active-filter'
        ));

      }

    }

    if (range !== null) {

      tags.push(button(
        `高程：${range[0]}—${range[1]} m ×`,
        () => patch({
          elevationRange: null
        }),
        'active-filter'
      ));

    }

    active.replaceChildren(...tags);

    if (!tags.length) {

      active.append(
        element('small', '尚未设置筛选条件')
      );

    }

    result.textContent =
      `当前筛选结果：` +
      `${context.getFilteredRecords().length} 条`;

  }

  reset.addEventListener('click', () => {

    const range =
      context.getState().filters.elevationRange;

    min.value = range?.[0] ?? '';
    max.value = range?.[1] ?? '';

  });

  render();

  return Object.freeze({ render });

}
