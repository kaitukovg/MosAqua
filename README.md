<<<<<<< HEAD
# Поиск бассейнов в Москве (курсовая работа)

Веб-сервис для подбора бассейнов, фитнес-клубов с бассейном и термальных комплексов Москвы по станциям метро, времени, цене, параметрам чаши и текстовому описанию.

## Структура проекта

- `app.py` — веб-сервер Flask (`/`, `/coverage`, `/api/ai-recommend`) и логика поиска/фильтрации по `pools.db`.
- `ai_assistant.py` — AI-рекомендации по выбранным станциям (Gemini → OrcaRouter → локальный отчёт по БД).
- `db.py` — схема SQLite (`pools.db`), функции чтения/записи и загрузка CSV.
- `geo.py` — справочник станций метро, расчёт пешей доступности (гаверсинус), карта покрытия и геокодер OpenStreetMap Nominatim.
- `text_analysis.py` — NLP-модуль: лемматизация (`pymorphy3`), TF-IDF-теги и семантический поиск (`rubert-tiny2` с fallback на TF-IDF).
- `parsers.py` — все парсеры в одном файле: HTTP-сессия и дедупликация по адресу, отдельные сайты (Атлант, Динамо, Vitasport, Москомспорт), каталоги (`basseiny.online`, OpenStreetMap), CSV-списки и динамический Selenium-парсер.
- `main.py` — запуск полного цикла обновления базы (`парсеры → ручные цены → гео → теги`).
- `templates` — HTML-шаблоны интерфейса (`index.html` и `coverage.html`).
- `data` — справочник станций метро (`metro_stations.csv`) и исходные CSV-таблицы для парсинга.
- `pools.db` — готовая база данных SQLite.

## Быстрый запуск

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows
pip install -r requirements.txt
python app.py
```

После запуска откройте в браузере:
- `http://127.0.0.1:5000` — подбор бассейнов и AI-помощник;
- `http://127.0.0.1:5000/coverage` — карта и аналитика покрытия станций метро.

## Обновление базы данных (при необходимости)

```bash
python main.py                              
python main.py selenium https://chayka-sport.ru  
python text_analysis.py                     
=======
# MosAqua
Курсовая работа по дисциплине "Анализ данных": парсинг бассейнов Москвы
>>>>>>> fc8b5b68e5a8245dd68af3059fd685e2234040b4
