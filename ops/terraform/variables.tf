variable "project_id" {
  description = "The Google Cloud project with the BigQuery sandbox on (AVA_BIGQUERY_PROJECT in .env)."
  type        = string
}

variable "location" {
  description = "Where the datasets live; must match AVA_BIGQUERY_LOCATION (default US)."
  type        = string
  default     = "US"
}
