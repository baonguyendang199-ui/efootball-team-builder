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
from io import BytesIO
import hashlib
import uuid
from urllib.parse import quote, urlparse
import requests
from bs4 import BeautifulSoup
import pandas as pd
import altair as alt
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import json
from google.oauth2.service_account import Credentials
import gspread
import numpy as np
from scipy.optimize import linear_sum_assignment
import math

st.set_page_config(
    page_title="Efootball Team Builder",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded"
)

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
        'Dribbling':           [0, 14, 61, 61, 37, 98, 110, 122, 122, 159, 159, 123, 62],
        'Tight Possession':    [0, 0, 37, 37, 24, 49, 73, 61, 73, 86, 86, 86, 37],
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
                else:
                    k += (val - 25) * coef
        
        precise = math.floor(((k + 500) / 1000) * 100) / 100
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
    ("BMI", "bmi"),
    ("Arm Length", "arm_length"),
    ("Shoulder Width", "shoulder_width"),
    ("Neck Length", "neck_length"),
    ("Chest Measurement", "chest_measurement"),
    ("Neck Size", "neck_size"),
    ("Shoulder Height", "shoulder_height"),
    ("Leg Length", "leg_length"),
    ("Thigh Size", "thigh_size"),
    ("Waist Size", "waist_size"),
    ("Arm Size", "arm_size"),
    ("Calf Size", "calf_size"),
    ("Leg Coverage Radius", "leg_coverage_radius"),
    ("Arm Coverage Radius", "arm_coverage_radius"),
    ("Jumping Height", "jumping_height"),
    ("Torso Collision", "torso_collision"),
    ("Leg Length Based Height", "leg_length_based_height"),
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
            if highlight_metric == 'BMI':
                h = float(player_data.get('Height', 0)) / 100.0
                w = float(player_data.get('Weight', 0))
                if h > 0: 
                    bmi = w/(h**2)
                    metric_val = f"{bmi:.1f}"
                    metric_label = "BMI"
            elif highlight_metric == 'Height':
                metric_val = f"{player_data.get('Height', '-')} cm"
            elif highlight_metric == 'Weight':
                metric_val = f"{player_data.get('Weight', '-')} kg"
            elif highlight_metric == 'Age':
                metric_val = f"{player_data.get('Age', '-')} yrs"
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
    added_skills = [s.strip() for s in str(row.get('Added Skills','')).split(',') if s.strip()]
    skills_html = ""
    for s in base_skills: skills_html += f'<span class="pf-skill">{s}</span>'
    for s in added_skills: skills_html += f'<span class="pf-skill added" title="Added Skill">+{s}</span>'
    if not skills_html: skills_html = '<span style="color:#64748b; font-style:italic;">No skills yet</span>'

    # --- 2.5 BODY MODEL ---
    has_body_model = any(str(row.get(field, '') or '').strip() for field in BODY_MODEL_FIELDS)
    if has_body_model:
        body_items = []
        for field in BODY_MODEL_FIELDS:
            txt = str(row.get(field, '') or '').strip()
            if not txt:
                continue
            body_items.append(f'<div class="model-item"><div class="model-label">{field}</div><div class="model-value">{txt}</div></div>')
        body_model_html = '<div class="pf-section-title">Body Model</div><div class="model-grid">' + ''.join(body_items) + '</div>'
    else:
        body_model_html = ''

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
.pf-skill.added {{ border-left: 3px solid #4ade80; background: rgba(74, 222, 128, 0.1); }}
.model-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
.model-item {{ display: grid; grid-template-columns: 1fr auto; gap: 6px; padding: 8px 10px; background: rgba(255,255,255,0.04); border-radius: 8px; border: 1px solid rgba(255,255,255,0.06); }}
.model-label {{ font-size: 0.75rem; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.5px; }}
.model-value {{ font-size: 0.95rem; font-weight: 700; color: #e2e8f0; text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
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
<div class="pf-section-title">Physical Stats</div>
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
{body_model_html}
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


def apply_plotly_theme(fig):
    """Apply transparent background + typography to Plotly charts so they match the app theme."""
    theme = APP_THEME
    
    def extract_title(obj):
        if not obj:
            return ""
        if isinstance(obj, str):
            return obj
        text = getattr(obj, "text", None)
        if text is not None:
            return text
        return ""
    
    x_title = extract_title(getattr(getattr(fig.layout, "xaxis", None), "title", None))
    y_title = extract_title(getattr(getattr(fig.layout, "yaxis", None), "title", None))
    figure_title = extract_title(getattr(fig.layout, "title", None))
    
    fig.update_layout(
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family="Inter, sans-serif", color=theme["text"]),
        margin=dict(l=20, r=20, t=60, b=50),
        legend=dict(font=dict(color=theme["text"]), orientation='h', y=-0.2, x=0.5, xanchor='center'),
        title=dict(
            text=figure_title,
            font=dict(family="Space Grotesk, Inter, sans-serif", color=theme["text"], size=16)
        )
    )
    fig.update_xaxes(
        gridcolor='rgba(255,255,255,0.08)',
        zerolinecolor='rgba(255,255,255,0.15)',
        linecolor='rgba(255,255,255,0.2)',
        tickfont=dict(color=theme["muted"]),
        title=dict(text=x_title, font=dict(color=theme["muted"]))
    )
    fig.update_yaxes(
        gridcolor='rgba(255,255,255,0.08)',
        zerolinecolor='rgba(255,255,255,0.15)',
        linecolor='rgba(255,255,255,0.2)',
        tickfont=dict(color=theme["muted"]),
        title=dict(text=y_title, font=dict(color=theme["muted"]))
    )
    return fig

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

@st.cache_data(ttl=60)
def load_data_from_gsheet():
    """Read data from Google Sheets"""
    try:
        client = get_gsheet_connection()
        sheet = client.open_by_key(st.secrets["spreadsheet_id"]).sheet1
        data = sheet.get_all_records()
        df = pd.DataFrame(data)
        
        # Ensure required columns (THÊM Secondary Positions VÀO ĐÂY)
        required_cols = [
            "Player", "Rating", "Position", "Position Style", "Player Type",
            "Nation", "Club", "League",
            "Region", "Height", "Weight", "Age", "Foot",
            "Weak Foot Usage", "Weak Foot Accuracy", "Form", "Injury Resistance",
            "Player URL", "Player ID", "Skills", "Added Skills", "Secondary Positions",
            "Is Bench", "National Booster", "Booster Type", "Booster Rating 1-7", "Booster Rating 8-10", "Booster Rating 11-23",
            *BODY_MODEL_FIELDS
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
            "Player URL", "Player ID", "Skills", "Added Skills", "Secondary Positions", "Is Bench", "Booster Type",
            *BODY_MODEL_FIELDS
        ]:
            if col in df.columns:
                df[col] = df[col].fillna('').astype(str).replace(['nan', 'None', 'NaN', '<NA>'], '').str.strip()

        for col in BODY_MODEL_FIELDS:
            if col in df.columns:
                df[col] = df[col].apply(normalize_body_model_value)
        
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
        
        # Remove Epic_Priority column before saving
        df_save = df.drop(columns=['Epic_Priority', 'Effective_Nation_Rating', 'Effective_Club_Rating', 'Effective_League_Rating', 'Top23_Count'], errors='ignore').copy()

        for col in BODY_MODEL_FIELDS:
            if col in df_save.columns:
                df_save[col] = df_save[col].apply(normalize_body_model_value)
        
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

# --- SKILLS PRIORITY SYSTEM ---
POSITION_SKILLS_PRIORITY = {
    "CF": [
        "First-time Shot", "Acrobatic Finishing", "Long-Range Curler", 
        "Long Range Shooting", "Outside Curler", "One-touch Pass", 
        "Heel Trick", "Fighting Spirit", "Heading",
        "Aerial Superiority", "Through Passing", "Track Back",
        "Cut Behind & Turn", "Weighted Pass", "Sole Control"
    ],
    "SS": [
        "One-touch Pass", "Through Passing", "First-time Shot",
        "Acrobatic Finishing", "Fighting Spirit", "Outside Curler",
        "Long Range Shooting", "Weighted Pass", "Sole Control",
        "Long-Range Curler", "Cut Behind & Turn", "Double Touch",
        "Pinpoint Crossing", "Heel Trick", "Super Sub"
    ],
    "LWF": [
        "Pinpoint Crossing", "One-touch Pass", "Through Passing",
        "Weighted Pass", "Outside Curler", "Fighting Spirit",
        "Sole Control", "Long-Range Curler", "Long Range Shooting",
        "Cut Behind & Turn", "First-time Shot", "Heel Trick",
        "Double Touch", "Acrobatic Finishing", "Super Sub"
    ],
    "RWF": [
        "Pinpoint Crossing", "One-touch Pass", "Through Passing",
        "Weighted Pass", "Outside Curler", "Fighting Spirit",
        "Sole Control", "Long-Range Curler", "Long Range Shooting",
        "Cut Behind & Turn", "First-time Shot", "Heel Trick",
        "Double Touch", "Acrobatic Finishing", "Super Sub"
    ],
    "AMF": [
        "One-touch Pass", "Through Passing", "Weighted Pass",
        "Long-Range Curler", "Fighting Spirit", "First-time Shot",
        "Long Range Shooting", "Outside Curler", "Pinpoint Crossing",
        "Cut Behind & Turn", "Sole Control", "Heel Trick",
        "Acrobatic Finishing", "Double Touch", "Low Lofted Pass"
    ],
    "CMF": [
        "One-touch Pass", "Through Passing", "Interception",
        "Weighted Pass", "Fighting Spirit", "Track Back",
        "Sole Control", "Cut Behind & Turn", "Pinpoint Crossing","Outside Curler", "Heel Trick", "Low Lofted Pass",
        "Blocker", "Long Range Shooting", "Double Touch"
    ],
    "DMF": [
        "Interception", "Blocker", "One-touch Pass",
        "Through Passing", "Weighted Pass", "Man Marking",
        "Fighting Spirit", "Sole Control", "Aerial Superiority",
        "Sliding Tackle", "Heading", "Low Lofted Pass",
        "Cut Behind & Turn", "Outside Curler", "Acrobatic Clearance"
    ],
    "LMF": [
        "Pinpoint Crossing", "One-touch Pass", "Through Passing",
        "Fighting Spirit", "Cut Behind & Turn", "Weighted Pass",
        "Outside Curler", "Long-Range Curler", "Sole Control",
        "Heel Trick", "Track Back", "Long Range Shooting",
        "First-time Shot", "Acrobatic Finishing", "Double Touch"
    ],
    "RMF": [
        "Pinpoint Crossing", "One-touch Pass", "Through Passing",
        "Fighting Spirit", "Cut Behind & Turn", "Weighted Pass",
        "Outside Curler", "Long-Range Curler", "Sole Control",
        "Heel Trick", "Track Back", "Long Range Shooting",
        "First-time Shot", "Acrobatic Finishing", "Double Touch"
    ],
    "LB": [
        "Track Back", "Blocker", "Interception",
        "Man Marking", "Pinpoint Crossing", "Fighting Spirit",
        "Sliding Tackle", "Acrobatic Clearance", "Aerial Superiority",
        "One-touch Pass", "Through Passing", "Weighted Pass",
        "Outside Curler", "Sole Control", "Low Lofted Pass"
    ],
    "RB": [
        "Track Back", "Blocker", "Interception",
        "Man Marking", "Pinpoint Crossing", "Fighting Spirit",
        "Sliding Tackle", "Acrobatic Clearance", "Aerial Superiority",
        "One-touch Pass", "Through Passing", "Weighted Pass",
        "Outside Curler", "Sole Control", "Low Lofted Pass"
    ],
    "CB": [
        "Interception", "Blocker", "Man Marking",
        "Aerial Superiority", "Heading", "Sliding Tackle",
        "Acrobatic Clearance", "Fighting Spirit", "One-touch Pass",
        "Through Passing", "Weighted Pass", "Low Lofted Pass",
        "Sole Control", "Outside Curler", "Track Back"
    ],
    "GK": [
        "GK Low Punt", "GK High Punt", "GK Long Throw",
        "GK Penalty Saver", "Fighting Spirit", "Low Lofted Pass",
        "One-touch Pass", "Through Passing", "Weighted Pass",
        "Captaincy", "Sole Control", "Outside Curler",
        "Heel Trick"
    ]
}

def normalize_skill_name(skill: str) -> str:
    """Chuẩn hóa tên skill để so sánh - loại bỏ mọi whitespace thừa"""
    normalized = re.sub(r'\s+', ' ', str(skill).strip())
    return normalized.lower()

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

def get_all_skills(base_skills: str, added_skills: str) -> list:
    """Kết hợp skills gốc và skills đã thêm thành một list"""
    all_skills = []
    
    if base_skills and base_skills.strip():
        all_skills.extend([s.strip() for s in base_skills.split(',') if s.strip()])
    
    if added_skills and added_skills.strip():
        all_skills.extend([s.strip() for s in added_skills.split(',') if s.strip()])
    
    return all_skills

def is_bench_player(value) -> bool:
    """Trả về True nếu player đang ở chế độ cầu thủ dự bị."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {'1', 'true', 'yes', 'y', 'bench', 'substitute', 'reserve'}


def get_recommended_skills(position: str, base_skills: str, added_skills: str, max_total_skills: int = 15, is_bench: bool = False) -> list:
    """Trả về danh sách skills được đề xuất cho một vị trí.
    Nếu là bench player, skill thứ 5 luôn cố định là Super Sub và không dựa vào bảng priority.
    """
    if position not in POSITION_SKILLS_PRIORITY:
        return []

    all_current_skills = get_all_skills(base_skills, added_skills)
    current_skills_normalized = [normalize_skill_name(s) for s in all_current_skills]

    if is_bench:
        priority_skills = [
            s for s in POSITION_SKILLS_PRIORITY[position]
            if normalize_skill_name(s) != normalize_skill_name('Super Sub')
        ]
        missing_priority = [
            s for s in priority_skills
            if normalize_skill_name(s) not in current_skills_normalized
        ]

        fixed_super_sub = []
        if normalize_skill_name('Super Sub') not in current_skills_normalized:
            fixed_super_sub = ['Super Sub']

        required_slots = max_total_skills - len(fixed_super_sub)
        missing_priority = missing_priority[:required_slots]

        return (missing_priority + fixed_super_sub)[:max_total_skills]

    current_count = len(all_current_skills)
    remaining_slots = max_total_skills - current_count

    if remaining_slots <= 0:
        return []

    priority_skills = POSITION_SKILLS_PRIORITY[position]
    missing_skills = [s for s in priority_skills
                     if normalize_skill_name(s) not in current_skills_normalized]

    return missing_skills[:remaining_slots]


def get_bench_target_skills(position: str, base_skills: str, added_skills: str, remaining_slots: int) -> list:
    """Tạo target cho bench: luôn ép Super Sub vào slot cuối nếu chưa có."""
    if remaining_slots <= 0:
        return []

    all_missing = get_recommended_skills(position, base_skills, added_skills, 15, is_bench=True)
    if not all_missing:
        return []

    existing = [normalize_skill_name(s) for s in get_all_skills(base_skills, added_skills)]
    if normalize_skill_name('Super Sub') not in existing:
        non_super = [s for s in all_missing if normalize_skill_name(s) != normalize_skill_name('Super Sub')]
        return (non_super[:max(0, remaining_slots - 1)] + ['Super Sub'])[:remaining_slots]

    return all_missing[:remaining_slots]


def get_skill_targets_for_player(row, default_max=5):
    """Trả về danh sách skills cần ưu tiên cho player, tùy theo bench mode."""
    p_pos = str(row.get('Position', '')).strip()
    p_skills = str(row.get('Skills', ''))
    p_added = str(row.get('Added Skills', ''))
    bench_mode = is_bench_player(row.get('Is Bench', False))
    if bench_mode:
        return get_recommended_skills(p_pos, p_skills, p_added, default_max, is_bench=True)
    return get_recommended_skills(p_pos, p_skills, p_added, default_max)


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

@st.cache_data(ttl=0)
def get_all_known_skills():
    """Get all unique skills from POSITION_SKILLS_PRIORITY"""
    all_skills = set()
    for skills_list in POSITION_SKILLS_PRIORITY.values():
        all_skills.update(skills_list)
    return sorted(list(all_skills))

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

# --- SKILL INVENTORY MANAGEMENT (Google Sheets) ---
@st.cache_data(ttl=10)
def get_inventory_from_gsheet():
    """Read skill inventory from Google Sheets"""
    try:
        client = get_gsheet_connection()
        spreadsheet = client.open_by_key(st.secrets["spreadsheet_id"])
        
        # Tìm hoặc tạo sheet "Skill_Inventory"
        try:
            sheet = spreadsheet.worksheet("Skill_Inventory")
        except:
            # Nếu chưa có sheet, tạo mới
            sheet = spreadsheet.add_worksheet(title="Skill_Inventory", rows=100, cols=2)
            sheet.update([["Skill Name", "Quantity"]])
            return {}
        
        data = sheet.get_all_records()
        
        if not data:
            return {}
        
        # Convert to dict
        inventory = {}
        for row in data:
            skill_name = str(row.get('Skill Name', '')).strip()
            quantity = row.get('Quantity', 0)
            
            if skill_name:
                try:
                    inventory[skill_name] = int(quantity)
                except:
                    inventory[skill_name] = 0
        
        return inventory
        
    except Exception as e:
        st.error(f"❌ Error reading inventory from Google Sheets: {e}")
        return {}

def save_skill_inventory_to_gsheet(inventory):
    """Save skill inventory to Google Sheets"""
    try:
        client = get_gsheet_connection()
        spreadsheet = client.open_by_key(st.secrets["spreadsheet_id"])
        
        # Tìm hoặc tạo sheet
        try:
            sheet = spreadsheet.worksheet("Skill_Inventory")
        except:
            sheet = spreadsheet.add_worksheet(title="Skill_Inventory", rows=100, cols=2)
        
        # Prepare data
        rows = [["Skill Name", "Quantity"]]
        for skill_name, quantity in sorted(inventory.items()):
            if quantity > 0:  # Chỉ lưu skills có số lượng > 0
                rows.append([skill_name, int(quantity)])
        
        # Clear and update
        sheet.clear()
        sheet.update(rows)
        
        # Clear cache để load lại data mới
        st.cache_data.clear()
        
        return True
        
    except Exception as e:
        st.error(f"❌ Error saving inventory: {e}")
        return False

# --- GK INVENTORY SYSTEM ---
GK_SKILLS_PRIORITY_LIST = [
    "GK Low Punt", "GK High Punt", "GK Long Throw", "GK Penalty Saver", 
    "Fighting Spirit", "Low Lofted Pass", "One-touch Pass", "Through Passing", 
    "Weighted Pass", "Outside Curler", "Sole Control", "Heel Trick", "Captaincy"
]

@st.cache_data(ttl=10)
def get_gk_inventory_from_gsheet():
    """Read GK skill inventory separately"""
    try:
        client = get_gsheet_connection()
        spreadsheet = client.open_by_key(st.secrets["spreadsheet_id"])
        
        try:
            sheet = spreadsheet.worksheet("GK_Inventory")
        except:
            # Nếu chưa có, tạo mới và KHỞI TẠO list skill mặc định = 0
            sheet = spreadsheet.add_worksheet(title="GK_Inventory", rows=50, cols=2)
            # Init data
            rows = [["Skill Name", "Quantity"]]
            for skill in GK_SKILLS_PRIORITY_LIST:
                rows.append([skill, 0])
            sheet.update(rows)
            return {k: 0 for k in GK_SKILLS_PRIORITY_LIST}
        
        data = sheet.get_all_records()
        inventory = {k: 0 for k in GK_SKILLS_PRIORITY_LIST} # Default 0
        
        for row in data:
            skill = str(row.get('Skill Name', '')).strip()
            qty = row.get('Quantity', 0)
            if skill: inventory[skill] = int(qty)
            
        return inventory
    except Exception as e:
        st.error(f"❌ GK Inventory error: {e}")
        return {}

def save_gk_inventory_to_gsheet(inventory):
    """Save GK inventory"""
    try:
        client = get_gsheet_connection()
        spreadsheet = client.open_by_key(st.secrets["spreadsheet_id"])
        try:
            sheet = spreadsheet.worksheet("GK_Inventory")
        except:
            sheet = spreadsheet.add_worksheet(title="GK_Inventory", rows=50, cols=2)
        
        rows = [["Skill Name", "Quantity"]]
        for skill, qty in inventory.items():
            rows.append([skill, int(qty)])
        
        sheet.clear()
        sheet.update(rows)
        st.cache_data.clear()
        return True
    except Exception as e:
        st.error(f"❌ Error saving GK inventory: {e}")
        return False

def update_inventory_count(skill_name, delta, is_gk=False):
    """Hàm update thông minh: Tự chọn kho dựa vào is_gk"""
    try:
        if is_gk:
            inventory = get_gk_inventory_from_gsheet()
        else:
            inventory = get_inventory_from_gsheet()
            
        current = inventory.get(skill_name, 0)
        new_count = max(0, current + delta)
        inventory[skill_name] = new_count
        
        if is_gk:
            return save_gk_inventory_to_gsheet(inventory)
        else:
            return save_skill_inventory_to_gsheet(inventory)
    except Exception as e:
        st.error(f"⚠️ Update error: {e}")
        return False

def get_inventory():
    """Get inventory (with cache)"""
    return get_inventory_from_gsheet()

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
# 1. DANH SÁCH SƠ ĐỒ (LOGIC CHỌN NGƯỜI)
# ==========================================
FORMATIONS = {
    # 4 Hậu vệ
    "4-2-1-3 (Standard)":   ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "AMF", "LWF", "RWF", "CF"],
    "4-3-3 (Holding)":      ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "CMF", "LWF", "RWF", "CF"],
    "4-3-3 (Attack)":       ["GK", "LB", "CB", "CB", "RB", "DMF", "AMF", "AMF", "LWF", "RWF", "CF"],
    "4-3-3 (False 9)":      ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "CMF", "LWF", "RWF", "SS"],
    "4-3-1-2 (2 CF, 1 SS)": ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "CMF", "SS", "CF", "CF"],
    "4-2-3-1 (Wide)":       ["GK", "LB", "CB", "CB", "RB", "DMF", "DMF", "AMF", "LMF", "RMF", "CF"],
    "4-2-3-1 (Control)":    ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "AMF", "LWF", "RWF", "CF"],
    "4-2-3-1 (Flat)":       ["GK", "LB", "CB", "CB", "RB", "CMF", "CMF", "AMF", "LMF", "RMF", "CF"],
    "4-4-2 (Flat)":         ["GK", "LB", "CB", "CB", "RB", "LMF", "RMF", "CMF", "CMF", "CF", "CF"],
    "4-2-4 (Pressing)":     ["GK", "LB", "CB", "CB", "RB", "CMF", "CMF", "LWF", "RWF", "CF", "CF"],
    "4-2-4 (Pressing-Defensive)":     ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "LWF", "RWF", "CF", "CF"],
    "4-2-2-2 (Magic Box)":  ["GK", "LB", "CB", "CB", "RB", "DMF", "DMF", "AMF", "AMF", "CF", "CF"],
    "4-3-1-2 (Diamond)":    ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "CMF", "AMF", "CF", "CF"],
    "4-1-2-3 (2 CF, 1 SS)": ["GK", "LB", "CB", "CB", "RB", "DMF", "AMF", "AMF", "SS", "CF", "CF"],
    "4-3-2-1 (Xmas Tree)":  ["GK", "LB", "CB", "CB", "RB", "DMF", "CMF", "CMF", "AMF", "AMF", "CF"],
    "4-1-4-1 (Solid Mid)":  ["GK", "LB", "CB", "CB", "RB", "DMF", "LMF", "RMF", "CMF", "CMF", "CF"],

    # 3 Hậu vệ
    "3-5-2 (Possession)":   ["GK", "CB", "CB", "CB", "LMF", "RMF", "DMF", "CMF", "AMF", "CF", "CF"],
    "3-4-3 (Standard)":     ["GK", "CB", "CB", "CB", "LMF", "RMF", "CMF", "CMF", "LWF", "RWF", "CF"],
    "3-4-3 (Defensive)":     ["GK", "CB", "CB", "CB", "LMF", "RMF", "DMF", "DMF", "LWF", "RWF", "CF"],
    "3-4-3 (Pressing)":     ["GK", "CB", "CB", "CB", "LMF", "RMF", "DMF", "CMF", "LWF", "RWF", "CF"],
    "3-4-1-2 (Classic)":    ["GK", "CB", "CB", "CB", "LMF", "RMF", "CMF", "CMF", "AMF", "CF", "CF"],
    "3-2-4-1 (Box Mid)":    ["GK", "CB", "CB", "CB", "DMF", "DMF", "AMF", "AMF", "LMF", "RMF", "CF"],
    "3-4-2-1 (Xabi Ball)":  ["GK", "CB", "CB", "CB", "LMF", "RMF", "CMF", "CMF", "AMF", "AMF", "CF"],

    # 5 Hậu vệ
    "5-4-1 (Low Block)":    ["GK", "LB", "CB", "CB", "CB", "RB", "LMF", "RMF", "DMF", "CMF", "CF"],
    "5-2-3 (Counter)":      ["GK", "LB", "CB", "CB", "CB", "RB", "DMF", "DMF", "LWF", "RWF", "CF"],
    "5-3-2 (Solid)":        ["GK", "LB", "CB", "CB", "CB", "RB", "DMF", "CMF", "CMF", "CF", "CF"],
}

# ==========================================
# 2. TỌA ĐỘ HIỂN THỊ (PIXEL PERFECT) - ĐÃ CẬP NHẬT
# ==========================================
# Cấu trúc: (Top%, Left%)
# Top: Càng lớn càng gần đáy (Hậu vệ), Càng nhỏ càng gần đỉnh (Tiền đạo)
# Left: 0 (Trái) -> 50 (Giữa) -> 100 (Phải)

FORMATION_COORDS = {
    # --- 4 HẬU VỆ ---
    "4-2-1-3 (Standard)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), 
        (65, 40), (65, 60), # DMF & CMF ngang hàng nhau (Top 65)
        (45, 50),           # AMF chính giữa
        (25, 15), (25, 85), (15, 50)
    ],
    "4-3-1-2 (2 CF, 1 SS)":[
        (92, 50), (78, 15), (82, 38), (82, 62), (78, 85), (68, 50), (50, 30), (50, 70), (20, 50), (15, 35), (15, 65)
    ],
    "4-3-3 (Holding)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (68, 50), (50, 30), (50, 70), (25, 15), (25, 85), (15, 50)
    ],
    "4-3-3 (Attack)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (68, 50), (40, 30), (40, 70), (25, 15), (25, 85), (15, 50)
    ],
    "4-3-3 (False 9)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (68, 50), (50, 30), (50, 70), (20, 15), (20, 85), (28, 50)
    ],
    "4-2-3-1 (Wide)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (65, 40), (65, 60), (45, 50), (35, 12), (35, 88), (15, 50)
    ],
    "4-2-3-1 (Control)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), 
        (65, 40), (65, 60), # Update: DMF (40) và CMF (60) ngang hàng nhau tại Top 65
        (45, 50),           # Update: AMF chính giữa
        (25, 20), (25, 80), (15, 50)
    ],
    "4-2-3-1 (Flat)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (60, 40), (60, 60), (45, 50), (35, 12), (35, 88), (15, 50)
    ],
    "4-4-2 (Flat)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (45, 10), (45, 90), (55, 35), (55, 65), (15, 35), (15, 65)
    ],
    "4-2-4 (Pressing)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (55, 35), (55, 65), (25, 10), (25, 90), (15, 35), (15, 65)
    ],
    "4-2-4 (Pressing-Defensive)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (55, 35), (55, 65), (25, 10), (25, 90), (15, 35), (15, 65)
    ],

    "4-2-2-2 (Magic Box)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (65, 35), (65, 65), (40, 25), (40, 75), (15, 35), (15, 65)
    ],
    "4-3-1-2 (Diamond)": [
        (92, 50), (78, 15), (82, 38), (82, 62), (78, 85), (68, 50), (50, 30), (50, 70), (35, 50), (15, 35), (15, 65)
    ],
    "4-1-2-3 (2 CF, 1 SS)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (65, 50), (40, 30), (40, 70), (25, 50), (15, 30), (15, 70)
    ],
    "4-3-2-1 (Xmas Tree)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (65, 50), (55, 30), (55, 70), (35, 35), (35, 65), (15, 50)
    ],
    "4-1-4-1 (Solid Mid)": [
        (92, 50), (78, 10), (82, 35), (82, 65), (78, 90), (68, 50), (45, 10), (45, 90), (50, 35), (50, 65), (15, 50)
    ],

    # --- 3 HẬU VỆ ---
    "3-5-2 (Possession)": [
        (92, 50), (80, 25), (82, 50), (80, 75), # GK, CBs
        (50, 8), (50, 92),                      # LMF, RMF
        (60, 40), (60, 60),                     # Update: DMF & CMF ngang hàng (Top 60), cân đối 2 bên
        (40, 50),                               # Update: AMF chính giữa (Top 40, Left 50)
        (15, 35), (15, 65)                      # CFs
    ],
    "3-4-3 (Standard)": [
        (92, 50), (80, 25), (82, 50), (80, 75),   # GK, 3 CBs
        (55, 10), (55, 90), (60, 35), (60, 65),   # LMF, RMF, 2 CMs
        (22, 20), (22, 80), (15, 50)               # LWF, CF, RWF
    ],
    "3-4-3 (Pressing)": [
        (92, 50), (78, 25), (80, 50), (78, 75),   # GK, 3 CBs (pushed higher)
        (50, 10), (50, 90), (55, 35), (55, 65),   # wider MFs, higher press
        (18, 20), (18, 80), (12, 50)               # forwards closer to goal
    ],
    "3-4-3 (Defensive)": [
        (92, 50), (82, 25), (84, 50), (82, 75),   # GK, 3 CBs (deep)
        (62, 10), (62, 90), (65, 35), (65, 65),   # MFs sitting deep
        (28, 20), (28, 80), (22, 50)               # forwards deeper starting
    ],
    "3-4-1-2 (Classic)": [
        (92, 50), (80, 25), (82, 50), (80, 75), (50, 10), (50, 90), (60, 35), (60, 65), (40, 50), (15, 35), (15, 65)
    ],
    "3-2-4-1 (Box Mid)": [
        (92, 50), (80, 25), (82, 50), (80, 75), (65, 35), (65, 65), (35, 35), (35, 65), (40, 10), (40, 90), (15, 50)
    ],
    "3-4-2-1 (Xabi Ball)": [
        (92, 50), (80, 25), (82, 50), (80, 75), (50, 8), (50, 92), (65, 35), (65, 65), (30, 30), (30, 70), (15, 50)
    ],

    # --- 5 HẬU VỆ ---
    "5-4-1 (Low Block)": [
        (92, 50), (75, 10), (82, 28), (85, 50), (82, 72), (75, 90), (50, 10), (50, 90), (65, 50), (60, 40), (15, 50)
    ],
    "5-2-3 (Counter)": [
        (92, 50), (75, 10), (82, 28), (85, 50), (82, 72), (75, 90), (60, 35), (60, 65), (25, 15), (25, 85), (15, 50)
    ],
    "5-3-2 (Solid)": [
        (92, 50), (75, 10), (82, 28), (85, 50), (82, 72), (75, 90), (65, 50), (55, 30), (55, 70), (15, 35), (15, 65)
    ],
}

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


PHYSICAL_BODY_STAT_SORT_MODES = {
    'arm_length_desc', 'arm_length_asc',
    'shoulder_width_desc', 'shoulder_width_asc',
    'neck_length_desc', 'neck_length_asc',
    'chest_measurement_desc', 'chest_measurement_asc',
    'neck_size_desc', 'neck_size_asc',
    'shoulder_height_desc', 'shoulder_height_asc',
    'leg_length_desc', 'leg_length_asc',
    'thigh_size_desc', 'thigh_size_asc',
    'waist_size_desc', 'waist_size_asc',
    'arm_size_desc', 'arm_size_asc',
    'calf_size_desc', 'calf_size_asc',
    'leg_coverage_radius_desc', 'leg_coverage_radius_asc',
    'arm_coverage_radius_desc', 'arm_coverage_radius_asc',
    'jumping_height_desc', 'jumping_height_asc',
    'torso_collision_desc', 'torso_collision_asc',
    'leg_length_based_height_desc', 'leg_length_based_height_asc',
}


def _body_stat_field_for_mode(mode_name: str):
    mode_name = str(mode_name or '').strip().lower()
    if not mode_name:
        return None
    mode_name = mode_name.replace('_desc', '').replace('_asc', '')
    mapping = {
        'arm_length': 'Arm Length',
        'shoulder_width': 'Shoulder Width',
        'neck_length': 'Neck Length',
        'chest_measurement': 'Chest Measurement',
        'neck_size': 'Neck Size',
        'shoulder_height': 'Shoulder Height',
        'leg_length': 'Leg Length',
        'thigh_size': 'Thigh Size',
        'waist_size': 'Waist Size',
        'arm_size': 'Arm Size',
        'calf_size': 'Calf Size',
        'leg_coverage_radius': 'Leg Coverage Radius',
        'arm_coverage_radius': 'Arm Coverage Radius',
        'jumping_height': 'Jumping Height',
        'torso_collision': 'Torso Collision',
        'leg_length_based_height': 'Leg Length Based Height',
    }
    return mapping.get(mode_name)


def is_physical_body_stat_mode(mode_name: str) -> bool:
    return _body_stat_field_for_mode(mode_name) is not None and str(mode_name or '').lower() in PHYSICAL_BODY_STAT_SORT_MODES


def _coerce_numeric_stat(value):
    if value is None or str(value).strip() == '':
        return None
    try:
        cleaned = re.sub(r'[^\d.-]', '', str(value).replace(',', '.'))
        if cleaned in ('', '-', '.', '-.'):
            return None
        numeric = float(cleaned)
        return numeric if np.isfinite(numeric) else None
    except Exception:
        return None


def _get_squad_total_boosted_rating(squad):
    """
    Calculate total boosted rating for entire 23-player squad.
    Used as objective function for Beam Search.
    """
    final_ratings = _calculate_squad_final_ratings(squad)
    return sum(rating for _, rating in final_ratings)


def _get_squad_target_stat_score(squad, sort_mode):
    if not is_physical_body_stat_mode(sort_mode):
        return _get_squad_total_boosted_rating(squad)

    field_name = _body_stat_field_for_mode(sort_mode)
    if not field_name:
        return _get_squad_total_boosted_rating(squad)

    values = []
    for player in squad:
        if not player.get('Player') or player.get('Player') == '---':
            continue
        data = player.get('Data', {}) or {}
        value = (
            data.get(field_name)
            if field_name in data
            else data.get(field_name.lower().replace(' ', '_'))
        )
        if value is None and 'Data' in player:
            value = player.get(field_name)
        numeric = _coerce_numeric_stat(value)
        if numeric is not None and numeric != 0:
            values.append(float(numeric))

    if not values:
        return 0.0
    return sum(values) / len(values)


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
        if is_physical_body_stat_mode(sort_mode):
            field_name = _body_stat_field_for_mode(sort_mode)
            raw_value = None
            if field_name and field_name in data:
                raw_value = data.get(field_name)
            elif field_name:
                raw_value = data.get(field_name.lower().replace(' ', '_'))
            numeric = _coerce_numeric_stat(raw_value)
            if numeric is not None and numeric != 0:
                selection_score = float(numeric)
                if sort_mode.endswith('_asc'):
                    selection_score = max(1.0, float(player.get('Build_Score', 1000.0)) - numeric)
            else:
                selection_score = -1e9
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
                # Prefer the natural position only when final rating is identical.
                natural_position_bonus = 0.0001 if required_position == primary else 0
                cost_matrix[player_idx, slot_idx] = -(selection_score + natural_position_bonus)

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
                    main_pos_bonus = 0.0001 if req_pos == p_main_pos else 0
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
        if mode_name in ['bmi_desc', 'bmi_asc']:
            return 'BMI', 'desc' if mode_name.endswith('desc') else 'asc'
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

        if is_physical_body_stat_mode(sort_mode):
            field_name = _body_stat_field_for_mode(sort_mode)
            if field_name is None:
                base = eff_rating
            else:
                raw_val = row.get(field_name)
                if raw_val is None:
                    raw_val = row.get(field_name.lower().replace(' ', '_'))
                if raw_val is None:
                    raw_val = row.get(field_name.upper())
                numeric_val = _coerce_numeric_stat(raw_val)
                if numeric_val is None or numeric_val == 0:
                    return -1e9
                base = float(numeric_val)
                if sort_mode.endswith('_asc'):
                    scale = max(1.0, float(row.get('_sort_field_max', numeric_val + 1.0)))
                    base = max(1.0, scale - numeric_val)
            return base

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
        elif sort_mode.startswith('bmi'):
            h_m = row.get('Height_num', 0) / 100.0
            w = row.get('Weight_num', 0)
            if h_m < 1.0 or w < 30:
                base = 0.0
            else:
                bmi = w / (h_m ** 2)
                base = (bmi * 1000) + rating_bonus if sort_mode == 'bmi_desc' else max(1.0, max_value - bmi) + rating_bonus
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
# CẬP NHẬT LOGIC: AUTO BUILD (FIX LỖI BMI/HEIGHT/WEIGHT)
# ==========================================

def auto_build_squad(df, formation_name, sort_mode='rating_desc', filter_col=None, filter_val=None):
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

    if is_physical_body_stat_mode(sort_mode):
        body_field = _body_stat_field_for_mode(sort_mode)
        if body_field:
            numeric_values = pool_df[body_field].apply(_coerce_numeric_stat)
            valid_mask = numeric_values.notna() & (numeric_values != 0)
            pool_df = pool_df[valid_mask].copy()
            if pool_df.empty:
                return []
            pool_df['_sort_field_max'] = float(numeric_values[valid_mask].max()) + 1.0

    # Start from each card's base rating. Booster ratings depend on the 23 players
    # that are actually selected, so inventory-wide effective ratings are not a
    # valid objective for the first squad build.
    pool_df['_build_rating'] = pool_df['Rating']

    # Sort sơ bộ
    pool_df = pool_df.sort_values(['_build_rating', 'Epic_Priority'], ascending=[False, True])
    pool_df = pool_df.drop_duplicates(subset=['Player'], keep='first')
    pool_df = pool_df.reset_index(drop=True)

    # --- LOGIC UNITED NATIONS ---
    if sort_mode == 'united_nations':
        # BƯỚC 1: Sort toàn bộ theo Rating
        pool_df = pool_df.sort_values(['Rating', 'Epic_Priority'], ascending=[False, True])

        # BƯỚC 2: Lấy đại diện XUẤT SẮC NHẤT mỗi quốc gia
        pool_df_nations = pool_df.drop_duplicates(subset=['Nation'], keep='first').copy()

        # BƯỚC 3: Đảm bảo có GK
        if 'GK' not in pool_df_nations['Position'].values:
            current_nations = pool_df_nations['Nation'].unique()
            extra_gks = pool_df[(pool_df['Position'] == 'GK') &
                               (~pool_df['Nation'].isin(current_nations))]
            extra_gks = extra_gks.sort_values('Rating', ascending=False).head(3)
            pool_df_nations = pd.concat([pool_df_nations, extra_gks]).reset_index(drop=True)

        pool_df = pool_df_nations.reset_index(drop=True)

    required_positions = FORMATIONS.get(formation_name, [])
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
        if mode_name in ['bmi_desc', 'bmi_asc']:
            return 'BMI', 'desc' if mode_name.endswith('desc') else 'asc'
        if '_' in mode_name:
            field, direction = mode_name.rsplit('_', 1)
            return field.lower(), direction.lower()
        return None, 'desc'

    def calculate_score(row):
        eff_rating = row['_build_rating']
        rating_bonus = eff_rating / 100000.0

        if is_physical_body_stat_mode(sort_mode):
            field_name = _body_stat_field_for_mode(sort_mode)
            if field_name is None:
                return eff_rating
            raw_val = row.get(field_name)
            if raw_val is None:
                raw_val = row.get(field_name.lower().replace(' ', '_'))
            if raw_val is None:
                raw_val = row.get(field_name.upper())
            numeric = _coerce_numeric_stat(raw_val)
            if numeric is None or numeric == 0:
                return ERROR_SCORE
            if sort_mode.endswith('_asc'):
                scale = float(row.get('_sort_field_max', numeric + 1.0))
                return max(1.0, scale - numeric)
            return float(numeric)

        if sort_mode == 'rating_desc':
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
        elif 'bmi' in sort_mode:
            h_m = row['Height_num'] / 100.0; w = row['Weight_num']
            if h_m < 1.0 or w < 30: return ERROR_SCORE
            bmi = w / (h_m ** 2)
            if sort_mode == 'bmi_desc': return (bmi * 1000) + rating_bonus
            return max(1.0, 100.0 - bmi) * 1000 + rating_bonus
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
        elif '_' in sort_mode:
            field, direction = _resolve_sort_field(sort_mode)
            if field is None:
                return eff_rating
            if field in ['height_num', 'weight_num', 'age_num']:
                val = row.get(field, 0.0)
            elif field == 'bmi':
                h_m = row['Height_num'] / 100.0
                w = row['Weight_num']
                if h_m < 1.0 or w < 30:
                    return ERROR_SCORE
                val = w / (h_m ** 2)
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
                    main_pos_bonus = 0.0001 if req_pos == p_main_pos else 0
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

        if is_physical_body_stat_mode(sort_mode):
            _useful = {'LB', 'RB', 'DMF', 'CMF', 'LWF', 'RWF', 'SS', 'CF', 'AMF', 'LMF', 'RMF'}
            def _is_cb_versatile(row):
                secs = {s.strip().upper() for s in str(row.get('Secondary Positions', '')).split(',') if s.strip()}
                return bool(secs.intersection(_useful))
            remaining_pool['_cb_versatile'] = remaining_pool.apply(_is_cb_versatile, axis=1)
        else:
            remaining_pool['_cb_versatile'] = False

        for _ in range(MAX_BENCH):
            if remaining_pool.empty:
                break

            mask = remaining_pool['_fits_formation']

            if gk_on_bench_count >= 1:
                mask = mask & (remaining_pool['_pos'] != 'GK')

            if is_physical_body_stat_mode(sort_mode):
                pass
            elif any(key in sort_mode.lower() for key in ('height', 'weight', 'bmi', 'leg', 'torso', 'arm', 'core', 'strength', 'speed', 'acceleration', 'jump', 'stamina')):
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
        final_squad, pool_df = _select_squad(pool_df)
        if not final_squad:
            break

        signature = tuple(sorted(
            p.get('Player', '') for p in final_squad
            if p.get('Player') and p['Player'] != '---'
        ))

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
    
    # Use default formation for position assignment structure
    default_formation = '4-2-3-1 (Wide)'
    required_positions = FORMATIONS[default_formation]
    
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
    best_squad = []
    best_formation_name = ""

    # Hằng số phạt cho mỗi vị trí thiếu
    MISSING_PENALTY = 1_000_000_000

    # Quét qua toàn bộ sơ đồ
    for form_name in FORMATIONS.keys():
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
        if sort_mode == 'rating_desc':
            # Choose the formation with the strongest legal XI first. The
            # complete 23-player rating remains the tie-breaker below.
            current_objective = starter_boosted_total
        elif sort_mode == 'rating_asc':
            current_objective = -starter_boosted_total
        else:
            # Preserve the requested non-rating criterion (height, age, etc.).
            current_objective = build_score

        # --- TÍNH ĐIỂM TỔNG HỢP ---
        if missing_count == 0:
            current_total_score = current_objective
        else:
            current_total_score = current_objective - (missing_count * MISSING_PENALTY)

        # --- TÍNH TOÁN POSITION FIDELITY ---
        current_main_pos_count = 0
        for p in valid_starters:
            assigned_pos = str(p.get('Position', '')).strip().upper()
            real_pos = str(p.get('Real_Position', '')).strip().upper()
            if assigned_pos == real_pos:
                current_main_pos_count += 1

        # --- LOGIC SO SÁNH ---
        if current_total_score > best_score + 0.01:
            best_score = current_total_score
            best_boosted_total = boosted_total
            best_main_pos_count = current_main_pos_count
            best_squad = squad
            best_formation_name = form_name
        elif abs(current_total_score - best_score) <= 0.01:
            if boosted_total > best_boosted_total or (
                boosted_total == best_boosted_total and current_main_pos_count > best_main_pos_count
            ):
                best_score = current_total_score
                best_boosted_total = boosted_total
                best_main_pos_count = current_main_pos_count
                best_squad = squad
                best_formation_name = form_name

    return best_formation_name, best_squad




def render_pitch_view(squad_list, formation_name="", sort_mode='rating_desc'):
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
    elif sort_mode.startswith('bmi'):
        highlight_type = 'BMI'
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
    elif highlight_type == 'BMI':
        def get_bmi(p):
            h = get_sort_value(p, 'Height') / 100.0; w = get_sort_value(p, 'Weight')
            return w / (h**2) if h > 0 else 0
        subs = sorted(raw_subs, key=get_bmi, reverse=is_reverse)
    elif highlight_type == 'Ambidextrous': subs = sorted(raw_subs, key=lambda x: x.get('Score', 0), reverse=True)
    elif highlight_type not in ['Type', 'Nation', None]:
        subs = sorted(raw_subs, key=lambda x: get_sort_value(x, highlight_type), reverse=is_reverse)
    else: subs = sorted(raw_subs, key=lambda x: x.get('Rating', 0), reverse=True)

    # --- 4. HTML GENERATOR ---
    def create_card_html(p, top=None, left=None, is_sub=False):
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
            booster_badge = (
                '<div style="position:absolute; top:2px; left:2px; background:#7c3aed; '
                'color:white; font-size:7px; font-weight:bold; padding:1px 4px; '
                'border-radius:3px; z-index:21;">&#9889;</div>'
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
        elif highlight_type == 'BMI':
            try:
                h = float(re.sub(r'[^\d.]', '', str(get_data_value('Height') or '0'))) / 100.0
                w = float(re.sub(r'[^\d.]', '', str(get_data_value('Weight') or '0')))
                if h > 0:
                    val_display = f"{(w/(h**2)):.1f}"
                    metric_label = 'BMI'
            except:
                pass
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
            card_class = "card-sub"
        else:
            z_idx = int(top) if top else 10
            position_css = f"top: {top}%; left: {left}%; transform: translate(-50%, -50%); z-index: {z_idx};"
            card_class = "card-pitch"

        badge_html = ""
        if val_display:
            label_html = f"<span style='color:#94a3b8; margin-right:3px; font-weight:500'>{metric_label}:</span>" if metric_label else ""
            badge_html = f'<div style="position:absolute; bottom:24px; left:50%; transform:translateX(-50%); background:rgba(15,23,42,0.95); color:{stat_color}; font-size:9px; font-weight:700; padding:1px 8px; border-radius:10px; border:1px solid rgba(255,255,255,0.2); z-index:20; white-space:nowrap; display:flex; align-items:center; box-shadow:0 2px 4px rgba(0,0,0,0.5);">{label_html}<span>{val_display}</span></div>'

        if p['Player'] == "---": return f'<div class="empty-slot {card_class}" style="{position_css}"></div>'

        return f"""
        <div class="p-card {card_class}" style="{position_css}; --accent: {accent}; --shadow: {shadow};">
            {booster_badge}
            {badge_html}
            <div class="p-bg"></div>
            <div class="p-header"><span class="p-pos">{pos}</span><span class="p-rating" style="color: {accent}">{rating}</span></div>
            <div class="p-img-box"><img src="{img}" loading="lazy" onerror="this.src='https://pesdb.net/assets/img/card/f0.png'"></div>
            <div class="p-name">{display_name}</div>
        </div>
        """

    # =========================================================================
    # 🔥 LOGIC SẮP XẾP VỊ TRÍ - FIX LỖI TỌA ĐỘ
    # =========================================================================
    html_starters = ""
    
    # Lấy tọa độ từ mapping
    coords = FORMATION_COORDS.get(formation_name)

    # 🛑 SAFE FALLBACK: Nếu không tìm thấy tọa độ, dùng tạm sơ đồ 4-4-2 chuẩn để không bị vỡ hình
    if not coords or len(coords) != 11:
        # Default 4-4-2 Flat coords
        coords = [
            (92, 50), # GK
            (78, 10), (82, 35), (82, 65), (78, 90), # LB-CB-CB-RB
            (45, 10), (45, 90), # LMF-RMF
            (55, 35), (55, 65), # CMF-CMF
            (15, 35), (15, 65)  # CF-CF
        ]

    # Render với tọa độ cứng (đảm bảo đẹp)
    for i, p in enumerate(starters):
        if i < 11:
            t, l = coords[i]
            html_starters += create_card_html(p, t, l)

    # =========================================================================

    html_subs = "".join([create_card_html(p, is_sub=True) for p in subs])
    rows_desktop = math.ceil(len(subs) / 8)
    final_iframe_height = 800 + 60 + (rows_desktop * 130)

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
        .p-bg { position: absolute; top: 0; left: 0; width: 100%; height: 100%; background: linear-gradient(180deg, rgba(30,41,59,0.9) 0%, rgba(15,23,42,1) 100%); backdrop-filter: blur(4px); border: 1px solid rgba(255,255,255,0.15); border-bottom: 3px solid var(--accent); border-radius: 6px; box-shadow: 0 4px 15px rgba(0,0,0,0.5); }
        .p-header { position: absolute; top: 3px; left: 3px; right: 3px; display: flex; justify-content: space-between; align-items: center; z-index: 3; }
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
        @media only screen and (max-width: 600px) { .pitch { height: 600px; } .p-card { width: 65px; height: 90px; } .card-sub { width: 60px; height: 85px; } .p-rating { font-size: 14px; } .p-pos { font-size: 8px; } .p-img-box { height: 65px; bottom: 18px; } .p-name { height: 18px; font-size: 9px; } }
    </style>
    """
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head><meta name="viewport" content="width=device-width, initial-scale=1.0">{css}</head>
    <body>
        <div class="container">
            <div class="pitch">
                <div class="lines"><div class="center-circle"></div><div class="half-line"></div><div class="box-top"></div><div class="box-bot"></div></div>
                {html_starters}
            </div>
            <div class="bench"><div class="bench-title">Substitutes ({len(subs)})</div><div class="bench-grid">{html_subs}</div></div>
        </div>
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
    "Uruguay", "Japan"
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


# ==================== PESDB SCRAPER ====================
# Current PESDB player URLs use the slugged format:
# https://pesdb.net/efootball/players/marc-guehi-52902186057942
PESDB_PLAYER_URL_BASE = "https://pesdb.net/efootball/players/"
PESDB_IMAGE_URL_BASE = "https://pesdb.net/assets/img/card/"
BODY_MODEL_FIELDS = [
    'Arm Length', 'Shoulder Width', 'Neck Length', 'Chest Measurement',
    'Neck Size', 'Shoulder Height', 'Leg Length', 'Thigh Size', 'Waist Size',
    'Arm Size', 'Calf Size', 'Leg Coverage Radius', 'Arm Coverage Radius',
    'Jumping Height', 'Torso Collision', 'Leg Length Based Height'
]


def normalize_body_model_value(value):
    """Restore body-model values saved as fixed-point tenths in the sheet."""
    try:
        number = float(str(value).strip().replace(',', '.'))
    except (TypeError, ValueError):
        return value

    if number >= 500:
        number /= 10
    return f'{number:.1f}'


def calculate_physics_fields(info: dict) -> dict:
    """Calculate the five physics fields from values scraped from PESDB."""
    def number(field):
        try:
            return float(str(info.get(field, '')).replace(',', '.'))
        except (TypeError, ValueError):
            return None

    height = number('Height')
    leg_length = number('Leg Length')
    shoulder_width = number('Shoulder Width')
    arm_length = number('Arm Length')
    chest_size = number('Chest Measurement')
    thigh_size = number('Thigh Size')
    waist_size = number('Waist Size')
    jump = number('Jump')
    calculated = {}

    if height is not None and leg_length is not None:
        calculated['Leg Coverage Radius'] = round(
            0.16 * height + 0.7 * height * (0.56 + 0.03 * (leg_length / 14)) * 2, 1
        )
        calculated['Leg Length Based Height'] = round(height + leg_length - 7, 1)
    if height is not None and shoulder_width is not None and arm_length is not None:
        calculated['Arm Coverage Radius'] = round(
            (0.23 + (shoulder_width / 14) * 0.02) * 0.7 * 0.5 * height * 2
            + height * (0.35 + (arm_length / 14) * 0.04) * 2, 1
        )
    if height is not None and shoulder_width is not None and None not in (chest_size, thigh_size, waist_size):
        calculated['Torso Collision'] = round(
            (0.26 + (shoulder_width / 14) * 0.032) * height * 0.7
            + (((chest_size + thigh_size + waist_size) / 42) * 0.115 + 1)
            * height * 0.27 * 0.3, 1
        )
    if height is not None and jump is not None:
        calculated['Jumping Height'] = round(height + 55.6 + 0.666 * (jump - 40), 1)
    return calculated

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


def extract_full_player_info(player_url: str) -> dict:
    """Primary player extraction entry point. PESDB is the only supported source."""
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
        'Jump': '',
        'Foot': '',
        'Weak Foot Usage': '',
        'Weak Foot Accuracy': '',
        'Form': '',
        'Injury Resistance': '',
        'Player_Type': 'NON-EPIC',
    }
    for field_name in BODY_MODEL_FIELDS:
        default_info[field_name] = ''

    try:
        normalized = str(player_url or '').strip()
        if not normalized:
            return default_info

        pesdb_url = _build_pesdb_player_url(normalized)
        if not pesdb_url or not str(pesdb_url).startswith('http'):
            return default_info

        try:
            html = fetch_pesdb_raw_html(pesdb_url)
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
                'jump': 'Jump',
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
            info['Skills'] = extract_player_skills(pesdb_url)
            info['Player_Type'] = normalize_player_type(extract_card_type_from_html(soup))
            info['Rating'] = extract_max_level_rating(pesdb_url, card_type=info.get('Player_Type'), base_html=html) or info.get('Rating', 0)

            strength_rows = _find_section_rows(soup, ['strength', 'athleticism'])
            for row in strength_rows:
                cells = row.find_all(['th', 'td'])
                if len(cells) < 2:
                    continue
                stat_name = re.sub(r'\s+', ' ', cells[0].get_text(' ', strip=True)).strip().lower()
                if stat_name in {'jump', 'jumping'}:
                    info['Jump'] = _clean_numeric_field(cells[-1].get_text(' ', strip=True))
                    break
            if not str(info.get('Jump', '')).strip():
                for term_tag in soup.select('dt'):
                    stat_name = re.sub(r'\s+', ' ', term_tag.get_text(' ', strip=True)).strip().lower()
                    if stat_name not in {'jump', 'jumping'}:
                        continue
                    value_tag = term_tag.find_next_sibling('dd') or term_tag.find_next('dd')
                    if value_tag:
                        info['Jump'] = _clean_numeric_field(value_tag.get_text(' ', strip=True))
                        break
            if not str(info.get('Jump', '')).strip():
                jump_match = re.search(
                    r'<(?:term|dt)[^>]*>\s*(?:Jump|Jumping)\s*</(?:term|dt)>.*?'
                    r'<(?:definition|dd)[^>]*>\s*([^<]+?)\s*</(?:definition|dd)>',
                    html,
                    flags=re.IGNORECASE | re.DOTALL
                )
                if jump_match:
                    info['Jump'] = _clean_numeric_field(jump_match.group(1))
            if not str(info.get('Jump', '')).strip():
                for ability_row in soup.select('.ability-row'):
                    labels = ability_row.find_all(['span', 'strong'])
                    if len(labels) >= 2 and labels[0].get_text(' ', strip=True).lower() in {'jump', 'jumping'}:
                        info['Jump'] = _clean_numeric_field(labels[-1].get_text(' ', strip=True))
                        break

            model_rows = _find_section_rows(soup, ['player model'])
            for row in model_rows:
                cells = row.find_all(['th', 'td'])
                if len(cells) < 2:
                    continue
                key = re.sub(r'\s+', ' ', cells[0].get_text(' ', strip=True))
                value = re.sub(r'\s+', ' ', cells[1].get_text(' ', strip=True))
                if not key or not value:
                    continue
                for field_name in BODY_MODEL_FIELDS:
                    if key.strip().lower() == field_name.lower():
                        info[field_name] = value
                        break

            for term_tag in soup.select('term, dt'):
                key = re.sub(r'\s+', ' ', term_tag.get_text(' ', strip=True)).strip()
                if key.lower() not in {field.lower() for field in BODY_MODEL_FIELDS}:
                    continue
                value_tag = (
                    term_tag.find_next_sibling(['definition', 'dd'])
                    or term_tag.find_next(['definition', 'dd'])
                )
                if value_tag:
                    value = re.sub(r'\s+', ' ', value_tag.get_text(' ', strip=True)).strip()
                    for field_name in BODY_MODEL_FIELDS:
                        if key.lower() == field_name.lower() and value:
                            info[field_name] = value
                            break

            for field_name in BODY_MODEL_FIELDS:
                if str(info.get(field_name, '')).strip():
                    continue
                field_pattern = re.escape(field_name)
                match = re.search(
                    rf'<(?:term|dt)[^>]*>\s*{field_pattern}\s*</(?:term|dt)>.*?'
                    rf'<(?:definition|dd)[^>]*>\s*([^<]+?)\s*</(?:definition|dd)>',
                    html,
                    flags=re.IGNORECASE | re.DOTALL
                )
                if match:
                    info[field_name] = re.sub(r'\s+', ' ', match.group(1)).strip()

            info.update(calculate_physics_fields(info))
            if info.get('Player') or info.get('Rating') or info.get('Club') or info.get('League'):
                return info
            return default_info
        except Exception as exc:
            default_info['_debug_error'] = f'{type(exc).__name__}: {exc}'
            return default_info
    except Exception as exc:
        default_info['_debug_error'] = f'{type(exc).__name__}: {exc}'
        return default_info


def get_unique_values(df: pd.DataFrame, column: str) -> list:
    if column in df.columns:
        vals = [str(x) for x in df[column].unique() if pd.notna(x) and str(x).strip()]
        return sorted(vals)
    return []


# ------------------- Body Analysis Utilities -------------------
BODY_FEATURE_COLUMNS = [
    'Height', 'Weight', 'Arm Length', 'Shoulder Width', 'Neck Length',
    'Chest Measurement', 'Neck Size', 'Shoulder Height', 'Leg Length',
    'Thigh Size', 'Waist Size', 'Arm Size', 'Calf Size'
]
OPTIONAL_BODY_FEATURE_COLUMNS = ['Leg Length Based Height', 'Torso Collision']
RATIO_FEATURE_COLUMNS = [
    'Arm Length', 'Shoulder Width', 'Neck Length', 'Chest Measurement',
    'Neck Size', 'Shoulder Height', 'Leg Length', 'Thigh Size',
    'Waist Size', 'Arm Size', 'Calf Size'
]
COVERAGE_FEATURES = ['Leg Coverage Radius', 'Arm Coverage Radius']
SCORING_FEATURES = RATIO_FEATURE_COLUMNS + COVERAGE_FEATURES
GK_FEATURES = ['Height', 'Arm Length', 'Shoulder Width', 'Arm Coverage Radius', 'Torso Collision', 'Leg Length Based Height']
GK_OPTIONAL_FEATURES = ['Jumping Height']
MIN_FIT_PLAYERS = 10
MIN_GK_FIT_PLAYERS = 5
DIVERSITY_STD_RATIO_THRESHOLD = 0.3
DIVERSITY_WARNING_FEATURE_RATIO = 0.5
MIN_BASKET_PLAYERS_FOR_CHECK = 3
BODY_COMPARE_MAX_SELECTION = 3


def check_body_columns(df: pd.DataFrame) -> list:
    """Return list of missing required body feature columns."""
    missing = [c for c in BODY_FEATURE_COLUMNS + COVERAGE_FEATURES if c not in df.columns]
    return missing


def _safe_numeric(series):
    return pd.to_numeric(series, errors='coerce')


def _ensure_body_numerics(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    numeric_features = BODY_FEATURE_COLUMNS + OPTIONAL_BODY_FEATURE_COLUMNS + COVERAGE_FEATURES + GK_OPTIONAL_FEATURES
    for c in numeric_features:
        df[f'{c}_num'] = _safe_numeric(df.get(c, pd.Series([None] * len(df))))
    df['Height_num'] = _safe_numeric(df.get('Height', pd.Series([None] * len(df))))
    df['Weight_num'] = _safe_numeric(df.get('Weight', pd.Series([None] * len(df))))
    if 'BMI' in df.columns:
        df['BMI_num'] = _safe_numeric(df['BMI'])
    else:
        df['BMI_num'] = df.apply(
            lambda row: row['Weight_num'] / ((row['Height_num'] / 100) ** 2)
            if pd.notna(row['Weight_num']) and pd.notna(row['Height_num']) and row['Height_num'] > 0 else np.nan,
            axis=1
        )
    return df


def _group_subset(df: pd.DataFrame, group_level: str, chosen_position: str, chosen_style: str) -> pd.DataFrame:
    if group_level == 'Position' and chosen_position and chosen_position != '(All)':
        chosen_upper = chosen_position.strip().upper()
        mask = df['Position'].astype(str).str.upper().str.strip() == chosen_upper
        if 'Secondary Positions' in df.columns:
            sec_mask = df['Secondary Positions'].astype(str).str.upper().str.split(',').apply(
                lambda items: any(chosen_upper == item.strip() for item in items if item.strip())
            )
            mask = mask | sec_mask
        return df[mask].copy()
    if group_level == 'Position Style' and chosen_style and chosen_style != '(All)':
        return df[df['Position Style'] == chosen_style].copy()
    return df.copy()


# Minimal feature registry and position model weights (populated by user/config)
# Feature registry and core features per v3 spec
FEATURE_REGISTRY = (
    BODY_FEATURE_COLUMNS
    + OPTIONAL_BODY_FEATURE_COLUMNS
    + COVERAGE_FEATURES
    + [
        'Height', 'BMI', 'Body Size Composite', 'Jumping Height',
        # ratio forms
        'Leg Length Ratio', 'Arm Length Ratio', 'Shoulder Width Ratio', 'Neck Length Ratio',
        'Chest Measurement Ratio', 'Neck Size Ratio', 'Shoulder Height Ratio', 'Thigh Size Ratio',
        'Waist Size Ratio', 'Arm Size Ratio', 'Calf Size Ratio',
        'Leg Coverage Ratio', 'Arm Coverage Ratio'
    ]
)

CORE_FEATURES = [
    'Height', 'Torso Collision', 'Leg Length Based Height',
    'Leg Length Ratio', 'Arm Length Ratio', 'Shoulder Width Ratio',
    'Neck Length Ratio', 'Leg Coverage Ratio', 'Arm Coverage Ratio', 'Jumping Height'
]
# Toggle for including experimental Jumping Height in profiles
JUMPING_HEIGHT_ENABLED = False

RANGE_PRESETS = {
    'HIGH': {
        'ideal_min': 80,
        'ideal_max': 100,
        'acceptable_min': 60,
        'acceptable_max': 100
    },
    'VERY_HIGH': {
        'ideal_min': 85,
        'ideal_max': 100,
        'acceptable_min': 65,
        'acceptable_max': 100
    },
    'MID_HIGH': {
        'ideal_min': 70,
        'ideal_max': 95,
        'acceptable_min': 50,
        'acceptable_max': 100
    },
    'BALANCED': {
        'ideal_min': 55,
        'ideal_max': 85,
        'acceptable_min': 30,
        'acceptable_max': 100
    },
    'MEDIUM': {
        'ideal_min': 45,
        'ideal_max': 75,
        'acceptable_min': 20,
        'acceptable_max': 95
    }
}

BODY_SIZE_COMPOSITE_WEIGHTS = {
    'BMI': 20,
    'Chest Measurement Ratio': 20,
    'Thigh Size Ratio': 15,
    'Calf Size Ratio': 10,
    'Torso Collision': 25,
    'Leg Length Based Height': 10
}

MAX_COMPOSITE_COMPONENT_WEIGHT = 25
VALID_UTILITY_MODES = {'maximize', 'minimize', 'target', 'range'}

POSITION_ROLE_FAMILY = {
    'LB': 'FULLBACK',
    'RB': 'FULLBACK',
    'LWF': 'WIDE_FORWARD',
    'RWF': 'WIDE_FORWARD'
}

MODEL_PROFILES = {
    'GK': {
        'overall': {
            'id': 'gk.overall',
            'label': 'GK Overall',
            'description': 'Goalkeeper physical model baseline.',
            'features': [
                {'feature': 'Height', 'weight': 25, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Arm Coverage Ratio', 'weight': 25, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Arm Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Shoulder Width Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Jumping Height', 'weight': 15, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
            ]
        },
        'roles': [
            {
                'id': 'gk.traditional_reach_keeper',
                'label': 'Traditional / Reach Keeper',
                'description': 'Maximize frame and reach for traditional goalkeepers.',
                'features': [
                    {'feature': 'Height', 'weight': 25, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 25, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 15, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 5, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Body Size Composite', 'weight': 5, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                ]
            },
            {
                'id': 'gk.reactive_compact_keeper',
                'label': 'Reactive / Compact Keeper',
                'description': 'Balanced reach profile with compact frame.',
                'features': [
                    {'feature': 'Arm Coverage Ratio', 'weight': 25, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 15, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Leg Length Ratio', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Leg'},
                    {'feature': 'Body Size Composite', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'gk.commanding_physical_keeper',
                'label': 'Commanding / Physical Keeper',
                'description': 'Commanding frame with physical presence and reach.',
                'features': [
                    {'feature': 'Height', 'weight': 25, 'mode': 'maximize', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 15, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 15, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Torso Collision', 'weight': 10, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 5, 'mode': 'maximize', 'group': 'Leg'},
                ]
            }
        ]
    },
    'CB': {
        'overall': {
            'id': 'cb.overall',
            'label': 'CB Overall',
            'description': 'Center back physical model baseline.',
            'features': [
                {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Leg Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Height', 'weight': 14, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Jumping Height', 'weight': 10, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Shoulder Width Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Arm Coverage Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Body Size Composite', 'weight': 6, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Arm Length Ratio', 'weight': 5, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Neck Length Ratio', 'weight': 3, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Torso Collision', 'weight': 10, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Leg Length Based Height', 'weight': 6, 'mode': 'maximize', 'group': 'Leg'},
            ]
        },
        'roles': [
            {
                'id': 'cb.stopper',
                'label': 'Stopper',
                'description': 'Coverage, frame and collision for stopper defenders.',
                'features': [
                    {'feature': 'Leg Coverage Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 14, 'mode': 'maximize', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Torso Collision', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Body Size Composite', 'weight': 8, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Length Ratio', 'weight': 5, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 7, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'cb.cover',
                'label': 'Cover',
                'description': 'Reach-oriented coverage for long-limbed defense.',
                'features': [
                    {'feature': 'Leg Coverage Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Length Based Height', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Torso Collision', 'weight': 3, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Body Size Composite', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'cb.ball_playing_physical',
                'label': 'Ball-Playing Physical Model',
                'description': 'Balanced frame, reach and physical proportion.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 12, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 8, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'cb.physical',
                'label': 'Physical CB',
                'description': 'Physical frame with collision and coverage.',
                'features': [
                    {'feature': 'Height', 'weight': 15, 'mode': 'maximize', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 15, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 18, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 15, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Length Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 6, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 5, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 3, 'mode': 'maximize', 'group': 'Leg'},
                ]
            }
        ]
    },
    'DMF': {
        'overall': {
            'id': 'dmf.overall',
            'label': 'DMF Overall',
            'description': 'Defensive midfield physical model baseline.',
            'features': [
                {'feature': 'Leg Coverage Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Leg Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Height', 'weight': 10, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Shoulder Width Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Body Size Composite', 'weight': 8, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Arm Length Ratio', 'weight': 6, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Jumping Height', 'weight': 4, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Neck Length Ratio', 'weight': 3, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Torso Collision', 'weight': 8, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Leg Length Based Height', 'weight': 5, 'mode': 'maximize', 'group': 'Leg'},
            ]
        },
        'roles': [
            {
                'id': 'dmf.anchor',
                'label': 'Anchor',
                'description': 'Zone coverage and midfield physical presence.',
                'features': [
                    {'feature': 'Leg Coverage Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 10, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Leg Length Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 5, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 7, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'dmf.destroyer',
                'label': 'Destroyer',
                'description': 'Physical midfield coverage with collision strength.',
                'features': [
                    {'feature': 'Leg Coverage Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Torso Collision', 'weight': 15, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 10, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Leg Length Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'dmf.deep_controller',
                'label': 'Deep Controller',
                'description': 'Balanced long-reach midfielder physical model.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 10, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'dmf.ball_winner',
                'label': 'Ball Winner',
                'description': 'Midfielder built for coverage and physical dueling.',
                'features': [
                    {'feature': 'Leg Coverage Ratio', 'weight': 24, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Torso Collision', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 10, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Length Ratio', 'weight': 7, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            }
        ]
    },
    'CMF': {
        'overall': {
            'id': 'cmf.overall',
            'label': 'CMF Overall',
            'description': 'Central midfield physical model baseline.',
            'features': [
                {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Leg Coverage Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Length Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Height', 'weight': 10, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Body Size Composite', 'weight': 6, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Jumping Height', 'weight': 4, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Neck Length Ratio', 'weight': 2, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Torso Collision', 'weight': 6, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Leg Length Based Height', 'weight': 6, 'mode': 'maximize', 'group': 'Leg'},
            ]
        },
        'roles': [
            {
                'id': 'cmf.balanced_8',
                'label': 'Balanced 8',
                'description': 'Balanced physical 8 midfielder.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 10, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'cmf.box_to_box',
                'label': 'Box-to-Box',
                'description': 'Long-limbed, balanced football midfielder.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'cmf.deep_controller',
                'label': 'Deep Controller',
                'description': 'Balanced, long-reach deep midfield physical model.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'cmf.physical_8',
                'label': 'Physical 8',
                'description': 'Physical central midfielder with size and coverage.',
                'features': [
                    {'feature': 'Body Size Composite', 'weight': 15, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Torso Collision', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Ratio', 'weight': 9, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 9, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 6, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 7, 'mode': 'maximize', 'group': 'Leg'},
                ]
            }
        ]
    },
    'AMF': {
        'overall': {
            'id': 'amf.overall',
            'label': 'AMF Overall',
            'description': 'Attacking midfield physical model baseline.',
            'features': [
                {'feature': 'Leg Length Ratio', 'weight': 28, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Shoulder Width Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Leg Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Height', 'weight': 8, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Neck Length Ratio', 'weight': 4, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Jumping Height', 'weight': 4, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
            ]
        },
        'roles': [
            {
                'id': 'amf.agile_creator',
                'label': 'Agile Creator',
                'description': 'Proportion and reach without extreme bulk.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 3, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'amf.second_wave',
                'label': 'Second-Wave / Shadow',
                'description': 'Balanced, long-limbed supporting attacker.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 12, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 7, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'amf.physical_creator',
                'label': 'Physical Creator',
                'description': 'Physical attacking midfielder with reach.',
                'features': [
                    {'feature': 'Shoulder Width Ratio', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            }
        ]
    },
    'LWF': {
        'overall': {
            'id': 'lwf.overall',
            'label': 'LWF Overall',
            'description': 'Left wing forward physical model baseline.',
            'features': [
                {'feature': 'Leg Length Ratio', 'weight': 34, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Height', 'weight': 8, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Jumping Height', 'weight': 6, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Neck Length Ratio', 'weight': 2, 'mode': 'maximize', 'group': 'Upper Body'},
            ]
        },
        'roles': [
            {
                'id': 'wf.wide_runner',
                'label': 'Wide Runner',
                'description': 'Wide runner with long limbs and coverage.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 24, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 2, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'wf.inside_forward',
                'label': 'Inside Forward',
                'description': 'Long-limbed inside forward with balanced profile.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 4, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 4, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'wf.creative_wide',
                'label': 'Creative Wide',
                'description': 'Reach-oriented wide playmaker with long limbs.',
                'features': [
                    {'feature': 'Arm Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 3, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 4, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'wf.physical_wide',
                'label': 'Physical Wide',
                'description': 'Wide player with size, coverage and physical frame.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 7, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 4, 'mode': 'maximize', 'group': 'Leg'},
                ]
            }
        ]
    },
    'RWF': {
        'overall': {
            'id': 'rwf.overall',
            'label': 'RWF Overall',
            'description': 'Right wing forward physical model baseline.',
            'features': [
                {'feature': 'Leg Length Ratio', 'weight': 34, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Height', 'weight': 8, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Jumping Height', 'weight': 6, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Neck Length Ratio', 'weight': 2, 'mode': 'maximize', 'group': 'Upper Body'},
            ]
        },
        'roles': []
    },
    'SS': {
        'overall': {
            'id': 'ss.overall',
            'label': 'SS Overall',
            'description': 'Second striker physical model baseline.',
            'features': [
                {'feature': 'Leg Length Ratio', 'weight': 26, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Height', 'weight': 14, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Shoulder Width Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Leg Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Jumping Height', 'weight': 8, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Neck Length Ratio', 'weight': 2, 'mode': 'maximize', 'group': 'Upper Body'},
            ]
        },
        'roles': [
            {
                'id': 'ss.mobile_link_striker',
                'label': 'Mobile / Link Striker',
                'description': 'Long-reach and balanced striker proportions.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 4, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'ss.second_striker',
                'label': 'Second Striker',
                'description': 'Balanced second striker frame with useful reach.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 12, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 8, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'ss.poacher_like',
                'label': 'Poacher-like Physical Model',
                'description': 'Compact-to-medium striker frame with reach.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Body Size Composite', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Torso Collision', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 8, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'ss.physical_ss',
                'label': 'Physical SS',
                'description': 'Physical second striker with strong frame and reach.',
                'features': [
                    {'feature': 'Body Size Composite', 'weight': 16, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Torso Collision', 'weight': 13, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Height', 'weight': 12, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Length Ratio', 'weight': 9, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 9, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 7, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 6, 'mode': 'maximize', 'group': 'Leg'},
                ]
            }
        ]
    },
    'CF': {
        'overall': {
            'id': 'cf.overall',
            'label': 'CF Overall',
            'description': 'Center forward physical model baseline.',
            'features': [
                {'feature': 'Height', 'weight': 18, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Leg Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Shoulder Width Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Arm Length Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Jumping Height', 'weight': 12, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Body Size Composite', 'weight': 10, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Leg Coverage Ratio', 'weight': 6, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Neck Length Ratio', 'weight': 2, 'mode': 'maximize', 'group': 'Upper Body'},
            ]
        },
        'roles': [
            {
                'id': 'cf.target_physical',
                'label': 'Target / Physical Striker',
                'description': 'Large frame and reach oriented striker.',
                'features': [
                    {'feature': 'Height', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Length Ratio', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Torso Collision', 'weight': 10, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Leg Length Ratio', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Leg'},
                    {'feature': 'Leg Length Based Height', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Leg'},
                    {'feature': 'Jumping Height', 'weight': 5, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                ]
            },
            {
                'id': 'cf.advanced_forward',
                'label': 'Advanced Forward',
                'description': 'Long-limbed, reach-oriented forward without giant frame.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 10, 'mode': 'range', 'preset': 'HIGH', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'cf.poacher',
                'label': 'Poacher',
                'description': 'Balanced striker frame with useful reach.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 11, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 12, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 9, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 9, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Leg'},
                ]
            },
            {
                'id': 'cf.mobile',
                'label': 'Mobile Striker',
                'description': 'Long/reachable striker frame with moderate bulk.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 17, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 4, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            }
        ]
    },
    'LB': {
        'overall': {
            'id': 'lb.overall',
            'label': 'LB Overall',
            'description': 'Left back physical model baseline.',
            'features': [
                {'feature': 'Leg Length Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Leg Coverage Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Height', 'weight': 10, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Arm Length Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Jumping Height', 'weight': 5, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Neck Length Ratio', 'weight': 3, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Torso Collision', 'weight': 8, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Leg Length Based Height', 'weight': 6, 'mode': 'maximize', 'group': 'Leg'},
            ]
        },
        'roles': [
            {
                'id': 'fb.defensive',
                'label': 'Defensive Fullback',
                'description': 'Coverage and physical defensive fullback model.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Arm Length Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Torso Collision', 'weight': 7, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Body Size Composite', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 8, 'mode': 'maximize', 'group': 'Leg'},
                ]
            },
            {
                'id': 'fb.two_way',
                'label': 'Two-Way Fullback',
                'description': 'Balanced defensive and attacking fullback model.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 12, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 12, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 10, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'fb.wide_runner',
                'label': 'Wide Runner',
                'description': 'Fast, long-limbed fullback for attacking width.',
                'features': [
                    {'feature': 'Leg Length Ratio', 'weight': 25, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Coverage Ratio', 'weight': 17, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Arm Length Ratio', 'weight': 15, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Leg Length Based Height', 'weight': 14, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Height', 'weight': 8, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 4, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 2, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 5, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                ]
            },
            {
                'id': 'fb.physical',
                'label': 'Physical Fullback',
                'description': 'Fullback with greater size and physicality.',
                'features': [
                    {'feature': 'Leg Coverage Ratio', 'weight': 18, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Leg Length Ratio', 'weight': 16, 'mode': 'maximize', 'group': 'Leg'},
                    {'feature': 'Shoulder Width Ratio', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Upper Body'},
                    {'feature': 'Body Size Composite', 'weight': 14, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Torso Collision', 'weight': 12, 'mode': 'range', 'preset': 'MID_HIGH', 'group': 'Size'},
                    {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Arm Length Ratio', 'weight': 7, 'mode': 'maximize', 'group': 'Reach'},
                    {'feature': 'Height', 'weight': 6, 'mode': 'range', 'preset': 'BALANCED', 'group': 'Size'},
                    {'feature': 'Leg Length Based Height', 'weight': 3, 'mode': 'maximize', 'group': 'Leg'},
                ]
            }
        ]
    },
    'RB': {
        'overall': {
            'id': 'rb.overall',
            'label': 'RB Overall',
            'description': 'Right back physical model baseline.',
            'features': [
                {'feature': 'Leg Length Ratio', 'weight': 22, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Leg Coverage Ratio', 'weight': 20, 'mode': 'maximize', 'group': 'Leg'},
                {'feature': 'Arm Coverage Ratio', 'weight': 10, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Height', 'weight': 10, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Shoulder Width Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Arm Length Ratio', 'weight': 8, 'mode': 'maximize', 'group': 'Reach'},
                {'feature': 'Jumping Height', 'weight': 5, 'mode': 'maximize', 'group': 'Aerial', 'experimental': True},
                {'feature': 'Neck Length Ratio', 'weight': 3, 'mode': 'maximize', 'group': 'Upper Body'},
                {'feature': 'Torso Collision', 'weight': 8, 'mode': 'maximize', 'group': 'Size'},
                {'feature': 'Leg Length Based Height', 'weight': 6, 'mode': 'maximize', 'group': 'Leg'},
            ]
        },
        'roles': []
    },
    'LWF-RWF-SHARED': {
        'roles': []
    },
    'SS-ALLOWED': {
        'roles': []
    }
}

# Maintain legacy POSITION_MODEL_WEIGHTS for backward compatibility.
POSITION_MODEL_WEIGHTS = {
    "GK": [
        {"feature": "Height",              "weight": 25, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 25, "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 20, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 15, "direction": 1},
        {"feature": "Jumping Height",      "weight": 15, "direction": 1, "experimental": True},
    ],
    "CB": [
        {"feature": "Leg Coverage Ratio",  "weight": 14, "direction": 1},
        {"feature": "Leg Length Ratio",    "weight": 14, "direction": 1},
        {"feature": "Height",              "weight": 14, "direction": 1},
        {"feature": "Jumping Height",      "weight": 10, "direction": 1, "experimental": True},
        {"feature": "Shoulder Width Ratio","weight": 10, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 8,  "direction": 1},
        {"feature": "Body Size Composite", "weight": 6,  "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 5,  "direction": 1},
        {"feature": "Neck Length Ratio",   "weight": 3,  "direction": 1},
        {"feature": "Torso Collision",    "weight": 10, "direction": 1},
        {"feature": "Leg Length Based Height", "weight": 6, "direction": 1},
    ],
    "LB": [
        {"feature": "Leg Length Ratio",    "weight": 22, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 20, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 10, "direction": 1},
        {"feature": "Height",              "weight": 10, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 8,  "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 8,  "direction": 1},
        {"feature": "Jumping Height",      "weight": 5,  "direction": 1, "experimental": True},
        {"feature": "Neck Length Ratio",   "weight": 3,  "direction": 1},
        {"feature": "Torso Collision",    "weight": 8,  "direction": 1},
        {"feature": "Leg Length Based Height", "weight": 6, "direction": 1},
    ],
    "RB": [
        {"feature": "Leg Length Ratio",    "weight": 22, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 20, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 10, "direction": 1},
        {"feature": "Height",              "weight": 10, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 8,  "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 8,  "direction": 1},
        {"feature": "Jumping Height",      "weight": 5,  "direction": 1, "experimental": True},
        {"feature": "Neck Length Ratio",   "weight": 3,  "direction": 1},
        {"feature": "Torso Collision",    "weight": 8,  "direction": 1},
        {"feature": "Leg Length Based Height", "weight": 6, "direction": 1},
    ],
    "DMF": [
        {"feature": "Leg Coverage Ratio",  "weight": 20, "direction": 1},
        {"feature": "Leg Length Ratio",    "weight": 14, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 12, "direction": 1},
        {"feature": "Height",              "weight": 10, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 10, "direction": 1},
        {"feature": "Body Size Composite", "weight": 8,  "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 6,  "direction": 1},
        {"feature": "Jumping Height",      "weight": 4,  "direction": 1, "experimental": True},
        {"feature": "Neck Length Ratio",   "weight": 3,  "direction": 1},
        {"feature": "Torso Collision",    "weight": 8,  "direction": 1},
        {"feature": "Leg Length Based Height", "weight": 5, "direction": 1},
    ],
    "CMF": [
        {"feature": "Leg Length Ratio",    "weight": 18, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 16, "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 12, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 12, "direction": 1},
        {"feature": "Height",              "weight": 10, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 8,  "direction": 1},
        {"feature": "Body Size Composite", "weight": 6,  "direction": 1},
        {"feature": "Jumping Height",      "weight": 4,  "direction": 1, "experimental": True},
        {"feature": "Neck Length Ratio",   "weight": 2,  "direction": 1},
        {"feature": "Torso Collision",    "weight": 6,  "direction": 1},
        {"feature": "Leg Length Based Height", "weight": 6, "direction": 1},
    ],
    "AMF": [
        {"feature": "Leg Length Ratio",    "weight": 28, "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 20, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 12, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 12, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 12, "direction": 1},
        {"feature": "Height",              "weight": 8,  "direction": 1},
        {"feature": "Neck Length Ratio",   "weight": 4,  "direction": 1},
        {"feature": "Jumping Height",      "weight": 4,  "direction": 1, "experimental": True},
    ],
    "LWF": [
        {"feature": "Leg Length Ratio",    "weight": 34, "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 18, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 14, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 10, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 8,  "direction": 1},
        {"feature": "Height",              "weight": 8,  "direction": 1},
        {"feature": "Jumping Height",      "weight": 6,  "direction": 1, "experimental": True},
        {"feature": "Neck Length Ratio",   "weight": 2,  "direction": 1},
    ],
    "RWF": [
        {"feature": "Leg Length Ratio",    "weight": 34, "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 18, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 14, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 10, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 8,  "direction": 1},
        {"feature": "Height",              "weight": 8,  "direction": 1},
        {"feature": "Jumping Height",      "weight": 6,  "direction": 1, "experimental": True},
        {"feature": "Neck Length Ratio",   "weight": 2,  "direction": 1},
    ],
    "SS": [
        {"feature": "Leg Length Ratio",    "weight": 26, "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 18, "direction": 1},
        {"feature": "Height",              "weight": 14, "direction": 1},
        {"feature": "Arm Coverage Ratio",  "weight": 12, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 10, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 10, "direction": 1},
        {"feature": "Jumping Height",      "weight": 8,  "direction": 1, "experimental": True},
        {"feature": "Neck Length Ratio",   "weight": 2,  "direction": 1},
    ],
    "CF": [
        {"feature": "Height",              "weight": 18, "direction": 1},
        {"feature": "Leg Length Ratio",    "weight": 14, "direction": 1},
        {"feature": "Shoulder Width Ratio","weight": 14, "direction": 1},
        {"feature": "Arm Length Ratio",    "weight": 14, "direction": 1},
        {"feature": "Jumping Height",      "weight": 12, "direction": 1, "experimental": True},
        {"feature": "Arm Coverage Ratio",  "weight": 10, "direction": 1},
        {"feature": "Body Size Composite", "weight": 10, "direction": 1},
        {"feature": "Leg Coverage Ratio",  "weight": 6,  "direction": 1},
        {"feature": "Neck Length Ratio",   "weight": 2,  "direction": 1},
    ],
}


def validate_position_model_weights(cfg: dict):
    """Validate POSITION_MODEL_WEIGHTS schema and totals.

    Raises ValueError on any validation failure (per spec: fail loudly on load).
    """
    errors = []
    for pos, profile in cfg.items():
        if not isinstance(profile, list):
            errors.append(f"Position {pos} profile must be a list")
            continue
        seen = set()
        total = 0.0
        for entry in profile:
            if 'feature' not in entry or 'weight' not in entry:
                errors.append(f"Position {pos} has invalid entry (missing 'feature' or 'weight'): {entry}")
                continue
            feat = entry['feature']
            if feat in seen:
                errors.append(f"Duplicate feature '{feat}' in profile for {pos}")
            seen.add(feat)
            if feat not in FEATURE_REGISTRY:
                errors.append(f"Unknown feature '{feat}' in profile for {pos}. Must be one of FEATURE_REGISTRY.")
            try:
                total += float(entry['weight'])
            except Exception:
                errors.append(f"Invalid weight for feature '{feat}' in {pos}: {entry.get('weight')}")
        if abs(total - 100.0) > 0.5:
            errors.append(f"Total weight for {pos} = {total:.2f} (must be 100 ±0.5)")
    if errors:
        raise ValueError("POSITION_MODEL_WEIGHTS validation failed:\n" + "\n".join(errors))


def renormalize_profile(profile: list, exclude_experimental: bool = False) -> list:
    """Return a new profile list where experimental features may be excluded and remaining weights renormalized to 100."""
    included = [p for p in profile if not (exclude_experimental and p.get('experimental'))]
    if not included:
        return []
    total = sum(float(p['weight']) for p in included)
    if abs(total - 100.0) <= 0.5:
        # still close to 100, keep weights as-is (but zero-out excluded)
        new_profile = []
        for p in profile:
            if exclude_experimental and p.get('experimental'):
                continue
            new_profile.append(dict(p, weight=float(p['weight'])))
        return new_profile
    factor = 100.0 / total
    new_profile = []
    for p in included:
        new_p = dict(p)
        new_p['weight'] = float(new_p['weight']) * factor
        new_profile.append(new_p)
    return new_profile

# Apply validation at load; renormalize profiles if Jumping Height is disabled
validate_position_model_weights(POSITION_MODEL_WEIGHTS)
if not JUMPING_HEIGHT_ENABLED:
    for pos in list(POSITION_MODEL_WEIGHTS.keys()):
        PROFILE = POSITION_MODEL_WEIGHTS[pos]
        if any(e.get('experimental') for e in PROFILE):
            POSITION_MODEL_WEIGHTS[pos] = renormalize_profile(PROFILE, exclude_experimental=True)


def position_model_weights_to_df(cfg: dict) -> pd.DataFrame:
    rows = []
    for pos, profile in cfg.items():
        for entry in profile:
            rows.append({
                'Position': pos,
                'Feature': entry.get('feature'),
                'Weight': float(entry.get('weight', 0)),
                'Direction': int(entry.get('direction', 1)),
                'Experimental': bool(entry.get('experimental', False))
            })
    return pd.DataFrame(rows)


def normalize_model_profile(profile: list, exclude_experimental: bool = False) -> list:
    normalized = []
    if not isinstance(profile, list):
        return normalized
    for entry in profile:
        if not isinstance(entry, dict):
            continue
        if exclude_experimental and entry.get('experimental'):
            continue
        feature = entry.get('feature')
        if not feature:
            continue
        try:
            weight = float(entry.get('weight', 0))
        except Exception:
            weight = 0.0
        mode = entry.get('mode')
        direction = entry.get('direction')
        if mode is None and direction is not None:
            try:
                direction = int(direction)
                mode = 'maximize' if direction == 1 else 'minimize'
            except Exception:
                mode = 'maximize'
        mode = str(mode).lower() if mode is not None else 'maximize'
        if mode not in VALID_UTILITY_MODES:
            mode = 'maximize'
        normalized.append({
            'feature': feature,
            'weight': weight,
            'mode': mode,
            'group': entry.get('group'),
            'experimental': bool(entry.get('experimental')),
            'preset': entry.get('preset'),
            'target': entry.get('target'),
        })
    total_weight = sum(p['weight'] for p in normalized)
    if total_weight <= 0:
        return normalized
    if abs(total_weight - 100.0) > 0.5:
        factor = 100.0 / total_weight
        for p in normalized:
            p['weight'] = p['weight'] * factor
    return normalized


def model_profiles_to_weights(profiles: dict, exclude_experimental: bool = True) -> dict:
    out = {}
    if not isinstance(profiles, dict):
        return out
    for pos, profile in profiles.items():
        if not isinstance(profile, dict):
            continue
        overall = profile.get('overall', {}) if isinstance(profile.get('overall', {}), dict) else {}
        features = overall.get('features') if isinstance(overall, dict) else []
        out[pos] = normalize_model_profile(features, exclude_experimental=exclude_experimental)
    return out


def compute_profile_score(row: pd.Series, profile: list) -> float:
    total_weight = sum(float(p.get('weight', 0)) for p in profile)
    if total_weight == 0:
        total_weight = 1.0
    score = 0.0
    for p in profile:
        feature = p['feature']
        pct = row.get(feature + '_pct', np.nan)
        utility = evaluate_profile_feature_pct(
            pct,
            mode=p.get('mode', 'maximize'),
            preset=p.get('preset'),
            target=p.get('target')
        )
        score += utility * (float(p.get('weight', 0)) / total_weight)
    return score


def evaluate_profile_feature_pct(pct, mode='maximize', preset=None, target=None):
    if pd.isna(pct):
        return 50.0
    mode = str(mode).lower() if mode is not None else 'maximize'
    p = float(pct)
    if mode == 'maximize':
        return p
    if mode == 'minimize':
        return 100.0 - p
    if mode == 'target':
        if target is None:
            return max(0.0, min(p, 100.0))
        return max(0.0, 100.0 - min(abs(p - float(target)), 100.0))
    if mode == 'range':
        if preset is None:
            return max(0.0, min(p, 100.0))
        preset_key = str(preset).upper()
        range_def = RANGE_PRESETS.get(preset_key)
        if not range_def:
            return max(0.0, min(p, 100.0))
        ideal_min = float(range_def['ideal_min'])
        ideal_max = float(range_def['ideal_max'])
        acceptable_min = float(range_def['acceptable_min'])
        acceptable_max = float(range_def['acceptable_max'])
        if acceptable_min <= p <= acceptable_max:
            if ideal_min <= p <= ideal_max:
                return 100.0
            if p < ideal_min:
                return 100.0 * max(0.0, (p - acceptable_min) / max(ideal_min - acceptable_min, 1e-9))
            return 100.0 * max(0.0, (acceptable_max - p) / max(acceptable_max - ideal_max, 1e-9))
        return 0.0
    return max(0.0, min(p, 100.0))


def get_profile_weights_for_position(position: str, weights: dict = None, profiles: dict = None, exclude_experimental: bool = True) -> list:
    if weights is not None and position in weights:
        return normalize_model_profile(weights.get(position, []), exclude_experimental=exclude_experimental)
    if profiles is None:
        profiles = MODEL_PROFILES
    if not isinstance(profiles, dict) or position not in profiles:
        return []
    profile = profiles[position]
    if not isinstance(profile, dict):
        return []
    overall = profile.get('overall', {})
    if not isinstance(overall, dict):
        return []
    features = overall.get('features', [])
    return normalize_model_profile(features, exclude_experimental=exclude_experimental)


def get_model_roles_for_position(position: str, profiles: dict = None, exclude_experimental: bool = True) -> list:
    if profiles is None:
        profiles = MODEL_PROFILES
    if not isinstance(profiles, dict) or position not in profiles:
        return []
    profile = profiles[position]
    if not isinstance(profile, dict):
        return []
    raw_roles = profile.get('roles', [])
    if not isinstance(raw_roles, list):
        return []
    roles = []
    for role in raw_roles:
        if not isinstance(role, dict):
            continue
        label = role.get('label') or role.get('id')
        if not label:
            continue
        roles.append({
            'id': role.get('id'),
            'label': label,
            'description': role.get('description', ''),
            'features': normalize_model_profile(role.get('features', []), exclude_experimental=exclude_experimental)
        })
    return roles


def resolve_position_profiles(weights=None, exclude_experimental: bool = True) -> dict:
    if weights is None:
        return model_profiles_to_weights(MODEL_PROFILES, exclude_experimental=exclude_experimental)
    if not isinstance(weights, dict):
        return {}
    sample = next(iter(weights.values()), None)
    if isinstance(sample, dict) and ('overall' in sample or 'roles' in sample):
        return model_profiles_to_weights(weights, exclude_experimental=exclude_experimental)
    return {pos: normalize_model_profile(profile, exclude_experimental=exclude_experimental) for pos, profile in weights.items()}


def compute_position_model_scores(df: pd.DataFrame, weights: dict = None, group_level: str = 'Position', chosen_position: str = '(All)', selected_profile_label: str = 'Overall') -> pd.DataFrame:
    """Compute Model Score, Uniqueness and Archetype for players in df.

    Percentiles are computed within the provided dataframe (which should be pre-filtered
    to the chosen Position or Position Style group). Returns a copy of df with added
    columns: `Model Profile`, `Model Score`, `Model Uniqueness`, `Model Role`, `Model Confidence`, `Model Archetype`, `model_data_status`.
    """
    df = _ensure_body_numerics(df).copy()
    normalized_weights = resolve_position_profiles(weights, exclude_experimental=not JUMPING_HEIGHT_ENABLED)

    target_position = None
    selected_profile_label = str(selected_profile_label or 'Overall')
    if group_level == 'Position' and chosen_position and chosen_position != '(All)':
        target_position = chosen_position
        profile = normalized_weights.get(target_position, [])
        used_features = {e['feature'] for e in profile}
    else:
        used_features = set()
        for pos in df['Position'].dropna().unique():
            profile = normalized_weights.get(pos, [])
            for e in profile:
                used_features.add(e['feature'])

    # Prepare numeric columns for ratio features and core features per spec
    # Derive ratio columns from existing numeric raw columns (created by _ensure_body_numerics)
    ratio_map = {
        'Leg Length Ratio': ('Leg Length_num', 'Height_num'),
        'Arm Length Ratio': ('Arm Length_num', 'Height_num'),
        'Shoulder Width Ratio': ('Shoulder Width_num', 'Height_num'),
        'Neck Length Ratio': ('Neck Length_num', 'Height_num'),
        'Chest Measurement Ratio': ('Chest Measurement_num', 'Height_num'),
        'Neck Size Ratio': ('Neck Size_num', 'Height_num'),
        'Shoulder Height Ratio': ('Shoulder Height_num', 'Height_num'),
        'Thigh Size Ratio': ('Thigh Size_num', 'Height_num'),
        'Waist Size Ratio': ('Waist Size_num', 'Height_num'),
        'Arm Size Ratio': ('Arm Size_num', 'Height_num'),
        'Calf Size Ratio': ('Calf Size_num', 'Height_num'),
        'Leg Coverage Ratio': ('Leg Coverage Radius_num', 'Height_num'),
        'Arm Coverage Ratio': ('Arm Coverage Radius_num', 'Height_num'),
    }

    # Ensure base numeric columns exist
    for base_col in ['Height_num', 'BMI_num']:
        if base_col not in df.columns:
            df[base_col] = np.nan

    # Compute ratio-derived numeric columns
    for ratio_feat, (num_col, denom_col) in ratio_map.items():
        target_col = ratio_feat + '_num'
        if num_col not in df.columns:
            df[num_col] = np.nan
        if denom_col not in df.columns:
            df[denom_col] = np.nan
        # safe division
        df[target_col] = df.apply(lambda r: (r[num_col] / r[denom_col]) if pd.notna(r[num_col]) and pd.notna(r[denom_col]) and r[denom_col] != 0 else np.nan, axis=1)

    # Map feature -> numeric column name (except Body Size Composite which is derived from percentiles)
    feat_to_col = {}
    for f in used_features:
        if f == 'BMI':
            feat_to_col[f] = 'BMI_num'
        elif f == 'Body Size Composite':
            feat_to_col[f] = None
        elif f in ratio_map:
            feat_to_col[f] = f + '_num'
        else:
            # raw fields such as Height, Jumping Height, etc.
            feat_to_col[f] = f + '_num'

    # Imputation: compute missing ratios and medians per feature within df
    feature_stats = {}
    for f in used_features:
        col = feat_to_col.get(f)
        if col is None:
            # Body Size Composite handled later
            feature_stats[f] = {'col': None, 'missing_ratio': 1.0, 'median': np.nan}
            continue
        if col not in df.columns:
            df[col] = np.nan
        non_na = df[col].notna().sum()
        total = len(df)
        missing_ratio = 1.0 - (non_na / total) if total > 0 else 1.0
        median = df[col].median() if non_na > 0 else np.nan
        feature_stats[f] = {'col': col, 'missing_ratio': missing_ratio, 'median': median}

    # Perform imputations where missing_ratio <= 0.3
    for f, s in feature_stats.items():
        col = s.get('col')
        if col and s['missing_ratio'] <= 0.3 and pd.notna(s['median']):
            df[col] = df[col].fillna(s['median'])

    # Compute percentiles per non-composite feature within df
    for f, s in feature_stats.items():
        col = s.get('col')
        pct_col = f + '_pct'
        if col is None:
            continue
        vals = df[col]
        if vals.dropna().nunique() <= 1:
            df[pct_col] = 50.0
        else:
            df[pct_col] = vals.rank(method='average', pct=True) * 100

    # Compute Body Size Composite percentile as mean of component percentiles (if requested)
    bsc_components = [
        'BMI', 'Chest Measurement Ratio', 'Thigh Size Ratio', 'Calf Size Ratio',
        'Torso Collision', 'Leg Length Based Height'
    ]
    if 'Body Size Composite' in used_features:
        comp_pcts = []
        for comp in bsc_components:
            if comp + '_pct' in df.columns:
                comp_pcts.append(df[comp + '_pct'])
        if comp_pcts:
            df['Body Size Composite_pct'] = pd.concat(comp_pcts, axis=1).mean(axis=1)
        else:
            df['Body Size Composite_pct'] = 50.0

    # Now compute scores per player
    model_scores = []
    model_uniqueness = []
    model_archetype = []
    model_profiles = []
    data_status = []

    model_roles = []
    model_confidences = []
    for idx, row in df.iterrows():
        pos = row.get('Position')
        model_position = target_position if target_position is not None else pos
        profile = normalized_weights.get(model_position, [])
        if not profile:
            model_scores.append(np.nan)
            model_uniqueness.append(np.nan)
            model_archetype.append('Unknown')
            model_profiles.append(selected_profile_label)
            model_roles.append('Unknown')
            model_confidences.append(np.nan)
            data_status.append('No Position Profile')
            continue

        active_features = [p['feature'] for p in profile]
        missing_count = 0
        for f in active_features:
            col = feature_stats.get(f, {}).get('col', f + '_num')
            if pd.isna(row.get(col)):
                missing_count += 1
        if len(active_features) == 0:
            data_status.append('No features')
            model_profiles.append(selected_profile_label)
            model_scores.append(np.nan)
            model_uniqueness.append(np.nan)
            model_archetype.append('Unknown')
            model_roles.append('Unknown')
            model_confidences.append(np.nan)
            continue
        if missing_count / len(active_features) > 0.3:
            data_status.append('Thiếu dữ liệu')
            model_profiles.append(selected_profile_label)
            model_scores.append(np.nan)
            model_uniqueness.append(np.nan)
            model_archetype.append('Unknown')
            model_roles.append('Unknown')
            model_confidences.append(np.nan)
            continue

        score = compute_profile_score(row, profile)

        # Compute Uniqueness: RMS of z-scores across CORE_FEATURES (excluding Jumping Height if disabled)
        z_squares = []
        core_list = [f for f in CORE_FEATURES if f in used_features]
        if not JUMPING_HEIGHT_ENABLED and 'Jumping Height' in core_list:
            core_list = [f for f in core_list if f != 'Jumping Height']
        for cf in core_list:
            col = feature_stats.get(cf, {}).get('col')
            if col is None:
                continue
            series = df[col]
            std = series.std(ddof=0)
            if std == 0 or np.isnan(std):
                z = 0.0
            else:
                z = (row.get(col, 0) - series.mean()) / std
            z_squares.append(z * z)
        rms = math.sqrt(sum(z_squares) / len(z_squares)) if z_squares else 0.0

        # Role assignment uses position role profiles if available.
        # NOTE: the role catalog (with 'overall'/'roles' keys) only ever exists in MODEL_PROFILES.
        # `weights` here may be a flat {position: [features]} override (a single selected role,
        # or the legacy POSITION_MODEL_WEIGHTS) which is NOT shaped like MODEL_PROFILES, so it must
        # never be passed as `profiles` — doing so silently made every player fall back to
        # role_profiles == [] (i.e. Model Role='Standard', Model Confidence=NaN) whenever a
        # specific Model Profile / role was selected in the UI, or in the GK module.
        role_label = 'Standard'
        role_confidence = np.nan
        role_profiles = get_model_roles_for_position(model_position, profiles=MODEL_PROFILES, exclude_experimental=not JUMPING_HEIGHT_ENABLED)
        if role_profiles:
            scored_roles = []
            for role in role_profiles:
                role_score = compute_profile_score(row, role['features'])
                scored_roles.append((role['label'], role_score))
            scored_roles.sort(key=lambda x: x[1], reverse=True)
            if scored_roles:
                role_label = scored_roles[0][0]
                if len(scored_roles) > 1:
                    best, second = scored_roles[0][1], scored_roles[1][1]
                    role_confidence = max(0.0, min(100.0, (best - second) * 1.5))
                else:
                    role_confidence = 100.0

        model_profiles.append(selected_profile_label)
        model_scores.append(score)
        model_uniqueness.append(rms)
        model_roles.append(role_label)
        model_confidences.append(role_confidence)
        data_status.append('OK')

        # Compute Group Scores (percentile-based) for Archetype
        def safe_get_pct(r, feature_name):
            v = r.get(feature_name + '_pct', np.nan)
            return v if not pd.isna(v) else None

        group_scores = {}
        # CoverageGroup
        cov_vals = [safe_get_pct(row, 'Leg Coverage Ratio'), safe_get_pct(row, 'Arm Coverage Ratio')]
        group_scores['Coverage'] = np.nanmean([v for v in cov_vals if v is not None]) if any(v is not None for v in cov_vals) else -1
        # LegGroup
        leg_vals = [safe_get_pct(row, 'Leg Length Ratio'), safe_get_pct(row, 'Leg Coverage Ratio')]
        group_scores['Leg'] = np.nanmean([v for v in leg_vals if v is not None]) if any(v is not None for v in leg_vals) else -1
        # ReachGroup
        reach_vals = [
            safe_get_pct(row, 'Arm Length Ratio'), safe_get_pct(row, 'Arm Coverage Ratio'),
            safe_get_pct(row, 'Leg Length Based Height')
        ]
        group_scores['Reach'] = np.nanmean([v for v in reach_vals if v is not None]) if any(v is not None for v in reach_vals) else -1
        # PhysicalGroup
        phys_vals = [
            safe_get_pct(row, 'Height'), safe_get_pct(row, 'Shoulder Width Ratio'),
            safe_get_pct(row, 'Body Size Composite'), safe_get_pct(row, 'Torso Collision')
        ]
        group_scores['Physical'] = np.nanmean([v for v in phys_vals if v is not None]) if any(v is not None for v in phys_vals) else -1
        # AerialGroup
        if JUMPING_HEIGHT_ENABLED:
            aerial_vals = [safe_get_pct(row, 'Height'), safe_get_pct(row, 'Jumping Height')]
            group_scores['Aerial'] = np.nanmean([v for v in aerial_vals if v is not None]) if any(v is not None for v in aerial_vals) else -1
        else:
            group_scores['Aerial'] = -1

        # Archetype determination per spec
        ELITE_THRESHOLD = 85
        BALANCED_MIN_SCORE = 70
        BALANCED_MAX_SPREAD = 12
        UNIQUE_THRESHOLD = 90

        qualified = [g for g, sc in group_scores.items() if sc >= ELITE_THRESHOLD]
        arche = 'Standard Model'
        if not qualified:
            # Balanced check
            valid_group_scores = [v for v in group_scores.values() if v >= 0]
            if score >= BALANCED_MIN_SCORE and (np.std(valid_group_scores) if valid_group_scores else 0) < BALANCED_MAX_SPREAD:
                arche = 'Balanced Model'
            else:
                # uniqueness percentile will be computed later; placeholder use raw rms for now
                arche = 'Standard Model'
        elif len(qualified) == 1:
            q = qualified[0]
            mapping = {'Coverage': 'Coverage Monster', 'Leg': 'Long-Leg Model', 'Reach': 'Reach Model', 'Physical': 'Physical Model', 'Aerial': 'Aerial Model'}
            arche = mapping.get(q, 'Standard Model')
        else:
            # choose highest; tie-break order
            best_score = max((group_scores[g] for g in qualified))
            top_groups = [g for g in qualified if abs(group_scores[g] - best_score) < 1e-6]
            priority = ['Coverage', 'Leg', 'Reach', 'Physical', 'Aerial']
            for p in priority:
                if p in top_groups:
                    mapping = {'Coverage': 'Coverage Monster', 'Leg': 'Long-Leg Model', 'Reach': 'Reach Model', 'Physical': 'Physical Model', 'Aerial': 'Aerial Model'}
                    arche = mapping.get(p, 'Standard Model')
                    break
        model_archetype.append(arche)

    uniq_series = pd.Series(model_uniqueness)
    if uniq_series.dropna().nunique() <= 1:
        uniq_pct = pd.Series([50.0] * len(uniq_series))
    else:
        uniq_pct = uniq_series.rank(method='average', pct=True) * 100

    df['Model Profile'] = model_profiles
    df['Model Score'] = model_scores
    df['Model Uniqueness'] = uniq_pct
    df['Model Archetype'] = model_archetype
    df['Model Role'] = model_roles
    df['Model Confidence'] = model_confidences
    df['model_data_status'] = data_status
    df['Model Target Position'] = target_position if target_position is not None else df['Position']

    return df


def generate_strengths_weaknesses(df: pd.DataFrame, profile_weights: dict = None) -> pd.DataFrame:
    """Generate Strengths/Weaknesses based on per-feature percentiles and position profiles."""
    strengths = []
    weaknesses = []
    for idx, row in df.iterrows():
        pos = row.get('Model Target Position') or row.get('Position')
        profile = None
        if profile_weights is not None:
            profile = get_profile_weights_for_position(pos, weights=profile_weights)
        if not profile:
            profile = get_profile_weights_for_position(pos, profiles=MODEL_PROFILES)
        if not profile:
            profile = POSITION_MODEL_WEIGHTS.get(pos, [])
        feats = [p['feature'] for p in profile]
        pct_map = {}
        for f in feats:
            pct = row.get(f + '_pct', np.nan)
            if not pd.isna(pct):
                pct_map[f] = pct
        sorted_feats = sorted(pct_map.items(), key=lambda x: x[1], reverse=True)
        # Strengths: up to 2 features with pct >= 75
        top_feats = [(f, p) for f, p in sorted_feats if p >= 75][:2]
        str_labels = []
        for f, p in top_feats:
            str_labels.append(f"Elite {f}" if p >= 90 else f"Above-average {f}")

        # Weaknesses: up to 2 features with pct <= 25 (lowest percentiles)
        sorted_low = sorted(pct_map.items(), key=lambda x: x[1])
        bot_feats = [(f, p) for f, p in sorted_low if p <= 25][:2]
        weak_labels = []
        for f, p in bot_feats:
            weak_labels.append(f"Poor {f}" if p <= 10 else f"Below-average {f}")

        strengths.append(', '.join(str_labels) if str_labels else '')
        weaknesses.append(', '.join(weak_labels) if weak_labels else 'No clear weaknesses')
    df['Strengths'] = strengths
    df['Weaknesses'] = weaknesses
    return df


def _build_model_radar(player_idx, model_df: pd.DataFrame, weights: dict = None):
    """Build a radar comparing player's percentiles for profile features vs median (50)."""
    if player_idx not in model_df.index:
        return None
    row = model_df.loc[player_idx]
    pos = row.get('Model Target Position') or row.get('Position')
    weights = weights if weights is not None else POSITION_MODEL_WEIGHTS
    profile = get_profile_weights_for_position(pos, weights=weights)
    if not profile:
        profile = get_profile_weights_for_position(pos, profiles=MODEL_PROFILES)
    if not profile:
        return None
    feats = [p['feature'] for p in profile]
    categories = feats
    player_vals = []
    for f in feats:
        pct = row.get(f + '_pct', np.nan)
        player_vals.append(pct if not pd.isna(pct) else 50.0)

    closed = categories + [categories[0]]
    vals = player_vals + [player_vals[0]]
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=vals, theta=closed, fill='toself', name='Player'))
    # median line at 50
    med = [50.0] * len(categories)
    fig.add_trace(go.Scatterpolar(r=med + [med[0]], theta=closed, name='Population Median', line=dict(dash='dash')))
    fig.update_layout(title='Model Percentile Profile (0-100)', polar=dict(radialaxis=dict(range=[0, 100])), showlegend=True)
    apply_plotly_theme(fig)
    return fig


def _build_scoring_matrix(df: pd.DataFrame, scoring_features=None) -> pd.DataFrame:
    scoring_features = scoring_features if scoring_features is not None else SCORING_FEATURES
    scoring = pd.DataFrame(index=df.index)
    for feat in scoring_features:
        if feat in RATIO_FEATURE_COLUMNS:
            scoring[feat] = df[f'{feat}_num'] / df['Height_num']
        elif feat == 'BMI':
            scoring[feat] = df['BMI_num']
        else:
            scoring[feat] = df[f'{feat}_num']
    return scoring


def _compute_fit_scores(df: pd.DataFrame, top_percent: float, w_coverage: float, scoring_features=None):
    scoring_features = scoring_features if scoring_features is not None else SCORING_FEATURES
    ratio_features = [f for f in scoring_features if f in RATIO_FEATURE_COLUMNS]
    coverage_features = [f for f in scoring_features if f in COVERAGE_FEATURES]
    scoring = _build_scoring_matrix(df, scoring_features)

    meta = df.copy()
    meta['missing_count'] = scoring.isna().sum(axis=1)
    meta['data_status'] = np.where(meta['missing_count'] > 4, 'Không đủ dữ liệu', 'OK')
    eligible = meta[meta['data_status'] == 'OK'].copy()

    if eligible.empty:
        meta['Fit Score'] = np.nan
        meta['Strengths'] = ''
        meta['Weaknesses'] = ''
        return meta, None

    impute_means = scoring.mean(skipna=True)
    scoring_filled = scoring.fillna(impute_means)
    mean_pop = scoring_filled.mean()
    std_pop = scoring_filled.std(ddof=0).replace(0, 1)

    top_n = max(5, math.ceil(top_percent * len(eligible)))
    top_n = min(top_n, len(eligible))
    top_players = eligible.sort_values('Rating', ascending=False).head(top_n)
    ideal_values = scoring_filled.loc[top_players.index].mean()

    w_ratio = 1.0 - w_coverage
    weights = {}
    if scoring_features:
        total_ratio = len([f for f in scoring_features if f not in coverage_features])
        total_cov = len(coverage_features)
    else:
        total_ratio = len(SCORING_FEATURES) - len(COVERAGE_FEATURES)
        total_cov = len(COVERAGE_FEATURES)
    for feat in scoring_features:
        if feat in coverage_features and total_cov > 0:
            weights[feat] = w_coverage / total_cov
        else:
            weights[feat] = w_ratio / max(total_ratio, 1)

    z_to_ideal = (scoring_filled - ideal_values) / std_pop
    squared = z_to_ideal.pow(2).mul(pd.Series(weights), axis=1)
    raw_distance = np.sqrt(squared.sum(axis=1))

    if raw_distance.max() == raw_distance.min():
        fit_score = pd.Series(100.0, index=raw_distance.index)
    else:
        fit_score = 100 * (1 - (raw_distance - raw_distance.min()) / (raw_distance.max() - raw_distance.min()))

    meta['Fit Score'] = fit_score.reindex(meta.index)
    meta.loc[meta['data_status'] != 'OK', 'Fit Score'] = np.nan

    z_pop = (scoring_filled - mean_pop) / std_pop
    strengths = []
    weaknesses = []
    for idx, row in z_pop.iterrows():
        top_pos = row[row > 0].sort_values(ascending=False).head(2)
        top_neg = row[row < 0].sort_values().head(2)
        strengths.append(
            "; ".join([f"{feat}: +{val:.1f}σ" for feat, val in top_pos.items()]) if not top_pos.empty else ""
        )
        weaknesses.append(
            "; ".join([f"{feat}: {val:.1f}σ" for feat, val in top_neg.items()]) if not top_neg.empty else ""
        )

    meta['Strengths'] = strengths
    meta['Weaknesses'] = weaknesses
    return meta, {
        'ideal_values': ideal_values,
        'mean_pop': mean_pop,
        'std_pop': std_pop,
        'scoring_values': scoring_filled
    }


def _build_radar_figure(player_idx, meta: pd.DataFrame, fit_context: dict):
    if fit_context is None or player_idx not in meta.index:
        return None
    ideal = fit_context['ideal_values']
    mean_pop = fit_context['mean_pop']
    std_pop = fit_context['std_pop']
    scoring = fit_context['scoring_values']

    player_values = scoring.loc[player_idx]
    player_z = (player_values - mean_pop) / std_pop
    ideal_z = (ideal - mean_pop) / std_pop
    categories = list(scoring.columns)
    player_r = player_z[categories].tolist()
    ideal_r = ideal_z[categories].tolist()
    closed_categories = categories + [categories[0]]
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=player_r + [player_r[0]],
        theta=closed_categories,
        fill='toself',
        name='Player'
    ))
    fig.add_trace(go.Scatterpolar(
        r=ideal_r + [ideal_r[0]],
        theta=closed_categories,
        fill='toself',
        name='Ideal'
    ))
    fig.update_layout(
        title=f"Player vs Ideal Profile",
        polar=dict(radialaxis=dict(range=[-3, 3], tickangle=0)),
        showlegend=True,
        legend=dict(orientation='h', y=-0.1, x=0.5, xanchor='center')
    )
    apply_plotly_theme(fig)
    return fig


def _compute_coverage_explorer(df: pd.DataFrame, coverage_mode: str):
    df = df.copy()
    df['Height_num'] = _safe_numeric(df.get('Height', pd.Series([None] * len(df))))
    df['Leg Coverage Radius_num'] = _safe_numeric(df.get('Leg Coverage Radius', pd.Series([None] * len(df))))
    df['Arm Coverage Radius_num'] = _safe_numeric(df.get('Arm Coverage Radius', pd.Series([None] * len(df))))
    df['Coverage Efficiency'] = (df['Leg Coverage Radius_num'] + df['Arm Coverage Radius_num']) / df['Height_num']
    if coverage_mode == 'Leg Coverage':
        df['Coverage Value'] = df['Leg Coverage Radius_num']
    elif coverage_mode == 'Arm Coverage':
        df['Coverage Value'] = df['Arm Coverage Radius_num']
    else:
        df['Coverage Value'] = df['Leg Coverage Radius_num'] + df['Arm Coverage Radius_num']
    if len(df) >= 5:
        x = df['Height_num'].values
        y = df['Coverage Value'].values
        coef = np.polyfit(x, y, 1)
        df['Coverage Trend'] = coef[0] * x + coef[1]
        df['Residual'] = df['Coverage Value'] - df['Coverage Trend']
    else:
        df['Residual'] = np.nan
        df['Coverage Trend'] = np.nan
    return df


def _position_percentile(df: pd.DataFrame, position: str, feature: str, value: float):
    position_df = df[df['Position'] == position]
    if position_df.empty or pd.isna(value):
        return np.nan
    values = position_df[feature].dropna().values
    if len(values) == 0:
        return np.nan
    return int(100 * np.sum(values <= value) / len(values))


def _build_body_compare(df: pd.DataFrame, selected_players: list):
    df = _ensure_body_numerics(df).copy()
    for feat in RATIO_FEATURE_COLUMNS:
        df[f'{feat}_ratio'] = df[f'{feat}_num'] / df['Height_num']
    # compute model scores for population and merge
    try:
        model_pop = compute_position_model_scores(df)
    except Exception:
        model_pop = df.copy()
    compare_players = model_pop[model_pop['Player'].isin(selected_players)].copy()
    if compare_players.empty:
        return pd.DataFrame(), None, ""

    compare_players = _ensure_body_numerics(compare_players)
    compare_players['BMI_num'] = compare_players['BMI_num']
    comparison_features = ['Height'] + RATIO_FEATURE_COLUMNS + ['BMI']
    for feat in RATIO_FEATURE_COLUMNS:
        compare_players[f'{feat}_ratio'] = compare_players[f'{feat}_num'] / compare_players['Height_num']

    rows = []
    for feat in comparison_features:
        row = {}
        for _, player in compare_players.iterrows():
            if feat == 'BMI':
                raw = player['BMI_num']
                ratio = raw
            elif feat == 'Height':
                raw = player['Height_num']
                ratio = raw
            else:
                raw = player[f'{feat}_num']
                ratio = player[f'{feat}_ratio']
            percentile_feature = f'{feat}_ratio' if feat not in ['Height', 'BMI'] else 'BMI_num' if feat == 'BMI' else 'Height_num'
            pct = _position_percentile(df, player['Position'], percentile_feature, ratio)
            row[player['Player']] = f"{raw:.1f} ({ratio:.2f}) — {pct}%" if pd.notna(raw) else "N/A"
        rows.append(row)
    compare_display = pd.DataFrame(rows, index=comparison_features)

    # add Model Score row
    score_row = {}
    for _, player in compare_players.iterrows():
        score_row[player['Player']] = f"{player.get('Model Score', np.nan):.2f} | {player.get('Model Archetype', '')}"
    compare_display.loc['Model Score'] = score_row

    radar_data = []
    categories = comparison_features
    for _, player in compare_players.iterrows():
        values = []
        for feat in comparison_features:
            if feat == 'BMI':
                val = player['BMI_num']
            elif feat == 'Height':
                val = player['Height_num']
            else:
                val = player[f'{feat}_ratio']
            pct = _position_percentile(df, player['Position'], f'{feat}_ratio' if feat not in ['Height', 'BMI'] else 'BMI_num' if feat == 'BMI' else 'Height_num', val)
            values.append(pct if not pd.isna(pct) else 0)
        radar_data.append((player['Player'], values))

    fig = go.Figure()
    theta = categories + [categories[0]]
    for name, vals in radar_data:
        fig.add_trace(go.Scatterpolar(
            r=vals + [vals[0]],
            theta=theta,
            mode='lines+markers',
            name=name,
            fill='toself'
        ))
    fig.update_layout(showlegend=True, polar=dict(radialaxis=dict(range=[0, 100])))
    apply_plotly_theme(fig)

    leg_values = []
    for _, player in compare_players.iterrows():
        val = player.get('Leg Length_ratio', np.nan)
        pct = _position_percentile(df, player['Position'], 'Leg Length_ratio', val)
        leg_values.append((player['Player'], val, pct, player['Position']))
    leg_values = [x for x in leg_values if not pd.isna(x[1])]
    if leg_values:
        best = max(leg_values, key=lambda x: x[2])
        summary = f"{best[0]} có Leg Length/Height = {best[1]:.2f} (percentile {best[2]}% trong vị trí {best[3]})."
    else:
        summary = "Không đủ dữ liệu để so sánh chân dài theo tỷ lệ."

    return compare_display, fig, summary


def _compute_basket_diversity(df: pd.DataFrame, basket_players: list) -> list:
    warnings = []
    if not basket_players:
        return warnings
    basket_df = df[df['Player'].isin(basket_players)].copy()
    if basket_df.empty:
        return warnings

    positions_by_style = {
        'Defender': [pos for pos, group in POSITIONS.items() if group == 'Defender'],
        'Midfielder': [pos for pos, group in POSITIONS.items() if group == 'Midfielder'],
        'Forward': [pos for pos, group in POSITIONS.items() if group == 'Forward']
    }
    # New rule: warn if >=70% of players in a row share the same Model Archetype
    try:
        model_pop = compute_position_model_scores(df)
    except Exception:
        model_pop = df.copy()

    for style, positions in positions_by_style.items():
        style_basket = basket_df[basket_df['Position'].isin(positions)]
        if len(style_basket) < MIN_BASKET_PLAYERS_FOR_CHECK:
            continue
        # merge with model archetype
        basket_with_model = model_pop[model_pop['Player'].isin(style_basket['Player'])]
        if basket_with_model.empty:
            continue
        arch_counts = basket_with_model['Model Archetype'].value_counts(dropna=True)
        top_frac = arch_counts.iloc[0] / len(basket_with_model) if not arch_counts.empty else 0
        if top_frac >= 0.7:
            warnings.append(
                f"Hàng {style} trong giỏ có >={int(top_frac*100)}% cùng một Archetype ({arch_counts.index[0]}) — cân nhắc thêm đa dạng thể hình."
            )
    return warnings

# ------------------- end utilities -------------------

def initialize_session_state():
    defaults = {
        'manual_reload_triggered': False,
        'current_tab': 'overview',
        'checkbox_reset_counter': 0,
        'run_pesdb_sync': False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

def sync_pesdb_missing_fields(df: pd.DataFrame) -> pd.DataFrame:
    """
    Đồng bộ dữ liệu PESDB (Smart Sync) - Có hỗ trợ Nút Dừng & Resume.
    Sử dụng cơ chế Session State để xử lý từng cầu thủ và làm mới giao diện.
    """
    # 1. KHỞI TẠO TRẠNG THÁI (Chạy lần đầu)
    if 'sync_state' not in st.session_state:
        # Đảm bảo cột tồn tại
        if 'Secondary Positions' not in df.columns:
            df['Secondary Positions'] = ""

        # Lọc danh sách cần cập nhật chỉ dựa trên Body Model thiếu
        player_urls = df['Player URL'].astype(str).str.strip()
        has_url = player_urls.str.startswith('http')
        missing_body = df[BODY_MODEL_FIELDS].fillna('').astype(str).applymap(lambda x: str(x).strip() == '').any(axis=1)

        valid_id = player_urls[has_url].apply(lambda x: bool(extract_pesdb_player_id(x)))
        valid_id_count = int(valid_id.sum())
        invalid_id_count = len(player_urls[has_url]) - valid_id_count
        missing_body_count = int(missing_body[has_url].sum())
        missing_url_count = int((~has_url).sum())

        st.info(f"🔍 URLs: {len(player_urls[has_url])}, valid PESDB ID: {valid_id_count}, invalid ID: {invalid_id_count}, missing body model: {missing_body_count}, no URL: {missing_url_count}")
        if missing_url_count > 0:
            st.warning(f"⚠️ {missing_url_count} player(s) have no valid Player URL and cannot be auto-updated.")
        if invalid_id_count > 0:
            st.warning(f"⚠️ {invalid_id_count} player(s) have a Player URL but no valid PESDB ID could be extracted.")

        eligible_players = df[has_url & missing_body]
        needs_extraction = eligible_players[eligible_players['Player URL'].apply(lambda x: bool(extract_pesdb_player_id(str(x).strip())))]

        if needs_extraction.empty:
            st.success("✅ All existing players already have calculated body model info or no valid PESDB IDs.")
            st.session_state.run_pesdb_sync = False # Tắt cờ chạy
            return df

        # Lưu trạng thái vào Session
        st.session_state.sync_state = {
            'indices': needs_extraction.index.tolist(), # Danh sách index cần làm
            'total': len(needs_extraction),             # Tổng số
            'current_idx_ptr': 0,                       # Con trỏ hiện tại
            'df_snapshot': df.copy(),                   # Bản sao DF để sửa đổi
            'updated_count': 0,
            'failed': [],
            'started_at': time.time(),
        }
        st.rerun() # Refresh để bắt đầu giao diện xử lý

    # 2. GIAO DIỆN XỬ LÝ (Chạy trong các lần Rerun)
    state = st.session_state.sync_state
    current_ptr = state['current_idx_ptr']
    total = state['total']
    
    # Display progress bar & status
    progress = min(1.0, current_ptr / total)
    elapsed = int(time.time() - state.get('started_at', time.time()))
    st.progress(progress, text=f"🚀 Updating: {current_ptr}/{total} players")
    st.caption(f"⏱ Elapsed: {elapsed}s • Processed: {current_ptr}/{total} • Updated: {state['updated_count']}")
    st.markdown(f"**Current target:** {current_ptr + 1}/{total}")
    
    # --- NÚT DỪNG CẬP NHẬT ---
    # Vì dùng st.rerun(), nút này sẽ luôn phản hồi được ngay lập tức
    if st.button("🛑 Stop update now (Save current progress)", type="primary"):
        # Lưu những gì đã làm được
        if state['updated_count'] > 0:
            save_data_to_gsheet(state['df_snapshot'])
            st.toast(f"⚠️ Stopped! Saved {state['updated_count']} cầu thủ.", icon="💾")
        else:
            st.toast("⚠️ Stopped! No new data processed.", icon="🛑")
            
        final_df = state['df_snapshot']
        del st.session_state.sync_state # Xóa trạng thái
        st.session_state.run_pesdb_sync = False # Tắt cờ chạy của Main App
        time.sleep(1)
        st.rerun()

    # 3. XỬ LÝ DỮ LIỆU (Batch Size = 10 để lưu mỗi 10 cầu thủ)
    if current_ptr < total:
        batch_size = min(10, total - current_ptr)
        updated_in_batch = 0
        processed_in_batch = 0

        for _ in range(batch_size):
            idx = state['indices'][state['current_idx_ptr']]
            row = state['df_snapshot'].loc[idx]
            player_name = str(row.get('Player', 'Unknown'))
            processed_in_batch += 1

            # Status Box nhỏ
            st.info(f"📡 Loading data for: **{player_name}** ({state['current_idx_ptr'] + 1}/{total})...")

            try:
                calculated = calculate_physics_fields(row.to_dict())
                row_updated = False
                for field, new_val in calculated.items():
                    current_val = str(state['df_snapshot'].at[idx, field]).strip()
                    if not current_val or current_val == 'nan':
                        state['df_snapshot'].at[idx, field] = new_val
                        row_updated = True

                if row_updated:
                    state['updated_count'] += 1
                    updated_in_batch += 1
                else:
                    state['failed'].append({
                        'idx': idx,
                        'name': player_name,
                        'url': row.get('Player URL', ''),
                        'pid': extract_pesdb_player_id(row.get('Player URL', '')),
                        'reason': 'No missing calculated physics fields could be filled'
                    })
            except Exception as e:
                state['failed'].append({
                    'idx': idx,
                    'name': player_name,
                    'url': row.get('Player URL', ''),
                    'pid': '',
                    'reason': f'Exception while calculating physics fields: {e}'
                })

            state['current_idx_ptr'] += 1
            if state['current_idx_ptr'] >= total:
                break

        if processed_in_batch > 0:
            save_data_to_gsheet(state['df_snapshot'])
            st.success(f"💾 Saved batch of {processed_in_batch} player(s). Updated {updated_in_batch} new player(s) in this batch.")
            if state['failed']:
                st.warning(f"⚠️ {len(state['failed'])} player(s) could not be updated in this run. See the failed list at the end.")
            time.sleep(1)
            st.rerun()
    else:
        # 4. HOÀN TẤT
        st.success(f"✅ Finished updating {total} cầu thủ!")
        save_data_to_gsheet(state['df_snapshot'])

        final_df = state['df_snapshot']
        if state['failed']:
            st.warning(f"⚠️ Update finished but {len(state['failed'])} player(s) still have missing Body Model values.")
            failed_table = pd.DataFrame(state['failed'])[['name', 'url', 'pid', 'reason']]
            failed_table = failed_table.rename(columns={
                'name': 'Player',
                'url': 'Player URL',
                'pid': 'Extracted ID',
                'reason': 'Failure Reason'
            })
            st.dataframe(failed_table, use_container_width=True)

            reason_counts = failed_table['Failure Reason'].value_counts().reset_index()
            reason_counts.columns = ['Failure Reason', 'Count']
            st.markdown("**Failure summary:**")
            st.table(reason_counts)
        else:
            st.success("✅ All eligible players were updated successfully.")

        del st.session_state.sync_state # Dọn dẹp

        # Trả về DF để Main App hiển thị nút tải xuống
        return final_df

# --- MAIN APP ---
def main():
    initialize_session_state()
    inject_modern_ui_theme()

    with st.sidebar:
        st.header("⚙️ Controls")
    
        # 1. Nút tải lại dữ liệu (Giữ nguyên)
        if st.button("🔄 Reload data", use_container_width=True):
            st.cache_data.clear()
            st.cache_resource.clear()
            st.session_state.manual_reload_triggered = True
            st.rerun()

        if st.button("🧲 Recalculate old players", use_container_width=True, help="Calculate missing body model physics fields from existing PESDB data."):
            st.session_state.run_pesdb_sync = True
            st.rerun()

        st.divider()
    
        # 3. Menu điều hướng
        main_menu = st.radio(
            "📑 Navigation",
            ["📊 Overview", "👥 Manage Players", "🎮 Manage Skills", "🏋️ Phân tích thể hình"],
            index=0
        )

        # Điều hướng chi tiết
        if main_menu == "📊 Overview":
            st.session_state.current_tab = "overview"

        elif main_menu == "👥 Manage Players":
            sub_menu = st.radio(
                "⚽ Player",
                ["Player List", "Squad", "Add Player"],
                index=0
            )
            if sub_menu == "Player List":
                st.session_state.current_tab = "players"
            elif sub_menu == "Squad":
                st.session_state.current_tab = "squad"
            elif sub_menu == "Add Player":
                st.session_state.current_tab = "add"
            else:
                st.session_state.current_tab = "players"

        elif main_menu == "🎮 Manage Skills":
            sub_menu = st.radio(
                "🛠️ Skills",
                ["Manage", "Skill Inventory"],
                index=0
            )
            if sub_menu == "Manage":
                st.session_state.current_tab = "skills"
            elif sub_menu == "Skill Inventory":
                st.session_state.current_tab = "inventory"
            else:
                st.session_state.current_tab = "skills"

        elif main_menu == "🏋️ Phân tích thể hình":
            st.session_state.current_tab = "body"

        # Tools removed

        st.divider()
        st.caption(f"☁️ Google Sheets • Max Squad: {MAX_SQUAD_SIZE}")

        # === DEBUG MODE ===
        st.divider()
        if st.checkbox("🐛 Debug Mode"):
            st.caption("**Inventory State:**")
            inv = get_inventory()
            st.json(inv if inv else {"status": "empty"})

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

    # --- HÀM ĐỒNG BỘ PESDB CHO PLAYER CŨ (THỦ CÔNG) ---

    # Nếu user ấn nút đồng bộ PESDB ở sidebar thì chạy ở đây
    if st.session_state.get('run_pesdb_sync', False):
        df = sync_pesdb_missing_fields(df)
        st.session_state.run_pesdb_sync = False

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

        # 2. Tính BMI
        df['BMI_num'] = df.apply(lambda x: x['Weight_num'] / ((x['Height_num']/100)**2) if x['Height_num'] > 0 else 0, axis=1)

        # 3. Lọc dữ liệu sạch
        valid_stats = df.dropna(subset=['Height_num', 'Weight_num', 'BMI_num', 'Rating_num', 'Age_num'])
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
        avg_bmi = valid_stats['BMI_num'].mean()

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

        # --- ROW 3: PHYSICAL AVERAGES ---
        st.markdown("""
        <div class="section-header">
            <span>🧬 PHYSICAL AVERAGES</span>
            <span class="header-pill">AVERAGES</span>
        </div>
        """, unsafe_allow_html=True)
        
        r3c1, r3c2, r3c3, r3c4, r3c5 = st.columns(5)
        stat_card(r3c1, "Avg Rating", f"{avg_rating:.1f}", "OVR", "⭐", "grad-red")
        stat_card(r3c2, "Avg Age", f"{avg_age:.1f}", "Years Old", "🎂", "grad-blue")
        stat_card(r3c3, "Avg Height", f"{avg_height:.1f}", "cm", "📏", "grad-blue")
        stat_card(r3c4, "Avg Weight", f"{avg_weight:.1f}", "kg", "⚖️", "grad-blue")
        stat_card(r3c5, "Avg BMI", f"{avg_bmi:.1f}", "Body Index", "💪", "grad-blue")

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

    elif current_tab == 'body':
        st.header("🏋️ Body Analysis")

        missing_cols = check_body_columns(df)
        if missing_cols:
            st.error("Missing required body measurement columns: " + ", ".join(missing_cols))
        else:
            st.markdown(
                """The new workflow focuses on role-aware position profile scoring using `MODEL_PROFILES`. Model Score is meaningful within the selected Position or Position Style group."""
            )
            st.markdown(
                """
                - **Model Score**: composite score from the selected position or role profile in `MODEL_PROFILES`.
                - **Model Role**: the best-matching role label for each player's position.
                - **Model Confidence**: how clearly the player matches the top role compared with the next-best role.
                - **Model Archetype**: deterministic feature-group label derived from percentile strengths.
                """,
            )
            with st.expander("Tester Insights — Body Model Parameters", expanded=False):
                st.markdown(
                    """
                    - **Leg Coverage**: the effective reach of the legs. Very important for defenders and tall CFs in crowded boxes.
                    - **Arm Coverage**: the effective reach of the arms. Very important for goalkeepers and useful for defenders in duels.
                    - **Leg Length Based Height**: a secondary height proxy for when leg reach matters more than raw height.
                    - **Torso Collision**: a body-volume/shielding metric influenced by weight and shoulder width.
                    - **Jumping Height**: maximum jump reach. In practice, match jump is roughly 0.5 cm per point under pressure unless special aerial ability applies.
                    - **Height**: the main factor behind coverage and collision, and a strong influence on player smoothness in game feel.
                    """,
                )

            with st.expander("Module 1 — Position Model Ranking", expanded=True):
                col1, col2 = st.columns([1, 1], gap="large")
                with col1:
                    group_level = st.selectbox("Group by", ["Position", "Position Style"], index=0)
                    if group_level == 'Position':
                        positions = get_unique_values(df, 'Position')
                        chosen_position = st.selectbox("Choose Position", ['(All)'] + positions, index=0)
                        chosen_style = '(All)'
                    else:
                        styles = get_unique_values(df, 'Position Style')
                        chosen_style = st.selectbox("Choose Position Style", ['(All)'] + styles, index=0)
                        chosen_position = '(All)'
                with col2:
                    profile_weights = None
                    model_profile_choice = 'Overall'
                    if group_level == 'Position' and chosen_position != '(All)':
                        position_roles = get_model_roles_for_position(chosen_position, profiles=MODEL_PROFILES, exclude_experimental=not JUMPING_HEIGHT_ENABLED)
                        profile_options = ['Overall'] + [role['label'] for role in position_roles]
                        model_profile_choice = st.selectbox("Model Profile", profile_options, index=0)
                        if model_profile_choice != 'Overall':
                            selected_role = next((role for role in position_roles if role['label'] == model_profile_choice), None)
                            if selected_role is not None:
                                profile_weights = {chosen_position: selected_role['features']}
                                st.markdown(selected_role.get('description', ''))
                            else:
                                st.markdown("Use the selected position's overall profile.")
                        else:
                            overall_desc = MODEL_PROFILES.get(chosen_position, {}).get('overall', {}).get('description', '')
                            st.markdown(overall_desc or "Use the selected position's overall profile.")
                    else:
                        st.markdown("Scores are generated using each player's overall position profile from `MODEL_PROFILES`.")
                    st.caption("Model Score uses the selected profile; Model Role and Model Confidence are computed from available position roles.")

                subset = _group_subset(df, group_level, chosen_position, chosen_style)
                fit_df = _ensure_body_numerics(subset)
                bad_height = fit_df['Height_num'].isna() | (fit_df['Height_num'] <= 0)
                invalid_rows = int(bad_height.sum())
                if invalid_rows > 0:
                    st.caption(f"Excluded {invalid_rows} players because Height is missing or <= 0.")
                fit_df = fit_df[~bad_height].copy()

                if len(fit_df) < MIN_FIT_PLAYERS:
                    st.info(f"Not enough players in the group to calculate Model Score (minimum {MIN_FIT_PLAYERS}). Current count: {len(fit_df)}")
                else:
                    model_df = compute_position_model_scores(
                        fit_df,
                        weights=profile_weights,
                        group_level=group_level,
                        chosen_position=chosen_position,
                        selected_profile_label=model_profile_choice
                    )
                    model_df = generate_strengths_weaknesses(model_df, profile_weights=profile_weights)
                    model_df = model_df.sort_values(['Model Score', 'Rating'], ascending=[False, False])
                    st.caption("Model Score is only comparable within the selected Position or Position Style group.")
                    st.caption("Model Uniqueness measures how rare a player is within the same position; Model Archetype labels the dominant feature group.")

                    display_cols = ['Player', 'Position', 'Secondary Positions', 'Model Target Position', 'Model Profile', 'Rating', 'Model Score', 'Model Uniqueness', 'Model Role', 'Model Confidence', 'Model Archetype', 'Strengths', 'Weaknesses', 'model_data_status']
                    st.dataframe(model_df[display_cols].reset_index(drop=True), use_container_width=True)

                    player_options = [f"{idx} • {row['Player']} ({row['Rating']})" for idx, row in model_df.reset_index().iterrows()]
                    selected_player = st.selectbox("Select a player to view the radar profile", player_options)
                    if selected_player:
                        selected_idx = int(selected_player.split(' • ')[0])
                        player_index = model_df.index[selected_idx]
                        radar_fig = _build_model_radar(player_index, model_df)
                        if radar_fig is not None:
                            st.plotly_chart(radar_fig, use_container_width=True, config={'displayModeBar': False, 'responsive': True})
                        else:
                            st.info("Not enough data to display the radar chart.")

            with st.expander("Module 2 — Coverage & Reach Explorer", expanded=False):
                coverage_mode = st.radio("Coverage type", ["Leg Coverage", "Arm Coverage", "Total Coverage"], horizontal=True)
                cover_group_level = st.selectbox("Filter by", ["Position", "Position Style"], index=0, key='coverage_filter_group')
                if cover_group_level == 'Position':
                    cover_positions = get_unique_values(df, 'Position')
                    selected_positions = st.multiselect("Position", cover_positions, default=cover_positions)
                    selected_styles = []
                else:
                    cover_styles = get_unique_values(df, 'Position Style')
                    selected_styles = st.multiselect("Position Style", cover_styles, default=cover_styles)
                    selected_positions = []
                min_rating = int(df['Rating'].dropna().min())
                max_rating = int(df['Rating'].dropna().max())
                selected_rating = st.slider("Rating range", min_value=min_rating, max_value=max_rating, value=(min_rating, max_rating))

                coverage_df = _ensure_body_numerics(df)
                if selected_positions:
                    coverage_df = coverage_df[coverage_df['Position'].isin(selected_positions)]
                if selected_styles:
                    coverage_df = coverage_df[coverage_df['Position Style'].isin(selected_styles)]
                coverage_df = coverage_df[coverage_df['Rating'].between(selected_rating[0], selected_rating[1])].copy()
                coverage_df = coverage_df[coverage_df['Height_num'] > 0].copy()
                coverage_df = _compute_coverage_explorer(coverage_df, coverage_mode)
                coverage_df['ResidualSign'] = np.where(coverage_df['Residual'] > 0, 'Above trend', 'Below trend')

                if len(coverage_df) < 5:
                    st.info("Not enough players to plot a coverage trendline (minimum 5 required).")

                cover_display = coverage_df[['Player', 'Position', 'Rating', 'Height_num', 'Coverage Value', 'Coverage Efficiency', 'Residual']].copy()
                cover_display = cover_display.rename(columns={
                    'Height_num': 'Height',
                    'Coverage Value': coverage_mode,
                    'Coverage Efficiency': 'Coverage Efficiency',
                    'Residual': 'Residual'
                })
                st.dataframe(cover_display.sort_values(['Coverage Efficiency', 'Residual'], ascending=[False, False]).reset_index(drop=True), use_container_width=True)

                if len(coverage_df) >= 5:
                    import plotly.graph_objects as go
                    fig = px.scatter(
                        coverage_df,
                        x='Height_num',
                        y='Coverage Value',
                        color='Residual',
                        hover_data=['Player', 'Position', 'Rating'],
                        title=f"Coverage vs Height ({coverage_mode})"
                    )
                    trend_x = np.linspace(coverage_df['Height_num'].min(), coverage_df['Height_num'].max(), 50)
                    coef = np.polyfit(coverage_df['Height_num'], coverage_df['Coverage Value'], 1)
                    trend_y = coef[0] * trend_x + coef[1]
                    fig.add_trace(go.Scatter(x=trend_x, y=trend_y, mode='lines', name='Trendline', line=dict(color='white')))
                    apply_plotly_theme(fig)
                    fig.update_layout(height=380)
                    st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False, 'responsive': True})

            with st.expander("Module 3 — Goalkeeper Model", expanded=False):
                gk_df = df[df['Position'] == 'GK'].copy()
                if gk_df.empty:
                    st.info("No GK players found in the data for analysis.")
                else:
                    gk_df = _ensure_body_numerics(gk_df)
                    use_jump = st.checkbox("Enable Jumping Height (experimental)", value=False)
                    # Respect experimental feature toggle by creating a local weight copy
                    weights = POSITION_MODEL_WEIGHTS.copy()
                    if not use_jump:
                        # remove experimental features for GK profile
                        if 'GK' in weights:
                            weights['GK'] = renormalize_profile(weights['GK'], exclude_experimental=True)

                    if len(gk_df) < MIN_GK_FIT_PLAYERS:
                        st.info(f"Not enough GK players to calculate Model Score (minimum {MIN_GK_FIT_PLAYERS}). Current count: {len(gk_df)}")
                        st.dataframe(gk_df[['Player', 'Rating'] + GK_FEATURES].sort_values('Rating', ascending=False).reset_index(drop=True), use_container_width=True)
                    else:
                        gk_model_df = compute_position_model_scores(gk_df, weights=weights)
                        gk_model_df = generate_strengths_weaknesses(gk_model_df)
                        gk_display = gk_model_df[['Player', 'Rating'] + GK_FEATURES + ['Model Score', 'Model Uniqueness', 'Model Archetype', 'model_data_status']].copy()
                        st.dataframe(gk_display.sort_values(['Model Score', 'Rating'], ascending=[False, False]).reset_index(drop=True), use_container_width=True)
                        if st.button("Compare GK directly"):
                            st.session_state['body_compare_selected'] = gk_model_df['Player'].tolist()[:BODY_COMPARE_MAX_SELECTION]

            with st.expander("Module 4 — Body Compare", expanded=False):
                compare_players = get_unique_values(df, 'Player')
                selected_compare = st.multiselect(
                    f"Select 2–{BODY_COMPARE_MAX_SELECTION} players",
                    compare_players,
                    default=st.session_state.get('body_compare_selected', [])[:BODY_COMPARE_MAX_SELECTION]
                )
                selected_compare = selected_compare[:BODY_COMPARE_MAX_SELECTION]
                compare_df, compare_fig, compare_summary = _build_body_compare(df, selected_compare)
                if compare_df.empty:
                    st.info("Select at least 2 players to compare.")
                else:
                    st.dataframe(compare_df, use_container_width=True)
                    st.plotly_chart(compare_fig, use_container_width=True, config={'displayModeBar': False, 'responsive': True})
                    st.markdown(f"**Summary:** {compare_summary}")

            with st.expander("Module 5 — Team Basket + Diversity", expanded=False):
                if 'body_basket' not in st.session_state:
                    st.session_state['body_basket'] = []
                st.markdown("**Team Basket**")
                basket_player = st.selectbox("Add player to basket", ['(None)'] + get_unique_values(df, 'Player'))
                if st.button("Add to basket") and basket_player != '(None)':
                    if basket_player not in st.session_state['body_basket']:
                        st.session_state['body_basket'].append(basket_player)
                st.write(st.session_state['body_basket'])
                if st.button("Clear basket"):
                    st.session_state['body_basket'] = []
                warnings = _compute_basket_diversity(_ensure_body_numerics(df), st.session_state['body_basket'])
                for w in warnings:
                    st.warning(w)

            with st.expander("Module 6 — Export Excel", expanded=False):
                export_sheets = {}
                # Prefer the computed model_df (new pipeline); fall back to legacy fit_df if present
                if 'model_df' in locals() and not model_df.empty:
                    df_export = model_df.reset_index(drop=True).copy()
                    # Rank within Position by Model Score descending
                    if 'Model Score' in df_export.columns:
                        df_export['Rank'] = df_export.groupby('Model Target Position')['Model Score']\
                            .rank(method='min', ascending=False).fillna(0).astype(int)
                    else:
                        df_export['Rank'] = 0
                    if 'Position' in df_export.columns:
                        df_export['Primary Position'] = df_export['Position']
                    if 'Model Target Position' not in df_export.columns:
                        df_export['Model Target Position'] = df_export.get('Position', '')
                    if 'Secondary Positions' not in df_export.columns:
                        df_export['Secondary Positions'] = ''
                    if 'model_data_status' in df_export.columns:
                        df_export = df_export.rename(columns={'model_data_status': 'data_status'})
                    # collect per-feature percentile columns (those ending with _pct)
                    feature_pct_cols = [c for c in df_export.columns if str(c).endswith('_pct')]
                    cols = ['Rank', 'Player', 'Primary Position', 'Secondary Positions', 'Model Target Position', 'Rating', 'Model Score', 'Model Uniqueness', 'Model Role', 'Model Confidence', 'Model Archetype']
                    cols += feature_pct_cols
                    cols += ['Strengths', 'Weaknesses', 'data_status']
                    export_sheets['Position_Model_Ranking'] = df_export[[c for c in cols if c in df_export.columns]]
                elif 'fit_df' in locals() and not fit_df.empty:
                    df_export = fit_df.reset_index(drop=True).copy()
                    df_export = df_export.rename(columns={'Model Score': 'Model Score', 'model_data_status': 'data_status'})
                    # attempt to select export columns if they exist
                    cols = [c for c in ['Player', 'Position', 'Rating', 'Model Score', 'Strengths', 'Weaknesses', 'data_status'] if c in df_export.columns]
                    export_sheets['Position_Model_Ranking'] = df_export[cols]
                if 'coverage_df' in locals() and not coverage_df.empty:
                    export_sheets['Coverage_Ranking'] = coverage_df[['Player', 'Position', 'Rating', 'Height_num', 'Coverage Value', 'Coverage Efficiency', 'Residual']].rename(columns={'Height_num': 'Height'})
                # Export GK comparison using gk_model_df if available (maps Model Score → Fit Score)
                if 'gk_model_df' in locals() and not gk_model_df.empty:
                    gk_export = gk_model_df.reset_index(drop=True).copy()
                    if 'Model Score' in gk_export.columns:
                        gk_export = gk_export.rename(columns={'Model Score': 'Fit Score'})
                    if 'model_data_status' in gk_export.columns:
                        gk_export = gk_export.rename(columns={'model_data_status': 'data_status'})
                    gk_cols = ['Player', 'Rating'] + [col for col in GK_FEATURES if col in gk_export.columns] + [c for c in ['Fit Score', 'data_status'] if c in gk_export.columns]
                    export_sheets['GK_Comparison'] = gk_export[gk_cols]
                elif 'gk_df' in locals() and not gk_df.empty:
                    gk_export = gk_df.reset_index(drop=True).copy()
                    gk_export = gk_export.rename(columns={'Model Score': 'Fit Score', 'model_data_status': 'data_status'})
                    gk_cols = ['Player', 'Rating'] + [col for col in GK_FEATURES if col in gk_export.columns] + [c for c in ['Fit Score', 'data_status'] if c in gk_export.columns]
                    export_sheets['GK_Comparison'] = gk_export[gk_cols]
                if 'compare_df' in locals() and not compare_df.empty:
                    export_sheets['Body_Compare'] = compare_df
                if 'body_basket' in st.session_state and st.session_state['body_basket']:
                    basket_rows = df[df['Player'].isin(st.session_state['body_basket'])].copy()
                    basket_rows['Row Group'] = basket_rows['Position'].map(lambda p: POSITIONS.get(p, 'Other'))
                    basket_rows = basket_rows[['Player', 'Position', 'Row Group', 'Rating']]
                    export_sheets['Team_Basket'] = basket_rows

                if export_sheets:
                    export_bytes = BytesIO()
                    with pd.ExcelWriter(export_bytes, engine='openpyxl') as writer:
                        for sheet_name, sheet_df in export_sheets.items():
                            sheet_df.to_excel(writer, index=False, sheet_name=sheet_name[:31])
                        # Also include Position Model Profile for auditing
                        try:
                            pm_df = position_model_weights_to_df(POSITION_MODEL_WEIGHTS)
                            if not pm_df.empty:
                                pm_df.to_excel(writer, index=False, sheet_name='Position_Model_Profile')
                        except Exception:
                            pass
                    export_bytes.seek(0)
                    st.download_button('📥 Xuất Excel body_analysis.xlsx', data=export_bytes, file_name='body_analysis.xlsx', mime='application/vnd.openxmlformats-officedocument-spreadsheetml.sheet')
                else:
                    st.info('Không có dữ liệu để xuất. Vui lòng chạy ít nhất một module.')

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
                ranking_squad = auto_build_squad(df, list(FORMATIONS.keys())[0], sort_mode='rating_desc')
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
                    sort_options = [
                        'Rating', 'BMI', 'Height', 'Weight', 'Age',
                        'Arm Length', 'Shoulder Width', 'Neck Length', 'Chest Measurement',
                        'Neck Size', 'Shoulder Height', 'Leg Length', 'Thigh Size',
                        'Waist Size', 'Arm Size', 'Calf Size', 'Leg Coverage Radius',
                        'Arm Coverage Radius', 'Jumping Height', 'Torso Collision',
                        'Leg Length Based Height', 'Player Name'
                    ]
                    sort_col = st.selectbox("Sort", sort_options, index=0, label_visibility="collapsed", key="filter_sort_col")
                with c_s2:
                    sort_order = st.toggle("Ascending", False, key="filter_sort_asc")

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
                    st.rerun()

        # 3. XỬ LÝ LỌC DỮ LIỆU & TÍNH TOÁN BMI
        filtered_df = rec_df.copy()
        
        numeric_columns = [
            'Height', 'Weight', 'Age', 'Arm Length', 'Shoulder Width', 'Neck Length',
            'Chest Measurement', 'Neck Size', 'Shoulder Height', 'Leg Length',
            'Thigh Size', 'Waist Size', 'Arm Size', 'Calf Size', 'Leg Coverage Radius',
            'Arm Coverage Radius', 'Jumping Height', 'Torso Collision',
            'Leg Length Based Height'
        ]
        for col in numeric_columns:
            filtered_df[f'_num_{col}'] = pd.to_numeric(filtered_df[col], errors='coerce').fillna(0)

        filtered_df['_num_BMI'] = filtered_df.apply(
            lambda x: x['_num_Weight'] / ((x['_num_Height']/100)**2) if x['_num_Height'] > 0 else 0,
            axis=1
        )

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

        filtered_df = filtered_df[
            (filtered_df['_num_Height'] >= height_range[0]) & (filtered_df['_num_Height'] <= height_range[1]) &
            (filtered_df['_num_Weight'] >= weight_range[0]) & (filtered_df['_num_Weight'] <= weight_range[1]) &
            (filtered_df['_num_Age'] >= age_range[0]) & (filtered_df['_num_Age'] <= age_range[1])
        ]
        
        # Apply Sorting Logic
        if sort_col == 'Player Name':
            filtered_df = filtered_df.sort_values('Player', ascending=sort_order)
        elif sort_col == 'BMI':
            filtered_df = filtered_df.sort_values('_num_BMI', ascending=sort_order)
        elif sort_col in numeric_columns:
            filtered_df = filtered_df.sort_values(f'_num_{sort_col}', ascending=sort_order)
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
            table_df['BMI'] = table_df['_num_BMI'].round(2)
            cols_to_show = ['Avatar', 'Player', 'Rating', 'Position', 'BMI', 'Player Type', 'Club', 'Action', 'Skills', 'Reasons']
            st.dataframe(
                table_df[cols_to_show],
                column_config={
                    "Avatar": st.column_config.ImageColumn("Image", width="small"),
                    "Player": st.column_config.TextColumn("Player name", width="medium"),
                    "Rating": st.column_config.ProgressColumn("OVR", format="%d", min_value=70, max_value=105, width="small"),
                    "Position": st.column_config.TextColumn("VT", width="small"),
                    "BMI": st.column_config.NumberColumn("BMI", format="%.2f", width="small"),
                    "Player Type": st.column_config.TextColumn("Type", width="small"),
                    "Action": st.column_config.TextColumn("Status", width="small"),
                    "Skills": st.column_config.ListColumn("Skills", width="medium"),
                    "Reasons": st.column_config.TextColumn("Notes", width="large")
                },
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
            if sort_col in ['BMI', 'Height', 'Weight', 'Age']:
                highlight_metric = sort_col

            for row in rows:
                cols = st.columns(cols_per_row)
                for i, (idx, player) in enumerate(row.iterrows()):
                    with cols[i]:
                        p_data = player.to_dict()
                        # TRUYỀN highlight_metric VÀO ĐÂY ĐỂ HIỆN TOOLTIP/BADGE
                        card_html = render_efootball_card_html(p_data, highlight_metric=highlight_metric)
                        st.markdown(card_html, unsafe_allow_html=True)
                        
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

    elif current_tab == 'skills':
        st.header("🎮 Manage Skills & Training")
        
        # --- CONFIG ---
        MAX_SKILLS = 10  # Efootball giới hạn 10 skills (5 gốc + 5 thêm)
        MAX_ADDED_SLOTS = 5
        ITEMS_PER_PAGE = 24

        # --- HELPER: Dialog Training (Trái tim của bản nâng cấp) ---
        @st.dialog("🏋️ Training Center")
        def show_training_modal(idx, row, current_inventory): # current_inventory được truyền từ bên ngoài vào
            """Popup xử lý training thông minh"""
            p_name = row['Player']
            p_pos = str(row['Position']).strip()
            
            # --- CHECK GK MODE ---
            is_gk = p_pos == 'GK'
            
            # Nếu là GK, ta PHẢI dùng kho GK, bất kể current_inventory truyền vào là gì
            # (Để an toàn, ta load lại kho GK ở đây nếu cần, hoặc giả định bên ngoài truyền đúng)
            # Tuy nhiên, để code bên ngoài gọn, ta sẽ load đè nếu là GK
            if is_gk:
                training_inventory = get_gk_inventory_from_gsheet()
                st.info("🧤 Using GK Skill Inventory")
            else:
                training_inventory = current_inventory # Dùng kho thường
            
            # ... (Phần hiển thị Header, Skill hiện có giữ nguyên) ...
            # Copy lại đoạn hiển thị Header từ code cũ vào đây
            # ...
            base_skills = [s.strip() for s in str(row.get('Skills', '')).split(',') if s.strip()]
            added_skills = [s.strip() for s in str(row.get('Added Skills', '')).split(',') if s.strip()]
            used_slots = len(added_skills)
            remaining_slots = MAX_ADDED_SLOTS - used_slots
            
            c1, c2 = st.columns([1, 3])
            with c1:
                pid = str(row.get('Player ID', '')).strip()
                img_url = f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else "https://pesdb.net/assets/img/card/f0.png"
                st.image(img_url, width=80)
            with c2:
                st.subheader(p_name)
                st.caption(f"{p_pos} | {row['Rating']} | {row['Club']}")
                st.progress(used_slots / MAX_ADDED_SLOTS, text=f"Slot: {used_slots}/{MAX_ADDED_SLOTS}")
            st.divider()
            st.markdown("**Current Skills:**")
            skill_badges = ""
            for s in base_skills: skill_badges += f"<span style='background:rgba(255,255,255,0.1);padding:2px 8px;border-radius:10px;font-size:0.8em;margin:2px;display:inline-block'>⭐ {s}</span>"
            for s in added_skills: skill_badges += f"<span style='background:rgba(74, 222, 128, 0.2);color:#4ade80;padding:2px 8px;border-radius:10px;font-size:0.8em;margin:2px;display:inline-block'>✅ {s}</span>"
            st.markdown(skill_badges, unsafe_allow_html=True)
            
            if remaining_slots <= 0:
                st.warning("🔒 Slot full!")
                return
            st.divider()
            
            # --- LOGIC STRICT TARGETS ---
            bench_mode = is_bench_player(row.get('Is Bench', False))
            if bench_mode:
                target_skills = get_bench_target_skills(p_pos, str(row.get('Skills', '')), str(row.get('Added Skills', '')), remaining_slots)
            else:
                all_missing = get_recommended_skills(
                    p_pos,
                    str(row.get('Skills', '')),
                    str(row.get('Added Skills', '')),
                    15,
                    is_bench=False,
                )
                target_skills = all_missing[:remaining_slots]

            if not target_skills:
                st.info("No skill specified.")
                return

            options_map = {}
            valid_options = []
            
            for skill in target_skills:
                # Dùng training_inventory đã chọn đúng loại
                stock = training_inventory.get(skill, 0)
                if stock > 0:
                    label = f"🟢 {skill} (Kho: {stock})"
                else:
                    label = f"🔴 {skill} (Out of stock)"
                valid_options.append(skill)
                options_map[skill] = label
            
            st.markdown(f"#### 🎯 Targets ({'GK' if is_gk else 'Field'})")
            selected = st.multiselect(
                "Choose skill:", options=valid_options, format_func=lambda x: options_map.get(x, x),
                default=[s for s in valid_options if training_inventory.get(s, 0) > 0],
                max_selections=remaining_slots
            )
            
            # Validate
            out_of_stock = [s for s in selected if training_inventory.get(s, 0) <= 0]
            
            col_save1, col_save2 = st.columns(2)
            with col_save2:
                btn_disabled = len(selected) == 0 or len(out_of_stock) > 0
                if out_of_stock: st.error(f"⚠️ Out of stock: {', '.join(out_of_stock)}")
                
                if st.button("💾 Confirm add", type="primary", use_container_width=True, disabled=btn_disabled):
                    new_added = added_skills + selected
                    df.at[idx, 'Added Skills'] = ", ".join(new_added)
                    if save_data_to_gsheet(df):
                        # GỌI HÀM UPDATE VỚI FLAG is_gk
                        for s in selected:
                            update_inventory_count(s, -1, is_gk=is_gk)
                        
                        st.toast("Success!", icon="🎉")
                        st.cache_data.clear()
                        time.sleep(1)
                        st.rerun()

        # --- 1. THANH CÔNG CỤ FILTER (Sử dụng st.pills nếu có, fallback st.radio) ---
        with st.container(border=True):
            f1, f2, f3 = st.columns([3, 1, 1.2])
            with f1:
                search_txt = st.text_input(
                    "🔍 Search toàn diện", 
                    placeholder="Enter name, skill, Club, or Nation...", 
                    label_visibility="collapsed"
                )
            with f2:
                ft_pos = st.multiselect("Position", sorted(df['Position'].unique().tolist()), placeholder="Position", label_visibility="collapsed")
            with f3:
                # CẬP NHẬT OPTIONS ĐÚNG YÊU CẦU
                status_opts = ["Trainable", "Missing skills to add", "Full skills", "All"]
                ft_status = st.selectbox(
                    "Status", 
                    status_opts, 
                    index=0, # Mặc định hiển thị những người train được ngay
                    label_visibility="collapsed"
                )
            
            with st.expander("🌪️ Advanced filters (Card Type / Rating)"):
                ef1, ef2 = st.columns(2)
                with ef1:
                    ft_type = st.multiselect("Card Type", ["EPIC", "POTW", "NON-EPIC"], default=[], placeholder="Choose card type...")
                with ef2:
                    min_r, max_r = int(df['Rating'].min()), int(df['Rating'].max())
                    rt_range = st.slider("Rating", min_r, max_r, (min_r, max_r))

        # --- 2. XỬ LÝ DỮ LIỆU & PHÂN LOẠI GK/FIELD ---
        
        # [QUAN TRỌNG] Load CẢ 2 kho để check chéo
        inventory_field = get_inventory()
        inventory_gk = get_gk_inventory_from_gsheet()
        
        filtered_df = df.copy()
        
        # A. SEARCH & BASIC FILTER
        if search_txt:
            query = search_txt.lower()
            filtered_df['Search_Data'] = (
                filtered_df['Player'].astype(str) + " " + 
                filtered_df['Club'].astype(str) + " " + 
                filtered_df['Nation'].astype(str) + " " + 
                filtered_df['Skills'].astype(str) + " " +
                filtered_df['Added Skills'].astype(str)
            ).str.lower()
            filtered_df = filtered_df[filtered_df['Search_Data'].str.contains(query)]

        if ft_pos: filtered_df = filtered_df[filtered_df['Position'].isin(ft_pos)]
        if ft_type:
            mapped_types = [t if t != "Standard" else "NON-EPIC" for t in ft_type]
            filtered_df = filtered_df[filtered_df['Player Type'].isin(mapped_types)]
            
        filtered_df = filtered_df[(filtered_df['Rating'] >= rt_range[0]) & (filtered_df['Rating'] <= rt_range[1])]

        # --- B. LOGIC PHÂN LOẠI TRẠNG THÁI (GK AWARENESS) ---
        def classify_status_smart(row):
            # 1. Check Full / Locked
            is_potw = "POTW" in str(row['Player Type']).upper()
            added = [x for x in str(row.get('Added Skills', '')).split(',') if x.strip()]
            bench_mode = is_bench_player(row.get('Is Bench', False))

            if is_potw:
                return "Full skills"

            # 2. Xác định vị trí & Kho tương ứng
            p_pos = str(row['Position']).strip()
            is_gk = p_pos == 'GK'

            # [QUAN TRỌNG] Choose kho để check stock
            current_inv = inventory_gk if is_gk else inventory_field

            # 3. Tính toán Strict Targets (Ưu tiên tuyệt đối)
            remaining_slots = MAX_ADDED_SLOTS - len(added)
            if bench_mode:
                strict_targets = get_bench_target_skills(p_pos, str(row.get('Skills', '')), str(row.get('Added Skills', '')), remaining_slots)
            else:
                all_missing = get_recommended_skills(
                    p_pos,
                    str(row.get('Skills', '')),
                    str(row.get('Added Skills', '')),
                    15,
                    is_bench=False,
                )
                strict_targets = all_missing[:remaining_slots]

            if not strict_targets and not bench_mode:
                return "Full skills" # Không còn skill gợi ý nào
            if bench_mode and not strict_targets:
                # Bench player vẫn có thể cần Super Sub dù đã đủ 5 skill cũ
                if normalize_skill_name('Super Sub') in [normalize_skill_name(s) for s in added]:
                    return "Full skills"
                return "Missing skills to add"

            # 4. Check Stock trong kho tương ứng
            # Chỉ cần 1 skill trong nhóm Strict Targets có hàng -> Trainable
            has_stock = any(current_inv.get(s, 0) > 0 for s in strict_targets)

            if has_stock:
                return "Trainable"
            else:
                missing_name = 'Super Sub' if bench_mode and normalize_skill_name('Super Sub') not in [normalize_skill_name(s) for s in added] else (strict_targets[0] if strict_targets else 'Super Sub')
                return f"Missing skills to add ({missing_name})"

        # Áp dụng logic
        filtered_df['Train_Status'] = filtered_df.apply(classify_status_smart, axis=1)

        # Lọc theo Status người dùng chọn
        if ft_status != "All":
            filtered_df = filtered_df[filtered_df['Train_Status'] == ft_status]

        # --- C. LOGIC SẮP XẾP (BARCELONA FIRST) ---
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
            # CSS Visual
            st.markdown("""
            <style>
            .skill-slot-dot { height: 8px; width: 8px; border-radius: 50%; display: inline-block; margin-right: 2px; }
            .slot-filled { background-color: #4ade80; box-shadow: 0 0 5px #4ade80; }
            .slot-empty { background-color: #334155; border: 1px solid #475569; }
            </style>
            """, unsafe_allow_html=True)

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
                        p_skills = str(row.get('Skills', ''))
                        p_added = str(row.get('Added Skills', ''))
                        added_list = [x for x in p_added.split(',') if x.strip()]
                        n_added = len(added_list)
                        remaining_slots = MAX_ADDED_SLOTS - n_added
                        is_potw = "POTW" in str(row['Player Type']).upper()
                        
                        # B. LOGIC "DÀNH SLOT TUYỆT ĐỐI"
                        bench_mode = is_bench_player(row.get('Is Bench', False))
                        if bench_mode:
                            strict_targets = get_bench_target_skills(p_pos, p_skills, p_added, remaining_slots)
                        else:
                            all_missing_ordered = get_recommended_skills(p_pos, p_skills, p_added, 15, is_bench=False)
                            strict_targets = all_missing_ordered[:remaining_slots]

                        # LOGIC CHỌN KHO ĐỂ CHECK
                        is_gk_player = p_pos == 'GK'
                        if is_gk_player:
                            check_inventory = get_gk_inventory_from_gsheet()
                        else:
                            check_inventory = inventory_field
                            
                        # Check Stock
                        trainable_skills = [s for s in strict_targets if check_inventory.get(s, 0) > 0]
                        
                        # C. QUYẾT ĐỊNH TRẠNG THÁI NÚT
                        btn_disabled = True
                        btn_type = "secondary"
                        btn_label = "Checking..."

                        if is_potw:
                            btn_label = "🔒 POTW"
                        elif bench_mode and normalize_skill_name('Super Sub') in [normalize_skill_name(s) for s in added_list]:
                            if len(added_list) >= MAX_ADDED_SLOTS:
                                btn_label = "✅ Bench Ready"
                            elif not strict_targets:
                                btn_label = "🤷‍♂️ Đủ Skill Top"
                            elif len(trainable_skills) > 0:
                                btn_label = f"🏋️ Train ({len(trainable_skills)})"
                                btn_disabled = False
                                btn_type = "primary"
                            else:
                                missing_top1 = strict_targets[0] if strict_targets else ""
                                btn_label = f"⚠️ Missing: {missing_top1}"
                                btn_disabled = True
                        elif is_potw:
                            btn_label = "🔒 POTW"
                        elif n_added >= MAX_ADDED_SLOTS and not bench_mode:
                            btn_label = "✅ Full Slots"
                        elif not strict_targets:
                            btn_label = "🤷‍♂️ Đủ Skill Top"
                        elif len(trainable_skills) > 0:
                            btn_label = f"🏋️ Train ({len(trainable_skills)})"
                            btn_disabled = False
                            btn_type = "primary"
                        else:
                            missing_top1 = strict_targets[0] if strict_targets else ""
                            btn_label = f"⚠️ Missing: {missing_top1}"
                            btn_disabled = True

                        # D. RENDER CARD
                        slots_html = ""
                        if is_potw:
                            slots_html = "<span style='color:#d946ef; font-size:0.8em'>🔒 POTW Locked</span>"
                        else:
                            for s in range(MAX_ADDED_SLOTS):
                                cls = "slot-filled" if s < n_added else "slot-empty"
                                slots_html += f"<span class='skill-slot-dot {cls}'></span>"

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
                                st.caption(f"{p_pos} • {row['Rating']}")
                                st.markdown(f"<div>{slots_html}</div>", unsafe_allow_html=True)

                            toggle_bench = st.button(
                                "🪑 Bench" if not is_bench_player(row.get('Is Bench', False)) else "♻️ Unbench",
                                key=f"bench_{idx}",
                                use_container_width=True,
                            )
                            if toggle_bench:
                                current_bench = is_bench_player(df.at[idx, 'Is Bench'])
                                next_bench = not current_bench
                                df.at[idx, 'Is Bench'] = next_bench

                                if next_bench:
                                    added_list = [x.strip() for x in str(df.at[idx, 'Added Skills']).split(',') if x.strip()]
                                    normalized_added = [normalize_skill_name(s) for s in added_list]
                                    if normalize_skill_name('Super Sub') not in normalized_added and len(added_list) >= MAX_ADDED_SLOTS:
                                        df.at[idx, 'Added Skills'] = ', '.join(added_list[:-1])
                                    elif normalize_skill_name('Super Sub') in normalized_added:
                                        df.at[idx, 'Added Skills'] = ', '.join(added_list)

                                if save_data_to_gsheet(df):
                                    st.cache_data.clear()
                                    time.sleep(0.5)
                                    st.rerun()

                            if st.button(btn_label, key=f"tr_{idx}", disabled=btn_disabled, type=btn_type, use_container_width=True):
                                # Pass the correct inventory depending on player position to avoid extra API calls
                                show_training_modal(idx, row, inventory_gk if is_gk_player else inventory_field)

    elif current_tab == 'squad':
        st.header("⚽ Squad Management")
        sq_tab1, = st.tabs(["🤖 Auto Build (Smart)"])

        # =========================================================
        # TAB 1: AUTO BUILD (REAL-TIME & AUTO FORMATION)
        # =========================================================
        with sq_tab1:
            st.caption("🤖 Choose your squad build mode and criteria. Random mode will pick 23 players from the selected rarity group.")
            
            with st.container(border=True):
                # Chia làm 2 cột: 1 chọn chế độ, 2 chọn chi tiết
                c1, c2 = st.columns([1, 2])
                
                # Biến lưu cấu hình
                auto_find_formation = True # LUÔN LUÔN TỰ ĐỘNG TÌM SƠ ĐỒ
                selected_formation = None
                filter_col = None
                filter_val = None
                sort_mode = 'rating_desc'
                
                with c1:
                    st.markdown("##### 1. Mode")
                    build_mode = st.radio("Choose build type:", ["By Team/League", "By Stats"], horizontal=True, label_visibility="collapsed")
                
                with c2:
                    st.markdown("##### 2. Detailed configuration")
                    
                    if build_mode == "By Team/League":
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
                            col_a, col_b = st.columns([2, 1])
                            with col_a:
                                stat_field = st.selectbox(
                                    "Stat field:",
                                    [label for label, _ in GENERIC_SQUAD_FIELDS],
                                    label_visibility="collapsed"
                                )
                            with col_b:
                                stat_direction = st.selectbox(
                                    "Direction:",
                                    [label for label, _ in GENERIC_SORT_DIRECTIONS],
                                    label_visibility="collapsed"
                                )
                            direction = 'desc' if stat_direction == 'Highest first' else 'asc'
                            stat_key = dict(GENERIC_SQUAD_FIELDS).get(stat_field, 'rating')
                            sort_mode = f"{stat_key}_{direction}"
                            stat_type = f"{stat_field} ({stat_direction})"

            # --- TÍNH TOÁN VÀ HIỂN THỊ NGAY LẬP TỨC ---
            
            # 1. Kiểm tra nhanh dữ liệu (nếu chọn Team)
            if build_mode == "By Team/League" and filter_col and filter_val and filter_val != "(All)":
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

            if should_run:
                # Dùng spinner để báo đang xử lý
                with st.spinner("🤖 Scanning 80+ formations to find the optimal squad..."):
                    found_name, best_squad = find_best_formation_for_team(df, sort_mode, filter_col, filter_val)
                
            if not best_squad:
                st.warning("⚠️ No suitable players found for squad formation!")
            else:
                # Lưu squad vừa build để tab Players dùng chung logic đánh giá Top 23
                st.session_state['last_built_squad'] = best_squad
                st.session_state['last_built_formation'] = found_name

                if found_name:
                    st.success(f"✅ Best optimal lineup (Starters): **{found_name}**")

# --- CODE MỚI: KIỂM TRA & BÁO THIẾU NGƯỜI ---
                    missing_slots = [p['Position'] for p in best_squad if p.get('Is_Starter') and p['Player'] == "---"]
                    if missing_slots:
                        from collections import Counter
                        missing_counts = Counter(missing_slots)
                        missing_text = ", ".join([f"{k} ({v})" for k, v in missing_counts.items()])
                        st.error(f"⚠️ Lineup incomplete! Missing {len(missing_slots)} positions: **{missing_text}**")
                        st.info("💡 The system chose this formation because it requires the fewest additional players.")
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
                        if stat_field == "BMI":
                            bmis = []
                            for p in all_valid_players:
                                try:
                                    h = get_val(p, 'Height') / 100.0
                                    w = get_val(p, 'Weight')
                                    if h > 0: bmis.append(w/(h**2))
                                except: pass
                            avg = sum(bmis) / len(bmis) if bmis else 0
                            custom_label = "BMI Trung bình"
                            custom_value = f"{avg:.1f}"
                        else:
                            vals = [get_val(p, stat_field) for p in all_valid_players]
                            avg = sum(vals) / len(vals) if vals else 0
                            custom_label = f"{stat_field} TB (23)"
                            custom_value = f"{avg:.1f}"
                    elif "Tanks" in stat_type or "Agiles" in stat_type:
                        # Tính BMI trung bình
                        bmis = []
                        for p in all_valid_players:
                            try:
                                h = get_val(p, 'Height') / 100.0
                                w = get_val(p, 'Weight')
                                if h > 0: bmis.append(w/(h**2))
                            except: pass
                        avg = sum(bmis) / len(bmis) if bmis else 0
                        custom_label = "BMI Trung bình"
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

                # --- HIỂN THỊ METRICS ---
                if custom_label:
                    m1, m2, m3 = st.columns(3)
                    with m1: st.metric("Total Power (23)", t_rat)
                    with m2: st.metric("Avg Rating (23)", f"{a_rat:.1f}")
                    with m3: st.metric(custom_label, custom_value)
                else:
                    m1, m2, m3 = st.columns(3)
                    with m1: st.metric("Total Power (23)", t_rat)
                    with m2: st.metric("Avg Rating (23)", f"{a_rat:.1f}")
                    with m3: st.metric("Squad size", f"{total_players}/23")
                
                st.divider()
                
                # --- HIỂN THỊ SÂN VÀ BẢNG ---
                col_view1, col_view2 = st.columns([1.3, 1]) 
                
                # Xác định metric để hiển thị tooltip trên sân
                metric_to_show = None
                
                if build_mode == "By Stats":
                    if stat_category == "Stat + Direction":
                        if stat_field == "BMI":
                            metric_to_show = 'BMI'
                        else:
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
                        # BMI (Tanks / Agiles)
                        elif "Tanks" in stat_type or "Agiles" in stat_type or "BMI" in stat_type:
                            metric_to_show = 'BMI'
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

                # --- BẮT ĐẦU THAY ĐỔI TỪ ĐÂY ---
                # Thay vì chia cột, hiển thị Full width
                st.write("") # Spacer
                
                # Gọi hàm render mới
                render_pitch_view(best_squad, formation_name=found_name, sort_mode=sort_mode)
               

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
                    calculated_physics = calculate_physics_fields(player_info)
                    player_info.update(calculated_physics)
                    name_value = player_info.get('Player') or default_name or "Unknown Player"
                    st.session_state.add_preview_data = {
                        'Player': name_value,
                        'Rating': player_info.get('Rating', 0),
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
                        **{field: player_info.get(field, '') for field in BODY_MODEL_FIELDS},
                        'Booster Type': 'None',
                        'National Booster': False,
                        'Booster Rating 1-7': 0,
                        'Booster Rating 8-10': 0,
                        'Booster Rating 11-23': 0,
                    }
                    st.session_state.add_show_form = True
                    st.success("✅ Successfully fetched info from PESDB!")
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
            
            # ========== CHỌN CHẾ ĐỘ ==========
            mode = st.radio(
                "Choose mode",
                ["➕ Add", "🔄 Upgrade existing player"],
                horizontal=True,
                key="add_mode_radio"
            )
            
            st.session_state.add_mode = 'upgrade' if mode == "🔄 Upgrade existing player" else 'new'
            
            st.divider()
            
            # ========== CHẾ ĐỘ UPGRADE ==========
            if st.session_state.add_mode == 'upgrade':
                st.info("💡 This mode automatically finds and replaces old cards (same name + Club + Nation + League)")
                
                # Bước 1: Choose cầu thủ
                existing_players = sorted(df['Player'].astype(str).unique().tolist())
                selected_player = st.selectbox(
                    "1️⃣ Choose player to upgrade",
                    options=[""] + existing_players,
                    help="Choose a player from the existing list"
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
                            for field in BODY_MODEL_FIELDS:
                                manual_preview[field] = ''
                            st.session_state.add_preview_data = manual_preview
                            st.session_state.add_show_form = True
                            st.rerun()
                    
                    st.divider()
                    st.caption("🎯 **Guide:** Enter the PESDB player URL to fetch info automatically, or choose 'Enter manually' to fill it in yourself")

            else:
                if not st.session_state.add_show_form:
                    st.markdown("### 🔗 Step 1: Enter PESDB URL")
                    st.info("💡 Enter the PESDB player URL to automatically fetch full player info")

                    pesdb_input = st.text_input(
                        "PESDB URL or Player ID",
                        placeholder="Example: https://pesdb.net/efootball/players/youri-tielemans-106799730583961",
                        help="Use the full PESDB player page URL. This source is now the primary fetch target for all player lookups."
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
                            for field in BODY_MODEL_FIELDS:
                                manual_preview[field] = ''
                            st.session_state.add_preview_data = manual_preview
                            st.session_state.add_show_form = True
                            st.rerun()
                    
                    st.divider()
                    st.caption("🎯 **Guide:** Enter the PESDB URL to fetch info automatically, or choose 'Enter manually' to fill it in yourself")
            
            # ========== BƯỚC 2: PREVIEW & CHỈNH SỬA (CHUNG CHO CẢ 2 MODE) ==========
            if st.session_state.add_show_form and st.session_state.add_preview_data:
                data = st.session_state.add_preview_data
                
                st.markdown("### 📋 Step 2: Review & edit")
                
                # Hiển thị hình ảnh nếu có Player ID
                if data.get('Player_ID'):
                    col_img, col_info = st.columns([1, 3])
                    with col_img:
                        image_url = make_pesdb_player_image_url(data['Player_ID'])
                        if image_url:
                            try:
                                st.image(image_url, width=200)
                            except Exception:
                                st.caption("🖼️ Player image unavailable")
                        else:
                            st.caption("🖼️ Player image unavailable")
                    with col_info:
                        st.markdown(f"## {data.get('Player', 'Unknown Player')}")
                        # Hiển thị nhanh các vị trí
                        st.caption(f"**Main Position:** {data.get('Position')} | **Secondary:** {data.get('Secondary Positions')}")
                else:
                    st.markdown(f"## ✍️ Enter new player information")

                with st.expander("📦 Body Model Preview", expanded=True):
                    cols = st.columns(2)
                    for idx, field_name in enumerate(BODY_MODEL_FIELDS):
                        with cols[idx % 2]:
                            value = data.get(field_name, '')
                            st.text_input(
                                field_name,
                                value=str(value) if str(value).strip() else "Not available",
                                key=f"preview_{field_name}",
                                disabled=True
                            )

                st.divider()

                # Form chỉnh sửa
                with st.form("add_player_final_form", clear_on_submit=False):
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
                        existing_positions = sorted(df['Position'].unique().tolist(), key=lambda x: POSITION_ORDER.get(x, 999))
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
                    
                    st.divider()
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
                    
                    with col2:
                        existing_clubs = [""] + sorted([x for x in df['Club'].astype(str).unique() if str(x).strip()])
                        current_club = data.get('Club', '')
                        if current_club and current_club not in existing_clubs:
                            existing_clubs.insert(1, current_club)
                        club_idx = existing_clubs.index(current_club) if current_club in existing_clubs else 0
                        club = st.selectbox("⚽ Club", existing_clubs, index=club_idx)
                        if club == "":
                            club_new = st.text_input("Enter a new club", key="club_new")
                            if club_new:
                                club = club_new
                    
                    with col3:
                        existing_leagues = [""] + sorted([x for x in df['League'].astype(str).unique() if str(x).strip()])
                        current_league = data.get('League', '')
                        if current_league and current_league not in existing_leagues:
                            existing_leagues.insert(1, current_league)
                        league_idx = existing_leagues.index(current_league) if current_league in existing_leagues else 0
                        league = st.selectbox("🏆 League", existing_leagues, index=league_idx)
                        if league == "":
                            league_new = st.text_input("Enter a new league", key="league_new")
                            if league_new:
                                league = league_new
                    
                    # Row 4: Thể chất & thuộc tính
                    st.divider()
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
                    st.divider()
                    st.subheader("🎮 Skills")
                    skills = st.text_area(
                        "Skill list (comma-separated)",
                        value=data.get('Skills', ''),
                        height=100,
                        help="Example: Heading, Man Marking, Interception"
                    )
                    
                    st.divider()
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

                    st.divider()
                    
                    # Buttons
                    col1, col2, col3 = st.columns([2, 1, 1])
                    with col2:
                        cancel_btn = st.form_submit_button("❌ Cancel", use_container_width=True)
                    with col3:
                        save_btn = st.form_submit_button("💾 Save player", type="primary", use_container_width=True)
                    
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
                                    new_df.at[old_idx, 'Added Skills'] = ""
                                    for field in BODY_MODEL_FIELDS:
                                        new_df.at[old_idx, field] = data.get(field, '')
                                    new_df.at[old_idx, 'Epic_Priority'] = 0 if player_type_norm == "EPIC" else 1
                                    new_df.at[old_idx, 'National Booster'] = booster_type == 'National'
                                    new_df.at[old_idx, 'Booster Type'] = booster_type
                                    new_df.at[old_idx, 'Booster Rating 1-7'] = booster_1_7 if booster_enabled else 0
                                    new_df.at[old_idx, 'Booster Rating 8-10'] = booster_8_10 if booster_enabled else 0
                                    new_df.at[old_idx, 'Booster Rating 11-23'] = booster_11_23 if booster_enabled else 0
                                    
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
                                        "Added Skills": "",
                                        **{field: data.get(field, '') for field in BODY_MODEL_FIELDS},
                                        "Epic_Priority": 0 if player_type_norm == "EPIC" else 1,
                                        "National Booster": booster_type == 'National',
                                        "Booster Type": booster_type,
                                        "Booster Rating 1-7": booster_1_7 if booster_enabled else 0,
                                        "Booster Rating 8-10": booster_8_10 if booster_enabled else 0,
                                        "Booster Rating 11-23": booster_11_23 if booster_enabled else 0,
                                    }
                                    
                                    new_df = pd.concat([new_df, pd.DataFrame([new_player])], ignore_index=True)
                                    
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
                                    "Added Skills": "",
                                        **{field: data.get(field, '') for field in BODY_MODEL_FIELDS},
                                    "Epic_Priority": 0 if player_type_norm == "EPIC" else 1,
                                    "National Booster": booster_type == 'National',
                                    "Booster Type": booster_type,
                                    "Booster Rating 1-7": booster_1_7 if booster_enabled else 0,
                                    "Booster Rating 8-10": booster_8_10 if booster_enabled else 0,
                                    "Booster Rating 11-23": booster_11_23 if booster_enabled else 0,
                                }

                                new_df = pd.concat([df, pd.DataFrame([new_player])], ignore_index=True)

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
            
    elif current_tab == 'inventory':
        st.header("📦 Skill Inventory Management")

        # --- 1. CSS CUSTOM ---
        st.markdown("""
        <style>
        .skill-card {
            background-color: #1e293b; border-radius: 12px; padding: 15px;
            border: 1px solid rgba(255,255,255,0.05); box-shadow: 0 4px 6px rgba(0,0,0,0.2);
            text-align: center; height: 100%;
        }
        .skill-icon { font-size: 24px; margin-bottom: 5px; }
        .skill-name { 
            font-weight: 700; color: #f8fafc; font-size: 0.85rem; 
            margin-bottom: 10px; min-height: 40px; display: flex; 
            align-items: center; justify-content: center;
        }
        .stNumberInput label { display: none; }
        .quantity-badge { font-size: 0.8rem; margin-bottom: 5px; text-transform: uppercase; }
        .has-stock { color: #4ade80; font-weight: bold; }
        .no-stock { color: #ef4444; }
        </style>
        """, unsafe_allow_html=True)

        # --- 2. CHỌN KHO (FIELD vs GK) ---
        inv_type = st.radio("📂 Choose Kho:", ["🏃 Player (Field)", "🧤 Goalkeeper (GK)"], horizontal=True)
        is_gk_mode = "Goalkeeper (GK)" in inv_type

        # --- 3. LOAD DATA TƯƠNG ỨNG ---
        if is_gk_mode:
            inventory = get_gk_inventory_from_gsheet()
            # GK chỉ dùng đúng list priority đã định nghĩa, không có category phức tạp
            target_skills = GK_SKILLS_PRIORITY_LIST
            # Gom tất cả vào 1 nhóm duy nhất cho gọn
            grouped_skills = {"🧤 Goalkeeper Skills": target_skills}
            st.info("💡 This is a separate GK inventory. Skills here are not shared with regular players.")
        else:
            inventory = get_inventory()
            all_skills = get_all_known_skills()
            # Logic phân loại cũ cho Field Players
            STRICT_CATEGORIES = {
                "🎮 Dribbling": ["Sole Control", "Scissors Feint", "Double Touch", "Flip Flap", "Marseille Turn", "Sombrero", "Chop Turn", "Cut Behind & Turn", "Scotch Move", "Rabona"],
                "⚽ Passing": ["Weighted Pass", "Pinpoint Crossing", "One-touch Pass", "Through Passing", "No Look Pass", "Low Lofted Pass", "Long Throw"],
                "🎯 Shooting": ["First-time Shot", "Long Range Shooting", "Long-Range Curler", "Outside Curler", "Chip Shot Control", "Knuckle Shot", "Dipping Shot", "Rising Shot", "Acrobatic Finishing"],
                "🛡️ Defense": ["Man Marking", "Track Back", "Acrobatic Clearance", "Interception", "Blocker", "Heading", "Aerial Superiority", "Sliding Tackle"],
                "✨ Other": ["Captaincy", "Super Sub", "Fighting Spirit", "Gamesmanship", "Penalty Specialist", "Heel Trick"]
            }
            # Gom skill GK ra khỏi list Field (nếu muốn ẩn GK skills ở kho thường)
            # Tuy nhiên code cũ bạn đang gộp chung, giờ ta chỉ hiển thị những gì không phải GK specific hoặc cứ để full
            # Để đơn giản và đúng logic cũ: Field Inventory chứa tất cả skill (trừ những cái thuần GK nếu muốn lọc)
            
            grouped_skills = {k: [] for k in STRICT_CATEGORIES.keys()}
            grouped_skills["❓ Unsorted"] = []
            
            # Helper map
            skill_to_cat = {}
            for cat, skills in STRICT_CATEGORIES.items():
                for s in skills: skill_to_cat[s.lower().replace("-", " ").replace(" ", "")] = cat
            
            for skill in all_skills:
                # Bỏ qua skill thuần GK ở kho Field (để đỡ rối)
                if skill.startswith("GK "): continue 
                
                s_norm = skill.lower().replace("-", " ").replace(" ", "")
                found = False
                if s_norm in skill_to_cat:
                    grouped_skills[skill_to_cat[s_norm]].append(skill)
                    found = True
                else:
                    for cat, targets in STRICT_CATEGORIES.items():
                        for t in targets:
                            if t.lower().replace("-", " ").replace(" ", "") in s_norm:
                                grouped_skills[cat].append(skill)
                                found = True
                                break
                        if found: break
                if not found: grouped_skills["❓ Unsorted"].append(skill)
            
            grouped_skills = {k: v for k, v in grouped_skills.items() if v}

        # --- 4. SUMMARY ---
        total_items = sum(inventory.values())
        with st.container(border=True):
            c1, c2, c3 = st.columns([2, 1, 1])
            with c1:
                st.markdown(f"### 🎒 Inventory ({'GK' if is_gk_mode else 'Field'}): <span style='color:#4ade80'>{total_items}</span> cards", unsafe_allow_html=True)
            with c2:
                if st.button("🔄 Refresh", use_container_width=True):
                    st.cache_data.clear()
                    st.rerun()
            with c3:
                if 'confirm_delete_inventory' not in st.session_state:
                    st.session_state['confirm_delete_inventory'] = False

                if st.button("🗑️ Delete this inventory", type="primary"):
                    st.session_state['confirm_delete_inventory'] = True

                if st.session_state.get('confirm_delete_inventory'):
                    st.warning("⚠️ This will delete all inventory data. This action is irreversible.")
                    col_yes, col_no = st.columns([1,1])
                    with col_yes:
                        if st.button("⚠️ Yes, delete everything", key="confirm_delete_yes", type="primary"):
                            if is_gk_mode:
                                save_gk_inventory_to_gsheet({k:0 for k in GK_SKILLS_PRIORITY_LIST})
                            else:
                                save_skill_inventory_to_gsheet({})
                            st.session_state['confirm_delete_inventory'] = False
                            st.rerun()
                    with col_no:
                        if st.button("Cancel", key="confirm_delete_cancel"):
                            st.session_state['confirm_delete_inventory'] = False
                            st.rerun()

        st.write("") 

        # --- 5. FORM EDIT ---
        with st.form("inventory_form"):
            tabs = st.tabs(list(grouped_skills.keys()))
            new_values = {}

            for tab_idx, (cat_name, skills_in_cat) in enumerate(grouped_skills.items()):
                with tabs[tab_idx]:
                    cols = st.columns(4)
                    # Preserve explicit priority order for GK inventory; alphabetical for Field
                    if is_gk_mode:
                        skills_iter = skills_in_cat
                    else:
                        skills_iter = sorted(skills_in_cat)
                    for i, skill in enumerate(skills_iter):
                        current_qty = inventory.get(skill, 0)
                        
                        icon = "🧤" if is_gk_mode else "✨"
                        if "Dribbling" in cat_name: icon = "🎮"
                        elif "Passing" in cat_name: icon = "⚽"
                        elif "Shooting" in cat_name: icon = "🎯"
                        elif "Defense" in cat_name: icon = "🛡️"
                        
                        stock_class = "has-stock" if current_qty > 0 else "no-stock"
                        stock_text = "In stock" if current_qty > 0 else "Out of stock"
                        
                        with cols[i % 4]:
                            st.markdown(f"""
                            <div class="skill-card">
                                <div class="skill-icon">{icon}</div>
                                <div class="skill-name">{skill}</div>
                                <div class="quantity-badge {stock_class}">{stock_text}</div>
                            </div>
                            """, unsafe_allow_html=True)
                            
                            widget_key = f"inv_{'gk' if is_gk_mode else 'field'}_{skill}"
                            val = st.number_input(
                                f"{skill}", min_value=0, max_value=999, 
                                value=int(current_qty), step=1, key=widget_key, 
                                label_visibility="collapsed"
                            )
                            new_values[skill] = val
                            st.write("") 

            st.divider()
            col_submit, col_info = st.columns([1, 3])
            with col_submit:
                submitted = st.form_submit_button("💾 UPDATE INVENTORY", type="primary", use_container_width=True)
            with col_info:
                st.caption("💡 You are editing the **" + ("GK" if is_gk_mode else "PLAYER") + " inventory. Please review carefully before saving.")

        # --- 6. SAVE LOGIC ---
        if submitted:
            has_changes = False
            final_inventory = {}
            for skill, new_qty in new_values.items():
                old_qty = inventory.get(skill, 0)
                if new_qty != old_qty: has_changes = True
                if new_qty > 0: final_inventory[skill] = int(new_qty)
            
            # Với GK, giữ nguyên các key bằng 0 để đảm bảo list priority luôn đủ
            if is_gk_mode:
                for k in GK_SKILLS_PRIORITY_LIST:
                    if k not in final_inventory: final_inventory[k] = 0

            if has_changes:
                with st.spinner("Saving..."):
                    success = False
                    if is_gk_mode: success = save_gk_inventory_to_gsheet(final_inventory)
                    else: success = save_skill_inventory_to_gsheet(final_inventory)
                    
                    if success:
                        st.toast("✅ Saved successfully!", icon="💾")
                        st.cache_data.clear()
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error("❌ Error saving.")
            else:
                st.toast("⚠️ No changes detected.", icon="ℹ️")


if __name__ == "__main__":
    main()
