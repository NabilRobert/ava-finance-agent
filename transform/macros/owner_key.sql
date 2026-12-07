{#
  A keyed pseudonym for whoever owns a request: the business if there is one,
  otherwise the person. A request whose person was deleted keeps its business.

  The key has no default: a public one would let anyone turn the pseudonyms back into
  ids. A build refuses when it is unset, empty or the template's CHANGE_ME. Only when
  executing: parsing the project (Dagster loading it) needs no key, so a missing key
  fails the hourly run, where the failed-run alert sees it, not the loading.
#}
{% macro owner_key(user_column, business_column) -%}
    {%- set key = env_var("AVA_OWNER_PSEUDONYM_KEY", "") -%}
    {%- if execute and key.strip() in ("", "CHANGE_ME") -%}
        {{ exceptions.raise_compiler_error(
            "AVA_OWNER_PSEUDONYM_KEY is not set (or is still CHANGE_ME): set a secret key in "
            ~ "ops/deploy/.env on the server, or a development key in .env on a laptop"
        ) }}
    {%- endif -%}
    {%- set owner_id = "coalesce(" ~ business_column ~ ", " ~ user_column ~ ")" -%}
    {{ sha256_hex("'" ~ key ~ "' || cast(" ~ owner_id ~ " as " ~ dbt.type_string() ~ ")") }}
{%- endmacro %}
