"""하루치 결과를 정적 HTML 대시보드 한 장으로 만든다 (서버 불필요, 브라우저로 열면 됨)."""
from __future__ import annotations

import json
from datetime import date

TEMPLATE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>아파트 전세 동향 __ASOF__</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
:root{color-scheme:light;--bg:#f6f6f4;--surface:#fff;--text:#191919;--muted:#666;--line:#e4e4e0;
 --grid:#ececea;--s1:#257de0;--s1soft:#cce3fd;--up:#d63a3b;--down:#1b64be;--banner:#fff6dd;
 --c1:#257de0;--c2:#f47230;--c3:#00b894;--r-down:#2370cd;--r-flat:#d4d4d4;--r-small:#f08a7e;--r-cap:#d63a3b;--r-over:#8e1416;}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--bg:#111;--surface:#191919;
 --text:#efefef;--muted:#9c9c9c;--line:#2e2e2e;--grid:#262626;--s1:#338ced;--s1soft:#0e3d7e;--up:#eb6263;--down:#519ced;--banner:#3a3014;
 --c1:#338ced;--c2:#e76624;--c3:#00a888;--r-down:#338ced;--r-flat:#808080;--r-small:#a8302c;--r-cap:#e8605c;--r-over:#f9b2ae;}}
:root[data-theme="dark"]{color-scheme:dark;--bg:#111;--surface:#191919;--text:#efefef;--muted:#9c9c9c;--line:#2e2e2e;
 --grid:#262626;--s1:#338ced;--s1soft:#0e3d7e;--up:#eb6263;--down:#519ced;--banner:#3a3014;
 --c1:#338ced;--c2:#e76624;--c3:#00a888;--r-down:#338ced;--r-flat:#808080;--r-small:#a8302c;--r-cap:#e8605c;--r-over:#f9b2ae;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif}
main{max-width:1180px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:22px;margin:0}h2{font-size:16px;margin:0 0 12px}
.sub{color:var(--muted);font-size:13px}
.demo{background:var(--banner);border:1px solid var(--line);padding:8px 12px;border-radius:8px;margin:12px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:16px 0}
.tile,.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.tile .k{color:var(--muted);font-size:12px}.tile .v{font-size:24px;font-weight:650;font-variant-numeric:tabular-nums}
.tile .d{font-size:12px;color:var(--muted)}
.card{margin-top:16px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
select{font:inherit;padding:4px 8px;border-radius:6px;border:1px solid var(--line);background:var(--surface);color:var(--text)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:13px}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{color:var(--muted);font-weight:600;cursor:pointer;user-select:none;position:sticky;top:0;background:var(--surface)}
th:first-child,td:first-child,td.l,th.l{text-align:left}
tr.all td{font-weight:650}
.up{color:var(--up)}.down{color:var(--down)}.na{color:var(--muted)}
.chart{position:relative;height:280px}.chart.small{height:150px}
.note{color:var(--muted);font-size:12px;margin-top:8px}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin:4px 0 8px;font-size:13px}
.legend span.sw{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.legend span.ln{display:inline-block;width:16px;height:3px;border-radius:2px;margin-right:6px;vertical-align:3px}
.legend b{font-weight:650;font-variant-numeric:tabular-nums}
.chart.mid{height:200px}
table.mini{width:auto;min-width:60%;margin-top:8px}
</style></head><body><main>
<h1>아파트 전세 동향</h1>
<div class="sub">기준일 __ASOF__ · 계약일 기준 최근 __WIN__일 · 국토교통부 실거래가 신고자료 · 업데이트 __GEN__</div>
__DEMO__
<div class="tiles" id="tiles"></div>

<section class="card"><div class="row"><h2 style="margin:0">동일단지 전세지수</h2>
<select id="ix1" aria-label="지역 1"></select><select id="ix2" aria-label="지역 2"></select><select id="ix3" aria-label="지역 3"></select></div>
<div class="legend" id="ixlegend"></div>
<div class="chart"><canvas id="cix" aria-label="월별 동일단지 전세지수"></canvas></div>
<div class="note">첫 달 = 100. 매달 같은 단지·같은 전용면적의 신규 전세 중위가를 직전 달과 비교해(양 끝 10% 제외 평균) 이어 붙인 지수라,
 비싼 단지가 몰려 거래된 달에도 출렁이지 않습니다. 비교 쌍이 부족한 달은 비워 두고 다음 달을 그 전 달과 비교합니다. 점선 = 신고가 아직 다 들어오지 않은 이번 달.</div>
</section>

<section class="card"><h2>지역별 요약</h2>
<div class="scroll"><table id="tbl"><thead></thead><tbody></tbody></table></div>
<div class="note">동일단지 변동 = 같은 단지·같은 전용면적의 신규 전세 중위가를 최근 __WIN__일 vs 직전 __WIN__일로 비교한 비율의 평균 (양 끝 10% 제외, 괄호: 비교 쌍 수).
 전세가율 = 최근 180일 같은 단지·평형의 신규 전세 / 매매 중위가. 실거래 신고기한이 30일이라 최근 구간은 건수가 계속 늘어납니다.</div>
</section>

<section class="card"><div class="row"><h2 style="margin:0">주간 신규 전세 평당 중위가 (만원/3.3㎡)</h2>
<select id="region"></select></div>
<div class="chart"><canvas id="c1" aria-label="주간 평당 중위가"></canvas></div>
<div class="chart small"><canvas id="c2" aria-label="주간 거래 건수"></canvas></div>
<div class="note" id="lagnote">점선 구간 = 최근 4주, 신고가 아직 다 들어오지 않은 구간. 주간 거래가 ${D.min_week_n}건 미만인 주는 선에서 뺐습니다.</div>
</section>

<section class="card"><div class="row"><h2 style="margin:0">갱신계약 인상률</h2>
<select id="rn" aria-label="지역"></select></div>
<div class="legend" id="rnlegend"></div>
<div class="chart"><canvas id="crn" aria-label="월별 갱신계약 인상률 분포"></canvas></div>
<div class="scroll"><table class="mini" id="rntbl"></table></div>
<h2 style="margin:20px 0 4px">신규계약이 갱신계약보다 얼마나 비싼가</h2>
<div class="chart mid"><canvas id="cgap" aria-label="신규-갱신 가격 격차"></canvas></div>
<div class="note">인상률 = 갱신 보증금 / 종전 보증금 (전세→전세 갱신만). 5% 상한 = 4.5~5.0% 인상(갱신요구권 상한에 맞춘 계약).
 격차 = 같은 달·같은 단지·같은 평형에서 신규 전세 중위가가 갱신 전세 중위가보다 비싼 정도. 격차가 벌어질수록 계약 만료 때 세입자가 감당할 인상폭이 커집니다.</div>
</section>

<section class="card"><div class="row"><h2 style="margin:0">오늘 새로 잡힌 전세 신고 <span class="sub" id="nr"></span></h2>
<select id="region2"></select></div>
<div class="scroll" style="max-height:420px;overflow-y:auto"><table id="tbl2"><thead><tr>
<th class="l">계약일</th><th class="l">지역</th><th class="l">단지</th><th>전용㎡</th><th>층</th><th>보증금(만원)</th><th>평당</th><th class="l">구분</th><th>종전보증금</th></tr></thead><tbody></tbody></table></div>
</section>
</main>
<script>
const D=__DATA__;
const fmt=(v,d=0)=>v==null?'–':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:d,minimumFractionDigits:d});
const eok=v=>v==null?'–':(v>=10000?(v/10000).toFixed(2)+'억':fmt(v)+'만');
const chg=v=>v==null?'<span class="na">–</span>':`<span class="${v>0?'up':v<0?'down':''}">${v>0?'▲':v<0?'▼':''}${fmt(Math.abs(v),2)}%</span>`;
const all=D.summary[0];
document.getElementById('tiles').innerHTML=[
 ['신규 전세 평당 중위가',fmt(all.median_pyeong_new)+'만',`3.3㎡당 · 보증금 중위 ${eok(all.median_deposit_new)}`],
 ['동일단지 변동 (vs 직전 '+D.window+'일)',chg(all.matched_change_pct),`비교 ${fmt(all.matched_pairs)}쌍`],
 ['전세 거래 (최근 '+D.window+'일)',fmt(all.n)+'건',`직전 ${D.window}일 ${fmt(all.n_prev)}건`],
 ['갱신계약 비중',all.renewal_share_pct==null?'–':fmt(all.renewal_share_pct,1)+'%',`갱신요구권 사용 ${all.rr_right_share_pct==null?'–':fmt(all.rr_right_share_pct,1)+'%'}`],
 ['전세가율',all.jeonse_ratio_pct==null?'–':fmt(all.jeonse_ratio_pct,1)+'%',`비교 ${fmt(all.jeonse_ratio_pairs)}쌍 · 최근 180일`],
 D.backfill?['오늘 새로 잡힌 신고','–','첫 수집일이라 내일부터 집계']:['오늘 새로 잡힌 신고',fmt(all.new_reports_today)+'건','어제 이후 처음 들어온 전세 신고'],
].map(([k,v,d])=>`<div class="tile"><div class="k">${k}</div><div class="v">${v}</div><div class="d">${d}</div></div>`).join('');

// 지역 표 (헤더 클릭 정렬)
const cols=[['name','지역',r=>r.name],['median_pyeong_new','평당 중위가',r=>fmt(r.median_pyeong_new)],
 ['matched_change_pct','동일단지 변동',r=>chg(r.matched_change_pct)+` <span class="na">(${r.matched_pairs})</span>`],
 ['n','거래 '+D.window+'일',r=>fmt(r.n)],['n_prev','직전',r=>fmt(r.n_prev)],
 ['renewal_share_pct','갱신 비중',r=>r.renewal_share_pct==null?'–':fmt(r.renewal_share_pct,1)+'%'],
 ['jeonse_ratio_pct','전세가율',r=>r.jeonse_ratio_pct==null?'–':fmt(r.jeonse_ratio_pct,1)+'%'],
 ['new_reports_today','오늘 신고',r=>D.backfill?'–':fmt(r.new_reports_today)]];
let sortKey='matched_change_pct',asc=false;
function drawTable(){
 const t=document.getElementById('tbl');
 t.tHead.innerHTML='<tr>'+cols.map(([k,l])=>`<th data-k="${k}">${l}${k===sortKey?(asc?' ↑':' ↓'):''}</th>`).join('')+'</tr>';
 const rows=D.summary.slice(1).sort((a,b)=>{const x=a[sortKey],y=b[sortKey];
  if(x==null)return 1;if(y==null)return -1;return (x>y?1:x<y?-1:0)*(asc?1:-1)});
 t.tBodies[0].innerHTML=[all,...rows].map(r=>`<tr class="${r.code==='ALL'?'all':''}">`+cols.map(c=>`<td>${c[2](r)}</td>`).join('')+'</tr>').join('');
 t.tHead.querySelectorAll('th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;asc=k===sortKey?!asc:k==='name';sortKey=k;drawTable()});
}
drawTable();

// 차트
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const opts=sel=>D.summary.map(r=>`<option value="${r.code}">${r.name}</option>`).join('');
const s1=document.getElementById('region'),s2=document.getElementById('region2');
s1.innerHTML=opts();s2.innerHTML=opts();
let c1,c2;
function drawCharts(){
 const s=D.series[s1.value]||[];const n=s.length;const lag=Math.max(0,n-4);
 const labels=s.map(p=>p.week.slice(2).replaceAll('-','.'));
 const base={responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
  plugins:{legend:{display:false}},scales:{x:{grid:{display:false},ticks:{color:css('--muted'),maxRotation:0,autoSkipPadding:16}},
  y:{grid:{color:css('--grid')},border:{display:false},ticks:{color:css('--muted')}}}};
 c1&&c1.destroy();c2&&c2.destroy();
 c1=new Chart(document.getElementById('c1'),{type:'line',data:{labels,datasets:[{data:s.map(p=>p.n>=D.min_week_n?p.median:null),spanGaps:true,
  borderColor:css('--s1'),borderWidth:2,pointRadius:0,pointHoverRadius:5,tension:.25,
  segment:{borderDash:c=>c.p1DataIndex>=lag?[5,4]:undefined}}]},
  options:{...base,plugins:{...base.plugins,tooltip:{callbacks:{label:c=>` 평당 ${fmt(c.parsed.y)}만원 · ${s[c.dataIndex].n}건`,title:c=>s[c[0].dataIndex].week+' 주'}}}}});
 c2=new Chart(document.getElementById('c2'),{type:'bar',data:{labels,datasets:[{data:s.map(p=>p.n),
  backgroundColor:s.map((p,i)=>i>=lag?css('--s1soft'):css('--s1')),borderRadius:{topLeft:4,topRight:4},borderSkipped:'bottom',barPercentage:.8}]},
  options:{...base,plugins:{...base.plugins,tooltip:{callbacks:{label:c=>` ${c.parsed.y}건`,title:c=>s[c[0].dataIndex].week+' 주'}}}}});
}
document.getElementById('lagnote').textContent=`점선 구간 = 최근 4주, 신고가 아직 다 들어오지 않은 구간. 주간 신규계약이 ${D.min_week_n}건 미만인 주는 선에서 뺐습니다.`;
s1.onchange=drawCharts;drawCharts();


// ---- 공통 차트 옵션
const axis=()=>({x:{grid:{display:false},ticks:{color:css('--muted'),maxRotation:0,autoSkipPadding:16}},
  y:{grid:{color:css('--grid')},border:{display:false},ticks:{color:css('--muted')}}});
const mlabel=m=>m.slice(2).replace('-','.');
const lastMonth=D.as_of.slice(0,7);

// ---- 동일단지 전세지수 (최대 3개 지역)
const ixSel=['ix1','ix2','ix3'].map(id=>document.getElementById(id));
const regionOpts=(none)=>(none?'<option value="">— 없음 —</option>':'')+D.summary.map(r=>`<option value="${r.code}">${r.name}</option>`).join('');
ixSel.forEach((s,i)=>s.innerHTML=regionOpts(i>0));
const pick=c=>D.index[c]?c:'';
ixSel[0].value='ALL';ixSel[1].value=pick('11680');ixSel[2].value=pick('41173');
let cix;
function drawIndex(){
 const codes=ixSel.map(s=>s.value);
 const months=(D.index.ALL||[]).map(p=>p.month);
 const ds=[],leg=[];
 codes.forEach((c,i)=>{ if(!c||!D.index[c])return;
  const col=css('--c'+(i+1));const s=D.index[c];
  const name=D.names[c]||'전체';
  const valid=s.filter(p=>p.index!=null);const last=valid[valid.length-1];
  leg.push(`<span><span class="ln" style="background:${col}"></span>${name} <b>${last?fmt(last.index,1):'–'}</b> <span class="na">(${last?(last.index>=100?'+':'')+fmt(last.index-100,1)+'%':''} · ${mlabel(s[0].month)} 대비)</span></span>`);
  ds.push({label:name,data:months.map(m=>{const p=s.find(q=>q.month===m);return p?p.index:null}),
   borderColor:col,backgroundColor:col,borderWidth:2,pointRadius:0,pointHoverRadius:5,tension:.2,spanGaps:true,
   segment:{borderDash:x=>months[x.p1DataIndex]===lastMonth?[5,4]:undefined},_s:s});
 });
 document.getElementById('ixlegend').innerHTML=leg.join('');
 cix&&cix.destroy();
 cix=new Chart(document.getElementById('cix'),{type:'line',data:{labels:months.map(mlabel),datasets:ds},
  options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
   plugins:{legend:{display:false},tooltip:{callbacks:{title:c=>months[c[0].dataIndex]+(months[c[0].dataIndex]===lastMonth?' (집계 중)':''),
    label:c=>{const p=c.dataset._s[c.dataIndex];if(!p||p.index==null)return ` ${c.dataset.label}: 비교 쌍 부족`;
     return ` ${c.dataset.label} ${fmt(p.index,1)}`+(p.change!=null?` · 전월 대비 ${p.change>0?'+':''}${fmt(p.change,2)}% (${p.pairs}쌍)`:' · 기준');}}}},
   scales:axis()}});
}
ixSel.forEach(s=>s.onchange=drawIndex);drawIndex();

// ---- 갱신계약 인상률
const RB=[['over','5% 초과'],['cap','5% 상한'],['small','4.5% 미만 인상'],['flat','동결'],['down','인하']];
const rnSel=document.getElementById('rn');rnSel.innerHTML=regionOpts(false);
let crn,cgap;
function drawRenewal(){
 const s=D.renewal[rnSel.value]||[];const labels=s.map(p=>mlabel(p.month));
 document.getElementById('rnlegend').innerHTML=RB.map(([k,l])=>`<span><span class="sw" style="background:${css('--r-'+k)}"></span>${l}</span>`).join('');
 crn&&crn.destroy();cgap&&cgap.destroy();
 const surf=css('--surface');
 crn=new Chart(document.getElementById('crn'),{type:'bar',data:{labels,datasets:RB.slice().reverse().map(([k,l])=>({label:l,
   data:s.map(p=>p.share[k]),backgroundColor:css('--r-'+k),borderColor:surf,borderWidth:{top:2},borderSkipped:false,barPercentage:.8}))},
  options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
   plugins:{legend:{display:false},tooltip:{itemSort:(a,b)=>b.datasetIndex-a.datasetIndex,callbacks:{
    title:c=>`${s[c[0].dataIndex].month} · 갱신 ${fmt(s[c[0].dataIndex].n)}건`+(s[c[0].dataIndex].month===lastMonth?' (집계 중)':''),
    label:c=>` ${c.dataset.label} ${fmt(c.parsed.y,1)}%`}}},
   scales:{...axis(),x:{...axis().x,stacked:true},y:{...axis().y,stacked:true,max:100,ticks:{color:css('--muted'),callback:v=>v+'%'}}}}});
 // 최근 3개월 표 (색만으로 읽지 않도록 수치 병기)
 const tail=s.filter(p=>p.n>0).slice(-3);
 document.getElementById('rntbl').innerHTML='<thead><tr><th class="l">구분</th>'+tail.map(p=>`<th>${p.month}${p.month===lastMonth?'*':''}</th>`).join('')+'</tr></thead><tbody>'+
  RB.map(([k,l])=>`<tr><td class="l"><span class="sw" style="display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;background:${css('--r-'+k)}"></span>${l}</td>`+tail.map(p=>`<td>${fmt(p.share[k],1)}%</td>`).join('')+'</tr>').join('')+
  `<tr><td class="l">갱신 건수</td>${tail.map(p=>`<td>${fmt(p.n)}</td>`).join('')}</tr></tbody>`;
 cgap=new Chart(document.getElementById('cgap'),{type:'line',data:{labels,datasets:[{label:'신규-갱신 격차',
   data:s.map(p=>p.gap),borderColor:css('--c1'),backgroundColor:css('--c1'),borderWidth:2,pointRadius:0,pointHoverRadius:5,tension:.2,spanGaps:true,
   segment:{borderDash:x=>s[x.p1DataIndex].month===lastMonth?[5,4]:undefined}}]},
  options:{responsive:true,maintainAspectRatio:false,interaction:{mode:'index',intersect:false},
   plugins:{legend:{display:false},tooltip:{callbacks:{title:c=>s[c[0].dataIndex].month,
    label:c=>{const p=s[c.dataIndex];return p.gap==null?' 비교 쌍 부족':` 신규가 갱신보다 ${fmt(p.gap,1)}% 비쌈 (${p.gap_pairs}쌍)`}}}},
   scales:{...axis(),y:{...axis().y,ticks:{color:css('--muted'),callback:v=>v+'%'}}}}});
}
rnSel.onchange=drawRenewal;drawRenewal();

function drawNew(){
 const code=s2.value;const rows=D.new_reports.filter(r=>code==='ALL'||r.sgg_cd===code);
 if(D.backfill){document.getElementById('nr').textContent='';document.querySelector('#tbl2 tbody').innerHTML='<tr><td class="l" colspan="9">오늘은 첫 수집(과거 자료 일괄 적재)이라 비교할 전날 자료가 없습니다. 내일 실행부터 새로 들어온 신고가 표시됩니다.</td></tr>';return}
 document.getElementById('nr').textContent=`${rows.length}건`+(D.new_reports.length>=D.new_limit?' (상위 '+D.new_limit+'건만 표시)':'');
 document.querySelector('#tbl2 tbody').innerHTML=rows.map(r=>`<tr><td class="l">${r.contract_date}</td><td class="l">${D.names[r.sgg_cd]||r.sgg_cd} ${r.umd}</td>
 <td class="l">${r.apt}</td><td>${fmt(r.area,1)}</td><td>${r.floor??''}</td><td>${fmt(r.deposit)}</td><td>${fmt(r.deposit/r.area*3.305785)}</td>
 <td class="l">${r.contract_type||''}${r.use_rr_right==='사용'?' (요구권)':''}</td><td>${r.pre_deposit?fmt(r.pre_deposit):''}</td></tr>`).join('')||'<tr><td class="l" colspan="9">없음</td></tr>';
}
s2.onchange=drawNew;drawNew();
</script></body></html>"""


def render(path: str, as_of: date, window: int, summary: list[dict], series: dict,
           new_reports: list[dict], names: dict[str, str], new_limit: int, demo: bool = False,
           generated: str = "", backfill: bool = False,
           index: dict | None = None, renewal: dict | None = None) -> None:
    data = {"window": window, "summary": summary, "series": series, "new_reports": new_reports,
            "names": names, "new_limit": new_limit, "min_week_n": 5,
            "backfill": backfill, "as_of": as_of.isoformat(),
            "index": index or {}, "renewal": renewal or {}}
    html = (TEMPLATE.replace("__ASOF__", as_of.isoformat()).replace("__GEN__", generated).replace("__WIN__", str(window))
            .replace("__DEMO__", '<div class="demo">⚠️ 데모 데이터로 만든 화면입니다. 실제 시세가 아닙니다.</div>' if demo else "")
            .replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
