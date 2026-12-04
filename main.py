import logging
import os
import sys

import db
import geo
import parsers
import text_analysis

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(BASE_DIR, "pools_parser.log"), encoding="utf-8"),
        logging.StreamHandler(),
    ],
)


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("selenium", "parse-selenium"):
        target_url = sys.argv[2] if len(sys.argv) > 2 else "https://chayka-sport.ru"
        print(f"--- Тестовый запуск динамического парсера Selenium для: {target_url} ---")
        res = parsers.parse_pool_dynamic(target_url)
        if res:
            print(f"Заголовок: {res['title']}")
            print(f"Длина чаши: {res['length_m']} м, дорожек: {res['lanes']}")
            print(f"Сауна: {bool(res['has_sauna'])}, Детский: {bool(res['has_kids'])}")
            print(f"Цен в DOM: {len(res['prices'])}")
            for p in res["prices"][:3]:
                print(f"  * {p['kind']}: {p['price']} руб.")
        else:
            print("Не удалось извлечь данные.")
        return

    con, cur = db.connect()
    db.create_tables(con, cur)
    added = db.load_pools_from_csv(con, cur, os.path.join(DATA_DIR, "pools_seed.csv"))
    logging.info(f"Бассейнов в списке (csv): {added}")
    con.close()

    parsers.parse_all()

    con, cur = db.connect()
    db.clear_manual_prices(con, cur)
    manual = db.load_manual_prices(con, cur, os.path.join(DATA_DIR, "manual_prices.csv"))
    logging.info(f"Цен из ручного файла: {manual}")
    filled = db.load_prices_to_fill(con, cur, os.path.join(DATA_DIR, "prices_to_fill.csv"))
    logging.info(f"Цен из таблицы prices_to_fill.csv: {filled}")
    con.close()

    try:
        geo.fill_pool_coords()
    except Exception as e:
        logging.error(f"Не удалось определить координаты бассейнов: {e}")

    try:
        logging.info(f"Привязок бассейн-метро: {geo.link_all()}")
    except Exception as e:
        logging.error(f"Не удалось привязать бассейны к метро: {e}")

    try:
        logging.info(f"Тегов записано: {text_analysis.make_tags()}")
    except Exception as e:
        logging.error(f"Не удалось построить теги: {e}")

    con, cur = db.connect()
    logging.info(
        f"В базе: бассейнов - {db.count_rows(cur, 'pools')}, "
        f"цен - {db.count_rows(cur, 'prices')}, "
        f"слотов расписания - {db.count_rows(cur, 'schedule_slots')}"
    )
    con.close()


if __name__ == "__main__":
    main()
