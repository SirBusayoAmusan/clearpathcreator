"""API smoke test. Start `python server.py` first; uses a development SQLite database."""
import http.cookiejar, json, os, sqlite3, urllib.error, urllib.request, uuid

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:4173")
DB_PATH = os.environ.get("DATABASE_PATH", "./clearpath.db")
http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

def call(path, payload=None, method=None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=body,
        headers={"Content-Type": "application/json"},
        method=method or ("POST" if body is not None else "GET"))
    try:
        with http.open(req, timeout=15) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if "json" in resp.headers.get("Content-Type", "") else raw.decode()
    except urllib.error.HTTPError as e:
        raw=e.read()
        try: data=json.loads(raw)
        except Exception: data=raw.decode(errors="replace")
        return e.code,data

assert call("/api/health")[0] == 200
assert call("/api/workspace", {"workspace": {"content": "anonymous write"}})[0] == 401
catalog_response=call("/api/opportunities")[1]
catalog=catalog_response["opportunities"]
assert len(catalog)==300 and len({x["niche"] for x in catalog})==25
assert all("intent_tags" in x and "build_effort" in x and "source" in x for x in catalog)
profile={"knowledge":["skincare and beauty"],"topic":"skincare routine","audience":"Women professionals","preferred_product_type":"Workbook","time":"2–5 hours","goal":"Create a creative practice"}
status,report=call("/api/opportunities",{"profile":profile})
assert status==200 and len(report["opportunities"])==12 and report["total_available"]==300
assert report["opportunity"]["score_breakdown"]["intent_alignment"]>=90 and "skincare" in report["opportunity"]["name"].lower(),report["opportunity"]
assert report["opportunity"]["score_label"]=="Intent match"
assert "market-demand signal" in report["score_note"]
email="smoke+"+uuid.uuid4().hex[:10]+"@example.test"
status,account=call("/api/auth/register",{"email":email,"name":"Smoke Test","password":"StrongPass123","profile":profile,"opportunity":report["opportunity"]})
assert status==201 and account["user"]["xp"]==20,account
assert call("/api/me")[1]["user"]["email"]==email
assert call("/api/generate",{"action":"content","idea":"Smoke Product"})[0]==402
# Exercise Pro workflow locally without making a real Stripe charge.
with sqlite3.connect(DB_PATH) as con: con.execute("UPDATE users SET subscription_status='active' WHERE email=?",(email,))
assert call("/api/me")[1]["user"]["is_pro"] is True
assert call("/api/generate",{"action":"outline","idea":"Smoke Product","profile":profile,"opportunity":report["opportunity"]})[1]["source"]=="Clearpath local template"
content=call("/api/generate",{"action":"content","idea":"Smoke Product","outline":["Prepare","Practice"],"opportunity":report["opportunity"]})
assert content[0]==200 and "Author note" in content[1]["content"]
assert call("/api/generate",{"action":"sales","idea":"Smoke Product","profile":profile,"opportunity":report["opportunity"]})[1]["source"]=="Clearpath local template"
assert len(call("/api/generate",{"action":"pinterest","idea":"Smoke Product","opportunity":report["opportunity"]})[1]["pins"])==10
assert len(call("/api/generate",{"action":"calendar","idea":"Smoke Product","opportunity":report["opportunity"]})[1]["calendar"])==30
assert call("/api/workspace",{"workspace":{"content":"# Saved product","status":"BUILDING"}})[0]==200
assert call("/api/workspace",{"workspace":{"payment":{"checkout_url":"http://invalid.example"}}})[0]==400
saved=call("/api/workspace",{"workspace":{"sales":{"headline":"My first product"},"payment":{"provider":"Other","checkout_url":"https://checkout.example/pay","currency":"NGN","price":"2500"}}})
assert saved[0]==200 and saved[1]["workspace"]["payment"]["currency"]=="NGN"
status,live=call("/api/publish",{})
assert status==200,live
public_page=call(live["url"])
assert public_page[0]==200,(live,public_page)
status,sale=call("/api/sales",{"amount":"2500","currency":"NGN","customer_label":"order-test"})
assert status==201 and sale["workspace"]["status"]=="FIRST_SALE",sale
assert call("/api/sales")[1]["totals"]["NGN"]==2500
assert call("/api/auth/logout",{})[0]==200
assert call("/api/auth/login",{"email":email,"password":"StrongPass123"})[0]==200
assert call("/api/me")[1]["workspace"]["content"]=="# Saved product"
print("PASS: 300-entry local idea catalog → rule-based intent match → free-to-Pro gate → no-AI product/sales/Pinterest/calendar templates → hosted page → first-sale persistence")
