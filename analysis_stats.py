# -*- coding: utf-8 -*-
"""Phân tích Stats — chỉ Player/Rating/Position + 26 F stats.

6 mục: Tổng quan, Phân bố theo vị trí, Top/Bottom, Archetype Clustering,
Tra cứu cầu thủ, So sánh cầu thủ. Không dùng build/booster/skill/precise/meta.
"""
import hashlib

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (calinski_harabasz_score, davies_bouldin_score,
                             silhouette_samples, silhouette_score)
from sklearn.mixture import GaussianMixture

STATS = [
    'Offensive Awareness', 'Ball Control', 'Dribbling', 'Tight Possession',
    'Low Pass', 'Lofted Pass', 'Finishing', 'Heading', 'Place Kicking', 'Curl',
    'Defensive Awareness', 'Defensive Engagement', 'Tackling', 'Aggression',
    'Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes', 'GK Reach',
    'Speed', 'Acceleration', 'Kicking Power', 'Jump', 'Physical Contact',
    'Balance', 'Stamina',
]
# 8 nhóm vị trí theo spec; SS gộp vào CF, LMF/RMF gộp vào nhóm cánh để
# không cầu thủ nào bị loại khỏi phân tích.
GROUP_OF = {
    'GK': 'GK', 'CB': 'CB', 'LB': 'LB/RB', 'RB': 'LB/RB', 'DMF': 'DMF',
    'CMF': 'CMF', 'AMF': 'AMF', 'LMF': 'LWF/RWF', 'RMF': 'LWF/RWF',
    'LWF': 'LWF/RWF', 'RWF': 'LWF/RWF', 'SS': 'CF', 'CF': 'CF',
}
GROUPS = ['CB', 'LB/RB', 'DMF', 'CMF', 'AMF', 'LWF/RWF', 'CF', 'GK']
GROUP_LABEL = {'CF': 'CF (+SS)', 'LWF/RWF': 'LWF/RWF (+LMF/RMF)'}
RELEVANT = {
    'GK': ['Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes',
           'GK Reach', 'Jump', 'Physical Contact', 'Low Pass', 'Lofted Pass'],
    'CB': ['Defensive Awareness', 'Defensive Engagement', 'Tackling',
           'Aggression', 'Speed', 'Acceleration', 'Jump', 'Physical Contact',
           'Heading', 'Low Pass', 'Ball Control'],
    'LB/RB': ['Defensive Awareness', 'Defensive Engagement', 'Tackling',
              'Speed', 'Acceleration', 'Stamina', 'Low Pass', 'Lofted Pass',
              'Curl', 'Dribbling', 'Ball Control'],
    'DMF': ['Defensive Awareness', 'Defensive Engagement', 'Tackling',
            'Aggression', 'Low Pass', 'Lofted Pass', 'Ball Control',
            'Tight Possession', 'Physical Contact', 'Stamina', 'Speed'],
    'CMF': ['Low Pass', 'Lofted Pass', 'Ball Control', 'Dribbling',
            'Tight Possession', 'Offensive Awareness', 'Stamina',
            'Defensive Awareness', 'Tackling', 'Speed', 'Acceleration'],
    'AMF': ['Offensive Awareness', 'Ball Control', 'Dribbling',
            'Tight Possession', 'Low Pass', 'Lofted Pass', 'Finishing',
            'Curl', 'Speed', 'Acceleration', 'Balance'],
    'LWF/RWF': ['Speed', 'Acceleration', 'Dribbling', 'Ball Control',
                'Offensive Awareness', 'Finishing', 'Low Pass', 'Lofted Pass',
                'Curl', 'Stamina', 'Balance'],
    'CF': ['Offensive Awareness', 'Finishing', 'Heading', 'Speed',
           'Acceleration', 'Physical Contact', 'Jump', 'Kicking Power',
           'Ball Control', 'Dribbling', 'Tight Possession', 'Balance'],
}
THEMES = [
    ('Phản xạ thủ môn', ['GK Reflexes', 'GK Parrying', 'Goalkeeping']),
    ('Bắt bóng chắc tay', ['GK Catching', 'GK Reach', 'Jump']),
    ('Phòng ngự', ['Defensive Awareness', 'Defensive Engagement', 'Tackling']),
    ('Tốc độ', ['Speed', 'Acceleration']),
    ('Dứt điểm', ['Finishing', 'Offensive Awareness', 'Kicking Power']),
    ('Không chiến', ['Heading', 'Jump', 'Physical Contact']),
    ('Thể chất', ['Physical Contact', 'Stamina', 'Aggression']),
    ('Chuyền bóng', ['Low Pass', 'Lofted Pass']),
    ('Kỹ thuật', ['Ball Control', 'Dribbling', 'Tight Possession', 'Balance']),
    ('Tạt bóng', ['Lofted Pass', 'Curl']),
]


def prepare(df):
    out = pd.DataFrame({
        'Player': df['Player'].astype(str),
        'Rating': pd.to_numeric(df['Rating'], errors='coerce'),
        'Position': df['Position'].astype(str).str.strip().str.upper(),
    })
    for s in STATS:
        col = f'F {s}'
        out[s] = pd.to_numeric(df[col], errors='coerce') if col in df.columns else np.nan
    out['Group'] = out['Position'].map(GROUP_OF)
    out = out[out['Group'].notna() & out[STATS].notna().any(axis=1)].copy()
    return out.reset_index(drop=True)


def _fingerprint(data):
    return hashlib.md5(pd.util.hash_pandas_object(data, index=True).values.tobytes()).hexdigest()


def _zframe(frame, stats):
    mu, sd = frame[stats].mean(), frame[stats].std(ddof=0).replace(0, 1)
    return (frame[stats] - mu) / sd, mu, sd


def _radar(traces, title=''):
    fig = go.Figure()
    for name, vals in traces:
        fig.add_trace(go.Scatterpolar(r=list(vals) + [vals[0]],
                                      theta=STATS + [STATS[0]],
                                      fill='toself', name=name, opacity=0.75))
    fig.update_layout(title=title, polar=dict(radialaxis=dict(range=[0, 110])),
                      height=560, margin=dict(l=70, r=70, t=50, b=40),
                      legend=dict(orientation='h'))
    return fig


def _label(row):
    return f"{row['Player']} · {row['Position']} · {int(row['Rating'])}"


# ---------------------------------------------------------------- clustering
def _align(reference, labels, k):
    """Đổi nhãn thuật toán khác về hệ nhãn K-means theo overlap lớn nhất."""
    overlap = np.zeros((k, k), dtype=int)
    for a, b in zip(reference, labels):
        overlap[a, b] += 1
    rows, cols = linear_sum_assignment(-overlap)
    mapping = {int(c): int(r) for r, c in zip(rows, cols)}
    return np.array([mapping[int(x)] for x in labels])


def _choose_k(X, kmax):
    rows, votes = [], {}
    inertias = []
    for k in range(2, kmax + 1):
        km = KMeans(n_clusters=k, n_init=20, random_state=42).fit(X)
        inertias.append(km.inertia_)
        rows.append({'K': k,
                     'Silhouette': silhouette_score(X, km.labels_),
                     'Calinski-Harabasz': calinski_harabasz_score(X, km.labels_),
                     'Davies-Bouldin': davies_bouldin_score(X, km.labels_),
                     'Inertia': km.inertia_})
    table = pd.DataFrame(rows)
    # elbow: điểm xa nhất so với đường nối hai đầu inertia
    ks = table['K'].to_numpy(dtype=float)
    ins = np.array(inertias)
    if len(ks) > 2:
        p1, p2 = np.array([ks[0], ins[0]]), np.array([ks[-1], ins[-1]])
        dist = np.abs(np.cross(p2 - p1, p1 - np.column_stack([ks, ins]))) / np.linalg.norm(p2 - p1)
        elbow_k = int(ks[int(np.argmax(dist))])
    else:
        elbow_k = int(ks[0])
    picks = {
        'Silhouette': int(table.loc[table['Silhouette'].idxmax(), 'K']),
        'Elbow': elbow_k,
        'Calinski-Harabasz': int(table.loc[table['Calinski-Harabasz'].idxmax(), 'K']),
        'Davies-Bouldin': int(table.loc[table['Davies-Bouldin'].idxmin(), 'K']),
    }
    for k in picks.values():
        votes[k] = votes.get(k, 0) + 1
    # hòa phiếu: ưu tiên silhouette cao hơn
    best = max(votes, key=lambda k: (votes[k],
                 float(table.loc[table['K'] == k, 'Silhouette'].iloc[0])))
    return int(best), table, picks


def _archetype_names(centroids_z, stats, group):
    names, used = [], {}
    for c in centroids_z:
        z = dict(zip(stats, c))
        scored = []
        for theme, tstats in THEMES:
            if group != 'GK' and theme in ('Phản xạ thủ môn', 'Bắt bóng chắc tay'):
                continue
            vals = [z[s] for s in tstats if s in z]
            if vals:
                scored.append((float(np.mean(vals)), theme))
        scored.sort(reverse=True)
        if not scored or scored[0][0] < 0.30:
            base = 'Cân bằng'
        elif len(scored) > 1 and scored[1][0] >= 0.55:
            base = f"{scored[0][1]} + {scored[1][1]}"
        else:
            base = scored[0][1]
        name = f"{group} {base}"
        used[name] = used.get(name, 0) + 1
        if used[name] > 1:
            name = f"{name} {used[name]}"
        names.append(name)
    return names


@st.cache_data(show_spinner=False)
def cluster_group(data, group):
    """data: cầu thủ của 1 nhóm vị trí (Player/Rating/Position/Group+26 stats)."""
    stats = RELEVANT[group]
    frame = data.copy()
    # thiếu stat hiếm: điền median của nhóm để không loại cầu thủ
    frame[STATS] = frame[STATS].fillna(frame[STATS].median())
    z_all, mu_all, sd_all = _zframe(frame, STATS)
    X = z_all[stats].to_numpy(dtype=float)
    n = len(frame)
    kmax = int(max(2, min(6, n // 8))) if n >= 16 else 2
    k, k_table, k_picks = _choose_k(X, kmax) if n >= 8 else (1, pd.DataFrame(), {})

    if k == 1:
        labels_km = labels_hc = labels_gm = np.zeros(n, dtype=int)
        gmm_proba = np.ones((n, 1))
        sil = {'K-means': np.nan, 'Hierarchical': np.nan, 'GMM': np.nan}
    else:
        km = KMeans(n_clusters=k, n_init=30, random_state=42).fit(X)
        labels_km = km.labels_
        hc = AgglomerativeClustering(n_clusters=k, linkage='ward').fit(X)
        labels_hc = _align(labels_km, hc.labels_, k)
        gm = GaussianMixture(n_components=k, covariance_type='diag',
                             n_init=5, random_state=42).fit(X)
        labels_gm_raw = gm.predict(X)
        labels_gm = _align(labels_km, labels_gm_raw, k)
        # xác suất GMM đổi cột theo cùng phép align
        overlap = np.zeros((k, k), dtype=int)
        for a, b in zip(labels_km, labels_gm_raw):
            overlap[a, b] += 1
        r, c = linear_sum_assignment(-overlap)
        gmm_proba = np.zeros((n, k))
        for rr, cc in zip(r, c):
            gmm_proba[:, rr] = gm.predict_proba(X)[:, cc]
        def _sil(labels):
            return float(silhouette_score(X, labels)) if len(set(labels)) > 1 else np.nan
        sil = {'K-means': _sil(labels_km), 'Hierarchical': _sil(labels_hc),
               'GMM': _sil(labels_gm)}

    stacked = np.column_stack([labels_km, labels_hc, labels_gm])
    consensus, stability = [], []
    for row in stacked:
        vals, counts = np.unique(row, return_counts=True)
        consensus.append(int(vals[np.argmax(counts)]))
        stability.append(int(counts.max()))
    consensus, stability = np.array(consensus), np.array(stability)

    # centroid consensus (z của stat liên quan + mean gốc 26 stats)
    centroids_z, means_raw = [], []
    for c in range(k):
        mask = consensus == c
        centroids_z.append(X[mask].mean(axis=0) if mask.any() else np.zeros(len(stats)))
        means_raw.append(frame.loc[mask, STATS].mean() if mask.any()
                         else frame[STATS].mean())
    names = _archetype_names(centroids_z, stats, group)

    dist = np.array([np.linalg.norm(X[i] - centroids_z[consensus[i]])
                     for i in range(n)])
    try:
        sil_each = silhouette_samples(X, consensus) if k > 1 and min(
            np.bincount(consensus, minlength=k)) > 1 else np.full(n, np.nan)
    except Exception:
        sil_each = np.full(n, np.nan)
    pca = PCA(n_components=2, random_state=42).fit(X) if n > 2 else None
    coords = pca.transform(X) if pca is not None else np.zeros((n, 2))

    result = frame.copy()
    result['Archetype'] = [names[c] for c in consensus]
    result['Cluster'] = consensus
    result['Stability'] = stability
    result['DistanceToCentroid'] = dist
    result['Silhouette'] = sil_each
    result['GMMProbability'] = [gmm_proba[i, consensus[i]] for i in range(n)]
    result['PCA1'], result['PCA2'] = coords[:, 0], coords[:, 1]
    return {
        'frame': result, 'k': k, 'k_table': k_table, 'k_picks': k_picks,
        'silhouette': sil, 'names': names, 'stats': stats,
        'centroids_z': centroids_z, 'means_raw': means_raw,
        'gmm_proba': gmm_proba, 'z_all': z_all,
        'pca_var': list(pca.explained_variance_ratio_) if pca is not None else [0, 0],
        'labels': {'K-means': labels_km, 'Hierarchical': labels_hc, 'GMM': labels_gm},
    }


# ------------------------------------------------------------------- sections
def _overview(data):
    st.subheader('1 · Tổng quan 26 stats')
    rows = []
    for s in STATS:
        v = data[s].dropna()
        rows.append({'Stat': s, 'Mean': v.mean(), 'Median': v.median(),
                     'Std': v.std(), 'Min': v.min(), 'Max': v.max(),
                     'Q1': v.quantile(.25), 'Q3': v.quantile(.75),
                     '≥90': int((v >= 90).sum()), '≥95': int((v >= 95).sum())})
    table = pd.DataFrame(rows)
    st.caption(f"{len(data)} thẻ · chỉ 26 F stats")
    st.dataframe(table.round(2), use_container_width=True, hide_index=True)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown('**Xếp hạng theo Mean**')
        st.dataframe(table.sort_values('Mean', ascending=False)[['Stat', 'Mean']]
                     .round(2), use_container_width=True, hide_index=True)
    with c2:
        st.markdown('**Xếp hạng theo độ phân tán (Std)**')
        st.dataframe(table.sort_values('Std', ascending=False)[['Stat', 'Std']]
                     .round(2), use_container_width=True, hide_index=True)
    stat = st.selectbox('Stat xem histogram', STATS, key='an_hist_stat')
    st.plotly_chart(px.histogram(data, x=stat, nbins=30,
                                 title=f'Histogram {stat}'),
                    use_container_width=True)
    st.markdown('**Heatmap tương quan 26×26**')
    corr = data[STATS].corr()
    fig = px.imshow(corr, color_continuous_scale='RdBu_r', zmin=-1, zmax=1,
                    aspect='auto', height=760)
    fig.update_xaxes(tickangle=45)
    st.plotly_chart(fig, use_container_width=True)


def _by_position(data):
    st.subheader('2 · Phân bố theo vị trí')
    chosen = st.multiselect('Chọn stat', STATS,
                            default=['Speed', 'Finishing', 'Tackling'],
                            key='an_pos_stats')
    focus = st.selectbox('Nhóm vị trí focus', ['Tất cả'] + GROUPS,
                         key='an_pos_focus')
    plot_data = data if focus == 'Tất cả' else data[data['Group'] == focus]
    for s in chosen:
        st.plotly_chart(px.box(plot_data, x='Group', y=s, points='outliers',
                               category_orders={'Group': GROUPS},
                               title=f'{s} theo nhóm vị trí'),
                        use_container_width=True)
    if chosen:
        st.markdown('**Mean / Median từng stat × nhóm vị trí**')
        agg = data.groupby('Group')[chosen].agg(['mean', 'median'])
        agg.columns = [f'{s} ({f})' for s, f in agg.columns]
        st.dataframe(agg.reindex(GROUPS).round(1), use_container_width=True)
    means = data.groupby('Group')[STATS].mean().reindex(GROUPS)
    diff = means - data[STATS].mean()
    st.markdown('**Stat đặc trưng nhất cho từng vị trí** '
                '(mean vị trí − mean toàn database)')
    rows = []
    for g in GROUPS:
        if g not in diff.index or diff.loc[g].isna().all():
            continue
        top = diff.loc[g].nlargest(5)
        low = diff.loc[g].nsmallest(3)
        rows.append({'Nhóm vị trí': GROUP_LABEL.get(g, g),
                     'Số thẻ': int((data['Group'] == g).sum()),
                     'Nổi bật nhất': ', '.join(f'{s} {v:+.1f}' for s, v in top.items()),
                     'Thấp nhất': ', '.join(f'{s} {v:+.1f}' for s, v in low.items())})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    mode = st.radio('Heatmap 8 vị trí × 26 stats', ['Mean', 'Z-score'],
                    horizontal=True, key='an_pos_heat')
    heat = means if mode == 'Mean' else diff / data[STATS].std(ddof=0)
    fig = px.imshow(heat, color_continuous_scale='RdYlGn', aspect='auto',
                    height=520, labels=dict(color=mode))
    fig.update_xaxes(tickangle=45)
    st.plotly_chart(fig, use_container_width=True)


def _top_bottom(data):
    st.subheader('3 · Top / Bottom theo stat')
    c1, c2, c3 = st.columns(3)
    stat = c1.selectbox('Stat', STATS, key='an_tb_stat')
    n = c2.slider('N', 5, 50, 10, key='an_tb_n')
    pos = c3.selectbox('Lọc vị trí', ['Tất cả'] + GROUPS, key='an_tb_pos')
    pool = data if pos == 'Tất cả' else data[data['Group'] == pos]
    pool = pool.dropna(subset=[stat])
    cols = ['Player', 'Position', 'Rating', stat]
    top = pool.nlargest(n, stat)[cols]
    bottom = pool.nsmallest(n, stat)[cols]
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f'**Top {n} {stat}**')
        st.dataframe(top, use_container_width=True, hide_index=True)
    with c2:
        st.markdown(f'**Bottom {n} {stat}**')
        st.dataframe(bottom, use_container_width=True, hide_index=True)
    both = pd.concat([top.assign(Nhóm='Top'), bottom.assign(Nhóm='Bottom')])
    st.plotly_chart(px.bar(both, x=stat, y='Player', color='Nhóm',
                           orientation='h', height=max(420, 22 * len(both)),
                           title=f'Top/Bottom {stat}'),
                    use_container_width=True)
    st.markdown('**Top 1 của mỗi stat (26 stats)**')
    rows = []
    for s in STATS:
        idx = data[s].idxmax()
        r = data.loc[idx]
        rows.append({'Stat': s, 'Cầu thủ': r['Player'], 'Vị trí': r['Position'],
                     'Rating': int(r['Rating']), 'Giá trị': r[s]})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def _clustering(data):
    st.subheader('4 · Archetype Clustering')
    group = st.selectbox('Nhóm vị trí', GROUPS, key='an_cl_group',
                         format_func=lambda g: GROUP_LABEL.get(g, g))
    subset = data[data['Group'] == group].reset_index(drop=True)
    if len(subset) < 4:
        st.warning(f'Nhóm {group} chỉ có {len(subset)} thẻ, chưa đủ để cluster.')
        return None
    with st.spinner(f'Đang cluster {group} ({len(subset)} thẻ)…'):
        res = cluster_group(subset, group)
    frame, k, names = res['frame'], res['k'], res['names']
    st.caption('Stat liên quan (equal weight, z-score trong nhóm): '
               + ', '.join(res['stats']))
    stab = frame['Stability'].value_counts().reindex([3, 2, 1]).fillna(0)
    c = st.columns(4)
    c[0].metric('K', k)
    c[1].metric('Stability 3', f"{stab[3]:.0f} ({stab[3]/len(frame)*100:.0f}%)")
    c[2].metric('Stability 2', f"{stab[2]:.0f} ({stab[2]/len(frame)*100:.0f}%)")
    c[3].metric('Stability 1', f"{stab[1]:.0f} ({stab[1]/len(frame)*100:.0f}%)")
    if res['k_picks']:
        st.markdown('**Chọn K (voting silhouette + elbow + CH + DB):** '
                    + ' · '.join(f'{m} → K={v}' for m, v in res['k_picks'].items())
                    + f" → **K={k}**")
        st.dataframe(res['k_table'].round(3), use_container_width=True,
                     hide_index=True)
    st.markdown('**Silhouette từng thuật toán:** ' + ' · '.join(
        f"{m} {v:.3f}" if pd.notna(v) else f'{m} —'
        for m, v in res['silhouette'].items()))

    f1, f2 = st.columns(2)
    arch_filter = f1.multiselect('Lọc archetype', names, default=names,
                                 key=f'an_cl_arch_{group}')
    stab_filter = f2.multiselect('Lọc stability', [3, 2, 1], default=[3, 2, 1],
                                 key=f'an_cl_stab_{group}')
    view = frame[frame['Archetype'].isin(arch_filter)
                 & frame['Stability'].isin(stab_filter)]

    st.markdown('**B1 · Bảng gán nhãn**')
    st.dataframe(view[['Player', 'Position', 'Rating', 'Archetype', 'Stability']]
                 .sort_values(['Archetype', 'Rating'], ascending=[True, False]),
                 use_container_width=True, hide_index=True)
    st.markdown('**B2 · Danh sách nhóm**')
    rows = []
    for name in names:
        members = frame[frame['Archetype'] == name]
        rows.append({'Archetype': name, 'Số cầu thủ': len(members),
                     'Cầu thủ': ', '.join(members.sort_values(
                         'Rating', ascending=False)['Player'])})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.markdown('**B3 · Đại diện tiêu biểu** (gần centroid nhất)')
    rows = []
    for name in names:
        reps = frame[frame['Archetype'] == name].nsmallest(5, 'DistanceToCentroid')
        rows.append({'Archetype': name,
                     'Đại diện': ', '.join(
                         f"{r['Player']} ({int(r['Rating'])}, stability {int(r['Stability'])})"
                         for _, r in reps.iterrows())})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown('**B4 · Đặc điểm nhóm**')
    zmeans = pd.DataFrame(
        [dict(zip(STATS, (res['means_raw'][i] - frame[STATS].mean())
                  / frame[STATS].std(ddof=0).replace(0, 1)))
         for i in range(k)], index=names)
    raw_means = pd.DataFrame([dict(res['means_raw'][i]) for i in range(k)],
                             index=names)[STATS]
    toggle = st.radio('Bảng 26 stats trung bình', ['Giá trị gốc', 'Z-score'],
                      horizontal=True, key=f'an_cl_toggle_{group}')
    st.dataframe((raw_means if toggle == 'Giá trị gốc' else zmeans).round(2),
                 use_container_width=True)
    for name in names:
        z = zmeans.loc[name]
        strong = ', '.join(f'{s} {v:+.2f}' for s, v in z.nlargest(5).items())
        weak = ', '.join(f'{s} {v:+.2f}' for s, v in z.nsmallest(5).items())
        st.markdown(f"- **{name}** ({int((frame['Archetype'] == name).sum())} thẻ): "
                    f"mạnh nhất {strong}; yếu nhất {weak}.")

    st.markdown('**B5 · Biểu đồ**')
    counts = frame['Archetype'].value_counts().reindex(names)
    st.plotly_chart(px.bar(x=counts.index, y=counts.values,
                           labels={'x': 'Archetype', 'y': 'Số cầu thủ'},
                           title='Số cầu thủ mỗi archetype'),
                    use_container_width=True)
    st.plotly_chart(_radar([(names[i], list(raw_means.iloc[i]))
                            for i in range(k)],
                           'Radar 26 stats trung bình từng archetype'),
                    use_container_width=True)
    fig = px.imshow(zmeans, color_continuous_scale='RdYlGn', aspect='auto',
                    height=460, labels=dict(color='Z-score'))
    fig.update_xaxes(tickangle=45)
    st.plotly_chart(fig, use_container_width=True)
    st.plotly_chart(px.scatter(
        frame, x='PCA1', y='PCA2', color='Archetype', symbol='Stability',
        hover_name='Player', hover_data=['Position', 'Rating'],
        title=(f"PCA 2D (PC1 {res['pca_var'][0]*100:.0f}% · "
               f"PC2 {res['pca_var'][1]*100:.0f}% variance)")),
        use_container_width=True)

    st.markdown('**B6 · Xếp hạng mức độ điển hình**')
    typical = view.copy()
    typical['Điển hình'] = 1 / (1 + typical['DistanceToCentroid'])
    st.dataframe(typical.sort_values('DistanceToCentroid')[
        ['Player', 'Position', 'Rating', 'Archetype', 'Stability', 'Điển hình',
         'DistanceToCentroid', 'Silhouette', 'GMMProbability']].round(3),
        use_container_width=True, hide_index=True)

    export = frame[['Player', 'Rating', 'Position', 'Group', 'Archetype',
                    'Stability'] + STATS].copy()
    for s in STATS:
        export[f'Z {s}'] = res['z_all'][s].to_numpy()
    st.download_button('⬇️ Download bảng gán nhãn + 26 stats + z-score (CSV)',
                       export.to_csv(index=False).encode('utf-8-sig'),
                       f'archetype_{group.replace("/", "-")}.csv', 'text/csv')
    return res


def _lookup(data):
    st.subheader('5 · Tra cứu cầu thủ')
    query = st.text_input('Tìm tên cầu thủ', key='an_lookup_q')
    pool = data[data['Player'].str.contains(query, case=False, na=False)] \
        if query else data
    if pool.empty:
        st.info('Không tìm thấy cầu thủ.')
        return
    pool = pool.sort_values('Rating', ascending=False)
    idx = st.selectbox('Cầu thủ', list(pool.index), key='an_lookup_player',
                       format_func=lambda i: _label(data.loc[i]))
    row = data.loc[idx]
    group = row['Group']
    subset = data[data['Group'] == group].reset_index(drop=True)
    res = cluster_group(subset, group)
    frame = res['frame']
    me = frame[(frame['Player'] == row['Player'])
               & (frame['Position'] == row['Position'])
               & (frame['Rating'] == row['Rating'])]
    st.markdown(f"### {row['Player']} · {row['Position']} · Rating {int(row['Rating'])}")
    group_mean = subset[STATS].mean()
    z = (row[STATS] - group_mean) / subset[STATS].std(ddof=0).replace(0, 1)
    table = pd.DataFrame({'Stat': STATS, 'Giá trị': row[STATS].to_numpy(),
                          f'TB {group}': group_mean.to_numpy(),
                          'Chênh': (row[STATS] - group_mean).to_numpy(),
                          'Z-score': z.to_numpy()})
    c1, c2 = st.columns([1, 1])
    with c1:
        st.dataframe(table.round(2), use_container_width=True, hide_index=True)
    with c2:
        st.plotly_chart(_radar([(row['Player'], list(row[STATS])),
                                (f'TB {group}', list(group_mean))],
                               'Radar 26 stats'), use_container_width=True)
    if not me.empty:
        me = me.iloc[0]
        st.markdown(f"**Archetype:** {me['Archetype']} · **Stability:** "
                    f"{int(me['Stability'])}/3 · **Xác suất GMM:** "
                    f"{me['GMMProbability']*100:.0f}%")
        pos_in_frame = frame.index[(frame['Player'] == row['Player'])
                                   & (frame['Position'] == row['Position'])
                                   & (frame['Rating'] == row['Rating'])][0]
        proba = res['gmm_proba'][frame.index.get_loc(pos_in_frame)]
        st.dataframe(pd.DataFrame({'Archetype': res['names'],
                                   'Xác suất GMM': proba}).round(3),
                     use_container_width=True, hide_index=True)
    metric = st.radio('Metric tương tự', ['Euclidean', 'Cosine'],
                      horizontal=True, key='an_lookup_metric')
    z_all, _, _ = _zframe(subset.fillna(subset.median(numeric_only=True)), STATS)
    mine = z_all[(subset['Player'] == row['Player'])
                 & (subset['Position'] == row['Position'])
                 & (subset['Rating'] == row['Rating'])]
    if not mine.empty:
        vec = mine.iloc[0].to_numpy(dtype=float)
        mat = z_all.to_numpy(dtype=float)
        if metric == 'Euclidean':
            score = np.linalg.norm(mat - vec, axis=1)
            order = np.argsort(score)
            score_label = 'Khoảng cách'
        else:
            denom = np.linalg.norm(mat, axis=1) * np.linalg.norm(vec)
            score = np.where(denom == 0, 0, mat @ vec / np.where(denom == 0, 1, denom))
            order = np.argsort(-score)
            score_label = 'Cosine'
        rows = []
        for j in order:
            other = subset.iloc[j]
            if (other['Player'] == row['Player']
                    and other['Position'] == row['Position']
                    and other['Rating'] == row['Rating']):
                continue
            rows.append({'Cầu thủ': other['Player'], 'Vị trí': other['Position'],
                         'Rating': int(other['Rating']), score_label: round(float(score[j]), 3)})
            if len(rows) == 5:
                break
        st.markdown(f'**Top 5 tương tự trong nhóm {GROUP_LABEL.get(group, group)}** '
                    f'({metric} trên z-score 26 stats)')
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def _compare(data):
    st.subheader('6 · So sánh cầu thủ')
    ordered = data.sort_values('Rating', ascending=False)
    picks = st.multiselect('Chọn 2–4 cầu thủ', list(ordered.index),
                           max_selections=4, key='an_compare_picks',
                           format_func=lambda i: _label(data.loc[i]))
    if len(picks) < 2:
        st.info('Chọn ít nhất 2 cầu thủ.')
        return
    mode = st.radio('Giá trị', ['Giá trị gốc', 'Z-score'], horizontal=True,
                    key='an_compare_mode')
    rows, traces = {}, []
    for i in picks:
        row = data.loc[i]
        name = _label(row)
        if mode == 'Z-score':
            subset = data[data['Group'] == row['Group']]
            vals = (row[STATS] - subset[STATS].mean()) / \
                subset[STATS].std(ddof=0).replace(0, 1)
        else:
            vals = row[STATS]
        rows[name] = vals.to_numpy(dtype=float)
        traces.append((name, list(row[STATS])))
    table = pd.DataFrame(rows, index=STATS)
    table['Cao nhất'] = table.idxmax(axis=1)
    st.dataframe(table.round(2), use_container_width=True)
    st.plotly_chart(_radar(traces, 'Radar 26 stats'), use_container_width=True)
    long = table.drop(columns=['Cao nhất']).reset_index(names='Stat').melt(
        id_vars='Stat', var_name='Cầu thủ', value_name='Giá trị')
    st.plotly_chart(px.bar(long, x='Stat', y='Giá trị', color='Cầu thủ',
                           barmode='group', height=560,
                           title='So sánh từng stat'),
                    use_container_width=True)
    st.markdown('**Khác biệt từng stat** (cao nhất − thấp nhất)')
    raw = pd.DataFrame({ _label(data.loc[i]): data.loc[i, STATS].to_numpy(dtype=float)
                         for i in picks}, index=STATS)
    diff = pd.DataFrame({'Cao nhất': raw.idxmax(axis=1), 'Max': raw.max(axis=1),
                         'Thấp nhất': raw.idxmin(axis=1), 'Min': raw.min(axis=1),
                         'Chênh': raw.max(axis=1) - raw.min(axis=1)})
    st.dataframe(diff.round(1), use_container_width=True)
    groups = {data.loc[i, 'Group'] for i in picks}
    if len(groups) == 1:
        group = groups.pop()
        subset = data[data['Group'] == group].reset_index(drop=True)
        res = cluster_group(subset, group)
        frame = res['frame']
        rows, archs = [], set()
        for i in picks:
            row = data.loc[i]
            me = frame[(frame['Player'] == row['Player'])
                       & (frame['Position'] == row['Position'])
                       & (frame['Rating'] == row['Rating'])]
            if not me.empty:
                me = me.iloc[0]
                archs.add(me['Archetype'])
                rows.append({'Cầu thủ': row['Player'], 'Archetype': me['Archetype'],
                             'Stability': int(me['Stability'])})
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True,
                         hide_index=True)
            if len(archs) > 1:
                st.warning('⚠️ Các cầu thủ thuộc archetype khác nhau.')


def render_analysis(df):
    st.header('📈 Phân tích Stats')
    data = prepare(df)
    if data.empty:
        st.warning('Chưa có chỉ số F đã lưu.')
        return
    st.caption('Chỉ dùng Player · Rating · Position + 26 F stats. '
               'SS gộp nhóm CF, LMF/RMF gộp nhóm cánh.')
    section = st.radio(
        'Mục phân tích',
        ['1 · Tổng quan', '2 · Phân bố theo vị trí', '3 · Top/Bottom',
         '4 · Archetype Clustering', '5 · Tra cứu cầu thủ', '6 · So sánh'],
        horizontal=True, label_visibility='collapsed', key='analysis_section_v2')
    if section.startswith('1'):
        _overview(data)
    elif section.startswith('2'):
        _by_position(data)
    elif section.startswith('3'):
        _top_bottom(data)
    elif section.startswith('4'):
        _clustering(data)
    elif section.startswith('5'):
        _lookup(data)
    else:
        _compare(data)
