# -*- coding: utf-8 -*-
"""ef_calculator — split verbatim from app.py (2026-12-26 refactor).
Code moved without behavior/UI/rules changes; see app.py for entry point.
"""
import math
import re

import streamlit as st
from bs4 import BeautifulSoup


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


