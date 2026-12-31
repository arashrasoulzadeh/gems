"""Print actual Lighthouse results, preserving raw evidence as workflow artifacts."""
import argparse
import json
from pathlib import Path


def summary(report):
    categories = {key: round(value["score"] * 100) for key, value in report["categories"].items() if value.get("score") is not None}
    metrics = {}
    for key in ("first-contentful-paint", "largest-contentful-paint", "total-blocking-time",
                "cumulative-layout-shift", "speed-index"):
        audit = report["audits"].get(key, {})
        metrics[key] = audit.get("displayValue", "N/A")
    return categories, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--minimum", type=int, default=95)
    args = parser.parse_args()
    failed = False
    lines = ["## Lighthouse performance", "", "| Profile | Performance | Accessibility | Best practices | SEO |",
             "|---|---:|---:|---:|---:|"]
    for path in args.reports:
        report = json.loads(path.read_text())
        categories, metrics = summary(report)
        print(path.stem.upper() + ":", json.dumps({"scores": categories, "metrics": metrics}, ensure_ascii=False))
        lines.append(f"| {path.stem} | {categories.get('performance', 'N/A')} | {categories.get('accessibility', 'N/A')} | {categories.get('best-practices', 'N/A')} | {categories.get('seo', 'N/A')} |")
        if categories.get("performance", 0) < args.minimum:
            failed = True
    import os
    if output := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(output, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n\nTarget: 100; regression floor: " + str(args.minimum) + ". Scores vary across network/device conditions.\n")
    if failed:
        raise SystemExit(f"Performance regression: score below {args.minimum}.")
