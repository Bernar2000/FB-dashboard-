#!/usr/bin/env python3
"""
Facebook Ads Dashboard — Facebook Ads Manager style navigation
Запуск: python3 fb_dashboard.py  →  http://localhost:8765
"""
import http.server, urllib.request, urllib.parse, json, webbrowser, threading, ssl, time, logging, sqlite3, datetime, os

PORT = 8765
APP_NAME = 'MyAdsDashboard/1.0'

# Simple server-side rate limiter
_server_requests = []
_SERVER_LIMIT = 150  # per hour (Facebook limit is 200, we stay at 75%)

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', datefmt='%H:%M:%S')
# ── DATABASE ──
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ads_data.db')

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS ad_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_date TEXT,
        account_id TEXT,
        account_name TEXT,
        level TEXT,
        object_id TEXT,
        object_name TEXT,
        status TEXT,
        date_preset TEXT,
        spend REAL,
        impressions INTEGER,
        clicks INTEGER,
        ctr REAL,
        cpc REAL,
        cpm REAL,
        results REAL,
        result_value REAL,
        roas REAL,
        cost_per_result REAL,
        leads REAL,
        cpl REAL,
        link_ctr REAL,
        unique_link_clicks INTEGER,
        cpc_link REAL,
        creative_title TEXT,
        creative_body TEXT,
        creative_thumbnail TEXT
    )''')
    conn.commit()
    conn.close()
    logging.info(f'DB ready: {DB_FILE}')

def save_snapshot(rows, account_id, account_name, level, date_preset):
    if not rows:
        return
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    today = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    for r in rows:
        ins_data = r.get('insights', {})
        ins = ins_data.get('data', [{}])[0] if ins_data else {}
        cr = r.get('creative', {})
        c.execute('''INSERT INTO ad_snapshots
            (snapshot_date,account_id,account_name,level,object_id,object_name,status,
             date_preset,spend,impressions,clicks,ctr,cpc,cpm,
             creative_title,creative_body,creative_thumbnail)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (
            today, account_id, account_name, level,
            r.get('id',''), r.get('name',''), r.get('status',''),
            date_preset,
            float(ins.get('spend',0) or 0),
            int(ins.get('impressions',0) or 0),
            int(ins.get('clicks',0) or 0),
            float(ins.get('ctr',0) or 0),
            float(ins.get('cpc',0) or 0),
            float(ins.get('cpm',0) or 0),
            cr.get('title',''), cr.get('body',''), cr.get('thumbnail_url','')
        ))
    conn.commit()
    conn.close()
    logging.info(f'Saved {len(rows)} {level} snapshots for {account_name}')

init_db()



def make_ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

def check_server_rate_limit():
    global _server_requests
    now = time.time()
    _server_requests = [t for t in _server_requests if now - t < 3600]
    if len(_server_requests) >= _SERVER_LIMIT:
        return False
    _server_requests.append(now)
    return True

def fb_get(url):
    if not check_server_rate_limit():
        return json.dumps({'error': {'code': 613, 'message': 'Локальный лимит запросов достигнут. Подождите.'}}).encode()
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': APP_NAME,
            'Accept': 'application/json'
        })
        with urllib.request.urlopen(req, timeout=20, context=make_ctx()) as r:
            body = r.read()
            # Log rate limit headers if present
            remaining = r.headers.get('X-App-Usage') or r.headers.get('X-Ad-Account-Usage')
            if remaining:
                logging.info(f'FB usage: {remaining}')
            return body
    except urllib.error.HTTPError as e:
        body = e.read()
        logging.warning(f'FB HTTP error {e.code}: {body[:200]}')
        return body
    except Exception as e:
        logging.error(f'Request error: {e}')
        return json.dumps({'error': {'message': str(e)}}).encode()

def fb_post(url, data):
    if not check_server_rate_limit():
        return json.dumps({'error': {'code': 613, 'message': 'Локальный лимит запросов достигнут. Подождите.'}}).encode()
    try:
        req = urllib.request.Request(url, data=data, method='POST', headers={
            'User-Agent': APP_NAME,
        })
        with urllib.request.urlopen(req, timeout=20, context=make_ctx()) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        return e.read()
    except Exception as e:
        return json.dumps({'error': {'message': str(e)}}).encode()

HTML = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Facebook Ads Dashboard</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#f0f2f5;--s:#fff;--s2:#f5f6f7;--bd:#dddfe2;--bd2:#ccc;--tx:#1c1e21;--tx2:#65676b;--tx3:#8a8d91;--ac:#1877f2;--ac2:#e7f3ff;--r:8px;--rs:4px;--green:#2d8653;--red:#b71c1c;--orange:#e65100}
body{background:var(--bg);color:var(--tx);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;font-size:13px}

/* HEADER */
.hdr{background:var(--s);border-bottom:1px solid var(--bd);padding:0 16px;display:flex;align-items:center;gap:10px;height:48px;position:sticky;top:0;z-index:30}
.logo{width:32px;height:32px;background:#1877f2;border-radius:50%;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.logo svg{width:18px;height:18px;fill:#fff}
.hdr-title{font-size:15px;font-weight:700;color:var(--tx)}
.f1{flex:1}
.spin{width:16px;height:16px;border:2px solid rgba(24,119,242,.25);border-top-color:var(--ac);border-radius:50%;animation:rot .7s linear infinite;display:inline-block}
@keyframes rot{to{transform:rotate(360deg)}}

/* TOKEN BAR */
.tok-bar{background:var(--s);border-bottom:1px solid var(--bd);padding:10px 16px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.tok-inp{flex:1;min-width:200px;height:34px;border:1px solid var(--bd2);border-radius:var(--rs);padding:0 10px;font-size:13px;font-family:monospace;background:var(--s2);outline:none}
.tok-inp:focus{border-color:var(--ac);box-shadow:0 0 0 2px rgba(24,119,242,.2)}
.btn{height:34px;padding:0 14px;border-radius:var(--rs);border:1px solid var(--bd);background:var(--s);color:var(--tx);font-size:13px;font-weight:500;cursor:pointer;display:inline-flex;align-items:center;gap:5px;white-space:nowrap;transition:background .1s}
.btn:hover{background:var(--s2)}.btn:active{transform:scale(.98)}.btn:disabled{opacity:.5;cursor:not-allowed}
.btn-p{background:var(--ac);color:#fff;border-color:var(--ac)}.btn-p:hover{background:#166fe5}
.acc-wrap{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.ab{height:30px;padding:0 12px;border-radius:20px;border:1px solid var(--bd2);background:var(--s);color:var(--tx2);font-size:12px;cursor:pointer;transition:all .1s;font-weight:500}
.ab.on{background:var(--tx);color:#fff;border-color:var(--tx)}
.ab:hover:not(.on){background:var(--s2)}

/* DATE BUTTON */
.date-wrap{position:relative;display:inline-block}
.date-btn{height:30px;padding:0 12px;border-radius:var(--rs);border:1px solid var(--bd2);background:var(--s);color:var(--tx);font-size:12px;cursor:pointer;display:inline-flex;align-items:center;gap:5px;font-weight:500}
.date-btn:hover{background:var(--s2)}
.date-btn.on{border-color:var(--ac);color:var(--ac);background:var(--ac2)}

/* DATE DROPDOWN */
.dp-dd{position:fixed;top:auto;right:16px;z-index:100;background:var(--s);border:1px solid var(--bd);border-radius:var(--r);box-shadow:0 4px 20px rgba(0,0,0,.15);display:none;min-width:580px}
.dp-dd.open{display:flex}
.dp-ps{width:170px;border-right:1px solid var(--bd);padding:8px 0;overflow-y:auto;max-height:360px}
.dp-pi{padding:7px 14px;font-size:13px;cursor:pointer;color:var(--tx2)}
.dp-pi:hover{background:var(--s2);color:var(--tx)}.dp-pi.on{background:var(--ac2);color:var(--ac);font-weight:600}
.dp-sep{height:1px;background:var(--bd);margin:4px 0}
.dp-cw{padding:14px;flex:1}
.dp-ins{display:flex;align-items:center;gap:8px;margin-bottom:12px}
.dp-in{height:32px;border:1px solid var(--bd2);border-radius:var(--rs);padding:0 10px;font-size:13px;width:130px;outline:none}
.dp-in:focus{border-color:var(--ac)}
.dp-cals{display:flex;gap:16px;margin-bottom:12px}
.dp-cal{flex:1}
.dp-ch{display:flex;align-items:center;justify-content:space-between;margin-bottom:8px}
.dp-cn{width:24px;height:24px;border-radius:var(--rs);border:1px solid var(--bd);background:transparent;cursor:pointer;font-size:14px;display:flex;align-items:center;justify-content:center;color:var(--tx2)}
.dp-cn:hover{background:var(--s2)}
.dp-ct{font-size:13px;font-weight:700}
.dp-cg{display:grid;grid-template-columns:repeat(7,1fr);gap:1px}
.dp-dn{font-size:10px;color:var(--tx3);text-align:center;padding:3px 0;font-weight:600}
.dp-d{font-size:12px;text-align:center;padding:5px 2px;border-radius:var(--rs);cursor:pointer}
.dp-d:hover:not(.e):not(.sel):not(.ir){background:var(--s2)}
.dp-d.e{cursor:default}.dp-d.sel{background:var(--ac);color:#fff;font-weight:600}
.dp-d.ir{background:var(--ac2);color:var(--ac)}.dp-d.rs{background:var(--ac);color:#fff;border-radius:var(--rs) 0 0 var(--rs)}
.dp-d.re{background:var(--ac);color:#fff;border-radius:0 var(--rs) var(--rs) 0}.dp-d.td{font-weight:700}
.dp-ac{display:flex;justify-content:flex-end;gap:8px}
.dp-ba{height:32px;padding:0 16px;border-radius:var(--rs);border:1px solid var(--bd);background:transparent;font-size:13px;cursor:pointer;font-weight:500}
.dp-ba.ap{background:var(--ac);color:#fff;border-color:var(--ac)}.dp-ba.ca{color:var(--tx2)}

/* MAIN NAV (Facebook style) */
.main-nav{background:var(--s);border-bottom:1px solid var(--bd);display:flex;align-items:stretch;padding:0 16px;gap:0}
.nav-seg{display:flex;align-items:center;gap:0;position:relative}
.nav-seg:not(:last-child)::after{content:'';display:block;width:1px;height:20px;background:var(--bd);margin:0 2px}
.nav-btn{height:44px;padding:0 14px;border:none;background:transparent;font-size:13px;font-weight:600;color:var(--tx2);cursor:pointer;display:flex;align-items:center;gap:6px;border-bottom:3px solid transparent;transition:all .1s;white-space:nowrap}
.nav-btn:hover:not(:disabled){color:var(--tx);background:var(--s2)}
.nav-btn.on{color:var(--ac);border-bottom-color:var(--ac)}
.nav-btn:disabled{opacity:.45;cursor:default}
.nav-count{font-size:11px;background:var(--s2);color:var(--tx3);padding:1px 7px;border-radius:20px;font-weight:500;border:1px solid var(--bd)}
.nav-btn.on .nav-count{background:var(--ac2);color:var(--ac);border-color:rgba(24,119,242,.3)}
.nav-selected{font-size:12px;background:#e7f3ff;color:var(--ac);padding:2px 10px;border-radius:20px;font-weight:600;border:1px solid rgba(24,119,242,.3)}

/* TOOLBAR */
.toolbar{background:var(--s);border-bottom:1px solid var(--bd);padding:8px 16px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.sel-info{font-size:13px;color:var(--tx2)}
.sel-info strong{color:var(--tx)}

/* ERR */
.err{background:#fff2f2;border:1px solid #f5c6c6;border-radius:var(--rs);padding:10px 14px;font-size:13px;color:var(--red);margin:12px 16px;display:none}

/* TABLE WRAP */
.tbl-wrap{background:var(--s);overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed;min-width:1100px}
thead th{text-align:left;font-size:11px;font-weight:600;color:var(--tx2);padding:8px 10px;border-bottom:1px solid var(--bd);background:var(--s2);cursor:pointer;user-select:none;white-space:nowrap;position:sticky;top:0;z-index:5}
thead th.chk{width:36px;cursor:default}
thead th:hover:not(.chk){background:#ebedf0;color:var(--tx)}
thead th.srt{color:var(--ac)}
.si{margin-left:3px;font-size:9px;opacity:.5}
thead th.srt .si{opacity:1;color:var(--ac)}
tbody td{padding:0 10px;height:42px;border-bottom:1px solid var(--bd);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--tx);vertical-align:middle}
tbody tr:last-child td{border-bottom:none}
tbody tr:hover td{background:#f5f6f7}
tbody tr.selected td{background:#e7f3ff}
tbody tr.selected:hover td{background:#ddeeff}
tfoot td{padding:8px 10px;font-size:12px;font-weight:700;color:var(--tx2);background:var(--s2);border-top:2px solid var(--bd)}
td.chk-td{width:36px;text-align:center}
input[type=checkbox]{width:15px;height:15px;cursor:pointer;accent-color:var(--ac)}

/* NAME CELL */
.name-link{color:var(--ac);cursor:pointer;font-weight:500;text-decoration:none;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.name-link:hover{text-decoration:underline}
.name-static{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;display:block}
.toggle-wrap{display:flex;align-items:center;gap:6px}
.toggle{position:relative;display:inline-block;width:30px;height:16px;flex-shrink:0}
.toggle input{opacity:0;width:0;height:0}
.slider{position:absolute;cursor:pointer;inset:0;background:#ccd0d5;border-radius:8px;transition:.2s}
.slider:before{position:absolute;content:'';width:12px;height:12px;left:2px;bottom:2px;background:#fff;border-radius:50%;transition:.2s}
input:checked+.slider{background:var(--ac)}
input:checked+.slider:before{transform:translateX(14px)}

/* BADGES */
.badge{display:inline-flex;align-items:center;gap:4px;font-size:11px;padding:2px 7px;border-radius:20px;font-weight:500}
.ba{background:#d4edda;color:#155724}.bp{background:#fff3cd;color:#856404}.bo{background:#f0f0f0;color:#555}
.dot{width:6px;height:6px;border-radius:50%;flex-shrink:0}
.ba .dot{background:#28a745}.bp .dot{background:#ffc107}.bo .dot{background:#aaa}

/* METRICS SUMMARY BAR */
.sum-bar{background:var(--s);border-top:1px solid var(--bd);padding:10px 16px;display:flex;gap:20px;flex-wrap:wrap}
.sum-item{display:flex;flex-direction:column;gap:2px}
.sum-label{font-size:10px;color:var(--tx3);text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.sum-val{font-size:16px;font-weight:700;color:var(--tx)}
.sum-val.hi{color:var(--green)}
.sum-val.red{color:var(--red)}

/* BUDGET EDIT */
.be{display:flex;align-items:center;gap:4px}
.bi{width:62px;height:24px;border:1px solid var(--bd2);border-radius:var(--rs);padding:0 6px;font-size:12px;outline:none}
.bi:focus{border-color:var(--ac)}
.sbtn{height:24px;padding:0 7px;font-size:11px;border-radius:var(--rs);border:1px solid var(--ac);background:transparent;color:var(--ac);cursor:pointer;font-weight:500}
.sbtn:hover{background:var(--ac2)}.sok{color:var(--green);font-size:11px;font-weight:600}.serr2{color:var(--red);font-size:11px}

/* ROAS COLORS */
.rg{color:var(--green);font-weight:600}.ro{color:var(--orange);font-weight:600}.rr{color:var(--red);font-weight:600}

.empty{text-align:center;padding:60px;color:var(--tx3);font-size:13px}

/* COLUMN PANEL */
.col-panel{position:fixed;top:90px;right:16px;z-index:200;background:var(--s);border:1px solid var(--bd);border-radius:var(--r);box-shadow:0 4px 20px rgba(0,0,0,.15);width:260px;display:none}
.col-panel.open{display:block}
.col-panel-hdr{padding:10px 14px;border-bottom:1px solid var(--bd);font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:space-between}
.col-panel-body{padding:6px 0;max-height:480px;overflow-y:auto}
.col-row{display:flex;align-items:center;gap:8px;padding:5px 10px 5px 6px;cursor:default;user-select:none;border-radius:4px;margin:1px 6px;transition:background .1s}
.col-row:hover{background:var(--s2)}
.col-row.dragging{opacity:.4;background:var(--ac2)}
.col-row.drag-over{border-top:2px solid var(--ac)}
.drag-handle{font-size:14px;color:var(--tx3);cursor:grab;padding:0 2px;flex-shrink:0;line-height:1}
.drag-handle:active{cursor:grabbing}
.col-row input[type=checkbox]{cursor:pointer;accent-color:var(--ac);flex-shrink:0}
.col-row-label{flex:1;font-size:12px;color:var(--tx)}
.col-row-label.dimmed{color:var(--tx3)}
.col-panel-footer{padding:8px 14px;border-top:1px solid var(--bd);display:flex;gap:6px}
.col-btn-sm{flex:1;height:28px;border-radius:4px;border:1px solid var(--bd);background:transparent;font-size:12px;cursor:pointer;color:var(--tx2)}
.col-btn-sm:hover{background:var(--s2)}
.btn-active{background:#e7f3ff;color:var(--ac);border-color:rgba(24,119,242,.4);font-weight:600}
/* CREATIVE PREVIEW */
.cr-wrap{position:relative;display:inline-block}
.cr-thumb{width:44px;height:44px;object-fit:cover;border-radius:4px;display:block;border:.5px solid var(--bd);cursor:pointer}
.cr-tooltip{display:none;position:fixed;z-index:500;background:var(--s);border:1px solid var(--bd);border-radius:8px;box-shadow:0 8px 32px rgba(0,0,0,.18);width:280px;padding:0;overflow:hidden;pointer-events:none}
.cr-wrap:hover .cr-tooltip{display:block}
.cr-tt-img img{width:100%;max-height:200px;object-fit:cover;display:block}
.cr-tt-title{font-size:13px;font-weight:600;color:var(--tx);padding:10px 12px 4px}
.cr-tt-body{font-size:12px;color:var(--tx2);padding:0 12px 12px;line-height:1.5;white-space:pre-wrap}

</style>
</head>
<body>

<!-- HEADER -->
<div class="hdr">
  <div class="logo"><svg viewBox="0 0 24 24"><path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/></svg></div>
  <span class="hdr-title">Ads Dashboard</span>
  <div class="f1"></div>
  <div id="spW" style="display:none"><div class="spin"></div></div>
</div>

<!-- TOKEN BAR -->
<div class="tok-bar">
  <input type="password" id="tok" class="tok-inp" placeholder="Access Token..."/>
  <button class="btn btn-p" id="ldBtn" onclick="init()">
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.84"/></svg>
    Загрузить
  </button>
  <div class="acc-wrap" id="accWrap" style="display:none">
    <span style="font-size:11px;color:var(--tx3);font-weight:600">АККАУНТ</span>
    <button class="ab" id="ab-all" onclick="selAllAccounts(this)">Все аккаунты</button>
    <!-- Account buttons are generated dynamically from ACCOUNTS array -->
  </div>
  <div class="date-wrap">
    <button class="date-btn on" id="dateBtn" onclick="toggleDP()">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
      <span id="dateLbl">Сегодня</span>
      <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
    </button>
    <div class="dp-dd" id="dpDD">
      <div class="dp-ps" id="dpPL"></div>
      <div class="dp-cw">
        <div class="dp-ins">
          <input class="dp-in" id="dpF" placeholder="дд.мм.гггг" oninput="onDI('from')"/>
          <span style="color:var(--tx3)">—</span>
          <input class="dp-in" id="dpT" placeholder="дд.мм.гггг" oninput="onDI('to')"/>
        </div>
        <div class="dp-cals"><div class="dp-cal" id="cal0"></div><div class="dp-cal" id="cal1"></div></div>
        <div class="dp-ac">
          <button class="dp-ba ca" onclick="closeDP()">Отмена</button>
          <button class="dp-ba ap" onclick="applyDP()">Применить</button>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- MAIN NAV (Facebook-style) -->
<div class="main-nav" id="mainNav" style="display:none">
  <div class="nav-seg">
    <button class="nav-btn on" id="nav-camp" onclick="goLevel('camp')">
      Кампании
      <span class="nav-count" id="nc-camp">—</span>
    </button>
  </div>
  <div class="nav-seg">
    <button class="nav-btn" id="nav-adset" onclick="goLevel('adset')" disabled>
      <span id="nav-adset-label">Группы объявлений</span>
      <span class="nav-count" id="nc-adset">—</span>
    </button>
  </div>
  <div class="nav-seg">
    <button class="nav-btn" id="nav-ad" onclick="goLevel('ad')" disabled>
      <span id="nav-ad-label">Объявления</span>
      <span class="nav-count" id="nc-ad">—</span>
    </button>
  </div>
</div>

<!-- TOOLBAR -->
<div class="toolbar" id="toolbar" style="display:none">
  <span class="sel-info" id="selInfo">—</span>
  <div class="f1"></div>
  <span id="rateInd" style="font-size:11px;color:var(--tx3);margin-right:8px"></span>
  <button class="btn" id="btnActive" onclick="toggleActiveOnly()">
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="9 12 11 14 15 10"/></svg>
    Только активные
  </button>
  <button class="btn" id="btnCols" onclick="toggleColPanel()">
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>
    Колонки
  </button>
  <button class="btn" id="btnRefresh" onclick="safeRefresh()">
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.84"/></svg>
    Обновить
  </button>
</div>

<!-- COLUMN PANEL -->
<div class="col-panel" id="colPanel">
  <div class="col-panel-hdr">
    Колонки <span style="font-size:11px;color:var(--tx3);font-weight:400">— перетащи ☰ для сортировки</span>
    <button class="col-arr" onclick="toggleColPanel()" style="border:none;font-size:15px">×</button>
  </div>
  <div class="col-panel-body" id="colPanelBody"></div>
  <div class="col-panel-footer">
    <button class="col-btn-sm" onclick="showAllCols()">Показать все</button>
    <button class="col-btn-sm" onclick="resetCols()">Сбросить</button>
  </div>
</div>

<!-- ERROR -->
<div class="err" id="errBar"></div>

<!-- TABLE -->
<div class="tbl-wrap" id="tblWrap">
  <table>
    <thead id="tHead"></thead>
    <tbody id="tBody"><tr><td colspan="15"><div class="empty">Введите токен и нажмите «Загрузить»</div></td></tr></tbody>
    <tfoot id="tFoot"></tfoot>
  </table>
</div>

<!-- SUMMARY BAR -->
<div class="sum-bar" id="sumBar" style="display:none"></div>

<script>
// ── STATE ──
// ── TOKEN GROUPS ──
// Группа CZ: 5 чешских аккаунтов
// Группа UK: 2 UK аккаунта
// Каждый аккаунт знает свою группу — токен подбирается автоматически

// ── TOKEN GROUPS ──
// Each group uses one Access Token for its accounts.
// Add as many groups as you need.
var TOKEN_GROUPS=[
  {
    id:'group1',
    name:'Group 1',
    label:'Group 1',
    token:'',   // paste your token for group 1
    color:'#1877f2'
  },
  {
    id:'group2',
    name:'Group 2',
    label:'Group 2',
    token:'',   // paste your token for group 2
    color:'#be185d'
  }
];

// ── ADD YOUR AD ACCOUNTS HERE ──
// Get account IDs from: graph.facebook.com/v21.0/me/adaccounts?fields=name,account_id&access_token=YOUR_TOKEN
var ACCOUNTS=[
  // Group 1 example (replace with your real account IDs):
  {id:'act_XXXXXXXXXXXXXXXXX', name:'My Account 1', cur:'CZK', group:'group1'},
  {id:'act_XXXXXXXXXXXXXXXXX', name:'My Account 2', cur:'CZK', group:'group1'},
  // Group 2 example:
  {id:'act_XXXXXXXXXXXXXXXXX', name:'My Account 3', cur:'GBP', group:'group2'},
];

function getToken(accountId){
  var acct=ACCOUNTS.find(function(a){return a.id===accountId;});
  if(!acct) return tok; // fallback to main token
  var grp=TOKEN_GROUPS.find(function(g){return g.id===acct.group;});
  return grp&&grp.token ? grp.token : tok;
}

var tok='', acc='', accCur='', allAccounts=false;
var dateMode='preset', datePreset='today', dateSince='', dateUntil='';
var level='camp';
var selCampId='', selCampName='', selAdsetId='', selAdsetName='';
var campData=[], adsetData=[], adData=[];
var sortCol='spend', sortDir=-1;
var checkedIds={};
var activeOnly=false;
var colPanelOpen=false;

// Column order/visibility state per level
var colState={
  camp:  [{k:'name',l:'Кампания',w:'18%',ns:true,vis:true},{k:'_accName',l:'Аккаунт',w:'9%',vis:true},{k:'status',l:'Статус',w:'6%',vis:true},{k:'spend',l:'Потрачено',w:'7%',vis:true},{k:'value',l:'Results value',w:'7%',vis:true},{k:'roas',l:'ROAS',w:'6%',vis:true},{k:'results',l:'Results',w:'5%',vis:true},{k:'cpr',l:'Cost/result',w:'7%',vis:true},{k:'lead',l:'Leads',w:'5%',vis:true},{k:'cpl',l:'CPL',w:'6%',vis:true},{k:'impressions',l:'Показы',w:'6%',vis:true},{k:'cpm',l:'CPM',w:'6%',vis:true},{k:'link_ctr',l:'CTR (link)',w:'6%',vis:true},{k:'unique_lc',l:'Uniq.clicks',w:'7%',vis:true},{k:'cpc_link',l:'CPC (link)',w:'6%',vis:true},{k:'clicks',l:'Клики',w:'5%',vis:false},{k:'ctr',l:'CTR (all)',w:'6%',vis:false},{k:'cpc',l:'CPC (all)',w:'6%',vis:false},{k:'budget',l:'Бюджет/день',w:'6%',ns:true,vis:true}],
  adset: [{k:'name',l:'Группа',w:'18%',ns:true,vis:true},{k:'_accName',l:'Аккаунт',w:'9%',vis:true},{k:'status',l:'Статус',w:'6%',vis:true},{k:'spend',l:'Потрачено',w:'7%',vis:true},{k:'value',l:'Results value',w:'7%',vis:true},{k:'roas',l:'ROAS',w:'6%',vis:true},{k:'results',l:'Results',w:'5%',vis:true},{k:'cpr',l:'Cost/result',w:'7%',vis:true},{k:'lead',l:'Leads',w:'5%',vis:true},{k:'cpl',l:'CPL',w:'6%',vis:true},{k:'impressions',l:'Показы',w:'6%',vis:true},{k:'cpm',l:'CPM',w:'6%',vis:true},{k:'link_ctr',l:'CTR (link)',w:'6%',vis:true},{k:'unique_lc',l:'Uniq.clicks',w:'7%',vis:true},{k:'cpc_link',l:'CPC (link)',w:'6%',vis:true},{k:'clicks',l:'Клики',w:'5%',vis:false},{k:'ctr',l:'CTR (all)',w:'6%',vis:false},{k:'cpc',l:'CPC (all)',w:'6%',vis:false},{k:'budget',l:'Бюджет/день',w:'6%',ns:true,vis:true}],
  ad:    [{k:'preview',l:'Креатив',w:'7%',ns:true,vis:true},{k:'name',l:'Объявление',w:'16%',ns:true,vis:true},{k:'_accName',l:'Аккаунт',w:'8%',vis:true},{k:'status',l:'Статус',w:'7%',vis:true},{k:'spend',l:'Потрачено',w:'7%',vis:true},{k:'value',l:'Results value',w:'7%',vis:true},{k:'roas',l:'ROAS',w:'6%',vis:true},{k:'results',l:'Results',w:'5%',vis:true},{k:'cpr',l:'Cost/result',w:'7%',vis:true},{k:'lead',l:'Leads',w:'5%',vis:true},{k:'cpl',l:'CPL',w:'6%',vis:true},{k:'impressions',l:'Показы',w:'6%',vis:true},{k:'cpm',l:'CPM',w:'6%',vis:true},{k:'link_ctr',l:'CTR (link)',w:'6%',vis:true},{k:'unique_lc',l:'Uniq.clicks',w:'7%',vis:true},{k:'cpc_link',l:'CPC (link)',w:'6%',vis:true},{k:'clicks',l:'Клики',w:'5%',vis:false},{k:'ctr',l:'CTR (all)',w:'6%',vis:false},{k:'cpc',l:'CPC (all)',w:'6%',vis:false}]
};
function cols(){return colState[level].filter(function(c){return c.vis;});}

function visibleRows(){
  var r=currentRows();
  if(activeOnly)r=r.filter(function(x){return x.status==='ACTIVE';});
  return r;
}

// ── UTILS ──
function f(n,d){if(n==null||n==='')return'—';var v=parseFloat(n);if(isNaN(v))return'—';return v.toLocaleString('ru-RU',{minimumFractionDigits:d||0,maximumFractionDigits:d||0});}
function fk(n){var v=parseInt(n||0);if(isNaN(v))return'—';if(v>=1e6)return(v/1e6).toFixed(1)+'M';if(v>=1000)return(v/1000).toFixed(1)+'K';return v.toLocaleString('ru-RU');}
function pad(n){return n<10?'0'+n:''+n;}
function se(t){var e=document.getElementById('errBar');e.textContent='⚠ '+t;e.style.display='block';setTimeout(function(){e.style.display='none';},10000);}
function ce(){document.getElementById('errBar').style.display='none';}
function spin(on){document.getElementById('spW').style.display=on?'inline-block':'none';document.getElementById('ldBtn').disabled=on;}
function set(id,v){var e=document.getElementById(id);if(e)e.innerHTML=v;}
function bdg(s){var m={ACTIVE:['ba','Активна'],PAUSED:['bp','Пауза'],ARCHIVED:['bo','Архив'],CAMPAIGN_PAUSED:['bp','Пауза'],ADSET_PAUSED:['bp','Пауза'],DELETED:['bo','Удалена']},r=m[s]||['bo',s||'—'];return'<span class="badge '+r[0]+'"><span class="dot"></span>'+r[1]+'</span>';}
function rc(v){if(v>=3)return' rg';if(v>=1)return' ro';return' rr';}

// ── ACTION TYPES BY OBJECTIVE ──
var OBJ_ACTIONS={
  'OUTCOME_SALES':['offsite_conversion.fb_pixel_purchase','purchase','omni_purchase'],
  'CONVERSIONS':['offsite_conversion.fb_pixel_purchase','purchase','omni_purchase'],
  'PRODUCT_CATALOG_SALES':['offsite_conversion.fb_pixel_purchase','purchase','omni_purchase'],
  'OUTCOME_LEADS':['lead','offsite_conversion.fb_pixel_lead','onsite_conversion.lead_grouped'],
  'LEAD_GENERATION':['lead','offsite_conversion.fb_pixel_lead'],
  'OUTCOME_TRAFFIC':['link_click','landing_page_view'],
  'LINK_CLICKS':['link_click'],
  'OUTCOME_AWARENESS':['reach'],'REACH':['reach'],'BRAND_AWARENESS':['reach'],
  'OUTCOME_ENGAGEMENT':['post_engagement'],'POST_ENGAGEMENT':['post_engagement'],
  'VIDEO_VIEWS':['video_view']
};
var DEF_ACTIONS=['offsite_conversion.fb_pixel_purchase','purchase','omni_purchase'];
var objMap={};

function getActionSum(arr,types){
  if(!arr||!arr.length)return 0;
  for(var i=0;i<types.length;i++){
    var tot=0,found=false;
    for(var j=0;j<arr.length;j++){if(arr[j].action_type===types[i]){tot+=parseFloat(arr[j].value||0);found=true;}}
    if(found)return tot;
  }
  return 0;
}

function ins(r){return r.insights&&r.insights.data&&r.insights.data[0]||{};}

function calcM(r){
  var n=ins(r);
  var spend=parseFloat(n.spend||0);
  var imp=parseInt(n.impressions||0);
  var clicks=parseInt(n.clicks||0);
  var obj=((r.objective||r._obj||'').toUpperCase());
  var types=OBJ_ACTIONS[obj]||DEF_ACTIONS;
  var isPurchase=types.indexOf('offsite_conversion.fb_pixel_purchase')>-1||types.indexOf('purchase')>-1;
  var results=getActionSum(n.actions||[],types);
  var value=isPurchase?getActionSum(n.action_values||[],['offsite_conversion.fb_pixel_purchase','purchase','omni_purchase']):0;
  var roas=0;
  if(isPurchase){if(n.purchase_roas&&n.purchase_roas.length)roas=parseFloat(n.purchase_roas[0].value||0);else if(value>0&&spend>0)roas=value/spend;}
  var ctr=imp>0?(clicks/imp*100):0;
  var cpc=clicks>0?(spend/clicks):0;
  var cpm=imp>0?(spend/imp*1000):0;
  var cpr=results>0?(spend/results):0;
  // New metrics
  var lead=getActionSum(n.actions||[],['lead','offsite_conversion.fb_pixel_lead','onsite_conversion.lead_grouped']);
  var cpl=lead>0?(spend/lead):0;
  var linkCtr=parseFloat(n.inline_link_click_ctr||0);
  var uniqueLC=parseInt(n.unique_inline_link_clicks||0);
  var cpcLink=parseFloat(n.cost_per_inline_link_click||0);
  return{spend:spend,imp:imp,clicks:clicks,ctr:ctr,cpc:cpc,cpm:cpm,results:results,value:value,roas:roas,cpr:cpr,lead:lead,cpl:cpl,linkCtr:linkCtr,uniqueLC:uniqueLC,cpcLink:cpcLink};
}

function sumRows(rows){
  var s=0,i=0,cl=0,res=0,val=0,cpmS=0,cpmC=0,lead=0,ulc=0;
  rows.forEach(function(r){var m=calcM(r);s+=m.spend;i+=m.imp;cl+=m.clicks;res+=m.results;val+=m.value;lead+=m.lead;ulc+=m.uniqueLC;if(m.cpm>0){cpmS+=m.cpm;cpmC++;}});
  var ctr=i>0?(cl/i*100):0,cpc=cl>0?(s/cl):0,cpm=cpmC>0?(cpmS/cpmC):0;
  var roas=val>0&&s>0?(val/s):0,cpr=res>0?(s/res):0;
  var cpl=lead>0?(s/lead):0;
  var linkCtr=i>0?(ulc/i*100):0;
  var cpcLink=ulc>0?(s/ulc):0;
  return{spend:s,imp:i,clicks:cl,ctr:ctr,cpc:cpc,cpm:cpm,results:res,value:val,roas:roas,cpr:cpr,lead:lead,cpl:cpl,linkCtr:linkCtr,uniqueLC:ulc,cpcLink:cpcLink};
}

// ── ACCOUNT / DATE ──
function selAllAccounts(el){
  allAccounts=true;acc='';accCur='mixed';
  document.querySelectorAll('.ab').forEach(function(b){b.classList.remove('on');});
  el.classList.add('on');
  autoToggleAccCol();
  if(tok){level='camp';selCampId='';selAdsetId='';loadCampaigns();}
}

function selAcc(id,name,cur,el){
  allAccounts=false;acc=id;accCur=cur;
  document.querySelectorAll('.ab').forEach(function(b){b.classList.remove('on');});
  el.classList.add('on');
  autoToggleAccCol();
  if(tok){level='camp';selCampId='';selAdsetId='';loadCampaigns();}
}

// ── DATE PICKER ──
var PRESETS=[{k:'today',l:'Сегодня'},{k:'yesterday',l:'Вчера'},{k:'',l:''},{k:'last_3d',l:'Последние 3 дня'},{k:'last_7d',l:'Последние 7 дней'},{k:'last_14d',l:'Последние 14 дней'},{k:'last_28d',l:'Последние 28 дней'},{k:'last_30d',l:'Последние 30 дней'},{k:'',l:''},{k:'this_week_sun_today',l:'Эта неделя'},{k:'last_week_sun_sat',l:'Прошлая неделя'},{k:'',l:''},{k:'this_month',l:'Этот месяц'},{k:'last_month',l:'Прошлый месяц'},{k:'',l:''},{k:'this_quarter',l:'Этот квартал'},{k:'last_quarter',l:'Прошлый квартал'}];
var MN=['Январь','Февраль','Март','Апрель','Май','Июнь','Июль','Август','Сентябрь','Октябрь','Ноябрь','Декабрь'];
var DN=['Пн','Вт','Ср','Чт','Пт','Сб','Вс'];
var dpOpen=false,dpS='',dpU='';
var calM=[new Date(),new Date(new Date().getFullYear(),new Date().getMonth()+1,1)];

function buildPL(){var h='';PRESETS.forEach(function(p){if(!p.k){h+='<div class="dp-sep"></div>';return;}h+='<div class="dp-pi'+(datePreset===p.k&&dateMode==='preset'?' on':'')+'" onclick="ppre(\''+p.k+'\',\''+p.l+'\')">'+p.l+'</div>';});set('dpPL',h);}
function ppre(k,l){dateMode='preset';datePreset=k;set('dateLbl',l);closeDP();refreshCurrent();}
function toggleDP(){dpOpen=!dpOpen;document.getElementById('dpDD').classList.toggle('open',dpOpen);if(dpOpen){dpS=dateSince;dpU=dateUntil;buildPL();renderCals();document.getElementById('dpF').value=dpS;document.getElementById('dpT').value=dpU;}}
function closeDP(){dpOpen=false;document.getElementById('dpDD').classList.remove('open');}
function applyDP(){if(!dpS||!dpU){se('Выберите диапазон дат');return;}dateMode='custom';dateSince=dpS;dateUntil=dpU;set('dateLbl',dateSince+' — '+dateUntil);closeDP();refreshCurrent();}
function renderCals(){for(var c=0;c<2;c++){var d=calM[c],y=d.getFullYear(),m=d.getMonth();var first=new Date(y,m,1).getDay(),off=(first===0)?6:first-1,days=new Date(y,m+1,0).getDate();var today=new Date();today.setHours(0,0,0,0);var h='<div class="dp-ch">'+(c===0?'<button class="dp-cn" onclick="navC(-1)">‹</button>':'<span style="width:24px"></span>')+'<span class="dp-ct">'+MN[m]+' '+y+'</span>'+(c===1?'<button class="dp-cn" onclick="navC(1)">›</button>':'<span style="width:24px"></span>')+'</div><div class="dp-cg">';DN.forEach(function(n){h+='<div class="dp-dn">'+n+'</div>';});for(var i=0;i<off;i++)h+='<div class="dp-d e"></div>';for(var day=1;day<=days;day++){var ds=y+'-'+pad(m+1)+'-'+pad(day),cls='dp-d',dt=new Date(y,m,day);dt.setHours(0,0,0,0);if(dt.getTime()===today.getTime())cls+=' td';if(dpS&&dpU){if(ds===dpS&&ds===dpU)cls+=' sel';else if(ds===dpS)cls+=' rs';else if(ds===dpU)cls+=' re';else if(ds>dpS&&ds<dpU)cls+=' ir';}else if(dpS&&ds===dpS)cls+=' sel';h+='<div class="'+cls+'" onclick="pickD(\''+ds+'\')">'+day+'</div>';}h+='</div>';document.getElementById('cal'+c).innerHTML=h;}}
function navC(dir){calM[0]=new Date(calM[0].getFullYear(),calM[0].getMonth()+dir,1);calM[1]=new Date(calM[0].getFullYear(),calM[0].getMonth()+1,1);renderCals();}
function pickD(ds){if(!dpS||dpU){dpS=ds;dpU='';}else{if(ds<dpS){dpU=dpS;dpS=ds;}else dpU=ds;}document.getElementById('dpF').value=dpS;document.getElementById('dpT').value=dpU;renderCals();}
function onDI(w){var v=document.getElementById(w==='from'?'dpF':'dpT').value.trim(),iso=parseD(v);if(iso){if(w==='from')dpS=iso;else dpU=iso;renderCals();}}
function parseD(s){var m=s.match(/^(\d{2})\.(\d{2})\.(\d{4})$/);if(m)return m[3]+'-'+m[2]+'-'+m[1];m=s.match(/^(\d{4})-(\d{2})-(\d{2})$/);if(m)return s;return null;}
document.addEventListener('click',function(e){if(dpOpen&&!document.querySelector('.date-wrap').contains(e.target))closeDP();});

function buildIns(){if(dateMode==='preset')return'insights.date_preset('+datePreset+')';return'insights.time_range({"since":"'+dateSince+'","until":"'+dateUntil+'"})'}
var INS='{spend,impressions,clicks,ctr,cpc,cpm,actions,action_values,purchase_roas,inline_link_click_ctr,unique_inline_link_clicks,cost_per_inline_link_click}';

// ── REQUEST QUEUE & RATE LIMITER ──
var _queue=[];
var _lastRequest=0;
var _MIN_INTERVAL=600; // ms minimum between requests
var _processing=false;
var _requestCount=0;
var _requestWindow=[];

function queueRequest(fn){
  return new Promise(function(resolve,reject){
    _queue.push({fn:fn,resolve:resolve,reject:reject});
    processQueue();
  });
}

function processQueue(){
  if(_processing||_queue.length===0) return;
  _processing=true;
  var now=Date.now();
  var wait=Math.max(0, _lastRequest+_MIN_INTERVAL-now);
  setTimeout(function(){
    var item=_queue.shift();
    if(!item){_processing=false;return;}
    // Track requests per minute
    _requestWindow=_requestWindow.filter(function(t){return now-t<60000;});
    _requestWindow.push(Date.now());
    _requestCount=_requestWindow.length;
    updateRateIndicator();
    _lastRequest=Date.now();
    _processing=false;
    item.fn().then(item.resolve).catch(item.reject).finally(function(){
      processQueue();
    });
  }, wait);
}

function updateRateIndicator(){
  var el=document.getElementById('rateInd');
  if(!el) return;
  var pct=Math.min(100,Math.round(_requestCount/1.5)); // 150 req/hr safe limit
  var color=pct>80?'var(--red)':pct>50?'var(--orange)':'var(--green)';
  el.innerHTML='API: <span style="color:'+color+';font-weight:600">'+_requestCount+'/150</span> за час';
}

// Facebook API error codes
var FB_ERRORS={
  4:  'Превышен лимит приложения. Подождите 1 час.',
  17: 'Превышен лимит запросов пользователя. Подождите 15-30 минут.',
  32: 'Превышен лимит страницы.',
  613:'Слишком частые запросы. Подождите несколько минут.',
  190:'Токен недействителен или истёк. Получите новый токен.',
  200:'Недостаточно прав. Проверьте scopes токена.',
  102:'Токен истёк. Получите новый долгосрочный токен.',
  10: 'Нет прав на этот объект. Проверьте доступ к аккаунту.',
};

function parseFbError(d){
  if(!d.error) return null;
  var code=d.error.code||0;
  var sub=d.error.error_subcode||0;
  var custom=FB_ERRORS[code]||FB_ERRORS[sub];
  if(custom) return'['+code+'] '+custom;
  return d.error.message||'Ошибка Facebook API';
}

function apiFetch(path,fields,overrideToken){
  return queueRequest(function(){
    var t=overrideToken||tok;
    var url='/api?token='+encodeURIComponent(t)+'&path='+encodeURIComponent(path)+'&fields='+encodeURIComponent(fields);
    return fetch(url).then(function(r){return r.json();}).then(function(d){
      var err=parseFbError(d);
      if(err) throw new Error(err);
      return d;
    });
  });
}

// ── TOKEN PERSISTENCE ──
function saveToken(t){try{localStorage.setItem('fb_dash_token',t);}catch(e){}}
function loadSavedToken(){try{return localStorage.getItem('fb_dash_token')||'';}catch(e){return '';}}

// Load saved token on page open
window.addEventListener('load',function(){
  try{
    var czSaved=localStorage.getItem('fb_tok_cz')||'';
    var ukSaved=localStorage.getItem('fb_tok_uk')||'';
    if(czSaved) document.getElementById('tok-cz').value=czSaved;
    if(ukSaved) document.getElementById('tok-uk').value=ukSaved;
    if(czSaved||ukSaved){
      TOKEN_GROUPS.forEach(function(g){
        if(g.id==='cz') g.token=czSaved;
        if(g.id==='uk') g.token=ukSaved;
      });
      tok=czSaved||ukSaved;
    }
  }catch(e){}
});

// ── INIT ──
var _initDebounce=null;
function init(){
  var czTok=document.getElementById('tok-cz').value.trim();
  var ukTok=document.getElementById('tok-uk').value.trim();
  if(!czTok&&!ukTok){se('Введите хотя бы один токен');return;}
  // Set group tokens
  TOKEN_GROUPS.forEach(function(g){
    if(g.id==='cz') g.token=czTok;
    if(g.id==='uk') g.token=ukTok;
  });
  // Main token = first available
  tok=czTok||ukTok;
  // Save both
  try{if(czTok)localStorage.setItem('fb_tok_cz',czTok);if(ukTok)localStorage.setItem('fb_tok_uk',ukTok);}catch(e){}
  // Generate account buttons dynamically
  var wrap=document.getElementById('accWrap');
  if(wrap){
    wrap.innerHTML='<span style="font-size:11px;color:var(--tx3);font-weight:600">АККАУНТ</span>'
      +'<button class="ab" id="ab-all" onclick="selAllAccounts(this)">Все аккаунты</button>';
    ACCOUNTS.forEach(function(a){
      var btn=document.createElement('button');
      btn.className='ab';
      btn.textContent=a.name;
      btn.onclick=function(){selAcc(a.id,a.name,a.cur,btn);};
      wrap.appendChild(btn);
    });
    // Select first account by default
    if(ACCOUNTS.length>0&&!acc){
      var firstBtn=wrap.querySelectorAll('.ab')[1];
      if(firstBtn) firstBtn.click();
    }
  }
  ce();
  document.getElementById('accWrap').style.display='flex';
  document.getElementById('mainNav').style.display='flex';
  document.getElementById('toolbar').style.display='flex';
  level='camp';selCampId='';selAdsetId='';checkedIds={};
  loadCampaigns();
}

var _refreshCooldown=false;

function safeRefresh(){
  if(_refreshCooldown){se('Подождите перед следующим обновлением');return;}
  _refreshCooldown=true;
  var btn=document.getElementById('btnRefresh');
  var secs=5;
  btn.disabled=true;
  var countdown=setInterval(function(){
    btn.innerHTML='<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.84"/></svg> ('+secs+'s)';
    secs--;
    if(secs<0){
      clearInterval(countdown);
      _refreshCooldown=false;
      btn.disabled=false;
      btn.innerHTML='<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.84"/></svg> Обновить';
    }
  },1000);
  refreshCurrent();
}

function refreshCurrent(){
  if(level==='camp') loadCampaigns();
  else if(level==='adset') selCampId ? loadAdsets(selCampId) : loadAllAdsets();
  else selAdsetId ? loadAds(selAdsetId) : loadAllAds();
}

// ── LOAD CAMPAIGNS ──
function loadCampaigns(){
  level='camp';selCampId='';selAdsetId='';checkedIds={};
  updateNav();setLoading();spin(true);
  if(allAccounts){ loadAllAccountsCampaigns(); return; }
  var ins2=buildIns()+INS;
  apiFetch(acc+'/campaigns','name,status,objective,daily_budget,lifetime_budget,'+ins2)
    .then(function(d){
      spin(false);campData=d.data||[];
      var acctObj=ACCOUNTS.find(function(a){return a.id===acc;})||{name:'',cur:accCur};
      campData.forEach(function(c){c._accName=acctObj.name;c._accCur=acctObj.cur;});
      objMap={};campData.forEach(function(c){if(c.objective)objMap[c.id]=c.objective;});
      set('nc-camp',campData.length);
      document.getElementById('nav-adset').disabled=false;
      document.getElementById('nav-ad').disabled=false;
      sortCol='spend';sortDir=-1;
      renderTable();
    }).catch(function(e){spin(false);se(e.message);});
}

function loadAllAccountsCampaigns(){
  var ins2=buildIns()+INS;
  var fields='name,status,objective,daily_budget,lifetime_budget,'+ins2;
  var results=[];var idx=0;
  function fetchNext(){
    if(idx>=ACCOUNTS.length){
      spin(false);campData=results;
      objMap={};campData.forEach(function(c){if(c.objective)objMap[c.id]=c.objective;});
      set('nc-camp',campData.length);
      document.getElementById('nav-adset').disabled=false;
      document.getElementById('nav-ad').disabled=false;
      sortCol='spend';sortDir=-1;renderTable();return;
    }
    var acct=ACCOUNTS[idx++];
    apiFetch(acct.id+'/campaigns',fields,getToken(acct.id))
      .then(function(d){
        var rows=d.data||[];
        rows.forEach(function(c){c._accName=acct.name;c._accCur=acct.cur;});
        results=results.concat(rows);fetchNext();
      }).catch(function(e){se('Ошибка '+acct.name+': '+e.message);fetchNext();});
  }
  fetchNext();
}



// ── LOAD ADSETS ──
function loadAdsets(campId){
  if(!campId)return;
  level='adset';selAdsetId='';checkedIds={};
  updateNav();setLoading();spin(true);
  var ins2=buildIns()+INS;
  apiFetch(campId+'/adsets','name,status,campaign_id,daily_budget,lifetime_budget,targeting,optimization_goal,'+ins2)
    .then(function(d){
      spin(false);adsetData=d.data||[];
      adsetData.forEach(function(a){if(!a.objective&&objMap[a.campaign_id])a._obj=objMap[a.campaign_id];});
      set('nc-adset',adsetData.length);
      document.getElementById('nav-adset').disabled=false;
      sortCol='spend';sortDir=-1;
      renderTable();
    }).catch(function(e){spin(false);se(e.message);});
}

// ── LOAD ADS ──
function loadAds(adsetId){
  if(!adsetId)return;
  level='ad';checkedIds={};
  updateNav();setLoading();spin(true);
  var campObj=selCampId?objMap[selCampId]:'';
  var ins2=buildIns()+INS;
  apiFetch(adsetId+'/ads','name,status,campaign_id,adset_id,creative{name,thumbnail_url,title,body},'+ins2)
    .then(function(d){
      spin(false);adData=d.data||[];
      adData.forEach(function(a){if(!a.objective){if(campObj)a._obj=campObj;else if(objMap[a.campaign_id])a._obj=objMap[a.campaign_id];}});
      set('nc-ad',adData.length);
      document.getElementById('nav-ad').disabled=false;
      sortCol='spend';sortDir=-1;
      renderTable();
    }).catch(function(e){spin(false);se(e.message);});
}

// ── NAVIGATION ──
function goLevel(lvl){
  if(lvl==='camp'){
    level='camp';updateNav();renderTable();
  } else if(lvl==='adset'){
    if(selCampId) loadAdsets(selCampId);
    else loadAllAdsets();
  } else if(lvl==='ad'){
    if(selAdsetId) loadAds(selAdsetId);
    else loadAllAds();
  }
}

function autoToggleAccCol(){
  ['camp','adset','ad'].forEach(function(t){
    var col=colState[t].find(function(c){return c.k==='_accName';});
    if(col) col.vis=allAccounts;
  });
}

function loadAllAdsets(){
  level='adset';selAdsetId='';checkedIds={};
  updateNav();setLoading();spin(true);
  var ins2=buildIns()+INS;
  var fields='name,status,campaign_id,daily_budget,lifetime_budget,'+ins2;
  if(allAccounts){
    var results=[];var idx=0;
    function fetchNext(){
      if(idx>=ACCOUNTS.length){
        spin(false);adsetData=results;
        adsetData.forEach(function(a){if(!a.objective&&objMap[a.campaign_id])a._obj=objMap[a.campaign_id];});
        set('nc-adset',adsetData.length);
        document.getElementById('nav-adset').disabled=false;
        sortCol='spend';sortDir=-1;renderTable();return;
      }
      var acct=ACCOUNTS[idx++];
      apiFetch(acct.id+'/adsets',fields,getToken(acct.id))
        .then(function(d){
          var rows=d.data||[];
          rows.forEach(function(a){a._accName=acct.name;a._accCur=acct.cur;});
          results=results.concat(rows);fetchNext();
        }).catch(function(e){se('Ошибка '+acct.name+': '+e.message);fetchNext();});
    }
    fetchNext();
  } else {
    apiFetch(acc+'/adsets',fields,getToken(acc))
      .then(function(d){
        spin(false);adsetData=d.data||[];
        var acctObj=ACCOUNTS.find(function(a){return a.id===acc;})||{name:'',cur:accCur};
        adsetData.forEach(function(a){
          a._accName=acctObj.name;a._accCur=acctObj.cur;
          if(!a.objective&&objMap[a.campaign_id])a._obj=objMap[a.campaign_id];
        });
        set('nc-adset',adsetData.length);
        document.getElementById('nav-adset').disabled=false;
        sortCol='spend';sortDir=-1;renderTable();
      }).catch(function(e){spin(false);se(e.message);});
  }
}

function loadAllAds(){
  level='ad';checkedIds={};
  updateNav();setLoading();spin(true);
  var ins2=buildIns()+INS;
  var fields='name,status,campaign_id,adset_id,creative{name,thumbnail_url,title,body},'+ins2;
  if(allAccounts){
    var results=[];var idx=0;
    function fetchNext2(){
      if(idx>=ACCOUNTS.length){
        spin(false);adData=results;
        adData.forEach(function(a){if(!a.objective&&objMap[a.campaign_id])a._obj=objMap[a.campaign_id];});
        set('nc-ad',adData.length);
        document.getElementById('nav-ad').disabled=false;
        sortCol='spend';sortDir=-1;renderTable();return;
      }
      var acct=ACCOUNTS[idx++];
      apiFetch(acct.id+'/ads',fields,getToken(acct.id))
        .then(function(d){
          var rows=d.data||[];
          rows.forEach(function(a){a._accName=acct.name;a._accCur=acct.cur;});
          results=results.concat(rows);fetchNext2();
        }).catch(function(e){se('Ошибка '+acct.name+': '+e.message);fetchNext2();});
    }
    fetchNext2();
  } else {
    apiFetch(acc+'/ads',fields,getToken(acc))
      .then(function(d){
        spin(false);adData=d.data||[];
        var acctObj=ACCOUNTS.find(function(a){return a.id===acc;})||{name:'',cur:accCur};
        adData.forEach(function(a){
          a._accName=acctObj.name;a._accCur=acctObj.cur;
          if(!a.objective&&objMap[a.campaign_id])a._obj=objMap[a.campaign_id];
        });
        set('nc-ad',adData.length);
        document.getElementById('nav-ad').disabled=false;
        sortCol='spend';sortDir=-1;renderTable();
      }).catch(function(e){spin(false);se(e.message);});
  }
}

function updateNav(){
  ['camp','adset','ad'].forEach(function(l){document.getElementById('nav-'+l).classList.remove('on');});
  document.getElementById('nav-'+level).classList.add('on');
  // Enable/disable based on selection state
  document.getElementById('nav-adset').disabled = false;
  document.getElementById('nav-ad').disabled = false;
  // Labels
  set('nav-adset-label',selCampId?('Группы: '+selCampName.substring(0,25)+(selCampName.length>25?'…':'')):('Группы объявлений'));
  set('nav-ad-label',selAdsetId?('Объявления: '+selAdsetName.substring(0,20)+(selAdsetName.length>20?'…':'')):('Объявления'));
  // Selected info
  var rows=visibleRows();
  var checked=Object.keys(checkedIds).filter(function(k){return checkedIds[k];});
  set('selInfo','<strong>'+rows.length+'</strong> записей'+(checked.length?' · <strong>'+checked.length+'</strong> выбрано':'')+(activeOnly?' · <span style="color:var(--ac)">только активные</span>':''));
}

function currentRows(){
  if(level==='camp')return campData;
  if(level==='adset')return adsetData;
  return adData;
}

var _rowsMap={};

function clickName(id){
  var r=_rowsMap[id]||{};
  var name=r.name||'';
  if(level==='camp'){
    selCampId=id;selCampName=name;
    document.getElementById('nav-adset').disabled=false;
    set('nc-adset','...');set('nc-ad','—');
    document.getElementById('nav-ad').disabled=true;
    adData=[];selAdsetId='';selAdsetName='';
    loadAdsets(id);
  } else if(level==='adset'){
    selAdsetId=id;selAdsetName=name;
    document.getElementById('nav-ad').disabled=false;
    set('nc-ad','...');
    loadAds(id);
  }
}

// ── SORT ──
function sortBy(col){
  if(sortCol===col)sortDir*=-1;else{sortCol=col;sortDir=-1;}
  renderTable();
}
function sortVal(r,k){
  var m=calcM(r);
  if(k==='name')return(r.name||'').toLowerCase();
  if(k==='status')return r.status||'';
  if(k==='budget')return parseInt(r.daily_budget||0);
  if(k==='_accName')return(r._accName||'').toLowerCase();
  return m[k]||0;
}
function sorted(rows){
  var r=rows.slice();
  r.sort(function(a,b){var av=sortVal(a,sortCol),bv=sortVal(b,sortCol);if(typeof av==='string')return sortDir*(av>bv?1:av<bv?-1:0);return sortDir*(bv-av);});
  return r;
}

// ── CHECKBOX ──
function toggleAll(el){
  var rows=visibleRows();
  rows.forEach(function(r){checkedIds[r.id]=el.checked;});
  if(el.checked&&rows.length>0)selectRow(rows[0].id);
  else clearSelection();
  updateNav();renderTable();
}
function toggleRow(id,el){
  checkedIds[id]=el.checked;
  if(el.checked){selectRow(id);}
  else{
    var rows=visibleRows();
    var other=null;
    for(var i=0;i<rows.length;i++){if(rows[i].id!==id&&checkedIds[rows[i].id]){other=rows[i];break;}}
    if(other)selectRow(other.id);else clearSelection();
  }
  updateNav();renderTable();
}
function rowClick(id){
  var rows=visibleRows();
  rows.forEach(function(r){checkedIds[r.id]=false;});
  checkedIds[id]=true;
  selectRow(id);
  updateNav();renderTable();
}
function selectRow(id){
  var r=_rowsMap[id];if(!r)return;
  if(level==='camp'){
    selCampId=id;selCampName=r.name||'';
    document.getElementById('nav-adset').disabled=false;
    set('nc-adset','›');
  } else if(level==='adset'){
    selAdsetId=id;selAdsetName=r.name||'';
    document.getElementById('nav-ad').disabled=false;
    set('nc-ad','›');
  }
}
function clearSelection(){
  if(level==='camp'){selCampId='';selCampName='';}
  else if(level==='adset'){selAdsetId='';selAdsetName='';}
}


// ── RENDER ──
var COLS_CAMP=null,COLS_ADSET=null,COLS_AD=null; // kept for compat, unused

function setLoading(){var cl=cols();set('tBody','<tr><td colspan="'+(cl.length+2)+'"><div class="empty">Загружаю...</div></td></tr>');set('tFoot','');var sb=document.getElementById('sumBar');if(sb)sb.style.display='none';}

function renderTable(){
  var cl=cols();
  var rows=visibleRows();
  var sr=sorted(rows);
  // Head
  var h='<tr><th class="chk"><input type="checkbox" id="chkAll" onclick="toggleAll(this)"/></th><th class="chk" style="width:48px"></th>';
  cl.forEach(function(c){var isSrt=sortCol===c.k;h+='<th style="width:'+c.w+'"'+(c.ns?'':' onclick="sortBy(\''+c.k+'\')"')+(isSrt?' class="srt"':'')+'>'+(c.ns?c.l:(c.l+'<span class="si">'+(isSrt?(sortDir===-1?'▼':'▲'):'⇅')+'</span>'))+'</th>';});
  h+='</tr>';set('tHead',h);
  // Body
  if(!sr.length){set('tBody','<tr><td colspan="'+(cl.length+2)+'"><div class="empty">'+(activeOnly?'Нет активных за выбранный период':'Нет данных за выбранный период')+'</div></td></tr>');set('tFoot','');document.getElementById('sumBar').style.display='none';updateNav();return;}
  var isCheckedAll=sr.every(function(r){return checkedIds[r.id];});
  var chkAllEl=document.getElementById('chkAll');if(chkAllEl)chkAllEl.checked=isCheckedAll&&sr.length>0;
  var canDrill=level==='camp'||level==='adset';
  // Populate global map for safe clickName lookup
  sr.forEach(function(r){_rowsMap[r.id]=r;});
  set('tBody',sr.map(function(r,i){
    var m=calcM(r);var isChk=!!checkedIds[r.id];
    var rowCls=isChk?' class="selected"':'';
    var tds='';
    cl.forEach(function(c){
      if(c.k==='preview'){
        var cr=r.creative||{};
        var thumb=cr.thumbnail_url||'';
        var title=cr.title||'';
        var body=(cr.body||'').substring(0,120)+(cr.body&&cr.body.length>120?'…':'');
        if(thumb){
          tds+='<td style="padding:4px 8px" onclick="event.stopPropagation()"><div class="cr-wrap">'
            +'<img src="'+thumb+'" class="cr-thumb" onerror="this.style.display=\'none\'">'
            +'<div class="cr-tooltip"><div class="cr-tt-img"><img src="'+thumb+'"></div>'
            +(title?'<div class="cr-tt-title">'+title+'</div>':'')
            +(body?'<div class="cr-tt-body">'+body+'</div>':'')
            +'</div></div></td>';
        } else {
          tds+='<td style="color:var(--tx3);font-size:11px;padding:4px 8px">—</td>';
        }
      }
      else if(c.k==='name'){var nm=r.name||'—';var nameHtml=canDrill?'<a class="name-link" onclick="event.stopPropagation();clickName(\''+r.id+'\')">'+nm+'</a>':'<span class="name-static">'+nm+'</span>';tds+='<td title="'+nm+'">'+nameHtml+'</td>';}
      else if(c.k==='_accName'){
        var an=r._accName||'—';
        var accColors={'Ber-Miroslava-RK1':'#1877f2','Ber-Miroslava-RK2':'#0d9488','Ber-Miroslava-RK3':'#7c3aed','Ber-Miroslava-RK4':'#dc6f20','Ber-Miroslava-RK5':'#059669','Lesya Dumilo':'#be185d'};
        var accColor=accColors[an]||'#6b7280';
        tds+='<td><span style="font-size:11px;padding:2px 7px;border-radius:20px;background:'+accColor+'18;color:'+accColor+';font-weight:500;white-space:nowrap">'+an+'</span></td>';
      }
      else if(c.k==='status')tds+='<td>'+bdg(r.status)+'</td>';
      else if(c.k==='spend')tds+='<td>'+f(m.spend,2)+'</td>';
      else if(c.k==='impressions')tds+='<td>'+fk(m.imp)+'</td>';
      else if(c.k==='clicks')tds+='<td>'+fk(m.clicks)+'</td>';
      else if(c.k==='ctr')tds+='<td>'+(m.ctr>0?f(m.ctr,2)+'%':'—')+'</td>';
      else if(c.k==='cpc')tds+='<td>'+(m.cpc>0?f(m.cpc,2):'—')+'</td>';
      else if(c.k==='cpm')tds+='<td>'+(m.cpm>0?f(m.cpm,2):'—')+'</td>';
      else if(c.k==='results')tds+='<td>'+(m.results>0?fk(m.results):'—')+'</td>';
      else if(c.k==='value')tds+='<td>'+(m.value>0?f(m.value,2):'—')+'</td>';
      else if(c.k==='roas')tds+='<td>'+(m.roas>0?'<span class="'+rc(m.roas)+'">'+f(m.roas,2)+'x</span>':'—')+'</td>';
      else if(c.k==='cpr')tds+='<td>'+(m.cpr>0?f(m.cpr,2):'—')+'</td>';
      else if(c.k==='lead')tds+='<td>'+(m.lead>0?fk(m.lead):'—')+'</td>';
      else if(c.k==='cpl')tds+='<td>'+(m.cpl>0?f(m.cpl,2):'—')+'</td>';
      else if(c.k==='link_ctr')tds+='<td>'+(m.linkCtr>0?f(m.linkCtr,2)+'%':'—')+'</td>';
      else if(c.k==='unique_lc')tds+='<td>'+(m.uniqueLC>0?fk(m.uniqueLC):'—')+'</td>';
      else if(c.k==='cpc_link')tds+='<td>'+(m.cpcLink>0?f(m.cpcLink,2):'—')+'</td>';
      else if(c.k==='budget'){var bg=r.daily_budget?f(parseInt(r.daily_budget)/100,0):(r.lifetime_budget?'∞':'—');tds+='<td id="bc'+i+'" onclick="event.stopPropagation()"><div class="be"><span>'+bg+'</span>'+(r.daily_budget&&level!=='ad'?'<button class="sbtn" onclick="event.stopPropagation();eb('+i+',\''+r.id+'\','+r.daily_budget+')">✏</button>':'')+'</div></td>';}
      else tds+='<td>—</td>';
    });
    var toggleHtml='<label class="toggle" onclick="event.stopPropagation()"><input type="checkbox" '+(r.status==='ACTIVE'?'checked':'')+' onchange="pauseToggle(\''+r.id+'\',this)"/><span class="slider"></span></label>';
    return'<tr'+rowCls+' onclick="rowClick(\''+r.id+'\')" style="cursor:pointer"><td class="chk-td" onclick="event.stopPropagation()"><input type="checkbox" '+(isChk?'checked':'')+' onchange="toggleRow(\''+r.id+'\',this)"/></td><td class="chk-td">'+toggleHtml+'</td>'+tds+'</tr>';
  }).join(''));
  // Foot — empty td for non-data columns to keep alignment
  var sm=sumRows(sr);var active=sr.filter(function(r){return r.status==='ACTIVE';}).length;
  var cur=accCur==='mixed'?'CZK':accCur;
  var ft='<tr><td colspan="2"><strong>Итого: '+sr.length+' (акт: '+active+')</strong></td>';
  cl.forEach(function(c){
    if(c.k==='name'||c.k==='status'||c.k==='_accName'){ft+='<td></td>';return;}
    if(c.k==='spend')ft+='<td><strong>'+f(sm.spend,2)+' '+cur+'</strong></td>';
    else if(c.k==='impressions')ft+='<td>'+fk(sm.imp)+'</td>';
    else if(c.k==='clicks')ft+='<td>'+fk(sm.clicks)+'</td>';
    else if(c.k==='ctr')ft+='<td>'+(sm.ctr>0?f(sm.ctr,2)+'%':'—')+'</td>';
    else if(c.k==='cpc')ft+='<td>'+(sm.cpc>0?f(sm.cpc,2):'—')+'</td>';
    else if(c.k==='cpm')ft+='<td>'+(sm.cpm>0?f(sm.cpm,2):'—')+'</td>';
    else if(c.k==='results')ft+='<td>'+(sm.results>0?fk(sm.results):'—')+'</td>';
    else if(c.k==='value')ft+='<td>'+(sm.value>0?f(sm.value,2):'—')+'</td>';
    else if(c.k==='roas')ft+='<td>'+(sm.roas>0?'<span class="'+rc(sm.roas)+'">'+f(sm.roas,2)+'x</span>':'—')+'</td>';
    else if(c.k==='cpr')ft+='<td>'+(sm.cpr>0?f(sm.cpr,2):'—')+'</td>';
    else if(c.k==='lead')ft+='<td>'+(sm.lead>0?fk(sm.lead):'—')+'</td>';
    else if(c.k==='cpl')ft+='<td>'+(sm.cpl>0?f(sm.cpl,2):'—')+'</td>';
    else if(c.k==='link_ctr')ft+='<td>'+(sm.linkCtr>0?f(sm.linkCtr,2)+'%':'—')+'</td>';
    else if(c.k==='unique_lc')ft+='<td>'+(sm.uniqueLC>0?fk(sm.uniqueLC):'—')+'</td>';
    else if(c.k==='cpc_link')ft+='<td>'+(sm.cpcLink>0?f(sm.cpcLink,2):'—')+'</td>';
    else ft+='<td>—</td>';
  });ft+='</tr>';set('tFoot',ft);
  // Summary bar
  var sb=document.getElementById('sumBar');sb.style.display='flex';
  function si(l,v,cls){return'<div class="sum-item"><div class="sum-label">'+l+'</div><div class="sum-val'+(cls?' '+cls:'')+'">'+v+'</div></div>';}
  var cur=accCur==='mixed'?'CZK':accCur;
  sb.innerHTML=
    si('Потрачено',f(sm.spend,2)+' '+cur)+
    si('Показы',fk(sm.imp))+
    si('CPM',sm.cpm>0?f(sm.cpm,2):'—')+
    si('Клики',fk(sm.clicks))+
    si('CTR (all)',sm.ctr>0?f(sm.ctr,2)+'%':'—')+
    si('CTR (link)',sm.linkCtr>0?f(sm.linkCtr,2)+'%':'—')+
    si('Uniq.clicks',sm.uniqueLC>0?fk(sm.uniqueLC):'—')+
    si('CPC (link)',sm.cpcLink>0?f(sm.cpcLink,2):'—')+
    si('Results',sm.results>0?fk(sm.results):'—')+
    si('Results value',sm.value>0?f(sm.value,2):'—')+
    (sm.roas>0?si('ROAS',f(sm.roas,2)+'x',rc(sm.roas)):si('ROAS','—'))+
    si('Cost/result',sm.cpr>0?f(sm.cpr,2):'—')+
    si('Leads',sm.lead>0?fk(sm.lead):'—')+
    si('CPL',sm.cpl>0?f(sm.cpl,2):'—');
  updateNav();
  if(colPanelOpen)buildColPanel();
  // Auto-save snapshot to DB
  autoSave(sr);
}

function autoSave(rows){
  if(!tok||!rows||!rows.length) return;
  var accId=allAccounts?'all':acc;
  var accNm=allAccounts?'All':ACCOUNTS.find(function(a){return a.id===acc;})||{name:''};
  accNm=typeof accNm==='object'?accNm.name:accNm;
  var preset=dateMode==='preset'?datePreset:(dateSince+'/'+dateUntil);
  var url='/api/save?token='+encodeURIComponent(tok)+'&account='+encodeURIComponent(accId)+'&acc_name='+encodeURIComponent(accNm)+'&level='+level+'&preset='+encodeURIComponent(preset)+'&rows='+encodeURIComponent(JSON.stringify(rows.slice(0,200)));
  fetch(url).then(function(r){return r.json();}).then(function(d){
    if(d.ok) console.log('Saved '+d.saved+' rows to DB');
  }).catch(function(){});
}

// ── PAUSE TOGGLE ──
function pauseToggle(id,el){
  var newStatus=el.checked?'ACTIVE':'PAUSED';
  fetch('/api/update?token='+encodeURIComponent(tok)+'&id='+encodeURIComponent(id)+'&status='+newStatus)
    .then(function(r){return r.json();}).then(function(d){
      if(d.error){se(d.error.message);el.checked=!el.checked;}
      else{var rows=currentRows();rows.forEach(function(r){if(r.id===id)r.status=newStatus;});renderTable();}
    }).catch(function(){el.checked=!el.checked;});
}

// ── ACTIVE ONLY ──
function toggleActiveOnly(){
  activeOnly=!activeOnly;
  var btn=document.getElementById('btnActive');
  btn.classList.toggle('btn-active',activeOnly);
  renderTable();
}

// ── COLUMN PANEL ──
function toggleColPanel(){
  colPanelOpen=!colPanelOpen;
  var p=document.getElementById('colPanel');
  p.classList.toggle('open',colPanelOpen);
  document.getElementById('btnCols').classList.toggle('btn-active',colPanelOpen);
  if(colPanelOpen) buildColPanel();
}

var _dragIdx=null;

function buildColPanel(){
  var st=colState[level];
  var body=document.getElementById('colPanelBody');
  body.innerHTML='';
  st.forEach(function(c,i){
    var row=document.createElement('div');
    row.className='col-row';
    row.setAttribute('data-idx',i);
    row.setAttribute('draggable',c.ns?'false':'true');
    row.innerHTML=
      (c.ns?'<span style="width:18px;flex-shrink:0"></span>':
        '<span class="drag-handle" title="Перетащи для сортировки">&#9776;</span>')+
      '<input type="checkbox" '+(c.vis?'checked':'')+(c.ns?' disabled':'')+
      ' onchange="toggleCol('+i+',this)"/>'+
      '<span class="col-row-label'+(c.vis?'':' dimmed')+'">'+c.l+'</span>';
    if(!c.ns){
      row.addEventListener('dragstart',function(e){
        _dragIdx=i;row.classList.add('dragging');
        e.dataTransfer.effectAllowed='move';
      });
      row.addEventListener('dragend',function(){
        row.classList.remove('dragging');
        body.querySelectorAll('.col-row').forEach(function(r){r.classList.remove('drag-over');});
      });
      row.addEventListener('dragover',function(e){
        e.preventDefault();e.dataTransfer.dropEffect='move';
        body.querySelectorAll('.col-row').forEach(function(r){r.classList.remove('drag-over');});
        row.classList.add('drag-over');
      });
      row.addEventListener('drop',function(e){
        e.preventDefault();
        var targetIdx=parseInt(row.getAttribute('data-idx'));
        if(_dragIdx===null||_dragIdx===targetIdx)return;
        var st2=colState[level];
        var moved=st2.splice(_dragIdx,1)[0];
        st2.splice(targetIdx,0,moved);
        _dragIdx=null;
        buildColPanel();
        renderTable();
      });
    }
    body.appendChild(row);
  });
}

function toggleCol(i,el){
  colState[level][i].vis=el.checked;
  buildColPanel();
  renderTable();
}

function showAllCols(){
  colState[level].forEach(function(c){c.vis=true;});
  buildColPanel();renderTable();
}

var _defaultCols={
  camp:[{k:'name',l:'Кампания',w:'18%',ns:true,vis:true},{k:'_accName',l:'Аккаунт',w:'9%',vis:true},{k:'status',l:'Статус',w:'6%',vis:true},{k:'spend',l:'Потрачено',w:'7%',vis:true},{k:'value',l:'Results value',w:'7%',vis:true},{k:'roas',l:'ROAS',w:'6%',vis:true},{k:'results',l:'Results',w:'5%',vis:true},{k:'cpr',l:'Cost/result',w:'7%',vis:true},{k:'lead',l:'Leads',w:'5%',vis:true},{k:'cpl',l:'CPL',w:'6%',vis:true},{k:'impressions',l:'Показы',w:'6%',vis:true},{k:'cpm',l:'CPM',w:'6%',vis:true},{k:'link_ctr',l:'CTR (link)',w:'6%',vis:true},{k:'unique_lc',l:'Uniq.clicks',w:'7%',vis:true},{k:'cpc_link',l:'CPC (link)',w:'6%',vis:true},{k:'clicks',l:'Клики',w:'5%',vis:false},{k:'ctr',l:'CTR (all)',w:'6%',vis:false},{k:'cpc',l:'CPC (all)',w:'6%',vis:false},{k:'budget',l:'Бюджет/день',w:'6%',ns:true,vis:true}],
  adset:[{k:'name',l:'Группа',w:'18%',ns:true,vis:true},{k:'_accName',l:'Аккаунт',w:'9%',vis:true},{k:'status',l:'Статус',w:'6%',vis:true},{k:'spend',l:'Потрачено',w:'7%',vis:true},{k:'value',l:'Results value',w:'7%',vis:true},{k:'roas',l:'ROAS',w:'6%',vis:true},{k:'results',l:'Results',w:'5%',vis:true},{k:'cpr',l:'Cost/result',w:'7%',vis:true},{k:'lead',l:'Leads',w:'5%',vis:true},{k:'cpl',l:'CPL',w:'6%',vis:true},{k:'impressions',l:'Показы',w:'6%',vis:true},{k:'cpm',l:'CPM',w:'6%',vis:true},{k:'link_ctr',l:'CTR (link)',w:'6%',vis:true},{k:'unique_lc',l:'Uniq.clicks',w:'7%',vis:true},{k:'cpc_link',l:'CPC (link)',w:'6%',vis:true},{k:'clicks',l:'Клики',w:'5%',vis:false},{k:'ctr',l:'CTR (all)',w:'6%',vis:false},{k:'cpc',l:'CPC (all)',w:'6%',vis:false},{k:'budget',l:'Бюджет/день',w:'6%',ns:true,vis:true}],
  ad:[{k:'name',l:'Объявление',w:'18%',ns:true,vis:true},{k:'_accName',l:'Аккаунт',w:'9%',vis:true},{k:'status',l:'Статус',w:'7%',vis:true},{k:'spend',l:'Потрачено',w:'7%',vis:true},{k:'value',l:'Results value',w:'7%',vis:true},{k:'roas',l:'ROAS',w:'6%',vis:true},{k:'results',l:'Results',w:'5%',vis:true},{k:'cpr',l:'Cost/result',w:'7%',vis:true},{k:'lead',l:'Leads',w:'5%',vis:true},{k:'cpl',l:'CPL',w:'6%',vis:true},{k:'impressions',l:'Показы',w:'6%',vis:true},{k:'cpm',l:'CPM',w:'6%',vis:true},{k:'link_ctr',l:'CTR (link)',w:'6%',vis:true},{k:'unique_lc',l:'Uniq.clicks',w:'7%',vis:true},{k:'cpc_link',l:'CPC (link)',w:'6%',vis:true},{k:'clicks',l:'Клики',w:'5%',vis:false},{k:'ctr',l:'CTR (all)',w:'6%',vis:false},{k:'cpc',l:'CPC (all)',w:'6%',vis:false}]
};

function resetCols(){
  colState[level]=_defaultCols[level].map(function(c){return Object.assign({},c);});
  buildColPanel();renderTable();
}
document.addEventListener('click',function(e){
  if(colPanelOpen&&!document.getElementById('colPanel').contains(e.target)&&!document.getElementById('btnCols').contains(e.target)){
    colPanelOpen=false;
    document.getElementById('colPanel').classList.remove('open');
    document.getElementById('btnCols').classList.remove('btn-active');
  }
});
function eb(i,cid,cv){
  var v=Math.round(parseInt(cv||0)/100);
  document.getElementById('bc'+i).innerHTML='<div class="be"><input class="bi" id="bi'+i+'" type="number" value="'+v+'" min="1"/><button class="sbtn" onclick="svb('+i+',\''+cid+'\')">OK</button></div>';
  document.getElementById('bi'+i).focus();
}
function svb(i,cid){
  var v=parseInt(document.getElementById('bi'+i).value);if(!v||v<1)return;
  var cell=document.getElementById('bc'+i);cell.innerHTML='<span style="color:var(--tx3)">...</span>';
  fetch('/api/update?token='+encodeURIComponent(tok)+'&id='+encodeURIComponent(cid)+'&daily_budget='+(v*100))
    .then(function(r){return r.json();}).then(function(d){
      if(d.error)cell.innerHTML='<div class="be"><span class="serr2">'+d.error.message+'</span></div>';
      else{cell.innerHTML='<div class="be"><span>'+v.toLocaleString('ru-RU')+'</span><button class="sbtn" onclick="eb('+i+',\''+cid+'\','+(v*100)+')">✏</button><span class="sok"> ✓</span></div>';setTimeout(function(){var ok=cell.querySelector('.sok');if(ok)ok.remove();},2500);}
    }).catch(function(){cell.innerHTML='<div class="be"><span class="serr2">Ошибка</span></div>';});
}
</script>
</body>
</html>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(p.query)
        if p.path == '/':
            b = HTML.encode('utf-8')
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',len(b)); self.end_headers(); self.wfile.write(b)
        elif p.path == '/api':
            token=q.get('token',[''])[0]; path=q.get('path',[''])[0]; fields=q.get('fields',['name,status'])[0]
            if not token or not path: self._json({'error':{'message':'Нет токена'}}); return
            url=f"https://graph.facebook.com/v21.0/{path}?fields={urllib.parse.quote(fields)}&limit=200&access_token={urllib.parse.quote(token)}"
            self._raw(fb_get(url))
        elif p.path == '/api/save':
            # Save snapshot to DB
            try:
                body_data = urllib.parse.parse_qs(self.rfile.read(int(self.headers.get('Content-Length',0))).decode())
            except:
                body_data = {}
            token   = q.get('token',  [''])[0]
            acc_id  = q.get('account',[''])[0]
            acc_nm  = q.get('acc_name',[''])[0]
            lvl     = q.get('level',  [''])[0]
            preset  = q.get('preset', [''])[0]
            try:
                rows = json.loads(q.get('rows',['[]'])[0])
                save_snapshot(rows, acc_id, acc_nm, lvl, preset)
                self._json({'ok': True, 'saved': len(rows)})
            except Exception as e:
                self._json({'ok': False, 'error': str(e)})

        elif p.path == '/api/history':
            # Get history stats for a creative (by object_id)
            obj_id = q.get('object_id',[''])[0]
            try:
                conn = sqlite3.connect(DB_FILE)
                c = conn.cursor()
                c.execute('''SELECT snapshot_date,spend,impressions,clicks,ctr,roas,leads
                             FROM ad_snapshots WHERE object_id=? ORDER BY snapshot_date DESC LIMIT 30''', (obj_id,))
                rows = [{'date':r[0],'spend':r[1],'impressions':r[2],'clicks':r[3],'ctr':r[4],'roas':r[5],'leads':r[6]} for r in c.fetchall()]
                conn.close()
                self._json({'data': rows})
            except Exception as e:
                self._json({'error': str(e)})

        elif p.path == '/api/update':
            token=q.get('token',[''])[0]; obj_id=q.get('id',[''])[0]
            budget=q.get('daily_budget',[''])[0]; status=q.get('status',[''])[0]
            if not token or not obj_id: self._json({'error':{'message':'Нет данных'}}); return
            url=f"https://graph.facebook.com/v21.0/{obj_id}"
            params={'access_token':token}
            if budget: params['daily_budget']=budget
            if status: params['status']=status
            data=urllib.parse.urlencode(params).encode()
            self._raw(fb_post(url,data))
        else:
            self.send_response(404); self.end_headers()
    def _raw(self,body):
        self.send_response(200); self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',len(body)); self.end_headers(); self.wfile.write(body)
    def _json(self,obj): self._raw(json.dumps(obj).encode())

if __name__ == '__main__':
    server = http.server.HTTPServer(('localhost', PORT), Handler)
    url = f'http://localhost:{PORT}'
    print(f'\n✅  Dashboard запущен: {url}')
    print(f'   Лимит запросов: {_SERVER_LIMIT}/час (Facebook max: 200/час)')
    print(f'   Задержка между запросами: 600ms')
    print(f'   Остановить: Ctrl+C\n')
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n⏹  Остановлен.'); server.server_close()
