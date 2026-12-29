// POST /api/redeem {tier,email,name,code}: skips payment when the code matches PREVIEW_CODE (set in Vercel).
// Runs the same steps as a paid order: creates the systeme.io contact, enrols in the course (not for the ebook), tags it, returns the next page.
const L = require('./_lib');
const same = (a, b) => { const x = Buffer.from(String(a)), y = Buffer.from(String(b)); return x.length === y.length && L.crypto.timingSafeEqual(x, y); };
module.exports = async (req, res) => {
  if (req.method !== 'POST') return L.json(res, 405, { error: 'POST only' });
  const b = await L.readJson(req), want = process.env.PREVIEW_CODE;
  const tier = L.PRICES[b.tier] ? b.tier : null;
  if (!want || !tier || !L.okEmail(b.email)) return L.json(res, 400, { error: 'That code did not work.' });
  if (!same(String(b.code || '').trim().toLowerCase(), want.trim().toLowerCase())) return L.json(res, 400, { error: 'That code did not work.' });
  try {
    const id = await L.upsertContact(b.email.trim().toLowerCase(), String(b.name || '').slice(0, 60));
    let en = null; if (L.OWNS[tier] !== 'ebook') en = await L.enroll(id);
    await L.addTags(id, ['test-code']);
    return L.json(res, 200, { ok: true, next: L.NEXT[tier], enroll: en });
  } catch (e) { console.error('redeem failed', e.message); return L.json(res, 502, { error: 'Could not unlock access. Please try again.' }); }
};
