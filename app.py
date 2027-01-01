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

from ef_calculator import (
    EFAutoBuild,
    EFConstants,
    EFMath,
    _CALC_ALL_STATS,
    _CALC_DEFAULT_STATS,
    _CALC_GROUPS,
    _CALC_HEIGHT_COEF,
    _CALC_NORMAL_BOOSTERS,
    _CALC_POS_INDEX,
    _CALC_PROF_THRESHOLDS,
    _CALC_SCRAPER_MAP,
    _CALC_STAT_COEF,
    _SQUAD_LINK_SINGLE_IDS,
    _calc_best_build,
    _calc_final_stat,
    _calc_point_cost,
    _calc_precise_for_build,
    _calc_prof_boost,
    _calc_total_cost,
    compute_auto_max_rating,
)
from ef_skills import (
    POSITION_SKILLS_PRIORITY,
    _excluded_recommended_skills,
    _skill_rank_points,
    get_combined_recommended_skills,
    get_player_positions,
    get_position_recommended_skills,
    is_bench_player,
    normalize_player_type,
    normalize_skill_name,
)
from ef_data import (
    HEADERS,
    PESDB_IMAGE_URL_BASE,
    PESDB_PLAYER_URL_BASE,
    PROTECTED_CLUBS,
    _EFHUB_NATIONS,
    _EFHUB_SKILLS,
    _EFHUB_STAT_NAMES,
    _EFHUB_STYLES,
    _F_STAT_ORDER,
    _booster_tier_rating,
    _build_fetch_error_debug,
    _build_pesdb_player_url,
    _build_sheet_fields,
    _clean_numeric_field,
    _efhub_embedded_int,
    _extract_definition_pairs,
    _extract_featured_pack_from_player_html,
    _extract_field_from_rows,
    _extract_pack_player_links,
    _fetch_efootballdb_player_name,
    _find_section_rows,
    _is_peak_booster_card,
    _is_total_package,
    _normalize_booster_type,
    _parse_bool,
    _peak_booster_rating,
    _slugify_player_name,
    _write_build_fields,
    apply_base_cache,
    apply_club_league_booster,
    apply_national_booster,
    apply_saved_build,
    auto_update_target_lists,
    calculate_top23_count,
    check_squad_requirement,
    efhub_to_pesdb_html,
    extract_card_type_from_html,
    extract_full_player_info,
    extract_max_level_rating,
    extract_pesdb_player_id,
    extract_player_skills,
    extract_secondary_positions,
    fetch_efhub_fallback_html,
    fetch_efhub_raw_html,
    fetch_pesdb_raw_html,
    get_gsheet_connection,
    get_top23_indices,
    load_data_from_gsheet,
    make_pesdb_player_image_url,
    parse_efhub_player,
    save_data_to_gsheet,
    target_clubs,
    target_leagues,
    target_nations,
)
# Streamlit can rerun app.py while keeping an older ef_squad module in
# sys.modules after a git update. Reload it when newly added names are
# missing, and force ef_ui to load fresh against the reloaded module.
import importlib as _importlib
import ef_squad as _ef_squad_module
import ef_data as _ef_data_module
import ef_verdict as _ef_verdict_module
if (not hasattr(_ef_squad_module, "choose_random_category")
        or not hasattr(_ef_squad_module, "ACTUAL_SQUAD_DEPTH_LOGIC")
        or not hasattr(_ef_squad_module, "BALANCED_SQUAD_LOGIC")
        or not hasattr(_ef_squad_module, "PHYSIQUE_SQUAD_LOGIC")
        or not hasattr(_ef_data_module, "PHYSIQUE_SQUAD_LOGIC")
        or not hasattr(_ef_data_module, "SECONDARY_FAMILIARITY_LOGIC")
        or not hasattr(_ef_squad_module, "SECONDARY_FAMILIARITY_LOGIC")
        or not hasattr(_ef_squad_module, "SQUAD_PERFORMANCE_LOGIC")
        or not hasattr(_ef_data_module, "SQUAD_PERFORMANCE_LOGIC")
        or not hasattr(_ef_data_module, "BARCA_EXTRA_POSITIONS_LOGIC")
        or not hasattr(_ef_squad_module, "BARCA_EXTRA_POSITIONS_LOGIC")
        or not hasattr(_ef_data_module, "SQUAD_EXCLUDED_POSITIONS_LOGIC")
        or not hasattr(_ef_squad_module, "SQUAD_EXCLUDED_POSITIONS_LOGIC")
        or not hasattr(_ef_squad_module, "SQUAD_HIERARCHY_LOGIC")
        or not hasattr(_ef_data_module, "_extract_other_version_ids")
        or not hasattr(_ef_data_module, "EXACT_PEAK_LOGIC")
        or not hasattr(_ef_data_module, "ACTUAL_SQUAD_DEPTH_LOGIC")
        or not hasattr(_ef_verdict_module, "EXACT_PEAK_LOGIC")
        or not hasattr(_ef_verdict_module, "DUPLICATE_REASON_LOGIC")
        or not hasattr(_ef_verdict_module, "BASE_FIRST_DUPLICATE_LOGIC")
        or not hasattr(_ef_verdict_module, "TARGET_EFFECTIVE_DUPLICATE_LOGIC")
        or not hasattr(_ef_verdict_module, "BOOSTER_CERTAINTY_DUPLICATE_LOGIC")
        or not hasattr(_ef_verdict_module, "ACTUAL_SQUAD_DEPTH_LOGIC")):
    _importlib.reload(_ef_data_module)
    _importlib.reload(_ef_squad_module)
    _importlib.reload(_ef_verdict_module)
    sys.modules.pop("ef_ui", None)

from ef_squad import (
    ALL_FORMATIONS,
    ALL_FORMATION_COORDS,
    ATTACK_POSITIONS,
    CF_PRIMARY_AT_AMF_WEIGHT,
    CUSTOM_FORMATION_NAMES,
    DEFENDER_POSITIONS,
    GENERATED_FORMATION_NAMES,
    LONE_DMF_AMF_WEIGHT,
    MAX_SQUAD_SIZE,
    MIDFIELD_POSITIONS,
    NON_BACK_FOUR_WEIGHT,
    NON_STRIKER_PAIR_WEIGHT,
    NON_TWO_CF_WEIGHT,
    POSITIONS,
    POSITION_LIMITS,
    POSITION_ORDER,
    POSITION_STYLES,
    WIDE_MIDFIELD_WEIGHT,
    _build_edit_position_formations,
    _calculate_squad_depths,
    _calculate_squad_final_ratings,
    _cf_primary_at_amf_weight,
    _formation_counts,
    _formation_is_feasible,
    _formation_line_counts,
    _formation_midfield_weight,
    _formation_preference_weight,
    _formation_striker_weight,
    _generated_formation_coords,
    _get_player_boosted_rating,
    _get_squad_total_boosted_rating,
    _max_possible_booster_rating,
    _mobile_pitch_layout,
    _parse_secondary_positions,
    _plan_second_half,
    _pool_eligible_positions,
    _position_assignment_bonus,
    _prefer_higher_rated_strikers_at_cf,
    _preselect_formation_candidates,
    _primary_position_of,
    _solve_squad_assignment,
    _solve_united_nations_assignment,
    _squad_candidates,
    _squad_numeric,
    _squad_objective_score,
    _united_nations_candidates,
    _united_nations_effective_rating,
    _weak_foot_value,
    apply_squad_national_boosters,
    auto_build_squad,
    choose_random_category,
    eligible_random_categories,
    find_best_formation_for_team,
    formation_name_for_positions,
    get_random_feasible_formation,
    is_formation_feasible,
    is_valid_edit_position_formation,
    prioritize_strongest_starting_xi,
    register_custom_formation,
    render_pitch_view,
    second_half_replacements,
    squad_card_key,
    validate_squad_designations,
)
from ef_verdict import (
    BUILTIN_CLUB_LEAGUE,
    _norm_club_key,
    _owned_dup_peak,
    build_squad_based_effective_ratings,
    build_verdict_payload,
    derive_club_league_map,
    evaluate_candidate_pick,
    get_player_rank,
)
from ef_ui import (
    APP_THEME,
    GENERIC_SORT_DIRECTIONS,
    GENERIC_SQUAD_FIELDS,
    SPECIAL_SQUAD_OPTIONS,
    build_calculator_component,
    build_top23_map,
    efootball_run_component,
    fast_rank,
    formation_editor_component,
    initialize_session_state,
    inject_modern_ui_theme,
    render_app_hero,
    render_efootball_card_html,
    show_player_modal,
    render_tab_overview,
    render_tab_players,
    render_tab_skills,
    render_tab_squad,
    render_tab_add,
    render_tab_calculator,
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
            ["📊 Overview", "👥 Manage Players", "🎮 Manage Skills", "🧮 Build Calculator"],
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

    
    # Tạo map cho 3 nhóm
    club_top_map = build_top23_map(df, 'Club')
    league_top_map = build_top23_map(df, 'League')
    nation_top_map = build_top23_map(df, 'Nation')
    
    # Hàm tra cứu nhanh
    
    if df.empty:
        st.error("No player data available!")
        return

    current_tab = st.session_state.current_tab

    # render_app_hero() dọc được xóa - dead code
    # if SHOW_APP_HERO and current_tab == 'overview':
    #     render_app_hero(df)

    # Đảm bảo dòng 'if' này thẳng hàng với các dòng code khác trong hàm main()
    if current_tab == 'overview':
        render_tab_overview(df)
    elif current_tab == 'players':
        render_tab_players(df)
    elif current_tab == 'skills':
        render_tab_skills(df)
    elif current_tab == 'squad':
        render_tab_squad(df)
    elif current_tab == 'add':
        render_tab_add(df)
    elif current_tab == 'calculator':
        render_tab_calculator(df)



if __name__ == "__main__":
    main()
