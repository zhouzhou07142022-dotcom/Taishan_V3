export const EVENTS = Object.freeze({
  SELECT_RECORD: 'select:record',
  SELECT_SITE: 'select:site',
  CLEAR_SELECTION: 'selection:clear',
  CHANGE_FILTERS: 'filters:change',
  RESET_FILTERS: 'filters:reset',
  CHANGE_SCOPE: 'scope:change',
  CHANGE_VIEW: 'view:change',
  TOGGLE_LAYER: 'layer:toggle',
  RESOURCE_ERROR: 'resource:error',
});

const eventTypes = new Set(Object.values(EVENTS));

export function createEvent(
  type,
  payload = {},
  source = 'unknown'
) {
  if (!eventTypes.has(type)) {
    throw new Error(`Unsupported event: ${type}`);
  }

  if (
    !payload ||
    typeof payload !== 'object' ||
    Array.isArray(payload)
  ) {
    throw new TypeError('Payload must be an object');
  }

  return {
    type,
    payload,
    source,
  };
}

export function eventToAction(event) {
  const p = event.payload ?? {};

  switch (event.type) {
    case EVENTS.SELECT_RECORD:
      return {
        type: 'SELECT_SOURCE',
        payload: p.source_id,
      };

    case EVENTS.SELECT_SITE:
      return {
        type: 'SELECT_SITE',
        payload: p.site_id,
      };

    case EVENTS.CLEAR_SELECTION:
      return { type: 'CLEAR_SELECTION' };

    case EVENTS.CHANGE_FILTERS:
      return {
        type: 'SET_FILTERS',
        payload: p.patch,
      };

    case EVENTS.RESET_FILTERS:
      return { type: 'RESET_FILTERS' };

    case EVENTS.CHANGE_SCOPE:
      return {
        type: 'SET_SCOPE',
        payload: p.scope,
      };

    case EVENTS.CHANGE_VIEW:
      return {
        type: 'SET_VIEW_MODE',
        payload: p.mode,
      };

    default:
      throw new Error(
        `Event not handled by state store: ${event.type}`
      );
  }
}
