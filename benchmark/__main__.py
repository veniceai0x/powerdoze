import argparse
from dataclasses import replace
from pathlib import Path

from app.config import get_settings

from .provider import LocalLabProvider
from .reporter import write_report
from .runner import run_benchmark
from .schemas import FilterConfig


def main():
    parser = argparse.ArgumentParser(description="Run Powerdoze local lab benchmarks")
    parser.add_argument("--output", type=Path, default=Path("benchmark/results/latest"))
    parser.add_argument("--level", action="append", type=int, default=[])
    parser.add_argument("--tag", action="append", default=[])
    parser.add_argument("--id", action="append", default=[])
    parser.add_argument("--max-response-bytes", type=int, default=256)
    args = parser.parse_args()
    settings = replace(get_settings(), max_response_bytes=args.max_response_bytes)
    filters = FilterConfig(levels=args.level, tags=args.tag, ids=args.id)
    report = run_benchmark(settings, filters, provider=LocalLabProvider())
    json_path, markdown_path = write_report(report, args.output)
    print(f"Benchmark: {report.passed}/{report.total} passed ({report.pass_rate}%)")
    print(f"JSON: {json_path}")
    print(f"Markdown: {markdown_path}")


if __name__ == "__main__":
    main()
