{# Date helpers driven by var('close_date'), so every check rolls forward when the close month changes. #}
{% macro close_date() -%}{{ var('close_date') }}{%- endmacro %}
{% macro close_period() -%}{{ var('close_date')[:7] }}{%- endmacro %}
{% macro fy_start() -%}{{ var('close_date')[:4] }}-01-01{%- endmacro %}
{% macro fy_start_period() -%}{{ var('close_date')[:4] }}-01{%- endmacro %}
{% macro fy_year() -%}{{ var('close_date')[:4] }}{%- endmacro %}
{% macro prior_fy_start() -%}{{ (var('close_date')[:4] | int) - 1 }}-01-01{%- endmacro %}
{% macro prior_fy_end() -%}{{ (var('close_date')[:4] | int) - 1 }}-12-31{%- endmacro %}
{% macro prior_fy_start_period() -%}{{ (var('close_date')[:4] | int) - 1 }}-01{%- endmacro %}
{% macro prior_fy_end_period() -%}{{ (var('close_date')[:4] | int) - 1 }}-12{%- endmacro %}

{% macro period_minus(n) -%}
    {%- set y = var('close_date')[:4] | int -%}{%- set m = var('close_date')[5:7] | int -%}
    {%- set i = y * 12 + m - 1 - n -%}{{ '%04d-%02d' % (i // 12, i % 12 + 1) }}
{%- endmacro %}

{% macro date_plus_months(n) -%}
    {%- set y = var('close_date')[:4] | int -%}{%- set m = var('close_date')[5:7] | int -%}
    {%- set i = y * 12 + m - 1 + n -%}{%- set yy = i // 12 -%}{%- set mm = i % 12 + 1 -%}
    {%- set nxt = modules.datetime.date(yy + (mm // 12), mm % 12 + 1, 1) -%}
    {{- (nxt - modules.datetime.timedelta(days=1)).isoformat() -}}
{%- endmacro %}
