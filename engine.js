'use strict';

/* BatchProof: a dependency-free, deterministic batch reconciliation core. */
(function (root, factory) {
  const api = factory();
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (root) root.BatchProof = api;
})(typeof globalThis === 'object' ? globalThis : this, function () {
  const SCHEMA = 'batch-proof/1';
  const MAX_ROWS = 500;
  const MAX_TEXT = 10000;
  const MAX_PACKET_BYTES = 1024 * 1024;
  const MAX_OPERATIONS = 5000;

  function clone(value) {
    if (value === undefined) return value;
    return JSON.parse(JSON.stringify(value));
  }
  function freeze(value) {
    if (!value || typeof value !== 'object' || Object.isFrozen(value)) return value;
    Object.keys(value).forEach(k => freeze(value[k]));
    return Object.freeze(value);
  }
  function fail(code, message, details) {
    const e = new Error(message);
    e.code = code;
    if (details !== undefined) e.details = details;
    throw e;
  }
  function isRecord(x) {
    if (!x || typeof x !== 'object' || Array.isArray(x)) return false;
    const p = Object.getPrototypeOf(x);
    return p === Object.prototype || p === null;
  }
  function text(x) { return typeof x === 'string'; }
  function nonEmptyText(x) { return text(x) && x.length <= MAX_TEXT && x.trim().length > 0; }
  function own(x, key) { return Object.prototype.hasOwnProperty.call(x, key); }
  function canonical(x) { return JSON.stringify(x); }
  function checkedManifest(manifest) {
    if (!isRecord(manifest) || !own(manifest, 'batch') || !own(manifest, 'revision') || !own(manifest, 'rows') || !nonEmptyText(manifest.batch) || !nonEmptyText(manifest.revision) || !Array.isArray(manifest.rows))
      fail('INVALID_MANIFEST', 'manifest must contain batch, revision and rows');
    if (!manifest.rows.length) fail('INVALID_MANIFEST', 'manifest rows must not be empty');
    if (manifest.rows.length > MAX_ROWS) fail('LIMIT_EXCEEDED', 'manifest has too many rows');
    const seen = new Set();
    const rows = manifest.rows.map((r) => {
      if (!isRecord(r) || !own(r, 'id') || !own(r, 'label') || !own(r, 'expected') || !nonEmptyText(r.id) || !nonEmptyText(r.label) || !nonEmptyText(r.expected)) fail('INVALID_MANIFEST_ROW', 'each manifest row needs non-empty bounded id, label and expected');
      if (seen.has(r.id)) fail('DUPLICATE_MANIFEST_ID', 'manifest row ids must be unique', r.id);
      seen.add(r.id);
      return { id: r.id, label: r.label, expected: r.expected };
    });
    return freeze({ batch: manifest.batch, revision: manifest.revision, rows });
  }
  function baseState(manifest) {
    const m = checkedManifest(manifest);
    return { schema: SCHEMA, manifest: m, rows: m.rows.map(r => ({ id: r.id, label: r.label, expected: r.expected, actual: null, status: 'pending', sourceId: null, packetId: null })), submissions: [], operations: [] };
  }
  function next(state, patch) { return freeze(Object.assign({}, state, patch)); }
  function packetShape(packet) {
    return isRecord(packet) && own(packet, 'batch') && own(packet, 'revision') && own(packet, 'packetId') && own(packet, 'rows') && nonEmptyText(packet.batch) && nonEmptyText(packet.revision) && nonEmptyText(packet.packetId) && Array.isArray(packet.rows);
  }
  function validatePacket(state, packet) {
    if (!packetShape(packet)) return [{ code: 'INVALID_PACKET', message: 'packet shape is invalid' }];
    if (!packet.rows.length) return [{ code: 'INVALID_PACKET', message: 'packet rows must not be empty' }];
    if (packet.rows.length > MAX_ROWS) return [{ code: 'LIMIT_EXCEEDED', message: 'packet has too many rows' }];
    if (canonical(packet).length > MAX_PACKET_BYTES) return [{ code: 'LIMIT_EXCEEDED', message: 'packet is too large' }];
    if (packet.batch !== state.manifest.batch) return [{ code: 'BATCH_MISMATCH', message: 'packet batch does not match manifest' }];
    if (packet.revision !== state.manifest.revision) return [{ code: 'REVISION_MISMATCH', message: 'packet revision does not match manifest' }];
    const seen = new Set(); const issues = [];
    packet.rows.forEach(r => {
      if (!isRecord(r) || !own(r, 'id') || !own(r, 'sourceId') || !own(r, 'actual') || !nonEmptyText(r.id) || !nonEmptyText(r.sourceId) || !nonEmptyText(r.actual)) { issues.push({ code: 'INVALID_PACKET_ROW', id: r && nonEmptyText(r.id) ? r.id : null }); return; }
      if (seen.has(r.id)) issues.push({ code: 'DUPLICATE_PACKET_ID', id: r.id });
      seen.add(r.id);
      const expected = state.manifest.rows.find(x => x.id === r.id);
      if (!expected) issues.push({ code: 'UNKNOWN_ROW', id: r.id });
    });
    return issues;
  }
  function apply(state, packet) {
    if (!state || state.schema !== SCHEMA) fail('INVALID_STATE', 'state was not created by BatchProof');
    if (state.operations.length >= MAX_OPERATIONS) fail('LIMIT_EXCEEDED', 'operation history limit reached');
    let p;
    try { p = clone(packet); } catch (_) { p = null; }
    const packetId = p && nonEmptyText(p.packetId) ? p.packetId : null;
    const prior = state.submissions.find(x => x.packet && x.packet.packetId === packetId);
    if (prior) {
      const same = canonical(prior.packet) === canonical(p);
      const op = { packetId, status: same ? 'idempotent' : 'rejected', issues: same ? [] : [{ code: 'PACKET_ID_CONFLICT', message: 'packetId already has different content' }] };
      return next(state, { submissions: state.submissions.concat([{ packet: p, replay: true }]), operations: state.operations.concat([op]) });
    }
    const issues = validatePacket(state, p);
    if (issues.length) {
      const op = { packetId, status: 'rejected', issues };
      return next(state, { submissions: state.submissions.concat([{ packet: p, replay: false }]), operations: state.operations.concat([op]) });
    }
    const rows = state.rows.map(row => {
      const incoming = p.rows.find(x => x.id === row.id);
      if (!incoming) return row;
      const good = incoming.sourceId === row.id && incoming.actual === row.expected;
      return Object.assign({}, row, { actual: incoming.actual, sourceId: incoming.sourceId, packetId: p.packetId, status: good ? 'ok' : 'blocked' });
    });
    const rowIssues = p.rows.filter(r => r.sourceId !== r.id || r.actual !== state.manifest.rows.find(m => m.id === r.id).expected)
      .map(r => ({ code: r.sourceId !== r.id ? 'SOURCE_MISMATCH' : 'TEXT_MISMATCH', id: r.id }));
    const op = { packetId: p.packetId, status: 'accepted', issues: rowIssues };
    return next(state, { rows, submissions: state.submissions.concat([{ packet: p, replay: false }]), operations: state.operations.concat([op]) });
  }
  function create(manifest) { return freeze(baseState(manifest)); }
  function report(state) {
    const rows = state.rows.map(r => ({ id: r.id, label: r.label, expected: r.expected, actual: r.actual, sourceId: r.sourceId, packetId: r.packetId, status: r.status }));
    const issues = state.operations.flatMap(op => op.issues.map(i => Object.assign({ packetId: op.packetId }, i)));
    const done = rows.filter(r => r.status === 'ok').length;
    return { ready: rows.length > 0 && done === rows.length, done, total: rows.length, rows, issues };
  }
  function checkpoint(state) {
    return clone({ schema: SCHEMA, manifest: state.manifest, submissions: state.submissions.map(x => x.packet), operations: state.operations });
  }
  function restore(manifest, cp) {
    if (!isRecord(cp) || cp.schema !== SCHEMA || !Array.isArray(cp.submissions) || !Array.isArray(cp.operations)) fail('INVALID_CHECKPOINT', 'checkpoint shape is invalid');
    if (cp.submissions.length > MAX_OPERATIONS || cp.operations.length > MAX_OPERATIONS) fail('LIMIT_EXCEEDED', 'checkpoint history exceeds replay limits');
    if (cp.submissions.length !== cp.operations.length) fail('CHECKPOINT_TAMPERED', 'checkpoint submission and operation counts differ');
    const initial = create(manifest);
    if (canonical(initial.manifest) !== canonical(cp.manifest)) fail('MANIFEST_MISMATCH', 'checkpoint manifest differs from supplied manifest');
    let rebuilt = initial;
    cp.submissions.forEach(packet => { rebuilt = apply(rebuilt, packet); });
    if (canonical(rebuilt.operations) !== canonical(cp.operations)) fail('CHECKPOINT_TAMPERED', 'checkpoint history failed strict replay');
    return rebuilt;
  }
  function deliver(state) {
    const r = report(state);
    if (!r.ready) fail('NOT_READY', 'batch is not ready for delivery', r);
    return clone({ batch: state.manifest.batch, revision: state.manifest.revision, rows: r.rows, operations: state.operations });
  }
  return Object.freeze({ create, apply, report, checkpoint, restore, deliver });
});
