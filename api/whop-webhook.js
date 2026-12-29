// POST /api/whop-webhook  (add in Whop dashboard > Developer > Webhooks). Verified with the Standard Webhooks scheme.
// NOTE: Whop's payload shape can change; log one real test event and adjust pick() if needed.
const L = require('./_lib');
function verify(raw, h, secret) {
  const id = h['webhook-id'], ts = h['webhook-timestamp'], sigs = String(h['webhook-signature'] || '');
  if (!id || !ts || !sigs || Math.abs(Date.now() / 1000 - Number(ts)) > 600) return false;
  const msg = id + '.' + ts + '.' + raw.toString();
  const s = String(secret || ''), keys = [Buffer.from(s.replace(/^(whsec_|ws_)/, ''), 'base64'), Buffer.from(s, 'utf8'), Buffer.from(Buffer.from(s, 'utf8').toString('base64'), 'base64')];
  return keys.some((k) => { const exp = L.crypto.createHmac('sha256', k).update(msg).digest('base64'); return sigs.split(' ').some((x) => x.split(',')[1] === exp); });
}
const pick = (d) => ({ email: (d.user && d.user.email) || d.email || (d.member && d.member.email) || (d.customer && d.customer.email), plan: (d.plan && d.plan.id) || d.plan_id || (d.product && d.product.id) });
module.exports = async (req, res) => {
  const raw = await L.readRaw(req);
  if (!verify(raw, req.headers, process.env.WHOP_WEBHOOK_SECRET)) return L.json(res, 401, { error: 'bad signature' });
  let ev = {}; try { ev = JSON.parse(raw.toString()); } catch {}
  if (/payment[._]succeeded|membership[._]went[._]valid/.test(ev.type || ev.action || '')) {
    const { email, plan } = pick(ev.data || {}); let map = {}; try { map = JSON.parse(process.env.WHOP_PLAN_MAP || '{}'); } catch {}
    const own = L.OWNS[map[plan]];
    if (own && email) { try { const id = await L.upsertContact(email.toLowerCase(), ''); if (own !== 'ebook') await L.enroll(id); if (map[plan] === 'test') await L.addTags(id, ['test-purchase']); } catch (e) { console.error(e.message); return L.json(res, 500, { error: 'retry' }); } }
  }
  return L.json(res, 200, { ok: true });
};
module.exports.config = { api: { bodyParser: false } };
