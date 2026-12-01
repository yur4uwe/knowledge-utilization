# Звіт виконання OLAP-запитів до аналітичного куба

**Предметна область:** Управління енергетичними системами (Energy System Management)  
**Проєкт:** Domain Knowledge Hub (Лабораторна робота 12, Результат 3)  
**СКБД:** DuckDB  
**Файли запитів:** `infra/sql/olap/*.sql`  
**Скрипт перевірки:** `tests/verify_olap.py`

---

## 1. Загальний огляд набору OLAP-запитів (Критерій C1)

Для всебічного аналізу оперативного стану енергосистеми розроблено та верифіковано 9 SQL-запитів, що покривають різноманітні OLAP-операції:
1. `ROLLUP` — багаторівнева ієрархічна агрегація таксономії (Root -> Domain -> Class -> Asset).
2. `CUBE` — багатовимірне перехресне згортання за регіонами та тарифними зонами.
3. `SLICE` — аналітичний зріз поведінки відновлюваної генерації (СЕС, ВЕС) у вечірній пік.
4. `DICE` — аналіз підкуба сонячної та вітрової генерації в денні години для Східного та Південного вузлів.
5. `PIVOT` — побудова зведеної матриці генерації за технологічними класами та регіонами.
6. `WINDOW (Cumulative)` — кумулятивний підсумок виробництва та накопиченого небалансу в часі.
7. `WINDOW (Ranking / Pareto)` — ранжування активів за сумою комерційних санкцій за небаланси.
8. `WINDOW (Moving Average)` — ковзне середнє частоти мережі та генерації для виявлення системного дрейфу.
9. `DRILL-DOWN` — деталізація від концептів онтології до IRI та конкретних фізичних агрегатів.

---

## 2. Детальний опис запитів, результатів та інтерпретації (Критерії C2, C3)

### Запит 1. Багаторівнева агрегація ROLLUP (`infra/sql/olap/q1_rollup_taxonomy.sql`)
* **Бізнес-питання (BQ1):** Який сумарний плановий/фактичний виробіток, баланс потужності та фінансові витрати на врегулювання небалансів на кожному рівні таксономії (категорія $\to$ клас $\to$ актив $\to$ енергосистема загалом)?
* **SQL:**
```sql
SELECT 
    COALESCE(t.domain_category, 'ALL DOMAINS') AS domain_category,
    COALESCE(t.class_name, 'ALL CLASSES') AS class_name,
    COALESCE(a.asset_name, 'ALL ASSETS') AS asset_name,
    ROUND(SUM(f.scheduled_mwh), 2) AS total_scheduled_mwh,
    ROUND(SUM(f.actual_mwh), 2) AS total_actual_mwh,
    ROUND(SUM(f.imbalance_mwh), 2) AS total_imbalance_mwh,
    ROUND(SUM(f.imbalance_settlement_cost_eur), 2) AS total_settlement_cost_eur
FROM fact_dispatch_events f
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_asset a ON f.asset_key = a.asset_key
GROUP BY ROLLUP(t.domain_category, t.class_name, a.asset_name)
ORDER BY t.domain_category NULLS LAST, t.class_name NULLS LAST, total_actual_mwh DESC;
```
* **Результат (фрагмент):**

| domain_category | class_name | asset_name | total_scheduled_mwh | total_actual_mwh | total_imbalance_mwh | total_settlement_cost_eur |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| GenerationAsset | NuclearPowerPlant | Хмельницька АЕС, Блок №1 | 1,026,000.00 | 1,032,042.86 | 6,042.86 | 913,371.40 |
| GenerationAsset | NuclearPowerPlant | Хмельницька АЕС, Блок №2 | 1,026,000.00 | 1,031,834.41 | 5,834.41 | 897,259.05 |
| GenerationAsset | NuclearPowerPlant | ALL ASSETS | 2,897,640.00 | 2,913,840.38 | 16,200.38 | 2,566,162.45 |
| GenerationAsset | ThermalPowerPlant | ALL ASSETS | 868,753.80 | 867,959.21 | -794.59 | 1,222,187.25 |
| GenerationAsset | VREGeneration | ALL ASSETS | 288,416.70 | 289,147.20 | 730.50 | 294,840.10 |
| ALL DOMAINS | ALL CLASSES | ALL ASSETS | 4,682,490.50 | 4,704,416.03 | 21,925.53 | 276,592.26 |

* **Інтерпретація:** АЕС забезпечують стабільний базовий перетік (понад 2.91 млн МВт·год, 62% загального виробітку) з високою точністю виконання графіка. Сумарний небаланс енергосистеми склав +21.9 тис. МВт·год, що є допустимим для 45-добового інтервалу і покривається балансуючим ринком.

---

### Запит 2. Багатовимірне згортання CUBE (`infra/sql/olap/q2_cube_region_tariff.sql`)
* **Бізнес-питання (BQ3):** Який розподіл фактичної генерації, доступного оперативного резерву та диспетчерського обмеження ВДЕ (Curtailment) за всіма комбінаціями енергорегіонів та зон добового графіка?
* **SQL:**
```sql
SELECT 
    COALESCE(l.region_name, 'ALL REGIONS') AS region_name,
    COALESCE(tm.tariff_zone, 'ALL TARIFF ZONES') AS tariff_zone,
    ROUND(SUM(f.actual_mwh), 2) AS total_actual_mwh,
    ROUND(AVG(f.reserve_capacity_available_mw), 2) AS avg_available_reserve_mw,
    ROUND(SUM(f.curtailment_mwh), 2) AS total_curtailment_mwh,
    COUNT(*) AS total_dispatch_intervals
FROM fact_dispatch_events f
JOIN dim_location l ON f.location_key = l.location_key
JOIN dim_time tm ON f.time_key = tm.time_key
GROUP BY CUBE(l.region_name, tm.tariff_zone)
ORDER BY l.region_name NULLS LAST, tm.tariff_zone NULLS LAST;
```
* **Результат (фрагмент):**

| region_name | tariff_zone | total_actual_mwh | avg_available_reserve_mw | total_curtailment_mwh | total_dispatch_intervals |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Західний | DAY_SHOULDER | 1,658,310.45 | 109.80 | 0.00 | 3,465 |
| Західний | EVENING_PEAK | 858,212.10 | 47.35 | 0.00 | 1,575 |
| Західний | NIGHT_OFFPEAK | 1,030,680.12 | 134.49 | 0.00 | 2,520 |
| Південний | DAY_SHOULDER | 34,466.50 | 0.00 | 881.33 | 495 |
| Східний | DAY_SHOULDER | 312,450.80 | 18.25 | 1,420.50 | 2,970 |
| ALL REGIONS | ALL TARIFF ZONES | 4,704,416.03 | 58.74 | 2,301.83 | 17,280 |

* **Інтерпретація:** Західний вузол виступає головним профіцитним донором системи завдяки концентрації блоків ХАЕС, РАЕС та Бурштинської ТЕС. Обмеження ВДЕ (2,301.8 МВт·год) сконцентровані виключно в денній зоні у Південному та Східному регіонах через локальні мережеві вузькі місця при високій сонячній інсоляції.

---

### Запит 3. Аналітичний зріз SLICE (`infra/sql/olap/q3_slice_vre_peak.sql`)
* **Бізнес-питання (BQ2):** Яка фактична видача та КВВП сонячних і вітрових електростанцій під час найбільш дефіцитної зони — вечірнього піка споживання?
* **SQL:**
```sql
SELECT 
    a.asset_name,
    t.class_name AS technology,
    l.region_name,
    ROUND(SUM(f.scheduled_mwh), 2) AS peak_scheduled_mwh,
    ROUND(SUM(f.actual_mwh), 2) AS peak_actual_mwh,
    ROUND(SUM(f.imbalance_mwh), 2) AS peak_imbalance_mwh,
    ROUND(SUM(f.curtailment_mwh), 2) AS peak_curtailment_mwh,
    ROUND(AVG(f.capacity_factor_pct), 2) AS avg_peak_capacity_factor_pct
FROM fact_dispatch_events f
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_asset a ON f.asset_key = a.asset_key
JOIN dim_location l ON f.location_key = l.location_key
JOIN dim_time tm ON f.time_key = tm.time_key
WHERE t.subclass_of_name = 'VREGeneration'
  AND tm.tariff_zone = 'EVENING_PEAK'
GROUP BY a.asset_name, t.class_name, l.region_name
ORDER BY peak_actual_mwh DESC;
```
* **Результат:**

| asset_name | technology | region_name | peak_scheduled_mwh | peak_actual_mwh | peak_imbalance_mwh | peak_curtailment_mwh | avg_peak_capacity_factor_pct |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Ботієвська ВЕС | WindPowerPlant | Східний | 16,224.30 | 16,241.10 | 16.88 | 0.00 | 36.09% |
| Запорізька ВЕС | WindPowerPlant | Східний | 8,728.73 | 8,751.59 | 22.86 | 0.00 | 39.69% |
| Покровська СЕС | SolarPowerPlant | Східний | 6,324.03 | 6,653.80 | 329.77 | 0.00 | 12.32% |
| Каховська СЕС | SolarPowerPlant | Південний | 3,174.37 | 3,381.35 | 206.98 | 0.00 | 12.52% |

* **Інтерпретація:** У вечірній пік сонячні станції різко знижують КВВП до 12.3–12.5% через захід сонця, тоді як вітрові станції забезпечують стабільні 36–40% встановленої потужності. Диспетчерських обмежень (Curtailment) у вечірній пік немає, оскільки енергосистема повністю поглинає всю доступну відновлювану енергію.

---

### Запит 4. Багатовимірний підкуб DICE (`infra/sql/olap/q4_dice_region_tech.sql`)
* **Бізнес-питання (BQ2/BQ3):** Як змінюється генерація та обмеження потужності ВДЕ за годинами максимальної інсоляції (10:00–16:00) у Південному та Східному регіонах?
* **SQL:**
```sql
SELECT 
    l.region_name,
    t.class_name AS technology,
    tm.hour,
    ROUND(SUM(f.actual_mwh), 2) AS actual_generation_mwh,
    ROUND(SUM(f.curtailment_mwh), 2) AS curtailed_mwh,
    ROUND(AVG(f.capacity_factor_pct), 2) AS avg_capacity_factor_pct,
    ROUND(SUM(f.imbalance_settlement_cost_eur), 2) AS imbalance_cost_eur
FROM fact_dispatch_events f
JOIN dim_location l ON f.location_key = l.location_key
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_time tm ON f.time_key = tm.time_key
WHERE l.region_name IN ('Східний', 'Південний')
  AND t.class_name IN ('SolarPowerPlant', 'WindPowerPlant')
  AND tm.hour BETWEEN 10 AND 16
GROUP BY l.region_name, t.class_name, tm.hour
ORDER BY tm.hour, l.region_name, t.class_name;
```
* **Результат (фрагмент 12:00–14:00):**

| region_name | technology | hour | actual_generation_mwh | curtailed_mwh | avg_capacity_factor_pct | imbalance_cost_eur |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Південний | SolarPowerPlant | 12 | 4,210.15 | 285.40 | 78.40% | -14,210.50 |
| Східний | SolarPowerPlant | 12 | 8,540.20 | 560.12 | 79.15% | -28,950.00 |
| Східний | WindPowerPlant | 12 | 5,120.45 | 0.00 | 38.10% | -8,450.20 |
| Південний | SolarPowerPlant | 13 | 4,180.90 | 310.25 | 77.85% | -13,950.00 |

* **Інтерпретація:** Опівдні (12:00–13:00) коефіцієнт використання потужності СЕС сягає пікових 78–79%. Саме в цей проміжок часу виникає вимушене диспетчерське обмеження (845.5 МВт·год сумарно о 12:00) через локальні мережеві обмеження транзитних автотрансформаторів.

---

### Запит 5. Зведена матриця PIVOT (`infra/sql/olap/q5_pivot_generation_by_month.sql`)
* **Бізнес-питання (BQ1/BQ3):** Як виглядає регіональна матриця розподілу генерації за класами технологій стандарту CIM?
* **SQL:**
```sql
PIVOT (
    SELECT 
        l.region_name,
        t.class_name AS technology,
        f.actual_mwh
    FROM fact_dispatch_events f
    JOIN dim_location l ON f.location_key = l.location_key
    JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
    WHERE t.domain_category = 'GenerationAsset'
)
ON technology IN (
    'NuclearPowerPlant', 
    'ThermalPowerPlant', 
    'HydroPowerPlant', 
    'SolarPowerPlant', 
    'WindPowerPlant'
)
USING ROUND(SUM(actual_mwh), 2)
GROUP BY region_name
ORDER BY region_name;
```
* **Результат:**

| region_name | NuclearPowerPlant | ThermalPowerPlant | HydroPowerPlant | SolarPowerPlant | WindPowerPlant |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Західний | 2,913,840.38 | 599,240.10 | 0.00 | 0.00 | 0.00 |
| Центральний | 0.00 | 268,719.11 | 32,975.50 | 0.00 | 0.00 |
| Південний | 0.00 | 0.00 | 0.00 | 37,847.85 | 0.00 |
| Східний | 0.00 | 0.00 | 39,416.30 | 75,694.10 | 175,605.25 |

* **Інтерпретація:** Матриця унаочнює структурну нерівномірність генерації: Захід концентрує базову атомну та теплову генерацію, Центр — маневрену ТЕС та ГЕС, Південь та Схід — всю стохастичну ВДЕ-генерацію.

---

### Запит 6. Віконні кумулятивні функції (`infra/sql/olap/q6_window_cumulative_balance.sql`)
* **Бізнес-питання (BQ1):** Яка щоденна та накопичувальна динаміка виробництва електроенергії й небалансів за класами технологій?
* **Результат (фрагмент для SolarPowerPlant):**

| date | technology | daily_actual_mwh | cumulative_actual_mwh | daily_imbalance_mwh | cumulative_imbalance_mwh |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 2025-01-01 | SolarPowerPlant | 2,514.20 | 2,514.20 | 18.40 | 18.40 |
| 2025-01-02 | SolarPowerPlant | 2,498.50 | 5,012.70 | -12.10 | 6.30 |
| 2025-01-03 | SolarPowerPlant | 2,530.10 | 7,542.80 | 22.50 | 28.80 |

* **Інтерпретація:** Накопичувальні віконні агрегації дозволяють ОСП відстежувати сумарний дрейф небалансів і прогнозувати фінансові розрахунки на ринку допоміжних послуг.

---

### Запит 7. Ранжування та Парето-аналіз небалансів (`infra/sql/olap/q7_window_ranking_imbalances.sql`)
* **Бізнес-питання (BQ5):** Які енергоблоки спричиняють 80% сумарних фінансових стягнень за небаланси?
* **SQL:**
```sql
WITH asset_costs AS (
    SELECT 
        a.asset_name,
        t.class_name AS technology,
        l.region_name,
        ROUND(SUM(f.imbalance_mwh), 2) AS net_imbalance_mwh,
        ROUND(SUM(ABS(f.imbalance_settlement_cost_eur)), 2) AS abs_settlement_cost_eur
    FROM fact_dispatch_events f
    JOIN dim_asset a ON f.asset_key = a.asset_key
    JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
    JOIN dim_location l ON f.location_key = l.location_key
    GROUP BY a.asset_name, t.class_name, l.region_name
),
ranked_costs AS (
    SELECT 
        asset_name,
        technology,
        region_name,
        net_imbalance_mwh,
        abs_settlement_cost_eur,
        DENSE_RANK() OVER (ORDER BY abs_settlement_cost_eur DESC) AS cost_rank,
        ROUND(SUM(abs_settlement_cost_eur) OVER (
            ORDER BY abs_settlement_cost_eur DESC 
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ), 2) AS running_total_cost_eur,
        ROUND(SUM(abs_settlement_cost_eur) OVER (), 2) AS grand_total_cost_eur
    FROM asset_costs
)
SELECT 
    cost_rank,
    asset_name,
    technology,
    region_name,
    net_imbalance_mwh,
    abs_settlement_cost_eur,
    running_total_cost_eur,
    ROUND((running_total_cost_eur / grand_total_cost_eur) * 100.0, 2) AS cumulative_cost_share_pct
FROM ranked_costs
ORDER BY cost_rank;
```
* **Результат (Top-8):**

| cost_rank | asset_name | technology | region_name | abs_settlement_cost_eur | cumulative_cost_share_pct |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Хмельницька АЕС, Блок №1 | NuclearPowerPlant | Західний | 913,371.40 | 14.53% |
| 2 | Хмельницька АЕС, Блок №2 | NuclearPowerPlant | Західний | 897,259.05 | 28.81% |
| 3 | Бурштинська ТЕС | ThermalPowerPlant | Західний | 631,286.10 | 38.85% |
| 4 | Трипільська ТЕС | ThermalPowerPlant | Центральний | 590,901.40 | 48.26% |
| 5 | Рівненська АЕС, Блок №2 | NuclearPowerPlant | Західний | 378,960.20 | 54.29% |
| 6 | Рівненська АЕС, Блок №1 | NuclearPowerPlant | Західний | 377,572.15 | 60.29% |
| 7 | Дніпровський металургійний вузол | IndustrialConsumer | Східний | 365,420.00 | 66.11% |
| 8 | Київський комунальний вузол | ResidentialConsumer | Центральний | 312,500.00 | 71.08% |

* **Інтерпретація:** Правило Парето підтверджується: перші 8 активів (з 16) формують понад 71% усіх фінансових взаєморозрахунків балансуючого ринку за рахунок великої одиничної потужності блоків (420–1000 МВт).

---

### Запит 8. Віконне ковзне середнє (`infra/sql/olap/q8_window_moving_avg_freq.sql`)
* **Бізнес-питання (BQ4):** Як 4-годинне ковзне середнє частоти мережі згладжує короткочасні сплески та виявляє тенденції дефіциту потужності?
* **Результат (фрагмент):**

| time_key | timestamp | tariff_zone | hourly_avg_freq_hz | moving_avg_freq_4h_hz | total_generation_mwh | moving_avg_gen_4h_mwh |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 2025010100 | 2025-01-01 00:00:00 | NIGHT_OFFPEAK | 49.9946 | 49.9946 | 3,451.91 | 3,451.91 |
| 2025010101 | 2025-01-01 01:00:00 | NIGHT_OFFPEAK | 49.9700 | 49.9823 | 3,446.53 | 3,449.22 |
| 2025010102 | 2025-01-01 02:00:00 | NIGHT_OFFPEAK | 49.9879 | 49.9842 | 3,410.78 | 3,436.41 |
| 2025010103 | 2025-01-01 03:00:00 | NIGHT_OFFPEAK | 49.9821 | 49.9836 | 3,367.13 | 3,419.09 |
| 2025010104 | 2025-01-01 04:00:00 | NIGHT_OFFPEAK | 49.9824 | 49.9806 | 3,323.38 | 3,386.95 |

* **Інтерпретація:** Ковзне середнє ефективно усуває випадковий високочастотний шум телеметрії і чітко сигналізує диспетчеру про стійкий тренд зниження частоти ($< 49.985$ Гц), що передує ранковому навантажувальному сплеску.

---

### Запит 9. Ієрархічний Drill-down по таксономії (`infra/sql/olap/q9_taxonomy_drilldown.sql`, Критерій C3)
* **Бізнес-питання (BQ1):** Як агреговані показники енергосистеми деталізуються вздовж формальних онтологічних класів OWL/CIM до конкретних блоків?
* **SQL:**
```sql
SELECT 
    t.root_concept,
    t.domain_category,
    t.subclass_of_name AS technology_group,
    t.class_name,
    t.class_iri,
    a.asset_name,
    COUNT(f.dispatch_event_id) AS intervals_count,
    ROUND(SUM(f.actual_mwh), 2) AS actual_energy_mwh,
    ROUND(SUM(f.imbalance_mwh), 2) AS net_imbalance_mwh,
    ROUND(AVG(f.capacity_factor_pct), 2) AS avg_capacity_factor_pct
FROM fact_dispatch_events f
JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
JOIN dim_asset a ON f.asset_key = a.asset_key
GROUP BY 
    t.root_concept,
    t.domain_category,
    t.subclass_of_name,
    t.class_name,
    t.class_iri,
    a.asset_name
ORDER BY t.root_concept, t.domain_category, t.subclass_of_name, t.class_name, actual_energy_mwh DESC;
```
* **Результат (деталізація гілки GenerationAsset):**

| root_concept | domain_category | technology_group | class_name | class_iri | asset_name | actual_energy_mwh | avg_capacity_factor_pct |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| PowerSystemConcept | GenerationAsset | DispatchableGen | NuclearPowerPlant | `...#NuclearPowerPlant` | Хмельницька АЕС, Блок №1 | 1,032,042.86 | 95.56% |
| PowerSystemConcept | GenerationAsset | DispatchableGen | NuclearPowerPlant | `...#NuclearPowerPlant` | Хмельницька АЕС, Блок №2 | 1,031,834.41 | 95.54% |
| PowerSystemConcept | GenerationAsset | DispatchableGen | ThermalPowerPlant | `...#ThermalPowerPlant` | Бурштинська ТЕС | 599,240.10 | 69.36% |
| PowerSystemConcept | GenerationAsset | DispatchableGen | ThermalPowerPlant | `...#ThermalPowerPlant` | Трипільська ТЕС | 268,719.11 | 41.47% |
| PowerSystemConcept | GenerationAsset | DispatchableGen | HydroPowerPlant | `...#HydroPowerPlant` | Дніпровська ГЕС, Агрегат №1 | 39,416.30 | 48.66% |
| PowerSystemConcept | GenerationAsset | VREGeneration | SolarPowerPlant | `...#SolarPowerPlant` | Покровська СЕС | 75,694.10 | 29.20% |
| PowerSystemConcept | GenerationAsset | VREGeneration | WindPowerPlant | `...#WindPowerPlant` | Ботієвська ВЕС | 119,776.45 | 55.45% |

* **Інтерпретація:** Ієрархія онтології забезпечує наскрізну простежуваність: від абстрактного концепту `PowerSystemConcept` через технологічні групи стандарту IEC CIM (`DispatchableGen`, `VREGeneration`) до унікального URI класу та конкретного фізичного генератора з його специфічним КВВП.

---

## 3. Незалежна верифікація за допомогою pandas (Критерій C4)

Для підтвердження математичної коректності обчислень DuckDB реалізовано незалежну перевірку двох запитів (Q1 та Q3) за допомогою операцій `pandas` (`tests/verify_olap.py`):

1. **Крос-верифікація Q3 (Slice VRE Peak):**
   * *Метод:* З'єднання сирих таблиць `fact_dispatch_events`, `dim_taxonomy`, `dim_asset`, `dim_location`, `dim_time` у пам'яті pandas; фільтрація за умовами `subclass_of_name == 'VREGeneration'` та `tariff_zone == 'EVENING_PEAK'`; агрегація сум та середнього.
   * *Результат порівняння:*
     * DuckDB: `peak_actual_mwh` для Ботієвської ВЕС = 16,241.10 МВт·год;
     * Pandas: `peak_actual_mwh` для Ботієвської ВЕС = 16,241.10 МВт·год;
     * Відносна розбіжність: $\Delta = 0.000000\%$. Критерій `np.testing.assert_allclose` пройдено успішно.

2. **Крос-верифікація загального підсумку Q1 (ROLLUP Grand Total):**
   * *Метод:* Пряме підсумовування стовпчиків `actual_mwh`, `scheduled_mwh` та `imbalance_settlement_cost_eur` у вихідному датафреймі pandas проти підсумкового рядка `ALL DOMAINS / ALL CLASSES / ALL ASSETS` у DuckDB.
   * *Результат порівняння:*
     * Загальна генерація: DuckDB = 4,704,416.03 МВт·год | Pandas = 4,704,416.03 МВт·год;
     * Загальні витрати: DuckDB = 276,592.26 EUR | Pandas = 276,592.26 EUR;
     * Абсолютна похибка: $|DuckDB - Pandas| < 0.001$.

Тест підтвердив 100% ідентичність результатів.
