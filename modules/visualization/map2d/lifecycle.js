/**
 * Taishan reference map.
 * D10-C Step 10.7.2.
 *
 * Base reference sites only.
 * Shared thematic layers arrive in Step 10.7.3.
 */



import {
  prepareReferenceFeatures,
  calculateBounds,
  calculateCenter,
  countUniquePositions
} from './geometry.js';

/* D10-C STEP 10.7.3 THEMATIC LAYERS */

import {
  spatialFilterSignature,
  setReferenceVisibility
} from './layers.js';

/* D10-C STEP 10.8.2 AGGREGATED LAYER */

import {
  buildAggregatedLayerData,
  addAggregatedLayer,
  updateAggregatedLayer,
  createSymbolLegend
} from './aggregationLayer.js';

/* D10-C STEP 10.8.3 QUALITY LEGEND */

import {
  createQualityLegend
} from './quality.js';

/* D10-C STEP 10.9.1 GROUP INSPECTION */

import {
  createGroupInspector,
  bindGroupClicks,
  renderGroupDetail
} from './groupDetail.js';

/* D10-C STEP 10.9.2 SHARED SELECTION */

import {
  createGroupSelection
} from './groupSelection.js';

/* D10-C STEP 10.9.3 REVERSE SELECTION */

import {
  createSelectionHighlighter,
  resolveSelectionGroup,
  selectionNotice
} from './selectionHighlight.js';

/* D10-C STEP 10.9.4 SELECTION SYNC */

import {
  selectionSnapshot,
  createRenderGuard,
  reconcileInspection,
  clampMemberPage
} from './selectionSync.js';


export function mountMapLifecycle(
  container,
  context,
  api,
  environment = {}
) {

  const {
    createMapEngine,
    addMapControls
  } = api;

  const loadTimeout =
    environment.loadTimeout ?? 20000;

  if (!container) {

    throw new TypeError('Missing map container');

  }

  let map = null;
  let data = null;
  let bounds = null;
  let initializing = null;
  let ready = false;

  let thematicData = null;

  let aggregation = null;

  const inspector = createGroupInspector();

  let memberSiteId = null;

  let memberPage = 1;

  const detailRenderGuard = createRenderGuard();

  let previousSharedSelection = selectionSnapshot(
    context.getState()
  );

  function currentGroup() {

    return aggregation?.index.getGroup(
      inspector.getSelectedGroupId()
    ) ?? null;

  }

  const memberSelection = createGroupSelection(
    context,
    currentGroup
  );

  let unbindGroupClicks = null;

  let highlighter = null;


  let previousFilterSignature = null;

  let referenceVisible = true;
  let generation = 0;
  let mode = '2d';

  let destroyed = false;

  let cancelLoad = null;

  let hasInitialFit = false;

  container.replaceChildren();

  container.classList.remove('map-placeholder');
  container.classList.add('map-workspace');

  const toolbar = document.createElement('div');
  toolbar.className = 'map-local-toolbar';

  const status = document.createElement('span');

  status.className = 'map-local-status';

  status.setAttribute('role', 'status');

  status.setAttribute('aria-live', 'polite');

  const reset = document.createElement('button');

  reset.type = 'button';

  reset.textContent = '复位地图范围';

  reset.disabled = true;

  const retry = document.createElement('button');

  retry.type = 'button';

  retry.textContent = '重试地图';

  retry.hidden = true;

  const referenceToggle = document.createElement('button');

  referenceToggle.type = 'button';

  referenceToggle.textContent = '隐藏基础参照层';

  referenceToggle.setAttribute(
    'aria-pressed',
    'true'
  );

  referenceToggle.disabled = true;

  toolbar.append(
    status,
    referenceToggle,
    reset,
    retry
  );

  const canvas = document.createElement('div');

  canvas.className = 'map-canvas';

  canvas.setAttribute(
    'aria-label',
    '泰山参照景点二维地图'
  );

  const terrain = document.createElement('div');

  terrain.className = 'terrain-pending';

  terrain.hidden = true;

  const heading = document.createElement('h3');

  heading.textContent = '三维地形工作区';

  const message = document.createElement('p');

  message.textContent =
    '三维地形尚未接入，本阶段仅提供真实二维参照地图。';

  terrain.append(heading, message);

  const legend = document.createElement('div');

  legend.className = 'map-local-legend';

  const thematicLegend = document.createElement('span');

  thematicLegend.className = 'thematic-legend';

  thematicLegend.textContent = '石刻同坐标聚合组（按质量着色）';

  const referenceLegend = document.createElement('span');

  referenceLegend.className = 'reference-legend';

  referenceLegend.textContent = '基础参照景点';

  const semantics = document.createElement('span');

  semantics.textContent =
    '点位为景点参照坐标，非碑刻单体精确定位。';

  const sizeLegend = document.createElement('div');

  sizeLegend.className = 'map-symbol-legend';

  const legendTitle = document.createElement('span');

  legendTitle.textContent = '关联碑刻数量：';

  sizeLegend.append(legendTitle);

  for (const item of createSymbolLegend()) {

    const entry = document.createElement('span');

    entry.className = 'map-symbol-entry';

    const symbol = document.createElement('span');

    symbol.className =
      `map-size-symbol symbol-${item.count}`;

    symbol.setAttribute('aria-hidden', 'true');

    const label = document.createElement('span');

    label.textContent = String(item.count);

    entry.append(symbol, label);

    sizeLegend.append(entry);

  }

  const qualityLegend = document.createElement('div');

  qualityLegend.className = 'map-quality-legend';

  const qualityTitle = document.createElement('span');

  qualityTitle.textContent = '坐标等级构成：';

  qualityLegend.append(qualityTitle);

  const qualityLabels = new Map();

  for (const item of createQualityLegend()) {

    const entry = document.createElement('span');

    entry.className = 'map-quality-entry';

    const symbol = document.createElement('span');

    symbol.className =
      `map-quality-symbol quality-${item.key}`;

    symbol.setAttribute('aria-hidden', 'true');

    const label = document.createElement('span');

    label.textContent = item.label;

    qualityLabels.set(item.key, {
      label,
      title: item.label
    });

    entry.append(symbol, label);

    qualityLegend.append(entry);

  }

  const reviewLegend = document.createElement('div');

  reviewLegend.className = 'map-review-legend';

  const reviewSymbol = document.createElement('span');

  reviewSymbol.className = 'map-review-symbol';

  reviewSymbol.setAttribute('aria-hidden', 'true');

  const reviewLabel = document.createElement('span');

  reviewLabel.textContent = '赭红边框：存在待复核成员';

  reviewLegend.append(reviewSymbol, reviewLabel);

  const qualityStatus = document.createElement('div');

  qualityStatus.className = 'map-quality-status';

  qualityStatus.setAttribute('role', 'status');

  legend.append(
    thematicLegend,
    referenceLegend,
    semantics,
    sizeLegend,
    qualityLegend,
    reviewLegend,
    qualityStatus
  );

  container.append(
    toolbar,
    canvas,
    terrain,
    legend
  );


  function setStatus(text, error = false) {

    status.textContent = text;

    status.classList.toggle('error', error);

    retry.hidden = !error;

  }


  const groupDetailPanel =
    document.createElement('section');

  groupDetailPanel.className =
    'map-group-detail';

  groupDetailPanel.hidden = true;

  groupDetailPanel.setAttribute(
    'aria-label',
    '地图坐标组详情'
  );

  legend.append(groupDetailPanel);

  const selectionStatus =
    document.createElement('div');

  selectionStatus.className =
    'map-selection-status';

  selectionStatus.setAttribute(
    'role',
    'status'
  );

  selectionStatus.hidden = true;

  legend.append(selectionStatus);


  function syncSelectionHighlight() {

    if (destroyed || !aggregation) {
      return;
    }

    const state = context.getState();

    // Scope changes invalidate local inspection
    // regardless of the current view mode.
    if (

      previousSharedSelection.scope !==
        state.datasetScope

    ) {

      inspector.clear();

      memberSiteId = null;

      memberPage = 1;

      previousSharedSelection =
        selectionSnapshot(state);

      refreshGroupDetail();

    }

    if (state.viewMode !== '2d') {

      detailRenderGuard.invalidate();

      selectionStatus.hidden = true;

      return;

    }

    const visibleRecords =
      context.getMapRecords();

    let eligible = true;

    if (state.selectedSourceId != null) {

      eligible = visibleRecords.some(

        record =>
          record.source_id === state.selectedSourceId

      );

    } else if (state.selectedSiteId != null) {

      eligible = visibleRecords.some(

        record =>
          record.site_id === state.selectedSiteId

      );

    }

    const index = eligible
      ? aggregation.index
      : null;

    const decision = reconcileInspection({

      previous: previousSharedSelection,

      state,

      inspectedGroupId:
        inspector.getSelectedGroupId(),

      index: aggregation.index

    });

    previousSharedSelection =
      decision.snapshot;

    if (decision.action === 'clear') {

      inspector.clear();

      memberSiteId = null;

      memberPage = 1;

      refreshGroupDetail();

    } else if (decision.action === 'follow') {

      inspector.select(

        decision.groupId,

        aggregation.index

      );

      memberSiteId = decision.siteId;

      memberPage = decision.page;

      refreshGroupDetail();

    } else if (

      decision.action === 'keep' &&

      inspector.getModel()

    ) {

      // Refresh event guards when returning to 2D.
      refreshGroupDetail();

    }

    highlighter?.sync(state, index);

    const group = resolveSelectionGroup(
      state,
      index
    );

    const notice = selectionNotice(
      state,
      group
    );

    selectionStatus.textContent = notice;

    selectionStatus.hidden = !notice;

  }


  function refreshGroupDetail() {

    const isCurrentRender = detailRenderGuard.begin();

    const group = currentGroup();

    const renderedGroupId =
      inspector.getSelectedGroupId();

    function isCurrentInteraction() {

      return (

        isCurrentRender() &&

        ready &&

        !destroyed &&

        mode === '2d' &&

        context.getState().viewMode === '2d' &&

        inspector.getSelectedGroupId() === renderedGroupId

      );

    }

    if (!group?.site_ids.includes(memberSiteId)) {

      memberSiteId = null;
      memberPage = 1;

    }

    memberPage = clampMemberPage(

      group,

      memberSiteId,

      memberPage

    );

    renderGroupDetail(

      groupDetailPanel,

      inspector.getModel(),

      () => {

        if (!isCurrentInteraction()) {
          return;
        }

        inspector.clear();

        memberSiteId = null;
        memberPage = 1;

        refreshGroupDetail();

      },

      globalThis.document,

      {

        group,

        siteId: memberSiteId,

        page: memberPage,

        sourceId:
          context.getState().selectedSourceId,

        getName(sourceId) {

          const record = context.getRecord(sourceId);

          return record?.name ||
            record?.title ||
            sourceId;

        },

        onSite(siteId) {

          if (!isCurrentInteraction()) {
            return;
          }

          if (!currentGroup()?.site_ids.includes(siteId)) {
            return;
          }

          memberSiteId = siteId;
          memberPage = 1;

          memberSelection.selectSite(siteId);

          refreshGroupDetail();

        },

        onSource(sourceId) {

          if (!isCurrentInteraction()) {
            return;
          }

          const site = currentGroup()?.sites.find(

            item => item.site_id === memberSiteId

          );

          if (!site?.records.some(

            record => record.source_id === sourceId

          )) {

            return;

          }

          memberSelection.selectSource(sourceId);

          refreshGroupDetail();

        },

        onPage(page) {

          if (!isCurrentInteraction()) {
            return;
          }

          memberPage = clampMemberPage(

            currentGroup(),

            memberSiteId,

            page

          );

          refreshGroupDetail();

        }

      }

    );

  }


  function selectCoordinateGroup(id) {

    if (!ready || destroyed || mode !== '2d') {

      return null;

    }

    const previous = inspector.getSelectedGroupId();

    const model = inspector.select(
      id,
      aggregation?.index
    );

    if (previous !== inspector.getSelectedGroupId()) {

      memberSiteId = null;
      memberPage = 1;

    }

    refreshGroupDetail();

    return model;

  }


  function refreshThematicStatus() {

    const summary = aggregation.summary;

    const quality = aggregation.qualitySummary;

    for (const [key, item] of qualityLabels) {

      item.label.textContent =
        `${item.title} (${quality.groupClasses[key]})`;

    }

    qualityStatus.textContent =

      `${quality.reviewGroups} 个坐标组包含待复核成员` +

      ` · ${quality.reviewRecords} 条地图成员待复核` +

      ` · ${quality.reliableElevation} 条具有可靠参照高程`;

    setStatus(

      `${summary.records} 条地图资格记录` +

      ` · ${summary.sites} 个关联景点` +

      ` · ${summary.coordinateGroups} 组唯一坐标`

    );

  }


  function refreshThematicLayer() {

    if (!map || !ready) {
      return;
    }

    const signature = spatialFilterSignature(
      context.getState()
    );

    if (signature === previousFilterSignature) {
      return;
    }

    const next = buildAggregatedLayerData(
      context
    );

    updateAggregatedLayer(
      map,
      next.geojson
    );

    const state = context.getState();
    const previouslySelected = resolveSelectionGroup(
      state, aggregation?.index
    );
    const nextSelected = resolveSelectionGroup(state, next.index);

    // Close an inspection of the selected group when its selected
    // member disappears, even if other members remain visible.
    if (previouslySelected &&
        inspector.getSelectedGroupId() === previouslySelected.group_id &&
        !nextSelected) {
      inspector.clear();
      memberSiteId = null;
      memberPage = 1;
    }

    aggregation = next;
    thematicData = next.geojson;
    inspector.sync(aggregation.index);
    refreshGroupDetail();

    previousFilterSignature = signature;

    refreshThematicStatus();

  }


  referenceToggle.addEventListener('click', () => {

    if (!map || !ready) {
      return;
    }

    const next = !referenceVisible;

    setReferenceVisibility(map, next);

    referenceVisible = next;

    referenceToggle.textContent = next
      ? '隐藏基础参照层'
      : '显示基础参照层';

    referenceToggle.setAttribute(
      'aria-pressed',
      String(next)
    );

    referenceLegend.hidden = !next;

  });


  function resetBounds() {

    if (!map || !ready || !bounds) {
      return;
    }

    map.fitBounds(bounds, {

      padding: 45,

      maxZoom: 14,

      duration: 0

    });

  }


  reset.addEventListener('click', resetBounds);


  function removeMap() {

    detailRenderGuard.invalidate();

    memberSiteId = null;

    memberPage = 1;

    highlighter?.dispose();

    highlighter = null;

    selectionStatus.textContent = '';

    selectionStatus.hidden = true;

    unbindGroupClicks?.();

    unbindGroupClicks = null;

    inspector.clear();

    refreshGroupDetail();

    if (cancelLoad) {

      cancelLoad();

    }

    hasInitialFit = false;

    ready = false;

    thematicData = null;

    aggregation = null;

    previousFilterSignature = null;

    referenceToggle.disabled = true;

    reset.disabled = true;

    if (map) {

      const oldMap = map;

      map = null;

      oldMap.remove();

    }

    canvas.replaceChildren();

  }


  function waitForLoad(instance) {

    return new Promise((resolve, reject) => {

      let timer;

      function cleanup() {

        clearTimeout(timer);

        if (cancelLoad === cancel) {

          cancelLoad = null;

        }

        instance.off('load', onLoad);

        instance.off('error', onError);

      }

      function onLoad() {

        cleanup();

        resolve();

      }

      function onError(event) {

        cleanup();

        reject(
          event.error ||
          new Error('Map initialization failed')
        );

      }

      function cancel() {

        cleanup();

        reject(
          new Error('Map initialization cancelled')
        );

      }

      cancelLoad = cancel;

      timer = setTimeout(() => {

        cleanup();

        reject(
          new Error('Map initialization timeout')
        );

      }, loadTimeout);

      instance.on('load', onLoad);

      instance.on('error', onError);

    });

  }


  async function initialize() {

    if (destroyed) {
      return;
    }

    if (ready) {
      return;
    }

    if (initializing) {
      return initializing;
    }

    const token = ++generation;

    setStatus('正在加载真实参照景点……');

    retry.hidden = true;

    initializing = (async () => {

      try {

        const geojson = await context.loadGeoJSON();

        if (token !== generation) {
          return;
        }

        data = prepareReferenceFeatures(geojson);

        bounds = calculateBounds(data);

        if (!bounds) {

          throw new Error(
            '没有有效的参照景点坐标'
          );

        }

        map = createMapEngine(canvas, {

          center: calculateCenter(bounds),

          zoom: 11,

          minZoom: 3,

          maxZoom: 19,

          renderWorldCopies: false

        });

        const instance = map;

        await waitForLoad(instance);

        if (
          token !== generation ||
          instance !== map
        ) {
          return;
        }

        map.addSource('reference-sites', {

          type: 'geojson',

          data

        });

        map.addLayer({

          id: 'reference-site-points',

          type: 'circle',

          source: 'reference-sites',

          paint: {

            'circle-radius': 4,

            'circle-color': '#a4b3a5',

            'circle-opacity': 0.72,

            'circle-stroke-width': 1.5,

            'circle-stroke-color': '#fffdf7'

          }

        });

        aggregation = buildAggregatedLayerData(
          context
        );

        thematicData = aggregation.geojson;

        addAggregatedLayer(
          map,
          thematicData
        );

        // Delegated map events are handled here only.
        unbindGroupClicks = bindGroupClicks(

          map,

          () => aggregation?.index,

          selectCoordinateGroup

        );

        // D10-C 10.9.5B: the Explorer render subscription owns
        // all shared-state updates, including map selection.
        highlighter = createSelectionHighlighter(map);

        previousFilterSignature =
          spatialFilterSignature(context.getState());

        setReferenceVisibility(
          map,
          referenceVisible
        );

        referenceToggle.disabled = false;

        addMapControls(map);

        ready = true;

        reset.disabled = mode !== '2d';

        if (mode === '2d') {

          resetBounds();

          hasInitialFit = true;

        }

        map.on('error', event => {

          if (instance === map) {

            setStatus(
              `地图资源异常：${event.error?.message || '未知错误'}`,
              true
            );

          }

        });

        // Fit the initial extent before applying the latest selection.
        syncSelectionHighlight();
        refreshThematicStatus();

      } catch (error) {

        if (token === generation) {

          removeMap();

          setStatus(
            `地图加载失败：${error.message}`,
            true
          );

          console.error(error);

        }

      } finally {

        if (token === generation) {

          initializing = null;

        }

      }

    })();

    return initializing;

  }


  retry.addEventListener('click', () => {

    if (
      destroyed ||
      initializing ||
      mode !== '2d'
    ) {

      return;

    }

    removeMap();

    initialize();

  });


  function render() {

    if (destroyed) {
      return;
    }

    const next = context.getState().viewMode;

    const changed = next !== mode;

    mode = next;

    canvas.hidden = mode !== '2d';

    terrain.hidden = mode !== '3d';

    legend.hidden = mode !== '2d';

    toolbar.hidden = mode !== '2d';

    reset.disabled = !ready || mode !== '2d';

    if (mode !== '2d') {
      syncSelectionHighlight();
      return;
    }

    if (ready) {
      try {
        refreshThematicLayer();

        // The canvas is visible now. Resize and fit before locating
        // the selected member, never in a later competing callback.
        if (changed || !hasInitialFit) {
          map.resize();
          if (!hasInitialFit) {
            resetBounds();
            hasInitialFit = true;
          }
        }

        syncSelectionHighlight();
      } catch (error) {
        detailRenderGuard.invalidate();
        setStatus(
          `空间图层更新失败：${error.message}`,
          true
        );
        console.error(error);
      }
      return;
    }

    if (!initializing) {
      if (!changed && !retry.hidden) return;
      initialize();
    }

  }


  function destroy() {

    if (destroyed) {
      return;
    }

    destroyed = true;

    generation++;

    initializing = null;

    removeMap();

    container.replaceChildren();

  }


  function getMapState() {

    return Object.freeze({

      ready,

      destroyed,

      initializing: Boolean(initializing),

      mode,

      referenceVisible,

      thematicSummary:
        aggregation
          ? Object.freeze({

              records: aggregation.summary.records,

              sites: aggregation.summary.sites,

              coordinateGroups:
                aggregation.summary.coordinateGroups

            })
          : null,

      selectedGroupId:
        inspector.getSelectedGroupId(),

      highlightedGroupId:
        highlighter?.getSelectedGroupId() ?? null,

      groupDetail:
        inspector.getModel(),

      qualitySummary:
        aggregation?.qualitySummary ?? null,

      aggregatedFeatures:
        thematicData?.features.length ?? 0,

      referenceFeatures:
        data?.features.length ?? 0,

      uniquePositions:
        data ? countUniquePositions(data) : 0

    });

  }

  render();

  return Object.freeze({

    render,

    resetBounds,

    destroy,

    getMapState,

    selectCoordinateGroup,

    selectGroupSite(siteId) {

      if (!ready || destroyed || mode !== '2d') {
        return false;
      }

      if (!currentGroup()?.site_ids.includes(siteId)) {
        return false;
      }

      memberSiteId = siteId;
      memberPage = 1;

      const result = memberSelection.selectSite(siteId);

      refreshGroupDetail();

      return result;

    },

    selectGroupSource(sourceId) {

      if (!ready || destroyed || mode !== '2d') {
        return false;
      }

      const result = memberSelection.selectSource(sourceId);

      refreshGroupDetail();

      return result;

    },

    clearCoordinateGroup() {

      inspector.clear();

      refreshGroupDetail();

    },

    getCoordinateGroup(id) {

      return aggregation?.index.getGroup(id) ?? null;

    },

    getCoordinateGroupBySite(id) {

      return aggregation?.index.getGroupBySite(id) ?? null;

    },

    getCoordinateGroupBySource(id) {

      return aggregation?.index.getGroupBySource(id) ?? null;

    }

  });

}
