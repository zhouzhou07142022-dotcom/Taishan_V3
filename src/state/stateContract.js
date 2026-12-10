// Taishan V3 — shared state contract draft.
// Runtime store and component events are separate tasks.

export function createInitialState() {
  return {
    datasetScope: 'central',

    selectedSourceId: null,
    selectedInscriptionId: null,
    selectedSiteId: null,

    viewMode: '2d',

    filters: {
      search: '',
      periods: [],
      scripts: [],
      objectTypes: [],
      contentTypes: [],
      regions: [],
      themes: [],
      coordGrades: [],
      elevationRange: null,
    },
  };
}
