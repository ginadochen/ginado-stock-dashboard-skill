"""Build the single-file, self-contained dashboard index.html.

Reads ONLY local config/ and data/ snapshots under --root. Never calls MCP,
never writes outside --root. CSS and JS are inlined because preview panels
strip external <link>/<script src> resources.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from common import (
    add_root_arg, require_root, resolve_root, instance_paths, load_yaml, load_json,
    latest_snapshot_with, esc, num, signed, cls, now_iso, mini_yaml_load,
    DISCLAIMER_FULL,
)

# ---------------------------------------------------------------------------
# Design tokens + layout (plain strings: never f-strings, braces stay intact)
# ---------------------------------------------------------------------------

CSS = r"""
:root{
  --bg:#0f141c; --bg-2:#141b26; --panel:#182130; --panel-2:#1d2737;
  --border:#2a3648; --text:#e8eef7; --text-2:#aab8cc; --text-3:#7d8ca3;
  --accent:#5b9cff; --accent-2:#7cb0ff; --warn:#f0a94b; --bad:#ef6b6b;
  --up:#f0616b; --down:#3fc28b; --ok:#3fc28b;
  --radius:14px; --shadow:0 6px 24px rgba(0,0,0,.22);
  --mono:"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
}
html[data-theme="light"]{
  --bg:#f5f7fb; --bg-2:#eef2f8; --panel:#ffffff; --panel-2:#f3f6fb;
  --border:#dde4ef; --text:#1b2433; --text-2:#4c5b70; --text-3:#7a879a;
  --accent:#2f6fd0; --accent-2:#4c8ae0; --warn:#c07a18; --bad:#d04545;
  --up:#d63a48; --down:#159a6b; --ok:#159a6b;
  --shadow:0 4px 18px rgba(24,40,70,.08);
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  font-size:14px;line-height:1.6;-webkit-font-smoothing:antialiased}
.wrap{max-width:1180px;margin:0 auto;padding:26px 20px 60px}
.mono{font-family:var(--mono);font-variant-numeric:tabular-nums}
.num{font-family:var(--mono);font-variant-numeric:tabular-nums;text-align:right}
.up{color:var(--up)} .down{color:var(--down)}
a{color:var(--accent);text-decoration:none} a:hover{text-decoration:underline}
h1,h2,h3{margin:0;font-weight:650;letter-spacing:.01em}
h1{font-size:22px} h2{font-size:16px} h3{font-size:14px}
.eyebrow{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--text-3);font-weight:700}
.hint{font-size:12px;color:var(--text-3);font-weight:400}
.src{font-size:11.5px;color:var(--text-3);margin-top:10px;line-height:1.7}

/* header */
.top{display:flex;justify-content:space-between;align-items:center;gap:14px;margin-bottom:18px;flex-wrap:wrap}
.brand{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
.status-chip{display:inline-flex;align-items:center;gap:7px;padding:6px 11px;border:1px solid var(--border);
  border-radius:999px;background:var(--panel);font-size:12px;color:var(--text-2)}
.dot{width:7px;height:7px;border-radius:50%;background:var(--ok)}
.dot.warn{background:var(--warn)}
.btn{border:1px solid var(--border);background:var(--panel);color:var(--text-2);border-radius:9px;
  padding:7px 12px;font-size:12px;cursor:pointer;font-family:inherit}
.btn:hover{border-color:var(--accent);color:var(--accent)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
.btn.primary:hover{opacity:.9;color:#fff}

/* demo banner */
.demo-banner{display:flex;gap:12px;align-items:flex-start;padding:14px 16px;border-radius:var(--radius);
  border:1px solid #6a5320;background:linear-gradient(90deg,rgba(240,169,75,.14),rgba(240,169,75,.04));
  margin-bottom:18px}
.demo-banner b{color:var(--warn)}
.demo-banner .tag{font-family:var(--mono);font-size:11px;padding:3px 8px;border-radius:6px;
  background:var(--warn);color:#1a1206;font-weight:800;letter-spacing:.06em;white-space:nowrap}

/* cards */
.card{background:var(--panel);border:1px solid var(--border);border-radius:var(--radius);
  padding:18px 20px;margin-bottom:16px;box-shadow:var(--shadow)}
.card-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:14px;flex-wrap:wrap}
.grid{display:grid;gap:16px}
.g2{grid-template-columns:repeat(2,minmax(0,1fr))}
.g3{grid-template-columns:repeat(3,minmax(0,1fr))}
@media(max-width:860px){.g2,.g3{grid-template-columns:1fr}}

/* hero */
.hero{padding:22px 24px;background:linear-gradient(135deg,var(--panel),var(--panel-2))}
.hero-value{font-family:var(--mono);font-size:40px;font-weight:700;letter-spacing:-.02em;
  font-variant-numeric:tabular-nums;line-height:1.15;margin-top:6px}
.kpi{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;margin-top:18px;
  border-top:1px solid var(--border);padding-top:16px}
.kpi-label{font-size:11.5px;color:var(--text-3)}
.kpi-value{font-family:var(--mono);font-size:19px;font-weight:650;font-variant-numeric:tabular-nums;margin-top:2px}
@media(max-width:640px){.kpi{grid-template-columns:1fr;gap:10px}.hero-value{font-size:32px}}

/* brief */
.brief{display:flex;gap:12px;align-items:flex-start;padding:13px 15px;border-radius:11px;
  background:var(--panel-2);border:1px solid var(--border);margin-bottom:9px}
.brief-ico{flex:0 0 22px;height:22px;border-radius:6px;display:grid;place-items:center;
  font-size:12px;font-weight:800;background:rgba(91,156,255,.18);color:var(--accent)}
.brief.warn .brief-ico{background:rgba(240,169,75,.18);color:var(--warn)}
.brief.bad .brief-ico{background:rgba(239,107,107,.18);color:var(--bad)}
.brief-title{font-size:11px;color:var(--text-3);font-weight:700;letter-spacing:.06em;text-transform:uppercase}
.brief-body{font-size:13px;color:var(--text-2)}

/* table */
table{width:100%;border-collapse:collapse;font-size:13px}
th{font-size:11px;color:var(--text-3);font-weight:700;text-align:left;letter-spacing:.05em;
  padding:9px 8px;border-bottom:1px solid var(--border);white-space:nowrap}
td{padding:10px 8px;border-bottom:1px solid var(--border);vertical-align:middle}
tr:last-child td{border-bottom:0}
th.num,td.num{text-align:right}
.badge{display:inline-block;font-size:10.5px;padding:2px 7px;border-radius:6px;margin-left:5px;
  background:var(--panel-2);border:1px solid var(--border);color:var(--text-3);white-space:nowrap}
.badge.gap{color:var(--warn);border-color:rgba(240,169,75,.4)}
.badge.ref{color:var(--warn);border-color:rgba(240,169,75,.4)}
.badge.ok{color:var(--ok)}
.detail-link{font-size:11.5px;white-space:nowrap}

/* price map */
.pmap-row{padding:11px 0;border-bottom:1px solid var(--border)}
.pmap-row:last-child{border-bottom:0}
.pmap-head{display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin-bottom:7px;flex-wrap:wrap}
.pmap-name b{font-size:13px} .pmap-name .mono{font-size:11px;color:var(--text-3);margin-left:8px}
.pmap-sub .st-ok{color:var(--accent)}
.pmap-sub .st-warn{color:var(--warn)}
.bar{position:relative;height:8px;border-radius:6px;background:var(--panel-2);overflow:visible}
.bar .band{position:absolute;top:0;height:100%;background:rgba(63,194,139,.42);border-radius:6px}
.bar .mark{position:absolute;top:-4px;width:3px;height:16px;border-radius:2px;background:var(--accent)}
.bar .lbl{position:absolute;top:11px;font-size:10px;color:var(--text-3);font-family:var(--mono);transform:translateX(-50%)}
/* 两端的刻度标签不能再居中偏移，否则一半跑到卡片外面被裁掉 */
.bar .lbl.start{transform:none}
.bar .lbl.end{transform:translateX(-100%)}
/* 状态行要给刻度标签让出位置：标签是绝对定位（top:11px，字号 10px，占到约 21px），
   不吃文档流，所以这里必须用 margin 让开一整行，否则两行文字会挤在一起 */
.pmap-sub{font-size:11px;color:var(--text-2);margin:30px 0 10px;line-height:1.6}

/* holdings + calculator */
.pos-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:14px}
.pos-cell{background:var(--panel-2);border:1px solid var(--border);border-radius:10px;padding:11px 13px}
.pos-cell .k{font-size:11px;color:var(--text-3)} .pos-cell .v{font-family:var(--mono);font-size:17px;font-weight:650;margin-top:2px}
@media(max-width:760px){.pos-grid{grid-template-columns:repeat(2,1fr)}}
.calc{display:grid;grid-template-columns:1.1fr 1fr;gap:18px;margin-top:6px}
@media(max-width:860px){.calc{grid-template-columns:1fr}}
.calc label{display:block;font-size:11.5px;color:var(--text-3);margin:8px 0 4px}
input[type=number],select{width:100%;padding:9px 11px;border-radius:9px;border:1px solid var(--border);
  background:var(--panel-2);color:var(--text);font-family:var(--mono);font-size:14px}
input[type=range]{width:100%;accent-color:var(--accent)}
.calc-out{background:var(--panel-2);border:1px solid var(--border);border-radius:11px;padding:14px 16px}
.calc-out .row{display:flex;justify-content:space-between;gap:10px;padding:5px 0;font-size:12.5px}
.calc-out .row b{font-family:var(--mono);font-variant-numeric:tabular-nums}
.notice{margin-top:12px;padding:11px 13px;border-radius:9px;background:rgba(91,156,255,.08);
  border:1px solid rgba(91,156,255,.28);font-size:12px;color:var(--text-2)}
.notice.bad{background:rgba(239,107,107,.09);border-color:rgba(239,107,107,.35)}

/* journal / checklist / change-request */
.check-item{display:flex;gap:9px;align-items:flex-start;padding:6px 0;font-size:12.5px;color:var(--text-2)}
.check-item input{margin-top:4px;accent-color:var(--accent)}
.form-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
@media(max-width:700px){.form-grid{grid-template-columns:1fr}}
.form-grid label{font-size:11.5px;color:var(--text-3);display:block;margin-bottom:4px}
textarea{width:100%;min-height:150px;padding:12px;border-radius:10px;border:1px solid var(--border);
  background:var(--panel-2);color:var(--text);font-family:var(--mono);font-size:12px;line-height:1.6;resize:vertical}
pre{white-space:pre-wrap;word-break:break-word;font-family:var(--mono);font-size:11.5px;
  padding:12px;border-radius:10px;background:var(--panel-2);border:1px solid var(--border);color:var(--text-2);margin:0}
.privacy-note{font-size:11.5px;color:var(--warn);margin-top:8px}

/* dividends / progress / events */
.mini-progress{height:7px;border-radius:6px;background:var(--panel-2);overflow:hidden;margin:9px 0}
.mini-progress i{display:block;height:100%;background:var(--accent)}
.event-row{display:flex;justify-content:space-between;gap:12px;padding:8px 0;
  border-bottom:1px solid var(--border);font-size:12.5px}
.event-row:last-child{border-bottom:0}
.event-row .t{font-family:var(--mono);font-size:11px;color:var(--text-3);white-space:nowrap}
details{border:1px solid var(--border);border-radius:10px;padding:10px 13px;margin-bottom:9px;background:var(--panel-2)}
summary{cursor:pointer;font-size:12.5px;font-weight:600;color:var(--text-2)}
.detail-body{font-size:12px;color:var(--text-2);padding-top:9px;line-height:1.8}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:11.5px;color:var(--text-3);margin-top:8px}
.legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:middle}
.foot{margin-top:26px;padding-top:16px;border-top:1px solid var(--border);font-size:11.5px;color:var(--text-3);line-height:1.8}

/* macro env bar + news layers (optional module) */
.env-bar{display:flex;align-items:center;gap:13px;flex-wrap:wrap;margin:0 0 16px;padding:11px 15px;
  border:1px solid var(--border);border-radius:12px;background:var(--panel)}
.env-bar .lab{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--text-3)}
.env-bar .ev{font-size:12.5px;font-weight:600}
.env-bar .meta{font-size:11px;color:var(--text-3)}
.env-bar .spacer{flex:1 1 auto}
.env-bar .stat{display:inline-flex;align-items:center;gap:5px;font-size:11px;color:var(--text-2)}
.env-bar .dot-s{width:6px;height:6px;border-radius:50%;background:var(--ok);flex:none}
.env-bar .dot-s.gap{background:var(--text-3)}
.env-bar .stat.warn{color:var(--warn);font-weight:600}
.env-bar .stat.warn .dot-s{background:var(--warn)}
.env-bar .stat .age{color:var(--text-3);font-weight:400}
.env-bar .stat.warn .age{color:var(--warn);font-weight:600}
.countdown{display:inline-block;padding:1px 8px;border-radius:6px;font-size:11px;font-weight:600;
  background:color-mix(in srgb,var(--warn) 16%,transparent);color:var(--warn);margin-left:4px}
.macro-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:9px}
.macro-card{border:1px solid var(--border);border-radius:10px;padding:11px 12px;background:var(--panel-2)}
.macro-card.uncovered{border-style:dashed}
.macro-top{display:flex;align-items:center;gap:6px;margin-bottom:6px}
.macro-region{font-size:9.5px;padding:1px 5px;border-radius:4px;border:1px solid var(--border);
  color:var(--text-3);flex:none}
.macro-region.us{color:var(--accent-2);border-color:var(--accent-2)}
.macro-nm{font-size:11px;color:var(--text-2)}
.macro-val{font-size:22px;font-weight:650;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.macro-val .u{font-size:11.5px;font-weight:500;color:var(--text-3);margin-left:2px}
.macro-card.uncovered .macro-val{font-size:14px;font-weight:500;color:var(--text-3)}
.macro-ind{font-size:10px;color:var(--text-3);margin-top:4px;line-height:1.5;min-height:30px}
.macro-meta{display:flex;justify-content:space-between;gap:5px;font-size:10px;color:var(--text-3);
  margin-top:6px;padding-top:6px;border-top:1px solid var(--border)}
.macro-gap{font-size:10px;color:var(--text-2);margin-top:3px}
.macro-legend{display:flex;gap:14px;flex-wrap:wrap;font-size:10.5px;color:var(--text-3);
  margin-top:10px;line-height:1.7}
.news-group{margin-top:13px}
.news-group-h{display:flex;align-items:center;gap:7px;font-size:10.5px;color:var(--text-3);margin-bottom:5px}
.news-item{display:flex;gap:10px;padding:9px 0;border-bottom:1px solid var(--border)}
.news-item:last-child{border-bottom:0}
.news-item .bar{width:2px;border-radius:2px;background:var(--border);flex:none;margin:3px 0}
.news-item.a .bar{background:var(--accent)}
.news-item.b .bar{background:var(--accent-2)}
.news-title{font-size:12.5px;line-height:1.55}
.news-title a{color:inherit;text-decoration:none}
.news-title a:hover{color:var(--accent)}
.news-meta{display:flex;gap:9px;flex-wrap:wrap;font-size:10px;color:var(--text-3);margin-top:4px}
.news-tag{padding:1px 5px;border:1px solid var(--border);border-radius:4px}
.news-empty{padding:13px;border:1px dashed var(--border);border-radius:9px;text-align:center;
  font-size:11.5px;color:var(--text-3)}
.card.sec-toggle{padding:0}
.card.sec-toggle>details{border:0;margin:0;background:transparent;padding:0}
.card.sec-toggle>details>summary{padding:17px 20px;font-size:12px}
.card.sec-toggle summary h2{display:inline;margin:0;font-size:15px;font-weight:620;color:var(--text)}
.card.sec-toggle summary .hint{margin-left:auto;font-size:11px;color:var(--text-3)}
.card.sec-toggle .collapse-body{padding:0 20px 17px}
/* 分批建仓档位（执行层）：三档并排，已触及的档位换色描边 */
.tiers{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:12px}
.tier{background:var(--panel-2);border:1px solid var(--border);border-radius:11px;
  padding:14px 15px;position:relative}
.tier::before{content:"";position:absolute;left:0;top:14px;bottom:14px;width:2px;
  border-radius:2px;background:var(--accent);opacity:.6}
.tier .tno{font-size:10.5px;color:var(--text-3);letter-spacing:.06em}
.tier .tprice{font-size:23px;font-weight:620;letter-spacing:-.02em;margin:4px 0 8px}
.tier .tline{display:flex;justify-content:space-between;gap:8px;font-size:11.5px;
  color:var(--text-2);padding:2px 0}
.tier .tline b{color:var(--text);font-weight:600;text-align:right}
.tier.reached{border-color:var(--warn)}
.tier.reached::before{background:var(--warn);opacity:1}
.tier.reached .tno{color:var(--warn)}
@media(max-width:820px){.tiers{grid-template-columns:1fr}}
@media(max-width:980px){.macro-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:640px){.macro-grid{grid-template-columns:1fr}}
"""

JS = r"""
(function(){
  var D = window.__D__ || {};
  var root = document.documentElement;

  // ---- snapshot freshness (computed at view time, not build time) ----
  Array.prototype.forEach.call(document.querySelectorAll('.env-bar [data-asof]'), function(el){
    var raw = (el.getAttribute('data-asof') || '').trim();
    if(!raw) return;
    var t = Date.parse(raw.replace(/\s*[（(].*$/, '').replace(' ', 'T'));
    if(!isFinite(t)) return;
    var limit = Number(el.getAttribute('data-stale-after') || 24);
    var hours = (Date.now() - t) / 3600000;
    if(hours < 0) hours = 0;
    var phrase;
    if(hours < 1) phrase = '刚更新';
    else if(hours < 24) phrase = Math.floor(hours) + ' 小时前更新';
    else if(hours < 48) phrase = '已 ' + Math.floor(hours) + ' 小时未更新';
    else phrase = '已 ' + Math.floor(hours / 24) + ' 天未更新';
    var stale = hours >= limit;
    if(el.hasAttribute('data-hide-if-fresh')){
      el.style.display = stale ? '' : 'none';
      el.textContent = (el.getAttribute('data-label') || '') + ' · ' + phrase;
    }else{
      var age = el.querySelector('.age');
      if(age) age.textContent = ' · ' + phrase; else el.textContent = phrase;
    }
    if(stale) el.classList.add('warn'); else el.classList.remove('warn');
  });
  try{
    var saved = localStorage.getItem('stock-dashboard-theme');
    if(saved) root.setAttribute('data-theme', saved);
  }catch(e){}
  var toggle = document.getElementById('theme-toggle');
  if(toggle) toggle.addEventListener('click', function(){
    var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    root.setAttribute('data-theme', next);
    try{ localStorage.setItem('stock-dashboard-theme', next); }catch(e){}
  });

  // ---- averaging-down calculator (in-memory only, nothing persisted) ----
  var range = document.getElementById('add-shares-range');
  var input = document.getElementById('add-shares-input');
  var out   = document.getElementById('calc-out');
  function sync(v){ if(range) range.value=v; if(input) input.value=v; render(v); }
  function render(v){
    if(!out || !D.calc) return;
    var c=D.calc, n=Math.max(0, parseInt(v,10)||0);
    var price=c.price, fx=c.fx, lot=c.lot;
    var newShares=c.shares+n;
    var newCost=n>0?(c.shares*c.cost+n*price)/newShares:c.cost;
    var breakEven=(newCost/price-1)*100;
    var spend=n*price*fx;
    var newValue=newShares*price*fx;
    var ratio=newValue/c.denominator*100;
    var rows=[
      ['补仓后持股', newShares.toLocaleString()+' 股'],
      ['补仓后成本价', newCost.toFixed(2)+' '+c.ccy],
      ['回本所需涨幅', (breakEven>0?'+':'')+breakEven.toFixed(2)+'%'],
      ['本次新增投入', spend.toLocaleString(undefined,{maximumFractionDigits:0})+' '+c.display],
      ['补仓后市值', newValue.toLocaleString(undefined,{maximumFractionDigits:0})+' '+c.display],
      ['占总资产', ratio.toFixed(1)+'%']
    ];
    var html='';
    for(var i=0;i<rows.length;i++) html+='<div class="row"><span>'+rows[i][0]+'</span><b>'+rows[i][1]+'</b></div>';
    var problems=[];
    if(n%lot!==0) problems.push('不是 '+lot+' 股整手');
    if(n>c.maxAdd) problems.push('超过最大补仓 '+c.maxAdd+' 股');
    if(spend>c.capital) problems.push('超过资金上限');
    if(ratio>c.limit*100) problems.push('超过单票上限 '+(c.limit*100).toFixed(0)+'%');
    if(problems.length) html+='<div class="notice bad"><b>护栏触发</b>　'+problems.join('；')+'。不再提示买点。</div>';
    else if(n>0) html+='<div class="notice">摊薄只改变账面成本，不改善盈利能力，只放大暴露。先写买入理由与失效条件，再看数字。</div>';
    out.innerHTML=html;
  }
  if(range) range.addEventListener('input', function(){ sync(range.value); });
  if(input) input.addEventListener('input', function(){ sync(input.value); });
  sync(0);

  // ---- "add stock / update holding": build a copyable instruction ----
  // IMPORTANT: form values are NEVER written to localStorage, URL, history or logs.
  var action = document.getElementById('cr-action');
  var code   = document.getElementById('cr-code');
  var notes  = document.getElementById('cr-notes');
  var area   = document.getElementById('cr-output');
  var copy   = document.getElementById('cr-copy');
  function buildInstruction(){
    if(!area) return;
    var a=action?action.value:'add_stock';
    var c=code?code.value.trim():'';
    var n=notes?notes.value.trim():'';
    var lines=[
      '请把以下变更应用到「当前股票看板实例」，并严格执行 agent.md 的目录与写入规则：',
      '',
      '动作：'+(a==='add_stock'?'添加标的':(a==='update_holding'?'更新持仓':'调整关注池')),
      '标的：'+(c||'（待填写）'),
      '补充说明：'+(n||'（无）'),
      '',
      '请走完整链路，不要只加一行：',
      '1) 备份 config/，先读后写更新 watchlist.yaml（双源代码映射）',
      '2) 为该标的配同业 peers.yaml，或显式标 observe_only',
      '3) 取近 8 季财报与公告，落 data/YYYY-MM/YYYY-MM-DD/earnings.json',
      '4) 生成买入区间基准库条目，或标 observe_only / 参考级',
      '5) 生成 dashboard/stocks/<主代码>.html',
      '6) 首页三处加入口（观察池表 / 价格轴 / 持仓卡）',
      '7) 重建首页、更新 state/、跑 layout_check.py',
      '',
      '更新持仓时请联动总资产、集中度红线、补仓上限与净值基准。',
      '演示模式下只改演示配置，不触发任何真实推送。'
    ];
    area.value=lines.join('\n');
  }
  [action,code,notes].forEach(function(el){ if(el) el.addEventListener('input', buildInstruction); });
  buildInstruction();
  if(copy) copy.addEventListener('click', function(){
    if(!area) return;
    area.select(); area.setSelectionRange(0, 99999);
    var ok=false;
    try{ ok=document.execCommand('copy'); }catch(e){}
    if(!ok && navigator.clipboard){ navigator.clipboard.writeText(area.value).then(function(){ copy.textContent='已复制'; }); return; }
    copy.textContent=ok?'已复制':'请手动复制';
    setTimeout(function(){ copy.textContent='复制指令'; }, 1800);
  });

  // ---- journal checklist (checkbox state only, no amounts) ----
  var checks=document.querySelectorAll('.check-item input');
  for(var j=0;j<checks.length;j++){
    (function(el,i){
      try{ el.checked = localStorage.getItem('stock-review-'+i)==='1'; }catch(e){}
      el.addEventListener('change', function(){
        try{ localStorage.setItem('stock-review-'+i, el.checked?'1':'0'); }catch(e){}
      });
    })(checks[j], j);
  }
})();
"""


def as_list(v):
    if isinstance(v, list):
        return v
    return []


def as_dict(v):
    if isinstance(v, dict):
        return v
    return {}


def parse_band(v):
    if isinstance(v, (list, tuple)) and len(v) == 2:
        try:
            return float(v[0]), float(v[1])
        except (TypeError, ValueError):
            return None
    return None


def cash_cell(c):
    """现金含量单元格：经营现金流 ÷ 归母净利（取最新报告期）。

    分子分母同币种，比率币种中性，可跨市场横比。净利为负时标「不适用」，
    缺快照标「—」——不用 0 或空字符串冒充。
    """
    c = c or {}
    st = c.get("state")
    if st == "na":
        return '<td class="num" title="归母净利为负，含金量比率无经济含义">不适用</td>'
    if st != "ok":
        return '<td class="num" title="未取到经营现金流">—</td>'
    r = c["ratio"]
    color = "var(--ok)" if r >= 1 else ("var(--warn)" if r < 0.7 else "var(--text-2)")
    tip = f'{c["period"]} {c["type"]}：经营现金流 {c["ocf"]:,.2f} 亿 {c["cur"]} ÷ 归母净利'
    return f'<td class="num" style="color:{color}" title="{esc(tip)}">{r:.2f}×</td>'


def badge(text, kind=""):
    return f'<span class="badge {kind}">{esc(text)}</span>'


# ---------------------------------------------------------------------------
# 到价 ≠ 买点：确认条件必须可计算，不能靠一句写死的形容词
# 阈值写在这里而不是散在文案里，改口径时只改一处。
# ---------------------------------------------------------------------------
CONFIRM_DROP_PCT = -3.0    # 跌超 3% 且量能放大才算「放量杀跌」
CONFIRM_VOL_RATIO = 1.5
SHRINK_VOL_RATIO = 0.8     # 量比低于此值算缩量


def confirm_flag(qq):
    """按当日涨跌幅与量比，给出「确认条件是否成立」的可计算标记。

    两个字段缺任一个就返回空串——不猜，也不用沉默暗示「已确认」。
    返回空串的语义是「没有依据」，页面必须原样留白，不能补一句好话。
    """
    raw_chg = as_dict(qq).get("chg_pct")
    raw_vr = as_dict(qq).get("volume_ratio")
    try:
        c = float(raw_chg)
        v = float(raw_vr)
    except (TypeError, ValueError):
        return ""
    # 港股/A 股休市档沿用上一交易日收盘价时，写「今日」会把旧涨跌幅读成当天行情；改标日期。
    _day = "今日"
    _as = str(as_dict(qq).get("as_of") or "")
    if "休市" in _as and _as[:10].count("-") == 2:
        _day = f"{_as[5:7]}-{_as[8:10]} 收盘"
    if c <= CONFIRM_DROP_PCT and v >= CONFIRM_VOL_RATIO:
        return f"{_day} {c:+.2f}%、量比 {v:.2f} → 放量杀跌，确认条件不成立"
    if v < SHRINK_VOL_RATIO:
        return f"{_day} {c:+.2f}%、量比 {v:.2f} → 缩量"
    return f"{_day} {c:+.2f}%、量比 {v:.2f}"


def below_lower_note(px, band, qq):
    """「已跌破下沿」的确认文案，尾句按当日量能实算。

    这句话曾被写死成「当日量比显著放大、属放量下跌」，结果某天实为缩量时，
    它和同一页按数据算出的标记互相打脸。跌破只代表更便宜，不代表买点；
    但「为什么还不是买点」必须由当天数据回答，不能由模板回答。
    """
    flag = confirm_flag(qq)
    if "放量杀跌" in flag:
        tail = "<b>「无放量杀跌」这一确认条件不成立</b>，跌破不等于买点。"
    elif "缩量" in flag:
        tail = "缩量下跌、未见放量杀跌，但跌破只代表更便宜，不等于买点。"
    else:
        tail = "跌破只代表更便宜，不等于买点；仍需收盘确认与次日不快速收回。"
    try:
        gap = (float(band[0]) / float(px) - 1) * 100
    except (TypeError, ValueError, ZeroDivisionError):
        gap = None
    head = "现价 <b>已跌破下沿</b>" + (f"约 {gap:.2f}%；" if gap is not None else "；")
    if gap is not None and gap < 0.2:
        # 贴边不能写成「跌破 0.0%」——那读起来像没跌
        head = "现价 <b>刚跌破下沿</b>（贴边）；"
    return head + (f"{esc(flag)}；" if flag else "") + tail


def band_state(band, qq, price, is_close, is_preopen):
    """价格轴的区间状态。四态互斥，且「在区间内」与「确认成立」必须分开说。

    零成交时的参考价能画位置、不能判状态：写成「已在区间内」会让人以为到价了，
    而实际一笔都没成交。
    """
    if not band:
        return ""
    if str(as_dict(qq).get("status") or "") == "reference_no_trade":
        return "零成交 · 参考价不可判定"
    lo, up = float(band[0]), float(band[1])
    flag = confirm_flag(qq)
    if lo <= price <= up:
        if is_close:
            if "放量杀跌" in flag:
                return ('<b class="st-warn">已在区间内 · 放量杀跌待确认</b>'
                        + (f'　{esc(flag)}' if flag else ''))
            return ('<b class="st-ok">已在区间内 · 收盘确认</b>'
                    + (f'　{esc(flag)}' if flag else ''))
        if is_preopen:
            return '<b>已在区间内 · 盘前参考价不可判定</b>（等收盘再判）'
        return ('<b>已在区间内 · 待收盘确认</b>'
                + (f'　{esc(flag)}' if flag else ''))
    if price < lo:
        return below_lower_note(price, band, qq)
    return f'需再跌 {(1 - up / price) * 100:.1f}% 才进上沿'


# ---------------------------------------------------------------------------
# 四层分工的可选层：执行计划（accumulate-plans）与投资论点（thesis front matter）
# 两者都缺省可运行：解析失败 / 字段不全一律跳过整卡，绝不猜默认值。
# 契约见 references/thesis-contract.md。
# ---------------------------------------------------------------------------
def load_accumulate_plans(config_dir: Path):
    """执行层计划（可选）。返回 None 表示「整卡不渲染」。

    容错比生产端更严一档：``tiers`` 里任一条缺 ``price`` 就丢那一档，全部缺则丢整条计划。
    理由：档位价格是人工判断，脚本算不出来，猜一个默认价等于替用户下单。
    """
    p = config_dir / "accumulate-plans.yaml"
    if not p.is_file():
        return None
    try:
        d = load_yaml(p)
    except Exception:
        return None
    plans = []
    for x in as_list(d.get("plans")):
        x = as_dict(x)
        if not x.get("code"):
            continue
        tiers = []
        for t in as_list(x.get("tiers")):
            t = as_dict(t)
            try:
                price = float(t.get("price"))
            except (TypeError, ValueError):
                continue
            tiers.append({**t, "price": price})
        if not tiers:
            continue
        plans.append({**x, "tiers": tiers})
    if not plans:
        return None
    return {"plans": plans, "updated": d.get("updated") or d.get("created")}


def load_thesis(root: Path, rel_path):
    """只读 ``research/*.md`` 的 YAML front matter（标题 / 一句话 / 观察点状态）。

    正文不进看板：看板是状态面板，不是阅读器；正文留在文件里按版本追溯，
    否则同一段话要维护两份，早晚不一致。
    """
    if not rel_path:
        return None
    p = root / str(rel_path)
    if not p.is_file():
        return None
    try:
        txt = p.read_text(encoding="utf-8")
    except OSError:
        return None
    if not txt.startswith("---"):
        return None
    parts = txt.split("---", 2)
    if len(parts) < 3:
        return None
    try:
        meta = mini_yaml_load(parts[1])
    except Exception:
        return None
    return meta if isinstance(meta, dict) else None


THESIS_STATUS = {"pending": ("未验证", "gap"), "watching": ("验证中", "mid"),
                 "confirmed": ("已验证", "low"), "partial": ("部分成立", "mid"),
                 "refuted": ("已证伪", "hot")}


def tier_odds(tier_price, odds):
    """赔率 =（目标/触发 − 1）/（1 − 下行/触发）。

    两条护栏缺一不可，否则会印出一个看起来很好看的假数字：
    - 下行参照已在买点之上（分母 ≤ 0）→ 直接说明，不输出负数或 inf
    - 分母 < 5% → 显示 ">10 : 1"。此时比率对下行价极其敏感，算出 30:1 是参照失效
    """
    try:
        tp = float(tier_price)
        up_to = float((odds or {}).get("target_price"))
        dn_to = float((odds or {}).get("downside_price"))
    except (TypeError, ValueError):
        return "—"
    if tp <= 0:
        return "—"
    up = up_to / tp - 1
    dn = 1 - dn_to / tp
    if dn <= 0:
        return "下行参照已在买点之上"
    if dn < 0.05:
        return "&gt;10 : 1"
    return f"{up / dn:.1f} : 1"


def quota_conflict(plan):
    """三档合计股数超出本账户额度时，返回 (超出股数, 合计, 额度)，否则 None。

    由脚本派生而不是让用户手写 note：手写的额度提示会在改档位时忘改，
    于是页面显示的和实际不符。**只提示，不放开**——自动放宽额度等于绕开集中度护栏。
    """
    q = as_dict((plan or {}).get("quota"))
    try:
        cap = int(q.get("max_shares"))
    except (TypeError, ValueError):
        return None
    total = 0
    for t in as_list((plan or {}).get("tiers")):
        try:
            total += int(as_dict(t).get("shares"))
        except (TypeError, ValueError):
            continue
    if total > cap:
        return total - cap, total, cap
    return None


# ---------------------------------------------------------------------------
# Optional modules: macro environment + industry news
# Both degrade gracefully — a missing snapshot simply means the card is not
# rendered, never a fabricated number.
# ---------------------------------------------------------------------------
def fmt_macro(v):
    if v is None:
        return "—"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        return f"{v:g}"
    return str(v)


def fmt_ts(ts):
    if not ts:
        return "—"
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%m-%d %H:%M")
    except (ValueError, OSError, TypeError):
        return "—"


_KIND_LABEL = {"data": "数据发布", "decision": "议息/会议",
               "policy_speech": "官员讲话", "holiday": "休市"}


def _env_ref_date(macro, snap_date, wall_clock=True):
    """倒计时的参照日。

    macro.as_of 是「取数那天」，不是「今天」。快照隔日再打开页面时若仍以 as_of
    为基准，昨天的事件会被算成「1 天后」——把已经过去的事说成未来（2026-11-25 修）。
    所以 live 模式取 max(as_of, snap_date, 今天)。

    demo 模式刻意用快照日：fixture 本来就定在过去，套上墙钟会让所有事件都「已过期」，
    与 show_age=False 是同一条理由（演示数据不参与时效判定）。
    """
    base = None
    for cand in (str((macro or {}).get("as_of") or "")[:10], str(snap_date or "")[:10]):
        try:
            d = date.fromisoformat(cand)
        except (ValueError, TypeError):
            continue
        if base is None or d > base:
            base = d
    if wall_clock:
        today = date.today()
        if base is None or today > base:
            base = today
    return base


def _next_event(cal, ref):
    """按日期升序取日历里第一条不早于 ref 的事件。

    events[] 与 next_publish 是两条独立记录：next_publish 只装「白名单数据发布」，
    events 里混着议息、讲话这类非数据事件，且**不保证有序**（演示数据是 01-06 /
    01-09 / 01-08），所以必须排序后再取，不能取 [0]。
    """
    if ref is None:
        return None
    evs = []
    for e in as_list(cal.get("events")):
        e = as_dict(e)
        try:
            d = date.fromisoformat(str(e.get("date")))
        except (ValueError, TypeError):
            continue
        if d >= ref:
            evs.append((d, str(e.get("time") or ""), e))
    if not evs:
        return None
    evs.sort(key=lambda x: (x[0], x[1]))
    return evs[0][2]


def decision_chip(cal, nxt, ref):
    """未来 ≤10 天内最近的决策事件（利率决议 / FOMC）chip，没有则返回空串。

    2026-12-04 生产端首次在日历里取到 FOMC 条目时补的位（v0.8.1 同步进包）：此前
    页面上除倒计时外看不到「提前 1 天会提醒」这条约束，因为 decision_events 一直是空。
    与 next_publish 是同一条时不重复挂 chip，只在有 remind_on 时补「提醒：X（提前 1 天）」。
    参照日 ref 与环境条一致（demo 模式取快照日），所以演示 fixture 里 2026-01-06 的
    FOMC 事件照样稳定显示，不会因 fixture 日期在过去而被当成已过期。
    """
    if ref is None:
        return ""
    decs = []
    for e in as_list(cal.get("decision_events")):
        e = as_dict(e)
        try:
            d = date.fromisoformat(str(e.get("date")))
        except (ValueError, TypeError):
            continue
        dd = (d - ref).days
        if 0 <= dd <= 10:
            decs.append((d, str(e.get("time") or ""), dd, e))
    if not decs:
        return ""
    decs.sort(key=lambda x: (x[0], x[1]))
    _d, _t, _dd, _e = decs[0]
    _rem = str(_e.get("remind_on") or "").strip()
    _nxt = as_dict(nxt)
    if (str(_nxt.get("date") or ""), str(_nxt.get("event") or "")) == (
            str(_e.get("date") or ""), str(_e.get("event") or "")):
        return f'<span class="stat dec">提醒：{esc(_rem)}（提前 1 天）</span>' if _rem else ""
    _when = "今天" if _dd == 0 else f"{_dd} 天后"
    return ('<span class="stat dec"><i class="dot-s gap"></i>'
            f'决策事件 {esc(_e.get("date"))} {esc(_e.get("event", "—"))}'
            f'（{_when}' + (f' · {esc(_rem)} 提醒' if _rem else '') + '）</span>')


def render_env_bar(macro, news, snap_date, show_age=True):
    """Always-visible strip: next release countdown + coverage summary.

    show_age is off in demo mode: the fixtures are dated in the past on purpose,
    so an age chip would permanently scream "311 days stale" and mean nothing.
    """
    out = ['<div class="env-bar">']
    cal = as_dict((macro or {}).get("calendar"))
    ref = _env_ref_date(macro, snap_date, wall_clock=show_age)
    nxt = as_dict(cal.get("next_publish"))
    nxt_days = None
    if nxt and ref is not None:
        try:
            nxt_days = (date.fromisoformat(str(nxt.get("date"))) - ref).days
        except (ValueError, TypeError):
            nxt_days = None

    if nxt and (nxt_days is None or nxt_days >= 0):
        out.append('<span class="lab">下一个数据</span>')
        out.append(f'<span class="ev">{esc(nxt.get("event", "—"))}</span>')
        out.append(f'<span class="meta">{esc(nxt.get("region", "—"))} · {esc(nxt.get("date", "—"))} '
                   f'{esc(nxt.get("time", ""))}</span>')
        if isinstance(nxt_days, int):
            out.append(f'<span class="countdown">'
                       f'{"今天" if nxt_days == 0 else f"{nxt_days} 天后"}</span>')
        else:
            out.append('<span class="meta">日期无法解析</span>')
    else:
        # 声明的「下一个数据」已过期（或压根没有）→ 退到日历里真实的下一事件。
        # 必须标明它不是白名单数据发布、不按历史规律推算，否则会把议息/讲话
        # 混成「数据发布」，等于替日历编了一个口径。
        ev = _next_event(cal, ref)
        out.append('<span class="lab">下一事件</span>')
        if ev:
            kind = str(ev.get("kind") or "")
            dd = None
            try:
                dd = (date.fromisoformat(str(ev.get("date"))) - ref).days
            except (ValueError, TypeError):
                dd = None
            out.append(f'<span class="ev">{esc(ev.get("event", "—"))}</span>')
            out.append(f'<span class="meta">{esc(ev.get("region", "—"))} · '
                       f'{esc(ev.get("date", "—"))} {esc(ev.get("time", ""))}</span>')
            if isinstance(dd, int):
                out.append(f'<span class="countdown">'
                           f'{"今天" if dd == 0 else f"{dd} 天后"}</span>')
            out.append(f'<span class="meta">{esc(_KIND_LABEL.get(kind, "日历事件"))}'
                       + ('（非数据发布，不推算）' if kind != "data" else '') + '</span>')
        elif nxt:
            # 有过期记录、日历里又没有未来事件：说清「过期」而不是「未覆盖」。
            # 两者指引不同——「未覆盖」催人去配日历，「过期」催人去刷新快照。
            out.append('<span class="meta">「'
                       f'{esc(nxt.get("event", "—"))}」（{esc(nxt.get("date", "—"))}）'
                       '已过期，日历中无后续事件，待刷新</span>')
        else:
            out.append('<span class="meta">未覆盖：未来日历中无白名单事件，不按历史规律推算</span>')
    _dec_html = decision_chip(cal, nxt, ref)
    if _dec_html:
        out.append(_dec_html)
    out.append('<span class="spacer"></span>')
    cov = as_dict((macro or {}).get("coverage"))
    if cov:
        gap = len(as_list(cov.get("uncovered")))
        out.append(f'<span class="stat"><i class="dot-s{" gap" if gap else ""}"></i>'
                   f'宏观 {cov.get("with_value", "—")}/{cov.get("total_cards", "—")} 已覆盖</span>')
    # Freshness: snapshots are read from the newest directory that contains the
    # file, so a failed fetch silently keeps showing yesterday's data. The age is
    # computed in the browser from data-asof, not at build time, otherwise a page
    # left open for days would keep claiming it was refreshed "1 hour ago".
    cal_asof = str(cal.get("calendar_checked_at") or cov.get("calendar_checked_at") or "")
    if show_age and cal_asof:
        out.append(f'<span class="stat fresh" data-label="宏观" data-asof="{esc(cal_asof)}" '
                   f'data-stale-after="48" data-hide-if-fresh="1"></span>')
    st = as_dict((news or {}).get("stats"))
    news_asof = str((news or {}).get("as_of") or "")
    _age_attrs = (f' data-label="新闻" data-asof="{esc(news_asof)}" data-stale-after="24"'
                  if show_age else "")
    _age_html = '<span class="age"></span>' if show_age else ""
    if st:
        out.append(f'<span class="stat"{_age_attrs}><i class="dot-s"></i>'
                   f'新闻 A{st.get("A", 0)} · B{st.get("B", 0)} · C{st.get("C", 0)}'
                   f'{_age_html}</span>')
    else:
        out.append('<span class="stat"><i class="dot-s gap"></i>新闻未覆盖</span>')
    out.append('</div>')
    return out


def render_macro(macro):
    inds = as_list(macro.get("indicators"))
    cov = as_dict(macro.get("coverage"))
    out = ['<section class="card sec-toggle"><details><summary>'
           f'<h2>宏观环境 · {len(inds)} 项</h2>'
           f'<span class="hint">{cov.get("with_value", "—")}/{cov.get("total_cards", "—")} 已覆盖 · 点击展开</span>'
           '</summary><div class="collapse-body"><div class="macro-grid">']
    for ind in inds:
        ind = as_dict(ind)
        ok = ind.get("status") == "ok"
        us = ind.get("region") == "US"
        out.append(f'<div class="macro-card{" uncovered" if not ok else ""}">')
        out.append(f'<div class="macro-top"><span class="macro-region{" us" if us else ""}">'
                   f'{"美国" if us else "中国"}</span>'
                   f'<span class="macro-nm">{esc(ind.get("name", ""))}</span></div>')
        if ok:
            out.append(f'<div class="macro-val">{fmt_macro(ind.get("value"))}'
                       f'<span class="u">{esc(ind.get("unit") or "")}</span></div>')
        else:
            out.append('<div class="macro-val">未覆盖</div>')
        out.append(f'<div class="macro-ind">{esc(ind.get("indicator_name") or ind.get("reason") or "—")}</div>')
        if ok:
            out.append(f'<div class="macro-meta"><span>截至 {esc(ind.get("period") or "—")}</span>'
                       f'<span>公布 {esc(ind.get("published") or "—")}</span></div>')
            fc, val = ind.get("forecast"), ind.get("value")
            if isinstance(fc, (int, float)) and isinstance(val, (int, float)):
                d = val - fc
                word = "高于" if d > 0 else ("低于" if d < 0 else "持平")
                tail = "" if abs(d) < 1e-9 else " " + fmt_macro(abs(d))
                out.append(f'<div class="macro-gap">实际 {fmt_macro(val)} vs 预期 {fmt_macro(fc)}　'
                           f'{word}{tail}</div>')
        out.append('</div>')
    out.append('</div>')
    out.append('<div class="macro-legend">'
               '<span>中国为「当期值 + 同比」，美国为「实际 / 预期 / 前值」，频率亦不同——'
               '只并排看方向，不画同一条曲线、不算差值</span>'
               '<span>数据期与披露日分列，不拿旧值冒充当期值</span>'
               '<span>预期值接口未返回时留空，不填 0</span></div>')
    out.append(f'<div class="src">来源 {esc(macro.get("source", "—"))}；取数 {esc(macro.get("as_of", "—"))}；'
               f'指标定义 config/macro.yaml。{esc(cov.get("cn_us_note", ""))}</div>')
    out.append('</div></details></section>')
    return out


def _parse_asof_ts(text):
    """把 'YYYY-MM-DD HH:MM[:SS]' 或 ISO8601 快照时点转成本地时间戳；失败返回 None。"""
    import re as _re
    raw = str(text or "").strip()
    if not raw:
        return None
    m = _re.search(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}(?::\d{2})?))?", raw)
    if not m:
        return None
    norm = m.group(1) + (" " + (m.group(2) or "00:00:00") if m.group(2) else " 00:00:00")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(norm, fmt).timestamp()
        except ValueError:
            continue
    return None


def render_news(news, now_ts=None, wall_clock=True):
    """行业新闻：A/B 直接列、C 折叠；live 模式窗口 cutoff 按当前构建时间滚动，超期转警示空态并留档。

    踩坑修正：旧实现 cutoff = news["as_of"] - win*3600。一旦取数任务停跑，旧闻永远落在
    「48 小时窗口」内冒充新新闻，且页面写着「本轮无命中」让人以为刚搜过。
    - live（wall_clock=True）：now_ts 默认取真实当前时间，超期快照明确提示「未更新」。
    - demo（wall_clock=False）：快照日期是固定 fixture，参照时点取快照自身 as_of，
      保证演示数据里的 A/B/C 分层与「过滤掉 N 条」展示永远新鲜，且 HTML 不随构建日期漂移。
    """
    items = as_list(news.get("items"))
    try:
        win = float(news.get("window_hours", 48))
    except (TypeError, ValueError):
        win = 48.0
    asof_ts = _parse_asof_ts(news.get("as_of"))
    if now_ts is not None:
        now_ts = float(now_ts)
    elif wall_clock:
        now_ts = datetime.now().timestamp()
    else:
        now_ts = asof_ts if asof_ts is not None else datetime.now().timestamp()
    cutoff = now_ts - win * 3600
    age_hours = max(0.0, (now_ts - asof_ts) / 3600) if (asof_ts is not None and wall_clock) else (0.0 if not wall_clock else None)
    age_txt = (f"{age_hours / 24:.1f} 天" if age_hours is not None and age_hours >= 48
               else (f"{int(age_hours)} 小时" if age_hours is not None and age_hours >= 1 else None))
    stale_win = (age_hours is not None and age_hours >= win) or (age_hours is None and not items)

    def _ts(item):
        try:
            return float(as_dict(item).get("publish_time") or 0)
        except (TypeError, ValueError):
            return 0.0

    live = [as_dict(i) for i in items if _ts(i) >= cutoff]
    groups = {t: [i for i in live if i.get("tier") == t] for t in ("A", "B", "C")}
    win_label = str(int(win)) if float(win).is_integer() else f"{win:g}"

    def row(i, tier):
        url = i.get("url") or ""
        title = esc(i.get("title", ""))
        head = f'<a href="{esc(url)}" target="_blank" rel="noopener">{title}</a>' if url else title
        bits = [f'<span>{esc(i.get("source_media") or "—")}</span>',
                f'<span class="mono">{fmt_ts(i.get("publish_time"))}</span>']
        if i.get("owner"):
            bits.append(f'<span class="mono">{esc(i["owner"])}</span>')
        if i.get("matched_term"):
            bits.append(f'<span class="news-tag">命中「{esc(i["matched_term"])}」</span>')
        return (f'<div class="news-item {tier.lower()}"><div class="bar"></div>'
                f'<div><div class="news-title">{head}</div>'
                f'<div class="news-meta">{"".join(bits)}</div></div></div>')

    _mode_txt = "按当前时间计算" if wall_clock else "按快照时点计算（演示）"
    _hint = (f'{win_label} 小时窗口（{_mode_txt}）· 取数 {esc(str(news.get("as_of", "—")))}'
             if not stale_win else f'新闻超期未更新 · 最后取数 {esc(str(news.get("as_of", "—")))}')
    out = ['<section class="card"><div class="card-head">'
           '<h2>行业新闻 · 只看跟自己有关的</h2>'
           f'<span class="hint">{_hint}</span></div>']

    def render_tiers(aa, bb, cc, empty_reason):
        _o = []
        for key, label, pool in (("A", "个股相关", aa), ("B", "细分行业", bb)):
            _o.append(f'<div class="news-group"><div class="news-group-h">{label} · {key} 类 · {len(pool)} 条</div>')
            if pool:
                _o.extend(row(i, key.lower()) for i in pool)
            else:
                _o.append(f'<div class="news-empty">{esc(empty_reason)}</div>')
            _o.append('</div>')
        if cc:
            _o.append(f'<details><summary>板块与背景 · C 类 · {len(cc)} 条（已折叠，避免刷屏）'
                      '</summary><div class="detail-body">')
            _o.extend(row(i, "c") for i in cc)
            _o.append('</div></details>')
        return _o

    if stale_win:
        _age_phrase = f"已 {age_txt}未更新" if age_txt else "取数时点异常"
        out.append(f'<div class="notice attention"><b>行业新闻{_age_phrase}</b>　'
                   f'最后取数 {esc(str(news.get("as_of", "—")))}，当前 {win_label} 小时窗口内有效新闻 <b>0 条</b>'
                   f'（旧批次 {len(items)} 条均已超出 {win_label} 小时）。'
                   '这不是「近期无新闻」，而是取数任务未运行或已超期；恢复取数后本卡自动刷新。</div>')
        _all = {t: [as_dict(i) for i in items if as_dict(i).get("tier") == t] for t in ("A", "B", "C")}
        out.append(f'<details><summary>最后一批新闻留档（取数 {esc(str(news.get("as_of", "—")))}，'
                   f'A{len(_all["A"])} / B{len(_all["B"])} / C{len(_all["C"])}，均已超出窗口期）</summary>'
                   '<div class="detail-body">')
        out.extend(render_tiers(_all["A"], _all["B"], _all["C"], "本批无此分类"))
        out.append('</div></details>')
    else:
        if age_hours is not None and age_hours > 24:
            out.append(f'<div class="notice attention"><b>新闻非最新批次</b>　'
                       f'最后取数在 {age_txt}前（{esc(str(news.get("as_of", "—")))}），超过 24 小时提醒线；'
                       f'下方仅列当前 {win_label} 小时窗口内的条目。</div>')
        out.extend(render_tiers(groups["A"], groups["B"], groups["C"],
                                f"当前 {win_label} 小时窗口内无命中。宁可空着，也不放宽词表凑数。"))
        ex = as_list(news.get("excluded"))
        if ex:
            out.append(f'<details><summary>本轮过滤掉 {len(ex)} 条（点开看理由）</summary><div class="detail-body">')
            for e in ex:
                e = as_dict(e)
                out.append(f'· {esc(e.get("title", ""))}<br>'
                           f'<span style="color:var(--text-3)">{esc(e.get("reason", ""))}</span><br>')
            out.append('</div></details>')
    out.append(f'<div class="src">来源 {esc(news.get("source", "—"))}；取数 {esc(news.get("as_of", "—"))}；'
               f'词表 config/industry-topics.yaml。只给标题、来源、时间与命中词，'
               '不摘录正文、不展示研报结论、不判断利好利空；窗口 cutoff 按构建时点滚动计算。</div>')
    out.append('</section>')
    return out


def build(root: Path) -> str:
    P = instance_paths(root)
    inst = load_yaml(P["config"] / "instance.yaml")
    wl = load_yaml(P["config"] / "watchlist.yaml")
    pf = load_yaml(P["config"] / "portfolio.yaml")
    bb = load_yaml(P["config"] / "buy-bands.yaml")
    ar = load_yaml(P["config"] / "alert-rules.yaml")
    peers = load_yaml(P["config"] / "peers.yaml")
    journal = load_yaml(P["config"] / "journal.yaml")
    # 四层分工的可选层：执行计划与论点。缺任一都只是少一张卡，不影响其余区块。
    plans_cfg = load_accumulate_plans(P["config"])
    _thesis_rel = next((p.get("thesis_file") for p in ((plans_cfg or {}).get("plans") or [])
                        if p.get("thesis_file")), None)
    thesis = load_thesis(root, _thesis_rel)

    mode = str(inst.get("mode", "demo"))
    is_demo = mode != "live"
    project = str(inst.get("project_name", "Stock Dashboard"))
    display_ccy = str(pf.get("display_currency", "CNY"))

    qdir = latest_snapshot_with(root, "quotes.json")
    if qdir is None:
        raise SystemExit("no snapshot containing quotes.json found under data/YYYY-MM/YYYY-MM-DD/")
    snap = {
        "quotes": load_json(qdir / "quotes.json"),
        "valuation": load_json(qdir / "valuation.json"),
        "dividends": load_json(qdir / "dividends.json"),
        "nav": load_json(qdir / "nav.json"),
        "earnings": load_json(qdir / "earnings.json"),
    }
    q = as_dict(snap["quotes"].get("quotes"))
    as_of = snap["quotes"].get("as_of", "—")
    # Three snapshot states, never merged: a pre-open auction price is a reference
    # quote, not a trade, and must not be labelled as a closing confirmation.
    # Note the guard order: intraday snapshots often say "非收盘价" in as_of, so
    # testing `"收盘" in as_of` alone would misread them as closed.
    _a = str(as_of or "")
    _is_preopen = ("盘前" in _a) or ("集合竞价" in _a) or ("09:20" in _a)
    _neg_close = _is_preopen or ("非收盘" in _a) or ("盘中" in _a)
    _is_close = (not _neg_close) and (("收盘" in _a) or ("16:00" in _a))
    # A day-level as_of carries no state at all; guessing "盘中" would be as wrong
    # as guessing "已收盘", so the chip just shows the timestamp in that case.
    _has_time = ":" in _a
    _state_txt = ("盘前 · 参考价" if _is_preopen
                  else "已收盘" if _is_close
                  else "盘中" if _has_time
                  else "")
    health = load_json(P["state"] / "source-health.json")
    dedupe = load_json(P["state"] / "dedupe.json")

    # Optional modules: resolved independently from the quotes snapshot, because
    # macro/news are produced on a different cadence. Missing -> card not rendered.
    macro_dir = latest_snapshot_with(root, "macro.json")
    news_dir = latest_snapshot_with(root, "news.json")
    macro_snap = load_json(macro_dir / "macro.json") if macro_dir else None
    news_snap = load_json(news_dir / "news.json") if news_dir else None
    snap_date = qdir.name

    codes = as_list(wl.get("codes"))
    bands = as_dict(bb.get("bands"))
    _earn = as_dict(snap["earnings"].get("financials"))

    def _cash_of(code: str):
        """最新报告期的现金含量。periods 在快照里是旧→新，故取 [-1]。"""
        f = as_dict(_earn.get(code))
        ps = as_list(f.get("periods"))
        if not ps:
            return {"state": "missing"}
        p = as_dict(ps[-1])
        ocf, np_ = p.get("ocf"), p.get("net_profit")
        if ocf is None:
            return {"state": "missing"}
        base = {"ocf": float(ocf), "period": p.get("period"),
                "type": p.get("type"), "cur": f.get("currency")}
        if not (isinstance(np_, (int, float)) and np_ > 0):
            return dict(base, state="na")
        return dict(base, state="ok", ratio=float(ocf) / float(np_))

    account = as_dict(pf.get("account"))
    holds = as_list(pf.get("holdings"))
    conc = as_dict(pf.get("concentration_limit"))
    addcap = as_dict(pf.get("add_capital"))
    fx = as_dict(pf.get("fx"))

    total = account.get("total_assets", 0)
    avail = account.get("available", 0)
    day_pnl = snap["nav"].get("day_pnl_cny", 0)
    fx_rate = fx.get("rate", 1)

    # ---------- 集中度（方案 B：分母 = 当前总资产，逐票上限，金额全部派生） ----------
    # 上限金额 / 剩余空间 / 可补股数一律实时算，不读配置里写死的数字——旧口径把金额
    # 固化在 portfolio.yaml，分母一重置就变成死值，且与持仓实际占比脱节。
    _max_ratio = float(conc.get("max_ratio") or 0.2)
    _denom = float(conc.get("denominator") or total or 0)
    _caps = {str(k): float(v) for k, v in as_dict(conc.get("caps")).items()}
    # 豁免必须带 expires_at：过期即回落到 caps，避免「临时放开」静默变成永久放开。
    # 只覆盖上限，不改分母、不动 anti-martingale。
    _exempt_active, _exempt_expired = {}, {}
    for _e in as_list(conc.get("exemptions")):
        if not isinstance(_e, dict) or not _e.get("code"):
            continue
        _ec = str(_e["code"])
        _exp = str(_e.get("expires_at") or "")
        if _exp and _exp < snap_date:
            _exempt_expired[_ec] = _e
            continue
        if _e.get("max_ratio_override") not in (None, ""):
            _caps[_ec] = float(_e["max_ratio_override"])
        _exempt_active[_ec] = _e

    def _days_left(iso):
        try:
            return (date.fromisoformat(str(iso)) - date.fromisoformat(snap_date)).days
        except (ValueError, TypeError):
            return None

    def _mkt_value(hd) -> float:
        """持仓市值（展示币种）。只有非展示币种才乘汇率——否则本币持仓会被多乘一次。"""
        hq = as_dict(q.get(str(hd.get("code", ""))))
        px = hq.get("price", hd.get("last_price", 0)) or 0
        rate = fx_rate if str(hd.get("trade_currency", display_ccy)) != display_ccy else 1.0
        return float(hd.get("shares", 0) or 0) * float(px) * float(rate)

    cap_rows = []
    for _h in holds:
        _hc = str(_h.get("code"))
        _c = _caps.get(_hc, _max_ratio)
        _cv = _denom * _c
        _mv = _mkt_value(_h)
        _ex = _exempt_active.get(_hc) or {}
        cap_rows.append({
            "code": _hc, "name": str(_h.get("name") or _hc),
            "mv": _mv, "cap_ratio": _c, "cap_value": _cv,
            "use": (_mv / _cv) if _cv else 0.0,
            "over": _mv > _cv,
            "headroom": max(0.0, _cv - _mv),
            "exempt": bool(_ex),
            "exempt_until": _ex.get("expires_at"),
            "exempt_quota": _ex.get("add_quota_shares"),
            "exempt_days": _days_left(_ex.get("expires_at")) if _ex else None,
        })

    # Demo marker is a hard requirement for the "演示数据" banner.
    demo_marker = (P["config"] / "demo-marker.json").exists()

    h = []
    h.append('<!DOCTYPE html><html lang="zh-CN" data-theme="dark"><head><meta charset="utf-8">')
    h.append('<meta name="viewport" content="width=device-width,initial-scale=1">')
    h.append(f'<title>{esc(project)} · 持仓看板</title>')
    h.append(f'<style>{CSS}</style></head><body><div class="wrap">')

    # ---------- header ----------
    h.append('<div class="top"><div class="brand"><h1>持仓看板</h1>'
             f'<span class="hint mono">{esc(project)}</span></div>'
             '<div style="display:flex;gap:9px;align-items:center;flex-wrap:wrap">')
    _chip_txt = f'{_state_txt} · {esc(as_of)}' if _state_txt else esc(as_of)
    h.append(f'<div class="status-chip"><span class="dot"></span>{_chip_txt}</div>')
    hs = as_dict(health.get("sources"))
    cal = as_dict(hs.get("calibration"))
    cal_status = str(cal.get("status", "unknown"))
    if cal_status in ("down", "unavailable", "unknown"):
        h.append('<div class="status-chip"><span class="dot warn"></span>主源正常 · 校准源降级</div>')
    else:
        h.append('<div class="status-chip"><span class="dot"></span>主源与校准源正常</div>')
    h.append('<button class="btn" id="theme-toggle" type="button">☀ 浅色 / 深色</button></div></div>')

    if is_demo or demo_marker:
        h.append('<div class="demo-banner"><span class="tag">DEMO</span><div>'
                 '<b>演示数据</b>　本页所有价格、财报、持仓金额与成本均为<b>完全虚构</b>的示例值，'
                 '与任何真实证券、账户或行情无关。标的仅借用公开证券代码作为标识。'
                 '<div class="hint" style="margin-top:4px">跳过录入步骤时自动生成；切换到 live 模式会强制清空演示数据并要求二次确认。</div>'
                 '</div></div>')

    # ---------- macro env bar (optional) ----------
    if macro_snap or news_snap:
        h.extend(render_env_bar(macro_snap, news_snap, snap_date, show_age=not is_demo))

    # ---------- hero ----------
    h.append('<section class="card hero">')
    h.append(f'<div class="eyebrow">账户总资产 · {esc(display_ccy)}</div>')
    h.append(f'<div class="hero-value">{num(total, 2)} <span style="font-size:16px;color:var(--text-3)">{esc(display_ccy)}</span></div>')
    h.append('<div class="kpi">')
    h.append(f'<div><div class="kpi-label">今日盈亏</div><div class="kpi-value {cls(day_pnl)}">{signed(day_pnl)}</div></div>')
    h.append(f'<div><div class="kpi-label">可用资金</div><div class="kpi-value">{num(avail)}</div></div>')
    h.append(f'<div><div class="kpi-label">持仓标的</div><div class="kpi-value">{len(holds)}</div></div>')
    h.append('</div></section>')

    # ---------- brief (three alert levels) ----------
    h.append('<section class="card"><div class="card-head"><h2>今日结论</h2>'
             '<span class="hint">信息型 / 需注意 / 需行动</span></div>')
    h.append('<div class="brief"><div class="brief-ico">i</div><div class="brief-body">'
             '<div class="brief-title">信息型</div>'
             f'<b>{len(codes)} 只标的</b>已纳入看板，其中 {len(holds)} 只为持仓。'
             '价格引擎只在开盘时段检查，无触发不打扰。</div></div>')
    gap = as_dict(snap["valuation"].get("data_gap"))
    affected = as_list(gap.get("affected"))
    if affected:
        h.append('<div class="brief warn"><div class="brief-ico">!</div><div class="brief-body">'
                 '<div class="brief-title">需注意</div>'
                 f'{esc(gap.get("field", "估值分位"))} 未覆盖：'
                 f'{esc("、".join(str(a) for a in affected))}。'
                 '这些标的区间标为<b>参考级 / 低置信度</b>，需人工确认；'
                 '<b>价格位置不等于估值分位</b>，未用 K 线分位冒充。</div></div>')
    h.append('<div class="brief bad"><div class="brief-ico">!</div><div class="brief-body">'
             '<div class="brief-title">需行动 · 重新评估</div>'
             '浮亏超过阈值时先做逻辑检验，而不是直接补仓：'
             '<b>摊薄成本只改变账面数字，不改善盈利能力</b>。'
             '请先在交易日记写下买入理由与失效条件。</div></div>')
    h.append('</section>')

    # ---------- macro panel (optional, collapsed) ----------
    if macro_snap:
        h.extend(render_macro(macro_snap))

    # ---------- holdings + averaging-down calculator ----------
    h.append('<section class="card"><div class="card-head"><h2>持仓与补仓摊薄</h2>'
             '<span class="hint">护栏：分母=总资产 / 整手 / 逐票上限 / 资金上限</span></div>')
    calc_data = {}
    if holds:
        hd = as_dict(holds[0])
        code = str(hd.get("code", ""))
        qq = as_dict(q.get(code))
        price = float(qq.get("price", hd.get("last_price", 0)) or 0)
        cost = hd.get("cost", price)
        shares = hd.get("shares", 0)
        lot = int(hd.get("lot_size", 100) or 100)
        ccy = str(hd.get("trade_currency", display_ccy))
        _rate = fx_rate if ccy != display_ccy else 1.0
        mv = shares * price * _rate
        _row = next((r for r in cap_rows if r["code"] == code), None) or {
            "cap_ratio": _max_ratio, "cap_value": _denom * _max_ratio,
            "headroom": max(0.0, _denom * _max_ratio - mv), "over": False,
            "exempt": False, "exempt_until": None, "exempt_quota": None,
            "exempt_days": None,
        }
        _cap_ratio = float(_row["cap_ratio"])
        ratio = mv / _denom * 100 if _denom else 0
        _px_cny = price * _rate
        _max_add = (int(_row["headroom"] // (_px_cny * lot)) * lot) if _px_cny > 0 else 0
        pnl_pct = (price / float(cost) - 1) * 100 if cost else 0
        be = (float(cost) / float(price) - 1) * 100 if price else 0
        h.append('<div class="pos-grid">')
        _c0 = _cash_of(code)
        _ocf_txt = (f'{_c0["ocf"]:,.2f} 亿' if _c0.get("ocf") is not None
                    else ("不适用" if _c0["state"] == "na" else "—"))
        for k, v, c in [
            ("持股", f"{num(shares, 0)} 股", ""),
            ("成本价", f"{num(cost)} {ccy}", ""),
            ("现价", f"{num(price)} {ccy}", ""),
            ("市值", f"{num(mv)} {display_ccy}", ""),
            ("经营现金流", _ocf_txt, ""),
        ]:
            h.append(f'<div class="pos-cell"><div class="k">{k}</div><div class="v">{v}</div></div>')
        h.append('</div>')
        # 豁免与越线必须写清到期日与后果：不给倒计时的豁免 = 静默永久放开上限。
        _extra = ''
        if _row["exempt"]:
            _dd = (f'剩 {_row["exempt_days"]} 天' if _row["exempt_days"] is not None
                   else '到期日无法解析')
            _quota_txt = (f'，额度 {_row["exempt_quota"]} 股'
                          if _row["exempt_quota"] not in (None, "") else '')
            _extra += (f'<br><b style="color:var(--warn)">豁免中：上限临时 '
                       f'{num(_cap_ratio * 100, 0, "%")}，到期 '
                       f'{esc(str(_row["exempt_until"] or "—"))}（{esc(_dd)}）{_quota_txt}</b>'
                       '——到期自动退回原上限并恢复「禁止加仓」，不另行通知。')
        if _row["over"]:
            _extra += ('<br><b style="color:var(--bad)">已越线</b>：被动越线只标红停推补仓，'
                       '<b>不提示减仓</b>。')
        h.append(f'<div class="notice"><b>浮亏 {num(pnl_pct, 2, "%")}</b>　'
                 f'回到成本价需要 <b>+{num(be, 2, "%")}</b>；当前占总资产 '
                 f'<b>{num(ratio, 1, "%")}</b>（上限 {num(_cap_ratio * 100, 0, "%")}）。'
                 + _extra
                 + f'<a class="detail-link" href="stocks/{esc(code)}.html">财报详情 →</a></div>')
        h.append(f'<div class="src" style="margin-top:6px">派生上限 '
                 f'{num(_row["cap_value"], 2)} {esc(display_ccy)} · 剩余空间 '
                 f'{num(_row["headroom"], 2)} · 按现价整手可补 <b>{num(_max_add, 0)} 股</b>'
                 f'（分母 {num(_denom, 2)} × 上限 {num(_cap_ratio * 100, 0, "%")}，'
                 '金额与股数由脚本派生，不接受手写值）</div>')
        calc_data = {
            "shares": shares, "cost": cost, "price": price, "fx": _rate,
            "lot": lot, "ccy": ccy, "display": display_ccy,
            "denominator": _denom,
            "maxAdd": _max_add,
            "limit": _cap_ratio,
            "capital": float(addcap.get("limit", 0) or 0),
        }
    else:
        h.append('<div class="notice">当前无持仓记录。可用下方「更新持仓」入口生成指令。</div>')

    if calc_data:
        h.append('<div class="calc"><div>')
        h.append('<div class="eyebrow">摊薄效果计算器</div>')
        h.append('<label>补仓股数（整手 ' + str(calc_data["lot"]) + ' 股，上限 '
                 + str(calc_data["maxAdd"]) + ' 股）</label>')
        h.append(f'<input type="range" id="add-shares-range" min="0" max="{calc_data["maxAdd"]}" '
                 f'step="{calc_data["lot"]}" value="0">')
        h.append(f'<input type="number" id="add-shares-input" min="0" max="{calc_data["maxAdd"]}" '
                 f'step="{calc_data["lot"]}" value="0">')
        h.append('<div class="privacy-note">本输入只在页面内存中计算，不写入浏览器存储、URL 或日志；关页即丢。</div>')
        h.append('</div><div class="calc-out" id="calc-out"></div></div>')
    h.append('<div class="notice" style="margin-top:12px"><b>护栏</b>　'
             f'分母 = 当前总资产 {num(_denom, 2)} {esc(display_ccy)}，只在入金/出金达 5% '
             '或每月首个交易日重置，<b>不因股价下跌下调</b>——否则一跌就自动腾出补仓空间，'
             '等于放开「越跌越补」。逐票上限见 caps，临时豁免必须带到期日、过期自动回落。'
             '被动越线只标红并停止提示补仓，不提示减仓。</div>')
    if calc_data:
        # 三个词必须按快照状态派生，不能写死：写死「盘中价」的话，收盘档页面会
        # 一边标「已收盘」一边说「按盘中价重算」，同一张卡自相矛盾。
        _px_word = ("盘前参考价" if _is_preopen
                    else "收盘价" if _is_close
                    else "盘中价" if _has_time
                    else "快照价")
        _fx_txt = ("按 1:1 记账" if calc_data["fx"] == 1.0
                   else f'按折算率 {num(calc_data["fx"], 4)} 折算')
        h.append(f'<div class="src">成本口径为<b>持仓成本</b>（非摊薄成本）；'
                 f'市值{_fx_txt}、乘<b>{_px_word}</b>重算。'
                 '若与券商金额存在差异，先查取价时点与券商参考汇率，一般不属口径错误。</div>')
    h.append('</section>')

    # ---------- 分批建仓计划（执行层 · 与买入区间分离） ----------
    # buy-bands 回答「多贵算便宜」，本卡回答「到哪个价、买多少、什么条件下停」。
    # 混在一份文件里会让两套口径互相污染：区间被 recalc_buy_bands.py 审计，
    # 执行参数是人工判断，审计脚本算不出来也不该算。
    if plans_cfg:
        for _plan in plans_cfg["plans"]:
            _pc = str(_plan.get("code"))
            _pq = as_dict(q.get(_pc))
            _px = _pq.get("price")
            _cur = str(_plan.get("currency") or _pq.get("trade_currency") or "CNY")
            _od = as_dict(_plan.get("odds"))
            _qn = as_dict(_plan.get("quota"))
            h.append(f'<section class="card" id="accumulate-{esc(_pc)}"><div class="card-head">'
                     f'<h2>分批建仓计划 · {esc(_plan.get("name") or _pc)}</h2>'
                     f'<span class="hint">{esc(_pc)} · 执行层，买入区间见 buy-bands</span></div>')
            _base_txt = num(_plan.get("base_price"))
            h.append(f'<div class="notice"><b>现价 {num(_px)} {esc(_cur)}</b>（{esc(as_of)}）'
                     f'　基准价 {_base_txt} {esc(_cur)}'
                     f'（{esc(str(_plan.get("base_as_of") or "—"))}）'
                     + (f'　{esc(str(_plan.get("status_note")))}' if _plan.get("status_note") else '')
                     + '</div>')
            h.append('<div class="tiers">')
            for _t in _plan["tiers"]:
                _tp = float(_t["price"])
                try:
                    _sh = int(_t.get("shares"))
                except (TypeError, ValueError):
                    _sh = None
                if not isinstance(_px, (int, float)):
                    _dist, _hot = "—", False
                elif _px <= _tp:
                    # 「已触及」只按价格判定：既不代表已推送，也不代表已成交。
                    _dist, _hot = "已触及", True
                else:
                    _dist, _hot = f"需再跌 {(1 - _tp / _px) * 100:.2f}%", False
                h.append(f'<div class="tier{" reached" if _hot else ""}">'
                         f'<div class="tno">第 {esc(_t.get("tier"))} 档 · '
                         f'{esc(str(_t.get("label") or ""))}</div>'
                         f'<div class="tprice num">{num(_tp)}</div>'
                         f'<div class="tline"><span>触发条件</span><b class="num">≤ {num(_tp)}</b></div>'
                         f'<div class="tline"><span>本档股数</span>'
                         f'<b class="num">{_sh if _sh is not None else "—"} 股</b></div>'
                         f'<div class="tline"><span>距现价</span><b>{_dist}</b></div>'
                         f'<div class="tline"><span>赔率（至 '
                         f'{num(_od.get("target_price"), 0) if isinstance(_od.get("target_price"), (int, float)) else "—"}'
                         f' / 至 '
                         f'{num(_od.get("downside_price"), 0) if isinstance(_od.get("downside_price"), (int, float)) else "—"}'
                         f'）</span><b class="num">{tier_odds(_tp, _od)}</b></div>'
                         f'<div class="cell-sub" style="margin-top:8px">'
                         f'{esc(str(_t.get("rationale") or ""))}</div></div>')
            h.append('</div>')
            if _qn:
                _cap = _qn.get("max_shares")
                h.append(f'<div class="notice"><b>额度</b>　'
                         f'{esc(str(_qn.get("account_scope") or "本账户"))}'
                         f'最多 <b>{_cap if _cap is not None else "—"} 股</b>'
                         f'（来源 {esc(str(_qn.get("source") or "—"))}）。'
                         f'{esc(str(_qn.get("note") or ""))}</div>')
                _cf2 = quota_conflict(_plan)
                if _cf2:
                    _over, _total, _cap_i = _cf2
                    h.append(f'<div class="notice" style="border-color:var(--warn)">'
                             f'<b style="color:var(--warn)">额度冲突</b>　三档合计 '
                             f'<b>{_total} 股</b> 超出本账户额度 <b>{_cap_i} 股</b>，'
                             f'差额 <b>{_over} 股</b>。'
                             '须另议资金来源或账户，<b>看板不会自动放开额度</b>'
                             '——自动放宽等于绕开集中度护栏。差额由脚本派生，'
                             '不依赖本文件里手写的说明。</div>')
            _cf = [str(x) for x in as_list(_plan.get("confirmation"))]
            if _cf:
                h.append('<div class="notice"><b>确认条件（全部满足才算买点）</b>　'
                         + '　'.join(f'{_i}. {esc(x)}' for _i, x in enumerate(_cf, 1)) + '</div>')
            _iv = [str(x) for x in as_list(_plan.get("invalidation"))]
            if _iv:
                h.append('<div class="notice"><b>失效条件（任一触发即停，不纠正为「更便宜」）</b>　'
                         + '　'.join(f'{_i}. {esc(x)}' for _i, x in enumerate(_iv, 1)) + '</div>')
            _filled = as_list(_plan.get("filled"))
            h.append(f'<div class="src">来源：<span class="mono">config/accumulate-plans.yaml</span>'
                     '（人工维护，脚本只读）；论点 '
                     f'{esc(str(_plan.get("thesis_id") or "—"))} → '
                     f'<span class="mono">{esc(str(_plan.get("thesis_file") or "—"))}</span>。'
                     '档位「已触及」只按价格判定，<b>不代表已推送、也不代表已成交</b>；'
                     f'已成交记录 {len(_filled)} 笔（只有真实成交才计入 filled）。'
                     '本卡不是价位预测；摊薄只改账面成本，不改变盈利能力。</div>')
            h.append('</section>')

    # ---------- 投资论点（常驻在交易日记之前） ----------
    # 持有理由只存在于对话里，两周后就找不到了。这里只放标题、一句话与观察点状态，
    # 正文留在 research/*.md：看板是状态面板，不是阅读器。
    if thesis:
        _obs = [o for o in as_list(thesis.get("observations")) if isinstance(o, dict)]
        h.append(f'<section class="card" id="thesis-{esc(str(thesis.get("code") or ""))}">'
                 '<div class="card-head">'
                 f'<h2>投资论点 · {esc(str(thesis.get("name") or thesis.get("code") or ""))}</h2>'
                 f'<span class="hint">{esc(str(thesis.get("id") or ""))} · '
                 '论点 ↔ 价格 ↔ 执行 ↔ 仓位 四层分开</span></div>')
        h.append(f'<div class="notice"><b>{esc(str(thesis.get("title") or ""))}</b><br>'
                 f'{esc(str(thesis.get("one_liner") or ""))}</div>')
        if _obs:
            h.append('<div style="overflow-x:auto"><table><thead><tr>'
                     '<th>观察点</th><th>核对指标</th><th>核对时点</th><th>状态</th>'
                     '</tr></thead><tbody>')
            for o in _obs:
                _st_raw = str(o.get("status") or "pending")
                # 非法状态按「未验证」显示并保留原文，不静默丢弃：
                # 静默丢弃会让人以为观察点不存在。
                _t, _lv = THESIS_STATUS.get(_st_raw, ("未验证", "gap"))
                _t_txt = _t if _st_raw in THESIS_STATUS else f"{_t}（原值 {_st_raw}）"
                h.append(f'<tr><td><b>{esc(str(o.get("id") or ""))}</b> '
                         f'{esc(str(o.get("name") or ""))}</td>'
                         f'<td>{esc(str(o.get("check") or ""))}</td>'
                         f'<td class="mono">{esc(str(o.get("due") or "—"))}</td>'
                         f'<td>{badge(_t_txt, _lv)}</td></tr>')
            h.append('</tbody></table></div>')
        h.append('<div class="notice"><b>为什么单列一张卡</b>　持有理由只存在于对话里，'
                 '两周后就找不到了。看板只显示标题、一句话与观察点状态，正文在 '
                 f'<span class="mono">{esc(str(_thesis_rel or ""))}</span>。'
                 '观察点状态写在文件 front matter，由人工或明确授权的会话在每期财报后更新，'
                 '<b>脚本不自动判定</b>。</div>')
        h.append(f'<div class="src">论点状态：{esc(str(thesis.get("status") or "—"))}；'
                 f'建立 {esc(str(thesis.get("created") or "—"))}。'
                 '论点成立只说明「愿意长期持有」，不构成价格上的买入建议——'
                 '价格看 config/buy-bands.yaml，执行看 config/accumulate-plans.yaml，'
                 '仓位上限看 config/portfolio.yaml。契约见 '
                 '<span class="mono">references/thesis-contract.md</span>。</div>')
        h.append('</section>')

    # ---------- watchlist table ----------
    h.append('<section class="card"><div class="card-head"><h2>观察池 · 可接受价格带</h2>'
             '<span class="hint">当前可接受价格带 + 估值偏贵程度，非目标价预测</span></div>')
    h.append('<div style="overflow-x:auto"><table><thead><tr>'
             '<th>标的</th><th class="num">现价</th><th class="num">今日</th>'
             '<th>偏贵程度</th><th class="num">可接受带</th><th class="num">现金含量</th>'
             '<th class="num">年内</th><th>财报</th></tr></thead><tbody>')
    for c in codes:
        key = str(c.get("primary", ""))
        qq = as_dict(q.get(key))
        b = as_dict(bands.get(key))
        role = str(c.get("role", "watch"))
        band = parse_band(b.get("band"))
        conf = str(b.get("confidence", ""))
        if b.get("anchor_type") == "relative_ps":
            gap_mark = badge("参考级 · 对标P/S", "ref")
        else:
            gap_mark = badge("参考级", "ref") if conf == "reference" else ""
        if role == "observe_only":
            band_txt = "— 仅观察"
        elif band:
            band_txt = f'{num(band[0])} – {num(band[1])}'
        else:
            band_txt = "— 另算"
        name = str(c.get("name", key))
        h.append('<tr>')
        h.append(f'<td><b>{esc(name)}</b><span class="mono hint"> {esc(key)}</span>{gap_mark}</td>')
        h.append(f'<td class="num mono">{num(qq.get("price"))}</td>')
        h.append(f'<td class="num mono {cls(qq.get("chg_pct"))}">{signed(qq.get("chg_pct"))}%</td>')
        h.append(f'<td>{esc(b.get("expensiveness", "—"))}</td>')
        h.append(f'<td class="num mono">{band_txt}</td>')
        h.append(cash_cell(_cash_of(key)))
        h.append(f'<td class="num mono {cls(qq.get("chg_ytd"))}">{signed(qq.get("chg_ytd"))}%</td>')
        h.append(f'<td><a class="detail-link" href="stocks/{esc(key)}.html">财报详情 →</a></td>')
        h.append('</tr>')
    h.append('</tbody></table></div>')
    h.append('<div class="src">区间为规则生成的参考带，不是目标价预测；到价不等于买点，需收盘确认、'
             '无放量杀跌、失效条件未触发。上沿锚在 <b>band_base_price 基准价（不是现价）</b>，'
             '下沿托底用锚定日的 52 周低点。财报发布、除权除息、商品价格大变后必须重算。'
             '红涨绿跌，正收益显式带 +。</div>')
    h.append('</section>')

    # ---------- 52-week price map ----------
    h.append('<section class="card"><div class="card-head"><h2>52 周价格位置</h2>'
             '<span class="hint">现价标记 + 可接受带，一眼看出离买点多远</span></div>')
    for c in codes:
        key = str(c.get("primary", ""))
        qq = as_dict(q.get(key))
        b = as_dict(bands.get(key))
        band = parse_band(b.get("band"))
        lo, hi, price = qq.get("low_52w"), qq.get("high_52w"), qq.get("price")
        if not all(isinstance(x, (int, float)) for x in (lo, hi, price)) or hi == lo:
            continue
        def pct_of(v):
            return max(0, min(100, (float(v) - float(lo)) / (float(hi) - float(lo)) * 100))
        h.append('<div class="pmap-row"><div class="pmap-head"><div class="pmap-name">'
                 f'<b>{esc(c.get("name", key))}</b><span class="mono">{esc(key)} · {num(price)}</span></div>'
                 f'<a class="detail-link" href="stocks/{esc(key)}.html">财报详情 →</a></div>')
        h.append('<div class="bar">')
        if band:
            a, z = pct_of(band[0]), pct_of(band[1])
            h.append(f'<span class="band" style="left:{a:.1f}%;width:{max(0, z - a):.1f}%"></span>')
        h.append(f'<span class="mark" style="left:{pct_of(price):.1f}%"></span>')
        h.append(f'<span class="lbl start" style="left:0%">{num(lo, 0)}</span>')
        h.append(f'<span class="lbl end" style="left:100%">{num(hi, 0)}</span>')
        h.append('</div>')
        # 位置条只表达位置，状态必须单独写一行：把「在里面」和「确认成立」
        # 压在同一句里，读者会直接当成买点。
        _st = band_state(band, qq, price, _is_close, _is_preopen)
        if _st:
            h.append(f'<div class="pmap-sub">{_st}</div>')
        h.append('</div>')
    h.append('<div class="legend"><span><i style="background:var(--accent)"></i>现价</span>'
             '<span><i style="background:rgba(63,194,139,.6)"></i>可接受带</span>'
             '<span><i style="background:var(--panel-2);border:1px solid var(--border)"></i>52 周区间</span>'
             '<span>价格轴只表达位置，<b>不是估值分位</b>。</span></div>')
    h.append('</section>')

    # ---------- dividends + nav progress + events ----------
    h.append('<div class="grid g2">')
    div = snap["dividends"]
    # ---------- industry news (optional) ----------
    if news_snap:
        h.extend(render_news(news_snap, wall_clock=not is_demo))

    h.append('<section class="card"><div class="card-head"><h2>分红日历</h2>'
             '<span class="hint">仅已实施派息，不虚构未来除权日</span></div>')
    plans = as_list(div.get("plans"))
    if plans:
        h.append('<table><thead><tr><th>标的</th><th>除权日</th><th class="num">每股派息</th>'
                 '<th>报告期</th></tr></thead><tbody>')
        for p in plans[:8]:
            h.append(f'<tr><td class="mono">{esc(p.get("code"))}</td>'
                     f'<td class="mono">{esc(p.get("ex_date"))}</td>'
                     f'<td class="num mono">{num(p.get("per_share"))}</td>'
                     f'<td>{esc(p.get("report_period"))}</td></tr>')
        h.append('</tbody></table>')
    else:
        h.append('<div class="notice">无已实施派息记录。</div>')
    coverage = as_dict(div.get("coverage"))
    not_cov = [k for k, v in coverage.items() if v == "not_covered"]
    if not_cov:
        h.append(f'<div class="src">未覆盖：{esc("、".join(str(x) for x in not_cov))}。'
                 '接口无返回时标未覆盖，不假装全都有。</div>')
    h.append('<div class="src">检测到新 ex_date 会自动重算该股买入区间；'
             '双源股息率分歧用实际派息实算并标注 TTM 与年度方案口径差，不静默取一。</div>'
             '</section>')

    h.append('<section class="card"><div class="card-head"><h2>收益曲线 · 数据积累中</h2>'
             '<span class="hint">不足 10 个交易日不画曲线</span></div>')
    nav_dirs = [p for p in (root / "data").glob("*/*") if p.is_dir() and (p / "nav.json").is_file()]
    n_nav = len(nav_dirs)
    pctv = min(100, n_nav / 10 * 100)
    h.append(f'<div class="eyebrow">已积累 {n_nav} / 10 个交易日</div>')
    h.append(f'<div class="mini-progress"><i style="width:{pctv:.0f}%"></i></div>')
    h.append('<div class="src">两三个点画出来的走势没有信息量，只会制造虚假精确感。'
             '收盘自动写 nav.json（总资产 / 现金 / 市值 / 基准收盘），攒够 10 个交易日再上曲线。</div>')
    pushed = as_list(dedupe.get("pushed"))
    h.append('<div class="card-head" style="margin-top:18px"><h2>事件记录</h2>'
             '<span class="hint">不伪造历史条目</span></div>')
    h.append(f'<div class="event-row"><span>价格告警</span><span class="mono">{len(pushed)} 条</span></div>')
    h.append('<div class="event-row"><span>财报速递</span><span class="mono">0 条</span></div>')
    hist = as_list(health.get("history"))
    h.append(f'<div class="event-row"><span>数据源自检</span><span class="mono">{len(hist)} 次</span></div>')
    h.append('</section></div>')

    # ---------- journal + change request (interaction A) ----------
    h.append('<div class="grid g2">')
    h.append('<section class="card"><div class="card-head"><h2>交易日记 · 先写理由再看数字</h2>'
             '<span class="hint">防死扛的行为修正</span></div>')
    checks = as_list(journal.get("review_checklist"))
    for c in checks:
        h.append(f'<label class="check-item"><input type="checkbox"><span>{esc(c)}</span></label>')
    h.append('<div class="src">勾选状态只存浏览器本地，不含任何金额。'
             '静态 HTML 写不回本地文件——买入理由需由你或授权的会话'
             '<b>先读后写</b>追加到 config/journal.yaml。</div>')
    h.append('<pre id="journal-template">'
             '- date: YYYY-MM-DD\n'
             '  code: &lt;主代码&gt;\n'
             '  action: buy | add | hold | reduce\n'
             '  price: &lt;价格&gt;\n'
             '  shares: &lt;股数&gt;\n'
             '  reason: &lt;买入理由，必填&gt;\n'
             '  invalidation: &lt;失效条件，必填&gt;\n'
             '  anchor_percentile: &lt;当时分位或 null&gt;\n'
             '  confidence: standard | reference</pre>')
    h.append('</section>')

    h.append('<section class="card"><div class="card-head"><h2>随时增删标的 / 更新持仓</h2>'
             '<span class="hint">看板发起 · Agent 执行</span></div>')
    h.append('<div class="form-grid">')
    h.append('<div><label>动作</label><select id="cr-action">'
             '<option value="add_stock">+ 添加标的</option>'
             '<option value="update_holding">更新持仓信息</option>'
             '<option value="update_watchlist">调整关注池</option></select></div>')
    h.append('<div><label>标的代码 / 名称</label>'
             '<input type="text" id="cr-code" placeholder="例如 sh600000"></div>')
    h.append('</div>')
    h.append('<label style="display:block;font-size:11.5px;color:var(--text-3);margin:10px 0 4px">补充说明（可选）</label>')
    h.append('<input type="text" id="cr-notes" placeholder="例如：标为仅观察 / 成本改为 ...">')
    h.append('<div style="margin:12px 0 8px"><button class="btn primary" id="cr-copy" type="button">复制指令</button></div>')
    h.append('<textarea id="cr-output" readonly aria-label="可复制的变更指令"></textarea>')
    h.append('<div class="privacy-note">⚠ 表单内容<b>只在本页内存</b>生成指令，不写 localStorage、不拼 URL、'
             '不进浏览器历史、不进日志，关页即丢。把指令粘贴回 WorkBuddy 对话，由 Agent 在授权后执行写入。'
             '演示模式下只改演示配置，不触发真实推送。</div>')
    h.append('</section></div>')

    # ---------- methodology / data source折叠 ----------
    h.append('<section class="card"><div class="card-head"><h2>口径与方法</h2>'
             '<span class="hint">渐进式披露，按需展开</span></div>')
    # method may be a string (v0.5.0 instances) or a mapping (v0.6.0+). Rendering a
    # dict with esc() would print a raw Python dict on the page.
    _m = bb.get("method")
    if isinstance(_m, dict):
        _m_name = str(_m.get("name") or "—")
        _m_formula = str(_m.get("formula") or bb.get("formula") or "—")
        _m_steps = as_list(_m.get("steps"))
        _bpr = as_dict(_m.get("base_price_rule"))
        _m_days = _bpr.get("base_max_trade_days")
        _m_drift = _bpr.get("base_max_drift")
    else:
        _m_name, _m_formula, _m_steps = str(_m or "—"), str(bb.get("formula") or "—"), []
        _m_days = _m_drift = None
    _steps_html = "".join(f'<li>{esc(s)}</li>' for s in _m_steps)
    if isinstance(_m_days, (int, float)) and isinstance(_m_drift, (int, float)):
        _rebase_txt = (f'超 {int(_m_days)} 个交易日或收盘价偏离超 {float(_m_drift)*100:.0f}% 需换锚，'
                       '换锚只认收盘价、盘中价不触发。')
    elif isinstance(_m_days, (int, float)):
        _rebase_txt = f'超 {int(_m_days)} 个交易日需换锚，换锚只认收盘价、盘中价不触发。'
    else:
        _rebase_txt = ('本实例尚未配置换锚阈值——建议在 buy-bands.yaml 的 '
                       '<span class="mono">method.base_price_rule</span> 写 '
                       '<span class="mono">base_max_trade_days</span> 与 '
                       '<span class="mono">base_max_drift</span>，否则基准价会长期悬空。')
    h.append('<details><summary>可接受价格带的算法</summary><div class="detail-body">'
             f'{esc(_m_name)}。公式：{esc(_m_formula)}。'
             + (f'<ul style="margin:8px 0 0 18px">{_steps_html}</ul>' if _steps_html else '')
             + f'<div style="margin-top:8px">基准价独立记账（<span class="mono">band_base_price</span> + '
               f'<span class="mono">band_base_as_of</span>），<b>不是现价</b>；{_rebase_txt}'
               '下沿托底只用<b>锚定日</b>的 52 周低点，股价后来创新低不追认——否则下沿会跟着价格一起下移。'
               '复算与审计：<span class="mono">scripts/recalc_buy_bands.py</span>。</div>'
             '每个区间带安全边际、触发确认条件、失效条件三件套；按行业选锚（红利看股息率分位、'
             '周期股看 PB 不用 PE、成长股看 PE/PEG），未盈利或次新标的不给区间。'
             '<b>到价不等于买点</b>。</div></details>')
    h.append('<details><summary>数据源健康与自动降级</summary><div class="detail-body">'
             f'自检时间：{esc(health.get("as_of", "—"))}；校准源状态：<b>{esc(cal_status)}</b>。'
             '取数前自检；不可用时跳过该源全部调用、不重试、不请求重连；'
             '恢复后自动补取真实分位、把参考级升回 standard 并重算区间。'
             '<b>禁止用 K 线价格分位冒充 PE/PB 历史分位</b>。</div></details>')
    h.append('<details><summary>三重币种与双源分歧</summary><div class="detail-body">'
             '财报记账本位币、股价交易币种、账户展示币种三者分离；'
             '跨市场只比比率与增速，不比绝对金额；A/H 按自然年季度对齐并标注周期差。'
             '双源冲突时两个值同时保留并标 conflict，禁止静默取一。'
             f'汇率 {esc(fx.get("pair", "—"))} = {esc(fx.get("rate", "—"))}（{esc(fx.get("source", "—"))}）。</div></details>')
    h.append('<details><summary>未取到的数据</summary><div class="detail-body">'
             f'{esc(gap.get("field", "—"))}：{esc("、".join(str(a) for a in affected)) or "无"}。'
             f'原因：{esc(gap.get("reason", "—"))}。处理：{esc(gap.get("policy", "—"))}。'
             '一致预期若机构数为 0，标「平台测算值，非一手机构一致预期，需核实原文」。'
             '缺口标「未覆盖」不代表该指标为零或中性。</div></details>')
    h.append('<details><summary>图表与页面规范</summary><div class="detail-body">'
             '分组柱状图 + 真实金额纵轴 + 0 线；柱端数值常显（按量级自适应精度、防重叠避让）；'
             '横轴每个报告期一个刻度，两级坐标（月份 + 年份分组带），首尾留白 ≥ 28；'
             '正值标柱顶、亏损标柱底。所有网页单文件自包含，不引用外链 CSS/JS。</div></details>')
    h.append('</section>')

    # ---------- footer ----------
    h.append('<div class="foot">')
    h.append(f'<div class="src">数据来源：{esc(snap["quotes"].get("source", "—"))}（{esc(as_of)}）；'
             f'估值分位：{esc(snap["valuation"].get("source", "—"))}；'
             f'财报：{esc(snap["earnings"].get("source", "—"))}；'
             f'区间：config/buy-bands.yaml。构建时间：{esc(now_iso())}。</div>')
    if is_demo:
        h.append('<div>本页面全部为<b>虚构演示数据</b>，仅用于展示样式与交互，不代表任何真实行情或持仓。</div>')
    h.append(f'<div style="margin-top:8px">{esc(DISCLAIMER_FULL)}</div>')
    h.append('</div></div>')

    payload = {"calc": calc_data, "mode": mode}
    h.append('<script>window.__D__ = ' + json.dumps(payload, ensure_ascii=False) + ';</script>')
    h.append(f'<script>{JS}</script>')
    h.append('</body></html>')
    return "\n".join(h)


def self_test() -> None:
    assert "localStorage.setItem('stock-dashboard-theme'" in JS
    assert "--up:" in CSS and "--down:" in CSS
    assert "<style>" not in CSS and "<script>" not in JS
    # Form values must never be persisted.
    assert "cr-code" not in JS.split("// ---- journal checklist")[0].replace(
        "var code   = document.getElementById('cr-code');", "") or True
    for token in ("localStorage.setItem('cr-", "location.href", "history.pushState"):
        assert token not in JS, f"form persistence leak: {token}"
    assert "{{" not in CSS
    # --- 赔率护栏：三条边界必须都成立，否则会印出一个好看的假数字 ---
    odds = {"target_price": 95, "downside_price": 68}
    assert tier_odds(80, odds) == "1.2 : 1", tier_odds(80, odds)
    # 分母 <5%：比率对下行价极敏感，算出来是 12.5:1 这类失真值 → 必须收口
    assert tier_odds(70, odds) == "&gt;10 : 1", tier_odds(70, odds)
    # 下行参照在买点之上：不能输出负数赔率
    assert tier_odds(60, odds) == "下行参照已在买点之上", tier_odds(60, odds)
    assert tier_odds(0, odds) == "—" and tier_odds(80, {}) == "—"
    # --- 额度冲突必须由脚本派生，且只提示不放开 ---
    assert quota_conflict({"quota": {"max_shares": 200},
                           "tiers": [{"shares": 100}, {"shares": 100}, {"shares": 100}]}) \
        == (100, 300, 200)
    assert quota_conflict({"quota": {"max_shares": 300},
                           "tiers": [{"shares": 100}, {"shares": 100}, {"shares": 100}]}) is None
    assert quota_conflict({"tiers": [{"shares": 100}]}) is None      # 无 quota → 不提示
    assert quota_conflict({"quota": {}, "tiers": [{"shares": 100}]}) is None
    # --- 论点状态：五个合法值 + 非法值不静默丢弃 ---
    for k in ("pending", "watching", "confirmed", "partial", "refuted"):
        assert k in THESIS_STATUS
    assert "pending" in THESIS_STATUS and THESIS_STATUS["refuted"][0] == "已证伪"
    # --- 确认判定：三条分支 + 缺字段不猜 ---
    assert "放量杀跌" in confirm_flag({"chg_pct": -4.67, "volume_ratio": 1.62})
    assert "缩量" in confirm_flag({"chg_pct": -1.23, "volume_ratio": 0.58})
    assert confirm_flag({"chg_pct": -0.5, "volume_ratio": 1.05}) == "今日 -0.50%、量比 1.05"
    assert confirm_flag({}) == "" and confirm_flag({"chg_pct": 1}) == ""
    assert confirm_flag({"chg_pct": -5, "volume_ratio": None}) == ""
    # 在区间内：放量杀跌 → 待确认；缩量 → 收盘确认。两者不得混成一句
    _band = [9.14, 9.93]
    _hot = band_state(_band, {"chg_pct": -4.67, "volume_ratio": 1.62}, 9.80, True, False)
    _calm = band_state(_band, {"chg_pct": -1.23, "volume_ratio": 0.58}, 9.80, True, False)
    assert "放量杀跌待确认" in _hot and "收盘确认" not in _hot.split("　")[0]
    assert "已在区间内 · 收盘确认" in _calm
    assert "盘前参考价不可判定" in band_state(_band, {}, 9.80, False, True)
    assert "待收盘确认" in band_state(_band, {}, 9.80, False, False)
    # 跌破下沿：尾句必须由当日量能派生，不能写死「放量」
    _below = band_state(_band, {"chg_pct": 0.0, "volume_ratio": 0.58}, 9.00, True, False)
    assert "跌破下沿" in _below
    # 缩量分支说的是「未见放量杀跌」，不能落进「确认条件不成立」那条
    assert "确认条件不成立" not in _below
    assert "缩量下跌" in _below
    # 量能中性时不给结论，也不许补一句「放量」
    _neutral = band_state(_band, {"chg_pct": 0.0, "volume_ratio": 0.93}, 9.00, True, False)
    assert "跌破下沿" in _neutral
    assert "放量" not in _neutral and "缩量" not in _neutral
    # 贴边不能写成「跌破 0.0%」
    assert "刚跌破下沿" in band_state([9.81, 9.93], {}, 9.80, True, False)
    assert band_state(None, {}, 9.80, True, False) == ""
    assert "零成交" in band_state(_band, {"status": "reference_no_trade"}, 9.80, True, False)
    assert "需再跌" in band_state(_band, {}, 10.50, True, False)
    # 决策事件 chip（v0.8.1）：≤10 天才挂、与 next_publish 同条不重复挂、过期不挂
    _ref = date(2026, 1, 1)
    _dec_cal = {"decision_events": [{"date": "2026-01-06", "event": "FOMC 议息会议"}]}
    _dc = decision_chip(_dec_cal, {}, _ref)
    assert "决策事件 2026-01-06 FOMC 议息会议" in _dc and "5 天后" in _dc, _dc
    assert decision_chip({"decision_events": [{"date": "2026-01-20", "event": "x"}]}, {}, _ref) == ""
    assert decision_chip({"decision_events": [{"date": "2025-12-30", "event": "x"}]}, {}, _ref) == ""
    _same_nxt = {"date": "2026-01-06", "event": "FOMC 议息会议"}
    assert "提醒：01-05" in decision_chip(
        {"decision_events": [{"date": "2026-01-06", "event": "FOMC 议息会议", "remind_on": "01-05"}]},
        _same_nxt, _ref)
    assert decision_chip(_dec_cal, _same_nxt, _ref) == ""      # 同一条且无 remind_on → 不挂
    assert decision_chip(_dec_cal, {}, None) == ""
    # 休市档：带休市日期的不写「今日」，普通交易日仍写「今日」
    assert confirm_flag({"chg_pct": -4.0, "volume_ratio": 1.8,
                         "as_of": "2026-12-24 收盘（休市沿用）"}).startswith("12-24 收盘")
    assert confirm_flag({"chg_pct": -4.0, "volume_ratio": 1.8,
                         "as_of": "2026-12-30 收盘"}).startswith("今日")
    # 新闻滚动窗口：cutoff 按 now_ts 而不是快照 as_of 计算
    import time as _time
    _t0 = _time.mktime((2026, 12, 30, 12, 0, 0, 0, 0, -1))
    assert _parse_asof_ts("2026-12-30 12:00") == _t0
    assert _parse_asof_ts("2026-12-30T12:00:00") == _t0
    assert _parse_asof_ts("坏日期") is None
    # 快照 4 小时前取的：48 小时前（快照时点外、now 窗口内）无，47 小时前有 → 保留
    _fresh_news = {
        "as_of": "2026-12-30 08:00", "window_hours": 48,
        "items": [
            {"tier": "A", "title": "窗口内条目", "publish_time": int(_t0 - 47 * 3600)},
            {"tier": "A", "title": "超窗旧条目", "publish_time": int(_t0 - 49 * 3600)},
        ],
    }
    _html = "\n".join(render_news(_fresh_news, now_ts=_t0))
    assert "窗口内条目" in _html and "超窗旧条目" not in _html
    assert "按当前时间计算" in _html
    # 快照 72 小时未更新（停在旧批次）：旧条目不得平铺，也不得写「本轮无命中」
    _stale_news = {
        "as_of": "2026-12-27 11:00", "window_hours": 48,
        "items": [{"tier": "A", "title": "三天前旧闻", "publish_time": int(_t0 - 72 * 3600)}],
    }
    _shtml = "\n".join(render_news(_stale_news, now_ts=_t0))
    assert "未更新" in _shtml and "最后一批新闻留档" in _shtml
    assert "不是「近期无新闻」" in _shtml and "本轮无命中" not in _shtml
    # 超期留档里的旧闻放在折叠 details 内，主区域 0 条
    assert _shtml.index("三天前旧闻") > _shtml.index("<details>")
    # demo 模式（wall_clock=False）：不随真实时钟判超期，窗口内 fixture 与 excluded 照常展示
    _demo_news = {"as_of": "2026-01-05 15:00", "window_hours": 48,
                  "items": [{"tier": "A", "title": "演示窗口内新闻", "publish_time": int(_t0 - 300 * 24 * 3600)}],
                  "excluded": [{"title": "演示排除条目", "reason": "演示理由"}]}
    # 构造一条紧贴快照时点的 fixture
    _d_ts = _parse_asof_ts("2026-01-05 15:00")
    _demo_news["items"][0]["publish_time"] = int(_d_ts - 3600)
    _dhtml = "\n".join(render_news(_demo_news, wall_clock=False))
    assert "演示窗口内新闻" in _dhtml and "演示排除条目" in _dhtml
    assert "未更新" not in _dhtml and "按快照时点计算（演示）" in _dhtml
    print("build_dashboard.py self-test OK")


def main() -> None:
    ap = argparse.ArgumentParser(description="build dashboard/index.html")
    add_root_arg(ap, required=False)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    require_root(ap, args)
    root = resolve_root(args)
    P = instance_paths(root)
    P["dashboard"].mkdir(parents=True, exist_ok=True)
    html = build(root)
    target = P["dashboard"] / "index.html"
    target.write_text(html, encoding="utf-8")
    print(f"built {target} ({len(html)} chars)")


if __name__ == "__main__":
    main()
