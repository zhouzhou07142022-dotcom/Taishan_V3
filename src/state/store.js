import { createInitialState } from './stateContract.js';

import {
  eventToAction
} from '../core/events.js';

const scopes = new Set([
  'full',
  'central',
  'extant_candidates',
]);

const modes = new Set(['2d', '3d']);

function buildIndex(rows, key) {
  const index = new Map();

  for (const row of rows) {
    const id = row[key];

    if (typeof id !== 'string' || !id.trim()) {
      throw new Error(`Missing ${key}`);
    }

    if (index.has(id)) {
      throw new Error(`Duplicate ${key}: ${id}`);
    }

    index.set(id, structuredClone(row));
  }

  return index;
}

function clearSelection(state) {
  return {
    ...state,
    selectedSourceId: null,
    selectedInscriptionId: null,
    selectedSiteId: null,
  };
}

function validateFilters(input) {
  if (
    !input ||
    typeof input !== 'object' ||
    Array.isArray(input)
  ) {
    throw new Error('Invalid filters');
  }

  const patch = structuredClone(input);

  if (Object.hasOwn(patch, 'dynasties')) {
    if (
      Object.hasOwn(patch, 'periods') &&
      JSON.stringify(patch.periods) !==
      JSON.stringify(patch.dynasties)
    ) {
      throw new Error('Conflicting period filters');
    }

    patch.periods = patch.dynasties;
    delete patch.dynasties;
  }

  const defaults = createInitialState().filters;

  for (const [key, value] of Object.entries(patch)) {
    if (!Object.hasOwn(defaults, key)) {
      throw new Error(`Unknown filter: ${key}`);
    }

    if (key === 'search') {
      if (typeof value !== 'string') {
        throw new Error('Invalid search');
      }

    } else if (key === 'elevationRange') {
      if (
        value !== null &&
        (
          !Array.isArray(value) ||
          value.length !== 2 ||
          !value.every(Number.isFinite) ||
          value[0] > value[1]
        )
      ) {
        throw new Error('Invalid elevation range');
      }

    } else if (
      !Array.isArray(value) ||
      !value.every(v => typeof v === 'string')
    ) {
      throw new Error(`Invalid filter: ${key}`);
    }
  }

  return patch;
}

export function createStore({
  records = [],
  sites = [],
} = {}) {
  const recordsById = buildIndex(records, 'source_id');
  const sitesById = buildIndex(sites, 'site_id');

  let state = createInitialState();

  const listeners = new Set();

  function getState() {
    return structuredClone(state);
  }

  function subscribe(listener) {
    if (typeof listener !== 'function') {
      throw new Error('Invalid listener');
    }

    listeners.add(listener);

    return () => listeners.delete(listener);
  }

  function dispatch(action) {
    if (!action || typeof action.type !== 'string') {
      throw new Error('Invalid action');
    }

    // Compatible with component events and store actions.
    if (action.type.includes(':')) {
      action = eventToAction(action);
    }

    const payload = action.payload;

    let next;

    switch (action.type) {
      case 'SELECT_SOURCE': {
        const record = recordsById.get(payload);

        if (!record) {
          throw new Error('Unknown source_id');
        }

        next = {
          ...state,
          selectedSourceId: record.source_id,
          selectedInscriptionId:
            record.inscription_id || null,
          selectedSiteId:
            sitesById.has(record.site_id)
              ? record.site_id
              : null,
        };

        break;
      }

      case 'SELECT_SITE': {
        if (!sitesById.has(payload)) {
          throw new Error('Unknown site_id');
        }

        next = {
          ...clearSelection(state),
          selectedSiteId: payload,
        };

        break;
      }

      case 'CLEAR_SELECTION':
        next = clearSelection(state);
        break;

      case 'SET_SCOPE':
        if (!scopes.has(payload)) {
          throw new Error('Unknown scope');
        }

        next = {
          ...clearSelection(state),
          datasetScope: payload,
        };

        break;

      case 'SET_FILTERS':
        next = {
          ...state,
          filters: {
            ...state.filters,
            ...validateFilters(payload),
          },
        };

        break;

      case 'RESET_FILTERS':
        next = {
          ...state,
          filters: createInitialState().filters,
        };

        break;

      case 'SET_VIEW_MODE':
        if (!modes.has(payload)) {
          throw new Error('Unknown view mode');
        }

        next = {
          ...state,
          viewMode: payload,
        };

        break;

      default:
        throw new Error(
          `Unknown action: ${action.type}`
        );
    }

    state = next;

    for (const listener of [...listeners]) {
      try {
        listener(getState());
      } catch (error) {
        console.error(
          'State subscriber failed:',
          error
        );
      }
    }

    return getState();
  }

  return Object.freeze({
    getState,
    dispatch,
    subscribe,
  });
}
