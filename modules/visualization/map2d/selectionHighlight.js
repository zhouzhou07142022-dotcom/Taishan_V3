/**
 * Taishan Cultural Explorer V3
 * D10-C Step 10.9.3
 *
 * Reverse selection and independent map highlight.
 *
 * Never converts reference coordinates into
 * surveyed inscription coordinates.
 */

import {
  LAYER_IDS
} from './layers.js';

import {
  createRadiusExpression
} from './aggregationLayer.js';

export const HIGHLIGHT_LAYER_ID =
  'selected-coordinate-group';

export const HIGHLIGHT_STYLE = Object.freeze({

  color: '#315746',

  radiusOffset: 6,

  strokeWidth: 2.5

});

export function resolveSelectionGroup(state, index) {

  if (!state || !index) {

    return null;

  }

  // A selected inscription takes precedence over
  // its associated reference site.
  if (state.selectedSourceId != null) {

    return index.getGroupBySource(
      state.selectedSourceId
    ) ?? null;

  }

  if (state.selectedSiteId != null) {

    return index.getGroupBySite(
      state.selectedSiteId
    ) ?? null;

  }

  return null;

}

export function createHighlightFilter(groupId = null) {

  return [

    '==',

    ['get', 'group_id'],

    groupId ?? ''

  ];

}

export function createHighlightLayer() {

  return {

    id: HIGHLIGHT_LAYER_ID,

    type: 'circle',

    source: LAYER_IDS.thematicSource,

    filter: createHighlightFilter(),

    paint: {

      'circle-radius': [

        '+',

        createRadiusExpression(),

        HIGHLIGHT_STYLE.radiusOffset

      ],

      'circle-color': HIGHLIGHT_STYLE.color,

      'circle-opacity': 0,

      'circle-stroke-color': HIGHLIGHT_STYLE.color,

      'circle-stroke-opacity': 1,

      'circle-stroke-width':
        HIGHLIGHT_STYLE.strokeWidth

    }

  };

}

export function selectionNotice(state, group) {

  if (!state.selectedSourceId && !state.selectedSiteId) {

    return '';

  }

  if (group) {

    return '已定位至关联参照坐标组；非碑刻单体实测位置。';

  }

  return '当前选择不在本次专题地图要素中，可能无地图资格或已被筛选排除。文化档案仍然保留。';

}

export function createSelectionHighlighter(map) {

  if (

    typeof map.addLayer !== 'function' ||

    typeof map.setFilter !== 'function' ||

    typeof map.jumpTo !== 'function'

  ) {

    throw new TypeError(
      'Map adapter lacks reverse selection API'
    );

  }

  let disposed = false;

  let currentGroupId = null;

  let lastPositionedGroupId = null;

  map.addLayer(createHighlightLayer());

  function sync(state, index) {

    if (disposed) {

      return null;

    }

    if (state.viewMode !== '2d') {

      return null;

    }

    const group = resolveSelectionGroup(
      state,
      index
    );

    const nextId = group?.group_id ?? null;

    if (nextId !== currentGroupId) {

      map.setFilter(

        HIGHLIGHT_LAYER_ID,

        createHighlightFilter(nextId)

      );

      currentGroupId = nextId;

    }

    if (!group) {

      lastPositionedGroupId = null;

      return null;

    }

    if (lastPositionedGroupId !== nextId) {

      // Only change the center.
      // Preserve zoom, pitch and bearing.
      map.jumpTo({

        center: [...group.coordinates]

      });

      lastPositionedGroupId = nextId;

    }

    return group;

  }

  return Object.freeze({

    sync,

    getSelectedGroupId() {

      return currentGroupId;

    },

    clear() {

      if (disposed) {
        return;
      }

      if (currentGroupId !== null) {

        map.setFilter(

          HIGHLIGHT_LAYER_ID,

          createHighlightFilter()

        );

      }

      currentGroupId = null;

      lastPositionedGroupId = null;

    },

    dispose() {

      if (disposed) {
        return;
      }

      disposed = true;

      currentGroupId = null;

      lastPositionedGroupId = null;

      // The parent lifecycle owns the map and
      // removes all its layers during destruction.

    }

  });

}
