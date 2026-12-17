"""Build/test PostgreSQL marts, reading connection details from DATABASE_URL."""
import os
import sys
from pathlib import Path

if __name__ == "__main__":
    if not os.getenv("DATABASE_URL"):
        sys.exit("Set DATABASE_URL before running dbt")
    from psycopg.conninfo import conninfo_to_dict
    from dbt.cli.main import dbtRunner
    try:
        details = conninfo_to_dict(os.environ["DATABASE_URL"])
        for key, default in [("host", "localhost"), ("port", "5432"), ("user", "freshmart"),
                             ("password", ""), ("dbname", "freshmart"), ("sslmode", "require")]:
            target = "DBT_DATABASE" if key == "dbname" else "DBT_" + key.upper()
            os.environ[target] = details.get(key, default)
        os.environ["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"
        folder = str(Path(__file__).resolve().parents[1] / "dbt")
        result = dbtRunner().invoke(["build", "--project-dir", folder, "--profiles-dir", folder,
                                     "--no-use-colors"])
        sys.exit(0 if result.success else 1)
    except Exception as error:
        sys.exit("dbt configuration/build failed: " + type(error).__name__)
