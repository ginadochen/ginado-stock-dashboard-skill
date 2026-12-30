"""Build one self-contained financial-report page per watched ticker.

Reads local data/YYYY-MM/YYYY-MM-DD/earnings.json plus config/peers.yaml.
Outputs dashboard/stocks/<primary-code>.html (fixed path, overwritten).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from common import (
    add_root_arg, require_root, resolve_root, instance_paths, load_yaml, load_json,
    latest_snapshot_with, esc, num, signed, cls, now_iso,
    DISCLAIMER_FULL,
)

CSS = r"""
:root{
  --bg:#0f141c; --panel:#182130; --panel-2:#1d2737; --border:#2a3648;
  --text:#e8eef7; --text-2:#aab8cc; --text-3:#7d8ca3;
  --accent:#5b9cff; --warn:#f0a94b; --bad:#ef6b6b;
  --up:#f0616b; --down:#3fc28b; --ok:#3fc28b;
  --mono:"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
}
html[data-theme="light"]{
  --bg:#f5f7fb; --panel:#fff; --panel-2:#f3f6fb; --border:#dde4ef;
  --text:#1b2433; --text-2:#4c5b70; --text-3:#7a879a;
  --accent:#2f6fd0; --warn:#c07a18; --bad:#d04545;
  --up:#d63a48; --down:#159a6b; --ok:#159a6b;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-size:14px;line-height:1.6;
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1000px;margin:0 auto;padding:24px 20px 60px}
.mono,.num{font-family:var(--mono);font-variant-numeric:tabular-nums}
.num{text-align:right}
.up{color:var(--up)}.down{color:var(--down)}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
h1{font-size:22px;margin:0}h2{font-size:16px;margin:0}h3{font-size:13px;margin:0}
.eyebrow{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--text-3);font-weight:700}
.hint{font-size:12px;color:var(--text-3);font-weight:400}
.src{font-size:11.5px;color:var(--text-3);margin-top:10px;line-height:1.75}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px;flex-wrap:wrap}
.btn{border:1px solid var(--border);background:var(--panel);color:var(--text-2);border-radius:9px;
  padding:7px 12px;font-size:12px;cursor:pointer;font-family:inherit}
.btn:hover{border-color:var(--accent);color:var(--accent)}
.back-link{font-size:12.5px}
.banner{padding:12px 15px;border-radius:11px;border:1px solid #6a5320;
  background:rgba(240,169,75,.12);color:var(--warn);font-size:12.5px;margin-bottom:14px}
.banner b{color:var(--warn)}
.card{background:var(--panel);border:1px solid var(--border);border-radius:14px;
  padding:18px 20px;margin-bottom:15px;box-shadow:0 6px 24px rgba(0,0,0,.18)}
.card-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;
  margin-bottom:14px;flex-wrap:wrap}
.meta{display:flex;gap:9px;flex-wrap:wrap;margin-top:10px}
.chip{font-size:11.5px;padding:4px 10px;border-radius:999px;background:var(--panel-2);
  border:1px solid var(--border);color:var(--text-2)}
.chip.warn{color:var(--warn);border-color:rgba(240,169,75,.4)}
.conclusion{padding:14px 16px;border-radius:11px;background:var(--panel-2);
  border:1px solid var(--border);font-size:13.5px;line-height:1.85}
.conclusion b{color:var(--accent)}
.research-btn{display:inline-flex;align-items:center;gap:7px;font-size:12.5px;font-weight:600;
  padding:7px 12px;border-radius:9px;text-decoration:none;color:var(--accent);
  border:1px solid rgba(91,156,255,.45);background:rgba(91,156,255,.12)}
.research-btn:hover{text-decoration:none;border-color:var(--accent);background:rgba(91,156,255,.2)}
.research-btn .rb-tag{font-family:var(--mono);font-size:9.5px;letter-spacing:.09em;opacity:.7;
  border-left:1px solid rgba(91,156,255,.4);padding-left:7px}
.research-strip{display:flex;align-items:center;gap:11px;flex-wrap:wrap;margin-top:13px;
  padding:11px 14px;border-radius:10px;text-decoration:none;
  border:1px solid rgba(91,156,255,.35);background:rgba(91,156,255,.09)}
.research-strip:hover{text-decoration:none;border-color:var(--accent);background:rgba(91,156,255,.16)}
.research-strip .rs-kicker{font-size:10.5px;letter-spacing:.05em;color:var(--accent);
  font-weight:600;white-space:nowrap}
.research-strip .rs-title{flex:1;min-width:170px;font-size:12.5px;color:var(--text)}
.research-strip .rs-count{font-size:11px;color:var(--text-2);white-space:nowrap}
.research-strip .rs-go{font-size:11.5px;color:var(--accent);white-space:nowrap;
  border-left:1px solid rgba(91,156,255,.3);padding-left:12px}
.rstat{display:inline-block;padding:2px 8px;border-radius:6px;font-size:10.5px;
  border:1px dashed var(--border);background:var(--panel-2);color:var(--text-3);white-space:nowrap}
.rstat.confirmed{color:var(--accent);border-style:solid;border-color:rgba(91,156,255,.4);
  background:rgba(91,156,255,.1)}
.rstat.refuted{color:var(--warn);border-style:solid;border-color:rgba(240,169,75,.4);
  background:rgba(240,169,75,.1)}
.rstat.partial{color:var(--text-2);border-style:dashed}
.rcheck{border-bottom:1px solid var(--border);padding:12px 0 11px}
.rcheck:last-child{border-bottom:0}
.rcheck-head{display:flex;gap:10px;align-items:flex-start}
.rcheck-id{font-family:var(--mono);font-size:11px;color:var(--text-3);min-width:22px;padding-top:3px}
.rcheck-claim{flex:1;font-size:13px;line-height:1.65}
.rcheck-meta{font-size:11px;color:var(--text-3);line-height:1.8;margin-top:5px;padding-left:32px}
.rcheck-meta b{color:var(--text-2);font-weight:500;margin-right:4px}
.rcheck-ev{font-size:11px;color:var(--accent);margin-top:3px;padding-left:32px}
.research-src{font-size:11px;color:var(--text-3);line-height:1.8;margin:12px 0 0}
.research-src b{color:var(--text-2);font-weight:500}
.kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:14px}
.kpi-cell{background:var(--panel-2);border:1px solid var(--border);border-radius:10px;padding:11px 13px}
.kpi-cell .k{font-size:11px;color:var(--text-3)}
.kpi-cell .v{font-family:var(--mono);font-size:18px;font-weight:650;margin-top:2px}
.kpi-cell .s{font-size:11px;color:var(--text-3);margin-top:2px}
@media(max-width:760px){.kpi-grid{grid-template-columns:repeat(2,1fr)}}
select{padding:8px 11px;border-radius:9px;border:1px solid var(--border);
  background:var(--panel-2);color:var(--text);font-family:var(--mono);font-size:13px}
.trend-wrap{background:var(--panel-2);border-radius:12px;padding:14px;margin-top:12px;overflow-x:auto}
.trend-svg{width:100%;min-width:520px;height:auto;display:block}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:11.5px;color:var(--text-3);margin-top:8px}
.legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th{font-size:11px;color:var(--text-3);text-align:left;padding:8px 7px;
  border-bottom:1px solid var(--border);white-space:nowrap}
td{padding:9px 7px;border-bottom:1px solid var(--border)}
tr:last-child td{border-bottom:0}
th.num,td.num{text-align:right}
.notice{padding:11px 13px;border-radius:9px;background:rgba(91,156,255,.08);
  border:1px solid rgba(91,156,255,.28);font-size:12px;color:var(--text-2);margin-top:10px}
.notice.warn{background:rgba(240,169,75,.08);border-color:rgba(240,169,75,.3)}
details{border:1px solid var(--border);border-radius:10px;padding:10px 13px;
  margin-bottom:9px;background:var(--panel-2)}
summary{cursor:pointer;font-size:12.5px;font-weight:600;color:var(--text-2)}
.detail-body{font-size:12px;color:var(--text-2);padding-top:9px;line-height:1.8}
ul{margin:6px 0 0;padding-left:18px}li{margin:3px 0}
.foot{margin-top:24px;padding-top:15px;border-top:1px solid var(--border);
  font-size:11.5px;color:var(--text-3);line-height:1.8}
"""

JS = r"""
(function(){
  var D=window.__D__||{}, P=D.periods||[];
  var root=document.documentElement;
  try{ var t=localStorage.getItem('stock-dashboard-theme'); if(t) root.setAttribute('data-theme',t); }catch(e){}
  var toggle=document.getElementById('theme-toggle');
  if(toggle) toggle.addEventListener('click',function(){
    var n=root.getAttribute('data-theme')==='light'?'dark':'light';
    root.setAttribute('data-theme',n);
    try{localStorage.setItem('stock-dashboard-theme',n);}catch(e){}
  });
  function fmt(v,d){ if(v===null||v===undefined||v==='') return '—';
    return Number(v).toLocaleString(undefined,{minimumFractionDigits:d,maximumFractionDigits:d}); }
  function compact(v){ if(v===null||v===undefined) return '—';
    var a=Math.abs(v);
    if(a>=1000) return Math.round(v).toString();
    if(a>=100) return v.toFixed(1);
    return v.toFixed(2); }
  function tick(v){ var a=Math.abs(v);
    if(a>=1000) return Math.round(v).toString();
    if(a>=100) return v.toFixed(0);
    if(a>=10) return v.toFixed(0);
    return v.toFixed(1); }

  // ---- grouped bars with REAL amounts, y-axis, 0-line, always-on value labels ----
  function renderTrend(idx){
    var svg=document.getElementById('trend-svg'); if(!svg||!P.length) return;
    var chron=P.slice().reverse(), n=chron.length, ci=n-1-idx;
    var W=620,H=224,padL=50,padR=26,padT=24,padB=50,axisY=H-padB;
    var vals=[];
    for(var q=0;q<n;q++){ ['revenue','net_profit'].forEach(function(k){
      var v=chron[q][k]; if(v!==null&&v!==undefined) vals.push(Number(v)); }); }
    var mn=Math.min.apply(null,vals.concat([0])), mx=Math.max.apply(null,vals.concat([0]));
    var span=mx-mn; if(span<=0) span=1;
    var pad=span*0.12; mn-=pad; mx+=pad; span=mx-mn;
    // nice ticks
    var raw=span/5, mag=Math.pow(10,Math.floor(Math.log(raw)/Math.LN10)), norm=raw/mag;
    var step=(norm<=1?1:norm<=2?2:norm<=2.5?2.5:norm<=5?5:10)*mag;
    var ticks=[], t0=Math.ceil(mn/step)*step;
    for(var t=t0;t<=mx+1e-9;t+=step) ticks.push(Math.abs(t)<1e-9?0:t);
    if(!ticks.length) ticks=[0];
    // Bars use a band (slot-center) layout, not a point layout: with
    // i/(n-1) the first and last bar groups spill outside the plot area.
    var gw=(W-padL-padR)/Math.max(1,n);
    function X(i){ return padL+gw*(i+0.5); }
    function Y(v){ return padT+(axisY-padT)*(1-(v-mn)/span); }
    var out=[];
    // y grid + labels
    for(var ti=0;ti<ticks.length;ti++){
      var ty=Y(ticks[ti]);
      out.push('<line x1="'+padL+'" y1="'+ty.toFixed(1)+'" x2="'+(W-padR)+'" y2="'+ty.toFixed(1)+
               '" stroke="var(--border)" stroke-width="'+(ticks[ti]===0?'1.2':'1')+'" opacity="'+(ticks[ti]===0?'1':'0.55')+'"/>');
      out.push('<text x="43" y="'+(ty+2.6).toFixed(1)+'" font-size="7.5" fill="var(--text-3)" text-anchor="end">'+tick(ticks[ti])+'</text>');
    }
    out.push('<text x="8" y="16" font-size="7.5" fill="var(--text-3)">亿元 · '+D.currency+'</text>');
    // selected-period highlight
    var hx=X(ci), half=gw*0.46;
    out.push('<rect x="'+(hx-half).toFixed(1)+'" y="'+padT+'" width="'+(half*2).toFixed(1)+
             '" height="'+(axisY-padT)+'" fill="var(--accent)" opacity="0.09" rx="4"/>');
    // bars + label collection
    var bw=Math.min(20,gw*0.30), gap=3, labels=[];
    for(var j=0;j<n;j++){
      var cx=X(j), p=chron[j], isCur=(j===ci), y0=Y(0), left=cx-bw-gap/2;
      [['revenue','var(--accent)'],['net_profit','var(--warn)']].forEach(function(pair,s){
        var val=p[pair[0]]; if(val===null||val===undefined) return;
        var y1=Y(Number(val)), top=Math.min(y0,y1), hh=Math.max(1.5,Math.abs(y1-y0));
        var bx=left+s*(bw+gap);
        out.push('<rect x="'+bx.toFixed(1)+'" y="'+top.toFixed(1)+'" width="'+bw.toFixed(1)+
                 '" height="'+hh.toFixed(1)+'" rx="2" fill="'+pair[1]+'" opacity="'+(isCur?'1':'0.82')+'"/>');
        var neg=Number(val)<0, bottom=top+hh, txt=compact(Number(val));
        var ly=neg?bottom+9:top-4;
        labels.push({x:bx+bw/2,y:ly,bottom:bottom,t:txt,w:txt.length*4.2,
                     c:pair[1],neg:neg,bold:isCur,inside:false});
      });
    }
    // collision avoidance (vertical offset), clamped inside plot
    labels.sort(function(a,b){return a.y-b.y;});
    for(var a=0;a<labels.length;a++){
      var L=labels[a], hit=null;
      for(var b=0;b<a;b++){
        var M=labels[b];
        if(Math.abs(L.x-M.x)<(L.w+M.w)/2+2 && Math.abs(L.y-M.y)<9){hit=M;break;}
      }
      if(hit) L.y=(hit.y-9.5>=padT+6)?hit.y-9.5:hit.y+9.5;
      if(L.y<padT+6){L.y=padT+6;}
      if(L.y>axisY-3){L.y=Math.max(padT+20,L.bottom-7);L.inside=true;}
    }
    for(var k=0;k<labels.length;k++){
      var Q=labels[k];
      out.push('<text x="'+Q.x.toFixed(1)+'" y="'+Q.y.toFixed(1)+'" font-size="7.5" font-weight="'+
               (Q.bold?'700':'400')+'" fill="'+Q.c+'" text-anchor="middle" stroke="var(--panel-2)" stroke-width="2" '+
               'paint-order="stroke fill">'+Q.t+'</text>');
    }
    // two-level x axis: every period gets a month tick, years grouped below
    for(var m=0;m<n;m++){
      var lx=X(m), mm=chron[m].period.slice(5,7), cur=(m===ci);
      out.push('<line x1="'+lx.toFixed(1)+'" y1="'+axisY+'" x2="'+lx.toFixed(1)+'" y2="'+(axisY+5)+
               '" stroke="var(--border)" stroke-width="1"/>');
      out.push('<text x="'+lx.toFixed(1)+'" y="'+(axisY+17)+'" font-size="8" font-weight="'+(cur?'700':'400')+
               '" fill="'+(cur?'var(--accent)':'var(--text-3)')+'" text-anchor="middle">'+mm+'</text>');
    }
    var groups=[];
    for(var g=0;g<n;g++){
      var yy=chron[g].period.slice(0,4);
      if(!groups.length||groups[groups.length-1].year!==yy) groups.push({year:yy,a:g,b:g});
      else groups[groups.length-1].b=g;
    }
    for(var r=0;r<groups.length;r++){
      var G=groups[r], xa=Math.max(padL,X(G.a)-16), xb=Math.min(W-padR,X(G.b)+16);
      out.push('<line x1="'+xa.toFixed(1)+'" y1="'+(axisY+34)+'" x2="'+xb.toFixed(1)+'" y2="'+(axisY+34)+
               '" stroke="var(--border)" stroke-width="1"/>');
      out.push('<text x="'+((xa+xb)/2).toFixed(1)+'" y="'+(axisY+46)+'" font-size="7.5" fill="var(--text-3)" text-anchor="middle">'+G.year+'</text>');
    }
    // hover is only a precision supplement, never the only way to read values
    for(var z=0;z<n;z++){
      var qx=X(z), p2=chron[z];
      var tip=p2.period+' · 营业收入 '+fmt(p2.revenue,2)+' 亿 '+D.currency+
              ' · 归母净利 '+fmt(p2.net_profit,2)+' 亿 '+D.currency;
      out.push('<rect x="'+(qx-12).toFixed(1)+'" y="'+padT+'" width="24" height="'+(axisY-padT)+
               '" fill="transparent"><title>'+tip+'</title></rect>');
    }
    svg.innerHTML=out.join('');
  }

  // ---- period switch: update KPI cards + chart ----
  function renderPeriod(idx){
    var p=P[idx]; if(!p) return;
    function set(id,v,d,suf){ var el=document.getElementById(id); if(el) el.textContent=fmt(v,d)+(suf||''); }
    set('k-rev',p.revenue,2,''); set('k-np',p.net_profit,2,'');
    set('k-rev-yoy',p.rev_yoy,2,'%'); set('k-np-yoy',p.np_yoy,2,'%');
    set('k-gross',p.gross,2,'%'); set('k-margin',p.net_margin,2,'%');
    set('k-eps',p.eps,2,''); set('k-debt',p.debt,2,'%');
    var yoy=document.getElementById('k-np-yoy');
    if(yoy){ yoy.className='v '+(Number(p.np_yoy)>0?'up':(Number(p.np_yoy)<0?'down':'')); }
    var label=document.getElementById('period-label');
    if(label) label.textContent=p.period+' · 披露 '+(p.publ||'—');
    // 经营现金流：数字与判定文案一起切换。判定规则在构建时已算好并放进 payload，
    // 这里只换文字，不重算 —— 两套实现早晚会分叉。
    function setAmt(id,v){ var el=document.getElementById(id); if(el) el.textContent=(v===null||v===undefined)?'—':fmt(v,2)+' 亿'; }
    function setCash(id){ var el=document.getElementById(id); if(!el) return;
      el.textContent = (p.cash_ratio!==null && p.cash_ratio!==undefined) ? p.cash_ratio.toFixed(2)+'×'
        : (p.cash_state==='不适用' ? '不适用' : '—'); }
    setAmt('k-ocf',p.ocf); setCash('k-cash');
    setAmt('k-ocf-q',p.ocf_q); setCash('k-cash-ratio');
    set('k-ocf-yoy',p.ocf_yoy,2,'%'); set('k-ocf-qyoy',p.ocf_q_yoy,2,'%');
    setAmt('k-ocf-base',p.ocf_q_base);
    var cv=document.getElementById('cash-verdict'); if(cv) cv.innerHTML=p.cash_html||'';
    renderTrend(idx);
  }
  var sel=document.getElementById('period-select');
  if(sel){
    sel.addEventListener('change',function(){ renderPeriod(parseInt(this.value,10)); });
    renderPeriod(0);
  }
})();
"""


def as_list(v):
    return v if isinstance(v, list) else []


def as_dict(v):
    return v if isinstance(v, dict) else {}


# ---------------------------------------------------------------------------
# Optional module: research reconciliation.
#
# This package does NOT generate research reports. It defines the contract
# (see references/research-contract.md), then parses the report's
# "## 待验证命题" table and merges the check state from
# state/research-checks.json into the per-stock page.
#
# Report files live at <root>/reports/YYYY-MM/YYYY-MM-DD-research-<code>.md
# and are NEVER overwritten. Only the check state changes over time, so
# "what did I believe then, was it right?" stays auditable.
# ---------------------------------------------------------------------------

STATUS_LABEL = {"pending": "待观察", "confirmed": "已证实",
                "refuted": "已证伪", "partial": "部分成立"}

# Fixed wording. Only crediting an external community source would mislead:
# the headline financial figures come from the user's own earnings snapshot.
RESEARCH_SOURCE = ("<b>信源分工</b>　研究观点（外部叙事、行业争议）× "
                   "一手资料（公告、监管规则、公开报道）× "
                   "本机财报（本地快照里的营收/净利/毛利率）")

MAG_ICON = ('<svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
            '<circle cx="6.8" cy="6.8" r="4.9" stroke="currentColor" stroke-width="1.6"/>'
            '<path d="M10.4 10.4L14 14" stroke="currentColor" stroke-width="1.6" '
            'stroke-linecap="round"/></svg>')

RESEARCH_ABSENT = ("尚未安排深度研究。只在存在待决的单一问题时才写，"
                   "不为覆盖而覆盖——无报告的标的显式标注，不静默留空。"
                   "格式见 references/research-contract.md。")


def latest_research(root: Path, code: str) -> Path | None:
    """Newest research report for a ticker, or None. Never raises."""
    reports = root / "reports"
    if not reports.is_dir():
        return None
    files = sorted(reports.glob(f"*/*-research-{code}.md"), key=lambda p: p.stem)
    return files[-1] if files else None


def _read_md(md_path: Path) -> str:
    """Reports are hand-written. A stray encoding or permissions error must
    degrade to 'no claims parsed', not take down every per-stock page."""
    try:
        return md_path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as exc:
        print(f"WARN: {md_path} 无法按 UTF-8 读取（{exc.__class__.__name__}），"
              "该报告按「命题缺失」处理", file=sys.stderr)
        return ""


def research_title(md_path: Path) -> str:
    for ln in _read_md(md_path).splitlines():
        if ln.startswith("# "):
            return ln[2:].strip()
    return md_path.stem


def research_href(md_path: Path) -> str:
    """Relative URL from dashboard/stocks/ to reports/YYYY-MM/<name>.html."""
    return f"../../reports/{md_path.parent.name}/{md_path.stem}.html"


def parse_props(md_path: Path) -> list[dict]:
    """Parse the "## 待验证命题" table into [{id, claim, metric, rule}].

    This is the parse contract between this script and the report Markdown.
    A missing section returns [] rather than raising, so one malformed
    report cannot take down every per-stock page.
    """
    lines = _read_md(md_path).splitlines()
    try:
        start = next(i for i, ln in enumerate(lines)
                     if ln.strip().startswith("## ") and "待验证命题" in ln) + 1
    except StopIteration:
        return []
    rows, header_done = [], False
    for ln in lines[start:]:
        s = ln.strip()
        if s.startswith("## "):
            break
        if not s.startswith("|"):
            if rows:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 4:
            continue
        if not header_done:
            header_done = True
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append({"id": cells[0], "claim": cells[1],
                     "metric": cells[2], "rule": cells[3]})
    return rows


def load_checks(root: Path) -> dict:
    """Check state is hand-edited, so a broken file is a normal accident.
    Degrading to 'all pending' keeps the pages buildable; silently returning
    {} would hide the mistake, so it also warns on stderr."""
    path = root / "state" / "research-checks.json"
    if not path.is_file():
        return {}
    try:
        return as_dict(load_json(path).get("checks"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        print(f"WARN: {path} 无法解析（{exc.__class__.__name__}），"
              "本轮按「全部待观察」渲染，请修复该文件", file=sys.stderr)
        return {}


def research_label(checks_all: dict, code: str) -> str:
    """Entry wording comes from data, not code. A package that hard-codes one
    vendor name in its UI would misreport the source for everyone else."""
    raw = as_dict(as_dict(checks_all).get(code)).get("source_label")
    return str(raw).strip() if raw else "深度研究"


def research_card(code: str, res_md: Path | None, checks_all: dict,
                  covered: list[tuple[str, str]]) -> str:
    """Reconciliation card. Report is immutable; only check state moves."""
    label = research_label(checks_all, code)
    h = ['<section class="card"><div class="card-head"><h2>研究结论对账</h2>']
    if res_md is None:
        h.append('<span class="hint">未覆盖</span></div>')
        h.append(f'<div class="research-src">{RESEARCH_ABSENT}</div>')
        if covered:
            h.append('<div class="src">已覆盖：'
                     + "；".join(f"{esc(n)}（{esc(c)}）" for c, n in covered)
                     + '。</div>')
        h.append('</section>')
        return "".join(h)

    props = parse_props(res_md)
    by_id = {i.get("id"): i for i in as_list(as_dict(checks_all.get(code)).get("items"))
             if isinstance(i, dict)}
    href = research_href(res_md)
    h.append(f'<span class="hint">{esc(label)} · {len(props)} 条待验证命题</span></div>')
    h.append('<div class="src" style="margin:0 0 10px">报告原文：'
             f'<a href="{esc(href)}">《{esc(research_title(res_md))}》↗</a>'
             '　·　报告一次性产出、永不改写，本表只更新命题的核对状态。</div>')
    if not props:
        h.append('<div class="src"><b>命题缺失</b>　该报告未包含可解析的「## 待验证命题」小节，'
                 '请按 references/research-contract.md 补齐后重建。</div>')
    else:
        for p in props:
            item = as_dict(by_id.get(p["id"]))
            st = str(item.get("status") or "pending")
            ev = item.get("evidence")
            h.append('<div class="rcheck"><div class="rcheck-head">'
                     f'<span class="rcheck-id">{esc(p["id"])}</span>'
                     f'<span class="rcheck-claim">{esc(p["claim"])}</span>'
                     f'<span class="rstat {esc(st)}">{esc(STATUS_LABEL.get(st, st))}</span></div>')
            h.append('<div class="rcheck-meta">'
                     f'<b>核对指标</b>{esc(p["metric"])}　·　'
                     f'<b>判定条件</b>{esc(p["rule"])}</div>')
            if ev:
                h.append(f'<div class="rcheck-ev">证据：{esc(ev)}</div>')
            h.append('</div>')
    nxt = as_dict(checks_all.get(code)).get("next_check")
    h.append(f'<div class="research-src">{RESEARCH_SOURCE}'
             + (f'<br><b>下次核对</b>　{esc(nxt)}　·　报告不可变、状态可变，每次核对留痕。'
                if nxt else '')
             + '</div>')
    h.append('<div class="src">命题正文唯一来源：报告 Markdown 的「待验证命题」小节；'
             '状态唯一来源：state/research-checks.json（本脚本只读）。核对时点为财报披露后，非实时。</div>')
    h.append('</section>')
    return "".join(h)


def research_strip(res_md: Path, n_props: int, label: str) -> str:
    """First-screen entry. The card sits far down the page; a top bar button
    alone is not enough for something worth reading."""
    return (f'<a class="research-strip" href="{esc(research_href(res_md))}">'
            f'<span class="rs-kicker">{esc(label)}</span>'
            f'<span class="rs-title">{esc(research_title(res_md))}</span>'
            + (f'<span class="rs-count">{n_props} 条待验证命题</span>' if n_props else '')
            + '<span class="rs-go">阅读全文 ↗</span></a>')



def conclusion_block(name, latest, conf, n_periods, reference=False):
    """首屏一句话结论。

    reference=True 表示这句话是被当作**对照**渲染的：人工在
    financials.<code>.conclusion_headline 写了覆盖结论，机械判定降级为小字参照。
    机械判定任何时候都不删除——删掉就没有可审计的基准了，等于用人工判断抹掉规则。
    """
    rev_yoy = latest.get("rev_yoy")
    np_yoy = latest.get("np_yoy")
    direction = "持平"
    try:
        if float(np_yoy) > 3:
            direction = "利润增速高于营收，边际改善"
        elif float(np_yoy) < -3:
            direction = "利润同比下滑，需关注盈利质量与失效条件"
        else:
            direction = "整体持平"
    except (TypeError, ValueError):
        direction = "数据不足，不做方向判定"
    lead = ('<b>机器判定</b>（累计口径自动生成，仅作对照；与上方结论冲突时以人工复核为准）　'
            if reference else '<b>机器判定，需人工确认</b>　')
    wrap = "src" if reference else "conclusion"
    return (
        f'<div class="{wrap}">{lead}{esc(name)} 最新报告期 '
        f'<b>{esc(latest.get("period"))}</b>：营收同比 {signed(rev_yoy)}%、归母净利同比 {signed(np_yoy)}%，'
        f'{esc(direction)}。'
        f'结论基于结构化财务数字与近 {n_periods} 期趋势，'
        '不含管理层措辞与指引的语义对比（未覆盖）。'
        f'当前区间置信度：<b>{esc(conf)}</b>'
        + (" —— 参考级 / 低置信度，需人工确认，不得作为决策依据。" if conf == "reference" else "。")
        + '</div>'
    )


# ---------------------------------------------------------------------------
# Operating cash flow quality
#
# Single source of truth: judgement and wording are decided HERE, per period,
# and shipped to the page as ready-made HTML. The page's JS only swaps the
# string when the period selector changes -- it never re-implements the rules.
# Two implementations of the same rule set always drift apart eventually.
# ---------------------------------------------------------------------------

CASH_TONE = {"健康": "var(--ok)", "偏弱": "var(--warn)", "警示": "var(--bad)"}


def cash_state(p: dict) -> str:
    """经营现金流分档。判定顺序即优先级，勿调整。"""
    ocf, np_ = p.get("ocf"), p.get("net_profit")
    if ocf is None:
        return "未覆盖"
    ratio = (ocf / np_) if (np_ is not None and np_ > 0) else None
    qy = p.get("ocf_q_yoy")
    base = p.get("ocf_q_base")
    base_pos = isinstance(base, (int, float)) and base > 0
    if ocf < 0:
        return "警示"
    if ratio is not None and ratio >= 1 and (qy is None or qy > -30):
        return "健康"
    if (ratio is not None and ratio < 0.7) or (qy is not None and qy <= -50 and base_pos):
        return "偏弱"
    return "不适用" if ratio is None else "中性"


def cash_verdict(p: dict, cur: str) -> str:
    """现金流判定文案（HTML 片段）。只由本函数生成，JS 不重复判定。"""
    p = as_dict(p)
    state = cash_state(p)
    ocf, np_ = p.get("ocf"), p.get("net_profit")
    oq, yoy, qy = p.get("ocf_q"), p.get("ocf_yoy"), p.get("ocf_q_yoy")
    base = p.get("ocf_q_base")
    tone = CASH_TONE.get(state, "var(--text-2)")
    if state == "未覆盖":
        return ('<b>现金流判定 · 未覆盖</b>　该期经营现金流未取到结构化数据，不做推断：'
                '不填 0、不用净利倒推、不拿相邻期插值。')
    seg = [f'<b>现金流判定 · <span style="color:{tone}">{state}</span></b>　',
           f'经营现金流{"净流出" if ocf < 0 else "净流入"} {abs(ocf):,.2f} 亿 {esc(cur)}（累计口径）']
    if oq is not None:
        seg.append(f'，本期单期 {oq:,.2f} 亿')
    if yoy is not None:
        seg.append(f'，累计同比 {yoy:+.2f}%')
    seg.append("。")
    ratio = (ocf / np_) if (np_ is not None and np_ > 0) else None
    if ratio is not None:
        if ratio >= 1:
            seg.append(f'利润含金量 {ratio:.2f} 倍：每一元账面利润对应 {ratio:.2f} 元经营现金，利润有现金支撑。')
        elif ratio >= 0.7:
            seg.append(f'利润含金量 {ratio:.2f} 倍：略低于 1，多数行业的正常波动区间，不必单独解读。')
        elif ratio >= 0:
            seg.append(f'利润含金量仅 {ratio:.2f} 倍：利润没有同步变成现金，'
                       '需查应收账款、存货与预付款项占用，警惕「账面赚钱、手里没钱」。')
        else:
            seg.append(f'利润含金量为负（{ratio:.2f} 倍）：利润与现金方向相反，属警示信号。')
    elif np_ is not None and np_ <= 0:
        seg.append('归母净利为负，含金量比率无经济含义，标「不适用」；'
                   '此时更该看经营现金流本身能否支撑资本开支与研发投入。')
    if ocf > 0 and oq is not None and oq < 0:
        seg.append('注意：累计仍为正但<b>单期已转负</b>，先排查是否大额预付款、季节性回款或一次性支出。')
    if qy is not None and qy <= -50 and oq is not None:
        seg.append(f'单期同比 {qy:+.2f}%')
        if isinstance(base, (int, float)):
            seg.append(f'（上年同期单期 {base:,.2f} 亿）')
        seg.append('：单季现金创造能力显著收缩，这比利润同比更早反映经营变化，是最该追的变量。')
    return "".join(seg)


def ocf_chart(periods: list, cur: str) -> str:
    """单期经营现金流柱状图（静态 SVG）：正数一色、负数另一色、零线加粗。

    只画 `ocf_q` 可推导的期次；无法拆分（缺同年上期）的期次标「—」留白，
    不把累计值画成单期。
    """
    chron = list(periods)
    vals = [p.get("ocf_q") for p in chron]
    known = [float(v) for v in vals if isinstance(v, (int, float))]
    if not known:
        return ""
    W, H, padL, padR, padT, padB = 620, 200, 56, 18, 22, 46
    axisY = H - padB
    plotW, plotH = W - padL - padR, axisY - padT
    n = len(chron)
    gw = plotW / max(1, n)
    lo, hi = min(0.0, min(known)), max(0.0, max(known))
    span = (hi - lo) or 1.0
    raw = span / 4
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    q = raw / mag
    step = (1 if q <= 1 else 2 if q <= 2 else 2.5 if q <= 2.5 else 5 if q <= 5 else 10) * mag

    def Y(v):
        return axisY - (v - lo) / span * plotH

    out = [f'<svg viewBox="0 0 {W} {H}" class="trend-svg" role="img" '
           f'aria-label="近 {n} 期单期经营现金流（亿元 · {cur}）">']
    t = lo
    while t <= hi + 1e-9:
        ty = Y(t)
        zero = abs(t) < 1e-9
        out.append(f'<line x1="{padL}" y1="{ty:.1f}" x2="{W - padR}" y2="{ty:.1f}" '
                   f'stroke="var(--border)" stroke-width="{1.2 if zero else 0.7}" '
                   f'opacity="{1 if zero else 0.5}"/>')
        out.append(f'<text x="{padL - 7}" y="{ty + 2.7:.1f}" font-size="7.5" '
                   f'fill="var(--text-3)" text-anchor="end">{t:,.0f}</text>')
        t += step
    out.append(f'<text x="{padL}" y="12" font-size="7.5" fill="var(--text-3)">亿元 {cur}</text>')
    bw = min(26, gw * 0.44)
    prev_year = ""
    for i, p in enumerate(chron):
        cx = padL + gw * (i + 0.5)
        v = p.get("ocf_q")
        mon, year = p["period"][5:7], p["period"][:4]
        out.append(f'<text x="{cx:.1f}" y="{axisY + 16:.1f}" font-size="8" '
                   f'fill="var(--text-3)" text-anchor="middle">{mon}</text>')
        if year != prev_year:
            # 跨年处补年份，避免 8 根柱子分不清哪根属于哪一年
            out.append(f'<text x="{cx:.1f}" y="{axisY + 32:.1f}" font-size="8" '
                       f'fill="var(--text-2)" text-anchor="middle">{year}</text>')
            prev_year = year
        if not isinstance(v, (int, float)):
            out.append(f'<text x="{cx:.1f}" y="{axisY - 6:.1f}" font-size="7" '
                       f'fill="var(--text-3)" text-anchor="middle">—</text>')
            continue
        y0, y1 = Y(0), Y(v)
        top, hgt = min(y0, y1), max(2.0, abs(y1 - y0))
        color = "var(--accent)" if v >= 0 else "var(--warn)"
        out.append(f'<rect x="{cx - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" '
                   f'height="{hgt:.1f}" rx="2" fill="{color}" opacity="0.88"/>')
        txt = f'{v:,.0f}' if abs(v) >= 100 else f'{v:.2f}'
        ly = top - 4 if v >= 0 else top + hgt + 9
        out.append(f'<text x="{cx:.1f}" y="{ly:.1f}" font-size="7.5" font-weight="600" '
                   f'fill="{color}" text-anchor="middle" stroke="var(--panel-2)" '
                   f'stroke-width="2" paint-order="stroke fill">{txt}</text>')
        out.append(f'<rect x="{cx - gw / 2:.1f}" y="{padT}" width="{gw:.1f}" height="{plotH}" '
                   f'fill="transparent"><title>{p["period"]} · {esc(str(p.get("type", "")))} · '
                   f'单期经营现金流 {v:,.2f} 亿 {cur}</title></rect>')
    out.append('</svg>')
    return "".join(out)


def build_page(root: Path, code: str, name: str, info: dict, earnings: dict,
               peers_cfg: dict, valuation: dict, bands: dict, mode: str,
               res_md: Path | None = None, checks_all: dict | None = None,
               covered: list[tuple[str, str]] | None = None) -> str:
    periods = as_list(info.get("periods"))
    if not periods:
        return ""
    # Snapshots are stored oldest -> newest. The newest period is the LAST item.
    # JS payload is reversed (newest first) so selector index 0 == newest.
    newest = periods[-1]
    currency = str(info.get("currency", "CNY"))
    fin_ccy_note = (
        "财报记账本位币与股价交易币种分离；本页金额单位：亿元（本币）。"
        "跨市场只比比率与增速，不比绝对金额。"
    )
    vsnap = as_dict(earnings.get("valuation_snapshot")).get(code, {})
    conf = str(vsnap.get("confidence") or as_dict(bands.get(code)).get("confidence") or "standard")
    peer_rows = as_list(as_dict(earnings.get("peers")).get(code))
    anns = as_list(as_dict(earnings.get("announcements")).get(code))
    reaction = as_dict(as_dict(earnings.get("price_reaction")).get(code))
    band = as_dict(bands.get(code))
    limitations = as_list(earnings.get("limitations"))
    is_demo = mode != "live"

    # JS payload: reverse chronological (newest first) for the selector.
    # 每期连判定文案一起预算好 —— 页面只切 innerHTML，不重算规则。
    js_periods = []
    for p in reversed(periods):
        pp = dict(p)
        pp["cash_state"] = cash_state(p)
        pp["cash_html"] = cash_verdict(p, currency)
        _np = p.get("net_profit")
        pp["cash_ratio"] = (round(p["ocf"] / _np, 2)
                            if (p.get("ocf") is not None
                                and isinstance(_np, (int, float)) and _np > 0) else None)
        js_periods.append(pp)
    payload = {"periods": js_periods, "currency": currency, "code": code}

    h = []
    h.append('<!DOCTYPE html><html lang="zh-CN" data-theme="dark"><head><meta charset="utf-8">')
    h.append('<meta name="viewport" content="width=device-width,initial-scale=1">')
    h.append(f'<title>{esc(name)} · 财报详情</title><style>{CSS}</style></head><body><div class="wrap">')
    h.append('<div class="top"><div><a class="back-link" href="../index.html" '
             'onclick="if(document.referrer && document.referrer.indexOf(\'index.html\')>=0)'
             '{history.back();return false;}">← 返回看板</a></div>'
             '<div style="display:flex;gap:9px;align-items:center">')
    if res_md is not None:
        h.append(f'<a class="research-btn" href="{esc(research_href(res_md))}">'
                 f'{MAG_ICON}<span>{esc(research_label(checks_all or {}, code))}</span>'
                 '<span class="rb-tag">REPORT</span></a>')
    h.append('<button class="btn" id="theme-toggle" type="button">☀ 浅色 / 深色</button></div></div>')
    if is_demo:
        h.append('<div class="banner"><b>DEMO · 演示数据</b>　本页所有财务数字、行情与公告均为'
                 '<b>完全虚构</b>的示例值，与任何真实公司财报无关。</div>')

    h.append(f'<section class="card"><h1>{esc(name)} <span class="hint mono">{esc(code)}</span></h1>')
    h.append('<div class="meta">')
    h.append(f'<span class="chip">最新报告期 {esc(newest.get("period"))}</span>')
    h.append(f'<span class="chip">实际披露 {esc(newest.get("publ"))}</span>')
    h.append(f'<span class="chip">财报币种 {esc(currency)}</span>')
    h.append(f'<span class="chip">数据时点 {esc(earnings.get("as_of"))}</span>')
    h.append(f'<span class="chip">行情时点 {esc(earnings.get("quote_as_of"))}</span>')
    h.append(f'<span class="chip {"warn" if conf == "reference" else ""}">置信度 {esc(conf)}</span>')
    h.append(f'<span class="chip">共 {len(periods)} 期</span>')
    h.append('</div>')
    h.append(f'<div class="src">{esc(fin_ccy_note)} {esc(info.get("period_note", ""))} '
             '财报数字是各报告期历史值，行情估值是快照时点值，两者分别标注，不把盘中价当收盘价。</div>')
    h.append('</section>')

    h.append('<section class="card"><div class="card-head"><h2>一句话结论</h2>'
             '<span class="hint">规则生成，非投资建议</span></div>')
    # 累计口径的机械判定会把「前三季由盈转亏、但最新单季大幅改善」读成「盈利显著恶化」。
    # 允许在 financials.<code> 写 conclusion_headline 覆盖首屏结论，机械判定降级为对照，
    # 既保证规则可审计，又不会被自动文案盖过人工复核。
    _headline = str(as_dict(info).get("conclusion_headline") or "").strip()
    if _headline:
        h.append(f'<div class="conclusion" style="margin:10px 0 6px">{esc(_headline)}</div>')
        h.append(conclusion_block(name, newest, conf, len(periods), reference=True))
    else:
        h.append(conclusion_block(name, newest, conf, len(periods)))
    if res_md is not None:
        h.append(research_strip(res_md, len(parse_props(res_md)),
                                research_label(checks_all or {}, code)))
    h.append('</section>')

    # ---- period switch ----
    h.append(f'<section class="card"><div class="card-head"><h2>报告期切换 · 近 {len(periods)} 期</h2>'
             '<span class="hint">切换即时更新数字卡与柱状图</span></div>')
    h.append('<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">')
    h.append('<select id="period-select">')
    # JS payload is newest-first, so option value i maps to reversed(periods)[i].
    for i, p in enumerate(reversed(periods)):
        h.append(f'<option value="{i}">{esc(p.get("period"))} · {esc(p.get("type"))}</option>')
    h.append('</select>')
    h.append(f'<span class="hint mono" id="period-label">{esc(newest.get("period"))}</span></div>')
    h.append('<div class="kpi-grid">')
    for kid, label, key, suf in [
        ("k-rev", "营业收入", "revenue", " 亿"),
        ("k-np", "归母净利", "net_profit", " 亿"),
        ("k-rev-yoy", "营收同比", "rev_yoy", "%"),
        ("k-np-yoy", "净利同比", "np_yoy", "%"),
    ]:
        v = newest.get(key)
        c = cls(v) if key.endswith("yoy") else ""
        h.append(f'<div class="kpi-cell"><div class="k">{label}</div>'
                 f'<div class="v {c}" id="{kid}">{num(v, 2)}{suf}</div></div>')
    # 经营现金流与含金量：让「利润有没有变成钱」在首屏就能看到，不必翻到专卡
    _r0 = (newest["ocf"] / newest["net_profit"]
           if (newest.get("ocf") is not None and isinstance(newest.get("net_profit"), (int, float))
               and newest["net_profit"] > 0) else None)
    _cash0 = (f'{_r0:.2f}×' if _r0 is not None
              else ("不适用" if cash_state(newest) == "不适用" else "—"))
    h.append('<div class="kpi-cell"><div class="k">经营现金流（累计）</div>'
             f'<div class="v" id="k-ocf">{num(newest.get("ocf"), 2)} 亿</div></div>')
    h.append('<div class="kpi-cell"><div class="k">现金含量</div>'
             f'<div class="v" id="k-cash">{_cash0}</div></div>')
    h.append('</div>')

    h.append('<div class="trend-wrap"><div class="eyebrow" style="margin-bottom:6px">'
             f'近 {len(periods)} 期营收 / 归母净利（亿元 · {esc(currency)}）</div>'
             '<svg id="trend-svg" class="trend-svg" viewBox="0 0 620 224" role="img" '
             'aria-label="营收与归母净利分组柱状图"></svg>'
             '<div class="legend"><span><i style="background:var(--accent)"></i>营业收入</span>'
             '<span><i style="background:var(--warn)"></i>归母净利</span>'
             '<span><i style="background:var(--accent);opacity:.25"></i>当前报告期</span></div>'
             '<div class="src"><b>柱端直接标注金额</b>（按量级自适应精度，悬停仅补充完整日期与 2 位小数原值）；'
             '纵轴为绝对金额（亿元 · 本页财报币种），亏损期柱体向下延伸；'
             '横轴每个刻度对应一个报告期（月份），下方短线按所属年份分组。'
             '净利柱明显矮于营收柱是真实量级差，不是绘图误差；'
             'A 股 CNY 与港股 HKD 不比绝对金额。</div></div>')
    h.append('</section>')

    # ---- 4-layer comparison + quality ----
    h.append('<section class="card"><div class="card-head"><h2>四层对比与盈利质量</h2>'
             '<span class="hint">绝对值优先于百分比</span></div>')
    h.append('<div style="overflow-x:auto"><table><thead><tr><th>层次</th><th>指标</th>'
             '<th>覆盖</th><th class="num">说明</th></tr></thead><tbody>')
    h.append(f'<tr><td><b>同比</b></td><td>营收 / 归母净利</td><td>{len(periods)} 期</td>'
             '<td class="num">数字卡随报告期切换</td></tr>')
    h.append('<tr><td><b>单季同比</b></td><td>rev_yoy_q / np_yoy_q</td><td>已覆盖</td>'
             '<td class="num">见快照字段</td></tr>')
    h.append(f'<tr><td><b>近 {len(periods)} 期趋势</b></td><td>营收 / 归母净利</td><td>{len(periods)} 期</td>'
             '<td class="num">见上方柱状图，可切换报告期</td></tr>')
    h.append('<tr><td><b>管理层措辞 / 指引</b></td><td>公告正文语义对比</td>'
             '<td><b>未覆盖</b></td><td class="num">无结构化字段，不编造</td></tr>')
    h.append('</tbody></table></div>')
    h.append('<div class="kpi-grid" style="margin-top:14px">')
    for label, key, elem_id, suf in [
        ("毛利率", "gross", "k-gross", "%"),
        ("净利率", "net_margin", "k-margin", "%"),
        ("EPS", "eps", "k-eps", ""),
        ("资产负债率", "debt", "k-debt", "%"),
    ]:
        h.append(f'<div class="kpi-cell"><div class="k">{label}</div>'
                 f'<div class="v" id="{elem_id}">{num(newest.get(key), 2)}{suf}</div></div>')
    h.append('</div>')
    h.append('<div class="notice warn">分部结构（按业务 / 按地区）无结构化字段，'
             '标「未覆盖」，不做估算；经营现金流见下一张卡。</div>')
    h.append('</section>')

    # ---- operating cash flow quality ----
    def _amt(v):
        return f'{num(v, 2)} 亿' if isinstance(v, (int, float)) else "—"

    def _pct(v):
        return f'{signed(v)}%' if isinstance(v, (int, float)) else "—"

    h.append('<section class="card"><div class="card-head"><h2>现金流与利润含金量</h2>'
             '<span class="hint">利润是不是真收到了钱</span></div>')
    h.append('<div class="kpi-grid">')
    for _lab, _val, _kid in [
        ("本期单期", _amt(newest.get("ocf_q")), "k-ocf-q"),
        ("利润含金量", f'{_r0:.2f}×' if _r0 is not None else "不适用", "k-cash-ratio"),
        ("累计同比", _pct(newest.get("ocf_yoy")), "k-ocf-yoy"),
        ("单期同比", _pct(newest.get("ocf_q_yoy")), "k-ocf-qyoy"),
        ("上年同期单期", _amt(newest.get("ocf_q_base")), "k-ocf-base"),
    ]:
        h.append(f'<div class="kpi-cell"><div class="k">{_lab}</div>'
                 f'<div class="v" id="{_kid}">{_val}</div></div>')
    h.append('</div>')
    h.append(f'<div class="notice" id="cash-verdict">{cash_verdict(newest, currency)}</div>')
    _ocf_svg = ocf_chart(periods, currency)
    if _ocf_svg:
        h.append('<div class="trend-wrap"><div class="eyebrow" style="margin-bottom:6px">'
                 f'近 {len(periods)} 期单期经营现金流（亿元 · {esc(currency)}）</div>'
                 f'{_ocf_svg}'
                 '<div class="legend"><span><i style="background:var(--accent)"></i>净流入</span>'
                 '<span><i style="background:var(--warn)"></i>净流出</span>'
                 '<span>「—」= 该期无法拆出单期</span></div>'
                 '<div class="src"><b>单期 = 本期累计 − 同财年上一披露期累计</b>；'
                 '财年首期（A 股 Q1 / 港股 H1）取累计本身；缺同年上期的期次标「—」留白，'
                 '<b>不把累计当单期画</b>。港股 HKD 序列按各期汇率折算，'
                 '跨期相减会造出假增长，同比一律以公告原币为准。</div></div>')
    h.append(f'<div class="src">口径来源：{esc(str(info.get("ocf_source") or "未标注"))}。'
             '含金量 = 经营现金流 ÷ 归母净利，分子分母同币种，故该比率可跨市场横比；'
             '归母净利为负时比率无经济含义，标「不适用」。</div>')
    h.append('</section>')

    # ---- valuation linkage ----
    h.append('<section class="card"><div class="card-head"><h2>估值联动与买入区间</h2>'
             '<span class="hint">财报发布 / 除权后必须重算</span></div>')
    h.append('<div style="overflow-x:auto"><table><thead><tr><th>指标</th><th class="num">值</th>'
             '<th>口径</th></tr></thead><tbody>')
    for label, key, suf in [
        ("PE(TTM)", "pe_ttm", ""), ("PB", "pb", ""),
        ("股息率", "dividend_yield", "%"), ("10 年分位", "percentile", "%"),
    ]:
        h.append(f'<tr><td>{label}</td><td class="num mono">{num(vsnap.get(key), 2)}{suf}</td>'
                 '<td class="hint">快照值，带 source/as_of/currency</td></tr>')
    h.append('</tbody></table></div>')
    b = band
    band_val = b.get("band")
    if isinstance(band_val, (list, tuple)) and len(band_val) == 2:
        h.append('<div class="notice"><b>可接受价格带</b>　'
                 f'{num(band_val[0])} – {num(band_val[1])} '
                 f'（{esc(b.get("expensiveness", "—"))}；主锚 {esc(b.get("anchor", "—"))}；'
                 f'置信度 {esc(b.get("confidence", "—"))}）。'
                 f'失效观察：{esc(b.get("invalidation", "—"))}</div>')
        if b.get("anchor_type") == "relative_ps" and isinstance(b.get("relative_ps"), dict):
            rp = b["relative_ps"]
            _cav = as_dict(b.get("anchor_detail")).get("caveat")
            h.append('<div class="notice"><b>对标市销率锚（参考级）</b>　'
                     f'ARR {esc(str(rp.get("target_arr_usd_yi", "—")))} 亿 × '
                     f'P/S {esc(str(rp.get("applied_ps_lower", "—")))}–{esc(str(rp.get("applied_ps_upper", "—")))}x'
                     f' × 汇率 {esc(str(rp.get("usd_hkd", "—")))} ÷ 总股本 '
                     f'{esc(str(rp.get("shares_yi", "—")))} 亿股。'
                     '区间由对标公式固定计算，<b>不随股价涨跌自动平移</b>，也不应由估值分位定期刷新覆盖。'
                     + (f'口径与风险说明：{esc(str(_cav))}' if _cav else '')
                     + '</div>')
    elif b.get("role") == "holding":
        h.append('<div class="notice"><b>持仓标的</b>　走补仓三档与摊薄计算器，'
                 '受分母（当前总资产）、整手、逐票上限与资金上限约束；'
                 '摊薄只改账面成本，不改善盈利能力。</div>')
    else:
        h.append('<div class="notice"><b>不给买入区间</b>　'
                 + esc(b.get("note", "仅观察：无正 PE / 上市不足一年，算合理区间是虚假精确感"))
                 + '。只做观察、事件提醒与仓位上限提示。</div>')
    gap = as_dict(valuation.get("data_gap"))
    if conf == "reference" or code in as_list(gap.get("affected")):
        h.append('<div class="notice warn"><b>参考级</b>　估值分位未覆盖或为平台测算替代锚，'
                 '低置信度、需人工确认。<b>价格位置不等于估值分位</b>，未用 K 线分位冒充。</div>')
    h.append('</section>')

    # ---- peers ----
    h.append('<section class="card"><div class="card-head"><h2>同业横比</h2>'
             '<span class="hint">只比比率与增速，不比绝对金额</span></div>')
    if peer_rows:
        h.append('<div style="overflow-x:auto"><table><thead><tr><th>同业</th><th>代码</th>'
                 '<th class="num">毛利率</th><th class="num">ROE</th><th class="num">PE</th>'
                 '<th class="num">PB</th></tr></thead><tbody>')
        for p in peer_rows:
            h.append(f'<tr><td>{esc(p.get("name"))}</td><td class="mono">{esc(p.get("code"))}</td>'
                     f'<td class="num mono">{num(p.get("gross"))}%</td>'
                     f'<td class="num mono">{num(p.get("roe"))}%</td>'
                     f'<td class="num mono">{num(p.get("pe"))}</td>'
                     f'<td class="num mono">{num(p.get("pb"))}</td></tr>')
        h.append('</tbody></table></div>')
    else:
        h.append('<div class="notice warn">未配置同业标的。同业横比只在同行业内做；'
                 '若观察池里没有同行业对子，应显式补同业或如实写「本层不可用」。</div>')
    h.append(f'<div class="src">{esc(as_dict(peers_cfg).get("comparison_rule", ""))} '
             f'{esc(as_dict(peers_cfg).get("currency_rule", ""))} '
             '同业清单 role: peer_only，不进主清单、不参与价格告警、不给买入区间。</div>')
    h.append('</section>')

    # ---- price reaction + consensus ----
    h.append('<div class="grid" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px">')
    h.append('<section class="card"><div class="card-head"><h2>股价反应校验</h2>'
             '<span class="hint">headline 是否错位</span></div>')
    h.append('<table><thead><tr><th>窗口</th><th class="num">涨跌</th></tr></thead><tbody>')
    for k, label in [("d1", "披露后 1 日"), ("d5", "5 日"), ("d20", "20 日")]:
        v = reaction.get(k)
        h.append(f'<tr><td>{label}</td><td class="num mono {cls(v)}">{signed(v)}%</td></tr>')
    h.append('</tbody></table>')
    h.append(f'<div class="src">{esc(reaction.get("note", ""))} '
             '财报数字与股价反应若方向不一致，需人工复核，不自动下结论。</div></section>')
    h.append('<section class="card"><div class="card-head"><h2>预期差</h2>'
             '<span class="hint">不编造预期值</span></div>')
    cons = as_dict(as_dict(valuation.get("consensus")).get(code))
    if cons and cons.get("institution_count") == 0:
        h.append('<div class="notice warn"><b>无可靠一致预期</b>　'
                 '平台测算值，机构数为 0，非一手机构一致预期，需核实原文。'
                 '本页不做超预期/不及预期的硬判定。</div>')
    elif cons:
        h.append(f'<div class="notice">目标价 {num(cons.get("target_price"))} '
                 f'（机构数 {esc(cons.get("institution_count"))}，置信度 {esc(cons.get("confidence"))}）。'
                 '低置信度数字不做强视觉标记，也不画成价格轴上的买点。</div>')
    else:
        h.append('<div class="notice warn"><b>无可靠一致预期</b>　'
                 '不得用近四季趋势外推后包装成「预期值」。</div>')
    h.append('<div class="src">若有一手预期，实际 vs 预测方向可在此展示；'
             '缺失时如实写「无可靠一致预期」。</div></section>')
    h.append('</div>')

    # ---- research reconciliation (optional module) ----
    h.append(research_card(code, res_md, checks_all or {}, covered or []))

    # ---- announcements + limitations ----
    h.append('<section class="card"><div class="card-head"><h2>公告溯源</h2>'
             '<span class="hint">按时间倒序，精确到秒</span></div>')
    if anns:
        h.append('<div style="overflow-x:auto"><table><thead><tr><th>时间</th><th>标题</th>'
                 '<th>类型</th></tr></thead><tbody>')
        for a in anns:
            title = esc(a.get("title"))
            url = a.get("url")
            if url:
                title = f'<a href="{esc(url)}">{title}</a>'
            h.append(f'<tr><td class="mono hint">{esc(a.get("time"))}</td>'
                     f'<td>{title}</td><td>{esc(a.get("type"))}</td></tr>')
        h.append('</tbody></table></div>')
    else:
        h.append('<div class="notice">无公告记录。</div>')
    h.append('<div class="src">公告按代码取清单做时间增量，不用语义检索（实测会串到别家公司）。'
             '关键数字均标注来源与取数时间。</div>')
    h.append('</section>')

    h.append('<section class="card"><div class="card-head"><h2>口径与限制</h2>'
             '<span class="hint">渐进式披露</span></div>')
    h.append('<details><summary>本页未覆盖的内容</summary><div class="detail-body"><ul>')
    for item in limitations:
        h.append(f'<li>{esc(item)}</li>')
    h.append('</ul></div></details>')
    h.append('<details><summary>三重币种与周期对齐</summary><div class="detail-body">'
             '财报记账本位币、股价交易币种、账户展示币种三者分离；'
             'A 股与港股报告周期不对齐，按自然年季度映射后再比，不用「最新一期」直接横比；'
             '跨市场只比毛利率、增速、ROE、PE/PB 等比率，不比绝对金额。</div></details>')
    h.append('<details><summary>图表规范</summary><div class="detail-body">'
             '分组柱状图使用真实金额与 0 线，亏损向下；柱端数值常显并按量级自适应精度、'
             '逐个防重叠避让；横轴每个报告期一个刻度，两级坐标（月份 + 年份分组带），'
             '首尾留白 ≥ 28；窄屏可横向滚动，不靠缩小字号硬塞；悬停只作精度补充。</div></details>')
    h.append('</section>')

    h.append('<div class="foot">')
    h.append(f'<div class="src">财报快照：{esc(earnings.get("source"))} '
             f'（{esc(earnings.get("as_of"))}）；行情估值：{esc(earnings.get("quote_as_of"))}；'
             f'构建时间：{esc(now_iso())}。固定路径 dashboard/stocks/{esc(code)}.html，覆盖更新不改名。</div>')
    if is_demo:
        h.append('<div>本页面全部为<b>虚构演示数据</b>。</div>')
    h.append(f'<div style="margin-top:8px">{esc(DISCLAIMER_FULL)}</div>')
    h.append('</div></div>')
    h.append('<script>window.__D__ = ' + json.dumps(payload, ensure_ascii=False) + ';</script>')
    h.append(f'<script>{JS}</script></body></html>')
    return "\n".join(h)


def main() -> None:
    ap = argparse.ArgumentParser(description="build per-stock financial report pages")
    add_root_arg(ap, required=False)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        assert "paint-order=\"stroke fill\"" in JS
        assert "j%2" not in JS and "polyline" not in JS
        assert "period.slice(5,7)" in JS
        for token in ("localStorage.setItem('cr-", "location.href", "history.pushState"):
            assert token not in JS, f"persistence leak: {token}"
        print("build_stock_pages.py self-test OK")
        return

    require_root(ap, args)
    root = resolve_root(args)
    P = instance_paths(root)
    inst = load_yaml(P["config"] / "instance.yaml")
    mode = str(inst.get("mode", "demo"))
    wl = load_yaml(P["config"] / "watchlist.yaml")
    bands = as_dict(load_yaml(P["config"] / "buy-bands.yaml").get("bands"))
    peers_cfg = load_yaml(P["config"] / "peers.yaml")
    edir = latest_snapshot_with(root, "earnings.json")
    if edir is None:
        raise SystemExit("no snapshot containing earnings.json")
    earnings = load_json(edir / "earnings.json")
    valuation = load_json(edir / "valuation.json")
    fin = as_dict(earnings.get("financials"))

    P["stocks"].mkdir(parents=True, exist_ok=True)
    name_of = {str(c.get("primary", "")): str(c.get("name", ""))
               for c in as_list(wl.get("codes"))}
    codes = [c for c in name_of if c and c in fin]
    # Optional module: no report file -> the whole block renders as "未覆盖".
    research_map = {c: latest_research(root, c) for c in codes}
    checks_all = load_checks(root)
    covered = [(c, name_of.get(c, c)) for c in codes if research_map.get(c)]

    made = []
    for code in codes:
        html = build_page(root, code, name_of.get(code, code), as_dict(fin[code]),
                          earnings, peers_cfg, valuation, bands, mode,
                          research_map.get(code), checks_all, covered)
        if not html:
            continue
        (P["stocks"] / f"{code}.html").write_text(html, encoding="utf-8")
        made.append(code)
    print(f"built {len(made)} stock pages: {', '.join(made)}")
    if covered:
        print(f"research reports linked: {', '.join(c for c, _ in covered)}")


if __name__ == "__main__":
    main()
