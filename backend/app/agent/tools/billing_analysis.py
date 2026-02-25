"""
AWS Billing Analysis Tool for Zmead AI Agent.
Parses CSV/Excel billing data, identifies cost anomalies,
and generates HTML visualization reports.
"""

import csv
import io
import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Optional

from strands import tool

logger = logging.getLogger(__name__)


class BillingAnalysisTool:
    """
    Tool for parsing and analyzing AWS billing data.

    Supports CSV and Excel formats. Identifies cost anomalies
    (month-over-month growth > 20%) and generates HTML reports
    with embedded Chart.js visualizations.
    """

    def __init__(self, user_id: str, conversation_id: str):
        self.user_id = user_id
        self.conversation_id = conversation_id
        self._s3 = None

    @property
    def s3(self):
        if self._s3 is None:
            from app.core.s3 import S3Storage
            self._s3 = S3Storage()
        return self._s3

    # ------------------------------------------------------------------ #
    #  Public tool methods
    # ------------------------------------------------------------------ #

    @tool
    def analyze_billing(
        self,
        file_url: str,
        file_format: str = "csv",
        anomaly_threshold: float = 20.0,
    ) -> str:
        """Analyze an AWS billing file (CSV or Excel) uploaded to S3.

        Parses the billing data, computes per-service cost distribution,
        detects month-over-month anomalies, and generates an HTML report
        with interactive Chart.js charts.

        Args:
            file_url: S3 presigned URL or S3 key of the billing file.
            file_format: File format – "csv" or "excel".
            anomaly_threshold: Percentage threshold for flagging MoM growth
                               as anomalous. Default 20.0 (%).

        Returns:
            JSON with analysis summary, anomalies list, and report URL.
        """
        import asyncio

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    result = loop.run_until_complete(
                        self._analyze_billing_async(
                            file_url, file_format, anomaly_threshold
                        )
                    )
            else:
                result = loop.run_until_complete(
                    self._analyze_billing_async(
                        file_url, file_format, anomaly_threshold
                    )
                )
        except RuntimeError:
            result = asyncio.run(
                self._analyze_billing_async(
                    file_url, file_format, anomaly_threshold
                )
            )

        return json.dumps(result, ensure_ascii=False, default=str)

    # ------------------------------------------------------------------ #
    #  Async implementation
    # ------------------------------------------------------------------ #

    async def _analyze_billing_async(
        self,
        file_url: str,
        file_format: str,
        anomaly_threshold: float,
    ) -> dict:
        """Core async analysis logic."""
        try:
            s3_key = self._extract_s3_key(file_url)
            raw = await self.s3.download_file(s3_key)

            if file_format.lower() in ("excel", "xlsx", "xls"):
                records = self._parse_excel(raw)
            else:
                records = self._parse_csv(raw)

            if not records:
                return {
                    "success": False,
                    "error": "No billing records found in the file.",
                    "suggestion": (
                        "Ensure the file contains columns like: "
                        "Service, Date/Month, Cost/Amount."
                    ),
                }

            monthly = self._aggregate_monthly(records)
            distribution = self._cost_distribution(records)
            anomalies = self._detect_anomalies(monthly, anomaly_threshold)
            total_cost = sum(r["cost"] for r in records)

            html = self._generate_report_html(
                distribution, monthly, anomalies, total_cost, anomaly_threshold
            )

            report_key = (
                f"{self.user_id}/{self.conversation_id}"
                f"/reports/billing_{uuid.uuid4().hex[:8]}.html"
            )
            await self.s3.upload_bytes_to_key(
                report_key, html.encode("utf-8"), "text/html"
            )
            report_url = self.s3.generate_presigned_url(report_key)

            return {
                "success": True,
                "total_cost": round(total_cost, 2),
                "services_count": len(distribution),
                "months_analyzed": len(monthly),
                "anomalies_count": len(anomalies),
                "anomalies": anomalies,
                "top_services": sorted(
                    distribution.items(), key=lambda x: x[1], reverse=True
                )[:10],
                "report_url": report_url,
                "deliverable_url": report_url,
            }

        except Exception as e:
            logger.error(f"Billing analysis failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": f"Billing analysis failed: {str(e)}",
                "suggestion": (
                    "Ensure the file is a valid AWS billing CSV/Excel "
                    "with Service, Date, and Cost columns."
                ),
            }

    # ------------------------------------------------------------------ #
    #  Parsing helpers
    # ------------------------------------------------------------------ #

    def _parse_csv(self, raw: bytes) -> list[dict]:
        """Parse CSV billing data into normalised records."""
        text = raw.decode("utf-8-sig").lstrip("\ufeff")
        reader = csv.DictReader(io.StringIO(text))
        return self._normalise_rows(reader)

    def _parse_excel(self, raw: bytes) -> list[dict]:
        """Parse Excel billing data into normalised records."""
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        if len(rows) < 2:
            return []

        headers = [str(h).strip() if h else "" for h in rows[0]]
        dict_rows = [dict(zip(headers, row)) for row in rows[1:]]
        return self._normalise_rows(dict_rows)

    def _normalise_rows(self, rows) -> list[dict]:
        """Map varied column names to a canonical {service, month, cost} shape."""
        records: list[dict] = []
        for row in rows:
            if isinstance(row, dict):
                r = {k.strip().lower() if isinstance(k, str) else str(k): v for k, v in row.items()}
            else:
                continue

            service = (
                r.get("service")
                or r.get("product")
                or r.get("productname")
                or r.get("product name")
                or r.get("servicename")
                or r.get("service name")
                or r.get("lineitem/productcode")
                or r.get("product/productname")
                or "Unknown"
            )

            cost_raw = (
                r.get("cost")
                or r.get("amount")
                or r.get("totalcost")
                or r.get("total cost")
                or r.get("total")
                or r.get("lineitem/unblendedcost")
                or r.get("lineitem/blendedcost")
                or "0"
            )

            month_raw = (
                r.get("month")
                or r.get("date")
                or r.get("billingperiod")
                or r.get("billing period")
                or r.get("billing_period")
                or r.get("identity/timeinterval")
                or r.get("period")
                or ""
            )

            cost = self._parse_cost(cost_raw)
            month = self._parse_month(month_raw)

            if cost is not None and service:
                records.append(
                    {"service": str(service).strip(), "month": month, "cost": cost}
                )

        return records

    @staticmethod
    def _parse_cost(value) -> Optional[float]:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        try:
            cleaned = str(value).replace(",", "").replace("$", "").replace("¥", "").strip()
            if not cleaned or cleaned == "-":
                return None
            return float(cleaned)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_month(value) -> str:
        if not value:
            return "Unknown"
        s = str(value).strip()
        # Try common date formats with expected string lengths
        fmt_len_pairs = [
            ("%Y-%m", 7),
            ("%Y/%m", 7),
            ("%Y-%m-%d", 10),
            ("%Y/%m/%d", 10),
            ("%m/%d/%Y", 10),
            ("%Y%m", 6),
        ]
        for fmt, length in fmt_len_pairs:
            try:
                dt = datetime.strptime(s[:length], fmt)
                return dt.strftime("%Y-%m")
            except (ValueError, IndexError):
                continue
        # identity/timeInterval format: "2024-01-01T00:00:00Z/2024-02-01T00:00:00Z"
        if "T" in s:
            try:
                dt = datetime.fromisoformat(s.split("T")[0])
                return dt.strftime("%Y-%m")
            except (ValueError, IndexError):
                pass
        return s[:7] if len(s) >= 7 else s or "Unknown"

    # ------------------------------------------------------------------ #
    #  Analysis helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _aggregate_monthly(records: list[dict]) -> dict[str, dict[str, float]]:
        """Aggregate costs by month → service."""
        monthly: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for r in records:
            monthly[r["month"]][r["service"]] += r["cost"]
        return dict(sorted(monthly.items()))

    @staticmethod
    def _cost_distribution(records: list[dict]) -> dict[str, float]:
        """Total cost per service across all months."""
        dist: dict[str, float] = defaultdict(float)
        for r in records:
            dist[r["service"]] += r["cost"]
        return dict(dist)

    @staticmethod
    def _detect_anomalies(
        monthly: dict[str, dict[str, float]],
        threshold: float,
    ) -> list[dict]:
        """Detect services with MoM cost growth exceeding *threshold* %."""
        months = sorted(monthly.keys())
        anomalies: list[dict] = []

        for i in range(1, len(months)):
            prev_month, curr_month = months[i - 1], months[i]
            prev_costs = monthly[prev_month]
            curr_costs = monthly[curr_month]

            all_services = set(prev_costs) | set(curr_costs)
            for svc in all_services:
                prev_val = prev_costs.get(svc, 0)
                curr_val = curr_costs.get(svc, 0)

                if prev_val <= 0:
                    if curr_val > 0:
                        anomalies.append({
                            "service": svc,
                            "previous_month": prev_month,
                            "current_month": curr_month,
                            "previous_cost": round(prev_val, 2),
                            "current_cost": round(curr_val, 2),
                            "growth_pct": None,
                            "type": "new_service",
                        })
                    continue

                growth = ((curr_val - prev_val) / prev_val) * 100
                if growth > threshold:
                    anomalies.append({
                        "service": svc,
                        "previous_month": prev_month,
                        "current_month": curr_month,
                        "previous_cost": round(prev_val, 2),
                        "current_cost": round(curr_val, 2),
                        "growth_pct": round(growth, 1),
                        "type": "cost_spike",
                    })

        return anomalies

    # ------------------------------------------------------------------ #
    #  HTML report generation
    # ------------------------------------------------------------------ #

    def _generate_report_html(
        self,
        distribution: dict[str, float],
        monthly: dict[str, dict[str, float]],
        anomalies: list[dict],
        total_cost: float,
        threshold: float,
    ) -> str:
        """Generate a self-contained HTML report with Chart.js visualisations."""
        top_services = sorted(distribution.items(), key=lambda x: x[1], reverse=True)[:15]
        pie_labels = json.dumps([s[0] for s in top_services])
        pie_data = json.dumps([round(s[1], 2) for s in top_services])

        months = sorted(monthly.keys())
        all_svcs = sorted(
            {svc for m in monthly.values() for svc in m},
            key=lambda s: distribution.get(s, 0),
            reverse=True,
        )[:10]

        datasets_js = []
        palette = [
            "#4F46E5", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6",
            "#EC4899", "#06B6D4", "#84CC16", "#F97316", "#6366F1",
        ]
        for idx, svc in enumerate(all_svcs):
            values = [round(monthly.get(m, {}).get(svc, 0), 2) for m in months]
            color = palette[idx % len(palette)]
            datasets_js.append(
                f'{{label:"{svc}",data:{json.dumps(values)},'
                f'borderColor:"{color}",backgroundColor:"{color}22",'
                f'fill:false,tension:0.3}}'
            )

        anomaly_rows = ""
        for a in anomalies:
            growth_display = f'{a["growth_pct"]}%' if a["growth_pct"] is not None else "New"
            badge = "new-svc" if a["type"] == "new_service" else "spike"
            anomaly_rows += (
                f'<tr>'
                f'<td>{a["service"]}</td>'
                f'<td>{a["previous_month"]}</td>'
                f'<td>{a["current_month"]}</td>'
                f'<td class="num">${a["previous_cost"]:,.2f}</td>'
                f'<td class="num">${a["current_cost"]:,.2f}</td>'
                f'<td><span class="badge {badge}">{growth_display}</span></td>'
                f'</tr>'
            )

        dist_rows = ""
        for svc, cost in top_services:
            pct = (cost / total_cost * 100) if total_cost else 0
            dist_rows += (
                f'<tr>'
                f'<td>{svc}</td>'
                f'<td class="num">${cost:,.2f}</td>'
                f'<td class="num">{pct:.1f}%</td>'
                f'<td><div class="bar" style="width:{min(pct, 100):.1f}%"></div></td>'
                f'</tr>'
            )

        now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AWS Billing Analysis Report</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
  background:#f8fafc;color:#1e293b;line-height:1.6}}
.container{{max-width:1100px;margin:0 auto;padding:24px}}
h1{{font-size:1.75rem;margin-bottom:4px}}
.subtitle{{color:#64748b;margin-bottom:24px;font-size:.9rem}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin-bottom:32px}}
.card{{background:#fff;border-radius:12px;padding:20px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.card .label{{font-size:.8rem;color:#64748b;text-transform:uppercase;letter-spacing:.05em}}
.card .value{{font-size:1.5rem;font-weight:700;margin-top:4px}}
.chart-row{{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-bottom:32px}}
.chart-box{{background:#fff;border-radius:12px;padding:20px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.chart-box h2{{font-size:1.1rem;margin-bottom:12px}}
@media(max-width:768px){{.chart-row{{grid-template-columns:1fr}}}}
table{{width:100%;border-collapse:collapse;font-size:.9rem}}
th{{text-align:left;padding:10px 12px;background:#f1f5f9;font-weight:600;border-bottom:2px solid #e2e8f0}}
td{{padding:10px 12px;border-bottom:1px solid #e2e8f0}}
.num{{text-align:right;font-variant-numeric:tabular-nums}}
.badge{{display:inline-block;padding:2px 8px;border-radius:9999px;font-size:.75rem;font-weight:600}}
.badge.spike{{background:#fef2f2;color:#dc2626}}
.badge.new-svc{{background:#eff6ff;color:#2563eb}}
.bar{{height:8px;background:#4F46E5;border-radius:4px}}
.section{{background:#fff;border-radius:12px;padding:20px;box-shadow:0 1px 3px rgba(0,0,0,.08);margin-bottom:24px}}
.section h2{{font-size:1.1rem;margin-bottom:12px}}
.empty{{color:#94a3b8;padding:20px;text-align:center}}
</style>
</head>
<body>
<div class="container">
<h1>AWS Billing Analysis Report</h1>
<p class="subtitle">Generated {now} &middot; Anomaly threshold: {threshold}% MoM</p>

<div class="cards">
  <div class="card"><div class="label">Total Cost</div><div class="value">${total_cost:,.2f}</div></div>
  <div class="card"><div class="label">Services</div><div class="value">{len(distribution)}</div></div>
  <div class="card"><div class="label">Months</div><div class="value">{len(months)}</div></div>
  <div class="card"><div class="label">Anomalies</div><div class="value" style="color:{('#dc2626' if anomalies else '#16a34a')}">{len(anomalies)}</div></div>
</div>

<div class="chart-row">
  <div class="chart-box">
    <h2>Cost Distribution by Service</h2>
    <canvas id="pieChart"></canvas>
  </div>
  <div class="chart-box">
    <h2>Monthly Cost Trend</h2>
    <canvas id="lineChart"></canvas>
  </div>
</div>

<div class="section">
  <h2>Cost Anomalies (MoM &gt; {threshold}%)</h2>
  {"<table><thead><tr><th>Service</th><th>Prev Month</th><th>Curr Month</th><th class='num'>Prev Cost</th><th class='num'>Curr Cost</th><th>Growth</th></tr></thead><tbody>" + anomaly_rows + "</tbody></table>" if anomaly_rows else "<p class='empty'>No anomalies detected.</p>"}
</div>

<div class="section">
  <h2>Service Cost Breakdown</h2>
  <table><thead><tr><th>Service</th><th class="num">Total Cost</th><th class="num">Share</th><th style="width:30%">Distribution</th></tr></thead>
  <tbody>{dist_rows}</tbody></table>
</div>
</div>

<script>
new Chart(document.getElementById('pieChart'),{{
  type:'doughnut',
  data:{{labels:{pie_labels},datasets:[{{data:{pie_data},
    backgroundColor:['#4F46E5','#10B981','#F59E0B','#EF4444','#8B5CF6',
      '#EC4899','#06B6D4','#84CC16','#F97316','#6366F1',
      '#14B8A6','#A855F7','#F43F5E','#0EA5E9','#D946EF']}}]}},
  options:{{responsive:true,plugins:{{legend:{{position:'right',labels:{{boxWidth:12,font:{{size:11}}}}}}}}}}
}});
new Chart(document.getElementById('lineChart'),{{
  type:'line',
  data:{{labels:{json.dumps(months)},datasets:[{','.join(datasets_js)}]}},
  options:{{responsive:true,interaction:{{mode:'index',intersect:false}},
    scales:{{y:{{beginAtZero:true,ticks:{{callback:v=>'$'+v.toLocaleString()}}}}}},
    plugins:{{legend:{{position:'bottom',labels:{{boxWidth:12,font:{{size:11}}}}}}}}}}
}});
</script>
</body>
</html>"""
        return html

    # ------------------------------------------------------------------ #
    #  Utility
    # ------------------------------------------------------------------ #

    def _extract_s3_key(self, file_url: str) -> str:
        """Extract S3 key from a presigned URL or plain key."""
        if file_url.startswith("http"):
            from urllib.parse import urlparse, unquote
            parsed = urlparse(file_url)
            path = unquote(parsed.path)
            # Remove leading slash and bucket name if present
            parts = path.lstrip("/").split("/", 1)
            if len(parts) > 1:
                return parts[1]
            return parts[0]
        return file_url
