# Опис семантичного шару метрик (Semantic Layer)

**Предметна область:** Управління енергетичними системами (Energy System Management)  
**Проєкт:** Domain Knowledge Hub (Лабораторна робота 12, Результат 4)  
**Файл конфігурації метрик:** `infra/semantic/metrics.yml`  
**Модуль компіляції SQL:** `src/semantic/compiler.py`  
**Формат:** Declarative Metrics Specification (сумісний з парадигмами Cube / dbt Semantic Layer)

---

## 1. Концепція семантичного шару

Семантичний шар виступає абстракцією між фізичною схемою зберігання даних (зіркова схема DuckDB) та споживачами аналітики (BI-панелі, LLM-агенти Text-to-SQL, дата-аналітики). 
Головні переваги:
1. **Єдине джерело істини (Single Source of Truth):** Формули розрахунку метрик (наприклад, рівень обмеження ВДЕ або сальдований небаланс) зафіксовані декларативно в одному місці (`metrics.yml`), усуваючи розбіжності між різними аналітичними звітами.
2. **Безпека та уникнення помилок агрегації:** Неадитивні та напівадитивні міри (КВВП, середні резерви) захищені правильними правилами згортання.
3. **Управління життєвим циклом та даними (Data Governance):** Кожна метрика має призначеного бізнес-власника (Owner), дату верифікації та офіційний статус.

---

## 2. Каталог та специфікація метрик (Критерії C1, C4)

У файлі `infra/semantic/metrics.yml` формалізовано 6 ключових бізнес-метрик:

| ID метрики | Назва та визначення | Формула | Одиниця | Власник (Owner) | Дата перегляду | Статус |
| :--- | :--- | :--- | :---: | :--- | :---: | :---: |
| `total_generation_mwh` | **Загальний виробіток електроенергії:** Сумарний фактичний обсяг відпущеної електроенергії генеруючими активами. | `ROUND(SUM(f.actual_mwh), 2)` | МВт·год | Диспетчерська дирекція ОСП | 2026-11-20 | `VERIFIED_PRODUCTION` |
| `net_imbalance_mwh` | **Сальдований небаланс енергосистеми:** Алгебраїчна сума різниць фактичної та договірної потужності ($\Delta P = P_{факт} - P_{план}$). | `ROUND(SUM(f.imbalance_mwh), 2)` | МВт·год | Адміністратор розрахунків ринку | 2026-11-20 | `VERIFIED_PRODUCTION` |
| `renewable_curtailment_rate_pct` | **Рівень диспетчерського обмеження ВДЕ:** Відношення обмеженої енергії СЕС/ВЕС до суми виробленої та обмеженої енергії. | `ROUND((SUM(f.curtailment_mwh) / (SUM(f.actual_mwh) + SUM(f.curtailment_mwh))) * 100.0, 2)` | % | Відділ інтеграції ВДЕ ОСП | 2026-11-20 | `VERIFIED_PRODUCTION` |
| `total_imbalance_settlement_cost_eur` | **Сумарні витрати на врегулювання небалансів:** Загальний фінансовий обсяг плати за небаланси на балансуючому ринку. | `ROUND(SUM(f.imbalance_settlement_cost_eur), 2)` | EUR | Департамент фінансових розрахунків | 2026-11-20 | `VERIFIED_PRODUCTION` |
| `evening_peak_reserve_margin_mw` | **Середній резерв у вечірній пік:** Середня доступна потужність оперативних резервів (FCR/aFRR) під час вечірнього піку навантаження. | `ROUND(AVG(f.reserve_capacity_available_mw), 2)` | МВт | Служба операційної надійності | 2026-11-20 | `VERIFIED_PRODUCTION` |
| `nuclear_baseload_share_pct` | **Частка атомної генерації в балансі:** Питома вага виробітку АЕС у загальному енергетичному міксі енергосистеми. | `ROUND((SUM(CASE WHEN t.class_name = 'NuclearPowerPlant' THEN f.actual_mwh ELSE 0 END) / SUM(f.actual_mwh)) * 100.0, 2)` | % | Відділ стратегічного балансування | 2026-11-20 | `VERIFIED_PRODUCTION` |

---

## 3. Генерація SQL за назвою метрики (Критерій C2)

Модуль `src/semantic/compiler.py` реалізує програмний компілятор `compile_metric_sql(metric_id, group_by, where_clauses)`.
Компілятор автоматично:
* Визначає необхідні для запиту таблиці вимірів за префіксом поля групування (`l.` $\to$ `dim_location`, `t.` $\to$ `dim_taxonomy`, `tm.` $\to$ `dim_time`, `a.` $\to$ `dim_asset`).
* Додає обов'язкові доменні фільтри з конфігурації метрики (наприклад, фільтр `t.domain_category = 'GenerationAsset'` для генерації).
* Формує безпечний синтаксично оптимізований SQL-запит для DuckDB.

Приклад виклику через CLI:
```bash
uv run python src/semantic/compiler.py --compile total_generation_mwh l.region_name
```
Згенерований SQL:
```sql
SELECT 
    l.region_name, 
    ROUND(SUM(f.actual_mwh), 2) AS total_generation_mwh
FROM fact_dispatch_events f 
    JOIN dim_location l ON f.location_key = l.location_key 
    JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
WHERE t.domain_category = 'GenerationAsset'
GROUP BY l.region_name
ORDER BY l.region_name;
```

---

## 4. Верифікація узгодженості: перевірка результатів різними шляхами (Критерій C3)

Для підтвердження відсутності аномалій та семантичної точності реалізовано автоматизований тест узгодженості двох аналітичних питань, обчислених двома принципово різними шляхами:
1. **Шлях A:** Ручний довільний запит дата-інженера (Ad-hoc Raw SQL) з прямими об'єднаннями та явною логікою.
2. **Шлях B:** Автоматична кодогенерація через компілятор семантичного шару за ідентифікатором метрики.

### Результати тесту (`uv run python src/semantic/compiler.py --verify`):

#### Питання 1. Виробіток електроенергії за регіонами (`total_generation_mwh` по `region_name`)
* **Шлях A (Ad-hoc Raw SQL):**
  * Західний: 3,439,245.90 МВт·год
  * Південний: 37,847.84 МВт·год
  * Східний: 238,562.90 МВт·год
  * Центральний: 419,016.12 МВт·год
* **Шлях B (Semantic Layer Compilation):**
  * Західний: 3,439,245.90 МВт·год
  * Південний: 37,847.84 МВт·год
  * Східний: 238,562.90 МВт·год
  * Центральний: 419,016.12 МВт·год
* **Розбіжність:** $\Delta = 0.000000\%$. Повний збіг.

#### Питання 2. Сальдований небаланс за класами таксономії (`net_imbalance_mwh` по `class_name`)
* **Шлях A (Ad-hoc Raw SQL):**
  * HydroPowerPlant: +585.49 МВт·год
  * IndustrialConsumer: -524.45 МВт·год
  * NuclearPowerPlant: +15,369.71 МВт·год
  * PumpedHydroStorage: +140.93 МВт·год
  * ResidentialConsumer: +459.99 МВт·год
  * SolarPowerPlant: +3,625.55 МВт·год
  * ThermalPowerPlant: -794.59 МВт·год
  * WindPowerPlant: -102.49 МВт·год
* **Шлях B (Semantic Layer Compilation):**
  * HydroPowerPlant: +585.49 МВт·год
  * IndustrialConsumer: -524.45 МВт·год
  * NuclearPowerPlant: +15,369.71 МВт·год
  * PumpedHydroStorage: +140.93 МВт·год
  * ResidentialConsumer: +459.99 МВт·год
  * SolarPowerPlant: +3,625.55 МВт·год
  * ThermalPowerPlant: -794.59 МВт·год
  * WindPowerPlant: -102.49 МВт·год
* **Розбіжність:** $\Delta = 0.000000\%$. Повний збіг.

Тест підтверджує, що семантичний шар усуває людські помилки пропуску фільтрів або некоректних об'єднань без втрати швидкодії та точності.
