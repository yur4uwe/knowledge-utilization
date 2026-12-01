"""Generate frozen, synthetic interactions from authored intent and relevance cases."""

import json
import random
from datetime import date, timedelta

from src.reco.catalog import DATA, Catalog


SEED = 16
VALIDATION = date(2026, 11, 11)
TEST = date(2026, 11, 21)

# The numbers refer to source document numbers in data/kb/. Relevance is authored
# independently of graph edges, vector scores and generator popularity.
INTENTS = (
    ("frequency", (1, 2, 29), (
        "Регулювання частоти: огляд", "Первинне регулювання та резерви",
        "Як резерви й інерція стримують відхилення частоти?",
        "Які довідкові матеріали пояснюють реакцію системи на спад частоти?",
    )),
    ("frequency", (2, 1), (
        "Швидкість зміни частоти", "Синтетична інерція інверторів",
        "Де почитати про RoCoF і роль інерції?",
        "Чим інерційна реакція відрізняється від частотного резерву?",
    )),
    ("frequency", (29, 1), (
        "Турбіни і FCR", "Статизм регулятора швидкості",
        "Роль регулятора турбіни в первинному резерві",
        "Які матеріали пояснюють внесок турбін у підтримку частоти?",
    )),
    ("storage", (11, 1), (
        "Огляд резервів для накопичувачів", "Швидкий частотний резерв",
        "Як батареї допомагають балансувати енергосистему?",
        "Потрібен вступ до участі акумуляторів у частотному резерві",
    )),
    ("renewables", (13,), (
        "Прогноз генерації фотоелектричних станцій", "Прогнози СЕС на добу",
        "Де пояснено оцінку виробітку сонячних станцій наперед?",
        "Як хмарність впливає на планування сонячної генерації?",
    )),
    ("renewables", (14,), (
        "Зменшення виробітку ВЕС", "Аеродинамічний слід вітротурбін",
        "Чому вітропарк іноді обмежує виробіток?",
        "Де прочитати про втрати від взаємного впливу вітрових турбін?",
    )),
    ("transformers", (6, 7), (
        "Діагностика трансформатора за оливою", "Аналіз розчинених газів",
        "Які довідники пояснюють інтерпретацію газів у трансформаторній оливі?",
        "Як пов’язані DGA та оцінка стану ізоляції?",
    )),
    ("transformers", (7, 6), (
        "Діагностика за методом Дюваля", "Трикутник Дюваля для газового аналізу",
        "Де почитати про графічні методи оцінки результатів DGA?",
        "Потрібне джерело про класифікацію дефектів із газових співвідношень",
    )),
    ("network", (5, 22), (
        "Топологія підстанцій", "Схеми комутації високої напруги",
        "Які матеріали стосуються структури розподільчих пристроїв?",
        "Де знайти огляд схем підстанцій і регулювання напруги?",
    )),
    ("network", (15,), (
        "Транскордонні перетоки постійним струмом", "Міжсистемні вставки HVDC",
        "Потрібен огляд з’єднання мереж лініями постійного струму",
        "Як перетворювачі HVDC використовують для обміну між мережами?",
    )),
    ("market", (17, 1), (
        "Енергоринок і балансування", "Ціни небалансів",
        "Що почитати про розрахунки за відхилення фактичної генерації?",
        "Де пояснено врегулювання небалансів та зв’язок із резервами?",
    )),
    ("quality", (30, 22), (
        "Показники якості електроенергії", "Спотворення струму й напруги",
        "Які джерела пояснюють гармоніки та якість електроенергії?",
        "Де прочитати про THD і методи підтримки якості напруги?",
    )),
)


def generate():
    rng = random.Random(SEED)
    catalog = Catalog()
    by_number = {int(doc_id[3:5]): doc_id for doc_id in catalog.documents}
    rows = []

    def event(user, cohort, when, intent, wording):
        topic, targets, queries = INTENTS[intent]
        eligible = catalog.eligible("public", when)
        relevant = {by_number[target]: 2 if i == 0 else 1 for i, target in enumerate(targets)
                    if by_number[target] in eligible}
        # A popularity skew and occasional exploratory clicks are deliberate.
        population = list(eligible)
        weights = [6 if doc_id == by_number[1] else 1 for doc_id in population]
        click = rng.choices(population, weights=weights)[0]
        if relevant and rng.random() < .8:
            click = rng.choices(list(relevant), weights=list(relevant.values()))[0]
        rows.append({
            "user": user, "cohort": cohort, "time": when.isoformat(), "role": "public",
            "topic": topic, "query": queries[wording], "clicked": click, "relevant": relevant,
        })

    for intent in range(len(INTENTS)):
        for member in range(4):
            user = f"user-{intent * 4 + member + 1:03}"
            alternate = (intent + 1 + rng.randrange(len(INTENTS) - 1)) % len(INTENTS)
            for offset in (0, 3, 6):
                interest = alternate if offset == 3 else intent
                event(user, "warm", VALIDATION - timedelta(days=10 + offset + member), interest, 0)
            event(user, "warm", VALIDATION + timedelta(days=member), intent, 1)
            event(user, "warm", TEST + timedelta(days=member), intent, 2 + member % 2)
        for member in range(2):
            event(f"new-{intent * 2 + member + 1:03}", "new_user",
                  TEST + timedelta(days=4 + member), intent, 2 + member)

    for intent in (3, 10, 11):
        for member in range(4):
            event(f"user-{intent * 4 + member + 1:03}", "new_document",
                  TEST + timedelta(days=7 + member), intent, 3 - member % 2)

    rows.sort(key=lambda row: (row["time"], row["user"]))
    return [{"id": f"session-{i:03}", **row} for i, row in enumerate(rows, 1)]


if __name__ == "__main__":
    rows = generate()
    with (DATA / "interactions.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Generated {len(rows)} synthetic sessions (seed {SEED}).")
