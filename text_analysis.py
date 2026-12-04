import re

import pymorphy3
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

import db

morph = pymorphy3.MorphAnalyzer()
_lemma_cache = {}

STOP_WORDS = {
    "и", "в", "на", "с", "по", "для", "от", "до", "из", "за", "к", "о", "об", "при", "не", "или", "а", "но",
    "это", "как", "что", "быть", "весь", "свой", "наш", "ваш", "который", "также", "очень", "можно",
    "бассейн", "москва", "метро", "адрес", "находиться", "ул", "улица", "дом", "стр", "корп",
}


def lemmatize(text):
    lemmas = []
    for word in re.findall(r"[а-яё]+", text.lower().replace("ё", "е")):
        if word not in _lemma_cache:
            _lemma_cache[word] = morph.parse(word)[0].normal_form
        lemma = _lemma_cache[word]
        if len(lemma) > 2 and lemma not in STOP_WORDS:
            lemmas.append(lemma)
    return lemmas


def pool_text(pool):

    parts = [pool["name"] or "", pool["description"] or ""]
    if pool["has_sauna"]:
        parts.append("сауна баня парная")
    if pool["length_m"]:
        parts.append(f"бассейн {pool['length_m']} метров")
        if pool["length_m"] >= 50:
            parts.append("длинный олимпийский спортивный бассейн для тренировок")
    if pool["lanes"]:
        parts.append(f"{pool['lanes']} дорожек")
    if pool["has_kids_pool"]:
        parts.append("детский бассейн для детей")
    if pool["needs_certificate"] == 0:
        parts.append("без справки")
    venue = pool["venue_type"] if "venue_type" in pool.keys() else "pool"
    if venue == "fitness":
        parts.append("фитнес клуб тренажерный зал групповые программы")
    elif venue == "spa":
        parts.append("спа отдых релакс термальный комплекс")
    return " ".join(parts)


def make_tags(top_n=5):
    import sqlite3
    con, cur = db.connect()
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    pools = cur.execute("SELECT * FROM pools").fetchall()
    if len(pools) < 2:
        con.close()
        return 0

    docs = [" ".join(lemmatize(pool_text(p))) for p in pools]
    vectorizer = TfidfVectorizer(max_df=0.7)
    matrix = vectorizer.fit_transform(docs)
    words = vectorizer.get_feature_names_out()

    count = 0
    for i, pool in enumerate(pools):
        row = matrix[i].toarray()[0]
        best = row.argsort()[::-1][:top_n]
        db.clear_tags(con, cur, pool["pool_id"])
        for j in best:
            if row[j] > 0:
                db.save_tag(con, cur, pool["pool_id"], words[j])
                count += 1
    con.close()
    return count


def rank(query, texts):
    if not texts:
        return []
    docs = [" ".join(lemmatize(t)) for t in texts]
    query_lemmas = " ".join(lemmatize(query))
    if not query_lemmas:
        return [0.0] * len(texts)
    vectorizer = TfidfVectorizer()
    matrix = vectorizer.fit_transform(docs + [query_lemmas])
    return [float(x) for x in cosine_similarity(matrix[-1], matrix[:-1])[0]]


if __name__ == "__main__":
    print(lemmatize("Бассейн с сауной и детскими дорожками"))
    print(make_tags(), "тегов записано")
