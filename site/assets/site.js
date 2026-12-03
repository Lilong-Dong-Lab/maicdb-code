{% extends "base.html" %}
{% block title %}{{ comparison.parameter }} · {{ strings.site_name }}{% endblock %}
{% block content %}
<article class="parameter-page">
  <h1>{{ comparison.parameter }} — {{ entry.label }}</h1>
  {# Repo-side conventions are NOT site copy: the unit-bucket rule, the
     sign-convention note, the ratio-median note and the frozen-layer
     disclosure all stay in the data layer / CLI export (and the locale
     dictionaries), but only the frozen-layer disclosure renders here —
     it marks rows whose evidence quotes have not been re-verified, so
     the reader keeps that signal. One row per (gene, stored unit)
     bucket, units never merged; zero-count genes stay listed (reported,
     not hidden). The count cell expands to the bucket's measurement_ids,
     each deep-linking to its evidence row on the channel card
     (spec Q10). #}
  {% if comparison.frozen_layer_disclosure is defined %}
  <aside class="frozen-banner">
    <strong>{{ strings.card_frozen_label }}</strong> — {{ comparison.frozen_layer_disclosure }}
  </aside>
  {% endif %}
  {# Table controls (progressive enhancement, M3 site-design pass): the
     static table below carries every row, and site.js adds client-side
     search, a page-size selector and per-column sorting for when the
     table outgrows a screen. Without JS the controls stay inert and the
     whole table is still readable and crawlable. #}
  <div class="table-controls">
    <label class="table-show">{{ strings.table_show_label }}
      <select class="cmp-show">
        {% for n in show_sizes %}<option value="{{ n }}">{{ n }}</option>{% endfor %}
        <option value="all">{{ strings.table_all }}</option>
      </select>
    </label>
    <label class="table-search">{{ strings.table_search_label }}
      <input type="search" class="cmp-search" autocomplete="off"
             placeholder="{{ strings.table_search_placeholder }}">
    </label>
  </div>
  <p class="table-empty" hidden>{{ strings.search_no_results }}</p>
  <table class="cmp-table" aria-label="{{ comparison.parameter }} — {{ entry.label }}">
    <thead>
      <tr>
        <th scope="col"><button type="button" class="sort-btn">{{ strings.param_col_gene }}</button></th>
        <th scope="col"><button type="button" class="sort-btn">{{ strings.param_col_family }}</button></th>
        <th scope="col"><button type="button" class="sort-btn">{{ strings.param_col_unit }}</button></th>
        <th scope="col"><button type="button" class="sort-btn">{{ strings.param_col_n }}</button></th>
        <th scope="col"><button type="button" class="sort-btn">{{ strings.param_col_min }}</button></th>
        <th scope="col"><button type="button" class="sort-btn">{{ strings.param_col_median }}</button></th>
        <th scope="col"><button type="button" class="sort-btn">{{ strings.param_col_max }}</button></th>
      </tr>
    </thead>
    <tbody>
      {% for r in comparison.rows %}
      <tr{% if r.count == 0 %} class="zero-rows"{% endif %}>
        <th scope="row">{{ r.gene }}</th>
        <td>{{ r.family }}</td>
        <td>{{ r.unit if r.unit is not none else "—" }}</td>
        <td>
          {% if r.measurement_ids %}
          <details class="cmp-ids">
            <summary>{{ r.count }}</summary>
            <ul>
              {% for mid in r.measurement_ids %}
              <li><a href="{{ root }}/channels/{{ gene_slugs[r.gene] }}/#{{ mid }}">{{ mid }}</a></li>
              {% endfor %}
            </ul>
          </details>
          {% else %}{{ r.count }}{% endif %}
        </td>
        <td>{{ r.min if r.min is not none else "—" }}</td>
        <td>{{ r.median if r.median is not none else "—" }}</td>
        <td>{{ r.max if r.max is not none else "—" }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
  <p class="table-status" aria-live="polite"
     data-template="{{ strings.table_status }}" hidden></p>
  {% if comparison.external_references is defined and comparison.external_references %}
  <section class="external-references">
    <h2>{{ strings.card_xref_heading }}</h2>
    <table class="xref-table" aria-label="{{ strings.card_xref_heading }}">
      <thead>
        <tr>
          <th scope="col">{{ strings.card_xref_resource }}</th>
          <th scope="col">{{ strings.card_xref_identifier }}</th>
          <th scope="col">{{ strings.card_xref_relationship }}</th>
          <th scope="col">{{ strings.card_xref_version }}</th>
        </tr>
      </thead>
      <tbody>
        {% for x in comparison.external_references %}
        <tr>
          <th scope="row">{{ x.resource }}</th>
          <td><a href="{{ x.url }}">{{ x.external_id }}</a></td>
          <td>{{ x.relationship }}</td>
          <td>{{ x.external_version if x.external_version is not none else strings.card_xref_not_versioned }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </section>
  {% endif %}
</article>
{% endblock %}
