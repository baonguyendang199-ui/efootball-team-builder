# -*- coding: utf-8 -*-
# app.py – Efootball Team Builder (Google Sheets version)
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime
import re
import hashlib
import unicodedata
import uuid
from urllib.parse import quote, urlparse
import requests
from bs4 import BeautifulSoup
import pandas as pd
import plotly.express as px
import streamlit as st
import json
from google.oauth2.service_account import Credentials
import gspread
import numpy as np
from scipy.optimize import linear_sum_assignment
import math
import random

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

st.set_page_config(
    page_title="Efootball Team Builder",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""<style>
@media (min-width:1024px){
 .block-container{max-width:none!important;padding:.6rem .9rem 1rem!important}
 [data-testid="stSidebar"]{min-width:250px!important;max-width:250px!important}
 [data-testid="stSidebar"]>div:first-child{width:250px!important}
 .stApp{font-size:17px}
 iframe{width:100%!important}
}
</style>""", unsafe_allow_html=True)

class EFConstants:
    POSITIONS = ['GK', 'CB', 'LB', 'RB', 'DMF', 'CMF', 'LMF', 'RMF', 'AMF', 'LWF', 'RWF', 'SS', 'CF']
    
    # Mapping nhóm chỉ số (Progression)
    PROG_STATS = [
        {'name': 'Shooting', 'affects': ['Finishing', 'Place Kicking', 'Curl']},
        {'name': 'Passing', 'affects': ['Low Pass', 'Lofted Pass']},
        {'name': 'Dribbling', 'affects': ['Ball Control', 'Dribbling', 'Tight Possession']},
        {'name': 'Dexterity', 'affects': ['Offensive Awareness', 'Acceleration', 'Balance']},
        {'name': 'Lower Body Strength', 'affects': ['Speed', 'Kicking Power', 'Stamina']},
        {'name': 'Aerial Strength', 'affects': ['Heading', 'Jump', 'Physical Contact']},
        {'name': 'Defending', 'affects': ['Defensive Awareness', 'Defensive Engagement', 'Tackling', 'Aggression']},
        {'name': 'GK 1', 'affects': ['Goalkeeping', 'Jump']},
        {'name': 'GK 2', 'affects': ['GK Parrying', 'GK Reach']},
        {'name': 'GK 3', 'affects': ['GK Catching', 'GK Reflexes']}
    ]

    # Hệ số quan trọng (Coefficients)
    COEFFICIENTS = {
        'Height':              [186, 136, 49, 49, 61, 37, 12, 12, 37, 49, 49, 62, 99],
        'Offensive Awareness': [0, 14, 61, 61, 61, 98, 98, 98, 171, 159, 159, 173, 210],
        'Ball Control':        [13, 27, 86, 86, 122, 171, 171, 171, 196, 159, 159, 210, 123],
        'Dribbling':           [0, 14, 61, 61, 37, 98, 122, 110, 122, 159, 159, 123, 62],
        'Tight Possession':    [0, 0, 37, 37, 24, 49, 61, 73, 73, 86, 86, 86, 37],
        'Low Pass':            [27, 41, 61, 61, 122, 208, 135, 135, 196, 73, 73, 99, 37],
        'Lofted Pass':         [40, 68, 147, 147, 122, 159, 196, 196, 159, 98, 98, 74, 12],
        'Finishing':           [0, 27, 24, 24, 37, 73, 86, 86, 184, 159, 159, 284, 358],
        'Place Kicking':       [0, 14, 24, 24, 12, 12, 24, 24, 12, 12, 12, 12, 12], 
        'Curl':                [0, 14, 24, 24, 12, 12, 24, 24, 12, 12, 12, 12, 12],
        'Heading':             [0, 55, 24, 24, 61, 24, 12, 12, 24, 24, 24, 25, 62],
        'Defensive Awareness': [13, 286, 147, 147, 220, 86, 49, 49, 24, 12, 12, 0, 0],
        'Defensive Engagement':[0, 14, 24, 24, 24, 24, 24, 24, 24, 24, 24, 12, 12],
        'Tackling':            [0, 191, 86, 86, 122, 86, 24, 24, 24, 12, 12, 12, 12],
        'Aggression':          [0, 82, 37, 37, 98, 37, 12, 12, 12, 12, 12, 12, 12],
        'Kicking Power':       [53, 27, 24, 24, 49, 73, 24, 24, 73, 61, 61, 99, 123],
        'Speed':               [13, 136, 220, 220, 61, 61, 196, 196, 98, 220, 220, 86, 99],
        'Acceleration':        [40, 150, 184, 184, 61, 86, 159, 159, 86, 159, 159, 99, 123],
        'Physical Contact':    [80, 204, 98, 98, 122, 49, 24, 24, 24, 37, 37, 37, 86],
        'Balance':             [0, 0, 24, 24, 12, 24, 61, 61, 24, 73, 73, 74, 86],
        'Jump':                [133, 109, 37, 37, 37, 12, 12, 12, 12, 24, 24, 37, 62],
        'Goalkeeping':         [279, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        'GK Catching':         [226, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        'GK Reach':            [226, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        'GK Reflexes':         [173, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        'GK Parrying':         [173, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        'Stamina':             [0, 68, 196, 196, 196, 196, 147, 147, 86, 49, 49, 49, 37],
        'Weak Foot Accuracy':  [4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4]
    }
    
    BOOSTERS = [
        {'name': 'None', 'stats': []},
        {'name': 'Accuracy', 'stats': ['Low Pass', 'Lofted Pass', 'Finishing', 'Kicking Power']},
        {'name': 'Aerial', 'stats': ['Finishing', 'Heading', 'Jump', 'Physical Contact']},
        {'name': 'Agility', 'stats': ['Speed', 'Acceleration', 'Balance', 'Stamina']},
        {'name': 'Ball-carrying', 'stats': ['Dribbling', 'Tight Possession', 'Speed', 'Balance']},
        {'name': 'Crossing', 'stats': ['Lofted Pass', 'Curl', 'Speed', 'Stamina']},
        {'name': 'Defending', 'stats': ['Defensive Awareness', 'Tackling', 'Acceleration', 'Jump']},
        {'name': 'Duel', 'stats': ['Defensive Awareness', 'Tackling', 'Speed', 'Stamina']},
        {'name': 'Fantasista', 'stats': ['Ball Control', 'Dribbling', 'Finishing', 'Balance']},
        {'name': 'Free-kick', 'stats': ['Finishing', 'Place Kicking', 'Curl', 'Kicking Power']},
        {'name': 'Goalkeeping', 'stats': ['Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes']},
        {'name': 'Passing', 'stats': ['Low Pass', 'Lofted Pass', 'Curl', 'Kicking Power']},
        {'name': 'Physicality', 'stats': ['Jump', 'Physical Contact', 'Balance', 'Stamina']},
        {'name': 'Shooting', 'stats': ['Ball Control', 'Finishing', 'Kicking Power', 'Physical Contact']},
        {'name': 'Speed', 'stats': ['Speed', 'Acceleration', 'Dribbling', 'Stamina']},
        {'name': 'Strength', 'stats': ['Speed', 'Kicking Power', 'Jump', 'Physical Contact']},
        {'name': 'Technique', 'stats': ['Ball Control', 'Dribbling', 'Tight Possession', 'Low Pass']}
    ]

    @staticmethod
    def get_pos_idx(pos):
        return EFConstants.POSITIONS.index(pos) if pos in EFConstants.POSITIONS else 12

class EFMath:
    @staticmethod
    def get_points_for_level(max_level):
        # Logic tính tổng điểm có được khi đạt max level
        # Đây là ước lượng dựa trên đường cong chuẩn của game
        if max_level <= 1: return 0
        # Formula đơn giản hóa: (MaxLevel - 1) * 2
        return (max_level - 1) * 2

    @staticmethod
    def calc_cost(current_level):
        # Chi phí để nâng cấp stat tiếp theo
        # > 4: 1pt, >8: 2pts...
        if current_level < 4: return 1
        if current_level < 8: return 2
        if current_level < 12: return 3
        if current_level < 16: return 4
        if current_level < 20: return 5
        if current_level < 24: return 6
        return 7 # Cap cost

    @staticmethod
    def calculate_ovr(stats, pos_idx):
        k = 0
        for key, val in stats.items():
            if key in EFConstants.COEFFICIENTS:
                coef = EFConstants.COEFFICIENTS[key][pos_idx]
                if key == 'Weak Foot Accuracy':
                    val_calc = math.floor(59 * val / 3 + 40)
                    k += (val_calc - 25) * coef
                elif key == 'Height':
                    k += (val - 136) * coef
                else:
                    k += (val - 25) * coef

        precise = math.floor(100 * (k + 500) / 1000 + 0.5) / 100
        return precise

class EFAutoBuild:
    @staticmethod
    def optimize(base_stats, position, available_points):
        """Thuật toán Greedy để tự động phân phối điểm tối ưu OVR"""
        pos_idx = EFConstants.get_pos_idx(position)
        
        # Sao chép allocation hiện tại (bắt đầu từ 0)
        allocation = {stat['name']: 0 for stat in EFConstants.PROG_STATS}
        current_stats = base_stats.copy()
        remaining_points = available_points
        
        # Vòng lặp tối ưu
        while remaining_points > 0:
            best_stat_name = None
            best_efficiency = -1
            
            # Thử nâng cấp từng loại chỉ số
            for group in EFConstants.PROG_STATS:
                grp_name = group['name']
                curr_lvl = allocation[grp_name]
                
                # Check giới hạn
                if curr_lvl >= 99: continue # Không thể nâng quá 99
                
                # Tính chi phí
                cost = EFMath.calc_cost(curr_lvl)
                if cost > remaining_points: continue
                if cost == 0: cost = 1 # Tránh chia cho 0 (dù logic cost >=1)
                
                # Tính OVR tăng thêm bao nhiêu?
                # Thay vì tính lại toàn bộ OVR, ta tính tổng (Hệ số * 1) của các chỉ số con
                gain = 0
                for affected in group['affects']:
                    # Chỉ số hiện tại của stat con
                    curr_val = current_stats.get(affected, 40)
                    if curr_val >= 99: continue # Đã max stat con
                    
                    coef = EFConstants.COEFFICIENTS.get(affected, [0]*13)[pos_idx]
                    gain += coef # Tăng 1 đơn vị stat = tăng 'coef' điểm hệ số
                
                efficiency = gain / cost
                
                if efficiency > best_efficiency:
                    best_efficiency = efficiency
                    best_stat_name = grp_name
            
            # Nếu tìm được nước đi tốt nhất
            if best_stat_name and best_efficiency > 0:
                cost = EFMath.calc_cost(allocation[best_stat_name])
                allocation[best_stat_name] += 1
                remaining_points -= cost
                
                # Update temp stats
                group = next(g for g in EFConstants.PROG_STATS if g['name'] == best_stat_name)
                for affected in group['affects']:
                    if affected in current_stats:
                        current_stats[affected] = min(current_stats[affected] + 1, 99)
            else:
                break # Không còn gì để nâng hoặc không đủ điểm
                
        return allocation, remaining_points

## Calculator removed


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
]
GENERIC_SORT_DIRECTIONS = [
    ("Highest first", "desc"),
    ("Lowest first", "asc"),
]
MAX_GENERIC_FIELD_VALUES = {
    'height': 250,
    'weight': 150,
    'age': 100,
    'rating': 150,
}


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



# --- GOOGLE SHEETS CONNECTION ---
@st.cache_resource
def get_gsheet_connection():
    """Connect to Google Sheets"""
    scope = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    
    credentials = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"],
        scopes=scope
    )
    
    client = gspread.authorize(credentials)
    return client

@st.cache_data(ttl=600)
def load_data_from_gsheet():
    """Read data from Google Sheets"""
    try:
        client = get_gsheet_connection()
        sheet = client.open_by_key(st.secrets["spreadsheet_id"]).sheet1
        data = sheet.get_all_records()
        df = pd.DataFrame(data)
        legacy_columns = [
            "", "Added Skills",
            "BMI", "Arm Length", "Shoulder Width", "Neck Length", "Chest Measurement",
            "Neck Size", "Shoulder Height", "Leg Length", "Thigh Size", "Waist Size",
            "Arm Size", "Calf Size", "Leg Coverage Radius", "Arm Coverage Radius",
            "Jumping Height", "Torso Collision", "Leg Length Based Height",
            # Derived on load, never persisted in the sheet:
            "Needed_By_Club", "Needed_By_League", "Needed_By_National",
        ]
        df = df.drop(columns=legacy_columns, errors='ignore')
        
        # Ensure required columns (THÊM Secondary Positions VÀO ĐÂY)
        required_cols = [
            "Player", "Rating", "Position", "Position Style", "Player Type",
            "Nation", "Club", "League",
            "Region", "Height", "Weight", "Age", "Foot",
            "Weak Foot Usage", "Weak Foot Accuracy", "Form", "Injury Resistance",
            "Player URL", "Player ID", "Skills", "Secondary Positions",
            "Is Bench", "Booster Type", "Booster Rating 1-7", "Booster Rating 8-10", "Booster Rating 11-23",
            "Build",
        ]
        for col in required_cols:
            if col not in df.columns:
                if col == "Rating":
                    df[col] = 0
                elif col == "Booster Type":
                    df[col] = "None"
                else:
                    df[col] = ""
        
        # Clean data
        df["Rating"] = pd.to_numeric(df["Rating"], errors='coerce').fillna(0).astype(int)
        df = df[df["Rating"] > 0].copy()
        
        # Làm sạch dữ liệu (THÊM Secondary Positions VÀO ĐÂY)
        for col in [
            "Player", "Position", "Position Style", "Player Type",
            "Nation", "Club", "League",
            "Region", "Height", "Weight", "Age", "Foot",
            "Weak Foot Usage", "Weak Foot Accuracy", "Form", "Injury Resistance",
            "Player URL", "Player ID", "Skills", "Secondary Positions", "Is Bench", "Booster Type", "Build",
        ]:
            if col in df.columns:
                df[col] = df[col].fillna('').astype(str).replace(['nan', 'None', 'NaN', '<NA>'], '').str.strip()

        
        if "Is Bench" not in df.columns:
            df["Is Bench"] = False
        df["Is Bench"] = df["Is Bench"].apply(lambda v: str(v).strip().lower() in {'1','true','yes','y','bench','substitute','reserve'})
        
        if "Player Type" in df.columns:
            df["Player Type"] = df["Player Type"].apply(normalize_player_type)
        else:
            df["Player Type"] = 'NON-EPIC'
        
        df["Epic_Priority"] = df["Player Type"].apply(lambda x: 0 if x == "EPIC" else 1)

        # Fix lỗi vị trí
        if 'Position' in df.columns:
            df['Position'] = df['Position'].astype(str).str.upper().str.strip()

        # Migrate legacy column names if present
        _legacy_cols = {
            'Has_National_Booster': 'National Booster',
            'Booster_Rating_1_7': 'Booster Rating 1-7',
            'Booster_Rating_8_10': 'Booster Rating 8-10',
            'Booster_Rating_11_23': 'Booster Rating 11-23',
        }
        for old_col, new_col in _legacy_cols.items():
            if old_col in df.columns and new_col not in df.columns:
                df[new_col] = df[old_col]

        if 'Booster Type' not in df.columns:
            df['Booster Type'] = df['National Booster'].apply(lambda v: 'National' if _parse_bool(v) else 'None') if 'National Booster' in df.columns else 'None'
        else:
            df['Booster Type'] = df['Booster Type'].apply(_normalize_booster_type)
            if 'National Booster' in df.columns:
                df.loc[df['Booster Type'] == 'None', 'Booster Type'] = df.loc[df['Booster Type'] == 'None', 'National Booster'].apply(lambda v: 'National' if _parse_bool(v) else 'None')

        df['Booster Type'] = df['Booster Type'].apply(_normalize_booster_type)
        df['National Booster'] = df['Booster Type'].apply(lambda t: t == 'National')

        df = apply_national_booster(df)
        df = apply_club_league_booster(df)
        df = calculate_top23_count(df)
        
        return df
    except Exception as e:
        st.error(f"❌ Error reading data: {e}")
        return pd.DataFrame()

def save_data_to_gsheet(df):
    """Write data to Google Sheets"""
    try:
        # Check if dataframe is empty
        if df.empty:
            st.error("⚠️ Cannot save: DataFrame is empty!")
            return False
            
        client = get_gsheet_connection()
        sheet = client.open_by_key(st.secrets["spreadsheet_id"]).sheet1
        
        # Remove computed/legacy columns before saving so they never
        # reappear in the sheet (they are re-derived on load).
        df_save = df.drop(columns=[
            'Epic_Priority', 'Effective_Nation_Rating', 'Effective_Club_Rating',
            'Effective_League_Rating', 'Top23_Count', 'National Booster',
            'Needed_By_Club', 'Needed_By_League', 'Needed_By_National', '',
            'Added Skills', 'BMI', 'Arm Length', 'Shoulder Width', 'Neck Length',
            'Chest Measurement', 'Neck Size', 'Shoulder Height', 'Leg Length',
            'Thigh Size', 'Waist Size', 'Arm Size', 'Calf Size',
            'Leg Coverage Radius', 'Arm Coverage Radius', 'Jumping Height',
            'Torso Collision', 'Leg Length Based Height',
        ], errors='ignore').copy()

        
        # Build đã lưu từ tab Build Calculator: luôn giữ cột này trong sheet
        if 'Build' not in df_save.columns:
            df_save['Build'] = ''
        df_save['Build'] = df_save['Build'].fillna('').astype(str).replace(['nan', 'None', 'NaN', '<NA>'], '')

        # CRITICAL: Replace NaN/inf values with empty string or 0
        # This prevents JSON error when saving to Google Sheets
        df_save = df_save.fillna('')  # Fill NaN with empty string
        
        # Replace inf values if any
        df_save = df_save.replace([float('inf'), float('-inf')], '')
        
        # Check again after cleaning
        if df_save.empty:
            st.error("⚠️ Cannot save: DataFrame is empty after processing!")
            return False
        
        # Clear and update
        sheet.clear()
        sheet.update([df_save.columns.values.tolist()] + df_save.values.tolist())
        return True
    except Exception as e:
        st.error(f"❌ Error saving data: {e}")
        # Don't clear sheet if there's an error!
        return False


_F_STAT_ORDER = [
    'Offensive Awareness', 'Ball Control', 'Dribbling', 'Tight Possession',
    'Low Pass', 'Lofted Pass', 'Finishing', 'Heading', 'Place Kicking', 'Curl',
    'Defensive Awareness', 'Defensive Engagement', 'Tackling', 'Aggression',
    'Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes', 'GK Reach',
    'Speed', 'Acceleration', 'Kicking Power', 'Jump', 'Physical Contact',
    'Balance', 'Stamina',
]


def _build_sheet_fields(build):
    """Build JSON + cột F (chỉ số cuối) từ một build dict.

    Cả tab Build Calculator lẫn panel Add/Upgrade đều gửi finalStats
    (26 chỉ số cuối) kèm build; ghi luôn F cùng lúc với Build để cầu
    thủ thêm/lưu sau đợt batch không bị trống chỉ số (Ibrahimović
    23/12/2026). Build cũ không có finalStats thì chỉ ghi Build.
    """
    fields = {'Build': json.dumps(build, ensure_ascii=False, separators=(',', ':'))}
    finals = build.get('finalStats') if isinstance(build, dict) else None
    if isinstance(finals, dict) and all(s in finals for s in _F_STAT_ORDER):
        vals = [int(finals[s]) for s in _F_STAT_ORDER]
        for stat, val in zip(_F_STAT_ORDER, vals):
            fields[f'F {stat}'] = val
        precise = build.get('precise')
        fields['F Precise'] = precise if isinstance(precise, (int, float)) else ''
        fields['F Rating'] = int(precise // 1) if isinstance(precise, (int, float)) else ''
        fields['F Stats90'] = sum(1 for v in vals if v >= 90)
        fields['F Stats80'] = sum(1 for v in vals if v >= 80)
        fields['F Build Code'] = str(build.get('code') or '')
        booster = str(build.get('normalBooster') or '')
        fields['F Booster'] = '' if booster in ('Không có', 'None') else booster
    return fields


def _write_build_fields(df, idx, build):
    for col, val in _build_sheet_fields(build).items():
        if col not in df.columns:
            df[col] = ''
        df.at[idx, col] = val


def apply_saved_build(df, player_id, build):
    """Ghi build (dict) vào cột Build của cầu thủ khớp Player ID
    (fallback: Player URL chứa id). Trả về (new_df, player_name) hoặc
    (None, None) nếu không tìm thấy. Không ghi sheet ở đây."""
    pid = str(player_id or '').strip()
    if not pid or not isinstance(build, dict) or df is None or df.empty:
        return None, None
    new_df = df.copy()
    if 'Build' not in new_df.columns:
        new_df['Build'] = ''
    mask = new_df['Player ID'].astype(str).str.strip() == pid if 'Player ID' in new_df.columns else None
    if mask is None or not mask.any():
        if 'Player URL' in new_df.columns:
            mask = new_df['Player URL'].astype(str).str.contains(pid, regex=False)
        else:
            return None, None
    if not mask.any():
        return None, None
    idx = new_df.index[mask][0]
    _write_build_fields(new_df, idx, build)
    return new_df, str(new_df.at[idx, 'Player'])


def apply_base_cache(df, player_id, base_stats, card_meta):
    """Merge baseStats+cardMeta vào Build JSON hiện có (giữ nguyên
    progression/finalStats/F cũ) để lần load Database sau không phải
    fetch PESDB nữa. Chưa có build thì tạo JSON chỉ chứa cache."""
    pid = str(player_id or '').strip()
    if not pid or not isinstance(base_stats, dict) or df is None or df.empty:
        return None, None
    if not all(stat in base_stats for stat in _F_STAT_ORDER):
        return None, None
    new_df = df.copy()
    if 'Build' not in new_df.columns:
        new_df['Build'] = ''
    mask = new_df['Player ID'].astype(str).str.strip() == pid if 'Player ID' in new_df.columns else None
    if mask is None or not mask.any():
        if 'Player URL' in new_df.columns:
            mask = new_df['Player URL'].astype(str).str.contains(pid, regex=False)
        else:
            return None, None
    if not mask.any():
        return None, None
    idx = new_df.index[mask][0]
    try:
        build = json.loads(str(new_df.at[idx, 'Build'] or ''))
        if not isinstance(build, dict):
            build = {}
    except Exception:
        build = {}
    build.setdefault('v', 1)
    build['baseStats'] = base_stats
    if isinstance(card_meta, dict):
        build['cardMeta'] = card_meta
    new_df.at[idx, 'Build'] = json.dumps(build, ensure_ascii=False, separators=(',', ':'))
    return new_df, str(new_df.at[idx, 'Player'])

# --- SKILLS PRIORITY SYSTEM ---
# Rebuilt 2026-12-18 from the user's per-position tables combined with the
# Amadeusz skill tier list (2026.08, pro-player voting scores /5): each
# skill is ordered by (fit points from its rank in the user's table)
# x (tier score). Heading (T1, no published score) is estimated at 3.30
# and Sole Control (unrated alone, near-useless without Level 3 Double
# Touch) at 1.00. Added where the tier list shows a clear gap: Double
# Touch (CF/AMF), Marseille Turn + Track Back (SS/LWF/RWF/AMF pressing),
# Man Marking (CMF/LMF/RMF), Interception (LMF/RMF); dropped Heel Trick /
# Super Sub / Weighted Pass / Low Lofted Pass / Acrobatic Finishing from
# the tables where they were weakest. Mirrored pairs stay identical.
# 2026-12-24: user clarified only Double Touch / Marseille Turn stay
# excluded; Cut Behind & Turn, Heel Trick, Flip Flap and Sole Control
# are back in every position table (Cut Behind high for attackers,
# medium CMF/DMF, low defenders/GK; Heel mid-low; Flip Flap/Sole last).
POSITION_SKILLS_PRIORITY = {
    "CF": [
        "First-time Shot", "Long-Range Curler", "Long Range Shooting",
        "Outside Curler", "One-touch Pass", "Cut Behind & Turn",
        "Fighting Spirit", "Dipping Shot", "Acrobatic Finishing",
        "Aerial Superiority", "Through Passing", "Weighted Pass",
        "Heel Trick", "Heading", "Low Lofted Pass",
        "Chip Shot Control", "Track Back", "Flip Flap",
        "Sole Control",
    ],
    "SS": [
        "One-touch Pass", "Through Passing", "First-time Shot",
        "Outside Curler", "Cut Behind & Turn", "Fighting Spirit",
        "Long Range Shooting", "Long-Range Curler", "Dipping Shot",
        "Acrobatic Finishing", "Weighted Pass", "Low Lofted Pass",
        "Heel Trick", "Chip Shot Control", "Rising Shot",
        "Pinpoint Crossing", "Track Back", "Flip Flap",
        "Sole Control",
    ],
    "LWF": [
        "One-touch Pass", "Through Passing", "Pinpoint Crossing",
        "Outside Curler", "Fighting Spirit", "Cut Behind & Turn",
        "Long-Range Curler", "Long Range Shooting", "First-time Shot",
        "Weighted Pass", "Interception", "Man Marking",
        "Heel Trick", "Dipping Shot", "Sliding Tackle",
        "Track Back", "Acrobatic Finishing", "Flip Flap",
        "Sole Control",
    ],
    "RWF": [
        "One-touch Pass", "Through Passing", "Pinpoint Crossing",
        "Outside Curler", "Fighting Spirit", "Cut Behind & Turn",
        "Long-Range Curler", "Long Range Shooting", "First-time Shot",
        "Weighted Pass", "Interception", "Man Marking",
        "Heel Trick", "Dipping Shot", "Sliding Tackle",
        "Track Back", "Acrobatic Finishing", "Flip Flap",
        "Sole Control",
    ],
    "AMF": [
        "One-touch Pass", "Through Passing", "Long-Range Curler",
        "First-time Shot", "Fighting Spirit", "Long Range Shooting",
        "Cut Behind & Turn", "Interception", "Outside Curler",
        "Weighted Pass", "Dipping Shot", "Man Marking",
        "Heel Trick", "Pinpoint Crossing", "Low Lofted Pass",
        "Track Back", "Acrobatic Finishing", "Flip Flap",
        "Sole Control",
    ],
    "CMF": [
        "One-touch Pass", "Through Passing", "Interception",
        "Man Marking", "Fighting Spirit", "Pinpoint Crossing",
        "Sliding Tackle", "Weighted Pass", "Outside Curler",
        "Aerial Superiority", "Cut Behind & Turn", "Blocker",
        "Heading", "Long Range Shooting", "Track Back",
        "Low Lofted Pass", "Heel Trick", "Flip Flap",
        "Sole Control",
    ],
    "DMF": [
        "Interception", "One-touch Pass", "Through Passing",
        "Blocker", "Man Marking", "Fighting Spirit",
        "Aerial Superiority", "Weighted Pass", "Sliding Tackle",
        "Pinpoint Crossing", "Heading", "Track Back",
        "Cut Behind & Turn", "Outside Curler", "Low Lofted Pass",
        "Acrobatic Clearance", "Heel Trick", "Flip Flap",
        "Sole Control",
    ],
    "LMF": [
        "One-touch Pass", "Through Passing", "Pinpoint Crossing",
        "Fighting Spirit", "Outside Curler", "Long-Range Curler",
        "Cut Behind & Turn", "Interception", "Sliding Tackle",
        "Man Marking", "Aerial Superiority", "Long Range Shooting",
        "Heel Trick", "Weighted Pass", "First-time Shot",
        "Low Lofted Pass", "Track Back", "Flip Flap",
        "Sole Control",
    ],
    "RMF": [
        "One-touch Pass", "Through Passing", "Pinpoint Crossing",
        "Fighting Spirit", "Outside Curler", "Long-Range Curler",
        "Cut Behind & Turn", "Interception", "Sliding Tackle",
        "Man Marking", "Aerial Superiority", "Long Range Shooting",
        "Heel Trick", "Weighted Pass", "First-time Shot",
        "Low Lofted Pass", "Track Back", "Flip Flap",
        "Sole Control",
    ],
    "LB": [
        "Blocker", "Interception", "Man Marking",
        "Pinpoint Crossing", "Fighting Spirit", "Sliding Tackle",
        "One-touch Pass", "Aerial Superiority", "Through Passing",
        "Track Back", "Acrobatic Clearance", "Outside Curler",
        "Weighted Pass", "Cut Behind & Turn", "Long Throw",
        "Low Lofted Pass", "Heel Trick", "Flip Flap",
        "Sole Control",
    ],
    "RB": [
        "Blocker", "Interception", "Man Marking",
        "Pinpoint Crossing", "Fighting Spirit", "Sliding Tackle",
        "One-touch Pass", "Aerial Superiority", "Through Passing",
        "Track Back", "Acrobatic Clearance", "Outside Curler",
        "Weighted Pass", "Cut Behind & Turn", "Long Throw",
        "Low Lofted Pass", "Heel Trick", "Flip Flap",
        "Sole Control",
    ],
    "CB": [
        "Interception", "Blocker", "Man Marking",
        "Aerial Superiority", "Sliding Tackle", "One-touch Pass",
        "Fighting Spirit", "Heading", "Through Passing",
        "Acrobatic Clearance", "Weighted Pass", "Outside Curler",
        "Low Lofted Pass", "Cut Behind & Turn", "Captaincy",
        "Track Back", "Heel Trick", "Flip Flap",
        "Sole Control",
    ],
    "GK": [
        "GK Low Punt", "One-touch Pass", "Fighting Spirit",
        "Through Passing", "GK Long Throw", "GK Penalty Saver",
        "Aerial Superiority", "Acrobatic Clearance", "Outside Curler",
        "Low Lofted Pass", "Pinpoint Crossing", "Weighted Pass",
        "Interception", "GK High Punt", "Captaincy",
        "Cut Behind & Turn", "Heel Trick", "Flip Flap",
        "Sole Control",
    ],
}

def normalize_skill_name(skill: str) -> str:
    """Chuẩn hóa tên skill để so sánh, gộp các biến thể viết khác nhau.

    PESDB/sheet viết không nhất quán: 'Long-range Shooting' vs
    'Long Range Shooting', 'Super-sub' vs 'Super Sub', 'One Touch Pass' vs
    'One-touch Pass', 'Cut Behind Turn' vs 'Cut Behind & Turn' — bỏ dấu
    gạch nối/& và gộp khoảng trắng để chúng khớp nhau.
    """
    normalized = re.sub(r'[-&]', ' ', str(skill).strip().lower())
    return re.sub(r'\s+', ' ', normalized).strip()

def normalize_player_type(value: str) -> str:
    """Chuẩn hóa Player Type về POTW / EPIC / NON-EPIC (case-insensitive)."""
    text = str(value).strip().upper()
    if not text:
        return 'NON-EPIC'
    
    canonical_map = {
        'POTW': 'POTW',
        'TRENDING': 'POTW',
        'EPIC': 'EPIC',
        'LEGENDARY': 'EPIC',
        'LEGEND': 'EPIC',
        'BIG TIME': 'EPIC',
        'NON-EPIC': 'NON-EPIC',
        'NON EPIC': 'NON-EPIC',
        'NON_EPIC': 'NON-EPIC',
    }
    if text in canonical_map:
        return canonical_map[text]
    
    # Ưu tiên nhận diện POTW trước
    if 'TRENDING' in text or 'POTW' in text:
        return 'POTW'
    
    # Sau đó ưu tiên nhận diện các biến thể Non-Epic
    if 'HIGHLIGHT' in text or 'FEATURED' in text or 'STANDARD' in text:
        return 'NON-EPIC'
    if 'NON' in text and 'EPIC' in text:
        return 'NON-EPIC'
    
    if 'LEGENDARY' in text or 'LEGEND' in text or 'BIG TIME' in text:
        return 'EPIC'
    
    if 'EPIC' in text:
        return 'EPIC'
    
    return 'NON-EPIC'

def is_bench_player(value) -> bool:
    """Trả về True nếu player đang ở chế độ cầu thủ dự bị."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {'1', 'true', 'yes', 'y', 'bench', 'substitute', 'reserve'}



def get_player_positions(row) -> list:
    """Vị trí gốc + các vị trí phụ hợp lệ, không trùng lặp."""
    primary = str(row.get('Position', '')).strip().upper()
    positions = [primary] if primary in POSITION_SKILLS_PRIORITY else []
    for raw_position in re.split(r'[,;/]', str(row.get('Secondary Positions', '') or '')):
        position = raw_position.strip().upper()
        if position in POSITION_SKILLS_PRIORITY and position not in positions:
            positions.append(position)
    return positions


def _skill_rank_points(rank: int) -> float:
    """Fixed points by rank, independent of table length."""
    if rank < 15:
        return float(15 - rank)
    return {15: 0.8, 16: 0.6, 17: 0.4, 18: 0.2}.get(rank, 0.1)


def _excluded_recommended_skills(base_normalized) -> set:
    """Skill gốc + skill bị skill gốc làm thừa, không bao giờ gợi ý thêm.

    Low Screamer ghi đè Dipping Shot ở cùng khoảng lực Stunning Shot
    dưới 50%, nên cầu thủ đã có Low Screamer thì Dipping Shot là phí
    slot — loại khỏi gợi ý ở mọi vị trí.
    """
    excluded = set(base_normalized)
    if normalize_skill_name('Low Screamer') in excluded:
        excluded.add(normalize_skill_name('Dipping Shot'))
    return excluded


def get_combined_recommended_skills(positions, base_skills, count=5, is_bench=False) -> list:
    """Xếp hạng skill xét TẤT CẢ vị trí (gốc + phụ) của cầu thủ.

    Mỗi vị trí cho điểm cố định theo hạng (hạng 1 = 15 ... hạng 15 = 1,
    hạng 16-19 = 0.8/0.6/0.4/0.2; không có trong bảng = 0) — điểm không
    phụ thuộc độ dài bảng nên mở rộng bảng không thổi phồng điểm top.
    Vị trí gốc nhân đôi điểm, vị trí phụ tính một lần, cộng lại để tìm
    skill điểm cao nhất.
    Trả về [{'skill', 'score', 'positions'}] đã xếp hạng, loại skill gốc.
    Bench vẫn luôn có Super Sub ở cuối.
    """
    positions = [p for p in positions if p in POSITION_SKILLS_PRIORITY]
    # Mirrored positions share one identical priority list (LMF/RMF,
    # LWF/RWF, LB/RB): count that list only once, keeping the first
    # occurrence (the primary position when it is one of the pair).
    deduped_positions = []
    seen_priority_lists = set()
    for position in positions:
        priority_key = tuple(POSITION_SKILLS_PRIORITY[position])
        if priority_key in seen_priority_lists:
            continue
        seen_priority_lists.add(priority_key)
        deduped_positions.append(position)
    positions = deduped_positions
    if not positions or count <= 0:
        return []
    base_normalized = {
        normalize_skill_name(x)
        for x in str(base_skills or '').split(',') if x.strip()
    }
    excluded = _excluded_recommended_skills(base_normalized)
    primary = positions[0]
    scored = {}
    for position in positions:
        priority = POSITION_SKILLS_PRIORITY[position]
        for rank, skill in enumerate(priority):
            if normalize_skill_name(skill) in excluded:
                continue
            entry = scored.setdefault(
                skill, {'skill': skill, 'score': 0, 'positions': [], 'primary_rank': 99})
            entry['score'] += _skill_rank_points(rank) * (2 if position == primary else 1)
            entry['positions'].append(position)
            if position == primary:
                entry['primary_rank'] = rank + 1
    ranked = sorted(
        scored.values(),
        key=lambda e: (-e['score'], -len(e['positions']), e['primary_rank'], e['skill']),
    )
    if is_bench and normalize_skill_name('Super Sub') not in base_normalized:
        ranked = [e for e in ranked if normalize_skill_name(e['skill']) != 'super sub']
        super_sub = {
            'skill': 'Super Sub', 'score': None,
            'positions': [p for p in positions if 'Super Sub' in POSITION_SKILLS_PRIORITY[p]],
            'primary_rank': 99,
        }
        return (ranked[:max(0, count - 1)] + [super_sub])[:count]
    return ranked[:count]



def get_position_recommended_skills(position, base_skills, count=5, is_bench=False) -> list:
    """Top skill cần thêm cho MỘT vị trí, tính riêng không gộp vị trí khác.

    Lấy theo đúng thứ tự bảng ưu tiên của vị trí đó, loại skill gốc.
    Bench vẫn luôn có Super Sub ở slot cuối (nếu chưa có sẵn).
    Trả về [{'skill', 'rank'}], rank là hạng trong bảng của vị trí.
    """
    position = str(position or '').strip().upper()
    if position not in POSITION_SKILLS_PRIORITY or count <= 0:
        return []
    base_normalized = {
        normalize_skill_name(x)
        for x in str(base_skills or '').split(',') if x.strip()
    }
    excluded = _excluded_recommended_skills(base_normalized)
    ranked = [
        {'skill': skill, 'rank': rank + 1}
        for rank, skill in enumerate(POSITION_SKILLS_PRIORITY[position])
        if normalize_skill_name(skill) not in excluded
        and normalize_skill_name(skill) != 'super sub'
    ]
    if is_bench and 'super sub' not in base_normalized:
        return (ranked[:max(0, count - 1)]
                + [{'skill': 'Super Sub', 'rank': None}])[:count]
    return ranked[:count]


def evaluate_candidate_pick(_info, _url, df, rating_override=None):
    """Chấm một thẻ ứng viên: nên lấy hay bỏ qua, theo đúng tiêu chí
    của chế độ 'Nên lấy thẻ nào' (chen vào Top 23 squad mục tiêu;
    chỉ loại khi trùng đúng Club+Nation+League với bản bằng/tốt hơn,
    bản khác đội xét bình thường; POTW xét mặc định +3, còn lại +4).
    Dùng chung cho so sánh nhiều thẻ và preview realtime ở Add/Upgrade."""
    _df_eff = calculate_top23_count(apply_club_league_booster(apply_national_booster(df.copy())))
    _scraped_rating = int(_info.get('Rating', 0) or 0)
    _auto_max_rating = int(_info.get('Auto Max Rating', 0) or 0)
    _precise = _info.get('Auto Max Precise')
    if _precise:
        # Rating xét/lưu là số nguyên floor(precise) — cổng trùng thẻ
        # so với rating nguyên trong kho, không so precise thập phân
        # (vd precise 98.83 lưu 98, kho đã có bản 98 là trùng).
        _auto_max_rating = int(math.floor(float(_precise)))
    _rating = _auto_max_rating if _auto_max_rating else _scraped_rating + 4
    _pos = str(_info.get('Position', '')).upper()
    _club, _nation, _league = _info.get('Club', ''), _info.get('Nation', ''), _info.get('League', '')
    if rating_override is None and (not str(_league).strip()
                                   or str(_league).strip().lower().startswith('other')):
        # PESDB hay trả league chung chung kiểu "Other (Europe)" cho
        # thẻ POTW (vd Fábio Silva Dortmund) trong khi kho ghi
        # Bundesliga — chuẩn hoá theo map club->league suy ra từ sheet
        # để cổng trùng đúng Club/Nation/League hoạt động. Chỉ áp
        # dụng cho dữ liệu cào về; user tự chỉnh league (rating_override)
        # thì tôn trọng giá trị đã chỉnh.
        _sheet_map, _ = derive_club_league_map(df)
        for _mc, _ml in _sheet_map.items():
            if _norm_club_key(_mc) == _norm_club_key(_club):
                _league = _ml
                break
    _type = normalize_player_type(_info.get('Player_Type', 'NON-EPIC'))
    _base4 = _rating
    if _auto_max_rating:
        _default_plus = _auto_max_rating - _scraped_rating
    else:
        _default_plus = 3 if _type == 'POTW' else 4
        _rating = _base4 - 1 if _type == 'POTW' else _base4
    if rating_override is not None:
        # Người dùng tự chỉnh rating trong preview: xét đúng con số đó
        _base4 = int(rating_override)
        _default_plus = 4
        _rating = _base4
    # Squad-Link (Total Package / POTD National): stored/build rating
    # is grade +1, but Top23 pool comparison uses +3 peak (2026-12-20).
    _peak_rating = int(_info.get('Auto Max Peak Rating', 0) or 0)
    _pool_rating = _peak_rating if (_peak_rating and rating_override is None) else _rating
    # Duplicate comparison is lexicographic (base, peak) — user rule
    # 2026-12-24: POTW base = booster +0, peak = booster +3; POTD
    # squad-link base = +1, peak = +3; normal/EPIC peak = base.
    # Owned Gavi 100 vs POTW Gavi +0 100 / +3 101 -> not blocked.
    # POTW vs POTW compares +0 first, then +3; POTD +1 vs POTW +0.
    if _peak_rating and rating_override is None:
        _dup_peak = _peak_rating
    elif _type == 'POTW' and not _info.get('Squad Link'):
        _dup_peak = int(_info.get('POTW Peak Rating', 0) or 0) if rating_override is None else 0
        if not _dup_peak:
            _dup_peak = _rating + 1  # estimate when Auto Max unavailable
    else:
        _dup_peak = _rating
    def _owned_peak(_row):
        _base = int(float(_row.get('Rating', 0) or 0))
        _bt = _normalize_booster_type(_row.get('Booster Type', 'None'))
        if _bt == 'National' or _is_total_package(_row):
            try:
                _tier = int(float(_row.get('Booster Rating 11-23', 0) or 0))
            except (TypeError, ValueError):
                _tier = 0
            return _tier if _tier > 0 else _base
        if normalize_player_type(_row.get('Player Type', '')) == 'POTW':
            return _base + 1  # +3 form-booster peak estimate (not stored)
        return _base
    def _exact_best(_exact):
        # Best owned exact version by (base, peak) lexicographic.
        _best = None
        for _, _row in _exact.iterrows():
            _t = (int(float(_row.get('Rating', 0) or 0)), _owned_peak(_row))
            if _best is None or _t > _best[0]:
                _best = (_t, _row)
        return _best
    _score = float(_rating)
    _reasons = []
    if _pool_rating != _rating:
        _kind = 'POTD Squad Link' if _info.get('Squad Link') else 'Total Package'
        _reasons.append(f"{_kind}: build tính +1 (rating {_rating}), so Top 23 tính peak +3 ({_pool_rating})")
    # 1) Nhu cầu vị trí trong kho
    _pos_df = df[df['Position'].astype(str).str.upper() == _pos]
    _depth = len(_pos_df)
    _best_pos = int(pd.to_numeric(_pos_df['Rating'], errors='coerce').max()) if _depth else 0
    if _depth == 0:
        _score += 6; _reasons.append(f"Vị trí {_pos} đang trống hẳn trong kho (+6)")
    elif _depth <= 2:
        _score += 4; _reasons.append(f"Vị trí {_pos} đang mỏng, chỉ có {_depth} thẻ (+4)")
    elif _depth > 8:
        _score -= 2; _reasons.append(f"Vị trí {_pos} đã thừa ({_depth} thẻ) (−2)")
    if _best_pos and _rating > _best_pos:
        _bonus = min(_rating - _best_pos, 5)
        _score += _bonus; _reasons.append(f"Mạnh hơn thẻ {_pos} tốt nhất hiện tại ({_best_pos}) (+{_bonus})")
    elif _best_pos and _rating < _best_pos - 3:
        _score -= 2; _reasons.append(f"Yếu hơn hẳn thẻ {_pos} tốt nhất hiện tại ({_best_pos}) (−2)")
    # 2) Ăn ý club / nation / league với kho (booster + build squad theo đội)
    for _label, _col, _val, _targets, _tbonus in [
        ('Club', 'Club', _club, target_clubs, 3),
        ('Nation', 'Nation', _nation, target_nations, 2),
        ('League', 'League', _league, target_leagues, 1),
    ]:
        _cnt = int((df[_col].astype(str) == str(_val)).sum()) if _val else 0
        if _cnt >= 11:
            _score += 4; _reasons.append(f"{_label} {_val}: đã có {_cnt} thẻ, đủ build squad/booster (+4)")
        elif _cnt >= 8:
            _score += 3; _reasons.append(f"{_label} {_val}: đã có {_cnt} thẻ, gần đủ đội (+3)")
        elif _cnt >= 4:
            _score += 2; _reasons.append(f"{_label} {_val}: đã có {_cnt} thẻ (+2)")
        elif _cnt >= 1:
            _score += 1; _reasons.append(f"{_label} {_val}: đã có {_cnt} thẻ (+1)")
        if _val in _targets:
            _score += _tbonus; _reasons.append(f"{_label} thuộc danh sách build mục tiêu (+{_tbonus})")
    if _club == 'FC Barcelona':
        _score += 2; _reasons.append("Barcelona — CLB được bảo vệ trong kho (+2)")
    # 3) Loại thẻ, form, đa năng
    if _type == 'EPIC':
        _score += 2; _reasons.append("Thẻ EPIC (+2)")
    elif _type == 'POTW':
        _score += 1; _reasons.append("Thẻ POTW (+1)")
    _form = str(_info.get('Form', ''))
    if 'Unwavering' in _form:
        _score += 2; _reasons.append("Form Unwavering, ổn định nhất (+2)")
    elif 'Inconsistent' in _form:
        _score -= 2; _reasons.append("Form Inconsistent, hay tụt mũi tên (−2)")
    _sec = [x.strip() for x in str(_info.get('Secondary Positions', '')).split(',') if x.strip()]
    if _sec:
        _bonus = min(len(_sec), 2)
        _score += _bonus; _reasons.append(f"Đa năng, đá thêm {', '.join(_sec)} (+{_bonus})")
    # 4) Trùng với kho
    _same = df[df['Player'].astype(str).str.lower() == str(_info['Player']).strip().lower()]
    if not _same.empty:
        # Chỉ trùng ĐÚNG Club+Nation+League mới là cùng một phiên bản;
        # bản khác đội (vd Yamal Arsenal vs Yamal Barcelona) là thẻ
        # phục vụ squad khác, xét bình thường theo Top 23 mục tiêu.
        _exact = _same[(_same['Club'].astype(str) == str(_club))
                       & (_same['Nation'].astype(str) == str(_nation))
                       & (_same['League'].astype(str) == str(_league))]
        if not _exact.empty:
            (_old_best, _old_peak), _old_row = _exact_best(_exact)
            if (_rating, _dup_peak) > (_old_best, _old_peak):
                _gain = (_rating - _old_best) if _rating != _old_best else (_dup_peak - _old_peak)
                _score += min(max(_gain, 1), 5)
                if _rating == _old_best:
                    _reasons.append(f"Đã có bản {_old_best} cùng Club/Nation/League, thẻ này {_rating} ở booster nền nhưng peak {_dup_peak} > {_old_peak} — vẫn nên lấy")
                else:
                    _reasons.append(f"Đã có bản cũ {_old_best} cùng Club/Nation/League — đây là bản nâng cấp +{_rating - _old_best}")
            else:
                _score -= 15
                _reasons.append(f"Đã có bản {_old_best} (peak {_old_peak}) cùng Club/Nation/League bằng/tốt hơn thẻ này {_rating} (peak {_dup_peak}) — lấy thêm là trùng (−15)")
        else:
            _score -= 3; _reasons.append("Đã có phiên bản khác Club/Nation/League trong kho (−3)")
    # 5) TIÊU CHÍ CHÍNH: có chen được vào Top 23 squad mục tiêu trong kho không?
    # (Mbappe 102 mà kho đã có bản 107 / Top 23 toàn thẻ mạnh hơn -> không phục vụ build squad)
    # Đồng rating: ai thuộc thêm target club/nation/league thì xếp trên
    _cand_epic = 0 if str(_type).upper() == 'EPIC' else 1
    _cand_tc = ((1 if _club in target_clubs else 0)
                + (1 if _nation in target_nations else 0)
                + (1 if _league in target_leagues else 0)
                + (1 if _club == 'FC Barcelona' else 0))
    _squad_points = 0
    _fail4 = []
    _enters = []
    _completes = []
    _best_rank = 999
    _max_gain = 0
    for _label, _col, _val, _targets, _base in [
        ('Club', 'Club', _club, target_clubs, 30),
        ('Nation', 'Nation', _nation, target_nations, 25),
        ('League', 'League', _league, target_leagues, 20),
    ]:
        if not _val or _val not in _targets:
            if _val:
                _reasons.append(f"{_label} {_val} không thuộc squad mục tiêu")
            continue
        _pool = _df_eff[_df_eff[_col].astype(str) == str(_val)].copy()
        _eff_col = {'Club': 'Effective_Club_Rating', 'Nation': 'Effective_Nation_Rating', 'League': 'Effective_League_Rating'}[_col]
        _pool['_r'] = pd.to_numeric(_pool[_eff_col] if _eff_col in _pool.columns else _pool['Rating'], errors='coerce')
        _pool = _pool.dropna(subset=['_r'])
        if _col in ('Nation', 'League'):
            _pool = _pool.sort_values('_r', ascending=False).drop_duplicates(subset=['Player'], keep='first')
        _pool_others = _pool[_pool['Player'].astype(str).str.lower() != str(_info['Player']).strip().lower()]
        _ratings = sorted(_pool_others['_r'].astype(int).tolist(), reverse=True)
        _pool_others['_tc'] = (
            _pool_others['Club'].astype(str).isin(target_clubs).astype(int)
            + _pool_others['Nation'].astype(str).isin(target_nations).astype(int)
            + _pool_others['League'].astype(str).isin(target_leagues).astype(int)
            + (_pool_others['Club'].astype(str) == 'FC Barcelona').astype(int))
        _rank = int(((_pool_others['_r'] > _pool_rating)
                     | ((_pool_others['_r'] == _pool_rating) & ((_pool_others['Epic_Priority'] < _cand_epic)
                        | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] > _cand_tc))
                        | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] == _cand_tc) & (_pool_others['_tc'] > _cand_tc))))).sum()) + 1
        _threshold = _ratings[22] if len(_ratings) >= 23 else (min(_ratings) if _ratings else 0)
        if _rank <= 23:
            _gain = max(0, _pool_rating - _threshold) if len(_ratings) >= 23 else _pool_rating - _threshold
            _pts = _base + min(max(_gain, 0), 10) * 2 + (10 if _rank <= 11 else 0)
            # Tổng số cầu thủ của target cũng quan trọng: squad đang thiếu
            # người thì thẻ này càng giá trị, đủ 23/23 là bước nhảy lớn nhất
            _pool_count = int(_pool_others['Player'].astype(str).str.lower().nunique())
            _completion_pts = {22: 30, 21: 12, 20: 9, 19: 6, 18: 3}.get(_pool_count, 0)
            _pts += _completion_pts
            _squad_points += _pts
            _enter_text = f"{_label} {_val} (hạng {_rank}/23)"
            if _pool_count == 22:
                _enter_text += " · 🏁 đủ 23/23"
                _completes.append(f"{_label} {_val}")
            elif _pool_count < 22:
                _enter_text += f" · squad {_pool_count + 1}/23"
            _enters.append(_enter_text)
            _best_rank = min(_best_rank, _rank)
            _max_gain = max(_max_gain, _gain)
            _reasons.append(f"🎯 Chen được vào Top 23 {_label} {_val}: hạng {_rank}, ngưỡng người thứ 23 hiện tại là {_threshold}, nâng squad +{_gain} (+{_pts} điểm)")
            if _pool_count == 22:
                _reasons.append(f"🏁 Lấy thẻ này là đủ build squad 23/23 {_label} {_val} (hiện có 22 cầu thủ) (+30 điểm hoàn thiện)")
            elif _completion_pts:
                _reasons.append(f"Squad {_label} {_val} hiện có {_pool_count} cầu thủ, lấy thẻ này lên {_pool_count + 1}/23 (+{_completion_pts} điểm tiến độ)")
        else:
            _tie_above = int(((_pool_others['_r'] == _pool_rating) & ((_pool_others['Epic_Priority'] < _cand_epic) | (_pool_others['Top23_Count'] > _cand_tc) | (_pool_others['_tc'] > _cand_tc))).sum())
            _fail4.append((_rank, _label, _val, _threshold, _tie_above))
            _reasons.append(f"Không chen được vào Top 23 {_label} {_val}: sẽ đứng hạng {_rank}, ngưỡng Top 23 hiện tại là {_threshold}")
    # Điểm cuối: giá trị squad là chính, rating/bonus phụ chỉ là phần nhỏ
    _score = _squad_points + (_score - _rating) + max(0, _pool_rating - 95)
    # Check trùng: CHỈ chặn khi đã có phiên bản rating bằng/tốt hơn
    # trùng đúng Club+Nation+League (cùng một phiên bản thẻ). Bản
    # khác đội không chặn — nó phục vụ squad mục tiêu khác, cứ xét
    # theo cổng Top 23 ở trên (thẻ yếu không vào Top 23 nào thì
    # vẫn Bỏ qua như thường).
    def _norm_name(_n):
        _n = unicodedata.normalize('NFKD', str(_n))
        _n = ''.join(_c for _c in _n if not unicodedata.combining(_c))
        return re.sub(r'[^a-z0-9 ]', '', _n.lower()).strip()
    _same = df[df['Player'].astype(str).map(_norm_name) == _norm_name(_info['Player'])].copy()
    _same['_r'] = pd.to_numeric(_same['Rating'], errors='coerce')
    _same = _same.dropna(subset=['_r'])
    _exact_same = _same[(_same['Club'].astype(str) == str(_club))
                        & (_same['Nation'].astype(str) == str(_nation))
                        & (_same['League'].astype(str) == str(_league))]
    _best_same = None
    _best_same_peak = None
    if not _exact_same.empty:
        (_best_same, _best_same_peak), _best_row = _exact_best(_exact_same)
    _best_any = int(_same['_r'].max()) if not _same.empty else None
    _dup_better = any('trùng (−15)' in _r for _r in _reasons)
    if _best_same is not None and (_best_same, _best_same_peak) >= (_rating, _dup_peak):
        _reasons.append(
            f"⛔ Đã có phiên bản tốt hơn trong kho: {_best_row['Player']} "
            f"{_best_same} (peak {_best_same_peak}, {_best_row.get('Club', '')}) ≥ thẻ này {_rating} (peak {_dup_peak}) — không lấy"
        )
        _dup_better = True
        _enters = []
        _score = min(_score, 0)
    elif _best_same is not None:
        if _rating == _best_same:
            _reasons.append(f"Đã có bản {_best_same} trong kho, thẻ này bằng ở booster nền nhưng peak {_dup_peak} > {_best_same_peak} — vẫn nên lấy")
        else:
            _reasons.append(f"Đã có bản {_best_same} trong kho, thẻ này {_rating} là nâng cấp +{_rating - _best_same}")
    elif _best_any is not None:
        _reasons.append(f"Kho đã có phiên bản khác Club/Nation/League (tốt nhất {_best_any}) — bản này phục vụ squad khác, xét theo Top 23 mục tiêu")
    if _dup_better or not _enters:
        _verdict = "⏭️ Bỏ qua"
    elif _completes or _best_rank <= 11 or _max_gain >= 3 or len(_enters) >= 2:
        _verdict = "🔥 Nên lấy mạnh"
    else:
        _verdict = "✅ Nên lấy"
    # Kịch bản +3 (rating thấp hơn 1): còn vào Top 23 / còn hơn bản cũ không?
    _rating3 = _base4 - 1
    _enters3 = []
    _reasons3 = []
    _fail3 = []
    for _label, _col, _val, _targets in [
        ('Club', 'Club', _club, target_clubs),
        ('Nation', 'Nation', _nation, target_nations),
        ('League', 'League', _league, target_leagues),
    ]:
        if not _val or _val not in _targets:
            continue
        _pool = _df_eff[_df_eff[_col].astype(str) == str(_val)].copy()
        _eff_col = {'Club': 'Effective_Club_Rating', 'Nation': 'Effective_Nation_Rating', 'League': 'Effective_League_Rating'}[_col]
        _pool['_r'] = pd.to_numeric(_pool[_eff_col] if _eff_col in _pool.columns else _pool['Rating'], errors='coerce')
        _pool = _pool.dropna(subset=['_r'])
        if _col in ('Nation', 'League'):
            _pool = _pool.sort_values('_r', ascending=False).drop_duplicates(subset=['Player'], keep='first')
        _pool_others = _pool[_pool['Player'].astype(str).str.lower() != str(_info['Player']).strip().lower()]
        _ratings3 = sorted(_pool_others['_r'].astype(int).tolist(), reverse=True)
        _pool_others['_tc'] = (
            _pool_others['Club'].astype(str).isin(target_clubs).astype(int)
            + _pool_others['Nation'].astype(str).isin(target_nations).astype(int)
            + _pool_others['League'].astype(str).isin(target_leagues).astype(int)
            + (_pool_others['Club'].astype(str) == 'FC Barcelona').astype(int))
        _rank3 = int(((_pool_others['_r'] > _rating3)
                      | ((_pool_others['_r'] == _rating3) & ((_pool_others['Epic_Priority'] < _cand_epic)
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] > _cand_tc))
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] == _cand_tc) & (_pool_others['_tc'] > _cand_tc))))).sum()) + 1
        if _rank3 <= 23:
            _enters3.append(f"{_label} {_val} (hạng {_rank3}/23)")
            _reasons3.append(f"🎯 Chen được vào Top 23 {_label} {_val}: hạng {_rank3}")
        else:
            _thr3 = _ratings3[22] if len(_ratings3) >= 23 else (min(_ratings3) if _ratings3 else 0)
            _tie_above3 = int(((_pool_others['_r'] == _rating3) & ((_pool_others['Epic_Priority'] < _cand_epic) | (_pool_others['Top23_Count'] > _cand_tc) | (_pool_others['_tc'] > _cand_tc))).sum())
            _fail3.append((_rank3, _label, _val, _thr3, _tie_above3))
            _reasons3.append(f"Không chen được vào Top 23 {_label} {_val}: sẽ đứng hạng {_rank3}, ngưỡng Top 23 hiện tại là {_thr3}")
    _dup3 = _best_same is not None and (_best_same, _best_same_peak) >= (_rating3, _dup_peak - 1)
    if _dup3:
        _reasons3.append(f"⛔ Không lấy — đã có bản {_best_same} trong kho, chỉ số không đổi so với bản trong kho" if _best_same == _rating3 else f"⛔ Trùng với bản {_best_same} đã có trong kho (thẻ này {_rating3}) — loại, không lấy")
    elif _best_same is not None:
        _reasons3.append(f"Đã có bản {_best_same} trong kho, thẻ này {_rating3} (peak {_dup_peak - 1}) hơn bản cũ ở peak" if _rating3 == _best_same else f"Đã có bản {_best_same} trong kho, thẻ này {_rating3} là nâng cấp +{_rating3 - _best_same}")
    if _enters and not _dup_better:
        if _dup3:
            _reasons.append(f"⚠️ Nếu rating chỉ {_rating3}: đã có bản {_best_same} trong kho bằng/tốt hơn — loại, không lấy")
        elif _enters3:
            _reasons.append(f"✅ Nếu rating chỉ {_rating3}: vẫn vào Top 23 {', '.join(_enters3)} — lấy được cả hai trường hợp")
        else:
            _reasons.append(f"⚠️ Nếu rating chỉ {_rating3}: không đủ lọt Top 23 squad mục tiêu nào — chỉ lấy nếu chắc chắn đạt {_rating}")
    # Kịch bản +5 (rating thấp hơn 1): còn vào Top 23 / còn hơn bản cũ không?
    _rating5 = _base4 + 1
    _enters5 = []
    _reasons5 = []
    _fail5 = []
    for _label, _col, _val, _targets in [
        ('Club', 'Club', _club, target_clubs),
        ('Nation', 'Nation', _nation, target_nations),
        ('League', 'League', _league, target_leagues),
    ]:
        if not _val or _val not in _targets:
            continue
        _pool = _df_eff[_df_eff[_col].astype(str) == str(_val)].copy()
        _eff_col = {'Club': 'Effective_Club_Rating', 'Nation': 'Effective_Nation_Rating', 'League': 'Effective_League_Rating'}[_col]
        _pool['_r'] = pd.to_numeric(_pool[_eff_col] if _eff_col in _pool.columns else _pool['Rating'], errors='coerce')
        _pool = _pool.dropna(subset=['_r'])
        if _col in ('Nation', 'League'):
            _pool = _pool.sort_values('_r', ascending=False).drop_duplicates(subset=['Player'], keep='first')
        _pool_others = _pool[_pool['Player'].astype(str).str.lower() != str(_info['Player']).strip().lower()]
        _ratings5 = sorted(_pool_others['_r'].astype(int).tolist(), reverse=True)
        _pool_others['_tc'] = (
            _pool_others['Club'].astype(str).isin(target_clubs).astype(int)
            + _pool_others['Nation'].astype(str).isin(target_nations).astype(int)
            + _pool_others['League'].astype(str).isin(target_leagues).astype(int)
            + (_pool_others['Club'].astype(str) == 'FC Barcelona').astype(int))
        _rank5 = int(((_pool_others['_r'] > _rating5)
                      | ((_pool_others['_r'] == _rating5) & ((_pool_others['Epic_Priority'] < _cand_epic)
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] > _cand_tc))
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] == _cand_tc) & (_pool_others['_tc'] > _cand_tc))))).sum()) + 1
        if _rank5 <= 23:
            _enters5.append(f"{_label} {_val} (hạng {_rank5}/23)")
            _reasons5.append(f"🎯 Chen được vào Top 23 {_label} {_val}: hạng {_rank5}")
        else:
            _thr5 = _ratings5[22] if len(_ratings5) >= 23 else (min(_ratings5) if _ratings5 else 0)
            _tie_above5 = int(((_pool_others['_r'] == _rating5) & ((_pool_others['Epic_Priority'] < _cand_epic) | (_pool_others['Top23_Count'] > _cand_tc) | (_pool_others['_tc'] > _cand_tc))).sum())
            _fail5.append((_rank5, _label, _val, _thr5, _tie_above5))
            _reasons5.append(f"Không chen được vào Top 23 {_label} {_val}: sẽ đứng hạng {_rank5}, ngưỡng Top 23 hiện tại là {_thr5}")
    _dup5 = _best_same is not None and (_best_same, _best_same_peak) >= (_rating5, _dup_peak + 1)
    if _dup5:
        _reasons5.append(f"⛔ Không lấy — đã có bản {_best_same} trong kho, chỉ số không đổi so với bản trong kho" if _best_same == _rating5 else f"⛔ Trùng với bản {_best_same} đã có trong kho (thẻ này {_rating5}) — loại, không lấy")
    elif _best_same is not None:
        _reasons5.append(f"Đã có bản {_best_same} trong kho, thẻ này {_rating5} (peak {_dup_peak + 1}) hơn bản cũ ở peak" if _rating5 == _best_same else f"Đã có bản {_best_same} trong kho, thẻ này {_rating5} là nâng cấp +{_rating5 - _best_same}")
    def _why_text(_fails, _rt):
        if not _fails:
            return 'Không vào được Top 23 squad mục tiêu nào — loại'
        _rk, _lb, _vl, _th, _tie = min(_fails)
        if _tie:
            return (f"Không lấy — {_lb} {_vl} hạng {_rk}/23: có {_tie} thẻ cùng {_rt} thuộc nhiều target "
                    f"club/nation/league hơn xếp trên (thẻ này {_cand_tc} target)")
        return f"Không lấy — {_lb} {_vl} hạng {_rk}/23, ngưỡng Top 23 là {_th}"
    _why4_text = _why_text(_fail4, _rating)
    _why3_text = _why_text(_fail3, _rating3)
    _why5_text = _why_text(_fail5, _rating5)
    return {
        'Player': _info['Player'], 'URL': _url, 'Rating': _rating, 'Precise': _info.get('Auto Max Precise'), 'DefaultPlus': _default_plus, 'Position': _pos,
        'Club': _club, 'Nation': _nation, 'League': _league,
        'Type': _type, 'Form': _form, 'Score': round(_score, 1),
        'Verdict': _verdict, 'Reasons': _reasons, 'Enters': _enters, 'Completes': _completes, 'Enters3': _enters3, 'Dup3': _dup3, 'BestSame': _best_same, 'BestSamePeak': _best_same_peak, 'DupPeak': _dup_peak, 'Reasons3': _reasons3, 'Why4': _why4_text, 'Why3': _why3_text, 'Enters5': _enters5, 'Dup5': _dup5, 'Why5': _why5_text,
    }


def _norm_club_key(value):
    """Khoá so khớp club: bỏ dấu, thường hoá, gộp khoảng trắng."""
    _s = unicodedata.normalize('NFD', str(value or ''))
    _s = ''.join(_c for _c in _s if unicodedata.category(_c) != 'Mn')
    return ' '.join(_s.lower().split())


# Club Đức -> nhãn league tự đặt "Bundesliga": game không có bản
# quyền Bundesliga nên PESDB trả league chung chung "Other (Europe)"
# cho mọi club Đức; club chưa có trong sheet (vd Eintracht Frankfurt)
# sẽ không được chuẩn hoá nếu chỉ dựa vào sheet, khiến thẻ bị loại
# oan khỏi Top 23 Bundesliga. Game dùng tên giả cho hầu hết club Đức
# nên CHỈ giữ các tên đã kiểm chứng xuất hiện thật trong game/PESDB
# (user xác nhận 2026-12-19); tên thật ngoài đời không có tác dụng.
# Map tích hợp này là nền, sheet ghi đè lên trên, mapping user sửa
# tay trong phiên ghi đè cả hai (trừ club đã có trong sheet). Các
# league mục tiêu còn lại (Spanish/English/Italian League, Ligue 1,
# J1, Süper Lig, Brasileirão) PESDB trả đúng tên nên không cần map.
BUILTIN_CLUB_LEAGUE = {club: 'Bundesliga' for club in [
    'München RW', 'Borussia Dortmund', 'Bayer 04 Leverkusen',
    'Eintracht Frankfurt', 'Mainz 05',
]}


def derive_club_league_map(df, learned=None):
    """Suy ra map club -> league từ sheet: league xuất hiện nhiều nhất
    cho mỗi club (hoà thì lấy bản ghi gần cuối sheet hơn). Trả về
    (map, conflicts) — conflicts: club có >1 league trong dữ liệu.
    learned (user sửa tay trong phiên) chỉ bổ sung club CHƯA có trong
    sheet; club đã biết thì league của sheet luôn thắng — sửa tay lệch
    league (vd Barcelona + English League) chỉ áp dụng cho thẻ đang
    chỉnh, không được học thành mapping."""
    _counts = {}
    if df is not None and 'Club' in df.columns and 'League' in df.columns:
        for _i, (_club, _league) in enumerate(
                zip(df['Club'].astype(str), df['League'].astype(str))):
            _club, _league = _club.strip(), _league.strip()
            if not _club or not _league or _club.lower() == 'nan' or _league.lower() == 'nan':
                continue
            _slot = _counts.setdefault(_norm_club_key(_club),
                                       {'club': _club, 'leagues': {}})
            _slot['club'] = _club
            _lg = _slot['leagues'].setdefault(_league, [0, -1])
            _lg[0] += 1
            _lg[1] = _i
    _map, _conflicts = {}, {}
    for _slot in _counts.values():
        _best = max(_slot['leagues'].items(), key=lambda kv: (kv[1][0], kv[1][1]))[0]
        _map[_slot['club']] = _best
        if len(_slot['leagues']) > 1:
            _conflicts[_slot['club']] = {k: v[0] for k, v in _slot['leagues'].items()}
    _sheet_keys = {_norm_club_key(k) for k in _map}
    # Nền tích hợp (club Đức -> Bundesliga) cho club chưa có trong
    # sheet; league của sheet luôn thắng nếu club đã có trong sheet.
    _map = {**BUILTIN_CLUB_LEAGUE, **_map}
    for _club, _league in (learned or {}).items():
        _club, _league = str(_club).strip(), str(_league).strip()
        if _club and _league and _norm_club_key(_club) not in _sheet_keys:
            _map[_club] = _league
    return _map, _conflicts


def _owned_dup_peak(row):
    """Owned card peak for duplicate comparison: POTD/Total Package
    tier +3, normal POTW +3 form booster (estimate base+1, not
    stored), otherwise base rating."""
    try:
        _base = int(float(row.get('Rating', 0) or 0))
    except (TypeError, ValueError):
        _base = 0
    if _normalize_booster_type(row.get('Booster Type', 'None')) == 'National' or _is_total_package(row):
        try:
            _tier = int(float(row.get('Booster Rating 11-23', 0) or 0))
        except (TypeError, ValueError):
            _tier = 0
        return _tier if _tier > 0 else _base
    if normalize_player_type(row.get('Player Type', '')) == 'POTW':
        return _base + 1
    return _base


def build_verdict_payload(df, mode, orig):
    """Dữ liệu kho tối thiểu để component tự tính verdict + trùng thẻ
    trong JS (cập nhật tức thì khi chỉnh, không rerun/lag). Hàng:
    [name, rating, position, club, nation, league, type,
     eff_club, eff_nation, eff_league, epic_priority, top23_count]
    — đúng các trường evaluate_candidate_pick dùng."""
    _eff = calculate_top23_count(apply_club_league_booster(apply_national_booster(df.copy())))
    if 'Epic_Priority' not in _eff.columns:
        _eff['Epic_Priority'] = _eff['Player Type'].apply(
            lambda x: 0 if str(x).upper() == 'EPIC' else 1)
    def _num(_v):
        try:
            _f = float(_v)
        except (TypeError, ValueError):
            return 0
        return int(_f) if _f == int(_f) else _f
    _rows = [[
        str(_r.get('Player', '')), _num(_r.get('Rating', 0)),
        str(_r.get('Position', '')), str(_r.get('Club', '')),
        str(_r.get('Nation', '')), str(_r.get('League', '')),
        str(_r.get('Player Type', '')),
        _num(_r.get('Effective_Club_Rating', _r.get('Rating', 0))),
        _num(_r.get('Effective_Nation_Rating', _r.get('Rating', 0))),
        _num(_r.get('Effective_League_Rating', _r.get('Rating', 0))),
        _num(_r.get('Epic_Priority', 1)), _num(_r.get('Top23_Count', 0)),
        _num(_owned_dup_peak(_r)),
    ] for _, _r in _eff.iterrows()]
    _sheet_map, _ = derive_club_league_map(df)
    return {
        'rows': _rows, 'mode': mode, 'orig': orig,
        'targets': {'club': list(target_clubs), 'nation': list(target_nations),
                    'league': list(target_leagues)},
        'sheetClubLeague': _sheet_map,
    }

def get_player_rank(df, row, group_by, max_size=23):
    """Trả về rank của 1 cầu thủ trong group (Club/Nation/League) theo Top 23."""
    value = row.get(group_by, "")
    if not value:
        return None
    
    group_df = df[df[group_by].astype(str) == str(value)].copy()
    if group_df.empty:
        return None
    
    # Với Nation/League: loại trùng tên, giữ thẻ tốt nhất
    _RANK_COL = {'Nation': 'Effective_Nation_Rating', 'Club': 'Effective_Club_Rating', 'League': 'Effective_League_Rating'}
    _candidate = _RANK_COL.get(group_by, 'Rating')
    rank_col = _candidate if _candidate in group_df.columns else 'Rating'
    if group_by in ['Nation', 'League']:
        group_df = group_df.sort_values(['Player', rank_col, 'Epic_Priority'], ascending=[True, False, True])
        group_df = group_df.drop_duplicates(subset=['Player'], keep='first')

    # Xác định các tiêu chí sắp xếp
    sort_keys = [rank_col, 'Epic_Priority']
    sort_asc = [False, True]

    # Ưu tiên cầu thủ đa dụng khi bị tie trong mọi nhóm (Club/Nation/League)
    if 'Top23_Count' in group_df.columns:
        sort_keys.append('Top23_Count')
        sort_asc.append(False)  # False = Giảm dần

    # Sort theo các tiêu chí đã định
    group_df = group_df.sort_values(sort_keys, ascending=sort_asc).head(max_size)
    
    # Tìm vị trí của cầu thủ theo index gốc
    try:
        rank = group_df.index.get_loc(row.name) + 1
        return f"{rank}/{len(group_df)} {value}"
    except KeyError:
        return None

def _parse_bool(val) -> bool:
    """Parse boolean from Google Sheets cell (handles TRUE/True/1/YES/''/False etc.)."""
    return str(val).strip().upper() in ("TRUE", "YES", "1", "Y")


def _normalize_booster_type(val: str) -> str:
    """Normalize booster type values from sheet or form inputs."""
    if val is None:
        return 'None'
    text = str(val).strip().title()
    if text in ['National', 'Club', 'League']:
        return text
    if 'club' in text.lower():
        return 'Club'
    if 'league' in text.lower():
        return 'League'
    if 'nation' in text.lower() or 'potw' in text.lower():
        return 'National'
    return 'None'


def _is_total_package(row) -> bool:
    """Total Package (Squad Link) card? Identified from saved Build JSON.
    User rule 2026-12-20: build/final stats count booster grade +1 only,
    but KEEP/SELL comparison rating keeps the +3 peak (e.g. Murilo 100
    normally, 103 in a Brazilian-league squad = Brazil nation top)."""
    build = str(row.get('Build', '') or '')
    return '"specialBooster": "Total Package"' in build or '"specialBooster2": "Total Package"' in build


def _is_peak_booster_card(row) -> bool:
    """Squad-Link card compared at peak tier in EVERY Top-23 pool:
    Total Package (league) and POTD International Cup National cards
    (same-nationality count), any card type. Build/stats stay at
    grade +1; ranking uses Booster Rating 11-23 (peak +3)."""
    if _is_total_package(row):
        return True
    return _normalize_booster_type(row.get('Booster Type', 'None')) == 'National'


def _peak_booster_rating(row):
    try:
        val = int(float(row.get('Booster Rating 11-23', 0) or 0))
    except (TypeError, ValueError):
        val = 0
    return val if val > 0 else int(row.get('Rating', 0) or 0)


def apply_national_booster(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute Effective_Nation_Rating for each player.
    For National Booster cards, the effective rating for Nation ranking is a
    depth-tiered boosted value. For all other cards it equals the base Rating.
    Depth = number of DISTINCT player names of that nationality in the full squad.
    """
    if 'National Booster' not in df.columns:
        df['National Booster'] = False
    for col in ['Booster Rating 1-7', 'Booster Rating 8-10', 'Booster Rating 11-23']:
        if col not in df.columns:
            df[col] = 0

    df['National Booster'] = df['National Booster'].apply(_parse_bool)

    for col in ['Booster Rating 1-7', 'Booster Rating 8-10', 'Booster Rating 11-23']:
        df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)

    df['Effective_Nation_Rating'] = df['Rating'].copy()

    nation_depth = df.groupby('Nation')['Player'].nunique()

    def _boosted_rating(row):
        if _is_peak_booster_card(row):
            return _peak_booster_rating(row)
        if row.get('Booster Type', 'None') != 'National':
            return row['Rating']
        depth = int(nation_depth.get(row['Nation'], 0))
        if depth <= 7:
            val = row['Booster Rating 1-7']
        elif depth <= 10:
            val = row['Booster Rating 8-10']
        else:
            val = row['Booster Rating 11-23']
        return int(val) if val > 0 else row['Rating']

    df['Effective_Nation_Rating'] = df.apply(_boosted_rating, axis=1)
    return df


def apply_club_league_booster(df: pd.DataFrame) -> pd.DataFrame:
    for col in ['Booster Rating 1-7', 'Booster Rating 8-10', 'Booster Rating 11-23']:
        if col not in df.columns:
            df[col] = 0

    df['Effective_Club_Rating']   = df['Rating'].copy()
    df['Effective_League_Rating'] = df['Rating'].copy()

    club_depth   = df.groupby(['Club',   'Nation'])['Player'].nunique()
    league_depth = df.groupby(['League', 'Nation'])['Player'].nunique()

    def _boosted(row, depth, booster_type):
        if _is_peak_booster_card(row):
            return _peak_booster_rating(row)
        if row.get('Booster Type', 'None') != booster_type:
            return row['Rating']
        if depth <= 7:
            val = row['Booster Rating 1-7']
        elif depth <= 10:
            val = row['Booster Rating 8-10']
        else:
            val = row['Booster Rating 11-23']
        return int(val) if val > 0 else row['Rating']

    df['Effective_Club_Rating'] = df.apply(
        lambda r: _boosted(r, int(club_depth.get((r['Club'], r['Nation']), 0)), 'Club'), axis=1
    )
    df['Effective_League_Rating'] = df.apply(
        lambda r: _boosted(r, int(league_depth.get((r['League'], r['Nation']), 0)), 'League'), axis=1
    )
    return df


def apply_squad_national_boosters(squad, nation_build=False, filter_col=None):
    """
    Show effective rating on pitch cards based on the ACTUAL squad depth
    within the built 23-man squad (starters + bench) - not the whole player pool.
    This supports National, Club, and League booster types.
    """
    nation_count_in_squad = {}
    club_count_in_squad = {}
    league_count_in_squad = {}

    for p in squad:
        if p.get('Player') and p['Player'] != '---':
            data = p.get('Data', {})
            nation = str(data.get('Nation', '')).strip()
            club = str(data.get('Club', '')).strip()
            league = str(data.get('League', '')).strip()
            if nation:
                nation_count_in_squad[nation] = nation_count_in_squad.get(nation, 0) + 1
            if club and nation:
                club_count_in_squad[(club, nation)] = club_count_in_squad.get((club, nation), 0) + 1
            if league and nation:
                league_count_in_squad[(league, nation)] = league_count_in_squad.get((league, nation), 0) + 1

    def _tier_value(data_dict, depth):
        if depth <= 7:
            val = data_dict.get('Booster Rating 1-7', 0)
        elif depth <= 10:
            val = data_dict.get('Booster Rating 8-10', 0)
        else:
            val = data_dict.get('Booster Rating 11-23', 0)
        try:
            val = int(val)
        except (TypeError, ValueError):
            val = 0
        base = data_dict.get('Rating', 0)
        return val if val > 0 else int(base)

    for p in squad:
        if p.get('Player') and p['Player'] != '---':
            data = p.get('Data', {})
            if _is_peak_booster_card(data):
                # Always compared at +3 peak in category/target context,
                # even if current squad has few from that league.
                p['Rating'] = _peak_booster_rating(data)
                continue
            booster_type = _normalize_booster_type(data.get('Booster Type', 'None'))
            if booster_type == 'None':
                continue

            nation = str(data.get('Nation', '')).strip()
            if booster_type == 'National':
                depth = nation_count_in_squad.get(nation, 0)
            elif booster_type == 'Club':
                depth = club_count_in_squad.get((str(data.get('Club', '')).strip(), nation), 0)
            elif booster_type == 'League':
                depth = league_count_in_squad.get((str(data.get('League', '')).strip(), nation), 0)
            else:
                depth = 0

            p['Rating'] = _tier_value(data, depth)
    return squad


def build_squad_based_effective_ratings(df: pd.DataFrame, squad: list) -> pd.DataFrame:
    """
    Recompute effective ratings for the full player pool based on the actual depth
    inside a built squad (starters + bench), mirroring Squad Builder's logic.
    """
    out_df = df.copy()

    if 'National Booster' not in out_df.columns:
        out_df['National Booster'] = False
    for col in ['Booster Rating 1-7', 'Booster Rating 8-10', 'Booster Rating 11-23']:
        if col not in out_df.columns:
            out_df[col] = 0

    out_df['National Booster'] = out_df['National Booster'].apply(_parse_bool)
    for col in ['Booster Rating 1-7', 'Booster Rating 8-10', 'Booster Rating 11-23']:
        out_df[col] = pd.to_numeric(out_df[col], errors='coerce').fillna(0).astype(int)

    def _depth_map_for(group_col: str) -> dict:
        depth = {}
        for p in squad or []:
            if not p.get('Player') or p['Player'] == '---':
                continue
            data = p.get('Data', {})
            nation = str(data.get('Nation', '')).strip()
            value = str(data.get(group_col, '')).strip()
            if not value:
                continue

            if group_col == 'Nation':
                key = nation
            elif group_col == 'Club':
                key = (value, nation)
            elif group_col == 'League':
                key = (value, nation)
            else:
                key = value

            if key:
                depth[key] = depth.get(key, 0) + 1
        return depth

    def _tier_value(data_dict, depth):
        if depth <= 7:
            val = data_dict.get('Booster Rating 1-7', 0)
        elif depth <= 10:
            val = data_dict.get('Booster Rating 8-10', 0)
        else:
            val = data_dict.get('Booster Rating 11-23', 0)
        try:
            val = int(val)
        except (TypeError, ValueError):
            val = 0
        base = data_dict.get('Rating', 0)
        return val if val > 0 else base

    def _effective_for(row, group_col, depth_map, booster_type):
        if _is_peak_booster_card(row):
            return _peak_booster_rating(row)
        if str(row.get('Booster Type', 'None')).strip().title() != booster_type:
            return row.get('Rating', 0)
        value = str(row.get(group_col, '')).strip()
        depth = int(depth_map.get(value, 0))
        return _tier_value(row.to_dict(), depth)

    nation_depth = _depth_map_for('Nation')
    club_depth = _depth_map_for('Club')
    league_depth = _depth_map_for('League')

    out_df['Effective_Nation_Rating'] = out_df.apply(
        lambda r: _effective_for(r, 'Nation', nation_depth, 'National'), axis=1
    )
    out_df['Effective_Club_Rating'] = out_df.apply(
        lambda r: _effective_for(r, 'Club', club_depth, 'Club'), axis=1
    )
    out_df['Effective_League_Rating'] = out_df.apply(
        lambda r: _effective_for(r, 'League', league_depth, 'League'), axis=1
    )

    return out_df


def get_top23_indices(df: pd.DataFrame, group_by: str, max_size: int = 23) -> set:
    """Lấy index của Top 23 cầu thủ cho 1 nhóm (Nation/League/Club) - Logic tương tự build_top23_map nhưng chỉ lấy index."""
    top_indices = set()
    values = [v for v in df[group_by].dropna().astype(str).unique() if v.strip()]
    
    for value in values:
        gdf = df[df[group_by].astype(str) == value].copy()
        if gdf.empty:
            continue

        _RANK_COL = {'Nation': 'Effective_Nation_Rating', 'Club': 'Effective_Club_Rating', 'League': 'Effective_League_Rating'}
        _candidate = _RANK_COL.get(group_by, 'Rating')
        primary_sort_key = _candidate if _candidate in gdf.columns else 'Rating'
            
        if group_by in ['Nation', 'League']:
            # Type trùng tên, giữ thẻ tốt nhất
            gdf = gdf.sort_values(['Player', primary_sort_key, 'Epic_Priority'], ascending=[True, False, True])
            gdf = gdf.drop_duplicates(subset=['Player'], keep='first')
            
        # Sort cơ bản: Rating, Epic_Priority
        # **Lưu ý: Không dùng Top23_Count ở đây để tránh vòng lặp phụ thuộc**
        gdf = gdf.sort_values([primary_sort_key, 'Epic_Priority'], ascending=[False, True]).head(max_size)
        top_indices.update(gdf.index.tolist())
        
    return top_indices

def calculate_top23_count(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tính toán số lần một cầu thủ thuộc Top 23 của Club/League/Nation ở các target groups.
    Đây là chỉ số đa dụng dùng để ưu tiên tie-break khi nhiều cầu thủ cùng rating.
    """
    if 'Top23_Count' in df.columns:
        df = df.drop(columns=['Top23_Count'])
    if 'Needed_By_National' in df.columns:
        df = df.drop(columns=['Needed_By_National'])

    # 1. Lấy danh sách index của Top 23 cho TẤT CẢ các team (dựa trên effective rating)
    raw_club_top_indices = get_top23_indices(df, 'Club')
    raw_league_top_indices = get_top23_indices(df, 'League')
    raw_nation_top_indices = get_top23_indices(df, 'Nation')

    # 2. Tạo cột Count mặc định là 0
    df['Needed_By_National'] = False
    df['Top23_Count'] = 0

    # 3. Gán đánh dấu cầu thủ đang cần cho ĐTQG của mình (được Top 23 của Nation)
    is_target_nation = df['Nation'].isin(target_nations)
    is_top23_nation = df.index.isin(raw_nation_top_indices)
    df.loc[is_target_nation & is_top23_nation, 'Needed_By_National'] = True

    # 4. CHỈ cộng điểm nếu
    #    a) Player nằm trong Top 23 của nhóm đó
    #    b) Nhóm đó nằm trong danh sách TARGET

    # --- Xử lý Club ---
    is_target_club = df['Club'].isin(target_clubs)
    is_top23_club = df.index.isin(raw_club_top_indices)
    df.loc[is_target_club & is_top23_club, 'Top23_Count'] += 1

    # --- Xử lý League ---
    is_target_league = df['League'].isin(target_leagues)
    is_top23_league = df.index.isin(raw_league_top_indices)
    df.loc[is_target_league & is_top23_league, 'Top23_Count'] += 1

    # --- Xử lý Nation ---
    df.loc[is_target_nation & is_top23_nation, 'Top23_Count'] += 1

    return df

# --- CONFIG ---
MAX_SQUAD_SIZE = 23


# Position mapping
POSITIONS = {
    "GK": "Goalkeeper",
    "CB": "Defender", "LB": "Defender", "RB": "Defender",
    "DMF": "Midfielder", "CMF": "Midfielder", "AMF": "Midfielder", 
    "LMF": "Midfielder", "RMF": "Midfielder",
    "LWF": "Forward", "RWF": "Forward", "SS": "Forward", "CF": "Forward"
}

POSITION_STYLES = ["Goalkeeper", "Defender", "Midfielder", "Forward"]

# Sort orders
POSITION_ORDER = {
    "GK": 1, "CB": 2, "LB": 3, "RB": 4,
    "DMF": 5, "CMF": 6, "AMF": 7, "LMF": 8, "RMF": 9,
    "LWF": 10, "RWF": 11, "SS": 12, "CF": 13
}

POSITION_STYLE_ORDER = {
    "Forward": 1,
    "Midfielder": 2,
    "Defender": 3,
    "Goalkeeper": 4,
}

# ==========================================
# FORMATION MODEL — eFootball Mobile Edit Position
# ==========================================
# No hand-written formation list is kept. A formation is generated from the
# position-mapping limits used by Edit Position: players are dragged into
# position zones, so the slot counts are what matter. Current mobile limits
# observed in-game/community evidence include at most 3 CB and 2 CF; wide
# roles are one per side. The user's extra rule is at least 1 DMF.


POSITION_ORDER = [
    'GK', 'LB', 'CB', 'RB', 'DMF', 'CMF', 'LMF', 'RMF',
    'AMF', 'LWF', 'RWF', 'SS', 'CF',
]
POSITION_LIMITS = {
    'GK': (1, 1),
    'LB': (0, 1), 'CB': (2, 3), 'RB': (0, 1),
    'DMF': (1, 4), 'CMF': (0, 3), 'LMF': (0, 1), 'RMF': (0, 1), 'AMF': (0, 3),
    'LWF': (0, 1), 'RWF': (0, 1), 'SS': (0, 2), 'CF': (1, 2),
}
DEFENDER_POSITIONS = ('LB', 'CB', 'RB')
MIDFIELD_POSITIONS = ('DMF', 'CMF', 'LMF', 'RMF', 'AMF')
ATTACK_POSITIONS = ('LWF', 'RWF', 'SS', 'CF')


def _formation_counts(positions):
    from collections import Counter
    return Counter(positions)


# Formation preferences (25 Dec 2026) are TIE-BREAKS ONLY. The XI
# total is maximised first; these weights are compared only between
# formations whose XI totals are exactly equal, so a preferred shape
# can never beat a shape with a higher XI total. Lower weight wins.
#   * A back four rather than 3 or 5 defenders (first preference
#     after the mode objective).
#   * 2+ genuine central midfielders (DMF/CMF), not a lone DMF with
#     only AMF(s) beside him.
#   * Two CFs and no LWF/RWF (most preferred); CF+SS or 2 SS without
#     wings is next; any LWF/RWF or fewer than two CF/SS is last.
#   * Central AMF(s) rather than wide LMF/RMF (e.g. Lee Kang-in and
#     Doué as two AMFs instead of an LMF/RMF pair), but LMF/RMF rather
#     than LWF/RWF (e.g. Barcola/Giuly dropping to LMF/RMF): the wide-
#     midfield weight sits just below the wing-forward penalty, so a
#     shape swapping LWF/RWF for LMF/RMF wins at equal XI total while
#     a central-AMF shape still beats both.
#   * A primary-CF player who can play both SS and AMF (e.g. Julián
#     Alvarez) at SS rather than AMF: an equal-total shape with an SS
#     slot for him beats one that parks him at AMF.
# Weights are lexicographic tiers, not a flat sum: each tier outweighs
# every lower tier combined, giving the order back four -> 2+ DMF/CMF
# -> two CFs -> central AMF over LMF/RMF over LWF/RWF -> primary CF
# at SS over AMF.
NON_BACK_FOUR_WEIGHT = 200.0
LONE_DMF_AMF_WEIGHT = 100.0
NON_TWO_CF_WEIGHT = 20.0
NON_STRIKER_PAIR_WEIGHT = 40.0
WIDE_MIDFIELD_WEIGHT = 10.0
CF_PRIMARY_AT_AMF_WEIGHT = 1.0


def _parse_secondary_positions(raw):
    return {
        pos.strip().upper()
        for pos in str(raw or '').replace(';', ',').replace('/', ',').split(',')
        if pos.strip()
    }


def _position_assignment_bonus(primary, secondary_positions, required_position):
    """Sub-point assignment tie-break; never offsets a rating point.

    Natural position wins, and a primary-CF player eligible for both SS
    and AMF prefers the SS slot over AMF (SS stays below the natural-CF
    bonus, so he is not pulled out of a CF slot into SS by this alone).
    """
    primary = str(primary or '').strip().upper()
    required_position = str(required_position or '').strip().upper()
    bonus = 0.0001 if required_position == primary else 0.0
    if isinstance(secondary_positions, str):
        secondary = _parse_secondary_positions(secondary_positions)
    else:
        secondary = {
            str(pos).strip().upper() for pos in (secondary_positions or [])
        }
    if primary == 'CF' and {'SS', 'AMF'} <= secondary:
        if required_position == 'SS':
            bonus += 0.00005
        elif required_position == 'AMF':
            bonus -= 0.00005
    return bonus


def _cf_primary_at_amf_weight(starters):
    """Equal-total penalty per primary-CF (SS/AMF-eligible) starter at AMF."""
    count = 0
    for player in starters or []:
        if not player.get('Player') or player.get('Player') == '---':
            continue
        data = player.get('Data', {}) or {}
        primary = str(
            data.get('Position') or player.get('Real_Position') or ''
        ).strip().upper()
        assigned = str(player.get('Position', '')).strip().upper()
        secondary = _parse_secondary_positions(data.get('Secondary Positions', ''))
        if primary == 'CF' and assigned == 'AMF' and {'SS', 'AMF'} <= secondary:
            count += 1
    return count * CF_PRIMARY_AT_AMF_WEIGHT


def _formation_midfield_weight(positions):
    counts = _formation_counts(positions)
    if counts['DMF'] + counts['CMF'] >= 2:
        return 0.0
    return LONE_DMF_AMF_WEIGHT


def _formation_striker_weight(positions):
    counts = _formation_counts(positions)
    if counts['LWF'] + counts['RWF'] > 0 or counts['CF'] + counts['SS'] < 2:
        return NON_STRIKER_PAIR_WEIGHT
    if counts['CF'] >= 2:
        return 0.0
    return NON_TWO_CF_WEIGHT


def _formation_preference_weight(positions):
    """Preference ordering weight for equal-XI-total formations only."""
    counts = _formation_counts(positions)
    weight = _formation_midfield_weight(positions)
    defenders = sum(counts[position] for position in DEFENDER_POSITIONS)
    if defenders != 4:
        weight += NON_BACK_FOUR_WEIGHT
    weight += _formation_striker_weight(positions)
    if counts['LMF'] + counts['RMF'] > 0:
        weight += WIDE_MIDFIELD_WEIGHT
    return weight


def _formation_line_counts(positions):
    counts = _formation_counts(positions)
    return (
        sum(counts[position] for position in DEFENDER_POSITIONS),
        sum(counts[position] for position in MIDFIELD_POSITIONS),
        sum(counts[position] for position in ATTACK_POSITIONS),
    )


def is_valid_edit_position_formation(positions):
    """Validate slot counts against the Edit Position mapping model."""
    if len(positions) != 11:
        return False
    counts = _formation_counts(positions)
    if any(position not in POSITION_LIMITS for position in counts):
        return False
    for position, (minimum, maximum) in POSITION_LIMITS.items():
        if not minimum <= counts[position] <= maximum:
            return False
    defenders, midfielders, attackers = _formation_line_counts(positions)
    if not (3 <= defenders <= 5 and 2 <= midfielders <= 6 and 1 <= attackers <= 4):
        return False
    # Balanced flanks: wide roles always come in left/right pairs, so a shape
    # never has only one RB/RMF (or only one LB/LMF) covering a side.
    if counts['LB'] != counts['RB']:
        return False
    if counts['LMF'] != counts['RMF']:
        return False
    if counts['LWF'] != counts['RWF']:
        return False
    # The central axis needs at least two midfielders: a lone DMF with only
    # wide midfielders beside him is not generated.
    if counts['DMF'] + counts['CMF'] + counts['AMF'] < 2:
        return False
    # At least one CF is always required (enforced by POSITION_LIMITS above);
    # an SS-only front is not generated.
    return counts['CF'] >= 1


def formation_name_for_positions(positions, prefix='Edit Position'):
    defenders, midfielders, attackers = _formation_line_counts(positions)
    role_code = '-'.join(positions[1:])
    return f"{defenders}-{midfielders}-{attackers} ({prefix} · {role_code})"


def _generated_formation_coords(positions):
    """Generate pitch coordinates from position zones, like Edit Position."""
    from collections import Counter
    counts = Counter(positions)
    seen = Counter()
    coords = []
    # Rows are spread so adjacent lines are ~10% of pitch height
    # apart. On mobile _mobile_pitch_layout packs the rows present
    # into a shorter pitch, keeping the original 65x90 cards clear
    # of each other by position alone.
    top_by_position = {
        'GK': 94, 'LB': 74, 'CB': 84, 'RB': 74,
        'DMF': 64, 'LMF': 46, 'RMF': 46, 'CMF': 56, 'AMF': 36,
        'LWF': 17, 'RWF': 17, 'SS': 25, 'CF': 8,
    }
    fixed_left = {'GK': 50, 'LB': 10, 'RB': 90, 'LMF': 10, 'RMF': 90, 'LWF': 15, 'RWF': 85}
    central_spread = {
        1: [50],
        2: [35, 65],
        3: [25, 50, 75],
        4: [20, 40, 60, 80],
        5: [15, 32.5, 50, 67.5, 85],
        6: [12, 27, 42, 58, 73, 88],
        7: [10, 23, 36, 50, 64, 77, 90],
    }
    # DMF + CMF form one central-midfield row when both are present:
    # same height, spread side by side across the combined count instead
    # of stacking DMF below CMF in the centre.
    paired_midfield = counts['DMF'] > 0 and counts['CMF'] > 0
    paired_count = counts['DMF'] + counts['CMF']
    paired_seen = 0
    # Midfield triple (1 DMF + 2 CMF): the sole DMF anchors the centre
    # and the two CMFs flank him, instead of the DMF taking the leftmost
    # slot just because DMF precedes CMF in the position order. The CMF
    # outer pair is then arranged left/right by preferred foot at render.
    sole_dmf_triple = counts['DMF'] == 1 and counts['CMF'] == 2
    # Diamond midfield (1 DMF + 2 CMF + 1 AMF): the DMF sits a little
    # lower than the CMF row, anchoring the base of the diamond instead
    # of standing flush with the two CMFs.
    diamond_midfield = sole_dmf_triple and counts['AMF'] == 1
    # A lone CF + SS form one attacking row, side by side, instead of
    # stacking CF above SS in the centre. Left/right is then arranged
    # by preferred foot (attacking inverted rule) at render.
    lone_cf_ss = counts['CF'] == 1 and counts['SS'] == 1
    cf_ss_seen = 0
    # 2 CF + SS + AMF: SS and AMF used to stack in the centre (50/50),
    # overlapping each other. Stagger them instead: SS a little higher
    # and offset outward to one side, AMF lower on the other side
    # (28/72, wider than the two CFs at 35/65, like the 2-AMF row). Left/right is arranged by preferred foot at render, and
    # the SS stays the higher of the two whichever side he ends on.
    two_cf_ss_amf = counts['CF'] == 2 and counts['SS'] == 1 and counts['AMF'] == 1
    # 2 CF + 2 SS: the SS pair used to sit directly under the CF pair
    # (both 35/65), overlapping the CF cards. Drop the SS row a little
    # and spread it wider (28/72) so it clears the CFs above. Left/right
    # is still arranged by preferred foot at render.
    two_cf_two_ss = counts['CF'] == 2 and counts['SS'] == 2
    # 2 CF + 2 SS + 2 AMF: the SS pair (top 32) and AMF pair (top 38)
    # share the same 28/72 columns only 6% apart, so the cards stack
    # on top of each other. Spread the two rows vertically instead:
    # SS up to 27, AMF down to 40 (13% apart, clear of the CF row).
    two_cf_two_ss_two_amf = two_cf_two_ss and counts['AMF'] == 2
    for position in positions:
        index = seen[position]
        seen[position] += 1
        if sole_dmf_triple and position in ('DMF', 'CMF'):
            left = 50 if position == 'DMF' else (25 if index == 0 else 75)
            top = 65 if diamond_midfield and position == 'DMF' else 60
            coords.append((top, left))
            continue
        if paired_midfield and position in ('DMF', 'CMF'):
            left = central_spread[paired_count][paired_seen]
            # Five or six central midfielders cannot fit side by side
            # at full card width on a phone, so alternate them between
            # two rows instead of shrinking the cards; the mobile
            # remap then spaces those rows at least 12% apart.
            if paired_count >= 5:
                top = 55 if paired_seen % 2 == 0 else 65
            else:
                top = 60
            paired_seen += 1
            coords.append((top, left))
            continue
        if lone_cf_ss and position in ('CF', 'SS'):
            left = central_spread[2][cf_ss_seen]
            cf_ss_seen += 1
            coords.append((16, left))
            continue
        if two_cf_ss_amf and position in ('SS', 'AMF'):
            coords.append((29, 28) if position == 'SS' else (36, 72))
            continue
        if two_cf_two_ss and position == 'SS':
            top = 25 if two_cf_two_ss_two_amf else 30
            coords.append((top, 28 if index == 0 else 72))
            continue
        if two_cf_two_ss_two_amf and position == 'AMF':
            coords.append((36, 28 if index == 0 else 72))
            continue
        if position == 'AMF' and counts[position] == 2:
            # Two AMFs sit a little wider than the usual central pair
            # (28/72 instead of 35/65), so the AMF row does not line up
            # in perfect symmetry with the striker row above and the
            # DMF/CMF row below. Left/right is still arranged by
            # preferred foot at render.
            coords.append((top_by_position[position], 28 if index == 0 else 72))
            continue
        if position in fixed_left:
            left = fixed_left[position]
        else:
            left = central_spread[counts[position]][index]
        coords.append((top_by_position[position], left))
    return coords


def _mobile_pitch_layout(coords):
    """Compact mobile coords and pitch height for the rows present.

    Card size stays the original 65x90. Instead of stretching every
    formation over a fixed-height pitch, row centres are packed from
    the top: neighbouring rows keep a small stagger based on their
    generated spacing, and any two rows whose cards would overlap
    horizontally (centres closer than a card width on a narrow phone)
    are forced at least 94px apart vertically, more than the 90px
    card height. The pitch height then follows the rows actually
    present, so a five-line formation is much shorter than a
    seven-line one and needs far less scrolling. A row of five or
    more is also spread across 10%-90% horizontally. Hand-dragged
    custom coords with too many distinct rows fall back to an even
    spread over 780px. Desktop keeps the generated coords unchanged.
    """
    rows = {}
    for index, (top, _left) in enumerate(coords):
        rows.setdefault(float(top), []).append(index)
    tops = sorted(rows)
    mobile_left = [float(left) for _top, left in coords]
    for indexes in rows.values():
        if len(indexes) >= 5:
            ordered = sorted(indexes, key=lambda index: coords[index][1])
            for rank, index in enumerate(ordered):
                mobile_left[index] = 10 + rank * 80 / (len(ordered) - 1)
    # Pack row centres in pixels from the top of the pitch.
    centres = []
    for rank, top in enumerate(tops):
        if rank == 0:
            centres.append(50.0)
            continue
        desired = max(34.0, min(96.0, (top - tops[rank - 1]) * 5.5))
        centre = centres[-1] + desired
        for prev_rank in range(rank):
            conflict = any(
                abs(mobile_left[i] - mobile_left[j]) <= 21
                for i in rows[tops[prev_rank]] for j in rows[top])
            if conflict:
                centre = max(centre, centres[prev_rank] + 94.0)
        centres.append(centre)
    height = int(centres[-1] + 50 + 0.999) if centres else 780
    if height > 780:
        # Too many distinct rows to pack (hand-dragged custom coords):
        # spread evenly over the old fixed 780px pitch.
        height = 780
        if len(tops) == 1:
            centres = [390.0]
        else:
            centres = [50 + rank * (height - 100) / (len(tops) - 1)
                       for rank in range(len(tops))]
    centre_by_top = dict(zip(tops, centres))
    mobile = [
        (round(centre_by_top[float(top)] * 100 / height, 2),
         round(mobile_left[index], 2))
        for index, (top, _left) in enumerate(coords)
    ]
    return mobile, height


def _mobile_pitch_coords(coords):
    return _mobile_pitch_layout(coords)[0]


def _build_edit_position_formations():
    """Enumerate every valid Edit Position slot-count combination."""
    import itertools
    outfield_positions = POSITION_ORDER[1:]
    ranges = [
        range(POSITION_LIMITS[position][0], POSITION_LIMITS[position][1] + 1)
        for position in outfield_positions
    ]
    formations = {}
    coords = {}
    for values in itertools.product(*ranges):
        if sum(values) != 10:
            continue
        positions = ['GK']
        for position, count in zip(outfield_positions, values):
            positions.extend([position] * count)
        if not is_valid_edit_position_formation(positions):
            continue
        name = formation_name_for_positions(positions)
        formations[name] = positions
        coords[name] = _generated_formation_coords(positions)
    return formations, coords


ALL_FORMATIONS, ALL_FORMATION_COORDS = _build_edit_position_formations()


def register_custom_formation(positions, coords=None):
    """Return the generated name for a valid user-built Edit Position shape."""
    if not is_valid_edit_position_formation(positions):
        return None
    name = None
    for existing_name, existing_positions in ALL_FORMATIONS.items():
        if existing_positions == positions:
            name = existing_name
            break
    if name is None:
        name = formation_name_for_positions(positions, prefix='Custom')
        ALL_FORMATIONS[name] = positions
        ALL_FORMATION_COORDS[name] = _generated_formation_coords(positions)
    if coords and len(coords) == len(positions):
        # Keep the exact spots the user dragged tokens to on the pitch.
        ALL_FORMATION_COORDS[name] = [(float(top), float(left)) for top, left in coords]
    return name

# ==========================================
# CẬP NHẬT LOGIC AUTO BUILD (BƯỚC 1)
# ==========================================

# 2. Hàm xử lý logic chọn cầu thủ (Đã nâng cấp)
# ==========================================
# CẬP NHẬT LOGIC: BEST XI + 12 SUBS (BƯỚC 1)
# ==========================================

# ==========================================
# BEAM SEARCH + BOOSTER-AWARE SQUAD OPTIMIZATION
# ==========================================

def _calculate_squad_depths(squad):
    """
    Calculate Nation/Club/League depth for a squad.
    Returns (nation_depth, club_depth, league_depth) dicts.
    Single source of truth for booster depth calculation.
    """
    nation_depth = {}
    club_depth = {}
    league_depth = {}
    
    for p in squad:
        if p.get('Player') and p['Player'] != '---':
            data = p.get('Data', {})
            nation = str(data.get('Nation', '')).strip()
            club = str(data.get('Club', '')).strip()
            league = str(data.get('League', '')).strip()
            
            if nation:
                nation_depth[nation] = nation_depth.get(nation, 0) + 1
            if club and nation:
                club_depth[(club, nation)] = club_depth.get((club, nation), 0) + 1
            if league and nation:
                league_depth[(league, nation)] = league_depth.get((league, nation), 0) + 1
    
    return nation_depth, club_depth, league_depth


def _get_player_boosted_rating(player_dict, nation_depth, club_depth, league_depth):
    """
    Get a single player's final boosted rating based on squad depth.
    SINGLE SOURCE OF TRUTH: Uses same tier logic as apply_squad_national_boosters.
    """
    data = player_dict.get('Data', {})
    base_rating = int(data.get('Rating', 0))
    if _is_peak_booster_card(data):
        return _peak_booster_rating(data)
    booster_type = _normalize_booster_type(data.get('Booster Type', 'None'))
    
    if booster_type == 'None':
        return base_rating
    
    # Determine depth for this player's booster type
    if booster_type == 'National':
        nation = str(data.get('Nation', '')).strip()
        depth = nation_depth.get(nation, 0)
    elif booster_type == 'Club':
        club = str(data.get('Club', '')).strip()
        nation = str(data.get('Nation', '')).strip()
        depth = club_depth.get((club, nation), 0)
    elif booster_type == 'League':
        league = str(data.get('League', '')).strip()
        nation = str(data.get('Nation', '')).strip()
        depth = league_depth.get((league, nation), 0)
    else:
        return base_rating
    
    # Get boosted value based on tier (1-7, 8-10, 11-23)
    if depth <= 7:
        boosted = int(data.get('Booster Rating 1-7', 0))
    elif depth <= 10:
        boosted = int(data.get('Booster Rating 8-10', 0))
    else:
        boosted = int(data.get('Booster Rating 11-23', 0))
    
    # Return boosted rating if > 0, else base rating
    return boosted if boosted > 0 else base_rating




def _get_squad_total_boosted_rating(squad):
    """
    Calculate total boosted rating for entire 23-player squad.
    Used as objective function for Beam Search.
    """
    final_ratings = _calculate_squad_final_ratings(squad)
    return sum(rating for _, rating in final_ratings)


def _get_squad_target_stat_score(squad, sort_mode):
    return _get_squad_total_boosted_rating(squad)


def _calculate_squad_final_ratings(squad):
    """
    Calculate final boosted rating for each player in squad.
    Returns list of (player_dict, final_rating) tuples.
    """
    nation_depth, club_depth, league_depth = _calculate_squad_depths(squad)
    
    result = []
    for p in squad:
        if p.get('Player') and p['Player'] != '---':
            final_rating = _get_player_boosted_rating(p, nation_depth, club_depth, league_depth)
        else:
            final_rating = 0
        result.append((p, final_rating))
    
    return result


def _prefer_higher_rated_strikers_at_cf(starters, required_positions):
    """Put the highest-rated CF/SS starters in the CF slots.

    Only players already starting at CF or SS are permuted, and only into
    slots they are eligible for, so the selected XI and its total rating
    never change. This overrides the natural-position tie-break that put
    e.g. Ibrahimović (109, primary CF) at SS behind lower-rated primary
    CFs who could also play SS: the higher rating takes CF, the lower
    rating takes SS.

    Exception: when the shape also has an AMF slot, a primary-CF player
    eligible for both SS and AMF (Alvarez) keeps the SS slot instead of
    being pulled up to CF -- his SS-over-AMF preference is what created
    that slot, so the CF pair already in place stays.
    """
    from itertools import permutations

    striker_slots = [
        idx for idx, pos in enumerate(required_positions) if pos in ('CF', 'SS')
    ]
    if not any(required_positions[idx] == 'CF' for idx in striker_slots):
        return starters
    if not any(required_positions[idx] == 'SS' for idx in striker_slots):
        return starters

    players = [starters[idx] for idx in striker_slots]
    if any(not p.get('Player') or p.get('Player') == '---' for p in players):
        return starters

    def eligible_positions(player):
        data = player.get('Data', {}) or {}
        primary = str(
            data.get('Position') or player.get('Real_Position')
            or player.get('Position', '')
        ).strip().upper()
        positions = {primary}
        positions.update(
            pos.strip().upper()
            for pos in str(data.get('Secondary Positions', '') or '')
            .replace(';', ',').replace('/', ',').split(',')
            if pos.strip()
        )
        return primary, positions

    info = [eligible_positions(player) for player in players]
    ratings = [float(player.get('Rating', 0) or 0) for player in players]
    scores = [
        float(player.get('Build_Score', player.get('Score', rating)) or 0)
        for player, rating in zip(players, ratings)
    ]

    best = None
    # striker_slots is at most a handful (CF+SS), so permutations are cheap.
    for order in permutations(range(len(players))):
        feasible = True
        cf_ratings = []
        cf_score = 0.0
        primary_cf = 0
        cf_primary_at_ss = 0
        for slot_pos, player_idx in enumerate(order):
            required = required_positions[striker_slots[slot_pos]]
            primary, positions = info[player_idx]
            if required not in positions:
                feasible = False
                break
            if required == 'CF':
                cf_ratings.append(ratings[player_idx])
                cf_score += scores[player_idx]
                primary_cf += 1 if primary == 'CF' else 0
            elif required == 'SS' and primary == 'CF' and {'SS', 'AMF'} <= positions:
                cf_primary_at_ss += 1
        if not feasible:
            continue
        # Lexicographic: with an AMF slot present, primary-CF SS/AMF
        # players at SS first (Alvarez); then highest CF rating, then
        # next CF, so top-rated strikers occupy CF before lower ones.
        ss_preference = cf_primary_at_ss if 'AMF' in required_positions else 0
        objective = (ss_preference, tuple(sorted(cf_ratings, reverse=True)),
                     cf_score, primary_cf)
        if best is None or objective > best[0]:
            best = (objective, order)

    if best is None:
        return starters
    result = list(starters)
    for slot_pos, player_idx in enumerate(best[1]):
        slot_idx = striker_slots[slot_pos]
        player = dict(players[player_idx])
        player['Position'] = required_positions[slot_idx]
        player['Real_Position'] = info[player_idx][0]
        result[slot_idx] = player
    return result


def prioritize_strongest_starting_xi(squad, required_positions, sort_mode='rating_desc'):
    """Reassign the selected 23 into the strongest legal starting XI.

    Booster tiers are determined by the complete 23-player squad, so this runs
    after the final ratings have been applied. It never adds or removes a player;
    it only promotes the highest-rated eligible players from the bench.
    """
    valid_players = [
        player for player in squad
        if player.get('Player') and player.get('Player') != '---'
    ]
    if not valid_players or not required_positions:
        return squad

    big_penalty = 1e9
    cost_matrix = np.full((len(valid_players), len(required_positions)), big_penalty)

    def get_primary_and_secondary_positions(player):
        data = player.get('Data', {}) or {}
        primary = str(
            data.get('Position') or player.get('Real_Position') or player.get('Position', '')
        ).strip().upper()
        secondary_raw = data.get('Secondary Positions', '')
        secondary = [
            pos.strip().upper() for pos in str(secondary_raw).split(',') if pos.strip()
        ]
        return primary, secondary

    player_positions = []
    for player_idx, player in enumerate(valid_players):
        data = player.get('Data', {}) or {}
        primary, secondary = get_primary_and_secondary_positions(player)
        player_positions.append(primary)
        eligible_positions = {primary, *secondary}
        final_rating = int(player.get('Rating', 0) or 0)
        build_score = float(player.get('Build_Score', player.get('Score', final_rating)))
        selection_score = build_score if build_score != 0 else final_rating
        if sort_mode == 'ambidextrous':
            usage = str(data.get('Weak Foot Usage', '')).strip().lower()
            accuracy = str(data.get('Weak Foot Accuracy', '')).strip().lower()

            def weak_foot_value(text):
                if any(value in text for value in ['regularly', 'very high']):
                    return 4
                if any(value in text for value in ['occasionally', 'high']):
                    return 3
                if any(value in text for value in ['medium', 'rarely']):
                    return 2
                return 1

            usage_value = weak_foot_value(usage)
            accuracy_value = weak_foot_value(accuracy)
            if usage_value == 4 and accuracy_value == 4:
                tier_priority = 4000000000
            elif accuracy_value == 4:
                tier_priority = 3000000000
            elif accuracy_value == 3:
                tier_priority = 2000000000
            elif accuracy_value == 2:
                tier_priority = 1000000000
            else:
                tier_priority = 0
            selection_score = tier_priority + build_score + usage_value * 100

        for slot_idx, required_position in enumerate(required_positions):
            if required_position in eligible_positions:
                # Prefer the natural position only when final rating is
                # identical; a primary CF who can play SS/AMF prefers SS.
                assignment_bonus = _position_assignment_bonus(
                    primary, secondary, required_position)
                cost_matrix[player_idx, slot_idx] = -(selection_score + assignment_bonus)

    try:
        row_indices, slot_indices = linear_sum_assignment(cost_matrix)
    except Exception:
        return squad

    starters = [None] * len(required_positions)
    selected_player_indices = set()
    for player_idx, slot_idx in zip(row_indices, slot_indices):
        if cost_matrix[player_idx, slot_idx] >= big_penalty / 2:
            continue

        player = dict(valid_players[player_idx])
        player['Is_Starter'] = True
        player['Position'] = required_positions[slot_idx]
        player['Real_Position'] = player_positions[player_idx]
        starters[slot_idx] = player
        selected_player_indices.add(player_idx)

    for slot_idx, required_position in enumerate(required_positions):
        if starters[slot_idx] is None:
            starters[slot_idx] = {
                'Is_Starter': True,
                'Position': required_position,
                'Player': '---',
                'Rating': 0,
                'Type': 'N/A',
                'Score': -9999,
                'Image': None,
            }

    bench = []
    for player_idx, original_player in enumerate(valid_players):
        if player_idx in selected_player_indices:
            continue
        player = dict(original_player)
        player['Is_Starter'] = False
        player['Position'] = player_positions[player_idx]
        player.pop('Real_Position', None)
        bench.append(player)

    if sort_mode in ('rating_desc', 'united_nations'):
        starters = _prefer_higher_rated_strikers_at_cf(starters, required_positions)
    return starters + bench


def _beam_search_squad_optimization(pdf, required_positions, sort_mode, formation_name, beam_width=3, max_iterations=2):
    """
    Beam Search for squad optimization (OPTIMIZED for large pools).
    
    AGGRESSIVE OPTIMIZATION (2024-08):
    - Reduced beam_width: 10 → 3 (explore fewer branches)
    - Reduced iterations: 5 → 2 (shallow search)
    - Reduced pre-filter: 20-30 → 5 (evaluate only top candidates)
    - Added time limit: 60 seconds per formation (safety net)
    
    Search strategy:
    1. Generate 5 diverse initial candidates using different priorities
    2. For each iteration: replace only best candidates' weakest players with best pool alternatives
    3. Evaluate entire squad using final total boosted rating (23 players)
    4. Keep top 3 candidates and repeat
    5. Return best squad found
    
    Preserves: position constraints, formation requirements, booster scope (23-player squad).
    """
    import copy
    import time
    ERROR_SCORE = -999999
    TIME_LIMIT = 60  # Safety net: abort after 60 seconds
    start_time = time.time()
    unique_formation_positions = set(required_positions)

    # Ensure every candidate row has the build-rating field used by score prioritization.
    for col in ['Height_num', 'Weight_num', 'Age_num']:
        if col not in pdf.columns:
            pdf[col] = 0.0
    if '_build_rating' not in pdf.columns:
        pdf['_build_rating'] = pd.to_numeric(pdf['Rating'], errors='coerce').fillna(0)
    
    def _select_squad_hungarian(pdf_input):
        """Hungarian Algorithm selection preserving position constraints."""
        num_players = len(pdf_input)
        num_slots = len(required_positions)
        BIG_PENALTY = 1e9
        cost_matrix = np.full((num_players, num_slots), BIG_PENALTY)

        for p_idx, (idx, row) in enumerate(pdf_input.iterrows()):
            p_main_pos = str(row['Position']).strip().upper()
            p_sec_pos_list = [s.strip() for s in str(row.get('Secondary Positions', '')).split(',') if s.strip()]
            full_pos_list = [p_main_pos] + p_sec_pos_list
            score = row.get('Build_Score', ERROR_SCORE)
            if score == ERROR_SCORE: 
                continue

            for s_idx, req_pos in enumerate(required_positions):
                can_play = req_pos in full_pos_list
                if can_play:
                    main_pos_bonus = _position_assignment_bonus(
                        p_main_pos, p_sec_pos_list, req_pos)
                    cost_matrix[p_idx, s_idx] = -(score + main_pos_bonus)

        try:
            row_ind, col_ind = linear_sum_assignment(cost_matrix)
        except Exception:
            return None

        fsquad = [None] * 11
        used_idx = set()

        for i in range(len(row_ind)):
            p_idx = row_ind[i]
            s_idx = col_ind[i]
            if cost_matrix[p_idx, s_idx] < (BIG_PENALTY / 2):
                row = pdf_input.iloc[p_idx]
                pid = str(row.get('Player ID', '')).strip()
                purl = str(row.get('Player URL', '')).strip()
                if not pid and purl:
                    m = re.search(r"(\d{14,})", purl)
                    pid = m.group(1) if m else ""
                img_url = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else None

                fsquad[s_idx] = {
                    "Is_Starter": True, "Position": required_positions[s_idx],
                    "Real_Position": row['Position'], "Player": row['Player'],
                    "Rating": row['Rating'], "Type": row['Player Type'], "Image": img_url,
                    "Height": row.get('Height', ''), "Weight": row.get('Weight', ''),
                    "Age": row.get('Age', ''), "Score": row['Build_Score'], "Data": row.to_dict()
                }
                used_idx.add(p_idx)

        for i in range(11):
            if fsquad[i] is None:
                fsquad[i] = {"Is_Starter": True, "Position": required_positions[i], "Player": "---", "Rating": 0, "Type": "N/A", "Score": -9999, "Image": None}

        return fsquad, used_idx
    
    def _build_full_squad_with_bench(starters, remaining_pool):
        """Build full 23-man squad with bench using greedy approach."""
        bench_picks = []
        bench_pos_counts = {}
        gk_on_bench_count = 0
        MAX_BENCH = 12
        
        num_starting_cbs = required_positions.count('CB')
        max_cb_subs_allowed = 3 if num_starting_cbs >= 3 else 2
        
        for _ in range(MAX_BENCH):
            if remaining_pool.empty:
                break
            
            # Fit formation + don't duplicate GK + respect CB limit
            candidates = remaining_pool.copy()
            pos_col = candidates['Position'].astype(str).str.strip().str.upper()
            
            if gk_on_bench_count >= 1:
                candidates = candidates[pos_col != 'GK']
            
            cb_count = bench_pos_counts.get('CB', 0)
            if cb_count >= max_cb_subs_allowed:
                sec_pos_list = candidates.get('Secondary Positions', '').astype(str).str.split(',')
                candidates = candidates[~((pos_col == 'CB') & ~sec_pos_list.str.contains('CB', na=False))]
            
            if candidates.empty:
                break
            
            # Pick best by Build_Score
            best_pick = candidates.nlargest(1, 'Build_Score').iloc[0]
            bench_picks.append(best_pick)
            
            picked_pos = str(best_pick['Position']).strip().upper()
            bench_pos_counts[picked_pos] = bench_pos_counts.get(picked_pos, 0) + 1
            if picked_pos == 'GK':
                gk_on_bench_count += 1
            
            remaining_pool = remaining_pool.drop(best_pick.name)
        
        # Fill remaining slots
        while len(bench_picks) < 12 and not remaining_pool.empty:
            top = remaining_pool.iloc[0]
            bench_picks.append(top)
            remaining_pool = remaining_pool.iloc[1:]
        
        # Convert to squad dict
        fsquad = starters.copy() if isinstance(starters, list) else [s for s in starters]
        for row in bench_picks:
            pid = str(row.get('Player ID', '')).strip()
            purl = str(row.get('Player URL', '')).strip()
            if not pid and purl:
                m = re.search(r"(\d{14,})", purl)
                pid = m.group(1) if m else ""
            img_url = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else None

            fsquad.append({
                "Is_Starter": False, "Position": row['Position'], "Player": row['Player'],
                "Rating": row['Rating'], "Type": row['Player Type'], "Image": img_url,
                "Height": row.get('Height', ''), "Weight": row.get('Weight', ''), "Age": row.get('Age', ''),
                "Score": row['Build_Score'], "Data": row.to_dict()
            })
        
        return fsquad
    
    # === BEAM SEARCH MAIN LOOP ===
    candidates = []  # List of (objective_score, full_squad)

    def _resolve_generic_sort_field(mode_name):
        if mode_name in ['rating_desc', 'rating_asc']:
            return 'Rating', 'desc' if mode_name.endswith('desc') else 'asc'
        if mode_name in ['height_desc', 'height_asc']:
            return 'Height_num', 'desc' if mode_name.endswith('desc') else 'asc'
        if mode_name in ['weight_desc', 'weight_asc']:
            return 'Weight_num', 'desc' if mode_name.endswith('desc') else 'asc'
        if mode_name in ['age_desc', 'age_asc']:
            return 'Age_num', 'desc' if mode_name.endswith('desc') else 'asc'
        if '_' in mode_name:
            field, direction = mode_name.rsplit('_', 1)
            field = field.lower()
            return field, direction.lower()
        return None, 'desc'

    def _score_with_priority(row, priority_mode='rating'):
        eff_rating = row.get('_build_rating', row.get('Rating', 0))
        nation = str(row.get('Nation', '')).strip()
        club = str(row.get('Club', '')).strip()
        league = str(row.get('League', '')).strip()
        booster_type = _normalize_booster_type(row.get('Booster Type', 'None'))

        field_name, direction = _resolve_generic_sort_field(sort_mode)
        max_value = float(row.get('_sort_field_max', 1000.0) or 1000.0)
        rating_bonus = eff_rating / 100000.0

        if sort_mode == 'rating_desc':
            base = eff_rating
        elif sort_mode == 'rating_asc':
            base = max(1.0, max_value - eff_rating) + rating_bonus
        elif sort_mode == 'height_desc':
            base = row.get('Height_num', 0) + rating_bonus
        elif sort_mode == 'height_asc':
            base = max(1.0, max_value - row.get('Height_num', 0)) + rating_bonus
        elif sort_mode == 'weight_desc':
            base = row.get('Weight_num', 0) + rating_bonus
        elif sort_mode == 'weight_asc':
            base = max(1.0, max_value - row.get('Weight_num', 0)) + rating_bonus
        elif sort_mode == 'age_desc':
            base = row.get('Age_num', 0) + rating_bonus
        elif sort_mode == 'age_asc':
            base = max(1.0, max_value - row.get('Age_num', 0)) + rating_bonus
        elif sort_mode == 'ambidextrous':
            base = eff_rating
        elif field_name is not None:
            raw_val = row.get(field_name)
            if raw_val is None:
                raw_val = row.get(field_name.replace('_', ' '))
            if raw_val is None:
                raw_val = row.get(field_name.upper())
            try:
                val = float(re.sub(r'[^\d.]', '', str(raw_val).replace(',', '.')))
            except (ValueError, TypeError):
                val = 0.0
            if direction == 'desc':
                base = val + rating_bonus
            else:
                base = max(1.0, max_value - val) + rating_bonus
        else:
            base = eff_rating

        if priority_mode == 'nation_synergy':
            return base + (500 if nation else 0)
        elif priority_mode == 'club_synergy':
            return base + (300 if club else 0)
        elif priority_mode == 'league_synergy':
            return base + (200 if league else 0)
        elif priority_mode == 'booster_first':
            return base + (1000 if booster_type != 'None' else 0)
        else:
            return base
    
    # Generate diverse initial candidates with different priority strategies
    priority_strategies = ['rating', 'nation_synergy', 'club_synergy', 'league_synergy', 'booster_first']
    for priority in priority_strategies:
        test_pdf = pdf.copy()
        test_pdf['Build_Score'] = test_pdf.apply(
            lambda row: _score_with_priority(row, priority_mode=priority), axis=1
        )
        
        result = _select_squad_hungarian(test_pdf)
        if result is None:
            continue
        
        starters, used_idx = result
        remaining = test_pdf[~test_pdf.index.isin(used_idx)].copy()
        full_squad = _build_full_squad_with_bench(starters, remaining)
        
        total_rating = _get_squad_target_stat_score(full_squad, sort_mode)
        candidates.append((total_rating, copy.deepcopy(full_squad)))
    
    # Helper: Calculate cheap replacement score (pre-filter)
    def _cheap_replacement_score(out_player, in_player, current_squad):
        """
        Quick estimate of replacement benefit without full evaluation.
        Only considers base rating diff and booster type presence.
        Not exact, but fast for filtering.
        """
        base_diff = in_player.get('Rating', 0) - out_player.get('Rating', 0)
        in_booster = _normalize_booster_type(in_player.get('Booster Type', 'None'))
        out_booster = _normalize_booster_type(out_player.get('Booster Type', 'None'))
        booster_bonus = 100 if in_booster != 'None' else 0
        booster_penalty = -50 if out_booster != 'None' else 0
        return base_diff + booster_bonus + booster_penalty
    
    # Keep top K and iterate
    for iteration in range(max_iterations):
        # SAFETY NET: Abort if taking too long
        if time.time() - start_time > TIME_LIMIT:
            print(f"⏱️  Beam search timeout ({TIME_LIMIT}s) - returning best found so far")
            break
        
        if not candidates:
            break
        
        # Sort by total boosted rating (descending)
        candidates.sort(key=lambda x: x[0], reverse=True)
        candidates = candidates[:beam_width]
        
        new_candidates = []
        
        for total_rating, squad in candidates:
            # OPTIMIZATION: Only try replacing bottom-10% rated players (not all 23)
            squad_with_ratings = [(i, p, _get_player_boosted_rating(p, *_calculate_squad_depths(squad))) 
                                  for i, p in enumerate(squad) if p['Player'] != '---']
            squad_with_ratings.sort(key=lambda x: x[2])  # Sort by rating ascending
            
            # Only optimize weakest 30% of squad (most likely to improve)
            candidates_to_try = squad_with_ratings[:max(2, len(squad_with_ratings) // 3)]
            
            # Generate replacement moves: weak squad players vs best pool players
            squad_player_names = {p.get('Player') for p in squad if p.get('Player') != '---'}
            pool_available = pdf[~pdf['Player'].isin(squad_player_names)].copy()
            
            if pool_available.empty:
                new_candidates.append((total_rating, copy.deepcopy(squad)))
                continue
            
            replacement_candidates = []
            
            # Try replacing ONLY weakest squad players with ONLY best pool players
            for squad_idx, squad_player, _ in candidates_to_try:
                squad_pos = squad_player.get('Position', '').strip().upper()
                
                # Only consider top 20 pool players by rating for each position
                pool_for_pos = pool_available[
                    pool_available['Position'].astype(str).str.strip().str.upper() == squad_pos
                ].nlargest(20, 'Rating')
                
                for _, pool_player in pool_for_pos.iterrows():
                    cheap_score = _cheap_replacement_score(squad_player, pool_player, squad)
                    replacement_candidates.append((cheap_score, squad_idx, pool_player))
            
            # Sort by cheap score and keep VERY TOP few for full evaluation
            replacement_candidates.sort(reverse=True, key=lambda x: x[0])
            top_n_replacements = min(len(replacement_candidates), 5)  # AGGRESSIVE: only 5, not 20-30
            
            # Full evaluation only for top candidates
            for cheap_score, squad_idx, pool_player in replacement_candidates[:top_n_replacements]:
                new_squad = copy.deepcopy(squad)
                
                # Convert pool_player row to squad player dict
                pid = str(pool_player.get('Player ID', '')).strip()
                purl = str(pool_player.get('Player URL', '')).strip()
                if not pid and purl:
                    m = re.search(r"(\d{14,})", purl)
                    pid = m.group(1) if m else ""
                img_url = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else None
                
                replacement_dict = {
                    "Is_Starter": new_squad[squad_idx]['Is_Starter'],
                    "Position": new_squad[squad_idx]['Position'],
                    "Real_Position": pool_player['Position'],
                    "Player": pool_player['Player'],
                    "Rating": pool_player['Rating'],
                    "Type": pool_player['Player Type'],
                    "Image": img_url,
                    "Height": pool_player.get('Height', ''),
                    "Weight": pool_player.get('Weight', ''),
                    "Age": pool_player.get('Age', ''),
                    "Score": pool_player.get('Build_Score', 0),
                    "Data": pool_player.to_dict()
                }
                
                new_squad[squad_idx] = replacement_dict
                
                # Full boosted evaluation
                new_rating = _get_squad_target_stat_score(new_squad, sort_mode)
                new_candidates.append((new_rating, copy.deepcopy(new_squad)))
        
        # Add original top candidates (keep diversity across iterations)
        for total_rating, squad in candidates[:beam_width]:
            new_candidates.append((total_rating, copy.deepcopy(squad)))
        
        if not new_candidates:
            break
        
        candidates = new_candidates
    
    # Return best squad found
    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]
    
    return None


# ==========================================
# CẬP NHẬT LOGIC: AUTO BUILD
# ==========================================

def _pool_eligible_positions(df, filter_col=None, filter_val=None):
    pool_df = df.copy()
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    if pool_df.empty:
        return []
    pool_df = pool_df.drop_duplicates(subset=['Player'], keep='first').reset_index(drop=True)
    if len(pool_df) < 23:
        return []
    eligible_positions = []
    for _, row in pool_df.iterrows():
        positions = {str(row.get('Position', '')).strip().upper()}
        positions.update(
            pos.strip().upper()
            for pos in str(row.get('Secondary Positions', '') or '').replace(';', ',').replace('/', ',').split(',')
            if pos.strip()
        )
        eligible_positions.append(positions)
    return eligible_positions


def _formation_is_feasible(required_positions, eligible_positions):
    """Bipartite matching: can 11 distinct pool players fill these slots?"""
    slot_candidates = [
        [idx for idx, positions in enumerate(eligible_positions) if required in positions]
        for required in required_positions
    ]
    if any(not candidates for candidates in slot_candidates):
        return False
    matched_player_for_slot = [-1] * len(required_positions)

    def assign(slot_idx, seen_players):
        for player_idx in slot_candidates[slot_idx]:
            if player_idx in seen_players:
                continue
            seen_players.add(player_idx)
            owner_slot = next(
                (slot for slot, player in enumerate(matched_player_for_slot) if player == player_idx),
                None,
            )
            if owner_slot is None or assign(owner_slot, seen_players):
                matched_player_for_slot[slot_idx] = player_idx
                return True
        return False

    # Most constrained slots first keeps the matching fast.
    for slot_idx in sorted(range(len(required_positions)), key=lambda idx: len(slot_candidates[idx])):
        if not assign(slot_idx, set()):
            return False
    return True


def is_formation_feasible(df, formation_name, filter_col=None, filter_val=None):
    required_positions = ALL_FORMATIONS.get(formation_name)
    if not required_positions:
        return False
    eligible_positions = _pool_eligible_positions(df, filter_col, filter_val)
    return bool(eligible_positions) and _formation_is_feasible(required_positions, eligible_positions)


def get_random_feasible_formation(df, filter_col=None, filter_val=None, exclude=None, seed=None):
    """Pick a random feasible Edit Position shape without scanning all shapes."""
    eligible_positions = _pool_eligible_positions(df, filter_col, filter_val)
    if not eligible_positions:
        return None
    names = [name for name in ALL_FORMATIONS if name != exclude]
    random.Random(seed).shuffle(names)
    for name in names:
        if _formation_is_feasible(ALL_FORMATIONS[name], eligible_positions):
            return name
    return None


def _plan_second_half(squad, required_positions, seed=None, swap_count=5):
    """Plan exactly ``swap_count`` position-valid second-half substitutions.

    Returns ``(starters, bench, promoted_by_slot)`` where
    ``promoted_by_slot`` maps a starter slot index to the bench player who
    enters that slot in the second half, or ``None`` when no valid matching
    exists.
    """
    starters = [player for player in squad if player.get('Is_Starter') and player.get('Player') != '---']
    bench = [player for player in squad if not player.get('Is_Starter') and player.get('Player') != '---']
    if len(starters) != len(required_positions) or len(bench) < swap_count:
        return None

    def primary_position(player):
        data = player.get('Data', {}) or {}
        return str(data.get('Position') or player.get('Real_Position') or player.get('Position', '')).strip().upper()

    def eligible_positions(player):
        data = player.get('Data', {}) or {}
        positions = {primary_position(player)}
        positions.update(
            pos.strip().upper()
            for pos in str(data.get('Secondary Positions', '') or '').replace(';', ',').replace('/', ',').split(',')
            if pos.strip()
        )
        return positions

    rng = random.Random(seed)
    # Goalkeeper plays the whole match: never plan a GK substitution.
    slot_order = [i for i, pos in enumerate(required_positions) if pos != 'GK']
    bench_order = [i for i, player in enumerate(bench) if primary_position(player) != 'GK']
    rng.shuffle(slot_order)
    rng.shuffle(bench_order)
    bench_eligibility = [eligible_positions(player) for player in bench]

    assignments = []
    used_bench = set()

    def search(slot_cursor):
        if len(assignments) == swap_count:
            return True
        if slot_cursor >= len(slot_order):
            return False
        remaining_slots = len(slot_order) - slot_cursor
        if len(assignments) + remaining_slots < swap_count:
            return False

        slot_idx = slot_order[slot_cursor]
        required_position = required_positions[slot_idx]
        candidates = [
            bench_idx for bench_idx in bench_order
            if bench_idx not in used_bench and required_position in bench_eligibility[bench_idx]
        ]
        slot_choices = [True, False] if remaining_slots > swap_count - len(assignments) else [True]
        rng.shuffle(slot_choices)
        for use_slot in slot_choices:
            if not use_slot:
                if search(slot_cursor + 1):
                    return True
                continue
            for bench_idx in candidates:
                assignments.append((slot_idx, bench_idx))
                used_bench.add(bench_idx)
                if search(slot_cursor + 1):
                    return True
                assignments.pop()
                used_bench.remove(bench_idx)
        return False

    if not search(0):
        return None
    promoted_by_slot = {slot_idx: bench[bench_idx] for slot_idx, bench_idx in assignments}
    return starters, bench, promoted_by_slot


def _primary_position_of(player):
    data = player.get('Data', {}) or {}
    return str(data.get('Position') or player.get('Real_Position') or player.get('Position', '')).strip().upper()


def second_half_replacements(squad, required_positions, seed=None, swap_count=5):
    """Return ``({slot_idx: second_half_player}, swaps)`` for tap-to-flip cards.

    The pitch keeps showing the first-half XI; tapping a card with a planned
    substitution flips it to the second-half player for that slot. ``swaps``
    entries are ``(bench_player_name, starter_player_name, position)``.
    """
    plan = _plan_second_half(squad, required_positions, seed=seed, swap_count=swap_count)
    if plan is None:
        return {}, []
    starters, _bench, promoted_by_slot = plan
    replacements = {}
    swaps = []
    for slot_idx, promoted in promoted_by_slot.items():
        promoted_copy = dict(promoted)
        promoted_copy['Is_Starter'] = True
        promoted_copy['Position'] = required_positions[slot_idx]
        promoted_copy['Real_Position'] = _primary_position_of(promoted)
        promoted_copy['Second_Half_Status'] = 'IN'
        replacements[slot_idx] = promoted_copy
        swaps.append((promoted.get('Player'), starters[slot_idx].get('Player'), required_positions[slot_idx]))
    return replacements, swaps


def apply_second_half_swaps(squad, required_positions, seed=None, swap_count=5):
    """Promote random bench players into random starter slots for the second half.

    Exactly ``swap_count`` bench players enter the starting XI and the starters
    they replace move to the bench, provided a position-valid matching exists.
    Returns ``(new_squad, swaps)`` where each swap is
    ``(bench_player_name, starter_player_name, position)``.
    """
    plan = _plan_second_half(squad, required_positions, seed=seed, swap_count=swap_count)
    if plan is None:
        return squad, []
    starters, bench, promoted_by_slot = plan
    promoted_names = {player.get('Player') for player in promoted_by_slot.values()}
    new_starters = []
    demoted = []
    swaps = []
    for slot_idx, starter in enumerate(starters):
        promoted = promoted_by_slot.get(slot_idx)
        if promoted is None:
            new_starters.append(dict(starter))
            continue
        promoted_copy = dict(promoted)
        promoted_copy['Is_Starter'] = True
        promoted_copy['Position'] = required_positions[slot_idx]
        promoted_copy['Real_Position'] = _primary_position_of(promoted)
        promoted_copy['Second_Half_Status'] = 'IN'
        new_starters.append(promoted_copy)

        demoted_copy = dict(starter)
        demoted_copy['Is_Starter'] = False
        demoted_copy['Position'] = _primary_position_of(starter)
        demoted_copy.pop('Real_Position', None)
        demoted_copy['Second_Half_Status'] = 'OUT'
        demoted.append(demoted_copy)
        swaps.append((promoted.get('Player'), starter.get('Player'), required_positions[slot_idx]))

    remaining_bench = [dict(player) for player in bench if player.get('Player') not in promoted_names]
    return new_starters + demoted + remaining_bench, swaps


def _united_nations_effective_rating(row):
    """Final rating of a card inside a United Nations squad.

    At most one player per nation is selected, so every depth key the
    booster tiers use -- nation, (club, nation) and (league, nation) --
    has depth exactly 1. Peak squad-link cards keep their peak rating
    (the standing Top-23 rule); other Club/League booster cards land on
    their 1-7 tier. The value is therefore fixed before selection, which
    is what makes an exact XI+bench optimisation possible.
    """
    if _is_peak_booster_card(row):
        return _peak_booster_rating(row)
    if _normalize_booster_type(row.get('Booster Type', 'None')) in ('Club', 'League'):
        try:
            tier = int(float(row.get('Booster Rating 1-7', 0) or 0))
        except (TypeError, ValueError):
            tier = 0
        if tier > 0:
            return tier
    try:
        return int(float(row.get('Rating', 0) or 0))
    except (TypeError, ValueError):
        return 0


def _united_nations_candidates(pool_df):
    """Every card in the pool as a United Nations candidate.

    No representative is locked in per nation and duplicate-name cards
    are kept: a lower-rated card of a nation (or of the same player)
    may fit the formation while the nation's highest card does not, so
    the choice belongs to the optimiser, not to a pre-filter.
    """
    candidates = []
    for row_pos in range(len(pool_df)):
        row = pool_df.iloc[row_pos]
        primary = str(row.get('Position', '') or '').strip().upper()
        secondary = _parse_secondary_positions(row.get('Secondary Positions', ''))
        try:
            epic_priority = int(float(row.get('Epic_Priority', 1) or 1))
        except (TypeError, ValueError):
            epic_priority = 1
        candidates.append({
            'row_pos': row_pos,
            'player': str(row.get('Player', '') or '').strip(),
            'nation': str(row.get('Nation', '') or '').strip(),
            'primary': primary,
            'secondary': secondary,
            'eligible': {primary, *secondary} - {''},
            'rating': _united_nations_effective_rating(row),
            'epic': epic_priority == 0,
        })
    return candidates


def _solve_united_nations_assignment(candidates, required_positions, bench_slots=12):
    """Exact United Nations XI + bench for one formation.

    Binary programme (HiGHS via scipy.optimize.milp): one variable per
    card/starter-slot edge and per card/bench place, constrained by at
    most one selected card per nation, at most one card per player,
    one player per starter slot, ``bench_slots`` bench places and at
    most one primary-GK on the bench (bench cards must fit a formation
    position, the standing strict-fit rule).

    Objective is lexicographic by coefficient scale: a starter rating
    point outweighs the whole bench, a bench rating point outweighs
    every sub-point tie-break (natural position, primary-CF at SS,
    Epic). So the result maximises the XI total first, then the bench
    total, with any card of a nation allowed to be the representative.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    formation_positions = set(required_positions)
    variables = []  # (kind, candidate index, slot index or -1)
    coefficients = []
    for cand_idx, cand in enumerate(candidates):
        for slot_idx, required in enumerate(required_positions):
            if required in cand['eligible']:
                bonus = _position_assignment_bonus(
                    cand['primary'], cand['secondary'], required)
                variables.append(('starter', cand_idx, slot_idx))
                coefficients.append(
                    -(cand['rating'] * 1_000_000
                      + round(bonus * 100_000)
                      + (1 if cand['epic'] else 0))
                )
        if cand['eligible'] & formation_positions:
            variables.append(('bench', cand_idx, -1))
            coefficients.append(
                -(cand['rating'] * 1_000
                  + (10 if cand['primary'] in formation_positions else 0)
                  + (1 if cand['epic'] else 0))
            )
    if not variables:
        return None

    constraint_rows = []
    constraint_cols = []
    upper_bounds = []

    def add_constraint(var_indices, upper):
        row_idx = len(upper_bounds)
        for var_idx in var_indices:
            constraint_rows.append(row_idx)
            constraint_cols.append(var_idx)
        upper_bounds.append(float(upper))

    by_nation = {}
    by_player = {}
    by_slot = {}
    bench_vars = []
    bench_gk_vars = []
    for var_idx, (kind, cand_idx, slot_idx) in enumerate(variables):
        cand = candidates[cand_idx]
        by_nation.setdefault(cand['nation'], []).append(var_idx)
        if cand['player']:
            by_player.setdefault(cand['player'], []).append(var_idx)
        if kind == 'starter':
            by_slot.setdefault(slot_idx, []).append(var_idx)
        else:
            bench_vars.append(var_idx)
            if cand['primary'] == 'GK':
                bench_gk_vars.append(var_idx)

    for var_indices in by_nation.values():
        add_constraint(var_indices, 1)
    for var_indices in by_player.values():
        add_constraint(var_indices, 1)
    for var_indices in by_slot.values():
        add_constraint(var_indices, 1)
    if bench_vars:
        add_constraint(bench_vars, bench_slots)
    if bench_gk_vars:
        add_constraint(bench_gk_vars, 1)

    matrix = coo_matrix(
        ([1.0] * len(constraint_rows), (constraint_rows, constraint_cols)),
        shape=(len(upper_bounds), len(variables)),
    )
    result = milp(
        c=np.array(coefficients, dtype=float),
        integrality=np.ones(len(variables)),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(
            matrix, lb=-np.inf, ub=np.array(upper_bounds, dtype=float)),
    )
    if not result.success or result.x is None:
        return None

    starters = [None] * len(required_positions)
    bench = []
    for var_idx, (kind, cand_idx, slot_idx) in enumerate(variables):
        if result.x[var_idx] < 0.5:
            continue
        if kind == 'starter':
            starters[slot_idx] = cand_idx
        else:
            bench.append(cand_idx)
    bench.sort(key=lambda idx: (-candidates[idx]['rating'], candidates[idx]['player']))

    return {
        'starters': starters,
        'bench': bench,
        'missing': sum(1 for cand_idx in starters if cand_idx is None),
        'xi_total': sum(
            candidates[cand_idx]['rating']
            for cand_idx in starters if cand_idx is not None
        ),
        'bench_total': sum(candidates[cand_idx]['rating'] for cand_idx in bench),
        'primary_bonus': sum(
            _position_assignment_bonus(
                candidates[cand_idx]['primary'],
                candidates[cand_idx]['secondary'],
                required_positions[slot_idx],
            )
            for slot_idx, cand_idx in enumerate(starters)
            if cand_idx is not None
        ),
        'cf_primary_at_amf': sum(
            1 for slot_idx, cand_idx in enumerate(starters)
            if cand_idx is not None
            and required_positions[slot_idx] == 'AMF'
            and candidates[cand_idx]['primary'] == 'CF'
            and {'SS', 'AMF'} <= candidates[cand_idx]['secondary']
        ),
    }


def auto_build_squad(df, formation_name, sort_mode='rating_desc', filter_col=None, filter_val=None, random_seed=None):
    """
    Tự động xây dựng đội hình tối ưu.
    CẬP NHẬT:
    1. Luật Anti-Spam CB ĐỘNG:
       - Sơ đồ 2 CB đá chính -> Max 2 CB dự bị.
       - Sơ đồ 3 CB đá chính (3HV/5HV) -> Max 3 CB dự bị.
    2. Luật Strict Fit: Dự bị bắt buộc phải đá được 1 trong các vị trí của sơ đồ.
    """
    # 1. CHUẨN HÓA DỮ LIỆU
    pool_df = df.copy()

    def clean_and_to_num(val):
        if pd.isna(val) or str(val).strip() == "": return 0.0
        cleaned = re.sub(r'[^\d.]', '', str(val).replace(',', '.'))
        try: return float(cleaned)
        except ValueError: return 0.0

    if 'Height' in pool_df.columns: pool_df['Height_num'] = pool_df['Height'].apply(clean_and_to_num)
    else: pool_df['Height_num'] = 0.0

    if 'Weight' in pool_df.columns: pool_df['Weight_num'] = pool_df['Weight'].apply(clean_and_to_num)
    else: pool_df['Weight_num'] = 0.0

    if 'Age' in pool_df.columns: pool_df['Age_num'] = pool_df['Age'].apply(clean_and_to_num)
    else: pool_df['Age_num'] = 99.0

    if 'Secondary Positions' not in pool_df.columns: pool_df['Secondary Positions'] = ""
    else: pool_df['Secondary Positions'] = pool_df['Secondary Positions'].fillna("").astype(str).str.upper().str.strip()

    # 2. LỌC DỮ LIỆU
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    if pool_df.empty: return []

    # Start from each card's base rating. Booster ratings depend on the 23 players
    # that are actually selected, so collection-wide effective ratings are not a
    # valid objective for the first squad build.
    if sort_mode == 'united_nations':
        # Fixed final rating inside a one-per-nation squad (see
        # _united_nations_effective_rating); the exact solver below
        # maximises XI then bench over every card of every nation.
        pool_df['_build_rating'] = pool_df.apply(
            _united_nations_effective_rating, axis=1)
    else:
        pool_df['_build_rating'] = pool_df.apply(
            lambda r: _peak_booster_rating(r) if _is_peak_booster_card(r) else r['Rating'], axis=1)

    if sort_mode == 'random':
        # Randomize both which card is kept for duplicate names and player priority.
        pool_df = pool_df.sample(frac=1, random_state=random_seed)
        pool_df = pool_df.drop_duplicates(subset=['Player'], keep='first')
        pool_df = pool_df.reset_index(drop=True)
        rng = random.Random(random_seed)
        pool_df['_random_score'] = [rng.random() for _ in range(len(pool_df))]
    else:
        # Sort sơ bộ. United Nations keeps every card: locking in each
        # nation's highest card (or each player's highest card) before
        # looking at the formation threw away representatives who fit
        # the slots, so the one-per-nation choice is made by the exact
        # solver in _select_squad instead of a pre-filter.
        pool_df = pool_df.sort_values(['_build_rating', 'Epic_Priority'], ascending=[False, True])
        if sort_mode != 'united_nations':
            pool_df = pool_df.drop_duplicates(subset=['Player'], keep='first')
        pool_df = pool_df.reset_index(drop=True)

    required_positions = ALL_FORMATIONS.get(formation_name, [])
    if not required_positions:
        return []
    unique_formation_positions = set(required_positions)

    # 3. HỆ THỐNG TÍNH ĐIỂM (SCORING)
    ERROR_SCORE = -999999

    def _resolve_sort_field(mode_name):
        if mode_name in ['rating_desc', 'rating_asc']:
            return 'Rating', 'desc' if mode_name.endswith('desc') else 'asc'
        if mode_name in ['height_desc', 'height_asc']:
            return 'Height_num', 'desc' if mode_name.endswith('desc') else 'asc'
        if mode_name in ['weight_desc', 'weight_asc']:
            return 'Weight_num', 'desc' if mode_name.endswith('desc') else 'asc'
        if mode_name in ['age_desc', 'age_asc']:
            return 'Age_num', 'desc' if mode_name.endswith('desc') else 'asc'
        if '_' in mode_name:
            field, direction = mode_name.rsplit('_', 1)
            return field.lower(), direction.lower()
        return None, 'desc'

    def calculate_score(row):
        eff_rating = row['_build_rating']
        rating_bonus = eff_rating / 100000.0

        if sort_mode == 'random':
            return row.get('_random_score', 0.0)
        elif sort_mode == 'rating_desc':
            return eff_rating
        elif sort_mode == 'rating_asc':
            return max(1.0, 1000.0 - eff_rating) + rating_bonus
        elif sort_mode == 'height_desc':
            return row['Height_num'] + rating_bonus
        elif sort_mode == 'height_asc':
            return max(1.0, 250.0 - row['Height_num']) + rating_bonus
        elif sort_mode == 'weight_desc':
            return row['Weight_num'] + rating_bonus
        elif sort_mode == 'weight_asc':
            return max(1.0, 150.0 - row['Weight_num']) + rating_bonus
        elif sort_mode == 'age_desc':
            return row['Age_num'] + rating_bonus
        elif sort_mode == 'age_asc':
            return max(1.0, 100.0 - row['Age_num']) + rating_bonus
        elif sort_mode == 'ambidextrous':
            def get_wf_val(text):
                t = str(text).strip().lower()
                if any(k in t for k in ['regularly', 'very high', '4']): return 4
                if any(k in t for k in ['occasionally', 'high', '3']): return 3
                if any(k in t for k in ['medium', 'rarely', '2']): return 2
                return 1
            u_val = get_wf_val(row.get('Weak Foot Usage', ''))
            a_val = get_wf_val(row.get('Weak Foot Accuracy', ''))
            tier_score = 0
            if a_val == 4 and u_val == 4: tier_score = 50000
            elif a_val == 4: tier_score = 40000
            elif a_val == 3: tier_score = 30000
            elif a_val == 2: tier_score = 20000
            sub_tier_bonus = u_val * 100
            tier_priority = tier_score * 100000
            return tier_priority + eff_rating + sub_tier_bonus
        elif sort_mode == 'potw_only':
            ptype = str(row.get('Player Type', '')).upper()
            is_potw = 'POTW' in ptype or 'TRENDING' in ptype
            return (10000 if is_potw else 0) + eff_rating
        elif sort_mode == 'united_nations':
            # Rating objective. This branch must stay ahead of the
            # generic '_' branch below, which used to parse the mode
            # name as field 'united' / direction 'nations' and reduced
            # every card to ~1 + rating/100000.
            return eff_rating
        elif '_' in sort_mode:
            field, direction = _resolve_sort_field(sort_mode)
            if field is None:
                return eff_rating
            if field in ['height_num', 'weight_num', 'age_num']:
                val = row.get(field, 0.0)
            else:
                raw_val = row.get(field)
                if raw_val is None:
                    raw_val = row.get(field.replace('_', ' '))
                if raw_val is None:
                    raw_val = row.get(field.upper())
                try:
                    val = float(re.sub(r'[^\d.]', '', str(raw_val).replace(',', '.')))
                except (ValueError, TypeError):
                    val = 0.0

            scale = max(1.0, float(row.get('_sort_field_max', max(val, 1.0))))
            if direction == 'desc':
                return val + rating_bonus
            return max(1.0, scale - val) + rating_bonus

    def _select_squad(pdf):
        if sort_mode == 'united_nations':
            candidates = _united_nations_candidates(pdf)
            solution = _solve_united_nations_assignment(
                candidates, required_positions)
            if solution is None:
                return [], pdf

            def _un_player_dict(cand_idx, is_starter, slot_idx=None):
                row = pdf.iloc[candidates[cand_idx]['row_pos']]
                pid = str(row.get('Player ID', '')).strip()
                purl = str(row.get('Player URL', '')).strip()
                if not pid and purl:
                    m = re.search(r'(\d{14,})', purl)
                    pid = m.group(1) if m else ""
                return {
                    "Is_Starter": is_starter,
                    "Position": (required_positions[slot_idx] if is_starter
                                 else row['Position']),
                    "Real_Position": row['Position'],
                    "Player": row['Player'],
                    "Rating": row['Rating'], "Type": row['Player Type'],
                    "Image": f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else None,
                    "Height": row.get('Height', ''), "Weight": row.get('Weight', ''),
                    "Age": row.get('Age', ''), "Score": row['Build_Score'],
                    "Data": row.to_dict(),
                }

            fsquad = []
            for slot_idx, cand_idx in enumerate(solution['starters']):
                if cand_idx is None:
                    fsquad.append({
                        "Is_Starter": True,
                        "Position": required_positions[slot_idx],
                        "Player": "---", "Rating": 0, "Type": "N/A",
                        "Score": -9999, "Image": None,
                    })
                else:
                    fsquad.append(_un_player_dict(cand_idx, True, slot_idx))
            for cand_idx in solution['bench']:
                fsquad.append(_un_player_dict(cand_idx, False))
            return fsquad, pdf

        num_players = len(pdf)
        num_slots = len(required_positions)
        BIG_PENALTY = 1e9
        cost_matrix = np.full((num_players, num_slots), BIG_PENALTY)

        for p_idx, row in pdf.iterrows():
            p_main_pos = str(row['Position']).strip().upper()
            p_sec_pos_list = [s.strip() for s in str(row['Secondary Positions']).split(',') if s.strip()]
            full_pos_list = [p_main_pos] + p_sec_pos_list
            score = row['Build_Score']
            if score == ERROR_SCORE: continue

            for s_idx, req_pos in enumerate(required_positions):
                can_play = req_pos in full_pos_list
                if can_play:
                    main_pos_bonus = _position_assignment_bonus(
                        p_main_pos, p_sec_pos_list, req_pos)
                    cost_matrix[p_idx, s_idx] = -(score + main_pos_bonus)

        try:
            row_ind, col_ind = linear_sum_assignment(cost_matrix)
        except Exception:
            return [], pdf

        fsquad = [None] * 11
        used_idx = set()

        for i in range(len(row_ind)):
            p_idx = row_ind[i]; s_idx = col_ind[i]
            if cost_matrix[p_idx, s_idx] < (BIG_PENALTY / 2):
                row = pdf.iloc[p_idx]
                pid = str(row.get('Player ID', '')).strip()
                purl = str(row.get('Player URL', '')).strip()
                if not pid and purl:
                    m = re.search(r'(\d{14,})', purl); pid = m.group(1) if m else ""
                img_url = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else None

                fsquad[s_idx] = {
                    "Is_Starter": True, "Position": required_positions[s_idx],
                    "Real_Position": row['Position'], "Player": row['Player'],
                    "Rating": row['Rating'], "Type": row['Player Type'], "Image": img_url,
                    "Height": row.get('Height', ''), "Weight": row.get('Weight', ''),
                    "Age": row.get('Age', ''), "Score": row['Build_Score'], "Data": row.to_dict()
                }
                used_idx.add(p_idx)

        for i in range(11):
            if fsquad[i] is None:
                fsquad[i] = {"Is_Starter": True, "Position": required_positions[i], "Player": "---", "Rating": 0, "Type": "N/A", "Score": -9999, "Image": None}

        # --- CHỌN DỰ BỊ (DRAFTING) ---
        remaining_pool = pdf[~pdf.index.isin(used_idx)].copy()
        remaining_pool = remaining_pool[remaining_pool['Build_Score'] != ERROR_SCORE]

        bench_picks = []
        bench_pos_counts = {}
        gk_on_bench_count = 0
        used_nations_local = set()
        MAX_BENCH = 12

        num_starting_cbs = required_positions.count('CB')
        max_cb_subs_allowed = 3 if num_starting_cbs >= 3 else 2

        remaining_pool['_pos'] = remaining_pool['Position'].astype(str).str.strip().str.upper()
        remaining_pool['_nation'] = remaining_pool['Nation'].astype(str).str.strip()

        def _can_fit_formation(row):
            secs = [s.strip().upper() for s in str(row.get('Secondary Positions', '')).split(',') if s.strip()]
            return bool(set([row['_pos']] + secs).intersection(unique_formation_positions))
        remaining_pool['_fits_formation'] = remaining_pool.apply(_can_fit_formation, axis=1)
        remaining_pool['_fit_bonus'] = remaining_pool['_pos'].apply(lambda p: 0.2 if p in unique_formation_positions else 0.0)

        remaining_pool['_cb_versatile'] = False

        for _ in range(MAX_BENCH):
            if remaining_pool.empty:
                break

            mask = remaining_pool['_fits_formation']

            if gk_on_bench_count >= 1:
                mask = mask & (remaining_pool['_pos'] != 'GK')

            if any(key in sort_mode.lower() for key in ('height', 'weight')):
                cb_count = bench_pos_counts.get('CB', 0)
                if cb_count >= max_cb_subs_allowed:
                    mask = mask & ~((remaining_pool['_pos'] == 'CB') & ~remaining_pool['_cb_versatile'])

            if sort_mode == 'united_nations':
                mask = mask & ~remaining_pool['_nation'].isin(used_nations_local)

            candidates = remaining_pool[mask].copy()
            if candidates.empty:
                break

            candidates['_saturation'] = candidates['_pos'].map(lambda p: bench_pos_counts.get(p, 0) * 0.1)
            candidates['Draft_Score'] = candidates['Build_Score'] + candidates['_fit_bonus'] - candidates['_saturation']

            candidates = candidates.sort_values(['Draft_Score', '_build_rating'], ascending=[False, False])
            best_pick = candidates.iloc[0]

            bench_picks.append(best_pick)

            picked_pos = best_pick['_pos']
            bench_pos_counts[picked_pos] = bench_pos_counts.get(picked_pos, 0) + 1

            if picked_pos == 'GK':
                gk_on_bench_count += 1
            if sort_mode == 'united_nations':
                used_nations_local.add(best_pick['_nation'])

            remaining_pool = remaining_pool.drop(best_pick.name)

        while len(bench_picks) < 12 and not remaining_pool.empty:
            top = remaining_pool.iloc[0]
            bench_picks.append(top)
            remaining_pool = remaining_pool.iloc[1:]

        for row in bench_picks:
            r_get = row.get if isinstance(row, dict) else row.get
            pid = str(r_get('Player ID', '')).strip()
            purl = str(r_get('Player URL', '')).strip()
            if not pid and purl: m = re.search(r'(\d{14,})', purl); pid = m.group(1) if m else ""
            img_url = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else None

            fsquad.append({
                "Is_Starter": False, "Position": r_get('Position'), "Player": r_get('Player'),
                "Rating": r_get('Rating'), "Type": r_get('Player Type'), "Image": img_url,
                "Height": r_get('Height', ''), "Weight": r_get('Weight', ''), "Age": r_get('Age', ''),
                "Score": r_get('Build_Score'), "Data": row.to_dict() if hasattr(row, 'to_dict') else row
            })

        return fsquad, pdf

    # ==========================================================
    # 5. VÒNG LẶP HỘI TỤ (FIXED-POINT ITERATION)
    #    Build thử -> tính depth thực tế trong squad vừa build ->
    #    cập nhật lại _build_rating cho Booster Type National/Club/League
    #    rồi build lại. Lặp đến khi đội hình không đổi nữa.
    # ==========================================================
    def _depth_maps_of(fsquad):
        nation_depth = {}
        club_depth = {}
        league_depth = {}
        for p in fsquad:
            if p.get('Player') and p['Player'] != '---':
                data = p.get('Data', {})
                nation = str(data.get('Nation', '')).strip()
                club = str(data.get('Club', '')).strip()
                league = str(data.get('League', '')).strip()

                if nation:
                    nation_depth[nation] = nation_depth.get(nation, 0) + 1
                if club and nation:
                    club_depth[(club, nation)] = club_depth.get((club, nation), 0) + 1
                if league and nation:
                    league_depth[(league, nation)] = league_depth.get((league, nation), 0) + 1

        return nation_depth, club_depth, league_depth

    def _tier_value(data_dict, depth):
        if depth <= 7:
            val = data_dict.get('Booster Rating 1-7', 0)
        elif depth <= 10:
            val = data_dict.get('Booster Rating 8-10', 0)
        else:
            val = data_dict.get('Booster Rating 11-23', 0)
        try:
            val = int(val)
        except (TypeError, ValueError):
            val = 0
        base = data_dict.get('Rating', 0)
        return val if val > 0 else base

    def _refresh_build_rating(row, nation_depth, club_depth, league_depth):
        if _is_peak_booster_card(row):
            return _peak_booster_rating(row)
        booster_type = _normalize_booster_type(row.get('Booster Type', 'None'))
        if booster_type == 'National':
            depth = nation_depth.get(str(row.get('Nation', '')).strip(), 0)
        elif booster_type == 'Club':
            depth = club_depth.get((str(row.get('Club', '')).strip(), str(row.get('Nation', '')).strip()), 0)
        elif booster_type == 'League':
            depth = league_depth.get((str(row.get('League', '')).strip(), str(row.get('Nation', '')).strip()), 0)
        else:
            return row.get('_build_rating', row.get('Rating', 0))
        return _tier_value(row.to_dict(), depth)

    MAX_ITER = 8
    prev_signature = None
    seen_signatures = set()
    final_squad = []

    for _iter_n in range(MAX_ITER):
        # _build_rating is refreshed from the previous candidate's real squad
        # depth. Recalculate the score before every selection so the Hungarian
        # assignment and bench draft can react to 1-7 / 8-10 / 11-23 tiers.
        pool_df['Build_Score'] = pool_df.apply(calculate_score, axis=1)
        if sort_mode == 'rating_desc' and 'Club' in pool_df.columns:
            pool_df['Build_Score'] = pool_df['Build_Score'] + (pool_df['Club'].astype(str) == 'FC Barcelona').astype(float) * 0.001
        final_squad, pool_df = _select_squad(pool_df)
        if not final_squad:
            break

        signature = tuple(sorted(
            p.get('Player', '') for p in final_squad
            if p.get('Player') and p['Player'] != '---'
        ))

        if sort_mode == 'united_nations':
            # Effective ratings are fixed at depth 1 (one per nation),
            # so the exact solution cannot change on a second pass.
            break
        if signature == prev_signature:
            break
        if signature in seen_signatures:
            break
        seen_signatures.add(signature)
        prev_signature = signature

        pool_df = pool_df.copy()
        nation_depth, club_depth, league_depth = _depth_maps_of(final_squad)
        pool_df['_build_rating'] = pool_df.apply(
            lambda r: _refresh_build_rating(r, nation_depth, club_depth, league_depth), axis=1
        )

    boosted_squad = apply_squad_national_boosters(final_squad, filter_col=filter_col)
    return prioritize_strongest_starting_xi(boosted_squad, required_positions, sort_mode=sort_mode)



def calculate_squad_total_boosted_rating(squad):
    """
    Calculate the total rating of all 23 players in a squad AFTER applying all boosters.
    
    This is a wrapper around _get_squad_total_boosted_rating() for backward compatibility.
    Uses the unified booster tier logic as single source of truth.
    """
    return _get_squad_total_boosted_rating(squad)


def _global_23_man_optimizer(df, sort_mode, filter_col, filter_val, num_candidates=5):
    """
    PHASE 1: Optimize 23-man squad globally (formation-independent).
    
    Booster effects depend ONLY on:
    - Nation depth, Club depth, League depth
    
    NOT on formation. So we optimize for a single default formation,
    which gives us the best 23-man squad. This squad can then be
    tested against all 80+ formations cheaply.
    
    Returns: List of (total_boosted_rating, full_squad) tuples, sorted descending.
    """
    import time
    start_time = time.time()
    
    # Use a generated Edit Position shape for assignment structure.
    default_formation = next(iter(ALL_FORMATIONS))
    required_positions = ALL_FORMATIONS[default_formation]
    
    pool_df = df.copy()
    
    # Pre-compute numeric columns for scoring
    pool_df['Height_num'] = pd.to_numeric(pool_df['Height'], errors='coerce').fillna(0)
    pool_df['Weight_num'] = pd.to_numeric(pool_df['Weight'], errors='coerce').fillna(0)
    pool_df['Age_num'] = pd.to_numeric(pool_df['Age'], errors='coerce').fillna(0)
    
    # Ensure the beam-search scorer has the effective rating column it expects.
    if '_build_rating' not in pool_df.columns:
        pool_df['_build_rating'] = pool_df['Rating']
    
    # Calculate effective rating for initial scoring
    pool_df['Effective_Nation_Rating'] = pool_df['Rating']  # Placeholder, will be overridden
    
    # Run pool-wide replacement search ONCE to find the best 23-man squad
    best_squad = _beam_search_squad_optimization(
        pool_df,
        required_positions,
        sort_mode,
        default_formation,
        beam_width=8,
        max_iterations=3
    )
    
    elapsed = time.time() - start_time
    
    # Return the best squad
    candidates = []
    if best_squad:
        total_rating = _get_squad_total_boosted_rating(best_squad)
        candidates.append((total_rating, best_squad))
    
    print(f"[PHASE 1: GLOBAL 23-MAN OPTIMIZATION] Completed in {elapsed:.2f}s")
    
    return candidates




def _preselect_formation_candidates(df, sort_mode, filter_col, filter_val, limit=16):
    """Quickly rank every generated Edit Position formation before full builds."""
    pool_df = df.copy()
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    if pool_df.empty:
        return list(ALL_FORMATIONS.keys())[:limit]

    if sort_mode == 'united_nations':
        # Exact one-per-nation XI+bench for every generated shape, over
        # every card of every nation. Ranking mirrors the final choice
        # (XI total, then formation preference, then bench total), so
        # the optimum shape cannot be preselected away -- the old
        # representative pool both locked each nation's highest card
        # and ignored the nation constraint in the assignment.
        candidates = _united_nations_candidates(pool_df.reset_index(drop=True))
        ranked = []
        for formation_name, required_positions in ALL_FORMATIONS.items():
            solution = _solve_united_nations_assignment(
                candidates, required_positions)
            if solution is None:
                continue
            preference_weight = (
                _formation_preference_weight(required_positions)
                + CF_PRIMARY_AT_AMF_WEIGHT * solution['cf_primary_at_amf']
            )
            ranked.append((
                -solution['missing'],
                solution['xi_total'],
                -preference_weight,
                solution['bench_total'],
                solution['primary_bonus'],
                formation_name,
            ))
        ranked.sort(reverse=True)
        return [formation_name for *_, formation_name in ranked[:limit]]

    pool_df = pool_df.sort_values(['Rating', 'Epic_Priority'], ascending=[False, True])
    pool_df = pool_df.drop_duplicates(subset=['Player'], keep='first').reset_index(drop=True)

    def numeric(column):
        return pd.to_numeric(pool_df[column], errors='coerce').fillna(0).to_numpy(dtype=float)

    rating = numeric('Rating')
    if sort_mode == 'rating_asc':
        scores = -rating
    elif sort_mode in ('height_desc', 'height_asc'):
        values = numeric('Height')
        scores = values if sort_mode.endswith('desc') else -values
    elif sort_mode in ('weight_desc', 'weight_asc'):
        values = numeric('Weight')
        scores = values if sort_mode.endswith('desc') else -values
    elif sort_mode in ('age_desc', 'age_asc'):
        values = numeric('Age')
        scores = values if sort_mode.endswith('desc') else -values
    elif sort_mode == 'potw_only':
        is_potw = pool_df['Player Type'].astype(str).str.upper().str.contains('POTW|TRENDING').to_numpy()
        scores = is_potw.astype(float) * 10000 + rating
    elif sort_mode == 'ambidextrous':
        def weak_foot_value(text):
            value = str(text).strip().lower()
            if any(key in value for key in ('regularly', 'very high', '4')):
                return 4
            if any(key in value for key in ('occasionally', 'high', '3')):
                return 3
            if any(key in value for key in ('medium', 'rarely', '2')):
                return 2
            return 1
        usage = pool_df['Weak Foot Usage'].apply(weak_foot_value).to_numpy(dtype=float)
        accuracy = pool_df['Weak Foot Accuracy'].apply(weak_foot_value).to_numpy(dtype=float)
        scores = accuracy * 10000 + usage * 100 + rating
    else:
        scores = rating
    if sort_mode == 'rating_desc' and 'Club' in pool_df.columns:
        scores = scores + (pool_df['Club'].astype(str) == 'FC Barcelona').to_numpy(dtype=float) * 0.001

    position_names = ['GK', 'CB', 'LB', 'RB', 'DMF', 'CMF', 'LMF', 'RMF', 'AMF', 'LWF', 'RWF', 'SS', 'CF']
    position_index = {position: index for index, position in enumerate(position_names)}
    eligible = np.zeros((len(pool_df), len(position_names)), dtype=bool)
    primary = np.zeros((len(pool_df), len(position_names)), dtype=bool)
    cf_primary_ss_amf = np.zeros(len(pool_df), dtype=bool)
    for player_idx, row in pool_df.iterrows():
        primary_position = str(row.get('Position', '')).strip().upper()
        positions = {primary_position}
        positions.update(
            pos.strip().upper()
            for pos in str(row.get('Secondary Positions', '') or '').replace(';', ',').replace('/', ',').split(',')
            if pos.strip()
        )
        for position in positions:
            if position in position_index:
                eligible[player_idx, position_index[position]] = True
        if primary_position in position_index:
            primary[player_idx, position_index[primary_position]] = True
        cf_primary_ss_amf[player_idx] = (
            primary_position == 'CF' and {'SS', 'AMF'} <= positions)

    # Rank all generated Edit Position shapes cheaply first. For each
    # position, the sum of its best eligible scores is an upper bound for any
    # formation using that many slots (it may double-count a player), so the
    # exact Hungarian ranking only needs the top upper-bound candidates.
    position_prefix_scores = []
    position_eligible_counts = []
    for position_idx in range(len(position_names)):
        eligible_scores = np.sort(scores[eligible[:, position_idx]])[::-1]
        position_eligible_counts.append(len(eligible_scores))
        position_prefix_scores.append(np.concatenate(([0.0], np.cumsum(eligible_scores))))

    upper_bound_ranked = []
    for formation_name, required_positions in ALL_FORMATIONS.items():
        counts = _formation_counts(required_positions)
        missing = 0
        upper_bound = 0.0
        for position, count in counts.items():
            position_idx = position_index[position]
            available = min(count, position_eligible_counts[position_idx])
            missing += count - available
            upper_bound += position_prefix_scores[position_idx][available]
        preference_weight = _formation_preference_weight(required_positions)
        # Lexicographic in every squad mode: completeness, then the
        # mode objective upper bound, then formation preference.
        # Rating scores carry only sub-point tie-break bonuses, so
        # round to the integer XI total before comparing preference;
        # preference never offsets the objective.
        total_bound = (
            round(upper_bound)
            if sort_mode in ('rating_desc', 'rating_asc') else upper_bound
        )
        upper_bound_ranked.append(
            (-missing, total_bound, -preference_weight, upper_bound, formation_name)
        )
    upper_bound_ranked.sort(reverse=True)

    ranked = []
    for *_, formation_name in upper_bound_ranked[:128]:
        required_positions = ALL_FORMATIONS[formation_name]
        slot_indices = [position_index[position] for position in required_positions]
        cost_matrix = np.full((len(pool_df), len(required_positions)), 1e9)
        for slot_idx, position_idx in enumerate(slot_indices):
            can_play = eligible[:, position_idx]
            main_bonus = primary[:, position_idx].astype(float) * 0.0001
            # Primary CF eligible for SS+AMF prefers SS over AMF.
            if required_positions[slot_idx] == 'SS':
                main_bonus = main_bonus + cf_primary_ss_amf.astype(float) * 0.00005
            elif required_positions[slot_idx] == 'AMF':
                main_bonus = main_bonus - cf_primary_ss_amf.astype(float) * 0.00005
            cost_matrix[can_play, slot_idx] = -(scores[can_play] + main_bonus[can_play])
        row_indices, assigned_slots = linear_sum_assignment(cost_matrix)
        objective = 0.0
        primary_bonus = 0.0
        missing = 0
        for player_idx, slot_idx in zip(row_indices, assigned_slots):
            if cost_matrix[player_idx, slot_idx] >= 1e9 / 2:
                missing += 1
            else:
                objective -= cost_matrix[player_idx, slot_idx]
                position_idx = slot_indices[slot_idx]
                slot_bonus = 0.0001 if primary[player_idx, position_idx] else 0.0
                if cf_primary_ss_amf[player_idx]:
                    if required_positions[slot_idx] == 'SS':
                        slot_bonus += 0.00005
                    elif required_positions[slot_idx] == 'AMF':
                        slot_bonus -= 0.00005
                primary_bonus += slot_bonus
        # The assignment bonus is only a last tie-break: strip it from
        # the objective so equal-objective formations are ordered by
        # formation preference before primary-position bonus. (It had
        # pushed the equal-objective 2 CF ambidextrous shape to rank
        # 31, outside the 16 fully built candidates.)
        objective -= primary_bonus
        preference_weight = _formation_preference_weight(required_positions)
        # Equal objective in every mode: a primary CF parked at AMF
        # though he can play SS (Alvarez) makes this shape less
        # preferred than an equal-objective shape giving him SS.
        preference_weight += CF_PRIMARY_AT_AMF_WEIGHT * sum(
            1 for player_idx, slot_idx in zip(row_indices, assigned_slots)
            if cost_matrix[player_idx, slot_idx] < 1e9 / 2
            and required_positions[slot_idx] == 'AMF'
            and cf_primary_ss_amf[player_idx]
        )
        total_objective = (
            round(objective)
            if sort_mode in ('rating_desc', 'rating_asc') else objective
        )
        ranked.append(
            (-missing, total_objective, -preference_weight, primary_bonus,
             objective, formation_name)
        )

    ranked.sort(reverse=True)
    return [formation_name for *_, formation_name in ranked[:limit]]

def find_best_formation_for_team(df, sort_mode, filter_col, filter_val):
    """
    Tìm sơ đồ tối ưu với logic phân cấp (Tier-based Logic):
    1. Ưu tiên TUYỆT ĐỐI cho sự đầy đủ đội hình (Đủ người > Thiếu 1 > Thiếu 2...).
    2. Nếu cùng số lượng người thiếu: So sánh đúng objective đang chọn.
    3. Nếu cùng điểm Score: So sánh số lượng cầu thủ đá đúng vị trí sở trường.
    """
    best_score = -float('inf')
    best_boosted_total = -float('inf')
    best_main_pos_count = -1
    best_barca_count = -1
    best_preference_weight = float('inf')
    best_squad = []
    best_formation_name = ""

    # Hằng số phạt cho mỗi vị trí thiếu
    MISSING_PENALTY = 1_000_000_000

    # Chấm nhanh toàn bộ sơ đồ Edit Position tự sinh, rồi build đầy đủ nhóm tốt nhất.
    for form_name in _preselect_formation_candidates(df, sort_mode, filter_col, filter_val):
        # Build thử đội hình
        squad = auto_build_squad(df, form_name, sort_mode, filter_col, filter_val)

        # Lấy danh sách đá chính
        starters = [p for p in squad if p.get('Is_Starter', False)]

        # Lọc ra những người CÓ MẶT (không phải placeholder "---")
        valid_starters = [p for p in starters if p['Player'] != "---"]

        # Đếm số người thiếu
        missing_count = 11 - len(valid_starters)

        # Compare formations using final boosted ratings. ``Score`` is only a
        # selection aid and can otherwise contain a stale/intermediate value.
        boosted_total = _get_squad_total_boosted_rating(squad)
        starter_boosted_total = sum(
            rating
            for player, rating in _calculate_squad_final_ratings(squad)
            if player.get('Is_Starter', False) and player.get('Player') != '---'
        )
        build_score = sum(p.get('Score', 0) for p in valid_starters)
        if sort_mode in ('rating_desc', 'united_nations'):
            # Choose the formation with the strongest legal XI first. The
            # complete 23-player rating remains the tie-breaker below.
            current_objective = starter_boosted_total
        elif sort_mode == 'rating_asc':
            current_objective = -starter_boosted_total
        else:
            # Preserve the requested non-rating criterion (height, age, etc.).
            current_objective = build_score

        # Formation preference (back four, 2+ DMF/CMF, two CFs,
        # LMF/RMF over LWF/RWF, central AMF over LMF/RMF, primary CF
        # at SS over AMF)
        # is a tie-break only: it is compared below solely
        # when XI totals are equal and is never subtracted from the
        # objective, so it cannot overcome a higher XI total.
        current_preference_weight = (
            _formation_preference_weight(ALL_FORMATIONS.get(form_name, []))
            + _cf_primary_at_amf_weight(valid_starters)
        )

        # --- TÍNH ĐIỂM TỔNG HỢP ---
        if missing_count == 0:
            current_total_score = current_objective
        else:
            current_total_score = (
                current_objective - (missing_count * MISSING_PENALTY)
            )

        # --- TÍNH TOÁN POSITION FIDELITY ---
        current_main_pos_count = 0
        for p in valid_starters:
            assigned_pos = str(p.get('Position', '')).strip().upper()
            real_pos = str(p.get('Real_Position', '')).strip().upper()
            if assigned_pos == real_pos:
                current_main_pos_count += 1

        current_barca_count = sum(
            1 for p in squad
            if p.get('Player') != '---' and str(p.get('Data', {}).get('Club', '')) == 'FC Barcelona'
        )
        current_barca_starters = sum(
            1 for p in valid_starters
            if str(p.get('Data', {}).get('Club', '')) == 'FC Barcelona'
        )
        # --- LOGIC SO SÁNH ---
        if current_total_score > best_score + 0.01:
            best_score = current_total_score
            best_boosted_total = boosted_total
            best_main_pos_count = current_main_pos_count
            best_barca_count = current_barca_starters * 100 + current_barca_count
            best_preference_weight = current_preference_weight
            best_squad = squad
            best_formation_name = form_name
        elif abs(current_total_score - best_score) <= 0.01:
            if current_preference_weight < best_preference_weight or (
                current_preference_weight == best_preference_weight and (
                boosted_total > best_boosted_total or (
                boosted_total == best_boosted_total and (
                    current_barca_starters * 100 + current_barca_count > best_barca_count
                    or (current_barca_starters * 100 + current_barca_count == best_barca_count
                        and current_main_pos_count > best_main_pos_count)
                )
                )
                )
            ):
                best_score = current_total_score
                best_boosted_total = boosted_total
                best_main_pos_count = current_main_pos_count
                best_barca_count = current_barca_starters * 100 + current_barca_count
                best_preference_weight = current_preference_weight
                best_squad = squad
                best_formation_name = form_name

    return best_formation_name, best_squad




def render_pitch_view(squad_list, formation_name="", sort_mode='rating_desc', second_half_by_slot=None):
    """
    Vẽ sơ đồ sân bóng: SỬ DỤNG TỌA ĐỘ CỐ ĐỊNH.
    FIX: Fallback an toàn về 4-4-2 nếu không tìm thấy tọa độ, tránh vỡ hình.
    """
    import streamlit.components.v1 as components
    import re
    import math

    # --- 1. XỬ LÝ SORT MODE ---
    highlight_type = None
    is_reverse = True
    if sort_mode.startswith('rating'):
        highlight_type = 'Rating'
        is_reverse = 'asc' not in sort_mode
    elif sort_mode.startswith('height'):
        highlight_type = 'Height'
        is_reverse = 'asc' not in sort_mode
    elif sort_mode.startswith('weight'):
        highlight_type = 'Weight'
        is_reverse = 'asc' not in sort_mode
    elif sort_mode.startswith('age'):
        highlight_type = 'Age'
        is_reverse = 'asc' not in sort_mode
    elif sort_mode == 'potw_only':
        highlight_type = 'Type'
    elif sort_mode == 'ambidextrous':
        highlight_type = 'Ambidextrous'
    elif sort_mode == 'united_nations':
        highlight_type = 'Nation'
    elif '_' in sort_mode:
        highlight_type = sort_mode.rsplit('_', 1)[0].replace('_', ' ').title()
        is_reverse = 'asc' not in sort_mode

    # --- 2. TÁCH ĐÁ CHÍNH & DỰ BỊ ---
    starters = squad_list[:11]
    raw_subs = squad_list[11:]
    # Players planned to enter in the second half hide behind the starter
    # cards (tap to flip), so the bench only shows the unused substitutes:
    # 12 - 5 = 7 in Randomize Squad.
    second_half_by_slot = second_half_by_slot or {}
    second_half_names = {player.get('Player') for player in second_half_by_slot.values()}
    if second_half_names:
        raw_subs = [player for player in raw_subs if player.get('Player') not in second_half_names]

    # --- 3. SORT DỰ BỊ ---
    def get_sort_value(p, key):
        raw = p.get(key, None)
        if raw is None and isinstance(p.get('Data', None), dict):
            raw = p['Data'].get(key, None)
        try: return float(re.sub(r'[^\d.]', '', str(raw or '0')))
        except: return 0

    if highlight_type == 'Height': subs = sorted(raw_subs, key=lambda x: get_sort_value(x, 'Height'), reverse=is_reverse)
    elif highlight_type == 'Weight': subs = sorted(raw_subs, key=lambda x: get_sort_value(x, 'Weight'), reverse=is_reverse)
    elif highlight_type == 'Age': subs = sorted(raw_subs, key=lambda x: get_sort_value(x, 'Age'), reverse=is_reverse)
    elif highlight_type == 'Ambidextrous': subs = sorted(raw_subs, key=lambda x: x.get('Score', 0), reverse=True)
    elif highlight_type not in ['Type', 'Nation', None]:
        subs = sorted(raw_subs, key=lambda x: get_sort_value(x, highlight_type), reverse=is_reverse)
    else: subs = sorted(raw_subs, key=lambda x: x.get('Rating', 0), reverse=True)

    _pos_counts = {}
    for _p in starters[:11]:
        _pos_counts[str(_p.get('Position', '')).strip().upper()] = _pos_counts.get(str(_p.get('Position', '')).strip().upper(), 0) + 1
    _paired_positions = set()
    def _same_foot_pair(_players):
        _feet = [str((_pl.get('Data', {}) or {}).get('Foot', '')).strip().lower() for _pl in _players]
        return len(_feet) == 2 and _feet[0] and _feet[0] == _feet[1] and ('left' in _feet[0] or 'right' in _feet[0])
    for _pair_pos in ('CF', 'DMF', 'CMF', 'AMF'):
        _pair_players = [_p for _p in starters[:11] if str(_p.get('Position', '')).strip().upper() == _pair_pos]
        if len(_pair_players) == 2 and _same_foot_pair(_pair_players):
            _paired_positions.add(_pair_pos)
    _cb_players = [_p for _p in starters[:11] if str(_p.get('Position', '')).strip().upper() == 'CB']
    if len(_cb_players) == 3 or (len(_cb_players) == 2 and _same_foot_pair(_cb_players)):
        _paired_positions.add('CB')
    for _lp, _rp in (('LWF', 'RWF'), ('LMF', 'RMF'), ('LB', 'RB')):
        _pair_players = [_p for _p in starters[:11] if str(_p.get('Position', '')).strip().upper() in (_lp, _rp)]
        if _pos_counts.get(_lp, 0) == 1 and _pos_counts.get(_rp, 0) == 1 and _same_foot_pair(_pair_players):
            _paired_positions.update((_lp, _rp))
    # --- 4. HTML GENERATOR ---
    def create_card_html(p, top=None, left=None, is_sub=False, flip_player=None, face_only=False, weak_badge=None, flip_weak_badge=False, weak_usage=False, flip_weak_usage=False, flip_dy_px=0, mobile_top=None, mobile_left=None, flip_dy_mobile_px=0):
        full_name = p['Player'].strip()
        name_parts = full_name.split()
        display_name = name_parts[-1].upper() if len(name_parts) > 1 else full_name.upper()
        if len(display_name) > 9: display_name = display_name[:8] + "."

        pos = p['Position']
        img = p['Image'] if p['Image'] else "https://pesdb.net/assets/img/card/f0.png"

        data = p.get('Data', {})
        base_rating = int(data.get('Rating', p['Rating']) or p['Rating'])
        booster_type = _normalize_booster_type(data.get('Booster Type', 'None'))
        rating = int(p.get('Rating', base_rating) or base_rating)

        booster_badge = ""
        if booster_type != 'None' and rating > base_rating:
            # Below the position label (header row), never on top of it:
            # the badge used to sit at top-left and covered e.g. "DMF".
            booster_badge = (
                '<div style="position:absolute; top:21px; left:3px; background:#7c3aed; '
                'color:white; font-size:6px; font-weight:bold; line-height:1.4; padding:0 3px; '
                'border-radius:3px; z-index:21;">&#9889;</div>'
            )

        substitution_badge = ""
        second_half_status = p.get('Second_Half_Status')
        if flip_player is not None:
            substitution_badge = (
                '<div style="position:absolute; bottom:23px; left:50%; transform:translateX(-50%); white-space:nowrap; background:rgba(22,163,74,0.92); '
                'color:white; font-size:8px; font-weight:800; padding:1px 6px; line-height:1.35; '
                'border-radius:999px; z-index:22; box-shadow:0 2px 6px rgba(0,0,0,0.45);">H1</div>'
            )
        elif second_half_status == 'IN':
            substitution_badge = (
                '<div style="position:absolute; bottom:23px; left:50%; transform:translateX(-50%); white-space:nowrap; background:#16a34a; '
                'color:white; font-size:8px; font-weight:800; padding:1px 6px; line-height:1.35; '
                'border-radius:999px; z-index:22; box-shadow:0 2px 6px rgba(0,0,0,0.45);">H2</div>'
            )
        elif second_half_status == 'OUT':
            substitution_badge = (
                '<div style="position:absolute; bottom:23px; left:50%; transform:translateX(-50%); white-space:nowrap; background:#dc2626; '
                'color:white; font-size:8px; font-weight:800; padding:1px 6px; line-height:1.35; '
                'border-radius:999px; z-index:22; box-shadow:0 2px 6px rgba(0,0,0,0.45);">↓ H2</div>'
            )
        
        # Logic Stat Tag
        val_display = ""
        metric_label = ""
        def get_data_value(key):
            raw = p.get(key, None)
            if raw is None and isinstance(data, dict):
                raw = data.get(key, None)
            return raw

        if highlight_type == 'Height':
            raw = get_data_value('Height')
            val_display = f"{raw} cm" if raw not in [None, ''] else ''
        elif highlight_type == 'Weight':
            raw = get_data_value('Weight')
            val_display = f"{raw} kg" if raw not in [None, ''] else ''
        elif highlight_type == 'Age':
            raw = get_data_value('Age')
            val_display = f"{raw} yrs" if raw not in [None, ''] else ''
        elif highlight_type == 'Ambidextrous':
            d = data or {}
            def get_wf_num(text):
                t = str(text).strip().lower()
                if any(k in t for k in ['very high', 'regularly', '4']): return '4'
                if any(k in t for k in ['high', 'occasionally', '3']): return '3'
                if any(k in t for k in ['medium', 'rarely', '2']): return '2'
                return '1'
            u = get_wf_num(d.get('Weak Foot Usage', ''))
            a = get_wf_num(d.get('Weak Foot Accuracy', ''))
            val_display = f"🦶{u} | 🎯{a}"
            metric_label = ''
        elif highlight_type == 'Nation':
            raw = get_data_value('Nation')
            val_display = str(raw)[:3].upper() if raw not in [None, ''] else ''
            metric_label = 'Nation'
        elif highlight_type == 'Rating':
            raw = get_data_value('Rating')
            val_display = str(int(raw or p.get('Rating', 0)))
        elif highlight_type:
            raw_val = get_data_value(highlight_type)
            val_display = str(raw_val) if raw_val not in [None, ''] else ''

        ptype = str(p['Type']).upper()
        if "POTW" in ptype or "TRENDING" in ptype: accent, shadow, stat_color = "#d946ef", "rgba(217, 70, 239, 0.4)", "#e879f9"
        elif "EPIC" in ptype and "NON" not in ptype: accent, shadow, stat_color = "#fbbf24", "rgba(251, 191, 36, 0.4)", "#fbbf24"
        else: accent, shadow, stat_color = "#38bdf8", "rgba(56, 189, 248, 0.4)", "#38bdf8"

        if is_sub:
            position_css = ""
            coord_attrs = ""
            card_class = "card-sub"
        else:
            z_idx = int(top) if top else 10
            position_css = f"top: {top}%; left: {left}%; transform: translate(-50%, -50%); z-index: {z_idx};"
            # Desktop coords are the inline style; the compact mobile
            # coords ride along as data attributes and the pitch script
            # swaps them in at phone widths (see _mobile_pitch_coords).
            coord_attrs = (
                f' data-top="{top}" data-left="{left}"'
                f' data-mobile-top="{top if mobile_top is None else mobile_top}"'
                f' data-mobile-left="{left if mobile_left is None else mobile_left}"'
            )
            card_class = "card-pitch"

        # Bottom badges stack above the name bar instead of overlapping:
        # H1/H2 first, then the WF label, then the highlight metric.
        # Bench never shows the WF label, even if the sub's position
        # matches a same-foot starter pair on the pitch.
        _show_weak_badge = (not is_sub and str(pos).strip().upper() in _paired_positions) if weak_badge is None else weak_badge
        _weak_bottom = 40 if substitution_badge else 24
        _metric_bottom = 24 + (17 if substitution_badge else 0) + (17 if _show_weak_badge else 0)

        badge_html = ""
        if val_display:
            label_html = f"<span style='color:#94a3b8; margin-right:3px; font-weight:500'>{metric_label}:</span>" if metric_label else ""
            badge_html = f'<div style="position:absolute; bottom:{_metric_bottom}px; left:50%; transform:translateX(-50%); background:rgba(15,23,42,0.95); color:{stat_color}; font-size:9px; font-weight:700; padding:1px 8px; border-radius:10px; border:1px solid rgba(255,255,255,0.2); z-index:20; white-space:nowrap; display:flex; align-items:center; box-shadow:0 2px 4px rgba(0,0,0,0.5);">{label_html}<span>{val_display}</span></div>'

        if p['Player'] == "---": return f'<div class="empty-slot {card_class}" style="{position_css}"{coord_attrs}></div>'

        weak_badge_html = ""
        if _show_weak_badge:
            _foot_txt = str(data.get('Foot', '')).strip()
            _foot_short = 'L' if 'left' in _foot_txt.lower() else ('R' if 'right' in _foot_txt.lower() else '?')
            # Numeric 1-4 so the badge fits the card width (65px on phones):
            # 🎯 = Weak Foot Accuracy, 🔁 = Weak Foot Usage (frequency).
            _wf_acc_raw = str(data.get('Weak Foot Accuracy', '')).strip().lower()
            _wf_acc = (4 if 'very high' in _wf_acc_raw else
                       3 if 'high' in _wf_acc_raw else
                       2 if 'medium' in _wf_acc_raw else
                       1 if 'low' in _wf_acc_raw else '-')
            _wf_usage_raw = str(data.get('Weak Foot Usage', '')).strip().lower()
            _wf_usage = (4 if 'regularly' in _wf_usage_raw else
                         3 if 'occasionally' in _wf_usage_raw else
                         2 if 'rarely' in _wf_usage_raw else
                         1 if 'never' in _wf_usage_raw else '-')
            # Usage only shows when the pair's accuracy is tied (it is the
            # tiebreak being displayed); otherwise accuracy alone decides.
            _badge_text = f'🦶{_foot_short} 🎯{_wf_acc}' + (f' 🔁{_wf_usage}' if weak_usage else '')
            weak_badge_html = (
                f'<div style="position:absolute; bottom:{_weak_bottom}px; left:50%; transform:translateX(-50%); '
                'background:rgba(15,23,42,0.95); color:#fbbf24; font-size:9px; font-weight:700; '
                'padding:2px 6px; border-radius:8px; border:1px solid rgba(251,191,36,0.5); '
                f'z-index:23; white-space:nowrap;">{_badge_text}</div>'
            )
        face_html = f"""
            {weak_badge_html}
            {booster_badge}
            {substitution_badge}
            {badge_html}
            <div class="p-bg"></div>
            <div class="p-header"><span class="p-pos">{pos}</span><span class="p-rating" style="color: {accent}">{rating}</span></div>
            <div class="p-img-box"><img src="{img}" loading="{'eager' if (flip_player is not None or face_only) else 'lazy'}" decoding="async" onerror="this.src='https://pesdb.net/assets/img/card/f0.png'"></div>
            <div class="p-name">{display_name}</div>
        """
        if face_only:
            return f'<div class="card-face-content" style="--accent: {accent}; --shadow: {shadow};">{face_html}</div>'
        if flip_player is not None:
            back_face_html = create_card_html(flip_player, face_only=True, weak_badge=flip_weak_badge, weak_usage=flip_weak_usage)
            return f"""
        <div class="p-card {card_class} flip-card" style="{position_css}; --accent: {accent}; --shadow: {shadow}; --flip-dy: {flip_dy_px}px; --flip-dy-mobile: {flip_dy_mobile_px}px;"{coord_attrs} onpointerdown="this.closest('.pitch').classList.toggle('all-flipped')" title="Chạm để xem đội hình hiệp 2">
            <div class="flip-inner">
                <div class="flip-face flip-front"><div class="card-face-content" style="--accent: {accent}; --shadow: {shadow};">{face_html}</div></div>
                <div class="flip-face flip-back">{back_face_html}</div>
            </div>
        </div>
        """
        tap_handler = '' if is_sub else ' onpointerdown="this.closest(\'.pitch\').classList.toggle(\'all-flipped\')"'
        return f"""
        <div class="p-card {card_class}" style="{position_css}; --accent: {accent}; --shadow: {shadow};"{coord_attrs}{tap_handler}>
            {face_html}
        </div>
        """

    # =========================================================================
    # 🔥 LOGIC SẮP XẾP VỊ TRÍ - FIX LỖI TỌA ĐỘ
    # =========================================================================
    html_starters = ""
    
    # Lấy tọa độ từ mapping
    coords = ALL_FORMATION_COORDS.get(formation_name)

    # SAFE FALLBACK: generate coordinates from the starters' own positions.
    if not coords or len(coords) != 11:
        fallback_positions = [
            str(player.get('Position', 'CMF')).strip().upper()
            if str(player.get('Position', '')).strip().upper() in POSITION_LIMITS else 'CMF'
            for player in starters[:11]
        ]
        while len(fallback_positions) < 11:
            fallback_positions.append('CMF')
        coords = _generated_formation_coords(fallback_positions)
    # Copy: the SS/AMF stagger below may swap slot heights for this
    # render only; never mutate the shared formation coords.
    coords = list(coords)

    # Xếp cặp theo chân thuận:
    # - Cặp CF/DMF/CMF/AMF + LWF/RWF: đảo cánh (chân trái đứng phải, chân phải đứng trái)
    # - LMF/RMF + LB/RB: chân thuận đúng cánh (trái đứng trái, phải đứng phải)
    # Cùng chân thuận: cả hai chỉ số đều là của chân KHÔNG thuận, nên người
    # có chân thuận trội hơn (accuracy/usage thấp hơn) đứng phía dành cho
    # chân thuận theo luật của cặp (đảo cánh: chân phải đứng trái; đúng
    # cánh: chân phải đứng phải), người chân không thuận tốt hơn đứng phía
    # còn lại; bằng nhau giữ nguyên.
    def _foot_of(player):
        return str((player.get('Data', {}) or {}).get('Foot', '')).strip().lower()
    def _weak_score(player):
        data = player.get('Data', {}) or {}
        text = str(data.get('Weak Foot Accuracy', '')).strip().lower()
        for key, num in (('very high', 4), ('high', 3), ('medium', 2), ('low', 1)):
            if key in text:
                return num
        digits = ''.join(ch for ch in text if ch.isdigit())
        return int(digits) if digits else 2
    def _usage_score(player):
        # Tiebreak only, after accuracy: higher = uses the weak foot more.
        data = player.get('Data', {}) or {}
        text = str(data.get('Weak Foot Usage', '')).strip().lower()
        for key, num in (('regularly', 4), ('occasionally', 3), ('rarely', 2)):
            if key in text:
                return num
        digits = ''.join(ch for ch in text if ch.isdigit())
        return int(digits) if digits else 1
    def _pair_should_swap(_a, _b, inverted, shooting=False, cb=False):
        _fa, _fb = _foot_of(_a), _foot_of(_b)
        # Desired side for a left-footed player: right if inverted else left.
        def _wants_left(foot):
            return ('left' in foot) != inverted
        if _fa and _fb and _fa != _fb and ('left' in _fa or 'right' in _fa) and ('left' in _fb or 'right' in _fb):
            return not _wants_left(_fa)  # A currently left; swap if A wants right
        if _fa and _fa == _fb and ('left' in _fa or 'right' in _fa):
            # Accuracy first, usage only breaks an accuracy tie. Both are
            # WEAK-foot numbers: lower = more dominant preferred foot, and
            # that player takes the side the pair's rule assigns to that
            # foot (inverted: right-footed left; natural: right-footed
            # right). The better weak foot takes the other side.
            _key_a = (_weak_score(_a), _usage_score(_a))
            _key_b = (_weak_score(_b), _usage_score(_b))
            if _key_a != _key_b:
                _dominant_is_a = _key_a < _key_b
                return _dominant_is_a != _wants_left(_fa)
            # Dead tie on both weak-foot numbers: count PASSING skills,
            # except attacking pairs (LWF/RWF, CF, SS) count SHOOTING
            # skills. Passing: more takes the OTHER side (like the better
            # weak foot), leaving the pair-rule side to the weaker passer.
            # Shooting: more takes the pair-rule side, cutting inside on
            # the preferred foot, and yields the weak-foot cut-inside side
            # to the other player.
            # Passing = any skill with "pass" in its name (including Show
            # Time specials), plus Pinpoint Crossing and Outside Curler.
            # Shooting = any skill with shot/shooting/curler/finishing in
            # its name (including Show Time specials like Blitz Curler /
            # Phenomenal Finishing).
            def _skill_count(_pl):
                _skills = str((_pl.get('Data', {}) or {}).get('Skills', ''))
                _count = 0
                for _s in _skills.split(','):
                    _name = _s.strip().lower().replace('-', ' ')
                    if shooting:
                        if any(_w in _name for _w in ('shot', 'shooting', 'curler', 'finishing')):
                            _count += 1
                    elif 'pass' in _name or _name in ('pinpoint crossing', 'outside curler'):
                        _count += 1
                return _count
            if _skill_count(_a) != _skill_count(_b):
                _more_skills_is_a = _skill_count(_a) > _skill_count(_b)
                if shooting:
                    return _more_skills_is_a != _wants_left(_fa)
                return _more_skills_is_a == _wants_left(_fa)
            if cb:
                # CB only, passing skills also tied: a DMF secondary
                # position marks the better passer, then LB/RB (equal).
                # Better passer takes the other side, like passing skills.
                def _cb_pass_rank(_pl):
                    _data = _pl.get('Data', {}) or {}
                    _positions = {str(_data.get('Position', '')).strip().upper()}
                    for _p in str(_data.get('Secondary Positions', '') or '').replace(';', ',').replace('/', ',').split(','):
                        _positions.add(_p.strip().upper())
                    if 'DMF' in _positions:
                        return 2
                    if _positions & {'LB', 'RB'}:
                        return 1
                    return 0
                if _cb_pass_rank(_a) != _cb_pass_rank(_b):
                    _better_passer_is_a = _cb_pass_rank(_a) > _cb_pass_rank(_b)
                    return _better_passer_is_a == _wants_left(_fa)
        return False

    # H1 and H2 XIs are arranged independently: the second-half pair is
    # placed by the feet of the players actually on the pitch in H2 (the
    # incoming substitute plus any partner who stays on), not by the H1 pair.
    _slot_positions = [str(_p.get('Position', '')).strip().upper() for _p in starters[:11]]
    _front_players = list(starters[:11])
    _back_players = [second_half_by_slot.get(_i) or starters[_i] for _i in range(len(_slot_positions))]
    _front_badge_slots = set()
    _back_badge_slots = set()
    _front_usage_slots = set()
    _back_usage_slots = set()

    def _arrange_xi(_players, _badge_slots, _usage_slots, _adjust_coords=False):
        def _slots_of(_pos):
            return sorted(
                [_i for _i, _sp in enumerate(_slot_positions) if _sp == _pos],
                key=lambda _i: coords[_i][1])
        def _eligible_positions(_player):
            _data = _player.get('Data', {}) or {}
            _positions = {str(_data.get('Position', '')).strip().upper()}
            for _p in str(_data.get('Secondary Positions', '') or '').replace(';', ',').replace('/', ',').split(','):
                _positions.add(_p.strip().upper())
            _positions.discard('')
            if not _positions:
                _positions = {str(_player.get('Position', '')).strip().upper()}
            return _positions
        def _arrange_slots(_left, _right, _inverted, _shooting=False, _cb=False, _wing_pair=None):
            if _same_foot_pair([_players[_left], _players[_right]]):
                _badge_slots.update((_left, _right))
                if _weak_score(_players[_left]) == _weak_score(_players[_right]):
                    _usage_slots.update((_left, _right))
            if _wing_pair is not None:
                # Wing labels belong to the slot (LMF left, RMF right), so
                # a foot-logic swap also changes each player's role. Only
                # swap when BOTH can actually play the opposite wing:
                # Barcola (LWF/LMF) and Giuly (RWF/RMF), both right-footed,
                # must stay Barcola LMF / Giuly RMF instead of foot logic
                # moving Giuly left and relabelling him LMF.
                _left_pos, _right_pos = _wing_pair
                if _right_pos not in _eligible_positions(_players[_left]) or \
                        _left_pos not in _eligible_positions(_players[_right]):
                    return
            if _pair_should_swap(_players[_left], _players[_right], _inverted, _shooting, _cb):
                _players[_left], _players[_right] = _players[_right], _players[_left]
        def _arrange_triple(_slots, _inverted, _shooting=False, _cb=False):
            # Best weak foot (accuracy first, usage breaks ties) plays on a
            # side, not in the middle: only the two outer players are
            # arranged by foot like a pair (badge only when they share a
            # preferred foot); the middle player is whoever remains and
            # shows no WF label.
            _now = [_players[_i] for _i in _slots]
            _best = max(_now, key=lambda _pl: (_weak_score(_pl), _usage_score(_pl), _pl.get('Rating', 0)))
            _rest = [_pl for _pl in _now if _pl is not _best]
            # Partner on the other side: prefer the opposite preferred foot,
            # then the most dominant preferred foot (accuracy, then usage).
            def _partner_key(_pl):
                _same_foot = _foot_of(_pl) == _foot_of(_best)
                return (_same_foot, _weak_score(_pl), _usage_score(_pl))
            _partner = min(_rest, key=_partner_key)
            _middle = next(_pl for _pl in _rest if _pl is not _partner)
            for _slot, _player in zip(_slots, [_best, _middle, _partner]):
                _players[_slot] = _player
            _arrange_slots(_slots[0], _slots[2], _inverted, _shooting, _cb)
        for _pair_pos in ('CF', 'SS', 'DMF', 'CMF', 'AMF'):
            _pair_slots = _slots_of(_pair_pos)
            _shooting = _pair_pos in ('CF', 'SS')
            if len(_pair_slots) == 2:
                _arrange_slots(_pair_slots[0], _pair_slots[1], True, _shooting)
            elif len(_pair_slots) == 3 and _pair_pos != 'CF':
                _arrange_triple(_pair_slots, True, _shooting)
        for _lp, _rp, _inv in (('LWF', 'RWF', True), ('LMF', 'RMF', False), ('LB', 'RB', False)):
            _li, _ri = _slots_of(_lp), _slots_of(_rp)
            if len(_li) == 1 and len(_ri) == 1:
                _arrange_slots(_li[0], _ri[0], _inv, _lp == 'LWF', _wing_pair=(_lp, _rp))
        # A lone DMF + CMF now stand side by side in one row, so they are
        # a central pair too: arrange left/right by preferred foot with
        # the inverted rule, like a 2-DMF or 2-CMF pair. The players swap
        # sides and their DMF/CMF labels travel with them (see render).
        # Only when the slots really share a row, so a custom formation
        # with DMF/CMF dragged to different heights keeps its placement.
        _dmf_slots, _cmf_slots = _slots_of('DMF'), _slots_of('CMF')
        if len(_dmf_slots) == 1 and len(_cmf_slots) == 1:
            _left, _right = sorted((_dmf_slots[0], _cmf_slots[0]), key=lambda _i: coords[_i][1])
            if coords[_left][0] == coords[_right][0] and coords[_left][1] != coords[_right][1]:
                _arrange_slots(_left, _right, True)
        # A lone CF + SS stand side by side in one row: arrange them as
        # an attacking central pair, inverted by preferred foot (left
        # foot right, right foot left; same foot by weak-foot numbers,
        # then shooting skills). Labels travel with the players. Only
        # when the slots really share a row, so a custom formation with
        # CF/SS dragged to different heights keeps its placement.
        _cf_slots, _ss_slots = _slots_of('CF'), _slots_of('SS')
        if len(_cf_slots) == 1 and len(_ss_slots) == 1:
            _left, _right = sorted((_cf_slots[0], _ss_slots[0]), key=lambda _i: coords[_i][1])
            if coords[_left][0] == coords[_right][0] and coords[_left][1] != coords[_right][1]:
                _arrange_slots(_left, _right, True, _shooting=True)
        # 2 CF + SS + AMF: SS and AMF stand staggered (SS higher,
        # offset outward left/right at 28/72, wider than the CF pair).
        # Arrange them as an attacking central pair by preferred foot
        # (inverted: left foot right, right foot left; same foot by
        # weak-foot numbers, then shooting skills). Labels travel with
        # the players, and the slot heights swap with them so the SS
        # stays higher than the AMF on whichever side he ends up.
        # Only for the generated stagger, so a custom formation with
        # SS/AMF dragged elsewhere keeps its placement.
        _amf_slots = _slots_of('AMF')
        if len(_cf_slots) == 2 and len(_ss_slots) == 1 and len(_amf_slots) == 1:
            _ss_slot, _amf_slot = _ss_slots[0], _amf_slots[0]
            if {coords[_ss_slot], coords[_amf_slot]} == {(29, 28), (36, 72)} or \
                    {coords[_ss_slot], coords[_amf_slot]} == {(36, 28), (29, 72)}:
                _left, _right = sorted((_ss_slot, _amf_slot), key=lambda _i: coords[_i][1])
                _arrange_slots(_left, _right, True, _shooting=True)
                if _adjust_coords:
                    # Heights follow the roles, not the slots: whichever
                    # side the foot logic puts him on, the SS stands
                    # higher (30, lowered a little to clear the CFs) than the AMF (39).
                    for _slot in (_left, _right):
                        _role = str(_players[_slot].get('Position', '')).strip().upper()
                        coords[_slot] = (29 if _role == 'SS' else 36, coords[_slot][1])
        _cb_slots = _slots_of('CB')
        if len(_cb_slots) == 2:
            _arrange_slots(_cb_slots[0], _cb_slots[1], False, _cb=True)
        elif len(_cb_slots) == 3:
            _arrange_triple(_cb_slots, False, _cb=True)

    _arrange_xi(_front_players, _front_badge_slots, _front_usage_slots, _adjust_coords=True)
    _arrange_xi(_back_players, _back_badge_slots, _back_usage_slots)
    # Compact coords and height for the mobile pitch, derived from
    # the final arranged coords so foot-logic side swaps carry over.
    # Height follows the rows present instead of a fixed 780px, so
    # formations with fewer lines need far less scrolling.
    _mobile_coords, _mobile_pitch_height = _mobile_pitch_layout(coords)

    # Render với tọa độ cứng (đảm bảo đẹp). A slot flips whenever the H2
    # player there differs from the H1 player: a substitute coming on, or a
    # staying partner who shifts side in H2 to keep the pair inverted.
    for i in range(len(_slot_positions)):
        t, l = coords[i]
        _front = dict(_front_players[i])
        # Keep the player's own slot role for central pairs: a DMF/CMF
        # pair arranged by foot swaps sides, and the DMF/CMF label must
        # travel with the player. Wing labels are fixed to their natural
        # side instead (LMF/LB/LWF always left, RMF/RB/RWF always right).
        # Foot logic may only move a wing player across when he is
        # eligible for that opposite wing (see _arrange_slots), so the
        # slot label always names a position he can actually play.
        if _slot_positions[i] in ('LB', 'RB', 'LMF', 'RMF', 'LWF', 'RWF'):
            _front['Position'] = _slot_positions[i]
        else:
            _front['Position'] = _front.get('Position') or _slot_positions[i]
        _back_raw = _back_players[i]
        if _back_raw.get('Player') == _front.get('Player'):
            _flip = None
        else:
            _flip = dict(_back_raw)
            if _slot_positions[i] in ('LB', 'RB', 'LMF', 'RMF', 'LWF', 'RWF'):
                _flip['Position'] = _slot_positions[i]
            else:
                _flip['Position'] = _flip.get('Position') or _slot_positions[i]
        # SS/AMF stagger: if the H2 arrangement puts the SS on the side
        # where the AMF stood in H1 (or vice versa), shift the flipped
        # card vertically so the SS is still higher in H2. Pitch is
        # 720px tall, so 1% of height = 7.2px.
        _flip_dy_px = 0
        _flip_dy_mobile_px = 0
        if _flip is not None and _slot_positions[i] in ('SS', 'AMF') and t in (29, 36):
            _back_role = str(_flip.get('Position', '')).strip().upper()
            if _back_role in ('SS', 'AMF'):
                _desired_top = 29 if _back_role == 'SS' else 36
                _flip_dy_px = round((_desired_top - t) * 7.2)
                # Same shift on the mobile pitch, between the packed
                # SS/AMF row heights at its dynamic height.
                _role_slot = _slot_positions.index(_back_role)
                _flip_dy_mobile_px = round(
                    (_mobile_coords[_role_slot][0] - _mobile_coords[i][0])
                    * _mobile_pitch_height / 100)
        html_starters += create_card_html(
            _front, t, l, flip_player=_flip,
            weak_badge=i in _front_badge_slots,
            flip_weak_badge=i in _back_badge_slots,
            weak_usage=i in _front_usage_slots,
            flip_weak_usage=i in _back_usage_slots,
            flip_dy_px=_flip_dy_px,
            mobile_top=_mobile_coords[i][0],
            mobile_left=_mobile_coords[i][1],
            flip_dy_mobile_px=_flip_dy_mobile_px)

    # =========================================================================

    html_subs = "".join([create_card_html(p, is_sub=True) for p in subs])
    rows_desktop = math.ceil(len(subs) / 8)
    final_iframe_height = 800 + 340 + (rows_desktop * 130)

    # CSS (Đã tinh chỉnh kích thước thẻ)
    css = """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Exo+2:wght@700;800&family=Inter:wght@600;700&display=swap');
        :root { --bg-dark: #0f172a; --bg-panel: #1e293b; --pitch-line: rgba(148, 163, 184, 0.15); }
        body { margin: 0; background: transparent; font-family: 'Inter', sans-serif; overflow: hidden; }
        .container { display: flex; flex-direction: column; gap: 10px; width: 100%; margin: 0 auto; }
        /* Sân bóng đẹp hơn */
        .pitch { position: relative; width: 100%; height: 720px; background: radial-gradient(circle at 50% 50%, #172554 0%, #020617 90%); border-radius: 12px; border: 2px solid rgba(255,255,255,0.1); box-shadow: 0 20px 50px rgba(0,0,0,0.6); overflow: hidden; perspective: 1000px; }
        .pitch::before { content: ''; position: absolute; top: 0; left: 0; width: 100%; height: 100%; background-image: linear-gradient(var(--pitch-line) 1px, transparent 1px), linear-gradient(90deg, var(--pitch-line) 1px, transparent 1px); background-size: 50px 50px; opacity: 0.4; transform: perspective(600px) rotateX(25deg) scale(1.1); pointer-events: none; }
        .lines { position: absolute; width: 100%; height: 100%; top: 0; left: 0; pointer-events: none; }
        .center-circle { position: absolute; top: 50%; left: 50%; width: 130px; height: 130px; border: 2px solid rgba(255,255,255,0.2); border-radius: 50%; transform: translate(-50%, -50%); }
        .half-line { position: absolute; top: 50%; left: 0; width: 100%; height: 0; border-top: 2px solid rgba(255,255,255,0.2); }
        .box-top { position: absolute; top: -2px; left: 50%; width: 50%; height: 14%; transform: translateX(-50%); border: 2px solid rgba(255,255,255,0.2); border-top: none; background: rgba(255,255,255,0.02); }
        .box-bot { position: absolute; bottom: -2px; left: 50%; width: 50%; height: 14%; transform: translateX(-50%); border: 2px solid rgba(255,255,255,0.2); border-bottom: none; background: rgba(255,255,255,0.02); }
        .p-card { position: relative; width: 85px; height: 115px; border-radius: 6px; cursor: pointer; transition: all 0.2s cubic-bezier(0.25, 0.8, 0.25, 1); }
        .p-card:hover { transform: translate(-50%, -60%) scale(1.1) !important; z-index: 100 !important; }
        .card-pitch { position: absolute; }
        .card-sub { position: relative; margin-bottom: 5px; width: 80px; height: 110px; }
        .card-sub:hover { transform: scale(1.05) !important; }
        .flip-card { perspective: 700px; transition: transform 0.15s ease; -webkit-tap-highlight-color: transparent; touch-action: manipulation; user-select: none; -webkit-user-select: none; }
        .flip-card:hover { transform: translate(-50%, -50%) scale(1.08) !important; z-index: 100 !important; }
        .flip-card.flipped { z-index: 100 !important; }
        .pitch.all-flipped .flip-card { z-index: 100 !important; transform: translate(-50%, calc(-50% + var(--flip-dy, 0px))); }
        .pitch.all-flipped .flip-inner { transform: rotateY(180deg); }
        .pitch.all-flipped .flip-front { opacity: 0; }
        .pitch.all-flipped .flip-back { opacity: 1; }
        .flip-inner { position: relative; width: 100%; height: 100%; transition: transform 0.38s ease-out; transform-style: preserve-3d; }
        .flip-card.flipped .flip-inner { transform: rotateY(180deg); }
        .flip-face { position: absolute; top: 0; left: 0; width: 100%; height: 100%; border-radius: 6px; overflow: hidden; backface-visibility: hidden; -webkit-backface-visibility: hidden; transition: opacity 0s linear 0.19s; }
        .flip-front { opacity: 1; }
        .flip-back { transform: rotateY(180deg); opacity: 0; }
        .flip-card.flipped .flip-front { opacity: 0; }
        .flip-card.flipped .flip-back { opacity: 1; }
        .card-face-content { position: absolute; top: 0; left: 0; width: 100%; height: 100%; }
        .flip-face .p-bg { backdrop-filter: none; box-shadow: none; }
        .flip-face .p-img-box img { filter: none; transition: none; }
        .flip-face .p-rating { text-shadow: none; }
        .p-bg { position: absolute; top: 0; left: 0; width: 100%; height: 100%; background: linear-gradient(180deg, rgba(30,41,59,0.9) 0%, rgba(15,23,42,1) 100%); backdrop-filter: blur(4px); border: 1px solid rgba(255,255,255,0.15); border-bottom: 3px solid var(--accent); border-radius: 6px; box-shadow: 0 4px 15px rgba(0,0,0,0.5); }
        .p-header { position: absolute; top: 3px; left: 3px; right: 3px; display: flex; justify-content: space-between; align-items: center; z-index: 22; }
        .p-pos { font-family: 'Exo 2'; font-size: 9px; font-weight: 700; color: #fff; background: rgba(0,0,0,0.6); padding: 1px 4px; border-radius: 3px; }
        .p-rating { font-family: 'Exo 2'; font-size: 16px; font-weight: 800; line-height: 1; text-shadow: 0 2px 4px rgba(0,0,0,0.8); }
        .p-img-box { position: absolute; bottom: 20px; left: 0; width: 100%; height: 85px; z-index: 2; display: flex; justify-content: center; align-items: flex-end; overflow: hidden; border-radius: 0 0 6px 6px; }
        .p-img-box img { width: auto; height: 100%; object-fit: contain; filter: drop-shadow(0 4px 6px rgba(0,0,0,0.6)); transition: transform 0.2s; }
        .p-name { position: absolute; bottom: 0; left: 0; width: 100%; height: 20px; display: flex; align-items: center; justify-content: center; font-size: 10px; font-weight: 600; color: #fff; background: rgba(2, 6, 23, 0.95); z-index: 4; border-radius: 0 0 6px 6px; white-space: nowrap; overflow: hidden; border-top: 1px solid rgba(255,255,255,0.1); }
        .empty-slot { width: 60px; height: 60px; border-radius: 50%; border: 2px dashed rgba(255,255,255,0.2); background: rgba(0,0,0,0.2); transform: translate(-50%, -50%); display:flex; justify-content:center; align-items:center; }
        .empty-slot::after { content: '?'; color: rgba(255,255,255,0.2); font-size: 20px; font-weight: bold; }
        .bench { background: var(--bg-panel); border: 1px solid rgba(255,255,255,0.05); border-radius: 12px; padding: 15px; }
        .bench-title { color: #94a3b8; font-weight: 700; font-size: 13px; text-transform: uppercase; margin-bottom: 12px; border-bottom: 1px solid rgba(255,255,255,0.05); padding-bottom: 8px; letter-spacing: 0.5px; }
        .bench-grid { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }
        /* Mobile: cards keep their original 65x90 size on a pitch
           whose height follows the rows present (less scrolling).
           Overlap is fixed by position instead: the pitch script
           swaps in compact mobile coords packed so cards that would
           overlap horizontally sit more than one card height apart
           vertically. Bench cards keep their size. */
        @media only screen and (max-width: 600px) { .pitch { height: var(--pitch-h-mobile, 780px); } .card-pitch { width: 65px; height: 90px; } .card-sub { width: 60px; height: 85px; } .p-rating { font-size: 14px; } .p-pos { font-size: 8px; padding: 1px 3px; } .p-img-box { height: 64px; bottom: 18px; } .p-name { height: 18px; font-size: 9px; } .pitch.all-flipped .flip-card { transform: translate(-50%, calc(-50% + var(--flip-dy-mobile, 0px))); } }
    </style>
    """
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head><meta name="viewport" content="width=device-width, initial-scale=1.0">{css}</head>
    <body>
        <div class="container">
            <div class="pitch" style="--pitch-h-mobile: {_mobile_pitch_height}px">
                <div class="lines"><div class="center-circle"></div><div class="half-line"></div><div class="box-top"></div><div class="box-bot"></div></div>
                {html_starters}
            </div>
            <div class="bench"><div class="bench-title">Substitutes ({len(subs)})</div><div class="bench-grid">{html_subs}</div></div>
        </div>
        <script>
        // Phone widths use the compact mobile coords (pitch height
        // follows the rows present, packed so 65x90 cards never
        // overlap); wider screens keep the generated desktop coords
        // on the 720px pitch.
        function applyPitchCoords() {{
            var mobile = window.innerWidth <= 600;
            document.querySelectorAll('.card-pitch[data-top]').forEach(function (card) {{
                card.style.top = (mobile ? card.dataset.mobileTop : card.dataset.top) + '%';
                card.style.left = (mobile ? card.dataset.mobileLeft : card.dataset.left) + '%';
            }});
        }}
        // Fit the iframe to the actual content: the mobile pitch
        // height varies with the formation and the bench wraps to
        // more rows, while the desktop pitch is 720px, so one fixed
        // height cannot suit both.
        function fitFrame() {{
            try {{
                var h = document.querySelector('.container').scrollHeight + 12;
                if (window.frameElement) window.frameElement.style.height = h + 'px';
            }} catch (e) {{}}
        }}
        window.addEventListener('load', function () {{ applyPitchCoords(); fitFrame(); }});
        window.addEventListener('resize', function () {{ applyPitchCoords(); fitFrame(); }});
        applyPitchCoords();
        fitFrame();
        </script>
    </body>
    </html>
    """
    
    components.html(html_content, height=final_iframe_height, scrolling=False)

# ==========================================
# KẾT THÚC BƯỚC 1
# ==========================================

# ===== CẤU HÌNH TEAMS CẦN BUILD =====
target_clubs = [
    "FC Barcelona", "Madrid Chamartin B", "Munich", "Internazionale Milano", "Manchester B", "Liverpool R", 
    "Paris Saint-Germain", "Borussia Dortmund", "Bayer 04 Leverkusen", "Madrid Rosas RB", "Arsenal FC", 
    "Chelsea B", "Manchester United", "Atalanta BC", "AC Milan", "Tottenham WB", 
    "Piemonte BN", "Napoli A", "Roma GR"
]
        
# Club được miễn trừ (không bao giờ bán)
PROTECTED_CLUBS = ["FC Barcelona"]
        
target_nations = [
    "Spain", "France", "Argentina", "England", "Portugal", 
    "Brazil", "Netherlands", "Belgium", "Italy", "Germany", 
    "Uruguay", "Japan", "Czechia"
        ]
        
target_leagues = ["Spanish League", "English League", "Italian League", "Bundesliga", "Ligue 1 McDonald's", "MEIJI YASUDA J1 LEAGUE", "Trendyol Süper Lig", "Brasileirão Betano" ]


# ===== TỰ ĐỘNG CẬP NHẬT TARGET LISTS DỰA TRÊN PLAYER COUNT =====
def check_squad_requirement(team_df, remove_duplicates=False):
    """
    Kiểm tra đội hình có đủ điều kiện tối thiểu:
    - Có ít nhất 1 GK
    - Có ít nhất 2 CB
    
    Args:
        team_df: DataFrame chứa players của team
        remove_duplicates: Nếu True, loại trùng tên player (dùng cho Nation/League)
    """
    if team_df.empty:
        return False
    
    team_df_unique = team_df.copy()
    
    # Với Nation/League: loại trùng tên, giữ thẻ tốt nhất
    if remove_duplicates and 'Player' in team_df_unique.columns:
        team_df_unique = team_df_unique.sort_values(['Player', 'Rating', 'Epic_Priority'], ascending=[True, False, True])
        team_df_unique = team_df_unique.drop_duplicates(subset=['Player'], keep='first')
    
    gk_count = len(team_df_unique[team_df_unique['Position'] == 'GK'])
    cb_count = len(team_df_unique[team_df_unique['Position'] == 'CB'])
    
    return gk_count >= 1 and cb_count >= 2

def auto_update_target_lists(df):
    """
    Tự động thêm Nation/Club/League vào target lists khi đạt ngưỡng player count:
    - Nation: >= 11 players (và có ít nhất 1 GK + 2 CB)
    - Club: >= 11 players (và có ít nhất 1 GK + 2 CB)
    - League: >= 23 players (và có ít nhất 1 GK + 2 CB)
    """
    global target_clubs, target_nations, target_leagues
    
    if df.empty:
        return
    
    updated = False
    
    # Đếm số lượng players theo Nation
    for nation in df['Nation'].dropna().astype(str).unique():
        if str(nation).strip() == '':
            continue
        nation_str = str(nation).strip()
        nation_df = df[df['Nation'].astype(str) == nation_str]
        
        # Với Nation: loại trùng tên trước khi đếm
        nation_df_unique = nation_df.copy()
        if 'Player' in nation_df_unique.columns:
            nation_df_unique = nation_df_unique.sort_values(['Player', 'Rating', 'Epic_Priority'], ascending=[True, False, True])
            nation_df_unique = nation_df_unique.drop_duplicates(subset=['Player'], keep='first')
        
        # Kiểm tra số lượng và điều kiện đội hình
        if len(nation_df_unique) >= 11 and nation_str not in target_nations:
            if check_squad_requirement(nation_df_unique, remove_duplicates=False):
                target_nations.append(nation_str)
                updated = True
    
    # Đếm số lượng players theo Club
    for club in df['Club'].dropna().astype(str).unique():
        if str(club).strip() == '':
            continue
        club_str = str(club).strip()
        club_df = df[df['Club'].astype(str) == club_str]
        
        # Với Club: không loại trùng (mỗi player chỉ thuộc 1 Club)
        # Kiểm tra số lượng và điều kiện đội hình
        if len(club_df) >= 11 and club_str not in target_clubs:
            if check_squad_requirement(club_df, remove_duplicates=False):
                target_clubs.append(club_str)
                updated = True
    
    # Đếm số lượng players theo League
    for league in df['League'].dropna().astype(str).unique():
        if str(league).strip() == '':
            continue
        league_str = str(league).strip()
        league_df = df[df['League'].astype(str) == league_str]
        
        # Với League: loại trùng tên trước khi đếm
        league_df_unique = league_df.copy()
        if 'Player' in league_df_unique.columns:
            league_df_unique = league_df_unique.sort_values(['Player', 'Rating', 'Epic_Priority'], ascending=[True, False, True])
            league_df_unique = league_df_unique.drop_duplicates(subset=['Player'], keep='first')
        
        # Kiểm tra số lượng và điều kiện đội hình
        if len(league_df_unique) >= 23 and league_str not in target_leagues:
            if check_squad_requirement(league_df_unique, remove_duplicates=False):
                target_leagues.append(league_str)
                updated = True
    
    # Sort lại các list để dễ đọc
    if updated:
        target_nations.sort()
        target_clubs.sort()
        target_leagues.sort()
    
    return updated


# ==================== AUTO MAX RATING (port of eFootball.Run calculator) ====================
# Mirrors the calculator's Auto Max: manager proficiency 90, manager boosts
# Finishing/Offensive Awareness +1, card special boosters at their grade,
# and an auto-picked Normal Booster +1 only when the card has exactly one
# special booster. Build allocation is solved exactly (DP) for max precise OVR.
# Position order: GK CB LB RB DMF CMF LMF RMF AMF LWF RWF SS CF.
# Mirrored-pair asymmetries verified vs eFHUB 19 Dec 2026 (Iniesta LMF):
# Dribbling LMF110/RMF122, Tight Possession LMF73/RMF61,
# Curl 24 at LB/RB/LMF/RMF (RB verified Di Lorenzo/Arnold vs eFHUB
# 19 Dec 2026: RB Curl12 understated precise by (Curl-25)*12/1000).
# LWF/RWF tables identical.
_CALC_HEIGHT_COEF = [186, 136, 49, 49, 61, 37, 12, 12, 37, 49, 49, 62, 99]
_CALC_STAT_COEF = {
    'Offensive Awareness': [0, 14, 61, 61, 61, 98, 98, 98, 171, 159, 159, 173, 210],
    'Ball Control': [13, 27, 86, 86, 122, 171, 171, 171, 196, 159, 159, 210, 123],
    'Dribbling': [0, 14, 61, 61, 37, 98, 110, 122, 122, 159, 159, 123, 62],
    'Tight Possession': [0, 0, 37, 37, 24, 49, 73, 61, 73, 86, 86, 86, 37],
    'Low Pass': [27, 41, 61, 61, 122, 208, 135, 135, 196, 73, 73, 99, 37],
    'Lofted Pass': [40, 68, 147, 147, 122, 159, 196, 196, 159, 98, 98, 74, 12],
    'Finishing': [0, 27, 24, 24, 37, 73, 86, 86, 184, 159, 159, 284, 358],
    'Place Kicking': [0, 14, 24, 24, 12, 12, 24, 24, 12, 12, 12, 12, 12],
    'Curl': [0, 14, 24, 24, 12, 12, 24, 24, 12, 12, 12, 12, 12],
    'Heading': [0, 55, 24, 24, 61, 24, 12, 12, 24, 24, 24, 25, 62],
    'Defensive Awareness': [13, 286, 147, 147, 220, 86, 49, 49, 24, 12, 12, 0, 0],
    'Defensive Engagement': [0, 14, 24, 24, 24, 24, 24, 24, 24, 24, 24, 12, 12],
    'Tackling': [0, 191, 86, 86, 122, 86, 24, 24, 24, 12, 12, 12, 12],
    'Aggression': [0, 82, 37, 37, 98, 37, 12, 12, 12, 12, 12, 12, 12],
    'Kicking Power': [53, 27, 24, 24, 49, 73, 24, 24, 73, 61, 61, 99, 123],
    'Speed': [13, 136, 220, 220, 61, 61, 196, 196, 98, 220, 220, 86, 99],
    'Acceleration': [40, 150, 184, 184, 61, 86, 159, 159, 86, 159, 159, 99, 123],
    'Physical Contact': [80, 204, 98, 98, 122, 49, 24, 24, 24, 37, 37, 37, 86],
    'Balance': [0, 0, 24, 24, 12, 24, 61, 61, 24, 73, 73, 74, 86],
    'Jump': [133, 109, 37, 37, 37, 12, 12, 12, 12, 24, 24, 37, 62],
    'Stamina': [0, 68, 196, 196, 196, 196, 147, 147, 86, 49, 49, 49, 37],
    'Goalkeeping': [279, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    'GK Catching': [226, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    'GK Reach': [226, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    'GK Reflexes': [173, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    'GK Parrying': [173, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
}
_CALC_NORMAL_BOOSTERS = [('Accuracy', ['Low Pass', 'Lofted Pass', 'Finishing', 'Kicking Power']), ('Aerial', ['Finishing', 'Heading', 'Jump', 'Physical Contact']), ('Aerial Block', ['Heading', 'Jump', 'Physical Contact', 'Defensive Awareness']), ('Agility', ['Speed', 'Acceleration', 'Balance', 'Stamina']), ('Balancer', ['Offensive Awareness', 'Acceleration', 'Stamina', 'Defensive Awareness']), ('Ball Protection', ['Ball Control', 'Tight Possession', 'Physical Contact', 'Balance']), ('Ball-carrying', ['Dribbling', 'Tight Possession', 'Speed', 'Balance']), ('Breakthrough', ['Dribbling', 'Speed', 'Kicking Power', 'Physical Contact']), ('Counter', ['Low Pass', 'Physical Contact', 'Defensive Engagement', 'Tackling']), ('Crossing', ['Lofted Pass', 'Curl', 'Speed', 'Stamina']), ('Defending', ['Defensive Awareness', 'Tackling', 'Acceleration', 'Jump']), ('Duelling', ['Defensive Awareness', 'Tackling', 'Speed', 'Stamina']), ('Fantasista', ['Ball Control', 'Dribbling', 'Finishing', 'Balance']), ('Free-kick Taking', ['Finishing', 'Place Kicking', 'Curl', 'Kicking Power']), ('Goalkeeping', ['Goalkeeping', 'GK Catching', 'GK Parrying', 'GK Reflexes']), ('Hard Worker', ['Aggression', 'Acceleration', 'Physical Contact', 'Stamina']), ('Off the Ball', ['Offensive Awareness', 'Speed', 'Acceleration', 'Stamina']), ('Offence Creator', ['Offensive Awareness', 'Ball Control', 'Low Pass', 'Kicking Power']), ('Passing', ['Low Pass', 'Lofted Pass', 'Curl', 'Kicking Power']), ('Physicality', ['Jump', 'Physical Contact', 'Balance', 'Stamina']), ('Rebuilding', ['Low Pass', 'Defensive Awareness', 'Defensive Engagement', 'Aggression']), ('Regista', ['Tight Possession', 'Low Pass', 'Defensive Awareness', 'Tackling']), ('Saving', ['Goalkeeping', 'GK Parrying', 'GK Reflexes', 'GK Reach']), ('Shooting', ['Ball Control', 'Finishing', 'Kicking Power', 'Physical Contact']), ('Shutdown', ['Defensive Awareness', 'Tackling', 'Defensive Engagement', 'Speed']), ('Stealing', ['Acceleration', 'Physical Contact', 'Tackling', 'Aggression']), ('Strength', ['Speed', 'Kicking Power', 'Jump', 'Physical Contact']), ("Striker's Instinct", ['Offensive Awareness', 'Ball Control', 'Finishing', 'Acceleration']), ('Technique', ['Ball Control', 'Dribbling', 'Tight Possession', 'Low Pass'])]
_CALC_POS_INDEX = {'GK': 0, 'CB': 1, 'LB': 2, 'RB': 3, 'DMF': 4, 'CMF': 5, 'LMF': 6,
                   'RMF': 7, 'AMF': 8, 'LWF': 9, 'RWF': 10, 'SS': 11, 'CF': 12}
_CALC_GROUPS = {
    'Shooting': ['Finishing', 'Place Kicking', 'Curl'],
    'Passing': ['Low Pass', 'Lofted Pass'],
    'Dribbling': ['Ball Control', 'Dribbling', 'Tight Possession'],
    'Dexterity': ['Offensive Awareness', 'Acceleration', 'Balance'],
    'Lower Body Strength': ['Speed', 'Kicking Power', 'Stamina'],
    'Aerial Strength': ['Heading', 'Jump', 'Physical Contact'],
    'Defending': ['Defensive Awareness', 'Defensive Engagement', 'Tackling', 'Aggression'],
    'GK 1': ['Goalkeeping', 'Jump'],
    'GK 2': ['GK Parrying', 'GK Reach'],
    'GK 3': ['GK Catching', 'GK Reflexes'],
}
_CALC_DEFAULT_STATS = {
    'Offensive Awareness': 70, 'Ball Control': 70, 'Dribbling': 70, 'Tight Possession': 70,
    'Low Pass': 70, 'Lofted Pass': 70, 'Finishing': 70, 'Heading': 70, 'Place Kicking': 70,
    'Curl': 70, 'Defensive Awareness': 70, 'Defensive Engagement': 70, 'Tackling': 70,
    'Aggression': 70, 'Goalkeeping': 40, 'GK Catching': 40, 'GK Parrying': 40,
    'GK Reflexes': 40, 'GK Reach': 40, 'Speed': 70, 'Acceleration': 70, 'Kicking Power': 70,
    'Jump': 70, 'Physical Contact': 70, 'Balance': 70, 'Stamina': 70,
}
_CALC_SCRAPER_MAP = {
    'offensive_awareness': 'Offensive Awareness', 'ball_control': 'Ball Control',
    'dribbling': 'Dribbling', 'tight_possession': 'Tight Possession', 'low_pass': 'Low Pass',
    'lofted_pass': 'Lofted Pass', 'finishing': 'Finishing', 'set_piece_taking': 'Place Kicking',
    'curl': 'Curl', 'heading': 'Heading', 'defensive_awareness': 'Defensive Awareness',
    'tackling': 'Tackling', 'aggression': 'Aggression', 'kicking_power': 'Kicking Power',
    'speed': 'Speed', 'acceleration': 'Acceleration', 'physical_contact': 'Physical Contact',
    'balance': 'Balance', 'jumping': 'Jump', 'stamina': 'Stamina', 'gk_awareness': 'Goalkeeping',
    'gk_catching': 'GK Catching', 'gk_parrying': 'GK Parrying', 'gk_reflexes': 'GK Reflexes',
    'gk_reach': 'GK Reach', 'defensive_engagement': 'Defensive Engagement',
}
_CALC_ALL_STATS = list(_CALC_DEFAULT_STATS.keys())


def _calc_point_cost(value):
    if value <= 4:
        return 1
    if value <= 8:
        return 2
    if value <= 12:
        return 3
    if value <= 16:
        return 4
    if value <= 20:
        return 5
    return 6


def _calc_total_cost(value):
    return sum(_calc_point_cost(i) for i in range(1, value + 1))


# eFHUB-verified manager proficiency thresholds (19 Dec 2026): boost depends
# on base+progression stat value. (lo, hi): +1 if stat<=lo, +2 if lo<stat<=hi,
# +3 if stat>hi. Result capped at 99 before boosters.
_CALC_PROF_THRESHOLDS = {'85': (61, 91), '88': (56, 84), '89': (55, 83), '90': (54, 82)}


def _calc_prof_boost(value, proficiency='90'):
    if proficiency in (None, 'none', ''):
        return 0
    lo, hi = _CALC_PROF_THRESHOLDS[str(proficiency)]
    return 1 if value <= lo else 2 if value <= hi else 3


def _calc_final_stat(base, prog, fixed_boost, proficiency='90'):
    # Order (eFHUB/game): progression (cap 99) -> proficiency threshold boost
    # (capped at 99) -> fixed boosts (manager link-up +1s, boosters), cap 120.
    base_plus_prog = min(base + prog, 99)
    boosted = min(99, base_plus_prog + _calc_prof_boost(base_plus_prog, proficiency))
    return min(boosted + fixed_boost, 120)


def _calc_best_build(base_stats, position, available_points, fixed_boosts, height, weak_foot_acc, proficiency='90', min_build=None):
    """Exact max precise OVR build via DP over progression groups."""
    pos_idx = _CALC_POS_INDEX[position]
    if position == 'GK':
        group_names = ['Aerial Strength', 'GK 1', 'GK 2', 'GK 3']
    else:
        group_names = [g for g in _CALC_GROUPS if not g.startswith('GK')]

    def stat_score(stat, prog):
        final = _calc_final_stat(base_stats[stat], prog, fixed_boosts.get(stat, 0), proficiency)
        return (final - 25) * _CALC_STAT_COEF[stat][pos_idx]

    # Options per group: (cost, score, {group: value}); Jump is shared by
    # Aerial Strength and GK 1, so for GK those two form one supergroup.
    option_sets = []
    handled = set()
    for group in group_names:
        if group in handled:
            continue
        if position == 'GK' and group == 'Aerial Strength':
            options = []
            for aerial in range((min_build or {}).get('Aerial Strength', 0), 16):
                for gk1 in range((min_build or {}).get('GK 1', 0), 16):
                    score = sum(stat_score(s, aerial) for s in _CALC_GROUPS['Aerial Strength'] if s != 'Jump')
                    score += stat_score('Goalkeeping', gk1)
                    score += stat_score('Jump', aerial + gk1)
                    options.append((_calc_total_cost(aerial) + _calc_total_cost(gk1), score,
                                    {'Aerial Strength': aerial, 'GK 1': gk1}))
            option_sets.append(options)
            handled.update(['Aerial Strength', 'GK 1'])
        else:
            options = []
            for value in range((min_build or {}).get(group, 0), 16):
                score = sum(stat_score(s, value) for s in _CALC_GROUPS[group])
                options.append((_calc_total_cost(value), score, {group: value}))
            option_sets.append(options)
            handled.add(group)

    grouped_stats = {s for g in group_names for s in _CALC_GROUPS[g]}
    constant = sum(stat_score(s, 0) for s in _CALC_ALL_STATS if s not in grouped_stats)
    constant += (height - 136) * _CALC_HEIGHT_COEF[pos_idx]
    wfa_value = math.floor(59 * weak_foot_acc / 3 + 40)
    constant += (wfa_value - 25) * 4

    # dp[points_used] = (score, build dict)
    dp = {0: (constant, {})}
    for options in option_sets:
        new_dp = {}
        for used, (score, build) in dp.items():
            for cost, opt_score, opt_build in options:
                total_used = used + cost
                if total_used > available_points:
                    continue
                total_score = score + opt_score
                if total_used not in new_dp or total_score > new_dp[total_used][0]:
                    new_dp[total_used] = (total_score, {**build, **opt_build})
        dp = new_dp
    best_score, best_build = max(dp.values(), key=lambda item: item[0])
    precise = (best_score + 500) / 1000
    return precise, best_build


def _calc_precise_for_build(base_stats, position, build, fixed_boosts, height, weak_foot_acc, proficiency='90'):
    pos_idx = _CALC_POS_INDEX[position]
    prog = {}
    for group, value in build.items():
        for stat in _CALC_GROUPS.get(group, []):
            prog[stat] = prog.get(stat, 0) + int(value)
    total = 0
    finals = {}
    for stat in _CALC_ALL_STATS:
        final = _calc_final_stat(base_stats[stat], prog.get(stat, 0), fixed_boosts.get(stat, 0), proficiency)
        finals[stat] = final
        total += (final - 25) * _CALC_STAT_COEF[stat][pos_idx]
    total += (height - 136) * _CALC_HEIGHT_COEF[pos_idx]
    wfa_value = math.floor(59 * weak_foot_acc / 3 + 40)
    total += (wfa_value - 25) * 4
    precise = (total + 500) / 1000
    return precise, finals


# Single-booster POTD squad-link Highlight cards (same-nationality
# count), identified by PESDB player ID: Pedro Porro, Joaquin Seys.
# Grade alone cannot distinguish them from normal single +3 cards.
_SQUAD_LINK_SINGLE_IDS = {'105854569403412', '105855106317534'}


def compute_auto_max_rating(html, position, height=0, weak_foot_accuracy='', zero_special_boosters=False):
    """Auto Max rating from a PESDB player page, mirroring the calculator.

    Returns dict(rating, precise, build, normal_booster) or None if the page
    lacks the data needed (base stats / max level / position).

    zero_special_boosters: POTW rule (user, 2026-12-18) — the fixed
    special booster only buffs on form A/B, so baseline rating counts it
    as grade +0. Payload specials keep grade 0 (panel can raise manually
    to simulate A/B); scraped grade kept in 'scraped_grade'. Craft slot
    +1 is player-chosen and unchanged.
    """
    try:
        position = str(position or '').strip().upper()
        if position not in _CALC_POS_INDEX:
            return None
        soup = BeautifulSoup(html, 'html.parser')

        base_stats = dict(_CALC_DEFAULT_STATS)
        found = 0
        for el in soup.select('[data-stat-value]'):
            key = _CALC_SCRAPER_MAP.get(el.get('data-stat-value', ''))
            if key:
                try:
                    base_stats[key] = int(el.get_text(strip=True))
                    found += 1
                except (TypeError, ValueError):
                    pass
        if found < 20:
            return None

        max_level = 0
        level_input = soup.select_one('input[data-max-level]') or soup.select_one('#progression-max-level')
        if level_input is not None:
            try:
                max_level = int(level_input.get('value') or 0)
            except (TypeError, ValueError):
                max_level = 0
        if not max_level:
            match = re.search(r'data-max-level[^>]*value=["\']?(\d+)', html, flags=re.IGNORECASE)
            if match:
                max_level = int(match.group(1))
        if not max_level:
            return None
        available_points = max(0, (max_level - 1) * 2)

        try:
            height = int(height) if height else 188
        except (TypeError, ValueError):
            height = 188

        wfa_map = {'low': 0, 'medium': 1, 'high': 2, 'very high': 3}
        weak_foot_acc = wfa_map.get(str(weak_foot_accuracy or '').strip().lower(), 1)

        # Booster taxonomy (verified on real PESDB pages 2026-12-18):
        # - Inherent booster(s) on the card: button[data-booster-toggle=1/2]
        #   with <strong>Name +grade</strong> and <small>stat list</small>.
        #   Types: regular group (29 named, 4 stats, grade +2..+6),
        #   Total Package (all 26 stats, +3), single-stat (grade +6..+8,
        #   name is a stat name, PESDB aliases: Attacking Awareness,
        #   Jumping, Set Piece Taking, GK Awareness), and player-specific
        #   custom/themed sets (arbitrary name + exact stat list).
        # - Craftable slot: present ONLY when PESDB renders
        #   select[data-booster-select=N] (slot 2 normally, slot 1 on
        #   0-booster POTW); its options are the 29 regular boosters +1.
        #   Cards with 1 inherent booster but no selector (e.g. older
        #   Messi Fantasista) have NO craft slot. Cards with 2 inherent
        #   boosters have no craft slot either.
        _STAT_ALIASES = {'attacking awareness': 'Offensive Awareness',
                         'offensive awareness': 'Offensive Awareness',
                         'jumping': 'Jump', 'jump': 'Jump',
                         'set piece taking': 'Place Kicking',
                         'place kicking': 'Place Kicking',
                         'gk awareness': 'Goalkeeping', 'goalkeeping': 'Goalkeeping'}
        def _canon_stat(x):
            if x in _CALC_STAT_COEF:
                return x
            return _STAT_ALIASES.get(x.strip().lower())
        special_boosts = {}
        specials = []
        all_booster_defs = dict(_CALC_NORMAL_BOOSTERS)
        all_booster_defs['Total Package'] = _CALC_ALL_STATS
        for toggle in ('1', '2'):
            el = soup.select_one(f'button[data-booster-toggle="{toggle}"]')
            if el is None:
                continue
            strong = el.find('strong')
            if strong is None:
                continue
            text = strong.get_text(' ', strip=True).replace('&apos;', "'")
            grade_match = re.search(r'\+(\d+)', text)
            grade = int(grade_match.group(1)) if grade_match else 2
            name = re.sub(r'\+\d+', '', text).strip()
            small = el.find('small')
            parsed = []
            if small is not None:
                for x in small.get_text(strip=True).split(','):
                    x = re.sub(r'\+\d+', '', x).strip()
                    cx = _canon_stat(x) if x else None
                    if cx and cx not in parsed:
                        parsed.append(cx)
            _def_name = next((d for d in all_booster_defs if d.lower() == name.lower()), None)
            _single = _canon_stat(name)
            if _def_name == 'Total Package':
                _type, _name, stats = 'total', 'Total Package', parsed or list(_CALC_ALL_STATS)
            elif _single is not None and (len(parsed) <= 1):
                _type, _name, stats = 'single', _single, [_single]
            elif _def_name is not None:
                _type, _name, stats = 'regular', _def_name, parsed or list(all_booster_defs[_def_name])
            elif len(parsed) == 1:
                _type, _name, stats = 'single', parsed[0], parsed
            elif parsed:
                # Player-specific custom/themed booster: keep exact stat list
                _type, _name, stats = 'custom', name, parsed
            else:
                continue
            specials.append({'name': _name, 'grade': grade, 'scraped_grade': grade,
                             'stats': list(stats),
                             'type': _type, 'slot': int(toggle),
                             'stat': stats[0] if _type == 'single' else None})
        # Squad-Link booster detection (user rule 2026-12-20):
        # - POTD International Cup cards (title pack): the fixed booster
        #   is squad-link by same-nationality count (1-7:+1, 8-10:+2,
        #   11+:+3). This POTW differs from normal POTW form booster,
        #   so it is exempt from the POTW +0 rule.
        # - Two inherent boosters where booster 2 is a regular +3
        #   (Spain/Japan selection Show Time, Big Time Rodrigo 4+3):
        #   booster 2 is the squad-link one, booster 1 stays fixed.
        # - Single-booster squad-link Highlight cards are NOT detectable
        #   from grade alone (normal cards also carry single regular +3),
        #   so only explicit known card IDs count (Porro/Seys). Normal
        #   single +3 stays a fixed booster at scraped grade; normal
        #   POTW single +3 stays form booster (+0).
        # Baseline build/stats count squad-link grade +1 only (like
        # Total Package); peak +3 rating computed below for Top-23
        # ranking comparison in every pool.
        _title = soup.title.get_text(' ', strip=True) if soup.title else ''
        _squad_idx = None
        if 'POTD International Cup' in _title and specials:
            _squad_idx = len(specials) - 1
        elif (len(specials) >= 2 and specials[1]['type'] == 'regular'
              and specials[1]['scraped_grade'] == 3
              and specials[0]['scraped_grade'] >= 3):
            _squad_idx = 1
        elif len(specials) == 1 and not zero_special_boosters:
            _canon = soup.select_one('link[rel="canonical"]')
            _pid_match = re.search(r'-(\d+)(?:[/?#]|$)',
                                   (_canon.get('href') or '') if _canon else '')
            if _pid_match and _pid_match.group(1) in _SQUAD_LINK_SINGLE_IDS:
                _squad_idx = 0
        for _i, _sp in enumerate(specials):
            _sp['squad_link'] = (_i == _squad_idx)
            if _sp['squad_link']:
                _sp['grade'] = 1
            elif _sp['type'] == 'total' and not zero_special_boosters:
                _sp['grade'] = 1
            elif zero_special_boosters:
                _sp['grade'] = 0
            for stat in _sp['stats']:
                special_boosts[stat] = special_boosts.get(stat, 0) + _sp['grade']
        craft_slot = None
        craft_options = []
        _sel = soup.select_one('select[data-booster-select]')
        if _sel is not None:
            try:
                craft_slot = int(_sel.get('data-booster-select'))
            except (TypeError, ValueError):
                craft_slot = None
            for _opt in _sel.find_all('option'):
                _oname = re.sub(r'\+\d+', '', _opt.get_text(strip=True)).strip()
                _canon = next((n for n, _ in _CALC_NORMAL_BOOSTERS if n.lower() == _oname.lower()), None)
                if _canon and _canon not in craft_options:
                    craft_options.append(_canon)
            if not craft_options:
                craft_options = [n for n, _ in _CALC_NORMAL_BOOSTERS]

        fixed_boosts = {'Finishing': 1, 'Offensive Awareness': 1}
        for stat, value in special_boosts.items():
            fixed_boosts[stat] = fixed_boosts.get(stat, 0) + value

        candidates = [('', fixed_boosts)]
        if craft_slot is not None:
            for booster_name, booster_stats in _CALC_NORMAL_BOOSTERS:
                if booster_name not in craft_options:
                    continue
                boosted = dict(fixed_boosts)
                for stat in booster_stats:
                    boosted[stat] = boosted.get(stat, 0) + 1
                candidates.append((booster_name, boosted))

        _is_total_package_card = any(sp['type'] == 'total' for sp in specials)
        _squad_link_sp = next((sp for sp in specials if sp.get('squad_link')), None)
        best = None
        for booster_name, boosts in candidates:
            precise, build = _calc_best_build(
                base_stats, position, available_points, boosts, height, weak_foot_acc)
            if best is None or precise > best['precise']:
                best = {'rating': int(math.floor(precise)), 'precise': precise,
                        'build': build, 'normal_booster': booster_name,
                        'base_stats': base_stats, 'points': available_points,
                        'fixed_boosts': boosts, 'height': height,
                        'weak_foot_acc': weak_foot_acc, 'position': position, 'specials': specials, 'max_level': max_level, 'craft_slot': craft_slot, 'craft_options': craft_options}
        if best is not None and (_squad_link_sp is not None
                                 or (_is_total_package_card and not zero_special_boosters)):
            # Peak (+3) Auto Max for Top-23 ranking comparison only;
            # tier ratings at squad-link grade +1/+2/+3.
            _peak_stats = (list(_squad_link_sp['stats']) if _squad_link_sp is not None
                           else list(_CALC_ALL_STATS))
            _tiers = []
            for _extra in (0, 1, 2):
                _tier_best = None
                for booster_name, boosts in candidates:
                    _pb = dict(boosts)
                    for st in _peak_stats:
                        _pb[st] = _pb.get(st, 0) + _extra
                    _pp, _ = _calc_best_build(base_stats, position, available_points, _pb, height, weak_foot_acc)
                    if _tier_best is None or _pp > _tier_best:
                        _tier_best = _pp
                _tiers.append(_tier_best)
            best['peak_precise'] = _tiers[2]
            best['peak_rating'] = int(math.floor(_tiers[2]))
            best['tier_precise'] = _tiers
            best['tier_ratings'] = [int(math.floor(t)) for t in _tiers]
            best['is_total_package'] = _is_total_package_card
            best['is_squad_link'] = _squad_link_sp is not None
            if _squad_link_sp is not None:
                best['squad_link_booster'] = _squad_link_sp['name']
        if best is not None and zero_special_boosters and _squad_link_sp is None and specials:
            # Normal POTW: base build counts form booster +0; peak
            # build counts it at +3 for duplicate comparison only.
            _peak_best = None
            for booster_name, boosts in candidates:
                _pb = dict(boosts)
                for _sp in specials:
                    for st in _sp['stats']:
                        _pb[st] = _pb.get(st, 0) + 3
                _pp, _ = _calc_best_build(base_stats, position, available_points, _pb, height, weak_foot_acc)
                if _peak_best is None or _pp > _peak_best:
                    _peak_best = _pp
            best['potw_peak_precise'] = _peak_best
            best['potw_peak_rating'] = int(math.floor(_peak_best))
        return best
    except Exception:
        return None


# ==================== PESDB SCRAPER ====================
# Current PESDB player URLs use the slugged format:
# https://pesdb.net/efootball/players/marc-guehi-52902186057942
PESDB_PLAYER_URL_BASE = "https://pesdb.net/efootball/players/"
PESDB_IMAGE_URL_BASE = "https://pesdb.net/assets/img/card/"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Referer': 'https://pesdb.net/',
    'Connection': 'keep-alive',
}


def extract_pesdb_player_id(value: str) -> str:
    """Extract a PESDB numeric ID from a PESDB URL or numeric input."""
    if not value:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    match = re.search(r"[?&]id=(\d{6,})", s)
    if match:
        return match.group(1)
    match = re.search(r"(\d{6,})", s)
    return match.group(1) if match else ""


def _slugify_player_name(value: str) -> str:
    """Convert a player name to the PESDB slug format used in player URLs."""
    if not value:
        return ""
    slug = str(value).strip().lower()
    slug = slug.replace("'", "")
    slug = slug.replace("’", "")
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


def _fetch_efootballdb_player_name(player_id: str) -> str:
    """Resolve a player name from an eFootballDB profile page using the player ID."""
    if not player_id:
        return ""

    url = f"https://www.efootballdb.com/fr/players/profile?id={player_id}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, 'html.parser')

        title = soup.title.get_text(' ', strip=True) if soup.title else ""
        if " - Report" in title:
            return title.replace(" - Report", "").strip()

        meta = soup.find("meta", attrs={"property": "og:title"})
        if meta and meta.get("content"):
            meta_title = str(meta.get("content", "")).strip()
            if meta_title and " - " in meta_title:
                return meta_title.split(" - ", 1)[0].strip()

        for label in soup.find_all(['h1', 'h2', 'title']):
            text = re.sub(r'\s+', ' ', label.get_text(' ', strip=True))
            if text and len(text) > 2 and 'eFootball DB' not in text:
                if 'Report' in text:
                    return text.replace('Report', '').strip(' - ')
                if 'Players' in text and '/' in text:
                    candidate = text.split('/')[-1].strip()
                    if candidate and 'Players' not in candidate:
                        return candidate
        return ""
    except Exception:
        return ""


def _build_pesdb_player_url(value: str) -> str:
    """Normalize PESDB input while respecting the new slug-based URL format.

    Supported:
    - Full PESDB URLs are used as-is.
    - EFHUB or eFootballDB profile URLs resolve via the numeric ID and player name.
    - Short numeric IDs are rejected unless we can resolve a real name, because PESDB
      now requires the player-name slug in the URL path.
    """
    if not value:
        return ""

    text = str(value).strip()
    if not text:
        return ""

    lowered = text.lower()
    if "pesdb.net" in lowered:
        if "/players/" in lowered or "/efootball/?id=" in lowered or "?id=" in lowered:
            return text

    player_id = extract_pesdb_player_id(text)
    if not player_id:
        return text

    if "efhub.com" in lowered or "efootballdb.com" in lowered:
        player_name = _fetch_efootballdb_player_name(player_id)
        if player_name:
            slug = _slugify_player_name(player_name)
            if slug:
                return f"{PESDB_PLAYER_URL_BASE}{slug}-{player_id}"
        return ""

    if text.isdigit():
        return ""

    return text


def make_pesdb_player_image_url(player_id: str) -> str:
    """Build the PESDB image URL from the player-page ID.

    Actual PESDB format examples:
    - https://pesdb.net/efootball/players/morita-hidemasa-106799999082154
    - image: https://pesdb.net/assets/img/card/f106799999082154.png
    The card image uses the same numeric ID with an f prefix.
    """
    if not player_id:
        return ""

    pid = str(player_id).strip()
    if not pid:
        return ""

    image_id = pid
    if image_id.startswith('f'):
        image_id = image_id[1:]
    elif image_id.startswith('https://'):
        m = re.search(r'(\d{12,})', image_id)
        if m:
            image_id = m.group(1)
    if not re.fullmatch(r'\d{12,}', image_id):
        return ""

    return f"{PESDB_IMAGE_URL_BASE}f{image_id}.png"


def _find_section_rows(soup, section_names):
    """Return rows belonging to the target section by scanning headings first."""
    names = [str(name).strip().lower() for name in section_names if str(name).strip()]
    if not names:
        return soup.find_all('tr')

    checked = set()
    for tag in soup.find_all(['h1', 'h2', 'h3', 'h4', 'th', 'div', 'span', 'p']):
        text = re.sub(r'\s+', ' ', tag.get_text(' ', strip=True))
        if not text:
            continue
        lowered = text.lower()
        if any(name in lowered for name in names):
            parent = tag.find_parent(['table', 'section', 'div', 'tbody'])
            if parent:
                rows = parent.find_all('tr')
                if rows:
                    return rows
            row = tag.find_parent('tr')
            if row:
                siblings = row.find_next_siblings('tr')
                if siblings:
                    return [row] + list(siblings)
            checked.add(id(tag))

    return soup.find_all('tr')


def _extract_field_from_rows(soup, label_name, section_names=None):
    """Extract a field value either from table rows or from dt/dd definition lists used by PESDB."""
    target = re.sub(r'\s+', ' ', str(label_name or '')).strip().lower()

    def matches_label(key_text):
        key_norm = re.sub(r'\s+', ' ', key_text or '').strip().lower()
        return key_norm == target or target in key_norm

    def in_target_section(tag):
        if not section_names:
            return True
        parent = tag.find_parent(['section', 'div', 'article', 'table', 'tbody'])
        if not parent:
            return True
        parent_text = re.sub(r'\s+', ' ', parent.get_text(' ', strip=True)).lower()
        return any(name in parent_text for name in [str(n).strip().lower() for n in section_names if str(n).strip()])

    rows = _find_section_rows(soup, section_names or ['player details']) if section_names else soup.find_all('tr')
    for row in rows:
        cells = row.find_all(['th', 'td'])
        if len(cells) < 2:
            continue
        key_text = re.sub(r'\s+', ' ', cells[0].get_text(' ', strip=True))
        value_text = re.sub(r'\s+', ' ', cells[1].get_text(' ', strip=True))
        if not key_text or not value_text:
            continue
        if matches_label(key_text) and in_target_section(row):
            return value_text

    for label in soup.select('dt'):
        key_text = re.sub(r'\s+', ' ', label.get_text(' ', strip=True))
        if not matches_label(key_text):
            continue
        if not in_target_section(label):
            continue
        value_node = label.find_next_sibling('dd')
        if value_node:
            value_text = re.sub(r'\s+', ' ', value_node.get_text(' ', strip=True))
            if value_text:
                return value_text
        next_node = label.find_next(['dd', 'span', 'div', 'p'])
        if next_node:
            value_text = re.sub(r'\s+', ' ', next_node.get_text(' ', strip=True))
            if value_text and value_text.lower() != key_text.lower():
                return value_text

    return ""


def _clean_numeric_field(raw_value):
    """Return only the numeric portion for measure fields like '65 kg' or '176 cm'."""
    if raw_value is None:
        return ""

    text = str(raw_value).strip()
    if not text:
        return ""

    match = re.search(r'(\d+(?:[.,]\d+)?)', text)
    if not match:
        return text

    return match.group(1).replace(',', '.')


def _extract_definition_pairs(soup):
    """Collect key/value pairs from semantic term/definition markup used by PESDB."""
    pairs = {}

    # First, cover direct term/definition markup such as <term> ... </term><definition>...</definition>
    for term_tag in soup.select('term, dt, .term, .key, th'):
        key_text = re.sub(r'\s+', ' ', term_tag.get_text(' ', strip=True)).strip()
        if not key_text:
            continue

        value_text = ""
        for sibling in term_tag.next_siblings:
            if isinstance(sibling, str):
                candidate = re.sub(r'\s+', ' ', sibling).strip()
                if candidate and candidate.lower() != key_text.lower():
                    value_text = candidate
                    break
                continue
            if getattr(sibling, 'name', None) in {'definition', 'dd', 'td', 'div', 'span', 'strong', 'p'}:
                candidate = re.sub(r'\s+', ' ', sibling.get_text(' ', strip=True)).strip()
                if candidate and candidate.lower() != key_text.lower():
                    value_text = candidate
                    break

        if value_text:
            pairs[key_text.lower()] = value_text
            continue

        # Fallback for surrounding wrappers where the definition appears as a sibling element.
        parent = term_tag.parent
        if parent:
            for child in parent.find_all(['definition', 'dd', 'td', 'span', 'strong', 'p', 'div']):
                if child is term_tag:
                    continue
                if child in list(parent.children):
                    pass
                # Keep only direct entries that appear after this term within the same parent.
                if not child.find_all(recursive=False):
                    candidate = re.sub(r'\s+', ' ', child.get_text(' ', strip=True)).strip()
                    if candidate and candidate.lower() != key_text.lower():
                        value_text = candidate
                        break

        if value_text:
            pairs[key_text.lower()] = value_text

    # Also cover non-HTML semantic containers that still present as term + definition wrappers.
    for label in soup.select('term, dt, .term, .key'):
        key_text = re.sub(r'\s+', ' ', label.get_text(' ', strip=True)).strip()
        if not key_text:
            continue
        target = label.find_next(['definition', 'dd', 'span', 'strong', 'p', 'div'])
        if target:
            value_text = re.sub(r'\s+', ' ', target.get_text(' ', strip=True)).strip()
            if value_text and value_text.lower() != key_text.lower():
                pairs[key_text.lower()] = value_text

    return pairs


def _build_fetch_error_debug(resp=None, exc=None, url: str = '', final_url: str = '') -> str:
    """Summarize the real network error so the UI can show a useful debug message."""
    details = []
    if resp is not None:
        status = getattr(resp, 'status_code', None)
        if status is not None:
            details.append(f'HTTP {status}')
        headers = getattr(resp, 'headers', {}) or {}
        server = headers.get('server', '')
        if server:
            details.append(f'server={server}')
        cf_ray = headers.get('cf-ray', '')
        if cf_ray:
            details.append(f'cf-ray={cf_ray}')
        cf_cache = headers.get('cf-cache-status', '')
        if cf_cache:
            details.append(f'cf-cache={cf_cache}')
        body = getattr(resp, 'text', '') or ''
        clean = re.sub(r'\s+', ' ', body)[:220]
        if clean:
            details.append(f'body={clean}')
    if exc is not None:
        details.append(f'error={type(exc).__name__}: {exc}')
    if url:
        details.append(f'url={url}')
    if final_url:
        details.append(f'final_url={final_url}')
    return ' | '.join(details) if details else 'Unknown error'


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_pesdb_raw_html(url: str, max_retries: int = 3) -> str:
    """Fetch a PESDB player page and return the HTML for the PESDB-only scraper."""
    if not url or not str(url).startswith('http'):
        raise ValueError('Invalid PESDB player URL')

    last_error = 'Unknown error'
    for attempt in range(max_retries):
        try:
            resp = requests.get(
                str(url).strip(),
                headers={
                    **HEADERS,
                    'Referer': 'https://pesdb.net/',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.9',
                },
                allow_redirects=True,
                timeout=20,
            )
            resp.raise_for_status()
            html = resp.text or ''
            if len(html) < 200:
                raise ValueError(f'HTML too short: {len(html)} chars')
            lower_html = html.lower()
            if 'page not found' in lower_html or 'not found' in lower_html and 'pesdb' in lower_html:
                raise ValueError('PESDB player page not found')
            if 'player' in lower_html or 'overall' in lower_html or 'nationality' in lower_html or 'position' in lower_html:
                return html
            raise ValueError(f'Page does not look like a PESDB player page: {resp.url}')
        except Exception as exc:
            last_error = _build_fetch_error_debug(resp=resp if 'resp' in locals() else None, exc=exc, url=str(url).strip(), final_url=str(url).strip())
            if attempt < max_retries - 1:
                time.sleep(1 + attempt)
                continue
            raise RuntimeError(f'Failed to fetch PESDB: {last_error}') from exc

    return ""


def _extract_featured_pack_from_player_html(html: str):
    """Return (featured_id, pack_name) for this card's own Featured Pack, or ('','')."""
    if not html:
        return '', ''
    m = re.search(r'"featuredId"\s*:\s*(\d+)\s*,\s*"featuredName"\s*:\s*"((?:[^"\\]|\\.)*)"', html)
    if m:
        try:
            name = bytes(m.group(2), 'utf-8').decode('unicode_escape')
        except Exception:
            name = m.group(2)
        return m.group(1), name
    m = re.search(r'Featured Pack</span>\s*<a href="[^"]*[?&]featured=(\d+)"[^>]*>([^<]+)</a>', html)
    if m:
        import html as _html
        return m.group(1), _html.unescape(m.group(2)).strip()
    return '', ''


def _extract_pack_player_links(html: str):
    """All distinct player-page links on a PESDB pack / featured listing page."""
    found = []
    for href in re.findall(r'href=["\']([^"\']*/efootball/players/[^"\']+)["\']', html or ''):
        if not re.search(r'-\d+(?:[?#].*)?$', href):
            continue
        full = href if href.startswith('http') else 'https://pesdb.net' + href
        full = full.split('?')[0].split('#')[0]
        if full not in found:
            found.append(full)
    return found

def extract_player_skills(player_url: str) -> str:
    """Extract the literal skill chips from the Player Skills section only."""
    try:
        if not player_url or not str(player_url).startswith('http'):
            return ""

        html = fetch_pesdb_raw_html(player_url)
        soup = BeautifulSoup(html, 'html.parser')
        skills = []

        heading = None
        for tag in soup.find_all(['h2', 'h3', 'h4']):
            text = re.sub(r'\s+', ' ', tag.get_text(' ', strip=True)).strip()
            if text and 'player skills' in text.lower():
                heading = tag
                break

        if heading:
            target_container = heading.find_parent(['section', 'div', 'article', 'main'])
            if target_container:
                for selector in ['.skill-chips', '.skills', '.player-skills', '.skill-list', '[class*="skill"]']:
                    for chip in target_container.select(selector):
                        for item in chip.select('span, li, a'):
                            value = re.sub(r'\s+', ' ', item.get_text(' ', strip=True)).strip()
                            if value and value.lower() not in {'player skills', 'skills'}:
                                skills.append(value)

            if not skills:
                for sib in heading.next_siblings:
                    if getattr(sib, 'name', None) in {'div', 'section', 'article', 'ul', 'ol'}:
                        for item in sib.select('span, li, a'):
                            value = re.sub(r'\s+', ' ', item.get_text(' ', strip=True)).strip()
                            if value and value.lower() not in {'player skills', 'skills'}:
                                skills.append(value)
                        if skills:
                            break

        # Strong fallback: only include chip-like values when they belong specifically to the Player Skills area.
        if not skills:
            for chip in soup.select('.skill-chips span, .skill-chip, .skills span, .player-skills span, .skill-list span'):
                value = re.sub(r'\s+', ' ', chip.get_text(' ', strip=True)).strip()
                if value and value.lower() not in {'player skills', 'skills'}:
                    skills.append(value)

        deduped = []
        seen = set()
        for skill in skills:
            clean = re.sub(r'\s+', ' ', skill).strip()
            if not clean:
                continue
            key = clean.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(clean)

        if not deduped:
            return ""

        return ', '.join(deduped)
    except Exception:
        return ""


def extract_card_type_from_html(soup) -> str:
    """Read the literal Card Type field from the Player Details section only."""
    value = _extract_field_from_rows(soup, 'Card Type', ['player details'])
    if value:
        return normalize_player_type(value)

    for selector in ['.card-type', '.player-card__type', '.player-type', '.player-card-label']:
        el = soup.select_one(selector)
        if el:
            text = re.sub(r'\s+', ' ', el.get_text(' ', strip=True))
            if text:
                return normalize_player_type(text)

    return 'NON-EPIC'


def extract_max_level_rating(player_url: str, card_type: str = None, base_html: str = None) -> int:
    """Read the rating values directly from the player details block without fetching max-level pages."""
    try:
        html = base_html or fetch_pesdb_raw_html(player_url)
        soup = BeautifulSoup(html, 'html.parser')

        for label in ['Max Overall', 'Maximum Overall', 'Overall Rating', 'OVR']:
            value = _extract_field_from_rows(soup, label, ['player details'])
            if value:
                numbers = re.findall(r'\d{2,3}', value)
                if numbers:
                    return int(numbers[-1])

        text = re.sub(r'\s+', ' ', soup.get_text(' ', strip=True))
        for pattern in [r'(?:Max Overall|Maximum Overall|MAX)\s*[:\-]?\s*(\d{2,3})', r'(?:Overall Rating|OVR)\s*[:\-]?\s*(\d{2,3})']:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                return int(match.group(1))

        return 0
    except Exception:
        return 0


def extract_secondary_positions(soup, main_position):
    """Read the literal Secondary Positions field; do not guess from pitch class names."""
    if str(main_position).strip().upper() == 'GK':
        return ""

    def normalize_secondary_list(raw_value):
        if not raw_value:
            return ""
        parts = re.split(r'[,/|]+', str(raw_value))
        cleaned = []
        seen = set()
        main_upper = str(main_position).strip().upper()
        valid_positions = set(EFConstants.POSITIONS)
        for part in parts:
            token = re.sub(r'\s+', ' ', part).strip()
            if not token:
                continue
            token_upper = token.upper()
            if token_upper not in valid_positions:
                continue
            if token_upper == main_upper:
                continue
            if token_upper not in seen:
                seen.add(token_upper)
                cleaned.append(token)
        return ', '.join(cleaned)

    full_positions = []
    for zone in soup.select('.position-pitch-zone.is-full'):
        position_class = next(
            (class_name for class_name in zone.get('class', [])
             if class_name.startswith('position-pitch-')
             and class_name != 'position-pitch-zone'),
            ''
        )
        if position_class:
            full_positions.append(position_class.removeprefix('position-pitch-').upper())
    if full_positions:
        result = normalize_secondary_list(', '.join(full_positions))
        if result:
            return result

    pitch = soup.select_one('.position-pitch[aria-label]')
    if pitch:
        aria_label = pitch.get('aria-label', '')
        full_match = re.search(
            r'Full Familiarity:\s*(.*?)(?:\.\s*Partial Familiarity:|$)',
            aria_label,
            flags=re.IGNORECASE,
        )
        if full_match:
            result = normalize_secondary_list(full_match.group(1))
            if result:
                return result

    value = _extract_field_from_rows(soup, 'Secondary Positions', ['player details', 'positions'])
    if value:
        result = normalize_secondary_list(value)
        if result:
            return result

    for label in soup.select('dt'):
        key_text = re.sub(r'\s+', ' ', label.get_text(' ', strip=True)).strip().lower()
        if 'secondary positions' in key_text:
            next_node = label.find_next_sibling('dd')
            if next_node:
                value = re.sub(r'\s+', ' ', next_node.get_text(' ', strip=True)).strip()
                result = normalize_secondary_list(value)
                if result:
                    return result
            raw = re.sub(r'\s+', ' ', label.parent.get_text(' ', strip=True)).strip()
            if 'secondary positions' in raw.lower():
                val = raw.split('Secondary Positions', 1)[1].strip()
                result = normalize_secondary_list(val)
                if result:
                    return result

    return ""


# ==================== eFHUB FALLBACK (PESDB missing) ====================
# Public player page only (https://efhub.com/players/<id>); never /api/.
# Parses the server-rendered text + embedded JSON keys, then rebuilds a
# PESDB-shaped HTML page so Add (Python) and Calculator (React scraper)
# consume identical data/logic.
_EFHUB_STAT_NAMES = {
    'Attacking Awareness': 'Offensive Awareness', 'Offensive Awareness': 'Offensive Awareness',
    'Ball Control': 'Ball Control', 'Dribbling': 'Dribbling',
    'Tight Possession': 'Tight Possession', 'Low Pass': 'Low Pass',
    'Lofted Pass': 'Lofted Pass', 'Finishing': 'Finishing', 'Heading': 'Heading',
    'Set Piece Taking': 'Place Kicking', 'Place Kicking': 'Place Kicking',
    'Curl': 'Curl', 'Defensive Awareness': 'Defensive Awareness',
    'Defensive Engagement': 'Defensive Engagement', 'Tackling': 'Tackling',
    'Aggression': 'Aggression', 'GK Awareness': 'Goalkeeping', 'Goalkeeping': 'Goalkeeping',
    'GK Catching': 'GK Catching', 'GK Parrying': 'GK Parrying',
    'GK Reflexes': 'GK Reflexes', 'GK Reach': 'GK Reach', 'Speed': 'Speed',
    'Acceleration': 'Acceleration', 'Kicking Power': 'Kicking Power',
    'Jumping': 'Jump', 'Jump': 'Jump', 'Physical Contact': 'Physical Contact',
    'Balance': 'Balance', 'Stamina': 'Stamina',
}
_EFHUB_SKILLS = [
    'Scissors Feint', 'Double Touch', 'Flip Flap', 'Marseille Turn', 'Sombrero',
    'Cut Behind & Turn', 'Heel Trick', 'Sole Control', 'Chop Turn', 'Heading',
    'Long Range Shooting', 'Knuckle Shot', 'Dipping Shot', 'Rising Shot',
    'Acrobatic Finishing', 'Heel Trick', 'First-time Shot', 'One-touch Pass',
    'Weighted Pass', 'Pinpoint Crossing', 'Outside Curler', 'Rabona',
    'Low Lofted Pass', 'Long Throw', 'GK Long Throw', 'GK High Punt', 'GK Low Punt',
    'Penalty Specialist', 'GK Penalty Saver', 'Man Marking', 'Track Back',
    'Interception', 'Acrobatic Clearance', 'Captaincy', 'Super-sub', 'Super Sub',
    'Fighting Spirit', 'Through Passing', 'Long-Range Curler', 'Chip Shot Control',
    'Blocker', 'Sliding Tackle', 'Aerial Superiority', 'Low Screamer',
    'Blitz Curler', 'Phenomenal Finishing', 'Momentum Dribbling', 'Edged Crossing',
    'Game-changing Pass', 'Visionary Pass', 'Phenomenal Pass', 'Fortress', 'Willpower',
]
_EFHUB_STYLES = [
    'Goal Poacher', 'Dummy Runner', 'Fox in the Box', 'Target Man', 'Deep-lying Forward',
    'Hole Player', 'Creative Playmaker', 'Classic No. 10', 'Prolific Winger', 'Roaming Flank',
    'Cross Specialist', 'Box-to-Box', 'Orchestrator', 'Anchor Man', 'Destroyer',
    'Build Up', 'Extra Frontman', 'Offensive Full-back', 'Attacking Full-back',
    'Defensive Full-back', 'Full-back Finisher', 'Offensive Goalkeeper', 'Defensive Goalkeeper',
    'Inverted Winger', 'Trickster', 'Target Man',
]
_EFHUB_NATIONS = ['England','France','Spain','Argentina','Portugal','Brazil','Netherlands',
    'Belgium','Italy','Germany','Uruguay','Japan','Czechia','Croatia','Denmark','Norway',
    'Sweden','Poland','Austria','Switzerland','Turkey','Türkiye','Morocco','Senegal',
    'Nigeria','Cameroon','Ghana','Korea Republic','South Korea','United States','Mexico',
    'Colombia','Chile','Peru','Ecuador','Paraguay','Wales','Scotland','Ireland','Serbia',
    'Ukraine','Hungary','Romania','Greece','Russia','Egypt','Algeria','Mali','Ivory Coast']

@st.cache_data(ttl=86400, show_spinner=False)
def fetch_efhub_raw_html(player_id: str) -> str:
    resp = requests.get(f"https://efhub.com/players/{player_id}",
                        headers={**HEADERS, 'Referer': 'https://efhub.com/'}, timeout=25)
    resp.raise_for_status()
    if len(resp.text) < 500:
        raise ValueError('eFHUB page too short')
    return resp.text

def _efhub_embedded_int(html, keys):
    for key in keys:
        for pat in (rf'"{key}"\s*:\s*(\d{{1,3}})', rf"'{key}'\s*:\s*(\d{{1,3}})",
                    rf'{key}\s*[:=]\s*(\d{{1,3}})'):
            m = re.search(pat, html)
            if m and 1 <= int(m.group(1)) <= 60:
                return int(m.group(1))
    return 0

def parse_efhub_player(html: str, player_id: str) -> dict:
    soup = BeautifulSoup(html, 'html.parser')
    unesc = html.replace('\\"', '"')
    text = re.sub(r'\s+', ' ', soup.get_text(' ', strip=True))
    title = soup.title.get_text(' ', strip=True) if soup.title else ''
    name = ''
    m = re.match(r'(.+?)\s*[—\-–]\s*\d+\s*OVR', title)
    if m:
        name = m.group(1).strip()
    base_ovr = 0
    m = re.search(r'(\d{2,3})\s*OVR', title)
    if m:
        base_ovr = int(m.group(1))
    position = ''
    m = re.search(r'\b(\d{2,3})\s+(GK|CB|LB|RB|DMF|CMF|LMF|RMF|AMF|LWF|RWF|SS|CF)\b', text)
    if m:
        position = m.group(2)
        if not base_ovr:
            base_ovr = int(m.group(1))
    def _field(label, pattern=r'(\d+)'):
        mm = re.search(label + r'\s*,?\s*' + pattern, text, flags=re.IGNORECASE)
        return mm.group(1) if mm else ''
    stats = {}
    for label, canon in _EFHUB_STAT_NAMES.items():
        mm = re.search(re.escape(label) + r'\s*,?\s*(\d{2,3})\b', text)
        if mm and canon not in stats:
            stats[canon] = int(mm.group(1))
    # Club/league from image alt text; nation from known list in page text
    alts = [str(img.get('alt', '')).strip() for img in soup.find_all('img')]
    club = league = ''
    for alt in alts:
        if not alt or alt.lower() in {'country', 'player card'} or 'player card' in alt.lower():
            continue
        if 'league' in alt.lower() or 'liga' in alt.lower() or 'süper' in alt.lower():
            league = league or alt
        elif not club:
            club = alt
    _teams = [t for t in re.findall(r'"team"\s*:\s*"([^"]+)"', unesc)
              if not t.endswith('...') and t.lower() not in {'team', 'league'}]
    _leagues = [t for t in re.findall(r'"league"\s*:\s*"([^"]+)"', unesc)
                if len(t) > 7 and not t.endswith('...')]
    if _teams:
        club = _teams[0]
    if _leagues:
        league = _leagues[0]
    club = '' if 'logo' in club.lower() or 'efhub' in club.lower() else club
    _cid = re.search(r'"countryId"\s*:\s*(\d+)', unesc)
    nation = {204: 'England'}.get(int(_cid.group(1)), '') if _cid else ''
    if not nation:
        nation = next((n for n in _EFHUB_NATIONS if re.search(r'\b' + re.escape(n) + r'\b', text)), '')
    style = next((s for s in _EFHUB_STYLES if s.lower() in text.lower()), '')
    secondary = ''
    if style:
        for _m in re.finditer(re.escape(style), text, flags=re.IGNORECASE):
            tail = text[_m.end():_m.end() + 40]
            found = re.findall(r'\b(GK|CB|LB|RB|DMF|CMF|LMF|RMF|AMF|LWF|RWF|SS|CF)\b', tail)
            cand = ', '.join(dict.fromkeys(p for p in found if p != position))
            if cand:
                secondary = cand
                break
    skills = []
    for span in soup.select('span.truncate'):
        val = span.get_text(' ', strip=True)
        if val in _EFHUB_SKILLS and val != 'Heading' and val not in skills:
            skills.append(val)
    if not skills:
        for skill in _EFHUB_SKILLS:
            if skill != 'Heading' and f'"{skill}"' in unesc and skill not in skills:
                skills.append(skill)
    # Boosters: known names with +grade in embedded data/text
    boosters = []
    booster_defs = dict(_CALC_NORMAL_BOOSTERS)
    for bname, bstats in booster_defs.items():
        mm = re.search(re.escape(bname) + r'\s*\+(\d)', html)
        if mm:
            boosters.append({'name': bname, 'grade': int(mm.group(1)), 'stats': bstats})
    if re.search(r'Total Package\s*\+(\d)', html):
        boosters.append({'name': 'Total Package',
                         'grade': int(re.search(r'Total Package\s*\+(\d)', html).group(1)),
                         'stats': list(_CALC_ALL_STATS)})
    max_level = _efhub_embedded_int(unesc, ['maxLevel', 'max_level', 'maximumLevel',
                                           'levelCap', 'maxLv', 'level_max'])
    if not max_level:
        mm = re.search(r'(?:Max Level|Maximum Level|Level Cap)\D{0,12}(\d{1,2})', text, flags=re.IGNORECASE)
        if mm:
            max_level = int(mm.group(1))
    card_type = 'NON-EPIC'
    lowered = title.lower()
    if 'potw' in lowered or 'trending' in lowered:
        card_type = 'POTW'
    elif 'big time' in lowered or 'epic' in lowered or 'legendary' in lowered:
        card_type = 'EPIC'
    return {
        'id': player_id, 'name': name, 'base_ovr': base_ovr, 'position': position,
        'secondary': secondary, 'style': style, 'club': club, 'league': league,
        'nation': nation, 'height': _field('Height'), 'weight': _field('Weight'),
        'age': _field('Age'), 'foot': _field('Foot', r'(Right|Left)'),
        'weak_usage': _field('Weak Foot Usage', r'(Almost Never|Rarely|Occasionally|Regularly)'),
        'weak_accuracy': _field('Weak Foot Accuracy', r'(Very High|High|Medium|Low)'),
        'form': _field('Form', r'(Unwavering|Standard|Inconsistent)'),
        'injury': _field('Injury Resistance', r'(High|Medium|Low)'),
        'stats': stats, 'skills': skills, 'boosters': boosters[:2],
        'max_level': max_level, 'card_type': card_type,
    }

def efhub_to_pesdb_html(p: dict) -> str:
    """Rebuild a PESDB-shaped page so Python + React scrapers share logic."""
    import html as _html
    esc = lambda v: _html.escape(str(v or ''))
    stat_key = {v: k for k, v in _CALC_SCRAPER_MAP.items()}
    stat_spans = ''.join(
        f'<span data-stat-value="{stat_key[s]}">{v}</span>'
        for s, v in p['stats'].items() if s in stat_key)
    booster_html = ''
    for i, b in enumerate(p['boosters'], start=1):
        booster_html += (f'<button data-booster-toggle="{i}"><strong>{esc(b["name"])} '
                         f'+{b["grade"]}</strong><small>{esc(", ".join(b["stats"]))}</small></button>')
    craft_html = ''
    if not p['boosters'] and (p['max_level'] or 0) > 1:
        # No inherent booster on eFHUB: standard/highlight cards carry a
        # craft slot on PESDB; expose it so Auto Max can pick +1.
        options = ''.join(f'<option>{esc(n)} +1</option>' for n, _ in _CALC_NORMAL_BOOSTERS)
        craft_html = f'<select data-booster-select="1">{options}</select>'
    skills_html = ''.join(f'<span>{esc(s)}</span>' for s in p['skills'])
    rows = ''.join(f'<tr><th>{k}</th><td>{esc(v)}</td></tr>' for k, v in [
        ('Player Name', p['name']), ('Team Name', p['club']), ('League', p['league']),
        ('Nationality', p['nation']), ('Height', p['height']), ('Weight', p['weight']),
        ('Age', p['age']), ('Stronger Foot', p['foot']),
        ('Weak Foot Usage', p['weak_usage']), ('Weak Foot Accuracy', p['weak_accuracy']),
        ('Form', p['form']), ('Injury Resistance', p['injury']),
        ('Position', p['position']), ('Secondary Positions', p['secondary']),
        ('Card Type', p['card_type']), ('Max Overall', p['base_ovr']),
    ] if v)
    return (f'<html><head><title>{esc(p["name"])} - eFootball Player | pesdb.net</title>'
            f'<link rel="canonical" href="https://pesdb.net/efootball/players/x-{p["id"]}"></head><body>'
            f'<h1>{esc(p["name"])}</h1><section><h2>Player Details</h2><table>{rows}</table></section>'
            f'{stat_spans}<input data-max-level value="{p["max_level"]}">'
            f'{booster_html}{craft_html}'
            f'<section><h2>Player Skills</h2><div class="skill-chips">{skills_html}</div></section>'
            f'</body></html>')

def fetch_efhub_fallback_html(player_id: str) -> str:
    if not player_id:
        return ''
    parsed = parse_efhub_player(fetch_efhub_raw_html(player_id), player_id)
    if len(parsed['stats']) < 20 or not parsed['name']:
        return ''
    return efhub_to_pesdb_html(parsed)


def extract_full_player_info(player_url: str) -> dict:
    """Primary extraction: PESDB first, eFHUB fallback when PESDB lacks the card."""
    default_info = {
        'Player': '',
        'Rating': 0,
        'Position': '',
        'Nation': '',
        'Club': '',
        'League': '',
        'Skills': '',
        'Region': '',
        'Height': '',
        'Weight': '',
        'Age': '',
        'Foot': '',
        'Weak Foot Usage': '',
        'Weak Foot Accuracy': '',
        'Form': '',
        'Injury Resistance': '',
        'Player_Type': 'NON-EPIC',
    }

    try:
        normalized = str(player_url or '').strip()
        if not normalized:
            return default_info

        pesdb_url = _build_pesdb_player_url(normalized)
        _player_id = extract_pesdb_player_id(normalized) or extract_pesdb_player_id(pesdb_url)
        _efhub_source = False
        if not pesdb_url or not str(pesdb_url).startswith('http'):
            if not _player_id:
                return default_info
            pesdb_url = f"{PESDB_PLAYER_URL_BASE}player-{_player_id}"

        try:
            try:
                html = fetch_pesdb_raw_html(pesdb_url)
            except Exception:
                # PESDB chưa có thẻ này -> lấy base stats/info từ eFHUB
                html = fetch_efhub_fallback_html(_player_id)
                if not html:
                    raise
                _efhub_source = True
            soup = BeautifulSoup(html, 'html.parser')
            info = default_info.copy()

            field_mapping = {
                'player name': 'Player',
                'team name': 'Club',
                'club': 'Club',
                'league': 'League',
                'nationality': 'Nation',
                'nation': 'Nation',
                'region': 'Region',
                'height': 'Height',
                'weight': 'Weight',
                'age': 'Age',
                'foot': 'Foot',
                'stronger foot': 'Foot',
                'weak foot usage': 'Weak Foot Usage',
                'weak foot accuracy': 'Weak Foot Accuracy',
                'form': 'Form',
                'injury resistance': 'Injury Resistance',
                'position': 'Position',
                'primary position': 'Position',
                'secondary positions': 'Secondary Positions',
                'card type': 'Card Type',
                'overall rating': 'Rating',
                'max overall': 'Max Overall',
            }

            detail_rows = _find_section_rows(soup, ['player details'])
            for row in detail_rows:
                cells = row.find_all(['th', 'td'])
                if len(cells) < 2:
                    continue
                key = re.sub(r'\s+', ' ', cells[0].get_text(' ', strip=True))
                value = re.sub(r'\s+', ' ', cells[1].get_text(' ', strip=True))
                if not key or not value:
                    continue
                normalized_key = key.lower().strip()
                mapped_key = field_mapping.get(normalized_key, '')
                if mapped_key:
                    if mapped_key in {'Height', 'Weight', 'Age'}:
                        info[mapped_key] = _clean_numeric_field(value)
                    elif mapped_key == 'Card Type':
                        info['Player_Type'] = normalize_player_type(value)
                    elif mapped_key == 'Rating':
                        match = re.search(r'(\d{2,3})', value)
                        if match:
                            info['Rating'] = int(match.group(1))
                    elif mapped_key == 'Max Overall':
                        match = re.search(r'(\d{2,3})', value)
                        if match:
                            info['Rating'] = int(match.group(1))
                    else:
                        info[mapped_key] = value

                if normalized_key == 'position':
                    info['Position'] = value

            definition_pairs = _extract_definition_pairs(soup)
            for key, value in definition_pairs.items():
                normalized_key = key.strip().lower()
                mapped_key = field_mapping.get(normalized_key, '')
                if mapped_key:
                    if mapped_key in {'Height', 'Weight', 'Age'}:
                        info[mapped_key] = _clean_numeric_field(value)
                    elif mapped_key == 'Card Type':
                        info['Player_Type'] = normalize_player_type(value)
                    elif mapped_key == 'Rating':
                        match = re.search(r'(\d{2,3})', value)
                        if match:
                            info['Rating'] = int(match.group(1))
                    elif mapped_key == 'Max Overall':
                        match = re.search(r'(\d{2,3})', value)
                        if match:
                            info['Rating'] = int(match.group(1))
                    else:
                        info[mapped_key] = value

                if normalized_key == 'position' or normalized_key == 'primary position':
                    info['Position'] = value
                if normalized_key == 'secondary positions':
                    info['Secondary Positions'] = value
                if normalized_key == 'stronger foot':
                    info['Foot'] = value

            info['Secondary Positions'] = extract_secondary_positions(soup, info.get('Position', ''))
            if _efhub_source:
                _chips = [c.get_text(' ', strip=True) for c in soup.select('.skill-chips span')]
                info['Skills'] = ', '.join(dict.fromkeys(c for c in _chips if c))
                info['Source'] = 'eFHUB'
            else:
                info['Skills'] = extract_player_skills(pesdb_url)
            info['Player_Type'] = normalize_player_type(extract_card_type_from_html(soup))
            info['Rating'] = extract_max_level_rating(pesdb_url, card_type=info.get('Player_Type'), base_html=html) or info.get('Rating', 0)
            _is_potw = normalize_player_type(info.get('Player_Type', '')) == 'POTW'
            _auto_max = compute_auto_max_rating(
                html, info.get('Position', ''), height=info.get('Height', ''),
                weak_foot_accuracy=info.get('Weak Foot Accuracy', ''),
                zero_special_boosters=_is_potw)
            if _is_potw and not (_auto_max and _auto_max.get('is_squad_link')):
                info['POTW Booster Zeroed'] = True
            if _auto_max:
                info['Auto Max Rating'] = _auto_max['rating']
                info['Auto Max Precise'] = _auto_max['precise']
                info['Auto Max Build'] = ' · '.join(
                    f"{_g} {_v}" for _g, _v in _auto_max['build'].items() if _v)
                info['Auto Max Booster'] = _auto_max['normal_booster']
                info['Auto Max Payload'] = _auto_max
                if _auto_max.get('potw_peak_rating'):
                    info['POTW Peak Rating'] = _auto_max['potw_peak_rating']
                    info['POTW Peak Precise'] = _auto_max.get('potw_peak_precise')
                if _auto_max.get('is_total_package') or _auto_max.get('is_squad_link'):
                    info['Total Package'] = bool(_auto_max.get('is_total_package'))
                    info['Squad Link'] = bool(_auto_max.get('is_squad_link'))
                    info['Auto Max Peak Rating'] = _auto_max.get('peak_rating')
                    info['Auto Max Peak Precise'] = _auto_max.get('peak_precise')
                    if _auto_max.get('is_squad_link'):
                        _tiers = _auto_max.get('tier_ratings') or []
                        info['Booster Type'] = 'National'
                        if len(_tiers) == 3:
                            info['Booster Rating 1-7'] = _tiers[0]
                            info['Booster Rating 8-10'] = _tiers[1]
                            info['Booster Rating 11-23'] = _tiers[2]

            if info.get('Player') or info.get('Rating') or info.get('Club') or info.get('League'):
                return info
            return default_info
        except Exception as exc:
            default_info['_debug_error'] = f'{type(exc).__name__}: {exc}'
            return default_info
    except Exception as exc:
        default_info['_debug_error'] = f'{type(exc).__name__}: {exc}'
        return default_info



def initialize_session_state():
    defaults = {
        'manual_reload_triggered': False,
        'current_tab': 'overview',
        'checkbox_reset_counter': 0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# --- MAIN APP ---
def main():
    initialize_session_state()
    inject_modern_ui_theme()

    # Điều hướng chờ (vd Calculator -> Add): áp trước khi radio menu tạo
    _pending_nav = st.session_state.pop('pending_nav', None)
    if _pending_nav == 'add':
        st.session_state['main_menu_radio'] = "👥 Manage Players"
        st.session_state['sub_menu_radio'] = "Add Player"

    with st.sidebar:
        st.header("⚙️ Controls")
    
        # 1. Nút tải lại dữ liệu (Giữ nguyên)
        if st.button("🔄 Reload data", use_container_width=True):
            st.cache_data.clear()
            st.cache_resource.clear()
            st.session_state.manual_reload_triggered = True
            st.rerun()


        st.divider()
    
        # 3. Menu điều hướng
        main_menu = st.radio(
            "📑 Navigation",
            ["📊 Overview", "👥 Manage Players", "📈 Phân tích Stats", "🎮 Manage Skills", "🧮 Build Calculator"],
            index=0, key="main_menu_radio"
        )

        # Điều hướng chi tiết
        if main_menu == "📊 Overview":
            st.session_state.current_tab = "overview"

        elif main_menu == "👥 Manage Players":
            sub_menu = st.radio(
                "⚽ Player",
                ["Player List", "Squad", "Add Player"],
                index=0, key="sub_menu_radio"
            )
            if sub_menu == "Player List":
                st.session_state.current_tab = "players"
            elif sub_menu == "Squad":
                st.session_state.current_tab = "squad"
            elif sub_menu == "Add Player":
                st.session_state.current_tab = "add"
            else:
                st.session_state.current_tab = "players"

        elif main_menu == "📈 Phân tích Stats":
            st.session_state.current_tab = "analysis"

        elif main_menu == "🎮 Manage Skills":
            st.session_state.current_tab = "skills"

        elif main_menu == "🧮 Build Calculator":
            st.session_state.current_tab = "calculator"


        # Tools removed

        st.divider()
        st.caption(f"☁️ Google Sheets • Max Squad: {MAX_SQUAD_SIZE}")

        # === DEBUG MODE ===
        st.divider()
        if st.checkbox("🐛 Debug Mode"):
            st.caption("**Session State:**")
            st.write({
                'current_tab': st.session_state.current_tab,
                'checkbox_reset_counter': st.session_state.get('checkbox_reset_counter', 0)
            })

    with st.spinner("⏳ Loading data from Google Sheets..."):
        df = load_data_from_gsheet()
    
    # Nếu không có dữ liệu thì dừng sớm để tránh KeyError ở các bước sau
    if df.empty:
        st.error("⚠️ Player data not found in Google Sheets. Please check `spreadsheet_id` or sheet.")
        return

    # Tự động cập nhật target lists dựa trên player count
    auto_update_target_lists(df)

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
    
    # Tạo map cho 3 nhóm
    club_top_map = build_top23_map(df, 'Club')
    league_top_map = build_top23_map(df, 'League')
    nation_top_map = build_top23_map(df, 'Nation')
    
    # Hàm tra cứu nhanh
    def fast_rank(value, idx, mapping):
        return mapping.get((str(value), idx), None)
    
    if df.empty:
        st.error("No player data available!")
        return

    current_tab = st.session_state.current_tab

    # render_app_hero() dọc được xóa - dead code
    # if SHOW_APP_HERO and current_tab == 'overview':
    #     render_app_hero(df)

    # Đảm bảo dòng 'if' này thẳng hàng với các dòng code khác trong hàm main()
    if current_tab == 'overview':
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

    elif current_tab == 'players':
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

    elif current_tab == 'analysis':
        st.header("📈 Phân tích Stats")
        _adf = df.copy()
        for _s in _F_STAT_ORDER:
            _c = f'F {_s}'
            _adf[_c] = pd.to_numeric(_adf[_c], errors='coerce') if _c in _adf.columns else pd.NA
        _adf = _adf[_adf[[f'F {_s}' for _s in _F_STAT_ORDER]].notna().any(axis=1)]
        if _adf.empty:
            st.warning("Chưa có chỉ số F đã lưu.")
        else:
            _groups = {
                'Tấn công': _F_STAT_ORDER[:10],
                'Phòng ngự': _F_STAT_ORDER[10:19],
                'Thể chất': _F_STAT_ORDER[19:],
            }
            _fine = {
                'Tốc độ': ['Speed','Acceleration'],
                'Dứt điểm': ['Finishing','Heading','Place Kicking','Curl','Kicking Power'],
                'Chuyền': ['Low Pass','Lofted Pass'],
                'Rê bóng': ['Offensive Awareness','Ball Control','Dribbling','Tight Possession','Balance'],
                'Phòng ngự': ['Defensive Awareness','Defensive Engagement','Tackling','Aggression'],
                'Thể lực': ['Jump','Physical Contact','Stamina'],
                'Thủ môn': ['Goalkeeping','GK Catching','GK Parrying','GK Reflexes','GK Reach'],
            }
            def _gmean(frame, stats):
                return frame[[f'F {_x}' for _x in stats]].mean().mean()
            def _radar(series):
                # series: list of (label, [values per fine group], color)
                import math as _m
                _labels=list(_fine); _n=len(_labels); _cx=_cy=150; _R=105
                def _pt(i,v):
                    _a=-_m.pi/2+2*_m.pi*i/_n; _r=_R*max(0,min(100,v))/100
                    return f"{_cx+_r*_m.cos(_a):.1f},{_cy+_r*_m.sin(_a):.1f}"
                _svg=[f"<svg viewBox='0 0 300 300' style='width:100%;max-width:340px;display:block;margin:auto'>"]
                for _ring in (25,50,75,100):
                    _svg.append(f"<polygon points='{' '.join(_pt(i,_ring) for i in range(_n))}' fill='none' stroke='#334155' stroke-width='1'/>")
                for i,_lab in enumerate(_labels):
                    _x,_y=_pt(i,118).split(',')
                    _svg.append(f"<text x='{_x}' y='{_y}' fill='#cbd5e1' font-size='11' text-anchor='middle'>{_lab}</text>")
                for _lab,_vals,_col in series:
                    _svg.append(f"<polygon points='{' '.join(_pt(i,v) for i,v in enumerate(_vals))}' fill='{_col}33' stroke='{_col}' stroke-width='2'/>")
                _svg.append("</svg>")
                _legend=' · '.join(f"<span style='color:{c}'>■</span> {l}" for l,_,c in series)
                st.markdown(''.join(_svg)+f"<div style='text-align:center;font-size:13px'>{_legend}</div>",unsafe_allow_html=True)
            def _pct_rows(frame, items):
                _rows=[]
                for _name,_stats in items:
                    _v=frame[[f'F {_x}' for _x in _stats]].stack().dropna()
                    if _v.empty: continue
                    _row={'Nhóm/Chỉ số':_name,'TB':round(_v.mean(),1)}
                    for _q in (10,25,50,75,90):
                        _row[f'P{_q}']=round(_v.quantile(_q/100),1)
                    _rows.append(_row)
                return _rows
            def _bar(label, value, ref=None, suffix=''):
                _v = 0 if pd.isna(value) else float(value)
                _pct = max(0, min(100, _v))
                _color = '#00e5e5' if _v >= 90 else '#3dff2e' if _v >= 80 else '#ffd21f' if _v >= 70 else '#ff2b2b'
                _delta = ''
                if ref is not None and pd.notna(ref):
                    _d = _v - float(ref)
                    _delta = f" <span style='color:{'#3dff2e' if _d>=0 else '#ff2b2b'}'>{_d:+.1f}</span>"
                st.markdown(
                    f"<div style='display:flex;align-items:center;gap:8px;margin:3px 0'>"
                    f"<div style='flex:0 0 42%;font-size:13px'>{label}</div>"
                    f"<div style='flex:1;background:#1e293b;border-radius:6px;height:10px;overflow:hidden'>"
                    f"<div style='width:{_pct}%;height:100%;background:{_color}'></div></div>"
                    f"<div style='flex:0 0 74px;text-align:right;font-size:13px'><b>{_v:.1f}{suffix}</b>{_delta}</div></div>",
                    unsafe_allow_html=True)
            _section = st.radio(
                "Mục phân tích",
                ["👤 Cầu thủ", "💎 Ngọc ẩn", "🔁 Cầu thủ tương tự", "🏟️ Hồ sơ đội hình", "📐 Chuẩn theo vị trí", "🌟 Cầu thủ dị biệt", "📊 Phân bổ"],
                horizontal=True, label_visibility="collapsed", key="analysis_section")

            if _section.startswith("👤"):
                def _pct_rank(series, value):
                    _v = series.dropna()
                    if _v.empty or pd.isna(value): return float('nan')
                    return ((_v < value).sum() + 0.5*(_v == value).sum()) / len(_v) * 100
                _sorted = _adf.sort_values('Rating', ascending=False)
                _opts = list(_sorted.index)
                _sel_idx = st.selectbox(
                    "Cầu thủ", _opts, key="analysis_player",
                    format_func=lambda i: f"{_adf.at[i,'Player']} · {_adf.at[i,'Position']} · {_adf.at[i,'Rating']} · {_adf.at[i,'Club'] if 'Club' in _adf.columns else ''}")
                _pl = _adf.loc[_sel_idx]
                _pos = str(_pl['Position'])
                _same = _adf[_adf['Position'].astype(str) == _pos]
                _n90 = int((_pl[[f'F {_x}' for _x in _F_STAT_ORDER]] >= 90).sum())
                st.markdown(f"### {_pl['Player']} · {_pos} · Rating {_pl['Rating']}")
                st.caption(f"So với {len(_same)} cầu thủ cùng vị trí {_pos} và {len(_adf)} cầu thủ toàn kho · { _n90} stat 90+ · Phân vị 90 = hơn khoảng 90% nhóm so sánh (top 10%)")
                # Radar: player vs position average by group
                _pl_groups = [_pl[[f'F {_x}' for _x in _stats]].mean() for _stats in _fine.values()]
                _pos_groups = [_gmean(_same, _stats) for _stats in _fine.values()]
                _radar([(_pl['Player'], _pl_groups, '#00e5e5'),
                        (f'TB {_pos}', _pos_groups, '#f59e0b')])
                # Group percentile bars
                st.markdown("**Phân vị theo nhóm — so với cùng vị trí / toàn kho**")
                _grow = []
                for (_g, _stats), _gv in zip(_fine.items(), _pl_groups):
                    _same_scores = _same[[f'F {_x}' for _x in _stats]].mean(axis=1)
                    _all_scores = _adf[[f'F {_x}' for _x in _stats]].mean(axis=1)
                    _pp, _pa = _pct_rank(_same_scores, _gv), _pct_rank(_all_scores, _gv)
                    _grow.append({'Nhóm': _g, 'Điểm TB': round(_gv,1),
                                  f'Phân vị {_pos}': round(_pp), 'Phân vị toàn kho': round(_pa)})
                    _bar(f"{_g} · kho { _pa:.0f}", _pp)
                st.dataframe(pd.DataFrame(_grow), use_container_width=True, hide_index=True)
                # Per-stat table + strengths/weaknesses
                _srows = []
                for _st in _F_STAT_ORDER:
                    _val = _pl[f'F {_st}']
                    _srows.append({'Chỉ số': _st, 'Giá trị': None if pd.isna(_val) else int(_val),
                                   f'Phân vị {_pos}': round(_pct_rank(_same[f'F {_st}'], _val)),
                                   'Phân vị toàn kho': round(_pct_rank(_adf[f'F {_st}'], _val)),
                                   f'TB {_pos}': round(_same[f'F {_st}'].mean(),1),
                                   'Chênh TB vị trí': round(_val - _same[f'F {_st}'].mean(),1) if pd.notna(_val) else None})
                _sdf = pd.DataFrame(_srows)
                _relevant = _sdf if _pos == 'GK' else _sdf[~_sdf['Chỉ số'].isin(_fine['Thủ môn'])]
                _pc = f'Phân vị {_pos}'
                _strong = _relevant.nlargest(5, _pc)
                _weak = _relevant.nsmallest(5, _pc)
                _c1, _c2 = st.columns(2)
                with _c1:
                    st.markdown("**💪 Điểm mạnh** (phân vị vị trí cao nhất)")
                    for _, _r in _strong.iterrows():
                        _bar(f"{_r['Chỉ số']} {_r['Giá trị']}", _r[_pc])
                with _c2:
                    st.markdown("**⚠️ Điểm yếu** (phân vị vị trí thấp nhất)")
                    for _, _r in _weak.iterrows():
                        _bar(f"{_r['Chỉ số']} {_r['Giá trị']}", _r[_pc])
                st.markdown("**Phân vị từng chỉ số**")
                st.dataframe(_sdf, use_container_width=True, hide_index=True)


            elif _section.startswith(("💎", "🔁")):
                _key_stats = {
                    'GK': ['Goalkeeping','GK Catching','GK Parrying','GK Reflexes','GK Reach','Jump'],
                    'CB': ['Defensive Awareness','Defensive Engagement','Tackling','Speed','Jump','Physical Contact','Heading'],
                    'LB': ['Defensive Awareness','Tackling','Speed','Acceleration','Stamina','Low Pass','Lofted Pass'],
                    'RB': ['Defensive Awareness','Tackling','Speed','Acceleration','Stamina','Low Pass','Lofted Pass'],
                    'DMF': ['Defensive Awareness','Tackling','Low Pass','Ball Control','Physical Contact','Stamina'],
                    'CMF': ['Low Pass','Lofted Pass','Ball Control','Tight Possession','Dribbling','Stamina'],
                    'AMF': ['Offensive Awareness','Ball Control','Dribbling','Tight Possession','Low Pass','Finishing'],
                    'LMF': ['Speed','Acceleration','Dribbling','Low Pass','Lofted Pass','Stamina'],
                    'RMF': ['Speed','Acceleration','Dribbling','Low Pass','Lofted Pass','Stamina'],
                    'LWF': ['Offensive Awareness','Finishing','Speed','Acceleration','Dribbling','Ball Control'],
                    'RWF': ['Offensive Awareness','Finishing','Speed','Acceleration','Dribbling','Ball Control'],
                    'SS': ['Offensive Awareness','Finishing','Ball Control','Dribbling','Tight Possession','Speed'],
                    'CF': ['Offensive Awareness','Finishing','Speed','Acceleration','Heading','Physical Contact','Kicking Power'],
                }
                def _pct_rank2(series, value):
                    _v = series.dropna()
                    if _v.empty or pd.isna(value): return float('nan')
                    return ((_v < value).sum() + 0.5*(_v == value).sum()) / len(_v) * 100

                def _player_detail(_idx, _compare_idx=None):
                    _pl = _adf.loc[_idx]; _pos = str(_pl['Position'])
                    _same = _adf[_adf['Position'].astype(str) == _pos]
                    _n90 = int((_pl[[f'F {_x}' for _x in _F_STAT_ORDER]] >= 90).sum())
                    _n80 = int((_pl[[f'F {_x}' for _x in _F_STAT_ORDER]] >= 80).sum())
                    st.markdown(f"#### 📋 {_pl['Player']} · {_pos} · Rating {_pl['Rating']}")
                    st.caption(f"{_pl.get('Club','')} · {_n90} stat 90+ · {_n80} stat 80+ · phân vị so với {len(_same)} cầu thủ {_pos} và {len(_adf)} toàn kho")
                    _radar([(_pl['Player'], [_pl[[f'F {_x}' for _x in _st]].mean() for _st in _fine.values()], '#00e5e5'),
                            (f'TB {_pos}', [_gmean(_same, _st) for _st in _fine.values()], '#f59e0b')])
                    _cmp = _adf.loc[_compare_idx] if _compare_idx is not None else None
                    # Visual stat bars like Build Calculator (PESDB colours),
                    # grouped ATTACKING / DEFENDING / ATHLETICISM.
                    import html as _html
                    def _scolor(_v):
                        return ('#00e5e5' if _v >= 90 else '#3dff2e' if _v >= 80
                                else '#ffd21f' if _v >= 70 else '#ff2b2b')
                    _en_groups = [('ATTACKING', _F_STAT_ORDER[:10]),
                                  ('DEFENDING', _F_STAT_ORDER[10:19]),
                                  ('ATHLETICISM', _F_STAT_ORDER[19:])]
                    _css = ("<style>"
                            ".efstat-wrap{background:#0d1626;border:1px solid #1e293b;border-radius:12px;"
                            "padding:10px 12px;margin:6px 0 12px}"
                            ".efstat-grid{display:grid;grid-template-columns:1fr;gap:2px 18px}"
                            "@media(min-width:700px){.efstat-grid{grid-template-columns:1fr 1fr}}"
                            ".efstat-row{display:flex;align-items:center;gap:8px;padding:3px 0;min-width:0}"
                            ".efstat-name{flex:0 0 38%;font-size:12.5px;color:#e2e8f0;white-space:nowrap;"
                            "overflow:hidden;text-overflow:ellipsis}"
                            ".efstat-track{flex:1;height:9px;background:#1e293b;border-radius:5px;overflow:hidden;min-width:40px}"
                            ".efstat-fill{height:100%;border-radius:5px}"
                            ".efstat-badge{flex:0 0 34px;text-align:center;font-size:13px;font-weight:800;"
                            "color:#0b1120;border-radius:6px;padding:1px 0}"
                            ".efstat-pct{flex:0 0 86px;font-size:10.5px;color:#94a3b8;text-align:right;line-height:1.25}"
                            ".efstat-head{display:flex;align-items:center;gap:8px;margin:10px 0 4px}"
                            ".efstat-head:first-child{margin-top:2px}"
                            ".efstat-head b{font-size:12px;letter-spacing:1.5px;color:#f59e0b}"
                            ".efstat-head span{font-size:11px;color:#94a3b8}"
                            ".efstat-head hr{flex:1;border:none;border-top:1px solid #1e293b;margin:0}"
                            "</style>")
                    _parts = [_css, "<div class='efstat-wrap'>"]
                    for _g, _stats in _en_groups:
                        _gvals = [float(_pl[f'F {_x}']) for _x in _stats if pd.notna(_pl[f'F {_x}'])]
                        _gavg = sum(_gvals) / len(_gvals) if _gvals else 0
                        _parts.append(
                            f"<div class='efstat-head'><b>{_g}</b>"
                            f"<span>TB {_gavg:.0f}</span><hr></div>"
                            "<div class='efstat-grid'>")
                        for _st in _stats:
                            _val = _pl[f'F {_st}']
                            if pd.isna(_val):
                                continue
                            _v = int(_val)
                            _col = _scolor(_v)
                            _pp = _pct_rank2(_same[f'F {_st}'], _val)
                            _pa = _pct_rank2(_adf[f'F {_st}'], _val)
                            _pct_txt = f"P{_pp:.0f} {_pos} · kho P{_pa:.0f}"
                            if _cmp is not None and pd.notna(_cmp[f'F {_st}']):
                                _cv = int(_cmp[f'F {_st}'])
                                _d = _v - _cv
                                _dcol = '#3dff2e' if _d > 0 else '#ff2b2b' if _d < 0 else '#94a3b8'
                                _pct_txt += (f"<br><span style='color:{_dcol}'>"
                                             f"{_d:+d}</span> vs {_cv}")
                            _parts.append(
                                "<div class='efstat-row'>"
                                f"<div class='efstat-name' title='{_html.escape(_st)}'>{_html.escape(_st)}</div>"
                                "<div class='efstat-track'>"
                                f"<div class='efstat-fill' style='width:{max(0, min(100, _v))}%;background:{_col}'></div></div>"
                                f"<div class='efstat-badge' style='background:{_col}'>{_v}</div>"
                                f"<div class='efstat-pct'>{_pct_txt}</div>"
                                "</div>")
                        _parts.append("</div>")
                    _parts.append("</div>")
                    st.markdown(''.join(_parts), unsafe_allow_html=True)
                if _section.startswith("💎"):
                    st.caption("Rating thấp so với cùng vị trí nhưng chỉ số quan trọng của vị trí ở phân vị cao — điểm ngọc ẩn = phân vị chỉ số chính − phân vị rating.")
                    _pos_filter = st.selectbox("Vị trí", ['Tất cả'] + [x for x in _key_stats if x in set(_adf['Position'].astype(str))], key="gem_pos")
                    _rows = []
                    for _idx, _r in _adf.iterrows():
                        _pos = str(_r['Position'])
                        if _pos_filter != 'Tất cả' and _pos != _pos_filter: continue
                        _same = _adf[_adf['Position'].astype(str) == _pos]
                        if len(_same) < 5: continue
                        _stats = [x for x in _key_stats.get(_pos, []) if f'F {x}' in _adf.columns]
                        if not _stats: continue
                        _pcts = [_pct_rank2(_same[f'F {x}'], _r[f'F {x}']) for x in _stats]
                        _key_pct = sum(_pcts) / len(_pcts)
                        _rating_pct = _pct_rank2(pd.to_numeric(_same['Rating'], errors='coerce'), pd.to_numeric(_r['Rating'], errors='coerce'))
                        _score = _key_pct - _rating_pct
                        if _key_pct < 70 or _score <= 0: continue
                        _best = sorted(zip(_stats, _pcts), key=lambda x: -x[1])[:3]
                        _rows.append({'_idx': _idx, 'Cầu thủ': _r['Player'], 'Vị trí': _pos, 'Rating': _r['Rating'],
                                      'Club': _r.get('Club',''), 'Phân vị chỉ số chính': round(_key_pct),
                                      'Phân vị rating': round(_rating_pct), 'Điểm ngọc ẩn': round(_score,1),
                                      'Nổi bật': ', '.join(f"{x} {int(_r[f'F {x}'])} (P{round(v)})" for x,v in _best)})
                    if _rows:
                        _gdf = pd.DataFrame(_rows).sort_values('Điểm ngọc ẩn', ascending=False).head(30)
                        for _, _r in _gdf.head(10).iterrows():
                            _bar(f"{_r['Cầu thủ']} · {_r['Vị trí']} · {_r['Rating']}", _r['Phân vị chỉ số chính'])
                        st.dataframe(_gdf.drop(columns=['_idx']), use_container_width=True, hide_index=True)
                        _gem_sel = st.selectbox("Xem chi tiết chỉ số", list(_gdf['_idx']), key="gem_detail",
                            format_func=lambda i: f"{_adf.at[i,'Player']} · {_adf.at[i,'Position']} · {_adf.at[i,'Rating']} · {_adf.at[i,'Club'] if 'Club' in _adf.columns else ''}")
                        _player_detail(_gem_sel)
                    else:
                        st.info("Không có ngọc ẩn theo ngưỡng hiện tại.")
                else:
                    _sorted = _adf.sort_values('Rating', ascending=False)
                    _sel_idx = st.selectbox("Cầu thủ", list(_sorted.index), key="similar_player",
                        format_func=lambda i: f"{_adf.at[i,'Player']} · {_adf.at[i,'Position']} · {_adf.at[i,'Rating']} · {_adf.at[i,'Club'] if 'Club' in _adf.columns else ''}")
                    _scope = st.radio("Phạm vi", ["Cùng vị trí", "Mọi vị trí"], horizontal=True, key="similar_scope")
                    _pl = _adf.loc[_sel_idx]; _pos = str(_pl['Position'])
                    _stats = [x for x in _F_STAT_ORDER if _pos == 'GK' or x not in _fine['Thủ môn']]
                    _pool = _adf[_adf['Position'].astype(str) == _pos] if _scope == "Cùng vị trí" else _adf
                    _rows = []
                    for _idx, _r in _pool.iterrows():
                        if _idx == _sel_idx: continue
                        _diffs = [abs(float(_pl[f'F {x}']) - float(_r[f'F {x}'])) for x in _stats
                                  if pd.notna(_pl[f'F {x}']) and pd.notna(_r[f'F {x}'])]
                        if len(_diffs) < 10: continue
                        _rmse = (sum(d*d for d in _diffs) / len(_diffs)) ** 0.5
                        _sim = max(0, 100 - _rmse * 4)
                        _closest = sorted(((x, abs(float(_pl[f'F {x}'])-float(_r[f'F {x}']))) for x in _stats
                                           if pd.notna(_pl[f'F {x}']) and pd.notna(_r[f'F {x}'])), key=lambda x: x[1])[:3]
                        _rows.append({'_idx': _idx, 'Cầu thủ': _r['Player'], 'Vị trí': _r['Position'], 'Rating': _r['Rating'],
                                      'Club': _r.get('Club',''), 'Giống %': round(_sim,1),
                                      'Chênh TB': round(sum(_diffs)/len(_diffs),1),
                                      'Giống nhất ở': ', '.join(f"{x} {int(_r[f'F {x}'])}" for x,_ in _closest)})
                    st.caption(f"Hồ sơ {_pl['Player']} ({_pos}, rating {_pl['Rating']}) — giống % dựa trên chênh lệch {len(_stats)} chỉ số.")
                    if _rows:
                        _sdf2 = pd.DataFrame(_rows).sort_values('Giống %', ascending=False).head(20)
                        for _, _r in _sdf2.head(10).iterrows():
                            _bar(f"{_r['Cầu thủ']} · {_r['Vị trí']} · {_r['Rating']}", _r['Giống %'], suffix='%')
                        st.dataframe(_sdf2.drop(columns=['_idx']), use_container_width=True, hide_index=True)
                        _sim_sel = st.selectbox("Xem chi tiết chỉ số", list(_sdf2['_idx']), key="similar_detail",
                            format_func=lambda i: f"{_adf.at[i,'Player']} · {_adf.at[i,'Position']} · {_adf.at[i,'Rating']} · {_adf.at[i,'Club'] if 'Club' in _adf.columns else ''}")
                        _player_detail(_sim_sel, _sel_idx)
                    else:
                        st.info("Không đủ dữ liệu để so sánh.")

            elif _section.startswith("🏟️"):
                _squad = st.session_state.get('last_built_squad') or st.session_state.get('analysis_squad')
                if not _squad:
                    with st.spinner("Đang build đội mạnh nhất để phân tích…"):
                        try:
                            _fname, _squad = find_best_formation_for_team(df, 'rating_desc', None, None)
                            st.session_state['analysis_squad'] = _squad
                            st.session_state['analysis_formation'] = _fname
                        except Exception:
                            _squad = []
                _ids_start, _ids_all = [], []
                for _p in (_squad or []):
                    if _p.get('Player') == '---':
                        continue
                    _pid = str((_p.get('Data') or {}).get('Player ID', '')).strip()
                    if _pid:
                        _ids_all.append(_pid)
                        if _p.get('Is_Starter'):
                            _ids_start.append(_pid)
                _adf['_pid'] = _adf['Player ID'].astype(str).str.strip()
                _start = _adf[_adf['_pid'].isin(_ids_start)]
                _all23 = _adf[_adf['_pid'].isin(_ids_all)]
                if _start.empty:  # fallback: 11 rating cao nhất
                    _start = _adf.nlargest(11, 'Rating'); _all23 = _adf.nlargest(23, 'Rating')
                st.caption(f"Đội mạnh nhất {st.session_state.get('analysis_formation','')} · đá chính {len(_start)} · cả đội {len(_all23)} · số phụ là chênh so với trung bình toàn kho")
                _cols = st.columns(3)
                for _col, (_g, _stats) in zip(_cols, _groups.items()):
                    with _col:
                        _v = _start[[f'F {_s}' for _s in _stats]].mean().mean()
                        _r = _adf[[f'F {_s}' for _s in _stats]].mean().mean()
                        st.metric(_g, f"{_v:.1f}", f"{_v-_r:+.1f} so với kho")
                st.markdown("**Radar theo nhóm chỉ số**")
                _radar([('Đá chính',[_gmean(_start,_v) for _v in _fine.values()],'#00e5e5'),
                        ('Cả 23',[_gmean(_all23,_v) for _v in _fine.values()],'#f59e0b'),
                        ('Toàn kho',[_gmean(_adf,_v) for _v in _fine.values()],'#94a3b8')])
                st.dataframe(pd.DataFrame(_pct_rows(_start,list(_fine.items()))),use_container_width=True,hide_index=True)
                st.caption("Percentile của đội đá chính theo nhóm: P50 = trung vị, P90 = mốc top 10%")
                for _g, _stats in _groups.items():
                    st.markdown(f"**{_g}** — đá chính / cả 23")
                    for _s in _stats:
                        _bar(f"{_s} · 23: {_all23[f'F {_s}'].mean():.1f}",
                             _start[f'F {_s}'].mean(), _adf[f'F {_s}'].mean())

            elif _section.startswith("📐"):
                _positions = [p for p in ['GK','CB','LB','RB','DMF','CMF','AMF','LMF','RMF','LWF','RWF','SS','CF']
                              if p in set(_adf['Position'].astype(str))]
                _pos = st.selectbox("Vị trí", _positions, key="analysis_pos")
                _pdf = _adf[_adf['Position'].astype(str) == _pos]
                st.caption(f"{_pos}: {len(_pdf)} cầu thủ · chuẩn = trung bình / trung vị / top 25% / cao nhất")
                _rows = []
                for _s in _F_STAT_ORDER:
                    _v = _pdf[f'F {_s}'].dropna()
                    if _v.empty: continue
                    _top = _pdf.loc[_v.idxmax()]
                    _rows.append({'Chỉ số': _s, 'Trung bình': round(_v.mean(),1),
                                  'Trung vị': round(_v.median(),1),
                                  'Top 25%': round(_v.quantile(.75),1),
                                  'Cao nhất': int(_v.max()),
                                  'Người cao nhất': _top['Player'],
                                  '% ≥90': round((_v>=90).mean()*100,1)})
                st.dataframe(pd.DataFrame(_rows), use_container_width=True, hide_index=True)
                st.markdown(f"**Radar {_pos} so với toàn kho**")
                _radar([(_pos,[_gmean(_pdf,_v) for _v in _fine.values()],'#00e5e5'),
                        ('Toàn kho',[_gmean(_adf,_v) for _v in _fine.values()],'#94a3b8')])
                st.markdown(f"**Percentile theo nhóm — {_pos}**")
                st.dataframe(pd.DataFrame(_pct_rows(_pdf,list(_fine.items()))),use_container_width=True,hide_index=True)
                st.markdown(f"**Percentile từng chỉ số — {_pos}**")
                st.dataframe(pd.DataFrame(_pct_rows(_pdf,[(x,[x]) for x in _F_STAT_ORDER])),use_container_width=True,hide_index=True)

            elif _section.startswith("🌟"):
                _stat = st.selectbox("Chỉ số", list(_F_STAT_ORDER), index=_F_STAT_ORDER.index('Speed'),
                                     key="analysis_outlier_stat")
                _top = _adf.nlargest(10, f'F {_stat}')
                st.markdown(f"**Top 10 {_stat}**")
                for _, _r in _top.iterrows():
                    _bar(f"{_r['Player']} · {_r['Position']} · {_r['Rating']}", _r[f'F {_stat}'],
                         _adf[f'F {_stat}'].mean())
                st.markdown("**Vua từng chỉ số**")
                _rows = []
                for _s in _F_STAT_ORDER:
                    _i = _adf[f'F {_s}'].idxmax(); _r = _adf.loc[_i]
                    _rows.append({'Chỉ số': _s, 'Cầu thủ': _r['Player'], 'Vị trí': _r['Position'],
                                  'Rating': _r['Rating'], 'Giá trị': int(_r[f'F {_s}'])})
                st.dataframe(pd.DataFrame(_rows), use_container_width=True, hide_index=True)

            else:
                _buckets_g = [('<60', lambda v: v < 60), ('60–69', lambda v: (v>=60)&(v<70)),
                            ('70–79', lambda v: (v>=70)&(v<80)), ('80–89', lambda v: (v>=80)&(v<90)),
                            ('90+', lambda v: v>=90)]
                _bcolors_g = ['#ff2b2b','#f97316','#ffd21f','#3dff2e','#00e5e5']
                st.markdown("**Phân bổ theo nhóm chỉ số**")
                for _g,_stats in _fine.items():
                    _v=_adf[[f'F {_x}' for _x in _stats]].stack().dropna()
                    _segs=''.join(f"<div style='width:{(_f(_v)).mean()*100}%;background:{_c};height:100%'></div>" for (_b,_f),_c in zip(_buckets_g,_bcolors_g))
                    _labels=' · '.join(f"{_b} {(_f(_v)).mean()*100:.0f}%" for _b,_f in _buckets_g)
                    st.markdown(f"<div style='margin:5px 0'><div style='font-size:13px'><b>{_g}</b> <span style='opacity:.75'>TB {_v.mean():.1f} · {_labels}</span></div><div style='display:flex;height:10px;border-radius:6px;overflow:hidden;background:#1e293b'>{_segs}</div></div>",unsafe_allow_html=True)
                _pos_opts=['Toàn kho']+[p for p in ['GK','CB','LB','RB','DMF','CMF','AMF','LMF','RMF','LWF','RWF','SS','CF'] if p in set(_adf['Position'].astype(str))]
                _sel=st.selectbox("Percentile cho",_pos_opts,key="analysis_pct_pos")
                _frame=_adf if _sel=='Toàn kho' else _adf[_adf['Position'].astype(str)==_sel]
                st.markdown(f"**Percentile theo nhóm — {_sel}**")
                st.dataframe(pd.DataFrame(_pct_rows(_frame,list(_fine.items()))),use_container_width=True,hide_index=True)
                st.markdown(f"**Percentile từng chỉ số — {_sel}**")
                st.dataframe(pd.DataFrame(_pct_rows(_frame,[(x,[x]) for x in _F_STAT_ORDER])),use_container_width=True,hide_index=True)
                _adf['_n90'] = (_adf[[f'F {_s}' for _s in _F_STAT_ORDER]] >= 90).sum(axis=1)
                st.markdown("**Theo vị trí**")
                _rows = []
                for _pos, _g in _adf.groupby(_adf['Position'].astype(str)):
                    _rows.append({'Vị trí': _pos, 'Số thẻ': len(_g),
                                  'Stats 90+ TB/thẻ': round(_g['_n90'].mean(),2),
                                  'Tổng Stats 90+': int(_g['_n90'].sum()),
                                  'Thẻ nhiều 90+ nhất': int(_g['_n90'].max())})
                _rdf = pd.DataFrame(_rows).sort_values('Stats 90+ TB/thẻ', ascending=False)
                st.dataframe(_rdf, use_container_width=True, hide_index=True)
                st.markdown("**Theo chỉ số — phân bổ theo khoảng**")
                _buckets = [('<60', lambda v: v < 60), ('60–69', lambda v: (v>=60)&(v<70)),
                            ('70–79', lambda v: (v>=70)&(v<80)), ('80–89', lambda v: (v>=80)&(v<90)),
                            ('90+', lambda v: v>=90)]
                _bcolors = ['#ff2b2b','#f97316','#ffd21f','#3dff2e','#00e5e5']
                st.caption(' · '.join(f"{_b}" for _b,_ in _buckets))
                for _s in _F_STAT_ORDER:
                    _v = _adf[f'F {_s}'].dropna()
                    _segs = ''.join(
                        f"<div title='{_b}: {(_f(_v)).mean()*100:.1f}%' style='width:{(_f(_v)).mean()*100}%;background:{_c};height:100%'></div>"
                        for (_b,_f),_c in zip(_buckets,_bcolors))
                    _labels = ' · '.join(f"{_b} {(_f(_v)).mean()*100:.0f}%" for _b,_f in _buckets)
                    st.markdown(
                        f"<div style='margin:5px 0'><div style='font-size:13px'><b>{_s}</b> "
                        f"<span style='opacity:.75'>{_labels}</span></div>"
                        f"<div style='display:flex;height:10px;border-radius:6px;overflow:hidden;background:#1e293b'>{_segs}</div></div>",
                        unsafe_allow_html=True)
                st.markdown("**Theo vị trí — % chỉ số trong từng khoảng**")
                _rows = []
                for _pos, _g in _adf.groupby(_adf['Position'].astype(str)):
                    _vals = _g[[f'F {_s}' for _s in _F_STAT_ORDER]].stack().dropna()
                    _row = {'Vị trí': _pos, 'Số thẻ': len(_g)}
                    for _b,_f in _buckets:
                        _row[_b+' %'] = round((_f(_vals)).mean()*100,1)
                    _rows.append(_row)
                st.dataframe(pd.DataFrame(_rows), use_container_width=True, hide_index=True)

    elif current_tab == 'skills':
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

    elif current_tab == 'squad':
        st.markdown("#### ⚽ Squad Management")
        st.caption(f"{len(ALL_FORMATIONS)} hình dạng Edit Position · tối thiểu 1 DMF, 1 CF · hai cánh cân bằng · mục tiêu của mode cao nhất trước · bằng nhau mới ưu tiên hàng thủ 4, ≥2 DMF/CMF, 2 CF, LMF/RMF hơn LWF/RWF, AMF trung tâm hơn LMF/RMF, CF gốc đá SS hơn AMF")
        
        with st.container(border=True):
            # Chia làm 2 cột: 1 chọn chế độ, 2 chọn chi tiết
            c1 = st.container()
            c2 = st.container()
            
            # Biến lưu cấu hình
            auto_find_formation = True # LUÔN LUÔN TỰ ĐỘNG TÌM SƠ ĐỒ
            selected_formation = None
            filter_col = None
            filter_val = None
            sort_mode = 'rating_desc'
            stat_category = None
            stat_type = None
            second_half_enabled = False
            lock_formation_enabled = False
            locked_formation = None
            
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
                
                if build_mode in ["By Team/League", "🎲 Randomize Squad"]:
                    # Giao diện chọn Team
                    col_a, col_b = st.columns(2)
                    with col_a:
                        team_type = st.selectbox("Filter by:", ["(All)", "Club", "Nation", "League", "Region"])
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
                            selected_display = st.selectbox(f"Choose {team_type}:", ["(All)"] + formatted_opts)
                            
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
                    if lock_formation_enabled:
                        st.session_state.random_squad_formation = locked_formation
                        locked_feasible = is_formation_feasible(df, locked_formation, filter_col, filter_val)
                        if not locked_feasible:
                            st.warning("Pool hiện tại không đủ cầu thủ hợp lệ để lấp kín formation đã lock.")
                    else:
                        current_random_formation = st.session_state.get('random_squad_formation')
                        if current_random_formation not in ALL_FORMATIONS or not is_formation_feasible(
                            df, current_random_formation, filter_col, filter_val
                        ):
                            st.session_state.random_squad_formation = get_random_feasible_formation(
                                df, filter_col, filter_val, seed=st.session_state.random_squad_seed
                            ) or next(iter(ALL_FORMATIONS))
                    if st.button("🎲 Randomize lại", type="primary", use_container_width=True):
                        st.session_state.random_squad_seed = random.randrange(1_000_000_000)
                        if not lock_formation_enabled:
                            st.session_state.random_squad_formation = get_random_feasible_formation(
                                df,
                                filter_col,
                                filter_val,
                                exclude=st.session_state.random_squad_formation,
                                seed=st.session_state.random_squad_seed,
                            ) or st.session_state.random_squad_formation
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

        st.session_state.setdefault('random_squad_seed', random.randrange(1_000_000_000))

        # --- TÍNH TOÁN VÀ HIỂN THỊ NGAY LẬP TỨC ---
        
        # 1. Kiểm tra nhanh dữ liệu (nếu chọn Team)
        if build_mode in ["By Team/League", "🎲 Randomize Squad"] and filter_col and filter_val and filter_val != "(All)":
            check_df = df[df[filter_col].astype(str) == filter_val]
            if check_df.empty:
                st.warning(f"⚠️ No data for {filter_val}")
            else:
                pos_counts = check_df['Position'].value_counts()
                missing_msg = []
                if pos_counts.get('GK', 0) == 0: missing_msg.append("Missing GK")
                if pos_counts.get('CB', 0) < 2: missing_msg.append("Missing natural CB")
                if missing_msg:
                    st.toast(f"⚠️ Squad warning: {', '.join(missing_msg)}", icon="⚠️")

        # 2. Chạy Auto Build
        best_squad = []
        found_name = ""

        # Chỉ chạy khi có dữ liệu hợp lệ
        should_run = True
        if build_mode == "By Team/League" and (not filter_val or filter_val == "(All)" or filter_val == "-"):
            # Nếu chọn toàn bộ database thì hơi nặng, nhưng vẫn cho chạy
            pass 

        _build_cache_key = (
            build_mode, filter_col, filter_val, sort_mode,
            locked_formation if lock_formation_enabled else st.session_state.get('random_squad_formation'),
            st.session_state.get('random_squad_seed') if build_mode == '🎲 Randomize Squad' else None,
            len(df),
        )
        _build_cache = st.session_state.get('squad_build_cache')
        if _build_cache and _build_cache[0] == _build_cache_key:
            found_name, best_squad = _build_cache[1], _build_cache[2]
        else:
            if should_run:
                if lock_formation_enabled:
                    found_name = locked_formation
                    spinner_text = "🎲 Randomizing players in locked formation..." if build_mode == "🎲 Randomize Squad" else f"🔒 Building locked formation {found_name}..."
                    with st.spinner(spinner_text):
                        best_squad = auto_build_squad(
                            df, found_name, sort_mode=sort_mode,
                            filter_col=filter_col, filter_val=filter_val,
                            random_seed=st.session_state.get('random_squad_seed') if build_mode == "🎲 Randomize Squad" else None,
                        )
                        st.session_state['random_squad_second_half_swaps'] = []
                elif build_mode == "🎲 Randomize Squad":
                    found_name = st.session_state.random_squad_formation
                    with st.spinner("🎲 Randomizing squad..."):
                        best_squad = auto_build_squad(
                            df, found_name, sort_mode='random',
                            filter_col=filter_col, filter_val=filter_val,
                            random_seed=st.session_state.random_squad_seed,
                        )
                        st.session_state['random_squad_second_half_swaps'] = []
                else:
                    with st.spinner(f"🤖 Auto-generating and scanning {len(ALL_FORMATIONS)} formations..."):
                        found_name, best_squad = find_best_formation_for_team(df, sort_mode, filter_col, filter_val)
            
            st.session_state['squad_build_cache'] = (_build_cache_key, found_name, best_squad)
        if not best_squad:
            st.warning("⚠️ No suitable players found for squad formation!")
        else:
            # Lưu squad vừa build để tab Players dùng chung logic đánh giá Top 23
            st.session_state['last_built_squad'] = best_squad
            st.session_state['last_built_formation'] = found_name

            if found_name:
                formation_label = '🔒 Locked formation' if lock_formation_enabled else ('Random formation' if build_mode == '🎲 Randomize Squad' else 'Best optimal lineup (Starters)')
                st.caption(f"✅ {formation_label}: **{found_name}**")

# --- CODE MỚI: KIỂM TRA & BÁO THIẾU NGƯỜI ---
                missing_slots = [p['Position'] for p in best_squad if p.get('Is_Starter') and p['Player'] == "---"]
                if missing_slots:
                    from collections import Counter
                    missing_counts = Counter(missing_slots)
                    missing_text = ", ".join([f"{k} ({v})" for k, v in missing_counts.items()])
                    st.error(f"⚠️ Lineup incomplete! Missing {len(missing_slots)} positions: **{missing_text}**")
                    st.info("💡 Formation đã lock nên hệ thống không tự đổi sang sơ đồ khác." if lock_formation_enabled else "💡 The system chose this formation because it requires the fewest additional players.")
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
                    custom_value = f"{avg:.1f}"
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
            
            # --- HIỂN THỊ SÂN VÀ BẢNG ---
            col_view1, col_view2 = st.columns([1.3, 1]) 
            
            # Xác định metric để hiển thị tooltip trên sân
            metric_to_show = None
            
            if build_mode == "By Stats":
                if stat_category == "Stat + Direction":
                    metric_to_show = stat_field
                else:
                    # Height
                    if "Cao" in stat_type or "Thấp" in stat_type or "Tallest" in stat_type or "Shortest" in stat_type: 
                        metric_to_show = 'Height'
                    # Weight
                    elif "Nặng" in stat_type or "Nhẹ" in stat_type or "Heaviest" in stat_type or "Lightest" in stat_type: 
                        metric_to_show = 'Weight'
                    # Age
                    elif "Trẻ" in stat_type or "Già" in stat_type or "Youngest" in stat_type or "Oldest" in stat_type: 
                        metric_to_show = 'Age'
                    # Preferred Foot (Ambidextrous)
                    elif "Ambidextrous" in stat_type or "Chân" in stat_type: 
                        metric_to_show = 'Ambidextrous'
                    # Nation (United Nations)
                    elif "United Nations" in stat_type or "Nation" in stat_type:
                        metric_to_show = 'Nation'
                    # Card Type (POTW / Epic)
                    elif "POTW" in stat_type or "Epic" in stat_type:
                        metric_to_show = 'Type'
            # ... (Phần code tính toán logic metric_to_show ở trên giữ nguyên) ...

            display_squad = best_squad
            second_half_by_slot = {}
            if build_mode == "🎲 Randomize Squad":
                second_half_by_slot, second_half_swaps = second_half_replacements(
                    best_squad,
                    ALL_FORMATIONS.get(found_name, []),
                    seed=st.session_state.random_squad_seed + 1,
                    swap_count=5,
                )
                st.session_state['random_squad_second_half_swaps'] = second_half_swaps
                st.session_state['random_squad_second_half_by_slot'] = second_half_by_slot
                caption_col, randomize_col = st.columns([5, 1], vertical_alignment="center")
                with caption_col:
                    if len(second_half_swaps) != 5:
                        st.warning("Không tìm được 5 lượt thay người hợp lệ theo vị trí cho hiệp 2.")
                    else:
                        st.caption("👆 Chạm vào bất kỳ card nào trên sân để đổi sang hiệp 2, chạm lần nữa để quay lại hiệp 1. Bench chỉ còn 7 người chưa dùng.")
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
                        st.session_state.random_squad_seed = random.randrange(1_000_000_000)
                        if not lock_formation_enabled:
                            st.session_state.random_squad_formation = get_random_feasible_formation(
                                df,
                                filter_col,
                                filter_val,
                                exclude=st.session_state.get('random_squad_formation'),
                                seed=st.session_state.random_squad_seed,
                            ) or st.session_state.get('random_squad_formation')
                        st.rerun()
                st.session_state['last_built_squad'] = display_squad

            render_pitch_view(display_squad, formation_name=found_name, sort_mode=sort_mode, second_half_by_slot=second_half_by_slot)
           

        # Manual squad tab removed.
    elif current_tab == 'add':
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
                        'Booster Type': 'None',
                        'National Booster': False,
                        'Booster Rating 1-7': 0,
                        'Booster Rating 8-10': 0,
                        'Booster Rating 11-23': 0,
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
                            f"✅ Auto Max rating: {player_info.get('Auto Max Precise', _auto_max_rating):.2f} (lưu {_auto_max_rating}) "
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

            # Thêm nhanh từ kết quả "Nên lấy thẻ nào": gắn sẵn link vào
            # Add (thẻ mới) hoặc Upgrade (đã có bản cùng tên+club+nation+league)
            # rồi mở luôn preview. Xử lý trước khi radio chế độ được tạo.
            _pending_quick = st.session_state.pop('compare_quick_add', None)
            if _pending_quick:
                if fetch_player_preview_from_pesdb(_pending_quick['url'], _pending_quick.get('sheet_name', '')):
                    if _pending_quick.get('build'):
                        st.session_state['calculator_import_build'] = _pending_quick['build']
                    if _pending_quick.get('is_upgrade') is None:
                        # Từ Calculator: tự nhận diện upgrade khi kho đã có
                        # bản cùng tên+club+nation+league (khác ID).
                        _pd = st.session_state.get('add_preview_data') or {}
                        _dup = df[
                            (df['Player'].astype(str).str.lower() == str(_pd.get('Player','')).strip().lower()) &
                            (df['Club'].astype(str) == str(_pd.get('Club',''))) &
                            (df['Nation'].astype(str) == str(_pd.get('Nation',''))) &
                            (df['League'].astype(str) == str(_pd.get('League',''))) &
                            (df['Player ID'].astype(str) != str(_pd.get('Player_ID','')))]
                        _pending_quick['is_upgrade'] = not _dup.empty
                        if not _dup.empty:
                            _pending_quick['sheet_name'] = str(_dup.iloc[0]['Player'])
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
                st.info("💡 This mode automatically finds and replaces old cards (same name + Club + Nation + League)")
                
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
                _links_text = st.text_area(
                    "Link PESDB (mỗi dòng một thẻ)",
                    height=140,
                    placeholder="Link cầu thủ hoặc link pack, ví dụ:\nhttps://pesdb.net/efootball/packs/european-club-championship-2026-12-17",
                    key="compare_links",
                )
                def _reset_compare():
                    st.session_state.compare_results = None
                    st.session_state.compare_links = ""
                _cmp_col1, _cmp_col2, _cmp_col3 = st.columns([3, 3, 1])
                with _cmp_col3:
                    st.button("🔄", use_container_width=True, key="compare_reset", on_click=_reset_compare, help="Reset")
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
                        _df_eff = calculate_top23_count(apply_club_league_booster(apply_national_booster(df.copy())))
                        _results = []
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
                            _results.append(evaluate_candidate_pick(_info, _url, df))
                        st.session_state.compare_results = _results

                _results = st.session_state.get('compare_results') or []
                _ok = [r for r in _results if not r.get('error')]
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
                            return (
                                f"<div style='display:flex;gap:12px;align-items:center;height:100%;box-sizing:border-box;"
                                f"border:1px solid {_color}66;border-left:5px solid {_color};border-radius:14px;padding:12px 14px;background:linear-gradient(135deg,#1b2739,#101722);color:#f2f5f9;box-shadow:0 4px 14px rgba(0,0,0,.35)'>"
                                f"<div style='text-align:center;min-width:52px'><div style='font-size:1.7rem;font-weight:800;line-height:1;color:{_color}'>{_rating}</div>"
                                f"<div style='font-size:.75rem;font-weight:700;opacity:.85'>{r['Position']}</div>"
                                f"<div style='font-size:.68rem;font-weight:800;color:{_color}'>{_plus}</div></div>"
                                f"<div style='flex:1;min-width:0'><div style='font-weight:800;font-size:1.02rem'>{_icon} #{_i} {r['Player']}</div>"
                                f"<div style='font-size:.8rem;opacity:.75'>{r['Club']} · {r['Nation']} · {r['Type']}</div>"
                                f"<div>{_chips}</div>"
                                f"</div>"
                                f"<div style='text-align:center;min-width:44px'><div style='font-size:1.15rem;font-weight:800'>{r['Score']}</div>"
                                f"<div style='font-size:.65rem;opacity:.7'>ĐIỂM</div></div></div>")
                        _why4 = next((_x for _x in r['Reasons'] if _x.startswith('⛔')), r.get('Why4') or 'Không vào được Top 23 squad mục tiêu nào')
                        _front = _face(f"{r['Precise']:.2f}" if r.get('Precise') else r['Rating'], "AUTO MAX", _good4, r.get('Enters'), _why4, _dup=_why4.startswith('⛔'))
                        import streamlit.components.v1 as _components
                        _txt = '#f2f5f9'
                        _card_col, _add_col = st.columns([5, 1], vertical_alignment="center")
                        with _card_col:
                            _components.html(
                                f"<style>body{{margin:0;font-family:sans-serif;color:{_txt}}}</style>"
                                f"<div style='min-height:136px;margin:8px 0'>{_front}</div>",
                                height=152, scrolling=False)
                        with _add_col:
                            # Đã có bản cùng tên+club+nation+league -> Upgrade, chưa có -> Add
                            _exact_rows = df[
                                (df['Player'].astype(str).str.lower() == str(r['Player']).strip().lower())
                                & (df['Club'].astype(str) == str(r['Club']))
                                & (df['Nation'].astype(str) == str(r['Nation']))
                                & (df['League'].astype(str) == str(r['League']))
                            ]
                            _is_upgrade = not _exact_rows.empty
                            _sheet_name = str(_exact_rows.iloc[0]['Player']) if _is_upgrade else ''
                            def _queue_quick_add(_url=r.get('URL', ''), _up=_is_upgrade, _name=_sheet_name):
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
                    else:
                        _detail = next((_x for _x in _verdict.get('Reasons', []) if _x.startswith('⛔')),
                                       _verdict.get('Why4') or 'Không vào được Top 23 squad mục tiêu nào')
                    _frame = (f"Xét theo thông tin đang chỉnh (rating {_shown_rating} · {_verdict.get('Club', '')} · "
                              f"{_verdict.get('Nation', '')} · {_verdict.get('League', '')})"
                              if _edited else f"Rating Auto Max chính xác: {_shown_rating}")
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
                             'cardType': _type}),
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
                            matching_cards = df[
                                (df['Player'] == player_name) &
                                (df['Club'].astype(str) == club) &
                                (df['Nation'].astype(str) == nation) &
                                (df['League'].astype(str) == league)
                            ]
                            
                            new_df = df.copy()
                            
                            if not matching_cards.empty:
                                old_idx = matching_cards.index[0]
                                old_rating = matching_cards.iloc[0]['Rating']
                                old_type = matching_cards.iloc[0]['Player Type']
                                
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
                                
                                try:
                                    if save_data_to_gsheet(new_df):
                                        rating_diff = int(rating) - old_rating
                                        st.success(f"✅ Upgraded **{player_name}**: {old_rating} ({old_type}) → {rating} ({player_type}) ({rating_diff:+d})")
                                        st.info(f"📍 {club} | {nation} | {league}")
                                        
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
                                st.warning(f"⚠️ No existing card found with this Club/Nation/League")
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
                                
                                try:
                                    if save_data_to_gsheet(new_df):
                                        st.success(f"✅ Successfully added player **{player_name}**!")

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

                            try:
                                if save_data_to_gsheet(new_df):
                                    st.success(f"✅ Successfully added player **{player_name}**!")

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
            

    elif current_tab == 'calculator':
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
            # Calculator Database hides all POTW, plus any level-1 card
            # rated 96+ (any type). They remain in the sheet (with saved
            # F stats) and everywhere else (Add/compare/squad/etc.).
            if str(row.get('Player ID', '')).strip()
            and str(row.get('Player Type', '')).strip().upper() != 'POTW'
            and not (_row_level(row) == 1 and int(pd.to_numeric(
                pd.Series([row.get('Rating')]), errors='coerce').fillna(0).iloc[0]) >= 96)
        ]
        _owned_index = [
            {"id": str(r.get('Player ID','')).strip(), "name": str(r.get('Player','')).strip(),
             "club": str(r.get('Club','')).strip(), "nation": str(r.get('Nation','')).strip(),
             "league": str(r.get('League','')).strip(),
             "rating": int(pd.to_numeric(pd.Series([r.get('Rating')]), errors='coerce').fillna(0).iloc[0])}
            for _, r in df.iterrows() if str(r.get('Player ID','')).strip()]
        _calc_value = efootball_run_component(
            players=_calculator_players,
            owned=_owned_index,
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

if __name__ == "__main__":
    main()
