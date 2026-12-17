"""Run `py run_pipeline.py demo --date 2026-12-16` to start on Windows."""
import sys
from freshmart.cli import main
from freshmart.contracts import ContractError

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ContractError, OSError) as error:
        # URLs/secrets are never rendered from arbitrary exceptions.
        print(str(error) if isinstance(error, ContractError) else "File or connection error: " + type(error).__name__, file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        print("Pipeline could not finish: " + type(error).__name__ + ". Check configuration and the run audit.", file=sys.stderr)
        sys.exit(1)
