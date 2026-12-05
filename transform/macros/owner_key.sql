{#
  A keyed pseudonym for whoever owns a request: the business if there is one,
  otherwise the person. A request whose person was deleted keeps its business.
#}
{% macro owner_key(user_column, business_column) -%}
    {%- set key = env_var("AVA_OWNER_PSEUDONYM_KEY", "local-development-key") -%}
    {%- set owner_id = "coalesce(" ~ business_column ~ ", " ~ user_column ~ ")" -%}
    {{ sha256_hex("'" ~ key ~ "' || cast(" ~ owner_id ~ " as " ~ dbt.type_string() ~ ")") }}
{%- endmacro %}
