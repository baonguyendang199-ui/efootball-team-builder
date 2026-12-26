# -*- coding: utf-8 -*-
"""Bản đồ khám phá kho: 1 màn hình, thẻ đứng gần nhau nếu 26 F stats giống nhau."""
import json
from itertools import combinations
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
GROUPS = {
    'Tốc độ': ['Speed', 'Acceleration'],
    'Kỹ thuật': ['Ball Control', 'Dribbling', 'Tight Possession', 'Balance'],
    'Chuyền': ['Low Pass', 'Lofted Pass', 'Curl'],
    'Dứt điểm': ['Offensive Awareness', 'Finishing', 'Heading', 'Place Kicking'],
    'Phòng ngự': ['Defensive Awareness', 'Defensive Engagement', 'Tackling', 'Aggression'],
    'Sức mạnh': ['Kicking Power', 'Jump', 'Physical Contact', 'Stamina'],
    'Thủ môn': ['Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes', 'GK Reach'],
}
POS_COLOR = {
    'GK': '#f59e0b', 'CB': '#3b82f6', 'LB': '#38bdf8', 'RB': '#38bdf8',
    'DMF': '#22c55e', 'CMF': '#4ade80', 'LMF': '#a3e635', 'RMF': '#a3e635',
    'AMF': '#e879f9', 'LWF': '#fb7185', 'RWF': '#fb7185', 'SS': '#f97316', 'CF': '#ef4444',
}


def _kmeans(X, k=8, iters=60):
    rng = np.random.default_rng(7)
    # kmeans++ deterministic
    centers = [X[rng.integers(len(X))]]
    for _ in range(k - 1):
        d = np.min(((X[:, None, :] - np.array(centers)[None]) ** 2).sum(-1), axis=1)
        centers.append(X[rng.choice(len(X), p=d / d.sum())])
    C = np.array(centers)
    labels = np.zeros(len(X), dtype=int)
    for _ in range(iters):
        dist = ((X[:, None, :] - C[None]) ** 2).sum(-1)
        new = dist.argmin(1)
        if (new == labels).all():
            break
        labels = new
        for j in range(k):
            if (labels == j).any():
                C[j] = X[labels == j].mean(0)
    return labels, C


@st.cache_data(show_spinner=False)
def _prepare(rows_json):
    rows = json.loads(rows_json)
    X = np.array([[r['stats'][s] for s in STATS] for r in rows], dtype=float)
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1
    Z = (X - mu) / sd
    # PCA 2D
    U, S, _ = np.linalg.svd(Z - Z.mean(0), full_matrices=False)
    P = U[:, :2] * S[:2]
    for ax in range(2):
        lo, hi = np.percentile(P[:, ax], [1, 99])
        P[:, ax] = np.clip((P[:, ax] - lo) / max(hi - lo, 1e-9), -0.05, 1.05)
    labels, C = _kmeans(Z, k=min(8, len(rows)))
    # region names by dominant group z of centroid, unique
    used, names = set(), []
    for j in range(len(C)):
        scores = sorted(
            ((float(np.mean([C[j][STATS.index(s)] for s in v])), g) for g, v in GROUPS.items()),
            reverse=True)
        name = next((g for _, g in scores if g not in used), scores[0][1])
        used.add(name)
        names.append(name)
    # pairwise distances (455^2 fine)
    D = np.sqrt(((Z[:, None, :] - Z[None]) ** 2).sum(-1))
    np.fill_diagonal(D, np.inf)
    nearest = np.argsort(D, axis=1)[:, :5]
    knn = np.sort(D, axis=1)[:, 4]
    outlier_cut = np.percentile(knn, 95)
    # representatives: closest to centroid
    reps = {}
    for j in range(len(C)):
        idx = np.where(labels == j)[0]
        order = idx[np.argsort(((Z[idx] - C[j]) ** 2).sum(1))[:5]]
        reps[j] = [int(i) for i in order]
    for i, r in enumerate(rows):
        r.update(x=float(P[i, 0]), y=float(P[i, 1]), region=int(labels[i]),
                 outlier=bool(knn[i] >= outlier_cut), rarity=float((knn<knn[i]).mean()),
                 nearest=[int(v) for v in nearest[i]])
        r['stats']=[int(round(r['stats'][s])) for s in STATS]
    regions = []
    for j in range(len(C)):
        idx = np.where(labels == j)[0]
        regions.append({'id': j, 'name': names[j], 'x': float(P[idx, 0].mean()),
                        'y': float(P[idx, 1].mean()), 'reps': reps[j], 'count': int(len(idx))})
    # Cặp giống nhất (khác tên cầu thủ)
    pair_idx = [(D[i, j], i, j) for i in range(len(rows)) for j in range(i + 1, len(rows))
                if rows[i]['name'] != rows[j]['name']]
    pair_idx.sort(key=lambda t: t[0])
    similar_pairs = [{'a': int(i), 'b': int(j), 'dist': float(d)} for d, i, j in pair_idx[:12]]
    # Độc nhất: xa 5 người gần nhất nhất
    unique_order = np.argsort(knn)[::-1][:12]
    unique_players = [{'i': int(i), 'score': float(knn[i])} for i in unique_order]
    # Tổ hợp hiếm: 3 chỉ số cùng >=90 mà ít thẻ đạt được nhất
    high = X >= 90
    rare = []
    for combo in combinations(range(len(STATS)), 3):
        mask = high[:, combo[0]] & high[:, combo[1]] & high[:, combo[2]]
        count = int(mask.sum())
        if 1 <= count <= 5:
            idx = np.where(mask)[0]
            strength = float(X[np.ix_(idx, list(combo))].sum())
            rare.append((count, -strength, combo, tuple(int(i) for i in idx)))
    rare.sort()
    seen_sets, rare_combos = set(), []
    for count, _neg, combo, idx in rare:
        if idx in seen_sets:
            continue
        seen_sets.add(idx)
        rare_combos.append({'stats': [STATS[c] for c in combo], 'count': count,
                            'players': list(idx)})
        if len(rare_combos) >= 12:
            break
    # Tương quan chỉ số: cặp thường cùng cao / thường ngược nhau (Pearson toàn kho)
    corr = np.corrcoef(X, rowvar=False)
    pairs = []
    for a, b in combinations(range(len(STATS)), 2):
        r = float(corr[a, b])
        if not np.isfinite(r):
            continue
        if r >= 0:
            score = np.minimum(Z[:, a], Z[:, b])
        else:
            score = Z[:, a] - Z[:, b]
        top = np.argsort(score)[::-1][:12]
        pairs.append({'a': a, 'b': b, 'r': r,
                      'players': [int(i) for i in top]})
    pos_pairs = sorted((p for p in pairs if p['r'] >= 0),
                       key=lambda p: -p['r'])[:12]
    neg_pairs = sorted((p for p in pairs if p['r'] < 0),
                       key=lambda p: p['r'])[:6]
    correlations = {'positive': pos_pairs, 'negative': neg_pairs}
    return rows, regions, similar_pairs, unique_players, rare_combos, correlations


def render_exploration_map(df):
    fcols = [f'F {s}' for s in STATS]
    if not all(c in df.columns for c in fcols):
        st.info('Chưa có chỉ số F đã lưu.')
        return
    sub = df.copy()
    for c in fcols:
        sub[c] = pd.to_numeric(sub[c], errors='coerce')
    sub = sub.dropna(subset=fcols)
    if sub.empty:
        st.info('Chưa có chỉ số F đã lưu.')
        return
    rows = []
    for _, r in sub.iterrows():
        pid = str(r.get('Player ID', '') or '').strip()
        if pid.endswith('.0'):
            pid = pid[:-2]
        rows.append({
            'name': str(r.get('Player', '')), 'pos': str(r.get('Position', '')),
            'rating': int(pd.to_numeric(r.get('Rating'), errors='coerce') or 0),
            'img': f'https://pesdb.net/assets/img/card/f{pid}.png' if pid else
                   'https://pesdb.net/assets/img/card/f0.png',
            'color': POS_COLOR.get(str(r.get('Position', '')), '#94a3b8'),
            'stats': {s: float(r[f'F {s}']) for s in STATS},
        })
    players, regions, similar_pairs, unique_players, rare_combos, correlations = _prepare(json.dumps(rows, ensure_ascii=False))
    payload = json.dumps({'players': players, 'regions': regions, 'stats': STATS, 'groups': GROUPS, 'similarPairs': similar_pairs, 'uniquePlayers': unique_players, 'rareCombos': rare_combos, 'correlations': correlations}, ensure_ascii=False)
    positions = sorted({p['pos'] for p in players if p['pos']})
    html = _HTML.replace('__DATA__', payload).replace(
        '__POSITIONS__', json.dumps(positions, ensure_ascii=False))
    st.components.v1.html(html, height=760, scrolling=False)


_HTML = r"""
<style>
*{box-sizing:border-box;font-family:system-ui,sans-serif}
body{margin:0;background:#0b1120;color:#e5e7eb;overflow:hidden}
#bar{display:flex;gap:8px;align-items:center;padding:8px;flex-wrap:wrap}
#bar input,#bar select{background:#131e33;color:#e5e7eb;border:1px solid #334155;border-radius:999px;padding:8px 12px;font-size:14px}
#bar button{background:#131e33;color:#e5e7eb;border:1px solid #334155;border-radius:999px;padding:8px 12px;cursor:pointer}
#bar button.on{background:#f59e0b;color:#111;border-color:#f59e0b;font-weight:700}
#map{position:relative;height:560px;overflow:hidden;background:radial-gradient(circle at 30% 20%,#16233f,#0b1120 70%);border-top:1px solid #1e293b;touch-action:none;cursor:grab}
#world{position:absolute;left:0;top:0;width:2400px;height:1600px;transform-origin:0 0}
.region{position:absolute;transform:translate(-50%,-50%);font-size:44px;font-weight:800;letter-spacing:2px;color:rgba(226,232,240,.16);cursor:pointer;white-space:nowrap;text-transform:uppercase}
.region:hover{color:rgba(245,158,11,.55)}
.card{position:absolute;width:44px;height:60px;transform:translate(-50%,-50%);cursor:pointer;transition:opacity .2s,left .6s,top .6s}
.card img{width:44px;height:60px;object-fit:cover;border-radius:6px;border:2px solid;display:block;background:#131e33}
.card .nm{display:none;position:absolute;top:62px;left:50%;transform:translateX(-50%);font-size:11px;white-space:nowrap;color:#e5e7eb;text-shadow:0 1px 3px #000}
#world.zoomed .card .nm{display:block}
.card.outlier img{box-shadow:0 0 14px 4px rgba(245,158,11,.9)}
.card.dim{opacity:.12;pointer-events:none}
.card.sel img{outline:3px solid #fff;box-shadow:0 0 18px 6px rgba(255,255,255,.8)}
.card.near img{outline:3px solid #22d3ee;box-shadow:0 0 14px 4px rgba(34,211,238,.8)}
.card.hit img{outline:3px solid #f59e0b;box-shadow:0 0 16px 6px rgba(245,158,11,.9)}
#info{min-height:92px;padding:10px 12px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
#info .big{font-size:20px;font-weight:800}
.rep{display:flex;gap:10px;align-items:center}
.rep figure{margin:0;text-align:center;cursor:pointer}
.rep img{width:44px;height:60px;object-fit:cover;border-radius:6px;border:2px solid}
.rep figcaption{font-size:11px;max-width:76px}
.muted{color:#94a3b8}
.chips{display:flex;gap:8px;flex-wrap:wrap}
.chip{background:#131e33;border:1px solid #334155;border-radius:12px;padding:8px 10px;cursor:pointer;font-size:13px}
.chip:hover{border-color:#f59e0b}
</style>
<div id="bar">
 <select id="mode"><option value="overall">🌐 Tổng thể</option><option value="stat">📊 Theo chỉ số</option><option value="group">🧩 Theo nhóm</option><option value="position">📍 Theo vị trí</option><option value="archetype">🎭 Archetype</option><option value="centered">🎯 Quanh 1 cầu thủ mẫu</option><option value="twostat">✚ Trục 2 chỉ số</option><option value="balance">⚖️ Toàn diện / Chuyên gia</option><option value="rarity">💎 Độ hiếm</option></select>
 <select id="statSel" style="display:none"></select>
 <select id="groupSel" style="display:none"></select>
 <select id="centerSel" style="display:none;max-width:220px"></select>
 <select id="xSel" style="display:none"></select><select id="ySel" style="display:none"></select>
 <input id="q" placeholder="🔍 Tìm cầu thủ">
 <select id="pos"><option value="">Mọi vị trí</option></select>
 <button id="outBtn">✨ Chỉ dị biệt</button>
 <button id="pairsBtn">👯 Cặp giống nhất</button>
 <button id="uniqueBtn">🦄 Độc nhất</button>
 <button id="rareBtn">💎 Tổ hợp hiếm</button>
 <button id="corrBtn">🔗 Đi cùng nhau</button>
 <button id="reset">↺ Toàn cảnh</button>
 <span class="muted" id="hint">Kéo để di chuyển · cuộn/chụm để zoom · chạm thẻ hoặc tên vùng</span>
</div>
<div id="map"><div id="world"></div></div>
<div id="info"><span class="muted">Chạm một thẻ để xem cầu thủ và người giống nhất sẽ sáng lên.</span></div>
<script>
const D=__DATA__, POS=__POSITIONS__;
const world=document.getElementById('world'), map=document.getElementById('map'), info=document.getElementById('info');
const posSel=document.getElementById('pos'), modeSel=document.getElementById('mode');
const statSel=document.getElementById('statSel'), groupSel=document.getElementById('groupSel'), centerSel=document.getElementById('centerSel'), xSel=document.getElementById('xSel'), ySel=document.getElementById('ySel');
POS.forEach(p=>{const o=document.createElement('option');o.value=o.textContent=p;posSel.appendChild(o)});
D.stats.forEach((s,i)=>{[statSel,xSel,ySel].forEach(sel=>{const o=document.createElement('option');o.value=i;o.textContent=s;sel.appendChild(o)})});
xSel.value=D.stats.indexOf('Speed');ySel.value=D.stats.indexOf('Finishing');
Object.keys(D.groups).forEach(g=>{const o=document.createElement('option');o.value=o.textContent=g;groupSel.appendChild(o)});
D.players.map((p,i)=>[p,i]).sort((a,b)=>b[0].rating-a[0].rating).forEach(([p,i])=>{
  const o=document.createElement('option');o.value=i;o.textContent=`${p.name} · ${p.pos} · ⭐ ${p.rating}`;centerSel.appendChild(o)});
let scale=1,tx=0,ty=0,sel=-1,filterKey=null,outlierOnly=false,highlightSet=new Set();
const cards=[], labelEls=[];
const W=2400,H=1600;
const hash=i=>{let x=Math.sin(i*127.1)*43758.5453;return x-Math.floor(x)};
const groupIdx=()=>D.groups[groupSel.value].map(s=>D.stats.indexOf(s));
const score=(p)=>{
  if(modeSel.value==='stat')return p.stats[+statSel.value];
  if(modeSel.value==='group'){const ix=groupIdx();return ix.reduce((a,i)=>a+p.stats[i],0)/ix.length}
  return null;
};
function balanceVals(p){
  const ix=p.pos==='GK'?D.groups['Thủ môn'].map(s=>D.stats.indexOf(s))
    :D.stats.map((_,j)=>j).filter(j=>!D.groups['Thủ môn'].includes(D.stats[j]));
  const vals=ix.map(j=>p.stats[j]), mean=vals.reduce((a,b)=>a+b,0)/vals.length;
  const sd=Math.sqrt(vals.reduce((a,v)=>a+(v-mean)**2,0)/vals.length);
  return{mean,sd};
}
function bandLayout(vals){
  const by={};vals.forEach((v,i)=>{const k=Math.round(v);(by[k]=by[k]||[]).push(i)});
  const out=new Array(vals.length);
  Object.entries(by).forEach(([k,idx])=>{
    idx.sort((a,b)=>hash(a)-hash(b));
    idx.forEach((i,j)=>{out[i]={x:Math.min(.97,Math.max(.03,(vals[i]-35)/70)),
      y:idx.length===1?.5:.06+.88*(j/(idx.length-1))}});
  });return out;
}
function zoneLayout(keyFn,centers,boxW,boxH){
  const groups={};D.players.forEach((p,i)=>{const k=keyFn(p);(groups[k]=groups[k]||[]).push(i)});
  const out=new Array(D.players.length);
  Object.entries(groups).forEach(([k,idx])=>{
    const c=centers[k]||[.5,.5];
    const xs=idx.map(i=>D.players[i].x),ys=idx.map(i=>D.players[i].y);
    const [x0,x1,y0,y1]=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
    idx.forEach(i=>{const p=D.players[i];
      out[i]={x:c[0]+(((p.x-x0)/Math.max(x1-x0,.01))-.5)*boxW,
              y:c[1]+(((p.y-y0)/Math.max(y1-y0,.01))-.5)*boxH}});
  });return out;
}
const POS_CENTER={GK:[.5,.92],CB:[.5,.76],LB:[.14,.74],RB:[.86,.74],DMF:[.5,.60],CMF:[.5,.47],
 LMF:[.13,.45],RMF:[.87,.45],AMF:[.5,.34],LWF:[.13,.16],RWF:[.87,.16],SS:[.38,.15],CF:[.62,.10]};
function layout(){
  const m=modeSel.value;let pts;
  if(m==='stat'||m==='group')pts=bandLayout(D.players.map(score));
  else if(m==='position')pts=zoneLayout(p=>p.pos,POS_CENTER,.24,.20);
  else if(m==='archetype'){
    const centers={};D.regions.forEach((r,j)=>centers[r.id]=[.14+(j%4)*.24,.28+Math.floor(j/4)*.48]);
    pts=zoneLayout(p=>p.region,centers,.21,.40);
  }else if(m==='centered'){
    const c=D.players[+centerSel.value||0];
    const dists=D.players.map(p=>Math.sqrt(p.stats.reduce((a,v,j)=>a+(v-c.stats[j])**2,0)));
    const sorted=[...dists].sort((a,b)=>a-b), dmax=sorted[Math.floor(sorted.length*.98)]||1;
    pts=D.players.map((p,i)=>{
      if(p===c)return{x:.5,y:.5};
      const ang=Math.atan2(p.y-c.y,p.x-c.x), r=.06+.40*Math.min(1,dists[i]/dmax);
      return{x:.5+r*Math.cos(ang)*1.35,y:.5+r*Math.sin(ang)};
    });
  }else if(m==='twostat'){
    const by={};D.players.forEach((p,i)=>{const k=p.stats[+xSel.value]+'-'+p.stats[+ySel.value];(by[k]=by[k]||[]).push(i)});
    pts=new Array(D.players.length);
    Object.values(by).forEach(idx=>idx.forEach((i,j)=>{
      const p=D.players[i],ang=j*2.399,r=idx.length===1?0:.012*Math.sqrt(j);
      pts[i]={x:Math.min(.97,Math.max(.03,(p.stats[+xSel.value]-35)/70+r*Math.cos(ang))),
              y:Math.min(.97,Math.max(.03,1-(p.stats[+ySel.value]-35)/70+r*Math.sin(ang)))};
    }));
  }else if(m==='balance'){
    const by={};D.players.forEach((p,i)=>{const b=balanceVals(p);const k=Math.round(b.sd)+'-'+Math.round(b.mean);(by[k]=by[k]||[]).push(i)});
    pts=new Array(D.players.length);
    Object.values(by).forEach(idx=>idx.forEach((i,j)=>{
      const b=balanceVals(D.players[i]),ang=j*2.399,r=idx.length===1?0:.012*Math.sqrt(j);
      pts[i]={x:Math.min(.97,Math.max(.03,(b.sd-4)/16+r*Math.cos(ang))),
              y:Math.min(.97,Math.max(.03,1-(b.mean-55)/35+r*Math.sin(ang)))};
    }));
  }else if(m==='rarity'){
    const by={};D.players.forEach((p,i)=>{const k=Math.round(p.rarity*20)+'-'+p.rating;(by[k]=by[k]||[]).push(i)});
    pts=new Array(D.players.length);
    Object.values(by).forEach(idx=>idx.forEach((i,j)=>{
      const p=D.players[i],ang=j*2.399,r=idx.length===1?0:.012*Math.sqrt(j);
      pts[i]={x:Math.min(.97,Math.max(.03,.05+.9*p.rarity+r*Math.cos(ang))),
              y:Math.min(.97,Math.max(.03,1-(p.rating-80)/32+r*Math.sin(ang)))};
    }));
  }else pts=D.players.map(p=>({x:p.x,y:p.y}));
  pts.forEach((pt,i)=>{cards[i].style.left=(pt.x*W)+'px';cards[i].style.top=(pt.y*H)+'px'});
  drawLabels();
}
function makeLabel(text,x,y,key,reps){
  const el=document.createElement('div');el.className='region';el.textContent=text;
  el.style.left=(x*W)+'px';el.style.top=(y*H)+'px';
  el.onclick=e=>{e.stopPropagation();filterKey=(filterKey===key?null:key);apply();showReps(text,reps)};
  world.appendChild(el);labelEls.push(el);
}
function drawLabels(){
  labelEls.forEach(e=>e.remove());labelEls.length=0;
  const m=modeSel.value;
  if(m==='balance'){
    const reps=D.players.map((p,i)=>[balanceVals(p).mean,i]).sort((a,b)=>b[0]-a[0]).slice(0,5).map(([,i])=>i);
    makeLabel('Toàn diện',.14,.5,'axes',reps);makeLabel('Chuyên gia',.86,.5,'axes',reps);
    makeLabel('Mạnh ↑',.5,.04,'axes',reps);
  }else if(m==='rarity'){
    const reps=D.players.map((p,i)=>[p.rarity,i]).sort((a,b)=>b[0]-a[0]).slice(0,5).map(([,i])=>i);
    makeLabel('Phổ biến',.14,.5,'axes',reps);makeLabel('Hiếm',.86,.5,'axes',reps);
    makeLabel('Rating cao ↑',.5,.04,'axes',reps);
  }else if(m==='twostat'){
    const top=D.players.map((p,i)=>[p.stats[+xSel.value]+p.stats[+ySel.value],i])
      .sort((a,b)=>b[0]-a[0]).slice(0,5).map(([,i])=>i);
    makeLabel(D.stats[+ySel.value]+' ↑',.5,.04,'axes',top);
    makeLabel(D.stats[+xSel.value]+' →',.88,.96,'axes',top);
    makeLabel('Cao cả hai',.86,.10,'axes',top);
  }else if(m==='centered'){
    const c=D.players[+centerSel.value||0];
    makeLabel(c.name,.5,.42,'center:'+centerSel.value,c.nearest);
    makeLabel('Giống nhất',.5,.30,'center:'+centerSel.value,c.nearest);
    makeLabel('Khác dần',.5,.08,'center:'+centerSel.value,c.nearest);
  }else if(m==='overall'||m==='archetype'){
    D.regions.forEach((r,j)=>{
      const c=m==='archetype'?[.14+(j%4)*.24,.07+Math.floor(j/4)*.48]:[r.x,r.y];
      makeLabel(r.name,c[0],c[1],'region:'+r.id,r.reps)});
  }else if(m==='position'){
    POS.forEach(pos=>{const c=POS_CENTER[pos];if(!c)return;
      const idx=D.players.map((p,i)=>[p,i]).filter(([p])=>p.pos===pos)
        .sort((a,b)=>b[0].rating-a[0].rating).slice(0,5).map(([,i])=>i);
      makeLabel(pos,c[0],Math.max(.03,c[1]-.13),'pos:'+pos,idx)});
  }else{
    [[65,'<70'],[75,'70+'],[85,'80+'],[95,'90+']].forEach(([v,label])=>{
      const lo=v===65?0:v-5,hi=v===95?999:v+5;
      const idx=D.players.map((p,i)=>[score(p),i]).filter(([sc])=>sc>=lo&&sc<hi)
        .sort((a,b)=>b[0]-a[0]).slice(0,5).map(([,i])=>i);
      makeLabel(label,(v-35)/70,.04,'band:'+lo+'-'+hi,idx)});
  }
}
D.players.forEach((p,i)=>{
  const el=document.createElement('div');el.className='card'+(p.outlier?' outlier':'');
  el.innerHTML=`<img loading="lazy" src="${p.img}" style="border-color:${p.color}" onerror="this.src='https://pesdb.net/assets/img/card/f0.png'"><span class="nm">${p.name}</span>`;
  el.onclick=e=>{e.stopPropagation();select(i)};
  world.appendChild(el);cards.push(el);
});
function isOutlier(p){
  const m=modeSel.value;
  if(m==='stat'||m==='group'){
    const vals=D.players.map(score).sort((a,b)=>a-b);
    return score(p)>=vals[Math.floor(vals.length*.95)];
  }return p.outlier;
}
function nearestOf(i){
  const m=modeSel.value,p=D.players[i];
  if(m==='overall'||m==='archetype')return p.nearest;
  const dist=q=>{
    if(m==='stat')return Math.abs(q.stats[+statSel.value]-p.stats[+statSel.value]);
    const ix=m==='group'?groupIdx():(m==='twostat'?[+xSel.value,+ySel.value]:D.stats.map((_,j)=>j));
    return Math.sqrt(ix.reduce((a,j)=>a+(q.stats[j]-p.stats[j])**2,0));
  };
  return D.players.map((q,j)=>[dist(q),j]).filter(([,j])=>j!==i&&(m!=='position'||D.players[j].pos===p.pos))
    .sort((a,b)=>a[0]-b[0]).slice(0,5).map(([,j])=>j);
}
function passesFilter(p){
  if(filterKey===null)return true;
  const [kind,val]=filterKey.split(':');
  if(kind==='region')return p.region===+val;
  if(kind==='center'||kind==='axes')return true;
  if(kind==='pos')return p.pos===val;
  if(kind==='band'){const[lo,hi]=val.split('-').map(Number);const sc=score(p);return sc>=lo&&sc<hi}
  return true;
}
function apply(){
  const q=document.getElementById('q').value.trim().toLowerCase(), pos=posSel.value;
  const near=sel>=0?nearestOf(sel):[];
  D.players.forEach((p,i)=>{
    const show=(!pos||p.pos===pos)&&passesFilter(p)&&(!outlierOnly||isOutlier(p));
    cards[i].classList.toggle('dim',!show);
    cards[i].classList.toggle('outlier',isOutlier(p));
    cards[i].classList.toggle('hit',!!q&&p.name.toLowerCase().includes(q));
    cards[i].classList.toggle('sel',i===sel);
    cards[i].classList.toggle('near',near.includes(i)||highlightSet.has(i));
  });
}
function modeValue(p){
  const m=modeSel.value;
  if(m==='stat')return `<span>${D.stats[+statSel.value]} <b>${p.stats[+statSel.value]}</b></span>`;
  if(m==='group')return `<span>${groupSel.value} <b>${score(p).toFixed(1)}</b></span>`;
  if(m==='archetype')return `<span>${D.regions[p.region].name}</span>`;
  if(m==='twostat')return `<span>${D.stats[+xSel.value]} <b>${p.stats[+xSel.value]}</b> · ${D.stats[+ySel.value]} <b>${p.stats[+ySel.value]}</b></span>`;
  if(m==='balance'){const b=balanceVals(p);return `<span>TB <b>${b.mean.toFixed(1)}</b> · lệch <b>${b.sd.toFixed(1)}</b></span>`}
  if(m==='rarity')return `<span>Hiếm hơn <b>${Math.round(p.rarity*100)}%</b> kho</span>`;
  return '';
}
function select(i){
  sel=i;const p=D.players[i];
  info.innerHTML=`<span class="big">${p.name}</span><span>${p.pos}</span><span>⭐ ${p.rating}</span>${modeValue(p)}`;
  apply();
}
function showReps(title,reps){
  if(filterKey===null){info.innerHTML='<span class="muted">Chạm một thẻ để xem cầu thủ.</span>';return}
  info.innerHTML=`<span class="big">${title}</span><div class="rep">`+
    reps.map(i=>{const p=D.players[i];return `<figure data-i="${i}"><img src="${p.img}" style="border-color:${p.color}" onerror="this.src='https://pesdb.net/assets/img/card/f0.png'"><figcaption>${p.name}<br>${p.pos} · ⭐ ${p.rating}</figcaption></figure>`}).join('')+'</div>';
  info.querySelectorAll('figure').forEach(f=>f.onclick=()=>select(+f.dataset.i));
}
function fit(){
  scale=Math.min(map.clientWidth/W,map.clientHeight/H);
  tx=(map.clientWidth-W*scale)/2;ty=(map.clientHeight-H*scale)/2;draw();
}
function draw(){
  world.style.transform=`translate(${tx}px,${ty}px) scale(${scale})`;
  world.classList.toggle('zoomed',scale>0.85);
}
function refreshMode(){
  statSel.style.display=modeSel.value==='stat'?'':'none';
  groupSel.style.display=modeSel.value==='group'?'':'none';
  centerSel.style.display=modeSel.value==='centered'?'':'none';
  xSel.style.display=ySel.style.display=modeSel.value==='twostat'?'':'none';
  filterKey=null;layout();fit();apply();
  if(sel>=0)select(sel);
}
modeSel.onchange=refreshMode;statSel.onchange=refreshMode;groupSel.onchange=refreshMode;centerSel.onchange=()=>{refreshMode();select(+centerSel.value)};xSel.onchange=refreshMode;ySel.onchange=refreshMode;
document.getElementById('reset').onclick=()=>{filterKey=null;sel=-1;highlightSet.clear();fit();apply()};
document.getElementById('outBtn').onclick=e=>{outlierOnly=!outlierOnly;e.target.classList.toggle('on',outlierOnly);apply()};
document.getElementById('q').oninput=apply;posSel.onchange=apply;
let drag=null;
map.onpointerdown=e=>{drag={x:e.clientX,y:e.clientY,tx,ty};map.setPointerCapture(e.pointerId)};
map.onpointermove=e=>{if(!drag)return;tx=drag.tx+e.clientX-drag.x;ty=drag.ty+e.clientY-drag.y;draw()};
map.onpointerup=()=>drag=null;
map.addEventListener('wheel',e=>{
  e.preventDefault();
  const r=map.getBoundingClientRect(),mx=e.clientX-r.left,my=e.clientY-r.top;
  const ns=Math.min(3,Math.max(0.15,scale*(e.deltaY<0?1.15:0.87)));
  tx=mx-(mx-tx)*(ns/scale);ty=my-(my-ty)*(ns/scale);scale=ns;draw();
},{passive:false});
let pinch=0;
map.ontouchmove=e=>{
  if(e.touches.length===2){
    const d=Math.hypot(e.touches[0].clientX-e.touches[1].clientX,e.touches[0].clientY-e.touches[1].clientY);
    if(pinch){scale=Math.min(3,Math.max(0.15,scale*d/pinch));draw()}
    pinch=d;e.preventDefault();
  }
};
map.ontouchend=()=>pinch=0;

function playerLabel(i){const p=D.players[i];return `${p.name} · ${p.pos} · ⭐ ${p.rating}`}
document.getElementById('pairsBtn').onclick=()=>{
  info.innerHTML='<span class="big">👯 Cặp giống nhất</span><div class="chips">'+
    D.similarPairs.map((pr,k)=>`<span class="chip" data-k="${k}">${playerLabel(pr.a)} ⇄ ${playerLabel(pr.b)}</span>`).join('')+'</div>';
  info.querySelectorAll('.chip').forEach(ch=>ch.onclick=()=>{
    const pr=D.similarPairs[+ch.dataset.k];highlightSet=new Set([pr.a,pr.b]);select(pr.a);apply();});
};
document.getElementById('uniqueBtn').onclick=()=>{
  info.innerHTML='<span class="big">🦄 Độc nhất</span><div class="chips">'+
    D.uniquePlayers.map(u=>`<span class="chip" data-i="${u.i}">${playerLabel(u.i)}</span>`).join('')+'</div>';
  info.querySelectorAll('.chip').forEach(ch=>ch.onclick=()=>{
    highlightSet=new Set([+ch.dataset.i]);select(+ch.dataset.i);apply();});
};
document.getElementById('rareBtn').onclick=()=>{
  info.innerHTML='<span class="big">💎 Tổ hợp hiếm</span><span class="muted">3 chỉ số cùng 90+</span><div class="chips">'+
    D.rareCombos.map((c,k)=>`<span class="chip" data-k="${k}">${c.stats.join(' + ')} · ${c.count} thẻ</span>`).join('')+'</div>';
  info.querySelectorAll('.chip').forEach(ch=>ch.onclick=()=>{
    const c=D.rareCombos[+ch.dataset.k];highlightSet=new Set(c.players);sel=c.players[0];
    info.innerHTML=`<span class="big">${c.stats.join(' + ')}</span><span>${c.count} thẻ đạt cả 3 chỉ số 90+</span><div class="chips">`+
      c.players.map(i=>`<span class="chip" data-i="${i}">${playerLabel(i)}</span>`).join('')+'</div>';
    info.querySelectorAll('.chip').forEach(x=>x.onclick=()=>{select(+x.dataset.i);apply()});
    apply();});
};
document.getElementById('corrBtn').onclick=()=>{
  const chip=(c,kind,k)=>`<span class="chip" data-kind="${kind}" data-k="${k}">${D.stats[c.a]} + ${D.stats[c.b]} · r=${c.r.toFixed(2)}</span>`;
  info.innerHTML='<span class="big">🔗 Thường cùng cao</span><div class="chips">'+
    D.correlations.positive.map((c,k)=>chip(c,'positive',k)).join('')+'</div>'+
    '<span class="big">↔️ Thường ngược nhau</span><div class="chips">'+
    D.correlations.negative.map((c,k)=>chip(c,'negative',k)).join('')+'</div>';
  info.querySelectorAll('.chip').forEach(ch=>ch.onclick=()=>{
    const c=D.correlations[ch.dataset.kind][+ch.dataset.k];
    modeSel.value='twostat';xSel.value=c.a;ySel.value=c.b;
    highlightSet=new Set(c.players);sel=-1;refreshMode();
    const note=c.r>=0?'sáng lên là người cao cả hai chỉ số':'sáng lên là người cao chỉ số đầu, thấp chỉ số sau';
    info.innerHTML=`<span class="big">${D.stats[c.a]} + ${D.stats[c.b]}</span><span>r=${c.r.toFixed(2)} · ${note}</span><div class="chips">`+
      c.players.map(i=>`<span class="chip" data-i="${i}">${playerLabel(i)}</span>`).join('')+'</div>';
    info.querySelectorAll('.chip').forEach(x=>x.onclick=()=>{select(+x.dataset.i);apply()});
    apply();});
};
layout();fit();apply();
</script>
"""
