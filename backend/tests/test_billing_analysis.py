"""Tests for BillingAnalysisTool parsing and analysis logic."""

import csv
import io
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.agent.tools.billing_analysis import BillingAnalysisTool


@pytest.fixture
def tool():
    return BillingAnalysisTool(user_id="test-user", conversation_id="test-conv")


# ------------------------------------------------------------------ #
#  CSV parsing
# ------------------------------------------------------------------ #

class TestCSVParsing:
    def test_parse_standard_csv(self, tool):
        data = "Service,Month,Cost\nAmazonEC2,2024-01,150.00\nAmazonS3,2024-01,30.50\n"
        records = tool._parse_csv(data.encode("utf-8"))
        assert len(records) == 2
        assert records[0]["service"] == "AmazonEC2"
        assert records[0]["month"] == "2024-01"
        assert records[0]["cost"] == 150.00

    def test_parse_csv_alternate_columns(self, tool):
        data = "Product Name,Date,Amount\nLambda,2024-03-15,$42.10\n"
        records = tool._parse_csv(data.encode("utf-8"))
        assert len(records) == 1
        assert records[0]["service"] == "Lambda"
        assert records[0]["cost"] == 42.10
        assert records[0]["month"] == "2024-03"

    def test_parse_csv_with_bom(self, tool):
        data = "\ufeffService,Month,Cost\nRDS,2024-02,200\n"
        records = tool._parse_csv(data.encode("utf-8-sig"))
        assert len(records) == 1
        assert records[0]["service"] == "RDS"

    def test_parse_csv_empty(self, tool):
        data = "Service,Month,Cost\n"
        records = tool._parse_csv(data.encode("utf-8"))
        assert records == []


# ------------------------------------------------------------------ #
#  Excel parsing
# ------------------------------------------------------------------ #

class TestExcelParsing:
    def test_parse_excel(self, tool):
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Service", "Month", "Cost"])
        ws.append(["AmazonEC2", "2024-01", 100.0])
        ws.append(["AmazonS3", "2024-01", 50.0])
        buf = io.BytesIO()
        wb.save(buf)

        records = tool._parse_excel(buf.getvalue())
        assert len(records) == 2
        assert records[0]["service"] == "AmazonEC2"
        assert records[0]["cost"] == 100.0


# ------------------------------------------------------------------ #
#  Analysis logic
# ------------------------------------------------------------------ #

class TestAnalysis:
    def test_cost_distribution(self, tool):
        records = [
            {"service": "EC2", "month": "2024-01", "cost": 100},
            {"service": "EC2", "month": "2024-02", "cost": 200},
            {"service": "S3", "month": "2024-01", "cost": 50},
        ]
        dist = tool._cost_distribution(records)
        assert dist["EC2"] == 300
        assert dist["S3"] == 50

    def test_aggregate_monthly(self, tool):
        records = [
            {"service": "EC2", "month": "2024-01", "cost": 100},
            {"service": "S3", "month": "2024-01", "cost": 50},
            {"service": "EC2", "month": "2024-02", "cost": 200},
        ]
        monthly = tool._aggregate_monthly(records)
        assert "2024-01" in monthly
        assert monthly["2024-01"]["EC2"] == 100
        assert monthly["2024-02"]["EC2"] == 200

    def test_detect_anomalies_spike(self, tool):
        monthly = {
            "2024-01": {"EC2": 100, "S3": 50},
            "2024-02": {"EC2": 130, "S3": 50},  # EC2 +30% > 20% threshold
        }
        anomalies = tool._detect_anomalies(monthly, threshold=20.0)
        assert len(anomalies) == 1
        assert anomalies[0]["service"] == "EC2"
        assert anomalies[0]["growth_pct"] == 30.0
        assert anomalies[0]["type"] == "cost_spike"

    def test_detect_anomalies_new_service(self, tool):
        monthly = {
            "2024-01": {"EC2": 100},
            "2024-02": {"EC2": 100, "Lambda": 25},
        }
        anomalies = tool._detect_anomalies(monthly, threshold=20.0)
        assert any(a["service"] == "Lambda" and a["type"] == "new_service" for a in anomalies)

    def test_no_anomalies_below_threshold(self, tool):
        monthly = {
            "2024-01": {"EC2": 100, "S3": 50},
            "2024-02": {"EC2": 110, "S3": 55},  # +10% < 20%
        }
        anomalies = tool._detect_anomalies(monthly, threshold=20.0)
        assert len(anomalies) == 0


# ------------------------------------------------------------------ #
#  HTML report generation
# ------------------------------------------------------------------ #

class TestReportGeneration:
    def test_report_contains_key_elements(self, tool):
        distribution = {"EC2": 300, "S3": 100}
        monthly = {
            "2024-01": {"EC2": 100, "S3": 50},
            "2024-02": {"EC2": 200, "S3": 50},
        }
        anomalies = [
            {
                "service": "EC2",
                "previous_month": "2024-01",
                "current_month": "2024-02",
                "previous_cost": 100,
                "current_cost": 200,
                "growth_pct": 100.0,
                "type": "cost_spike",
            }
        ]
        html = tool._generate_report_html(distribution, monthly, anomalies, 400.0, 20.0)

        assert "AWS Billing Analysis Report" in html
        assert "chart.js" in html.lower() or "Chart" in html
        assert "EC2" in html
        assert "S3" in html
        assert "$400" in html or "400.00" in html
        assert "100.0%" in html  # growth percentage
        assert "pieChart" in html
        assert "lineChart" in html


# ------------------------------------------------------------------ #
#  Utility
# ------------------------------------------------------------------ #

class TestUtility:
    def test_extract_s3_key_from_plain_key(self, tool):
        assert tool._extract_s3_key("user/conv/file.csv") == "user/conv/file.csv"

    def test_extract_s3_key_from_url(self, tool):
        url = "https://bucket.s3.amazonaws.com/user/conv/file.csv?X-Amz-Signature=abc"
        key = tool._extract_s3_key(url)
        assert key == "conv/file.csv" or "file.csv" in key

    def test_parse_cost_variants(self, tool):
        assert tool._parse_cost("$1,234.56") == 1234.56
        assert tool._parse_cost(42) == 42.0
        assert tool._parse_cost("0") == 0.0
        assert tool._parse_cost(None) is None
        assert tool._parse_cost("-") is None

    def test_parse_month_variants(self, tool):
        assert tool._parse_month("2024-01") == "2024-01"
        assert tool._parse_month("2024/01") == "2024-01"
        assert tool._parse_month("2024-01-15") == "2024-01"
        assert tool._parse_month("") == "Unknown"
        assert tool._parse_month(None) == "Unknown"
