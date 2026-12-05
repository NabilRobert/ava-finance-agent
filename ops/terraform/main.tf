# BigQuery for the capstone (ADR-001, D29): two datasets in Arthur's sandbox
# project, raw tables and the marts dbt builds. Nothing else: the sandbox has
# no billing, so there is no bucket, service account or key to manage.
#
#   terraform init && terraform apply -var project_id=<your project id>
#
# The state file stays on this machine (git-ignored): it names the project.

terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }
}

# Signs in as Arthur, through `gcloud auth application-default login`.
provider "google" {
  project = var.project_id
}

locals {
  # The sandbox expires every table and partition after 60 days whatever is
  # asked; saying so here keeps Terraform from seeing a change on every plan.
  sandbox_lifetime_ms = 60 * 24 * 60 * 60 * 1000
  labels              = { project = "ava", data = "synthetic" }
}

resource "google_bigquery_dataset" "raw" {
  dataset_id                      = "ava_raw"
  description                     = "Copies of Ava's synthetic metadata tables, replaced by each `ava-pipeline bigquery load`."
  location                        = var.location
  default_table_expiration_ms     = local.sandbox_lifetime_ms
  default_partition_expiration_ms = local.sandbox_lifetime_ms
  delete_contents_on_destroy      = true
  labels                          = local.labels
}

resource "google_bigquery_dataset" "marts" {
  dataset_id                      = "ava_marts"
  description                     = "Staging views and the marts, built by `ava-pipeline bigquery build` (dbt)."
  location                        = var.location
  default_table_expiration_ms     = local.sandbox_lifetime_ms
  default_partition_expiration_ms = local.sandbox_lifetime_ms
  delete_contents_on_destroy      = true
  labels                          = local.labels
}
