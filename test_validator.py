"""
tests/test_validator.py
=======================
validator.py için unit testler (v2 güncellemesinden sonra).

Çalıştırma:
    cd ~/capacity_planning
    conda activate capplan
    pytest tests/test_validator.py -v
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from src.io.excel_reader import RawData
from src.data.validator import (
    validate_raw_data,
    has_errors,
    format_report,
    ValidationIssue,
)

# ---------------------------------------------------------------------------
# Helpers — v2 alan adlarına uygun minimal DataFrame'ler
# ---------------------------------------------------------------------------

def _item_df(codes=("ITM001", "ITM002"), types=("FG", "RM")) -> pd.DataFrame:
    return pd.DataFrame({
        "ItemCode":        list(codes),
        "ItemDescription": [f"Item {c}" for c in codes],
        "ItemType":        list(types),
        "UOM":             ["EA"] * len(codes),
    })


def _bom_df(produced="ITM001", component="ITM002", alt="Alternative1") -> pd.DataFrame:
    return pd.DataFrame({
        "ProducedItemCode": [produced],
        "ItemCode":         [component],
        "ItemDescription":  ["Component"],
        "AlternativeBOM":   [alt],
        "OperationNo":      [10],
        "Quantity":         [2.0],
        "UsageType":        ["Piece"],
        "UOM":              ["EA"],
    })


def _bor_df(item="ITM001", resource="RES001") -> pd.DataFrame:
    return pd.DataFrame({
        "ItemCode":         [item],
        "ResourceCode":     [resource],
        "AlternativeRoute": ["Alternative1"],
        "OperationNo":      [10],
        "UOM":              ["h"],        # birim: saat
        "UsageRate":        [1.5],
    })


def _resource_df(codes=("RES001",), plants=("PLT01",)) -> pd.DataFrame:
    df = pd.DataFrame({
        "ResourceCode":        list(codes),
        "ResourceDescription": [f"Resource {c}" for c in codes],
        "DailyCapacity":       [480.0] * len(codes),
        "DailyOverTime":       [120.0] * len(codes),
        "CapacityUoM":         ["min/day"] * len(codes),
    })
    # PlantCode opsiyonel — sadece verilmişse ekle
    if plants and plants[0]:
        df["PlantCode"] = list(plants)
    return df


def _stock_df(item="ITM001", plant="PLT01", qty=200.0,
              expiry=None) -> pd.DataFrame:
    d = {
        "ItemCode":       [item],
        "PlantCode":      [plant],
        "Quantity":       [qty],
        "UnitOfMeasure":  ["EA"],
        "StockEntryDate": [pd.Timestamp("2024-01-01")],
    }
    if expiry is not None:
        d["ExpiryDate"] = [pd.Timestamp(expiry)]
    return pd.DataFrame(d)


def _order_df(item="ITM001", plant="PLT01", order_no="ORD001",
              customer="Customer A", due_date=None) -> pd.DataFrame:
    if due_date is None:
        due_date = date.today() + timedelta(days=30)
    return pd.DataFrame({
        "OrderNo":           [order_no],
        "ItemCode":          [item],
        "PlantCode":         [plant],
        "CustomerName":      [customer],
        "OrderedQuantity":   [100.0],
        "OpenQuantity":      [100.0],
        "OrderDate":         [pd.Timestamp("2024-01-01")],
        "RequestedDueDate":  [pd.Timestamp(due_date)],
        "UnitBackorderCost": [10.0],
        "UnitLostSaleCost":  [20.0],
    })


def _cost_df(item="ITM001", plant="PLT01",
             prod_cost=5.0, inv_cost=0.5,
             bo_cost=10.0, ls_cost=20.0,
             purch_cost=3.0, ot_cost=8.0) -> pd.DataFrame:
    return pd.DataFrame({
        "ItemCode":                   [item],
        "PlantCode":                  [plant],
        "UnitRegularProductionCost":  [prod_cost],
        "UnitOvertimeProductionCost": [ot_cost],
        "UnitInventoryHoldingCost":   [inv_cost],
        "UnitPurchasingCost":         [purch_cost],
        "UnitBackorderCost":          [bo_cost],
        "UnitLostSaleCost":           [ls_cost],
    })


def _customer_df(names=("Customer A",)) -> pd.DataFrame:
    return pd.DataFrame({"CustomerName": list(names)})


def _make_raw(**overrides) -> RawData:
    defaults = dict(
        item_master               = _item_df(),
        bom_master                = _bom_df(),
        bor_master                = _bor_df(),
        resource_master           = _resource_df(),
        stock_info                = _stock_df(),
        order_info                = _order_df(),
        cost_info                 = _cost_df(),
        customer_master           = _customer_df(),
        purchase_order_info       = pd.DataFrame(),
        purchase_requisition_info = pd.DataFrame(),
    )
    defaults.update(overrides)
    return RawData(**defaults)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

class TestHappyPath:

    def test_clean_data_no_issues(self):
        issues = validate_raw_data(_make_raw())
        assert issues == [], f"Beklenmeyen issues: {issues}"

    def test_has_errors_false_on_clean(self):
        assert not has_errors(validate_raw_data(_make_raw()))

    def test_format_report_clean(self):
        report = format_report(validate_raw_data(_make_raw()))
        assert "Sorun bulunamadı" in report


# ---------------------------------------------------------------------------
# FK — BOMMaster
# ---------------------------------------------------------------------------

class TestFKBom:

    def test_bom_produced_not_in_item_master(self):
        raw = _make_raw(bom_master=_bom_df(produced="GHOST"))
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_BOM_ITEM"]
        assert any("GHOST" in i.message for i in issues)

    def test_bom_component_not_in_item_master(self):
        raw = _make_raw(bom_master=_bom_df(component="GHOST"))
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_BOM_ITEM"]
        assert any("GHOST" in i.message for i in issues)

    def test_bom_valid_passes(self):
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "FK_BOM_ITEM"]
        assert issues == []


# ---------------------------------------------------------------------------
# FK — BOR
# ---------------------------------------------------------------------------

class TestFKBor:

    def test_bor_item_not_in_item_master(self):
        raw = _make_raw(bor_master=_bor_df(item="GHOST"))
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_BOR_ITEM"]
        assert any("GHOST" in i.message for i in issues)

    def test_bor_resource_not_in_resource_master(self):
        raw = _make_raw(bor_master=_bor_df(resource="GHOST_RES"))
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_BOR_RESOURCE"]
        assert any("GHOST_RES" in i.message for i in issues)

    def test_bor_valid_passes(self):
        assert not any(
            i.check in ("FK_BOR_ITEM", "FK_BOR_RESOURCE")
            for i in validate_raw_data(_make_raw())
        )


# ---------------------------------------------------------------------------
# FK — Diğer tablolar
# ---------------------------------------------------------------------------

class TestFKTables:

    def test_stock_item_not_in_item_master(self):
        raw = _make_raw(stock_info=_stock_df(item="GHOST"))
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_STOCK_ITEM"]
        assert any("GHOST" in i.message for i in issues)

    def test_order_item_not_in_item_master(self):
        raw = _make_raw(order_info=_order_df(item="GHOST"))
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_ORDER_ITEM"]
        assert any("GHOST" in i.message for i in issues)

    def test_cost_item_not_in_item_master(self):
        raw = _make_raw(cost_info=_cost_df(item="GHOST"))
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_COST_ITEM"]
        assert any("GHOST" in i.message for i in issues)


# ---------------------------------------------------------------------------
# FK — CustomerMaster (v2 yeni)
# ---------------------------------------------------------------------------

class TestFKCustomer:

    def test_customer_not_in_customer_master(self):
        raw = _make_raw(
            order_info=_order_df(customer="Unknown Customer"),
            customer_master=_customer_df(names=("Customer A",)),
        )
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_ORDER_CUSTOMER"]
        assert any("Unknown Customer" in i.message for i in issues)
        assert all(i.severity == "ERROR" for i in issues)

    def test_empty_customer_master_skips_check(self):
        """CustomerMaster boşsa FK kontrolü atlanır."""
        raw = _make_raw(customer_master=pd.DataFrame())
        issues = [i for i in validate_raw_data(raw) if i.check == "FK_ORDER_CUSTOMER"]
        assert issues == []

    def test_valid_customer_passes(self):
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "FK_ORDER_CUSTOMER"]
        assert issues == []


# ---------------------------------------------------------------------------
# Plant consistency
# ---------------------------------------------------------------------------

class TestPlantConsistency:

    def test_plant_in_stock_not_resource(self):
        raw = _make_raw(
            stock_info=_stock_df(plant="PLT99"),
            resource_master=_resource_df(codes=("RES001",), plants=("PLT01",)),
        )
        issues = [i for i in validate_raw_data(raw) if i.check == "PLANT_CONSISTENCY"]
        assert any("PLT99" in i.message for i in issues)
        assert all(i.severity == "WARNING" for i in issues)

    def test_no_plant_code_in_resource_master_skips(self):
        """ResourceMaster PlantCode yoksa (single-facility) kontrol atlanır."""
        raw = _make_raw(resource_master=_resource_df(plants=(None,)))
        issues = [i for i in validate_raw_data(raw) if i.check == "PLANT_CONSISTENCY"]
        assert issues == []

    def test_matching_plants_no_issue(self):
        raw = _make_raw(resource_master=_resource_df(plants=("PLT01",)))
        issues = [i for i in validate_raw_data(raw) if i.check == "PLANT_CONSISTENCY"]
        assert issues == []


# ---------------------------------------------------------------------------
# BOM/BOR Coverage
# ---------------------------------------------------------------------------

class TestCoverage:

    def test_fg_order_without_bom(self):
        item_df = _item_df(codes=("ITM001",), types=("FG",))
        bom_df = _bom_df(produced="ITM999")   # ITM001 için BOM yok
        raw = _make_raw(item_master=item_df, bom_master=bom_df)
        issues = [i for i in validate_raw_data(raw) if i.check == "COVERAGE_BOM"]
        assert any("ITM001" in i.message for i in issues)
        assert all(i.severity == "ERROR" for i in issues)

    def test_bor_coverage_now_error(self):
        """A-08: COVERAGE_BOR artık WARNING değil ERROR."""
        bor_df = _bor_df(item="ITM999")    # ITM001 için BOR yok
        raw = _make_raw(bor_master=bor_df)
        issues = [i for i in validate_raw_data(raw) if i.check == "COVERAGE_BOR"]
        assert any("ITM001" in i.message for i in issues)
        assert all(i.severity == "ERROR" for i in issues)

    def test_cost_coverage(self):
        raw = _make_raw(cost_info=_cost_df(item="OTHER"))
        issues = [i for i in validate_raw_data(raw) if i.check == "COVERAGE_COST"]
        assert any("ITM001" in i.message for i in issues)


# ---------------------------------------------------------------------------
# UsageType uyarıları (v2 yeni)
# ---------------------------------------------------------------------------

class TestUsageType:

    def test_usage_type_bom_invalid(self):
        bom = _bom_df()
        bom["UsageType"] = "Weight"
        raw = _make_raw(bom_master=bom)
        issues = [i for i in validate_raw_data(raw) if i.check == "USAGE_TYPE_BOM"]
        assert len(issues) == 1
        assert issues[0].severity == "WARNING"

    def test_usage_type_bom_valid_piece(self):
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "USAGE_TYPE_BOM"]
        assert issues == []

    def test_usage_type_bom_valid_lot(self):
        bom = _bom_df()
        bom["UsageType"] = "Lot"
        raw = _make_raw(bom_master=bom)
        issues = [i for i in validate_raw_data(raw) if i.check == "USAGE_TYPE_BOM"]
        assert issues == []


# ---------------------------------------------------------------------------
# OperationNo tutarlılığı (v2 yeni)
# ---------------------------------------------------------------------------

class TestOperationNoConsistency:

    def test_operation_no_in_bom_not_in_bor(self):
        """BOM'da OperationNo=10 var, BOR'da OperationNo=99 — uyuşmuyor."""
        bor = _bor_df()
        bor["OperationNo"] = 99
        raw = _make_raw(bor_master=bor)
        issues = [i for i in validate_raw_data(raw) if i.check == "OPERATION_NO_CONSISTENCY"]
        assert len(issues) >= 1
        assert all(i.severity == "WARNING" for i in issues)

    def test_matching_operation_no_passes(self):
        """BOM ve BOR aynı OperationNo=10 — sorun yok."""
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "OPERATION_NO_CONSISTENCY"]
        assert issues == []


# ---------------------------------------------------------------------------
# Maliyet kuralları (v2 yeni)
# ---------------------------------------------------------------------------

class TestCostRules:

    def test_lost_sales_less_than_backorder_warning(self):
        raw = _make_raw(cost_info=_cost_df(bo_cost=20.0, ls_cost=10.0))
        issues = [i for i in validate_raw_data(raw) if i.check == "LOST_SALES_GEQ_BACKORDER"]
        assert len(issues) == 1
        assert issues[0].severity == "WARNING"

    def test_lost_sales_equal_backorder_ok(self):
        raw = _make_raw(cost_info=_cost_df(bo_cost=10.0, ls_cost=10.0))
        issues = [i for i in validate_raw_data(raw) if i.check == "LOST_SALES_GEQ_BACKORDER"]
        assert issues == []

    def test_lost_sales_greater_passes(self):
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "LOST_SALES_GEQ_BACKORDER"]
        assert issues == []

    def test_rm_zero_purchasing_cost_warning(self):
        """RM item için UnitPurchasingCost=0 → WARNING."""
        raw = _make_raw(cost_info=_cost_df(item="ITM002", purch_cost=0.0))
        issues = [i for i in validate_raw_data(raw) if i.check == "COST_RM_FG"]
        assert len(issues) == 1
        assert issues[0].severity == "WARNING"
        assert "RM" in issues[0].message

    def test_fg_zero_production_cost_warning(self):
        """FG item için UnitRegularProductionCost=0 → WARNING."""
        raw = _make_raw(cost_info=_cost_df(item="ITM001", prod_cost=0.0))
        issues = [i for i in validate_raw_data(raw) if i.check == "COST_RM_FG"]
        assert len(issues) == 1
        assert issues[0].severity == "WARNING"
        assert "FG" in issues[0].message

    def test_valid_costs_no_warning(self):
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "COST_RM_FG"]
        assert issues == []


# ---------------------------------------------------------------------------
# Tarih kontrolleri (v2 yeni)
# ---------------------------------------------------------------------------

class TestDateChecks:

    def test_past_due_date_warning(self):
        past = date.today() - timedelta(days=5)
        raw = _make_raw(order_info=_order_df(due_date=past))
        issues = [i for i in validate_raw_data(raw) if i.check == "ORDER_DUE_DATE_PAST"]
        assert len(issues) == 1
        assert issues[0].severity == "WARNING"

    def test_future_due_date_passes(self):
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "ORDER_DUE_DATE_PAST"]
        assert issues == []

    def test_past_expiry_date_error(self):
        past = date.today() - timedelta(days=10)
        raw = _make_raw(stock_info=_stock_df(expiry=str(past)))
        issues = [i for i in validate_raw_data(raw) if i.check == "EXPIRY_DATE_PAST"]
        assert len(issues) == 1
        assert issues[0].severity == "ERROR"

    def test_future_expiry_date_passes(self):
        future = date.today() + timedelta(days=90)
        raw = _make_raw(stock_info=_stock_df(expiry=str(future)))
        issues = [i for i in validate_raw_data(raw) if i.check == "EXPIRY_DATE_PAST"]
        assert issues == []

    def test_no_expiry_date_column_passes(self):
        """ExpiryDate kolonu hiç yoksa kontrol atlanır."""
        issues = [i for i in validate_raw_data(_make_raw()) if i.check == "EXPIRY_DATE_PAST"]
        assert issues == []


# ---------------------------------------------------------------------------
# Duplicate kontrolleri
# ---------------------------------------------------------------------------

class TestDuplicates:

    def test_duplicate_cost_error(self):
        df = pd.concat([_cost_df(), _cost_df()], ignore_index=True)
        raw = _make_raw(cost_info=df)
        issues = [i for i in validate_raw_data(raw) if i.check == "DUPLICATE_COST"]
        assert len(issues) >= 1
        assert all(i.severity == "ERROR" for i in issues)

    def test_duplicate_stock_warning(self):
        df = pd.concat([_stock_df(), _stock_df()], ignore_index=True)
        raw = _make_raw(stock_info=df)
        issues = [i for i in validate_raw_data(raw) if i.check == "DUPLICATE_STOCK"]
        assert len(issues) >= 1
        assert all(i.severity == "WARNING" for i in issues)

    def test_duplicate_order_error(self):
        df = pd.concat([_order_df(), _order_df()], ignore_index=True)
        raw = _make_raw(order_info=df)
        issues = [i for i in validate_raw_data(raw) if i.check == "DUPLICATE_ORDER"]
        assert len(issues) >= 1
        assert all(i.severity == "ERROR" for i in issues)

    def test_no_duplicates_passes(self):
        issues = [
            i for i in validate_raw_data(_make_raw())
            if i.check in ("DUPLICATE_COST", "DUPLICATE_STOCK", "DUPLICATE_ORDER")
        ]
        assert issues == []


# ---------------------------------------------------------------------------
# has_errors & format_report
# ---------------------------------------------------------------------------

class TestHelpers:

    def test_has_errors_true(self):
        issues = [ValidationIssue(severity="ERROR", check="TEST", message="x")]
        assert has_errors(issues)

    def test_has_errors_false_warnings_only(self):
        issues = [ValidationIssue(severity="WARNING", check="TEST", message="x")]
        assert not has_errors(issues)

    def test_format_report_shows_counts(self):
        issues = [
            ValidationIssue("ERROR",   "CHECK_A", "hata"),
            ValidationIssue("WARNING", "CHECK_B", "uyarı"),
        ]
        report = format_report(issues)
        assert "ERRORs   : 1" in report
        assert "WARNINGs : 1" in report

    def test_format_report_empty(self):
        assert "Sorun bulunamadı" in format_report([])


# ---------------------------------------------------------------------------
# AK-ALT1 — Alternatif adı tutarlılığı (ALT_LABEL_CONSISTENCY)
# ---------------------------------------------------------------------------

class TestAltLabelConsistency:

    def test_bom_alt_mismatch_bor_raises_error(self):
        # BOM alt 'Alternative2' iken BOR alt 'Alternative1' → her iki yönde eksik
        raw = _make_raw(bom_master=_bom_df(alt="Alternative2"))
        issues = [i for i in validate_raw_data(raw) if i.check == "ALT_LABEL_CONSISTENCY"]
        assert issues, "ALT_LABEL_CONSISTENCY beklenirdi"
        assert all(i.severity == "ERROR" for i in issues)

    def test_extra_bom_alt_not_in_bor(self):
        # BOM'da iki alternatif, BOR'da yalnız biri → eksik olan ERROR
        bom = pd.concat([_bom_df(alt="Alternative1"), _bom_df(alt="Alternative2")],
                        ignore_index=True)
        raw = _make_raw(bom_master=bom)
        issues = [i for i in validate_raw_data(raw) if i.check == "ALT_LABEL_CONSISTENCY"]
        assert any("Alternative2" in i.message for i in issues)
        assert any(i.severity == "ERROR" for i in issues)

    def test_matching_alts_no_error(self):
        issues = [i for i in validate_raw_data(_make_raw())
                  if i.check == "ALT_LABEL_CONSISTENCY"]
        assert issues == []


# ---------------------------------------------------------------------------
# AK-ALT1 — Ürün-içi benzersizlik (ALT_LABEL_NEAR_DUPLICATE)
# ---------------------------------------------------------------------------

class TestAltLabelNearDuplicate:

    def _raw_with_alts(self, bom_alts, bor_alts):
        bom = pd.concat([_bom_df(alt=a) for a in bom_alts], ignore_index=True)
        bor = pd.concat([_bor_df() for _ in bor_alts], ignore_index=True)
        bor["AlternativeRoute"] = list(bor_alts)
        return _make_raw(bom_master=bom, bor_master=bor)

    def test_whitespace_near_duplicate_raises_error(self):
        raw = self._raw_with_alts(["Alternative1", "Alternative 1"],
                                  ["Alternative1", "Alternative 1"])
        issues = [i for i in validate_raw_data(raw) if i.check == "ALT_LABEL_NEAR_DUPLICATE"]
        assert issues, "ALT_LABEL_NEAR_DUPLICATE beklenirdi"
        assert all(i.severity == "ERROR" for i in issues)

    def test_case_near_duplicate_raises_error(self):
        raw = self._raw_with_alts(["Alternative1", "alternative1"],
                                  ["Alternative1", "alternative1"])
        issues = [i for i in validate_raw_data(raw) if i.check == "ALT_LABEL_NEAR_DUPLICATE"]
        assert any(i.severity == "ERROR" for i in issues)

    def test_distinct_labels_no_error(self):
        raw = self._raw_with_alts(["Alternative1", "Alternative2"],
                                  ["Alternative1", "Alternative2"])
        issues = [i for i in validate_raw_data(raw) if i.check == "ALT_LABEL_NEAR_DUPLICATE"]
        assert issues == []


# ---------------------------------------------------------------------------
# AK-Z6v — Sipariş-bazlı maliyet ölçeği (ORDER_COST_SCALE)
# ---------------------------------------------------------------------------

class TestOrderCostScale:

    def test_far_above_global_warns(self):
        order = _order_df()
        order["UnitLostSaleCost"] = [5000.0]   # global ls=20 → ~250×
        raw = _make_raw(order_info=order)
        issues = [i for i in validate_raw_data(raw) if i.check == "ORDER_COST_SCALE"]
        assert issues and all(i.severity == "WARNING" for i in issues)

    def test_within_band_no_warning(self):
        order = _order_df()
        order["UnitLostSaleCost"] = [30.0]     # global 20 → 1.5×
        raw = _make_raw(order_info=order)
        issues = [i for i in validate_raw_data(raw) if i.check == "ORDER_COST_SCALE"]
        assert issues == []

    def test_absent_costs_no_crash(self):
        order = _order_df().drop(columns=["UnitBackorderCost", "UnitLostSaleCost"])
        raw = _make_raw(order_info=order)
        issues = [i for i in validate_raw_data(raw) if i.check == "ORDER_COST_SCALE"]
        assert issues == []


# ---------------------------------------------------------------------------
# AK-Z6v — Sipariş düzeyi LS ≥ BO (ORDER_LOST_SALES_GEQ_BACKORDER)
# ---------------------------------------------------------------------------

class TestOrderLostSalesGeqBackorder:

    def test_ls_less_than_bo_warns(self):
        order = _order_df()
        order["UnitLostSaleCost"]  = [5.0]
        order["UnitBackorderCost"] = [10.0]
        raw = _make_raw(order_info=order)
        issues = [i for i in validate_raw_data(raw)
                  if i.check == "ORDER_LOST_SALES_GEQ_BACKORDER"]
        assert issues and all(i.severity == "WARNING" for i in issues)

    def test_ls_geq_bo_no_warning(self):
        issues = [i for i in validate_raw_data(_make_raw())
                  if i.check == "ORDER_LOST_SALES_GEQ_BACKORDER"]
        assert issues == []

    def test_absent_cost_no_warning(self):
        order = _order_df().drop(columns=["UnitLostSaleCost"])
        raw = _make_raw(order_info=order)
        issues = [i for i in validate_raw_data(raw)
                  if i.check == "ORDER_LOST_SALES_GEQ_BACKORDER"]
        assert issues == []
