# -*- coding: utf-8 -*-
"""ef_ui — split verbatim from app.py (2026-12-26 refactor).
Code moved without behavior/UI/rules changes; see app.py for entry point.
"""
import json
import random
import re
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from ef_calculator import (
    _CALC_ALL_STATS,
    _CALC_DEFAULT_STATS,
    _CALC_GROUPS,
    _CALC_HEIGHT_COEF,
    _CALC_NORMAL_BOOSTERS,
    _CALC_STAT_COEF,
)
from ef_data import (
    HEADERS,
    PROTECTED_CLUBS,
    _F_STAT_ORDER,
    _build_pesdb_player_url,
    _enrich_build_peak,
    _extract_featured_pack_from_player_html,
    _extract_pack_player_links,
    _is_peak_booster_card,
    _is_total_package,
    _normalize_booster_type,
    _write_build_fields,
    apply_base_cache,
    apply_club_league_booster,
    apply_national_booster,
    apply_saved_build,
    calculate_top23_count,
    extract_full_player_info,
    extract_pesdb_player_id,
    fetch_efhub_fallback_html,
    fetch_pesdb_raw_html,
    make_pesdb_player_image_url,
    save_data_to_gsheet,
    sync_build_familiarity,
    target_clubs,
    target_leagues,
    target_nations,
)
from ef_skills import (
    get_player_positions,
    get_position_recommended_skills,
    is_bench_player,
    normalize_player_type,
)
# See app.py: guard against Streamlit keeping a stale ef_squad module.
import importlib as _importlib
import ef_squad as _ef_squad_module
if not hasattr(_ef_squad_module, "BARCA_EXTRA_POSITIONS_LOGIC"):
    _importlib.reload(_ef_squad_module)

from ef_squad import (
    ALL_FORMATIONS,
    ALL_FORMATION_COORDS,
    GENERATED_FORMATION_NAMES,
    POSITIONS,
    POSITION_LIMITS,
    POSITION_ORDER,
    POSITION_STYLES,
    _formation_counts,
    _formation_line_counts,
    _generated_formation_coords,
    _get_squad_total_boosted_rating,
    _parse_secondary_positions,
    _squad_secondary_positions,
    auto_build_squad,
    choose_random_category,
    eligible_random_categories,
    find_best_formation_for_team,
    get_random_feasible_formation,
    is_formation_feasible,
    is_valid_edit_position_formation,
    register_custom_formation,
    render_pitch_view,
    second_half_replacements,
    squad_card_key,
    validate_squad_designations,
)
from ef_verdict import (
    _norm_club_key,
    _owned_dup_peak,
    build_squad_based_effective_ratings,
    build_verdict_payload,
    derive_club_league_map,
    evaluate_candidate_pick,
)


formation_editor_component = st.components.v1.declare_component(
    "formation_editor",
    path=str(Path(__file__).resolve().parent / "components" / "formation_editor"),
)

# eFootball.Run build calculator (React app built to a single static file)
efootball_run_component = st.components.v1.declare_component(
    "efootball_run",
    path=str(Path(__file__).resolve().parent / "components" / "efootball_run"),
)

build_calculator_component = st.components.v1.declare_component(
    "build_calculator",
    path=str(Path(__file__).resolve().parent / "components" / "build_calculator"),
)


APP_THEME = {
    "primary": "#7C3AED",
    "secondary": "#F97316",
    "accent": "#22D3EE",
    "bg_gradient": "linear-gradient(135deg, #030712 0%, #0F172A 55%, #1E1B4B 100%)",
    "surface": "rgba(15,23,42,0.85)",
    "card": "rgba(15,23,42,0.75)",
    "border": "rgba(255,255,255,0.08)",
    "text": "#E2E8F0",
    "muted": "#94A3B8"
}

SPECIAL_SQUAD_OPTIONS = [
    ("🦶 The Ambidextrous (2 Chân Như 1)", "ambidextrous"),
    ("🟣 Form Is Temporary (Full POTW)", "potw_only"),
    ("🌍 United Nations (Đa Nation)", "united_nations"),
]
GENERIC_SQUAD_FIELDS = [
    ("Rating", "rating"),
    ("Height", "height"),
    ("Weight", "weight"),
    ("Age", "age"),
    ("Leg Coverage", "leg_coverage"),
    ("Arm Coverage", "arm_coverage"),
    ("Peak Jump Height", "peak_jump_height"),
    ("Torso Collision Width", "torso_collision_width"),
    ("Leg-length Equivalent Height", "leg_length_equivalent_height"),
]
GENERIC_SORT_DIRECTIONS = [
    ("Highest first", "desc"),
    ("Lowest first", "asc"),
]


def inject_modern_ui_theme():
    """Inject modern UI tokens, typography and component styling (Compact Version)."""
    theme = APP_THEME
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Exo+2:wght@400;600;700;800&family=Inter:wght@400;500;600&display=swap');
        
        :root {{
            --epic-grad: linear-gradient(135deg, #FFD700 0%, #B8860B 100%);
            --potw-grad: linear-gradient(135deg, #d946ef 0%, #9333ea 100%);
            --std-grad: linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%);
            --card-bg: rgba(15,23,42,0.95);
        }}

        html, body, [data-testid="stAppViewContainer"] {{
            font-family: 'Inter', sans-serif;
            background: {theme["bg_gradient"]};
            color: {theme["text"]};
        }}

        /* --- COMPACT EFOOTBALL CARD STYLES --- */
        .e-card {{
            position: relative;
            width: 100%;
            /* GIẢM CHIỀU CAO TỪ 280px -> 200px */
            height: 200px !important; 
            border-radius: 8px; /* Bo góc nhỏ hơn xíu */
            overflow: hidden;
            transition: all 0.2s ease-out;
            box-shadow: 0 2px 8px rgba(0,0,0,0.4);
            border: 1px solid rgba(255,255,255,0.1);
            background: var(--card-bg);
            cursor: pointer;
        }}
        
        .e-card:hover {{
            transform: translateY(-3px) scale(1.02);
            box-shadow: 0 8px 16px rgba(0,0,0,0.6);
            border-color: rgba(255,255,255,0.3);
            z-index: 10;
        }}

        /* Rarity Borders - Mỏng hơn (3px) */
        .e-card.epic {{ border-bottom: 3px solid #FFD700; }}
        .e-card.potw {{ border-bottom: 3px solid #d946ef; }}
        .e-card.std {{ border-bottom: 3px solid #3b82f6; }}

        .e-card .card-header {{
            position: relative;
            height: 35px; /* Giảm từ 60px -> 35px */
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 8px;
            background: linear-gradient(180deg, rgba(0,0,0,0.6) 0%, transparent 100%);
            z-index: 2;
        }}

        .e-card .rating-box {{
            font-family: 'Exo 2', sans-serif;
            font-weight: 800;
            font-size: 1.1rem; /* Giảm từ 1.4rem */
            line-height: 1;
            text-shadow: 1px 1px 0px rgba(0,0,0,0.8);
        }}
        
        .e-card.epic .rating-box {{ color: #FFD700; }}
        .e-card.potw .rating-box {{ color: #ff8df5; }}
        .e-card.std .rating-box {{ color: #93c5fd; }}

        .e-card .position-box {{
            font-size: 0.7rem; /* Giảm font */
            font-weight: 700;
            background: rgba(0,0,0,0.6);
            padding: 1px 4px;
            border-radius: 3px;
            color: #fff;
        }}

        .e-card .player-img {{
            width: 100%;
            height: 110px; /* Giảm từ 140px */
            object-fit: contain;
            margin-top: -15px; /* Đẩy ảnh lên cao hơn */
            position: relative;
            z-index: 1;
            filter: drop-shadow(0 3px 3px rgba(0,0,0,0.5));
        }}

        .e-card .card-info {{
            padding: 6px 8px; /* Padding gọn hơn */
            background: rgba(10, 15, 30, 0.9); /* Màu nền đậm hơn để dễ đọc */
            border-top: 1px solid rgba(255,255,255,0.05);
            position: absolute;
            bottom: 0;
            width: 100%;
            height: 55px; /* Cố định chiều cao phần info */
            display: flex;
            flex-direction: column;
            justify-content: center;
        }}

        .e-card .player-name {{
            font-family: 'Exo 2', sans-serif;
            font-weight: 700;
            font-size: 0.85rem; /* Giảm từ 0.95rem */
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            text-align: center;
            margin-bottom: 2px;
            color: white;
        }}

        .e-card .sub-info {{
            display: flex;
            justify-content: space-between;
            font-size: 0.65rem; /* Font rất nhỏ cho thông tin phụ */
            color: #94a3b8;
            align-items: center;
        }}

        /* Shine Effect - Giữ nguyên nhưng chỉnh speed */
        .shine {{
            position: absolute;
            top: 0; left: 0; width: 100%; height: 100%;
            background: linear-gradient(120deg, transparent 30%, rgba(255,255,255,0.1) 50%, transparent 70%);
            background-size: 200% 100%;
            animation: shine 5s infinite linear;
            pointer-events: none;
            z-index: 5;
        }}
        @keyframes shine {{ 0% {{background-position: 100% 0}} 100% {{background-position: -100% 0}} }}

        /* --- STREAMLIT OVERRIDES --- */
        div.stButton > button {{
            border-radius: 4px;
            font-size: 0.8rem;
            padding: 0.25rem 0.5rem;
        }}
        
        </style>
        """,
        unsafe_allow_html=True
    )

def render_efootball_card_html(player_data, width="100%", highlight_metric=None):
    """
    Tạo HTML Card - FIX TRIỆT ĐỂ LỖI CODE BLOCK DO THỤT DÒNG.
    """
    import re
    
    p_name = player_data.get('Player', 'Unknown')
    base_rating = int(player_data.get('Rating', 0) or 0)
    rating = int(player_data.get('Effective_Nation_Rating', base_rating) or base_rating)
    pos = player_data.get('Position', '?')
    p_type = str(player_data.get('Player Type', 'NON-EPIC')).upper()
    action = str(player_data.get('Action', '')).upper()
    
    # --- XỬ LÝ ẢNH ---
    img_url = "https://pesdb.net/assets/img/card/f0.png"
    pid = str(player_data.get('Player ID', '')).strip()
    if not pid or pid == "0" or pid == "":
        purl = str(player_data.get('Player URL', '')).strip()
        match = re.search(r"id=(\d+)", purl) or re.search(r"(\d{5,})", purl)
        if match: pid = match.group(1)
    if pid and pid.isdigit():
        img_url = f"https://pesdb.net/assets/img/card/f{pid}.png"
    custom_img = str(player_data.get('Image', '')).strip()
    if custom_img and custom_img.startswith('http'):
        img_url = custom_img

    # --- MÀU SẮC ---
    card_class = "std"
    bg_gradient = "linear-gradient(180deg, #172554 0%, #020617 100%)" 
    stat_color = "#38bdf8" # Cyan
    
    if "POTW" in p_type or "TRENDING" in p_type:
        card_class = "potw"
        bg_gradient = "linear-gradient(180deg, #581c87 0%, #2e1065 100%)" 
        stat_color = "#e879f9" # Pink
    elif "EPIC" in p_type and "NON" not in p_type:
        card_class = "epic"
        bg_gradient = "linear-gradient(180deg, #713f12 0%, #451a03 100%)" 
        stat_color = "#fbbf24" # Gold

    club = player_data.get('Club', '')
    
    # --- LOGIC ACTION BADGE ---
    top_badge_html = ""
    if "SELL" in action:
        top_badge_html = f'<div style="position:absolute; top:35px; right:5px; background:#ef4444; color:white; font-size:9px; font-weight:bold; padding:2px 6px; border-radius:4px; z-index:4; box-shadow:0 1px 3px rgba(0,0,0,0.5); transform: rotate(5deg);">SELL</div>'
    elif "KEEP" in action:
        top_badge_html = f'<div style="position:absolute; top:35px; right:5px; background:#22c55e; color:white; font-size:9px; font-weight:bold; padding:2px 6px; border-radius:4px; z-index:4; box-shadow:0 1px 3px rgba(0,0,0,0.5); transform: rotate(-5deg);">KEEP</div>'

    booster_badge_html = ""
    if player_data.get('National Booster', False):
        b_peak = player_data.get('Booster Rating 11-23', '') or player_data.get('Effective_Nation_Rating', '')
        if b_peak:
            booster_badge_html = (
                f'<div style="position:absolute; top:5px; left:5px; '
                f'background:#7c3aed; color:white; font-size:8px; '
                f'font-weight:bold; padding:1px 5px; border-radius:3px; '
                f'z-index:5;">⚡{b_peak}</div>'
            )
    
    # --- LOGIC METRIC TAG (QUAN TRỌNG: VIẾT TRÊN 1 DÒNG) ---
    metric_val = ""
    metric_label = ""
    
    if highlight_metric:
        try:
            if highlight_metric == 'Height':
                metric_val = f"{player_data.get('Height', '-')} cm"
            elif highlight_metric == 'Weight':
                metric_val = f"{player_data.get('Weight', '-')} kg"
            elif highlight_metric == 'Age':
                metric_val = f"{player_data.get('Age', '-')} yrs"
            elif highlight_metric in ('Stats 90+', 'Stats 85+', 'Precise') or f'F {highlight_metric}' in player_data:
                _fcol = {'Stats 90+': 'F Stats90', 'Stats 85+': '_stats85', 'Precise': 'F Precise'}.get(highlight_metric, f'F {highlight_metric}')
                _fval = player_data.get(_fcol)
                if _fval is not None and str(_fval).strip() not in ('', 'nan', 'None'):
                    metric_label = highlight_metric
                    metric_val = f"{float(_fval):.2f}" if highlight_metric == 'Precise' else f"{int(float(_fval))}"
        except:
            pass
            
    metric_html = ""
    if metric_val:
        # LƯU Ý: Đoạn này phải viết liền 1 dòng, không được xuống dòng
        label_html = f"<span style='color:#94a3b8; font-weight:500; margin-right:4px'>{metric_label}:</span>" if metric_label else ""
        metric_html = f'<div style="position: absolute; bottom: 58px; left: 50%; transform: translateX(-50%); background: rgba(15, 23, 42, 0.95); color: {stat_color}; font-size: 10px; font-weight: 700; padding: 2px 10px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.2); z-index: 20; white-space: nowrap; box-shadow: 0 4px 6px rgba(0,0,0,0.3); display: flex; align-items: center;">{label_html}<span>{metric_val}</span></div>'

    # --- HTML CARD TỔNG (CŨNG PHẢI 1 DÒNG) ---
    html = f"""<div class="e-card {card_class}" style="background: {bg_gradient}; width: {width};" title="{p_name} | {rating}">{metric_html}{top_badge_html}{booster_badge_html}<div class="shine"></div><div class="card-header"><div class="rating-box">{rating}</div><div class="position-box">{pos}</div></div><img src="{img_url}" class="player-img" onerror="this.src='https://pesdb.net/assets/img/card/f0.png'"><div class="card-info"><div class="player-name">{p_name}</div><div class="sub-info"><span style="opacity:0.9; text-overflow: ellipsis; white-space: nowrap; overflow: hidden; max-width: 70%;">{club}</span><span>{str(player_data.get('Nation', ''))[:3].upper()}</span></div></div></div>"""
    
    return html

@st.dialog("Player Profile", width="large")
def show_player_modal(row):
    """
    Giao diện Scouting Profile - Phiên bản Fix lỗi hiển thị Code Text.
    Lưu ý: Các dòng HTML bên trong f-string phải viết sát lề trái.
    """
    # --- 1. CHUẨN BỊ DỮ LIỆU ---
    p_name = row.get('Player', 'Unknown')
    base_rating = int(row.get('Rating', 0) or 0)
    rating = int(row.get('Effective_Nation_Rating', base_rating) or base_rating)
    pos = row.get('Position', '?')
    style = row.get('Position Style', 'N/A')
    p_type = str(row.get('Player Type', 'Standard')).upper()
    club = row.get('Club', 'Unknown Club')
    nation = row.get('Nation', 'Unknown Nation')
    
    action = str(row.get('Action', 'N/A')).upper()
    reasons = str(row.get('Reasons', 'No analysis yet'))
    
    img_url = row.get('Player URL', '') 
    pid = str(row.get('Player ID', '')).strip()
    if not pid and img_url:
        m = re.search(r"(\d{14,})", str(img_url))
        pid = m.group(1) if m else ""
    real_img = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else "https://pesdb.net/assets/img/card/f0.png"

    # Theme Config
    if "POTW" in p_type or "TRENDING" in p_type:
        accent_color = "#D946EF"
        badge_bg = "linear-gradient(135deg, #701a75 0%, #D946EF 100%)"
        shadow_color = "rgba(217, 70, 239, 0.4)"
    elif "EPIC" in p_type and "NON" not in p_type:
        accent_color = "#F59E0B"
        badge_bg = "linear-gradient(135deg, #78350f 0%, #F59E0B 100%)"
        shadow_color = "rgba(245, 158, 11, 0.4)"
    else:
        accent_color = "#3B82F6"
        badge_bg = "linear-gradient(135deg, #1e3a8a 0%, #3B82F6 100%)"
        shadow_color = "rgba(59, 130, 246, 0.4)"

    def render_stat_bar(label, value_text, max_score=4):
        val = str(value_text).upper()
        score = 1
        if any(x in val for x in ['VERY HIGH', 'REGULARLY', 'UNWAVERING']): score = 4
        elif any(x in val for x in ['HIGH', 'OCCASIONALLY', 'STANDARD']): score = 3
        elif any(x in val for x in ['MEDIUM', 'RARELY']): score = 2
        
        bars = ""
        for i in range(1, max_score + 1):
            bg = accent_color if i <= score else "rgba(255,255,255,0.1)"
            bars += f'<div style="flex:1; height:4px; background:{bg}; border-radius:2px; margin-right:2px;"></div>'
        
        # HTML này phải viết thành 1 dòng hoặc sát lề
        return f"""<div style="margin-bottom: 8px;"><div style="display:flex; justify-content:space-between; font-size:0.8rem; margin-bottom:2px; color:#cbd5e1;"><span>{label}</span><span style="color:{accent_color}; font-weight:600">{value_text}</span></div><div style="display:flex; width:100%;">{bars}</div></div>"""

    # --- 2. XỬ LÝ SKILLS ---
    base_skills = [s.strip() for s in str(row.get('Skills','')).split(',') if s.strip()]
    skills_html = ""
    for s in base_skills: skills_html += f'<span class="pf-skill">{s}</span>'
    if not skills_html: skills_html = '<span style="color:#64748b; font-style:italic;">No skills yet</span>'

    # --- 3. REASONS BLOCK ---
    action_bg = "rgba(34, 197, 94, 0.2)" if "KEEP" in action else "rgba(239, 68, 68, 0.2)"
    action_border = "#22c55e" if "KEEP" in action else "#ef4444"
    action_text = "#4ade80" if "KEEP" in action else "#f87171"

    reasons_html = ""
    if action != "N/A" and action != "":
        # HTML viết sát lề trái
        reasons_html = f"""<div style="margin: 0 20px 10px 20px; padding: 12px; background: {action_bg}; border: 1px solid {action_border}; border-radius: 8px; display: flex; align-items: flex-start; gap: 10px;"><div style="font-weight: 800; font-size: 1.1rem; color: {action_text}; white-space: nowrap;">{action}</div><div style="font-size: 0.9rem; color: #e2e8f0; border-left: 1px solid rgba(255,255,255,0.2); padding-left: 10px; line-height: 1.4;"><div style="font-weight:600; font-size:0.75rem; color:#94a3b8; text-transform:uppercase; margin-bottom:2px;">STRATEGY ANALYSIS</div>{reasons}</div></div>"""

    # --- 4. HTML TỔNG (QUAN TRỌNG: VIẾT SÁT LỀ TRÁI, KHÔNG THỤT ĐẦU DÒNG) ---
    html_content = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&display=swap');
.profile-container {{ font-family: 'Space Grotesk', sans-serif; background: linear-gradient(180deg, rgba(30, 41, 59, 0.95) 0%, rgba(15, 23, 42, 1) 100%); border: 1px solid rgba(255,255,255,0.1); border-radius: 16px; overflow: hidden; box-shadow: 0 0 40px rgba(0,0,0,0.5); color: white; margin-bottom: 10px; }}
.pf-hero {{ position: relative; height: 140px; background: radial-gradient(circle at top right, {shadow_color}, transparent 60%); display: flex; align-items: flex-end; padding: 20px; border-bottom: 1px solid rgba(255,255,255,0.05); }}
.pf-img-wrapper {{ width: 110px; height: 110px; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.1); border-radius: 12px; display: flex; align-items: center; justify-content: center; margin-right: 20px; box-shadow: 0 4px 15px rgba(0,0,0,0.3); backdrop-filter: blur(4px); }}
.pf-img {{ width: 100%; height: 100%; object-fit: contain; transform: scale(1.1); }}
.pf-header-info {{ flex-grow: 1; }}
.pf-name {{ font-size: 2rem; font-weight: 700; line-height: 1.1; margin-bottom: 5px; text-transform: uppercase; letter-spacing: -0.5px; text-shadow: 0 2px 4px rgba(0,0,0,0.5); }}
.pf-badges {{ display: flex; gap: 8px; align-items: center; }}
.pf-badge {{ font-size: 0.75rem; padding: 4px 8px; border-radius: 4px; font-weight: 600; background: rgba(255,255,255,0.1); border: 1px solid rgba(255,255,255,0.1); }}
.pf-rating {{ background: {badge_bg}; color: white; border: none; box-shadow: 0 0 10px {shadow_color}; }}
.pf-grid {{ display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 20px; padding: 20px; }}
.pf-section-title {{ font-size: 0.85rem; color: #94a3b8; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 15px; border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 5px; }}
.stat-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 15px; }}
.stat-item {{ background: rgba(255,255,255,0.03); padding: 10px; border-radius: 8px; }}
.stat-label {{ font-size: 0.75rem; color: #94a3b8; margin-bottom: 4px; }}
.stat-val {{ font-size: 1.1rem; font-weight: 600; color: white; }}
.skill-container {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.pf-skill {{ font-size: 0.8rem; padding: 4px 10px; border-radius: 20px; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); color: #e2e8f0; transition: all 0.2s; }}
.pf-skill:hover {{ background: {accent_color}33; border-color: {accent_color}; color: white; }}
</style>
<div class="profile-container">
<div class="pf-hero">
<div class="pf-img-wrapper"><img src="{real_img}" class="pf-img"></div>
<div class="pf-header-info">
<div class="pf-badges" style="margin-bottom:8px;">
<span class="pf-badge pf-rating">{rating}</span>
<span class="pf-badge">{pos}</span>
<span class="pf-badge" style="color:{accent_color}; border-color:{accent_color}">{p_type}</span>
</div>
<div class="pf-name">{p_name}</div>
<div style="font-size: 0.9rem; color: #cbd5e1;">{club} <span style="margin:0 5px; color:#64748b">•</span> {nation}</div>
</div>
</div>
{reasons_html}
<div class="pf-grid">
<div>
<div class="pf-section-title">Player Details</div>
<div class="stat-grid" style="margin-bottom: 20px;">
<div class="stat-item"><div class="stat-label">Height</div><div class="stat-val">{row.get('Height','-')} <small style="font-size:0.7em; color:#64748b">cm</small></div></div>
<div class="stat-item"><div class="stat-label">Weight</div><div class="stat-val">{row.get('Weight','-')} <small style="font-size:0.7em; color:#64748b">kg</small></div></div>
<div class="stat-item"><div class="stat-label">Age</div><div class="stat-val">{row.get('Age','-')}</div></div>
<div class="stat-item"><div class="stat-label">Preferred Foot</div><div class="stat-val">{row.get('Foot','-')}</div></div>
</div>
<div class="pf-section-title">Technique & Form</div>
<div style="background: rgba(255,255,255,0.02); padding: 15px; border-radius: 8px;">
{render_stat_bar("Weak Foot Usage", row.get('Weak Foot Usage', '-'))}
{render_stat_bar("Weak Foot Accuracy", row.get('Weak Foot Accuracy', '-'))}
{render_stat_bar("Form / Condition", row.get('Form', '-'))}
{render_stat_bar("Injury Resistance", row.get('Injury Resistance', '-'), max_score=3)}
</div>
</div>
<div>
<div class="pf-section-title">Playing Style</div>
<div style="margin-bottom:20px; font-weight:600; font-size:1.1rem; color:{accent_color}">{style}</div>
<div class="pf-section-title">Skill List</div>
<div class="skill-container">{skills_html}</div>
<div style="margin-top:25px; padding:12px; background:rgba(59, 130, 246, 0.1); border-radius:8px; border-left:3px solid {accent_color};">
<div style="font-size:0.75rem; color:#94a3b8; margin-bottom:4px;">REGION / LEAGUE</div>
<div style="font-size:0.9rem; font-weight:500;">{row.get('League','-')}</div>
<div style="font-size:0.8rem; color:#cbd5e1;">{row.get('Region','-')}</div>
</div>
</div>
</div>
</div>
"""
    st.markdown(html_content, unsafe_allow_html=True)

    if row.get('National Booster', False):
        b1 = row.get('Booster Rating 1-7', 0)
        b2 = row.get('Booster Rating 8-10', 0)
        b3 = row.get('Booster Rating 11-23', 0)
        st.markdown(f"""
        <div style="margin:10px 0; padding:12px; background:rgba(124,58,237,0.15);
             border:1px solid #7c3aed; border-radius:8px;">
            <div style="font-weight:700; color:#a78bfa; margin-bottom:6px;">
                ⚡ National Booster Active
            </div>
            <div style="font-size:0.9rem; color:#e2e8f0; display:flex; gap:16px;">
                <span>🔵 1–7 players: <b>{b1}</b></span>
                <span>🟡 8–10 players: <b>{b2}</b></span>
                <span>🔴 11–23 players: <b>{b3}</b></span>
            </div>
        </div>
        """, unsafe_allow_html=True)

    # Footer Actions
    st.write("")
    c1, c2 = st.columns([1, 4])
    with c1:
        if row.get('Player URL'):
            pesdb_link = _build_pesdb_player_url(row.get('Player URL')) or row.get('Player URL')
            st.link_button("🌐 PESDB Link", pesdb_link, use_container_width=True)
    with c2:
        pass


def render_app_hero(df: pd.DataFrame):
    """Render the hero banner with live metrics."""
    if df is None:
        df = pd.DataFrame()
    total_players = int(df['Player'].count()) if 'Player' in df.columns else len(df)
    avg_rating = float(df['Rating'].mean()) if 'Rating' in df.columns and not df.empty else 0.0
    avg_rating_display = f"{avg_rating:.1f}" if avg_rating else "0.0"
    unique_clubs = int(df['Club'].nunique()) if 'Club' in df.columns else 0
    unique_leagues = int(df['League'].nunique()) if 'League' in df.columns else 0
    epic_count = int(df['Player Type'].astype(str).str.upper().eq('EPIC').sum()) if 'Player Type' in df.columns else 0
    potw_count = int(df['Player Type'].astype(str).str.upper().eq('POTW').sum()) if 'Player Type' in df.columns else 0
    epic_share = f"{(epic_count / total_players * 100):.0f}%" if total_players else "0%"
    top_positions = []
    if 'Position' in df.columns and not df.empty:
        top_positions = df['Position'].dropna().astype(str).value_counts().head(2).index.tolist()
    top_positions_text = " & ".join(top_positions) if top_positions else "Multiple Positions"
    last_sync = datetime.now().strftime("%d/%m/%Y • %H:%M")
    
    st.markdown(
        f"""
        <div class="hero-card">
            <div class="hero-copy">
                <div class="hero-eyebrow">UI Refresh • {last_sync}</div>
                <h1>Control Center for Efootball Team Builder</h1>
                <p class="hero-desc">
                    The redesigned interface applies user-centric principles, visual hierarchy, 
                    WCAG accessibility, and AI support for the squad build workflow, 
                    helping the experience stay faster and consistent across devices.
                </p>
                <div class="hero-tags">
                    <span class="pill">Responsive Grid</span>
                    <span class="pill">Design Tokens</span>
                    <span class="pill">Accessibility 2.2</span>
                    <span class="pill">AI Assist</span>
                </div>
            </div>
            <div class="hero-stats">
                <div class="stat-card">
                    <span>Total Players</span>
                    <strong>{total_players}</strong>
                    <small>{unique_clubs} clubs • {unique_leagues} leagues</small>
                </div>
                <div class="stat-card">
                    <span>Average Rating</span>
                    <strong>{avg_rating_display}</strong>
                    <small>Top positions: {top_positions_text}</small>
                </div>
                <div class="stat-card">
                    <span>EPIC share</span>
                    <strong>{epic_share}</strong>
                    <small>{epic_count} EPIC • {potw_count} POTW</small>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )





def build_top23_map(df, group_by, max_size=23):
        """Tạo mapping {(group_value, player_index) -> 'rank/size group_value'}."""
        top_map = {}
        # Nếu DataFrame rỗng hoặc không có cột tương ứng thì trả về map rỗng để tránh KeyError
        if df.empty or group_by not in df.columns:
            return top_map

        values = [v for v in df[group_by].dropna().astype(str).unique() if str(v).strip()]
        for value in values:
            gdf = df[df[group_by].astype(str) == value].copy()
            if gdf.empty:
                continue
            _RANK_COL = {'Nation': 'Effective_Nation_Rating', 'Club': 'Effective_Club_Rating', 'League': 'Effective_League_Rating'}
            _candidate = _RANK_COL.get(group_by, 'Rating')
            rank_col = _candidate if _candidate in gdf.columns else 'Rating'
            # Với Nation/League: loại trùng tên, giữ thẻ tốt nhất
            if group_by in ['Nation', 'League']:
                gdf = gdf.sort_values(['Player', rank_col, 'Epic_Priority'], ascending=[True, False, True])
                gdf = gdf.drop_duplicates(subset=['Player'], keep='first')
            # Xác định các tiêu chí sắp xếp
            sort_keys = [rank_col, 'Epic_Priority']
            sort_asc = [False, True]
            
            # Ưu tiên cầu thủ đa dụng trong cả Club/Nation/League khi bị tie
            if 'Needed_By_National' in gdf.columns:
                sort_keys.append('Needed_By_National')
                sort_asc.append(False)
            if 'Top23_Count' in gdf.columns:
                sort_keys.append('Top23_Count')
                sort_asc.append(False)

            # Sort theo các tiêu chí đã định
            gdf = gdf.sort_values(sort_keys, ascending=sort_asc).head(max_size)
            size = len(gdf)
            for rank, idx in enumerate(gdf.index.tolist(), start=1):
                top_map[(value, idx)] = f"{rank}/{size} {value}"
        return top_map


def fast_rank(value, idx, mapping):
        return mapping.get((str(value), idx), None)


def initialize_session_state():
    defaults = {
        'manual_reload_triggered': False,
        'current_tab': 'overview',
        'checkbox_reset_counter': 0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def render_tab_overview(df):
        # =========================================================================
        # 🎨 1. CSS: GLASSMORPHISM MODERN UI
        # =========================================================================
        st.markdown("""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&family=Space+Grotesk:wght@300;400;500;600;700&display=swap');
            
            /* Container Setup */
            .overview-container { display: flex; flex-direction: column; gap: 20px; padding: 10px 0; }
            
            /* Glass Card Style */
            .glass-card {
                background: rgba(255, 255, 255, 0.03);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 16px;
                padding: 16px 20px;
                box-shadow: 0 4px 30px rgba(0, 0, 0, 0.1);
                backdrop-filter: blur(8px);
                -webkit-backdrop-filter: blur(8px);
                transition: transform 0.2s ease, border-color 0.2s ease;
                position: relative;
                overflow: hidden;
                display: flex;
                flex-direction: column;
                justify-content: center;
                height: 110px;
            }
            
            .glass-card:hover {
                transform: translateY(-3px);
                border-color: rgba(255, 255, 255, 0.2);
                background: rgba(255, 255, 255, 0.06);
            }

            /* Typography */
            .stat-label {
                font-family: 'Outfit', sans-serif;
                font-size: 0.8rem;
                color: #94a3b8;
                text-transform: uppercase;
                letter-spacing: 1px;
                font-weight: 600;
                margin-bottom: 4px;
                z-index: 2;
            }
            
            .stat-value {
                font-family: 'Space Grotesk', sans-serif;
                font-size: 2.2rem;
                font-weight: 700;
                line-height: 1;
                color: #ffffff;
                z-index: 2;
            }
            
            .stat-sub {
                font-family: 'Outfit', sans-serif;
                font-size: 0.75rem;
                color: #64748b;
                margin-top: 6px;
                font-weight: 400;
                display: flex; align-items: center; gap: 4px;
                z-index: 2;
            }

            /* Background Icon Overlay */
            .bg-icon {
                position: absolute;
                right: -15px;
                bottom: -15px;
                font-size: 5rem;
                opacity: 0.05;
                transform: rotate(-10deg);
                pointer-events: none;
                z-index: 1;
            }

            /* Section Header */
            .section-header {
                font-family: 'Space Grotesk', sans-serif;
                font-size: 1.2rem;
                font-weight: 700;
                color: #e2e8f0;
                display: flex;
                align-items: center;
                gap: 10px;
                margin-top: 20px;
                margin-bottom: 10px;
                padding-bottom: 8px;
                border-bottom: 1px solid rgba(255,255,255,0.1);
            }
            
            .header-pill {
                background: rgba(59, 130, 246, 0.15);
                color: #60a5fa;
                font-size: 0.7rem;
                padding: 4px 10px;
                border-radius: 20px;
                font-weight: 700;
                letter-spacing: 0.5px;
                border: 1px solid rgba(59, 130, 246, 0.2);
            }

            /* Gradients for Text */
            .grad-blue { background: linear-gradient(135deg, #60a5fa, #3b82f6); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
            .grad-gold { background: linear-gradient(135deg, #fcd34d, #d97706); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
            .grad-purple { background: linear-gradient(135deg, #e879f9, #9333ea); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
            .grad-green { background: linear-gradient(135deg, #4ade80, #16a34a); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
            .grad-red { background: linear-gradient(135deg, #f87171, #dc2626); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
            .depth-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; }
            .depth-chip { border: 1px solid rgba(255,255,255,0.1); border-radius: 10px; padding: 8px 10px; background: rgba(255,255,255,0.03); }
            .depth-chip .pos { font-weight: 800; font-size: 0.85rem; }
            .depth-chip .meta { color: #94a3b8; font-size: 0.72rem; }
            @media only screen and (max-width: 640px) {
                [data-testid="stHorizontalBlock"]:has(.glass-card) { flex-direction: row !important; flex-wrap: wrap !important; }
                [data-testid="stHorizontalBlock"]:has(.glass-card) > div { flex: 1 1 44% !important; min-width: 44% !important; }
                .glass-card { height: 92px; padding: 12px 14px; }
                .stat-value { font-size: 1.7rem; }
            }
        </style>
        """, unsafe_allow_html=True)

        # =========================================================================
        # 🧮 2. XỬ LÝ DỮ LIỆU
        # =========================================================================
        if df.empty:
            st.error("No data available.")
            return

        # 1. Chuyển đổi số liệu
        df['Height_num'] = pd.to_numeric(df['Height'], errors='coerce')
        df['Weight_num'] = pd.to_numeric(df['Weight'], errors='coerce')
        df['Age_num'] = pd.to_numeric(df['Age'], errors='coerce')
        df['Rating_num'] = pd.to_numeric(df['Rating'], errors='coerce')


        # 3. Lọc dữ liệu sạch
        valid_stats = df.dropna(subset=['Height_num', 'Weight_num', 'Rating_num', 'Age_num'])
        valid_stats = valid_stats[valid_stats['Height_num'] > 0]

        # --- A. CÁC SỐ LIỆU TỔNG QUAN ---
        total_players = len(df)
        total_clubs = df['Club'].nunique()
        total_nations = df['Nation'].nunique()
        total_leagues = df['League'].nunique()

        # --- B. SỐ LIỆU META & THẺ ---
        unwavering_cnt = len(df[df['Form'].astype(str).str.contains('Unwavering', case=False, na=False)])
        
        def is_ambidextrous(row):
            u = str(row.get('Weak Foot Usage', '')).upper()
            a = str(row.get('Weak Foot Accuracy', '')).upper()
            usage_ok = 'VERY HIGH' in u or 'REGULARLY' in u or '4' in u
            acc_ok = 'VERY HIGH' in a or '4' in a
            return usage_ok and acc_ok

        ambi_cnt = df.apply(is_ambidextrous, axis=1).sum()

        epic_cnt = len(df[df['Player Type'] == 'EPIC'])
        potw_cnt = len(df[df['Player Type'] == 'POTW'])

        # --- C. TRUNG BÌNH ---
        avg_rating = df['Rating_num'].mean()
        avg_age = valid_stats['Age_num'].mean()
        avg_height = valid_stats['Height_num'].mean()
        avg_weight = valid_stats['Weight_num'].mean()

        # =========================================================================
        # 🖥️ 3. GIAO DIỆN DASHBOARD (NEW UI)
        # =========================================================================
        
        # Hàm render Card mới
        def stat_card(col, label, value, sub_text, icon, gradient_class):
            col.markdown(f"""
            <div class="glass-card">
                <div class="bg-icon">{icon}</div>
                <div class="stat-label">{label}</div>
                <div class="stat-value {gradient_class}">{value}</div>
                <div class="stat-sub">{sub_text}</div>
            </div>
            """, unsafe_allow_html=True)

        # --- NEW: COLLECTION HEALTH (phần cũ giữ nguyên bên dưới) ---
        st.markdown("""
        <div class="section-header">
            <span>🩺 SỨC KHỎE BỘ SƯU TẬP</span>
            <span class="header-pill">NEW</span>
        </div>
        """, unsafe_allow_html=True)

        _positions = ['GK', 'LB', 'CB', 'RB', 'DMF', 'CMF', 'LMF', 'RMF', 'AMF', 'LWF', 'RWF', 'SS', 'CF']
        _depth_chips = []
        _thin_positions = []
        for _pos in _positions:
            _pos_df = df[df['Position'].astype(str).str.upper() == _pos]
            _count = len(_pos_df)
            _best = int(_pos_df['Rating_num'].max()) if _count and _pos_df['Rating_num'].notna().any() else 0
            if _count == 0:
                _color, _label = '#f87171', 'thiếu hẳn'
                _thin_positions.append(_pos)
            elif _count <= 2:
                _color, _label = '#fbbf24', 'mỏng'
                _thin_positions.append(_pos)
            else:
                _color, _label = '#4ade80', 'đủ sâu'
            _depth_chips.append(
                f'<div class="depth-chip"><span class="pos" style="color:{_color}">{_pos}</span> '
                f'<span class="meta">{_count} thẻ · best {_best or "-"} · {_label}</span></div>'
            )
        st.markdown('<div class="depth-grid">' + ''.join(_depth_chips) + '</div>', unsafe_allow_html=True)
        if _thin_positions:
            st.caption(f"⚠️ Vị trí cần bổ sung: **{', '.join(_thin_positions)}** (0–2 thẻ ở vị trí chính).")
        else:
            st.caption("✅ Mọi vị trí đều có ít nhất 3 thẻ ở vị trí chính.")

        # Mục tiêu sưu tập Barcelona: đủ mọi vị trí
        _barca_df = df[df['Club'].astype(str).str.contains('Barcelona', case=False, na=False)]
        _barca_positions = sorted(set(_barca_df['Position'].astype(str).str.upper()) & set(_positions),
                                  key=_positions.index)
        _barca_missing = [pos for pos in _positions if pos not in _barca_positions]
        _barca_avg = _barca_df['Rating_num'].mean() if len(_barca_df) else 0
        st.markdown(f"**🔵🔴 Mục tiêu Barcelona: {len(_barca_positions)}/13 vị trí** · {len(_barca_df)} thẻ · Avg {_barca_avg:.1f}")
        st.progress(len(_barca_positions) / 13)
        if _barca_missing:
            st.caption(f"Còn thiếu vị trí Barcelona: **{', '.join(_barca_missing)}**")
        else:
            st.caption("🏆 Đã đủ cầu thủ Barcelona cho mọi vị trí!")

        # Trùng lặp + thẻ mới nhất + thẻ mạnh nhất
        _dup_groups = df.groupby(['Player', 'Club', 'Nation', 'League']).size()
        _dup_extra = int((_dup_groups[_dup_groups > 1] - 1).sum()) if len(_dup_groups) else 0
        _strongest = df.loc[df['Rating_num'].idxmax()] if df['Rating_num'].notna().any() else None
        _newest = df.tail(5).iloc[::-1]
        _newest_text = " · ".join(
            f"{row['Player']} ({row['Position']} {int(row['Rating_num']) if pd.notna(row['Rating_num']) else '-'})"
            for _, row in _newest.iterrows()
        )
        st.markdown(
            f"**♻️ Thẻ trùng thừa:** {_dup_extra} thẻ"
            + (f" · **⭐ Mạnh nhất:** {_strongest['Player']} ({int(_strongest['Rating_num'])})" if _strongest is not None else "")
        )
        st.caption(f"🆕 Mới thêm gần nhất: {_newest_text}")

        # --- ROW 1: DATA OVERVIEW ---
        st.markdown("""
        <div class="section-header">
            <span>📦 DATABASE OVERVIEW</span>
            <span class="header-pill">REAL-TIME</span>
        </div>
        """, unsafe_allow_html=True)
        
        r1c1, r1c2, r1c3, r1c4 = st.columns(4)
        stat_card(r1c1, "Tổng Cầu Thủ", f"{total_players:,}", "Total Players", "👥", "grad-blue")
        stat_card(r1c2, "Club", f"{total_clubs}", "Unique Clubs", "🛡️", "grad-blue")
        stat_card(r1c3, "Nation", f"{total_nations}", "Nations", "🌍", "grad-blue")
        stat_card(r1c4, "League", f"{total_leagues}", "Leagues", "🏆", "grad-blue")

        # --- ROW 2: META STATS ---
        st.markdown("""
        <div class="section-header">
            <span>🔥 CHỈ SỐ META & ĐẶC BIỆT</span>
            <span class="header-pill">KEY METRICS</span>
        </div>
        """, unsafe_allow_html=True)
        
        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
        stat_card(r2c1, "Unwavering", f"{unwavering_cnt}", "Phong độ ổn định", "📈", "grad-green")
        stat_card(r2c2, "2 Chân Như 1", f"{ambi_cnt}", "Ambidextrous", "🦶", "grad-gold")
        stat_card(r2c3, "Epic cards", f"{epic_cnt}", "Huyền thoại", "✨", "grad-gold")
        stat_card(r2c4, "POTW cards", f"{potw_cnt}", "Trending / POTW", "⚡", "grad-purple")

        # --- ROW 3: PLAYER AVERAGES ---
        st.markdown("""
        <div class="section-header">
            <span>🧬 PLAYER AVERAGES</span>
            <span class="header-pill">AVERAGES</span>
        </div>
        """, unsafe_allow_html=True)
        
        r3c1, r3c2, r3c3, r3c4 = st.columns(4)
        stat_card(r3c1, "Avg Rating", f"{avg_rating:.1f}", "OVR", "⭐", "grad-red")
        stat_card(r3c2, "Avg Age", f"{avg_age:.1f}", "Years Old", "🎂", "grad-blue")
        stat_card(r3c3, "Avg Height", f"{avg_height:.1f}", "cm", "📏", "grad-blue")
        stat_card(r3c4, "Avg Weight", f"{avg_weight:.1f}", "kg", "⚖️", "grad-blue")

        # --- ROW 4: TOP 10 LEADERBOARDS (WITH CHARTS) ---
        st.markdown("""
        <div class="section-header">
            <span>🏅 BẢNG XẾP HẠNG TOP 10</span>
            <span class="header-pill">RANKINGS</span>
        </div>
        """, unsafe_allow_html=True)
        
        
        
        l_c1, l_c2, l_c3 = st.columns(3)

        # Hàm vẽ biểu đồ thay thế bảng
        def render_chart_top10(col, group_col, title, color_hex):
            top_df = df[group_col].value_counts().head(10).reset_index()
            top_df.columns = [group_col, 'Count']
            top_df = top_df.sort_values('Count', ascending=True)
            
            fig = px.bar(
                top_df, x='Count', y=group_col, text='Count',
                orientation='h',
                title=None
            )
            fig.update_traces(
                marker_color=color_hex, 
                textposition='outside',
                hovertemplate='%{y}: %{x}'
            )
            fig.update_layout(
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                font=dict(family="Space Grotesk, sans-serif", size=11, color="#e2e8f0"),
                xaxis=dict(showgrid=False, showticklabels=False, title=None),
                yaxis=dict(showgrid=False, title=None),
                margin=dict(l=0, r=30, t=0, b=0),
                height=300,
                showlegend=False
            )
            
            with col.container(border=True):
                st.markdown(f"**{title}**")
                st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})

        # 1. Top 10 Clubs
        render_chart_top10(l_c1, 'Club', '🏛️ Clubs', '#3b82f6') # Blue

        # 2. Top 10 Nations
        render_chart_top10(l_c2, 'Nation', '🌍 Top Nations', '#ef4444') # Red

        # 3. Top 10 Leagues
        df_league_clean = df[df['League'].astype(str).str.strip() != '']
        top_league_df = df_league_clean['League'].value_counts().head(10).reset_index()
        top_league_df.columns = ['League', 'Count']
        top_league_df = top_league_df.sort_values('Count', ascending=True)
        
        fig_lg = px.bar(top_league_df, x='Count', y='League', text='Count', orientation='h')
        fig_lg.update_traces(marker_color='#eab308', textposition='outside') # Gold
        fig_lg.update_layout(
            paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
            font=dict(family="Space Grotesk, sans-serif", size=11, color="#e2e8f0"),
            xaxis=dict(showgrid=False, showticklabels=False, title=None),
            yaxis=dict(showgrid=False, title=None),
            margin=dict(l=0, r=30, t=0, b=0),
            height=300, showlegend=False
        )
        
        with l_c3.container(border=True):
            st.markdown(f"**🏆 Top Leagues**")
            st.plotly_chart(fig_lg, use_container_width=True, config={'displayModeBar': False})



def render_tab_players(df):
        st.header("👥 Players")

        SQUAD_SIZE = 23  # Số cầu thủ mỗi team

        # ===== 1. HÀM TÍNH TOP 23 VÀ TRẢ VỀ THỨ HẠNG (RANK MAP) =====
        def get_top_23_ranked_map(df, group_by, values):
            """
            Trả về dict: {index_cầu_thủ: 'Rank/Total'}
            Ví dụ: {102: '1/23', 105: '5/11'}
            Dựa trên effective ratings được tính lại theo depth thật trong squad build,
            không dùng proxy từ toàn bộ kho thẻ.
            """
            ranked_map = {}
            _RANK_COL = {'Nation': 'Effective_Nation_Rating', 'Club': 'Effective_Club_Rating', 'League': 'Effective_League_Rating'}
            rank_col = _RANK_COL.get(group_by, 'Rating')
            
            for value in values:
                team_df = df[df[group_by].astype(str) == value].copy()
                if team_df.empty:
                    continue

                # Với Nation/League: loại trùng tên, giữ thẻ tốt nhất
                if group_by in ['Nation', 'League']:
                    team_df['TargetClubPriority'] = team_df['Club'].isin(target_clubs).astype(int)
                    if 'Top23_Count' not in team_df.columns:
                        team_df['Top23_Count'] = 0
                    if 'Needed_By_National' not in team_df.columns:
                        team_df['Needed_By_National'] = False
                    team_df = team_df.sort_values(
                        ['Player', rank_col, 'Epic_Priority', 'Needed_By_National', 'Top23_Count', 'TargetClubPriority'],
                        ascending=[True, False, True, False, False, False]
                    )
                    team_df = team_df.drop_duplicates(subset=['Player'], keep='first')
    
                # --- LOGIC CHỌN ĐỘI HÌNH ---
                gk_df = team_df[team_df['Position'] == 'GK']
                cb_df = team_df[team_df['Position'] == 'CB']
                squad = pd.DataFrame()
                remaining_slots = SQUAD_SIZE
    
                # 1. Choose 1 GK tốt nhất
                if not gk_df.empty:
                    gk_df['TargetClubPriority'] = gk_df['Club'].isin(target_clubs).astype(int)
                    if 'Top23_Count' not in gk_df.columns: gk_df['Top23_Count'] = 0
                    if 'Needed_By_National' not in gk_df.columns: gk_df['Needed_By_National'] = False
                    best_gk = gk_df.sort_values([rank_col, 'Epic_Priority', 'Needed_By_National', 'Top23_Count'], ascending=[False, True, False, False]).head(1)
                    squad = pd.concat([squad, best_gk])
                    remaining_slots -= 1
    
                # 2. Choose 2 CB tốt nhất
                if not cb_df.empty:
                    cb_df['TargetClubPriority'] = cb_df['Club'].isin(target_clubs).astype(int)
                    if 'Top23_Count' not in cb_df.columns: cb_df['Top23_Count'] = 0
                    if 'Needed_By_National' not in cb_df.columns: cb_df['Needed_By_National'] = False
                    best_cb = cb_df.sort_values([rank_col, 'Epic_Priority', 'Needed_By_National', 'Top23_Count'], ascending=[False, True, False, False]).head(2)
                    squad = pd.concat([squad, best_cb])
                    remaining_slots -= len(best_cb)
    
                # 3. Choose các cầu thủ còn lại
                others = team_df.drop(squad.index, errors='ignore')
                if not others.empty:
                    others['TargetClubPriority'] = others['Club'].isin(target_clubs).astype(int)
                    if 'Top23_Count' not in others.columns: others['Top23_Count'] = 0
                    if 'Needed_By_National' not in others.columns: others['Needed_By_National'] = False
                    top_rest = others.sort_values([rank_col, 'Epic_Priority', 'Needed_By_National', 'Top23_Count'], ascending=[False, True, False, False]).head(remaining_slots)
                    squad = pd.concat([squad, top_rest])
                
                # --- LƯU RANKING ---
                final_squad = squad.sort_values([rank_col, 'Epic_Priority'], ascending=[False, True])
                total_in_squad = len(final_squad)
                
                for rank, (idx, row) in enumerate(final_squad.iterrows(), start=1):
                    ranked_map[idx] = f"{rank}/{total_in_squad}"

            return ranked_map
        
        # Tính toán Rank Map cho từng nhóm dựa trên squad thực tế vừa được build ở tab Squad.
        # Nếu có squad vừa build trong session state thì ưu tiên dùng nó để đảm bảo
        # Players tab khớp đúng với formation hiện đang hiển thị trong Squad Builder.
        ranking_squad = st.session_state.get('last_built_squad', [])

        if not ranking_squad:
            try:
                _, ranking_squad = find_best_formation_for_team(df, 'rating_desc', None, None)
            except Exception:
                ranking_squad = []

        if not ranking_squad:
            try:
                ranking_squad = auto_build_squad(df, next(iter(ALL_FORMATIONS)), sort_mode='rating_desc')
            except Exception:
                ranking_squad = []

        ranking_df = build_squad_based_effective_ratings(df, ranking_squad)

        club_rank_map = get_top_23_ranked_map(ranking_df, 'Club', target_clubs)
        nation_rank_map = get_top_23_ranked_map(ranking_df, 'Nation', target_nations)
        league_rank_map = get_top_23_ranked_map(ranking_df, 'League', target_leagues)

        # Đồng bộ rank info hiển thị ở Players tab với cùng logic effective rating mới
        club_top_map = build_top23_map(ranking_df, 'Club')
        league_top_map = build_top23_map(ranking_df, 'League')
        nation_top_map = build_top23_map(ranking_df, 'Nation')

        # ===== PHÁT HIỆN PLAYER TRÙNG (KEEP NGUYÊN) =====
        def detect_duplicates(df):
            duplicates_info = []
            grouped = df.groupby(['Player', 'Club', 'Nation', 'League'])
            for (player, club, nation, league), group in grouped:
                if len(group) > 1 and club and nation and league:
                    # Best by Effective_Club_Rating → determines Club and League squad inclusion
                    sort_col = 'Effective_Club_Rating' if 'Effective_Club_Rating' in group.columns else 'Rating'
                    sorted_by_rating = group.sort_values([sort_col, 'Epic_Priority'], ascending=[False, True])
                    best_overall_idx = sorted_by_rating.index[0]
                    
                    # Best by Effective_Nation_Rating → determines Nation squad inclusion
                    sorted_by_nation = group.sort_values(['Effective_Nation_Rating', 'Epic_Priority'], ascending=[False, True])
                    best_nation_idx = sorted_by_nation.index[0]
                    
                    # A card is NOT a duplicate if it wins along at least one dimension.
                    keep_indices = {best_overall_idx, best_nation_idx}
                    best_card = sorted_by_rating.iloc[0]
                    
                    for idx in group.index:
                        if idx not in keep_indices:
                            dup = group.loc[idx]
                            duplicates_info.append({
                                'index': idx,
                                'player': player,
                                'rating': dup['Rating'],
                                'rarity': dup.get('Player Type', ''),
                                'club': club,
                                'nation': nation,
                                'league': league,
                                'best_rating': best_card['Rating'],
                                'best_rarity': best_card.get('Player Type', '')
                            })
            return duplicates_info

        duplicates = detect_duplicates(ranking_df)

        # ===== 2. CẬP NHẬT GỢI Ý SELL (HIỆN RANK) =====
        def suggest_action(row):
            idx = row.name
            club = str(row.get('Club', '')).strip()
            
            local_protected_clubs = ["FC Barcelona"] 
            if 'PROTECTED_CLUBS' in globals():
                local_protected_clubs = globals()['PROTECTED_CLUBS']
        
            nation = str(row.get('Nation', '')).strip()
            league = str(row.get('League', '')).strip()
            reasons = []

            # 0. Kiểm tra club được bảo vệ
            if club in local_protected_clubs:
                return ' ✅  KEEP', f" 🛡 ️ {club} - Never sell (Fan club)"
            
            # 2. Kiểm tra thuộc Top 23 (DÙNG RANK MAP ĐỂ HIỂN THỊ CHI TIẾT)
            in_top_club = idx in club_rank_map
            in_top_nation = idx in nation_rank_map
            in_top_league = idx in league_rank_map
            
            # Format hiển thị: "Club: Manchester B (5/11)"
            if in_top_club:
                rank_str = club_rank_map[idx]
                base = row.get('Rating', '')
                eff_club = row.get('Effective_Club_Rating', base)
                boost_note = f" [Boosted {base}→{eff_club}]" if eff_club != base else ""
                reasons.append(f"Club: {club} ({rank_str}){boost_note}")
            if in_top_nation:
                rank_str = nation_rank_map[idx]
                base = row.get('Rating', '')
                eff = row.get('Effective_Nation_Rating', base)
                boost_note = f" [Boosted {base}→{eff}]" if eff != base else ""
                reasons.append(f"Nation: {nation} ({rank_str}){boost_note}")
            if in_top_league:
                rank_str = league_rank_map[idx]
                base = row.get('Rating', '')
                eff_league = row.get('Effective_League_Rating', base)
                boost_note = f" [Boosted {base}→{eff_league}]" if eff_league != base else ""
                reasons.append(f"League: {league} ({rank_str}){boost_note}")
            
            # 3. Kiểm tra thẻ trùng (nếu có): chỉ SELL nếu thẻ không nằm trong bất kỳ Top23 nào
            is_duplicate = any(dup['index'] == idx for dup in duplicates)
            if is_duplicate and not (in_top_club or in_top_nation or in_top_league):
                return '❌ SELL', "⚠️ Duplicate card - Better card exists (same player + club + nation + league)"

            # 4. Quyết định: nếu player nằm trong ít nhất một Top 23 rank thì KEEP
            if in_top_club or in_top_nation or in_top_league:
                return '✅ KEEP', " | ".join(reasons) if reasons else "Included in at least one Top 23 team"

            return '❌ SELL', "Not part of any Top 23 team"

        # Apply suggestion
        rec_df = ranking_df.copy()
        suggestions = rec_df.apply(suggest_action, axis=1)
        rec_df['Action'], rec_df['Reasons'] = zip(*suggestions)
        sell_df = rec_df[rec_df['Action'] == '❌ SELL']

        rank_info_list = []
        for idx, row in rec_df.iterrows():
            ranks = []
            club_rank = fast_rank(row.get('Club', ''), idx, club_top_map)
            if club_rank: ranks.append(club_rank)
            nation_rank = fast_rank(row.get('Nation', ''), idx, nation_top_map)
            if nation_rank: ranks.append(nation_rank)
            league_rank = fast_rank(row.get('League', ''), idx, league_top_map)
            if league_rank: ranks.append(league_rank)
            # Sort theo thứ tự Club → League → Nation
            rank_info_list.append("\n".join(ranks) if ranks else "")
        
        rec_df['Rank_Info'] = rank_info_list

        # ===== THỐNG KÊ TỔNG QUAN =====
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("🎯 Total Players", len(df))
        with col2:
            protected_count = len(df[df['Club'].isin(PROTECTED_CLUBS)])
            st.metric("🛡️ FC Barcelona", protected_count)
        with col3:
            st.metric("✅ Recommended Keep", len(df) - len(sell_df))
        with col4:
            st.metric("❌ Recommended Sell", len(sell_df))

        # ===== CẢNH BÁO THẺ TRÙNG =====
        if duplicates:
            st.error(f"⚠️ **WARNING:** Detected {len(duplicates)} duplicate cards (same player + Club + Nation + League)")
            
            with st.expander("🔍 View duplicate card details", expanded=True):
                dup_data = []
                for dup in duplicates:
                    dup_data.append({
                        'STT': len(dup_data) + 1,
                        'Player': dup['player'],
                        'Rating': dup['rating'],
                        'Rarity': dup['rarity'],
                        'Club': dup['club'],
                        'Nation': dup['nation'],
                        'League': dup['league'],
                        'Best card': f"{dup['best_rating']} ({dup['best_rarity']})",
                    })
                
                dup_df = pd.DataFrame(dup_data)
                st.dataframe(dup_df, use_container_width=True, hide_index=True)
        else:
            st.success("✅ No duplicate cards detected")              
        
        # 1. THANH ĐIỀU KHIỂN CHÍNH (TOP BAR)
        with st.container(border=True):
            col_search, col_view, col_sort = st.columns([3, 1.5, 2])
            
            with col_search:
                search_query = st.text_input(
                    "🔍 Search",
                    placeholder="Enter name, Club, Skills...",
                    label_visibility="collapsed",
                    key="filter_search_query"
                )
            
            with col_view:
                view_mode = st.radio(
                    "View mode",
                    ["🎴 Cards", "📋 Table"],
                    horizontal=True,
                    label_visibility="collapsed",
                    key="filter_view_mode"
                )
                
            with col_sort:
                c_s1, c_s2 = st.columns([2, 1])
                with c_s1:
                    sort_options = (
                        ['Rating', 'Stats 90+', 'Stats 85+', 'Precise'] + list(_F_STAT_ORDER)
                        + ['Height', 'Weight', 'Age', 'Player Name']
                    )
                    sort_col = st.selectbox("Sort", sort_options, index=0, label_visibility="collapsed", key="filter_sort_col")
                with c_s2:
                    sort_order = st.toggle("Ascending", False, key="filter_sort_asc")

        # 1b. LỌC CHỈ SỐ (cột F của build đã lưu): nhiều chỉ số, mỗi chỉ số một ngưỡng ≥
        stat_thresholds = {}
        with st.expander("📊 Lọc chỉ số", expanded=bool(st.session_state.get("filter_stats"))):
            stat_filter = st.multiselect(
                "Chỉ số", list(_F_STAT_ORDER), key="filter_stats",
                placeholder="Chọn chỉ số, vd: Speed, Finishing…",
            )
            if stat_filter:
                _stat_cols = st.columns(2)
                for _i, _stat in enumerate(stat_filter):
                    with _stat_cols[_i % 2]:
                        stat_thresholds[_stat] = st.slider(
                            f"{_stat} ≥", 40, 110, 90, key=f"filter_stat_{_stat}")
                st.caption("Chỉ hiện cầu thủ đạt đủ mọi ngưỡng đã chọn (theo build đã lưu).")

        # 2. BỘ LỌC NÂNG CAO (LAYOUT 5 CỘT MỚI)
        with st.expander("🌪️ Advanced filters & stats", expanded=False):
            # Thay đổi từ 4 cột sang 5 cột để chia nhỏ phần "Thuộc tính khác"
            f_col1, f_col2, f_col3, f_col4, f_col5 = st.columns(5)
            
            with f_col1:
                st.markdown("**Basic**")
                action_filter = st.selectbox("Action", ["All", "✅ KEEP", "❌ SELL"], key="filter_action")
                pos_list = sorted(df['Position'].unique().tolist())
                position_filter = st.multiselect("Position", pos_list, key="filter_position")
                style_list = sorted([str(x) for x in df['Position Style'].unique() if x])
                style_filter = st.multiselect("Playstyle", style_list, key="filter_style")
            
            with f_col2:
                st.markdown("**Team**")
                club_list = sorted([str(x) for x in df['Club'].unique() if x])
                club_filter = st.multiselect("Club", club_list, key="filter_club")
                league_list = ["All"] + sorted([str(x) for x in df['League'].unique() if x])
                league_filter = st.selectbox("League", league_list, key="filter_league")
                nation_list = sorted([str(x) for x in df['Nation'].unique() if x])
                nation_filter = st.multiselect("Nation", nation_list, key="filter_nation")

            with f_col3:
                st.markdown("**Stats & Physical**")
                h_values = pd.to_numeric(df['Height'], errors='coerce').dropna()
                h_min, h_max = (int(h_values.min()), int(h_values.max())) if not h_values.empty else (150, 200)
                height_range = st.slider("Height (cm)", h_min, h_max, (h_min, h_max), key="filter_height_range")
                
                w_values = pd.to_numeric(df['Weight'], errors='coerce').dropna()
                w_min, w_max = (int(w_values.min()), int(w_values.max())) if not w_values.empty else (50, 100)
                weight_range = st.slider("Weight (kg)", w_min, w_max, (w_min, w_max), key="filter_weight_range")

                a_values = pd.to_numeric(df['Age'], errors='coerce').dropna()
                a_min, a_max = (int(a_values.min()), int(a_values.max())) if not a_values.empty else (15, 45)
                age_range = st.slider("Age", a_min, a_max, (a_min, a_max), key="filter_age_range")

            with f_col4:
                st.markdown("**Attributes (1)**")
                type_filter = st.multiselect("Card Type", df['Player Type'].unique(), key="filter_type")
                
                form_list = sorted([str(x) for x in df['Form'].unique() if str(x).strip()])
                form_filter = st.multiselect("Form", form_list, key="filter_form")
                
                injury_list = sorted([str(x) for x in df['Injury Resistance'].unique() if str(x).strip()])
                injury_filter = st.multiselect("Injury Resistance", injury_list, key="filter_injury")

            with f_col5:
                st.markdown("**Attributes (2)**")
                wf_usage_list = sorted([str(x) for x in df['Weak Foot Usage'].unique() if str(x).strip()])
                wf_usage_filter = st.multiselect("Non-dominant Foot Usage", wf_usage_list, key="filter_wf_usage")
                
                wf_acc_list = sorted([str(x) for x in df['Weak Foot Accuracy'].unique() if str(x).strip()])
                wf_acc_filter = st.multiselect("Weak Foot Accuracy", wf_acc_list, key="filter_wf_acc")
                
                foot_list = ["All"] + list(df['Foot'].unique()) if 'Foot' in df.columns else []
                foot_filter = st.selectbox("Preferred Foot", foot_list, key="filter_foot")
                
                skill_query = st.text_input("Search Skill", placeholder="vd: Blocker", key="filter_skill_query")
                
                if st.button("🔄 Reset Filters", use_container_width=True):
                    keys_to_reset = [
                        "filter_search_query", "filter_action", "filter_position", "filter_style",
                        "filter_club", "filter_league", "filter_nation", "filter_type", 
                        "filter_form", "filter_injury", "filter_wf_usage", "filter_wf_acc",
                        "filter_foot", "filter_skill_query", 
                        "filter_height_range", "filter_weight_range", "filter_age_range"
                    ]
                    for k in keys_to_reset:
                        if k in st.session_state: del st.session_state[k]
                    for k in [k for k in list(st.session_state.keys())
                              if k == "filter_stats" or str(k).startswith("filter_stat_")]:
                        del st.session_state[k]
                    st.rerun()

        # 3. XỬ LÝ LỌC DỮ LIỆU
        filtered_df = rec_df.copy()
        
        numeric_columns = ['Height', 'Weight', 'Age']
        for col in numeric_columns:
            filtered_df[f'_num_{col}'] = pd.to_numeric(filtered_df[col], errors='coerce').fillna(0)

        # Stats 85+ không có cột riêng trong sheet: đếm từ 26 chỉ số F đã lưu
        _f_cols85 = [f'F {_s}' for _s in _F_STAT_ORDER if f'F {_s}' in filtered_df.columns]
        if _f_cols85:
            _f_vals85 = filtered_df[_f_cols85].apply(pd.to_numeric, errors='coerce')
            filtered_df['_stats85'] = (_f_vals85 >= 85).sum(axis=1).where(_f_vals85.notna().any(axis=1))
        else:
            filtered_df['_stats85'] = pd.NA


        # Apply Filters
        if search_query:
            filtered_df = filtered_df[filtered_df['Player'].str.contains(search_query, case=False, na=False)]
        if action_filter != "All":
            filtered_df = filtered_df[filtered_df['Action'] == action_filter]
        if position_filter:
            filtered_df = filtered_df[filtered_df['Position'].isin(position_filter)]
        if style_filter:
            filtered_df = filtered_df[filtered_df['Position Style'].isin(style_filter)]
        if club_filter:
            filtered_df = filtered_df[filtered_df['Club'].isin(club_filter)]
        if league_filter != "All":
            filtered_df = filtered_df[filtered_df['League'] == league_filter]
        if nation_filter:
            filtered_df = filtered_df[filtered_df['Nation'].isin(nation_filter)]
        if type_filter:
            filtered_df = filtered_df[filtered_df['Player Type'].isin(type_filter)]
        
        if form_filter: filtered_df = filtered_df[filtered_df['Form'].isin(form_filter)]
        if injury_filter: filtered_df = filtered_df[filtered_df['Injury Resistance'].isin(injury_filter)]
        if wf_usage_filter: filtered_df = filtered_df[filtered_df['Weak Foot Usage'].isin(wf_usage_filter)]
        if wf_acc_filter: filtered_df = filtered_df[filtered_df['Weak Foot Accuracy'].isin(wf_acc_filter)]
        if foot_filter != "All": filtered_df = filtered_df[filtered_df['Foot'] == foot_filter]
        if skill_query:
            filtered_df = filtered_df[filtered_df['Skills'].astype(str).str.contains(skill_query, case=False, na=False)]

        for _stat, _thr in stat_thresholds.items():
            _fcol = f'F {_stat}'
            if _fcol in filtered_df.columns:
                filtered_df = filtered_df[
                    pd.to_numeric(filtered_df[_fcol], errors='coerce') >= _thr]
            else:
                filtered_df = filtered_df.iloc[0:0]

        filtered_df = filtered_df[
            (filtered_df['_num_Height'] >= height_range[0]) & (filtered_df['_num_Height'] <= height_range[1]) &
            (filtered_df['_num_Weight'] >= weight_range[0]) & (filtered_df['_num_Weight'] <= weight_range[1]) &
            (filtered_df['_num_Age'] >= age_range[0]) & (filtered_df['_num_Age'] <= age_range[1])
        ]
        
        # Apply Sorting Logic
        if sort_col == 'Player Name':
            filtered_df = filtered_df.sort_values('Player', ascending=sort_order)
        elif sort_col in numeric_columns:
            filtered_df = filtered_df.sort_values(f'_num_{sort_col}', ascending=sort_order)
        elif sort_col in ('Stats 90+', 'Stats 85+', 'Precise') or sort_col in _F_STAT_ORDER:
            _fcol = {'Stats 90+': 'F Stats90', 'Stats 85+': '_stats85', 'Precise': 'F Precise'}.get(sort_col, f'F {sort_col}')
            if _fcol in filtered_df.columns:
                filtered_df = filtered_df.assign(
                    _sort_stat=pd.to_numeric(filtered_df[_fcol], errors='coerce')
                ).sort_values(['_sort_stat', 'Rating'], ascending=[sort_order, False],
                              na_position='last').drop(columns=['_sort_stat'])
        else:
            if sort_col in filtered_df.columns:
                filtered_df = filtered_df.sort_values(sort_col, ascending=sort_order)

        # 4. DASHBOARD MINI
        st.markdown("---")
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Players found", len(filtered_df))
        m2.metric("Avg Rating", f"{filtered_df['Rating'].mean():.1f}")
        m3.metric("EPIC count", len(filtered_df[filtered_df['Player Type'] == 'EPIC']))
        m4.metric("POTW count", len(filtered_df[filtered_df['Player Type'] == 'POTW']))
        m5.metric("Recommended SELL", len(filtered_df[filtered_df['Action'] == '❌ SELL']))
        st.markdown("---")

        # 5. HIỂN THỊ DỮ LIỆU
        if view_mode == "📋 Table":
            table_df = filtered_df.copy()
            def get_img_link(row):
                pid = str(row.get('Player ID', '')).strip()
                if pid: return f"https://pesdb.net/assets/img/card/f{pid}.png"
                return "https://pesdb.net/assets/img/card/f0.png"
            table_df['Avatar'] = table_df.apply(get_img_link, axis=1)
            _stat_cols_show = [f'F {_s}' for _s in stat_thresholds]
            if 'F Stats90' in table_df.columns and 'F Stats90' not in _stat_cols_show:
                _stat_cols_show.append('F Stats90')
            if sort_col == 'Stats 85+' and '_stats85' not in _stat_cols_show:
                _stat_cols_show.append('_stats85')
            for _c in _stat_cols_show:
                if _c not in table_df.columns:
                    table_df[_c] = None
                table_df[_c] = pd.to_numeric(table_df[_c], errors='coerce')
            cols_to_show = (['Avatar', 'Player', 'Rating', 'Position', 'Player Type', 'Club']
                            + _stat_cols_show + ['Action', 'Skills', 'Reasons'])
            _col_cfg = {
                    "Avatar": st.column_config.ImageColumn("Image", width="small"),
                    "Player": st.column_config.TextColumn("Player name", width="medium"),
                    "Rating": st.column_config.ProgressColumn("OVR", format="%d", min_value=70, max_value=105, width="small"),
                    "Position": st.column_config.TextColumn("VT", width="small"),
                    "Player Type": st.column_config.TextColumn("Type", width="small"),
                    "Action": st.column_config.TextColumn("Status", width="small"),
                    "Skills": st.column_config.ListColumn("Skills", width="medium"),
                    "Reasons": st.column_config.TextColumn("Notes", width="large")
            }
            for _c in _stat_cols_show:
                _col_cfg[_c] = st.column_config.NumberColumn(
                    'Stats 90+' if _c == 'F Stats90' else 'Stats 85+' if _c == '_stats85' else _c[2:], format="%d", width="small")
            st.dataframe(
                table_df[cols_to_show],
                column_config=_col_cfg,
                use_container_width=True, height=800, hide_index=True
            )
        else:
            # --- CHẾ ĐỘ GRID (THẺ) ---
            MAX_ITEMS = 100
            if len(filtered_df) > MAX_ITEMS:
                st.warning(f"⚠️ Showing the first {MAX_ITEMS} players. Use filters to narrow results.")
                display_df = filtered_df.head(MAX_ITEMS)
            else:
                display_df = filtered_df

            cols_per_row = 5
            rows = [display_df.iloc[i:i + cols_per_row] for i in range(0, len(display_df), cols_per_row)]

            # Xác định metric cần highlight trên thẻ dựa trên Sort Col
            highlight_metric = None
            if sort_col in ['Height', 'Weight', 'Age', 'Stats 90+', 'Stats 85+', 'Precise'] or sort_col in _F_STAT_ORDER:
                highlight_metric = sort_col

            for row in rows:
                cols = st.columns(cols_per_row)
                for i, (idx, player) in enumerate(row.iterrows()):
                    with cols[i]:
                        p_data = player.to_dict()
                        # TRUYỀN highlight_metric VÀO ĐÂY ĐỂ HIỆN TOOLTIP/BADGE
                        card_html = render_efootball_card_html(p_data, highlight_metric=highlight_metric)
                        st.markdown(card_html, unsafe_allow_html=True)
                        if stat_thresholds:
                            _chips = []
                            for _s in stat_thresholds:
                                _v = pd.to_numeric(pd.Series([player.get(f'F {_s}')]), errors='coerce').iloc[0]
                                _chips.append(f"{_s} {int(_v)}" if pd.notna(_v) else f"{_s} –")
                            st.caption(" · ".join(_chips))
                        
                        if st.button("🔍 View details", key=f"btn_view_{idx}", use_container_width=True):
                            show_player_modal(player)

        # 6. THANH CÔNG CỤ CUỐI TRANG
        st.divider()
        with st.container(border=True):
            st.markdown("#### 📂 Data actions")
            ac1, ac2, ac3 = st.columns([1, 1, 2])
            with ac1:
                if len(sell_df) > 0:
                    csv_sell = sell_df.to_csv(index=False).encode('utf-8-sig')
                    st.download_button("⬇️ Download Sell List", csv_sell, "sell_list.csv", "text/csv", use_container_width=True)
            with ac2:
                csv_all = filtered_df.to_csv(index=False).encode('utf-8-sig')
                st.download_button("⬇️ Download Filtered List", csv_all, "filtered_list.csv", "text/csv", use_container_width=True)
            with ac3:
                with st.expander("🗑️ Delete player (Dangerous)"):
                    st.warning("Choose players to permanently delete from the database")
                    del_options = filtered_df.index.tolist()
                    del_labels = {i: f"{filtered_df.loc[i, 'Player']} ({filtered_df.loc[i, 'Rating']})" for i in del_options}
                    to_delete = st.multiselect("Choose player:", options=del_options, format_func=lambda x: del_labels.get(x, str(x)))
                    if to_delete:
                        if st.button(f"Confirm DELETE {len(to_delete)} cầu thủ", type="primary"):
                            try:
                                new_df = df.drop(index=to_delete, errors='ignore')
                                if save_data_to_gsheet(new_df):
                                    st.success("Deleted successfully!")
                                    st.cache_data.clear()
                                    st.rerun()
                            except Exception as e:
                                st.error(f"Error: {e}")



def render_tab_skills(df):
        st.header("🎮 Skill gợi ý cho cầu thủ")
        
        ITEMS_PER_PAGE = 24

        # --- HELPER: Dialog xem 5 skill cần thêm ---
        @st.dialog("🎯 Skill cần thêm theo vị trí")
        def show_skill_targets_modal(idx, row):
            """Hiển thị 5 skill cần thêm, tách riêng từng vị trí.

            Vị trí chính và mỗi vị trí phụ có tab riêng với bộ 5 skill
            của đúng vị trí đó — không gộp điểm, không trộn danh sách.
            """
            primary_position = str(row['Position']).strip().upper()
            positions = get_player_positions(row)
            secondary_positions = positions[1:]
            base_skills = [x.strip() for x in str(row.get('Skills', '')).split(',') if x.strip()]
            is_bench = is_bench_player(row.get('Is Bench', False))

            c1, c2 = st.columns([1, 3])
            with c1:
                pid = str(row.get('Player ID', '')).strip()
                img_url = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else "https://pesdb.net/assets/img/card/f0.png"
                st.image(img_url, width=80)
            with c2:
                st.subheader(row['Player'])
                st.caption(f"{primary_position} | {row['Rating']} | {row['Club']}")
                if secondary_positions:
                    st.caption(f"Vị trí phụ: {', '.join(secondary_positions)}")
                if is_bench:
                    st.caption("🪑 Bench")

            st.markdown("**Skill gốc:** " + (", ".join(base_skills) if base_skills else "Chưa có dữ liệu"))
            st.divider()
            st.markdown("#### 🎯 5 skill cần thêm — từng vị trí riêng")
            st.caption("Mỗi tab là bộ 5 skill của đúng vị trí đó, đã loại skill gốc; không gộp các vị trí với nhau."
                       + (" Bench: Super Sub luôn ở slot 5." if is_bench else ""))
            if not positions:
                st.info("Chưa có vị trí hợp lệ để gợi ý skill.")
                return

            _labels = [
                f"⭐ {pos} (chính)" if i == 0 else pos
                for i, pos in enumerate(positions)
            ]
            _tabs = st.tabs(_labels) if len(positions) > 1 else [st.container()]
            for _tab, _pos in zip(_tabs, positions):
                with _tab:
                    _entries = get_position_recommended_skills(
                        _pos, str(row.get('Skills', '')), count=5, is_bench=is_bench)
                    if not _entries:
                        st.info(f"Không còn skill để gợi ý cho {_pos}.")
                        continue
                    for _number, _entry in enumerate(_entries, start=1):
                        _note = ("bắt buộc cho Bench" if _entry['skill'] == 'Super Sub'
                                 else f"ưu tiên #{_entry['rank']} ở {_pos}")
                        st.markdown(
                            f"<div style='display:flex;justify-content:space-between;gap:8px;"
                            f"padding:7px 10px;margin:4px 0;border-radius:8px;"
                            f"background:rgba(148,163,184,.14)'>"
                            f"<span><b>{_number}. {_entry['skill']}</b></span>"
                            f"<span style='opacity:.75;font-size:.85em;white-space:nowrap'>{_note}</span></div>",
                            unsafe_allow_html=True,
                        )

        # --- 1. THANH CÔNG CỤ FILTER (Sử dụng st.pills nếu có, fallback st.radio) ---
        with st.container(border=True):
            f1, f2 = st.columns([3, 1])
            with f1:
                search_txt = st.text_input(
                    "🔍 Search toàn diện", 
                    placeholder="Enter name, skill, Club, or Nation...", 
                    label_visibility="collapsed"
                )
            with f2:
                ft_pos = st.multiselect("Position", sorted(df['Position'].unique().tolist()), placeholder="Position", label_visibility="collapsed")
            
            with st.expander("🌪️ Advanced filters (Card Type / Rating)"):
                ef1, ef2 = st.columns(2)
                with ef1:
                    ft_type = st.multiselect("Card Type", ["EPIC", "NON-EPIC"], default=[], placeholder="Choose card type...")
                with ef2:
                    min_r, max_r = int(df['Rating'].min()), int(df['Rating'].max())
                    rt_range = st.slider("Rating", min_r, max_r, (min_r, max_r))

        # --- 2. XỬ LÝ DỮ LIỆU ---
        # Skill training does not apply to POTW cards.
        filtered_df = df[df['Player Type'].astype(str).str.upper() != 'POTW'].copy()
        
        # A. SEARCH & BASIC FILTER
        if search_txt:
            query = search_txt.lower()
            filtered_df['Search_Data'] = (
                filtered_df['Player'].astype(str) + " " + 
                filtered_df['Club'].astype(str) + " " + 
                filtered_df['Nation'].astype(str) + " " + 
                filtered_df['Skills'].astype(str)
            ).str.lower()
            filtered_df = filtered_df[filtered_df['Search_Data'].str.contains(query)]

        if ft_pos: filtered_df = filtered_df[filtered_df['Position'].isin(ft_pos)]
        if ft_type:
            mapped_types = [t if t != "Standard" else "NON-EPIC" for t in ft_type]
            filtered_df = filtered_df[filtered_df['Player Type'].isin(mapped_types)]
            
        filtered_df = filtered_df[(filtered_df['Rating'] >= rt_range[0]) & (filtered_df['Rating'] <= rt_range[1])]

        # --- B. LOGIC SẮP XẾP (BARCELONA FIRST) ---
        filtered_df['Is_Barca'] = filtered_df['Club'].apply(lambda x: 1 if str(x).strip() == "FC Barcelona" else 0)
        filtered_df = filtered_df.sort_values(
            ['Is_Barca', 'Rating', 'Epic_Priority'], 
            ascending=[False, False, True]
        )

        # --- 3. PHÂN TRANG & HIỂN THỊ ---
        total_items = len(filtered_df)
        num_pages = max(1, (total_items // ITEMS_PER_PAGE) + (1 if total_items % ITEMS_PER_PAGE > 0 else 0))
        
        col_pag1, col_pag2 = st.columns([4, 1])
        with col_pag1:
            st.caption(f"Found **{total_items}** players.")
        with col_pag2:
            if num_pages > 1:
                page = st.number_input("Page", min_value=1, max_value=num_pages, value=1)
            else:
                page = 1

        start_idx = (page - 1) * ITEMS_PER_PAGE
        end_idx = start_idx + ITEMS_PER_PAGE
        display_df = filtered_df.iloc[start_idx:end_idx]

        # --- 4. HIỂN THỊ GRID CARD (Logic: Strict Priority / Dành slot tuyệt đối) ---
        if display_df.empty:
            st.info("🔍 No matching players found.")
        else:
            # === SỬA ĐỔI TẠI ĐÂY: Render theo từng Row để đúng thứ tự trên Mobile ===
            # Thay vì tạo cols = st.columns(4) bên ngoài, ta lặp từng nhóm 4 cầu thủ
            
            for i in range(0, len(display_df), 4):
                # Lấy nhóm 4 cầu thủ
                chunk = display_df.iloc[i : i + 4]
                # Tạo 4 cột cho hàng này
                cols = st.columns(4)
                
                # Duyệt qua từng cầu thủ trong nhóm
                for j, (idx, row) in enumerate(chunk.iterrows()):
                    with cols[j]: # Điền vào cột tương ứng (0, 1, 2, 3)
                        # A. LẤY DỮ LIỆU CƠ BẢN
                        p_pos = str(row['Position']).strip()
                        is_potw = "POTW" in str(row['Player Type']).upper()
                        btn_label = "🎯 Skill theo vị trí"

                        # D. RENDER CARD
                        # Highlight Viền cho BARCA
                        is_barca = str(row.get('Club', '')).strip() == "FC Barcelona"
                        # border_style không dùng trong container st.container(border=True) mặc định được, 
                        # nên ta chỉ highlight text tên cầu thủ bên dưới
                        
                        with st.container(border=True):
                            # Layout Card
                            c_img, c_info = st.columns([1, 2.5])
                            with c_img:
                                pid = str(row.get('Player ID', '')).strip()
                                img = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else "https://pesdb.net/assets/img/card/f0.png"
                                st.image(img, use_container_width=True)

                            with c_info:
                                color = "#fbbf24" if row['Epic_Priority'] == 0 else ("#d946ef" if is_potw else "#fff")

                                # Thêm badge BARCA
                                prefix = "🔵🔴 " if is_barca else ""
                                bench_badge = "🪑 Bench" if is_bench_player(row.get('Is Bench', False)) else ""

                                st.markdown(f"<div style='font-weight:bold; color:{color}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;'>{prefix}{row['Player']}</div>", unsafe_allow_html=True)
                                if bench_badge:
                                    st.caption(bench_badge)
                                secondary_text = str(row.get('Secondary Positions', '') or '').strip()
                                position_text = f"{p_pos} • {row['Rating']}"
                                if secondary_text:
                                    position_text += f" • Phụ: {secondary_text}"
                                st.caption(position_text)

                            toggle_bench = st.button(
                                "🪑 Bench" if not is_bench_player(row.get('Is Bench', False)) else "♻️ Unbench",
                                key=f"bench_{idx}",
                                use_container_width=True,
                            )
                            if toggle_bench:
                                current_bench = is_bench_player(df.at[idx, 'Is Bench'])
                                next_bench = not current_bench
                                df.at[idx, 'Is Bench'] = next_bench

                                if save_data_to_gsheet(df):
                                    st.cache_data.clear()
                                    time.sleep(0.5)
                                    st.rerun()

                            if st.button(btn_label, key=f"tr_{idx}", type="primary", use_container_width=True):
                                nonce_key = f"skill_primary_nonce_{idx}"
                                st.session_state[nonce_key] = st.session_state.get(nonce_key, 0) + 1
                                show_skill_targets_modal(idx, row)




def render_tab_squad(df):
        st.markdown("#### ⚽ Squad Management")
        st.caption(f"{len(GENERATED_FORMATION_NAMES)} hình dạng Edit Position · tối thiểu 1 DMF, 1 CF · hai cánh cân bằng · mục tiêu của mode cao nhất trước · bằng nhau mới ưu tiên hàng thủ 4 → ≥2 DMF/CMF → 2 CF → AMF trung tâm → LMF/RMF → LWF/RWF → CF gốc đá SS hơn AMF")
        

        with st.container(border=True):
            # Chia làm 2 cột: 1 chọn chế độ, 2 chọn chi tiết
            c1 = st.container()
            c2 = st.container()
            
            # Biến lưu cấu hình
            filter_col = None
            filter_val = None
            sort_mode = 'rating_desc'
            stat_category = None
            stat_type = None
            lock_formation_enabled = False
            locked_formation = None
            squad_designations = st.session_state.setdefault(
                'squad_designations', [])
            random_by_category = False
            random_category = None
            random_category_unavailable = False
            reroll_random_squad = None
            
            with c1:

                build_mode = st.radio("Choose build type:", ["By Team/League", "By Stats", "🎲 Randomize Squad"], horizontal=True, label_visibility="collapsed")
                selected_locked_formation = st.selectbox(
                    "🔒 Lock formation:",
                    ["(Không lock formation)", "(Tùy biến formation...)"],
                    index=0,
                    key="squad_lock_formation_select_v3",
                )
                custom_formation_selected = selected_locked_formation == "(Tùy biến formation...)"
                lock_formation_enabled = False
                locked_formation = None
            with c2:

                if custom_formation_selected:
                    with st.expander("✏️ Edit Position — chọn preset rồi kéo thả vị trí", expanded=True):

                            custom_positions_order = [
                                'LB', 'CB', 'RB', 'DMF', 'CMF', 'LMF',
                                'RMF', 'AMF', 'LWF', 'RWF', 'SS', 'CF',
                            ]
                            # Small starting presets only: they place the tokens,
                            # then the user drags them around like Edit Position.
                            custom_presets = {
                                '4-3-1-2': {'LB': 1, 'CB': 2, 'RB': 1, 'DMF': 1, 'CMF': 2, 'LMF': 0, 'RMF': 0, 'AMF': 1, 'LWF': 0, 'RWF': 0, 'SS': 0, 'CF': 2},
                                '4-3-3': {'LB': 1, 'CB': 2, 'RB': 1, 'DMF': 1, 'CMF': 1, 'LMF': 0, 'RMF': 0, 'AMF': 1, 'LWF': 1, 'RWF': 1, 'SS': 0, 'CF': 1},
                                '4-2-3-1': {'LB': 1, 'CB': 2, 'RB': 1, 'DMF': 2, 'CMF': 0, 'LMF': 1, 'RMF': 1, 'AMF': 1, 'LWF': 0, 'RWF': 0, 'SS': 0, 'CF': 1},
                                '4-4-2': {'LB': 1, 'CB': 2, 'RB': 1, 'DMF': 1, 'CMF': 1, 'LMF': 1, 'RMF': 1, 'AMF': 0, 'LWF': 0, 'RWF': 0, 'SS': 1, 'CF': 1},
                                '3-5-2': {'LB': 0, 'CB': 3, 'RB': 0, 'DMF': 1, 'CMF': 1, 'LMF': 1, 'RMF': 1, 'AMF': 1, 'LWF': 0, 'RWF': 0, 'SS': 1, 'CF': 1},
                                '5-3-2': {'LB': 1, 'CB': 3, 'RB': 1, 'DMF': 1, 'CMF': 1, 'LMF': 0, 'RMF': 0, 'AMF': 1, 'LWF': 0, 'RWF': 0, 'SS': 1, 'CF': 1},
                                '4-1-2-3': {'LB': 1, 'CB': 2, 'RB': 1, 'DMF': 1, 'CMF': 2, 'LMF': 0, 'RMF': 0, 'AMF': 0, 'LWF': 1, 'RWF': 1, 'SS': 0, 'CF': 1},
                            }

                            def reset_drag_editor():
                                st.session_state.custom_formation_reset_id = (
                                    st.session_state.get('custom_formation_reset_id', 0) + 1
                                )

                            st.session_state.setdefault('custom_formation_reset_id', 0)
                            preset_name = st.selectbox(
                                "Preset bắt đầu:",
                                list(custom_presets.keys()),
                                index=0,
                                key="custom_formation_preset_v2",
                                on_change=reset_drag_editor,
                                help="Chọn preset để đặt sẵn các token, sau đó kéo thả trực tiếp trên sân.",
                            )
                            if st.button("↩️ Đặt lại preset", key="custom_formation_reset_button"):
                                reset_drag_editor()

                            preset_positions = ['GK']
                            for position in custom_positions_order:
                                preset_positions.extend([position] * custom_presets[preset_name][position])
                            preset_coords = _generated_formation_coords(preset_positions)
                            preset_tokens = [
                                {'position': position, 'top': top, 'left': left}
                                for position, (top, left) in zip(preset_positions, preset_coords)
                            ]
                            dragged_tokens = formation_editor_component(
                                tokens=preset_tokens,
                                reset_id=f"{preset_name}-{st.session_state.custom_formation_reset_id}",
                                default=preset_tokens,
                                key="custom_formation_drag_editor",
                            ) or preset_tokens

                            # Sort dragged tokens into the app's canonical slot order,
                            # keeping each token's exact dragged coordinates.
                            dragged_pairs = [
                                (
                                    str(token.get('position', '')).strip().upper(),
                                    float(token.get('top', 50)),
                                    float(token.get('left', 50)),
                                )
                                for token in dragged_tokens
                                if str(token.get('position', '')).strip().upper() in POSITION_LIMITS
                            ]
                            dragged_pairs.sort(key=lambda item: POSITION_ORDER.index(item[0]))
                            custom_positions = [position for position, _, _ in dragged_pairs]
                            custom_coords = [(top, left) for _, top, left in dragged_pairs]

                            if len(custom_positions) != 11:
                                st.warning("Sân kéo thả chưa đủ 11 token.")
                            elif not is_valid_edit_position_formation(custom_positions):
                                defenders, midfielders, attackers = _formation_line_counts(custom_positions)
                                counts = _formation_counts(custom_positions)
                                problems = []
                                if counts['DMF'] < 1:
                                    problems.append("cần tối thiểu 1 DMF")
                                if not 3 <= defenders <= 5:
                                    problems.append("cần 3–5 hậu vệ")
                                if not 2 <= midfielders <= 6:
                                    problems.append("cần 2–6 tiền vệ")
                                if not 1 <= attackers <= 4:
                                    problems.append("cần 1–4 tiền đạo")
                                if counts['CF'] < 1:
                                    problems.append("cần ít nhất 1 CF")
                                if counts['DMF'] + counts['CMF'] + counts['AMF'] < 2:
                                    problems.append("tuyến giữa DMF/CMF/AMF cần ít nhất 2 người")
                                if counts['LB'] != counts['RB'] or counts['LMF'] != counts['RMF'] or counts['LWF'] != counts['RWF']:
                                    problems.append("hai cánh phải cân bằng LB/RB, LMF/RMF, LWF/RWF")
                                st.warning(
                                    f"Hình dạng {defenders}-{midfielders}-{attackers} chưa hợp lệ: "
                                    + ", ".join(problems or ["vượt giới hạn vị trí"])
                                    + ". Kéo token sang vùng khác để sửa."
                                )
                            else:
                                locked_formation = register_custom_formation(custom_positions, custom_coords)
                                lock_formation_enabled = locked_formation is not None
                                st.caption(f"✅ 🔒 Formation tùy biến: **{locked_formation}**")
                
                if build_mode == "🎲 Randomize Squad":
                    random_by_category = st.checkbox(
                        "🎲 Random theo category (Club / Nation / League / Region)",
                        key="random_by_category",
                        help="Mỗi lần Randomize lại sẽ bốc ngẫu nhiên một "
                             "category đủ người lấp đội hình đá chính "
                             "(không cần đủ 23; ví dụ AC Milan 20/23, "
                             "Argentina, Italian League) rồi random đội "
                             "trong category đó, thay vì random toàn kho. "
                             "Thiếu người thì dự bị/hiệp 2 dùng số còn lại.",
                    )
                    if random_by_category:
                        st.caption(
                            "Đang random theo category: bộ lọc thủ công bên "
                            "dưới bị bỏ qua. Chỉ định 📌 vẫn là điều kiện "
                            "cứng — category được bốc phải chứa mọi thẻ "
                            "đã chỉ định.")
                if build_mode in ["By Team/League", "🎲 Randomize Squad"]:
                    # Giao diện chọn Team
                    col_a, col_b = st.columns(2)
                    with col_a:
                        team_type = st.selectbox(
                            "Filter by:",
                            ["(All)", "Club", "Nation", "League", "Region"],
                            disabled=random_by_category)
                    with col_b:
                        if team_type != "(All)":
                            # --- CẬP NHẬT: SẮP XẾP THEO SỐ LƯỢNG GIẢM DẦN (GIỐNG TAB THỦ CÔNG) ---
                            # 1. Đếm số lượng
                            group_counts = df.groupby(team_type)['Player'].nunique().to_dict()
                            
                            # 2. Lấy danh sách duy nhất và loại bỏ giá trị rỗng
                            unique_vals = [x for x in df[team_type].astype(str).unique() if str(x).strip()]
                            
                            # 3. Sort: Ưu tiên số lượng giảm dần -> Sau đó đến tên A-Z (để đẹp hơn nếu bằng số lượng)
                            sorted_opts = sorted(unique_vals, key=lambda x: group_counts.get(x, 0), reverse=True)
                            
                            # 4. Format hiển thị: "Tên (Số lượng)"
                            formatted_opts = [f"{opt} ({group_counts.get(opt, 0)})" for opt in sorted_opts]
                            
                            # 5. Tạo Selectbox
                            selected_display = st.selectbox(
                                f"Choose {team_type}:",
                                ["(All)"] + formatted_opts,
                                disabled=random_by_category)
                            
                            # 6. Tách giá trị thực để lọc (Bỏ phần số lượng đi)
                            if selected_display == "(All)":
                                filter_val = "(All)"
                            else:
                                filter_val = selected_display.rsplit(" (", 1)[0]
                            
                            filter_col = team_type
                        else:
                            st.selectbox("Value:", ["-"], disabled=True)
                if build_mode == "🎲 Randomize Squad":
                    sort_mode = 'random'
                    if 'random_squad_seed' not in st.session_state:
                        st.session_state.random_squad_seed = random.randrange(1_000_000_000)

                    _eligible_categories = []
                    if random_by_category:
                        _category_cols = [c for c in (
                            'Player', 'Position', 'Secondary Positions',
                            'Squad Secondary Positions', 'Build',
                            'Club', 'Nation', 'League', 'Region',
                            'Player ID', 'Player URL') if c in df.columns]
                        _category_cache_key = (
                            'xi-feasible-barca-extra-v4',
                            int(pd.util.hash_pandas_object(
                                df[_category_cols].astype(str),
                                index=False).sum()),
                            tuple(sorted(
                                (str(item.get('card_key', '')),
                                 str(item.get('role', '')),
                                 str(item.get('position', '')))
                                for item in squad_designations)),
                            locked_formation if lock_formation_enabled else None,
                        )
                        _category_cache = st.session_state.get(
                            'random_category_cache')
                        if _category_cache and _category_cache[0] == _category_cache_key:
                            _eligible_categories = _category_cache[1]
                        else:
                            _eligible_categories = eligible_random_categories(
                                df, designations=squad_designations,
                                locked_formation=(
                                    locked_formation
                                    if lock_formation_enabled else None))
                            st.session_state['random_category_cache'] = (
                                _category_cache_key, _eligible_categories)
                        _stored_category = st.session_state.get(
                            'random_category_scope')
                        if _stored_category not in [
                                (item[0], item[1])
                                for item in _eligible_categories]:
                            _chosen = choose_random_category(
                                df, seed=st.session_state.random_squad_seed,
                                exclude=_stored_category,
                                eligible=_eligible_categories)
                            st.session_state.random_category_scope = (
                                (_chosen[0], _chosen[1]) if _chosen else None)
                        _scope = st.session_state.get('random_category_scope')
                        random_category = next(
                            (item for item in _eligible_categories
                             if (item[0], item[1]) == _scope), None)
                        if random_category:
                            # Category random overrides the manual scope
                            # (whose controls are disabled above).
                            filter_col, filter_val = (
                                random_category[0], random_category[1])
                            _missing_players = max(
                                0, 23 - random_category[2])
                            st.info(
                                f"🎲 Category lần này: **{random_category[0]}"
                                f" · {random_category[1]}** "
                                f"({random_category[2]}/23 cầu thủ"
                                + (f" · thiếu {_missing_players}"
                                   if _missing_players else "")
                                + ")")
                        else:
                            random_category_unavailable = True
                            filter_col, filter_val = None, None
                            st.warning(
                                "Không có category nào đủ người lấp "
                                "đội hình đá chính theo formation"
                                + (" đã lock" if lock_formation_enabled else "")
                                + " và chứa mọi chỉ định 📌. Hãy xóa bớt "
                                  "chỉ định hoặc bỏ tick random theo category.")

                    def reroll_random_squad():
                        nonlocal filter_col, filter_val, random_category
                        nonlocal random_category_unavailable
                        st.session_state.random_squad_seed = random.randrange(1_000_000_000)
                        if random_by_category:
                            _previous = st.session_state.get(
                                'random_category_scope')
                            _chosen = choose_random_category(
                                df, seed=st.session_state.random_squad_seed,
                                exclude=_previous,
                                eligible=_eligible_categories)
                            st.session_state.random_category_scope = (
                                (_chosen[0], _chosen[1]) if _chosen else None)
                            random_category = _chosen
                            random_category_unavailable = _chosen is None
                            if _chosen:
                                filter_col, filter_val = _chosen[0], _chosen[1]
                        if not lock_formation_enabled:
                            st.session_state.random_squad_formation = get_random_feasible_formation(
                                df,
                                filter_col,
                                filter_val,
                                exclude=st.session_state.get('random_squad_formation'),
                                seed=st.session_state.random_squad_seed,
                                designations=squad_designations,
                            ) or st.session_state.get('random_squad_formation')

                    if lock_formation_enabled:
                        st.session_state.random_squad_formation = locked_formation
                        locked_feasible = is_formation_feasible(df, locked_formation, filter_col, filter_val, designations=squad_designations, sort_mode=sort_mode)
                        if not locked_feasible and not random_category_unavailable:
                            st.warning("Pool hiện tại không đủ cầu thủ hợp lệ để lấp kín formation đã lock.")
                    elif not random_category_unavailable:
                        current_random_formation = st.session_state.get('random_squad_formation')
                        if current_random_formation not in ALL_FORMATIONS or not is_formation_feasible(
                            df, current_random_formation, filter_col, filter_val,
                            designations=squad_designations, sort_mode='random'
                        ):
                            st.session_state.random_squad_formation = get_random_feasible_formation(
                                df, filter_col, filter_val, seed=st.session_state.random_squad_seed,
                                designations=squad_designations
                            ) or current_random_formation or next(iter(ALL_FORMATIONS))
                    if st.button("🎲 Randomize lại", type="primary", use_container_width=True):
                        reroll_random_squad()
                        if random_by_category:
                            # Re-render so the category banner, formation
                            # caption and pitch all show the new category
                            # in the same state.
                            st.rerun()
                    if st.session_state.get('random_squad_formation'):
                        st.caption(f"Formation hiện tại: **{st.session_state.random_squad_formation}**{' 🔒' if lock_formation_enabled else ''}")
                elif build_mode == "By Stats":
                    # Giao diện chọn loại Squad
                    stat_category = st.radio(
                        "Choose squad category:",
                        ["Special Squads", "Stat + Direction"],
                        horizontal=True,
                        label_visibility="collapsed"
                    )

                    if stat_category == "Special Squads":
                        stat_type = st.selectbox("Special squad criteria:", [label for label, _ in SPECIAL_SQUAD_OPTIONS])
                        sort_mode = dict(SPECIAL_SQUAD_OPTIONS).get(stat_type, 'rating_desc')
                        stat_field = None
                        stat_direction = None
                    else:
                        _squad_field_options = list(GENERIC_SQUAD_FIELDS)
                        col_a, col_b = st.columns([2, 1])
                        with col_a:
                            stat_field = st.selectbox(
                                "Stat field:",
                                [label for label, _ in _squad_field_options],
                                label_visibility="collapsed"
                            )
                        with col_b:
                            stat_direction = st.selectbox(
                                "Direction:",
                                [label for label, _ in GENERIC_SORT_DIRECTIONS],
                                label_visibility="collapsed"
                            )
                        direction = 'desc' if stat_direction == 'Highest first' else 'asc'
                        stat_key = dict(_squad_field_options).get(stat_field, 'rating')
                        sort_mode = f"{stat_key}_{direction}"
                        stat_type = f"{stat_field} ({stat_direction})"

            # --- CHỈ ĐỊNH CẦU THỦ (Squad Auto Build) ---
            # Hard constraints for the solver: exact starter position or
            # bench. Everything else (formation, XI, bench) is still
            # maximised subject to these designations.
            with st.expander(
                    "📌 Chỉ định cầu thủ"
                    + (f" ({len(squad_designations)})" if squad_designations else ""),
                    expanded=bool(squad_designations)):
                st.caption(
                    "Chỉ định ai đá chính ở vị trí nào, hoặc ai phải dự bị. "
                    "App vẫn tìm formation + XI + dự bị tối đa theo mode hiện "
                    "tại, nhưng bắt buộc tôn trọng mọi chỉ định.")
                _designation_pool = df.copy()
                # Random theo category: pins are picked from the whole
                # collection and the drawn category must contain them.
                if (not random_by_category and filter_col and filter_val
                        and filter_val != "(All)"):
                    _designation_pool = _designation_pool[
                        _designation_pool[filter_col].astype(str) == filter_val]
                _designation_pool = _designation_pool.sort_values(
                    ['Rating', 'Player'], ascending=[False, True])
                _card_options = {}
                for _idx, _row in _designation_pool.iterrows():
                    _key = squad_card_key(_row)
                    # Duplicate Player IDs should not exist; keep first so
                    # the selectbox value remains one specific card.
                    _card_options.setdefault(_key, _row)
                if _card_options:
                    def _card_label(_key):
                        _row = _card_options.get(_key)
                        if _row is None:
                            return str(_key)
                        return (
                            f"{_row.get('Player', '')} · {_row.get('Rating', '')} "
                            f"{_row.get('Position', '')} · {_row.get('Club', '')} · "
                            f"{_row.get('Nation', '')} · {_row.get('Player Type', '')}")
                    _role_options = [('bench', '')] + [
                        ('starter', _pos) for _pos in POSITION_ORDER]
                    _pick_col, _role_col, _add_col = st.columns([5, 2, 2])
                    with _pick_col:
                        _picked_card = st.selectbox(
                            "Cầu thủ / thẻ:",
                            list(_card_options.keys()),
                            format_func=_card_label,
                            key="squad_designation_card",
                        )
                    with _role_col:
                        _picked_role = st.selectbox(
                            "Chỉ định:",
                            _role_options,
                            format_func=lambda item: (
                                "Dự bị" if item[0] == 'bench'
                                else f"Đá chính {item[1]}"),
                            key="squad_designation_role",
                        )
                    with _add_col:
                        st.markdown("<div style='height:1.75rem'></div>",
                                    unsafe_allow_html=True)
                        if st.button("➕ Thêm", use_container_width=True,
                                     key="squad_designation_add"):
                            _row = _card_options[_picked_card]
                            _player_name = str(_row.get('Player', '') or '').strip()
                            # One designation per player: adding again
                            # replaces that player's previous designation.
                            squad_designations[:] = [
                                item for item in squad_designations
                                if str(item.get('player', '')).strip() != _player_name
                            ]
                            squad_designations.append({
                                'card_key': _picked_card,
                                'player_id': str(_row.get('Player ID', '') or '').strip(),
                                'player': _player_name,
                                'club': str(_row.get('Club', '') or '').strip(),
                                'nation': str(_row.get('Nation', '') or '').strip(),
                                'rating': _row.get('Rating', ''),
                                'primary_position': str(
                                    _row.get('Position', '') or '').strip().upper(),
                                'role': _picked_role[0],
                                'position': _picked_role[1],
                            })
                            st.rerun()
                else:
                    st.caption("Pool hiện tại không có cầu thủ để chỉ định.")

                if squad_designations:
                    for _pos_idx, _item in enumerate(list(squad_designations)):
                        _label = (
                            f"📌 {_item.get('player', '')} — "
                            + ("Dự bị" if _item.get('role') == 'bench'
                               else f"Đá chính {_item.get('position', '')}")
                            + (f" · {_item.get('rating', '')} "
                               f"{_item.get('primary_position', '')}"
                               if _item.get('rating', '') != '' else ""))
                        _label_col, _remove_col = st.columns([6, 1])
                        with _label_col:
                            st.markdown(_label)
                        with _remove_col:
                            if st.button(
                                    "✕", key=f"squad_designation_remove_{_pos_idx}",
                                    help=f"Xóa chỉ định {_item.get('player', '')}"):
                                squad_designations.pop(_pos_idx)
                                st.rerun()
                    if st.button("Xóa tất cả chỉ định",
                                 key="squad_designation_clear"):
                        squad_designations.clear()
                        st.rerun()

            designation_errors = validate_squad_designations(
                df, squad_designations, sort_mode=sort_mode,
                filter_col=filter_col, filter_val=filter_val,
                required_positions=(
                    ALL_FORMATIONS.get(locked_formation)
                    if lock_formation_enabled else None),
            )
            if random_category_unavailable:
                designation_errors = designation_errors + [
                    "Random theo category: không có category đủ điều kiện "
                    "chứa mọi chỉ định hiện tại."]
            for _error in designation_errors:
                st.error(f"📌 {_error}")

        st.session_state.setdefault('random_squad_seed', random.randrange(1_000_000_000))

        # --- TÍNH TOÁN VÀ HIỂN THỊ NGAY LẬP TỨC ---
        
        # 1. Kiểm tra nhanh dữ liệu (nếu chọn Team)
        if build_mode in ["By Team/League", "🎲 Randomize Squad"] and filter_col and filter_val and filter_val != "(All)":
            check_df = df[df[filter_col].astype(str) == filter_val]
            if check_df.empty:
                st.warning(f"⚠️ No data for {filter_val}")
            else:
                eligible_counts = {}
                for _, _row in check_df.iterrows():
                    for _pos in {str(_row.get('Position', '')).strip().upper(),
                                 *_squad_secondary_positions(_row)}:
                        eligible_counts[_pos] = eligible_counts.get(_pos, 0) + 1
                missing_msg = []
                if eligible_counts.get('GK', 0) == 0: missing_msg.append("Missing GK")
                if eligible_counts.get('CB', 0) < 2: missing_msg.append("Missing CB")
                if missing_msg:
                    st.toast(f"⚠️ Squad warning: {', '.join(missing_msg)}", icon="⚠️")

        # 2. Chạy Auto Build
        best_squad = []
        found_name = ""


        _squad_cols = [c for c in (
            'Player', 'Rating', 'Position', 'Secondary Positions',
            'Squad Secondary Positions', 'Build', 'Player Type',
            'Nation', 'Club', 'League', 'Height', 'Weight', 'Age', 'Foot',
            'Weak Foot Usage', 'Weak Foot Accuracy', 'Skills', 'Booster Type',
            'Booster Rating 1-7', 'Booster Rating 8-10', 'Booster Rating 11-23',
            'Epic_Priority', 'Player ID', 'Player URL', 'F Jump', 'Region',
        ) if c in df.columns]
        _data_fingerprint = int(pd.util.hash_pandas_object(
            df[_squad_cols].astype(str), index=False).sum())
        _locked_coords = (
            tuple(ALL_FORMATION_COORDS.get(locked_formation, ()))
            if lock_formation_enabled else None
        )
        _build_cache_key = (
            'balanced-squad-barca-extra-v4',
            build_mode, filter_col, filter_val, sort_mode,
            random_by_category,
            (random_category[0], random_category[1])
            if random_category else None,
            locked_formation if lock_formation_enabled else st.session_state.get('random_squad_formation'),
            _locked_coords,
            st.session_state.get('random_squad_seed') if build_mode == '🎲 Randomize Squad' else None,
            tuple(sorted(
                (str(item.get('card_key', '')), str(item.get('role', '')),
                 str(item.get('position', '')))
                for item in squad_designations)),
            _data_fingerprint,
        )
        # Multi-entry cache: switching mode/filter and back reuses the
        # earlier build instead of resolving every formation.  Keys
        # carry the full data fingerprint + mode/filter/pins/seed, so
        # a hit is the identical squad; capped LRU by insertion order.
        _build_cache = st.session_state.get('squad_build_cache')
        if not isinstance(_build_cache, dict):
            _build_cache = {}
            st.session_state['squad_build_cache'] = _build_cache
        if designation_errors:
            found_name, best_squad = "", []
        elif _build_cache_key in _build_cache:
            found_name, best_squad = _build_cache.pop(_build_cache_key)
            _build_cache[_build_cache_key] = (found_name, best_squad)
        else:
            if lock_formation_enabled:
                found_name = locked_formation
                spinner_text = "🎲 Randomizing players in locked formation..." if build_mode == "🎲 Randomize Squad" else f"🔒 Building locked formation {found_name}..."
                with st.spinner(spinner_text):
                    best_squad = auto_build_squad(
                        df, found_name, sort_mode=sort_mode,
                        filter_col=filter_col, filter_val=filter_val,
                        random_seed=st.session_state.get('random_squad_seed') if build_mode == "🎲 Randomize Squad" else None,
                        designations=squad_designations,
                    )
            elif build_mode == "🎲 Randomize Squad":
                found_name = st.session_state.random_squad_formation
                with st.spinner("🎲 Randomizing squad..."):
                    best_squad = auto_build_squad(
                        df, found_name, sort_mode='random',
                        filter_col=filter_col, filter_val=filter_val,
                        random_seed=st.session_state.random_squad_seed,
                        designations=squad_designations,
                    )
            else:
                with st.spinner(f"🤖 Auto-generating and scanning {len(GENERATED_FORMATION_NAMES)} formations..."):
                    found_name, best_squad = find_best_formation_for_team(
                        df, sort_mode, filter_col, filter_val,
                        designations=squad_designations)
            
            _build_cache[_build_cache_key] = (found_name, best_squad)
            while len(_build_cache) > 24:
                _build_cache.pop(next(iter(_build_cache)))
        if not best_squad and not designation_errors:
            if squad_designations:
                st.warning(
                    "⚠️ Không tìm được đội hình nào thỏa tất cả chỉ định "
                    "trong pool/mode hiện tại. Hãy xóa bớt chỉ định hoặc "
                    "đổi formation/mode.")
            else:
                st.warning("⚠️ No suitable players found for squad formation!")
        elif best_squad:
            # Lưu squad vừa build để tab Players dùng chung logic đánh giá Top 23
            st.session_state['last_built_squad'] = best_squad

            if found_name:
                formation_label = '🔒 Locked formation' if lock_formation_enabled else ('Random formation' if build_mode == '🎲 Randomize Squad' else 'Best optimal lineup (Starters)')
                _category_text = (
                    f" · 🎲 {random_category[0]}: **{random_category[1]}**"
                    if random_by_category and random_category else "")
                st.caption(f"✅ {formation_label}: **{found_name}**{_category_text}")

# --- CODE MỚI: KIỂM TRA & BÁO THIẾU NGƯỜI ---
                missing_slots = [p['Position'] for p in best_squad if p.get('Is_Starter') and p['Player'] == "---"]
                if missing_slots:
                    from collections import Counter
                    missing_counts = Counter(missing_slots)
                    missing_text = ", ".join([f"{k} ({v})" for k, v in missing_counts.items()])
                    st.error(f"⚠️ Lineup incomplete! Missing {len(missing_slots)} positions: **{missing_text}**")
                    if lock_formation_enabled:
                        st.info("💡 Formation đã lock nên hệ thống không tự đổi sang sơ đồ khác.")
                    elif build_mode == "🎲 Randomize Squad":
                        st.info("💡 Pool chưa đủ người/vị trí: app bốc ngẫu nhiên trong các formation thiếu ít vị trí đá chính nhất, bấm 🎲 để đổi formation và cầu thủ.")
                    else:
                        st.info("💡 Hệ thống chọn formation này vì nó cần ít cầu thủ bổ sung nhất.")
                # ---------------------------------------------

            # --- TÍNH TOÁN CHỈ SỐ (CHO TOÀN BỘ 23 NGƯỜI) ---
            all_valid_players = [p for p in best_squad if p.get('Rating', 0) > 0]
            total_players = len(all_valid_players)

            # Use the boosted squad ratings, not raw card Rating, so the display matches
            # the actual squad formation/booster logic.
            t_rat = _get_squad_total_boosted_rating(best_squad)
            a_rat = t_rat / total_players if total_players > 0 else 0
            
            # --- LOGIC TÍNH CHỈ SỐ PHỤ ---
            custom_label = None
            custom_value = None

            if build_mode == "By Stats":
                def get_val(p, key):
                    try:
                        raw = p.get(key, None)
                        if raw is None and isinstance(p.get('Data', None), dict):
                            raw = p['Data'].get(key, None)
                        return float(re.sub(r'[^\d.]', '', str(raw))) if raw not in [None, ''] else 0
                    except:
                        return 0

                if stat_category == "Stat + Direction":
                    vals = [get_val(p, stat_field) for p in all_valid_players]
                    avg = sum(vals) / len(vals) if vals else 0
                    custom_label = f"{stat_field} TB (23)"
                    custom_value = f"{avg:.1f} cm" if stat_field not in ("Rating", "Age") else f"{avg:.1f}"
                elif "Ambidextrous" in stat_type:
                    count_tier1 = 0
                    count_tier2 = 0
                    
                    for p in all_valid_players:
                        d = p.get('Data', {})
                        u_str = str(d.get('Weak Foot Usage','')).strip().lower()
                        a_str = str(d.get('Weak Foot Accuracy','')).strip().lower()
                        
                        is_usage_perfect = 'regularly' in u_str or '4' in u_str
                        is_acc_perfect = 'very high' in a_str or '4' in a_str
                        
                        is_usage_good = is_usage_perfect or 'occasionally' in u_str or '3' in u_str
                        is_acc_good = is_acc_perfect or 'high' in a_str or '3' in a_str
                        
                        if is_usage_perfect and is_acc_perfect:
                            count_tier1 += 1
                        elif is_usage_good and is_acc_good:
                            count_tier2 += 1
                            
                    custom_label = "Weak foot (Perf/Good)"
                    # Hiển thị dạng: 5 Perfect / 6 Good
                    custom_value = f"{count_tier1} Perf / {count_tier2} Good"

                elif "United Nations" in stat_type:
                    # FIX: Lấy Nation từ p['Data'] thay vì p['Nation']
                    nations = set(p.get('Data', {}).get('Nation', '') for p in all_valid_players)
                    # Type bỏ giá trị rỗng nếu có
                    if '' in nations: nations.remove('')
                    
                    custom_label = "Nation count"
                    custom_value = f"{len(nations)}"
                
                elif "POTW" in stat_type:
                    potw_c = sum(1 for p in all_valid_players if 'POTW' in str(p['Type']).upper() or 'TRENDING' in str(p['Type']).upper())
                    custom_label = "POTW card count"
                    custom_value = f"{potw_c}"
                elif "Cao" in stat_type or "Thấp" in stat_type:
                    vals = [get_val(p, 'Height') for p in all_valid_players]
                    avg = sum(vals) / len(vals) if vals else 0
                    custom_label = "Height TB (23)"
                    custom_value = f"{avg:.1f} cm"
                elif "Nặng" in stat_type or "Nhẹ" in stat_type:
                    vals = [get_val(p, 'Weight') for p in all_valid_players]
                    avg = sum(vals) / len(vals) if vals else 0
                    custom_label = "Weight TB (23)"
                    custom_value = f"{avg:.1f} kg"
                elif "Trẻ" in stat_type or "Già" in stat_type:
                    vals = [get_val(p, 'Age') for p in all_valid_players]
                    avg = sum(vals) / len(vals) if vals else 0
                    custom_label = "Age TB (23)"
                    custom_value = f"{avg:.1f}"

            # --- HIỂN THỊ METRICS (một dòng gọn cho điện thoại) ---
            if custom_label:
                st.markdown(f"**💪 {t_rat}** · Avg **{a_rat:.1f}** · {custom_label}: **{custom_value}**")
            else:
                st.markdown(f"**💪 {t_rat}** · Avg **{a_rat:.1f}** · **{total_players}/23** cầu thủ")
            if build_mode == "🎲 Randomize Squad" and total_players < 23:
                st.caption(
                    f"Pool chỉ có {total_players}/23 cầu thủ khác nhau "
                    f"(thiếu {23 - total_players}) nên dự bị không đủ 12; "
                    + ("formation đã lock vẫn được giữ nguyên."
                       if lock_formation_enabled else
                       "formation vẫn được bốc ngẫu nhiên trong các sơ đồ "
                       "lấp được đội hình đá chính."))

            # --- HIỂN THỊ SÂN VÀ BẢNG ---
            display_squad = best_squad
            second_half_by_slot = {}
            if build_mode == "🎲 Randomize Squad":
                second_half_by_slot, second_half_swaps = second_half_replacements(
                    best_squad,
                    ALL_FORMATIONS.get(found_name, []),
                    seed=st.session_state.random_squad_seed + 1,
                    swap_count=5,
                    designations=squad_designations,
                )
                caption_col, randomize_col = st.columns([5, 1], vertical_alignment="center")
                with caption_col:
                    _bench_count = sum(
                        1 for _player in best_squad
                        if not _player.get('Is_Starter')
                        and _player.get('Player') != '---')
                    _unused_bench = max(
                        0, _bench_count - len(second_half_swaps))
                    if len(second_half_swaps) == 5:
                        st.caption(
                            "👆 Chạm vào bất kỳ card nào trên sân để đổi "
                            "sang hiệp 2, chạm lần nữa để quay lại hiệp 1. "
                            f"Bench chỉ còn {_unused_bench} người chưa dùng.")
                    elif second_half_swaps:
                        st.warning(
                            f"Chỉ tìm được {len(second_half_swaps)}/5 lượt "
                            "thay người hợp lệ theo vị trí cho hiệp 2 "
                            "(pool/dự bị chưa đủ để thay đủ 5). Chạm card "
                            "có người thay để xem hiệp 2; bench còn "
                            f"{_unused_bench} người chưa dùng.")
                    else:
                        st.warning(
                            "Không tìm được lượt thay người hợp lệ nào "
                            "theo vị trí cho hiệp 2.")
                with randomize_col:
                    st.markdown(
                        """<style>
                        .st-key-randomize_corner_btn button {
                            border-radius: 999px !important;
                            padding: 0.15rem 0.6rem !important;
                            min-height: 2rem !important;
                            font-size: 1.05rem !important;
                            float: right;
                        }
                        </style>""",
                        unsafe_allow_html=True,
                    )
                    if st.button("🎲", key="randomize_corner_btn", help="Randomize lại đội hình"):
                        if reroll_random_squad is not None:
                            reroll_random_squad()
                        st.rerun()
                st.session_state['last_built_squad'] = display_squad

            render_pitch_view(display_squad, formation_name=found_name, sort_mode=sort_mode, second_half_by_slot=second_half_by_slot)
           

        # Manual squad tab removed.



# ===== Continuous pack session =====
_PACK_INFO_KEYS = (
    'Player', 'Rating', 'Auto Max Rating', 'Auto Max Precise',
    'Auto Max Peak Rating', 'POTW Peak Rating', 'Position', 'Club',
    'Nation', 'League', 'Player_Type', 'Form', 'Secondary Positions',
    'Squad Link', 'Total Package', 'Booster Type', 'Player_ID',
    'Player ID', 'Other Version IDs', 'otherVersionIds',
)

def _pack_candidate_key(info=None, url='', result=None):
    info = info or {}
    result = result or {}
    pid = str(info.get('Player_ID') or info.get('Player ID') or '').strip()
    if pid:
        return f'id:{pid}'
    u = str(url or result.get('URL') or '').strip()
    return f'url:{u}' if u else ''

def _pack_min_info(info):
    return {k: info.get(k) for k in _PACK_INFO_KEYS if k in info}

def _pack_df_fingerprint(df):
    cols = [c for c in ('Player ID', 'Player', 'Rating', 'Club', 'Nation', 'League') if c in df.columns]
    if not cols:
        return str(len(df))
    return '|'.join(
        ','.join(str(v) for v in row)
        for row in df[cols].astype(str).itertuples(index=False, name=None))

def render_tab_add(df):
            st.header("➕ Add player")

            def fetch_player_preview_from_pesdb(raw_input: str, default_name: str = "") -> bool:
                """Auto-fetch PESDB preview data as soon as a URL or player ID is pasted."""
                pesdb_url = _build_pesdb_player_url(str(raw_input).strip())
                if not pesdb_url:
                    return False

                with st.spinner("⏳ Extracting data from PESDB..."):
                    player_info = extract_full_player_info(pesdb_url)

                if player_info and player_info.get('Player'):
                    name_value = player_info.get('Player') or default_name or "Unknown Player"
                    _scraped_rating = int(player_info.get('Rating', 0) or 0)
                    _auto_max_rating = int(player_info.get('Auto Max Rating', 0) or 0)
                    st.session_state.add_preview_data = {
                        'Player': name_value,
                        # Rating chính xác từ Auto Max của calculator; không tính
                        # được thì fallback quy ước Maximum OVR + 4
                        'Rating': _auto_max_rating or (_scraped_rating + 4 if _scraped_rating else 0),
                        'Position': player_info['Position'],
                        'Secondary Positions': player_info.get('Secondary Positions', ''),
                        'Nation': player_info['Nation'],
                        'Club': player_info['Club'],
                        'League': player_info['League'],
                        'Region': player_info.get('Region', ''),
                        'Height': player_info.get('Height', ''),
                        'Weight': player_info.get('Weight', ''),
                        'Age': player_info.get('Age', ''),
                        'Foot': player_info.get('Foot', ''),
                        'Weak Foot Usage': player_info.get('Weak Foot Usage', ''),
                        'Weak Foot Accuracy': player_info.get('Weak Foot Accuracy', ''),
                        'Form': player_info.get('Form', ''),
                        'Injury Resistance': player_info.get('Injury Resistance', ''),
                        'Skills': player_info['Skills'],
                        'Player_Type': normalize_player_type(player_info.get('Player_Type', 'NON-EPIC')),
                        'Player_URL': pesdb_url,
                        'Player_ID': extract_pesdb_player_id(pesdb_url),
                        'Other Version IDs': player_info.get('Other Version IDs') or [],
                        # Exact squad-link/Total Package tiers from
                        # Auto Max (peak +3); never reset to None/0.
                        'Booster Type': player_info.get('Booster Type', 'None'),
                        'National Booster': player_info.get('Booster Type') == 'National',
                        'Booster Rating 1-7': int(player_info.get('Booster Rating 1-7', 0) or 0),
                        'Booster Rating 8-10': int(player_info.get('Booster Rating 8-10', 0) or 0),
                        'Booster Rating 11-23': int(player_info.get('Booster Rating 11-23', 0) or 0),
                        'Auto Max Payload': player_info.get('Auto Max Payload'),
                        'Auto Max Precise': player_info.get('Auto Max Precise'),
                    }
                    st.session_state.add_show_form = True
                    # Quét realtime: chấm luôn nên lấy hay bỏ qua ngay trong preview
                    try:
                        st.session_state.add_pick_verdict = evaluate_candidate_pick(player_info, pesdb_url, df)
                    except Exception:
                        st.session_state.add_pick_verdict = None
                    if _auto_max_rating:
                        _build_text = player_info.get('Auto Max Build', '')
                        _booster_text = player_info.get('Auto Max Booster', '')
                        st.success(
                            f"✅ 💎 Max 90 rating: {player_info.get('Auto Max Precise', _auto_max_rating):.2f} (lưu {_auto_max_rating}) "
                            f"(PESDB Max Overall {_scraped_rating} · build: {_build_text}"
                            + (f" · booster {_booster_text}" if _booster_text else "")
                            + (" · POTW: booster cố định tính +0 (phong độ A/B mới buff)" if player_info.get('POTW Booster Zeroed') else "") + ")")
                    else:
                        st.success(f"✅ Successfully fetched info from PESDB! Rating {_scraped_rating} + 4 = {_scraped_rating + 4}")
                    return True

                debug_msg = player_info.get('_debug_error', '') if isinstance(player_info, dict) else ''
                error_text = "❌ Cannot fetch info from this URL. Please check again!"
                if debug_msg:
                    error_text += f" Details: {debug_msg}"
                st.error(error_text)
                return False
            
            # Initialize session state
            if 'add_preview_data' not in st.session_state:
                st.session_state.add_preview_data = None
            if 'add_show_form' not in st.session_state:
                st.session_state.add_show_form = False
            if 'add_mode' not in st.session_state:
                st.session_state.add_mode = 'new'
            if st.session_state.pop('pack_return_pending', False):
                st.session_state.add_mode_radio = "🎯 Nên lấy thẻ nào"
            def _pack_finish(saved=False, player_id=''):
                _sess = st.session_state.get('pack_session')
                if not isinstance(_sess, dict):
                    return False
                _active = str(_sess.get('active_key') or '')
                if saved and _active:
                    _taken = list(_sess.get('taken_keys') or [])
                    if _active not in _taken:
                        _taken.append(_active)
                    _sess['taken_keys'] = _taken
                    _snap = next((r for r in (st.session_state.get('compare_results') or [])
                                  if _pack_candidate_key(url=r.get('URL', ''), result=r) == _active
                                  or str(r.get('URL', '')) == str(_sess.get('active_url', ''))), None)
                    if _snap:
                        _taken_results = list(_sess.get('taken_results') or [])
                        if not any(_pack_candidate_key(url=r.get('URL', ''), result=r) == _active for r in _taken_results):
                            _taken_results.append(dict(_snap))
                        _sess['taken_results'] = _taken_results
                    _sess['needs_reeval'] = True
                _sess['active_key'] = ''
                _sess['active_url'] = ''
                st.session_state.pack_session = _sess
                st.session_state.pack_return_pending = True
                return True

            # Thêm nhanh từ kết quả "Nên lấy thẻ nào": Upgrade chỉ khi
            # mọi pool mục tiêu được điểm đều đã có bản cũ đóng góp;
            # có pool mục tiêu mới thì Thêm để giữ cả hai bản.
            _pending_quick = st.session_state.pop('compare_quick_add', None)
            if _pending_quick:
                if fetch_player_preview_from_pesdb(_pending_quick['url'], _pending_quick.get('sheet_name', '')):
                    if _pending_quick.get('build'):
                        st.session_state['calculator_import_build'] = _pending_quick['build']
                    if _pending_quick.get('is_upgrade') is None:
                        # Từ Calculator: verdict quyết định Thêm/Upgrade
                        # theo pool mục tiêu mới hay pool đã có bản cũ.
                        _pd = st.session_state.get('add_preview_data') or {}
                        _qv = st.session_state.get('add_pick_verdict') or {}
                        _pending_quick['is_upgrade'] = bool(_qv.get('IsUpgrade'))
                        if _pending_quick['is_upgrade']:
                            _pending_quick['sheet_name'] = _qv.get('OwnedVersionName') or _pending_quick.get('sheet_name', '')
                    if _pending_quick.get('is_upgrade'):
                        st.session_state.add_mode_radio = "🔄 Upgrade existing player"
                        st.session_state.upgrade_selected_player = _pending_quick['sheet_name']
                        st.session_state.upgrade_url = _pending_quick['url']
                        st.session_state.last_upgrade_input = _pending_quick['url']
                    else:
                        st.session_state.add_mode_radio = "➕ Add"
                        st.session_state.add_pesdb_url = _pending_quick['url']
                        st.session_state.last_pesdb_input = _pending_quick['url']

            # ========== CHỌN CHẾ ĐỘ ==========
            mode = st.radio(
                "Choose mode",
                ["➕ Add", "🔄 Upgrade existing player", "🎯 Nên lấy thẻ nào"],
                horizontal=True,
                key="add_mode_radio"
            )
            
            st.session_state.add_mode = 'upgrade' if mode == "🔄 Upgrade existing player" else ('compare' if mode == "🎯 Nên lấy thẻ nào" else 'new')
            
            st.divider()
            
            # ========== CHẾ ĐỘ UPGRADE ==========
            if st.session_state.add_mode == 'upgrade':
                st.info("💡 Upgrade replaces the owned version only when this card serves pools already covered by that version; a new target pool means Add and keep both")
                
                # Bước 1: Choose cầu thủ
                existing_players = sorted(df['Player'].astype(str).unique().tolist())
                selected_player = st.selectbox(
                    "1️⃣ Choose player to upgrade",
                    options=[""] + existing_players,
                    help="Choose a player from the existing list",
                    key="upgrade_selected_player"
                )
                
                if selected_player:
                    # Hiển thị tất cả phiên bản hiện có
                    player_versions = df[df['Player'] == selected_player].copy()
                    player_versions = player_versions.sort_values(['Rating', 'Epic_Priority'], ascending=[False, True])
                    
                    st.subheader(f"📋 Existing version of {selected_player}")
                    # Hiển thị thêm cột Secondary Positions để đối chiếu
                    cols_ver = ['Rating', 'Position', 'Secondary Positions', 'Player Type', 'Club', 'Nation', 'League']
                    cols_ver = [c for c in cols_ver if c in player_versions.columns]
                    
                    version_display = player_versions[cols_ver].copy()
                    version_display.insert(0, 'STT', range(1, len(version_display) + 1))
                    st.dataframe(version_display, use_container_width=True, hide_index=True)
                    
                    st.divider()
                    st.markdown("### 2️⃣ Enter the PESDB player URL or ID")
                    
                    upgrade_input = st.text_input(
                        "PESDB URL or Player ID",
                        placeholder="Example: https://pesdb.net/efootball/players/youri-tielemans-106799730583961",
                        help="Paste the full PESDB player page URL. This is the primary source for player lookups.",
                        key="upgrade_url"
                    )
                    
                    # Tự động fetch khi input thay đổi
                    if upgrade_input and upgrade_input != st.session_state.get('last_upgrade_input', ''):
                        st.session_state.last_upgrade_input = upgrade_input
                        raw_input = str(upgrade_input).strip()

                        if fetch_player_preview_from_pesdb(raw_input, selected_player):
                            st.rerun()
                    
                    # Nút nhập tay nếu cần
                    if st.button("✍️ Enter manually instead", use_container_width=True):
                            manual_preview = {
                                'Player': '',
                                'Rating': 90,
                                'Position': 'CF',
                                'Secondary Positions': '',
                                'Nation': '',
                                'Club': '',
                                'League': '',
                                'Region': '',
                                'Height': '',
                                'Weight': '',
                                'Age': '',
                                'Foot': '',
                                'Weak Foot Usage': '',
                                'Weak Foot Accuracy': '',
                                'Form': '',
                                'Injury Resistance': '',
                                'Skills': '',
                                'Player_Type': 'NON-EPIC',
                                'Player_URL': '',
                                'Player_ID': '',
                                'National Booster': False,
                                'Booster Rating 1-7': 0,
                                'Booster Rating 8-10': 0,
                                'Booster Rating 11-23': 0,
                            }
                            st.session_state.add_preview_data = manual_preview
                            st.session_state.add_pick_verdict = None
                            st.session_state.add_show_form = True
                            st.rerun()
                    
                    st.divider()
                    st.caption("🎯 **Guide:** Enter the PESDB player URL to fetch info automatically, or choose 'Enter manually' to fill it in yourself")

            elif st.session_state.add_mode == 'compare':
                st.header("🎯 Nên lấy thẻ nào?")
                st.caption("Dán link PESDB (mỗi link một dòng), link pack/featured=, hoặc chỉ dán 1 cầu thủ rồi bấm 📦 để app truy ngược pack của thẻ đó và so sánh tất cả.")
                _pack_sess = st.session_state.get('pack_session')
                if isinstance(_pack_sess, dict) and _pack_sess.get('links_text') and not st.session_state.get('compare_links'):
                    st.session_state.compare_links = _pack_sess['links_text']
                _links_text = st.text_area(
                    "Link PESDB (mỗi dòng một thẻ)",
                    height=140,
                    placeholder="Link cầu thủ hoặc link pack, ví dụ:\nhttps://pesdb.net/efootball/packs/european-club-championship-2026-12-17",
                    key="compare_links",
                )
                def _end_pack():
                    st.session_state.pop('pack_session', None)
                    st.session_state.compare_results = None
                    st.session_state.compare_links = ""
                def _recompare_pack():
                    _sess = st.session_state.get('pack_session')
                    if isinstance(_sess, dict) and _sess.get('candidates'):
                        _sess['needs_reeval'] = True
                        st.session_state.pack_session = _sess
                    else:
                        st.session_state.compare_results = None
                _cmp_col1, _cmp_col2, _cmp_col3, _cmp_col4 = st.columns([3, 3, 2, 2])
                with _cmp_col3:
                    st.button("🔄 Chấm lại", use_container_width=True, key="compare_reset", on_click=_recompare_pack,
                              help="Chấm lại pack đang mở theo kho hiện tại, không cần paste lại")
                with _cmp_col4:
                    st.button("🏁 Kết thúc pack", use_container_width=True, key="compare_end_pack", on_click=_end_pack,
                              help="Đóng phiên pack và xoá link/kết quả đang giữ")
                with _cmp_col1:
                    _compare_clicked = st.button("🔍 So sánh", type="primary", use_container_width=True)
                with _cmp_col2:
                    _pack_clicked = st.button("📦 Cả pack từ 1 thẻ", use_container_width=True,
                                              help="Dán 1 link cầu thủ, app truy ngược Featured Pack của thẻ đó rồi so sánh mọi cầu thủ trong pack")
                if _compare_clicked or _pack_clicked:
                    _links = [ln.strip() for ln in _links_text.splitlines() if ln.strip()]
                    # Link pack -> tự tách link mọi cầu thủ trong pack
                    _expanded = []
                    for _ln in _links:
                        _pack_url = _ln if ('/packs/' in _ln or re.search(r'[?&]featured=\d+', _ln)) else ''
                        _pack_name = ''
                        if _pack_clicked and not _pack_url:
                            # Truy ngược: 1 link cầu thủ -> Featured Pack của chính thẻ đó
                            try:
                                _player_url = _build_pesdb_player_url(_ln)
                                with st.spinner("⏳ Đang truy ngược pack của thẻ..."):
                                    _fid, _pack_name = _extract_featured_pack_from_player_html(
                                        fetch_pesdb_raw_html(_player_url))
                                if _fid:
                                    _pack_url = f"https://pesdb.net/efootball/players/?featured={_fid}"
                                else:
                                    st.warning(f"Thẻ này không thuộc Featured Pack nào trên PESDB: {_ln}")
                            except Exception as _exc:
                                st.error(f"Không truy ngược được pack từ {_ln}: {_exc}")
                        if _pack_url:
                            try:
                                with st.spinner("⏳ Đang mở pack, lấy link các cầu thủ..."):
                                    _found = _extract_pack_player_links(fetch_pesdb_raw_html(_pack_url))
                                if _found:
                                    st.info(f"📦 {_pack_name or 'Pack'} có {len(_found)} cầu thủ — app sẽ so sánh tất cả.")
                                    for _f in _found:
                                        if _f not in _expanded:
                                            _expanded.append(_f)
                                else:
                                    st.warning(f"Không tìm thấy cầu thủ nào trong pack: {_pack_url}")
                            except Exception as _exc:
                                st.error(f"Không mở được pack {_pack_url}: {_exc}")
                        elif not _pack_clicked:
                            _expanded.append(_ln)
                    _links = _expanded
                    if not _links:
                        st.warning("Hãy dán ít nhất 1 link PESDB.")
                    else:
                        _results = []
                        _candidates = []
                        for _ln in _links:
                            _url = _build_pesdb_player_url(_ln)
                            if not _url:
                                _results.append({'Player': _ln, 'error': 'Link không hợp lệ'})
                                continue
                            with st.spinner(f"⏳ Đang lấy dữ liệu: {_ln[:60]}..."):
                                _info = extract_full_player_info(_url)
                            if not _info or not _info.get('Player'):
                                _results.append({'Player': _ln, 'error': 'Không cào được dữ liệu từ link này'})
                                continue
                            _min_info = _pack_min_info(_info)
                            _min_info.setdefault('Player_ID', extract_pesdb_player_id(_url))
                            _candidates.append({'key': _pack_candidate_key(_min_info, _url),
                                                'url': _url, 'info': _min_info})
                            _results.append(evaluate_candidate_pick(_info, _url, df))
                        st.session_state.compare_results = _results
                        st.session_state.pack_session = {
                            'links_text': _links_text,
                            'candidate_urls': [c['url'] for c in _candidates],
                            'candidates': _candidates,
                            'taken_keys': [], 'taken_results': [],
                            'active_key': '', 'active_url': '',
                            'df_fingerprint': _pack_df_fingerprint(df),
                            'needs_reeval': False,
                        }

                _pack_sess = st.session_state.get('pack_session')
                if isinstance(_pack_sess, dict) and _pack_sess.get('candidates'):
                    _fp = _pack_df_fingerprint(df)
                    if _pack_sess.get('needs_reeval') or _pack_sess.get('df_fingerprint') != _fp:
                        _taken_keys = set(_pack_sess.get('taken_keys') or [])
                        _remaining = [c for c in _pack_sess['candidates'] if c.get('key') not in _taken_keys]
                        st.session_state.compare_results = [
                            evaluate_candidate_pick(c['info'], c['url'], df) for c in _remaining]
                        _pack_sess['df_fingerprint'] = _fp
                        _pack_sess['needs_reeval'] = False
                        st.session_state.pack_session = _pack_sess
                _results = st.session_state.get('compare_results') or []
                _ok = [r for r in _results if not r.get('error')]
                if isinstance(_pack_sess, dict) and _pack_sess.get('candidates'):
                    _taken_results = list(_pack_sess.get('taken_results') or [])
                    _next_take = next((r for r in sorted(_ok, key=lambda x: x['Score'], reverse=True)
                                       if r['Verdict'] in ("🔥 Nên lấy mạnh", "✅ Nên lấy")), None)
                    st.info(
                        f"📦 Pack đang mở: đã lấy {len(_taken_results)}/{len(_pack_sess['candidates'])} thẻ · "
                        f"còn {len(_ok)} thẻ chưa lấy"
                        + (f" · tiếp theo: **{_next_take['Player']}**" if _next_take else " · không còn thẻ nên lấy"))
                    for _tr in _taken_results:
                        st.success(f"✅ Đã lấy: {_tr.get('Player', '')}")
                _err = [r for r in _results if r.get('error')]
                for _r in _err:
                    st.error(f"❌ {_r['Player']}: {_r['error']}")
                if _ok:
                    _ranked = sorted(_ok, key=lambda r: r['Score'], reverse=True)
                    _take = [r for r in _ranked if r['Verdict'] in ("🔥 Nên lấy mạnh", "✅ Nên lấy")]
                    _skip = [r for r in _ranked if r not in _take]
                    st.markdown(
                        f"<div style='display:flex;gap:8px;margin:6px 0 2px'>"
                        f"<div style='flex:1;background:rgba(46,204,113,.15);border:1px solid rgba(46,204,113,.5);border-radius:12px;padding:10px;text-align:center'>"
                        f"<div style='font-size:1.6rem;font-weight:800;color:#2ecc71'>{len(_take)}</div><div style='font-size:.8rem;opacity:.8'>✅ NÊN LẤY</div></div>"
                        f"<div style='flex:1;background:rgba(231,76,60,.12);border:1px solid rgba(231,76,60,.45);border-radius:12px;padding:10px;text-align:center'>"
                        f"<div style='font-size:1.6rem;font-weight:800;color:#e74c3c'>{len(_skip)}</div><div style='font-size:.8rem;opacity:.8'>⏭️ BỎ QUA</div></div></div>",
                        unsafe_allow_html=True)
                    def _pick_card(_i, r):
                        _good4 = r['Verdict'] != "⏭️ Bỏ qua"
                        _good3 = bool(r.get('Enters3')) and not r.get('Dup3')
                        _good5 = bool(r.get('Enters5')) and not r.get('Dup5')
                        def _face(_rating, _plus, _good, _enters, _why, _dup=False):
                            _color = '#2ecc71' if _good else '#e74c3c'
                            _icon = '✅' if _good else '⏭️'
                            _chips = '' if _dup else ''.join(
                                f"<span style='background:rgba(46,204,113,.18);border:1px solid rgba(46,204,113,.55);border-radius:999px;padding:2px 9px;font-size:.72rem;margin:2px 3px 0 0;display:inline-block'>🎯 {_e}</span>"
                                for _e in (_enters or []))
                            if not _chips:
                                _chips = f"<span style='background:rgba(231,76,60,.14);border:1px solid rgba(231,76,60,.5);border-radius:999px;padding:2px 9px;font-size:.72rem;display:inline-block'>{_why}</span>"
                            _build_line = ''
                            if r.get('BuildCode'):
                                _build_line = (
                                    f"<div style='margin-top:5px;font-size:.68rem;line-height:1.45;color:#c7d2fe'>"
                                    f"💎 <b>{r['BuildCode']}</b>"
                                    + (f" · {r.get('Stats90')} stat 90+" if r.get('Stats90') is not None else '')
                                    + f"<br>{r.get('BuildGroups', '')}"
                                    + (f"<br>Booster: {r.get('Boosters')}" if r.get('Boosters') else '')
                                    + "</div>")
                            _dup_reason = r.get('DuplicateReason') or ''
                            if _dup_reason and _good:
                                _chips += (f"<span style='background:rgba(245,158,11,.16);border:1px solid rgba(245,158,11,.65);border-radius:999px;padding:2px 9px;font-size:.72rem;margin:2px 3px 0 0;display:inline-block'>"
                                           f"{_dup_reason}</span>")
                            return (
                                f"<div style='display:flex;gap:12px;align-items:center;height:100%;box-sizing:border-box;"
                                f"border:1px solid {_color}66;border-left:5px solid {_color};border-radius:14px;padding:12px 14px;background:linear-gradient(135deg,#1b2739,#101722);color:#f2f5f9;box-shadow:0 4px 14px rgba(0,0,0,.35)'>"
                                f"<div style='text-align:center;min-width:52px'><div style='font-size:1.7rem;font-weight:800;line-height:1;color:{_color}'>{_rating}</div>"
                                f"<div style='font-size:.75rem;font-weight:700;opacity:.85'>{r['Position']}</div>"
                                f"<div style='font-size:.68rem;font-weight:800;color:{_color}'>{_plus}</div></div>"
                                f"<div style='flex:1;min-width:0'><div style='font-weight:800;font-size:1.02rem'>{_icon} #{_i} {r['Player']}</div>"
                                f"<div style='font-size:.8rem;opacity:.75'>{r['Club']} · {r['Nation']} · {r['Type']}</div>"
                                f"<div>{_chips}</div>{_build_line}"
                                f"</div>"
                                f"<div style='text-align:center;min-width:44px'><div style='font-size:1.15rem;font-weight:800'>{r['Score']}</div>"
                                f"<div style='font-size:.65rem;opacity:.7'>ĐIỂM</div></div></div>")
                        _why4 = next((_x for _x in r['Reasons'] if _x.startswith('⛔')), r.get('Why4') or 'Không vào được Top 23 squad mục tiêu nào')
                        _front = _face(f"{r['Precise']:.2f}" if r.get('Precise') else r['Rating'], "💎 MAX 90", _good4, r.get('Enters'), _why4, _dup=_why4.startswith('⛔'))
                        import streamlit.components.v1 as _components
                        _txt = '#f2f5f9'
                        _card_col, _add_col = st.columns([5, 1], vertical_alignment="center")
                        with _card_col:
                            _components.html(
                                f"<style>body{{margin:0;font-family:sans-serif;color:{_txt}}}</style>"
                                f"<div style='min-height:{224 if r.get('DuplicateReason') and _good4 else 192}px;margin:8px 0'>{_front}</div>",
                                height=240 if r.get('DuplicateReason') and _good4 else 208, scrolling=False)
                        with _add_col:
                            # Verdict quyết định: pool mục tiêu mới -> Thêm
                            # (giữ bản cũ), mọi pool được điểm đã có bản
                            # cũ đóng góp -> Upgrade (thay bản cũ). Ronaldo
                            # khác club/league nhưng Portugal đã có bản cũ
                            # nên Upgrade; Messi sang club mục tiêu mới
                            # thì Thêm để giữ cả hai.
                            _is_upgrade = bool(r.get('IsUpgrade'))
                            _sheet_name = str(r.get('OwnedVersionName') or '') if _is_upgrade else ''
                            def _queue_quick_add(_url=r.get('URL', ''), _up=_is_upgrade, _name=_sheet_name):
                                _sess = st.session_state.get('pack_session')
                                if isinstance(_sess, dict):
                                    _cand = next((c for c in _sess.get('candidates', []) if c.get('url') == _url), None)
                                    _sess['active_key'] = (_cand or {}).get('key') or _pack_candidate_key(url=_url)
                                    _sess['active_url'] = _url
                                    st.session_state.pack_session = _sess
                                st.session_state.compare_quick_add = {
                                    'url': _url, 'is_upgrade': _up, 'sheet_name': _name,
                                }
                            st.button(
                                "🔄 Upgrade ngay" if _is_upgrade else "➕ Thêm ngay",
                                key=f"compare_quick_add_{_i}",
                                type="primary",
                                use_container_width=True,
                                disabled=not r.get('URL'),
                                help=("Gắn link thẻ này vào Upgrade và xem preview" if _is_upgrade
                                      else "Gắn link thẻ này vào Add và xem preview")
                                     if r.get('URL') else "Reset rồi so sánh lại để dùng nút này",
                                on_click=_queue_quick_add,
                            )
                    if _take:
                        st.subheader("✅ Nên lấy — theo thứ tự ưu tiên")
                        for _i, r in enumerate(_take, 1):
                            _pick_card(_i, r)
                    else:
                        st.info("Không thẻ nào vào được Top 23 squad mục tiêu trong kho của bạn.")
                    if _skip:
                        st.subheader("⏭️ Bỏ qua")
                        for _i, r in enumerate(_skip, len(_take) + 1):
                            _pick_card(_i, r)
                    st.caption("Tiêu chí: vào được Top 23 squad mục tiêu (club/nation/league) trong kho + nâng ngưỡng squad. Đã có bản tốt hơn hoặc không vào được Top 23 nào thì Bỏ qua.")
            else:
                if not st.session_state.add_show_form:
                    st.markdown("### 🔗 Step 1: Enter PESDB URL")
                    st.info("💡 Enter the PESDB player URL to automatically fetch full player info")

                    pesdb_input = st.text_input(
                        "PESDB URL or Player ID",
                        placeholder="Example: https://pesdb.net/efootball/players/youri-tielemans-106799730583961",
                        help="Use the full PESDB player page URL. This source is now the primary fetch target for all player lookups.",
                        key="add_pesdb_url"
                    )

                    if pesdb_input and pesdb_input != st.session_state.get('last_pesdb_input', ''):
                        st.session_state.last_pesdb_input = pesdb_input
                        raw_input = str(pesdb_input).strip()

                        if fetch_player_preview_from_pesdb(raw_input):
                            st.rerun()

                    if st.button("✍️ Enter manually instead", use_container_width=True):
                            manual_preview = {
                                'Player': '',
                                'Rating': 90,
                                'Position': 'CF',
                                'Secondary Positions': '',
                                'Nation': '',
                                'Club': '',
                                'League': '',
                                'Region': '',
                                'Height': '',
                                'Weight': '',
                                'Age': '',
                                'Foot': '',
                                'Weak Foot Usage': '',
                                'Weak Foot Accuracy': '',
                                'Form': '',
                                'Injury Resistance': '',
                                'Skills': '',
                                'Player_Type': 'NON-EPIC',
                                'Player_URL': '',
                                'Player_ID': '',
                                'National Booster': False,
                                'Booster Rating 1-7': 0,
                                'Booster Rating 8-10': 0,
                                'Booster Rating 11-23': 0,
                            }
                            st.session_state.add_preview_data = manual_preview
                            st.session_state.add_pick_verdict = None
                            st.session_state.add_show_form = True
                            st.rerun()
                    
                    st.divider()
                    st.caption("🎯 **Guide:** Enter the PESDB URL to fetch info automatically, or choose 'Enter manually' to fill it in yourself")
            
            # ========== BƯỚC 2: PREVIEW & CHỈNH SỬA (CHUNG CHO CẢ 2 MODE) ==========
            if st.session_state.add_mode != 'compare' and st.session_state.add_show_form and st.session_state.add_preview_data:
                data = st.session_state.add_preview_data
                
                st.markdown("### 📋 Step 2: Review & edit")
                _payload = data.get('Auto Max Payload')

                # Verdict nên lấy/bỏ qua: có payload thì component tự tính
                # trong JS, gộp cả cảnh báo trùng thành một hộp trên cùng.
                # Banner placeholder dưới đây chỉ cho form nhập tay dự phòng.
                _verdict_slot = st.empty()
                def _render_verdict_banner(_verdict, _edited=False):
                    if not _verdict:
                        return
                    _good = _verdict['Verdict'] != "⏭️ Bỏ qua"
                    _color = '#2ecc71' if _good else '#e74c3c'
                    _bg = 'rgba(46,204,113,.13)' if _good else 'rgba(231,76,60,.12)'
                    _precise = _verdict.get('Precise')
                    _shown_rating = f"{_precise:.2f}" if _precise else _verdict['Rating']
                    if _good:
                        _detail = " · ".join(f"🎯 {_e}" for _e in (_verdict.get('Enters') or []))
                        if _verdict.get('DuplicateReason'):
                            _detail += (" · " if _detail else "") + _verdict['DuplicateReason']
                    else:
                        _detail = next((_x for _x in _verdict.get('Reasons', []) if _x.startswith('⛔')),
                                       _verdict.get('Why4') or 'Không vào được Top 23 squad mục tiêu nào')
                    _frame = (f"Xét theo thông tin đang chỉnh (rating {_shown_rating} · {_verdict.get('Club', '')} · "
                              f"{_verdict.get('Nation', '')} · {_verdict.get('League', '')})"
                              if _edited else f"Rating 💎 Max 90 chính xác: {_shown_rating}")
                    _verdict_slot.markdown(
                        f"<div style='border:1px solid {_color}66;border-left:5px solid {_color};border-radius:14px;"
                        f"padding:12px 14px;background:{_bg};margin:6px 0 10px'>"
                        f"<div style='font-weight:800;font-size:1.15rem;color:{_color}'>{_verdict['Verdict']} — {_verdict['Score']} điểm</div>"
                        f"<div style='font-size:.85rem;opacity:.85;margin-top:3px'>{_frame} · {_detail}</div></div>",
                        unsafe_allow_html=True)
                _verdict = st.session_state.get('add_pick_verdict')
                if not _payload and _verdict and _verdict.get('Player') == data.get('Player'):
                    _render_verdict_banner(_verdict)

                # Cảnh báo trùng: chỉ ở chế độ Add (Upgrade vốn để thay thẻ cũ).
                # Có payload thì component hiện gộp trong verdict ở trên cùng,
                # không còn banner riêng phía Python nữa.
                if not _payload and st.session_state.add_mode == 'new' and data.get('Player'):
                    _same_name = df[df['Player'].astype(str).str.lower() == str(data['Player']).strip().lower()]
                    if not _same_name.empty:
                        _exact_dup = _same_name[
                            (_same_name['Club'].astype(str) == str(data.get('Club', ''))) &
                            (_same_name['Nation'].astype(str) == str(data.get('Nation', ''))) &
                            (_same_name['League'].astype(str) == str(data.get('League', '')))
                        ]
                        _versions_text = " · ".join(
                            f"{row['Rating']} {row['Player Type']} ({row['Club']})"
                            for _, row in _same_name.sort_values('Rating', ascending=False).iterrows()
                        )
                        if not _exact_dup.empty:
                            st.warning(
                                f"⚠️ **Trùng thẻ:** kho đã có **{data['Player']}** cùng Club/Nation/League "
                                f"(rating {', '.join(str(r) for r in _exact_dup['Rating'])}). "
                                f"Lưu tiếp sẽ thành bản trùng — nếu muốn thay thẻ cũ, hãy hủy và dùng chế độ **🔄 Upgrade existing player**."
                            )
                        else:
                            st.info(
                                f"ℹ️ Kho đã có {len(_same_name)} phiên bản khác của **{data['Player']}**: {_versions_text}. "
                                f"Thẻ này khác Club/Nation/League nên vẫn thêm được như phiên bản mới."
                            )
                
                # ===== PREVIEW TRỰC QUAN: THẺ CẦU THỦ + TABS =====
                _type = str(data.get('Player_Type', 'NON-EPIC') or 'NON-EPIC').upper()
                _grad = {
                    'EPIC': 'linear-gradient(135deg,#3a2a05,#8a6d1f 55%,#d4af37)',
                    'POTW': 'linear-gradient(135deg,#2a0a3a,#6d28a8 55%,#a855f7)',
                }.get(_type, 'linear-gradient(135deg,#0a1f3a,#1d4e89 55%,#3b82f6)')
                _img_url = make_pesdb_player_image_url(data['Player_ID']) if data.get('Player_ID') else ''
                _img_html = (f'<img src="{_img_url}" style="width:118px;height:auto;max-height:175px;object-fit:contain;'
                             f'border-radius:10px;background:rgba(255,255,255,.08)">') if _img_url else \
                    '<div style="width:118px;height:148px;border-radius:10px;background:rgba(255,255,255,.08);display:flex;align-items:center;justify-content:center;font-size:44px">👤</div>'
                _chips = ''.join(
                    f'<span style="background:rgba(0,0,0,.35);border:1px solid rgba(255,255,255,.25);border-radius:999px;padding:2px 9px;font-size:12px">{c}</span>'
                    for c in [
                        f"📏 {data.get('Height') or '-'} cm", f"⚖️ {data.get('Weight') or '-'} kg",
                        f"🎂 {data.get('Age') or '-'}", f"🦶 {data.get('Foot') or '-'}",
                        f"📈 Form: {data.get('Form') or '-'}",
                    ])
                _card_slot = st.empty()
                def _render_preview_card(_precise=None, _pos_label=None, _finals=None,
                                         _build_code='', _booster_name='', _level=None, _height_cm=None):
                    _big = (f"{_precise:.2f}" if _precise is not None else
                            (f"{data['Auto Max Precise']:.2f}" if data.get('Auto Max Precise') else data.get('Rating'))) or '-'
                    _key_stats = ''
                    if _finals:
                        _key_stats = ('<div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:10px">' + ''.join(
                            f'<span style="text-align:center"><span style="display:block;font-size:10px;opacity:.7;font-weight:800">{_lab}</span>'
                            f'<span style="font-size:19px;font-weight:900;color:'
                            f'{"#00e5e5" if (_finals.get(_st) or 0) >= 90 else "#3dff2e" if (_finals.get(_st) or 0) >= 80 else "#ffd21f" if (_finals.get(_st) or 0) >= 70 else "#ff2b2b"}">'
                            f'{_finals.get(_st, "-")}</span></span>'
                            for _st, _lab in [('Offensive Awareness', 'OFF'), ('Ball Control', 'DRI'),
                                              ('Finishing', 'FIN'), ('Speed', 'SPD'),
                                              ('Kicking Power', 'POW'), ('Physical Contact', 'PHY')]) + '</div>')
                    _build_line = ''
                    if _build_code:
                        _build_line = (f'<div style="margin-top:8px;font-size:12px;opacity:.9">Build: <b>{_build_code}</b>'
                                       + (f' · Booster: <b>{_booster_name}</b>' if _booster_name else '') + '</div>')
                    _meta = ''
                    if _level is not None:
                        _meta = f'<div style="opacity:.8;font-size:12px">{_height_cm}cm · Lv.{_level}</div>'
                    _card_slot.markdown(f"""
                    <div style="background:{_grad};border-radius:16px;padding:16px;color:#fff;box-shadow:0 8px 24px rgba(0,0,0,.35)">
                      <div style="display:flex;gap:16px;align-items:flex-start">
                        <div style="text-align:center">
                          <div style="font-size:42px;font-weight:900;line-height:1">{_big}</div>
                          <div style="font-size:17px;font-weight:800;letter-spacing:1px">{_pos_label or data.get('Position') or '-'}</div>
                          <div style="margin-top:6px;background:rgba(0,0,0,.4);border-radius:6px;padding:2px 8px;font-size:11px;font-weight:800">{_type}</div>
                        </div>
                        {_img_html}
                        <div style="flex:1;min-width:0">
                          <div style="font-size:22px;font-weight:900;line-height:1.15">{data.get('Player') or 'Unknown Player'}</div>
                          <div style="opacity:.92;margin-top:4px">⚽ {data.get('Club') or '-'} · 🏴 {data.get('Nation') or '-'}</div>
                          <div style="opacity:.8;font-size:13px">🏆 {data.get('League') or '-'}</div>
                          <div style="margin-top:8px;font-size:13px"><b>Vị trí phụ:</b> {data.get('Secondary Positions') or '—'}</div>
                          {_meta}{_key_stats}{_build_line}
                        </div>
                      </div>
                      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:12px">{_chips}</div>
                    </div>
                    """, unsafe_allow_html=True)
                if not data.get('Auto Max Payload'):
                    _render_preview_card()


                _comp_action = None
                _panel_build = None
                if _payload:
                    _special_defs = {'Total Package': _CALC_ALL_STATS}
                    _special_defs.update(dict(_CALC_NORMAL_BOOSTERS))
                    for _x in (_payload.get('specials') or []):
                        if _x.get('name') and _x['name'] not in _special_defs:
                            _special_defs[_x['name']] = _x.get('stats') or []
                    _edit_key = f"calc_edit_{data.get('Player_ID') or data.get('Player')}"
                    _edit_defaults = {
                        'name': data.get('Player', ''), 'rating': int(data.get('Rating', 90) or 90),
                        'cardType': str(data.get('Player_Type', 'NON-EPIC') or 'NON-EPIC').upper(),
                        'position': data.get('Position', ''),
                        'positionStyle': POSITIONS.get(data.get('Position', ''), 'Forward'),
                        'secondary': data.get('Secondary Positions', ''),
                        'nation': data.get('Nation', ''), 'club': data.get('Club', ''),
                        'league': data.get('League', ''), 'region': data.get('Region', ''),
                        'height': str(data.get('Height', '') or ''), 'weight': str(data.get('Weight', '') or ''),
                        'age': str(data.get('Age', '') or ''), 'foot': data.get('Foot', ''),
                        'wfUsage': data.get('Weak Foot Usage', ''), 'wfAcc': data.get('Weak Foot Accuracy', ''),
                        'form': data.get('Form', ''), 'injury': data.get('Injury Resistance', ''),
                        'skills': data.get('Skills', ''),
                        'boosterType': _normalize_booster_type(data.get('Booster Type', 'National' if data.get('National Booster', False) else 'None')),
                        'booster17': int(data.get('Booster Rating 1-7', 0) or data.get('Rating', 90) or 90),
                        'booster810': int(data.get('Booster Rating 8-10', 0) or data.get('Rating', 90) or 90),
                        'booster1123': int(data.get('Booster Rating 11-23', 0) or data.get('Rating', 90) or 90),
                        'isBench': bool(data.get('Is Bench', False)),
                    }
                    _cur_edit = {**_edit_defaults, **(st.session_state.get(_edit_key) or {})}
                    _existing_positions = sorted(df['Position'].unique().tolist(),
                                                 key=lambda x: POSITION_ORDER.index(x) if x in POSITION_ORDER else 999)
                    if data.get('Position') and data['Position'] not in _existing_positions:
                        _existing_positions.insert(0, data['Position'])
                    # Club -> League tự điền: suy ra từ sheet, ghi đè bằng
                    # mapping user đã sửa tay trong phiên này.
                    _club_league_learned = st.session_state.get('club_league_learned') or {}
                    _club_league_map, _club_league_conflicts = derive_club_league_map(
                        df, _club_league_learned)
                    _club_league_sheet_map, _ = derive_club_league_map(df)
                    _opt_clubs = sorted({*[x for x in df['Club'].astype(str).unique() if str(x).strip()],
                                         *_club_league_map.keys()})
                    _opt_leagues = sorted({*[x for x in df['League'].astype(str).unique() if str(x).strip()],
                                           *_club_league_map.values()})
                    _comp_value = build_calculator_component(
                        player={
                            'name': data.get('Player') or 'Unknown Player',
                            'club': data.get('Club') or '-', 'nation': data.get('Nation') or '-',
                            'league': data.get('League') or '-',
                            'secondary': data.get('Secondary Positions') or '—',
                            'type': _type, 'img': _img_url, 'gradient': _grad,
                            'chips': [f"📏 {data.get('Height') or '-'} cm", f"⚖️ {data.get('Weight') or '-'} kg",
                                      f"🎂 {data.get('Age') or '-'}", f"🦶 {data.get('Foot') or '-'}",
                                      f"📈 Form: {data.get('Form') or '-'}"],
                        },
                        payload=_payload, coef=_CALC_STAT_COEF, heightCoef=_CALC_HEIGHT_COEF,
                        groups=_CALC_GROUPS, stats=_CALC_ALL_STATS, defaults=_CALC_DEFAULT_STATS,
                        boosters=dict(_CALC_NORMAL_BOOSTERS), specialDefs=_special_defs,
                        craftOptions=_payload.get('craft_options') or [n for n, _ in _CALC_NORMAL_BOOSTERS],
                        edit=_cur_edit,
                        editOptions={
                            'positions': _existing_positions, 'styles': POSITION_STYLES,
                            'posStyleMap': POSITIONS,
                            'nations': sorted([x for x in df['Nation'].astype(str).unique() if str(x).strip()]),
                            'clubs': _opt_clubs,
                            'leagues': _opt_leagues,
                            'cardTypes': ["NON-EPIC", "POTW", "EPIC"],
                            'boosterTypes': ["None", "National", "Club", "League"],
                        },
                        initialBuild=st.session_state.get('calculator_import_build'),
                        verdictData=build_verdict_payload(
                            df, st.session_state.add_mode,
                            {'name': data.get('Player', ''),
                             'rating': int(data.get('Rating', 0) or 0),
                             'position': data.get('Position', ''),
                             'club': data.get('Club', ''), 'nation': data.get('Nation', ''),
                             'league': data.get('League', ''),
                             'cardType': _type,
                             'playerId': data.get('Player_ID', ''),
                             'otherVersionIds': data.get('Other Version IDs') or []}),
                        clubLeagueMap=_club_league_map,
                        clubLeagueSheetMap=_club_league_sheet_map,
                        saveLabel="💾 Save player" if st.session_state.add_mode != 'upgrade' else "💾 Save upgrade",
                        stateKey=f"{data.get('Player_ID') or data.get('Player')}_{_payload.get('precise')}_{(st.session_state.get('calculator_import_build') or {}).get('savedAt','')}",
                        key=f"build_calc_{data.get('Player_ID') or data.get('Player')}",
                        default=None,
                    )
                    if isinstance(_comp_value, dict) and isinstance(_comp_value.get('edit'), dict):
                        # Học mapping club->league user sửa tay trong panel:
                        # giữ trong session để preview sau tự điền; lưu cầu
                        # thủ xong thì map suy ra từ sheet tự bao phủ.
                        _learned_new = _comp_value['edit'].get('clubLeagueLearned')
                        if isinstance(_learned_new, dict) and _learned_new:
                            # Chỉ học club chưa có trong sheet; sửa tay
                            # league của club đã biết (vd Barcelona +
                            # English League) không thành mapping.
                            _sheet_keys = {_norm_club_key(k)
                                           for k in _club_league_sheet_map}
                            _merged_learned = {
                                k: v for k, v in
                                (st.session_state.get('club_league_learned') or {}).items()
                                if _norm_club_key(k) not in _sheet_keys}
                            for _lc, _ll in list(_learned_new.items())[:50]:
                                _lc, _ll = str(_lc).strip(), str(_ll).strip()
                                if _lc and _ll and _norm_club_key(_lc) not in _sheet_keys:
                                    _merged_learned[_lc] = _ll
                            st.session_state['club_league_learned'] = _merged_learned
                        st.session_state[_edit_key] = _comp_value['edit']
                        if isinstance(_comp_value.get('build'), dict):
                            st.session_state[_edit_key + '_build'] = _comp_value['build']
                        _cur_edit = {**_edit_defaults, **_comp_value['edit']}
                        _act = _comp_value.get('action')
                        _nonce = _comp_value.get('nonce')
                        if _act in ('save', 'cancel') and _nonce and _nonce != st.session_state.get(_edit_key + '_nonce'):
                            st.session_state[_edit_key + '_nonce'] = _nonce
                            _comp_action = _act
                    # Verdict + cảnh báo trùng: component tự tính trong JS
                    # từ verdictData (gộp một hộp trên cùng, cập nhật tức thì
                    # khi chỉnh, không banner Python riêng, không rerun phụ).
                    # Variables for shared verdict/save logic below
                    player_name = _cur_edit['name']; rating = int(_cur_edit['rating'] or 0)
                    player_type = _cur_edit['cardType']; position = _cur_edit['position']
                    position_style = _cur_edit['positionStyle']; secondary_pos = _cur_edit['secondary']
                    nation = _cur_edit['nation']; club = _cur_edit['club']; league = _cur_edit['league']
                    region_val = _cur_edit['region']; height_val = _cur_edit['height']
                    weight_val = _cur_edit['weight']; age_val = _cur_edit['age']
                    foot_val = _cur_edit['foot']; wf_usage_val = _cur_edit['wfUsage']
                    wf_acc_val = _cur_edit['wfAcc']; form_val = _cur_edit['form']
                    injury_val = _cur_edit['injury']; skills = _cur_edit['skills']
                    booster_type = _cur_edit['boosterType']; booster_enabled = booster_type != 'None'
                    booster_1_7 = int(_cur_edit['booster17'] or 0)
                    booster_8_10 = int(_cur_edit['booster810'] or 0)
                    booster_11_23 = int(_cur_edit['booster1123'] or 0)
                    is_bench_val = bool(_cur_edit.get('isBench', False))
                    cancel_btn = _comp_action == 'cancel'
                    save_btn = _comp_action == 'save'
                    _panel_build = st.session_state.get(_edit_key + '_build')
                    if isinstance(_panel_build, dict):
                        _panel_build = _enrich_build_peak(
                            dict(_panel_build), data.get('Auto Max Payload'),
                            player_type, rating)
                        if isinstance(data.get('Player Model'), dict) and data['Player Model']:
                            _meta = _panel_build.get('cardMeta') if isinstance(_panel_build.get('cardMeta'), dict) else {}
                            _panel_build['cardMeta'] = {**_meta, 'playerModel': data['Player Model']}
                        _meta = _panel_build.get('cardMeta') if isinstance(_panel_build.get('cardMeta'), dict) else {}
                        _full_secondary = [p for p in _parse_secondary_positions(secondary_pos)
                                           if p != str(position).strip().upper()]
                        _panel_build['cardMeta'] = {
                            **_meta,
                            'position': str(position).strip().upper(),
                            'fullPositions': [str(position).strip().upper(), *_full_secondary],
                            'partialPositions': [
                                p for p in (data.get('Partial Positions')
                                            or _meta.get('partialPositions') or [])
                                if p not in _full_secondary
                                and p != str(position).strip().upper()],
                        }

                if not _payload:
                    st.divider()

                    # Form chỉnh sửa
                    # Không dùng st.form: widget phải rerun ngay khi chỉnh để
                    # banner nên lấy/bỏ qua tính lại theo hệ quy chiếu mới
                    with st.container():
                        _edit_tabs = st.tabs(['👤 Thông tin', '🌍 Đội bóng', '📊 Thể chất', '🎮 Skills & Booster'])
                        with _edit_tabs[0]:
                            st.subheader("✏️ Player information")
                    
                            # Row 1: Tên + Rating + Type
                            col1, col2, col3 = st.columns(3)
                            with col1:
                                player_name = st.text_input("👤 Player name *", value=data.get('Player', ''), placeholder="Example: Lionel Messi")
                            with col2:
                                rating = st.number_input("⭐ Rating *", min_value=1, max_value=150, value=data.get('Rating', 90))
                            with col3:
                                type_options = ["NON-EPIC", "POTW", "EPIC"]
                                current_type = data.get('Player_Type', 'NON-EPIC')
                                type_idx = type_options.index(current_type) if current_type in type_options else 0
                                player_type = st.selectbox("🏷️ Card Type *", type_options, index=type_idx)
                    
                            # Row 2: Position + Nhóm vị trí
                            col1, col2 = st.columns(2)
                            with col1:
                                existing_positions = sorted(df['Position'].unique().tolist(), key=lambda x: POSITION_ORDER.index(x) if x in POSITION_ORDER else 999)
                                current_pos = data.get('Position', '')
                                if current_pos and current_pos not in existing_positions:
                                    existing_positions.insert(0, current_pos)
                                position_idx = existing_positions.index(current_pos) if current_pos in existing_positions else 0
                                position = st.selectbox("📍 Main Position *", existing_positions, index=position_idx)
                            with col2:
                                position_style = st.selectbox(
                                    "🎮 Position Group *",
                                    POSITION_STYLES,
                                    index=POSITION_STYLES.index(POSITIONS.get(position, "Forward"))
                                )

                            # --- MỚI: VỊ TRÍ PHỤ ---
                            st.markdown("#### 🔁 Secondary Positions")
                            secondary_pos = st.text_input(
                                "Enter secondary positions (comma-separated)", 
                                value=data.get('Secondary Positions', ''),
                                help="Example: LWF, SS, AMF. Leave blank if none."
                            )
                            # -----------------------
                    
                        with _edit_tabs[1]:
                            st.subheader("🌍 Team information")
                    
                            # Row 3: Nation + Club + League
                            col1, col2, col3 = st.columns(3)
                    
                            with col1:
                                existing_nations = [""] + sorted([x for x in df['Nation'].astype(str).unique() if str(x).strip()])
                                current_nation = data.get('Nation', '')
                                if current_nation and current_nation not in existing_nations:
                                    existing_nations.insert(1, current_nation)
                                nation_idx = existing_nations.index(current_nation) if current_nation in existing_nations else 0
                                nation = st.selectbox("🏴 Nation", existing_nations, index=nation_idx)
                                if nation == "":
                                    nation_new = st.text_input("Enter a new nation", key="nation_new")
                                    if nation_new:
                                        nation = nation_new
                    
                            # Club -> League tự điền (suy ra từ sheet + học
                            # từ sửa tay trong phiên), như panel chính.
                            _fb_map, _ = derive_club_league_map(
                                df, st.session_state.get('club_league_learned') or {})
                            _fb_sheet_map, _ = derive_club_league_map(df)
                            _fb_id = (f"{data.get('Player_ID') or data.get('Player')}"
                                      f"_{data.get('Club', '')}_{data.get('League', '')}")
                            if st.session_state.get('_fb_identity') != _fb_id:
                                st.session_state['_fb_identity'] = _fb_id
                                st.session_state['fb_club'] = data.get('Club', '') or ''
                                st.session_state['fb_league'] = data.get('League', '') or ''
                                st.session_state['club_new'] = ''
                                st.session_state['league_new'] = ''
                            def _fb_club_changed():
                                _picked = st.session_state.get('fb_club', '')
                                _known = {_norm_club_key(k): v for k, v in _fb_map.items()}
                                _auto = _known.get(_norm_club_key(_picked))
                                if _auto:
                                    st.session_state['fb_league'] = _auto
                                    st.session_state['league_new'] = ''
                            def _fb_league_changed():
                                _club_val = st.session_state.get('fb_club', '') \
                                    or (st.session_state.get('club_new') or '').strip()
                                _league_val = st.session_state.get('fb_league', '') \
                                    or (st.session_state.get('league_new') or '').strip()
                                # Chỉ học club chưa có trong sheet; club
                                # đã biết sửa league tay chỉ áp dụng cho
                                # thẻ này, lần sau vẫn tự điền league sheet.
                                if (_club_val and _league_val and _norm_club_key(_club_val)
                                        not in {_norm_club_key(k) for k in _fb_sheet_map}):
                                    _learned = dict(st.session_state.get('club_league_learned') or {})
                                    _learned[_club_val] = _league_val
                                    st.session_state['club_league_learned'] = _learned
                            with col2:
                                existing_clubs = [""] + sorted(
                                    {*[x for x in df['Club'].astype(str).unique() if str(x).strip()],
                                     *_fb_map.keys()})
                                if st.session_state.get('fb_club') and st.session_state['fb_club'] not in existing_clubs:
                                    existing_clubs.insert(1, st.session_state['fb_club'])
                                club = st.selectbox("⚽ Club", existing_clubs, key="fb_club",
                                                    on_change=_fb_club_changed)
                                if club == "":
                                    club_new = st.text_input("Enter a new club", key="club_new")
                                    if club_new:
                                        club = club_new

                            with col3:
                                existing_leagues = [""] + sorted(
                                    {*[x for x in df['League'].astype(str).unique() if str(x).strip()],
                                     *_fb_map.values()})
                                if st.session_state.get('fb_league') and st.session_state['fb_league'] not in existing_leagues:
                                    existing_leagues.insert(1, st.session_state['fb_league'])
                                league = st.selectbox("🏆 League", existing_leagues, key="fb_league",
                                                      on_change=_fb_league_changed)
                                if league == "":
                                    league_new = st.text_input("Enter a new league", key="league_new",
                                                               on_change=_fb_league_changed)
                                    if league_new:
                                        league = league_new
                    
                        # Row 4: Thể chất & thuộc tính
                        with _edit_tabs[2]:
                            st.subheader("📊 Physicals & Attributes")
                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                region_val = st.text_input("Region", value=data.get('Region', ''))
                            with col2:
                                height_val = st.text_input("Height (cm)", value=str(data.get('Height', '') or ''))
                            with col3:
                                weight_val = st.text_input("Weight (kg)", value=str(data.get('Weight', '') or ''))
                            with col4:
                                age_val = st.text_input("Age", value=str(data.get('Age', '') or ''))
                    
                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                foot_val = st.text_input("Foot", value=data.get('Foot', ''))
                            with col2:
                                wf_usage_val = st.text_input("Weak Foot Usage", value=data.get('Weak Foot Usage', ''))
                            with col3:
                                wf_acc_val = st.text_input("Weak Foot Accuracy", value=data.get('Weak Foot Accuracy', ''))
                            with col4:
                                form_val = st.text_input("Form", value=data.get('Form', ''))
                    
                            col1, col2 = st.columns(2)
                            with col1:
                                injury_val = st.text_input("Injury Resistance", value=data.get('Injury Resistance', ''))
                    
                            # Skills
                        with _edit_tabs[3]:
                            st.subheader("🎮 Skills")
                            skills = st.text_area(
                                "Skill list (comma-separated)",
                                value=data.get('Skills', ''),
                                height=100,
                                help="Example: Heading, Man Marking, Interception"
                            )
                    
                            st.subheader("🚀 Booster Type")
                            current_booster_type = _normalize_booster_type(data.get('Booster Type', 'National' if data.get('National Booster', False) else 'None'))
                            booster_type = st.selectbox(
                                "Booster Type",
                                ["None", "National", "Club", "League"],
                                index=["None", "National", "Club", "League"].index(current_booster_type),
                                help="Choose the booster scope. Only one type can be active at a time. The ratings apply for the selected group."
                            )
                            booster_enabled = booster_type != 'None'
                            col1, col2, col3 = st.columns(3)
                            with col1:
                                booster_1_7 = st.number_input(
                                    "Boosted Rating (1–7 team mates)",
                                    min_value=1, max_value=150,
                                    value=int(data.get('Booster Rating 1-7', 0) or data.get('Rating', 90)),
                                    help="Effective boosted Rating when you own 1–7 players in the selected group"
                                )
                            with col2:
                                booster_8_10 = st.number_input(
                                    "Boosted Rating (8–10 team mates)",
                                    min_value=1, max_value=150,
                                    value=int(data.get('Booster Rating 8-10', 0) or data.get('Rating', 90)),
                                    help="Effective boosted Rating when you own 8–10 players in the selected group"
                                )
                            with col3:
                                booster_11_23 = st.number_input(
                                    "Boosted Rating (11–23 team mates)",
                                    min_value=1, max_value=150,
                                    value=int(data.get('Booster Rating 11-23', 0) or data.get('Rating', 90)),
                                    help="Effective boosted Rating when you own 11–23 players in the selected group"
                                )

                    
                        # Buttons
                        col1, col2, col3 = st.columns([2, 1, 1])
                        with col2:
                            cancel_btn = st.button("❌ Cancel", use_container_width=True)
                        with col3:
                            save_btn = st.button("💾 Save player", type="primary", use_container_width=True)
                        is_bench_val = bool(data.get('Is Bench', False))
                    
                # Hệ quy chiếu đổi theo thông tin đang chỉnh: rating, club,
                # nation, league, vị trí, loại thẻ khác dữ liệu gốc thì
                # chấm lại banner ngay theo giá trị mới
                _edited_frame = (str(player_name).strip(), int(rating), str(position).upper(),
                                 str(club), str(nation), str(league), str(player_type))
                _original_frame = (str(data.get('Player', '')).strip(), int(data.get('Rating', 0) or 0),
                                   str(data.get('Position', '')).upper(), str(data.get('Club', '')),
                                   str(data.get('Nation', '')), str(data.get('League', '')),
                                   str(data.get('Player_Type', 'NON-EPIC')))
                if not _payload and player_name and _edited_frame != _original_frame:
                    try:
                        _live_verdict = evaluate_candidate_pick(
                            {'Player': player_name, 'Rating': int(rating), 'Position': position,
                             'Club': club, 'Nation': nation, 'League': league,
                             'Player_Type': player_type, 'Form': form_val,
                             'Secondary Positions': secondary_pos},
                            data.get('Player_URL', ''), df, rating_override=int(rating))
                        _render_verdict_banner(_live_verdict, _edited=True)
                    except Exception:
                        pass

                # Xử lý buttons
                if cancel_btn:
                    _pack_finish(saved=False)
                    st.session_state.add_preview_data = None
                    st.session_state.add_show_form = False
                    st.rerun()
                
                if save_btn:
                    if not player_name:
                        st.error("❌ Please enter a player name!")
                    elif not position:
                        st.error("❌ Please select a position!")
                    else:
                        player_type_norm = normalize_player_type(player_type)
                        # CHẾ ĐỘ UPGRADE
                        if st.session_state.add_mode == 'upgrade':
                            _other_ids = {str(x).strip() for x in (data.get('Other Version IDs') or []) if str(x).strip()}
                            _selected_name = st.session_state.get('upgrade_selected_player', '')
                            matching_cards = df[
                                df['Player ID'].astype(str).str.strip().isin(_other_ids)
                            ] if _other_ids else df.iloc[0:0]
                            if matching_cards.empty and _selected_name:
                                matching_cards = df[df['Player'].astype(str) == str(_selected_name)]
                            if matching_cards.empty:
                                matching_cards = df[df['Player'].astype(str).str.lower() == str(player_name).strip().lower()]
                            
                            new_df = df.copy()
                            
                            if not matching_cards.empty:
                                old_idx = matching_cards.index[0]
                                old_rating = matching_cards.iloc[0]['Rating']
                                old_type = matching_cards.iloc[0]['Player Type']
                                
                                new_df.at[old_idx, 'Player'] = player_name
                                new_df.at[old_idx, 'Club'] = club
                                new_df.at[old_idx, 'Nation'] = nation
                                new_df.at[old_idx, 'League'] = league
                                new_df.at[old_idx, 'Rating'] = int(rating)
                                new_df.at[old_idx, 'Position'] = position
                                new_df.at[old_idx, 'Position Style'] = position_style
                                new_df.at[old_idx, 'Secondary Positions'] = secondary_pos # LƯU VỊ TRÍ PHỤ
                                new_df.at[old_idx, 'Player Type'] = player_type_norm
                                new_df.at[old_idx, 'Region'] = region_val
                                new_df.at[old_idx, 'Height'] = height_val
                                new_df.at[old_idx, 'Weight'] = weight_val
                                new_df.at[old_idx, 'Age'] = age_val
                                new_df.at[old_idx, 'Foot'] = foot_val
                                new_df.at[old_idx, 'Weak Foot Usage'] = wf_usage_val
                                new_df.at[old_idx, 'Weak Foot Accuracy'] = wf_acc_val
                                new_df.at[old_idx, 'Form'] = form_val
                                new_df.at[old_idx, 'Injury Resistance'] = injury_val
                                new_df.at[old_idx, 'Player URL'] = data.get('Player_URL', '')
                                new_df.at[old_idx, 'Player ID'] = data.get('Player_ID', '')
                                new_df.at[old_idx, 'Skills'] = skills
                                new_df.at[old_idx, 'Epic_Priority'] = 0 if player_type_norm == "EPIC" else 1
                                new_df.at[old_idx, 'National Booster'] = booster_type == 'National'
                                new_df.at[old_idx, 'Booster Type'] = booster_type
                                new_df.at[old_idx, 'Booster Rating 1-7'] = booster_1_7 if booster_enabled else 0
                                new_df.at[old_idx, 'Booster Rating 8-10'] = booster_8_10 if booster_enabled else 0
                                new_df.at[old_idx, 'Booster Rating 11-23'] = booster_11_23 if booster_enabled else 0
                                if 'Is Bench' in new_df.columns:
                                    new_df.at[old_idx, 'Is Bench'] = is_bench_val
                                if isinstance(_panel_build, dict):
                                    _write_build_fields(new_df, old_idx, _panel_build)
                                else:
                                    _synced = sync_build_familiarity(
                                        new_df, old_idx, secondary=secondary_pos,
                                        primary=position,
                                        partial=data.get('Partial Positions'))
                                    new_df.at[old_idx, 'Build'] = json.dumps(
                                        _synced, ensure_ascii=False, separators=(',', ':'))
                                
                                try:
                                    if save_data_to_gsheet(new_df):
                                        rating_diff = int(rating) - old_rating
                                        st.success(f"✅ Upgraded **{player_name}**: {old_rating} ({old_type}) → {rating} ({player_type}) ({rating_diff:+d})")
                                        st.info(f"📍 {club} | {nation} | {league}")
                                        
                                        _pack_finish(saved=True, player_id=str(data.get('Player_ID', '')))
                                        st.session_state.add_preview_data = None
                                        st.session_state.add_show_form = False
                                        st.cache_data.clear()
                                        st.balloons()
                                        
                                        time.sleep(1.5)
                                        st.rerun()
                                    else:
                                        st.error("❌ Could not save data!")
                                except Exception as e:
                                    st.error(f"❌ Error: {e}")
                            else:
                                st.warning("⚠️ No owned version found to upgrade")
                                st.info("💡 Will add a new version instead of upgrading")
                                
                                new_player = {
                                    "Player": player_name,
                                    "Rating": int(rating),
                                    "Position": position,
                                    "Position Style": position_style,
                                    "Secondary Positions": secondary_pos, # LƯU VỊ TRÍ PHỤ
                                    "Player Type": player_type_norm,
                                    "Nation": nation,
                                    "Club": club,
                                    "League": league,
                                    "Region": region_val,
                                    "Height": height_val,
                                    "Weight": weight_val,
                                    "Age": age_val,
                                    "Foot": foot_val,
                                    "Weak Foot Usage": wf_usage_val,
                                    "Weak Foot Accuracy": wf_acc_val,
                                    "Form": form_val,
                                    "Injury Resistance": injury_val,
                                    "Player URL": data.get('Player_URL', ''),
                                    "Player ID": data.get('Player_ID', ''),
                                    "Skills": skills,
                                    "Epic_Priority": 0 if player_type_norm == "EPIC" else 1,
                                    "National Booster": booster_type == 'National',
                                    "Booster Type": booster_type,
                                    "Booster Rating 1-7": booster_1_7 if booster_enabled else 0,
                                    "Booster Rating 8-10": booster_8_10 if booster_enabled else 0,
                                    "Booster Rating 11-23": booster_11_23 if booster_enabled else 0,
                                        "Is Bench": is_bench_val,
                                }
                                
                                new_df = pd.concat([new_df, pd.DataFrame([new_player])], ignore_index=True)
                                if isinstance(_panel_build, dict):
                                    _write_build_fields(new_df, new_df.index[-1], _panel_build)
                                else:
                                    _synced = sync_build_familiarity(
                                        new_df, new_df.index[-1], secondary=secondary_pos,
                                        primary=position,
                                        partial=data.get('Partial Positions'))
                                    new_df.at[new_df.index[-1], 'Build'] = json.dumps(
                                        _synced, ensure_ascii=False, separators=(',', ':'))
                                
                                try:
                                    if save_data_to_gsheet(new_df):
                                        st.success(f"✅ Successfully added player **{player_name}**!")

                                        _pack_finish(saved=True, player_id=str(data.get('Player_ID', '')))
                                        st.session_state.add_preview_data = None
                                        st.session_state.add_show_form = False
                                        st.cache_data.clear()
                                        st.balloons()

                                        time.sleep(1)
                                        st.rerun()
                                    else:
                                        st.error("❌ Could not save data to Google Sheets!")
                                except Exception as e:
                                    st.error(f"❌ Error saving: {e}")
                        else:
                            new_player = {
                                "Player": player_name,
                                "Rating": int(rating),
                                "Position": position,
                                "Position Style": position_style,
                                "Secondary Positions": secondary_pos,
                                "Player Type": player_type_norm,
                                "Nation": nation,
                                "Club": club,
                                "League": league,
                                "Region": region_val,
                                "Height": height_val,
                                "Weight": weight_val,
                                "Age": age_val,
                                "Foot": foot_val,
                                "Weak Foot Usage": wf_usage_val,
                                "Weak Foot Accuracy": wf_acc_val,
                                "Form": form_val,
                                "Injury Resistance": injury_val,
                                "Player URL": data.get('Player_URL', ''),
                                "Player ID": data.get('Player_ID', ''),
                                "Skills": skills,
                                "Epic_Priority": 0 if player_type_norm == "EPIC" else 1,
                                "National Booster": booster_type == 'National',
                                "Booster Type": booster_type,
                                "Booster Rating 1-7": booster_1_7 if booster_enabled else 0,
                                "Booster Rating 8-10": booster_8_10 if booster_enabled else 0,
                                "Booster Rating 11-23": booster_11_23 if booster_enabled else 0,
                                        "Is Bench": is_bench_val,
                            }

                            new_df = pd.concat([df, pd.DataFrame([new_player])], ignore_index=True)
                            if isinstance(_panel_build, dict):
                                _write_build_fields(new_df, new_df.index[-1], _panel_build)
                            else:
                                _synced = sync_build_familiarity(
                                    new_df, new_df.index[-1], secondary=secondary_pos,
                                    primary=position,
                                    partial=data.get('Partial Positions'))
                                new_df.at[new_df.index[-1], 'Build'] = json.dumps(
                                    _synced, ensure_ascii=False, separators=(',', ':'))

                            try:
                                if save_data_to_gsheet(new_df):
                                    st.success(f"✅ Successfully added player **{player_name}**!")

                                    _pack_finish(saved=True, player_id=str(data.get('Player_ID', '')))
                                    st.session_state.add_preview_data = None
                                    st.session_state.add_show_form = False
                                    st.cache_data.clear()
                                    st.balloons()

                                    time.sleep(1)
                                    st.rerun()
                                else:
                                    st.error("❌ Could not save data to Google Sheets!")
                            except Exception as e:
                                st.error(f"❌ Error saving: {e}")
            



def render_tab_calculator(df):
        def _row_f_stats(row):
            out = {}
            for _s in _F_STAT_ORDER:
                _v = pd.to_numeric(pd.Series([row.get(f'F {_s}')]), errors='coerce').iloc[0]
                if pd.notna(_v):
                    out[_s] = int(_v)
            return out

        def _row_f_num(row, col):
            _v = pd.to_numeric(pd.Series([row.get(col)]), errors='coerce').iloc[0]
            return float(_v) if pd.notna(_v) else None

        def _row_build_cache(row):
            try:
                _b = json.loads(str(row.get('Build', '') or ''))
            except Exception:
                return {}, {}
            if not isinstance(_b, dict):
                return {}, {}
            _bs = _b.get('baseStats') if isinstance(_b.get('baseStats'), dict) else {}
            _cm = _b.get('cardMeta') if isinstance(_b.get('cardMeta'), dict) else {}
            return _bs, _cm

        def _row_level(row):
            try:
                _b = json.loads(str(row.get('Build', '') or ''))
            except Exception:
                return None
            if not isinstance(_b, dict):
                return None
            _cm = _b.get('cardMeta') if isinstance(_b.get('cardMeta'), dict) else {}
            _lv = _b.get('level', _cm.get('level', _cm.get('levelCap')))
            try:
                return int(_lv)
            except Exception:
                return None

        _calculator_players = [
            {
                "id": str(row.get('Player ID', '')).strip(),
                "name": str(row.get('Player', '')).strip(),
                "position": str(row.get('Position', '')).strip(),
                "rating": int(pd.to_numeric(pd.Series([row.get('Rating')]), errors='coerce').fillna(0).iloc[0]),
                "level": _row_level(row),
                "club": str(row.get('Club', '')).strip(),
                "nation": str(row.get('Nation', '')).strip(),
                "league": str(row.get('League', '')).strip(),
                "type": str(row.get('Player Type', '')).strip(),
                "secondaryPositions": str(row.get('Secondary Positions', '') or '').strip(),
                "build": str(row.get('Build', '') or '').strip(),
                "baseStats": _row_build_cache(row)[0],
                "cardMeta": _row_build_cache(row)[1],
                "stats": _row_f_stats(row),
                "stats90": _row_f_num(row, 'F Stats90'),
                "stats85": (sum(1 for _v in _row_f_stats(row).values() if _v >= 85)
                            if _row_f_stats(row) else None),
                "stats80": _row_f_num(row, 'F Stats80'),
                "precise": _row_f_num(row, 'F Precise'),
            }
            for _, row in df.iterrows()
            # Calculator Database is the full collection: POTW and
            # level-1 cards rated 96+ are included like every other card.
            if str(row.get('Player ID', '')).strip()
        ]
        _owned_eff = apply_club_league_booster(apply_national_booster(df.copy()))
        _owned_index = [
            {"id": str(r.get('Player ID','')).strip(), "name": str(r.get('Player','')).strip(),
             "club": str(r.get('Club','')).strip(), "nation": str(r.get('Nation','')).strip(),
             "league": str(r.get('League','')).strip(),
             "rating": int(pd.to_numeric(pd.Series([r.get('Rating')]), errors='coerce').fillna(0).iloc[0]),
             "peak": _owned_dup_peak(r), "type": str(r.get('Player Type','')).strip(),
             "boosterType": ('League' if _is_total_package(r) else
                             _normalize_booster_type(r.get('Booster Type', 'None'))),
             "squadLink": bool(_is_peak_booster_card(r)),
             "effClub": int(pd.to_numeric(pd.Series([r.get('Effective_Club_Rating', r.get('Rating'))]), errors='coerce').fillna(0).iloc[0]),
             "effNation": int(pd.to_numeric(pd.Series([r.get('Effective_Nation_Rating', r.get('Rating'))]), errors='coerce').fillna(0).iloc[0]),
             "effLeague": int(pd.to_numeric(pd.Series([r.get('Effective_League_Rating', r.get('Rating'))]), errors='coerce').fillna(0).iloc[0])}
            for _, r in _owned_eff.iterrows() if str(r.get('Player ID','')).strip()]
        _calc_value = efootball_run_component(
            players=_calculator_players,
            owned=_owned_index,
            targets={'club': list(target_clubs), 'nation': list(target_nations), 'league': list(target_leagues)},
            proxy_result=st.session_state.get('calculator_proxy_result'),
            key="efootball_run",
        )
        # The calculator asks the backend to fetch PESDB pages (public CORS
        # proxies are unreliable); fetch server-side and pass the HTML back.
        if isinstance(_calc_value, dict) and _calc_value.get('fetchUrl'):
            _nonce = _calc_value.get('nonce')
            if _nonce != st.session_state.get('calculator_proxy_nonce'):
                st.session_state.calculator_proxy_nonce = _nonce
                _target = str(_calc_value['fetchUrl'])
                try:
                    try:
                        _resp = requests.get(_target, headers=HEADERS, timeout=25)
                        _resp.raise_for_status()
                        _proxy_html = _resp.text
                        if 'page not found' in _proxy_html.lower():
                            raise ValueError('PESDB player page not found')
                    except Exception:
                        _proxy_html = fetch_efhub_fallback_html(
                            extract_pesdb_player_id(_target))
                        if not _proxy_html:
                            raise
                    st.session_state.calculator_proxy_result = {
                        'nonce': _nonce, 'html': _proxy_html,
                    }
                except Exception as _exc:
                    st.session_state.calculator_proxy_result = {
                        'nonce': _nonce, 'error': str(_exc),
                    }
                st.rerun()

        # Nút Thêm ngay/Upgrade ngay trong Calculator: sang tab Add với
        # build settings hiện tại được giữ nguyên.
        if isinstance(_calc_value, dict) and isinstance(_calc_value.get('openAdd'), dict):
            _oa_nonce = _calc_value.get('nonce')
            if _oa_nonce != st.session_state.get('calculator_open_add_nonce'):
                st.session_state.calculator_open_add_nonce = _oa_nonce
                _oa = _calc_value['openAdd']
                st.session_state.compare_quick_add = {
                    'url': _oa.get('url') or _oa.get('playerId'),
                    'is_upgrade': _oa.get('isUpgrade'),
                    'sheet_name': _oa.get('sheetName', ''),
                    'build': _oa.get('build'),
                }
                st.session_state.current_tab = 'add'
                st.session_state.pending_nav = 'add'
                st.rerun()

        # Cache base stats sau lần fetch PESDB đầu tiên của cầu thủ đã có:
        # merge vào Build JSON, không rerun để không mất trạng thái đang xem.
        if isinstance(_calc_value, dict) and isinstance(_calc_value.get('cacheBase'), dict):
            _cb_nonce = _calc_value.get('nonce')
            if _cb_nonce != st.session_state.get('calculator_cache_nonce'):
                st.session_state.calculator_cache_nonce = _cb_nonce
                _cb = _calc_value['cacheBase']
                _new_df, _cb_name = apply_base_cache(
                    df, _cb.get('playerId'), _cb.get('baseStats'), _cb.get('cardMeta'))
                if _new_df is not None and save_data_to_gsheet(_new_df):
                    st.toast(f"⚡ Đã lưu cache chỉ số gốc cho {_cb_name} — lần sau load không qua PESDB.")
                    st.cache_data.clear()

        # Nút SAVE BUILD trong tab calculator: lưu build vào cột Build
        # của đúng cầu thủ trong sheet, mở lại tự nạp.
        if isinstance(_calc_value, dict) and isinstance(_calc_value.get('saveBuild'), dict):
            _sb_nonce = _calc_value.get('nonce')
            if _sb_nonce != st.session_state.get('calculator_save_nonce'):
                st.session_state.calculator_save_nonce = _sb_nonce
                _sb = _calc_value['saveBuild']
                _new_df, _sb_name = apply_saved_build(df, _sb.get('playerId'), _sb.get('build'))
                if _new_df is None:
                    st.toast("⚠️ Không tìm thấy cầu thủ này trong kho để lưu build.")
                elif save_data_to_gsheet(_new_df):
                    st.toast(f"💾 Đã lưu build cho {_sb_name} vào sheet.")
                    st.cache_data.clear()
                    st.rerun()
                else:
                    st.toast("⚠️ Lưu build thất bại, thử lại sau.")
