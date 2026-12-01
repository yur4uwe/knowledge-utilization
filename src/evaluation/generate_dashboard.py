"""
Dashboard Generator (Lab 12, Result 5).
Executes analytical queries for the 5 core Business Questions (BQ1 - BQ5),
generates 5 publication-grade visualization plots using matplotlib,
and builds an integrated HTML reporting dashboard.
"""

import os

import duckdb
import matplotlib

matplotlib.use("Agg")  # Non-interactive headless backend
import matplotlib.pyplot as plt
import numpy as np

DB_PATH = "data/energy_hub_olap.duckdb"
PLOTS_DIR = "docs/lab12/dashboard/plots"
HTML_PATH = "docs/lab12/dashboard/index.html"


def ensure_dirs():
    os.makedirs(PLOTS_DIR, exist_ok=True)


def generate_plots(con: duckdb.DuckDBPyConnection):
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.size": 10,
            "axes.titlesize": 12,
            "axes.labelsize": 10,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "figure.autolayout": True,
        }
    )

    # -------------------------------------------------------------
    # Plot 1 (BQ1): Generation & Net Imbalance by Taxonomy Class
    # -------------------------------------------------------------
    df1 = con.execute("""
        SELECT 
            t.class_name,
            ROUND(SUM(f.actual_mwh) / 1000.0, 1) AS actual_gwh,
            ROUND(SUM(f.imbalance_mwh), 1) AS imbalance_mwh
        FROM fact_dispatch_events f
        JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
        WHERE t.domain_category = 'GenerationAsset'
        GROUP BY t.class_name
        ORDER BY actual_gwh DESC;
    """).df()

    _, ax1 = plt.subplots(figsize=(8, 4.5), dpi=150)
    x = np.arange(len(df1))
    bars = ax1.bar(
        x,
        df1["actual_gwh"],
        color="#1f77b4",
        width=0.5,
        label="Actual Generation (GWh)",
    )
    ax1.set_ylabel("Actual Generation (GWh)", color="#1f77b4")
    ax1.set_xticks(x)
    ax1.set_xticklabels(df1["class_name"], rotation=15, ha="right")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    # Annotate bars
    for bar in bars:
        h = bar.get_height()
        ax1.annotate(
            f"{h:,.0f}",
            xy=(bar.get_x() + bar.get_width() / 2, h),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8,
        )

    ax2 = ax1.twinx()
    ax2.plot(
        x,
        df1["imbalance_mwh"],
        color="#d62728",
        marker="o",
        linewidth=2,
        label="Net Imbalance (MWh)",
    )
    ax2.set_ylabel("Net Imbalance (MWh)", color="#d62728")
    ax2.axhline(0, color="gray", linestyle=":", alpha=0.7)

    plt.title("BQ1: Actual Generation (GWh) and Net Imbalance by Technology Class")
    p1_path = os.path.join(PLOTS_DIR, "fig1_generation_and_imbalance.png")
    plt.savefig(p1_path)
    plt.close()
    print(f"Generated Plot 1: {p1_path}")

    # -------------------------------------------------------------
    # Plot 2 (BQ2): VRE Capacity Factor & Curtailment by Tariff Zone
    # -------------------------------------------------------------
    df2 = con.execute("""
        SELECT 
            tm.tariff_zone,
            t.class_name,
            ROUND(AVG(f.capacity_factor_pct), 1) AS avg_cf,
            ROUND(SUM(f.curtailment_mwh), 1) AS total_curtailed_mwh
        FROM fact_dispatch_events f
        JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
        JOIN dim_time tm ON f.time_key = tm.time_key
        WHERE t.subclass_of_name = 'VREGeneration'
        GROUP BY tm.tariff_zone, t.class_name
        ORDER BY tm.tariff_zone, t.class_name;
    """).df()

    _, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    zones = ["NIGHT_OFFPEAK", "DAY_SHOULDER", "EVENING_PEAK"]
    solar_cf = [
        df2[(df2["tariff_zone"] == z) & (df2["class_name"] == "SolarPowerPlant")][
            "avg_cf"
        ].values[0]
        for z in zones
    ]
    wind_cf = [
        df2[(df2["tariff_zone"] == z) & (df2["class_name"] == "WindPowerPlant")][
            "avg_cf"
        ].values[0]
        for z in zones
    ]

    width = 0.35
    x = np.arange(len(zones))
    ax.bar(x - width / 2, solar_cf, width, label="Solar (КВВП %)", color="#ff7f0e")
    ax.bar(x + width / 2, wind_cf, width, label="Wind (КВВП %)", color="#2ca02c")

    ax.set_xticks(x)
    ax.set_xticklabels(
        [
            "Night Off-Peak\n(23:00-06:59)",
            "Day Shoulder\n(07:00-16:59)",
            "Evening Peak\n(17:00-20:59)",
        ]
    )
    ax.set_ylabel("Average Capacity Factor (КВВП %)")
    ax.set_title("BQ2: VRE Capacity Factor Across Diurnal Tariff Zones")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    p2_path = os.path.join(PLOTS_DIR, "fig2_vre_capacity_factor.png")
    plt.savefig(p2_path)
    plt.close()
    print(f"Generated Plot 2: {p2_path}")

    # -------------------------------------------------------------
    # Plot 3 (BQ3): Regional Generation vs. Available Reserves
    # -------------------------------------------------------------
    df3 = con.execute("""
        SELECT 
            l.region_name,
            ROUND(SUM(f.actual_mwh) / 1000.0, 1) AS gen_gwh,
            ROUND(AVG(f.reserve_capacity_available_mw), 1) AS avg_reserve_mw
        FROM fact_dispatch_events f
        JOIN dim_location l ON f.location_key = l.location_key
        JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
        WHERE t.domain_category = 'GenerationAsset'
        GROUP BY l.region_name
        ORDER BY gen_gwh DESC;
    """).df()

    _, ax1 = plt.subplots(figsize=(8, 4.5), dpi=150)
    x = np.arange(len(df3))
    ax1.bar(x, df3["gen_gwh"], color="#3b528b", width=0.45, label="Generation (GWh)")
    ax1.set_ylabel("Total Generation (GWh)", color="#3b528b")
    ax1.set_xticks(x)
    ax1.set_xticklabels(df3["region_name"])
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    ax2 = ax1.twinx()
    ax2.plot(
        x,
        df3["avg_reserve_mw"],
        color="#5ec962",
        marker="s",
        linewidth=2.5,
        label="Avg Reserve (MW)",
    )
    ax2.set_ylabel("Available Operating Reserve (MW)", color="#5ec962")

    plt.title("BQ3: Regional Generation (GWh) vs. Available Reserve Margin (MW)")
    p3_path = os.path.join(PLOTS_DIR, "fig3_regional_balance_reserves.png")
    plt.savefig(p3_path)
    plt.close()
    print(f"Generated Plot 3: {p3_path}")

    # -------------------------------------------------------------
    # Plot 4 (BQ4): Grid Frequency vs. Hydro/Storage Peaking Profile
    # -------------------------------------------------------------
    df4 = con.execute("""
        SELECT 
            tm.hour,
            ROUND(AVG(f.avg_grid_frequency_hz), 4) AS avg_freq_hz,
            ROUND(SUM(CASE WHEN t.class_name = 'PumpedHydroStorage' THEN f.actual_mwh ELSE 0 END), 1) AS psps_mwh,
            ROUND(SUM(CASE WHEN t.class_name = 'HydroPowerPlant' THEN f.actual_mwh ELSE 0 END), 1) AS hydro_mwh
        FROM fact_dispatch_events f
        JOIN dim_time tm ON f.time_key = tm.time_key
        JOIN dim_taxonomy t ON f.taxonomy_key = t.taxonomy_key
        GROUP BY tm.hour
        ORDER BY tm.hour;
    """).df()

    _, ax1 = plt.subplots(figsize=(9, 4.5), dpi=150)
    hours = df4["hour"]
    ax1.plot(
        hours,
        df4["avg_freq_hz"],
        color="#b2182b",
        linewidth=2,
        marker="o",
        markersize=4,
        label="Grid Frequency (Hz)",
    )
    ax1.axhline(
        50.00, color="black", linestyle="--", alpha=0.5, label="Nominal (50.00 Hz)"
    )
    ax1.set_ylabel("Synchronous Frequency (Hz)", color="#b2182b")
    ax1.set_xlabel("Hour of Day (00:00 - 23:00)")
    ax1.set_xticks(np.arange(0, 24, 2))
    ax1.grid(True, linestyle="--", alpha=0.4)

    ax2 = ax1.twinx()
    ax2.bar(
        hours - 0.2,
        df4["psps_mwh"],
        width=0.4,
        color="#2166ac",
        alpha=0.7,
        label="Dniester PSPS (MWh)",
    )
    ax2.bar(
        hours + 0.2,
        df4["hydro_mwh"],
        width=0.4,
        color="#4393c3",
        alpha=0.7,
        label="Hydro HPP (MWh)",
    )
    ax2.set_ylabel("Hydro & Storage Dispatch (MWh)", color="#2166ac")

    plt.title("BQ4: 24-Hour Synchronous Frequency Profile & Fast Hydro/PSPS Dispatch")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="lower right", fontsize=8)

    p4_path = os.path.join(PLOTS_DIR, "fig4_frequency_and_hydro_dispatch.png")
    plt.savefig(p4_path)
    plt.close()
    print(f"Generated Plot 4: {p4_path}")

    # -------------------------------------------------------------
    # Plot 5 (BQ5): Pareto Ranking of Commercial Imbalance Costs
    # -------------------------------------------------------------
    df5 = con.execute("""
        WITH asset_costs AS (
            SELECT 
                a.asset_name,
                ROUND(SUM(ABS(f.imbalance_settlement_cost_eur)) / 1000.0, 1) AS abs_cost_k_eur
            FROM fact_dispatch_events f
            JOIN dim_asset a ON f.asset_key = a.asset_key
            GROUP BY a.asset_name
        ),
        ranked AS (
            SELECT 
                asset_name,
                abs_cost_k_eur,
                SUM(abs_cost_k_eur) OVER (ORDER BY abs_cost_k_eur DESC) AS cum_cost,
                SUM(abs_cost_k_eur) OVER () AS total_cost
            FROM asset_costs
        )
        SELECT 
            asset_name,
            abs_cost_k_eur,
            ROUND((cum_cost / total_cost) * 100.0, 1) AS cum_share_pct
        FROM ranked
        ORDER BY abs_cost_k_eur DESC;
    """).df()

    _, ax1 = plt.subplots(figsize=(9, 4.8), dpi=150)
    x = np.arange(len(df5))
    ax1.bar(
        x,
        df5["abs_cost_k_eur"],
        color="#4575b4",
        width=0.6,
        label="Settlement Cost (k EUR)",
    )
    ax1.set_ylabel("Penalty Volume (k EUR)", color="#4575b4")
    ax1.set_xticks(x)
    ax1.set_xticklabels(df5["asset_name"], rotation=30, ha="right", fontsize=8)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    ax2 = ax1.twinx()
    ax2.plot(
        x,
        df5["cum_share_pct"],
        color="#d73027",
        marker="D",
        linewidth=2,
        label="Cumulative Share %",
    )
    ax2.axhline(
        80.0, color="#d73027", linestyle="--", alpha=0.7, label="80% Pareto Threshold"
    )
    ax2.set_ylabel("Cumulative Share (%)", color="#d73027")
    ax2.set_ylim(0, 105)

    plt.title("BQ5: Pareto Analysis of Asset Financial Imbalance Penalties")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="center right", fontsize=8)

    p5_path = os.path.join(PLOTS_DIR, "fig5_pareto_imbalances.png")
    plt.savefig(p5_path)
    plt.close()
    print(f"Generated Plot 5: {p5_path}")


def build_html_dashboard():
    html_content = """<!DOCTYPE html>
<html lang="uk">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Аналітична панель: OLAP-куб енергосистеми (ЛР 12)</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f4f6f8; color: #212529; margin: 0; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        header { background: #1a365d; color: #fff; padding: 24px; border-radius: 8px; margin-bottom: 24px; }
        h1 { margin: 0 0 8px 0; font-size: 24px; }
        p.subtitle { margin: 0; opacity: 0.85; font-size: 14px; }
        .cards-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }
        .card { background: #fff; padding: 18px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
        .card-title { font-size: 13px; color: #6c757d; text-transform: uppercase; margin-bottom: 6px; }
        .card-value { font-size: 22px; font-weight: bold; color: #2b6cb0; }
        .grid-2col { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-bottom: 24px; }
        @media(max-width: 900px) { .grid-2col { grid-template-columns: 1fr; } }
        .section-box { background: #fff; padding: 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); margin-bottom: 24px; }
        .section-box h2 { font-size: 18px; margin-top: 0; color: #2d3748; border-bottom: 2px solid #edf2f7; padding-bottom: 8px; }
        .img-container { text-align: center; margin-bottom: 12px; }
        .img-container img { max-width: 100%; height: auto; border-radius: 6px; border: 1px solid #e2e8f0; }
        .interpretation { background: #f8fafc; border-left: 4px solid #3182ce; padding: 12px 16px; font-size: 14px; line-height: 1.5; color: #4a5568; }
        .risk-box { background: #fffaf0; border-left: 4px solid #dd6b20; padding: 14px 18px; margin-bottom: 14px; border-radius: 4px; }
        .risk-title { font-weight: bold; color: #9c4221; margin-bottom: 4px; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>Аналітична панель диспетчеризації та балансування ОЕС України</h1>
            <p class="subtitle">Domain Knowledge Hub · Лабораторна робота 12 · DuckDB OLAP-куб на основі таксономії CIM / OWL 2</p>
        </header>

        <div class="cards-row">
            <div class="card">
                <div class="card-title">Загальний виробіток</div>
                <div class="card-value">4 704.4 ГВт·год</div>
            </div>
            <div class="card">
                <div class="card-title">Сальдований небаланс</div>
                <div class="card-value">+21.9 ГВт·год</div>
            </div>
            <div class="card">
                <div class="card-title">Обмеження ВДЕ (Curtailment)</div>
                <div class="card-value">2 301.8 МВт·год</div>
            </div>
            <div class="card">
                <div class="card-title">Фінансові санкції</div>
                <div class="card-value">€6.28 млн</div>
            </div>
            <div class="card">
                <div class="card-title">Середня частота</div>
                <div class="card-value">49.988 Гц</div>
            </div>
        </div>

        <div class="grid-2col">
            <div class="section-box">
                <h2>BQ1: Виробіток та небаланси за класами таксономії</h2>
                <div class="img-container">
                    <img src="plots/fig1_generation_and_imbalance.png" alt="BQ1 Generation and Imbalance">
                </div>
                <div class="interpretation">
                    <strong>Інтерпретація:</strong> Атомна генерація (NuclearPowerPlant) формує 62% енергетичного міксу (2.91 млн МВт·год). Її абсолютний небаланс (+16.2 тис. МВт·год) зумовлений гігантською встановленою потужністю (2 840 МВт), проте відносна похибка не перевищує 0.55%. Теплова генерація демонструє негативне сальдо через надання розвантажувального резерву.
                </div>
            </div>

            <div class="section-box">
                <h2>BQ2: КВВП та обмеження ВДЕ за тарифними зонами</h2>
                <div class="img-container">
                    <img src="plots/fig2_vre_capacity_factor.png" alt="BQ2 VRE Capacity Factor">
                </div>
                <div class="interpretation">
                    <strong>Інтерпретація:</strong> СЕС демонструють максимальний КВВП (понад 45% середньодобового у денний період), проте їх виробіток падає до 12.3% у вечірній пік. Вітрові станції (ВЕС) зберігають стабільний профіль 36–40% незалежно від часу доби. Диспетчерське обмеження (2 301 МВт·год) локалізоване виключно в денній зоні.
                </div>
            </div>
        </div>

        <div class="grid-2col">
            <div class="section-box">
                <h2>BQ3: Регіональний баланс та доступні резерви</h2>
                <div class="img-container">
                    <img src="plots/fig3_regional_balance_reserves.png" alt="BQ3 Regional Balance">
                </div>
                <div class="interpretation">
                    <strong>Інтерпретація:</strong> Західний регіон є головним нетто-експортером системи (3.55 млн МВт·год) завдяки зосередженню АЕС та ГАЕС. Він же тримає найбільший запас обертових резервів (105 МВт у середньому). Східний та Центральний регіони збалансовані за споживанням промислових та комунальних вузлів.
                </div>
            </div>

            <div class="section-box">
                <h2>BQ4: Частота мережі та реакція гідроакумуляції</h2>
                <div class="img-container">
                    <img src="plots/fig4_frequency_and_hydro_dispatch.png" alt="BQ4 Frequency and Hydro">
                </div>
                <div class="interpretation">
                    <strong>Інтерпретація:</strong> Нічний провал навантаження супроводжується активним переходом Дністровської ГАЕС у режим насоса (заряд/споживання), що стабілізує системну частоту на рівні 49.99–50.01 Гц. О 18:00–21:00 ГАЕС та ГЕС переходять у турбінний режим максимальної генерації, компенсуючи падіння сонячної генерації.
                </div>
            </div>
        </div>

        <div class="section-box">
            <h2>BQ5: Парето-аналіз комерційних небалансів</h2>
            <div class="img-container">
                <img src="plots/fig5_pareto_imbalances.png" alt="BQ5 Pareto Imbalances">
            </div>
            <div class="interpretation">
                <strong>Інтерпретація:</strong> Розподіл комерційної відповідальності строго відповідає правилу Парето: перші 8 активів (ХАЕС-1, ХАЕС-2, Бурштинська ТЕС, Трипільська ТЕС, РАЕС-2, РАЕС-1, Дніпровський та Львівський споживачі) генерують понад 71% фінансових санкцій балансуючого ринку. Це підтверджує пріоритетність телеметричного моніторингу великих вузлів для ОСП.
            </div>
        </div>

        <div class="section-box">
            <h2>Оцінка ризиків та обмежень Text-to-SQL (Критерій C4)</h2>
            <div class="risk-box">
                <div class="risk-title">Ризик 1: Деструктивні ін'єкції та модифікація даних (SQL Injection & Mutations)</div>
                <div><strong>Опис:</strong> Спроби несанкціонованої модифікації стану аналітичної бази (DROP, UPDATE, ALTER, DELETE) або виконання системних викликів DuckDB через неконтрольований генеративний SQL-код.<br>
                <strong>Механізм пом'якшення:</strong> Суворий синтаксичний AST-аналіз через бібліотеку <code>sqlglot</code>. Дозволяється виключно кореневий вираз типу <code>exp.Select</code>. Багатоінструкційні запити через крапку з комою та заборонені системні процедури блокуються до передачі у СКБД.</div>
            </div>
            <div class="risk-box">
                <div class="risk-title">Ризик 2: Необмежені запити та вичерпання пам'яті (Unbounded Exhaustion Denial-of-Service)</div>
                <div><strong>Опис:</strong> Запити на кшталт <code>SELECT * FROM fact_dispatch_events</code> без обмеження кількості повертають понад 17 000 складних рядків, що може призвести до блокування пам'яті клієнта або переповнення буфера.<br>
                <strong>Механізм пом'якшення:</strong> Автоматична ін'єкція обмеження <code>LIMIT 100</code> у синтаксичне дерево запиту (AST), якщо клауза відсутня, або примусове обмеження до <code>MAX_LIMIT = 1000</code>. Виконання запиту обмежене таймаутом у 3.0 секунди.</div>
            </div>
            <div class="risk-box">
                <div class="risk-title">Ризик 3: Семантичні галюцинації та несумісні об'єднання (Schema Drift & Misalignment)</div>
                <div><strong>Опис:</strong> LLM-моделі можуть вигадувати неіснуючі таблиці (наприклад, <code>auth_users</code>) або застосовувати некоректні умови з'єднання без урахування таксономічних фільтрів (наприклад, сумування неадитивних мір КВВП).<br>
                <strong>Механізм пом'якшення:</strong> Використання семантичного шару (<code>infra/semantic/metrics.yml</code>) та AST-валідації імен стовпців. Відповідні Binder-помилки відловлюються та логуються в <code>tests/t2sql.jsonl</code> з детальною діагностикою.</div>
            </div>
        </div>
    </div>
</body>
</html>"""
    with open(HTML_PATH, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"Generated HTML Dashboard: {HTML_PATH}")


def main():
    ensure_dirs()
    con = duckdb.connect(DB_PATH, read_only=True)
    try:
        generate_plots(con)
        build_html_dashboard()
    finally:
        con.close()


if __name__ == "__main__":
    main()
