-- Dùng đúng tên schema khai báo (+schema: staging -> `staging`)
-- thay vì mặc định của dbt là `<target_schema>_staging`.
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
