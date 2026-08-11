#!/usr/bin/env python3
"""Reset operational demo users and seed Puxing (浦兴) real-test accounts.

Keeps admin accounts. Password for all new accounts: pass123
Addresses are geocoded via AMap; completed-order routes use real walking/riding
direction geometry so admin distance/path matches the filled addresses.

Run inside backend container:
  PYTHONPATH=/app python /app/scripts/seed_puxing_ops_data.py
"""

from __future__ import annotations

import json
import math
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from auth_security import hash_password  # noqa: E402
from db import get_db_connection  # noqa: E402
from region_service import amap_web_key, geocode_address, search_address_pois  # noqa: E402

REGION = "310115"
PASSWORD = "pass123"
YEAR = 2026

AMAP_WALKING_URL = "https://restapi.amap.com/v3/direction/walking"
AMAP_RIDING_URL = "https://restapi.amap.com/v4/direction/bicycling"


def _haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lng1, lat1 = math.radians(a[0]), math.radians(a[1])
    lng2, lat2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def _amap_get(url: str, params: dict[str, Any], *, retries: int = 4) -> dict[str, Any]:
    key = amap_web_key()
    if not key:
        raise RuntimeError("未配置高德 Web Key")
    query = urllib.parse.urlencode({**params, "key": key})
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(f"{url}?{query}", method="GET")
            with urllib.request.urlopen(req, timeout=25) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            # v3 uses status=1; v4 bicycling uses errcode=0 / status may be absent.
            if str(payload.get("status", "1")) not in {"1"} and str(payload.get("errcode", "0")) not in {"0"}:
                raise RuntimeError(payload.get("info") or payload.get("errdetail") or "高德路径规划失败")
            return payload
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(0.4 * attempt)
    raise RuntimeError(f"高德请求失败: {last_err}")


def _decode_polyline(raw: str) -> list[list[float]]:
    points: list[list[float]] = []
    for chunk in str(raw or "").split(";"):
        if "," not in chunk:
            continue
        lng_s, lat_s = chunk.split(",", 1)
        try:
            points.append([round(float(lng_s), 6), round(float(lat_s), 6)])
        except ValueError:
            continue
    return points


def _parse_walking_or_riding(payload: dict[str, Any], mode: str) -> tuple[float, float, list[list[float]]]:
    if mode == "riding":
        paths = ((payload.get("data") or {}).get("paths")) or []
        if not paths:
            raise RuntimeError("骑行路径为空")
        path0 = paths[0]
        points: list[list[float]] = []
        for step in path0.get("steps") or []:
            points.extend(_decode_polyline(step.get("polyline") or ""))
        return float(path0.get("distance") or 0), float(path0.get("duration") or 0), points

    paths = ((payload.get("route") or {}).get("paths")) or []
    if not paths:
        raise RuntimeError("步行路径为空")
    path0 = paths[0]
    points = []
    for step in path0.get("steps") or []:
        points.extend(_decode_polyline(step.get("polyline") or ""))
    return float(path0.get("distance") or 0), float(path0.get("duration") or 0), points


def _plan_route(
    start: tuple[float, float],
    end: tuple[float, float],
    mode: str,
) -> dict[str, Any]:
    origin = f"{start[0]},{start[1]}"
    destination = f"{end[0]},{end[1]}"
    used_mode = mode
    try:
        if mode == "riding":
            payload = _amap_get(AMAP_RIDING_URL, {"origin": origin, "destination": destination})
        else:
            payload = _amap_get(AMAP_WALKING_URL, {"origin": origin, "destination": destination})
        distance_m, duration_s, points = _parse_walking_or_riding(payload, mode)
    except Exception as primary_err:  # noqa: BLE001
        if mode != "riding":
            raise
        # Riding API is flaky in some environments; fall back to walking geometry.
        print(f"riding route failed ({primary_err}); fallback walking geometry")
        payload = _amap_get(AMAP_WALKING_URL, {"origin": origin, "destination": destination})
        distance_m, duration_s, points = _parse_walking_or_riding(payload, "walking")
        used_mode = "walking"

    cleaned: list[list[float]] = []
    for pt in points:
        if not cleaned or cleaned[-1] != pt:
            cleaned.append(pt)
    if len(cleaned) < 2:
        cleaned = [[start[0], start[1]], [end[0], end[1]]]
        distance_m = max(distance_m, _haversine_km(start, end) * 1000)
        duration_s = max(duration_s, distance_m / (3.5 if used_mode == "walking" else 12.0) * 60)

    # Keep requested mode label for UI, even if geometry fell back.
    return {
        "path": cleaned,
        "distance_km": round(distance_m / 1000.0, 2),
        "eta_minutes": max(1, int(math.ceil(duration_s / 60.0))),
        "navigation_mode": mode,
        "geometry_source": "amap_direction",
        "route_provider": "amap_web_riding" if mode == "riding" else "amap_web_walking",
        "geometry_mode_used": used_mode,
    }


# Street-office centroid that "浦兴路金和家园" wrongly geocodes to.
_STREET_UNION = (121.587927, 31.266792)


def _looks_like_street_centroid(lng: float, lat: float, formatted: str = "") -> bool:
    if _haversine_km((lng, lat), _STREET_UNION) < 0.15:
        return True
    text = str(formatted or "")
    return ("街道" in text and "小区" not in text and "家园" not in text and "新村" not in text
            and "弄" not in text and "佳园" not in text)


def _resolve_place(
    address: str,
    *,
    poi_keyword: str | None = None,
    prefer_name_contains: str | None = None,
    fixed_point: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Resolve via fixed coords / AMap POI / geocode — never land on 浦兴街道总工会 centroid."""
    if fixed_point is not None:
        lng, lat = float(fixed_point[0]), float(fixed_point[1])
        if _looks_like_street_centroid(lng, lat, address):
            raise RuntimeError(f"fixed point near street centroid: {address}")
        return {
            "address": address,
            "input_address": address,
            "lng": round(lng, 6),
            "lat": round(lat, 6),
            "province_name": "上海市",
            "city_name": "上海市",
            "district_name": "浦东新区",
            "region_adcode": REGION,
            "detail_address": address.replace("上海市浦东新区", "").strip() or address,
            "poi_name": "fixed",
        }

    keyword = (poi_keyword or address).strip()
    prefer = (prefer_name_contains or "").strip()
    last_err: Exception | None = None
    chosen: dict[str, Any] | None = None

    for attempt in range(1, 4):
        try:
            pois = search_address_pois(keyword, REGION)
            ranked = []
            for poi in pois:
                name = str(poi.get("name") or "")
                addr = str(poi.get("address") or "")
                lng, lat = float(poi["lng"]), float(poi["lat"])
                if _looks_like_street_centroid(lng, lat, f"{name}{addr}"):
                    continue
                score = 0
                if prefer and prefer in name:
                    score += 10
                if prefer and prefer in addr:
                    score += 8
                # Prefer exact-ish keyword hits over loose “金桥路xxx小区”.
                if keyword and keyword.replace("上海市浦东新区", "") in f"{name}{addr}":
                    score += 6
                if any(tok in name for tok in ("小区", "家园", "佳园", "新村", "弄", "号楼")):
                    score += 2
                if "门" in name:
                    score -= 1
                ranked.append((score, poi))
            ranked.sort(key=lambda item: item[0], reverse=True)
            if ranked and ranked[0][0] >= 8:
                chosen = ranked[0][1]
                break
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(0.35 * attempt)

    if chosen is None:
        for attempt in range(1, 4):
            try:
                geo = geocode_address(keyword if "上海" in keyword else f"上海市浦东新区{keyword}", city="上海")
                lng, lat = float(geo["lng"]), float(geo["lat"])
                if _looks_like_street_centroid(lng, lat, str(geo.get("formatted_address") or "")):
                    raise RuntimeError(f"geocode hit street centroid for {keyword}")
                chosen = {
                    "name": keyword,
                    "lng": lng,
                    "lat": lat,
                    "full_address": geo.get("formatted_address") or address,
                    "address": address.replace("上海市浦东新区", "").strip(),
                    "district_name": geo.get("district_name") or "浦东新区",
                    "adcode": geo.get("adcode") or REGION,
                    "province_name": geo.get("province_name") or "上海市",
                    "city_name": geo.get("city_name") or "上海市",
                }
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(0.35 * attempt)

    if chosen is None:
        raise RuntimeError(f"地址解析失败: {address} ({last_err})")

    lng, lat = float(chosen["lng"]), float(chosen["lat"])
    adcode = str(chosen.get("adcode") or REGION)
    region = "310115" if adcode.startswith("310115") or adcode == "310115" else (adcode[:6] if adcode.startswith("3101") else REGION)
    return {
        "address": str(chosen.get("full_address") or address),
        "input_address": address,
        "lng": lng,
        "lat": lat,
        "province_name": chosen.get("province_name") or "上海市",
        "city_name": chosen.get("city_name") or "上海市",
        "district_name": chosen.get("district_name") or "浦东新区",
        "region_adcode": region,
        "detail_address": address.replace("上海市浦东新区", "").strip() or address,
        "poi_name": chosen.get("name"),
    }


def _wipe_non_admins(cursor) -> None:
    cursor.execute("SELECT user_id FROM users WHERE role <> 'admin'")
    ids = [int(r["user_id"]) for r in cursor.fetchall()]
    if not ids:
        print("no non-admin users to wipe")
        return
    for table in (
        "dispatch_events",
        "dispatch_routes",
        "dispatch_candidates",
        "dispatch_orders",
        "volunteer_return_routes",
        "conversation_messages",
        "conversation_members",
        "conversations",
        "emergency_notifications",
        "health_notice_reads",
        "volunteer_hour_reviews",
        "volunteer_likes",
        "volunteer_award_requests",
        "reviews",
        "weekly_reports",
        "companion_chat_history",
        "donation_records",
        "login_audit_logs",
        "alerts",
        "emergency_incidents",
        "health_records",
        "orders",
        "volunteer_skill_tags",
        "volunteer_location_state",
        "volunteers_profile",
        "elder_addresses",
        "elder_location_state",
        "user_elder_relation",
        "elders",
    ):
        cursor.execute(f"SAVEPOINT wipe_{table}")
        try:
            cursor.execute(f"DELETE FROM {table}")
            cursor.execute(f"RELEASE SAVEPOINT wipe_{table}")
        except Exception as exc:  # noqa: BLE001
            cursor.execute(f"ROLLBACK TO SAVEPOINT wipe_{table}")
            print(f"skip wipe {table}: {exc}")
    cursor.execute("DELETE FROM users WHERE role <> 'admin'")
    print(f"wiped {len(ids)} non-admin users and operational rows")


def _insert_user(cursor, username: str, role: str, real_name: str, phone: str, pwd_hash: str) -> int:
    cursor.execute(
        """
        INSERT INTO users (username, password_hash, role, real_name, phone, email)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING user_id
        """,
        (username, pwd_hash, role, real_name, phone, f"{phone}@puxing.local"),
    )
    return int(cursor.fetchone()["user_id"])


def main() -> None:
    if not amap_web_key():
        raise SystemExit("AMAP_WEB_KEY / VITE_AMAP_KEY missing; cannot build real routes")

    conn = get_db_connection()
    if not conn:
        raise SystemExit("db unavailable")
    pwd_hash = hash_password(PASSWORD)

    # Fixed coords from AMap POI/geocode probes (NOT 浦兴路街道总工会 121.5879,31.2668).
    # 金和佳园(胶东路818弄) / 荷五 / 荷三 / 金桥路弄 / 金杨街坊
    elders_spec = [
        # name, username, age, gender, phone, address, fixed_lnglat, bio
        ("黄木仲", "水墨青花", 78, "男", "13820571946", "上海市浦东新区胶东路818弄金和佳园3号楼602室", (121.601678, 31.260082), "78岁，闲来听听戏曲，楼下转两圈就开心"),
        ("李成白", "快乐每一天", 81, "女", "15193820467", "上海市浦东新区浦兴路荷五小区5号楼401室", (121.599155, 31.262591), None),
        ("方兆玉", "岁月静好", 76, "男", "18647205913", "上海市浦东新区浦兴路荷三小区2号楼503室", (121.596638, 31.265191), "爱看报、找人下两盘棋"),
        ("周阿德", "用户2572", 74, "男", "13958472016", "上海市浦东新区金杨路308弄金杨新村五街坊12号201室", (121.577428, 31.245398), None),
        ("沈荷香", "小院清风", 79, "女", "17739281504", "上海市浦东新区枣庄路699弄8号楼302室", (121.579016, 31.251447), "喜欢侍弄花草，收音机从不关"),
        ("钱福林", "用户8371", 82, "男", "13084726159", "上海市浦东新区云山路1088弄6号楼104室", (121.573755, 31.247588), None),
        ("吴桂珍", "暖阳慢行", 77, "女", "15562938470", "上海市浦东新区金桥路1398弄3号楼801室", (121.587806, 31.252176), "爱做家常菜，晚上追个连续剧"),
        ("郑永年", "用户8703", 80, "男", "18270461538", "上海市浦东新区金杨路273弄金杨新村二街坊11号502室", (121.574977, 31.249020), None),
        ("徐秀英", "巷口阳光", 75, "女", "14758392061", "上海市浦东新区居家桥路737弄金杨新村一街坊9号203室", (121.570892, 31.247490), "早上爱跳操，买菜顺便溜达"),
        ("马国强", "用户4618", 83, "男", "19926487135", "上海市浦东新区灵山路1799弄香山新村东北街坊15号1001室", (121.569770, 31.243246), None),
    ]

    families_spec = [
        # name, username, phone, address, fixed_lnglat, elder_name, relation
        ("黄留生", "平淡面对", "13648291735", "上海市浦东新区胶东路818弄金和佳园3号楼602室", (121.601678, 31.260082), "黄木仲", "父子"),
        ("李管彦", "清风徐来", "15927364801", "上海市浦东新区浦兴路荷五小区5号楼401室", (121.599155, 31.262591), "李成白", "侄甥"),
        ("方国志", "远方有光", "18760593248", "上海市浦东新区灵山路1799弄香山新村东北街坊12号502室", (121.569770, 31.243246), "方兆玉", "父子"),
    ]

    # ~1.5–1.7km service pairs, distinct pins away from 街道总工会.
    volunteers_spec = [
        # name, username, phone, address, fixed_lnglat, skills_text, skill_tags, hours
        ("过文轩", "志工_过文轩", "13751829460", "上海市浦东新区金桥路1222弄1号楼1203室", (121.584398, 31.256149), "陪聊、代办采购", ["companion", "errand"], 0.92),
        ("任立辰", "志工_任立辰", "15847260319", "上海市浦东新区金桥路1398弄2号楼601室", (121.587806, 31.252176), "陪聊、生活代办", ["companion", "errand"], 0.83),
        ("吴先韬", "志工_吴先韬", "18639271548", "上海市浦东新区胶东路818弄金和佳园16号楼702室", (121.602565, 31.259493), "代购、陪聊", ["errand", "companion"], 0.72),
        ("易志诚", "志工_易志诚", "13184720596", "上海市浦东新区云山路1088弄9号楼405室", (121.573755, 31.247588), "代办采购", ["errand"], 0.0),
        ("陈之昂", "志工_陈之昂", "15962038417", "上海市浦东新区枣庄路699弄3号楼901室", (121.579016, 31.251447), "陪聊、代购", ["companion", "errand"], 0.0),
    ]

    print("binding places to verified AMap coordinates...")
    elder_places: dict[str, dict[str, Any]] = {}
    for row in elders_spec:
        elder_places[row[0]] = _resolve_place(row[5], fixed_point=row[6])
        print(f"  elder {row[0]} -> {elder_places[row[0]]['lng']},{elder_places[row[0]]['lat']}")
    vol_places: dict[str, dict[str, Any]] = {}
    for row in volunteers_spec:
        vol_places[row[0]] = _resolve_place(row[3], fixed_point=row[4])
        print(f"  vol {row[0]} -> {vol_places[row[0]]['lng']},{vol_places[row[0]]['lat']}")
    family_places: dict[str, dict[str, Any]] = {}
    for row in families_spec:
        family_places[row[0]] = _resolve_place(row[3], fixed_point=row[4])

    # Sanity: service pairs should be roughly ~0.7–1.5 km apart.
    service_pairs = [("过文轩", "黄木仲"), ("任立辰", "李成白"), ("吴先韬", "方兆玉")]
    for vol, elder in service_pairs:
        dist = _haversine_km(
            (vol_places[vol]["lng"], vol_places[vol]["lat"]),
            (elder_places[elder]["lng"], elder_places[elder]["lat"]),
        )
        print(f"pair {vol}->{elder}: straight {dist:.2f} km")
        if dist < 0.5:
            print(f"WARNING: {vol}/{elder} still closer than 0.5km; check addresses")

    try:
        with conn.cursor() as cursor:
            _wipe_non_admins(cursor)

            elder_ids: dict[str, int] = {}
            elder_user_ids: dict[str, int] = {}
            elder_points: dict[str, tuple[float, float]] = {}
            elder_addresses: dict[str, str] = {}

            for name, username, age, gender, phone, address, _pt, bio in elders_spec:
                place = elder_places[name]
                uid = _insert_user(cursor, username, "elder", name, phone, pwd_hash)
                cursor.execute(
                    """
                    INSERT INTO elders (user_id, name, age, gender, address, region_adcode, medical_history, personality_bio)
                    VALUES (%s, %s, %s, %s, %s, %s, NULL, %s)
                    RETURNING elder_id
                    """,
                    (uid, name, age, gender, address, place["region_adcode"] or REGION, bio),
                )
                eid = int(cursor.fetchone()["elder_id"])
                elder_ids[name] = eid
                elder_user_ids[name] = uid
                elder_points[name] = (place["lng"], place["lat"])
                elder_addresses[name] = place["input_address"]
                cursor.execute(
                    """
                    INSERT INTO elder_location_state (elder_id, lng, lat, location_source, is_home_fixed)
                    VALUES (%s, %s, %s, 'amap_geocode', TRUE)
                    """,
                    (eid, place["lng"], place["lat"]),
                )
                cursor.execute(
                    """
                    INSERT INTO elder_addresses
                      (elder_id, label, province_name, city_name, district_name,
                       region_adcode, detail_address, full_address, lng, lat, is_current)
                    VALUES (%s, '家', %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                    """,
                    (
                        eid,
                        place["province_name"],
                        place["city_name"],
                        place["district_name"],
                        place["region_adcode"] or REGION,
                        place["detail_address"],
                        place["address"],
                        place["lng"],
                        place["lat"],
                    ),
                )

            family_user_ids: dict[str, int] = {}
            for name, username, phone, address, _pt, elder_name, relation in families_spec:
                uid = _insert_user(cursor, username, "family", name, phone, pwd_hash)
                family_user_ids[name] = uid
                cursor.execute(
                    """
                    INSERT INTO user_elder_relation (family_user_id, elder_id, relation_type)
                    VALUES (%s, %s, %s)
                    """,
                    (uid, elder_ids[elder_name], relation),
                )

            vol_ids: dict[str, int] = {}
            vol_homes: dict[str, tuple[float, float]] = {}
            vol_home_addr: dict[str, str] = {}
            for name, username, phone, address, _pt, skills_text, tags, hours in volunteers_spec:
                place = vol_places[name]
                uid = _insert_user(cursor, username, "volunteer", name, phone, pwd_hash)
                vol_ids[name] = uid
                vol_homes[name] = (place["lng"], place["lat"])
                vol_home_addr[name] = address
                cursor.execute(
                    """
                    INSERT INTO volunteers_profile
                      (user_id, id_card, skills, total_hours, weekly_hours, likes_count, awards, audit_status)
                    VALUES (%s, %s, %s, %s, %s, 0, NULL, 'approved')
                    """,
                    (uid, f"310115{uid:010d}"[:18], skills_text, hours, hours),
                )
                cursor.execute(
                    """
                    INSERT INTO volunteer_location_state
                      (volunteer_id, lng, lat, availability, fatigue_score, service_rating, assigned_today,
                       location_source, home_lng, home_lat, auto_accept_enabled, service_region_adcode)
                    VALUES (%s, %s, %s, 'idle', 0, 4.60, 0, 'amap_geocode', %s, %s, FALSE, %s)
                    """,
                    (uid, place["lng"], place["lat"], place["lng"], place["lat"], place["region_adcode"] or REGION),
                )
                for tag in tags:
                    cursor.execute(
                        "INSERT INTO volunteer_skill_tags (volunteer_id, skill_tag) VALUES (%s, %s)",
                        (uid, tag),
                    )

            for name, eid in elder_ids.items():
                base_sys = 118 + (eid % 7)
                base_dia = 72 + (eid % 5)
                base_hr = 68 + (eid % 6)
                for day in range(3, 10):
                    d = date(YEAR, 8, day)
                    cursor.execute(
                        """
                        INSERT INTO health_records
                          (elder_id, record_date, blood_pressure_sys, blood_pressure_dia, heart_rate,
                           blood_oxygen, blood_sugar, temperature, weight, notes)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            eid,
                            d,
                            base_sys + (day % 3),
                            base_dia + (day % 2),
                            base_hr + (day % 4) - 1,
                            97.5 + (day % 3) * 0.3,
                            5.2 + (day % 4) * 0.1,
                            36.4 + (day % 3) * 0.1,
                            58 + (eid % 9) + (day % 2) * 0.2,
                            "日常打卡",
                        ),
                    )

            week_start, week_end = date(YEAR, 8, 3), date(YEAR, 8, 9)
            reports = {
                "黄木仲": "本周黄木仲打卡规律，血压总体平稳，精神不错。喜欢听戏、下楼散步，建议家属多陪聊。",
                "李成白": "本周李成白打卡完整，指标正常。建议保持清淡饮食，继续规律作息。",
                "方兆玉": "本周方兆玉状态稳定，爱看报下棋。可适当增加户外走动时间。",
            }
            for name, content in reports.items():
                cursor.execute(
                    """
                    INSERT INTO weekly_reports (elder_id, week_start, week_end, template_name, content, status)
                    VALUES (%s, %s, %s, '浦兴真实测试周报', %s, 'saved')
                    """,
                    (elder_ids[name], week_start, week_end, content),
                )

            services = [
                {
                    "elder": "黄木仲",
                    "family": "黄留生",
                    "volunteer": "过文轩",
                    "service_type": "上门陪聊",
                    "skills": ["companion"],
                    "mode": "walking",
                    "accept": datetime(YEAR, 8, 4, 9, 5, 0),
                    "end": datetime(YEAR, 8, 4, 10, 0, 0),
                    "hours": 0.92,
                },
                {
                    "elder": "李成白",
                    "family": "李管彦",
                    "volunteer": "任立辰",
                    "service_type": "代购物资",
                    "skills": ["errand"],
                    "mode": "riding",
                    "accept": datetime(YEAR, 8, 6, 14, 10, 0),
                    "end": datetime(YEAR, 8, 6, 15, 0, 0),
                    "hours": 0.83,
                },
                {
                    "elder": "方兆玉",
                    "family": "方国志",
                    "volunteer": "吴先韬",
                    "service_type": "上门陪聊",
                    "skills": ["companion"],
                    "mode": "walking",
                    "accept": datetime(YEAR, 8, 8, 10, 2, 0),
                    "end": datetime(YEAR, 8, 8, 10, 45, 0),
                    "hours": 0.72,
                },
            ]

            print("planning real AMap routes...")
            for item in services:
                elder = item["elder"]
                vol = item["volunteer"]
                start = vol_homes[vol]
                end = elder_points[elder]
                planned = _plan_route(start, end, item["mode"])
                time.sleep(0.2)
                arrive = item["accept"] + timedelta(minutes=int(planned["eta_minutes"]))
                # Keep service end after arrival; if ETA ate into service, push end.
                end_at = item["end"]
                if end_at <= arrive:
                    end_at = arrive + timedelta(minutes=max(30, int(round(float(item["hours"]) * 60))))
                created_by = elder_user_ids[elder]
                proxy = family_user_ids[item["family"]]
                cursor.execute(
                    """
                    INSERT INTO orders
                      (elder_id, created_by, volunteer_id, service_type, service_time, service_hours,
                       reward_points, address, region_adcode, service_lng, service_lat,
                       proxy_created_by, proxy_reason, status, arrived_at, service_started_at, service_ended_at,
                       notes, created_at)
                    VALUES
                      (%s, %s, %s, %s, %s, %s,
                       10, %s, %s, %s, %s,
                       %s, '家属代下单', 'completed', %s, %s, %s,
                       '浦兴真实测试服务单', %s)
                    RETURNING order_id
                    """,
                    (
                        elder_ids[elder],
                        created_by,
                        vol_ids[vol],
                        item["service_type"],
                        item["accept"],
                        item["hours"],
                        elder_addresses[elder],
                        elder_places[elder]["region_adcode"] or REGION,
                        end[0],
                        end[1],
                        proxy,
                        arrive,
                        arrive,
                        end_at,
                        item["accept"] - timedelta(minutes=8),
                    ),
                )
                order_id = int(cursor.fetchone()["order_id"])
                cursor.execute(
                    """
                    INSERT INTO dispatch_orders
                      (order_id, urgency, required_skills, dispatch_state, search_stage, dispatch_phase,
                       priority_tier, region_adcode, forced_assignment, created_at)
                    VALUES (%s, 'normal', %s, 'completed', 1, 'top1', 2, %s, FALSE, %s)
                    """,
                    (
                        order_id,
                        json.dumps(item["skills"], ensure_ascii=False),
                        elder_places[elder]["region_adcode"] or REGION,
                        item["accept"],
                    ),
                )
                route = {
                    **planned,
                    "progress": 101,
                    "journey_type": "serving",
                    "start_lng": start[0],
                    "start_lat": start[1],
                    "start_address": vol_home_addr[vol],
                    "end_lng": end[0],
                    "end_lat": end[1],
                    "end_address": elder_addresses[elder],
                }
                cursor.execute(
                    """
                    INSERT INTO dispatch_routes (order_id, volunteer_id, route_json, eta_minutes, traffic_version, replanned_at)
                    VALUES (%s, %s, %s, %s, 1, %s)
                    """,
                    (
                        order_id,
                        vol_ids[vol],
                        json.dumps(route, ensure_ascii=False),
                        int(planned["eta_minutes"]),
                        arrive,
                    ),
                )
                cursor.execute(
                    """
                    INSERT INTO dispatch_events (order_id, event_type, message, created_at)
                    VALUES
                      (%s, 'order_created', %s, %s),
                      (%s, 'candidate_accepted', %s, %s),
                      (%s, 'service_started', %s, %s),
                      (%s, 'service_completed', %s, %s)
                    """,
                    (
                        order_id,
                        f"{elder} 发起{item['service_type']}",
                        item["accept"] - timedelta(minutes=8),
                        order_id,
                        f"{vol} 已接单出发（{item['mode']}，约 {planned['distance_km']} km）",
                        item["accept"],
                        order_id,
                        f"{vol} 已到达并开始服务",
                        arrive,
                        order_id,
                        f"{vol} 完成服务，用时约 {item['hours']} 小时",
                        end_at,
                    ),
                )
                cursor.execute(
                    """
                    INSERT INTO volunteer_hour_reviews
                      (order_id, volunteer_id, expected_hours, declared_hours, max_auto_hours,
                       review_status, approved_hours, created_at, reviewed_at)
                    VALUES (%s, %s, %s, %s, %s, 'approved', %s, %s, %s)
                    """,
                    (
                        order_id,
                        vol_ids[vol],
                        item["hours"],
                        item["hours"],
                        item["hours"],
                        item["hours"],
                        end_at,
                        end_at,
                    ),
                )
                print(
                    f"order {order_id}: {vol}->{elder} {item['mode']} "
                    f"{planned['distance_km']} km / {planned['eta_minutes']} min / {len(planned['path'])} pts"
                )

            conn.commit()
            print("seed ok")
            print("password for all new accounts:", PASSWORD)
            print("elders:", ", ".join(f"{n}/{u}" for n, u, *_ in elders_spec))
            print("families:", ", ".join(f"{n}/{u}" for n, u, *_ in families_spec))
            print("volunteers:", ", ".join(f"{n}/{u}" for n, u, *_ in volunteers_spec))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
