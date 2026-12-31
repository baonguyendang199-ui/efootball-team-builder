# -*- coding: utf-8 -*-
"""ef_verdict — split verbatim from app.py (2026-12-26 refactor).
Code moved without behavior/UI/rules changes; see app.py for entry point.
"""
import json
import math
import re
import unicodedata

import pandas as pd

from ef_data import (
    _booster_tier_rating,
    _exact_peak_rating,
    _is_peak_booster_card,
    _is_total_package,
    _normalize_booster_type,
    _parse_bool,
    _peak_booster_rating,
    apply_club_league_booster,
    apply_national_booster,
    calculate_top23_count,
    target_clubs,
    target_leagues,
    target_nations,
)
from ef_calculator import _CALC_POS_INDEX, _CALC_STAT_COEF
from ef_skills import (
    normalize_player_type,
)

# Marker for Streamlit stale-module guard in app.py.
OTHER_VERSION_DUPLICATE_LOGIC = True
EXACT_ID_DUPLICATE_LOGIC = True
EXACT_PEAK_LOGIC = True
DUPLICATE_REASON_LOGIC = True
BASE_FIRST_DUPLICATE_LOGIC = True
UPGRADE_POOL_LOGIC = True
TARGET_EFFECTIVE_DUPLICATE_LOGIC = True
BOOSTER_CERTAINTY_DUPLICATE_LOGIC = True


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
    # Booster certainty decides the comparison key per target pool:
    # squad-link peak is guaranteed when that target squad activates
    # it, so it is the first key.  Normal POTW peak depends on form,
    # so base rating is first and peak only breaks a base tie.
    # Key = (guaranteed target rating, base, peak), where guaranteed
    # is squad-link peak in its activating pool and base otherwise.
    # Enzo 101/peak101 therefore replaces owned POTW 100/peak102;
    # Odegaard 101/peak103 replaces 101/peak102; Ronaldo 101 does
    # not replace owned squad-link 100/peak102 in Portugal.
    _peak_rating = int(_info.get('Auto Max Peak Rating', 0) or 0)
    if _peak_rating and rating_override is None:
        _dup_peak = _peak_rating
    elif _type == 'POTW' and not _info.get('Squad Link'):
        _dup_peak = int(_info.get('POTW Peak Rating', 0) or 0) if rating_override is None else 0
        if not _dup_peak:
            _dup_peak = _rating + 1  # estimate when Auto Max unavailable
    else:
        _dup_peak = _rating
    _candidate_booster_type = _normalize_booster_type(
        _info.get('Booster Type', 'None'))
    if _info.get('Total Package'):
        _candidate_booster_type = 'League'
    elif _info.get('Squad Link') and _candidate_booster_type == 'None':
        _candidate_booster_type = 'National'
    if _candidate_booster_type == 'National':
        _candidate_booster_type = 'Nation'
    def _candidate_target(_label, _base=None, _peak=None):
        # Guaranteed rating in this pool.  POTW form peak is not
        # guaranteed, so it deliberately does not enter here.
        _base = _rating if _base is None else _base
        _peak = _dup_peak if _peak is None else _peak
        if (_peak_rating and rating_override is None
                and _candidate_booster_type == _label):
            return _peak
        return _base
    def _candidate_tuple(_label, _delta=0):
        return (_candidate_target(_label, _rating + _delta,
                                  _dup_peak + _delta),
                _rating + _delta, _dup_peak + _delta)
    _target_pool_specs = [
        ('Club', 'Club', _club, target_clubs),
        ('Nation', 'Nation', _nation, target_nations),
        ('League', 'League', _league, target_leagues),
    ]
    _pool_rating = max(
        [_candidate_target(_label) for _label, _col, _val, _targets
         in _target_pool_specs if _val and _val in _targets] or [_rating])
    def _owned_peak(_row):
        return _owned_dup_peak(_row)
    def _row_base(_row):
        try:
            return int(float(_row.get('Rating', 0) or 0))
        except (TypeError, ValueError):
            return 0
    def _owned_booster_type(_row):
        if _is_total_package(_row):
            return 'League'
        _bt = _normalize_booster_type(_row.get('Booster Type', 'None'))
        if _bt == 'None' and _is_peak_booster_card(_row):
            return 'Nation'
        return 'Nation' if _bt == 'National' else _bt
    def _owned_target(_row, _label):
        # Guaranteed rating in this pool: squad-link peak where the
        # booster activates; POTW form peak is not guaranteed.
        _base = _row_base(_row)
        _peak = _owned_peak(_row)
        _squad_link = _is_peak_booster_card(_row)
        if _squad_link:
            return _peak if _owned_booster_type(_row) == _label else _base
        if _owned_booster_type(_row) == _label:
            _eff_col = {'Club': 'Effective_Club_Rating',
                        'Nation': 'Effective_Nation_Rating',
                        'League': 'Effective_League_Rating'}[_label]
            try:
                _eff = int(float(_row.get(_eff_col, _base) or _base))
            except (TypeError, ValueError):
                _eff = _base
            return max(_base, _eff)
        return _base
    def _owned_tuple(_row, _label):
        return (_owned_target(_row, _label), _row_base(_row),
                _owned_peak(_row))
    def _exact_best(_exact):
        # Reference version only: highest peak, then base.  Pool
        # decisions use _pool_contrib's target-effective tuple.
        _best = None
        for _, _row in _exact.iterrows():
            _t = (_row_base(_row), _owned_peak(_row))
            if _best is None or (_t[1], _t[0]) > (_best[0][1], _best[0][0]):
                _best = (_t, _row)
        return _best
    def _tuple_gain(_cand, _owned):
        for _c, _o in zip(_cand, _owned):
            if _c != _o:
                return _c - _o
        return 0
    def _norm_name(_n):
        _n = unicodedata.normalize('NFKD', str(_n))
        _n = ''.join(_c for _c in _n if not unicodedata.combining(_c))
        return re.sub(r'[^a-z0-9 ]', '', _n.lower()).strip()
    # Same person is identified primarily by PESDB Other-version IDs
    # scraped from the candidate page, intersected with owned Player IDs.
    # This catches e.g. Miami POTW Messi vs owned Epic Barcelona Messi,
    # which the old exact Club+Nation+League gate missed.  Exact-name
    # matching remains only as fallback for eFHUB/manual candidates.
    _other_ids = _info.get('Other Version IDs') or _info.get('otherVersionIds') or []
    if isinstance(_other_ids, str):
        _other_ids = re.findall(r'\d+', _other_ids)
    _candidate_ids = {str(_x).strip() for _x in _other_ids if str(_x).strip()}
    _own_ids = set()
    for _own_id in (_info.get('Player_ID'), _info.get('Player ID')):
        if _own_id:
            _own_ids.add(str(_own_id).strip())
    _url_id = re.search(r'-(\d+)(?:[?#].*)?$', str(_url or ''))
    if _url_id:
        _own_ids.add(_url_id.group(1))
    _candidate_ids |= _own_ids
    if 'Player ID' in df.columns:
        _id_match = df['Player ID'].astype(str).str.strip().isin(_candidate_ids)
    else:
        _id_match = pd.Series(False, index=df.index)
    _name_match = df['Player'].astype(str).map(_norm_name) == _norm_name(_info.get('Player', ''))
    _same_person = df[_id_match | _name_match].copy()
    _same_person_idx = set(_same_person.index)
    _owned_version_ids = sorted(
        set(_same_person['Player ID'].astype(str).str.strip()) & _candidate_ids
    ) if 'Player ID' in _same_person.columns else []
    _exact_owned = df[df['Player ID'].astype(str).str.strip().isin(_own_ids)] \
        if ('Player ID' in df.columns and _own_ids) else df.iloc[0:0]
    if not _exact_owned.empty:
        # Exact Player ID already owned: always skip, regardless of
        # rating/peak arithmetic.  This is the Bruno case: candidate
        # and owned card were the same POTW, but candidate peak was
        # computed exactly (103) while owned peak was estimated
        # base+1 (102), so the pair comparison looked like an upgrade.
        _exact_row = _exact_owned.iloc[0]
        _exact_id = str(_exact_row.get('Player ID', '')).strip()
        _exact_rating = int(float(_exact_row.get('Rating', 0) or 0))
        _exact_peak = _owned_dup_peak(_exact_row)
        _exact_reason = (
            f"⛔ Đã có đúng thẻ này trong kho (cùng Player ID {_exact_id}): "
            f"{_exact_row.get('Player', _info.get('Player', ''))} {_exact_rating} "
            f"(peak {_exact_peak}, {_exact_row.get('Club', '')}) — bỏ qua, không lấy trùng")
        return {
            'Player': _info['Player'], 'URL': _url, 'Rating': _rating,
            'Precise': _info.get('Auto Max Precise'),
            'DefaultPlus': _default_plus, 'Position': _pos,
            'Club': _club, 'Nation': _nation, 'League': _league,
            'Type': _type, 'Form': str(_info.get('Form', '')),
            'Score': 0, 'Verdict': '⏭️ Bỏ qua',
            'Reasons': [_exact_reason], 'Enters': [], 'Completes': [],
            'Enters3': [], 'Dup3': True, 'BestSame': _exact_rating,
            'BestSamePeak': _exact_peak, 'DupPeak': _dup_peak,
            'Reasons3': [_exact_reason], 'Why4': _exact_reason,
            'Why3': _exact_reason, 'Enters5': [], 'Dup5': True,
            'Why5': _exact_reason,
            'BuildCode': _info.get('Diamond Build Code', ''),
            'BuildGroups': _info.get('Auto Max Build', ''),
            'Boosters': _info.get('Diamond Boosters', ''),
            'Stats90': _info.get('Diamond Stats90'), 'Stats80': _info.get('Diamond Stats80'),
            'OtherVersionIDs': sorted(_candidate_ids),
            'OwnedVersionIDs': _owned_version_ids,
            'SuppressedPools': [], 'ExactOwnedID': _exact_id,
            'DuplicateReason': _exact_reason, 'IsUpgrade': True,
            'OwnedVersionName': str(_exact_row.get('Player', '')),
            'CreditedPools': [], 'RetainedPools': [], 'ServedPools': [],
        }
    def _pool_contrib(_label, _col, _val):
        """Best owned same-person card in a pool by (target, base).

        Returns ((base, peak, target), row).  The contributor is read
        from _df_eff so booster-tier effective ratings are available.
        """
        if _same_person.empty:
            return None
        _contrib = _df_eff[_df_eff.index.isin(_same_person_idx)
                           & (_df_eff[_col].astype(str) == str(_val))]
        _best = None
        for _, _row in _contrib.iterrows():
            _vals = (_row_base(_row), _owned_peak(_row),
                     _owned_target(_row, _label))
            if _best is None or (_vals[2], _vals[0], _vals[1]) > (_best[0][2], _best[0][0], _best[0][1]):
                _best = (_vals, _row)
        return _best
    def _pool_blocker(_label, _col, _val, _delta=0):
        """Pool earns no credit when owned (target, base) >= candidate."""
        _best = _pool_contrib(_label, _col, _val)
        if not _best:
            return None
        _owned_tuple_value = (_best[0][2], _best[0][0], _best[0][1])
        return _best if _owned_tuple_value >= _candidate_tuple(_label, _delta) else None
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
    _same = _same_person
    if not _same.empty:
        # Cùng một người được nhận diện bằng Other-version IDs (fallback
        # tên). Bản khác đội chỉ được điểm ở pool mục tiêu mà bản đã có
        # chưa đóng góp; pool đã có bản bằng/tốt hơn bị chặn ở dưới.
        _exact = _same[(_same['Club'].astype(str) == str(_club))
                       & (_same['Nation'].astype(str) == str(_nation))
                       & (_same['League'].astype(str) == str(_league))]
        if not _exact.empty:
            (_old_best, _old_peak), _old_row = _exact_best(_exact)
            _target_gains = []
            for _label, _col, _val, _targets in _target_pool_specs:
                if not _val or _val not in _targets:
                    continue
                _contrib = _pool_contrib(_label, _col, _val)
                if _contrib:
                    _target_gains.append(_tuple_gain(
                        _candidate_tuple(_label),
                        (_contrib[0][2], _contrib[0][0], _contrib[0][1])))
            _gain = max(_target_gains or [0])
            if _gain > 0:
                _score += min(_gain, 5)
                _reasons.append(f"Đã có bản {_old_best} (peak {_old_peak}) cùng Club/Nation/League, thẻ này {_rating} peak {_dup_peak} — xét độ chắc booster cao hơn +{_gain}, vẫn nên lấy")
            # No global exact-triple block: each target pool below is
            # suppressed only when its owned target-effective tuple is
            # equal/better.  A stronger target in one pool can credit.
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
    _suppressed_pools = []
    _credited_pools = []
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
        _cand_target = _candidate_target(_label)
        _blocker = _pool_blocker(_label, _col, _val)
        _contrib = _pool_contrib(_label, _col, _val)
        if _blocker:
            (_block_base, _block_peak, _block_target), _block_row = _blocker
            _suppressed_pools.append(f"{_label} {_val}")
            _reasons.append(
                f"⛔ {_label} {_val}: kho đã có bản cùng cầu thủ "
                f"{_block_row.get('Player', _info['Player'])} {_block_base} "
                f"(peak {_block_peak}, rating chắc chắn ở target {_block_target}, {_block_row.get('Club', '')}) đóng góp cho pool này, "
                f"bằng/tốt hơn thẻ này {_rating} (peak {_dup_peak}, rating chắc chắn ở target {_cand_target}) — pool này không được điểm")
            continue
        _pool = _df_eff[_df_eff[_col].astype(str) == str(_val)].copy()
        _pool['_r'] = [_owned_target(_row, _label) for _, _row in _pool.iterrows()]
        _pool = _pool.sort_values('_r', ascending=False).drop_duplicates(subset=['Player'], keep='first')
        _pool_others = _pool[~_pool.index.isin(_same_person_idx)]
        _ratings = sorted(_pool_others['_r'].astype(int).tolist(), reverse=True)
        _pool_others['_tc'] = (
            _pool_others['Club'].astype(str).isin(target_clubs).astype(int)
            + _pool_others['Nation'].astype(str).isin(target_nations).astype(int)
            + _pool_others['League'].astype(str).isin(target_leagues).astype(int)
            + (_pool_others['Club'].astype(str) == 'FC Barcelona').astype(int))
        _rank = int(((_pool_others['_r'] > _cand_target)
                     | ((_pool_others['_r'] == _cand_target) & ((_pool_others['Epic_Priority'] < _cand_epic)
                        | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] > _cand_tc))
                        | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] == _cand_tc) & (_pool_others['_tc'] > _cand_tc))))).sum()) + 1
        _threshold = _ratings[22] if len(_ratings) >= 23 else (min(_ratings) if _ratings else 0)
        if _rank <= 23:
            _pool_count = int(_pool_others['Player'].astype(str).str.lower().nunique())
            if _contrib:
                # Same person already in this pool: candidate replaces
                # the owned version, it is NOT a new distinct player.
                # No completion/progress points; squad gain is only
                # the peak upgrade when owned was already Top-23, or
                # entry gain over threshold when owned was outside.
                (_cb, _cp, _ct), _crow = _contrib
                _owned_rank = int((_pool_others['_r'] > _ct).sum()) + 1
                _gain = (_tuple_gain(_candidate_tuple(_label), (_ct, _cb, _cp))
                         if _owned_rank <= 23 else max(0, _cand_target - _threshold))
                _completion_pts = 0
            else:
                _gain = max(0, _cand_target - _threshold) if len(_ratings) >= 23 else _cand_target - _threshold
                _completion_pts = {22: 30, 21: 12, 20: 9, 19: 6, 18: 3}.get(_pool_count, 0)
            _pts = _base + min(max(_gain, 0), 10) * 2 + (10 if _rank <= 11 else 0)
            _pts += _completion_pts
            _squad_points += _pts
            _enter_text = f"{_label} {_val} (hạng {_rank}/23)"
            if not _contrib and _pool_count == 22:
                _enter_text += " · 🏁 đủ 23/23"
                _completes.append(f"{_label} {_val}")
            elif not _contrib and _pool_count < 22:
                _enter_text += f" · squad {_pool_count + 1}/23"
            _enters.append(_enter_text)
            _credited_pools.append((_label, _val, bool(_contrib)))
            _best_rank = min(_best_rank, _rank)
            _max_gain = max(_max_gain, _gain)
            if _contrib:
                _reasons.append(f"🎯 Top 23 {_label} {_val}: hạng {_rank}, rating chắc chắn ở target bản cũ {_ct} ({_cb} peak {_cp}) → bản này {_cand_target} ({_rating} peak {_dup_peak}), nâng squad +{_gain} (+{_pts} điểm)")
            else:
                _reasons.append(f"🎯 Chen được vào Top 23 {_label} {_val}: hạng {_rank}, ngưỡng người thứ 23 hiện tại là {_threshold}, nâng squad +{_gain} (+{_pts} điểm)")
            if not _contrib and _pool_count == 22:
                _reasons.append(f"🏁 Lấy thẻ này là đủ build squad 23/23 {_label} {_val} (hiện có 22 cầu thủ) (+30 điểm hoàn thiện)")
            elif _completion_pts:
                _reasons.append(f"Squad {_label} {_val} hiện có {_pool_count} cầu thủ, lấy thẻ này lên {_pool_count + 1}/23 (+{_completion_pts} điểm tiến độ)")
        else:
            _tie_above = int(((_pool_others['_r'] == _cand_target) & ((_pool_others['Epic_Priority'] < _cand_epic) | (_pool_others['Top23_Count'] > _cand_tc) | (_pool_others['_tc'] > _cand_tc))).sum())
            _fail4.append((_rank, _label, _val, _threshold, _tie_above))
            _reasons.append(f"Không chen được vào Top 23 {_label} {_val}: sẽ đứng hạng {_rank}, ngưỡng Top 23 hiện tại là {_threshold}")
    # Điểm cuối: giá trị squad là chính, rating/bonus phụ chỉ là phần nhỏ
    _score = _squad_points + (_score - _rating) + max(0, _pool_rating - 95)
    # Check trùng theo từng pool ở trên: pool nào đã có bản cùng người
    # (Other-version ID) bằng/tốt hơn đóng góp thì pool đó không được
    # điểm; pool mục tiêu khác chưa được bản cũ đóng góp vẫn xét bình
    # thường. Trùng đúng Club+Nation+League bằng/tốt hơn vẫn chặn hẳn.
    _same = _same_person.copy()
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
    _dup_better = False
    if _best_same is not None and _enters:
        _reasons.append(f"Đã có bản {_best_same} (peak {_best_same_peak}) cùng Club/Nation/League, thẻ này {_rating} peak {_dup_peak} — xét theo target từng pool ở trên")
    elif _best_any is not None:
        _reasons.append(f"Kho đã có phiên bản khác của cùng cầu thủ (tốt nhất {_best_any}) — chỉ xét điểm ở pool mục tiêu mà target bản này cao hơn bản cũ, hoặc pool bản cũ chưa phục vụ")
    if _suppressed_pools and not _enters:
        _dup_better = True
        _score = min(_score, 0)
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
        if _pool_blocker(_label, _col, _val, _delta=-1):
            _reasons3.append(f"⛔ {_label} {_val}: bản cùng cầu thủ trong kho đã đóng góp bằng/tốt hơn — pool này không được điểm")
            continue
        _pool = _df_eff[_df_eff[_col].astype(str) == str(_val)].copy()
        _pool['_r'] = [_owned_target(_row, _label) for _, _row in _pool.iterrows()]
        _pool = _pool.sort_values('_r', ascending=False).drop_duplicates(subset=['Player'], keep='first')
        _cand_target3 = _candidate_tuple(_label, -1)[0]
        _pool_others = _pool[~_pool.index.isin(_same_person_idx)]
        _ratings3 = sorted(_pool_others['_r'].astype(int).tolist(), reverse=True)
        _pool_others['_tc'] = (
            _pool_others['Club'].astype(str).isin(target_clubs).astype(int)
            + _pool_others['Nation'].astype(str).isin(target_nations).astype(int)
            + _pool_others['League'].astype(str).isin(target_leagues).astype(int)
            + (_pool_others['Club'].astype(str) == 'FC Barcelona').astype(int))
        _rank3 = int(((_pool_others['_r'] > _cand_target3)
                      | ((_pool_others['_r'] == _cand_target3) & ((_pool_others['Epic_Priority'] < _cand_epic)
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] > _cand_tc))
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] == _cand_tc) & (_pool_others['_tc'] > _cand_tc))))).sum()) + 1
        if _rank3 <= 23:
            _enters3.append(f"{_label} {_val} (hạng {_rank3}/23)")
            _reasons3.append(f"🎯 Chen được vào Top 23 {_label} {_val}: hạng {_rank3}")
        else:
            _thr3 = _ratings3[22] if len(_ratings3) >= 23 else (min(_ratings3) if _ratings3 else 0)
            _tie_above3 = int(((_pool_others['_r'] == _cand_target3) & ((_pool_others['Epic_Priority'] < _cand_epic) | (_pool_others['Top23_Count'] > _cand_tc) | (_pool_others['_tc'] > _cand_tc))).sum())
            _fail3.append((_rank3, _label, _val, _thr3, _tie_above3))
            _reasons3.append(f"Không chen được vào Top 23 {_label} {_val}: sẽ đứng hạng {_rank3}, ngưỡng Top 23 hiện tại là {_thr3}")
    _scenario_pools = [(_label, _col, _val) for _label, _col, _val, _targets in _target_pool_specs if _val and _val in _targets]
    _dup3 = bool(_same_person_idx and _scenario_pools and all(
        _pool_blocker(_label, _col, _val, _delta=-1)
        for _label, _col, _val in _scenario_pools))
    if _dup3:
        _reasons3.append(f"⛔ Không lấy — đã có bản {_best_same} trong kho, chỉ số không đổi so với bản trong kho" if _best_same == _rating3 else f"⛔ Trùng với bản {_best_same} đã có trong kho (thẻ này {_rating3}) — loại, không lấy")
    elif _best_same is not None:
        _reasons3.append(f"Đã có bản {_best_same} trong kho, thẻ này {_rating3} (peak {_dup_peak - 1}) hơn bản cũ ở target" if _rating3 == _best_same else f"Đã có bản {_best_same} trong kho, thẻ này {_rating3} xét target từng pool")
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
        if _pool_blocker(_label, _col, _val, _delta=1):
            _reasons5.append(f"⛔ {_label} {_val}: bản cùng cầu thủ trong kho đã đóng góp bằng/tốt hơn — pool này không được điểm")
            continue
        _pool = _df_eff[_df_eff[_col].astype(str) == str(_val)].copy()
        _pool['_r'] = [_owned_target(_row, _label) for _, _row in _pool.iterrows()]
        _pool = _pool.sort_values('_r', ascending=False).drop_duplicates(subset=['Player'], keep='first')
        _cand_target5 = _candidate_tuple(_label, 1)[0]
        _pool_others = _pool[~_pool.index.isin(_same_person_idx)]
        _ratings5 = sorted(_pool_others['_r'].astype(int).tolist(), reverse=True)
        _pool_others['_tc'] = (
            _pool_others['Club'].astype(str).isin(target_clubs).astype(int)
            + _pool_others['Nation'].astype(str).isin(target_nations).astype(int)
            + _pool_others['League'].astype(str).isin(target_leagues).astype(int)
            + (_pool_others['Club'].astype(str) == 'FC Barcelona').astype(int))
        _rank5 = int(((_pool_others['_r'] > _cand_target5)
                      | ((_pool_others['_r'] == _cand_target5) & ((_pool_others['Epic_Priority'] < _cand_epic)
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] > _cand_tc))
                         | ((_pool_others['Epic_Priority'] == _cand_epic) & (_pool_others['Top23_Count'] == _cand_tc) & (_pool_others['_tc'] > _cand_tc))))).sum()) + 1
        if _rank5 <= 23:
            _enters5.append(f"{_label} {_val} (hạng {_rank5}/23)")
            _reasons5.append(f"🎯 Chen được vào Top 23 {_label} {_val}: hạng {_rank5}")
        else:
            _thr5 = _ratings5[22] if len(_ratings5) >= 23 else (min(_ratings5) if _ratings5 else 0)
            _tie_above5 = int(((_pool_others['_r'] == _cand_target5) & ((_pool_others['Epic_Priority'] < _cand_epic) | (_pool_others['Top23_Count'] > _cand_tc) | (_pool_others['_tc'] > _cand_tc))).sum())
            _fail5.append((_rank5, _label, _val, _thr5, _tie_above5))
            _reasons5.append(f"Không chen được vào Top 23 {_label} {_val}: sẽ đứng hạng {_rank5}, ngưỡng Top 23 hiện tại là {_thr5}")
    _dup5 = bool(_same_person_idx and _scenario_pools and all(
        _pool_blocker(_label, _col, _val, _delta=1)
        for _label, _col, _val in _scenario_pools))
    if _dup5:
        _reasons5.append(f"⛔ Không lấy — đã có bản {_best_same} trong kho, chỉ số không đổi so với bản trong kho" if _best_same == _rating5 else f"⛔ Trùng với bản {_best_same} đã có trong kho (thẻ này {_rating5}) — loại, không lấy")
    elif _best_same is not None:
        _reasons5.append(f"Đã có bản {_best_same} trong kho, thẻ này {_rating5} (peak {_dup_peak + 1}) hơn bản cũ ở target" if _rating5 == _best_same else f"Đã có bản {_best_same} trong kho, thẻ này {_rating5} xét target từng pool")
    # Owned served pools: target pools where an owned version is in
    # the distinct-player Top 23 at target-effective rating.  If the
    # candidate does not credit/replace one of those pools, that pool
    # is retained by the old card; gaining another pool is therefore
    # Thêm (keep both), not Upgrade.
    def _owned_served_pools():
        _served = []
        if _same_person.empty:
            return _served
        _seen = set()
        for _, _owned in _same_person.iterrows():
            for _label, _col, _targets in [
                    ('Club', 'Club', target_clubs),
                    ('Nation', 'Nation', target_nations),
                    ('League', 'League', target_leagues)]:
                _val = str(_owned.get(_col, '') or '')
                if not _val or _val not in _targets or (_label, _val) in _seen:
                    continue
                _seen.add((_label, _val))
                _contrib = _pool_contrib(_label, _col, _val)
                if not _contrib:
                    continue
                _pool = _df_eff[_df_eff[_col].astype(str) == _val].copy()
                _pool['_r'] = [_owned_target(_row, _label)
                               for _, _row in _pool.iterrows()]
                _pool = _pool.sort_values('_r', ascending=False) \
                    .drop_duplicates(subset=['Player'], keep='first')
                _others = _pool[~_pool.index.isin(_same_person_idx)]
                _rank = int((_others['_r'] > _contrib[0][2]).sum()) + 1
                if _rank <= 23:
                    _served.append((_label, _val))
        return _served
    _served_pools = _owned_served_pools()
    _credited_keys = {(_label, _val) for _label, _val, _ in _credited_pools}
    _retained_pools = [f"{_label} {_val}" for _label, _val in _served_pools
                       if (_label, _val) not in _credited_keys]
    _candidate_target_pools = [
        (_label, _val, _pool_contrib(_label, _col, _val) is not None)
        for _label, _col, _val, _targets in _target_pool_specs
        if _val and _val in _targets
    ]
    # Upgrade when candidate replaces an owned contributor in at
    # least one credited pool, even if a different owned version
    # retains another pool (Enzo: replace Manchester B version,
    # keep Chelsea B version).  Thêm when it only gains pools with
    # no owned contributor while an owned version retains a served
    # pool (Messi Real / Ronaldo Milan), or no pool is replaced.
    _is_upgrade = bool(
        _same_person_idx and _credited_pools
        and any(_covered for _, _, _covered in _credited_pools))
    _dup_ref = None
    if _best_same is not None:
        _dup_ref = (_best_same, _best_same_peak, _best_row)
    elif not _same.empty:
        (_any_base, _any_peak), _any_row = _exact_best(_same)
        _dup_ref = (_any_base, _any_peak, _any_row)
    _duplicate_reason = ''
    if _dup_ref and _credited_pools:
        _credited_text = ', '.join(f"{_label} {_val}"
                                   for _label, _val, _ in _credited_pools)
        if _is_upgrade:
            _duplicate_reason = (
                f"🔄 Đã có {_dup_ref[2].get('Player', _info['Player'])} "
                f"{_dup_ref[0]} peak {_dup_ref[1]} → bản này {_rating} peak {_dup_peak} "
                f"(so rating chắc chắn ở target, rồi rating nền, rồi peak; cao hơn ở {_credited_text})")
            if _retained_pools:
                _duplicate_reason += (
                    f"; phiên bản khác vẫn giữ {', '.join(_retained_pools)}")
        elif _retained_pools:
            _duplicate_reason = (
                f"➕ Đã có {_dup_ref[2].get('Player', _info['Player'])} "
                f"{_dup_ref[0]} peak {_dup_ref[1]} giữ {', '.join(_retained_pools)}; "
                f"bản này {_rating} peak {_dup_peak} phục vụ {_credited_text} "
                f"→ Thêm, giữ cả hai")
        else:
            _duplicate_reason = (
                f"➕ Đã có {_dup_ref[2].get('Player', _info['Player'])} "
                f"{_dup_ref[0]} peak {_dup_ref[1]}; bản này {_rating} peak {_dup_peak} "
                f"phục vụ {_credited_text} → Thêm phiên bản mới")
        if _duplicate_reason not in _reasons:
            _reasons.append(_duplicate_reason)
    _owned_version_name = ''
    if not _same_person.empty:
        _owned_version_name = str(_exact_best(_same_person)[1].get('Player', ''))
    def _why_text(_fails, _rt):
        if not _fails:
            return 'Không vào được Top 23 squad mục tiêu nào — loại'
        _rk, _lb, _vl, _th, _tie = min(_fails)
        if _tie:
            return (f"Không lấy — {_lb} {_vl} hạng {_rk}/23: có {_tie} thẻ cùng {_rt} thuộc nhiều target "
                    f"club/nation/league hơn xếp trên (thẻ này {_cand_tc} target)")
        return f"Không lấy — {_lb} {_vl} hạng {_rk}/23, ngưỡng Top 23 là {_th}"
    _why4_text = _why_text(_fail4, _rating)
    if _suppressed_pools and not _enters:
        _why4_text = ("Không lấy — bản cùng cầu thủ trong kho đã đóng góp bằng/tốt hơn cho "
                      + ', '.join(_suppressed_pools))
    _why3_text = _why_text(_fail3, _rating3)
    _why5_text = _why_text(_fail5, _rating5)
    return {
        'Player': _info['Player'], 'URL': _url, 'Rating': _rating, 'Precise': _info.get('Auto Max Precise'), 'DefaultPlus': _default_plus, 'Position': _pos,
        'Club': _club, 'Nation': _nation, 'League': _league,
        'Type': _type, 'Form': _form, 'Score': round(_score, 1),
        'Verdict': _verdict, 'Reasons': _reasons, 'Enters': _enters, 'Completes': _completes, 'Enters3': _enters3, 'Dup3': _dup3, 'BestSame': _best_same, 'BestSamePeak': _best_same_peak, 'DupPeak': _dup_peak, 'Reasons3': _reasons3, 'Why4': _why4_text, 'Why3': _why3_text, 'Enters5': _enters5, 'Dup5': _dup5, 'Why5': _why5_text,
        'BuildCode': _info.get('Diamond Build Code', ''),
        'BuildGroups': _info.get('Auto Max Build', ''),
        'Boosters': _info.get('Diamond Boosters', ''),
        'Stats90': _info.get('Diamond Stats90'), 'Stats80': _info.get('Diamond Stats80'),
        'OtherVersionIDs': sorted(_candidate_ids), 'OwnedVersionIDs': _owned_version_ids,
        'SuppressedPools': _suppressed_pools,
        'DuplicateReason': _duplicate_reason,
        'IsUpgrade': _is_upgrade, 'OwnedVersionName': _owned_version_name,
        'CreditedPools': _credited_pools, 'RetainedPools': _retained_pools,
        'ServedPools': [f"{_label} {_val}" for _label, _val in _served_pools],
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


def _owned_potw_exact_peak(row):
    """Exact normal-POTW peak rating from the saved Build cache.

    Saved precise is at the form-booster grade stored in the build
    (normally +0).  Fixed boosts enter precise linearly after the
    manager cap, so raising every special booster to
    +3 adds sum((3-grade) * stat coefficients)/1000 at the saved
    position.  Bruno Fernandes: 101.816 + 3*(171+159+159+98)/1000
    = 103.577 -> peak 103, not the old base+1 estimate of 102.
    Returns None when the cache lacks precise/booster stats.
    """
    try:
        _build = json.loads(str(row.get('Build', '') or ''))
    except Exception:
        _build = {}
    if not isinstance(_build, dict):
        _build = {}
    for _key in ('potwPeakRating', 'potw_peak_rating', 'peakRating'):
        try:
            _stored = int(float(_build.get(_key) or 0))
        except (TypeError, ValueError):
            _stored = 0
        if _stored:
            return _stored
    try:
        _precise = float(_build.get('precise') or row.get('F Precise') or 0)
    except (TypeError, ValueError):
        _precise = 0
    _meta = _build.get('cardMeta') if isinstance(_build.get('cardMeta'), dict) else {}
    _pos = str(_build.get('position') or _meta.get('position')
               or row.get('Position', '')).strip().upper()
    if not _precise or _pos not in _CALC_POS_INDEX:
        return None
    _pos_idx = _CALC_POS_INDEX[_pos]
    _delta = 0.0
    _found = False
    _specials = _meta.get('specials') if isinstance(_meta.get('specials'), list) else []
    for _sp in _specials:
        if not isinstance(_sp, dict):
            continue
        _stats = _sp.get('stats') or []
        if not _stats:
            continue
        try:
            _grade = float(_sp.get('grade') or 0)
        except (TypeError, ValueError):
            _grade = 0
        _coef = sum(_CALC_STAT_COEF.get(str(_st), [0] * 13)[_pos_idx]
                    for _st in _stats)
        _delta += max(0.0, 3.0 - _grade) * _coef / 1000.0
        _found = True
    if not _found and isinstance(_meta.get('specials'), list) and not _specials \
            and not str(_build.get('specialBooster') or '').strip() \
            and not str(_build.get('specialBooster2') or '').strip() \
            and not str(_build.get('specialBooster3Stat') or '').strip():
        # POTW with no form booster: peak is exactly base precise.
        return int(math.floor(_precise))
    if not _found:
        # Older build payloads: explicit stat lists beside each slot.
        for _stats_key, _grade_key in (
                ('specialBoosterStats', 'specialBoosterGrade'),
                ('specialBooster2Stats', 'specialBoosterGrade2')):
            _stats = _build.get(_stats_key) or []
            if not _stats:
                continue
            try:
                _grade = float(_build.get(_grade_key) or 0)
            except (TypeError, ValueError):
                _grade = 0
            _coef = sum(_CALC_STAT_COEF.get(str(_st), [0] * 13)[_pos_idx]
                        for _st in _stats)
            if _coef:
                _delta += max(0.0, 3.0 - _grade) * _coef / 1000.0
                _found = True
        _single = str(_build.get('specialBooster3Stat') or '').strip()
        if _single in _CALC_STAT_COEF:
            try:
                _grade = float(_build.get('specialBoosterGrade3') or 0)
            except (TypeError, ValueError):
                _grade = 0
            _delta += max(0.0, 3.0 - _grade) * _CALC_STAT_COEF[_single][_pos_idx] / 1000.0
            _found = True
    if not _found:
        return None
    return int(math.floor(_precise + _delta))


def _owned_dup_peak(row):
    """Owned card peak for duplicate comparison: exact Auto Max +3
    peak cached in Build JSON (2026-12-31 recalculation); fallbacks
    only for rows without the cache: POTD/Total Package tier +3,
    normal POTW exact +3 from saved precise/coefficients, otherwise
    base rating."""
    try:
        _base = int(float(row.get('Rating', 0) or 0))
    except (TypeError, ValueError):
        _base = 0
    _exact_cached = _exact_peak_rating(row)
    if _exact_cached:
        return max(_base, _exact_cached)
    if _normalize_booster_type(row.get('Booster Type', 'None')) == 'National' or _is_total_package(row):
        try:
            _tier = int(float(row.get('Booster Rating 11-23', 0) or 0))
        except (TypeError, ValueError):
            _tier = 0
        return _tier if _tier > 0 else _base
    if normalize_player_type(row.get('Player Type', '')) == 'POTW':
        _exact = _owned_potw_exact_peak(row)
        return max(_base, _exact) if _exact else _base + 1
    return _base


def build_verdict_payload(df, mode, orig):
    """Dữ liệu kho tối thiểu để component tự tính verdict + trùng thẻ
    trong JS (cập nhật tức thì khi chỉnh, không rerun/lag). Hàng:
    [name, rating, position, club, nation, league, type,
     eff_club, eff_nation, eff_league, epic_priority, top23_count,
     owned_peak, player_id, booster_type, squad_link]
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
        str(_r.get('Player ID', '') or '').strip(),
        ('League' if _is_total_package(_r) else
         _normalize_booster_type(_r.get('Booster Type', 'None'))),
        1 if _is_peak_booster_card(_r) else 0,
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


    def _effective_for(row, group_col, depth_map, booster_type):
        if _is_peak_booster_card(row):
            return _peak_booster_rating(row)
        if str(row.get('Booster Type', 'None')).strip().title() != booster_type:
            return row.get('Rating', 0)
        value = str(row.get(group_col, '')).strip()
        nation = str(row.get('Nation', '')).strip()
        key = value if group_col == 'Nation' else (value, nation)
        return _booster_tier_rating(row, int(depth_map.get(key, 0)))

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


