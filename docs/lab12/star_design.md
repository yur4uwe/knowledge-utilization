# Дизайн зіркової схеми OLAP-куба (Star Schema Design)

**Предметна область:** Управління енергетичними системами (Energy System Management)  
**Проєкт:** Domain Knowledge Hub (Лабораторна робота 12)  
**СКБД:** DuckDB  
**Файл DDL:** `infra/sql/ddl.sql`

---

## 1. Бізнес-процес, зерно факту та бізнес-питання (Критерій C1)

### 1.1. Опис бізнес-процесу
Аналітична модель орієнтована на процес **оперативного диспетчерського керування, балансування потужності та інтеграції відновлюваних джерел енергії (ВДЕ) в об'єднаній енергосистемі (ОЕС) України в умовах синхронізації з ENTSO-E**.
Процес охоплює:
1. Моніторинг виконання добових диспетчерських графіків генерації та навантаження.
2. Фіксацію фізичних та комерційних небалансів потужності ($\Delta P = P_{факт} - P_{план}$).
3. Регулювання частоти мережі (FCR, aFRR) та активацію резервів маневреної генерації (ГЕС, ГАЕС, ТЕС).
4. Застосування диспетчерських обмежень видачі потужності (Curtailment) для сонячних (СЕС) та вітрових (ВЕС) електростанцій при виникненні мережевих перевантажень.

### 1.2. Зерно таблиці фактів (Fact Grain)
> **Зерно факту:** Один рядок таблиці фактів `fact_dispatch_events` фіксує інтегральні показники телеметрії диспетчеризації, виконання графіка та режимного стану для **одного конкретного енергетичного активу** (електростанція, накопичувач або вузол навантаження) за **один часовий інтервал тривалістю 1 година**.

### 1.3. Бізнес-питання (Business Questions)
1. **BQ1 (Обсяг небалансів та витрати):** Який сумарний обсяг небалансів (MWh) та фінансових витрат на їх врегулювання (EUR) за класами таксономії генерації (АЕС, ТЕС, ГЕС, СЕС, ВЕС) за обраний розрахунковий місяць?
2. **BQ2 (КВВП та диспетчерські обмеження ВДЕ):** Як розподіляється коефіцієнт використання встановленої потужності (КВВП, %) та сумарний обсяг примусового обмеження генерації (Curtailment, MWh) сонячних і вітрових електростанцій за тарифними зонами доби (нічний провал, денний напівпік, вечірній пік)?
3. **BQ3 (Регіональний баланс та резерви):** Який баланс фактичної генерації, споживання та доступних резервів регулювання (FCR/aFRR) у розрізі регіональних енерговузлів (Захід, Центр, Південь, Схід)?
4. **BQ4 (Динаміка частоти та швидка реакція):** Як корелює динаміка відхилення середньої частоти мережі від номіналу 50.00 Гц із активацією балансуючих резервів гідроакумулюючих станцій (ГАЕС) та швидких резервів BESS?
5. **BQ5 (Парето-аналіз небалансів):** Які генеруючі активи спричиняють 80% найбільших комерційних небалансів енергосистеми (ранжування за величиною модуля фінансового небалансу через віконні функції)?

---

## 2. Склад та класифікація вимірів і мір (Критерії C2, C3)

### 2.1. Виміри (Dimensions)

Схема включає 5 вимірів, що повністю відповідають вимозі $\ge 4$:

| Вимір | Таблиця | Опис та роль | Зв'язок з попередніми ЛР |
| :--- | :--- | :--- | :--- |
| **Таксономія** | `dim_taxonomy` | Ієрархія класів онтології з формальними IRI, категоріями активів та мапінгом на IEC 61970 CIM. | Онтологія OWL 2 з `data/kb.ttl` (ЛР 8), семантична мережа (ЛР 5) та таксономія (ЛР 4). |
| **Актив** | `dim_asset` | Фізичні об'єкти енергосистеми (станції, блоки, споживачі, накопичувачі) з технічними лімітами (P_ном, U_ном). | Топологічні вузли з `data/nodes.csv` (ЛР 9, ЛР 11). |
| **Час** | `dim_time` | Годинний дискретний часовий вимір з атрибутами дати, календарних одиниць та тризонного тарифного графіка. | Синхронізація з погодинними рядами ENTSO-E / ОСП. |
| **Локація** | `dim_location` | Регіональна прив'язка енерговузлів, підстанційних хабів (750/330 кВ) та зон регулювання ОЕС України. | Енергетичні вузли та підстанції з `data/relationships.csv` (ЛР 9). |
| **Тип події** | `dim_event_type` | Режимний статус диспетчеризації (нормальний графік, передиспатчеризація, активація резервів, аварійне обмеження). | Події та предикати семантичної мережі (ЛР 5). |

#### Структура та IRI виміру таксономії (`dim_taxonomy`)
Вимір безпосередньо містить повні міжнародні ідентифікатори ресурсів (IRI) з онтології енергосистеми:
* Базовий префікс: `http://www.semanticweb.org/ontologies/2026/energy-system#`
* Ключові концептуальні класи:
  * `:NuclearPowerPlant` (`cim:NuclearGeneratingUnit`, базове навантаження)
  * `:ThermalPowerPlant` (`cim:ThermalGeneratingUnit`, маневрене навантаження)
  * `:HydroPowerPlant` (`cim:HydroGeneratingUnit`, вторинне регулювання aFRR)
  * `:SolarPowerPlant` (`cim:SolarGenUnit`, стохастична генерація)
  * `:WindPowerPlant` (`cim:WindGenUnit`, стохастична генерація)
  * `:PumpedHydroStorage` (`cim:HydroPump`, дуальний накопичувач)
  * `:IndustrialConsumer` (`cim:EnergyConsumer`, гнучкий промисловий попит)
  * `:ResidentialConsumer` (`cim:EnergyConsumer`, базовий побутовий профіль)

### 2.2. Класифікація мір таблиці фактів (`fact_dispatch_events`)

Міри класифіковано за їх адитивними властивостями:

```
                                  МІРИ ТАБЛИЦІ ФАКТІВ
                                           │
         ┌─────────────────────────────────┼─────────────────────────────────┐
         ▼                                 ▼                                 ▼
   ПОВНІСТЮ АДИВНІ                   НАПІВАДИВНІ                       НЕАДИВНІ
(Additive Measures)             (Semi-Additive Measures)        (Non-Additive Measures)
         │                                 │                                 │
 ├ scheduled_mwh                   └ reserve_capacity_available_mw   ├ capacity_factor_pct
 ├ actual_mwh                        (можна сумувати за активами/       (інтенсивна величина,
 ├ imbalance_mwh                      регіонами, але НЕ за часом;       обчислюється: actual / P_nom)
 ├ curtailment_mwh                    за часом: AVG або кінець доби) └ avg_grid_frequency_hz
 └ imbalance_settlement_cost_eur                                        (фізичний стан мережі,
                                                                        агрегується лише як AVG)
```

1. **Адитивні міри (Additive):**
   * `scheduled_mwh` — договірний плановий обсяг виробництва/споживання електроенергії (МВт·год). Коректно сумується за будь-якими розрізами (активи, регіони, дні, місяці).
   * `actual_mwh` — фактично відпущена/спожита електроенергія за лічильниками телеметрії (МВт·год). Повністю адитивна.
   * `imbalance_mwh` — величина відхилення ($P_{факт} - P_{план}$, МВт·год). Адитивна за всіма осями простору та часу.
   * `curtailment_mwh` — примусово обмежена енергія генерації ВДЕ (МВт·год). Адитивна.
   * `imbalance_settlement_cost_eur` — фінансовий результат врегулювання небалансу (EUR). Адитивна.

2. **Напівадитивні міри (Semi-Additive):**
   * `reserve_capacity_available_mw` — обсяг оперативної резервної потужності (МВт), готової до негайної активації на кінець годинного інтервалу.
     * *Правило адитивності:* коректно сумувати за одночасними активами в межах регіону або енергосистеми ($\sum P_{резерв}$ на годину $H$). Проте категорично заборонено сумувати за часовою віссю (сума резервів за 24 години не має фізичного змісту; застосовується середнє $\text{AVG}$ або значення на кінець періоду).

3. **Неадитивні міри (Non-Additive):**
   * `capacity_factor_pct` — коефіцієнт використання встановленої потужності (КВВП, %). Є питомим розрахунковим відношенням $\frac{\text{actual\_mwh}}{\text{nominal\_capacity\_mw} \times 1\text{h}} \times 100\%$. Не може сумуватися; агрегується зваженим розрахунком у семантичному шарі.
   * `avg_grid_frequency_hz` — середня частота напруги синхронної зони за годину (Гц). Є параметром фізичного стану системи; агрегація допустима виключно як середньозважене ($\text{AVG}$).

---

## 3. Ієрархії вимірів та політика SCD (Slowly Changing Dimensions)

### 3.1. Ієрархії вимірів

1. **Ієрархія таксономії (Taxonomy Hierarchy):**
   $$\text{RootConcept (PowerSystemConcept)} \longrightarrow \text{DomainCategory (GenerationAsset)} \longrightarrow \text{Subclass (DispatchableGen)} \longrightarrow \text{ClassIRI (NuclearPowerPlant)}$$
   Забезпечує аналітичний Rollup (згортання) та Drill-down (деталізацію) знань від рівня концепту галузі до конкретної технології.

2. **Ієрархія часу (Time Hierarchy):**
   $$\text{Year} \longrightarrow \text{Quarter} \longrightarrow \text{Month} \longrightarrow \text{Date} \longrightarrow \text{TariffZone} \longrightarrow \text{Hour}$$

3. **Ієрархія локацій (Location Hierarchy):**
   $$\text{InterconnectionZone (ENTSO-E)} \longrightarrow \text{ControlArea (ОЕС України)} \longrightarrow \text{Region (UA-WEST)} \longrightarrow \text{SubstationHub (ПС 750 кВ)}$$

### 3.2. Політика повільно змінюваних вимірів (SCD Policy)

* **`dim_asset` (SCD Type 2):**
  Енергетичні активи змінюють свої операційні параметри з часом: модернізація блоку (збільшення $P_{ном}$), реконструкція підстанції, зміна режиму диспетчеризації або плановий вивід з експлуатації.
  * Реалізація: Таблиця містить атрибути версіонування: `scd_version` (INTEGER), `scd_valid_from` (TIMESTAMP), `scd_valid_to` (TIMESTAMP), `scd_is_current` (BOOLEAN).
  * При зміні номінальної потужності поточний запис закривається (`scd_is_current = FALSE`, `scd_valid_to = current_timestamp`), і створюється новий рядок з інкрементованою версією.
* **`dim_taxonomy` (SCD Type 1):**
  Онтологічні класи та CIM-мапінги є фундаментальними нормативними сутностями стандарту IEC. Будь-які уточнення текстових описів чи анотацій перезаписуються без збереження історії.
* **`dim_location` (SCD Type 1):**
  Географічні та топологічні межі енерговузлів є стабільними.
* **`dim_time` (Static):**
  Вимір часу генерується наперед і залишається незмінним.

---

## 4. Діаграма зіркової схеми (Критерій C4)

```mermaid
erDiagram
    dim_taxonomy ||--o{ fact_dispatch_events : classifies
    dim_asset ||--o{ fact_dispatch_events : generates_or_consumes
    dim_time ||--o{ fact_dispatch_events : occurs_at
    dim_location ||--o{ fact_dispatch_events : located_in
    dim_event_type ||--o{ fact_dispatch_events : triggers_status

    dim_taxonomy {
        INTEGER taxonomy_key PK
        VARCHAR class_iri
        VARCHAR class_name
        VARCHAR subclass_of_iri
        VARCHAR subclass_of_name
        VARCHAR domain_category
        VARCHAR root_concept
        VARCHAR cim_mapping
        BOOLEAN is_dispatchable
    }

    dim_asset {
        INTEGER asset_key PK
        VARCHAR asset_id
        VARCHAR asset_name
        DOUBLE nominal_capacity_mw
        DOUBLE voltage_kv
        VARCHAR connection_substation
        VARCHAR dispatch_profile
        INTEGER commissioning_year
        INTEGER scd_version
        TIMESTAMP scd_valid_from
        TIMESTAMP scd_valid_to
        BOOLEAN scd_is_current
    }

    dim_time {
        INTEGER time_key PK
        TIMESTAMP timestamp
        DATE date
        INTEGER year
        INTEGER quarter
        INTEGER month
        VARCHAR month_name
        INTEGER day
        INTEGER hour
        INTEGER day_of_week
        VARCHAR day_name
        BOOLEAN is_weekend
        VARCHAR tariff_zone
    }

    dim_location {
        INTEGER location_key PK
        VARCHAR region_code
        VARCHAR region_name
        VARCHAR control_area
        VARCHAR interconnection_zone
        VARCHAR substation_hub
    }

    dim_event_type {
        INTEGER event_type_key PK
        VARCHAR event_code
        VARCHAR event_category
        VARCHAR severity_level
        VARCHAR settlement_rule
    }

    fact_dispatch_events {
        BIGINT dispatch_event_id PK
        INTEGER time_key FK
        INTEGER asset_key FK
        INTEGER taxonomy_key FK
        INTEGER location_key FK
        INTEGER event_type_key FK
        DOUBLE scheduled_mwh
        DOUBLE actual_mwh
        DOUBLE imbalance_mwh
        DOUBLE curtailment_mwh
        DOUBLE imbalance_settlement_cost_eur
        DOUBLE reserve_capacity_available_mw
        DOUBLE capacity_factor_pct
        DOUBLE avg_grid_frequency_hz
    }
```

---

## 5. Верифікація DDL

Схема реалізована в діалекті DuckDB у файлі `infra/sql/ddl.sql`. Скрипт успішно протестований у DuckDB без помилок, з коректним створенням усіх таблиць, первинних та зовнішніх ключів та вторинних індексів з'єднання.
