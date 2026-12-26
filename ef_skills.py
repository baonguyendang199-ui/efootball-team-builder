# -*- coding: utf-8 -*-
"""ef_skills — split verbatim from app.py (2026-12-26 refactor).
Code moved without behavior/UI/rules changes; see app.py for entry point.
"""
import re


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


