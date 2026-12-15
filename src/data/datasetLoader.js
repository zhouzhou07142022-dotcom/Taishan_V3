/**
 * Taishan Cultural Explorer V3
 * D10-C Runtime Dataset Loader
 *
 * Local preview only.
 * No automatic publication of research resources.
 */

const DATASET_VERSION = 'C_D10_runtime_v1.0';

const REQUIRED_FILES = Object.freeze([
  'inscriptions.json',
  'sites.json',
  'extant_candidates.json',
  'culture.json',
  'sites.geojson'
]);

const CORE_FILES = Object.freeze([
  'inscriptions.json',
  'sites.json',
  'extant_candidates.json'
]);

const EXPECTED_COUNTS = Object.freeze({
  records: 1214,
  central: 913,
  candidates: 859,
  sites: 116,
  culture: 913,
  geographic_features: 111,
  public_media: 0
});


export class DatasetLoadError extends Error {

  constructor(code, message, cause) {

    super(message, { cause });

    this.name = 'DatasetLoadError';
    this.code = code;

  }

}


function ensure(condition, message) {

  if (!condition) {

    throw new DatasetLoadError(
      'VALIDATION_ERROR',
      message
    );

  }

}


function deepFreeze(value) {

  if (
    value &&
    typeof value === 'object' &&
    !Object.isFrozen(value)
  ) {

    for (const child of Object.values(value)) {

      deepFreeze(child);

    }

    Object.freeze(value);

  }

  return value;

}


function makeIndex(rows, key) {

  ensure(Array.isArray(rows), `Expected array: ${key}`);

  const index = new Map();

  for (const row of rows) {

    ensure(
      row &&
      typeof row[key] === 'string' &&
      row[key].trim().length > 0,
      `Invalid primary key: ${key}`
    );

    ensure(
      !index.has(row[key]),
      `Duplicate ${key}: ${row[key]}`
    );

    index.set(row[key], row);

  }

  return index;

}


function validateManifest(manifest) {

  ensure(
    manifest && typeof manifest === 'object',
    'Invalid runtime manifest'
  );

  ensure(
    manifest.version === DATASET_VERSION,
    `Unsupported dataset version: ${manifest.version}`
  );

  ensure(
    manifest.source_version === 'C_D10_dataset_v1.0',
    'Unexpected normalized source version'
  );

  ensure(
    manifest.status === 'local_preview_only',
    'Unexpected publication status'
  );

  ensure(
    manifest.public_release_approved === false,
    'Unexpected public release approval'
  );

  ensure(
    manifest.coordinate_semantics === 'reference_site',
    'Unexpected coordinate semantics'
  );

  ensure(
    manifest.elevation_semantics === 'reference_DSM',
    'Unexpected elevation semantics'
  );

  ensure(
    manifest.vertical_datum === 'EGM2008',
    'Unexpected vertical datum'
  );

  ensure(
    manifest.counts &&
    typeof manifest.counts === 'object',
    'Missing runtime counts'
  );

  for (const [key, expected] of
    Object.entries(EXPECTED_COUNTS)) {

    ensure(
      manifest.counts[key] === expected,
      `Unexpected manifest count: ${key}`
    );

  }

  ensure(
    Array.isArray(manifest.files) &&
    manifest.files.length === REQUIRED_FILES.length,
    'Invalid manifest file list'
  );

  const files = makeIndex(manifest.files, 'path');

  for (const name of REQUIRED_FILES) {

    const item = files.get(name);

    ensure(item, `Missing resource: ${name}`);

    ensure(
      Number.isSafeInteger(item.bytes) &&
      item.bytes > 0,
      `Invalid file size: ${name}`
    );

    ensure(
      typeof item.sha256 === 'string' &&
      /^[a-f0-9]{64}$/.test(item.sha256),
      `Invalid SHA256: ${name}`
    );

  }

  return files;

}


function validateCore(records, sites, candidates, manifest) {

  const recordMap = makeIndex(records, 'source_id');
  const siteMap = makeIndex(sites, 'site_id');

  ensure(
    Array.isArray(candidates),
    'Invalid candidate collection'
  );

  ensure(
    records.length === manifest.counts.records,
    'Catalog count mismatch'
  );

  ensure(
    sites.length === manifest.counts.sites,
    'Site count mismatch'
  );

  ensure(
    candidates.length === manifest.counts.candidates,
    'Candidate count mismatch'
  );

  const candidateIds = new Set(candidates);

  ensure(
    candidateIds.size === candidates.length,
    'Duplicate candidate ID'
  );

  let centralCount = 0;

  for (const site of sites) {

    const hasLon = site.lon !== null;
    const hasLat = site.lat !== null;

    ensure(
      hasLon === hasLat,
      `Partial coordinate: ${site.site_id}`
    );

    if (hasLon) {

      ensure(
        Number.isFinite(site.lon) &&
        Number.isFinite(site.lat) &&
        site.lon >= -180 &&
        site.lon <= 180 &&
        site.lat >= -90 &&
        site.lat <= 90,
        `Invalid coordinate: ${site.site_id}`
      );

    }

    ensure(
      typeof site.reliable_for_elevation === 'boolean',
      `Invalid elevation flag: ${site.site_id}`
    );

    ensure(
      site.elevation_m === null ||
      Number.isFinite(site.elevation_m),
      `Invalid elevation: ${site.site_id}`
    );

    if (site.reliable_for_elevation) {

      ensure(
        Number.isFinite(site.elevation_m),
        `Missing reliable elevation: ${site.site_id}`
      );

    }

    ensure(
      !Object.hasOwn(site, 'raw_spatial'),
      `Unexpected internal site fields: ${site.site_id}`
    );

  }

  for (const record of records) {

    const id = record.source_id;

    ensure(
      typeof record.name === 'string' &&
      record.name.trim().length > 0,
      `Invalid record name: ${id}`
    );

    ensure(
      record.inscription_id === null ||
      (
        typeof record.inscription_id === 'string' &&
        record.inscription_id.trim().length > 0
      ),
      `Invalid permanent ID: ${id}`
    );

    ensure(
      ['included', 'uncertain', 'outside']
        .includes(record.central_route_status),
      `Invalid scope: ${id}`
    );

    if (record.central_route_status === 'included') {

      centralCount++;

    }

    ensure(
      record.site_id === null ||
      siteMap.has(record.site_id),
      `Unresolved site: ${id}`
    );

    ensure(
      typeof record.map_eligible === 'boolean',
      `Invalid map eligibility: ${id}`
    );

    ensure(
      typeof record.review_required === 'boolean',
      `Invalid review flag: ${id}`
    );

    ensure(
      record.in_central_candidate_set === candidateIds.has(id),
      `Candidate membership mismatch: ${id}`
    );

    ensure(
      typeof record.has_culture === 'boolean' &&
      record.has_culture ===
        (record.central_route_status === 'included'),
      `Culture membership mismatch: ${id}`
    );

    ensure(
      Array.isArray(record.themes) &&
      record.themes.length === 0,
      `Unexpected unapproved themes: ${id}`
    );

    ensure(
      !Object.hasOwn(record, 'raw_catalog') &&
      !Object.hasOwn(record, 'raw_spatial'),
      `Unexpected internal fields: ${id}`
    );

  }

  ensure(
    centralCount === manifest.counts.central,
    'Central catalog count mismatch'
  );

  for (const id of candidateIds) {

    ensure(
      recordMap.has(id) &&
      recordMap.get(id).central_route_status === 'included',
      `Invalid candidate membership: ${id}`
    );

  }

  return { recordMap, siteMap, candidateIds };

}


async function digestSHA256(bytes) {

  if (!globalThis.crypto?.subtle) {

    throw new DatasetLoadError(
      'CRYPTO_UNAVAILABLE',
      'SHA256 verification requires a secure browser context.'
    );

  }

  const digest = await globalThis.crypto.subtle.digest(
    'SHA-256',
    bytes
  );

  return Array.from(
    new Uint8Array(digest),
    byte => byte.toString(16).padStart(2, '0')
  ).join('');

}


/**
 * Create an isolated runtime loader.
 * baseUrl must refer to a local preview resource directory.
 */

export function createDatasetLoader({

  baseUrl,
  fetchImpl = globalThis.fetch

} = {}) {

  ensure(
    typeof baseUrl === 'string' && baseUrl.trim(),
    'A runtime resource base URL is required'
  );

  ensure(
    typeof fetchImpl === 'function',
    'Fetch implementation unavailable'
  );

  const root = baseUrl.replace(/\/+$/, '') + '/';

  const cache = new Map();

  let manifestPromise = null;
  let corePromise = null;
  let culturePromise = null;
  let geojsonPromise = null;


  async function fetchBytes(name) {

    let response;

    try {

      response = await fetchImpl(root + name, {
        cache: 'no-store'
      });

    } catch (error) {

      throw new DatasetLoadError(
        'NETWORK_ERROR',
        `Unable to load ${name}`,
        error
      );

    }

    if (!response.ok) {

      throw new DatasetLoadError(
        'HTTP_ERROR',
        `${name}: HTTP ${response.status}`
      );

    }

    const contentType =
      response.headers?.get('content-type') || '';

    if (/text\/html/i.test(contentType)) {

      throw new DatasetLoadError(
        'UNEXPECTED_HTML',
        `Expected JSON but received HTML: ${name}`
      );

    }

    try {

      return await response.arrayBuffer();

    } catch (error) {

      throw new DatasetLoadError(
        'NETWORK_ERROR',
        `Unable to read ${name}`,
        error
      );

    }

  }


  function parseJSON(bytes, name) {

    try {

      return JSON.parse(
        new TextDecoder('utf-8', {
          fatal: true
        }).decode(bytes)
      );

    } catch (error) {

      throw new DatasetLoadError(
        'INVALID_JSON',
        `Invalid JSON: ${name}`,
        error
      );

    }

  }


  function loadManifest() {

    if (!manifestPromise) {

      manifestPromise = (async () => {

        const bytes = await fetchBytes('manifest.json');

        const manifest = parseJSON(
          bytes,
          'manifest.json'
        );

        validateManifest(manifest);

        return deepFreeze(manifest);

      })().catch(error => {

        manifestPromise = null;

        throw error;

      });

    }

    return manifestPromise;

  }


  function loadFile(name) {

    ensure(
      REQUIRED_FILES.includes(name),
      `Resource not allowed: ${name}`
    );

    if (!cache.has(name)) {

      const pending = (async () => {

        const manifest = await loadManifest();

        const entry = manifest.files.find(
          item => item.path === name
        );

        const bytes = await fetchBytes(name);

        if (bytes.byteLength !== entry.bytes) {

          throw new DatasetLoadError(
            'SIZE_MISMATCH',
            `Resource size mismatch: ${name}`
          );

        }

        const hash = await digestSHA256(bytes);

        if (hash !== entry.sha256) {

          throw new DatasetLoadError(
            'HASH_MISMATCH',
            `Resource SHA256 mismatch: ${name}`
          );

        }

        return deepFreeze(parseJSON(bytes, name));

      })().catch(error => {

        cache.delete(name);

        throw error;

      });

      cache.set(name, pending);

    }

    return cache.get(name);

  }


  function loadCore() {

    if (!corePromise) {

      corePromise = (async () => {

        const manifest = await loadManifest();

        const [records, sites, candidates] =
          await Promise.all(
            CORE_FILES.map(loadFile)
          );

        const {
          recordMap,
          siteMap,
          candidateIds
        } = validateCore(
          records,
          sites,
          candidates,
          manifest
        );

        return Object.freeze({

          manifest,
          records,
          sites,

          extantCandidateIds: candidates,

          getRecord(sourceId) {

            return recordMap.get(sourceId) || null;

          },

          getSite(siteId) {

            return siteMap.get(siteId) || null;

          },

          isExtantCandidate(sourceId) {

            return candidateIds.has(sourceId);

          }

        });

      })().catch(error => {

        corePromise = null;

        for (const name of CORE_FILES) {

          cache.delete(name);

        }

        throw error;

      });

    }

    return corePromise;

  }


  function loadCulture() {

    if (!culturePromise) {

      culturePromise = (async () => {

        const core = await loadCore();

        const rows = await loadFile('culture.json');

        const index = makeIndex(rows, 'source_id');

        ensure(
          rows.length === core.manifest.counts.culture,
          'Culture count mismatch'
        );

        for (const row of rows) {

          const record = core.getRecord(row.source_id);

          ensure(
            record &&
            record.has_culture &&
            record.inscription_id === row.inscription_id,
            `Invalid culture association: ${row.source_id}`
          );

        }

        return Object.freeze({

          records: rows,

          getCulture(sourceId) {

            return index.get(sourceId) || null;

          }

        });

      })().catch(error => {

        culturePromise = null;
        cache.delete('culture.json');

        throw error;

      });

    }

    return culturePromise;

  }


  function loadGeoJSON() {

    if (!geojsonPromise) {

      geojsonPromise = (async () => {

        const core = await loadCore();

        const geojson = await loadFile('sites.geojson');

        ensure(
          geojson.type === 'FeatureCollection' &&
          Array.isArray(geojson.features),
          'Invalid site GeoJSON'
        );

        ensure(
          geojson.features.length ===
            core.manifest.counts.geographic_features,
          'GeoJSON feature count mismatch'
        );

        const seen = new Set();

        for (const feature of geojson.features) {

          const id = feature.properties?.site_id;
          const site = core.getSite(id);

          ensure(
            site && !seen.has(id),
            `Invalid GeoJSON site: ${id}`
          );

          seen.add(id);

          ensure(
            Number.isFinite(site.lon) &&
            Number.isFinite(site.lat),
            `Missing reference coordinates: ${id}`
          );

          ensure(
            feature.geometry?.type === 'Point' &&
            Array.isArray(feature.geometry.coordinates) &&
            feature.geometry.coordinates.length === 2 &&
            feature.geometry.coordinates[0] === site.lon &&
            feature.geometry.coordinates[1] === site.lat,
            `GeoJSON coordinate mismatch: ${id}`
          );

        }

        return geojson;

      })().catch(error => {

        geojsonPromise = null;
        cache.delete('sites.geojson');

        throw error;

      });

    }

    return geojsonPromise;

  }


  return Object.freeze({

    loadManifest,
    loadCore,
    loadCulture,
    loadGeoJSON

  });

}
