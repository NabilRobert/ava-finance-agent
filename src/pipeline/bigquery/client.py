"""Opens a BigQuery client with Arthur's own Google sign-in; no key file exists."""

from google.auth.exceptions import DefaultCredentialsError
from google.cloud import bigquery

from pipeline.bigquery.settings import BigQuerySettings


def open_client(settings: BigQuerySettings) -> bigquery.Client:
    try:
        return bigquery.Client(project=settings.require_project(), location=settings.location)
    except DefaultCredentialsError as error:
        raise RuntimeError(
            "no Google sign-in found: run `gcloud auth application-default login` once"
        ) from error
