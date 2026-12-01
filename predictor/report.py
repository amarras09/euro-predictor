"""Self-contained, phone-friendly HTML page from the simulation results."""
import json

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Europe 2027-28 predictor</title>
<style>
:root{--bg:#f6f6f4;--surface:#fff;--ink:#191919;--ink2:#666;--line:#e4e4e0;--grid:#efefec;
--ucl:#257de0;--uel:#f47230;--ecl:#00b894;--seq:#257de0;--seqbg:#e3eefb;--warn:#fff4d6}
@media (prefers-color-scheme:dark){:root{--bg:#111;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;
--line:#2c2c2c;--grid:#232323;--ucl:#338ced;--uel:#e76624;--ecl:#00a888;--seq:#338ced;--seqbg:#1d2a3a;--warn:#3a3010}}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--ink)}
header{padding:14px 14px 6px}h1{font-size:19px;margin:0 0 2px}.sub{color:var(--ink2);font-size:12px}
.demo{background:var(--warn);border-radius:8px;padding:8px 10px;margin:8px 0 0;font-size:13px}
nav{position:sticky;top:0;z-index:5;background:var(--bg);display:flex;gap:6px;overflow-x:auto;padding:8px 14px;border-bottom:1px solid var(--line)}
nav button{flex:none;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:999px;padding:6px 12px;font:inherit;cursor:pointer}
nav button.on{background:var(--ink);color:var(--surface);border-color:var(--ink)}
main{padding:12px 14px 40px;max-width:900px;margin:0 auto}section{display:none}section.on{display:block}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px;margin-bottom:12px}
h2{font-size:16px;margin:0 0 4px}h3{font-size:14px;margin:12px 0 6px}.note{color:var(--ink2);font-size:12px;margin:4px 0 8px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th{font-size:11px;font-weight:600;color:var(--ink2);text-align:right;padding:4px 4px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:6px 4px;border-bottom:1px solid var(--grid);text-align:right;white-space:nowrap}
th:nth-child(-n+2),td:nth-child(-n+2){text-align:left}td.team{white-space:normal;max-width:150px}
.tag{display:inline-block;font-size:10px;color:var(--ink2);border:1px solid var(--line);border-radius:4px;padding:0 4px;margin-left:4px}
.pv{display:inline-block;min-width:38px;text-align:right;margin-right:6px}
.bar{position:relative;display:inline-block;width:56px;height:10px;background:var(--grid);border-radius:4px;vertical-align:middle}
.bar i{position:absolute;left:0;top:0;bottom:0;background:var(--seq);border-radius:4px}
.stack{display:flex;gap:2px;height:10px;width:100%;min-width:70px;border-radius:4px;overflow:hidden;background:var(--grid)}
.stack span{display:block;height:100%}
.legend{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--ink2);margin:4px 0 8px}
.legend span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px;background:var(--c)}
select{font:inherit;padding:6px 8px;border-radius:8px;border:1px solid var(--line);background:var(--surface);color:var(--ink);max-width:100%}
tr.click{cursor:pointer}tr.detail td{background:var(--bg);white-space:normal}
.posdist{display:flex;align-items:flex-end;gap:2px;height:64px;margin:4px 0}
.posdist div{flex:1;background:var(--seq);border-radius:3px 3px 0 0;min-height:1px}
.posaxis{display:flex;gap:2px;font-size:9px;color:var(--ink2)}.posaxis span{flex:1;text-align:center}
.pill{display:inline-block;padding:1px 6px;border-radius:999px;font-size:11px;border:1px solid var(--line)}
.scroll{overflow-x:auto}.muted{color:var(--ink2)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
</style></head><body>
<header><h1>Europe 2027-28 predictor</h1>
<div class="sub" id="meta"></div><div id="demo"></div></header>
<nav id="tabs"></nav>
<main>
<section id="t-qual"></section><section id="t-league"></section><section id="t-coef"></section>
<section id="t-euro"></section><section id="t-match"></section><section id="t-how"></section>
</main>
<script>
const D = __DATA__;
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const bar = p => `<span class="pv">${p<0.1?'&lt;0.1':p.toFixed(p>=10?0:1)}%</span><span class="bar" title="${p}%"><i style="width:${Math.min(100,p)}%"></i></span>`;
const f1 = x => (x<0.05&&x>0)?'<0.1':x.toFixed(x>=10?0:1);
const A = Object.fromEntries(D.associations.map(a=>[a.code,a]));
const m = D.meta;
$('#meta').textContent = `Updated ${m.generated||''} · ${m.source} · ${m.sims.toLocaleString()} simulated seasons · ${m.played.toLocaleString()} of ${m.fixtures.toLocaleString()} 2026-27 matches played`;
if ((m.source||'').startsWith('DEMO')) $('#demo').innerHTML = '<div class="demo"><b>Demo data.</b> Fictional clubs and random results, to show the layout. Run the weekly update with an API key for real predictions.</div>';
if (m.missing && m.missing.length) $('#demo').innerHTML += `<div class="demo">Not refreshed this week (API quota): ${m.missing.join(', ')}</div>`;

const TABS=[["qual","2027-28 places"],["league","Leagues"],["coef","Coefficients"],["euro","Europe 26-27"],["match","Matches"],["how","How it works"]];
$('#tabs').innerHTML = TABS.map(([k,l])=>`<button data-t="${k}">${l}</button>`).join('');
function show(k){document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.t===k));
 document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id==='t-'+k)); try{localStorage.setItem('tab',k)}catch(e){}}
$('#tabs').onclick = e => e.target.dataset.t && show(e.target.dataset.t);

// ---------------------------------------------------------------- qualifiers
const allTeams = [];
D.associations.forEach(a => (a.league?a.league.teams:[]).forEach(t => allTeams.push({...t, assoc:a.code, aname:a.name})));
function qualList(src, key, min, title, note){
  const rows = src.filter(t=>t[key]>=min).sort((x,y)=>y[key]-x[key]);
  return `<div class="card"><h2>${title}</h2><div class="note">${note} · ${rows.length} clubs above ${min}%</div><div class="scroll"><table>
  <tr><th>#</th><th>Club</th><th>Chance</th></tr>${rows.slice(0,150).map((t,i)=>`<tr><td class="muted">${i+1}</td><td class="team">${esc(t.name)}<span class="tag">${t.assoc}</span></td><td>${bar(t[key])}</td></tr>`).join('')}</table></div></div>`;
}
$('#t-qual').innerHTML = `<div class="card"><div class="note">Chance each club plays in each 2027-28 competition, from its 2026-27 league finish, cup (simulated unless set), European Performance Spots and the 2026-27 title holders. The number of places per country is already fixed by the coefficient ranking at the end of 2025-26.</div>
 <label>Filter by country: <select id="qf"><option value="">All 55</option>${D.associations.filter(a=>a.league).map(a=>`<option value="${a.code}">${esc(a.name)}</option>`).join('')}</select></label></div><div id="qlists"></div>`;
function drawQual(){
  const f=$('#qf').value; const sub=allTeams.filter(t=>!f||t.assoc===f);
  $('#qlists').innerHTML = `<div class="grid2">`+qualList(sub,'cl_lp',1,'Champions League · league phase (direct)','Domestic place, EPS or title holder')+
    qualList(sub,'cl',1,'Champions League · incl. qualifying','Any UCL entry (direct or qualifying rounds)')+
    qualList(sub,'el',1,'Europa League','Starting in the Europa League')+qualList(sub,'ecl',1,'Conference League','Starting in the Conference League')+`</div>`;
}
$('#qf').onchange = drawQual; drawQual();

// ---------------------------------------------------------------- leagues
const withLeague = D.associations.filter(a=>a.league).sort((a,b)=>a.rank_2728-b.rank_2728);
$('#t-league').innerHTML = `<div class="card"><select id="ls">${withLeague.map(a=>`<option value="${a.code}">${a.rank_2728}. ${esc(a.name)} — ${esc(a.league.name||'')}</option>`).join('')}</select>
<div id="linfo" class="note"></div><div class="legend"><span style="--c:var(--ucl)">Champions League</span><span style="--c:var(--uel)">Europa League</span><span style="--c:var(--ecl)">Conference League</span></div>
<div class="scroll"><table id="lt"></table></div><div class="note">Tap a club to see its finishing-position chances. Pts/GD = current table. xPts = projected final points.</div></div>`;
function drawLeague(){
  const a = A[$('#ls').value]; const L=a.league; const [c,e,u]=a.slots_2728;
  $('#linfo').innerHTML = a.in_uefa ? `2027-28 places: <b>${c}</b> UCL · <b>${e}</b> UEL · <b>${u}</b> UECL (cup winner takes the first ${e?'UEL':'UECL'} place). ${L.remaining} matches left to simulate.${a.calendar_year?' Calendar-year league: 2026 season.':''}`
     : `Clubs suspended from UEFA competitions — table projection only.`;
  const rows = L.teams.map((t,i)=>`<tr class="click" data-i="${i}"><td class="muted">${i+1}</td><td class="team">${esc(t.name)}</td><td>${t.played}</td><td>${t.pts}</td><td>${t.gd>0?'+':''}${t.gd}</td><td>${t.xpts.toFixed(0)}</td><td>${f1(t.title)}%</td>
   <td><div class="stack" title="UCL ${t.cl}% · UEL ${t.el}% · UECL ${t.ecl}%">${t.cl?`<span style="width:${t.cl}%;background:var(--ucl)"></span>`:''}${t.el?`<span style="width:${t.el}%;background:var(--uel)"></span>`:''}${t.ecl?`<span style="width:${t.ecl}%;background:var(--ecl)"></span>`:''}</div></td>
   <td>${f1(t.cl)}</td><td>${f1(t.el)}</td><td>${f1(t.ecl)}</td></tr>`).join('');
  $('#lt').innerHTML = `<tr><th>#</th><th>Club</th><th>P</th><th>Pts</th><th>GD</th><th>xPts</th><th>Title</th><th>Europe 27-28</th><th>UCL%</th><th>UEL%</th><th>UECL%</th></tr>`+rows;
}
$('#ls').onchange = drawLeague;
document.addEventListener('click', e => {
  const tr = e.target.closest('tr.click'); if(!tr) return;
  const nx = tr.nextElementSibling; if (nx && nx.classList.contains('detail')) { nx.remove(); return; }
  const t = A[$('#ls').value].league.teams[+tr.dataset.i]; const mx = Math.max(...t.pos, 1);
  const d = document.createElement('tr'); d.className='detail';
  d.innerHTML = `<td colspan="11"><b>${esc(t.name)}</b> · rating ${t.rating} · cup win ${f1(t.cup)}%<div class="posdist">${t.pos.map((p,i)=>`<div title="Position ${i+1}: ${p}%" style="height:${p/mx*100}%"></div>`).join('')}</div>
   <div class="posaxis">${t.pos.map((p,i)=>`<span>${i+1}</span>`).join('')}</div><div class="note">Most likely finish: ${t.pos.indexOf(Math.max(...t.pos))+1} (${Math.max(...t.pos)}%) · UCL direct ${f1(t.cl_lp)}%</div></td>`;
  tr.after(d);
});
drawLeague();

// ---------------------------------------------------------------- coefficients
const eps = D.associations.filter(a=>a.in_uefa&&a.season_coef.clubs).sort((a,b)=>b.season_coef.mean-a.season_coef.mean);
const five = D.associations.slice().sort((a,b)=>b.five_year.mean-a.five_year.mean);
$('#t-coef').innerHTML = `
<div class="card"><h2>European Performance Spots 2027-28</h2><div class="note">The two countries with the best 2026-27 season coefficient get one extra Champions League league-phase place in 2027-28.</div>
<div class="scroll"><table><tr><th>#</th><th>Country</th><th>Clubs</th><th>Projected</th><th>80% range</th><th>Extra UCL spot</th></tr>
${eps.slice(0,20).map((a,i)=>`<tr><td class="muted">${i+1}</td><td>${esc(a.name)}</td><td>${a.season_coef.clubs}</td><td>${a.season_coef.mean.toFixed(3)}</td><td class="muted">${a.season_coef.p10.toFixed(2)}–${a.season_coef.p90.toFixed(2)}</td><td>${bar(a.eps_prob)}</td></tr>`).join('')}</table></div></div>
<div class="card"><h2>Five-year ranking 2022-27 → places in 2028-29</h2><div class="note">2022-23 to 2025-26 actual + projected 2026-27. (The 2027-28 places come from the 2021-26 ranking and are already fixed.)</div>
<div class="scroll"><table><tr><th>Rank</th><th>Country</th><th>Now (27-28)</th><th>Projected pts</th><th>Rank range</th><th>2028-29 UCL/UEL/UECL</th></tr>
${five.map(a=>{const d=a.rank_2728-a.five_year.rank_mode;return `<tr><td>${a.five_year.rank_mode}</td><td>${esc(a.name)} ${d>0?`<span class="pill">▲${d}</span>`:d<0?`<span class="pill">▼${-d}</span>`:''}</td><td class="muted">${a.rank_2728}</td><td>${a.five_year.mean.toFixed(3)}</td><td class="muted">${a.five_year.rank_p10}–${a.five_year.rank_p90}</td><td>${a.in_uefa?a.five_year.slots_2829.join(' / '):'suspended'}</td></tr>`}).join('')}</table></div></div>
<div class="card"><h2>Club coefficients & 2027-28 UCL pots</h2><div class="note">Projected five-year club coefficient (2022-27). Pot chances are for the Champions League league-phase draw (pot 1 = holder + top 8). Clubs not in the bundled base table use the 20%-of-country floor, so treat pots as rough until you paste the full UEFA club table into club_base_coefficients.csv.</div>
<div class="scroll"><table><tr><th>#</th><th>Club</th><th>Coef</th><th>26-27</th><th>Pot 1</th><th>Pot 2</th><th>Pot 3</th><th>Pot 4</th></tr>
${D.clubs.map((c,i)=>`<tr><td class="muted">${i+1}</td><td class="team">${esc(c.team)}<span class="tag">${c.assoc}</span></td><td>${c.coef.toFixed(2)}</td><td class="muted">${c.season.toFixed(2)}</td>${c.pots.map(p=>`<td>${f1(p)}%</td>`).join('')}</tr>`).join('')}</table></div></div>`;

// ---------------------------------------------------------------- europe
const CN={UCL:"Champions League",UEL:"Europa League",UECL:"Conference League"};
$('#t-euro').innerHTML = `<div class="note">2026-27 winners matter for 2027-28: the UCL and UEL winners get Champions League league-phase places, the UECL winner a Europa League place.</div><div class="grid2">`+
 Object.entries(D.europe).map(([k,v])=>`<div class="card"><h2>${CN[k]} 2026-27</h2><table><tr><th>#</th><th>Club</th><th>Final</th><th>Win</th></tr>
 ${v.win.map((w,i)=>`<tr><td class="muted">${i+1}</td><td class="team">${esc(w.team)}<span class="tag">${w.assoc}</span></td><td class="muted">${f1(w.final)}%</td><td>${bar(w.p)}</td></tr>`).join('')}</table></div>`).join('')+`</div>`;

// ---------------------------------------------------------------- matches
const comps=[...new Set(D.upcoming.map(x=>x.comp))].sort((a,b)=>((A[a]||{rank_2728:0}).rank_2728)-((A[b]||{rank_2728:0}).rank_2728));
$('#t-match').innerHTML = `<div class="card"><h2>Next 8 days</h2><div class="note">Home / draw / away chances and the single most likely score.</div>
<select id="mf"><option value="">All competitions</option>${comps.map(c=>`<option>${c}</option>`).join('')}</select><div class="scroll"><table id="mt"></table></div></div>`;
function drawM(){const f=$('#mf').value;const r=D.upcoming.filter(x=>!f||x.comp===f).slice(0,400);
 $('#mt').innerHTML=`<tr><th>Date</th><th>Match</th><th>1</th><th>X</th><th>2</th><th>Score</th></tr>`+r.map(x=>`<tr><td class="muted">${x.date.slice(5)} <span class="tag">${x.comp}</span></td><td class="team">${esc(x.home)} – ${esc(x.away)}</td><td>${x.h.toFixed(0)}%</td><td>${x.d.toFixed(0)}%</td><td>${x.a.toFixed(0)}%</td><td>${x.score}</td></tr>`).join('')||'<tr><td colspan=6 class="muted">No fixtures in this window</td></tr>';}
$('#mf').onchange=drawM; drawM();

$('#t-how').innerHTML = `<div class="card"><h2>How it works</h2>
<p>Every week the program downloads all 2026-27 results and fixtures for the 55 UEFA associations' top divisions and the Champions League, Europa League and Conference League.</p>
<p><b>Ratings.</b> One Elo scale covers every club in Europe. Each league starts from a base set by its UEFA coefficient; every result moves the two clubs, and European results also nudge the rest of each club's league, so cross-border results re-rank whole leagues.</p>
<p><b>Simulation.</b> The rest of the season is played ${m.sims.toLocaleString()} times with Poisson scores (championship splits included), plus the European league phases and knockout brackets. Each run produces final tables, cup winners, title holders and 2026-27 coefficients.</p>
<p><b>2027-28 places.</b> Each run applies the access list (places by 2021-26 ranking), cup-winner pass-down, European Performance Spots and title-holder rebalancing. Percentages = share of runs.</p>
<p class="note">Simplifications: head-to-head tiebreakers, European play-offs (Netherlands, Belgium, Denmark…) and cup draws are not modelled; cups are simulated by team strength unless you enter the winner in overrides.json; the 2027-28 access list is assumed unchanged from the 2024-27 cycle. Ratings warm-up on 2025-26: ${m.warmup?'on':'off'}.</p></div>`;

let start='qual'; try{start=localStorage.getItem('tab')||'qual'}catch(e){} show(TABS.some(t=>t[0]===start)?start:'qual');
</script></body></html>"""


def write(res, path):
    data = json.dumps(res, separators=(",", ":")).replace("</", "<\\/")
    with open(path, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.replace("__DATA__", data))
