# ЛР 13 — картка еталонного набору

**Набір:** `energy-public-extraction-1.0`; 22 автентичні англомовні
документи, 117 дослівних абзаців. Спосіб знімка: взято перші до шести
змістовних абзаців кожної сторінки, нормалізовано HTML-пробіли та збережено
в [`data/lab13/corpus.jsonl`](../../data/lab13/corpus.jsonl). Запис містить URL,
назву, видавця, дату доступу, версію сторінки, якщо вона є, і SHA-256
точного тексту. Не замінювати цей знімок під час відтворення метрик.

**Розмітка:** [`data/lab13/gold.jsonl`](../../data/lab13/gold.jsonl), schema 1.1:
248 тверджень у 22 документах (147 dev, 101 test). GPT-6.2 Sol відібрав
і позначив пари безпосередньо в текстах першоджерел; індекси речень і
мітки збережено у [`data/lab13/annotations.txt`](../../data/lab13/annotations.txt).
Валідатор обчислює й перевіряє позиції обох дослівних аргументів.
Попередній запуск Nemotron не завершився через ліміт і до еталона
не включений. Статус еталона: чернетка до перевірки людиною.
Зміна еталона вимагає перерахунку результатів.

**Dev/test:** 14/8 документів за `random.Random(13)`. Точних повторів
абзаців між документами немає. Між частинами можливе тематичне перекриття
(фотовольтаїка), але абзаци одного документа не розподілялися між частинами.
У тесті зосереджені геотермальна, біо- та ядерна енергетика; dev містить
більше прикладів гідро-, вітроенергетики й електромереж.

**Незалежна перевірка:** фіксовані dev-одиниці містять два дослівні
аргументи, контекст і визначений напрямок, але без правильного предиката.
Категорії — вісім предикатів або `NONE`; навмисно інвертовані пари
додають негативні одиниці. Перші мітки взято із завчасно зафіксованої
розмітки, другий розмітник бачить лише пари й цитати. Це κ для вибору
предиката на фіксованих парах, а не для незалежного видобування згадок
із тексту. `monitors` передбачено схемою, але у вибраних еталонних
твердженнях цей предикат не представлений.

На 54 парах GPT-6.2 Sol і незалежний `openai/gpt-5.6-luna#none`
дали **κ = 0.7562** (43/54 однакових міток). Найчастіші розбіжності:
`NONE` проти `uses` (4) і `NONE` проти `part_of` (2). Мітки й сирий
відгук збережено в [JSONL](../../data/lab13/agreement.jsonl) та
[журналі](../llm_log/lab13/agreement.jsonl). Арбітраж людини очікується.

**Обмеження:** два американські видавці, відібрані пояснювальні
абзаци, нерівномірні типи, англійська мова; висновки не узагальнюються
автоматично на українські регламенти. Узгодженість між моделями може
приховувати спільні упередження. Приклади не слід трактувати як
інженерні приписи чи актуальні статистичні висновки.

## Джерела

EIA — U.S. Energy Information Administration; DOE — U.S. Department of Energy.

| ID | Першоджерело | Частина |
|---|---|---|
| `eia_electricity` | [Electricity explained](https://www.eia.gov/energyexplained/electricity/) | dev |
| `eia_generation` | [How electricity is generated](https://www.eia.gov/energyexplained/electricity/how-electricity-is-generated.php) | dev |
| `eia_delivery` | [Delivery to consumers](https://www.eia.gov/energyexplained/electricity/delivery-to-consumers.php) | dev |
| `eia_storage` | [Energy storage for electricity generation](https://www.eia.gov/energyexplained/electricity/energy-storage-for-electricity-generation.php) | dev |
| `eia_hydro` | [Hydropower explained](https://www.eia.gov/energyexplained/hydropower/) | dev |
| `eia_wind` | [Wind explained](https://www.eia.gov/energyexplained/wind/) | dev |
| `eia_wind_types` | [Types of wind](https://www.eia.gov/energyexplained/wind/types-of-wind-turbines.php) | dev |
| `eia_wind_geography` | [Where wind power is harnessed](https://www.eia.gov/energyexplained/wind/where-wind-power-is-harnessed.php) | dev |
| `eia_solar` | [Solar explained](https://www.eia.gov/energyexplained/solar/) | dev |
| `eia_pv` | [Photovoltaics and electricity](https://www.eia.gov/energyexplained/solar/photovoltaics-and-electricity.php) | dev |
| `eia_solar_thermal` | [Solar thermal power plants](https://www.eia.gov/energyexplained/solar/solar-thermal-power-plants.php) | test |
| `eia_geothermal` | [Geothermal explained](https://www.eia.gov/energyexplained/geothermal/) | test |
| `eia_geothermal_use` | [Use of geothermal energy](https://www.eia.gov/energyexplained/geothermal/use-of-geothermal-energy.php) | test |
| `eia_biomass` | [Biomass explained](https://www.eia.gov/energyexplained/biomass/) | test |
| `eia_biogas` | [Biogas and renewable natural gas](https://www.eia.gov/energyexplained/biomass/landfill-gas-and-biogas.php) | test |
| `eia_nuclear` | [Nuclear explained](https://www.eia.gov/energyexplained/nuclear/) | test |
| `eia_reactors` | [Nuclear power plants](https://www.eia.gov/energyexplained/nuclear/nuclear-power-plants.php) | test |
| `doe_hydro` | [How Hydropower Works](https://www.energy.gov/cmei/water/how-hydropower-works) | dev |
| `doe_pumped` | [Pumped Storage Hydropower](https://www.energy.gov/cmei/water/pumped-storage-hydropower) | dev |
| `doe_wind` | [How Do Wind Turbines Work?](https://www.energy.gov/cmei/systems/how-do-wind-turbines-work) | dev |
| `doe_solar` | [Solar Photovoltaic Technology Basics](https://www.energy.gov/cmei/systems/solar-photovoltaic-technology-basics) | test |
| `doe_fuel_cells` | [Fuel Cells](https://www.energy.gov/cmei/fuels/fuel-cells) | dev |
