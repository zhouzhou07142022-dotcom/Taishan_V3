/**
 * Browser entry for the Taishan reference map.
 * MapLibre and Vite Worker imports remain browser-only.
 */

import * as browserAPI from './browser.js';

import {
  mountMapLifecycle
} from './lifecycle.js';

export function mountReferenceMap(container, context) {

  return mountMapLifecycle(
    container,
    context,
    browserAPI
  );

}
