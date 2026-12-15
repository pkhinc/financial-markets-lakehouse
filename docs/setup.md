# Reproducing the environment

Run the commands from the repository root in an isolated Linux or WSL environment. The two test commands below use local fixtures. Azure deployment, API calls and Databricks jobs are separate steps and may incur costs.

## 1. Install and test

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-airflow.txt
python -m pip check
python -m unittest discover -s tests -v
python tests/check_dags.py -v
```

The ingestion and dashboard tests require only `requirements.txt`. The Airflow tests import the actual DAGs without starting a scheduler or submitting any jobs.

## 2. Configure storage

[Terraform](../infra/terraform/) defines a resource group, an Azure Storage account with hierarchical namespace, a private `raw-data` container and a Storage Blob Data Contributor role assignment for the deploying identity. The firewall denies requests from addresses outside the configured list. The scripts use the Azure CLI identity in the environment where the tasks run. The storage account uses Microsoft Entra authentication with shared keys disabled.

For a new environment, select the intended subscription in the Azure CLI and review the plan before provisioning resources.

```bash
az login
export ARM_SUBSCRIPTION_ID="$(az account show --query id --output tsv)"
cd infra/terraform
cp -n terraform.tfvars.example terraform.tfvars
# Edit the private terraform.tfvars file before planning.
terraform fmt -check
terraform init
terraform validate
terraform plan
cd ../..
```

Set `storage_account_name` to a globally unique name and `allowed_public_ips` to the public egress IP addresses that need access. The example IP address is a documentation placeholder. Terraform requires permissions to create resources and assign the specified role.

**Existing deployment** — use the existing state, subscription, resource names and firewall list. Add `storage_account_name` to your private variable file if it is missing. The existing Terraform resource addresses have been kept. Check any plan that proposes a replacement before applying it. A fresh clone has no private Terraform state.

## 3. Set local variables

```bash
cp -n .env.example .env
```

| Variable | Consumer |
| --- | --- |
| `AZURE_STORAGE_ACCOUNT` | Storage scripts. Use the same name as `storage_account_name` in Terraform. |
| `EODHD_API_TOKEN` | Scheduled ETF fetch. The historical API probe in the root has its own legacy variable, `EODHD_API_KEY`. |
| `DATABRICKS_HOST` | SDK access to the workspace containing the Unity Catalog volumes. |
| `DATABRICKS_TOKEN` | Local SDK authentication for this project. Keep the token private. |

After provisioning, run `python scripts/check_adls_connection.py` to test read access. Verify that the Azure CLI is signed in inside the same environment as Airflow. Windows and WSL can have separate sign-in sessions.

## 4. Prepare Databricks

Run [setup_volumes.sql](../sql/setup_volumes.sql) once with the relevant catalog privileges. The two sync scripts copy files into managed Unity Catalog volumes through the Databricks SDK. The workspace needs permission to write those volumes and create or update Delta tables.

| Source | ADLS path under `raw-data` | Destination under `/Volumes/financial_markets/bronze/` |
| --- | --- | --- |
| EODHD | `api/eodhd/etfs/` | `eodhd_landing/` |
| NBP | `api/nbp/fx/table_a/` | `nbp_landing/` |

Airflow uses `DatabricksRunNowOperator` to start **existing** jobs. Configure `databricks_default` in Airflow to use the same Databricks workspace as the sync scripts. The Azure Terraform module covers storage only. Use the [job map](databricks.md#job-map) to attach the three notebooks and match task names. The exploratory notebook is optional. Verify the resulting tables with [silver_checks.sql](../sql/silver_checks.sql).

## 5. Check each integration separately

These optional commands call external services. The first writes timestamped local JSON files and consumes EODHD quota. The last reads a chosen Table A publication and prints the two rates. It only writes to Azure when invoked with `--upload`.

```bash
python scripts/fetch_eodhd_daily.py --from-date 2026-12-01 --to-date 2026-12-08
python scripts/audit_eodhd.py
python scripts/fetch_nbp_fx.py --date 2026-12-08
```

Use dates available under the EODHD subscription. The audit counts all timestamped files currently in `data/api/eodhd/`.

## 6. Connect Airflow

For a new local Airflow instance, the following commands point the scheduler at this checkout. Keep Airflow metadata and logs outside the repository.

```bash
export FINANCIAL_PROJECT_DIR="$PWD"
export AIRFLOW__CORE__DAGS_FOLDER="$FINANCIAL_PROJECT_DIR/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
airflow standalone
```

For an existing instance, keep its configured home and other DAGs. Install the two project DAGs once and set `FINANCIAL_PROJECT_DIR` for the scheduler and workers. Check the [replay and verification steps](airflow/README.md#running-and-replaying) before enabling the schedules.

Never commit `.env`, real `.tfvars` files, Terraform plans or state, local Airflow databases, logs, notebook output or downloaded market data.

## 7. Explore the results

Import the [Financial Markets Overview dashboard](../dashboards/README.md) once both Silver jobs have produced data. Check the date range against the coverage shown by the Silver queries.
