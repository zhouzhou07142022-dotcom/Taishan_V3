/**
 * Browser-only MapLibre V6 setup.
 * Keep Vite-specific imports outside Node.js test modules.
 */

import { setWorkerUrl } from 'maplibre-gl';

import workerUrl from
  'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';

import 'maplibre-gl/dist/maplibre-gl.css';

setWorkerUrl(workerUrl);

export {
  createMapEngine,
  addMapControls,
  getMapEngineVersion
} from './engine.js';
