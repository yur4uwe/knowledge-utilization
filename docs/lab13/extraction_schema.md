# ЛР 13 — схема видобування і розмітки

Схема 1.1 для англомовних уривків EIA/DOE. Вона спирається на гілки
`GridAsset`, `SystemProcess`, `SystemActor`, `SystemEvent` та властивості
`partOf`, `regulates`, `causes`, `monitors`, `suppliesPowerTo` онтології
[ЛР 7](../diagrams/energy_system_ontology.ttl). Локальні категорії
`resource`, `output`, `quantity` і предикати `uses`, `produces`, `converts`
розширюють цю схему для текстового видобування.

| Тип сутності | Приклад | Контрприклад |
|---|---|---|
| `asset` | `wind turbine` | `wind` — ресурс |
| `process` | `electricity generation` | `generator` — актив |
| `resource` | `sunlight`, `natural gas` | `solar cell` — актив |
| `output` | `electricity`, `pressurized steam` | `voltage` — величина |
| `quantity` | `wind speed`, `1 MW` | `wind` — ресурс |
| `actor` | `utilities`, `consumers` | `transmission lines` — актив |
| `event` | `power outage` | `energy storage` — процес |

| Предикат | Приклад | Контрприклад |
|---|---|---|
| `uses` | `fuel cell → hydrogen` | Два названі в абзаці палива не використовують одне одного. |
| `produces` | `generator → electricity` | Переносити електроенергію ≠ виробляти її. |
| `regulates` | `controller → voltage` | Просте вимірювання напруги не є регулюванням. |
| `causes` | `uneven heating → Wind` | Одночасність явищ без зв’язку не є причиною. |
| `part_of` | `blades → wind turbine` | Лінія, з'єднана з підстанцією, не обов'язково є її частиною. |
| `supplies` | `utility → consumers` | Джерело і продукт без отримувача — `produces` або `converts`. |
| `monitors` | `anemometer → wind speed` | Зміна швидкості без вимірювання — не `monitors`. |
| `converts` | `sunlight → electricity` | `solar cell → electricity` — `produces` лише якщо це явно стверджено. |

## Правила

1. Розмічати тільки явно зазначену спрямовану пару з одним із восьми предикатів.
2. Позначати найкоротшу однозначну технічну іменну групу, без артиклів і
   завершальних розділових знаків; слова з іншого речення не підставляти.
3. Свідчення — дослівне унікальне речення чи неперервна частина речення,
   що містить обидві неперекривні згадки. Не додавати `…` або виправлення.
4. Не розмічати заперечення, порівняння без зв’язку і спільну появу. Явно
   стверджена здатність (`can generate`) допустима в межах вислову джерела.
5. Пасивний стан не змінює семантичний напрямок. Для `part_of` першим
   записувати компонент; для `converts` — вхідний ресурс, не пристрій.
6. Розбивати однорідний перелік на окремі підтверджені пари; не дублювати
   один предикат для тих самих позицій згадок.
7. Якщо однаковий текст згадки повторюється у цитаті, валідатор бере
   перший точний збіг; для іншого входження обрати вужчу унікальну цитату.
   Не використовувати займенники як кінці відношення.

## Формат і нормалізація

Вхід валідатора — масив JSON із `subject`, `relation`, `object`, `evidence`,
`confidence` (0…1). `subject`/`object`: `{text, type}`. Сторонні поля
заборонені. Машиночитана [JSON Schema](../../src/extraction/schema.py)
генерується через `output_schema()`; типи та предикати — переліки `enum`.
Вихід JSONL додає джерело, хеш, `doc_id`, split, метод, модель, версію
підказки, `start`/`end` і `canonical` до згадок та `evidence_start`/
`evidence_end` до цитати. Позиції — 0-based `[start,end)` у Unicode-тексті
знімка; нормалізація не змінює позиції.

Для entity linking застосовуємо NFKC, casefold, канонічні пробіли/apostrophe,
вилучення артикля та явно перелічені alias-рішення, напр. `PV cells` →
`photovoltaic cell`, `electric power` → `electricity`. Омоніми різних типів
не зливаються. Без надійного збігу використовується локальний ID.

## Пілот: п’ять фрагментів dev

| Документ | Сигнал із фрагмента | Рішення |
|---|---|---|
| `eia_electricity` | `Electricity is the flow of electrical power or charge.` | Визначення не маскувати під `part_of`. |
| `eia_generation` | `converts a form of energy into electricity` | У `converts` напрямок від входу, не від генератора. |
| `eia_delivery` | `includes electricity substations, transformers, and power lines` | Три твердження `part_of` у напрямку до `grid`. |
| `eia_wind` | `Wind is caused by uneven heating` | Інвертувати граматичний порядок для `causes`. |
| `eia_pv` | `Some PV cells can convert artificial light into electricity.` | Дозволити явну здатність; не підмінювати `artificial light` сонячним світлом. |

Уточнення 1: відрізнено напрямок технологічного перетворення від того, хто
його виконує; уточнення 2: розділено координацію та визначення; уточнення 3:
дозволено прямо зазначену здатність і відокремлено її від припущення.
