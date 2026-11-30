from datetime import date

from app.execution.cdp.account_history_reader import build_history_url
from app.services.account_history import parse_api_history, parse_cdp_history


def test_build_history_url_uses_exact_60_day_range_and_account():
    url = build_history_url(
        "1873104018827399", date(2026, 9, 20), date(2026, 11, 18)
    )

    assert "aavid=1873104018827399" in url
    assert "dr=2026-09-20%2C2026-11-18" in url
    assert "/uni-prom?" in url


def test_parse_api_history_computes_totals_from_daily_rows():
    parsed = parse_api_history(
        {
            "data": {
                "list": [
                    {
                        "stat_datetime": "2026-11-17 00:00:00",
                        "stat_cost": 1000,
                        "pay_order_amount": 2200,
                        "pay_order_count": 20,
                        "prepay_and_pay_order_roi": 2.2,
                    },
                    {
                        "stat_datetime": "2026-11-18 00:00:00",
                        "stat_cost": 500,
                        "pay_order_amount": 900,
                        "pay_order_count": 8,
                        "prepay_and_pay_order_roi": 1.8,
                    },
                ]
            }
        }
    )

    assert parsed["summary"]["spend"] == 1500
    assert parsed["summary"]["gmv"] == 3100
    assert parsed["summary"]["orders"] == 28
    assert parsed["summary"]["roi"] == 2.0667
    assert parsed["quality"]["days_with_data"] == 2


def test_parse_cdp_history_supports_current_uni_prom_metric_names():
    parsed = parse_cdp_history(
        {
            "data": {
                "StatsData": {
                    "Totals": {
                        "stat_cost": {"Value": 3008.93},
                        "total_order_settle_amount_for_roi2_1h": {"Value": 2358.8},
                        "total_order_settle_count_for_roi2_1h": {"Value": 42},
                        "total_prepay_and_pay_settle_roi2_1h": {"Value": 0.78},
                        "total_prepay_and_pay_order_roi2": {"Value": 0.86},
                        "total_cost_per_pay_order_for_roi2": {"Value": 65.41},
                    }
                }
            }
        },
        {
            "data": {
                "StatsData": {
                    "Rows": [
                        {
                            "Dimensions": {"stat_time_day": {"ValueStr": "2026-11-30"}},
                            "Metrics": {
                                "stat_cost": {"Value": 3008.93},
                                "total_order_settle_amount_for_roi2_1h": {"Value": 2358.8},
                                "total_order_settle_count_for_roi2_1h": {"Value": 42},
                                "total_prepay_and_pay_settle_roi2_1h": {"Value": 0.78},
                                "total_prepay_and_pay_order_roi2": {"Value": 0.86},
                                "total_cost_per_pay_order_for_roi2": {"Value": 65.41},
                            },
                        }
                    ]
                }
            }
        },
    )

    assert parsed["summary"]["spend"] == 3008.93
    assert parsed["summary"]["roi"] == 0.78
    assert parsed["summary"]["cost_per_order"] == 65.41
    assert parsed["daily"][0]["spend"] == 3008.93
    assert parsed["daily"][0]["roi"] == 0.78
    assert parsed["daily"][0]["date"] == "2026-11-30"
    assert parsed["quality"]["days_with_data"] == 1
