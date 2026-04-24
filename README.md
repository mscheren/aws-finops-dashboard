# FinOps Dashboard

A local FinOps dashboard for visualizing AWS cost data across multiple accounts.
Cost data is synced from the AWS Cost Explorer API into per-account SQLite databases and visualized in a Streamlit dashboard.

## Features

- Weekly and monthly cost overviews across all configured accounts
- Cost breakdown by AWS service per account
- Drill-down from service to usage type and resource level
- Incremental sync — only fetches data since the last successful run

## Requirements

- Python 3.12 or 3.13
- [uv](https://docs.astral.sh/uv/) for dependency management
- AWS CLI configured with named profiles for each account

## Setup

### 1. Install dependencies

```bash
uv sync
```

### 2. Configure accounts

Copy the example configuration and fill in your AWS profile names:

```bash
cp accounts.example.yaml accounts.yaml
```

Edit `accounts.yaml`:

```yaml
accounts:
  - name: my-dev
    profile: default
  - name: my-prod
    profile: my-prod-profile
```

The `profile` value must match a profile in `~/.aws/config`. Use `default` for the default profile. `accounts.yaml` is gitignored and will never be committed.

### 3. Install pre-commit hooks

```bash
uv run pre-commit install
```

## Usage

### Sync cost data

Sync all accounts (last 90 days on first run, incremental afterwards):

```bash
uv run finops-sync
```

Sync a single account:

```bash
uv run finops-sync --account my-dev
```

Control the backfill window (days used when no prior sync exists):

```bash
uv run finops-sync --days 30
```

> **Note:** Resource-level cost data requires the resource-level granularity feature to be enabled in the AWS account. If it is not available, the sync will fall back to usage-type level data and log a warning.

### Run the dashboard

```bash
uv run streamlit run src/finops_dashboard/dashboard/app.py
```

The dashboard opens at `http://localhost:8501`. Use the sidebar to select accounts and a date range.

## Data storage

Synced data is stored in `data/<account-name>.db` (one SQLite file per account). This directory is gitignored.

## Development

Run the test suite:

```bash
uv run pytest
```

Run linting and formatting:

```bash
uv run ruff check src tests
uv run ruff format src tests
```

Run type checking:

```bash
uv run mypy src
```

## Project structure

```text
src/finops_dashboard/
├── config.py           # Loads accounts.yaml at runtime
├── sync/
│   ├── cost_fetcher.py # AWS Cost Explorer API calls
│   ├── db.py           # SQLite schema and upsert helpers
│   └── cli.py          # finops-sync CLI entry point
└── dashboard/
    ├── app.py          # Streamlit application
    ├── data.py         # SQLite read layer, returns DataFrames
    └── charts.py       # Plotly figure builders
```
