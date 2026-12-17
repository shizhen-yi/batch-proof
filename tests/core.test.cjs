'use strict';
const assert = require('node:assert/strict');
const BatchProof = require('../engine.js');

const manifest = { batch: 'EX-07', revision: 'R2', rows: [
  { id: 'E1', label: 'title', expected: 'Bronze compass' },
  { id: 'E2', label: 'maker', expected: 'Mina Luo' },
  { id: 'E3', label: 'period', expected: '1884' },
  { id: 'E4', label: 'material', expected: 'Walnut and brass' }
] };
const packet = (packetId, rows) => ({ batch: 'EX-07', revision: 'R2', packetId, rows });

let s = BatchProof.create(manifest);
assert.deepEqual(BatchProof.report(s), { ready: false, done: 0, total: 4, rows: [
  { id: 'E1', label: 'title', expected: 'Bronze compass', actual: null, sourceId: null, packetId: null, status: 'pending' },
  { id: 'E2', label: 'maker', expected: 'Mina Luo', actual: null, sourceId: null, packetId: null, status: 'pending' },
  { id: 'E3', label: 'period', expected: '1884', actual: null, sourceId: null, packetId: null, status: 'pending' },
  { id: 'E4', label: 'material', expected: 'Walnut and brass', actual: null, sourceId: null, packetId: null, status: 'pending' }
], issues: [] });

s = BatchProof.apply(s, packet('PK-01', [
  { id: 'E1', sourceId: 'E1', actual: 'Bronze compass' },
  { id: 'E2', sourceId: 'E2', actual: 'Mina Luo' },
  { id: 'E3', sourceId: 'E3', actual: 'another exhibit' },
  { id: 'E4', sourceId: 'E4', actual: 'Walnut and brass' }
]));
let r = BatchProof.report(s);
assert.equal(r.done, 3); assert.equal(r.ready, false); assert.equal(r.rows[2].status, 'blocked');
assert.throws(() => BatchProof.deliver(s), e => e.code === 'NOT_READY');

const before = JSON.stringify(s);
const same = packet('PK-01', [
  { id: 'E1', sourceId: 'E1', actual: 'Bronze compass' }, { id: 'E2', sourceId: 'E2', actual: 'Mina Luo' },
  { id: 'E3', sourceId: 'E3', actual: 'another exhibit' }, { id: 'E4', sourceId: 'E4', actual: 'Walnut and brass' }
]);
s = BatchProof.apply(s, same); assert.equal(JSON.stringify(s.rows), JSON.stringify(JSON.parse(before).rows));
assert.equal(s.operations.at(-1).status, 'idempotent');
const conflict = BatchProof.apply(s, packet('PK-01', [{ id: 'E3', sourceId: 'E3', actual: '1884' }]));
assert.equal(conflict.rows[2].actual, 'another exhibit'); assert.equal(conflict.operations.at(-1).status, 'rejected');

s = BatchProof.apply(s, packet('PK-02', [{ id: 'E3', sourceId: 'E3', actual: '1884' }]));
r = BatchProof.report(s); assert.equal(r.ready, true); assert.equal(r.done, 4);
const unknown = BatchProof.apply(s, packet('PK-03', [{ id: 'E9', sourceId: 'E9', actual: 'x' }]));
assert.equal(unknown.operations.at(-1).status, 'rejected');
const bad = BatchProof.apply(s, { batch: 'WRONG', revision: 'R2', packetId: 'PK-04', rows: [] });
assert.equal(bad.operations.at(-1).status, 'rejected'); assert.equal(BatchProof.report(bad).ready, true);
const cp = BatchProof.checkpoint(bad); const restored = BatchProof.restore(manifest, cp);
assert.deepEqual(BatchProof.report(restored), BatchProof.report(bad));
assert.throws(() => BatchProof.restore(manifest, Object.assign({}, cp, { operations: [] })), e => e.code === 'CHECKPOINT_TAMPERED');
assert.equal(BatchProof.deliver(bad).rows.length, 4);
assert.equal(BatchProof.deliver(bad).rows[0].sourceId, 'E1');
assert.equal(BatchProof.deliver(bad).rows[0].packetId, 'PK-01');

// Boundary and hostile-shape checks: empty values, empty arrays and extras never become proof.
assert.throws(() => BatchProof.create({ batch: 'X', revision: '1', rows: [] }), e => e.code === 'INVALID_MANIFEST');
for (const field of ['batch', 'revision']) assert.throws(() => BatchProof.create({ batch: 'X', revision: '1', rows: [{ id: 'A', label: 'L', expected: 'E' }], [field]: '' }), e => e.code === 'INVALID_MANIFEST');
for (const row of [{ id: '', label: 'L', expected: 'E' }, { id: 'A', label: 3, expected: 'E' }, { id: 'A', label: 'L', expected: '' }])
  assert.throws(() => BatchProof.create({ batch: 'X', revision: '1', rows: [row] }), e => e.code === 'INVALID_MANIFEST_ROW');
const extras = BatchProof.create({ batch: 'X', revision: '1', note: 'discard', rows: [{ id: 'A', label: 'L', expected: 'E', sourceId: 'spoof' }] });
const extraPacket = BatchProof.apply(extras, { batch: 'X', revision: '1', packetId: 'P', rows: [{ id: 'A', sourceId: 'A', actual: 'E', forged: 'discard' }], ready: true });
assert.deepEqual(BatchProof.report(extraPacket).rows[0], { id: 'A', label: 'L', expected: 'E', actual: 'E', sourceId: 'A', packetId: 'P', status: 'ok' });
const emptyPacket = BatchProof.apply(extras, { batch: 'X', revision: '1', packetId: 'EMPTY', rows: [] });
assert.equal(emptyPacket.operations.at(-1).status, 'rejected'); assert.equal(BatchProof.report(emptyPacket).done, 0);
const nullProto = Object.assign(Object.create(null), { batch: 'X', revision: '1', rows: [{ id: 'A', label: 'L', expected: 'E' }] });
assert.equal(BatchProof.report(BatchProof.create(nullProto)).total, 1);
const tooMany = Array.from({ length: 501 }, (_, i) => ({ id: `A${i}`, label: 'L', expected: 'E' }));
assert.throws(() => BatchProof.create({ batch: 'X', revision: '1', rows: tooMany }), e => e.code === 'LIMIT_EXCEEDED');
const tampered = JSON.parse(JSON.stringify(cp)); tampered.submissions[0].rows[0].actual = 'forged';
assert.throws(() => BatchProof.restore(manifest, tampered), e => e.code === 'CHECKPOINT_TAMPERED');

console.log('BatchProof core regression tests passed');
