import os
import csv
import sqlite3 as sql
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "pools.db")


def connect(db=DB_FILE):
    try:
        conn = sql.connect(db)
        cursor = conn.cursor()
        return conn, cursor
    except sql.Error as e:
        print(f"[connect] Не удалось подключиться к БД '{db}': {e}")
        return None, None


def create_tables(con, cursor):
    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pools (
                pool_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                address TEXT,
                lat REAL,
                lon REAL,
                metro TEXT,
                chain TEXT,
                venue_type TEXT DEFAULT 'pool',    -- pool (бассейн) / fitness (фитнес-клуб с бассейном) / spa (спа, баня)
                data_type TEXT DEFAULT 'html',
                description TEXT,
                length_m INTEGER,
                lanes INTEGER,
                has_kids_pool INTEGER,
                needs_certificate INTEGER,
                has_sauna INTEGER,
                parsed_at TEXT
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS prices (
                price_id INTEGER PRIMARY KEY AUTOINCREMENT,
                pool_id INTEGER NOT NULL,
                kind TEXT NOT NULL,              -- single / subscription / hourly
                day_type TEXT DEFAULT 'any',     -- weekday / weekend / any
                time_from TEXT DEFAULT '',       -- если цена только на часть дня
                time_to TEXT DEFAULT '',
                category TEXT DEFAULT 'adult',   -- adult / child / student
                price INTEGER NOT NULL,
                note TEXT DEFAULT '',
                source TEXT DEFAULT 'site',      -- site (спарсили) / manual (внесли руками)
                UNIQUE (pool_id, kind, day_type, time_from, time_to, category, source, note)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schedule_slots (
                slot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                pool_id INTEGER NOT NULL,
                day_of_week INTEGER NOT NULL,    -- 1 = понедельник ... 7 = воскресенье
                time_from TEXT NOT NULL,         -- '07:00'
                time_to TEXT NOT NULL,
                slot_type TEXT DEFAULT 'free',   -- free (свободное плавание) / lessons
                source TEXT DEFAULT 'site',
                UNIQUE (pool_id, day_of_week, time_from, time_to, slot_type, source)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tags (
                pool_id INTEGER NOT NULL,
                tag TEXT NOT NULL,
                UNIQUE (pool_id, tag)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pool_metro (
                pool_id INTEGER NOT NULL,
                station TEXT NOT NULL,
                distance_m INTEGER,
                walk_min INTEGER,
                UNIQUE (pool_id, station)
            );
        """)

        cursor.execute("PRAGMA table_info(pools)")
        have = [row[1] for row in cursor.fetchall()]
        if "venue_type" not in have:
            cursor.execute("ALTER TABLE pools ADD COLUMN venue_type TEXT DEFAULT 'pool'")
        if "phone" not in have:
            cursor.execute("ALTER TABLE pools ADD COLUMN phone TEXT")
        if "has_sauna" not in have:
            cursor.execute("ALTER TABLE pools ADD COLUMN has_sauna INTEGER")
        if "rating" not in have:
            cursor.execute("ALTER TABLE pools ADD COLUMN rating REAL")
        if "reviews_count" not in have:
            cursor.execute("ALTER TABLE pools ADD COLUMN reviews_count INTEGER")
        if "zoom_min" not in have:
            cursor.execute("ALTER TABLE pools ADD COLUMN zoom_min INTEGER DEFAULT 14")
        if "is_featured" not in have:
            cursor.execute("ALTER TABLE pools ADD COLUMN is_featured INTEGER DEFAULT 0")
        con.commit()
    except sql.Error as e:
        print(f"[create_tables] Ошибка: {e}")
        con.rollback()


def get_pool_id(cursor, url):
    row = cursor.execute("SELECT pool_id FROM pools WHERE url = ?", (url,)).fetchone()
    return row[0] if row else None


def add_pool(con, cursor, name, url, address="", metro="", chain="",
             lat=None, lon=None, data_type="html", venue_type="pool"):

    try:
        cursor.execute("""
            INSERT OR IGNORE INTO pools (name, url, address, metro, chain, lat, lon, data_type, venue_type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (name, url, address, metro, chain, lat, lon, data_type, venue_type))
        con.commit()
    except sql.Error as e:
        print(f"[add_pool] Ошибка: {e}")
        con.rollback()
    return get_pool_id(cursor, url)


def clear_site_data(con, cursor, pool_id, source="site"):

    try:
        cursor.execute("DELETE FROM prices WHERE pool_id = ? AND source = ?", (pool_id, source))
        cursor.execute("DELETE FROM schedule_slots WHERE pool_id = ? AND source = ?", (pool_id, source))
        con.commit()
    except sql.Error as e:
        print(f"[clear_site_data] Ошибка: {e}")
        con.rollback()


def save_price(con, cursor, pool_id, kind, price, day_type="any",
               time_from="", time_to="", category="adult", note="", source="site"):
    try:
        cursor.execute("""
            INSERT OR REPLACE INTO prices
                (pool_id, kind, day_type, time_from, time_to, category, price, note, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (pool_id, kind, day_type, time_from, time_to, category, price, note, source))
        con.commit()
    except sql.Error as e:
        print(f"[save_price] Ошибка: {e}")
        con.rollback()


def save_slot(con, cursor, pool_id, day_of_week, time_from, time_to,
              slot_type="free", source="site"):
    try:
        cursor.execute("""
            INSERT OR REPLACE INTO schedule_slots
                (pool_id, day_of_week, time_from, time_to, slot_type, source)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (pool_id, day_of_week, time_from, time_to, slot_type, source))
        con.commit()
    except sql.Error as e:
        print(f"[save_slot] Ошибка: {e}")
        con.rollback()


def update_pool_info(con, cursor, pool_id, description=None, length_m=None,
                     lanes=None, has_kids_pool=None, needs_certificate=None, has_sauna=None, phone=None):
    fields = {"description": description, "length_m": length_m, "lanes": lanes,
              "has_kids_pool": has_kids_pool, "needs_certificate": needs_certificate,
              "has_sauna": has_sauna, "phone": phone}
    try:
        for name, value in fields.items():
            if value is not None:
                cursor.execute(f"UPDATE pools SET {name} = ? WHERE pool_id = ?", (value, pool_id))
        cursor.execute("UPDATE pools SET parsed_at = ? WHERE pool_id = ?",
                       (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), pool_id))
        con.commit()
    except sql.Error as e:
        print(f"[update_pool_info] Ошибка: {e}")
        con.rollback()


def fill_missing_info(con, cursor, pool_id, **fields):
    try:
        for name, value in fields.items():
            if value is not None and name in ("description", "length_m", "lanes", "has_kids_pool",
                                              "needs_certificate", "has_sauna"):
                cursor.execute(f"UPDATE pools SET {name} = ? WHERE pool_id = ? AND {name} IS NULL", (value, pool_id))
        con.commit()
    except sql.Error as e:
        print(f"[fill_missing_info] Ошибка: {e}")
        con.rollback()


def has_rows(cursor, table, pool_id):
    if table not in ("prices", "schedule_slots"):
        return False
    cursor.execute(f"SELECT 1 FROM {table} WHERE pool_id = ? LIMIT 1", (pool_id,))
    return cursor.fetchone() is not None


def clear_tags(con, cursor, pool_id):
    try:
        cursor.execute("DELETE FROM tags WHERE pool_id = ?", (pool_id,))
        con.commit()
    except sql.Error as e:
        print(f"[clear_tags] Ошибка: {e}")
        con.rollback()


def save_tag(con, cursor, pool_id, tag):
    try:
        cursor.execute("INSERT OR IGNORE INTO tags (pool_id, tag) VALUES (?, ?)", (pool_id, tag))
        con.commit()
    except sql.Error as e:
        print(f"[save_tag] Ошибка: {e}")
        con.rollback()


def get_pools_without_coords(cursor):
    cursor.execute("SELECT pool_id, address FROM pools WHERE (lat IS NULL OR lon IS NULL) AND address != ''")
    return cursor.fetchall()


def update_pool_coords(con, cursor, pool_id, lat, lon, metro=None):
    try:
        cursor.execute("UPDATE pools SET lat = ?, lon = ? WHERE pool_id = ?", (lat, lon, pool_id))
        if metro:
            cursor.execute("UPDATE pools SET metro = ? WHERE pool_id = ?", (metro, pool_id))
        con.commit()
    except sql.Error as e:
        print(f"[update_pool_coords] Ошибка: {e}")
        con.rollback()


def _to_float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def load_pools_from_csv(con, cursor, path):
    if not os.path.exists(path):
        print(f"Файл со списком бассейнов не найден: {path}")
        return 0
    count = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if not row.get("name") or not row.get("url"):
                continue
            add_pool(con, cursor,
                     name=row["name"].strip(), url=row["url"].strip(),
                     address=row.get("address", "").strip(),
                     metro=row.get("metro", "").strip(),
                     chain=row.get("chain", "").strip(),
                     lat=_to_float(row.get("lat")), lon=_to_float(row.get("lon")),
                     data_type=row.get("data_type", "html").strip() or "html",
                     venue_type=row.get("venue_type", "pool").strip() or "pool")
            count += 1
    return count


def clear_manual_prices(con, cursor):
    try:
        cursor.execute("DELETE FROM prices WHERE source = 'manual'")
        con.commit()
    except sql.Error as e:
        print(f"[clear_manual_prices] Ошибка: {e}")
        con.rollback()


def load_manual_prices(con, cursor, path):
    if not os.path.exists(path):
        return 0
    count = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            pool_id = get_pool_id(cursor, row.get("pool_url", "").strip())
            if pool_id is None or not row.get("price"):
                continue
            save_price(con, cursor, pool_id,
                       kind=row["kind"].strip(),
                       price=int(row["price"]),
                       day_type=row.get("day_type", "any").strip() or "any",
                       time_from=row.get("time_from", "").strip(),
                       time_to=row.get("time_to", "").strip(),
                       category=row.get("category", "adult").strip() or "adult",
                       note=row.get("note", "").strip(),
                       source="manual")
            count += 1
    return count


def delete_pool(con, cursor, pool_id):
    for table in ("prices", "schedule_slots", "tags", "pool_metro"):
        cursor.execute(f"DELETE FROM {table} WHERE pool_id = ?", (pool_id,))
    cursor.execute("DELETE FROM pools WHERE pool_id = ?", (pool_id,))
    con.commit()


def load_prices_to_fill(con, cursor, path):

    if not os.path.exists(path):
        return 0
    count = 0
    removed = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            pool_id = get_pool_id(cursor, (row.get("pool_url") or "").strip())
            if pool_id is None:
                continue
            if (row.get("статус") or "").strip().lower() == "удалить":
                delete_pool(con, cursor, pool_id)
                removed += 1
                continue
            phone = (row.get("телефон") or "").strip()
            if phone:
                cursor.execute("UPDATE pools SET phone = ? WHERE pool_id = ?", (phone, pool_id))
                con.commit()
            note = (row.get("комментарий") or "").strip()
            for column, kind in (("разовое посещение, ₽", "single"), ("абонемент/карта от, ₽", "subscription")):
                digits = "".join(ch for ch in (row.get(column) or "") if ch.isdigit())
                if digits:
                    save_price(con, cursor, pool_id, kind=kind, price=int(digits), note=note, source="manual")
                    count += 1
    if removed:
        print(f"Убрано закрытых бассейнов (статус «удалить»): {removed}")
    return count


def count_rows(cursor, table):
    if table not in ("pools", "prices", "schedule_slots", "tags"):
        return 0
    return cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def get_pools_with_coords(cursor):
    cursor.execute("SELECT pool_id, lat, lon FROM pools WHERE lat IS NOT NULL AND lon IS NOT NULL")
    return cursor.fetchall()


def clear_pool_metro(con, cursor, pool_id):
    cursor.execute("DELETE FROM pool_metro WHERE pool_id = ?", (pool_id,))
    con.commit()


def save_pool_metro(con, cursor, pool_id, station, distance_m, walk_min):
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO pool_metro (pool_id, station, distance_m, walk_min) VALUES (?, ?, ?, ?)",
            (pool_id, station, distance_m, walk_min))
        con.commit()
    except sql.Error as e:
        print(f"[save_pool_metro] Ошибка: {e}")
        con.rollback()
