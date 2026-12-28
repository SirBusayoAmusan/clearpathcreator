// POST /api/subscribe  {name,email,result,blocker,goal}: creates the contact in systeme.io and tags it from the quiz.
const L = require('./_lib');
module.exports = async (req, res) => {
  if (req.method !== 'POST') return L.json(res, 405, { error: 'POST only' });
  const b = await L.readJson(req);
  if (!L.okEmail(b.email)) return L.json(res, 400, { error: 'Invalid email' });
  const result = ['starter', 'builder', 'launcher'].includes(b.result) ? b.result : 'starter';
  try {
    const id = await L.upsertContact(b.email.trim().toLowerCase(), String(b.name || '').slice(0, 60));
    await L.addTags(id, [process.env.QUIZ_TAG || 'quiz-lead']);  // free plan: one tag for everyone who submits name + email
    return L.json(res, 200, { ok: true });
  } catch (e) { console.error(e.message); return L.json(res, 502, { error: 'Could not save your details. Please try again.', detail: String(e.message).slice(0, 300) }); }
};
