import assert from 'node:assert/strict';
import test from 'node:test';
import { createServer } from 'vite';

function createMemoryStorage(initial = {}) {
  const store = new Map(Object.entries(initial));
  return {
    getItem(key) {
      return store.has(key) ? store.get(key) : null;
    },
    setItem(key, value) {
      store.set(key, String(value));
    },
    removeItem(key) {
      store.delete(key);
    },
  };
}

function setupDomMocks(storageInitial = {}) {
  const createdAnchors = [];
  const revokedUrls = [];
  const mockStorage = createMemoryStorage(storageInitial);

  globalThis.localStorage = mockStorage;
  globalThis.URL.createObjectURL = () => 'blob:mock-csv-url';
  globalThis.URL.revokeObjectURL = (url) => {
    revokedUrls.push(url);
  };
  globalThis.document = {
    createElement(tag) {
      assert.equal(tag, 'a');
      const anchor = {
        href: '',
        download: '',
        clicked: false,
        removed: false,
        click() {
          this.clicked = true;
        },
        remove() {
          this.removed = true;
        },
      };
      createdAnchors.push(anchor);
      return anchor;
    },
    body: {
      appendChild() {},
    },
  };

  return { createdAnchors, revokedUrls };
}

test('downloadReportCsvApi sends Bearer token from dental_reception_access_token, Accept-Language from dental_reception_lang, downloads CSV, and handles 401 without logging token', async () => {
  const vite = await createServer({
    server: { middlewareMode: true },
    appType: 'custom',
    logLevel: 'silent',
  });

  const originalFetch = globalThis.fetch;
  const originalConsoleLog = console.log;
  const originalConsoleError = console.error;
  const capturedLogs = [];
  console.log = (...args) => capturedLogs.push(args.join(' '));
  console.error = (...args) => capturedLogs.push(args.join(' '));

  try {
    const { downloadReportCsvApi } = await vite.ssrLoadModule('/src/api/reports.ts');
    const secretToken = 'test-jwt-token-must-never-appear-in-logs';

    // 1. Authenticated CSV download succeeds with correct Bearer token & language header
    const { createdAnchors, revokedUrls } = setupDomMocks({
      dental_reception_access_token: secretToken,
      dental_reception_lang: 'ru',
    });

    let capturedUrl = '';
    let capturedHeaders = {};
    globalThis.fetch = async (url, init) => {
      capturedUrl = String(url);
      capturedHeaders = init?.headers || {};
      return new Response('\ufeffPeriod,Currency\nALL..ALL,UZS\n', {
        status: 200,
        headers: { 'Content-Type': 'text/csv; charset=utf-8' },
      });
    };

    await downloadReportCsvApi('financial-summary', { currency: 'UZS' });

    assert.match(capturedUrl, /\/api\/reports\/export\/financial-summary\?currency=UZS$/);
    assert.equal(capturedHeaders.Authorization, `Bearer ${secretToken}`);
    assert.equal(capturedHeaders['Accept-Language'], 'ru');
    assert.equal(createdAnchors.length, 1);
    assert.equal(createdAnchors[0].download, 'financial-summary.csv');
    assert.equal(createdAnchors[0].clicked, true);
    assert.equal(createdAnchors[0].removed, true);
    assert.deepEqual(revokedUrls, ['blob:mock-csv-url']);

    // 2. HTTP 401 error is thrown cleanly and never exposes the token
    globalThis.fetch = async () => new Response('Unauthorized', { status: 401 });
    await assert.rejects(
      () => downloadReportCsvApi('debtors'),
      (err) => err instanceof Error && err.message === 'CSV export failed (401)'
    );

    assert.equal(
      capturedLogs.some((line) => line.includes(secretToken)),
      false
    );
  } finally {
    globalThis.fetch = originalFetch;
    console.log = originalConsoleLog;
    console.error = originalConsoleError;
    await vite.close();
  }
});
