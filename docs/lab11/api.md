# Документація REST API: Domain Knowledge Hub RAG Service (Результат 3)

## 1. Загальний огляд сервісу

Сервіс `src/api/main.py` реалізований на фреймворку **FastAPI** та сервері **Uvicorn**. Він надає стандартизований інтерфейс для виконання технічних RAG-запитів над базою знань ОЕС України з підтримкою:
1. Автоматичного вилучення та валідації джерел і цитат `[id]`.
2. Опційного доповнення промпту топологічним підграфом онтології (Knowledge Graph).
3. Автентифікації за API-ключами та рольового розмежування доступу (RBAC) до рівнів чутливості документів (`public`, `internal`, `restricted`).
4. Захисту від перевантаження (Sliding-window Rate Limiting) з поверненням HTTP 429.
5. Суворої валідації вхідних даних (Pydantic v2).

Сервіс генерує інтерактивну OpenAPI документацію Swagger UI за адресою: `http://localhost:8000/docs`.

---

## 2. Модель автентифікації та ролі (RBAC)

Автентифікація виконується передачею API-ключа через заголовок `X-API-Key` або `Authorization: Bearer <key>`.

| Роль | API Ключ | Дозволені рівні чутливості (`sensitivity`) | Опис ролі |
|:---|:---|:---:|:---|
| **Public Guest** | `key-public-demo` | `public` | Базовий публічний доступ до відкритих регламентів та стандартів. |
| **Grid Operator** | `key-operator-demo` | `public`, `internal` | Диспетчер енерговузла; доступ до внутрішніх оперативних інструкцій. |
| **Chief Admin** | `key-admin-demo` | `public`, `internal`, `restricted` | Головний інженер / диспетчер ОЕС; повний доступ, включно з безпековими звітами. |

При відсутності або невалідності ключа сервіс повертає **`401 Unauthorized`**.

---

## 3. Специфікація ендпоінтів

### 3.1. `POST /ask` — Виконання RAG-запиту

Приймає запит інженера, виконує гібридний пошук з фільтрацією за роллю користувача, генерує відповідь через LLM та валідує цитати.

#### Схема запиту (`AskRequest`):
```json
{
  "query": "Яка номінальна частота синхронної зони ENTSO-E та діапазон нормального стану?",
  "include_graph": false,
  "top_k": 5
}
```

#### Схема відповіді (`AskResponse`):
```json
{
  "query": "Яка номінальна частота синхронної зони ENTSO-E та діапазон нормального стану?",
  "response": "Номінальна частота синхронної зони континентальної Європи становить 50.00 Гц [doc01_entsoe_frequency_c01_p1]...",
  "user_role": "operator",
  "sources": [
    {
      "id": "doc01_entsoe_frequency_c01_p1",
      "title": "Регулювання частоти та потужності в синхронній зоні ENTSO-E",
      "section": "1. Стандартні параметри частоти",
      "sensitivity": "public",
      "score": 0.0328
    }
  ],
  "citations": ["doc01_entsoe_frequency_c01_p1"],
  "valid_citations": ["doc01_entsoe_frequency_c01_p1"],
  "hallucinated_citations": [],
  "citation_accuracy": 1.0,
  "is_abstention": false,
  "latency_ms": 3440.87,
  "tokens": {
    "input": 14534,
    "output": 111,
    "total": 14645
  }
}
```

---

### 3.2. `GET /health` — Стан працездатності та підключень

Повертає статус бекенду, індексу корпусу та з'єднання з Neo4j 5.x.

#### Приклад відповіді:
```json
{
  "status": "healthy",
  "timestamp": "2026-11-17T21:40:00Z",
  "corpus_chunks_indexed": 223,
  "neo4j_connected": true,
  "neo4j_nodes": 154
}
```

---

### 3.3. `GET /sources/{source_id}` — Отримання повного фрагмента документа

Повертає метадані та повний текст фрагмента. Якщо рівень чутливості фрагмента перевищує права ролі клієнта, повертається **`403 Forbidden`**.

#### Приклад успішної відповіді (`200 OK`):
```json
{
  "id": "doc01_entsoe_frequency_c01_p1",
  "doc_id": "doc01_entsoe_frequency",
  "title": "Регулювання частоти та потужності в синхронній зоні ENTSO-E",
  "section": "1. Стандартні параметри частоти",
  "sensitivity": "public",
  "date": "2026-01-15",
  "source_url": "https://www.entsoe.eu/network_codes/sys-ops/",
  "text": "Синхронна зона континентальної Європи (ENTSO-E Regional Group Continental Europe) функціонує на номінальній частоті 50.00 Гц..."
}
```

---

## 4. Коди помилок та обробка винятків

| HTTP Код | Назва помилки | Причина виникнення | Приклад тіла відповіді |
|:---:|:---|:---|:---|
| **400** | Bad Request | Некоректні параметри запиту | `{"detail": "Query must contain at least 3 characters"}` |
| **401** | Unauthorized | Відсутній або недійсний заголовок `X-API-Key` | `{"detail": "Invalid API Key provided."}` |
| **403** | Forbidden | Спроба доступу до джерела з рівнем `restricted` роллю `public` | `{"detail": "Access denied: chunk has sensitivity 'restricted'..."}` |
| **404** | Not Found | Фрагмент документа з вказаним ID не існує | `{"detail": "Source chunk 'unknown_id' not found..."}` |
| **422** | Unprocessable Entity | Помилка валідації схеми Pydantic | `{"detail": [{"loc": ["body", "query"], "msg": "Field required"}]}` |
| **429** | Too Many Requests | Перевищено ліміт запитів (20 запитів на хвилину) | `{"detail": "Rate limit exceeded (20 requests/min). Please try again in 48 seconds."}` |

---

## 5. Практичні приклади викликів (cURL)

### 5.1. Перевірка статусу системи (`GET /health`)
```bash
curl -X GET "http://localhost:8000/health"
```

### 5.2. Виконання запиту від імені ролі Оператора (`POST /ask`)
```bash
curl -X POST "http://localhost:8000/ask" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: key-operator-demo" \
  -d '{
    "query": "Яка номінальна частота синхронної зони ENTSO-E?",
    "include_graph": false,
    "top_k": 3
  }'
```

### 5.3. Демонстрація розмежування прав (RBAC): Доступ до закритого джерела
1. Спроба публічного користувача отримати доступ до закритого фрагмента (`restricted`):
```bash
# Повертає 403 Forbidden
curl -i -X GET "http://localhost:8000/sources/doc26_iec_62443_ot_security_c01_p1" \
  -H "X-API-Key: key-public-demo"
```

2. Успішний доступ адміністратора до того самого фрагмента:
```bash
# Повертає 200 OK з повним вмістом
curl -i -X GET "http://localhost:8000/sources/doc26_iec_62443_ot_security_c01_p1" \
  -H "X-API-Key: key-admin-demo"
```

### 5.4. Демонстрація ліміту запитів (Rate Limiting HTTP 429)
```bash
# При відправці понад 20 запитів за 60 секунд:
for i in {1..22}; do
  curl -s -o /dev/null -w "%{http_code}\n" -X GET "http://localhost:8000/sources/doc01_entsoe_frequency_c01_p1" \
    -H "X-API-Key: key-public-demo"
done
# На 21-му запиті повертає: 429 Too Many Requests з заголовком Retry-After
```
