# OpenPlan API instructions

- Implement API code under `src/openplan/`; keep tests under the matching `tests/openplan/` package.
- Define API handlers in blueprint modules under `src/openplan/`; register each blueprint in `function_app.py`. Follow neighboring API route patterns: define request models and validation with Pydantic, document API routes with `@openapi`, and wrap API routes with `@handle_route_errors`.
- Read dataset files through the cached helpers in `openplan.api.v1.data`. Use Polars for tabular data and keep storage access and credentials in `src/openplan/api/v1/data.py`, and configuration in `src/openplan/api/v1/settings.py`. If no cached helper exists for the required dataset, do not read the file directly. Stop, report the missing helper name and the dataset it should read, and ask the user whether to add it to `openplan.api.v1.data`. Wait for the user's answer; do not add the helper without approval.
- Add or update focused pytest coverage for behavior changes. Run it with `uv run pytest <test-file>`; the configured pytest run also reports coverage.
- Preserve the Python 3.14 requirement and use `uv` for dependency management. Before completing Python changes:
  1. Run `uv run ruff check .`.
  2. Run `uv run ruff format --check .`.
  3. Run `uvx ty check .`. If `uvx` or `ty` is unavailable, state in the final response that the type check was not run and why.
  4. If any check fails, fix the reported issues in the changed code and rerun the failing check. If it still fails after two fix attempts, or the fix requires changes outside the changed code, stop and report the failing command, its output, and what was tried. Do not mark the task complete.
  5. Do not suppress rules with `# noqa` or `# type: ignore` unless the user approves.
- Follow the existing project structure and coding conventions. Do not introduce new patterns or frameworks without approval.
- Keep Azure resource changes in `infrastructure/` and follow the existing Bicep modules. `infrastructure/create.sh` accepts a positional environment argument (`dev` or `prod`) and selects the Entra app registration from it; pass the environment name through that argument and do not hardcode a client ID. If you are asked to run `infrastructure/create.sh` (only when the user explicitly requests a deployment), and the requested environment is not `dev` or `prod` or no environment is given, stop and ask the user which environment to use; do not guess a value. Never execute `infrastructure/create.sh` to validate edits. You may edit Bicep files under `infrastructure/`, but do not run deployments or execute commands that create, update, or delete live Azure resources unless the user explicitly requests it.

