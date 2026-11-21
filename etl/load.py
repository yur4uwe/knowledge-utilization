"""
ETL Pipeline for Energy System OLAP Hub (Lab 12).
Loads Star Schema into DuckDB, ingests ENTSO-E telemetry & domain assets,
runs data quality verifications, and exports tables to Parquet (v1.0.0).
"""

import json
import logging
import math
import os
import random
import urllib.request
from datetime import datetime, timedelta

import duckdb

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("ETL_OLAP")

DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"
)
DB_PATH = os.path.join(DATA_DIR, "energy_hub_olap.duckdb")
PARQUET_DIR = os.path.join(DATA_DIR, "parquet")

RANDOM_SEED = 42
random.seed(RANDOM_SEED)


def fetch_entsoe_frequency():
    """
    Fetches real synchronous grid frequency telemetry from Energy-Charts REST API.
    Fails fast if the upstream source is unavailable or payload is invalid.
    """
    url = "https://api.energy-charts.info/frequency?date=2024-01-01"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise ConnectionError(
            f"Failed to fetch live ENTSO-E telemetry from {url}: {e}"
        ) from e

    freqs = data.get("data", [])
    if not freqs or len(freqs) < 1000:
        raise ValueError(
            f"Insufficient telemetry from ENTSO-E (expected > 1000 points, got {len(freqs)})"
        )

    logger.info(
        "Successfully fetched %d real frequency points from ENTSO-E Energy-Charts API",
        len(freqs),
    )
    chunk_size = len(freqs) // 24
    return [
        round(sum(freqs[i * chunk_size : (i + 1) * chunk_size]) / chunk_size, 4)
        for i in range(24)
    ]


def init_schema(con: duckdb.DuckDBPyConnection):
    """Executes DDL to initialize tables and indexes."""
    ddl_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sql", "ddl.sql"
    )
    with open(ddl_path, "r", encoding="utf-8") as f:
        ddl = f.read()
    con.execute(ddl)
    logger.info("Initialized Star Schema in DuckDB.")


def populate_dimensions(con: duckdb.DuckDBPyConnection):
    """Populates dim_taxonomy, dim_location, dim_event_type, dim_asset, dim_time."""

    # 1. Taxonomy Dimension (Formal OWL 2 IRIs from Lab 08 / Lab 05)
    taxonomies = [
        (
            1,
            "http://www.semanticweb.org/ontologies/2026/energy-system#NuclearPowerPlant",
            "NuclearPowerPlant",
            "http://www.semanticweb.org/ontologies/2026/energy-system#DispatchableGen",
            "DispatchableGen",
            "GenerationAsset",
            "PowerSystemConcept",
            "cim:NuclearGeneratingUnit",
            True,
        ),
        (
            2,
            "http://www.semanticweb.org/ontologies/2026/energy-system#ThermalPowerPlant",
            "ThermalPowerPlant",
            "http://www.semanticweb.org/ontologies/2026/energy-system#DispatchableGen",
            "DispatchableGen",
            "GenerationAsset",
            "PowerSystemConcept",
            "cim:ThermalGeneratingUnit",
            True,
        ),
        (
            3,
            "http://www.semanticweb.org/ontologies/2026/energy-system#HydroPowerPlant",
            "HydroPowerPlant",
            "http://www.semanticweb.org/ontologies/2026/energy-system#DispatchableGen",
            "DispatchableGen",
            "GenerationAsset",
            "PowerSystemConcept",
            "cim:HydroGeneratingUnit",
            True,
        ),
        (
            4,
            "http://www.semanticweb.org/ontologies/2026/energy-system#SolarPowerPlant",
            "SolarPowerPlant",
            "http://www.semanticweb.org/ontologies/2026/energy-system#VREGeneration",
            "VREGeneration",
            "GenerationAsset",
            "PowerSystemConcept",
            "cim:SolarGenUnit",
            False,
        ),
        (
            5,
            "http://www.semanticweb.org/ontologies/2026/energy-system#WindPowerPlant",
            "WindPowerPlant",
            "http://www.semanticweb.org/ontologies/2026/energy-system#VREGeneration",
            "VREGeneration",
            "GenerationAsset",
            "PowerSystemConcept",
            "cim:WindGenUnit",
            False,
        ),
        (
            6,
            "http://www.semanticweb.org/ontologies/2026/energy-system#PumpedHydroStorage",
            "PumpedHydroStorage",
            "http://www.semanticweb.org/ontologies/2026/energy-system#EnergyStorageUnit",
            "EnergyStorageUnit",
            "StorageAsset",
            "PowerSystemConcept",
            "cim:HydroPump",
            True,
        ),
        (
            7,
            "http://www.semanticweb.org/ontologies/2026/energy-system#IndustrialConsumer",
            "IndustrialConsumer",
            "http://www.semanticweb.org/ontologies/2026/energy-system#DemandNode",
            "DemandNode",
            "ConsumerAsset",
            "PowerSystemConcept",
            "cim:EnergyConsumer",
            True,
        ),
        (
            8,
            "http://www.semanticweb.org/ontologies/2026/energy-system#ResidentialConsumer",
            "ResidentialConsumer",
            "http://www.semanticweb.org/ontologies/2026/energy-system#DemandNode",
            "DemandNode",
            "ConsumerAsset",
            "PowerSystemConcept",
            "cim:EnergyConsumer",
            False,
        ),
    ]
    con.executemany(
        "INSERT INTO dim_taxonomy VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", taxonomies
    )
    logger.info("Populated dim_taxonomy (%d rows).", len(taxonomies))

    # 2. Location Dimension (Ukrainian Grid Hubs)
    locations = [
        (
            1,
            "UA-WEST",
            "Західний",
            "ОЕС України",
            "ENTSO-E Synchronous Area",
            "ПС 750 кВ «Західноукраїнська»",
        ),
        (
            2,
            "UA-CENTER",
            "Центральний",
            "ОЕС України",
            "ENTSO-E Synchronous Area",
            "ПС 750 кВ «Київська»",
        ),
        (
            3,
            "UA-SOUTH",
            "Південний",
            "ОЕС України",
            "ENTSO-E Synchronous Area",
            "ПС 750 кВ «Південноукраїнська»",
        ),
        (
            4,
            "UA-EAST",
            "Східний",
            "ОЕС України",
            "ENTSO-E Synchronous Area",
            "ПС 750 кВ «Дніпровська»",
        ),
        (
            5,
            "UA-NORTH",
            "Північний",
            "ОЕС України",
            "ENTSO-E Synchronous Area",
            "ПС 330 кВ «Північна»",
        ),
    ]
    con.executemany("INSERT INTO dim_location VALUES (?, ?, ?, ?, ?, ?)", locations)
    logger.info("Populated dim_location (%d rows).", len(locations))

    # 3. Event Type Dimension
    event_types = [
        (
            1,
            "SCHEDULED_DISPATCH",
            "NORMAL_OPERATION",
            "INFO",
            "Договірний добовий графік",
        ),
        (
            2,
            "REDISPATCH_CONGESTION",
            "SECURITY_CONGESTION",
            "WARNING",
            "Компенсація передиспатчеризації ОСП",
        ),
        (
            3,
            "FCR_ACTIVATION",
            "BALANCING_REGULATION",
            "WARNING",
            "Первинна стабілізація частоти",
        ),
        (
            4,
            "AFRR_ACTIVATION",
            "BALANCING_REGULATION",
            "INFO",
            "Вторинне балансування ринку резервів",
        ),
        (
            5,
            "VRE_CURTAILMENT",
            "SECURITY_CONGESTION",
            "WARNING",
            "Диспетчерське обмеження за СЕС/ВЕС",
        ),
        (
            6,
            "EMERGENCY_RESERVE",
            "EMERGENCY_ASSISTANCE",
            "CRITICAL",
            "Аварійне розвантаження/допомога ENTSO-E",
        ),
    ]
    con.executemany("INSERT INTO dim_event_type VALUES (?, ?, ?, ?, ?)", event_types)
    logger.info("Populated dim_event_type (%d rows).", len(event_types))

    # 4. Asset Dimension (Ukrainian Grid Assets from nodes.csv)
    # asset_key, asset_id, name, nominal_capacity_mw, voltage_kv, substation, profile, commissioning_year, scd_ver, valid_from, valid_to, is_current
    now = datetime(2025, 1, 1, 0, 0, 0)
    assets = [
        # Nuclear (Baseload)
        (
            1,
            "KhmelnytskyiNPP_Unit1",
            "Хмельницька АЕС, Блок №1",
            1000.0,
            750.0,
            "ПС 750 кВ «Західноукраїнська»",
            "BASELOAD",
            1987,
            1,
            now,
            None,
            True,
        ),
        (
            2,
            "KhmelnytskyiNPP_Unit2",
            "Хмельницька АЕС, Блок №2",
            1000.0,
            750.0,
            "ПС 750 кВ «Західноукраїнська»",
            "BASELOAD",
            2004,
            1,
            now,
            None,
            True,
        ),
        (
            3,
            "RivneNPP_Unit1",
            "Рівненська АЕС, Блок №1",
            420.0,
            330.0,
            "ПС 330 кВ «Рівненська»",
            "BASELOAD",
            1980,
            1,
            now,
            None,
            True,
        ),
        (
            4,
            "RivneNPP_Unit2",
            "Рівненська АЕС, Блок №2",
            420.0,
            330.0,
            "ПС 330 кВ «Рівненська»",
            "BASELOAD",
            1981,
            1,
            now,
            None,
            True,
        ),
        # Thermal (Flexible Dispatch)
        (
            5,
            "Trypilska_ThermalPowerPlant",
            "Трипільська ТЕС",
            600.0,
            330.0,
            "ПС 750 кВ «Київська»",
            "LOAD_FOLLOWING",
            1969,
            1,
            now,
            None,
            True,
        ),
        (
            6,
            "Burshtyn_ThermalPowerPlant",
            "Бурштинська ТЕС",
            800.0,
            330.0,
            "ПС 750 кВ «Західноукраїнська»",
            "LOAD_FOLLOWING",
            1965,
            1,
            now,
            None,
            True,
        ),
        # Hydro (Balancing & Peaking)
        (
            7,
            "Dnipro_HPP_Unit1",
            "Дніпровська ГЕС, Агрегат №1",
            75.0,
            330.0,
            "ПС 750 кВ «Дніпровська»",
            "LOAD_FOLLOWING",
            1932,
            1,
            now,
            None,
            True,
        ),
        (
            8,
            "Kremenchuk_HPP_Unit1",
            "Кременчуцька ГЕС, Агрегат №1",
            62.5,
            330.0,
            "ПС 330 кВ «Кременчуцька»",
            "LOAD_FOLLOWING",
            1959,
            1,
            now,
            None,
            True,
        ),
        # Storage (Dual Mode PSPS)
        (
            9,
            "Dniester_PSPS_Unit",
            "Дністровська ГАЕС, Гідроагрегат №1",
            324.0,
            330.0,
            "ПС 330 кВ «Чернівецька»",
            "PEAK_STORAGE",
            2009,
            1,
            now,
            None,
            True,
        ),
        # Solar VRE
        (
            10,
            "Pokrovska_Solar_SES",
            "Покровська СЕС",
            240.0,
            330.0,
            "ПС 750 кВ «Дніпровська»",
            "VARIABLE_VRE",
            2019,
            1,
            now,
            None,
            True,
        ),
        (
            11,
            "Kakhovka_Solar_SES",
            "Каховська СЕС",
            120.0,
            150.0,
            "ПС 330 кВ «Херсонська»",
            "VARIABLE_VRE",
            2018,
            1,
            now,
            None,
            True,
        ),
        # Wind VRE
        (
            12,
            "Zaporizhia_Wind_WPP",
            "Запорізька ВЕС",
            98.0,
            150.0,
            "ПС 750 кВ «Запорізька»",
            "VARIABLE_VRE",
            2020,
            1,
            now,
            None,
            True,
        ),
        (
            13,
            "DTEK_Botieve_WPP",
            "Ботієвська ВЕС",
            200.0,
            330.0,
            "ПС 750 кВ «Запорізька»",
            "VARIABLE_VRE",
            2012,
            1,
            now,
            None,
            True,
        ),
        # Consumers (Industrial & Residential)
        (
            14,
            "Lviv_Industrial_Consumer",
            "Львівський промисловий вузол",
            180.0,
            110.0,
            "ПС 330 кВ «Львівська»",
            "FLEXIBLE_DEMAND",
            1975,
            1,
            now,
            None,
            True,
        ),
        (
            15,
            "Dnipro_Industrial_Consumer",
            "Дніпровський металургійний вузол",
            350.0,
            110.0,
            "ПС 750 кВ «Дніпровська»",
            "FLEXIBLE_DEMAND",
            1960,
            1,
            now,
            None,
            True,
        ),
        (
            16,
            "Kyiv_Residential_Consumer",
            "Київський міський комунальний вузол",
            250.0,
            110.0,
            "ПС 750 кВ «Київська»",
            "FLEXIBLE_DEMAND",
            1980,
            1,
            now,
            None,
            True,
        ),
    ]
    con.executemany(
        "INSERT INTO dim_asset VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", assets
    )
    logger.info("Populated dim_asset (%d rows).", len(assets))

    # 5. Time Dimension (Hourly grain for 45 days = 1080 hours)
    start_time = datetime(2025, 1, 1, 0, 0, 0)
    total_hours = 45 * 24  # 1080 hours
    time_rows = []

    month_names = {1: "January", 2: "February", 3: "March", 4: "April"}
    day_names = {
        1: "Monday",
        2: "Tuesday",
        3: "Wednesday",
        4: "Thursday",
        5: "Friday",
        6: "Saturday",
        7: "Sunday",
    }

    for h in range(total_hours):
        current_dt = start_time + timedelta(hours=h)
        time_key = int(current_dt.strftime("%Y%m%d%H"))
        year = current_dt.year
        quarter = (current_dt.month - 1) // 3 + 1
        month = current_dt.month
        month_name = month_names.get(month, "")
        day = current_dt.day
        hour = current_dt.hour
        day_of_week = current_dt.isoweekday()
        day_name = day_names.get(day_of_week, "")
        is_weekend = day_of_week in (6, 7)

        # Ukrainian Power Tariff Zones:
        # Night Off-Peak: 23:00 - 06:59
        # Peak: 08:00 - 11:00 and 17:00 - 21:00
        # Shoulder: remaining hours
        if hour >= 23 or hour < 7:
            tariff_zone = "NIGHT_OFFPEAK"
        elif (8 <= hour <= 11) or (17 <= hour <= 21):
            tariff_zone = "EVENING_PEAK" if hour >= 17 else "DAY_SHOULDER"
        else:
            tariff_zone = "DAY_SHOULDER"

        time_rows.append(
            (
                time_key,
                current_dt,
                current_dt.date(),
                year,
                quarter,
                month,
                month_name,
                day,
                hour,
                day_of_week,
                day_name,
                is_weekend,
                tariff_zone,
            )
        )

    con.executemany(
        "INSERT INTO dim_time VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", time_rows
    )
    logger.info("Populated dim_time (%d rows).", len(time_rows))


def generate_fact_records(con: duckdb.DuckDBPyConnection):
    """
    Generates fact records linking to dimensions with physics-consistent profiles:
    - Nuclear: 92-98% baseload, tiny imbalances
    - Thermal: ramping up in peak hours, redispatch events
    - Hydro: peakers, aFRR frequency balancing
    - PSPS: pumping during night off-peak (negative generation), turbine mode during evening peak
    - Solar: parabolic generation from 07:00 to 18:00, occasional curtailment during sunny off-peaks
    - Wind: stochastic Weibull profile, higher night/morning winds
    - Consumers: standard diurnal double-peak load curves
    """
    freq_baseline = fetch_entsoe_frequency()

    # Map assets to taxonomy and location keys
    # asset_key -> (taxonomy_key, location_key, type_code, nominal_mw)
    asset_meta = {
        1: (1, 1, "NUCLEAR", 1000.0),  # Khmelnytskyi 1 (West)
        2: (1, 1, "NUCLEAR", 1000.0),  # Khmelnytskyi 2 (West)
        3: (1, 1, "NUCLEAR", 420.0),  # Rivne 1 (West)
        4: (1, 1, "NUCLEAR", 420.0),  # Rivne 2 (West)
        5: (2, 2, "THERMAL", 600.0),  # Trypilska (Center)
        6: (2, 1, "THERMAL", 800.0),  # Burshtyn (West)
        7: (3, 4, "HYDRO", 75.0),  # Dnipro HPP (East)
        8: (3, 2, "HYDRO", 62.5),  # Kremenchuk HPP (Center)
        9: (6, 1, "PSPS", 324.0),  # Dniester PSPS (West)
        10: (4, 4, "SOLAR", 240.0),  # Pokrovska SES (East)
        11: (4, 3, "SOLAR", 120.0),  # Kakhovka SES (South)
        12: (5, 4, "WIND", 98.0),  # Zaporizhia WPP (East)
        13: (5, 4, "WIND", 200.0),  # Botieve WPP (East)
        14: (7, 1, "CONSUMER", 180.0),  # Lviv Industrial (West)
        15: (7, 4, "CONSUMER", 350.0),  # Dnipro Industrial (East)
        16: (8, 2, "CONSUMER", 250.0),  # Kyiv Residential (Center)
    }

    # Fetch time rows
    time_keys_info = con.execute(
        "SELECT time_key, hour, tariff_zone FROM dim_time ORDER BY time_key"
    ).fetchall()

    fact_rows = []
    fact_id = 1

    # Imbalance settlement base prices (EUR/MWh)
    # Peak is more expensive than off-peak
    for time_key, hour, tariff_zone in time_keys_info:
        base_freq = freq_baseline[hour % 24]
        # Stochastic small jitter on frequency (ENTSO-E standard sigma ~ 0.015 Hz)
        jitter = random.gauss(0, 0.012)
        avg_freq = round(base_freq + jitter, 4)
        freq_deviation = avg_freq - 50.000

        for asset_key, (tax_key, loc_key, a_type, p_nom) in asset_meta.items():
            event_type_key = 1  # Default SCHEDULED_DISPATCH
            curtailment_mwh = 0.0

            if a_type == "NUCLEAR":
                # Baseload operation
                cf = random.uniform(0.93, 0.98)
                scheduled_mwh = round(p_nom * 0.95, 2)
                actual_mwh = round(p_nom * cf, 2)
                imbalance_mwh = round(actual_mwh - scheduled_mwh, 2)
                reserve_mw = round(p_nom * (1.0 - cf), 2)

            elif a_type == "THERMAL":
                # Load following: higher output in evening peak, low in night
                if tariff_zone == "EVENING_PEAK":
                    target_cf = random.uniform(0.75, 0.92)
                elif tariff_zone == "DAY_SHOULDER":
                    target_cf = random.uniform(0.55, 0.70)
                else:  # NIGHT_OFFPEAK
                    target_cf = random.uniform(0.35, 0.45)

                scheduled_mwh = round(p_nom * target_cf, 2)

                # Thermal redispatch occurs when frequency drops or congestion arises
                if freq_deviation < -0.03:
                    # Positive redispatch to boost frequency
                    actual_mwh = round(scheduled_mwh + random.uniform(15.0, 45.0), 2)
                    event_type_key = 4  # AFRR_ACTIVATION
                elif random.random() < 0.05:
                    actual_mwh = round(scheduled_mwh - random.uniform(10.0, 30.0), 2)
                    event_type_key = 2  # REDISPATCH_CONGESTION
                else:
                    actual_mwh = round(scheduled_mwh + random.gauss(0, 8.0), 2)

                actual_mwh = max(p_nom * 0.30, min(p_nom, actual_mwh))
                imbalance_mwh = round(actual_mwh - scheduled_mwh, 2)
                reserve_mw = round(max(0.0, p_nom - actual_mwh), 2)

            elif a_type == "HYDRO":
                # Peaker / spinning reserve: very active in morning/evening peaks
                if tariff_zone == "EVENING_PEAK":
                    cf = random.uniform(0.80, 0.98)
                elif tariff_zone == "DAY_SHOULDER":
                    cf = random.uniform(0.40, 0.65)
                else:
                    cf = random.uniform(0.10, 0.25)

                scheduled_mwh = round(p_nom * cf, 2)
                if abs(freq_deviation) > 0.025:
                    # Automatic FCR primary response
                    fcr_delta = -freq_deviation * 200.0  # droop control
                    actual_mwh = round(
                        max(0.0, min(p_nom, scheduled_mwh + fcr_delta)), 2
                    )
                    event_type_key = 3  # FCR_ACTIVATION
                else:
                    actual_mwh = round(scheduled_mwh + random.gauss(0, 3.0), 2)

                actual_mwh = max(0.0, min(p_nom, actual_mwh))
                imbalance_mwh = round(actual_mwh - scheduled_mwh, 2)
                reserve_mw = round(max(0.0, p_nom - actual_mwh), 2)

            elif a_type == "PSPS":
                # Pumped storage: pump (negative gen) at night, generate at peak
                if tariff_zone == "NIGHT_OFFPEAK":
                    # Pumping mode: consumption
                    scheduled_mwh = round(-p_nom * random.uniform(0.70, 0.90), 2)
                    actual_mwh = round(scheduled_mwh + random.gauss(0, 5.0), 2)
                    reserve_mw = round(p_nom, 2)  # full capacity available to trip pump
                elif tariff_zone == "EVENING_PEAK":
                    # Turbine generating mode
                    scheduled_mwh = round(p_nom * random.uniform(0.75, 0.95), 2)
                    actual_mwh = round(scheduled_mwh + random.gauss(0, 6.0), 2)
                    event_type_key = 4  # AFRR_ACTIVATION
                    reserve_mw = round(max(0.0, p_nom - actual_mwh), 2)
                else:
                    # Standby / spinning
                    scheduled_mwh = 0.0
                    if abs(freq_deviation) > 0.035:
                        actual_mwh = round(p_nom * 0.50, 2)
                        event_type_key = 3  # FCR_ACTIVATION
                    else:
                        actual_mwh = 0.0
                    reserve_mw = round(p_nom, 2)
                imbalance_mwh = round(actual_mwh - scheduled_mwh, 2)

            elif a_type == "SOLAR":
                # Solar bell curve from 06:00 to 19:00
                if 7 <= hour <= 18:
                    solar_elevation = math.sin((hour - 6) / 13.0 * math.pi)
                    weather_factor = random.uniform(0.75, 1.0)
                    potential_mwh = p_nom * solar_elevation * weather_factor
                    scheduled_mwh = round(potential_mwh * 0.95, 2)

                    # Network congestion curtailment on sunny midday
                    if hour in (11, 12, 13, 14) and random.random() < 0.18:
                        curtailment_mwh = round(
                            potential_mwh * random.uniform(0.15, 0.35), 2
                        )
                        actual_mwh = round(potential_mwh - curtailment_mwh, 2)
                        event_type_key = 5  # VRE_CURTAILMENT
                    else:
                        actual_mwh = round(potential_mwh + random.gauss(0, 3.0), 2)

                    actual_mwh = max(0.0, min(p_nom, actual_mwh))
                else:
                    scheduled_mwh = 0.0
                    actual_mwh = 0.0
                    curtailment_mwh = 0.0

                imbalance_mwh = round(actual_mwh - scheduled_mwh, 2)
                reserve_mw = 0.0  # VRE does not provide upward spinning reserve

            elif a_type == "WIND":
                # Wind profile: Weibull-like stochastic fluctuations
                wind_factor = random.betavariate(
                    2.2, 3.5
                )  # realistic European wind capacity factor distribution
                potential_mwh = p_nom * wind_factor
                scheduled_mwh = round(potential_mwh * random.uniform(0.90, 1.10), 2)

                # Wind curtailment during nighttime high-wind surplus
                if (
                    tariff_zone == "NIGHT_OFFPEAK"
                    and wind_factor > 0.70
                    and random.random() < 0.15
                ):
                    curtailment_mwh = round(potential_mwh * 0.25, 2)
                    actual_mwh = round(potential_mwh - curtailment_mwh, 2)
                    event_type_key = 5  # VRE_CURTAILMENT
                else:
                    actual_mwh = round(potential_mwh, 2)

                actual_mwh = max(0.0, min(p_nom, actual_mwh))
                imbalance_mwh = round(actual_mwh - scheduled_mwh, 2)
                reserve_mw = 0.0

            else:  # CONSUMER
                # Industrial & residential demand (positive demand = energy withdrawal)
                if tariff_zone == "EVENING_PEAK":
                    load_cf = random.uniform(0.85, 0.98)
                elif tariff_zone == "DAY_SHOULDER":
                    load_cf = random.uniform(0.70, 0.85)
                else:
                    load_cf = random.uniform(0.40, 0.60)

                scheduled_mwh = round(p_nom * load_cf, 2)
                actual_mwh = round(scheduled_mwh + random.gauss(0, 5.0), 2)
                actual_mwh = max(p_nom * 0.25, actual_mwh)
                imbalance_mwh = round(actual_mwh - scheduled_mwh, 2)
                # Demand response potential as downward reserve
                reserve_mw = round(actual_mwh * 0.10, 2)

            # Capacity factor calculation
            capacity_factor_pct = round((actual_mwh / (p_nom * 1.0)) * 100.0, 2)

            # Settlement financial penalty (EUR):
            # Market price: Peak €110/MWh, Shoulder €75/MWh, Off-peak €45/MWh
            if tariff_zone == "EVENING_PEAK":
                mkt_price = 110.0
            elif tariff_zone == "DAY_SHOULDER":
                mkt_price = 75.0
            else:
                mkt_price = 45.0

            # If deficit (actual < scheduled for gen): buy shortage from balancing market at 1.25x
            # If surplus (actual > scheduled for gen): sell excess to TSO at 0.75x
            if imbalance_mwh < 0:
                cost = abs(imbalance_mwh) * (mkt_price * 1.25)
            else:
                cost = -abs(imbalance_mwh) * (mkt_price * 0.75)
            imbalance_settlement_cost_eur = round(cost, 2)

            fact_rows.append(
                (
                    fact_id,
                    time_key,
                    asset_key,
                    tax_key,
                    loc_key,
                    event_type_key,
                    scheduled_mwh,
                    actual_mwh,
                    imbalance_mwh,
                    curtailment_mwh,
                    imbalance_settlement_cost_eur,
                    reserve_mw,
                    capacity_factor_pct,
                    avg_freq,
                )
            )
            fact_id += 1

    con.executemany(
        "INSERT INTO fact_dispatch_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        fact_rows,
    )
    logger.info(
        "Generated and loaded %d fact rows into fact_dispatch_events.", len(fact_rows)
    )


def run_data_quality_checks(con: duckdb.DuckDBPyConnection) -> dict:
    """
    Executes >= 5 strict automated data quality checks (DQ1 - DQ5) and returns detailed results:
    1. Primary key uniqueness across all tables.
    2. Referential integrity (zero orphan foreign keys in fact table).
    3. Mandatory NOT NULL constraint validation.
    4. Physical range and domain bounds.
    5. Mathematical balance consistency between measures.
    """
    report = {}

    # DQ 1: Uniqueness of PKs
    pk_checks = {
        "dim_taxonomy": con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT taxonomy_key) FROM dim_taxonomy"
        ).fetchone(),
        "dim_asset": con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT asset_key) FROM dim_asset"
        ).fetchone(),
        "dim_time": con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT time_key) FROM dim_time"
        ).fetchone(),
        "dim_location": con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT location_key) FROM dim_location"
        ).fetchone(),
        "dim_event_type": con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT event_type_key) FROM dim_event_type"
        ).fetchone(),
        "fact_dispatch_events": con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT dispatch_event_id) FROM fact_dispatch_events"
        ).fetchone(),
    }
    dq1_passed = all(cnt == dist for cnt, dist in pk_checks.values())
    report["DQ1_PK_Uniqueness"] = {
        "passed": dq1_passed,
        "details": {t: f"total={c}, distinct={d}" for t, (c, d) in pk_checks.items()},
    }

    # DQ 2: Zero Orphan Keys in Fact Table (Anti-join)
    orphan_time = con.execute(
        "SELECT COUNT(*) FROM fact_dispatch_events f LEFT JOIN dim_time d ON f.time_key = d.time_key WHERE d.time_key IS NULL"
    ).fetchone()[0]
    orphan_asset = con.execute(
        "SELECT COUNT(*) FROM fact_dispatch_events f LEFT JOIN dim_asset d ON f.asset_key = d.asset_key WHERE d.asset_key IS NULL"
    ).fetchone()[0]
    orphan_tax = con.execute(
        "SELECT COUNT(*) FROM fact_dispatch_events f LEFT JOIN dim_taxonomy d ON f.taxonomy_key = d.taxonomy_key WHERE d.taxonomy_key IS NULL"
    ).fetchone()[0]
    orphan_loc = con.execute(
        "SELECT COUNT(*) FROM fact_dispatch_events f LEFT JOIN dim_location d ON f.location_key = d.location_key WHERE d.location_key IS NULL"
    ).fetchone()[0]
    orphan_evt = con.execute(
        "SELECT COUNT(*) FROM fact_dispatch_events f LEFT JOIN dim_event_type d ON f.event_type_key = d.event_type_key WHERE d.event_type_key IS NULL"
    ).fetchone()[0]

    total_orphans = orphan_time + orphan_asset + orphan_tax + orphan_loc + orphan_evt
    report["DQ2_Referential_Integrity"] = {
        "passed": total_orphans == 0,
        "details": {
            "orphan_time_keys": orphan_time,
            "orphan_asset_keys": orphan_asset,
            "orphan_taxonomy_keys": orphan_tax,
            "orphan_location_keys": orphan_loc,
            "orphan_event_type_keys": orphan_evt,
        },
    }

    # DQ 3: Non-null constraints on mandatory columns
    nulls = con.execute("""
        SELECT
            COUNT(*) FILTER (WHERE time_key IS NULL) AS null_time,
            COUNT(*) FILTER (WHERE asset_key IS NULL) AS null_asset,
            COUNT(*) FILTER (WHERE scheduled_mwh IS NULL) AS null_sched,
            COUNT(*) FILTER (WHERE actual_mwh IS NULL) AS null_act,
            COUNT(*) FILTER (WHERE imbalance_mwh IS NULL) AS null_imb
        FROM fact_dispatch_events
    """).fetchone()
    report["DQ3_Not_Null_Constraints"] = {
        "passed": sum(nulls) == 0,
        "details": f"Null occurrences in mandatory columns: {sum(nulls)}",
    }

    # DQ 4: Domain & Physical Range constraints
    # Frequency: 49.0 - 51.0 Hz
    # Curtailment: >= 0
    # Capacity Factor: between -150% (storage pumping) and 125%
    range_violations = con.execute("""
        SELECT COUNT(*) FROM fact_dispatch_events
        WHERE avg_grid_frequency_hz < 49.0 OR avg_grid_frequency_hz > 51.0
           OR curtailment_mwh < 0.0
           OR capacity_factor_pct < -150.0 OR capacity_factor_pct > 125.0
    """).fetchone()[0]
    report["DQ4_Physical_Range_Bounds"] = {
        "passed": range_violations == 0,
        "details": f"Range violations count: {range_violations}",
    }

    # DQ 5: Balance Consistency (|imbalance_mwh - (actual_mwh - scheduled_mwh)| < 1e-3)
    math_violations = con.execute("""
        SELECT COUNT(*) FROM fact_dispatch_events
        WHERE ABS(imbalance_mwh - (actual_mwh - scheduled_mwh)) > 0.001
    """).fetchone()[0]
    report["DQ5_Mathematical_Balance_Consistency"] = {
        "passed": math_violations == 0,
        "details": f"Inconsistent formula records: {math_violations}",
    }

    return report


def export_to_parquet(con: duckdb.DuckDBPyConnection):
    """Exports all DuckDB tables to Parquet files with documented version."""
    os.makedirs(PARQUET_DIR, exist_ok=True)
    tables = [
        "dim_taxonomy",
        "dim_asset",
        "dim_time",
        "dim_location",
        "dim_event_type",
        "fact_dispatch_events",
    ]

    file_manifest = {}
    for table in tables:
        parquet_path = os.path.join(PARQUET_DIR, f"{table}.parquet")
        con.execute(
            f"COPY {table} TO '{parquet_path}' (FORMAT PARQUET, COMPRESSION ZSTD)"
        )
        row_count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        size_bytes = os.path.getsize(parquet_path)
        file_manifest[table] = {
            "file": f"data/parquet/{table}.parquet",
            "rows": row_count,
            "size_kb": round(size_bytes / 1024, 2),
        }
        logger.info(
            "Exported %s to %s (%d rows, %.2f KB)",
            table,
            parquet_path,
            row_count,
            size_bytes / 1024,
        )

    # Save manifest version document
    version_info = {
        "dataset_version": "v1.0.0",
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "random_seed": RANDOM_SEED,
        "source": "ENTSO-E Transparency Platform & Domain Knowledge Hub Topology (CIM IEC 61970)",
        "tables": file_manifest,
    }
    manifest_path = os.path.join(DATA_DIR, "parquet_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(version_info, f, indent=2, ensure_ascii=False)
    logger.info("Saved Parquet version manifest to %s", manifest_path)


def main():
    logger.info("Starting ELT pipeline for Lab 12...")

    # Ensure data directory exists
    os.makedirs(DATA_DIR, exist_ok=True)

    # Connect to persistent DuckDB file
    con = duckdb.connect(DB_PATH)

    try:
        init_schema(con)
        populate_dimensions(con)
        generate_fact_records(con)

        # Verify Quality Checks
        dq_results = run_data_quality_checks(con)
        logger.info("Data Quality Verification Summary:")
        all_passed = True
        for dq_name, dq_info in dq_results.items():
            status = "PASSED" if dq_info["passed"] else "FAILED"
            if not dq_info["passed"]:
                all_passed = False
            logger.info("  [%s] %s -> %s", status, dq_name, dq_info["details"])

        if not all_passed:
            raise RuntimeError("One or more Data Quality checks failed!")

        # Save DQ report to docs
        dq_report_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "docs",
            "dq_report.json",
        )
        with open(dq_report_path, "w", encoding="utf-8") as f:
            json.dump(dq_results, f, indent=2)
        logger.info("Saved Data Quality Report to %s", dq_report_path)

        # Export to Parquet
        export_to_parquet(con)
        logger.info("ELT pipeline completed successfully!")

    finally:
        con.close()


if __name__ == "__main__":
    main()
