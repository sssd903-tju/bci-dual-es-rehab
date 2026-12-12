"""Run a native synthetic EEG session with mock stimulation."""

import argparse
from pathlib import Path

from ..config import load_config
from ..session.orchestrator import RehabOrchestrator
from ..types import SystemMode


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=[m.value for m in SystemMode], required=True)
    parser.add_argument("--duration-s", type=float, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    try:
        session = RehabOrchestrator(SystemMode(args.mode), load_config(args.config), args.seed)
        result = session.run(args.duration_s, args.output_dir)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(
        f"Simulation {result.mode} | {result.state} | {result.duration_s:g} s | "
        f"{result.samples} samples | {result.trains} trains"
    )
    if result.last_deqi:
        print(
            f"{result.assessments} evaluations | last D={result.last_deqi.deqi_index:.3f} "
            f"({result.last_deqi.state})"
        )
    print(result.directory)


if __name__ == "__main__":
    main()
