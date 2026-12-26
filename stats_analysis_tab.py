# -*- coding: utf-8 -*-
"""📈 Phân tích Stats — khám phá kho qua 26 chỉ số F đã lưu.

Spec chốt qua hỏi đáp yes/no 26/12/2026:
- Mở tab vào Archetype trước. 5 phần: Archetype, Bảng 26 chỉ số,
  Tính cách vị trí, Giống nhau, Độc nhất & cặp giống.
- Chỉ để hiểu kho, không quyết định giữ/bán/đá chính/build.
- Không tương quan, không phân phối, không lọc rating, không ghim hàng,
  không kéo cột, không tải file, không tổ hợp hiếm, không radar 2 cầu thủ.
"""
import html
import json
import math

import numpy as np
import pandas as pd
import streamlit as st

STATS = [
    'Offensive Awareness', 'Ball Control', 'Dribbling', 'Tight Possession',
    'Low Pass', 'Lofted Pass', 'Finishing', 'Heading', 'Place Kicking', 'Curl',
    'Defensive Awareness', 'Defensive Engagement', 'Tackling', 'Aggression',
    'Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes', 'GK Reach',
    'Speed', 'Acceleration', 'Kicking Power', 'Jump', 'Physical Contact',
    'Balance', 'Stamina',
]
GK_STATS = ['Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes', 'GK Reach']
OUTFIELD_STATS = [s for s in STATS if s not in GK_STATS]
POS_ORDER = ['GK', 'CB', 'LB', 'RB', 'DMF', 'CMF', 'LMF', 'RMF', 'AMF',
             'LWF', 'RWF', 'SS', 'CF']
RADAR_GROUPS = [
    ('Tốc độ', ['Speed', 'Acceleration']),
    ('Dứt điểm', ['Finishing', 'Heading', 'Place Kicking', 'Curl', 'Kicking Power']),
    ('Chuyền', ['Low Pass', 'Lofted Pass']),
    ('Rê bóng', ['Offensive Awareness', 'Ball Control', 'Dribbling',
                 'Tight Possession', 'Balance']),
    ('Phòng ngự', ['Defensive Awareness', 'Defensive Engagement', 'Tackling',
                   'Aggression']),
    ('Thể lực', ['Jump', 'Physical Contact', 'Stamina']),
    ('Thủ môn', GK_STATS),
]
STAT_VN = {
    'Offensive Awareness': 'chạy chỗ', 'Ball Control': 'khống chế bóng',
    'Dribbling': 'rê bóng', 'Tight Possession': 'giữ bóng chặt',
    'Low Pass': 'chuyền ngắn', 'Lofted Pass': 'chuyền dài',
    'Finishing': 'dứt điểm', 'Heading': 'đánh đầu',
    'Place Kicking': 'đá phạt', 'Curl': 'sút xoáy',
    'Defensive Awareness': 'đọc tình huống', 'Defensive Engagement': 'áp sát',
    'Tackling': 'tắc bóng', 'Aggression': 'hung hăng',
    'Goalkeeping': 'bắt bóng', 'GK Catching': 'bắt dính',
    'GK Parrying': 'đẩy bóng', 'GK Reflexes': 'phản xạ',
    'GK Reach': 'sải tay', 'Speed': 'nhanh', 'Acceleration': 'bứt tốc',
    'Kicking Power': 'lực sút', 'Jump': 'bật nhảy',
    'Physical Contact': 'sức mạnh', 'Balance': 'thăng bằng',
    'Stamina': 'thể lực',
}


def _relevant(pos):
    if pos == 'GK':
        return GK_STATS + ['Speed', 'Acceleration', 'Jump', 'Physical Contact',
                           'Balance', 'Stamina', 'Low Pass', 'Lofted Pass',
                           'Kicking Power']
    return OUTFIELD_STATS


def _zscore(X):
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < 1e-9] = 1.0
    return (X - mu) / sd, mu, sd


def _kmeans(Z, k, seed=7, restarts=6):
    rng = np.random.RandomState(seed)
    n = len(Z)
    best = None
    for _ in range(restarts):
        # kmeans++ init
        centers = [Z[rng.randint(n)]]
        for _ in range(k - 1):
            d2 = np.min(((Z[:, None, :] - np.array(centers)[None]) ** 2).sum(axis=2), axis=1)
            probs = d2 / d2.sum() if d2.sum() > 0 else np.ones(n) / n
            centers.append(Z[rng.choice(n, p=probs)])
        C = np.array(centers, dtype=float)
        labels = np.zeros(n, dtype=int)
        for _ in range(100):
            dist = ((Z[:, None, :] - C[None]) ** 2).sum(axis=2)
            new_labels = dist.argmin(axis=1)
            if (new_labels == labels).all():
                labels = new_labels
                break
            labels = new_labels
            for j in range(k):
                members = Z[labels == j]
                if len(members):
                    C[j] = members.mean(axis=0)
        inertia = float(((Z - C[labels]) ** 2).sum())
        if best is None or inertia < best[0]:
            best = (inertia, labels.copy(), C.copy())
    return best[1], best[2]


def _silhouette(Z, labels):
    n = len(Z)
    if n > 160:  # sample for speed, deterministic
        idx = np.linspace(0, n - 1, 160).astype(int)
        Z, labels = Z[idx], labels[idx]
        n = len(Z)
    D = np.sqrt(((Z[:, None, :] - Z[None]) ** 2).sum(axis=2))
    scores = []
    for i in range(n):
        same = labels == labels[i]
        same[i] = False
        a = D[i][same].mean() if same.any() else 0.0
        b = min((D[i][labels == c].mean() for c in set(labels) if c != labels[i]),
                default=0.0)
        scores.append((b - a) / max(a, b) if max(a, b) > 0 else 0.0)
    return float(np.mean(scores))


def _archetypes_for_position(pos, rows):
    """rows: list of player dicts (same position). Returns archetype dicts."""
    rel = _relevant(pos)
    rel_idx = [STATS.index(s) for s in rel]
    X = np.array([[r['stats'][i] for i in rel_idx] for r in rows], dtype=float)
    Z, mu, sd = _zscore(X)
    n = len(rows)
    if n < 8:
        labels, centers = np.zeros(n, dtype=int), Z.mean(axis=0, keepdims=True)
        k = 1
    else:
        kmax = min(5, max(2, n // 5))
        best = None
        for k_try in range(2, kmax + 1):
            lab, cen = _kmeans(Z, k_try)
            if min((lab == j).sum() for j in range(k_try)) < 2:
                continue
            sil = _silhouette(Z, lab)
            if best is None or sil > best[0]:
                best = (sil, k_try, lab, cen)
        if best is None:
            labels, centers, k = np.zeros(n, dtype=int), Z.mean(axis=0, keepdims=True), 1
        else:
            _, k, labels, centers = best
    pos_mean26 = np.array([r['stats'] for r in rows], dtype=float).mean(axis=0)
    out = []
    for j in range(k):
        member_idx = [i for i in range(n) if labels[i] == j]
        if not member_idx:
            continue
        members = [rows[i] for i in member_idx]
        avg26 = np.array([m['stats'] for m in members], dtype=float).mean(axis=0)
        # name from most prominent relevant stats vs position mean (z units)
        prom = []
        for t, s in enumerate(rel):
            prom.append(((avg26[STATS.index(s)] - mu[t]) / sd[t], s))
        prom.sort(reverse=True)
        top = [STAT_VN[s] for z, s in prom[:2] if z > 0.15]
        name = f"{pos} " + (" + ".join(top) if top else "toàn diện")
        # representative = nearest centroid in z space
        dists = [(float(np.linalg.norm(Z[i] - centers[j])), rows[i]['id'])
                 for i in member_idx]
        rep_id = min(dists)[1]
        out.append({
            'name': name, 'pos': pos, 'count': len(members),
            'avg': [round(float(v), 1) for v in avg26],
            'rep': rep_id, 'members': [m['id'] for m in members],
        })
    out.sort(key=lambda a: -a['count'])
    return out


@st.cache_data(show_spinner=False)
def build_payload(df):
    fcols = [f'F {s}' for s in STATS]
    if not all(c in df.columns for c in fcols):
        return None
    vals = df[fcols].apply(pd.to_numeric, errors='coerce')
    keep = vals.notna().sum(axis=1) >= 20
    sub = df[keep].copy()
    vals = vals[keep]
    players = []
    for (idx, row), (_, vrow) in zip(sub.iterrows(), vals.iterrows()):
        stats = [float(v) if pd.notna(v) else 0.0 for v in vrow]
        try:
            rating = int(float(row.get('Rating') or 0))
        except Exception:
            rating = 0
        pid = str(row.get('Player ID') or '').strip()
        players.append({
            'id': int(idx) if str(idx).isdigit() else len(players),
            'name': str(row.get('Player') or ''),
            'pos': str(row.get('Position') or '').strip().upper(),
            'rating': rating,
            'img': (f'https://pesdb.net/assets/img/card/f{pid}.png'
                    if pid and pid.replace('.', '').isdigit() else ''),
            'stats': [round(s) for s in stats],
        })
    if not players:
        return None
    # archetypes + character per position
    archetypes, character = {}, {}
    warehouse_mean = np.array([p['stats'] for p in players], dtype=float).mean(axis=0)
    for pos in POS_ORDER:
        rows = [p for p in players if p['pos'] == pos]
        if not rows:
            continue
        archetypes[pos] = _archetypes_for_position(pos, rows)
        rel_idx = [STATS.index(s) for s in _relevant(pos)]
        X = np.array([[r['stats'][i] for i in rel_idx] for r in rows], dtype=float)
        Z, _, _ = _zscore(X)
        centroid = Z.mean(axis=0)
        dists = np.linalg.norm(Z - centroid, axis=1)
        avg26 = np.array([r['stats'] for r in rows], dtype=float).mean(axis=0)
        character[pos] = {
            'count': len(rows),
            'avg': [round(float(v), 1) for v in avg26],
            'diff': [round(float(a - w), 1) for a, w in zip(avg26, warehouse_mean)],
            'rep': rows[int(dists.argmin())]['id'],
            'unusual': rows[int(dists.argmax())]['id'],
        }
    # unique per position: mean distance to 5 nearest neighbours (z, relevant)
    unique = {}
    for pos in POS_ORDER:
        rows = [p for p in players if p['pos'] == pos]
        if len(rows) < 3:
            unique[pos] = [{'id': r['id'], 'score': 0.0} for r in rows]
            continue
        rel_idx = [STATS.index(s) for s in _relevant(pos)]
        X = np.array([[r['stats'][i] for i in rel_idx] for r in rows], dtype=float)
        Z, _, _ = _zscore(X)
        D = np.sqrt(((Z[:, None, :] - Z[None]) ** 2).sum(axis=2))
        np.fill_diagonal(D, np.inf)
        k = min(5, len(rows) - 1)
        score = np.sort(D, axis=1)[:, :k].mean(axis=1)
        order = np.argsort(-score)
        unique[pos] = [{'id': rows[i]['id'], 'score': round(float(score[i]), 2)}
                       for i in order]
    return {
        'stats': STATS, 'posOrder': POS_ORDER,
        'radarGroups': [{'name': n, 'idx': [STATS.index(s) for s in ss]}
                        for n, ss in RADAR_GROUPS],
        'players': players, 'archetypes': archetypes, 'character': character,
        'unique': unique,
        'warehouseAvg': [round(float(v), 1) for v in warehouse_mean],
    }


_HTML = r"""
<style>
*{box-sizing:border-box} body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',sans-serif;background:#0b1120;color:#e2e8f0}
.wrap{padding:8px}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.tabs button{background:#131e33;color:#cbd5e1;border:1px solid #26334d;border-radius:999px;padding:8px 14px;font-size:14px;cursor:pointer}
.tabs button.on{background:#f59e0b;color:#111827;font-weight:700;border-color:#f59e0b}
.controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
select,input[type=text]{background:#101827;color:#e2e8f0;border:1px solid #26334d;border-radius:8px;padding:8px 10px;font-size:14px}
.btn{background:#131e33;color:#e2e8f0;border:1px solid #26334d;border-radius:8px;padding:8px 12px;cursor:pointer;font-size:14px}
.card{background:#101827;border:1px solid #1e293b;border-radius:14px;padding:14px;margin-bottom:12px}
.card h3{margin:0 0 4px;font-size:17px}.muted{color:#94a3b8;font-size:13px}
.arch{cursor:pointer}.arch:hover{border-color:#f59e0b}
.flex{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start}
table{border-collapse:separate;border-spacing:0;font-size:13px}
th,td{padding:5px 7px;border-bottom:1px solid #1e293b;text-align:center;white-space:nowrap}
th{background:#131e33;position:sticky;top:0;z-index:3;cursor:pointer;user-select:none}
td.name,th.name{position:sticky;left:0;background:#0d1626;z-index:2;text-align:left;min-width:190px}
th.name{z-index:4}
.tblwrap{overflow:auto;max-height:72vh;border:1px solid #1e293b;border-radius:12px}
tr.summary td{background:#16223a;font-weight:700}
.s90{color:#00e5e5;font-weight:700}.s80{color:#3dff2e}.s70{color:#ffd21f}.slo{color:#ff6b6b}
img.cardimg{width:34px;height:46px;object-fit:contain;vertical-align:middle;margin-right:6px}
.rowline{display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid #1e293b}
.score{margin-left:auto;font-weight:800;color:#f59e0b}
.hidebox{display:none;flex-wrap:wrap;gap:6px 14px;background:#101827;border:1px solid #1e293b;border-radius:12px;padding:10px;margin-bottom:10px;font-size:13px}
.hidebox.open{display:flex}
.avggrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:4px 16px;font-size:13px;margin-top:8px}
.pos{color:#3dff2e}.neg{color:#ff6b6b}
</style>
<div class="wrap">
<div class="tabs" id="tabs"></div>
<div id="view"></div>
</div>
<script>
const D = __DATA__;
const byId = {}; D.players.forEach(p=>byId[p.id]=p);
let section='archetype', archPos='CF', charPos='CF', uniqPos='CF';
let tableFilter={pos:'',q:'',arch:null,archName:''};
let hiddenCols=new Set(), sortKey=null, sortDir=-1, pairShown=100, simPlayer=null, allPairs=null;
function computePairs(){if(allPairs)return allPairs;allPairs=[];
 for(let i=0;i<D.players.length;i++)for(let j=i+1;j<D.players.length;j++){
  if(D.players[i].name===D.players[j].name)continue;
  allPairs.push([Math.round(similarity(D.players[i],D.players[j])*10)/10,D.players[i].id,D.players[j].id]);}
 allPairs.sort((a,b)=>b[0]-a[0]);return allPairs}
const SECTIONS=[['archetype','🎭 Archetype'],['table','📋 Bảng 26 chỉ số'],
 ['character','🧬 Tính cách vị trí'],['similar','🔁 Giống nhau'],
 ['unique','🦄 Độc nhất & cặp giống']];
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function scls(v){return v>=90?'s90':v>=80?'s80':v>=70?'s70':'slo'}
function radarSVG(series){ // series: [{vals:[7],color,label}]
  const cx=130,cy=120,R=88,n=7;let g='';
  for(const ring of [25,50,75,100]){let pts='';for(let i=0;i<n;i++){const a=-Math.PI/2+i*2*Math.PI/n;
    pts+=(cx+R*ring/100*Math.cos(a)).toFixed(1)+','+(cy+R*ring/100*Math.sin(a)).toFixed(1)+' ';}
    g+='<polygon points="'+pts+'" fill="none" stroke="#26334d"/>';}
  let labels='';
  D.radarGroups.forEach((gr,i)=>{const a=-Math.PI/2+i*2*Math.PI/n;
    const x=cx+(R+16)*Math.cos(a),y=cy+(R+16)*Math.sin(a);
    labels+='<text x="'+x+'" y="'+y+'" fill="#cbd5e1" font-size="11" text-anchor="middle">'+gr.name+'</text>';});
  let polys='',nums='';
  series.forEach(s=>{let pts='';s.vals.forEach((v,i)=>{const a=-Math.PI/2+i*2*Math.PI/n;
    const r=R*Math.min(v,110)/110;pts+=(cx+r*Math.cos(a)).toFixed(1)+','+(cy+r*Math.sin(a)).toFixed(1)+' ';});
    polys+='<polygon points="'+pts+'" fill="'+s.color+'33" stroke="'+s.color+'" stroke-width="2"/>';});
  series[0].vals.forEach((v,i)=>{const a=-Math.PI/2+i*2*Math.PI/n;
    const r=R*Math.min(v,110)/110+10;
    nums+='<text x="'+(cx+r*Math.cos(a))+'" y="'+(cy+r*Math.sin(a))+'" fill="#f59e0b" font-size="11" font-weight="700" text-anchor="middle">'+Math.round(v)+'</text>';});
  const legend=series.map(s=>'<span style="color:'+s.color+'">■ '+esc(s.label)+'</span>').join(' &nbsp; ');
  return '<div><svg width="270" height="245" viewBox="0 0 270 245">'+g+polys+labels+nums+'</svg><div class="muted">'+legend+'</div></div>';
}
function radarVals(avg){return D.radarGroups.map(gr=>gr.idx.reduce((a,i)=>a+avg[i],0)/gr.idx.length)}
function playerLine(p,extra){return '<div class="rowline">'+(p.img?'<img class="cardimg" src="'+p.img+'" onerror="this.style.display=\'none\'">':'')
  +'<div><b>'+esc(p.name)+'</b><div class="muted">'+p.pos+' · '+p.rating+'</div></div>'+(extra||'')+'</div>'}
function posSelect(id,val){return '<select id="'+id+'">'+D.posOrder.filter(p=>D.character[p])
  .map(p=>'<option '+(p===val?'selected':'')+'>'+p+'</option>').join('')+'</select>'}
function avgGrid(avg,diff){return '<div class="avggrid">'+D.stats.map((s,i)=>
  '<div>'+s+': <b class="'+scls(avg[i])+'">'+avg[i]+'</b>'+(diff?' <span class="'+(diff[i]>=0?'pos':'neg')+'">('+(diff[i]>=0?'+':'')+diff[i]+')</span>':'')+'</div>').join('')+'</div>'}

function renderArchetype(){
  const list=D.archetypes[archPos]||[];
  let h='<div class="controls"><label>Vị trí '+posSelect('archPos',archPos)+'</label>'
    +'<span class="muted">Bấm vào một archetype để lọc bảng 26 chỉ số</span></div>';
  list.forEach((a,i)=>{const rep=byId[a.rep];
    h+='<div class="card arch" data-arch="'+i+'"><h3>'+esc(a.name)+'</h3>'
      +'<div class="muted">'+a.count+' cầu thủ · tiêu biểu: '+esc(rep.name)+' ('+rep.rating+')</div>'
      +'<div class="flex">'+radarSVG([{vals:radarVals(a.avg),color:'#f59e0b',label:a.name}])
      +'<div style="flex:1;min-width:260px">'+playerLine(rep)+avgGrid(a.avg,null)+'</div></div></div>';});
  view.innerHTML=h;
  document.getElementById('archPos').onchange=e=>{archPos=e.target.value;render()};
  view.querySelectorAll('[data-arch]').forEach(el=>el.onclick=()=>{
    const a=list[+el.dataset.arch];
    tableFilter={pos:'',q:'',arch:new Set(a.members),archName:a.name};
    section='table';render();});
}
function filteredPlayers(){
  let rows=D.players.slice();
  if(tableFilter.arch) rows=rows.filter(p=>tableFilter.arch.has(p.id));
  if(tableFilter.pos) rows=rows.filter(p=>p.pos===tableFilter.pos);
  if(tableFilter.q) rows=rows.filter(p=>p.name.toLowerCase().includes(tableFilter.q.toLowerCase()));
  if(sortKey!==null) rows.sort((a,b)=>sortDir*(a.stats[sortKey]-b.stats[sortKey])||b.rating-a.rating);
  else rows.sort((a,b)=>D.posOrder.indexOf(a.pos)-D.posOrder.indexOf(b.pos)||b.rating-a.rating);
  return rows;
}
function pct(vals,q){if(!vals.length)return 0;const s=vals.slice().sort((a,b)=>a-b);
  const i=(s.length-1)*q,lo=Math.floor(i),hi=Math.ceil(i);
  return s[lo]+(s[hi]-s[lo])*(i-lo)}
function renderTable(){
  const rows=filteredPlayers();
  const cols=D.stats.map((s,i)=>i).filter(i=>!hiddenCols.has(i));
  let h='<div class="controls"><input type="text" id="q" placeholder="Tìm tên cầu thủ" value="'+esc(tableFilter.q)+'">'
    +'<select id="posF"><option value="">Mọi vị trí</option>'+D.posOrder.map(p=>'<option '+(p===tableFilter.pos?'selected':'')+'>'+p+'</option>').join('')+'</select>'
    +'<button class="btn" id="hideBtn">Ẩn/hiện cột</button>'
    +(tableFilter.arch?'<span class="muted">Archetype: <b>'+esc(tableFilter.archName)+'</b></span><button class="btn" id="clearArch">Bỏ lọc archetype</button>':'')
    +'<span class="muted">'+rows.length+' cầu thủ · bấm tiêu đề cột để sắp xếp</span></div>';
  h+='<div class="hidebox" id="hideBox">'+D.stats.map((s,i)=>
    '<label><input type="checkbox" data-col="'+i+'" '+(hiddenCols.has(i)?'':'checked')+'> '+s+'</label>').join('')+'</div>';
  const summ=[['Trung bình',v=>v.reduce((a,b)=>a+b,0)/v.length],
              ['Trung vị',v=>pct(v,.5)],['Top 25%',v=>pct(v,.75)],['Top 10%',v=>pct(v,.9)]];
  h+='<div class="tblwrap"><table><thead><tr><th class="name">Cầu thủ</th>'
    +cols.map(i=>'<th data-sort="'+i+'">'+D.stats[i]+(sortKey===i?(sortDir<0?' ↓':' ↑'):'')+'</th>').join('')+'</tr></thead><tbody>';
  summ.forEach(([label,fn])=>{h+='<tr class="summary"><td class="name">'+label+'</td>'
    +cols.map(i=>{const v=rows.map(p=>p.stats[i]);const val=rows.length?fn(v):0;
      return '<td class="'+scls(val)+'">'+val.toFixed(1)+'</td>'}).join('')+'</tr>';});
  rows.forEach(p=>{h+='<tr><td class="name">'+(p.img?'<img class="cardimg" src="'+p.img+'" onerror="this.style.display=\'none\'">':'')
    +'<b>'+esc(p.name)+'</b> <span class="muted">'+p.pos+' · '+p.rating+'</span></td>'
    +cols.map(i=>'<td class="'+scls(p.stats[i])+'">'+p.stats[i]+'</td>').join('')+'</tr>';});
  h+='</tbody></table></div>';
  view.innerHTML=h;
  document.getElementById('q').oninput=e=>{tableFilter.q=e.target.value;
    const pos=e.target.selectionStart;renderTable();
    const q=document.getElementById('q');q.focus();q.setSelectionRange(pos,pos);};
  document.getElementById('posF').onchange=e=>{tableFilter.pos=e.target.value;renderTable()};
  document.getElementById('hideBtn').onclick=()=>document.getElementById('hideBox').classList.toggle('open');
  const ca=document.getElementById('clearArch');
  if(ca)ca.onclick=()=>{tableFilter.arch=null;tableFilter.archName='';renderTable()};
  view.querySelectorAll('[data-col]').forEach(cb=>cb.onchange=()=>{
    const i=+cb.dataset.col;cb.checked?hiddenCols.delete(i):hiddenCols.add(i);renderTable();
    document.getElementById('hideBox').classList.add('open');});
  view.querySelectorAll('[data-sort]').forEach(th=>th.onclick=()=>{
    const i=+th.dataset.sort;
    if(sortKey===i)sortDir=-sortDir;else{sortKey=i;sortDir=-1}
    renderTable();});
}
function renderCharacter(){
  const c=D.character[charPos];
  let h='<div class="controls"><label>Vị trí '+posSelect('charPos',charPos)+'</label>'
    +'<span class="muted">'+c.count+' cầu thủ · số trong ngoặc là chênh lệch so với trung bình toàn kho</span></div>';
  h+='<div class="card"><h3>Tính cách '+charPos+'</h3><div class="flex">'
    +radarSVG([{vals:radarVals(c.avg),color:'#38bdf8',label:charPos+' trung bình'},
               {vals:radarVals(D.warehouseAvg),color:'#94a3b8',label:'Toàn kho'}])
    +'<div style="flex:1;min-width:280px"><div class="muted">Tiêu biểu nhất</div>'+playerLine(byId[c.rep])
    +'<div class="muted" style="margin-top:8px">Khác thường nhất</div>'+playerLine(byId[c.unusual])
    +avgGrid(c.avg,c.diff)+'</div></div></div>';
  view.innerHTML=h;
  document.getElementById('charPos').onchange=e=>{charPos=e.target.value;render()};
}
function similarity(a,b){let se=0,n=0;D.stats.forEach((s,i)=>{
  if(s.startsWith('GK')||s==='Goalkeeping')return;
  se+=(a.stats[i]-b.stats[i])**2;n++;});
  return Math.max(0,100-4*Math.sqrt(se/n))}
function renderSimilar(){
  if(!simPlayer)simPlayer=D.players.slice().sort((a,b)=>b.rating-a.rating)[0].id;
  const me=byId[simPlayer];
  const sorted=D.players.filter(p=>p.id!==me.id)
    .map(p=>({p,score:similarity(me,p)})).sort((a,b)=>b.score-a.score);
  let h='<div class="controls"><input type="text" id="simQ" placeholder="Tìm tên cầu thủ">'
    +'<select id="simSel">'+D.players.slice().sort((a,b)=>a.name.localeCompare(b.name))
      .map(p=>'<option value="'+p.id+'" '+(p.id===me.id?'selected':'')+'>'+esc(p.name)+' ('+p.pos+' '+p.rating+')</option>').join('')
    +'</select><span class="muted">Toàn kho, sắp xếp theo độ giống giảm dần</span></div>';
  const posAvg=D.character[me.pos]?D.character[me.pos].avg:D.warehouseAvg;
  h+='<div class="card"><div class="flex">'+radarSVG([
      {vals:radarVals(me.stats),color:'#f59e0b',label:me.name},
      {vals:radarVals(posAvg),color:'#38bdf8',label:me.pos+' trung bình'}])
    +'<div style="flex:1;min-width:260px">'+playerLine(me)+avgGrid(me.stats,null)+'</div></div></div>';
  h+='<div class="card">'+sorted.map(({p,score})=>
    playerLine(p,'<span class="score">'+score.toFixed(1)+'</span>')).join('')+'</div>';
  view.innerHTML=h;
  document.getElementById('simSel').onchange=e=>{simPlayer=+e.target.value;render()};
  document.getElementById('simQ').oninput=e=>{
    const q=e.target.value.toLowerCase();
    const hit=D.players.find(p=>p.name.toLowerCase().includes(q));
    if(hit&&q.length>=2){simPlayer=hit.id;render();
      const el=document.getElementById('simQ');el.focus();el.value=e.target.value;}};
}
function renderUnique(){
  let h='<div class="controls"><label>Vị trí '+posSelect('uniqPos',uniqPos)+'</label>'
    +'<span class="muted">Độ độc nhất trong vị trí, giảm dần</span></div>';
  h+='<div class="card"><h3>🦄 Độc nhất — '+uniqPos+'</h3>'
    +(D.unique[uniqPos]||[]).map(u=>playerLine(byId[u.id],
      '<span class="score">'+u.score+'</span>')).join('')+'</div>';
  h+='<div class="card"><h3>👯 Cặp giống nhau nhất toàn kho</h3>'
    +computePairs().slice(0,pairShown).map(([score,a,b])=>{
      const pa=byId[a],pb=byId[b];
      return '<div class="rowline"><div><b>'+esc(pa.name)+'</b> <span class="muted">'+pa.pos+' '+pa.rating+'</span>'
        +' ↔ <b>'+esc(pb.name)+'</b> <span class="muted">'+pb.pos+' '+pb.rating+'</span></div>'
        +'<span class="score">'+score.toFixed(1)+'</span></div>';}).join('')
    +(pairShown<computePairs().length?'<button class="btn" id="morePairs" style="margin-top:10px">Hiện thêm cặp ('+pairShown+'/'+computePairs().length+')</button>':'')
    +'</div>';
  view.innerHTML=h;
  document.getElementById('uniqPos').onchange=e=>{uniqPos=e.target.value;render()};
  const mp=document.getElementById('morePairs');
  if(mp)mp.onclick=()=>{pairShown+=500;render()};
}
const view=document.getElementById('view');
function render(){
  document.getElementById('tabs').innerHTML=SECTIONS.map(([k,label])=>
    '<button data-sec="'+k+'" class="'+(k===section?'on':'')+'">'+label+'</button>').join('');
  document.querySelectorAll('[data-sec]').forEach(b=>b.onclick=()=>{section=b.dataset.sec;render()});
  ({archetype:renderArchetype,table:renderTable,character:renderCharacter,
    similar:renderSimilar,unique:renderUnique})[section]();
}
render();
</script>
"""


def render_stats_analysis(df):
    st.header("📈 Phân tích Stats")
    payload = build_payload(df)
    if payload is None:
        st.info("Chưa có chỉ số F đã lưu.")
        return
    data = json.dumps(payload, ensure_ascii=False).replace('</', '<\\/')
    st.components.v1.html(_HTML.replace('__DATA__', data),
                          height=1500, scrolling=True)
