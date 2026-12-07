"""Print the SE14 dashboard from the original and cleaned KMS snapshots."""

from datetime import date
from operator import ge, le

from src.quality.profile import accuracy_sample, profile, review
from src.quality.snapshot import BASELINE, CLEANED


# Key, display name, support threshold, audit threshold. Ratios are minima;
# the OWL conflict count is a maximum.
METRICS = (
    ("completeness", "Повнота", 0.99, 1),
    ("consistency", "Конфлікти типів", 0, 0),
    ("accuracy_source_fidelity", "Відповідність джерелу", 0.95, 1),
    ("freshness_1095_days", "Актуальність", 0.90, 0.50),
    ("entity_uniqueness", "Унікальність", 0.95, 1),
    ("origin_metadata", "Походження", 1, 1),
    ("accessibility_by_id", "Доступність за ID", 0.99, 1),
    ("edge_reference_integrity", "Цілісність посилань", 1, 1),
)


def main():
    sample = accuracy_sample()
    before, after = (
        profile(snapshot, date(2026, 11, 30), review(snapshot, sample))["metrics"]
        for snapshot in (BASELINE, CLEANED)
    )
    print("| Метрика | До | Після | Чат | Аудит |")
    print("|---|---:|---:|---:|---:|")
    totals = [[0, 0], [0, 0]]
    for key, label, chat, audit in METRICS:
        measurements = (before[key], after[key])
        if key == "consistency":
            values = [str(m["value"]) for m in measurements]
            targets = [f"≤{limit}" for limit in (chat, audit)]
            meets = le
        else:
            values = [f"{m['numerator']}/{m['denominator']}" for m in measurements]
            targets = [f"≥{limit:.0%}" for limit in (chat, audit)]
            meets = ge
        print("| " + " | ".join([label, *values, *targets]) + " |")
        for scenario, limit in enumerate((chat, audit)):
            for stage, m in enumerate(measurements):
                totals[scenario][stage] += meets(m["value"], limit)
    print()
    for scenario, (first, last) in zip(("Чат", "Аудит"), totals):
        print(f"{scenario}: {first}/8 → {last}/8.")
    print(f"Спрацювання всіх правил: {before['validation_violations']['value']} → {after['validation_violations']['value']}.")


if __name__ == "__main__":
    main()
