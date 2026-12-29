// Shared helpers for the serverless functions. No dependencies. Node 18+.
const crypto = require('crypto');
const SYS = 'https://api.systeme.io/api';

const PRICES = { ebook: 5, bundle: 25, vip: 200, up_bundle: 20, up_vip: 175, test: 0.08 };
// where to send the buyer after paying (Paystack callback; set the same URLs on your Whop plans)
const NEXT = { ebook: 'upsell.html?from=ebook', bundle: 'upsell.html?from=bundle', vip: 'thanks.html?tier=vip', up_bundle: 'upsell.html?from=bundle', up_vip: 'thanks.html?tier=vip', test: 'thanks.html?tier=bundle' };
// what a payment unlocks (tag suffix used for automations: bought-<value>)
const OWNS = { ebook: 'ebook', bundle: 'bundle', vip: 'vip', up_bundle: 'bundle', up_vip: 'vip', test: 'bundle' };

const json = (res, code, obj) => { res.statusCode = code; res.setHeader('content-type', 'application/json'); res.setHeader('cache-control', 'no-store'); res.end(JSON.stringify(obj)); };
const readRaw = (req) => new Promise((ok, no) => { const c = []; req.on('data', (d) => c.push(d)); req.on('end', () => ok(Buffer.concat(c))); req.on('error', no); });
async function readJson(req) { if (req.body && typeof req.body === 'object') return req.body; const raw = await readRaw(req); try { return JSON.parse(raw.toString() || '{}'); } catch { return {}; } }
const okEmail = (e) => typeof e === 'string' && /^\S+@\S+\.\S+$/.test(e) && e.length < 200;

async function sys(path, method = 'GET', body) {
  const key = process.env.SYSTEME_API_KEY;
  if (!key) throw new Error('SYSTEME_API_KEY not set');
  const r = await fetch(SYS + path, { method, headers: { 'X-API-Key': key, 'content-type': 'application/json', accept: 'application/json' }, body: body ? JSON.stringify(body) : undefined });
  const text = await r.text(); let j = {}; try { j = JSON.parse(text); } catch {}
  if (!r.ok) { const e = new Error('systeme ' + r.status + ' ' + path + ' ' + text.slice(0, 200)); e.status = r.status; throw e; }
  return j;
}
const tagCache = {};
async function tagId(name) {
  if (tagCache[name]) return tagCache[name];
  let page = await sys('/tags?limit=100&query=' + encodeURIComponent(name));
  let hit = (page.items || []).find((t) => t.name === name);
  if (!hit) hit = await sys('/tags', 'POST', { name });
  return (tagCache[name] = hit.id);
}
async function upsertContact(email, name, extra) {
  const fields = []; if (name) fields.push({ slug: 'first_name', value: name });
  (extra || []).forEach((f) => f.value && fields.push(f));
  try { const c = await sys('/contacts', 'POST', { email, fields }); return c.id; }
  catch (e) {
    if (e.status === 422 || e.status === 409) { const l = await sys('/contacts?email=' + encodeURIComponent(email)); const c = (l.items || [])[0]; if (c) return c.id; }
    throw e;
  }
}
async function addTags(contactId, names) { for (const n of names) { try { await sys('/contacts/' + contactId + '/tags', 'POST', { tagId: await tagId(n) }); } catch (e) { console.error('tag fail', n, e.message); } } }
async function enroll(contactId) {
  const c = process.env.SYSTEME_COURSE_ID; if (!c) return { ok: false, error: 'SYSTEME_COURSE_ID not set' };
  try { await sys('/school/courses/' + c + '/enrollments', 'POST', { contactId, accessType: 'full_access' }); return { ok: true }; }
  catch (e) { console.error('enroll fail', e.message); return { ok: false, error: e.message }; }
}
const site = () => (process.env.SITE_URL || '').replace(/\/$/, '');
module.exports = { PRICES, NEXT, OWNS, json, readRaw, readJson, okEmail, sys, upsertContact, addTags, enroll, site, crypto };
