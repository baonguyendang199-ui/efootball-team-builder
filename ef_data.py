# -*- coding: utf-8 -*-
"""ef_data — split verbatim from app.py (2026-12-26 refactor).
Code moved without behavior/UI/rules changes; see app.py for entry point.
"""
import functools
import json
import re
import time
import unicodedata

import gspread
import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup
from google.oauth2.service_account import Credentials

from ef_calculator import (
    EFConstants,
    _CALC_ALL_STATS,
    _CALC_NORMAL_BOOSTERS,
    _CALC_POS_INDEX,
    _CALC_SCRAPER_MAP,
    _CALC_STAT_COEF,
    compute_auto_max_rating,
)

# Marker for Streamlit stale-module guard in app.py.
EXACT_PEAK_LOGIC = True
ACTUAL_SQUAD_DEPTH_LOGIC = True
PHYSIQUE_SQUAD_LOGIC = True
SECONDARY_FAMILIARITY_LOGIC = True
SQUAD_PERFORMANCE_LOGIC = True
BARCA_EXTRA_POSITIONS_LOGIC = True
SQUAD_EXCLUDED_POSITIONS_LOGIC = True

# Derived physique metrics (reverse-engineered eFHUB/Amadeusz formulas;
# see workspace/efhub-physics-formulas.md).  Player Model parameters are
# cached in Build JSON cardMeta.playerModel; metric columns are derived
# on load and never persisted as sheet columns.
PLAYER_MODEL_FIELDS = (
    'Neck Length', 'Neck Size', 'Shoulder Height', 'Shoulder Width',
    'Chest Measurement', 'Waist Size', 'Arm Size', 'Arm Length',
    'Thigh Size', 'Calf Size', 'Leg Length',
)
PHYSIQUE_METRICS = (
    'Leg Coverage', 'Arm Coverage', 'Peak Jump Height',
    'Torso Collision Width', 'Leg-length Equivalent Height',
)


# Position familiarity is stored without conflating its two PESDB tiers:
# column U "Secondary Positions" is Full Familiarity secondary only;
# Build JSON cardMeta.fullPositions includes the primary, while
# cardMeta.partialPositions is Partial only.  Build Squad derives a
# separate eligibility set (see squad_secondary_positions): Full only,
# plus at most two user-ticked extras for FC Barcelona cards, stored
# in cardMeta.squadExtraPositions and chosen from Partial/adjacent.
# A per-card user exclusion in cardMeta.squadExcludedPositions removes
# a position from Build Squad eligibility only; it never rewrites the
# stored Full/Partial familiarity above.
ADJACENT_POSITIONS = {
    'LWF': ('CF', 'LMF', 'SS'), 'CF': ('SS', 'LWF', 'RWF'),
    'RWF': ('CF', 'SS', 'RMF'),
    'LMF': ('LWF', 'AMF', 'CMF', 'DMF', 'LB'),
    'SS': ('CF', 'LWF', 'RWF', 'AMF'),
    'RMF': ('RWF', 'DMF', 'CMF', 'AMF', 'RB'),
    'AMF': ('SS', 'CMF', 'LMF', 'RMF'),
    'CMF': ('AMF', 'DMF', 'RMF', 'LMF'),
    'DMF': ('LMF', 'RMF', 'CMF', 'CB'),
    'LB': ('CB', 'LMF'), 'CB': ('LB', 'RB', 'DMF'),
    'RB': ('RMF', 'CB'), 'GK': (),
}


def parse_position_list(raw):
    """Ordered unique valid position codes from a list or delimited text."""
    values = raw if isinstance(raw, (list, tuple, set)) else re.split(
        r'[,;/|]+', str(raw or ''))
    out = []
    for value in values:
        pos = str(value or '').strip().upper()
        if pos in EFConstants.POSITIONS and pos not in out:
            out.append(pos)
    return out


@functools.lru_cache(maxsize=4096)
def _parse_build_json_cached(raw):
    """Parsed Build JSON for READ-ONLY callers, cached by raw text.

    Squad building asks booster/familiarity/physique questions about
    the same 459 cards hundreds of times; re-parsing each card's
    Build JSON per question dominated build time.  Callers that
    mutate a build must use _parse_build_json (fresh dict) instead.
    """
    try:
        parsed = json.loads(raw or '')
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _build_json_readonly(raw):
    if isinstance(raw, dict):
        return raw
    return _parse_build_json_cached(str(raw or ''))


def _row_value(row, key, default=''):
    try:
        value = row.get(key, default)
    except AttributeError:
        return default
    if value is None or (isinstance(value, float) and value != value):
        return default
    return value


@functools.lru_cache(maxsize=4096)
def _card_familiarity_cached(primary, secondary_raw, build_raw):
    build = _parse_build_json_cached(build_raw)
    meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
    if not primary:
        primary = str(meta.get('position') or '').strip().upper()
    full = parse_position_list(meta.get('fullPositions'))
    partial = parse_position_list(meta.get('partialPositions'))
    if not full:
        full = parse_position_list(secondary_raw)
        if primary and primary not in full:
            full = [primary, *full]
    elif primary and primary not in full:
        full = [primary, *full]
    partial = [pos for pos in partial if pos not in full]
    return primary, tuple(full), tuple(partial)


def card_familiarity_positions(row):
    """(primary, full, partial) from cardMeta, falling back to column U.

    The fallback is deliberately Full-only: column U must never be
    interpreted as Partial.  If cardMeta has no fullPositions yet, its
    partialPositions (when present) are still honoured.
    """
    primary = str(_row_value(row, 'Position', '') or '').strip().upper()
    build_raw = _row_value(row, 'Build', '')
    if isinstance(build_raw, dict):
        # Unusual in-memory row: bypass the text-keyed cache.
        meta = build_raw.get('cardMeta') if isinstance(build_raw.get('cardMeta'), dict) else {}
        if not primary:
            primary = str(meta.get('position') or '').strip().upper()
        full = parse_position_list(meta.get('fullPositions'))
        partial = parse_position_list(meta.get('partialPositions'))
        if not full:
            full = parse_position_list(_row_value(row, 'Secondary Positions', ''))
            if primary and primary not in full:
                full = [primary, *full]
        elif primary and primary not in full:
            full = [primary, *full]
        return primary, full, [pos for pos in partial if pos not in full]
    primary, full, partial = _card_familiarity_cached(
        primary, str(_row_value(row, 'Secondary Positions', '') or ''),
        str(build_raw or ''))
    return primary, list(full), list(partial)


def barca_extra_position_candidates(row):
    """Tickable extras for a Barcelona card: Partial + adjacent.

    Primary and Full Familiarity positions are excluded because Build
    Squad already allows them.  Partial positions come first, then
    adjacent-to-primary positions not already listed.
    """
    if str(_row_value(row, 'Club', '') or '').strip() != 'FC Barcelona':
        return []
    primary, full, partial = card_familiarity_positions(row)
    excluded = set(squad_excluded_positions(row))
    out = []
    for pos in [*partial, *ADJACENT_POSITIONS.get(primary, ())]:
        if (pos != primary and pos not in full and pos not in excluded
                and pos not in out):
            out.append(pos)
    return out


def barca_extra_positions(row):
    """User-ticked Barcelona extras, validated and capped at two."""
    candidates = barca_extra_position_candidates(row)
    if not candidates:
        return []
    build = _build_json_readonly(_row_value(row, 'Build', ''))
    meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
    selected = parse_position_list(meta.get('squadExtraPositions'))
    return [pos for pos in selected if pos in candidates][:2]


def squad_excluded_positions(row):
    """Per-card positions the user barred from Build Squad.

    Stored in cardMeta.squadExcludedPositions.  This is a Squad-only
    override: column U and cardMeta Full/Partial familiarity remain
    exactly as PESDB reports them (e.g. Yaya Touré keeps Full CB in
    storage, but Build Squad must never place or count him at CB).
    """
    build = _build_json_readonly(_row_value(row, 'Build', ''))
    meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
    return parse_position_list(meta.get('squadExcludedPositions'))


def squad_secondary_positions(row):
    """Secondary positions Build Squad may use for this card.

    Stored data stays Full/Partial separated.  Every card may use its
    Full secondary positions; an FC Barcelona card may additionally
    use at most two user-ticked Partial/adjacent extras.  There is no
    automatic Partial/adjacent expansion.  User-excluded positions
    are removed last, so an exclusion beats Full and ticked extras.
    """
    primary, full, _partial = card_familiarity_positions(row)
    excluded = set(squad_excluded_positions(row))
    secondary = [pos for pos in full
                 if pos != primary and pos not in excluded]
    for pos in barca_extra_positions(row):
        if pos not in secondary and pos not in excluded:
            secondary.append(pos)
    return secondary


def squad_eligible_positions(row):
    """All Build Squad slots a card may fill (primary + secondary).

    An excluded position is removed even if it is the primary, so
    every solver/balance/bench/H2/random path can share this set.
    """
    primary, _full, _partial = card_familiarity_positions(row)
    excluded = set(squad_excluded_positions(row))
    eligible = []
    for pos in [primary, *squad_secondary_positions(row)]:
        if pos and pos not in excluded and pos not in eligible:
            eligible.append(pos)
    return eligible


def apply_barca_extra_positions(df, selections):
    """Return a copy with ticked extras written to Build cardMeta.

    ``selections`` maps dataframe index -> iterable of positions.
    Only FC Barcelona rows are changed; each selection is validated
    against that card's Partial/adjacent candidates and capped at
    two.  Other Build/cardMeta fields are preserved.
    """
    if df is None:
        return df
    out = df.copy()
    if 'Build' not in out.columns:
        out['Build'] = ''
    for idx, raw_selected in (selections or {}).items():
        if idx not in out.index:
            continue
        row = out.loc[idx]
        if str(_row_value(row, 'Club', '') or '').strip() != 'FC Barcelona':
            continue
        candidates = barca_extra_position_candidates(row)
        selected = [pos for pos in parse_position_list(raw_selected)
                    if pos in candidates][:2]
        build = _parse_build_json(out.at[idx, 'Build']) \
            if '_parse_build_json' in globals() else {}
        if not isinstance(build, dict):
            build = {}
        meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
        primary, full, partial = card_familiarity_positions(row)
        meta = {**meta, 'position': primary, 'fullPositions': full,
                'partialPositions': partial,
                'squadExtraPositions': selected,
                'squadExcludedPositions': squad_excluded_positions(row)}
        build['cardMeta'] = meta
        out.at[idx, 'Build'] = json.dumps(
            build, ensure_ascii=False, separators=(',', ':'))
    return add_squad_secondary_positions(out)


def add_squad_secondary_positions(df):
    """Derived, never persisted: Squad eligibility per card."""
    if df is None or df.empty:
        return df
    out = df.copy()
    out['Squad Secondary Positions'] = [
        ', '.join(squad_secondary_positions(row))
        for _, row in out.iterrows()
    ]
    return out


def sync_build_familiarity(df, idx, build=None, secondary=None,
                           primary=None, partial=None):
    """Keep column U and cardMeta.full/partial in sync for one row.

    ``secondary`` is an explicit Full-secondary edit (Add form); when it
    is omitted, a build/cardMeta fullPositions list is authoritative.
    Partial positions promoted to Full are removed from Partial.  A
    changed familiarity set invalidates cached altStar, which depends
    on selectable positions.
    """
    if df is None or idx not in df.index:
        return build
    if 'Secondary Positions' not in df.columns:
        df['Secondary Positions'] = ''
    if 'Build' not in df.columns:
        df['Build'] = ''
    primary = str(primary or _row_value(df.loc[idx], 'Position', '') or '').strip().upper()
    old_build = _parse_build_json(df.at[idx, 'Build']) \
        if '_parse_build_json' in globals() else {}
    if not isinstance(build, dict):
        build = old_build
    meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
    old_meta = old_build.get('cardMeta') if isinstance(old_build.get('cardMeta'), dict) else {}
    old_full = parse_position_list(old_meta.get('fullPositions'))
    old_partial = parse_position_list(old_meta.get('partialPositions'))
    if secondary is not None:
        full_secondary = [p for p in parse_position_list(secondary) if p != primary]
        full = ([primary] if primary else []) + full_secondary
    else:
        full = parse_position_list(meta.get('fullPositions'))
        if not full:
            full = parse_position_list(df.at[idx, 'Secondary Positions'])
            if primary and primary not in full:
                full = [primary, *full]
        elif primary and primary not in full:
            full = [primary, *full]
        full_secondary = [p for p in full if p != primary]
    if partial is None:
        partial = meta.get('partialPositions')
        if partial is None:
            partial = old_meta.get('partialPositions')
    partial_list = [p for p in parse_position_list(partial) if p not in full]
    meta = {**old_meta, **meta}
    if primary:
        meta['position'] = primary
    meta['fullPositions'] = full
    meta['partialPositions'] = partial_list
    # Preserve ticked Barcelona extras and per-card Squad exclusions
    # through Calculator/Add saves.  A fresh panel payload that omits
    # either field must not erase the user's stored choice; extras are
    # pruned when familiarity/exclusion changes make them invalid.
    _excluded = parse_position_list(
        meta.get('squadExcludedPositions')
        if meta.get('squadExcludedPositions') is not None
        else old_meta.get('squadExcludedPositions'))
    meta['squadExcludedPositions'] = _excluded
    _extra_candidates = []
    if str(_row_value(df.loc[idx], 'Club', '') or '').strip() == 'FC Barcelona':
        for _pos in [*partial_list, *ADJACENT_POSITIONS.get(primary, ())]:
            if (_pos != primary and _pos not in full
                    and _pos not in _excluded
                    and _pos not in _extra_candidates):
                _extra_candidates.append(_pos)
    _raw_extras = meta.get('squadExtraPositions')
    if _raw_extras is None:
        _raw_extras = old_meta.get('squadExtraPositions')
    meta['squadExtraPositions'] = [
        _pos for _pos in parse_position_list(_raw_extras)
        if _pos in _extra_candidates][:2]
    if old_full and (old_full != full or old_partial != partial_list):
        meta.pop('altStar', None)
    build['cardMeta'] = meta
    df.at[idx, 'Secondary Positions'] = ', '.join(full_secondary)
    return build



def _physique_number(value):
    try:
        if value is None or (isinstance(value, float) and value != value):
            return None
        text = re.sub(r'[^0-9.\-]', '', str(value).replace(',', '.'))
        return float(text) if text not in ('', '-', '.') else None
    except (TypeError, ValueError):
        return None


def parse_player_model_html(html):
    """Player Model parameters from a PESDB/eFHUB-shaped player page."""
    if not html:
        return {}
    text = re.sub(r'\s+', ' ', BeautifulSoup(html, 'html.parser').get_text(' ', strip=True))
    start = text.lower().find('physique parameters')
    if start < 0:
        start = text.lower().find('player model')
    segment = text[start:start + 700] if start >= 0 else text
    model = {}
    for field in PLAYER_MODEL_FIELDS:
        match = re.search(re.escape(field) + r'\s*,?\s*(\d{1,2})\b', segment, flags=re.IGNORECASE)
        if match:
            model[field] = int(match.group(1))
    return model


def compute_physique_metrics(height, player_model, final_jump):
    """Five derived physique metrics in cm; missing inputs stay None.

    Peak Jump Height deliberately uses the saved final Jumping stat
    (F Jump), not the card's base Jumping shown on PESDB.
    """
    h = _physique_number(height)
    model = player_model if isinstance(player_model, dict) else {}
    def param(name):
        return _physique_number(model.get(name))
    leg, arm = param('Leg Length'), param('Arm Length')
    shoulder = param('Shoulder Width')
    chest, thigh, waist = (param('Chest Measurement'), param('Thigh Size'),
                           param('Waist Size'))
    neck = param('Neck Length')
    jump = _physique_number(final_jump)
    out = {metric: None for metric in PHYSIQUE_METRICS}
    if h:
        if leg is not None:
            out['Leg Coverage'] = round(h * (0.944 + 0.003 * leg), 2)
            out['Leg-length Equivalent Height'] = round(h + leg - 7, 2)
        if arm is not None and shoulder is not None:
            out['Arm Coverage'] = round(
                h * (0.861 + 0.001 * shoulder + 0.005714 * arm), 2)
        if None not in (shoulder, chest, thigh, waist):
            out['Torso Collision Width'] = round(
                (0.26 + 0.032 * shoulder / 14) * 0.7 * h
                + (1 + 0.115 * (chest + thigh + waist) / 42) * 0.081 * h, 2)
        if jump is not None and neck is not None:
            out['Peak Jump Height'] = round(
                h + 28.02 + 0.6565 * jump + 0.264 * neck, 2)
    return out


@functools.lru_cache(maxsize=4096)
def _physique_metrics_cached(height_raw, jump_raw, build_raw):
    build = _parse_build_json_cached(build_raw)
    meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
    model = meta.get('playerModel') if isinstance(meta.get('playerModel'), dict) else {}
    final_jump = jump_raw
    if _physique_number(final_jump) is None:
        finals = build.get('finalStats') if isinstance(build.get('finalStats'), dict) else {}
        base = build.get('baseStats') if isinstance(build.get('baseStats'), dict) else {}
        final_jump = finals.get('Jump', base.get('Jump'))
    metrics = compute_physique_metrics(height_raw, model, final_jump)
    return tuple(metrics[metric] for metric in PHYSIQUE_METRICS)


def add_physique_metrics(df):
    """Derive physique metric columns from cached Player Model + F Jump."""
    if df is None or df.empty:
        return df
    out = df.copy()
    heights = out['Height'].tolist() if 'Height' in out.columns else [''] * len(out)
    jumps = out['F Jump'].tolist() if 'F Jump' in out.columns else [''] * len(out)
    builds = out['Build'].tolist() if 'Build' in out.columns else [''] * len(out)
    rows = [
        _physique_metrics_cached(str(height or ''), str(jump or ''),
                                 str(build or ''))
        if not isinstance(build, dict) else tuple(
            compute_physique_metrics(
                height,
                (build.get('cardMeta') or {}).get('playerModel')
                if isinstance(build.get('cardMeta'), dict) else {},
                jump if _physique_number(jump) is not None else
                ((build.get('finalStats') or {}).get('Jump')
                 if isinstance(build.get('finalStats'), dict) else None)
                or ((build.get('baseStats') or {}).get('Jump')
                    if isinstance(build.get('baseStats'), dict) else None),
            )[metric] for metric in PHYSIQUE_METRICS)
        for height, jump, build in zip(heights, jumps, builds)
    ]
    for idx, metric in enumerate(PHYSIQUE_METRICS):
        out[metric] = pd.to_numeric(
            pd.Series([row[idx] for row in rows], index=out.index),
            errors='coerce')
    return out

from ef_skills import (
    normalize_player_type,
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

        df = add_physique_metrics(df)
        df = add_squad_secondary_positions(df)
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
            'Leg Coverage', 'Arm Coverage', 'Peak Jump Height',
            'Torso Collision Width', 'Leg-length Equivalent Height',
            'Squad Secondary Positions',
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


_PEAK_BUILD_KEYS = (
    'peakKind', 'peakRating', 'peakAutoPrecise', 'peakPrecise',
    'peakStats90', 'peakStats80', 'peakOptimized',
    'tierRatings', 'tierPrecise', 'squadLinkBooster', 'squadLinkGrade',
)


def _parse_build_json(raw):
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(str(raw or ''))
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _enrich_build_peak(build, auto_payload, player_type='', rating=0):
    """Attach exact peak cache to a panel build before saving.

    peakRating/peakAutoPrecise are the Auto Max values at booster +3
    (normal POTW form booster, squad-link/Total Package booster;
    normal cards peak = rating).  peakPrecise/peakStats90/80 describe
    the build being saved with that booster raised to +3.
    """
    if not isinstance(build, dict):
        return build
    auto = auto_payload if isinstance(auto_payload, dict) else {}
    specials = auto.get('specials') or []
    is_tp = bool(auto.get('is_total_package')) or any(
        sp.get('type') == 'total' for sp in specials if isinstance(sp, dict))
    squad_sp = next((sp for sp in specials
                     if isinstance(sp, dict) and sp.get('squad_link')), None)
    is_squad = bool(auto.get('is_squad_link')) or is_tp
    ptype = normalize_player_type(player_type or '')
    if is_squad:
        kind = 'squad_link'
        peak_rating = auto.get('peak_rating')
        peak_auto_precise = auto.get('peak_precise')
        delta_stats = list(_CALC_ALL_STATS) if is_tp else list(
            (squad_sp or {}).get('stats') or [])
        delta_grade = 2
    elif ptype == 'POTW':
        kind = 'potw'
        peak_rating = auto.get('potw_peak_rating') or rating or None
        peak_auto_precise = auto.get('potw_peak_precise') or auto.get('precise')
        delta_stats = [st for sp in specials if isinstance(sp, dict)
                       for st in (sp.get('stats') or [])]
        delta_grade = 3
    else:
        kind = 'normal'
        peak_rating = rating or auto.get('rating')
        peak_auto_precise = auto.get('precise')
        delta_stats = []
        delta_grade = 0
    if peak_rating:
        build['peakKind'] = kind
        build['peakRating'] = int(peak_rating)
        if peak_auto_precise:
            build['peakAutoPrecise'] = round(float(peak_auto_precise), 4)
        if kind == 'squad_link':
            build['peakOptimized'] = True
            if auto.get('tier_ratings'):
                build['tierRatings'] = [int(x) for x in auto['tier_ratings']]
            if auto.get('tier_precise'):
                build['tierPrecise'] = [round(float(x), 4)
                                         for x in auto['tier_precise']]
            if squad_sp:
                build['squadLinkBooster'] = squad_sp.get('name', '')
                build['squadLinkGrade'] = 1
        precise = build.get('precise')
        finals = build.get('finalStats')
        pos = str(build.get('position') or auto.get('position') or '').upper()
        if isinstance(precise, (int, float)) and pos in _CALC_POS_INDEX:
            pi = _CALC_POS_INDEX[pos]
            delta = delta_grade * sum(
                _CALC_STAT_COEF[st][pi] for st in delta_stats
                if st in _CALC_STAT_COEF) / 1000
            if (kind == 'potw' and build.get('buildMode') == 'maxovr'
                    and auto.get('potw_peak_precise')):
                build['peakPrecise'] = round(float(auto['potw_peak_precise']), 4)
                if auto.get('potw_peak_stats90') is not None:
                    build['peakStats90'] = int(auto['potw_peak_stats90'])
                    build['peakStats80'] = int(auto['potw_peak_stats80'])
                    finals = None
            else:
                build['peakPrecise'] = round(float(precise) + delta, 4)
            if isinstance(finals, dict) and all(
                    st in finals for st in _CALC_ALL_STATS):
                peak_finals = [
                    min(120, int(finals[st]) + delta_grade * delta_stats.count(st))
                    for st in _CALC_ALL_STATS]
                build['peakStats90'] = sum(v >= 90 for v in peak_finals)
                build['peakStats80'] = sum(v >= 80 for v in peak_finals)
    return build


def _write_build_fields(df, idx, build):
    # A fresh panel build must not erase the exact peak cache: merge
    # peak fields from the row's previous Build when the new payload
    # does not carry them (Calculator Save Build path).
    if isinstance(build, dict) and 'Build' in df.columns:
        old_build = _parse_build_json(df.at[idx, 'Build'])
        for key in _PEAK_BUILD_KEYS:
            if key not in build and key in old_build:
                build[key] = old_build[key]
        old_meta = old_build.get('cardMeta') if isinstance(old_build.get('cardMeta'), dict) else {}
        sync_build_familiarity(df, idx, build)
        if isinstance(old_meta.get('playerModel'), dict) and old_meta['playerModel']:
            new_meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
            if not isinstance(new_meta.get('playerModel'), dict) or not new_meta['playerModel']:
                build['cardMeta'] = {**new_meta, 'playerModel': old_meta['playerModel']}
    for col, val in _build_sheet_fields(build).items():
        if col not in df.columns:
            df[col] = ''
        df.at[idx, col] = val
    # Squad-link tier columns follow the exact peak cache.
    if isinstance(build, dict) and build.get('peakKind') == 'squad_link':
        tiers = build.get('tierRatings') or []
        if len(tiers) == 3:
            for col, val in zip(
                    ('Booster Rating 1-7', 'Booster Rating 8-10',
                     'Booster Rating 11-23'), tiers):
                if col not in df.columns:
                    df[col] = 0
                df.at[idx, col] = int(val)
        if 'Booster Type' in df.columns and str(
                df.at[idx, 'Booster Type'] or 'None') == 'None':
            is_tp = (build.get('specialBooster') == 'Total Package'
                     or build.get('specialBooster2') == 'Total Package')
            df.at[idx, 'Booster Type'] = 'League' if is_tp else 'National'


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
        old_meta = build.get('cardMeta') if isinstance(build.get('cardMeta'), dict) else {}
        merged_meta = dict(card_meta)
        if (isinstance(old_meta.get('playerModel'), dict) and old_meta['playerModel']
                and not merged_meta.get('playerModel')):
            merged_meta['playerModel'] = old_meta['playerModel']
        for _squad_key in ('squadExtraPositions', 'squadExcludedPositions'):
            if merged_meta.get(_squad_key) is None and old_meta.get(_squad_key) is not None:
                merged_meta[_squad_key] = old_meta[_squad_key]
        build['cardMeta'] = merged_meta
    sync_build_familiarity(new_df, idx, build)
    new_df.at[idx, 'Build'] = json.dumps(build, ensure_ascii=False, separators=(',', ':'))
    return new_df, str(new_df.at[idx, 'Player'])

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


@functools.lru_cache(maxsize=4096)
def _is_total_package_cached(raw):
    build = _parse_build_json_cached(raw)
    if build:
        return (build.get('specialBooster') == 'Total Package'
                or build.get('specialBooster2') == 'Total Package')
    return bool(re.search(
        r'"specialBooster2?"\s*:\s*"Total Package"', raw))


def _is_total_package(row) -> bool:
    """Total Package (Squad Link) card? Identified from saved Build JSON.
    User rule 2026-12-20: build/final stats count booster grade +1 only,
    but KEEP/SELL comparison rating keeps the +3 peak (e.g. Murilo 100
    normally, 103 in a Brazilian-league squad = Brazil nation top)."""
    raw = row.get('Build', '')
    if isinstance(raw, dict):
        return (raw.get('specialBooster') == 'Total Package'
                or raw.get('specialBooster2') == 'Total Package')
    return _is_total_package_cached(str(raw or ''))


def _exact_peak_rating(row):
    """Exact Auto Max peak rating (+3) cached in Build JSON, or None.

    Single source of truth for peak everywhere (verdict duplicate
    gate, Player List effective ratings, Squad builder): written by
    the 2026-12-31 whole-collection recalculation and by
    _enrich_build_peak on every Add/Upgrade save.
    """
    build = _build_json_readonly(row.get('Build', ''))
    try:
        val = int(float(build.get('peakRating') or 0))
    except (TypeError, ValueError):
        val = 0
    return val if val > 0 else None


def _is_peak_booster_card(row) -> bool:
    """Squad-Link card compared at peak tier in EVERY Top-23 pool:
    Total Package (league) and POTD International Cup National cards
    (same-nationality count), any card type. Build/stats stay at
    grade +1; ranking uses the exact +3 peak rating."""
    if _is_total_package(row):
        return True
    if _normalize_booster_type(row.get('Booster Type', 'None')) == 'National':
        return True
    build = _build_json_readonly(row.get('Build', ''))
    return (build.get('peakKind') == 'squad_link'
            or bool(build.get('squadLinkBooster')))


def _peak_booster_rating(row):
    exact = _exact_peak_rating(row)
    if exact:
        return exact
    try:
        val = int(float(row.get('Booster Rating 11-23', 0) or 0))
    except (TypeError, ValueError):
        val = 0
    return val if val > 0 else int(row.get('Rating', 0) or 0)


@functools.lru_cache(maxsize=4096)
def _booster_depth_type_cached(booster_type_raw, build_raw):
    if _is_total_package_cached(build_raw):
        return 'League'
    booster_type = _normalize_booster_type(booster_type_raw)
    if booster_type != 'None':
        return booster_type
    build = _parse_build_json_cached(build_raw)
    if build.get('peakKind') == 'squad_link' or build.get('squadLinkBooster'):
        return 'National'
    return 'None'


def _booster_depth_type(row):
    """Which selected-23 count activates this card's squad booster.

    Total Package is same-league even when an older row left Booster
    Type blank; other squad-link cards without an explicit type are
    same-nationality.  Normal POTW form boosters deliberately return
    None here: Squad Builder keeps their stored base rating and does
    not pretend the form peak is guaranteed.
    """
    raw = row.get('Build', '')
    if isinstance(raw, dict):
        if _is_total_package(row):
            return 'League'
        booster_type = _normalize_booster_type(row.get('Booster Type', 'None'))
        if booster_type != 'None':
            return booster_type
        return 'National' if _is_peak_booster_card(row) else 'None'
    return _booster_depth_type_cached(
        str(row.get('Booster Type', 'None') or 'None'), str(raw or ''))


@functools.lru_cache(maxsize=8192)
def _booster_tier_rating_cached(build_raw, depth, tier1, tier2, tier3, rating):
    if _is_total_package_cached(build_raw):
        tier_index = 0 if depth <= 13 else 1 if depth <= 19 else 2
    else:
        tier_index = 0 if depth <= 7 else 1 if depth <= 10 else 2
    build = _parse_build_json_cached(build_raw)
    tiers = build.get('tierRatings') or []
    if len(tiers) == 3:
        try:
            val = int(float(tiers[tier_index] or 0))
        except (TypeError, ValueError):
            val = 0
        if val > 0:
            return val
    try:
        val = int(float((tier1, tier2, tier3)[tier_index] or 0))
    except (TypeError, ValueError):
        val = 0
    if val > 0:
        return val
    try:
        return int(float(rating or 0))
    except (TypeError, ValueError):
        return 0


def _booster_tier_rating(row, depth):
    """Booster rating at an actual selected-23 depth.

    The three stored tier ratings are grade +1/+2/+3.  POTD and other
    same-nationality squad-link cards reach those grades at depths
    1-7 / 8-10 / 11+; Total Package same-league cards reach them at
    1-13 / 14-19 / 20-23.  Depth 0 is the hypothetical rating if the
    card were selected alone, hence the first tier.
    """
    try:
        depth = int(depth or 0)
    except (TypeError, ValueError):
        depth = 0
    raw = row.get('Build', '')
    if isinstance(raw, dict):
        tier_index = (
            (0 if depth <= 13 else 1 if depth <= 19 else 2)
            if _is_total_package(row)
            else (0 if depth <= 7 else 1 if depth <= 10 else 2))
        tiers = raw.get('tierRatings') or []
        if len(tiers) == 3:
            try:
                val = int(float(tiers[tier_index] or 0))
            except (TypeError, ValueError):
                val = 0
            if val > 0:
                return val
        tier = ('1-7', '8-10', '11-23')[tier_index]
        try:
            val = int(float(row.get(f'Booster Rating {tier}', 0) or 0))
        except (TypeError, ValueError):
            val = 0
        if val > 0:
            return val
        try:
            return int(float(row.get('Rating', 0) or 0))
        except (TypeError, ValueError):
            return 0
    return _booster_tier_rating_cached(
        str(raw or ''), depth,
        str(row.get('Booster Rating 1-7', 0) or 0),
        str(row.get('Booster Rating 8-10', 0) or 0),
        str(row.get('Booster Rating 11-23', 0) or 0),
        str(row.get('Rating', 0) or 0))


def _actual_booster_rating(row, nation_depth, club_depth, league_depth):
    """Exact Squad Builder rating for a card at the given 23 depths.

    Depth dictionaries are plain counts by Nation, Club and League.
    Squad-link cards use the tier their actual count reaches, never
    the unconditional +3 peak.  Cards without a depth booster (incl.
    normal POTW form cards) keep their stored Rating.
    """
    booster_type = _booster_depth_type(row)
    if booster_type == 'None':
        try:
            return int(float(row.get('Rating', 0) or 0))
        except (TypeError, ValueError):
            return 0
    if booster_type == 'National':
        depth = (nation_depth or {}).get(
            str(row.get('Nation', '') or '').strip(), 0)
    elif booster_type == 'Club':
        depth = (club_depth or {}).get(
            str(row.get('Club', '') or '').strip(), 0)
    else:  # League, including Total Package
        depth = (league_depth or {}).get(
            str(row.get('League', '') or '').strip(), 0)
    return _booster_tier_rating(row, depth)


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
        return _booster_tier_rating(row, int(nation_depth.get(row['Nation'], 0)))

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
        return _booster_tier_rating(row, depth)

    df['Effective_Club_Rating'] = df.apply(
        lambda r: _boosted(r, int(club_depth.get((r['Club'], r['Nation']), 0)), 'Club'), axis=1
    )
    df['Effective_League_Rating'] = df.apply(
        lambda r: _boosted(r, int(league_depth.get((r['League'], r['Nation']), 0)), 'League'), axis=1
    )
    return df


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


def _extract_other_version_ids(html: str, own_player_id: str = ''):
    """Player IDs in PESDB's 'Other versions of …' section.

    These IDs are the reliable same-person key for duplicate verdicts:
    the owned Epic Barcelona Messi and a Miami POTW Messi have different
    club/league, but the candidate page lists the owned card ID here.
    Parse rendered links/card images after the heading first, then the
    embedded JSON forms PESDB may use before hydration.  Similar-player
    links before the heading are deliberately ignored.
    """
    if not html:
        return []
    own = str(own_player_id or '').strip()
    found = []

    def _add(value):
        pid = extract_pesdb_player_id(str(value or '')) or str(value or '').strip()
        if pid.isdigit() and pid != own and pid not in found:
            found.append(pid)

    soup = BeautifulSoup(html, 'html.parser')
    heading = None
    for tag in soup.find_all(['h1', 'h2', 'h3', 'h4']):
        text = re.sub(r'\s+', ' ', tag.get_text(' ', strip=True)).strip()
        if text.lower().startswith('other versions of '):
            heading = tag
            break
    if heading is not None:
        for el in heading.next_elements:
            if el is not heading and getattr(el, 'name', None) == 'h2':
                break
            if getattr(el, 'name', None) in {'a', 'img'}:
                for attr in ('href', 'src', 'data-src', 'data-player-id', 'data-id'):
                    if el.get(attr):
                        _add(el.get(attr))
            elif getattr(el, 'name', None):
                for attr in ('data-player-id', 'data-id'):
                    if el.get(attr):
                        _add(el.get(attr))

    if not found:
        # Raw segment after the heading (covers markup BeautifulSoup may
        # nest differently), stopping at the next h2.
        m = re.search(r'Other versions of\b', html, flags=re.IGNORECASE)
        if m:
            segment = html[m.end():]
            nxt = re.search(r'<h2\b', segment, flags=re.IGNORECASE)
            if nxt:
                segment = segment[:nxt.start()]
            for value in re.findall(
                    r'(?:/efootball/players/[^"\'<>\s]*?-(\d+)|/card/f(\d+)\.png|data-player-id=["\'](\d+))',
                    segment):
                _add(next((v for v in value if v), ''))

    if not found:
        # Embedded JSON variants, e.g. "otherVersions":[{...}, ...].
        for m in re.finditer(
                r'["\'](?:otherVersions|other_versions|otherVersionIds|versions)["\']\s*:\s*\[',
                html):
            segment = html[m.end():m.end() + 300000]
            # IDs appear as player links, card images, or explicit id fields.
            for value in re.findall(
                    r'(?:/efootball/players/[^"\'<>\s]*?-(\d+)|/card/f(\d+)\.png|'
                    r'["\'](?:playerId|player_id|id)["\']\s*:\s*["\']?(\d{8,})["\']?)',
                    segment):
                _add(next((v for v in value if v), ''))
            if found:
                break
    return found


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


def extract_familiarity_positions(soup, main_position=''):
    """(full, partial, found) from PESDB pitch familiarity only.

    The literal "Secondary Positions" text field is not a familiarity
    tier: for a card whose only Full position is its primary (e.g.
    Tagliafico LB Full, CB/LMF Partial) that text lists the Partial
    positions, so using it as a fallback promotes Partial to Full.
    ``found`` distinguishes "pitch present, no Full secondary" from
    "no familiarity data on the page".
    """
    def zones(cls):
        out = []
        for zone in soup.select(f'.position-pitch-zone.{cls}'):
            position_class = next(
                (class_name for class_name in zone.get('class', [])
                 if class_name.startswith('position-pitch-')
                 and class_name != 'position-pitch-zone'),
                '')
            if position_class:
                pos = position_class.removeprefix('position-pitch-').upper()
                if pos in EFConstants.POSITIONS and pos not in out:
                    out.append(pos)
        return out

    full, partial = zones('is-full'), zones('is-partial')
    if full or partial:
        return full, partial, True
    pitch = soup.select_one('.position-pitch[aria-label]')
    if pitch:
        aria_label = pitch.get('aria-label', '')
        def grab(label):
            match = re.search(
                label + r' Familiarity:\s*(.*?)(?:\.\s*(?:Full|Partial) Familiarity:|$)',
                aria_label, flags=re.IGNORECASE)
            return parse_position_list(match.group(1)) if match else []
        full, partial = grab('Full'), grab('Partial')
        if full or partial:
            return full, partial, True
    return [], [], False


def extract_secondary_positions(soup, main_position):
    """Full Familiarity secondary positions only (column U).

    Returns '' when the pitch shows no Full secondary; never falls
    back to the literal Secondary Positions text, which may list
    Partial positions.
    """
    main_upper = str(main_position or '').strip().upper()
    if main_upper == 'GK':
        return ''
    full, _partial, _found = extract_familiarity_positions(soup, main_upper)
    return ', '.join(pos for pos in full if pos != main_upper)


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
    # eFHUB does not expose Full/Partial tiers on the public page.
    # Positions found beside the style are therefore Partial/unknown,
    # never promoted to Full secondary for Squad eligibility.
    partial_positions = []
    if style:
        for _m in re.finditer(re.escape(style), text, flags=re.IGNORECASE):
            tail = text[_m.end():_m.end() + 40]
            found = re.findall(r'\b(GK|CB|LB|RB|DMF|CMF|LMF|RMF|AMF|LWF|RWF|SS|CF)\b', tail)
            cand = [p for p in dict.fromkeys(found) if p != position]
            if cand:
                partial_positions = cand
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
        'secondary': '',
        'full_positions': [position] if position else [],
        'partial_positions': partial_positions, 'style': style, 'club': club, 'league': league,
        'nation': nation, 'height': _field('Height'), 'weight': _field('Weight'),
        'age': _field('Age'), 'foot': _field('Foot', r'(Right|Left)'),
        'weak_usage': _field('Weak Foot Usage', r'(Almost Never|Rarely|Occasionally|Regularly)'),
        'weak_accuracy': _field('Weak Foot Accuracy', r'(Very High|High|Medium|Low)'),
        'form': _field('Form', r'(Unwavering|Standard|Inconsistent)'),
        'injury': _field('Injury Resistance', r'(High|Medium|Low)'),
        'stats': stats, 'skills': skills, 'boosters': boosters[:2],
        'max_level': max_level, 'card_type': card_type,
        'player_model': parse_player_model_html(html),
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
    model_rows = ''.join(
        f'<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>'
        for k, v in (p.get('player_model') or {}).items())
    _full = p.get('full_positions') or ([p['position']] if p.get('position') else [])
    _partial = p.get('partial_positions') or []
    _zones = ''.join(
        f'<div class="position-pitch-zone position-pitch-{pos.lower()} is-full"></div>'
        for pos in _full) + ''.join(
        f'<div class="position-pitch-zone position-pitch-{pos.lower()} is-partial"></div>'
        for pos in _partial)
    _pitch = (f'<div class="position-pitch" aria-label="Full Familiarity: '
              f'{esc(", ".join(_full))}. Partial Familiarity: '
              f'{esc(", ".join(_partial))}.">{_zones}</div>')
    rows = ''.join(f'<tr><th>{k}</th><td>{esc(v)}</td></tr>' for k, v in [
        ('Player Name', p['name']), ('Team Name', p['club']), ('League', p['league']),
        ('Nationality', p['nation']), ('Height', p['height']), ('Weight', p['weight']),
        ('Age', p['age']), ('Stronger Foot', p['foot']),
        ('Weak Foot Usage', p['weak_usage']), ('Weak Foot Accuracy', p['weak_accuracy']),
        ('Form', p['form']), ('Injury Resistance', p['injury']),
        ('Position', p['position']), ('Secondary Positions', ''),
        ('Card Type', p['card_type']), ('Max Overall', p['base_ovr']),
    ] if v)
    return (f'<html><head><title>{esc(p["name"])} - eFootball Player | pesdb.net</title>'
            f'<link rel="canonical" href="https://pesdb.net/efootball/players/x-{p["id"]}"></head><body>'
            f'<h1>{esc(p["name"])}</h1><section><h2>Player Details</h2><table>{rows}</table></section>'
            f'{_pitch}{stat_spans}<input data-max-level value="{p["max_level"]}">'
            f'{booster_html}{craft_html}'
            f'<section><h2>Physique Parameters</h2><table>{model_rows}</table></section>'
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

            _full_pos, _partial_pos, _fam_found = extract_familiarity_positions(
                soup, info.get('Position', ''))
            info['Full Positions'] = _full_pos
            info['Partial Positions'] = _partial_pos
            info['Secondary Positions'] = extract_secondary_positions(soup, info.get('Position', ''))
            if _efhub_source:
                _chips = [c.get_text(' ', strip=True) for c in soup.select('.skill-chips span')]
                info['Skills'] = ', '.join(dict.fromkeys(c for c in _chips if c))
                info['Source'] = 'eFHUB'
            else:
                info['Skills'] = extract_player_skills(pesdb_url)
            info['Player_ID'] = _player_id
            info['Player Model'] = parse_player_model_html(html)
            info['Other Version IDs'] = (
                [] if _efhub_source else _extract_other_version_ids(html, _player_id))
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
                _group_order = (['Aerial Strength', 'GK 1', 'GK 2', 'GK 3']
                                if info.get('Position') == 'GK' else
                                ['Shooting', 'Passing', 'Dribbling', 'Dexterity',
                                 'Lower Body Strength', 'Aerial Strength', 'Defending'])
                info['Auto Max Build'] = ' · '.join(
                    f"{_g} {_auto_max['build'].get(_g, 0)}" for _g in _group_order)
                info['Diamond Build Code'] = '-'.join(
                    str(_auto_max['build'].get(_g, 0)) for _g in _group_order)
                _booster_parts = []
                for _sp in (_auto_max.get('specials') or []):
                    _grade = int(_sp.get('grade') or 0)
                    _label = f"{_sp.get('name')} +{_grade}"
                    if _sp.get('squad_link') or _sp.get('type') == 'total':
                        _label += '→+3'
                    elif _is_potw:
                        _label += ' (peak +3)'
                    _booster_parts.append(_label)
                if _auto_max.get('normal_booster'):
                    _booster_parts.append(f"{_auto_max['normal_booster']} +1 (craft)")
                info['Diamond Boosters'] = ' · '.join(_booster_parts)
                info['Diamond Stats90'] = _auto_max.get('stats90')
                info['Diamond Stats80'] = _auto_max.get('stats80')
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
                    _tiers = _auto_max.get('tier_ratings') or []
                    info['Booster Type'] = (
                        'League' if _auto_max.get('is_total_package')
                        else 'National')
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



