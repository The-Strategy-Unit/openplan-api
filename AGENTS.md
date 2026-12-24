# OpenPlan API instructions

- Implement API code under `src/openplan/`; keep tests under the matching `tests/openplan/` package.

- Strucutre tests with arrange, act, assert comments.

- Define API handlers in blueprint modules under `src/openplan/`; register each blueprint in `function_app.py`. Follow neighboring API route patterns: define request models and validation with Pydantic, document API routes with `@openapi`, and wrap API routes with `@handle_route_errors`.

- Use the Parquet, CSV, and JSON readers in `openplan.api.v1.data` for dataset files. They share a download cache. Use Polars for tabular data. Keep Azure storage access and credential handling in `src/openplan/api/v1/data.py` and configuration in `src/openplan/api/v1/settings.py`. If a new reader is needed, name the dataset and proposed reader, ask the user for approval, and wait for their answer before adding it.

- Add or update focused pytest coverage for behavior changes. Run it with `uv run pytest <test-file>`; the configured pytest run also reports coverage.

- Use Python 3.14 and manage dependencies with `uv`. Run these commands from the repository root before completing Python changes.

  1. `uv sync --locked --dev`
  2. `uv run ruff check .`
  3. `uv run ruff format --check .`
  4. `uvx ty check --python .venv .`

- Keep Azure resource changes in `infrastructure/` and follow the existing Bicep modules. Deploy or change live Azure resources only at the user's explicit request. Before running `infrastructure/create.sh` for a requested deployment, obtain a valid target from the user and pass it as the positional argument (`dev` or `prod`). Keep the script's Entra client ID lookup based on that target. Use `bash -n infrastructure/create.sh` to check shell syntax.

- Follow the existing project structure and coding conventions. Do not introduce new patterns or frameworks without approval.
