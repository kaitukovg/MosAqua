from collections import defaultdict
import json
import logging
import sqlite3

logging.logAsyncioTasks = False

from flask import Flask, jsonify, render_template, request

import ai_assistant
import db
import geo
import text_analysis

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def station_list():
    lines = {}
    for name, line, _, _ in geo.load_stations():
        lines.setdefault(name, line)
    return sorted(lines.items())


def _day_type_of(day):
    return "weekend" if day in (6, 7) else "weekday"


def _has_overlap(slots, time_from, time_to):
    for s in slots:
        close_t = "24:00" if s["time_to"] == "00:00" else s["time_to"]
        if s["time_from"] < time_to and close_t > time_from:
            return True
    return False


def _single_price(prices, day):
    suitable = [
        p["price"]
        for p in prices
        if p["kind"] == "single"
        and p["category"] == "adult"
        and (day is None or p["day_type"] in ("any", _day_type_of(day)))
    ]
    return min(suitable) if suitable else None


def _subscription_price(prices):
    suitable = [p["price"] for p in prices if p["kind"] == "subscription" and p["category"] == "adult"]
    return min(suitable) if suitable else None


def find_pools(stations=None, walk_min=15, day=None, time_from=None, time_to=None,
               max_price=None, length_m=None, lanes_min=None, kind="free",
               kids=False, sauna=False, no_certificate=False, venues=None, query=None):
    if time_from and not time_to:
        time_to = "23:59"
    elif time_to and not time_from:
        time_from = "00:00"

    con, _ = db.connect()
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    pools_rows = cur.execute("SELECT * FROM pools").fetchall()

    metro_by_pool = defaultdict(list)
    for row in cur.execute("SELECT pool_id, station, walk_min FROM pool_metro ORDER BY walk_min"):
        metro_by_pool[row["pool_id"]].append(row)

    prices_by_pool = defaultdict(list)
    for row in cur.execute("SELECT * FROM prices"):
        prices_by_pool[row["pool_id"]].append(row)

    slots_by_pool = defaultdict(list)
    if day is not None:
        for row in cur.execute("SELECT * FROM schedule_slots WHERE day_of_week = ?", (day,)):
            slots_by_pool[row["pool_id"]].append(row)

    lesson_pool_ids = set()
    if kind == "lesson":
        lesson_pool_ids = {
            row["pool_id"]
            for row in cur.execute("SELECT DISTINCT pool_id FROM schedule_slots WHERE slot_type = 'lessons'")
        }

    tags_by_pool = defaultdict(list)
    for row in cur.execute("SELECT pool_id, tag FROM tags"):
        tags_by_pool[row["pool_id"]].append(row["tag"])

    con.close()

    result = []
    for pool in pools_rows:
        pid = pool["pool_id"]
        best = None
        links = metro_by_pool[pid]
        if stations:
            suitable = [(l["walk_min"], l["station"]) for l in links
                        if l["station"] in stations and l["walk_min"] <= walk_min]
            if not suitable:
                continue
            best = min(suitable)
        elif links:
            best = (links[0]["walk_min"], links[0]["station"])

        also = [f"{l['station']} {l['walk_min']} мин" for l in links
                if l["walk_min"] <= 30 and (best is None or l["station"] != best[1])][:3]

        if venues and (pool["venue_type"] or "pool") not in venues:
            continue
        if length_m and pool["length_m"] != length_m:
            continue
        if lanes_min and (pool["lanes"] or 0) < lanes_min:
            continue
        if kids and not pool["has_kids_pool"]:
            continue
        if sauna and not pool["has_sauna"]:
            continue
        if no_certificate and pool["needs_certificate"]:
            continue

        prices = prices_by_pool[pid]
        slots = slots_by_pool[pid] if day is not None else []

        kinds = [p["kind"] for p in prices]
        if kind == "lesson" and "lesson" not in kinds and pid not in lesson_pool_ids:
            continue
        if kind == "free" and kinds and all(k == "lesson" for k in kinds):
            continue

        if time_from and time_to and slots and not _has_overlap(slots, time_from, time_to):
            continue

        one = _single_price(prices, day)
        if max_price and (one is None or one > max_price):
            continue

        tags = tags_by_pool[pid]
        keys = pool.keys()
        result.append({
            "tags": tags,
            "text": text_analysis.pool_text(pool),
            "name": pool["name"],
            "url": pool["url"],
            "address": pool["address"],
            "metro": pool["metro"],
            "venue_type": pool["venue_type"] or "pool",
            "description": pool["description"] or "",
            "length_m": pool["length_m"],
            "lanes": pool["lanes"],
            "has_kids_pool": bool(pool["has_kids_pool"]),
            "has_sauna": bool(pool["has_sauna"]),
            "needs_certificate": pool["needs_certificate"],
            "walk_min": best[0] if best else None,
            "station": best[1] if best else None,
            "also": also,
            "price_single": one,
            "price_subscription": _subscription_price(prices),
            "lat": pool["lat"],
            "lon": pool["lon"],
            "phone": pool["phone"] if "phone" in keys else None,
            "rating": round(float(pool["rating"]), 1) if "rating" in keys and pool["rating"] is not None else None,
            "reviews_count": pool["reviews_count"] if "reviews_count" in keys and pool["reviews_count"] is not None else None,
            "is_maps_link": bool(pool["url"] and "yandex.ru/maps" in pool["url"]),
            "no_schedule": bool(day is not None and not slots),
        })

    if query and query.strip():
        scores = text_analysis.rank(query, [r["text"] for r in result])
        for r, score in zip(result, scores):
            r["relevance"] = round(score, 2)
        result.sort(key=lambda r: (-r["relevance"], r["walk_min"] or 0))
    else:
        result.sort(key=lambda r: (r["walk_min"] is None, r["walk_min"] or 0, r["name"]))

    for r in result:
        del r["text"]
    return result


@app.route("/")
def index():
    form = request.args
    stations = form.getlist("station")
    venues = form.getlist("venue") or ["pool", "fitness", "spa"]

    pools = None
    query = form.get("q", "").strip() or None
    if form:
        pools = find_pools(
            stations=stations,
            walk_min=to_int(form.get("walk")) or 15,
            day=to_int(form.get("day")),
            time_from=form.get("time_from") or None,
            time_to=form.get("time_to") or None,
            max_price=to_int(form.get("max_price")),
            length_m=to_int(form.get("length")),
            kind=form.get("kind") or "free",
            kids=form.get("kids") == "1",
            sauna=form.get("sauna") == "1",
            no_certificate=form.get("no_certificate") == "1",
            venues=venues,
            query=query,
        )

    return render_template(
        "index.html",
        form=form,
        venues=venues,
        pools=pools,
        all_stations=station_list(),
        selected=stations,
    )


@app.route("/api/ai-recommend", methods=["GET", "POST"])
def ai_recommend():
    stations = request.args.getlist("station") or request.form.getlist("station")
    if not stations and request.is_json:
        stations = request.json.get("stations", [])
    if isinstance(stations, str):
        stations = [s.strip() for s in stations.split(",") if s.strip()]

    return jsonify(ai_assistant.ask_ai(stations))


@app.route("/coverage")
def coverage():
    minutes = to_int(request.args.get("walk")) or 15
    rows = geo.coverage(minutes)
    empty = [name for name, count in rows if count == 0]
    pools_map = geo.pools_for_map()
    stations_map = geo.stations_for_map()
    return render_template(
        "coverage.html",
        rows=rows,
        minutes=minutes,
        empty=empty,
        pools_json=json.dumps(pools_map, ensure_ascii=False),
        stations_json=json.dumps(stations_map, ensure_ascii=False),
        pools_count=len(pools_map),
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
