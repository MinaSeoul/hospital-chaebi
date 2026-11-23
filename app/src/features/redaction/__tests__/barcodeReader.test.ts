import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createBarcodeReader, LocalBarcodeError } from '../barcodeReader';

const image = { uri: 'file:///work/source.jpg', width: 1000, height: 2000 };
const box = { x: 0.2, y: 0.3, width: 0.1, height: 0.2, format: 'qr' };
const result = (boxes: unknown[]) => ({ width: image.width, height: image.height, boxes });

test('adds an edge margin and returns only geometry, kind and redaction metadata', async () => {
  const read = createBarcodeReader(() => ({ detect: async uri => {
    assert.equal(uri, image.uri);
    return result([{ ...box, rawValue: 'SYNTHETIC-PRIVATE-PAYLOAD', payload: 'not-for-js' }]);
  } }));
  const [mask] = await read(image);
  assert.equal(mask.source, 'automatic'); assert.equal(mask.reason, 'QR코드');
  assert.ok(mask.x < box.x && mask.y < box.y);
  assert.ok(mask.x + mask.width > box.x + box.width);
  assert.ok(mask.y + mask.height > box.y + box.height);
  assert.equal(JSON.stringify(mask).includes('PAYLOAD'), false);
  assert.deepEqual(Object.keys(mask).sort(), ['height', 'id', 'reason', 'source', 'width', 'x', 'y']);
});

test('clamps edge codes and deduplicates repeated detections without dropping other codes', async () => {
  const edge = { x: 0, y: 0.9, width: 0.3, height: 0.1, format: 'barcode' };
  const read = createBarcodeReader(() => ({ detect: async () => result([box, box, edge]) }));
  const masks = await read(image);
  assert.equal(masks.length, 2); assert.equal(masks[1].reason, '바코드');
  assert.equal(masks[1].x, 0); assert.equal(masks[1].y + masks[1].height, 1);
  for (const mask of masks) assert.ok(mask.x >= 0 && mask.y >= 0 && mask.x + mask.width <= 1 && mask.y + mask.height <= 1);
});

test('a successful scan without codes returns an empty list', async () => {
  assert.deepEqual(await createBarcodeReader(() => ({ detect: async () => result([]) }))(image), []);
});

test('merges overlapping passes while keeping the complete bounds and adjacent codes', async () => {
  const long = { x: 0.1, y: 0.05, width: 0.5, height: 0.012, format: 'barcode' };
  const shifted = { ...long, x: 0.098, y: 0.049, width: 0.505, height: 0.014 };
  const adjacent = { ...long, x: 0.65, width: 0.3 };
  const read = createBarcodeReader(() => ({ detect: async () => result([long, adjacent, shifted]) }));
  const masks = await read(image);
  assert.equal(masks.length, 2);
  assert.ok(masks[0].x < shifted.x);
  assert.ok(masks[0].x + masks[0].width > shifted.x + shifted.width);
  assert.ok(masks[0].y + masks[0].height > shifted.y + shifted.height);
  const reversed = createBarcodeReader(() => ({ detect: async () => result([shifted, adjacent, long]) }));
  assert.deepEqual(await reversed(image), masks);
});

test('a potential barcode inside a decoded QR creates one mask', async () => {
  const potential = { ...box, x: box.x + 0.002, width: box.width - 0.004, format: 'barcode' };
  const masks = await createBarcodeReader(() => ({ detect: async () => result([potential, box]) }))(image);
  assert.equal(masks.length, 1);
  assert.equal(masks[0].reason, 'QR코드');
});

test('linear codes get a larger margin across the bars to cover slanted tips', async () => {
  for (const code of [{ x: 0.1, y: 0.2, width: 0.7, height: 0.04, format: 'barcode' },
    { x: 0.1, y: 0.2, width: 0.04, height: 0.4, format: 'barcode' }]) {
    const [mask] = await createBarcodeReader(() => ({ detect: async () => result([code]) }))(image);
    const horizontal = code.width * image.width >= code.height * image.height;
    if (horizontal) assert.ok(mask.height >= code.height * 1.29);
    else assert.ok(mask.width >= code.width * 1.29);
  }
});

test('missing modules, native failures and invalid geometry are not empty detections', async () => {
  await assert.rejects(createBarcodeReader(() => { throw new LocalBarcodeError('module'); })(image), { code: 'module' });
  await assert.rejects(createBarcodeReader(() => ({ detect: async () => { throw new Error('ERR_BARCODE_IMAGE'); } }))(image), { code: 'image' });
  for (const invalid of [null, {}, { ...result([]), width: 2000 }, result([{ ...box, x: NaN }]),
    result([{ ...box, width: 0 }]), result([{ ...box, x: 1.5 }]), result([{ ...box, format: 'url' }])]) {
    await assert.rejects(createBarcodeReader(() => ({ detect: async () => invalid }))(image), { code: 'detection' });
  }
});

test('rejects remote images before loading the native detector', async () => {
  let loaded = false;
  const read = createBarcodeReader(() => { loaded = true; return { detect: async () => result([]) }; });
  await assert.rejects(read({ ...image, uri: 'https://example.com/document.jpg' }), { code: 'image' });
  assert.equal(loaded, false);
});
