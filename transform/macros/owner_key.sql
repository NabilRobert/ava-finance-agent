{#
  A keyed pseudonym for whoever owns a request: the business if there is one,
  otherwise the person. A request whose person was deleted keeps its business.
#}
{% macro owner_key(user_column, business_column) -%}
sha256('{{ env_var("AVA_OWNER_PSEUDONYM_KEY", "local-development-key") }}' || cast(coalesce({{ business_column }}, {{ user_column }}) as varchar))
{%- endmacro %}
