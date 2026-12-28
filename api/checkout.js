// POST /api/checkout {tier,gateway,email,name} -> {url}. Same flow for Whop and Paystack.
const L = require('./_lib');
module.exports = async (req, res) => {
  if (req.method !== 'POST') return L.json(res, 405, { error: 'POST only' });
  const b = await L.readJson(req), tier = b.tier, gw = b.gateway, price = L.PRICES[tier];
  if (!price || !['whop', 'paystack'].includes(gw) || !L.okEmail(b.email)) return L.json(res, 400, { error: 'Check your details and try again.' });
  const email = b.email.trim().toLowerCase(), name = String(b.name || '').slice(0, 60);
  // contact is already created at the quiz; nothing to tag on the free plan
  try {
    if (gw === 'whop') {
      const base = process.env['WHOP_URL_' + tier.toUpperCase()];
      if (!base) return L.json(res, 501, { error: 'Whop checkout for this plan is not configured yet.' });
      const u = new URL(base); u.searchParams.set('email', email); return L.json(res, 200, { url: u.toString() });
    }
    const secret = process.env.PAYSTACK_SECRET_KEY;
    if (!secret) return L.json(res, 501, { error: 'Paystack is not configured yet.' });
    const cur = (process.env.PAYSTACK_CURRENCY || 'USD').toUpperCase();
    const unit = cur === 'NGN' ? price * Number(process.env.USD_NGN_RATE || 0) : price;
    if (!unit) return L.json(res, 501, { error: 'Set USD_NGN_RATE for NGN pricing.' });
    const r = await fetch('https://api.paystack.co/transaction/initialize', { method: 'POST', headers: { Authorization: 'Bearer ' + secret, 'content-type': 'application/json' },
      body: JSON.stringify({ email, amount: Math.round(unit * 100), currency: cur, callback_url: L.site() + '/' + L.NEXT[tier], metadata: { tier, name } }) });
    const j = await r.json();
    if (!j.status) { console.error('paystack init failed:', j.message); return L.json(res, 502, { error: 'Paystack could not start this payment.', detail: String(j.message || '').slice(0, 200) }); }
    return L.json(res, 200, { url: j.data.authorization_url });
  } catch (e) { console.error(e.message); return L.json(res, 502, { error: 'Could not open checkout. Please try again.' }); }
};
