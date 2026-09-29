#!/usr/bin/env python3
"""Clearpath Creator: deployable, standard-library Python + SQLite web app."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib, hmac, html, json, os, re, secrets, sqlite3, ssl, urllib.request, urllib.error
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
DB_PATH = os.environ.get("DATABASE_PATH", str(ROOT / "clearpath.db"))
PORT = int(os.environ.get("PORT", "4173"))
COOKIE = "clearpath_session"
SESSION_DAYS = 30
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip().lower()
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_PRICE_ID = os.environ.get("STRIPE_PRICE_ID", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
APP_BASE_URL = os.environ.get("APP_BASE_URL", os.environ.get("RENDER_EXTERNAL_URL", "")).rstrip("/")


def now(): return datetime.now(timezone.utc).isoformat()

# Entire discovery and draft workflow runs from this bundled local taxonomy.
CATALOG_PATH = ROOT / "opportunity_catalog.json"
CATALOG_BYTES = CATALOG_PATH.read_bytes()
SEED_OPPORTUNITIES = json.loads(CATALOG_BYTES)
CATALOG_VERSION = hashlib.sha256(CATALOG_BYTES).hexdigest()


def db(): 
    path = Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init_db():
    with db() as c:
        c.executescript("""
          CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            name TEXT NOT NULL,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            xp INTEGER NOT NULL DEFAULT 0,
            subscription_status TEXT NOT NULL DEFAULT 'free',
            stripe_customer_id TEXT,
            stripe_subscription_id TEXT
          );
          CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS profiles(
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS workspaces(
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS analytics(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            event TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS sales(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            amount_minor INTEGER NOT NULL,
            currency TEXT NOT NULL,
            customer_label TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
          );
          CREATE INDEX IF NOT EXISTS sales_owner ON sales(user_id,created_at);
          CREATE TABLE IF NOT EXISTS auth_attempts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            address TEXT NOT NULL,
            route TEXT NOT NULL,
            created_at TEXT NOT NULL
          );
          CREATE INDEX IF NOT EXISTS auth_attempts_window ON auth_attempts(address,route,created_at);
          CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
          CREATE TABLE IF NOT EXISTS opportunities(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            niche TEXT NOT NULL,
            topic TEXT NOT NULL,
            problem TEXT NOT NULL,
            audience TEXT NOT NULL,
            keywords TEXT NOT NULL,
            product_types TEXT NOT NULL,
            demand_score INTEGER NOT NULL DEFAULT 0,
            competition_score INTEGER NOT NULL DEFAULT 0,
            monetization_score INTEGER NOT NULL DEFAULT 0,
            difficulty_score INTEGER NOT NULL DEFAULT 0,
            content_angles TEXT NOT NULL,
            intent_tags TEXT NOT NULL DEFAULT '[]',
            audience_tags TEXT NOT NULL DEFAULT '[]',
            goal_tags TEXT NOT NULL DEFAULT '[]',
            build_effort TEXT NOT NULL DEFAULT 'Focused',
            validation_prompt TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'Clearpath editorial hypothesis',
            source_url TEXT NOT NULL DEFAULT '',
            featured INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS user_opportunities(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            opportunity_id INTEGER REFERENCES opportunities(id) ON DELETE SET NULL,
            data TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'saved',
            created_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS achievements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            achievement_type TEXT NOT NULL,
            xp_awarded INTEGER NOT NULL DEFAULT 0,
            earned_at TEXT NOT NULL,
            UNIQUE(user_id,achievement_type)
          );
          CREATE TABLE IF NOT EXISTS subscriptions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            provider TEXT NOT NULL,
            provider_customer_id TEXT,
            provider_subscription_id TEXT UNIQUE,
            status TEXT NOT NULL,
            plan TEXT NOT NULL DEFAULT 'pro',
            renewal_date TEXT,
            updated_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS stripe_events(
            event_id TEXT PRIMARY KEY,
            received_at TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS app_settings(
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
          );
        """)
        # Small in-place migrations for databases created by the first MVP.
        user_cols={r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        for name,decl in [("xp","INTEGER NOT NULL DEFAULT 0"),("subscription_status","TEXT NOT NULL DEFAULT 'free'"),("stripe_customer_id","TEXT"),("stripe_subscription_id","TEXT")]:
            if name not in user_cols: c.execute(f"ALTER TABLE users ADD COLUMN {name} {decl}")
        opp_cols={r[1] for r in c.execute("PRAGMA table_info(opportunities)").fetchall()}
        for name,decl in [("intent_tags","TEXT NOT NULL DEFAULT '[]'"),("audience_tags","TEXT NOT NULL DEFAULT '[]'"),("goal_tags","TEXT NOT NULL DEFAULT '[]'"),("build_effort","TEXT NOT NULL DEFAULT 'Focused'"),("validation_prompt","TEXT NOT NULL DEFAULT ''")]:
            if name not in opp_cols: c.execute(f"ALTER TABLE opportunities ADD COLUMN {name} {decl}")
        # Replace only bundled starter rows when the data file changes; keep user data and admin-authored entries.
        current=c.execute("SELECT value FROM app_settings WHERE key='catalog_version'").fetchone()
        if not current or current[0]!=CATALOG_VERSION:
            c.execute("DELETE FROM opportunities WHERE source LIKE 'Clearpath curated hypothesis%' OR source LIKE 'Clearpath editorial hypothesis —%' OR source LIKE 'Clearpath bundled hypothesis —%'")
            legacy_slugs=("interview-ready-toolkit","freelancer-finance-system","small-business-cashflow-tracker","content-planning-toolkit","beginner-strength-starter","calmer-week-family-planner","canva-brand-starter","student-study-system","simple-meal-planning-kit","digital-declutter-workbook","first-client-freelance-kit","skincare-routine-journal","closet-edit-planner","creator-sponsorship-pipeline","ai-workflow-prompt-kit","travel-trip-planning-system")
            c.executemany("DELETE FROM opportunities WHERE slug=?",[(slug,) for slug in legacy_slugs])
        for item in SEED_OPPORTUNITIES:
            c.execute("INSERT OR IGNORE INTO opportunities(slug,name,niche,topic,problem,audience,keywords,product_types,demand_score,competition_score,monetization_score,difficulty_score,content_angles,intent_tags,audience_tags,goal_tags,build_effort,validation_prompt,source,source_url,featured,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(
              item["slug"],item["name"],item["niche"],item["topic"],item["problem"],item["audience"],json.dumps(item["keywords"]),json.dumps(item["product_types"]),0,0,0,0,json.dumps(item["content_angles"]),json.dumps(item["intent_tags"]),json.dumps(item["audience_tags"]),json.dumps(item["goal_tags"]),item["build_effort"],item["validation_prompt"],item["source"],item.get("source_url",""),int(bool(item.get("featured"))),now()))
        c.execute("INSERT INTO app_settings(key,value) VALUES('catalog_version',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(CATALOG_VERSION,))


def default_workspace(idea=""):
    return {
      "idea": idea or "Your first product", "status": "OPPORTUNITY_FOUND",
      "content": "", "outline": [], "sales": {"headline": "", "subhead": "", "description": "", "includes": "", "faq": ""},
      "validation": {"Interested": 0, "Maybe": 0, "Would pay": 0, "No": 0, "notes": ""},
      "launch": {"calendar": [], "channels": ["Email","Pinterest"], "duration": 7, "pinterest_pins": []},
      "saved_ideas": [], "payment": {"provider": "", "checkout_url": "", "price": "", "currency": ""},
      "published": False, "slug": "", "updated_at": now()
    }


MATCH_STOPWORDS={"the","and","for","with","from","into","your","you","a","an","to","of","in","on","at","by","or","as","is","it","this","that","my","our","their","women","woman","womens","women's","idea","product","digital","help","make","build","create","want","would","like","know","about","something","people","who","could","might","other","not","sure","yet","more","less","than","hours","per","week"}
GOAL_TAG_MAP={
 "income":["side_income","business_growth"],"extra income":["side_income","business_growth"],"side income":["side_income","business_growth"],
 "business":["business_growth","side_income"],"monetize":["business_growth","teach_skills"],"expertise":["teach_skills","business_growth"],
 "audience":["audience_growth","creative_expression"],"flexibility":["flexible_work","time_management"],"share what i know":["teach_skills","audience_growth","creative_expression"],"explore before":["creative_expression","confidence"],"replace my income":["business_growth","flexible_work"],
 "creative":["creative_expression"],"experiment":["creative_expression"],"confidence":["confidence","career_growth"],"career":["career_growth"],
}

def _tokens(value):
    if isinstance(value,(list,tuple,set)): value=" ".join(str(v) for v in value)
    words=set()
    for word in re.findall(r"[a-z0-9]+",str(value).lower()):
        if word.endswith("ies") and len(word)>4: word=word[:-3]+"y"
        elif word.endswith("s") and len(word)>4 and not word.endswith(("ss","us","is")): word=word[:-1]
        if len(word)>2 and word not in MATCH_STOPWORDS: words.add(word)
    return words

def _catalog_rows(c):
    rows=c.execute("SELECT * FROM opportunities ORDER BY featured DESC,niche,name").fetchall()
    return [{"id":r["id"],"slug":r["slug"],"name":r["name"],"niche":r["niche"],"topic":r["topic"],"problem":r["problem"],"audience":r["audience"],"keywords":json.loads(r["keywords"]),"intent_tags":json.loads(r["intent_tags"]),"audience_tags":json.loads(r["audience_tags"]),"goal_tags":json.loads(r["goal_tags"]),"product_types":json.loads(r["product_types"]),"build_effort":r["build_effort"],"content_angles":json.loads(r["content_angles"]),"validation_prompt":r["validation_prompt"],"source":r["source"],"source_url":r["source_url"],"featured":bool(r["featured"]),"last_updated":r["updated_at"]} for r in rows]

def opportunities_for(profile,c):
    knowledge=profile.get("knowledge",[])
    if isinstance(knowledge,str): knowledge=[knowledge]
    topic=str(profile.get("topic") or "")
    answer=str(profile.get("answer") or "")
    query_terms=_tokens([*knowledge,topic,answer])
    focus_terms=_tokens(topic) if topic else set(query_terms)
    secondary_terms=_tokens([*knowledge,answer])-focus_terms
    focus_phrase=" ".join(re.findall(r"[a-z0-9]+",topic.lower()))
    preferred=str(profile.get("preferred_product_type") or "")
    if not preferred and profile.get("formats"):
        preferred=str(profile["formats"][0] if isinstance(profile["formats"],list) else profile["formats"])
    preferred_terms=_tokens(preferred)
    audience=str(profile.get("audience") or "")
    audience_terms=_tokens(audience)
    goal=str(profile.get("goal") or "").lower()
    goal_terms=set(tag for phrase,tags in GOAL_TAG_MAP.items() if phrase in goal for tag in tags)
    time=str(profile.get("time",profile.get("time_available",""))).lower()
    results=[]
    for item in _catalog_rows(c):
        specific_terms=_tokens([item["name"],item["topic"]]);domain_terms=_tokens(item["niche"]);all_item_terms=_tokens([item["keywords"],item["intent_tags"]])
        item_terms=specific_terms|domain_terms|all_item_terms
        overlap=sorted(query_terms & item_terms)
        focus_specific=focus_terms & specific_terms;focus_domain=focus_terms & domain_terms
        focus_alias=focus_terms & (all_item_terms-specific_terms-domain_terms)
        focus_text=" ".join(re.findall(r"[a-z0-9]+",(item["name"]+" "+item["topic"]).lower()))
        direct_phrase=bool(focus_phrase and len(focus_terms)>=2 and focus_phrase in focus_text)
        if direct_phrase:intent=100
        elif focus_specific:intent=30+min(56,len(focus_specific)*25)+min(12,len(focus_domain)*4)
        elif focus_domain:intent=52+min(36,len(focus_domain)*12)
        elif focus_alias:intent=44+min(32,len(focus_alias)*15)
        elif focus_terms:intent=20
        else:intent=52+min(40,len(overlap)*8)
        intent=max(0,min(100,intent))
        product_match=bool(preferred_terms & (_tokens(item["product_types"])|_tokens(item["name"])))
        format_fit=92 if product_match else (72 if not preferred or "not sure" in preferred.lower() else 55)
        audience_match=bool(audience_terms & (_tokens([item["audience"],item["audience_tags"]])))
        audience_fit=88 if audience_match else (68 if not audience else 54)
        item_goals=set(item["goal_tags"])
        goal_fit=88 if goal_terms & item_goals else (68 if not goal else 56)
        effort=item["build_effort"]
        if "less than 2" in time or "under 2" in time: time_fit=92 if effort=="Light" else 62
        elif "2–5" in time or "2-5" in time: time_fit=90 if effort=="Light" else 78
        elif "5–10" in time or "5-10" in time or "10+" in time: time_fit=90
        else: time_fit=75
        score=round(.70*intent+.12*format_fit+.08*audience_fit+.06*goal_fit+.04*time_fit)
        reasons=[]
        if overlap: reasons.append("Matches your intent: "+", ".join(overlap[:4]))
        elif not query_terms: reasons.append("A popular starting category in the preloaded library")
        else: reasons.append("An adjacent idea from the preloaded library; refine your topic for a closer fit")
        if product_match: reasons.append("Includes your preferred format")
        if audience_match: reasons.append("Fits the audience you selected")
        if time: reasons.append(f"Estimated build scope: {effort.lower()}")
        entry={**item,"fit_score":score,"opportunity_score":score,"score_label":"Intent match","score_note":"A transparent, rules-based comparison of your words and preferences against Clearpath’s bundled catalog tags. It measures fit—not market demand or a chance of sales.","score_breakdown":{"intent_alignment":intent,"audience_context":audience_fit,"format_fit":format_fit,"goal_alignment":goal_fit,"time_fit":time_fit},"match_score":intent,"match_reason":reasons,"format":preferred.title() if preferred and preferred.lower()!="not sure yet" else " + ".join(item["product_types"][:2]),"positioning":f"A starting concept for {item['audience'].lower()} to explore {item['topic'].lower()}.","market_note":"Preloaded editorial idea only. No live research, demand, trend, sales, or competition data is attached.","first_validation":item["validation_prompt"]}
        results.append(entry)
    results.sort(key=lambda x:(x["fit_score"],x["score_breakdown"]["intent_alignment"],x["score_breakdown"]["format_fit"],x["featured"]),reverse=True)
    return results[:12]

def opportunity_for(profile,c=None):
    if c is None:
        with db() as con:
            items=opportunities_for(profile,con)
            return items[0] if items else {}
    items=opportunities_for(profile,c)
    return items[0] if items else {}


LEVELS=[(0,"Explorer"),(50,"Idea Hunter"),(100,"Builder"),(300,"Creator"),(550,"Seller"),(1000,"Product Operator")]


def user_public(c,user_id):
    r=c.execute("SELECT id,email,name,xp,subscription_status FROM users WHERE id=?",(user_id,)).fetchone()
    if not r:return None
    xp=r["xp"] or 0; level=LEVELS[0][1];next_xp=None
    for threshold,label in LEVELS:
        if xp>=threshold: level=label
        elif next_xp is None: next_xp=threshold
    return {"id":r["id"],"email":r["email"],"name":r["name"],"xp":xp,"level":level,"next_level_xp":next_xp,"subscription_status":r["subscription_status"],"is_pro":r["subscription_status"] in ("active","trialing"),"is_admin":bool(ADMIN_EMAIL and r["email"].lower()==ADMIN_EMAIL)}


def award_xp(c,user_id,event,xp,achievement):
    try:c.execute("INSERT INTO achievements(user_id,achievement_type,xp_awarded,earned_at) VALUES(?,?,?,?)",(user_id,achievement,xp,now()))
    except sqlite3.IntegrityError:return False
    c.execute("UPDATE users SET xp=xp+? WHERE id=?",(xp,user_id))
    return True


XP_EVENTS={"validation_completed":(50,"Validated"),"product_content_generated":(200,"Builder"),"sales_page_saved":(250,"Published"),"first_sale_recorded":(200,"First Sale")}


def create_session(c, user_id):
    token = secrets.token_urlsafe(36)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat()
    c.execute("INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,?)", (token, user_id, expires))
    return token


def pass_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 260000).hex()


def safe_url(value):
    try:
        p = urlparse(value.strip())
        return p.scheme == "https" and bool(p.netloc) and not any(ch in value for ch in "\r\n")
    except Exception: return False


def log_event(c, user_id, event, details=None):
    c.execute("INSERT INTO analytics(user_id,event,details,created_at) VALUES(?,?,?,?)", (user_id, event[:80], json.dumps(details or {}, ensure_ascii=False), now()))




class Handler(BaseHTTPRequestHandler):
    server_version = "Clearpath/1.0"

    def send_bytes(self, status, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str): body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'; object-src 'none'")
        if extra:
            for k,v in extra: self.send_header(k,v)
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(body)

    def json_out(self, status, data, extra=None):
        self.send_bytes(status, json.dumps(data, ensure_ascii=False).encode(), extra=extra)

    def body(self):
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 1_000_000)
            return json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError): raise ValueError("Please send valid JSON.")

    def session_user(self, c):
        token = self.cookies().get(COOKIE)
        if not token: return None
        row = c.execute("SELECT u.id FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires_at>?", (token, now())).fetchone()
        return user_public(c,row["id"]) if row else None

    def cookies(self):
        out = {}
        for bit in (self.headers.get("Cookie", "") or "").split(";"):
            if "=" in bit:
                k,v=bit.strip().split("=",1); out[k]=v
        return out

    def rate_limited(self, route, limit=12):
        # Bound account creation and password guessing per client over a rolling 15-minute window.
        address=self.headers.get("X-Forwarded-For","").split(",")[0].strip() or self.client_address[0]
        cutoff=(datetime.now(timezone.utc)-timedelta(minutes=15)).isoformat()
        with db() as c:
            c.execute("DELETE FROM auth_attempts WHERE created_at<?",(cutoff,))
            count=c.execute("SELECT COUNT(*) FROM auth_attempts WHERE address=? AND route=? AND created_at>=?",(address,route,cutoff)).fetchone()[0]
            if count>=limit: return True
            c.execute("INSERT INTO auth_attempts(address,route,created_at) VALUES(?,?,?)",(address,route,now()))
        return False

    def require_user(self, c):
        user = self.session_user(c)
        if not user: self.json_out(401, {"error":"Please create an account or sign in to save your work."}); return None
        return user

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            return self.api_get(parsed.path)
        if parsed.path.startswith("/p/"):
            return self.public_product(parsed.path.split("/",2)[-1])
        public_files={"index.html"}
        requested="index.html" if parsed.path in ("/", "") else parsed.path.lstrip("/")
        if requested not in public_files:
            return self.send_bytes(404, "Not found", "text/plain; charset=utf-8")
        target = ROOT / requested
        if not target.is_file():
            return self.send_bytes(404, "Not found", "text/plain; charset=utf-8")
        mime = "text/html; charset=utf-8" if target.suffix.lower()==".html" else "application/octet-stream"
        self.send_bytes(200, target.read_bytes(), mime)

    def api_get(self, path):
        with db() as c:
            user = self.session_user(c)
            if path == "/api/health": return self.json_out(200, {"ok":True,"catalog_count":c.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0],"billing_configured":bool(STRIPE_SECRET_KEY and STRIPE_PRICE_ID and STRIPE_WEBHOOK_SECRET),"database":"sqlite"})
            if path == "/api/opportunities": return self.json_out(200,{"opportunities":_catalog_rows(c),"total":c.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0],"source_note":"Bundled editorial idea hypotheses; no live market or AI data."})
            if path == "/api/me":
                if not user: return self.json_out(200, {"user":None,"billing_configured":bool(STRIPE_SECRET_KEY and STRIPE_PRICE_ID and STRIPE_WEBHOOK_SECRET)})
                p = c.execute("SELECT data FROM profiles WHERE user_id=?",(user["id"],)).fetchone()
                w = c.execute("SELECT data FROM workspaces WHERE user_id=?",(user["id"],)).fetchone()
                return self.json_out(200,{"user":user,"profile":json.loads(p[0]) if p else {},"workspace":json.loads(w[0]) if w else default_workspace(),"billing_configured":bool(STRIPE_SECRET_KEY and STRIPE_PRICE_ID and STRIPE_WEBHOOK_SECRET)})
            if path == "/api/achievements":
                if not user:return self.json_out(401,{"error":"Sign in required"})
                rows=c.execute("SELECT achievement_type,xp_awarded,earned_at FROM achievements WHERE user_id=? ORDER BY earned_at DESC",(user["id"],)).fetchall()
                return self.json_out(200,{"achievements":[dict(r) for r in rows]})
            if path == "/api/monthly-report":
                if not user:return self.json_out(401,{"error":"Sign in required"})
                if not user["is_pro"]:return self.json_out(402,{"error":"Monthly opportunity reports are a Clearpath Pro feature."})
                row=c.execute("SELECT data FROM workspaces WHERE user_id=?",(user["id"],)).fetchone();w=json.loads(row[0]) if row else default_workspace()
                month=datetime.now(timezone.utc).strftime("%Y-%m");cached=w.get("monthly_report") or {}
                if cached.get("month")==month:return self.json_out(200,cached)
                profile_row=c.execute("SELECT data FROM profiles WHERE user_id=?",(user["id"],)).fetchone();profile=json.loads(profile_row[0]) if profile_row else {}
                ranked=opportunities_for(profile,c);current=(w.get("opportunity") or {}).get("slug")
                pool=[x for x in ranked if x.get("slug")!=current] or ranked
                offset=(int(month[:4])*12+int(month[5:]))%max(1,len(pool));rotated=(pool[offset:]+pool[:offset])
                report={"month":month,"ideas":rotated[:5],"generated_at":now(),"note":"A fresh selection from Clearpath’s curated idea library—not a claim that these topics are newly trending."}
                w["monthly_report"]=report;w["updated_at"]=now();c.execute("UPDATE workspaces SET data=?,updated_at=? WHERE user_id=?",(json.dumps(w,ensure_ascii=False),now(),user["id"]))
                c.commit()
                return self.json_out(200,report)
            if path == "/api/expand":
                if not user:return self.json_out(401,{"error":"Sign in required"})
                if not user["is_pro"]:return self.json_out(402,{"error":"Product expansion ideas are a Clearpath Pro feature."})
                row=c.execute("SELECT data FROM workspaces WHERE user_id=?",(user["id"],)).fetchone();w=json.loads(row[0]) if row else default_workspace();profile_row=c.execute("SELECT data FROM profiles WHERE user_id=?",(user["id"],)).fetchone();profile=json.loads(profile_row[0]) if profile_row else {}
                selected=(w.get("opportunity") or {}).get("niche","");ideas=[x for x in opportunities_for(profile,c) if x.get("niche")==selected and x.get("slug")!=(w.get("opportunity") or {}).get("slug")][:5]
                if len(ideas)<3:ideas=(ideas+[x for x in opportunities_for(profile,c) if x.get("slug")!=(w.get("opportunity") or {}).get("slug")])[:5]
                return self.json_out(200,{"ideas":ideas,"note":"Adjacent product hypotheses from the curated library. Validate each before building."})
            if path == "/api/admin/overview":
                if not user or not user["is_admin"]: return self.json_out(403,{"error":"Admin access is not enabled for this account."})
                metrics={"users":c.execute("SELECT COUNT(*) FROM users").fetchone()[0],"products":c.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0],"active_subscriptions":c.execute("SELECT COUNT(*) FROM users WHERE subscription_status IN ('active','trialing')").fetchone()[0],"builder_actions":c.execute("SELECT COUNT(*) FROM analytics WHERE event LIKE '%generated%' OR event LIKE '%saved%'").fetchone()[0]}
                recent=c.execute("SELECT event,COUNT(*) AS count FROM analytics GROUP BY event ORDER BY count DESC LIMIT 12").fetchall()
                return self.json_out(200,{"metrics":metrics,"events":[dict(r) for r in recent]})
            if path == "/api/admin/opportunities":
                if not user or not user["is_admin"]: return self.json_out(403,{"error":"Admin access is not enabled for this account."})
                return self.json_out(200,{"opportunities":_catalog_rows(c)})
            if path == "/api/analytics":
                if not user: return self.json_out(401,{"error":"Sign in required"})
                rows=c.execute("SELECT event,COUNT(*) AS total FROM analytics WHERE user_id=? GROUP BY event ORDER BY total DESC",(user["id"],)).fetchall()
                return self.json_out(200,{"events":[dict(x) for x in rows]})
            if path == "/api/sales":
                if not user: return self.json_out(401,{"error":"Sign in required"})
                rows=c.execute("SELECT id,amount_minor,currency,customer_label,created_at FROM sales WHERE user_id=? ORDER BY created_at DESC",(user["id"],)).fetchall()
                sales=[{"id":r["id"],"amount":r["amount_minor"]/100,"currency":r["currency"],"customer_label":r["customer_label"],"created_at":r["created_at"]} for r in rows]
                totals={r["currency"]:r["total_minor"]/100 for r in c.execute("SELECT currency,SUM(amount_minor) AS total_minor FROM sales WHERE user_id=? GROUP BY currency",(user["id"],)).fetchall()}
                return self.json_out(200,{"sales":sales,"totals":totals})
        return self.json_out(404,{"error":"Endpoint not found"})

    def do_POST(self):
        parsed=urlparse(self.path)
        if parsed.path=="/api/webhooks/stripe":
            try:length=min(int(self.headers.get("Content-Length","0")),1_000_000);raw=self.rfile.read(length);return self.stripe_webhook(raw)
            except Exception:return self.json_out(400,{"error":"Invalid webhook payload"})
        try: data=self.body()
        except ValueError as e: return self.json_out(400,{"error":str(e)})
        if parsed.path.startswith("/api/"): return self.api_post(parsed.path,data)
        return self.json_out(404,{"error":"Endpoint not found"})

    def stripe_webhook(self,raw):
        if not STRIPE_WEBHOOK_SECRET:return self.json_out(503,{"error":"Stripe webhook is not configured."})
        header=self.headers.get("Stripe-Signature","");parts={}
        for bit in header.split(","):
            if "=" in bit:
                k,v=bit.split("=",1);parts.setdefault(k,[]).append(v)
        timestamp=(parts.get("t") or [""])[0]
        try:ts=int(timestamp)
        except ValueError:return self.json_out(400,{"error":"Invalid signature timestamp"})
        if abs(datetime.now(timezone.utc).timestamp()-ts)>300:return self.json_out(400,{"error":"Expired Stripe signature"})
        signed=(timestamp.encode()+b"."+raw)
        expected=hmac.new(STRIPE_WEBHOOK_SECRET.encode(),signed,hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected,v) for v in parts.get("v1",[])):return self.json_out(400,{"error":"Invalid Stripe signature"})
        try:event=json.loads(raw)
        except Exception:return self.json_out(400,{"error":"Invalid event JSON"})
        event_id=str(event.get("id",""));event_type=event.get("type","");obj=(event.get("data") or {}).get("object") or {}
        if not event_id:return self.json_out(400,{"error":"Event ID missing"})
        with db() as c:
            try:c.execute("INSERT INTO stripe_events(event_id,received_at) VALUES(?,?)",(event_id,now()))
            except sqlite3.IntegrityError:return self.json_out(200,{"received":True,"duplicate":True})
            uid=None;customer=obj.get("customer");sub_id=None;status="free";period=None
            if event_type in ("checkout.session.completed","checkout.session.async_payment_succeeded") and obj.get("mode")=="subscription":
                try:uid=int((obj.get("metadata") or {}).get("user_id") or obj.get("client_reference_id"))
                except (TypeError,ValueError):uid=None
                sub_id=obj.get("subscription");status="active" if obj.get("payment_status") in ("paid","no_payment_required") else "past_due"
            elif event_type.startswith("customer.subscription."):
                sub_id=obj.get("id");status=obj.get("status","free");period=obj.get("current_period_end")
                row=c.execute("SELECT id FROM users WHERE stripe_customer_id=?",(customer,)).fetchone()
                uid=row["id"] if row else None
            if uid:
                normalized="active" if status in ("active","trialing") else status
                c.execute("UPDATE users SET subscription_status=?,stripe_customer_id=COALESCE(?,stripe_customer_id),stripe_subscription_id=COALESCE(?,stripe_subscription_id) WHERE id=?",(normalized,customer,sub_id,uid))
                renewal=datetime.fromtimestamp(period,timezone.utc).isoformat() if period else None
                if sub_id:c.execute("INSERT INTO subscriptions(user_id,provider,provider_customer_id,provider_subscription_id,status,renewal_date,updated_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider_subscription_id) DO UPDATE SET status=excluded.status,renewal_date=excluded.renewal_date,updated_at=excluded.updated_at",(uid,"stripe",customer,sub_id,normalized,renewal,now()))
                log_event(c,uid,"subscription_"+normalized,{"provider":"stripe"})
        return self.json_out(200,{"received":True})

    def api_post(self,path,data):
        if path=="/api/opportunities":
            profile=data.get("profile") or {}
            with db() as c:
                ranked=opportunities_for(profile,c)
                log_event(c,None,"opportunity_generated",{})
            return self.json_out(200,{"opportunity":ranked[0] if ranked else {},"opportunities":ranked,"total_available":c.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0],"score_note":"A rules-based intent match against the bundled catalog, not a market-demand signal."})
        if path=="/api/auth/register": return self.register(data)
        if path=="/api/auth/login": return self.login(data)
        if path=="/api/auth/logout":
            with db() as c:
                token=self.cookies().get(COOKIE)
                if token: c.execute("DELETE FROM sessions WHERE token=?",(token,))
                c.commit()
            return self.json_out(200,{"ok":True},[("Set-Cookie",f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")])
        with db() as c:
            user=self.require_user(c)
            if not user: return
            uid=user["id"]
            if path=="/api/sales":
                if not user["is_pro"]:return self.json_out(402,{"error":"Sale tracking is included with Clearpath Pro."})
                try: amount=Decimal(str(data.get("amount",""))).quantize(Decimal("0.01"))
                except (InvalidOperation,ValueError): return self.json_out(400,{"error":"Enter a valid sale amount."})
                currency=str(data.get("currency","")).strip().upper()
                if amount<=0 or amount>Decimal("1000000000"): return self.json_out(400,{"error":"Sale amount must be greater than zero."})
                if not re.fullmatch(r"[A-Z0-9]{3,8}",currency): return self.json_out(400,{"error":"Enter the sale currency code shown by your provider (for example, NGN or USD)."})
                label=str(data.get("customer_label","")).strip()[:80]
                cur=c.execute("INSERT INTO sales(user_id,amount_minor,currency,customer_label,created_at) VALUES(?,?,?,?,?)",(uid,int(amount*100),currency,label,now()))
                sale_count=c.execute("SELECT COUNT(*) FROM sales WHERE user_id=?",(uid,)).fetchone()[0]
                row=c.execute("SELECT data FROM workspaces WHERE user_id=?",(uid,)).fetchone()
                if row:
                    workspace=json.loads(row[0]);workspace["status"]="FIRST_SALE";workspace["updated_at"]=now()
                    c.execute("UPDATE workspaces SET data=?,updated_at=? WHERE user_id=?",(json.dumps(workspace,ensure_ascii=False),now(),uid))
                else: workspace=default_workspace()
                event="first_sale_recorded" if sale_count==1 else "sale_recorded"
                log_event(c,uid,event,{"currency":currency})
                if event in XP_EVENTS: award_xp(c,uid,event,*XP_EVENTS[event])
                sale={"id":cur.lastrowid,"amount":float(amount),"currency":currency,"customer_label":label,"created_at":now()}
                c.commit()
                return self.json_out(201,{"sale":sale,"workspace":workspace,"user":user_public(c,uid)})
            if path=="/api/admin/opportunities":
                if not user["is_admin"]: return self.json_out(403,{"error":"Admin access is not enabled for this account."})
                item=data.get("opportunity") or {};name=str(item.get("name","")).strip()[:120]
                slug=re.sub(r"[^a-z0-9]+","-",str(item.get("slug") or name).lower()).strip("-")[:100]
                if not name or not slug:return self.json_out(400,{"error":"Opportunity name is required."})
                def arr(key,default=()):
                    value=item.get(key,default)
                    if isinstance(value,str):value=[v.strip() for v in value.split(",") if v.strip()]
                    return [str(v)[:120] for v in list(value)[:30]]
                niche=str(item.get("niche","Other"))[:80];topic=str(item.get("topic",name))[:160]
                keywords=arr("keywords",_tokens(name+" "+niche+" "+topic));products=arr("product_types",["Workbook","Templates","Guide"])
                intent=arr("intent_tags",keywords);audience=str(item.get("audience","Women exploring this topic"))[:220]
                audience_tags=arr("audience_tags",_tokens(audience));goal_tags=arr("goal_tags",[]);angles=arr("content_angles",["A useful first step","Questions to explore","A simple checklist"])
                effort=str(item.get("build_effort","Focused"));effort=effort if effort in ("Light","Focused","Substantial") else "Focused"
                vals=(slug,name,niche,topic,str(item.get("problem",""))[:1200],audience,json.dumps(keywords),json.dumps(products),json.dumps(angles),json.dumps(intent),json.dumps(audience_tags),json.dumps(goal_tags),effort,str(item.get("validation_prompt","Walk me through your current approach and what you would change."))[:500],str(item.get("source","Clearpath editorial hypothesis"))[:160],str(item.get("source_url",""))[:500],int(bool(item.get("featured"))),now())
                c.execute("INSERT INTO opportunities(slug,name,niche,topic,problem,audience,keywords,product_types,demand_score,competition_score,monetization_score,difficulty_score,content_angles,intent_tags,audience_tags,goal_tags,build_effort,validation_prompt,source,source_url,featured,updated_at) VALUES(?,?,?,?,?,?,?,?,0,0,0,0,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(slug) DO UPDATE SET name=excluded.name,niche=excluded.niche,topic=excluded.topic,problem=excluded.problem,audience=excluded.audience,keywords=excluded.keywords,product_types=excluded.product_types,content_angles=excluded.content_angles,intent_tags=excluded.intent_tags,audience_tags=excluded.audience_tags,goal_tags=excluded.goal_tags,build_effort=excluded.build_effort,validation_prompt=excluded.validation_prompt,source=excluded.source,source_url=excluded.source_url,featured=excluded.featured,updated_at=excluded.updated_at",vals)
                log_event(c,uid,"admin_opportunity_saved",{"slug":slug})
                c.commit()
                return self.json_out(200,{"ok":True,"slug":slug})
            if path=="/api/billing/portal":
                if not STRIPE_SECRET_KEY:return self.json_out(503,{"error":"Stripe billing portal is not configured."})
                row=c.execute("SELECT stripe_customer_id FROM users WHERE id=?",(uid,)).fetchone()
                if not row or not row["stripe_customer_id"]:return self.json_out(400,{"error":"No Stripe subscription is linked to this account."})
                base=APP_BASE_URL or ("https://"+self.headers.get("Host","localhost"))
                req=urllib.request.Request("https://api.stripe.com/v1/billing_portal/sessions",data=urlencode({"customer":row["stripe_customer_id"],"return_url":base+"/"}).encode(),headers={"Authorization":"Bearer "+STRIPE_SECRET_KEY,"Content-Type":"application/x-www-form-urlencoded"},method="POST")
                try:
                    with urllib.request.urlopen(req,timeout=20) as resp:session=json.loads(resp.read())
                    return self.json_out(200,{"url":session.get("url")})
                except Exception as e:print("Stripe portal failed:",str(e)[:200]);return self.json_out(502,{"error":"Could not open billing portal."})
            if path=="/api/billing/checkout":
                if user["is_pro"]:return self.json_out(200,{"already_active":True})
                if not STRIPE_SECRET_KEY or not STRIPE_PRICE_ID or not STRIPE_WEBHOOK_SECRET:return self.json_out(503,{"error":"Pro checkout is not fully configured yet. Set STRIPE_SECRET_KEY, STRIPE_PRICE_ID and STRIPE_WEBHOOK_SECRET on this deployment."})
                base=APP_BASE_URL or ("https://"+self.headers.get("Host","localhost"))
                params={"mode":"subscription","line_items[0][price]":STRIPE_PRICE_ID,"line_items[0][quantity]":"1","success_url":base+"/?billing=success","cancel_url":base+"/?billing=cancelled","client_reference_id":str(uid),"metadata[user_id]":str(uid),"subscription_data[metadata][user_id]":str(uid),"customer_email":user["email"]}
                req=urllib.request.Request("https://api.stripe.com/v1/checkout/sessions",data=urlencode(params).encode(),headers={"Authorization":"Bearer "+STRIPE_SECRET_KEY,"Content-Type":"application/x-www-form-urlencoded"},method="POST")
                try:
                    with urllib.request.urlopen(req,timeout=20) as resp: checkout=json.loads(resp.read())
                    return self.json_out(200,{"url":checkout.get("url")})
                except Exception as e:
                    print("Stripe checkout failed:",str(e)[:200]);return self.json_out(502,{"error":"Could not start checkout. Check Stripe configuration and try again."})
            if path=="/api/profile":
                profile=data.get("profile") or {}
                c.execute("INSERT INTO profiles(user_id,data,updated_at) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at",(uid,json.dumps(profile,ensure_ascii=False),now()))
                c.commit()
                return self.json_out(200,{"profile":profile})
            if path=="/api/workspace":
                row=c.execute("SELECT data FROM workspaces WHERE user_id=?",(uid,)).fetchone()
                old=json.loads(row[0]) if row else default_workspace()
                patch=data.get("workspace") or {}
                if not user["is_pro"] and (any(k in patch for k in ("content","outline","sales","payment","launch","saved_ideas","published","slug")) or ("status" in patch and patch["status"] not in ("OPPORTUNITY_FOUND","VALIDATING","VALIDATED"))):
                    return self.json_out(402,{"error":"This is a Clearpath Pro workspace feature. Upgrade to continue editing and launching your product."})
                # Merge nested records so partial updates cannot erase other settings.
                merged={**old,**patch}
                for key in ("validation","launch","payment","sales"):
                    if isinstance(old.get(key),dict) and isinstance(patch.get(key),dict): merged[key]={**old[key],**patch[key]}
                if "payment" in patch:
                    checkout=merged["payment"].get("checkout_url","")
                    if checkout and not safe_url(checkout): return self.json_out(400,{"error":"Checkout URL must be a valid HTTPS link from your payment provider."})
                merged["updated_at"]=now()
                c.execute("INSERT INTO workspaces(user_id,data,updated_at) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at",(uid,json.dumps(merged,ensure_ascii=False),now()))
                log_event(c,uid,"workspace_updated",{"keys":list(patch.keys())})
                c.commit()
                return self.json_out(200,{"workspace":merged})
            if path=="/api/analytics/event":
                event=str(data.get("event",""))[:80]
                if event:
                    log_event(c,uid,event,data.get("details") or {})
                    if event in XP_EVENTS: award_xp(c,uid,event,*XP_EVENTS[event])
                c.commit()
                return self.json_out(200,{"ok":True,"user":user_public(c,uid)})
            if path=="/api/generate":
                action=data.get("action");profile=data.get("profile") or {};idea=str(data.get("idea") or "Your product").strip()[:160]
                opportunity=data.get("opportunity") or {}
                if not user["is_pro"] and action!="outline":return self.json_out(402,{"error":"Upgrade to Clearpath Pro to use the product and launch templates."})
                angles=[str(x)[:120] for x in (opportunity.get("content_angles") or [])[:6]]
                topic=str(opportunity.get("topic") or idea).strip()[:160]
                problem=str(opportunity.get("problem") or "A practical starting point to explore this idea.").strip()[:700]
                audience=str(opportunity.get("audience") or profile.get("audience") or "your chosen audience").strip()[:160]
                if action=="outline":
                    outline=["Start here: the person this resource is for",f"The practical challenge: {topic}","A simple process, one step at a time","A worksheet to adapt the process to your situation","Questions to reflect on and next steps"]
                    if angles: outline[2:2]=["Explore: "+x for x in angles[:2]]
                    return self.json_out(200,{"outline":outline[:8],"source":"Clearpath local template"})
                if action=="content":
                    outline=[str(x)[:120] for x in (data.get("outline") or ["The outcome","A step-by-step approach","Practice and reflect","Next steps"])[:8]]
                    sections=[]
                    for index,title in enumerate(outline,1):
                        sections.append(f"## {index}. {title}\n\n**Why this section matters**\n\nConnect this step to the real situation your reader is facing. Add one example from your own experience and explain where the reader can adapt the approach.\n\n**Try it**\n\n- What do you know already?\n- What is one small action you can take this week?\n- What would you need to learn before taking the next step?\n\n**Make it yours:** Add your tested method, a relevant example, and any limits or cautions your reader should know.")
                    draft=f"# {idea}\n\n*A working draft to personalize with your knowledge and experience.*\n\n## Welcome\n\nThis resource is for {audience}. It explores {topic.lower()} as a starting point—not a promise of a particular outcome.\n\n## The opportunity to explore\n\n{problem} Before building or relying on this resource, speak with people in the intended audience and record what they already do.\n\n"+"\n\n".join(sections)+"\n\n## Your next step\n\nChoose one small action, note what you learn, and decide what should change in the next version.\n\n> **Author note:** Replace every prompt with your own tested knowledge. This local template contains no research, testimonials, statistics, or professional advice."
                    return self.json_out(200,{"content":draft,"source":"Clearpath local template"})
                if action=="sales":
                    sales={"headline":f"A practical resource for {topic.lower()}","subhead":f"An editable {idea} for {audience.lower()}.","description":problem+" This is a working offer description. Add your own approach, what is included, and any boundaries before publishing.","includes":"A guided starting framework\nEditable prompts and worksheets\nSpace to record your own next steps","faq":"Who is this for?\nThis resource is intended for "+audience+".\nWhat should I expect?\nAn editable digital resource. Describe its actual contents and limitations before publishing.\nIs this a guaranteed result?\nNo. Results depend on individual circumstances; the resource is a practical starting point."}
                    return self.json_out(200,{"sales":sales,"source":"Clearpath local template"})
                if action=="pinterest":
                    if not angles:angles=["A useful first step","A checklist to personalize","Questions to ask before starting","A simple weekly plan","A common planning challenge","An editable worksheet","A behind-the-scenes product page","A reflection prompt","A resource preview","A next-step invitation"]
                    templates=["A thoughtful starting point for {idea}","A simple way to plan {angle}","Questions to ask about {angle}","Make room for {angle}","A page from the {idea}","Try this {angle} checklist"]
                    pins=[]
                    for i in range(10):
                        angle=angles[i%len(angles)];title=templates[i%len(templates)].format(idea=idea,angle=angle)
                        pins.append({"title":title,"description":f"An editable idea for {topic.lower()}. Adapt it to your own experience and check that it is useful for the people you want to help. This is a content prompt, not a claim about search trends or results.","visual_concept":f"Editorial Pinterest layout in Clearpath's warm plum, rose and ivory palette; show a real detail from the product and the headline: {angle}.","cta":"Explore the resource"})
                    return self.json_out(200,{"pins":pins,"source":"Clearpath local content bank"})
                if action=="calendar":
                    tasks=[("Listen","Ask one person how they handle this topic today."),("Reflect","Write down the workaround they described; avoid assuming what they need."),("Teach","Share one step from your own experience, with limits made clear."),("Preview","Show one worksheet or page and invite practical feedback."),("Ask","What would make this resource more useful or easier to use?"),("Revise","Update one section based on what you heard."),("Invite","Explain who the resource is for and what is actually inside."),("Repurpose","Turn an existing product section into a Pinterest Pin concept."),("Learn","Record what prompted a thoughtful reply; don't treat it as sales evidence."),("Reset","Choose the next small task based on your time and feedback.")]
                    calendar=[{"day":i+1,"title":tasks[i%len(tasks)][0]+": "+topic,"task":tasks[i%len(tasks)][1],"channel":"Pinterest" if i%4!=3 else "A channel you already use"} for i in range(30)]
                    return self.json_out(200,{"calendar":calendar,"duration":30,"source":"Clearpath local launch library"})
                return self.json_out(400,{"error":"Unknown template action"})
            if path=="/api/publish":
                if not user["is_pro"]:return self.json_out(402,{"error":"Clearpath Pro is required to publish a product. Upgrade to continue."})
                row=c.execute("SELECT data FROM workspaces WHERE user_id=?",(uid,)).fetchone()
                w=json.loads(row[0]) if row else default_workspace()
                if not w.get("payment",{}).get("checkout_url"): return self.json_out(400,{"error":"Add your hosted checkout link before publishing."})
                if not safe_url(w["payment"]["checkout_url"]): return self.json_out(400,{"error":"Checkout URL must use HTTPS."})
                if not w.get("slug"): w["slug"]=re.sub(r"[^a-z0-9]+","-",w.get("idea","product").lower()).strip("-")[:48]+"-"+secrets.token_hex(3)
                w["published"]=True;w["status"]="FIRST_SALE" if w.get("status")=="FIRST_SALE" else "LIVE";w["updated_at"]=now()
                c.execute("UPDATE workspaces SET data=?,updated_at=? WHERE user_id=?",(json.dumps(w,ensure_ascii=False),now(),uid))
                log_event(c,uid,"product_published",{"slug":w["slug"]})
                award_xp(c,uid,"product_published",500,"Launcher")
                c.commit()  # The public page must be readable as soon as the publish response arrives.
                return self.json_out(200,{"workspace":w,"url":"/p/"+w["slug"],"user":user_public(c,uid)})
            return self.json_out(404,{"error":"Endpoint not found"})

    def register(self,data):
        if self.rate_limited("register"): return self.json_out(429,{"error":"Too many account attempts from this network. Try again in 15 minutes."})
        email=str(data.get("email","")).strip().lower(); password=str(data.get("password","")); name=str(data.get("name","")).strip() or "Creator"
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email): return self.json_out(400,{"error":"Enter a valid email address."})
        if len(password)<8: return self.json_out(400,{"error":"Use a password with at least 8 characters."})
        if len(email)>254: return self.json_out(400,{"error":"Email address is too long."})
        salt=secrets.token_bytes(16).hex(); ph=pass_hash(password,salt)
        profile=data.get("profile") or {}; opp=data.get("opportunity") or opportunity_for(profile)
        idea=opp.get("name") or "Your first product"
        workspace=default_workspace(idea);workspace["opportunity"]=opp
        if data.get("selected_format"): workspace["selected_format"]=data["selected_format"]
        extra=[]
        try:
            with db() as c:
                cur=c.execute("INSERT INTO users(email,name,salt,password_hash,created_at) VALUES(?,?,?,?,?)",(email,name,salt,ph,now())); uid=cur.lastrowid
                c.execute("INSERT INTO profiles(user_id,data,updated_at) VALUES(?,?,?)",(uid,json.dumps(profile,ensure_ascii=False),now()))
                c.execute("INSERT INTO workspaces(user_id,data,updated_at) VALUES(?,?,?)",(uid,json.dumps(workspace,ensure_ascii=False),now()))
                if opp.get("id"):
                    c.execute("INSERT INTO user_opportunities(user_id,opportunity_id,data,status,created_at) VALUES(?,?,?,?,?)",(uid,opp.get("id"),json.dumps(opp,ensure_ascii=False),"selected",now()))
                award_xp(c,uid,"first_idea",20,"First Idea")
                token=create_session(c,uid);log_event(c,uid,"account_created",{})
            extra=self.cookie_header(token)
        except sqlite3.IntegrityError: return self.json_out(409,{"error":"An account with this email already exists. Sign in instead."})
        with db() as c: public_user=user_public(c,uid)
        return self.json_out(201,{"user":public_user,"profile":profile,"workspace":workspace,"billing_configured":bool(STRIPE_SECRET_KEY and STRIPE_PRICE_ID and STRIPE_WEBHOOK_SECRET)},extra)

    def login(self,data):
        if self.rate_limited("login"): return self.json_out(429,{"error":"Too many sign-in attempts. Try again in 15 minutes."})
        email=str(data.get("email","")).strip().lower(); password=str(data.get("password",""))
        with db() as c:
            row=c.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE",(email,)).fetchone()
            if not row or not hmac.compare_digest(pass_hash(password,row["salt"]),row["password_hash"]): return self.json_out(401,{"error":"Email or password is incorrect."})
            c.execute("DELETE FROM sessions WHERE user_id=? AND expires_at<?",(row["id"],now()))
            token=create_session(c,row["id"])
            p=c.execute("SELECT data FROM profiles WHERE user_id=?",(row["id"],)).fetchone(); w=c.execute("SELECT data FROM workspaces WHERE user_id=?",(row["id"],)).fetchone()
            log_event(c,row["id"],"login",{})
            result={"user":user_public(c,row["id"]),"profile":json.loads(p[0]) if p else {},"workspace":json.loads(w[0]) if w else default_workspace(),"billing_configured":bool(STRIPE_SECRET_KEY and STRIPE_PRICE_ID and STRIPE_WEBHOOK_SECRET)}
        return self.json_out(200,result,self.cookie_header(token))

    def cookie_header(self,token):
        secure="; Secure" if self.headers.get("X-Forwarded-Proto","").lower()=="https" else ""
        return [("Set-Cookie",f"{COOKIE}={token}; Path=/; Max-Age={SESSION_DAYS*86400}; HttpOnly; SameSite=Lax{secure}")]

    def public_product(self,slug):
        with db() as c:
            row=c.execute("SELECT u.name,w.data FROM workspaces w JOIN users u ON u.id=w.user_id WHERE json_extract(w.data,'$.slug')=? AND json_extract(w.data,'$.published')=1",(slug,)).fetchone()
        if not row:return self.send_bytes(404,"<h1>Product not found</h1><p>This page may not be published yet.</p>","text/html; charset=utf-8")
        w=json.loads(row["data"]); sales=w.get("sales",{}); payment=w.get("payment",{}); idea=html.escape(w.get("idea","Digital product")); headline=html.escape(sales.get("headline") or idea); sub=html.escape(sales.get("subhead") or "A practical resource to help you take the next step."); desc=html.escape(sales.get("description") or "Created to make a useful next step clearer."); includes=html.escape(sales.get("includes") or "A practical, editable digital resource.").replace("\\n","<br>").replace("\n","<br>"); faq=html.escape(sales.get("faq") or "").replace("\\n","<br>").replace("\n","<br>"); checkout=html.escape(payment.get("checkout_url", ""),quote=True); owner=html.escape(row["name"])
        page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{headline} · Clearpath</title><style>*{{box-sizing:border-box}}body{{margin:0;background:#fbf7f5;color:#30232c;font:16px/1.65 system-ui,sans-serif}}main{{max-width:880px;margin:0 auto;padding:26px 22px 65px}}header{{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #ede3e7;padding:13px 0;font-size:13px}}.logo{{font-weight:800;color:#68465a}}.tag{{color:#82737b}}.hero{{padding:70px 0 38px;max-width:710px}}.eyebrow{{color:#805366;font-size:11px;text-transform:uppercase;letter-spacing:1.3px;font-weight:700}}h1{{font-size:clamp(38px,7vw,64px);line-height:1.04;letter-spacing:-2px;margin:17px 0}}.sub{{font-size:19px;color:#82737b}}.card{{background:#fff;border:1px solid #ede3e7;border-radius:20px;padding:25px;margin:15px 0}}h2{{font-size:22px;margin:0 0 10px}}.cta{{display:inline-block;text-decoration:none;background:#68465a;color:white;padding:14px 20px;border-radius:100px;font-weight:700;margin-top:8px}}.includes{{white-space:normal;color:#5f505a}}footer{{padding:20px 0;color:#89948c;font-size:12px}}</style><main><header><span class="logo">clearpath</span><span class="tag">A thoughtful digital product by {owner}</span></header><section class="hero"><div class="eyebrow">A practical resource</div><h1>{headline}</h1><p class="sub">{sub}</p><p>{desc}</p><a class="cta" href="{checkout}" rel="nofollow noopener">Get access{(' · '+html.escape(str(payment.get('price'))+' '+str(payment.get('currency'))) if payment.get('price') and payment.get('currency') else '')} →</a></section><section class="card"><h2>What’s inside</h2><div class="includes">{includes}</div></section><section class="card"><h2>Who it’s for</h2><p>{html.escape((w.get('opportunity') or {}).get('customer','People looking for a practical next step.'))}</p></section>{('<section class="card"><h2>Questions &amp; answers</h2><div class="includes">'+faq+'</div></section>') if faq else ''}<footer>Published with Clearpath Creator · No testimonials or results have been fabricated.</footer></main></html>'''
        self.send_bytes(200,page,"text/html; charset=utf-8")

    def log_message(self,fmt,*args): print("%s - %s"%(self.address_string(),fmt%args))


def main():
    init_db()
    server=ThreadingHTTPServer(("0.0.0.0",PORT),Handler)
    print(f"Clearpath Creator listening on 0.0.0.0:{PORT} · SQLite: {DB_PATH}")
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__": main()
