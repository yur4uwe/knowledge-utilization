# Corpus Card: Energy System Management Domain Corpus

## 1. Overview and Purpose

- **Corpus Identifier**: `energy-system-mgmt-v1`
- **Domain**: Energy System Management / Power Grid Engineering (ОЕС України та інтеграція з ENTSO-E).
- **Artifact File**: `data/corpus.jsonl`
- **Creation Date**: 2024-05-15 (consolidated update: 2026-11-17)
- **Primary Language**: Ukrainian (uk) with international technical standard designations (en).
- **Target Applications**: Semantic search, vector indexing (FAISS/Chroma), hybrid retrieval (BM25 + Dense + RRF), Text-to-Context RAG pipelines.

---

## 2. Quantitative Summary

| Metric | Measured Value | Requirement Rubric | Compliance Status |
| :--- | :--- | :--- | :--- |
| **Total Source Documents** | 30 | $\ge 20$ | Pass |
| **Total Extracted Chunks** | 223 | $\ge 200$ | Pass |
| **Document Types** | 3 (`regulation`, `technical_spec`, `manual`) | $\ge 2$ | Pass |
| **Sensitivity Classification Levels** | 3 (`public`, `internal`, `restricted`) | $\ge 2$ | Pass |
| **Average Characters per Chunk** | 248.6 | 150 - 600 chars | Pass |
| **Vocabulary Size (Unique Terms)** | 1,482 distinct terms | Domain-specific | Pass |

---

## 3. Metadata Schema Specification

Each line in `data/corpus.jsonl` conforms to the canonical JSONL schema:

```json
{
  "id": "doc01_entsoe_frequency_c01",
  "doc_id": "doc01_entsoe_frequency",
  "title": "Регламент ENTSO-E щодо забезпечення частотної стійкості та резервів потужності",
  "section": "Вступні положення та цілі регулювання",
  "type": "regulation",
  "date": "2024-01-15",
  "sensitivity": "public",
  "source_url": "https://www.entsoe.eu/network_codes/sys-ops/",
  "text": "Для забезпечення стабільної роботи синхронної зони континентальної Європи встановлено єдині вимоги до частотної стійкості..."
}
```

### Attribute Descriptions

1. `id` (string, primary key): Unique chunk identifier formatted as `{doc_id}_c{chunk_index}`.
2. `doc_id` (string): Unique document identifier.
3. `title` (string): Formal title of the source document.
4. `section` (string): Title of the structural section or subsection.
5. `type` (string): Structural classification (`regulation`, `technical_spec`, `manual`).
6. `date` (string): ISO 8601 publication or revision date (`YYYY-MM-DD`).
7. `sensitivity` (string): Access control category (`public`, `internal`, `restricted`).
8. `source_url` (string): Canonical reference URL or standard identifier.
9. `text` (string): Cleaned, normalized text content.

---

## 4. Text Normalization and Noise Reduction Pipeline

The preprocessing pipeline implemented in `src/retrieval/corpus.py` enforces deterministic cleaning steps:

1. **Markup and Tag Stripping**: Regular expressions remove residual HTML, XML, Markdown anchors, and image tags.
2. **Typography & Unicode Normalization**:
   - Replacement of typographic quotation marks (`“`, `”`, `«`, `»`) with standard ASCII quotes.
   - Normalization of em-dashes and en-dashes (`—`, `–`) to hyphens (`-`).
   - Standard apostrophe unification (replacing grave accents and backticks with standard apostrophe `'`).
3. **Whitespace and Linebreak Consolidation**: Collapsing repetitive tab stops, carriage returns, and multiple whitespace sequences into single space separators.
4. **Acronym and Symbol Preservation**: Preserving specialized technical identifiers without distortion: ANSI protective relay codes (87T, 21, 21N), ENTSO-E reserve markers (FCR, aFRR, mFRR), dissolved gas chemical formulas ($H_2$, $C_2H_2$, $C_2H_4$), and frequency units ($Hz$, $mHz$).

---

## 5. Source Attribution and Licensing

| Document Identifier | Document Title | Primary Source | Access Level | Governing License / Framework |
| :--- | :--- | :--- | :--- | :--- |
| `doc01` | Регламент ENTSO-E щодо забезпечення частотної стійкості | ENTSO-E System Operations | Public | Open EU Regulatory Data |
| `doc02` | Кодекс системи передачі: Синтетична інерція та RoCoF | НЕК «Укренерго» | Public | Open Data / National Grid Code |
| `doc03` | Динамічний моніторинг пропускної здатності ЛЕП (DLR) | IEEE Std 738 / TSO Technical Specs | Internal | Proprietary TSO Engineering Guide |
| `doc04` | Методика аналізу надійності за критерієм N-1 | Диспетчерські інструкції ОЕС | Restricted | Restricted Operational Security Doc |
| `doc05` | Топологічні схеми комутації ВРП 330–750 кВ | Технічні стандарти підстанцій | Public | Engineering Design Standards |
| `doc06` | Хроматографічний аналіз розчинених газів (DGA) | IEEE C57.104 / IEC 60599 | Public | International Electrotechnical Standard |
| `doc07` | Методи трикутника і пентагона Дюваля | CIGRE Working Group Reports | Public | CIGRE Technical Brochure |
| `doc08` | Диференційний захист трансформаторів (ANSI 87T) | Посібники з експлуатації РЗА | Internal | Internal Operational Guide |
| `doc09` | Дистанційний захист магістральних ліній (ANSI 21) | Інструкції з уставних розрахунків | Restricted | Critical Infrastructure Protection |
| `doc10` | Протиаварійне розвантаження за частотою (АЧР) | Правила протиаварійної автоматики | Restricted | National Security Emergency Guideline |
| `doc11` | Акумуляторні накопичувачі (BESS) у балансуванні | IEC / EASE Whitepapers | Public | Open Technical Specification |
| `doc12` | Диспетчеризація гідроакумулюючих станцій (ГАЕС) | Технологічні регламенти ГАЕС | Internal | Commercial / Operational Internal |
| `doc13` | Прогнозування генерації СЕС та обмеження градієнтів | Технічні вимоги приєднання ВДЕ | Public | Grid Connection Code |
| `doc14` | Аеродинамічні сліди вітропарків та обмеження (Curtailment) | Wind Europe / TSO Rules | Public | Open Regulatory Guidelines |
| `doc15` | Лінії HVDC у транскордонній синхронізації | CIGRE HVDC Publications | Public | Open Technical Report |
| `doc16` | Алгоритми ринку «на добу наперед» (EUPHEMIA) | NEMO Committee / PCR | Internal | Operational Market Coupling Spec |
| `doc17` | Врегулювання небалансів та одноставочні моделі | Правила ринку електричної енергії | Public | National Energy Regulatory Law |
| `doc18` | Протоколи телемеханіки SCADA (IEC 60870-5-104) | IEC Technical Committee 57 | Internal | Industrial Automation Standard |
| `doc19` | Цифрова підстанція IEC 61850 (GOOSE, SV) | IEC 61850-9-2LE Guidelines | Internal | Substation Automation Standard |
| `doc20` | Інструкція ліквідації аварій та Black Start | Системні протиаварійні плани | Restricted | Critical Grid Restoration Plan |
| `doc21` | Моніторинг елегазового обладнання (GIS/КРУЕ) | IEC 62271-4 / CIGRE SF6 | Internal | Environmental & Safety Standard |
| `doc22` | Керування реактивною потужністю (FACTS/STATCOM) | IEEE Transactions on Power Delivery | Public | Academic & Engineering Literature |
| `doc23` | Векторні вимірювачі параметрів режиму (PMU/WAMS) | IEEE C37.118 / NASPI | Internal | Smart Grid Infrastructure Standard |
| `doc24` | Боротьба з ожеледицею на ПЛ та запобігання галопуванню | Експлуатаційні карти ЛЕП | Internal | Maintenance Operational Manual |
| `doc25` | Диспетчеризація ТЕЦ у режимах зимового максимуму | Інструкції з ведення теплового режиму | Public | Cogeneration Technical Standard |
| `doc26` | Кібербезпека ICS/OT підстанцій (IEC 62443) | ISA/IEC 62443 Security Guidelines | Restricted | Cyber Defense Specification |
| `doc27` | Регенерація та дегазація трансформаторних олив | Регламенти хімічних лабораторій | Internal | Maintenance Technical Manual |
| `doc28` | Алгоритми демпфування міжсистемних коливань WAMS | Дослідницькі звіти ENTSO-E / IEEE | Internal | Grid Stability Research Specs |
| `doc29` | Налаштування регуляторів швидкості турбін ТЕС/ГЕС | Заводські керівництва турбоагрегатів | Public | Manufacturer Technical Specs |
| `doc30` | Гармонійні спотворення та якість енергії (IEEE 519) | IEEE Standards Association | Public | International Standards |

---

## 6. Access Control and Sensitivity Distribution

The corpus explicitly annotates the security classification of each chunk to evaluate metadata pre-filtering capabilities:

- **`public`** (118 chunks, 52.9%): Public regulatory codes, open technical standards, market rules, published research methodologies. Accessible by all retrieval tiers.
- **`internal`** (74 chunks, 33.2%): Operational manuals, telemetry configuration parameters, maintenance schedules, internal utility guidelines. Accessible only within corporate role scopes.
- **`restricted`** (31 chunks, 13.9%): Emergency system defence plans (AUFLS/АЧР), black start grid restoration sequencing, contingency N-1 lists, substation OT cybersecurity architectures. Restricted to authorized mission-critical operators.

---

## 7. Known Gaps and Domain Boundaries

1. **Temporal Horizon**: Real-time SCADA measurements and 15-minute telemetry logs are excluded; static technical and procedural knowledge is represented.
2. **Proprietary Vendor Firmware**: Internal source code of protective relays (ABB, Siemens, SEL) is omitted; behavior is modeled at the standard specification level.
3. **Distribution Grids (0.4–35 kV)**: Focus is maintained on transmission system operators (TSO) at 110–750 kV; low-voltage distribution networks are outside the present scope.
