# GitHub setup status

The application, dbt project, tests, configuration and documentation have been prepared for this repository. The complete downloaded package has already run successfully on the owner's laptop.

Publication of the exact reference CSV datasets is pending the owner's explicit approval. They originate from the same owner's public FreshMart analytics repository, and the original Git blob hashes have been checked. Automatic approval review still requires explicit consent to publish the exact sales dataset in this second public repository.

To avoid starting incomplete jobs, workflows are staged under `.github/pending-workflows/`. They will move to `.github/workflows/` after data publication is authorized and completed. No overnight schedule is active from these staged files.

Pending data files:

- `reference/Data/cleaned_Data/sales_clean.csv`
- `reference/Data/cleaned_Data/inventory_clean.csv`
- `reference/Data/cleaned_Data/customers_clean.csv`
- `reference/Data/cleaned_Data/products_clean.csv`
- `reference/Data/cleaned_Data/stores_clean.csv`
- `reference/Data/cleaned_Data/suppliers_clean.csv`
- `reference/Data/mappings/payment_method_mapping.csv`
- `learning/examples/sales_preview.csv`

The staged overnight workflow preserves the daily synthetic SQLite warehouse on a separate `freshmart-demo-state` branch. Its schedule is 14:17 UTC, or 03:17 NZDT / 02:17 NZST. It also starts a verification run when the workflow is installed.

No new approval for paid infrastructure is being requested. Hosted PostgreSQL and Azure are optional and are not provisioned by this setup.
