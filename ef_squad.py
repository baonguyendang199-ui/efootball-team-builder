# -*- coding: utf-8 -*-
"""ef_squad — split verbatim from app.py (2026-12-26 refactor).
Code moved without behavior/UI/rules changes; see app.py for entry point.
"""
import math
import random
import re

import numpy as np
import pandas as pd
import streamlit as st
from scipy.optimize import linear_sum_assignment

from ef_data import (
    PHYSIQUE_METRICS,
    squad_excluded_positions,
    squad_secondary_positions,
    _actual_booster_rating,
    _booster_depth_type,
    _booster_tier_rating,
    _is_peak_booster_card,
    _peak_booster_rating,
    add_physique_metrics,
)


# Marker for Streamlit stale-module guard in app.py.
ACTUAL_SQUAD_DEPTH_LOGIC = True
BALANCED_SQUAD_LOGIC = True
PHYSIQUE_SQUAD_LOGIC = True
SECONDARY_FAMILIARITY_LOGIC = True
SQUAD_PERFORMANCE_LOGIC = True
BARCA_EXTRA_POSITIONS_LOGIC = True
SQUAD_EXCLUDED_POSITIONS_LOGIC = True
SQUAD_HIERARCHY_LOGIC = True

PHYSIQUE_SORT_MODES = {
    'leg_coverage': 'Leg Coverage',
    'arm_coverage': 'Arm Coverage',
    'peak_jump_height': 'Peak Jump Height',
    'torso_collision_width': 'Torso Collision Width',
    'leg_length_equivalent_height': 'Leg-length Equivalent Height',
}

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


def _squad_excluded_positions(data):
    if data is None:
        data = {}
    try:
        return set(squad_excluded_positions(data))
    except AttributeError:
        return set()


def _squad_secondary_positions(data):
    """Squad eligibility: Full + ticked Barcelona extras only.

    Prefer the derived column when present (including empty);
    otherwise derive from Club + column U + Build cardMeta so
    mock/legacy rows follow the same rule.  Stored Secondary
    Positions itself stays Full-only.  Per-card excluded positions
    are subtracted even from a stale derived column.
    """
    if data is None:
        data = {}
    try:
        derived = data.get('Squad Secondary Positions', None)
    except AttributeError:
        derived = None
    if derived is not None:
        return (_parse_secondary_positions(derived)
                - _squad_excluded_positions(data))
    return set(squad_secondary_positions(data))


def _squad_eligible_positions(data, primary=None):
    """Primary + Squad secondary, minus per-card exclusions."""
    if data is None:
        data = {}
    if primary is None:
        try:
            primary = str(data.get('Position', '') or '').strip().upper()
        except AttributeError:
            primary = ''
    else:
        primary = str(primary or '').strip().upper()
    excluded = _squad_excluded_positions(data)
    eligible = {primary, *_squad_secondary_positions(data)} - {''}
    return eligible - excluded


def squad_card_key(row):
    """Stable identity for one card (Player ID first, never name alone)."""
    def value(key):
        try:
            raw = row.get(key, '')
        except AttributeError:
            raw = ''
        if raw is None or (isinstance(raw, float) and raw != raw):
            return ''
        return str(raw).strip()

    player_id = value('Player ID')
    if not player_id:
        match = re.search(r'(\d{14,})', value('Player URL'))
        player_id = match.group(1) if match else ''
    if player_id:
        return f'id:{player_id}'
    return 'card:' + '|'.join(
        value(key).lower()
        for key in ('Player', 'Club', 'Nation', 'League', 'Position', 'Rating')
    )


def _normalize_designations(designations):
    """Standardise UI/test designation dicts; invalid entries are kept
    only when they identify a card so validation can explain them."""
    normalized = []
    for item in designations or []:
        if not isinstance(item, dict):
            continue
        role = str(item.get('role', '')).strip().lower()
        if role in ('bench', 'substitute', 'reserve', 'dự bị'):
            role = 'bench'
            position = ''
        else:
            role = 'starter'
            position = str(item.get('position', '')).strip().upper()
        card_key = str(item.get('card_key', '') or '').strip()
        player_id = str(item.get('player_id', '') or '').strip()
        if player_id and not card_key:
            card_key = f'id:{player_id}'
        normalized.append({
            'card_key': card_key,
            'player_id': player_id,
            'player': str(item.get('player', '') or '').strip(),
            'club': str(item.get('club', '') or '').strip(),
            'nation': str(item.get('nation', '') or '').strip(),
            'rating': item.get('rating', ''),
            'primary_position': str(
                item.get('primary_position', '') or '').strip().upper(),
            'role': role,
            'position': position,
        })
    return normalized


def _designation_matches_row(designation, row):
    if designation.get('card_key'):
        return designation['card_key'] == squad_card_key(row)
    if designation.get('player'):
        if str(row.get('Player', '') or '').strip() != designation['player']:
            return False
        for field, key in (('club', 'Club'), ('nation', 'Nation')):
            if designation.get(field) and str(row.get(key, '') or '').strip() != designation[field]:
                return False
        return True
    return False


def _matched_designations(pool_df, designations):
    """Return (matches, errors); matches are (designation, row_pos, row)."""
    matches = []
    errors = []
    for designation in _normalize_designations(designations):
        label = designation.get('player') or 'Cầu thủ đã chỉ định'
        if designation['role'] == 'starter' and designation['position'] not in POSITION_LIMITS:
            errors.append(f"{label}: vị trí chỉ định không hợp lệ.")
            continue
        found = [
            row_pos for row_pos in range(len(pool_df))
            if _designation_matches_row(designation, pool_df.iloc[row_pos])
        ]
        if not found:
            errors.append(
                f"{label} không có trong pool hiện tại; hãy xóa chỉ định "
                "hoặc đổi bộ lọc/mode.")
        elif len(found) > 1:
            errors.append(
                f"{label}: chỉ định khớp nhiều thẻ, không xác định được thẻ cụ thể.")
        else:
            matches.append((designation, found[0], pool_df.iloc[found[0]]))
    return matches, errors


def validate_squad_designations(df, designations, sort_mode='rating_desc',
                                filter_col=None, filter_val=None,
                                required_positions=None):
    """Human-readable conflicts/infeasibility for Squad designations.

    A designation is a hard constraint: starter at the exact position
    (even outside the card's familiar positions, because the user asked
    for that slot explicitly) or bench. The one exception is a
    per-card Squad-excluded position: that explicit user ban wins over
    a starter pin and is reported as a conflict. Formation
    choice/objective are then optimised subject to every designation.
    """
    designations = _normalize_designations(designations)
    if not designations:
        return []
    pool_df = df.copy()
    if filter_col and filter_val and filter_val != '(All)':
        if filter_col not in pool_df.columns:
            return [f"Bộ lọc {filter_col} không tồn tại trong dữ liệu."]
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    pool_df = pool_df.reset_index(drop=True)
    matches, errors = _matched_designations(pool_df, designations)

    seen_players = {}
    for designation, _row_pos, row in matches:
        player = str(row.get('Player', '') or '').strip()
        if (designation['role'] == 'starter'
                and designation['position'] in _squad_excluded_positions(row)):
            errors.append(
                f"{player} đã bị loại khỏi vị trí "
                f"{designation['position']} trong Build Squad; hãy xóa "
                "chỉ định này hoặc chọn vị trí khác.")
        if player in seen_players:
            errors.append(
                f"{player} đang có nhiều chỉ định cùng lúc; mỗi cầu thủ chỉ "
                "được chỉ định một vai trò.")
        seen_players[player] = designation

    starters = [item for item in matches if item[0]['role'] == 'starter']
    bench = [item for item in matches if item[0]['role'] == 'bench']
    if len(starters) > 11:
        errors.append("Không thể chỉ định quá 11 cầu thủ đá chính.")
    if len(bench) > 12:
        errors.append("Không thể chỉ định quá 12 cầu thủ dự bị.")

    starter_counts = _formation_counts(
        [designation['position'] for designation, _pos, _row in starters])
    for position, count in starter_counts.items():
        maximum = (
            list(required_positions).count(position)
            if required_positions is not None
            else POSITION_LIMITS[position][1]
        )
        if count > maximum:
            if required_positions is not None:
                errors.append(
                    f"Formation đang lock chỉ có {maximum} slot {position}, "
                    f"nhưng bạn chỉ định {count} người đá {position}.")
            else:
                errors.append(
                    f"Không formation Edit Position nào có {count} slot "
                    f"{position} (tối đa {maximum}).")

    bench_gk = [
        str(row.get('Player', '') or '')
        for _designation, _pos, row in bench
        if str(row.get('Position', '') or '').strip().upper() == 'GK'
    ]
    if len(bench_gk) > 1:
        errors.append(
            "Chỉ được chỉ định tối đa 1 GK dự bị: " + ", ".join(bench_gk) + ".")

    if any(key in str(sort_mode) for key in ('height', 'weight')):
        bench_cb = [
            str(row.get('Player', '') or '')
            for _designation, _pos, row in bench
            if str(row.get('Position', '') or '').strip().upper() == 'CB'
        ]
        cb_cap = (
            3 if required_positions is not None
            and list(required_positions).count('CB') >= 3 else 2
            if required_positions is not None else 3
        )
        if len(bench_cb) > cb_cap:
            errors.append(
                f"Mode Height/Weight chỉ cho tối đa {cb_cap} CB dự bị trong "
                "formation này; đang chỉ định " + ", ".join(bench_cb) + ".")

    if sort_mode == 'united_nations':
        nations = {}
        for designation, _pos, row in matches:
            nation = str(row.get('Nation', '') or '').strip()
            if nation in nations:
                errors.append(
                    f"United Nations chỉ có 1 người mỗi quốc gia; "
                    f"{nations[nation]} và {row.get('Player', '')} cùng "
                    f"{nation} nên không thể cùng được chỉ định.")
            nations[nation] = str(row.get('Player', '') or '')
    return errors


def _designation_map_for_candidates(candidates, designations):
    """candidate index -> designation, or None if a designation is absent."""
    designations = _normalize_designations(designations)
    if not designations:
        return {}
    result = {}
    for designation in designations:
        found = []
        for cand_idx, cand in enumerate(candidates):
            row_like = {
                'Player': cand.get('player', ''),
                'Club': cand.get('club', ''),
                'Nation': cand.get('nation', ''),
                'Player ID': cand.get('player_id', ''),
            }
            if designation.get('card_key'):
                matched = designation['card_key'] == cand.get('card_key')
            else:
                matched = _designation_matches_row(designation, row_like)
            if matched:
                found.append(cand_idx)
        if len(found) != 1 or found[0] in result:
            return None
        if (designation['role'] == 'starter'
                and designation['position']
                in candidates[found[0]].get('excluded', set())):
            return None
        result[found[0]] = designation
    # One card per player is a solver constraint; two designated cards of
    # the same player can therefore never both be honoured.
    players = [candidates[idx].get('player', '') for idx in result]
    if len(set(players)) != len(players):
        return None
    return result


def _weak_foot_value(text):
    """Weak-foot label -> 1..4 (single parser for every squad mode)."""
    value = str(text or '').strip().lower()
    if any(key in value for key in ('regularly', 'very high', '4')):
        return 4
    if any(key in value for key in ('occasionally', 'high', '3')):
        return 3
    if any(key in value for key in ('medium', 'rarely', '2')):
        return 2
    return 1


def _squad_numeric(row, *keys):
    for key in keys:
        raw = row.get(key) if hasattr(row, 'get') else None
        if raw is None or (isinstance(raw, float) and raw != raw):
            continue
        try:
            return float(re.sub(r'[^\d.-]', '', str(raw).replace(',', '.')) or 0)
        except (TypeError, ValueError):
            continue
    return 0.0


def _squad_objective_score(row, sort_mode, effective_rating=None):
    """Primary objective of a squad mode for one card (higher is better).

    This is the single objective definition shared by preselection, XI +
    bench selection, strongest-XI reassignment and formation comparison.
    Rating is only a sub-point tie-break outside rating modes, so it is
    deliberately not folded in here: formation preference must be compared
    after the primary objective and before rating tie-breaks.
    """
    if effective_rating is None:
        effective_rating = _squad_numeric(row, '_build_rating', 'Rating')
    rating = float(effective_rating or 0)
    if sort_mode in ('rating_desc', 'united_nations'):
        return rating
    if sort_mode == 'rating_asc':
        return -rating
    if sort_mode in ('height_desc', 'height_asc'):
        value = _squad_numeric(row, 'Height_num', 'Height')
        return value if sort_mode.endswith('desc') else -value
    if sort_mode in ('weight_desc', 'weight_asc'):
        value = _squad_numeric(row, 'Weight_num', 'Weight')
        return value if sort_mode.endswith('desc') else -value
    if sort_mode in ('age_desc', 'age_asc'):
        value = _squad_numeric(row, 'Age_num', 'Age')
        return value if sort_mode.endswith('desc') else -value
    physique_key = sort_mode.rsplit('_', 1)[0] if sort_mode.endswith(('_desc', '_asc')) else ''
    if physique_key in PHYSIQUE_SORT_MODES:
        raw = row.get(PHYSIQUE_SORT_MODES[physique_key]) if hasattr(row, 'get') else None
        try:
            value = float(raw)
            if value != value:
                raise ValueError
        except (TypeError, ValueError):
            return -1e6  # missing physique data is worst in both directions
        return value if sort_mode.endswith('desc') else -value
    if sort_mode == 'ambidextrous':
        accuracy = _weak_foot_value(row.get('Weak Foot Accuracy', ''))
        usage = _weak_foot_value(row.get('Weak Foot Usage', ''))
        tier = {4: 4 if usage == 4 else 3, 3: 2, 2: 1}.get(accuracy, 0)
        return tier * 10000 + usage * 1000 + rating
    if sort_mode == 'potw_only':
        player_type = str(row.get('Player Type', '') or '').upper()
        return (10000 if ('POTW' in player_type or 'TRENDING' in player_type) else 0) + rating
    if sort_mode == 'random':
        return float(row.get('_random_score', 0) or 0)
    return rating


def _max_possible_booster_rating(row):
    """Highest rating a card can reach in any squad (preselection bound)."""
    if _is_peak_booster_card(row):
        return _peak_booster_rating(row)
    values = [_squad_numeric(row, 'Rating')]
    if _booster_depth_type(row) != 'None':
        values.extend(
            _squad_numeric(row, f'Booster Rating {tier}')
            for tier in ('1-7', '8-10', '11-23')
        )
    return max(values)


def _min_possible_booster_rating(row):
    """Lowest rating a card can have in any squad (rating_asc bound).

    Rating-ascending objective is -rating, so its preselection upper
    bound must be solved at minimum reachable ratings, not maximum:
    squad-link cards sit at their first depth tier when selected
    alone and every other card keeps its stored Rating.
    """
    if _booster_depth_type(row) != 'None':
        return _booster_tier_rating(row, 1)
    return _squad_numeric(row, 'Rating')


def _position_assignment_bonus(primary, secondary_positions, required_position):
    """Sub-point assignment tie-break; never offsets a rating point.

    Natural position wins, and a primary-CF player eligible for both SS
    and AMF prefers the SS slot over AMF (SS stays below the natural-CF
    bonus, so he is not pulled out of a CF slot into SS by this alone).
    """
    primary = str(primary or '').strip().upper()
    required_position = str(required_position or '').strip().upper()
    bonus = 0.0001 if required_position == primary else 0.0
    if primary == 'CF' and required_position in ('SS', 'AMF'):
        if isinstance(secondary_positions, str):
            secondary = _parse_secondary_positions(secondary_positions)
        else:
            secondary = {
                str(pos).strip().upper()
                for pos in (secondary_positions or [])
            }
        if {'SS', 'AMF'} <= secondary:
            bonus += 0.001 if required_position == 'SS' else -0.001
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
        secondary = _squad_secondary_positions(data)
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


# Team balance is a lexicographic tie-break AFTER the mode objective
# (filled XI -> XI objective -> bench count/objective -> formation
# preference -> balance, inside and across formations).  It is never a
# penalty that can trade away rating/objective.  Coverage counts every
# selected card that can play a position (primary or secondary), with
# capped marginal weights: reaching the defensive targets
# GK2/LB3/CB4/RB3/DMF2 is worth much more than adding yet another
# AMF/CF, and counts beyond each cap earn nothing.  Primary-position
# coverage and defensive bench replacements add smaller capped terms,
# so a versatile bench defender beats a fifth central attacker when
# the objective totals are exactly equal.
BALANCE_COVERAGE_WEIGHTS = {
    'GK': (10.0, 24.0),
    'LB': (5.0, 10.0, 16.0),
    'CB': (5.0, 10.0, 18.0, 14.0),
    'RB': (5.0, 10.0, 16.0),
    'DMF': (7.0, 20.0),
    'CMF': (4.0, 8.0, 10.0),
    'LMF': (4.0, 9.0),
    'AMF': (4.0, 7.0, 8.0),
    'RMF': (4.0, 9.0),
    'LWF': (4.0, 9.0),
    'SS': (4.0, 7.0, 8.0),
    'RWF': (4.0, 9.0),
    'CF': (4.0, 7.0, 10.0, 8.0),
}
BALANCE_PRIMARY_FACTOR = 0.35
BALANCE_BENCH_DEFENSIVE_WEIGHTS = {
    'GK': (22.0,),
    'LB': (10.0, 5.0),
    'CB': (12.0, 9.0, 4.0),
    'RB': (10.0, 5.0),
    'DMF': (12.0, 6.0),
}


def _balance_score_from_counts(coverage, primary_counts, bench_defensive):
    score = 0.0
    for position, weights in BALANCE_COVERAGE_WEIGHTS.items():
        count = int(coverage.get(position, 0) or 0)
        score += sum(weights[:count])
        primary_count = int(primary_counts.get(position, 0) or 0)
        score += BALANCE_PRIMARY_FACTOR * sum(weights[:primary_count])
    for position, weights in BALANCE_BENCH_DEFENSIVE_WEIGHTS.items():
        count = int(bench_defensive.get(position, 0) or 0)
        score += sum(weights[:count])
    return score


def _candidate_balance(candidates, starters, bench):
    """Balance score + coverage for a solver solution."""
    selected = [idx for idx in starters if idx is not None] + list(bench)
    coverage = {position: 0 for position in POSITION_ORDER}
    primary_counts = {position: 0 for position in POSITION_ORDER}
    bench_defensive = {position: 0 for position in BALANCE_BENCH_DEFENSIVE_WEIGHTS}
    for cand_idx in selected:
        cand = candidates[cand_idx]
        for position in cand.get('eligible', set()):
            if position in coverage:
                coverage[position] += 1
        if (cand.get('primary') in primary_counts
                and cand.get('primary') in cand.get('eligible', set())):
            primary_counts[cand['primary']] += 1
    for cand_idx in bench:
        for position in candidates[cand_idx].get('eligible', set()):
            if position in bench_defensive:
                bench_defensive[position] += 1
    return (
        _balance_score_from_counts(coverage, primary_counts, bench_defensive),
        coverage,
    )


def _squad_balance_score(squad):
    """Balance score of a built squad (starters + bench, primary+secondary)."""
    coverage = {position: 0 for position in POSITION_ORDER}
    primary_counts = {position: 0 for position in POSITION_ORDER}
    bench_defensive = {position: 0 for position in BALANCE_BENCH_DEFENSIVE_WEIGHTS}
    for player in squad or []:
        if not player.get('Player') or player.get('Player') == '---':
            continue
        data = player.get('Data', {}) or {}
        primary = str(
            data.get('Position') or player.get('Real_Position')
            or player.get('Position', '')
        ).strip().upper()
        eligible = _squad_eligible_positions(data, primary)
        for position in eligible:
            if position in coverage:
                coverage[position] += 1
            if not player.get('Is_Starter') and position in bench_defensive:
                bench_defensive[position] += 1
        if primary in primary_counts and primary in eligible:
            primary_counts[primary] += 1
    return _balance_score_from_counts(
        coverage, primary_counts, bench_defensive)


def _balance_variable_specs(candidates, variables, selected_var_by_candidate=None):
    """Auxiliary capped-coverage variables for the exact MILP.

    Each spec is one threshold level (e.g. third CB-capable player).
    Its binary variable may be 1 only when at least ``level`` selected
    cards cover the position; maximising the weighted sum therefore
    maximises exactly the capped balance score above.
    """
    selected_vars = {}
    bench_vars = {}
    for var_idx, (kind, cand_idx, _slot_idx) in enumerate(variables):
        if selected_var_by_candidate is None:
            selected_vars.setdefault(cand_idx, []).append(var_idx)
        if kind == 'bench':
            bench_vars.setdefault(cand_idx, []).append(var_idx)
    if selected_var_by_candidate is not None:
        selected_vars = {
            cand_idx: [var_idx]
            for cand_idx, var_idx in selected_var_by_candidate.items()
        }
    specs = []
    for position, weights in BALANCE_COVERAGE_WEIGHTS.items():
        eligible_vars = [
            var_idx
            for cand_idx, cand in enumerate(candidates)
            if position in cand.get('eligible', set())
            for var_idx in selected_vars.get(cand_idx, [])
        ]
        primary_vars = [
            var_idx
            for cand_idx, cand in enumerate(candidates)
            if cand.get('primary') == position
            and position in cand.get('eligible', set())
            for var_idx in selected_vars.get(cand_idx, [])
        ]
        for level, weight in enumerate(weights, start=1):
            if eligible_vars:
                specs.append((eligible_vars, level, weight))
            if primary_vars:
                specs.append((
                    primary_vars, level,
                    weight * BALANCE_PRIMARY_FACTOR))
    for position, weights in BALANCE_BENCH_DEFENSIVE_WEIGHTS.items():
        defensive_bench_vars = [
            var_idx
            for cand_idx, cand in enumerate(candidates)
            if position in cand.get('eligible', set())
            for var_idx in bench_vars.get(cand_idx, [])
        ]
        for level, weight in enumerate(weights, start=1):
            if defensive_bench_vars:
                specs.append((defensive_bench_vars, level, weight))
    return specs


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
    # DMF + CMF central midfield. The small shapes the user has shaped
    # by hand stay on one row: 1 DMF + 1 CMF side by side, 1 DMF + 2 CMF
    # with the sole DMF anchoring the centre, and 2 DMF + 1 CMF with the
    # sole CMF in the centre and the DMFs flanking him. Every larger
    # mix (3 DMF + 1 CMF, 2 + 2, 1 + 3, ...) instead stands in two
    # rows: the CMF row pushed higher, the DMF row spread below it, so
    # e.g. 3 DMF + 1 CMF shows the CMF alone in the centre above a
    # three-man DMF line instead of the CMF stranded at the right end
    # of a four-man row just because DMF precedes CMF in position order.
    paired_midfield = counts['DMF'] > 0 and counts['CMF'] > 0
    # Left-to-right role order for the one-row shapes.
    one_row_midfield = {
        (1, 1): ('DMF', 'CMF'),
        (1, 2): ('CMF', 'DMF', 'CMF'),
        (2, 1): ('DMF', 'CMF', 'DMF'),
    }.get((counts['DMF'], counts['CMF']))
    # Slot rank (left to right) of each DMF/CMF occurrence in a one-row
    # shape, so the second DMF of 2 + 1 lands on the right flank.
    one_row_rank = {}
    if one_row_midfield:
        _role_seen = Counter()
        for _rank, _role in enumerate(one_row_midfield):
            one_row_rank[(_role, _role_seen[_role])] = _rank
            _role_seen[_role] += 1
    # Diamond midfield (1 DMF + 2 CMF + 1 AMF): the DMF sits a little
    # lower than the CMF row, anchoring the base of the diamond instead
    # of standing flush with the two CMFs.
    diamond_midfield = (counts['DMF'] == 1 and counts['CMF'] == 2
                        and counts['AMF'] == 1)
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
        if paired_midfield and position in ('DMF', 'CMF'):
            if one_row_midfield:
                left = central_spread[len(one_row_midfield)][
                    one_row_rank[(position, index)]]
                top = 65 if diamond_midfield and position == 'DMF' else 60
            else:
                # Two rows: CMFs higher, DMFs spread below, each row
                # centred on its own count (sole CMF dead centre above
                # the DMF line). 16% of pitch height between the rows
                # clears the 115px desktop card; the mobile remap
                # forces its own 94px row separation where cards would
                # overlap horizontally.
                left = central_spread[counts[position]][index]
                top = 52 if position == 'CMF' else 68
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
CUSTOM_FORMATION_NAMES = set()
GENERATED_FORMATION_NAMES = tuple(ALL_FORMATIONS)


def register_custom_formation(positions, coords=None):
    """Register a user-built shape without mutating generated shapes.

    Custom shapes live under their own name and are excluded from auto
    formation scans and Randomize; only an explicit lock uses them.
    Dragged coordinates therefore never overwrite a generated shape.
    """
    if not is_valid_edit_position_formation(positions):
        return None
    base_name = formation_name_for_positions(positions, prefix='Custom')
    name = base_name
    suffix = 2
    while name in ALL_FORMATIONS and (
        ALL_FORMATIONS[name] != positions
        or (coords and ALL_FORMATION_COORDS.get(name) != [(float(t), float(l)) for t, l in coords])
    ):
        name = f"{base_name} #{suffix}"
        suffix += 1
    ALL_FORMATIONS[name] = list(positions)
    CUSTOM_FORMATION_NAMES.add(name)
    if coords and len(coords) == len(positions):
        ALL_FORMATION_COORDS[name] = [(float(top), float(left)) for top, left in coords]
    else:
        ALL_FORMATION_COORDS.setdefault(name, _generated_formation_coords(positions))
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
    """Plain Nation/Club/League counts inside the selected 23.

    These are the counts the game uses for squad-link tiers: same
    nationality for POTD/National cards and same league (regardless
    of nationality) for Total Package.  Club depth is likewise the
    plain club count.
    """
    nation_depth = {}
    club_depth = {}
    league_depth = {}

    for p in squad:
        if p.get('Player') and p['Player'] != '---':
            data = p.get('Data', {}) or {}
            nation = str(data.get('Nation', '') or '').strip()
            club = str(data.get('Club', '') or '').strip()
            league = str(data.get('League', '') or '').strip()

            if nation:
                nation_depth[nation] = nation_depth.get(nation, 0) + 1
            if club:
                club_depth[club] = club_depth.get(club, 0) + 1
            if league:
                league_depth[league] = league_depth.get(league, 0) + 1

    return nation_depth, club_depth, league_depth


def _get_player_boosted_rating(player_dict, nation_depth, club_depth, league_depth):
    """Exact final rating at the selected 23's actual booster depth."""
    data = player_dict.get('Data', {}) or {}
    return _actual_booster_rating(
        data, nation_depth, club_depth, league_depth)




def _get_squad_total_boosted_rating(squad):
    """
    Calculate total boosted rating for entire 23-player squad.
    Used as objective function for Beam Search.
    """
    final_ratings = _calculate_squad_final_ratings(squad)
    return sum(rating for _, rating in final_ratings)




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


def _ratings_at_squad_depths(pool_df, squad):
    """Candidate ratings for the next fixed-point iteration.

    Cards already in ``squad`` get their exact tier at that squad's
    Nation/Club/League counts.  A card outside it is rated as if it
    joined those counts (+1 on its booster key), so a threshold
    synergy (e.g. the 11th Dutch player or 20th same-league player)
    is visible to the solver instead of being understated by the
    previous squad's depth.  Every squad the solver returns is then
    re-rated exactly from its own 23 and only that exact quality is
    kept, so this optimistic outside-card value can guide search but
    can never inflate the final objective or display.
    """
    nation_depth, club_depth, league_depth = _calculate_squad_depths(squad)
    selected_keys = {
        squad_card_key(player.get('Data', {}) or {})
        for player in squad
        if player.get('Player') and player.get('Player') != '---'
    }
    depth_by_type = {
        'National': (nation_depth, 'Nation'),
        'Club': (club_depth, 'Club'),
        'League': (league_depth, 'League'),
    }
    ratings = []
    for row in _pool_records(pool_df, _CANDIDATE_COLUMNS):
        booster_type = _booster_depth_type(row)
        if booster_type == 'None':
            try:
                ratings.append(int(float(row.get('Rating', 0) or 0)))
            except (TypeError, ValueError):
                ratings.append(0)
            continue
        depths, key_column = depth_by_type[booster_type]
        key = str(row.get(key_column, '') or '').strip()
        depth = depths.get(key, 0)
        if squad_card_key(row) not in selected_keys and key:
            # Outside card rated as if it joined the counts (+1).
            depth += 1
        ratings.append(_booster_tier_rating(row, depth))
    return ratings

def _prefer_higher_rated_strikers_at_cf(starters, required_positions, designations=None):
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
        return primary, _squad_eligible_positions(data, primary)

    designated_positions = {}
    for player in players:
        data = player.get('Data', {}) or {}
        for designation in _normalize_designations(designations):
            if designation['role'] == 'starter' and _designation_matches_row(designation, data):
                designated_positions[player.get('Player', '')] = designation['position']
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
            designated = designated_positions.get(players[player_idx].get('Player', ''))
            if designated and required != designated:
                feasible = False
                break
            if not designated and required not in positions:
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


def prioritize_strongest_starting_xi(squad, required_positions, sort_mode='rating_desc', designations=None):
    """Reassign the selected 23 into the strongest legal starting XI.

    Booster tiers are determined by the complete 23-player squad, so this
    runs after final ratings are applied. Selection uses the current mode
    objective recomputed from final ratings -- never a stale Build_Score
    from an earlier booster-depth iteration. It never adds or removes a
    player; it only promotes eligible bench players.
    """
    valid_players = [
        player for player in squad
        if player.get('Player') and player.get('Player') != '---'
    ]
    if not valid_players or not required_positions:
        return squad
    # Depth is a property of the whole 23, unchanged by XI/bench
    # reassignment; re-rate here so a stale peak can never decide it.
    apply_squad_national_boosters(squad)

    normalized_designations = _normalize_designations(designations)
    def designation_for(player):
        data = player.get('Data', {}) or {}
        for designation in normalized_designations:
            if _designation_matches_row(designation, data):
                return designation
        return None

    big_penalty = 1e12
    cost_matrix = np.full((len(valid_players), len(required_positions)), big_penalty)
    player_positions = []
    for player_idx, player in enumerate(valid_players):
        data = player.get('Data', {}) or {}
        primary = str(
            data.get('Position') or player.get('Real_Position')
            or player.get('Position', '')
        ).strip().upper()
        secondary = _squad_secondary_positions(data)
        player_positions.append(primary)
        final_rating = float(player.get('Rating', 0) or 0)
        if sort_mode == 'random':
            selection_score = float(player.get('Score', 0) or 0)
        else:
            # Primary objective first, final rating as sub-point tie-break.
            selection_score = (
                _squad_objective_score(data, sort_mode, final_rating) * 1000
                + final_rating
                + (0.5 if str(data.get('Club', '')) == 'FC Barcelona'
                   and sort_mode == 'rating_desc' else 0.0)
            )
        designation = designation_for(player)
        for slot_idx, required_position in enumerate(required_positions):
            if designation and designation['role'] == 'bench':
                continue
            if designation and designation['role'] == 'starter':
                if (required_position == designation['position']
                        and required_position
                        not in _squad_excluded_positions(data)):
                    cost_matrix[player_idx, slot_idx] = -(
                        1e15 + selection_score
                        + _position_assignment_bonus(
                            primary, secondary, required_position)
                    )
                continue
            if required_position in _squad_eligible_positions(data, primary):
                cost_matrix[player_idx, slot_idx] = -(
                    selection_score
                    + _position_assignment_bonus(primary, secondary, required_position)
                )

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
                'Is_Starter': True, 'Position': required_position,
                'Player': '---', 'Rating': 0, 'Type': 'N/A',
                'Score': -9999, 'Image': None,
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

    starters = _prefer_higher_rated_strikers_at_cf(starters, required_positions, designations=designations)
    result_squad = starters + bench

    # Reassignment must not undo the solver's balance tie-break when
    # it does not improve the XI objective: promoting the only bench
    # defender into an equal-objective XI would thin bench coverage.
    def _xi_objective(players):
        valid = [player for player in players
                 if player.get('Is_Starter')
                 and player.get('Player') != '---']
        if sort_mode == 'random':
            total = sum(float(player.get('Score', 0) or 0) for player in valid)
        else:
            total = sum(
                _squad_objective_score(
                    player.get('Data', {}), sort_mode,
                    float(player.get('Rating', 0) or 0))
                for player in valid)
        return (-(len(required_positions) - len(valid)), total)

    if (_xi_objective(result_squad) == _xi_objective(squad)
            and _squad_balance_score(result_squad)
            < _squad_balance_score(squad) - 1e-9):
        return squad
    return result_squad


def _pool_eligible_positions(df, filter_col=None, filter_val=None):
    pool_df = df.copy()
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    if pool_df.empty:
        return []
    # One entry per player, unioning positions across all his cards:
    # deduping to the first card could declare a shape infeasible even
    # though another version of the same player fits a slot.
    by_player = {}
    for _, row in pool_df.iterrows():
        positions = _squad_eligible_positions(row)
        by_player.setdefault(str(row.get('Player', '')).strip(), set()).update(positions)
    if len(by_player) < 23:
        return []
    return list(by_player.values())


def _formation_matching_size(required_positions, eligible_positions):
    """Maximum number of these slots distinct pool players can fill."""
    slot_candidates = [
        [idx for idx, positions in enumerate(eligible_positions) if required in positions]
        for required in required_positions
    ]
    matched_player_for_slot = [-1] * len(required_positions)
    matched_slot_for_player = {}

    def assign(slot_idx, seen_players):
        for player_idx in slot_candidates[slot_idx]:
            if player_idx in seen_players:
                continue
            seen_players.add(player_idx)
            owner_slot = matched_slot_for_player.get(player_idx)
            if owner_slot is None or assign(owner_slot, seen_players):
                matched_player_for_slot[slot_idx] = player_idx
                matched_slot_for_player[player_idx] = slot_idx
                return True
        return False

    # Most constrained slots first keeps the matching fast.  Unlike a
    # feasibility-only check, keep going after a failed slot so the
    # result is the true maximum matching size for incomplete pools.
    matched = 0
    for slot_idx in sorted(range(len(required_positions)), key=lambda idx: len(slot_candidates[idx])):
        if assign(slot_idx, set()):
            matched += 1
    return matched


def _formation_is_feasible(required_positions, eligible_positions):
    """Bipartite matching: can 11 distinct pool players fill these slots?"""
    return _formation_matching_size(
        required_positions, eligible_positions) == len(required_positions)


def is_formation_feasible(df, formation_name, filter_col=None, filter_val=None,
                          designations=None, sort_mode='rating_desc'):
    required_positions = ALL_FORMATIONS.get(formation_name)
    if not required_positions:
        return False
    if validate_squad_designations(
            df, designations, sort_mode=sort_mode, filter_col=filter_col,
            filter_val=filter_val, required_positions=required_positions):
        return False
    pool_df = df.copy()
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    pool_df = pool_df.reset_index(drop=True)
    matches, _errors = _matched_designations(pool_df, designations)
    designated_players = {
        str(row.get('Player', '') or '').strip()
        for _designation, _pos, row in matches
    }
    remaining_positions = list(required_positions)
    for designation, _pos, _row in matches:
        if designation['role'] == 'starter':
            remaining_positions.remove(designation['position'])
    by_player = {}
    for _idx, row in pool_df.iterrows():
        player = str(row.get('Player', '') or '').strip()
        if player in designated_players:
            continue
        positions = _squad_eligible_positions(row)
        by_player.setdefault(player, set()).update(positions)
    # A random pool does not need a full 23: XI feasibility is the
    # threshold, with bench/second-half swaps using whoever remains.
    # Pinned bench players are excluded from ``by_player`` above, so
    # the matching itself proves 11 other distinct starters exist.
    return _formation_is_feasible(
        remaining_positions, list(by_player.values()))


def _random_formation_pool(df, filter_col=None, filter_val=None,
                           designations=None):
    """Distinct-player eligibility for random formation choice.

    Returns ``(eligible_by_player, starter_pin_positions, distinct)``
    or ``None`` when a pinned card is absent from the pool.  Pinned
    starters occupy their exact slots; pinned bench players are
    unavailable for the XI.  Positions are unioned across cards of
    the same player, while the solver still selects one card only.
    """
    pool_df = df.copy()
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    pool_df = pool_df.reset_index(drop=True)
    if pool_df.empty:
        return None
    matches, errors = _matched_designations(pool_df, designations)
    if errors:
        return None
    designated_players = {
        str(row.get('Player', '') or '').strip()
        for _designation, _pos, row in matches
    }
    starter_pin_positions = [
        designation['position']
        for designation, _pos, _row in matches
        if designation['role'] == 'starter'
    ]
    by_player = {}
    for _idx, row in pool_df.iterrows():
        player = str(row.get('Player', '') or '').strip()
        if not player or player in designated_players:
            continue
        positions = _squad_eligible_positions(row)
        by_player.setdefault(player, set()).update(positions)
    distinct_players = len(by_player) + len(designated_players)
    return list(by_player.values()), starter_pin_positions, distinct_players


def _formation_missing_slots(required_positions, eligible_positions,
                             starter_pin_positions=()):
    """Starter slots left empty, or ``None`` if pins do not fit."""
    remaining = list(required_positions)
    for position in starter_pin_positions:
        if position not in remaining:
            return None
        remaining.remove(position)
    return len(remaining) - _formation_matching_size(
        remaining, eligible_positions)


def get_random_feasible_formation(df, filter_col=None, filter_val=None, exclude=None, seed=None,
                                  designations=None, sort_mode='random'):
    """Pick a random Edit Position shape for a full or incomplete pool.

    Full pools keep the old behaviour: a random shape whose XI can be
    filled.  An incomplete manual pool (for example 20 distinct AC
    Milan players) has no shape satisfying the full-23 feasibility
    check, so falling back to the first generated shape made every
    reroll identical.  Instead, scan the shapes and choose uniformly
    at random among those with the fewest unfilled starter slots;
    the number of extra distinct players needed to reach 23 is the
    next criterion.  ``exclude`` is avoided whenever another shape
    ties for best, so rerolls visibly vary.
    """
    if validate_squad_designations(
            df, designations, sort_mode=sort_mode,
            filter_col=filter_col, filter_val=filter_val):
        return None
    pool = _random_formation_pool(
        df, filter_col=filter_col, filter_val=filter_val,
        designations=designations)
    if pool is None:
        return None
    eligible_positions, starter_pin_positions, distinct_players = pool
    additional_players = max(0, MAX_SQUAD_SIZE - distinct_players)

    scored = []
    for name in GENERATED_FORMATION_NAMES:
        missing = _formation_missing_slots(
            ALL_FORMATIONS[name], eligible_positions,
            starter_pin_positions)
        if missing is not None:
            scored.append(((missing, additional_players), name))
    if not scored:
        return None
    best_score = min(score for score, _name in scored)
    candidates = [name for score, name in scored if score == best_score]
    alternatives = [name for name in candidates if name != exclude]
    if alternatives:
        candidates = alternatives
    return random.Random(seed).choice(candidates)


RANDOM_CATEGORY_COLUMNS = ('Club', 'Nation', 'League', 'Region')


def eligible_random_categories(df, designations=None, locked_formation=None):
    """Category pools that can field a random starting XI.

    Returns ``[(column, value, distinct_players), ...]`` for Club /
    Nation / League / Region pools that can fill every XI slot with
    distinct players in a feasible formation (the locked one when
    given), with every pinned card inside the pool.  A full 23 is
    deliberately not required: AC Milan with 20 distinct players is
    still drawable, and bench/second-half swaps simply use whoever
    remains.  Pools that cannot fill the XI (including pools whose
    pinned bench players leave fewer than 11 starters) are excluded.
    Intrinsic designation conflicts (two roles for one player, too
    many starter slots, ...) make every pool ineligible, matching
    the hard-constraint rule for pins.
    """
    if df is None or len(df) == 0:
        return []
    required_locked = (
        ALL_FORMATIONS.get(locked_formation) if locked_formation else None)
    if locked_formation and not required_locked:
        return []
    if validate_squad_designations(
            df, designations, sort_mode='random',
            required_positions=required_locked):
        return []

    eligible = []
    for column in RANDOM_CATEGORY_COLUMNS:
        if column not in df.columns:
            continue
        values = df[column].astype(str).str.strip()
        for value in sorted(set(values)):
            if value in ('', '(All)', '-', 'nan', 'None'):
                continue
            pool_df = df[values == value].reset_index(drop=True)
            matches, errors = _matched_designations(pool_df, designations)
            if errors:
                continue
            designated_players = {
                str(row.get('Player', '') or '').strip()
                for _designation, _pos, row in matches
            }
            starter_positions = [
                designation['position']
                for designation, _pos, _row in matches
                if designation['role'] == 'starter'
            ]
            by_player = {}
            for _idx, row in pool_df.iterrows():
                player = str(row.get('Player', '') or '').strip()
                if not player:
                    continue
                primary = str(row.get('Position', '') or '').strip().upper()
                if player in designated_players:
                    continue
                positions = _squad_eligible_positions(row, primary)
                by_player.setdefault(player, set()).update(positions)
            distinct_players = len(by_player) + len(designated_players)
            # XI is the floor, never an empty/near-empty pool.  The
            # formation matching below is the real test (it also
            # accounts for pinned bench players being unavailable).
            if distinct_players < 11:
                continue
            formations = (
                [required_locked] if required_locked else
                [ALL_FORMATIONS[name] for name in GENERATED_FORMATION_NAMES]
            )
            feasible = False
            for required_positions in formations:
                remaining = list(required_positions)
                for position in starter_positions:
                    if position not in remaining:
                        break
                    remaining.remove(position)
                else:
                    if _formation_is_feasible(
                            remaining, list(by_player.values())):
                        feasible = True
                        break
            if feasible:
                eligible.append((column, value, distinct_players))
    return eligible


def choose_random_category(df, seed=None, exclude=None, designations=None,
                           locked_formation=None, eligible=None):
    """Pick one eligible category pool at random.

    The category type (Club/Nation/League/Region) is chosen first so
    the many club pools do not drown out nations/leagues/regions, then
    a pool of that type. ``exclude`` (the previous ``(column, value)``)
    is avoided whenever another eligible pool exists.
    """
    if eligible is None:
        eligible = eligible_random_categories(
            df, designations=designations,
            locked_formation=locked_formation)
    if not eligible:
        return None
    candidates = list(eligible)
    if exclude is not None:
        alternatives = [
            item for item in candidates
            if (item[0], item[1]) != tuple(exclude)
        ]
        if alternatives:
            candidates = alternatives
    rng = random.Random(seed)
    columns = [column for column in RANDOM_CATEGORY_COLUMNS
               if any(item[0] == column for item in candidates)]
    column = rng.choice(columns)
    return rng.choice([item for item in candidates if item[0] == column])


def _plan_second_half(squad, required_positions, seed=None, swap_count=5, designations=None):
    """Plan up to ``swap_count`` position-valid second-half substitutions.

    Returns ``(starters, bench, promoted_by_slot)`` where
    ``promoted_by_slot`` maps a starter slot index to the bench player who
    enters that slot in the second half, or ``None`` when no valid matching
    exists.  Incomplete squads get the maximum feasible number of swaps
    (which may be below ``swap_count``) instead of no plan at all.
    """
    starter_entries = [player for player in squad if player.get('Is_Starter')]
    starters = [
        player if player.get('Player') != '---' else None
        for player in starter_entries
    ]
    bench = [player for player in squad if not player.get('Is_Starter') and player.get('Player') != '---']
    if len(starters) != len(required_positions) or not bench or swap_count <= 0:
        return None

    def primary_position(player):
        data = player.get('Data', {}) or {}
        return str(data.get('Position') or player.get('Real_Position') or player.get('Position', '')).strip().upper()

    def eligible_positions(player):
        data = player.get('Data', {}) or {}
        return _squad_eligible_positions(data, primary_position(player))

    rng = random.Random(seed)
    normalized_designations = _normalize_designations(designations)
    def is_designated(player, role):
        data = player.get('Data', {}) or {}
        return any(
            designation['role'] == role
            and _designation_matches_row(designation, data)
            for designation in normalized_designations
        )
    # Goalkeeper plays the whole match: never plan a GK substitution.
    # Designated starters stay on and designated bench players stay bench
    # in the second-half plan too, so a designation is never flipped away.
    slot_order = [
        i for i, pos in enumerate(required_positions)
        if pos != 'GK' and starters[i] is not None
        and not is_designated(starters[i], 'starter')
    ]
    bench_order = [
        i for i, player in enumerate(bench)
        if primary_position(player) != 'GK'
        and not is_designated(player, 'bench')
    ]
    rng.shuffle(slot_order)
    rng.shuffle(bench_order)
    bench_eligibility = [eligible_positions(player) for player in bench]

    # Maximum bipartite matching (slots -> bench players), with both
    # sides shuffled first so equal-size plans still vary by seed.
    # Augmenting paths guarantee the largest feasible swap count;
    # taking a shuffled subset then caps it at ``swap_count``.
    bench_for_slot = {}
    slot_for_bench = {}

    def assign(slot_idx, seen_bench):
        required_position = required_positions[slot_idx]
        for bench_idx in bench_order:
            if bench_idx in seen_bench:
                continue
            if required_position not in bench_eligibility[bench_idx]:
                continue
            seen_bench.add(bench_idx)
            owner_slot = slot_for_bench.get(bench_idx)
            if owner_slot is None or assign(owner_slot, seen_bench):
                bench_for_slot[slot_idx] = bench_idx
                slot_for_bench[bench_idx] = slot_idx
                return True
        return False

    for slot_idx in slot_order:
        assign(slot_idx, set())
    assignments = list(bench_for_slot.items())
    if not assignments:
        return None
    rng.shuffle(assignments)
    assignments = assignments[:swap_count]
    promoted_by_slot = {slot_idx: bench[bench_idx] for slot_idx, bench_idx in assignments}
    return starters, bench, promoted_by_slot


def _primary_position_of(player):
    data = player.get('Data', {}) or {}
    return str(data.get('Position') or player.get('Real_Position') or player.get('Position', '')).strip().upper()


def second_half_replacements(squad, required_positions, seed=None, swap_count=5, designations=None):
    """Return ``({slot_idx: second_half_player}, swaps)`` for tap-to-flip cards.

    The pitch keeps showing the first-half XI; tapping a card with a planned
    substitution flips it to the second-half player for that slot. ``swaps``
    entries are ``(bench_player_name, starter_player_name, position)``.
    """
    # H1 and H2 share the same selected 23, hence the same actual
    # booster depth and ratings on both faces of a flip card.
    apply_squad_national_boosters(squad)
    plan = _plan_second_half(squad, required_positions, seed=seed, swap_count=swap_count, designations=designations)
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


def _pool_records(pool_df, columns):
    """Row dicts for just ``columns`` via column lists (no iloc/iterrows).

    Squad building rebuilds candidate lists dozens of times per build;
    DataFrame.iloc per card was a measurable slice of that time.  The
    dicts carry exactly the fields the candidate/booster helpers read.
    """
    present = [col for col in columns if col in pool_df.columns]
    column_values = [pool_df[col].tolist() for col in present]
    return [dict(zip(present, values)) for values in zip(*column_values)] \
        if present else [{} for _ in range(len(pool_df))]


_CANDIDATE_COLUMNS = (
    'Position', 'Secondary Positions', 'Squad Secondary Positions',
    'Club', 'Build', 'Rating', '_build_rating', 'Epic_Priority',
    'Player ID', 'Player URL', 'Player', 'Nation', 'League',
    'Height_num', 'Height', 'Weight_num', 'Weight', 'Age_num', 'Age',
    'Weak Foot Accuracy', 'Weak Foot Usage', 'Player Type',
    '_random_score', 'Booster Type', 'Booster Rating 1-7',
    'Booster Rating 8-10', 'Booster Rating 11-23',
) + PHYSIQUE_METRICS

def _united_nations_effective_rating(row):
    """Final rating of a card inside a United Nations squad.

    At most one player per nation is selected, so a same-nationality
    squad-link card is necessarily at depth 1 and therefore only its
    +1 tier -- never the unconditional peak.  Club/League depth can
    still exceed 1 across different nations, so those cards cannot
    be fixed exactly before selection; depth 1 is the guaranteed
    floor used by the exact solver, and the finished 23 is then
    re-rated at its actual club/league counts for display, totals
    and strongest-XI assignment.
    """
    nation = str(row.get('Nation', '') or '').strip()
    club = str(row.get('Club', '') or '').strip()
    league = str(row.get('League', '') or '').strip()
    return _actual_booster_rating(
        row,
        {nation: 1} if nation else {},
        {club: 1} if club else {},
        {league: 1} if league else {},
    )


def _united_nations_candidates(pool_df, rating_values=None):
    """Every card in the pool as a United Nations candidate.

    No representative is locked in per nation and duplicate-name cards
    are kept: a lower-rated card of a nation (or of the same player)
    may fit the formation while the nation's highest card does not, so
    the choice belongs to the optimiser, not to a pre-filter.
    """
    candidates = []
    for row_pos, row in enumerate(_pool_records(pool_df, _CANDIDATE_COLUMNS)):
        primary = str(row.get('Position', '') or '').strip().upper()
        secondary = _squad_secondary_positions(row)
        try:
            epic_priority = int(float(row.get('Epic_Priority', 1) or 1))
        except (TypeError, ValueError):
            epic_priority = 1
        candidates.append({
            'row_pos': row_pos,
            'card_key': squad_card_key(row),
            'player_id': str(row.get('Player ID', '') or '').strip(),
            'player': str(row.get('Player', '') or '').strip(),
            'club': str(row.get('Club', '') or '').strip(),
            'nation': str(row.get('Nation', '') or '').strip(),
            'primary': primary,
            'secondary': secondary,
            'excluded': _squad_excluded_positions(row),
            'eligible': _squad_eligible_positions(row, primary),
            'bonus_by_pos': {
                pos: _position_assignment_bonus(primary, secondary, pos)
                for pos in _squad_eligible_positions(row, primary)},
            'rating': (
                float(rating_values[row_pos]) if rating_values is not None
                else _united_nations_effective_rating(row)),
            'epic': epic_priority == 0,
        })
    return candidates


def _solve_united_nations_assignment(candidates, required_positions, bench_slots=12, designations=None, objective_only=False):
    """Exact United Nations XI + bench for one formation.

    Two lexicographic MILP stages.  Stage 1 maximises filled starters,
    XI rating, bench count and bench rating.  Stage 2 fixes those four
    totals exactly and maximises capped team balance, then the old
    natural-position/Epic tie-breaks.  Balance therefore cannot trade
    away a rating point.  Constraints include one card per nation and
    per player, strict-fit bench and at most one bench GK.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    designation_map = _designation_map_for_candidates(candidates, designations)
    if designation_map is None:
        return None
    formation_positions = set(required_positions)
    slots_by_position = {}
    for slot_idx, required in enumerate(required_positions):
        slots_by_position.setdefault(required, []).append(slot_idx)
    variables = []
    stage1_coefficients = []
    stage2_coefficients = []
    for cand_idx, cand in enumerate(candidates):
        designation = designation_map.get(cand_idx)
        if designation and designation['role'] == 'bench':
            starter_slots = ()
        elif designation and designation['role'] == 'starter':
            starter_slots = slots_by_position.get(designation['position'], ())
        else:
            starter_slots = sorted(
                slot_idx
                for pos in cand['eligible']
                for slot_idx in slots_by_position.get(pos, ()))
        for slot_idx in starter_slots:
            required = required_positions[slot_idx]
            bonus = cand.get('bonus_by_pos', {}).get(required)
            if bonus is None:
                bonus = _position_assignment_bonus(
                    cand['primary'], cand['secondary'], required)
            variables.append(('starter', cand_idx, slot_idx))
            stage1_coefficients.append(
                -(10_000_000_000_000 + cand['rating'] * 10_000_000))
            stage2_coefficients.append(-(
                bonus * 100 + (1 if cand['epic'] else 0)))
        if designation and designation['role'] == 'starter':
            pass
        elif (designation and designation['role'] == 'bench') or (
                cand['eligible'] & formation_positions):
            variables.append(('bench', cand_idx, -1))
            stage1_coefficients.append(-(600_000 + cand['rating']))
            stage2_coefficients.append(-(
                (10 if cand['primary'] in formation_positions else 0)
                + (1 if cand['epic'] else 0)))
    if not variables:
        return None

    edge_count = len(variables)
    # One selected-card variable per candidate keeps capped-coverage
    # constraints sparse (candidate x position) instead of repeating
    # every starter/bench edge in every threshold constraint.
    selected_var_by_candidate = {}
    if not objective_only:
        for cand_idx in range(len(candidates)):
            selected_var_by_candidate[cand_idx] = len(variables)
            variables.append(('selected', cand_idx, -1))
            stage1_coefficients.append(0.0)
            stage2_coefficients.append(0.0)
    balance_specs = (
        [] if objective_only else _balance_variable_specs(
            candidates, variables[:edge_count], selected_var_by_candidate))
    balance_var_start = len(variables)
    for _var_indices, _level, weight in balance_specs:
        variables.append(('balance', -1, -1))
        stage1_coefficients.append(0.0)
        stage2_coefficients.append(-weight * 10_000)

    constraint_rows, constraint_cols, constraint_values = [], [], []
    lower_bounds, upper_bounds = [], []

    def add_constraint(terms, upper, lower=-np.inf):
        if not terms:
            return False
        row_idx = len(upper_bounds)
        constraint_rows.extend([row_idx] * len(terms))
        constraint_cols.extend(var_idx for var_idx, _value in terms)
        constraint_values.extend(float(value) for _var_idx, value in terms)
        lower_bounds.append(float(lower))
        upper_bounds.append(float(upper))
        return True

    by_nation, by_player, by_slot = {}, {}, {}
    bench_vars, bench_gk_vars = [], []
    for var_idx, (kind, cand_idx, slot_idx) in enumerate(variables[:edge_count]):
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
        add_constraint([(idx, 1) for idx in var_indices], 1)
    for var_indices in by_player.values():
        add_constraint([(idx, 1) for idx in var_indices], 1)
    for var_indices in by_slot.values():
        add_constraint([(idx, 1) for idx in var_indices], 1)
    designated_bench_count = sum(
        1 for designation in designation_map.values()
        if designation['role'] == 'bench')
    if bench_vars:
        add_constraint(
            [(idx, 1) for idx in bench_vars],
            bench_slots if bench_slots else designated_bench_count)
    if bench_gk_vars:
        add_constraint([(idx, 1) for idx in bench_gk_vars], 1)
    for cand_idx, designation in designation_map.items():
        forced = [
            var_idx for var_idx, (kind, var_cand, slot_idx)
            in enumerate(variables[:edge_count])
            if var_cand == cand_idx and (
                (designation['role'] == 'bench' and kind == 'bench')
                or (designation['role'] == 'starter' and kind == 'starter'
                    and required_positions[slot_idx] == designation['position']))
        ]
        if not add_constraint([(idx, 1) for idx in forced], 1, lower=1):
            return None
    if selected_var_by_candidate:
        edges_by_candidate = {}
        for var_idx, (_kind, cand_idx, _slot_idx) in enumerate(variables[:edge_count]):
            edges_by_candidate.setdefault(cand_idx, []).append(var_idx)
        for cand_idx, selected_var in selected_var_by_candidate.items():
            add_constraint(
                [(selected_var, 1)]
                + [(idx, -1) for idx in edges_by_candidate.get(cand_idx, [])],
                0, lower=0)
    for spec_idx, (var_indices, level, _weight) in enumerate(balance_specs):
        add_constraint(
            [(idx, 1) for idx in var_indices]
            + [(balance_var_start + spec_idx, -level)],
            np.inf, lower=0)

    def run_milp(coefficients, extra_rows=()):
        if extra_rows:
            rows = list(constraint_rows)
            cols = list(constraint_cols)
            values = list(constraint_values)
            lower = list(lower_bounds)
            upper = list(upper_bounds)
            for terms, lo, hi in extra_rows:
                row_idx = len(upper)
                rows.extend([row_idx] * len(terms))
                cols.extend(var_idx for var_idx, _value in terms)
                values.extend(float(value) for _var_idx, value in terms)
                lower.append(float(lo))
                upper.append(float(hi))
        else:
            rows, cols, values = constraint_rows, constraint_cols, constraint_values
            lower, upper = lower_bounds, upper_bounds
        matrix = coo_matrix(
            (values, (rows, cols)), shape=(len(upper), len(variables)))
        return milp(
            c=np.array(coefficients, dtype=float),
            integrality=np.ones(len(variables)),
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(
                matrix, lb=np.array(lower, dtype=float),
                ub=np.array(upper, dtype=float)),
        )

    def parse_result(result):
        starters = [None] * len(required_positions)
        bench = []
        for var_idx, (kind, cand_idx, slot_idx) in enumerate(variables[:edge_count]):
            if result.x[var_idx] < 0.5:
                continue
            if kind == 'starter':
                starters[slot_idx] = cand_idx
            else:
                bench.append(cand_idx)
        bench.sort(key=lambda idx: (-candidates[idx]['rating'], candidates[idx]['player']))
        return starters, bench

    result = run_milp(stage1_coefficients)
    if not result.success or result.x is None:
        return None
    starters, bench = parse_result(result)
    if not objective_only:
        starter_vars = [
            idx for idx, (kind, _cand, _slot) in enumerate(variables[:edge_count])
            if kind == 'starter']
        bench_edge_vars = [
            idx for idx, (kind, _cand, _slot) in enumerate(variables[:edge_count])
            if kind == 'bench']
        xi_total = sum(candidates[i]['rating'] for i in starters if i is not None)
        bench_total = sum(candidates[i]['rating'] for i in bench)
        extra_rows = [
            ([(idx, 1) for idx in starter_vars],
             sum(i is not None for i in starters),
             sum(i is not None for i in starters)),
            ([(idx, candidates[variables[idx][1]]['rating'])
              for idx in starter_vars], xi_total - 1e-6, xi_total + 1e-6),
            ([(idx, 1) for idx in bench_edge_vars], len(bench), len(bench)),
            ([(idx, candidates[variables[idx][1]]['rating'])
              for idx in bench_edge_vars],
             bench_total - 1e-6, bench_total + 1e-6),
        ]
        balanced_result = run_milp(stage2_coefficients, extra_rows)
        if balanced_result.success and balanced_result.x is not None:
            starters, bench = parse_result(balanced_result)

    balance_score, coverage = _candidate_balance(candidates, starters, bench)
    return {
        'starters': starters,
        'bench': bench,
        'missing': sum(1 for cand_idx in starters if cand_idx is None),
        'xi_total': sum(
            candidates[cand_idx]['rating']
            for cand_idx in starters if cand_idx is not None),
        'bench_total': sum(candidates[cand_idx]['rating'] for cand_idx in bench),
        'balance_score': balance_score,
        'coverage': coverage,
        'primary_bonus': sum(
            _position_assignment_bonus(
                candidates[cand_idx]['primary'],
                candidates[cand_idx]['secondary'],
                required_positions[slot_idx])
            for slot_idx, cand_idx in enumerate(starters)
            if cand_idx is not None),
        'cf_primary_at_amf': sum(
            1 for slot_idx, cand_idx in enumerate(starters)
            if cand_idx is not None
            and required_positions[slot_idx] == 'AMF'
            and candidates[cand_idx]['primary'] == 'CF'
            and {'SS', 'AMF'} <= candidates[cand_idx]['secondary']),
    }


def _squad_candidates(pool_df, sort_mode, rating_values=None):
    """Candidate cards for exact squad assignment; duplicates are kept.

    Keeping every card (instead of pre-deduping by highest rating) lets a
    lower-rated version win when it fits the objective or a needed slot;
    the solver constraint below enforces one card per player.
    """
    candidates = []
    for row_pos, row in enumerate(_pool_records(pool_df, _CANDIDATE_COLUMNS)):
        primary = str(row.get('Position', '') or '').strip().upper()
        secondary = _squad_secondary_positions(row)
        rating = (
            float(rating_values[row_pos]) if rating_values is not None
            else float(row.get('_build_rating', row.get('Rating', 0)) or 0)
        )
        try:
            epic_priority = int(float(row.get('Epic_Priority', 1) or 1))
        except (TypeError, ValueError):
            epic_priority = 1
        candidates.append({
            'row_pos': row_pos,
            'card_key': squad_card_key(row),
            'player_id': str(row.get('Player ID', '') or '').strip(),
            'player': str(row.get('Player', '') or '').strip(),
            'club': str(row.get('Club', '') or '').strip(),
            'nation': str(row.get('Nation', '') or '').strip(),
            'primary': primary,
            'secondary': secondary,
            'excluded': _squad_excluded_positions(row),
            'eligible': _squad_eligible_positions(row, primary),
            'bonus_by_pos': {
                pos: _position_assignment_bonus(primary, secondary, pos)
                for pos in _squad_eligible_positions(row, primary)},
            'rating': rating,
            'score': _squad_objective_score(row, sort_mode, rating),
            'secondary_score': rating
                + (0.5 if sort_mode == 'rating_desc'
                   and str(row.get('Club', '')) == 'FC Barcelona' else 0.0)
                + (0.25 if epic_priority == 0 else 0.0),
        })
    return candidates


def _solve_squad_assignment(candidates, required_positions, sort_mode,
                            bench_slots=12, designations=None,
                            objective_only=False):
    """Exact XI (+ bench) assignment for one formation.

    Two lexicographic MILP stages: stage 1 maximises filled starters,
    XI mode objective, bench count and bench mode objective; stage 2
    fixes those totals exactly and maximises capped team balance,
    then rating/Barcelona/Epic/natural-position tie-breaks.  Balance
    can therefore never sacrifice the mode objective.  Random mode
    keeps its random objective in stage 1 and balance only breaks
    exact random-score ties in stage 2.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    designation_map = _designation_map_for_candidates(candidates, designations)
    if designation_map is None:
        return None
    formation_positions = set(required_positions)
    slots_by_position = {}
    for slot_idx, required in enumerate(required_positions):
        slots_by_position.setdefault(required, []).append(slot_idx)
    variables = []
    stage1_coefficients = []
    stage2_coefficients = []
    for cand_idx, cand in enumerate(candidates):
        designation = designation_map.get(cand_idx)
        if designation and designation['role'] == 'bench':
            starter_slots = ()
        elif designation and designation['role'] == 'starter':
            starter_slots = slots_by_position.get(designation['position'], ())
        else:
            starter_slots = sorted(
                slot_idx
                for pos in cand['eligible']
                for slot_idx in slots_by_position.get(pos, ()))
        for slot_idx in starter_slots:
            required = required_positions[slot_idx]
            bonus = cand.get('bonus_by_pos', {}).get(required)
            if bonus is None:
                bonus = _position_assignment_bonus(
                    cand['primary'], cand['secondary'], required)
            variables.append(('starter', cand_idx, slot_idx))
            if sort_mode == 'random':
                stage1_coefficients.append(-(
                    100_000_000_000 + cand['score'] * 100_000_000
                    + cand['secondary_score'] * 10 + bonus))
            else:
                stage1_coefficients.append(-(
                    10_000_000_000_000 + cand['score'] * 10_000_000))
            stage2_coefficients.append(-(
                cand['secondary_score'] + bonus * 100))
        if designation and designation['role'] == 'starter':
            pass
        elif (designation and designation['role'] == 'bench') or (
                bench_slots and cand['eligible'] & formation_positions):
            variables.append(('bench', cand_idx, -1))
            if sort_mode == 'random':
                stage1_coefficients.append(-(
                    2_000_000 + cand['score'] * 100
                    + cand['secondary_score'] * 0.01
                    + (0.001 if cand['primary'] in formation_positions else 0.0)))
            else:
                stage1_coefficients.append(-(600_000 + cand['score']))
            stage2_coefficients.append(-(
                cand['secondary_score'] * 0.01
                + (0.001 if cand['primary'] in formation_positions else 0.0)))
    if not variables:
        return None

    edge_count = len(variables)
    # One selected-card variable per candidate keeps capped-coverage
    # constraints sparse (candidate x position) instead of repeating
    # every starter/bench edge in every threshold constraint.
    selected_var_by_candidate = {}
    if not objective_only:
        for cand_idx in range(len(candidates)):
            selected_var_by_candidate[cand_idx] = len(variables)
            variables.append(('selected', cand_idx, -1))
            stage1_coefficients.append(0.0)
            stage2_coefficients.append(0.0)
    balance_specs = (
        [] if objective_only else _balance_variable_specs(
            candidates, variables[:edge_count], selected_var_by_candidate))
    balance_var_start = len(variables)
    for _var_indices, _level, weight in balance_specs:
        variables.append(('balance', -1, -1))
        stage1_coefficients.append(0.0)
        stage2_coefficients.append(-weight * 10_000)

    constraint_rows, constraint_cols, constraint_values = [], [], []
    lower_bounds, upper_bounds = [], []

    def add_constraint(terms, upper, lower=-np.inf):
        if not terms:
            return False
        row_idx = len(upper_bounds)
        constraint_rows.extend([row_idx] * len(terms))
        constraint_cols.extend(var_idx for var_idx, _value in terms)
        constraint_values.extend(float(value) for _var_idx, value in terms)
        lower_bounds.append(float(lower))
        upper_bounds.append(float(upper))
        return True

    by_player, by_slot = {}, {}
    bench_vars, bench_gk_vars, bench_cb_vars = [], [], []
    for var_idx, (kind, cand_idx, slot_idx) in enumerate(variables[:edge_count]):
        cand = candidates[cand_idx]
        if cand['player']:
            by_player.setdefault(cand['player'], []).append(var_idx)
        if kind == 'starter':
            by_slot.setdefault(slot_idx, []).append(var_idx)
        else:
            bench_vars.append(var_idx)
            if cand['primary'] == 'GK':
                bench_gk_vars.append(var_idx)
            if cand['primary'] == 'CB':
                bench_cb_vars.append(var_idx)
    for var_indices in by_player.values():
        add_constraint([(idx, 1) for idx in var_indices], 1)
    for var_indices in by_slot.values():
        add_constraint([(idx, 1) for idx in var_indices], 1)
    designated_bench_count = sum(
        1 for designation in designation_map.values()
        if designation['role'] == 'bench')
    if bench_vars:
        add_constraint(
            [(idx, 1) for idx in bench_vars],
            bench_slots if bench_slots else designated_bench_count)
        add_constraint([(idx, 1) for idx in bench_gk_vars], 1)
        if any(key in sort_mode for key in ('height', 'weight')):
            add_constraint(
                [(idx, 1) for idx in bench_cb_vars],
                3 if required_positions.count('CB') >= 3 else 2)
    for cand_idx, designation in designation_map.items():
        forced = [
            var_idx for var_idx, (kind, var_cand, slot_idx)
            in enumerate(variables[:edge_count])
            if var_cand == cand_idx and (
                (designation['role'] == 'bench' and kind == 'bench')
                or (designation['role'] == 'starter' and kind == 'starter'
                    and required_positions[slot_idx] == designation['position']))
        ]
        if not add_constraint([(idx, 1) for idx in forced], 1, lower=1):
            return None
    if selected_var_by_candidate:
        edges_by_candidate = {}
        for var_idx, (_kind, cand_idx, _slot_idx) in enumerate(variables[:edge_count]):
            edges_by_candidate.setdefault(cand_idx, []).append(var_idx)
        for cand_idx, selected_var in selected_var_by_candidate.items():
            add_constraint(
                [(selected_var, 1)]
                + [(idx, -1) for idx in edges_by_candidate.get(cand_idx, [])],
                0, lower=0)
    for spec_idx, (var_indices, level, _weight) in enumerate(balance_specs):
        add_constraint(
            [(idx, 1) for idx in var_indices]
            + [(balance_var_start + spec_idx, -level)],
            np.inf, lower=0)

    def run_milp(coefficients, extra_rows=()):
        if extra_rows:
            rows = list(constraint_rows)
            cols = list(constraint_cols)
            values = list(constraint_values)
            lower = list(lower_bounds)
            upper = list(upper_bounds)
            for terms, lo, hi in extra_rows:
                row_idx = len(upper)
                rows.extend([row_idx] * len(terms))
                cols.extend(var_idx for var_idx, _value in terms)
                values.extend(float(value) for _var_idx, value in terms)
                lower.append(float(lo))
                upper.append(float(hi))
        else:
            rows, cols, values = constraint_rows, constraint_cols, constraint_values
            lower, upper = lower_bounds, upper_bounds
        matrix = coo_matrix(
            (values, (rows, cols)), shape=(len(upper), len(variables)))
        return milp(
            c=np.array(coefficients, dtype=float),
            integrality=np.ones(len(variables)),
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(
                matrix, lb=np.array(lower, dtype=float),
                ub=np.array(upper, dtype=float)),
        )

    def parse_result(result):
        starters = [None] * len(required_positions)
        bench = []
        for var_idx, (kind, cand_idx, slot_idx) in enumerate(variables[:edge_count]):
            if result.x[var_idx] < 0.5:
                continue
            if kind == 'starter':
                starters[slot_idx] = cand_idx
            else:
                bench.append(cand_idx)
        bench.sort(key=lambda idx: (-candidates[idx]['score'],
                                    -candidates[idx]['rating'],
                                    candidates[idx]['player']))
        return starters, bench

    result = run_milp(stage1_coefficients)
    if not result.success or result.x is None:
        return None
    starters, bench = parse_result(result)
    if not objective_only:
        starter_vars = [
            idx for idx, (kind, _cand, _slot) in enumerate(variables[:edge_count])
            if kind == 'starter']
        bench_edge_vars = [
            idx for idx, (kind, _cand, _slot) in enumerate(variables[:edge_count])
            if kind == 'bench']
        xi_score = sum(candidates[i]['score'] for i in starters if i is not None)
        bench_score = sum(candidates[i]['score'] for i in bench)
        tolerance = 1e-7 if sort_mode == 'random' else 1e-6
        extra_rows = [
            ([(idx, 1) for idx in starter_vars],
             sum(i is not None for i in starters),
             sum(i is not None for i in starters)),
            ([(idx, candidates[variables[idx][1]]['score'])
              for idx in starter_vars],
             xi_score - tolerance, xi_score + tolerance),
            ([(idx, 1) for idx in bench_edge_vars], len(bench), len(bench)),
            ([(idx, candidates[variables[idx][1]]['score'])
              for idx in bench_edge_vars],
             bench_score - tolerance, bench_score + tolerance),
        ]
        balanced_result = run_milp(stage2_coefficients, extra_rows)
        if balanced_result.success and balanced_result.x is not None:
            starters, bench = parse_result(balanced_result)

    balance_score, coverage = _candidate_balance(candidates, starters, bench)
    return {
        'starters': starters,
        'bench': bench,
        'missing': sum(1 for cand_idx in starters if cand_idx is None),
        'xi_score': sum(candidates[i]['score'] for i in starters if i is not None),
        'bench_score': sum(candidates[i]['score'] for i in bench),
        'balance_score': balance_score,
        'coverage': coverage,
        'secondary_score': sum(
            candidates[i]['secondary_score'] for i in starters if i is not None),
        'primary_bonus': sum(
            _position_assignment_bonus(
                candidates[cand_idx]['primary'],
                candidates[cand_idx]['secondary'],
                required_positions[slot_idx])
            for slot_idx, cand_idx in enumerate(starters)
            if cand_idx is not None),
        'cf_primary_at_amf': sum(
            1 for slot_idx, cand_idx in enumerate(starters)
            if cand_idx is not None
            and required_positions[slot_idx] == 'AMF'
            and candidates[cand_idx]['primary'] == 'CF'
            and {'SS', 'AMF'} <= candidates[cand_idx]['secondary']),
    }


def _prepare_squad_pool(df, filter_col=None, filter_val=None):
    """Pool preparation shared by every formation of one build.

    Physique metrics, numeric Height/Weight/Age, derived Squad
    eligibility (Full only; Barcelona ticked extras) and maximum
    reachable booster ratings are formation-independent, so
    find_best_formation_for_team prepares them once instead of
    sixteen times.  Returns None for an empty filtered pool.
    """
    pool_df = add_physique_metrics(df.copy())

    def clean_and_to_num(val):
        if pd.isna(val) or str(val).strip() == "":
            return 0.0
        cleaned = re.sub(r'[^\d.]', '', str(val).replace(',', '.'))
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    for column, numeric in (('Height', 'Height_num'), ('Weight', 'Weight_num')):
        pool_df[numeric] = (
            pool_df[column].apply(clean_and_to_num)
            if column in pool_df.columns else 0.0
        )
    pool_df['Age_num'] = (
        pool_df['Age'].apply(clean_and_to_num)
        if 'Age' in pool_df.columns else 99.0
    )
    if 'Secondary Positions' not in pool_df.columns:
        pool_df['Secondary Positions'] = ""
    else:
        pool_df['Secondary Positions'] = (
            pool_df['Secondary Positions'].fillna("").astype(str)
            .str.upper().str.strip()
        )
    # Recompute derived Squad eligibility from stored Full/Partial so a
    # stale session column cannot resurrect unticked Partial/adjacent.
    pool_df['Squad Secondary Positions'] = [
        ', '.join(squad_secondary_positions(row))
        for row in _pool_records(pool_df, _CANDIDATE_COLUMNS)
    ]
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    if pool_df.empty:
        return None
    # Search bound only: maximum reachable booster rating.  The
    # fixed-point loop re-rates every squad at actual depth before
    # comparing or returning it.
    pool_df['_build_rating'] = [
        float(_max_possible_booster_rating(row))
        for row in _pool_records(pool_df, _CANDIDATE_COLUMNS)]
    return pool_df


def auto_build_squad(df, formation_name, sort_mode='rating_desc', filter_col=None, filter_val=None, random_seed=None, designations=None, _prepared_pool=None):
    """Build the objective-maximal XI + bench for one formation.

    Every card is a candidate (no rating-first dedupe); the exact solver
    enforces one card per player. Booster depth depends on the selected
    23, so selection iterates to a fixed point and, if it cycles, keeps
    the best squad encountered rather than the last one.
    """
    pool_df = (_prepared_pool.copy() if _prepared_pool is not None
               else _prepare_squad_pool(df, filter_col, filter_val))
    if pool_df is None or pool_df.empty:
        return []
    required_positions = ALL_FORMATIONS.get(formation_name, [])
    if not required_positions:
        return []
    if validate_squad_designations(
            df, designations, sort_mode=sort_mode, filter_col=filter_col,
            filter_val=filter_val, required_positions=required_positions):
        return []

    rng = random.Random(random_seed)
    pool_df['_random_score'] = [rng.random() for _ in range(len(pool_df))]
    pool_df = pool_df.sort_values(
        ['_build_rating', 'Epic_Priority'], ascending=[False, True]
    ).reset_index(drop=True)

    def player_dict(row, is_starter, slot_idx=None):
        pid = str(row.get('Player ID', '')).strip()
        purl = str(row.get('Player URL', '')).strip()
        if not pid and purl:
            match = re.search(r'(\d{14,})', purl)
            pid = match.group(1) if match else ""
        return {
            "Is_Starter": is_starter,
            "Position": required_positions[slot_idx] if is_starter else row['Position'],
            "Real_Position": row['Position'],
            "Player": row['Player'],
            "Rating": row['Rating'], "Type": row['Player Type'],
            "Image": f"https://pesdb.net/assets/img/card/f{pid}.png" if pid else None,
            "Height": row.get('Height', ''), "Weight": row.get('Weight', ''),
            "Age": row.get('Age', ''),
            "Score": _squad_objective_score(
                row, sort_mode, float(row.get('_build_rating', row['Rating']) or 0)),
            "Data": row.to_dict(),
        }

    def squad_from_solution(candidates, solution):
        squad = []
        used_players = set()
        for slot_idx, cand_idx in enumerate(solution['starters']):
            if cand_idx is None:
                squad.append({
                    "Is_Starter": True,
                    "Position": required_positions[slot_idx],
                    "Player": "---", "Rating": 0, "Type": "N/A",
                    "Score": -9999, "Image": None,
                })
            else:
                cand = candidates[cand_idx]
                used_players.add(cand['player'])
                squad.append(player_dict(
                    pool_df.iloc[cand['row_pos']], True, slot_idx))
        bench_count = 0
        used_nations = {
            str(player.get('Data', {}).get('Nation', '') or '').strip()
            for player in squad if player.get('Player') != '---'
        }
        bench_gk_count = 0
        bench_cb_count = 0
        for cand_idx in solution['bench']:
            cand = candidates[cand_idx]
            used_players.add(cand['player'])
            if cand.get('nation'):
                used_nations.add(cand['nation'])
            bench_gk_count += 1 if cand['primary'] == 'GK' else 0
            bench_cb_count += 1 if cand['primary'] == 'CB' else 0
            squad.append(player_dict(pool_df.iloc[cand['row_pos']], False))
            bench_count += 1
        if bench_count < 12:
            # Strict-fit pool exhausted: fill remaining bench places by
            # objective (standing fallback), still one card per player and
            # never breaking United Nations / bench-cap hard constraints.
            for cand in sorted(
                    candidates,
                    key=lambda c: (-c['score'], -c['rating'], c['player'])):
                if bench_count >= 12:
                    break
                if cand['player'] in used_players:
                    continue
                if sort_mode == 'united_nations' and cand.get('nation') in used_nations:
                    continue
                if cand['primary'] == 'GK' and bench_gk_count >= 1:
                    continue
                if (any(key in sort_mode for key in ('height', 'weight'))
                        and cand['primary'] == 'CB'
                        and bench_cb_count >= (
                            3 if required_positions.count('CB') >= 3 else 2)):
                    continue
                used_players.add(cand['player'])
                if cand.get('nation'):
                    used_nations.add(cand['nation'])
                bench_gk_count += 1 if cand['primary'] == 'GK' else 0
                bench_cb_count += 1 if cand['primary'] == 'CB' else 0
                squad.append(player_dict(pool_df.iloc[cand['row_pos']], False))
                bench_count += 1
        return squad

    def squad_quality(squad):
        starters = [p for p in squad if p.get('Is_Starter')
                    and p.get('Player') != '---']
        bench = [p for p in squad if not p.get('Is_Starter')
                 and p.get('Player') != '---']
        def primary_total(players):
            if sort_mode == 'random':
                return sum(float(p.get('Score', 0) or 0) for p in players)
            return sum(
                _squad_objective_score(
                    p.get('Data', {}), sort_mode, float(p.get('Rating', 0) or 0))
                for p in players
            )
        return (
            -sum(1 for p in squad if p.get('Is_Starter')
                 and p.get('Player') == '---'),
            primary_total(starters),
            primary_total(bench),
            _squad_balance_score(squad),
            sum(float(p.get('Rating', 0) or 0) for p in starters),
            sum(float(p.get('Rating', 0) or 0) for p in bench),
        )

    # Fixed point over actual booster depth.  Iteration 0 may use the
    # peak upper bound already in _build_rating so a synergy squad is
    # discovered; every returned squad is immediately re-rated at its
    # own Nation/Club/League counts and only that exact quality can
    # become best_squad.  Later iterations rate candidates at the
    # previous squad's depths (outside cards +1 on their booster key,
    # see _ratings_at_squad_depths).  United Nations uses the same
    # loop: same-nation depth is 1 there, while Club/League depth is
    # settled by the finished 23.
    best_squad, best_quality = [], None
    seen_signatures = set()
    for _ in range(12):
        if sort_mode == 'united_nations':
            candidates = _united_nations_candidates(
                pool_df, rating_values=pool_df['_build_rating'].to_numpy())
            solution = _solve_united_nations_assignment(
                candidates, required_positions, designations=designations,
                objective_only=True)
            for cand in candidates:
                cand['score'] = cand['rating']
        else:
            candidates = _squad_candidates(pool_df, sort_mode)
            solution = _solve_squad_assignment(
                candidates, required_positions, sort_mode,
                designations=designations, objective_only=True)
        if solution is None:
            break
        squad = squad_from_solution(candidates, solution)
        boosted = apply_squad_national_boosters(squad)
        quality = squad_quality(boosted)
        if best_quality is None or quality > best_quality:
            best_squad, best_quality = [dict(p) for p in boosted], quality
        if sort_mode == 'random':
            break
        signature = tuple(sorted(
            (squad_card_key(p.get('Data', {}) or {}),
             bool(p.get('Is_Starter')), str(p.get('Position', '')))
            for p in boosted if p.get('Player') != '---'
        ))
        if signature in seen_signatures:
            break
        seen_signatures.add(signature)

        refreshed = pd.Series(
            _ratings_at_squad_depths(pool_df, boosted),
            index=pool_df.index, dtype=float)
        if refreshed.equals(pool_df['_build_rating'].astype(float)):
            break
        pool_df['_build_rating'] = refreshed

    if not best_squad:
        return []

    # One balance-stage solve at the best squad's actual booster
    # depths.  Stage 2 fixes XI + bench objective exactly under those
    # ratings; the result is then re-rated at its own depths and kept
    # only if its exact quality (objective first, balance next) beats
    # the objective-only squad, so balance can never sacrifice rating.
    pool_df['_build_rating'] = pd.Series(
        _ratings_at_squad_depths(pool_df, best_squad),
        index=pool_df.index, dtype=float)
    if sort_mode == 'united_nations':
        balanced_candidates = _united_nations_candidates(
            pool_df, rating_values=pool_df['_build_rating'].to_numpy())
        balanced_solution = _solve_united_nations_assignment(
            balanced_candidates, required_positions,
            designations=designations)
        for cand in balanced_candidates:
            cand['score'] = cand['rating']
    else:
        balanced_candidates = _squad_candidates(pool_df, sort_mode)
        balanced_solution = _solve_squad_assignment(
            balanced_candidates, required_positions, sort_mode,
            designations=designations)
    if balanced_solution is not None:
        balanced_squad = apply_squad_national_boosters(
            squad_from_solution(balanced_candidates, balanced_solution))
        balanced_quality = squad_quality(balanced_squad)
        if balanced_quality > best_quality:
            best_squad = [dict(player) for player in balanced_squad]

    return prioritize_strongest_starting_xi(
        best_squad, required_positions, sort_mode=sort_mode,
        designations=designations)


def _preselect_formation_candidates(df, sort_mode, filter_col, filter_val, limit=16, designations=None, return_bounds=False):
    """Rank generated formations by the standing Squad hierarchy.

    Stage 1 exact-solves the XI for every formation at objective
    upper-bound booster ratings (maximum reachable, or minimum for
    rating_asc; final squads are
    re-rated at actual depth).  Every formation tied on completeness
    and XI objective is then screened XI + bench objective-only, so a
    shape cannot be discarded for formation preference or balance
    before its bench total is known.  The leading screened shapes are
    re-solved with the balance stage and re-ranked completeness ->
    XI objective -> bench count/objective -> formation preference ->
    balance.  Preference and balance therefore never trade away XI
    or bench objective.
    """
    pool_df = add_physique_metrics(df.copy())
    if filter_col and filter_val and filter_val != "(All)":
        pool_df = pool_df[pool_df[filter_col].astype(str) == filter_val]
    if pool_df.empty:
        names = list(GENERATED_FORMATION_NAMES[:limit])
        return (names, {}) if return_bounds else names
    pool_df = pool_df.reset_index(drop=True)
    for column, numeric in (('Height', 'Height_num'), ('Weight', 'Weight_num'),
                            ('Age', 'Age_num')):
        pool_df[numeric] = (
            pd.to_numeric(pool_df[column], errors='coerce').fillna(0)
            if column in pool_df.columns else 0.0
        )
    # Derived Squad eligibility once, so every formation's candidate
    # list parses the same column instead of re-deriving familiarity.
    pool_df['Squad Secondary Positions'] = [
        ', '.join(squad_secondary_positions(row))
        for row in _pool_records(pool_df, _CANDIDATE_COLUMNS)]
    max_ratings = np.array([
        float(_max_possible_booster_rating(row))
        for row in _pool_records(pool_df, _CANDIDATE_COLUMNS)], dtype=float)
    # Objective upper-bound ratings: maximum reachable rating for
    # every mode whose score rises with rating; minimum reachable
    # rating for rating_asc, whose score is -rating.
    bound_ratings = (
        np.array([
            float(_min_possible_booster_rating(row))
            for row in _pool_records(pool_df, _CANDIDATE_COLUMNS)],
            dtype=float)
        if sort_mode == 'rating_asc' else max_ratings)

    if sort_mode == 'united_nations':
        candidates = _united_nations_candidates(
            pool_df, rating_values=bound_ratings)

        def solve(formation_name, objective_only, bench_slots=None):
            return _solve_united_nations_assignment(
                candidates, ALL_FORMATIONS[formation_name],
                bench_slots=(0 if objective_only else 12)
                if bench_slots is None else bench_slots,
                designations=designations, objective_only=objective_only)

        def rank_key(item, include_balance):
            formation_name, solution = item
            preference_weight = (
                _formation_preference_weight(ALL_FORMATIONS[formation_name])
                + CF_PRIMARY_AT_AMF_WEIGHT * solution['cf_primary_at_amf'])
            return (
                -solution['missing'], solution['xi_total'],
                len(solution['bench']), solution['bench_total'],
                -preference_weight,
                solution.get('balance_score', 0.0) if include_balance else 0.0,
                solution['primary_bonus'], formation_name)
    else:
        candidates = _squad_candidates(
            pool_df, sort_mode, rating_values=bound_ratings)

        def solve(formation_name, objective_only, bench_slots=None):
            return _solve_squad_assignment(
                candidates, ALL_FORMATIONS[formation_name], sort_mode,
                bench_slots=(0 if objective_only else 12)
                if bench_slots is None else bench_slots,
                designations=designations,
                objective_only=objective_only)

        def rank_key(item, include_balance):
            formation_name, solution = item
            preference_weight = (
                _formation_preference_weight(ALL_FORMATIONS[formation_name])
                + CF_PRIMARY_AT_AMF_WEIGHT * solution['cf_primary_at_amf'])
            return (
                -solution['missing'], solution['xi_score'],
                len(solution['bench']), solution['bench_score'],
                -preference_weight,
                solution.get('balance_score', 0.0) if include_balance else 0.0,
                solution['secondary_score'], solution['primary_bonus'],
                formation_name)

    ranked = []
    for formation_name in GENERATED_FORMATION_NAMES:
        solution = solve(formation_name, objective_only=True)
        if solution is not None:
            ranked.append((formation_name, solution))
    ranked.sort(key=lambda item: rank_key(item, include_balance=False),
                reverse=True)
    if not ranked:
        return ([], {}) if return_bounds else []
    # Only completeness + XI objective define the tied tier.  Screen
    # every tied shape with an objective-only XI + bench solve before
    # preference/balance can eliminate it (POTW can tie far more than
    # 32 shapes on XI objective alone).
    best_tier = rank_key(ranked[0], include_balance=False)[:2]
    tied = [
        item for item in ranked
        if rank_key(item, include_balance=False)[:2] == best_tier
    ]
    screened = []
    for formation_name, _solution in tied:
        solution = solve(formation_name, objective_only=True, bench_slots=12)
        if solution is not None:
            screened.append((formation_name, solution))
    screened.sort(key=lambda item: rank_key(item, include_balance=False),
                  reverse=True)
    # Balance-solve the leading screened shapes.  Keep at least the
    # old 32-shape working set, and never cut through a group tied on
    # XI + bench + preference: balance is the next tier, so any member
    # of that group could still enter the returned limit.
    balance_cutoff = min(len(screened), max(limit, 32))
    if screened and balance_cutoff < len(screened):
        cutoff_tier = rank_key(
            screened[balance_cutoff - 1], include_balance=False)[:5]
        while (balance_cutoff < len(screened)
               and rank_key(screened[balance_cutoff],
                            include_balance=False)[:5] == cutoff_tier):
            balance_cutoff += 1
    shortlisted = []
    for formation_name, _solution in screened[:balance_cutoff]:
        solution = solve(formation_name, objective_only=False)
        if solution is not None:
            shortlisted.append((formation_name, solution))
    shortlisted.sort(key=lambda item: rank_key(item, include_balance=True),
                     reverse=True)
    ordered_names = [name for name, _solution in shortlisted]
    ordered_names.extend(
        name for name, _solution in ranked if name not in ordered_names)
    ordered_names = ordered_names[:limit]
    if not return_bounds:
        return ordered_names
    # Lexicographic upper bounds for find_best_formation_for_team's
    # exact key, in the same component order: preselect missing is
    # the exact minimum, its XI objective is solved at maximum
    # reachable booster ratings, a screened shape's bench objective
    # is the exact maximum bench objective among squads attaining
    # that XI bound (other shapes use the best unconstrained bench
    # subset), preference weight can only grow by the
    # CF-primary-at-AMF term, and balance is capped by its weight
    # tables.  A formation whose bound tuple cannot beat the
    # incumbent key therefore cannot win, so skipping its auto-build
    # is exact.
    balance_ub = (
        sum(sum(weights) for weights in BALANCE_COVERAGE_WEIGHTS.values())
        * (1.0 + BALANCE_PRIMARY_FACTOR)
        + sum(sum(weights)
              for weights in BALANCE_BENCH_DEFENSIVE_WEIGHTS.values()))
    bench_scores = sorted(
        (float(cand.get('rating' if sort_mode == 'united_nations'
                        else 'score', 0) or 0) for cand in candidates),
        reverse=True)
    bench_ub = sum(score for score in bench_scores[:12] if score > 0)
    xi_rating_ub = sum(
        float(value) for value in sorted(max_ratings, reverse=True)[:11]
        if value > 0)
    solution_by_name = dict(ranked)
    screened_by_name = dict(screened)
    bounds = {}
    for formation_name in ordered_names:
        solution = solution_by_name[formation_name]
        xi_ub = float(solution.get(
            'xi_total' if sort_mode == 'united_nations' else 'xi_score', 0))
        screened_solution = screened_by_name.get(formation_name)
        if screened_solution is None:
            formation_bench_ub = bench_ub
        else:
            formation_bench_ub = float(screened_solution.get(
                'bench_total' if sort_mode == 'united_nations'
                else 'bench_score', 0))
        bounds[formation_name] = (
            -solution['missing'],
            xi_ub,
            12,
            formation_bench_ub,
            -_formation_preference_weight(ALL_FORMATIONS[formation_name]),
            balance_ub,
            xi_rating_ub,
            11 * 100 + 23 if sort_mode == 'rating_desc' else 0,
            11,
        )
    return ordered_names, bounds


def find_best_formation_for_team(df, sort_mode, filter_col, filter_val, designations=None):
    """Choose a formation by the standing Squad hierarchy.

    Order: completeness -> XI objective -> bench count/objective ->
    formation preference -> capped team balance -> rating/Barcelona/
    natural-position tie-breaks.  Preference and balance therefore
    decide only between formations whose XI and bench objectives are
    already equal; neither can trade away squad objective.
    """
    best_key = None
    best_squad = []
    best_formation_name = ""

    formation_names, formation_bounds = _preselect_formation_candidates(
        df, sort_mode, filter_col, filter_val, designations=designations,
        return_bounds=True)
    prepared_pool = _prepare_squad_pool(df, filter_col, filter_val)
    for form_name in formation_names:
        # Exact pruning: the bound tuple upper-bounds this formation's
        # final key component by component (see preselect), and an
        # equal key would keep the earlier incumbent anyway.
        if (best_key is not None
                and formation_bounds.get(form_name) is not None
                and formation_bounds[form_name] <= best_key):
            continue
        squad = auto_build_squad(
            df, form_name, sort_mode, filter_col, filter_val,
            designations=designations, _prepared_pool=prepared_pool)
        starters = [p for p in squad if p.get('Is_Starter', False)]
        valid_starters = [p for p in starters if p['Player'] != "---"]
        bench = [p for p in squad if not p.get('Is_Starter', False)
                 and p['Player'] != "---"]
        missing_count = 11 - len(valid_starters)
        final_ratings = {
            id(player): rating
            for player, rating in _calculate_squad_final_ratings(squad)
        }

        def objective_total(players):
            return sum(
                _squad_objective_score(
                    p.get('Data', {}), sort_mode,
                    float(final_ratings.get(id(p), p.get('Rating', 0)) or 0))
                for p in players
            )

        preference_weight = (
            _formation_preference_weight(ALL_FORMATIONS.get(form_name, []))
            + _cf_primary_at_amf_weight(valid_starters)
        )
        main_pos_count = sum(
            1 for p in valid_starters
            if str(p.get('Position', '')).strip().upper()
            == str(p.get('Real_Position', '')).strip().upper()
        )
        barca_starters = sum(
            1 for p in valid_starters
            if str(p.get('Data', {}).get('Club', '')) == 'FC Barcelona'
        )
        barca_total = sum(
            1 for p in squad
            if p.get('Player') != '---'
            and str(p.get('Data', {}).get('Club', '')) == 'FC Barcelona'
        )
        key = (
            -missing_count,
            objective_total(valid_starters),
            len(bench),
            objective_total(bench),
            -preference_weight,
            _squad_balance_score(squad),
            sum(float(final_ratings.get(id(p), 0) or 0) for p in valid_starters),
            barca_starters * 100 + barca_total
            if sort_mode == 'rating_desc' else 0,
            main_pos_count,
        )
        if best_key is None or key > best_key:
            best_key = key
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

    # Display is exact-depth even if a cached squad predates this fix.
    apply_squad_national_boosters(squad_list)
    if second_half_by_slot:
        for _player in second_half_by_slot.values():
            _match = next(
                (p for p in squad_list
                 if squad_card_key(p.get('Data', {}) or {})
                 == squad_card_key(_player.get('Data', {}) or {})),
                None)
            if _match is not None:
                _player['Rating'] = _match.get('Rating', _player.get('Rating', 0))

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
    elif sort_mode.rsplit('_', 1)[0] in PHYSIQUE_SORT_MODES:
        highlight_type = PHYSIQUE_SORT_MODES[sort_mode.rsplit('_', 1)[0]]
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

    # --- 4. HTML GENERATOR ---
    def create_card_html(p, top=None, left=None, is_sub=False, flip_player=None, face_only=False, weak_badge=False, flip_weak_badge=False, weak_usage=False, flip_weak_usage=False, flip_dy_px=0, mobile_top=None, mobile_left=None, flip_dy_mobile_px=0):
        full_name = p['Player'].strip()
        name_parts = full_name.split()
        display_name = name_parts[-1].upper() if len(name_parts) > 1 else full_name.upper()
        if len(display_name) > 9: display_name = display_name[:8] + "."

        pos = p['Position']
        img = p['Image'] if p['Image'] else "https://pesdb.net/assets/img/card/f0.png"

        data = p.get('Data', {})
        base_rating = int(data.get('Rating', p['Rating']) or p['Rating'])
        booster_type = _booster_depth_type(data)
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
            u = _weak_foot_value(d.get('Weak Foot Usage', ''))
            a = _weak_foot_value(d.get('Weak Foot Accuracy', ''))
            val_display = f"🦶{u} | 🎯{a}"
            metric_label = ''
        elif highlight_type == 'Nation':
            raw = get_data_value('Nation')
            val_display = str(raw)[:3].upper() if raw not in [None, ''] else ''
            metric_label = 'Nation'
        elif highlight_type == 'Rating':
            raw = get_data_value('Rating')
            val_display = str(int(raw or p.get('Rating', 0)))
        elif highlight_type in PHYSIQUE_METRICS:
            raw = get_data_value(highlight_type)
            try:
                val_display = f"{float(raw):.1f} cm"
            except (TypeError, ValueError):
                val_display = ''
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
            # swaps them in at phone widths (see _mobile_pitch_layout).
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
        _show_weak_badge = bool(weak_badge) and not is_sub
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
            _wf_acc = _weak_foot_value(data.get('Weak Foot Accuracy', '')) if str(data.get('Weak Foot Accuracy', '')).strip() else '-'
            _wf_usage = _weak_foot_value(data.get('Weak Foot Usage', '')) if str(data.get('Weak Foot Usage', '')).strip() else '-'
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
    def _same_foot_pair(_players):
        _feet = [str((_pl.get('Data', {}) or {}).get('Foot', '')).strip().lower() for _pl in _players]
        return len(_feet) == 2 and _feet[0] and _feet[0] == _feet[1] and ('left' in _feet[0] or 'right' in _feet[0])

    def _weak_score(player):
        text = str((player.get('Data', {}) or {}).get('Weak Foot Accuracy', '')).strip()
        return _weak_foot_value(text) if text else 2
    def _usage_score(player):
        text = str((player.get('Data', {}) or {}).get('Weak Foot Usage', '')).strip()
        return _weak_foot_value(text) if text else 1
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
                    _positions = _squad_eligible_positions(_data)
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
            _positions = _squad_eligible_positions(_data)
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
        .pitch.all-flipped .flip-card { z-index: 100 !important; transform: translate(-50%, calc(-50% + var(--flip-dy, 0px))); }
        .pitch.all-flipped .flip-inner { transform: rotateY(180deg); }
        .pitch.all-flipped .flip-front { opacity: 0; }
        .pitch.all-flipped .flip-back { opacity: 1; }
        .flip-inner { position: relative; width: 100%; height: 100%; transition: transform 0.38s ease-out; transform-style: preserve-3d; }
        .flip-face { position: absolute; top: 0; left: 0; width: 100%; height: 100%; border-radius: 6px; overflow: hidden; backface-visibility: hidden; -webkit-backface-visibility: hidden; transition: opacity 0s linear 0.19s; }
        .flip-front { opacity: 1; }
        .flip-back { transform: rotateY(180deg); opacity: 0; }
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

def apply_squad_national_boosters(squad):
    """Set pitch-card ratings from actual depth inside the built 23."""
    nation_depth, club_depth, league_depth = _calculate_squad_depths(squad)
    for player in squad:
        if player.get('Player') and player['Player'] != '---':
            player['Rating'] = _get_player_boosted_rating(
                player, nation_depth, club_depth, league_depth)
    return squad

