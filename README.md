# Clearpath course funnel: setup

Static site (no build) + 4 small serverless functions in /api (Vercel). systeme.io keeps contacts, tags, emails and automations.

## Flow
Landing > quiz (email captured, tagged) > result > order ($5 ebook / $25 bundle / $35 course / $200 VIP) > upsell > thanks.
Upsells: ebook > +$20 bundle; bundle > +$175 VIP; course > +$165 VIP. Pay with Whop or Paystack (same screen, same steps).

## 1. Deploy
Create a Vercel project from this folder, add the env vars from `.env.example`, point a subdomain (e.g. learn.clearpath.click) at it.

## 2. systeme.io
Settings > Public API keys > create key > SYSTEME_API_KEY. Tags are created automatically:
lead-quiz, quiz-starter/builder/launcher, blocker-1..5, checkout-started, checkout-<tier>, customer, bought-ebook/bundle/course/vip, paid-whop, paid-paystack.
Automation rules to create (trigger "tag added"): quiz-<type> > result email series; checkout-started > abandoned-checkout email after 1 hour unless customer; bought-ebook > delivery + upsell email; bought-bundle / bought-course > access + VIP email; bought-vip > access + group invite.
Set SYSTEME_COURSE_ID to auto-enrol buyers in the course (not ebook-only).

## 3. Paystack
Secret key > PAYSTACK_SECRET_KEY. Webhook URL: https://YOUR-DOMAIN/api/paystack-webhook. Currency USD must be enabled on your account, or set PAYSTACK_CURRENCY=NGN and USD_NGN_RATE.

## 4. Whop
Create 7 one-time plans (ebook, bundle, course, vip, up_bundle, up_vip, up_vip_course). On each plan set the redirect after purchase:
ebook > /upsell.html?from=ebook; bundle > /upsell.html?from=bundle; course > /upsell.html?from=course; vip > /thanks.html?tier=vip; up_bundle > /upsell.html?from=bundle; up_vip and up_vip_course > /thanks.html?tier=vip.
Put each plan's checkout link in WHOP_URL_<TIER>, map plan IDs in WHOP_PLAN_MAP, webhook URL https://YOUR-DOMAIN/api/whop-webhook, signing secret in WHOP_WEBHOOK_SECRET.

## Not verified yet
systeme.io API endpoint shapes and the Whop webhook payload/signature were written from docs I could not fetch. Run one real test purchase per gateway and check the Vercel function logs.
