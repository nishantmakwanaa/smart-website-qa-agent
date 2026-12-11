"""Safe JSON and HTML report exporters (escaping all untrusted crawled data)."""

from __future__ import annotations

from html import escape

from qa_agent.schemas import AuditReport


def export_report_json(report: AuditReport) -> str:
    """Serialize AuditReport to pretty JSON."""
    return report.model_dump_json(indent=2)


def export_report_html(report: AuditReport) -> str:
    """Render a self-contained, XSS-safe HTML QA report."""
    summary = report.summary
    sev_badges = "".join(
        f'<span class="pill pill-{escape(k)}">{escape(k.upper())}: {v}</span>'
        for k, v in sorted(summary.by_severity.items())
    )

    annotations_by_id = (
        {ann.finding_id: ann for ann in report.ai_enrichment.annotations}
        if report.ai_enrichment
        else {}
    )
    spelling_by_id = (
        {sp.finding_id: sp for sp in report.ai_enrichment.spelling_assessments}
        if report.ai_enrichment
        else {}
    )

    finding_rows = []
    for f in report.findings:
        target_html = (
            f'<div><small>Target: <code>{escape(f.target_url)}</code></small></div>'
            if f.target_url
            else ""
        )
        ann = annotations_by_id.get(f.id)
        sp = spelling_by_id.get(f.id)
        rank_html = (
            f'<div><small>AI Rank #{ann.priority_rank}</small></div>' if ann else ""
        )
        sp_html = (
            f'<div><small><em>AI triage ({"likely issue" if sp.likely_real_issue else "likely benign"}): '
            f"{escape(sp.rationale)}</em></small></div>"
            if sp
            else ""
        )
        ai_fix_html = (
            f'<div><small><em>AI guidance: {escape(ann.recommended_fix)}</em></small></div>'
            if ann
            else ""
        )
        finding_rows.append(
            "<tr>"
            f'<td><code>{escape(f.id)}</code>{rank_html}</td>'
            f'<td><span class="pill pill-{escape(f.severity.value)}">'
            f"{escape(f.severity.value.upper())}</span><br>"
            f'<small>{escape(f.confidence.value)}</small></td>'
            f"<td>{escape(f.category.value)}</td>"
            f"<td><strong>{escape(f.title)}</strong><br>"
            f'<small><code>{escape(f.page_url)}</code></small>{target_html}</td>'
            f"<td>{escape(f.evidence)}{sp_html}</td>"
            f"<td>{escape(f.suggested_action)}{ai_fix_html}</td>"
            "</tr>"
        )
    findings_tbody = "\n".join(finding_rows) or (
        '<tr><td colspan="6">No issues detected across audited pages.</td></tr>'
    )

    page_rows = []
    for p in report.pages:
        cta_desc = ", ".join(
            f"{c.text} -> {c.destination or 'missing'}" for c in p.ctas[:5]
        ) or "None"
        page_rows.append(
            "<tr>"
            f"<td><code>{escape(p.final_url or p.url)}</code></td>"
            f"<td>{escape(str(p.status_code) if p.status_code is not None else (p.error or 'error'))}</td>"
            f"<td>{escape(p.title or '-')}</td>"
            f"<td>{p.h1_count}</td>"
            f"<td>{p.links_found} / {p.images_found}</td>"
            f"<td>{escape(cta_desc)}</td>"
            "</tr>"
        )
    pages_tbody = "\n".join(page_rows)

    limitations_html = ""
    if report.limitations:
        items = "".join(f"<li>{escape(note)}</li>" for note in report.limitations)
        limitations_html = f"<section><h2>Limitations &amp; Notes</h2><ul>{items}</ul></section>"

    ai_html = ""
    if report.ai_enrichment is not None:
        priorities = "".join(f"<li>{escape(p)}</li>" for p in report.ai_enrichment.top_priorities)
        ai_html = (
            "<section class='ai-box'>"
            "<h2>AI Interpretation &amp; Prioritization</h2>"
            f"<p><small>Status: {escape(report.ai_status.value)} "
            f"({escape(report.ai_provider_label or 'configured')}). "
            "AI output is supplementary and grounded to deterministic finding IDs.</small></p>"
            f"<p>{escape(report.ai_enrichment.executive_summary)}</p>"
            f"<h3>Top Priorities</h3><ol>{priorities}</ol>"
            "</section>"
        )
    else:
        ai_html = (
            "<section class='ai-box'>"
            "<h2>AI Enrichment</h2>"
            f"<p>Status: <strong>{escape(report.ai_status.value)}</strong>"
            f"{' — ' + escape(report.ai_error) if report.ai_error else ''}. "
            "Deterministic checks completed cleanly.</p>"
            "</section>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>QA Report — {escape(report.normalized_url)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2rem auto; max-width: 1120px; padding: 0 1rem; color: #0f172a; line-height: 1.5; }}
    h1, h2, h3 {{ line-height: 1.25; }}
    .meta {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 1rem; margin-bottom: 1.5rem; }}
    .ai-box {{ background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 1rem; margin: 1.5rem 0; }}
    .pill {{ display: inline-block; padding: 0.15rem 0.5rem; border-radius: 999px; font-size: 0.75rem; font-weight: 700; margin-right: 0.4rem; background: #e2e8f0; }}
    .pill-critical, .pill-high {{ background: #fee2e2; color: #991b1b; }}
    .pill-medium {{ background: #fef3c7; color: #92400e; }}
    .pill-low, .pill-info {{ background: #e0f2fe; color: #075985; }}
    table {{ width: 100%; border-collapse: collapse; margin: 1rem 0 2rem; font-size: 0.9rem; }}
    th, td {{ border: 1px solid #e2e8f0; padding: 0.6rem; text-align: left; vertical-align: top; overflow-wrap: break-word; }}
    td:nth-child(1), td:nth-child(2), td:nth-child(3) {{ white-space: nowrap; }}
    th {{ background: #f1f5f9; }}
    code {{ background: #f1f5f9; padding: 0.1rem 0.3rem; border-radius: 4px; font-size: 0.85em; }}
  </style>
</head>
<body>
  <header>
    <h1>Smart Website QA Report</h1>
    <div class="meta">
      <div><strong>Audit ID:</strong> <code>{escape(report.audit_id)}</code> | <strong>Scope:</strong> {escape(report.scope.value)}</div>
      <div><strong>Target URL:</strong> <code>{escape(report.normalized_url)}</code></div>
      <div><strong>Status:</strong> {escape(report.status.value)} | <strong>Started:</strong> {escape(report.started_at.isoformat())}</div>
      <div><strong>Pages Discovered / Audited / Failed:</strong> {summary.pages_discovered} / {summary.pages_audited} / {summary.pages_failed} | <strong>Browser Checked:</strong> {summary.browser_pages_checked}</div>
      <div style="margin-top:0.5rem">{sev_badges or 'No findings'}</div>
    </div>
  </header>
  {ai_html}
  {limitations_html}
  <section>
    <h2>Deterministic Findings ({summary.total_findings})</h2>
    <table>
      <thead>
        <tr><th>ID</th><th>Severity</th><th>Category</th><th>Issue &amp; Page</th><th>Evidence</th><th>Suggested Action</th></tr>
      </thead>
      <tbody>{findings_tbody}</tbody>
    </table>
  </section>
  <section>
    <h2>Audited Pages ({len(report.pages)})</h2>
    <table>
      <thead>
        <tr><th>URL</th><th>Status</th><th>Title</th><th>H1s</th><th>Links / Imgs</th><th>Detected CTAs</th></tr>
      </thead>
      <tbody>{pages_tbody}</tbody>
    </table>
  </section>
</body>
</html>
"""
