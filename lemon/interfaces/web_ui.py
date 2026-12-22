"""Web UI for Lemon Agent configuration."""
from __future__ import annotations

import asyncio
import hmac
import os
import subprocess
import sys
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse

from ..config import Config

app = FastAPI(title="Lemon Agent")

# ── Access control ───────────────────────────────────────────────────────────
# This UI can read and REWRITE the agent configuration — model api_key, api_base
# (which would redirect every prompt + key to an attacker), the Telegram
# bot_token/api_hash and allowed_user_ids (bot takeover) — and it can restart the
# service. It must never be reachable without authentication.
#
# Two protections, defence in depth:
#   1. `lemon web` binds to 127.0.0.1 by default and refuses to bind to any other
#      interface unless LEMON_WEB_TOKEN is set (see main.py).
#   2. No wildcard CORS. The UI is same-origin, so cross-site pages must not be
#      able to read its responses or drive its endpoints from the user's browser.
# When LEMON_WEB_TOKEN is set it is required on every request (needed whenever the
# UI is exposed beyond localhost).
_WEB_TOKEN = os.getenv("LEMON_WEB_TOKEN", "")


@app.middleware("http")
async def _require_token(request: Request, call_next):
    if not _WEB_TOKEN:
        return await call_next(request)
    supplied = (
        request.cookies.get("lemon_token")
        or request.query_params.get("token", "")
        or request.headers.get("x-lemon-token", "")
        or request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    )
    if not hmac.compare_digest(supplied, _WEB_TOKEN):
        return PlainTextResponse(
            "Unauthorized. Open the UI with ?token=<LEMON_WEB_TOKEN> appended to the URL.",
            status_code=401,
        )
    response = await call_next(request)
    # First visit carries the token in the query string; remember it in a cookie
    # so the page's same-origin fetch() calls are authorised automatically.
    if request.query_params.get("token"):
        response.set_cookie("lemon_token", _WEB_TOKEN, httponly=True, samesite="lax")
    return response


def _lemon_bin() -> str:
    scripts_dir = os.path.dirname(sys.executable)
    candidate = os.path.join(scripts_dir, "lemon")
    if os.path.exists(candidate):
        return candidate
    import shutil
    return shutil.which("lemon") or "lemon"


# ── API ────────────────────────────────────────────────────────────────────

@app.get("/api/config")
async def get_config():
    cfg = Config.load()
    ak = cfg.model.api_key or ""
    bt = cfg.telegram.bot_token or ""
    ah = cfg.telegram.api_hash or ""
    return {
        "model": {
            "provider": cfg.model.provider,
            "model": cfg.model.model,
            "api_key_display": f"{'•'*max(0,len(ak)-4)}{ak[-4:]}" if ak else "",
            "api_key_set": bool(ak),
            "api_base": cfg.model.api_base or "",
            "temperature": cfg.model.temperature,
            "max_tokens": cfg.model.max_tokens,
        },
        "telegram": {
            "bot_token_display": f"{'•'*max(0,len(bt)-6)}{bt[-6:]}" if bt else "",
            "bot_token_set": bool(bt),
            "allowed_user_ids": cfg.telegram.allowed_user_ids,
            "api_id": cfg.telegram.api_id or "",
            "api_hash_display": f"{'•'*max(0,len(ah)-4)}{ah[-4:]}" if ah else "",
            "api_hash_set": bool(ah),
            "session_configured": bool(cfg.telegram.session_string),
        },
        "news": {
            "telegram_channels": cfg.news.telegram_channels,
            "rss_feeds": cfg.news.rss_feeds,
            "max_items_per_source": cfg.news.max_items_per_source,
        },
        "scheduler": {
            "timezone": cfg.scheduler.timezone,
            "digest_times": cfg.scheduler.digest_times,
        },
    }


@app.post("/api/config")
async def save_config(data: dict):
    try:
        cfg = Config.load()

        m = data.get("model", {})
        if m.get("provider"):        cfg.model.provider = m["provider"]
        if m.get("model"):           cfg.model.model = m["model"]
        if m.get("api_key") and not m["api_key"].startswith("•"):
            cfg.model.api_key = m["api_key"]
        if "api_base" in m:          cfg.model.api_base = m["api_base"] or None
        if "temperature" in m:       cfg.model.temperature = float(m["temperature"])
        if "max_tokens" in m:        cfg.model.max_tokens = int(m["max_tokens"])

        tg = data.get("telegram", {})
        if tg.get("bot_token") and not tg["bot_token"].startswith("•"):
            cfg.telegram.bot_token = tg["bot_token"]
        if "allowed_user_ids" in tg:
            cfg.telegram.allowed_user_ids = [int(x) for x in tg["allowed_user_ids"] if str(x).strip()]
        if tg.get("api_id"):
            try: cfg.telegram.api_id = int(tg["api_id"])
            except (ValueError, TypeError): pass
        if tg.get("api_hash") and not tg["api_hash"].startswith("•"):
            cfg.telegram.api_hash = tg["api_hash"]

        news = data.get("news", {})
        if "telegram_channels" in news:
            cfg.news.telegram_channels = [x.strip() for x in news["telegram_channels"] if x.strip()]
        if "rss_feeds" in news:
            cfg.news.rss_feeds = [x.strip() for x in news["rss_feeds"] if x.strip()]
        if "max_items_per_source" in news:
            cfg.news.max_items_per_source = int(news["max_items_per_source"])

        s = data.get("scheduler", {})
        if s.get("timezone"):        cfg.scheduler.timezone = s["timezone"]
        if "digest_times" in s:
            cfg.scheduler.digest_times = [x.strip() for x in s["digest_times"] if x.strip()]

        cfg.save()
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/digest")
async def trigger_digest():
    try:
        proc = await asyncio.create_subprocess_exec(
            _lemon_bin(), "digest", "--send",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
        out = (stdout + stderr).decode("utf-8", errors="replace")[-2000:]
        return {"ok": proc.returncode == 0, "output": out}
    except asyncio.TimeoutError:
        return {"ok": False, "output": "Таймаут — дайджест занял больше 5 минут"}
    except Exception as e:
        return {"ok": False, "output": str(e)}


@app.get("/api/status")
async def get_status():
    active = False
    try:
        r = subprocess.run(["systemctl", "is-active", "lemon"],
                           capture_output=True, text=True, timeout=3)
        active = r.stdout.strip() == "active"
    except Exception:
        pass

    logs = ""
    try:
        r = subprocess.run(
            ["journalctl", "-u", "lemon", "-n", "30", "--no-pager", "--output=short"],
            capture_output=True, text=True, timeout=3,
        )
        logs = r.stdout
    except Exception:
        pass

    return {"service_active": active, "logs": logs}


@app.post("/api/restart")
async def restart_service():
    try:
        r = subprocess.run(["sudo", "systemctl", "restart", "lemon"],
                           capture_output=True, text=True, timeout=10)
        return {"ok": r.returncode == 0}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ── HTML ───────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(HTML)


HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🐱 Lemon Agent</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#07070f;--surface:#0d0d1f;--card:#111126;--border:#1e1e3a;
  --accent:#ffd700;--accent-dim:#b39500;--accent-glow:rgba(255,215,0,.12);
  --text:#e4e4f0;--muted:#6868a8;--dim:#9898c0;
  --ok:#22c55e;--err:#ef4444;--warn:#f59e0b;
  --r:12px;--rs:8px;
}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{
  background:var(--bg);color:var(--text);
  font-family:'Inter',system-ui,sans-serif;min-height:100vh;
  background-image:
    radial-gradient(ellipse 60% 40% at 15% 15%,rgba(255,215,0,.04) 0%,transparent 60%),
    radial-gradient(ellipse 50% 50% at 85% 85%,rgba(90,60,255,.04) 0%,transparent 60%);
}

/* ── HEADER ── */
.hdr{text-align:center;padding:52px 24px 28px;position:relative}
.cat{
  font-family:'JetBrains Mono',monospace;font-size:22px;line-height:1.5;
  color:var(--accent);text-shadow:0 0 24px rgba(255,215,0,.5);
  display:inline-block;margin-bottom:20px;
  animation:bob 4s ease-in-out infinite;
}
@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
.hdr h1{
  font-size:38px;font-weight:700;letter-spacing:-.5px;margin-bottom:6px;
  background:linear-gradient(135deg,#ffd700 0%,#ffb300 50%,#ff8800 100%);
  -webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;
}
.hdr .sub{color:var(--muted);font-size:14px;margin-bottom:16px}
.sbadge{
  display:inline-flex;align-items:center;gap:6px;
  padding:6px 16px;border-radius:100px;font-size:12px;font-weight:500;
  border:1px solid;transition:all .3s;
}
.sbadge.on{color:var(--ok);border-color:rgba(34,197,94,.3);background:rgba(34,197,94,.07)}
.sbadge.off{color:var(--err);border-color:rgba(239,68,68,.3);background:rgba(239,68,68,.07)}
.sdot{width:7px;height:7px;border-radius:50%;background:currentColor}
.sbadge.on .sdot{animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1;box-shadow:0 0 0 0 rgba(34,197,94,.4)}50%{opacity:.8;box-shadow:0 0 0 5px rgba(34,197,94,0)}}

/* ── LAYOUT ── */
.wrap{max-width:880px;margin:0 auto;padding:0 20px 80px}

/* ── ACTION BAR ── */
.abar{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:24px}

/* ── TABS ── */
.tabs{
  display:flex;gap:3px;background:var(--surface);
  padding:4px;border-radius:var(--r);border:1px solid var(--border);
  margin-bottom:18px;overflow-x:auto;
}
.tab{
  flex:1;min-width:90px;padding:9px 14px;background:none;border:none;
  color:var(--muted);font-size:13px;font-weight:500;cursor:pointer;
  border-radius:8px;transition:all .2s;white-space:nowrap;font-family:inherit;
}
.tab:hover{color:var(--text);background:rgba(255,255,255,.04)}
.tab.on{background:var(--accent);color:#000;font-weight:600}

.panel{display:none}
.panel.on{display:block}

/* ── CARDS ── */
.card{
  background:var(--card);border:1px solid var(--border);
  border-radius:var(--r);padding:20px 22px;margin-bottom:12px;
}
.ctitle{
  font-size:11px;font-weight:600;text-transform:uppercase;
  letter-spacing:.9px;color:var(--accent);margin-bottom:16px;
}

/* ── FIELDS ── */
.field{margin-bottom:16px}
.field:last-child{margin-bottom:0}
label{display:block;font-size:12px;font-weight:500;color:var(--dim);margin-bottom:6px}
.hint{font-size:11px;color:var(--muted);margin-top:5px}
.hint a{color:var(--accent);text-decoration:none}
.hint a:hover{text-decoration:underline}

input[type=text],input[type=password],input[type=number],
input[type=email],input[type=time],select,textarea{
  width:100%;background:var(--surface);border:1px solid var(--border);
  border-radius:var(--rs);color:var(--text);font-size:14px;
  font-family:inherit;padding:10px 14px;outline:none;transition:border-color .2s,box-shadow .2s;
}
input:focus,select:focus,textarea:focus{
  border-color:var(--accent-dim);box-shadow:0 0 0 3px var(--accent-glow);
}
select{
  cursor:pointer;appearance:none;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='10' viewBox='0 0 10 10'%3E%3Cpath fill='%236868a8' d='M5 7L1 2h8z'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right 12px center;padding-right:32px;
}

/* range */
.rng-wrap{display:flex;align-items:center;gap:12px}
input[type=range]{
  -webkit-appearance:none;flex:1;height:4px;
  background:var(--border);border-radius:2px;outline:none;border:none;padding:0;
}
input[type=range]::-webkit-slider-thumb{
  -webkit-appearance:none;width:16px;height:16px;border-radius:50%;
  background:var(--accent);cursor:pointer;box-shadow:0 0 8px rgba(255,215,0,.4);
}
.rval{
  font-size:13px;font-weight:600;color:var(--accent);
  min-width:28px;text-align:right;font-family:'JetBrains Mono',monospace;
}

/* tags */
.tags{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:10px;min-height:32px}
.tag{
  display:inline-flex;align-items:center;gap:5px;
  background:rgba(255,215,0,.07);border:1px solid rgba(255,215,0,.18);
  color:var(--accent);padding:5px 10px 5px 12px;border-radius:100px;
  font-size:12px;font-weight:500;font-family:'JetBrains Mono',monospace;
  max-width:320px;
}
.tag span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tagx{
  background:none;border:none;color:rgba(255,215,0,.5);
  cursor:pointer;font-size:15px;line-height:1;padding:0;flex-shrink:0;
  transition:color .2s;
}
.tagx:hover{color:var(--err)}
.addrow{display:flex;gap:8px}
.addrow input{flex:1}

/* grid */
.g2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:600px){.g2{grid-template-columns:1fr}.hdr h1{font-size:28px}.cat{font-size:17px}}

/* pass toggle */
.iw{position:relative}
.iw input{padding-right:44px}
.eye{
  position:absolute;right:12px;top:50%;transform:translateY(-50%);
  background:none;border:none;color:var(--muted);cursor:pointer;
  font-size:16px;padding:0;line-height:1;transition:color .2s;
}
.eye:hover{color:var(--text)}

/* ── BUTTONS ── */
.btn{
  display:inline-flex;align-items:center;gap:7px;
  padding:10px 20px;border-radius:var(--rs);font-size:14px;font-weight:600;
  cursor:pointer;border:none;transition:all .2s;font-family:inherit;
  white-space:nowrap;
}
.bp{background:var(--accent);color:#000}
.bp:hover:not(:disabled){background:#ffe033;box-shadow:0 4px 22px rgba(255,215,0,.3);transform:translateY(-1px)}
.bs{background:var(--surface);color:var(--text);border:1px solid var(--border)}
.bs:hover:not(:disabled){background:var(--card);border-color:var(--accent-dim)}
.bg{background:none;color:var(--muted);border:1px solid var(--border)}
.bg:hover:not(:disabled){color:var(--text);border-color:var(--dim)}
.bsm{padding:7px 13px;font-size:12px}
.btn:disabled{opacity:.45;cursor:not-allowed}
.sp{
  width:13px;height:13px;border:2px solid rgba(0,0,0,.25);
  border-top-color:#000;border-radius:50%;
  animation:spin .6s linear infinite;display:none;
}
.bs .sp,.bg .sp{border-color:rgba(255,255,255,.2);border-top-color:var(--dim)}
.btn.ld .sp{display:block}
.btn.ld .bt{opacity:.7}
@keyframes spin{to{transform:rotate(360deg)}}

/* ── TOASTS ── */
#toasts{position:fixed;bottom:22px;right:22px;z-index:999;display:flex;flex-direction:column;gap:8px}
.toast{
  display:flex;align-items:center;gap:10px;padding:13px 18px;
  border-radius:var(--r);font-size:14px;font-weight:500;
  min-width:260px;max-width:400px;
  animation:tin .3s ease;box-shadow:0 4px 24px rgba(0,0,0,.5);
  transition:opacity .4s;
}
@keyframes tin{from{transform:translateX(110%);opacity:0}to{transform:translateX(0);opacity:1}}
.tok{background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.28);color:#4ade80}
.ter{background:rgba(239,68,68,.12);border:1px solid rgba(239,68,68,.28);color:#f87171}
.tin{background:rgba(255,215,0,.09);border:1px solid rgba(255,215,0,.2);color:var(--accent)}

/* ── LOGS ── */
.logbox{
  background:var(--surface);border:1px solid var(--border);
  border-radius:var(--rs);padding:14px;
  font-family:'JetBrains Mono',monospace;font-size:11px;line-height:1.6;
  color:var(--muted);max-height:320px;overflow-y:auto;white-space:pre-wrap;word-break:break-all;
}

/* ── STATUS INFO ── */
.sinfo{display:flex;align-items:center;gap:8px;padding:12px 16px;
  background:var(--surface);border:1px solid var(--border);border-radius:var(--rs);margin-bottom:12px}
.sinfo .dot{width:8px;height:8px;border-radius:50%;background:var(--muted);flex-shrink:0}
.sinfo.on .dot{background:var(--ok);box-shadow:0 0 6px rgba(34,197,94,.5)}
.sinfo.off .dot{background:var(--err)}
.sinfo .stxt{font-size:13px;color:var(--dim)}
.sinfo .stxt strong{color:var(--text)}
</style>
</head>
<body>
<div id="toasts"></div>

<!-- HEADER -->
<div class="hdr">
  <pre class="cat">  /\_/\\
 ( o.o )
  &gt; ^ &lt;</pre>
  <h1>Lemon Agent</h1>
  <p class="sub">Персональный ИИ-агент с памятью и скиллами</p>
  <span class="sbadge off" id="sbadge">
    <span class="sdot"></span>
    <span id="stxt">Проверка...</span>
  </span>
</div>

<div class="wrap">

<!-- ACTION BAR -->
<div class="abar">
  <button class="btn bp" onclick="saveConfig()" id="bSave"><div class="sp"></div><span class="bt">💾 Сохранить</span></button>
  <button class="btn bs" onclick="sendDigest()" id="bDigest"><div class="sp"></div><span class="bt">📰 Отправить дайджест</span></button>
  <button class="btn bg bsm" onclick="restartSvc()" id="bRestart"><div class="sp"></div><span class="bt">↺ Перезапустить</span></button>
  <button class="btn bg bsm" onclick="refreshStatus()"><span class="bt">🔄</span></button>
</div>

<!-- TABS -->
<div class="tabs">
  <button class="tab on"  onclick="tab('model',this)"><span>🤖</span> Модель</button>
  <button class="tab"     onclick="tab('tg',this)"><span>✈️</span> Telegram</button>
  <button class="tab"     onclick="tab('news',this)"><span>📰</span> Новости</button>
  <button class="tab"     onclick="tab('sched',this)"><span>⏰</span> Расписание</button>
  <button class="tab"     onclick="tab('logs',this)"><span>📋</span> Логи</button>
</div>

<!-- MODEL -->
<div class="panel on" id="p-model">
  <div class="card">
    <div class="ctitle">Провайдер и модель</div>
    <div class="g2">
      <div class="field">
        <label>Провайдер</label>
        <select id="mProv" onchange="onProv()">
          <option value="anthropic">Anthropic (Claude)</option>
          <option value="openai">OpenAI (GPT)</option>
          <option value="deepseek">DeepSeek</option>
          <option value="gemini">Google Gemini</option>
          <option value="ollama">Ollama (локально)</option>
          <option value="openrouter">OpenRouter</option>
          <option value="mistral">Mistral AI</option>
        </select>
      </div>
      <div class="field">
        <label>Название модели</label>
        <input type="text" id="mName" placeholder="claude-sonnet-4-6">
      </div>
    </div>
    <div class="field" id="fApiKey">
      <label>API Ключ</label>
      <div class="iw">
        <input type="password" id="mKey" placeholder="Вставьте новый ключ или оставьте пустым">
        <button class="eye" onclick="ep('mKey')">👁</button>
      </div>
      <p class="hint" id="hKey"></p>
    </div>
    <div class="field" id="fBase" style="display:none">
      <label>API Base URL</label>
      <input type="text" id="mBase" placeholder="http://localhost:11434/v1">
      <p class="hint">Ollama: http://localhost:11434/v1 · LM Studio: http://localhost:1234/v1</p>
    </div>
  </div>
  <div class="card">
    <div class="ctitle">Параметры генерации</div>
    <div class="field">
      <label>Temperature — <span style="color:var(--muted);font-weight:400">0 = точный, 1 = творческий</span></label>
      <div class="rng-wrap">
        <input type="range" id="mTemp" min="0" max="1" step="0.05" oninput="document.getElementById('vTemp').textContent=this.value">
        <span class="rval" id="vTemp">0.7</span>
      </div>
    </div>
    <div class="field">
      <label>Максимум токенов</label>
      <input type="number" id="mTok" placeholder="4096" min="512" max="32768" step="256">
    </div>
  </div>
</div>

<!-- TELEGRAM -->
<div class="panel" id="p-tg">
  <div class="card">
    <div class="ctitle">Telegram Bot</div>
    <div class="field">
      <label>Токен бота <span style="color:var(--muted);font-weight:400">(от @BotFather)</span></label>
      <div class="iw">
        <input type="password" id="tBot" placeholder="Вставьте новый токен или оставьте пустым">
        <button class="eye" onclick="ep('tBot')">👁</button>
      </div>
      <p class="hint" id="hBot"></p>
    </div>
    <div class="field">
      <label>Разрешённые пользователи <span style="color:var(--muted);font-weight:400">(числовые Telegram ID)</span></label>
      <div class="tags" id="lUsers"></div>
      <div class="addrow">
        <input type="number" id="nUser" placeholder="123456789">
        <button class="btn bs bsm" onclick="addUser()">+ Добавить</button>
      </div>
      <p class="hint">Узнать свой ID: напишите <a href="https://t.me/userinfobot" target="_blank">@userinfobot</a></p>
    </div>
  </div>
  <div class="card">
    <div class="ctitle">MTProto API <span style="color:var(--muted);font-size:11px;text-transform:none;letter-spacing:0;font-weight:400">(для чтения Telegram-каналов)</span></div>
    <div class="g2">
      <div class="field">
        <label>API ID</label>
        <input type="number" id="tId" placeholder="1234567">
      </div>
      <div class="field">
        <label>API Hash</label>
        <div class="iw">
          <input type="password" id="tHash" placeholder="Вставьте новый или оставьте пустым">
          <button class="eye" onclick="ep('tHash')">👁</button>
        </div>
      </div>
    </div>
    <p class="hint" id="hSession" style="margin-bottom:6px"></p>
    <p class="hint">Получить на <a href="https://my.telegram.org" target="_blank">my.telegram.org</a> → API development tools · Авторизация: <code style="color:var(--accent)">lemon setup mtproto</code></p>
  </div>
</div>

<!-- NEWS -->
<div class="panel" id="p-news">
  <div class="card">
    <div class="ctitle">Telegram каналы</div>
    <div class="tags" id="lChan"></div>
    <div class="addrow">
      <input type="text" id="nChan" placeholder="@channel или https://t.me/...">
      <button class="btn bs bsm" onclick="addChan()">+ Добавить</button>
    </div>
    <p class="hint">Требует настроенного MTProto API</p>
  </div>
  <div class="card">
    <div class="ctitle">RSS / Atom ленты</div>
    <div class="tags" id="lRss"></div>
    <div class="addrow">
      <input type="text" id="nRss" placeholder="https://lenta.ru/rss/news">
      <button class="btn bs bsm" onclick="addRss()">+ Добавить</button>
    </div>
    <p class="hint">Работают без MTProto</p>
  </div>
  <div class="card">
    <div class="ctitle">Параметры сбора</div>
    <div class="field">
      <label>Максимум материалов с источника</label>
      <input type="number" id="mxItems" placeholder="5" min="1" max="20">
      <p class="hint">Рекомендуется 3–7. Больше = длиннее дайджест = дороже перевод</p>
    </div>
  </div>
</div>

<!-- SCHEDULE -->
<div class="panel" id="p-sched">
  <div class="card">
    <div class="ctitle">Расписание дайджестов</div>
    <div class="field">
      <label>Часовой пояс</label>
      <select id="tz">
        <option value="Europe/Moscow">Europe/Moscow (Москва, МСК)</option>
        <option value="Asia/Nicosia">Asia/Nicosia (Кипр, EET)</option>
        <option value="Europe/Kyiv">Europe/Kyiv (Киев)</option>
        <option value="Europe/Minsk">Europe/Minsk (Минск)</option>
        <option value="Asia/Yekaterinburg">Asia/Yekaterinburg (Екатеринбург)</option>
        <option value="Asia/Novosibirsk">Asia/Novosibirsk (Новосибирск)</option>
        <option value="Asia/Krasnoyarsk">Asia/Krasnoyarsk (Красноярск)</option>
        <option value="Asia/Almaty">Asia/Almaty (Алматы)</option>
        <option value="UTC">UTC</option>
      </select>
    </div>
    <div class="field">
      <label>Время рассылок</label>
      <div class="tags" id="lTimes"></div>
      <div class="addrow">
        <input type="time" id="nTime" style="max-width:140px">
        <button class="btn bs bsm" onclick="addTime()">+ Добавить</button>
      </div>
      <p class="hint">Рассылка отправляется только если есть новые материалы с полуночи</p>
    </div>
  </div>
</div>

<!-- LOGS -->
<div class="panel" id="p-logs">
  <div class="card">
    <div class="ctitle" style="display:flex;justify-content:space-between;align-items:center">
      <span>Логи сервиса (systemd)</span>
      <button class="btn bg bsm" onclick="loadLogs()">🔄 Обновить</button>
    </div>
    <div class="logbox" id="logbox">Загрузка...</div>
  </div>
</div>

</div><!-- /wrap -->

<script>
"use strict";
let cfg = {};

// ── INIT ──────────────────────────────────────────────────────────────────

async function init(){
  await Promise.all([loadConfig(), refreshStatus()]);
}

// ── CONFIG ────────────────────────────────────────────────────────────────

async function loadConfig(){
  try{
    const r = await fetch('/api/config');
    cfg = await r.json();
    fillForm(cfg);
  }catch(e){ toast('Ошибка загрузки конфига','err'); }
}

function fillForm(c){
  sv('mProv', c.model.provider);
  sv('mName', c.model.model);
  sv('mKey',  '');
  sv('mBase', c.model.api_base||'');
  sv('mTemp', c.model.temperature);
  ge('vTemp').textContent = c.model.temperature;
  sv('mTok',  c.model.max_tokens);
  ge('hKey').textContent = c.model.api_key_set
    ? '✓ Ключ установлен: '+c.model.api_key_display
    : '⚠ Ключ не установлен';
  onProv();

  sv('tBot',  '');
  ge('hBot').textContent = c.telegram.bot_token_set
    ? '✓ Токен установлен: '+c.telegram.bot_token_display
    : '⚠ Токен не установлен';
  renderTags('lUsers', c.telegram.allowed_user_ids||[], rmUser);
  sv('tId',   c.telegram.api_id||'');
  sv('tHash', '');
  const sh = ge('hSession');
  sh.textContent = c.telegram.session_configured ? '✓ MTProto сессия активна' : '○ MTProto не авторизован';
  sh.style.color  = c.telegram.session_configured ? 'var(--ok)' : 'var(--warn)';

  renderTags('lChan',  c.news.telegram_channels||[], rmChan);
  renderTags('lRss',   c.news.rss_feeds||[],          rmRss);
  sv('mxItems', c.news.max_items_per_source);

  sv('tz', c.scheduler.timezone);
  renderTags('lTimes', c.scheduler.digest_times||[], rmTime);
}

function onProv(){
  const p = gv('mProv');
  const local = ['ollama','lmstudio'].includes(p);
  ge('fBase').style.display = local ? 'block' : 'none';
  const ph = {anthropic:'claude-sonnet-4-6',openai:'gpt-4o',deepseek:'deepseek-chat',
               gemini:'gemini-2.0-flash',ollama:'qwen2.5:7b',openrouter:'openrouter/auto',mistral:'mistral-large-latest'};
  ge('mName').placeholder = ph[p]||'model-name';
}

async function saveConfig(){
  const b = ge('bSave'); ld(b,true);
  try{
    const data = {
      model:{
        provider:gv('mProv'),model:gv('mName'),api_key:gv('mKey'),
        api_base:gv('mBase'),temperature:parseFloat(gv('mTemp')),max_tokens:parseInt(gv('mTok')),
      },
      telegram:{
        bot_token:gv('tBot'),
        allowed_user_ids:tags('lUsers').map(Number),
        api_id:gv('tId'),api_hash:gv('tHash'),
      },
      news:{
        telegram_channels:tags('lChan'),rss_feeds:tags('lRss'),
        max_items_per_source:parseInt(gv('mxItems')),
      },
      scheduler:{timezone:gv('tz'),digest_times:tags('lTimes')},
    };
    const r = await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const res = await r.json();
    if(res.ok){ toast('✓ Настройки сохранены','ok'); await loadConfig(); }
    else toast('Ошибка: '+(res.error||'?'),'err');
  }catch(e){ toast('Ошибка: '+e.message,'err'); }
  finally{ ld(b,false); }
}

// ── DIGEST ────────────────────────────────────────────────────────────────

async function sendDigest(){
  const b = ge('bDigest'); ld(b,true);
  toast('⏳ Собираю дайджест...','in');
  try{
    const r = await fetch('/api/digest',{method:'POST'});
    const res = await r.json();
    toast(res.ok ? '✓ Дайджест отправлен' : '✗ '+res.output.slice(0,120), res.ok?'ok':'err');
  }catch(e){ toast('Ошибка: '+e.message,'err'); }
  finally{ ld(b,false); }
}

// ── SERVICE ───────────────────────────────────────────────────────────────

async function refreshStatus(){
  try{
    const r = await fetch('/api/status');
    const d = await r.json();
    const b = ge('sbadge'), t = ge('stxt');
    b.className = 'sbadge '+(d.service_active?'on':'off');
    t.textContent = d.service_active ? 'Сервис работает' : 'Сервис остановлен';
  }catch(e){}
}

async function restartSvc(){
  const b = ge('bRestart'); ld(b,true);
  try{
    const r = await fetch('/api/restart',{method:'POST'});
    const d = await r.json();
    toast(d.ok?'✓ Сервис перезапущен':'✗ Ошибка перезапуска', d.ok?'ok':'err');
    if(d.ok) setTimeout(refreshStatus,2500);
  }catch(e){ toast('Ошибка: '+e.message,'err'); }
  finally{ ld(b,false); }
}

async function loadLogs(){
  try{
    const r = await fetch('/api/status');
    const d = await r.json();
    const box = ge('logbox');
    box.textContent = d.logs||'Логи недоступны';
    box.scrollTop = box.scrollHeight;
  }catch(e){ ge('logbox').textContent='Ошибка загрузки логов'; }
}

// ── TABS ──────────────────────────────────────────────────────────────────

function tab(name, btn){
  document.querySelectorAll('.panel').forEach(p=>p.classList.remove('on'));
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('on'));
  ge('p-'+name).classList.add('on');
  btn.classList.add('on');
  if(name==='logs') loadLogs();
}

// ── TAGS ──────────────────────────────────────────────────────────────────

function renderTags(id, vals, rmFn){
  const c = ge(id); c.innerHTML='';
  vals.forEach(v=>{
    const t = document.createElement('span');
    t.className='tag'; t.dataset.v=v;
    t.innerHTML=`<span>${esc(String(v))}</span><button class="tagx" onclick="${rmFn.name}(this)">×</button>`;
    c.appendChild(t);
  });
}

function tags(id){ return Array.from(document.querySelectorAll('#'+id+' .tag')).map(t=>t.dataset.v); }

function addTag(id, val, rmFn){
  if(!val.trim()) return;
  const c = ge(id);
  if(tags(id).includes(val.trim())) return;
  const t = document.createElement('span');
  t.className='tag'; t.dataset.v=val.trim();
  t.innerHTML=`<span>${esc(val.trim())}</span><button class="tagx" onclick="${rmFn.name}(this)">×</button>`;
  c.appendChild(t);
}

function rmTag(btn){ btn.closest('.tag').remove(); }

function addUser(){ addTag('lUsers', gv('nUser'), rmUser); sv('nUser',''); }
function rmUser(b){ rmTag(b); }
function addChan(){ addTag('lChan', gv('nChan'), rmChan); sv('nChan',''); }
function rmChan(b){ rmTag(b); }
function addRss(){  addTag('lRss',  gv('nRss'),  rmRss);  sv('nRss',''); }
function rmRss(b){  rmTag(b); }
function addTime(){ addTag('lTimes',gv('nTime'), rmTime); sv('nTime',''); }
function rmTime(b){ rmTag(b); }

// ── HELPERS ───────────────────────────────────────────────────────────────

function ge(id){ return document.getElementById(id); }
function gv(id){ const e=ge(id); return e?e.value:''; }
function sv(id,v){ const e=ge(id); if(e) e.value=v??''; }
function ep(id){ const e=ge(id); e.type=e.type==='password'?'text':'password'; }
function ld(b,on){ b.disabled=on; b.classList.toggle('ld',on); }
function esc(s){ return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

function toast(msg, type='in'){
  const c = ge('toasts');
  const t = document.createElement('div');
  t.className = 'toast '+(type==='ok'?'tok':type==='err'?'ter':'tin');
  t.textContent = msg;
  c.appendChild(t);
  setTimeout(()=>{ t.style.opacity='0'; }, 3200);
  setTimeout(()=>t.remove(), 3600);
}

// Enter keys
document.addEventListener('DOMContentLoaded',()=>{
  ['nUser','nChan','nRss'].forEach(id=>{
    const fn = {nUser:addUser,nChan:addChan,nRss:addRss}[id];
    ge(id)?.addEventListener('keydown',e=>e.key==='Enter'&&fn());
  });
});

// ── START ─────────────────────────────────────────────────────────────────
init();
setInterval(refreshStatus, 30000);
</script>
</body>
</html>"""
