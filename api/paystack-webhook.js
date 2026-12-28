// POST /api/paystack-webhook  (set this URL in Paystack > Settings > API Keys & Webhooks)
const L = require('./_lib');
module.exports = async (req, res) => {
  const raw = await L.readRaw(req), secret = process.env.PAYSTACK_SECRET_KEY;
  const sig = L.crypto.createHmac('sha512', secret || '').update(raw).digest('hex');
  if (!secret || sig !== req.headers['x-paystack-signature']) return L.json(res, 401, { error: 'bad signature' });
  let ev = {}; try { ev = JSON.parse(raw.toString()); } catch {}
  if (ev.event === 'charge.success') {
    const tier = ev.data && ev.data.metadata && ev.data.metadata.tier, email = ev.data && ev.data.customer && ev.data.customer.email, own = L.OWNS[tier];
    if (own && email) { try { const id = await L.upsertContact(email.toLowerCase(), ev.data.metadata.name || ''); await L.addTags(id, ['customer', 'bought-' + own, 'paid-paystack']); if (own !== 'ebook') await L.enroll(id); } catch (e) { console.error(e.message); return L.json(res, 500, { error: 'retry' }); } }
  }
  return L.json(res, 200, { ok: true });
};
module.exports.config = { api: { bodyParser: false } };
