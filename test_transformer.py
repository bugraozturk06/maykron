"""
tests/test_transformer.py
=========================
transformer.py için unit testler.

Çalıştırma:
    cd ~/capacity_planning
    conda activate capplan
    pytest tests/test_transformer.py -v
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from src.io.excel_reader import RawData
from src.data.transformer import (
    TransformerConfig,
    TransformedData,
    transform,
    _date_to_period,
    _clamp_period,
    _resolve_horizon,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _item_df(codes=("ITM001", "ITM002"), types=("FG", "RM"),
              lt_after=None) -> pd.DataFrame:
    """
    v3: LT_AfterProduction kolonu eklendi (default 0.0 her item için).
    lt_after parametresi ile override edilebilir: list[float], len == len(codes).
    """
    if lt_after is None:
        lt_after_vals = [0.0] * len(codes)
    else:
        lt_after_vals = list(lt_after)
    return pd.DataFrame({
        "ItemCode":             list(codes),
        "ItemDescription":      [f"Item {c}" for c in codes],
        "ItemType":             list(types),
        "LeadTimeFixed":        [2.0] * len(codes),
        "LeadTimeVariable":     [0.0] * len(codes),
        "LT_AfterProduction":   lt_after_vals,
        "MinimumOrderQuantity": [10.0] * len(codes),
        "MaximumOrderQuantity": [500.0] * len(codes),
        "MaximumInventory":     [1000.0] * len(codes),
        "SafetyStockQuantity":  [20.0] * len(codes),
    })


def _bom_df() -> pd.DataFrame:
    return pd.DataFrame({
        "ProducedItemCode": ["ITM001"],
        "ItemCode":         ["ITM002"],
        "Quantity":         [2.0],
        "UsageType":        ["Piece"],
        "AlternativeBOM":   ["Alternative1"],
    })


def _bom_lot_df() -> pd.DataFrame:
    return pd.DataFrame({
        "ProducedItemCode": ["ITM001"],
        "ItemCode":         ["ITM002"],
        "Quantity":         [1.0],
        "UsageType":        ["Lot"],
        "AlternativeBOM":   ["Alternative1"],
    })


def _bor_df() -> pd.DataFrame:
    return pd.DataFrame({
        "ItemCode":         ["ITM001"],
        "ResourceCode":     ["RES001"],
        "UsageRate":        [1.5],
        "UsageType":        ["Hour"],
        "AlternativeRoute": ["Alternative1"],
        "OperationNo":      [10],
    })


def _resource_df() -> pd.DataFrame:
    return pd.DataFrame({
        "ResourceCode":        ["RES001"],
        "ResourceDescription": ["Machine 1"],
        "PlantCode":           ["PLT01"],
        "DailyCapacity":       [480.0],
        "DailyOverTime":       [0.0],
        "CapacityUoM":         ["min/day"],
    })


def _stock_df(stock_date=date(2024, 1, 1)) -> pd.DataFrame:
    return pd.DataFrame({
        "ItemCode":       ["ITM001"],
        "PlantCode":      ["PLT01"],
        "Quantity":       [200.0],
        "UnitOfMeasure":  ["EA"],
        "StockEntryDate": [stock_date],
    })


def _order_df(due_date=date(2024, 1, 10)) -> pd.DataFrame:
    return pd.DataFrame({
        "OrderNo":           ["ORD001"],
        "ItemCode":          ["ITM001"],
        "PlantCode":         ["PLT01"],
        "CustomerName":      ["Customer A"],
        "OrderedQuantity":   [100.0],
        "OpenQuantity":      [100.0],
        "OrderDate":         [date(2024, 1, 1)],
        "RequestedDueDate":  [due_date],
        "UnitBackorderCost": [10.0],
        "UnitLostSaleCost":  [20.0],
    })


def _cost_df() -> pd.DataFrame:
    return pd.DataFrame({
        "ItemCode":                   ["ITM001"],
        "PlantCode":                  ["PLT01"],
        "UnitRegularProductionCost":  [5.0],
        "UnitOvertimeProductionCost": [8.0],
        "UnitInventoryHoldingCost":   [0.5],
        "UnitPurchasingCost":         [3.0],
        "UnitBackorderCost":          [10.0],
        "UnitLostSaleCost":           [20.0],
    })


def _make_raw(**overrides) -> RawData:
    defaults = dict(
        item_master               = _item_df(),
        bom_master                = _bom_df(),
        bor_master                = _bor_df(),
        resource_master           = _resource_df(),
        stock_info                = _stock_df(),
        order_info                = _order_df(),
        cost_info                 = _cost_df(),
        customer_master           = pd.DataFrame(),
        purchase_order_info       = pd.DataFrame(),
        purchase_requisition_info = pd.DataFrame(),
    )
    defaults.update(overrides)
    return RawData(**defaults)


# ---------------------------------------------------------------------------
# Yardımcı fonksiyon testleri
# ---------------------------------------------------------------------------

class TestHelpers:

    def test_date_to_period(self):
        h_start = date(2024, 1, 1)
        assert _date_to_period(date(2024, 1, 1), h_start) == 0
        assert _date_to_period(date(2024, 1, 5), h_start) == 4
        assert _date_to_period(date(2024, 1, 31), h_start) == 30

    def test_clamp_period_within(self):
        assert _clamp_period(5, 10) == 5

    def test_clamp_period_below_zero(self):
        assert _clamp_period(-3, 10) == 0

    def test_clamp_period_above_max(self):
        assert _clamp_period(15, 10) == 9


# ---------------------------------------------------------------------------
# Horizon
# ---------------------------------------------------------------------------

class TestResolveHorizon:

    def test_auto_from_stock_and_order(self):
        raw = _make_raw(
            stock_info=_stock_df(stock_date=date(2024, 1, 1)),
            order_info=_order_df(due_date=date(2024, 1, 20)),
        )
        h_start, h_end = _resolve_horizon(raw, TransformerConfig())
        assert h_start == date(2024, 1, 1)
        assert h_end   == date(2024, 1, 20)

    def test_config_overrides_auto(self):
        raw = _make_raw()
        cfg = TransformerConfig(
            horizon_start=date(2024, 2, 1),
            horizon_end=date(2024, 2, 28),
        )
        h_start, h_end = _resolve_horizon(raw, cfg)
        assert h_start == date(2024, 2, 1)
        assert h_end   == date(2024, 2, 28)

    def test_horizon_days_used_when_no_end(self):
        raw = _make_raw(order_info=pd.DataFrame(columns=[
            "OrderNo", "ItemCode", "PlantCode", "OpenQuantity", "RequestedDueDate"
        ]))
        cfg = TransformerConfig(horizon_start=date(2024, 1, 1), horizon_days=14)
        _, h_end = _resolve_horizon(raw, cfg)
        assert h_end == date(2024, 1, 14)

    def test_end_before_start_raises(self):
        raw = _make_raw()
        cfg = TransformerConfig(
            horizon_start=date(2024, 3, 1),
            horizon_end=date(2024, 1, 1),
        )
        with pytest.raises(ValueError, match="horizon_end"):
            _resolve_horizon(raw, cfg)


# ---------------------------------------------------------------------------
# Periods
# ---------------------------------------------------------------------------

class TestPeriods:

    def test_period_count(self):
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 10),
        )
        td = transform(_make_raw(), cfg)
        assert td.n_periods == 10
        assert td.periods == list(range(10))

    def test_period_dates_correct(self):
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 3),
        )
        td = transform(_make_raw(), cfg)
        assert td.period_dates[0] == date(2024, 1, 1)
        assert td.period_dates[1] == date(2024, 1, 2)
        assert td.period_dates[2] == date(2024, 1, 3)


# ---------------------------------------------------------------------------
# Sets
# ---------------------------------------------------------------------------

class TestSets:

    def test_items_populated(self):
        td = transform(_make_raw())
        assert "ITM001" in td.items
        assert "ITM002" in td.items

    def test_item_type_sets(self):
        td = transform(_make_raw())
        assert "ITM001" in td.items_fg
        assert "ITM002" in td.items_rm

    def test_plants_populated(self):
        td = transform(_make_raw())
        assert "PLT01" in td.plants

    def test_resources_populated(self):
        td = transform(_make_raw())
        assert "RES001" in td.resources

    def test_orders_populated(self):
        td = transform(_make_raw())
        assert "ORD001" in td.orders

    def test_alternatives_populated(self):
        td = transform(_make_raw())
        assert "Alternative1" in td.alternatives.get("ITM001", [])


# ---------------------------------------------------------------------------
# BOM parametreleri
# ---------------------------------------------------------------------------

class TestBomParams:

    def test_b_piece_populated(self):
        td = transform(_make_raw())
        assert ("Alternative1", "ITM001", "ITM002") in td.b_piece
        assert td.b_piece[("Alternative1", "ITM001", "ITM002")] == 2.0

    def test_b_lot_populated(self):
        raw = _make_raw(bom_master=_bom_lot_df())
        td  = transform(raw)
        assert ("Alternative1", "ITM001", "ITM002") in td.b_lot
        assert td.b_lot[("Alternative1", "ITM001", "ITM002")] == 1.0

    def test_bom_components_populated(self):
        td = transform(_make_raw())
        assert "ITM002" in td.bom_components["ITM001"]

    def test_no_bom_empty_dicts(self):
        raw = _make_raw(bom_master=pd.DataFrame(columns=[
            "ProducedItemCode", "ItemCode", "ItemDescription",
            "AlternativeBOM", "OperationNo", "Quantity", "UsageType", "UOM"
        ]))
        td = transform(raw)
        assert td.b_piece == {}
        assert td.b_lot   == {}


# ---------------------------------------------------------------------------
# BOR parametreleri
# ---------------------------------------------------------------------------

class TestBorParams:

    def test_a_bor_populated(self):
        td = transform(_make_raw())
        assert ("Alternative1", "ITM001", "RES001") in td.a_bor
        assert td.a_bor[("Alternative1", "ITM001", "RES001")] == 1.5

    def test_item_resources_populated(self):
        td = transform(_make_raw())
        assert "RES001" in td.item_resources["ITM001"]


# ---------------------------------------------------------------------------
# Kapasite & stok
# ---------------------------------------------------------------------------

class TestCapacityAndStock:

    def test_cap_reg_populated(self):
        td = transform(_make_raw())
        assert ("RES001", "PLT01") in td.cap_reg
        assert td.cap_reg[("RES001", "PLT01")] == 480.0

    def test_cap_ot_zero_when_no_overtime(self):
        """DailyOverTime=0 olduğunda cap_ot sıfır döner."""
        td = transform(_make_raw())
        assert td.cap_ot.get(("RES001", "PLT01"), 0.0) == 0.0

    def test_I0_populated(self):
        td = transform(_make_raw())
        assert ("ITM001", "PLT01") in td.I0
        assert td.I0[("ITM001", "PLT01")] == 200.0

    def test_I0_duplicate_takes_first(self):
        stock = pd.concat([_stock_df(), _stock_df()], ignore_index=True)
        raw   = _make_raw(stock_info=stock)
        td    = transform(raw)
        assert td.I0[("ITM001", "PLT01")] == 200.0


# ---------------------------------------------------------------------------
# Item parametreleri
# ---------------------------------------------------------------------------

    def test_future_stock_entry_excluded_from_I0(self):
        """StockEntryDate >= bugün ise stok I0'a yazılmamalı."""
        future = date.today() + timedelta(days=10)
        stock = pd.DataFrame({
            "ItemCode":       ["ITM001"],
            "PlantCode":      ["PLT01"],
            "Quantity":       [200.0],
            "UnitOfMeasure":  ["EA"],
            "StockEntryDate": [future],
        })
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 10),
        )
        raw = _make_raw(stock_info=stock)
        td  = transform(raw, cfg)
        # Gelecek tarihli stok I0'a girmemeli
        assert ("ITM001", "PLT01") not in td.I0

    def test_past_stock_entry_included_in_I0(self):
        """StockEntryDate < bugün ise stok I0'a yazılmalı."""
        past = date(2024, 1, 1)
        stock = pd.DataFrame({
            "ItemCode":       ["ITM001"],
            "PlantCode":      ["PLT01"],
            "Quantity":       [200.0],
            "UnitOfMeasure":  ["EA"],
            "StockEntryDate": [past],
        })
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 10),
        )
        raw = _make_raw(stock_info=stock)
        td  = transform(raw, cfg)
        assert ("ITM001", "PLT01") in td.I0
        assert td.I0[("ITM001", "PLT01")] == 200.0

    def test_null_stock_entry_date_included_in_I0(self):
        """StockEntryDate boşsa güvenli taraf: I0'a yaz."""
        stock = pd.DataFrame({
            "ItemCode":       ["ITM001"],
            "PlantCode":      ["PLT01"],
            "Quantity":       [200.0],
            "UnitOfMeasure":  ["EA"],
            "StockEntryDate": [None],
        })
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 10),
        )
        raw = _make_raw(stock_info=stock)
        td  = transform(raw, cfg)
        assert ("ITM001", "PLT01") in td.I0


class TestItemParams:

    def test_ss_populated(self):
        td = transform(_make_raw())
        assert td.SS["ITM001"] == 20.0

    def test_lt_fixed_populated(self):
        td = transform(_make_raw())
        assert td.lt_fixed["ITM001"] == 2.0

    def test_moq_maxoq_populated(self):
        td = transform(_make_raw())
        assert td.moq["ITM001"]    == 10.0
        assert td.maxoq["ITM001"]  == 500.0
        assert td.maxinv["ITM001"] == 1000.0


# ---------------------------------------------------------------------------
# Maliyet parametreleri
# ---------------------------------------------------------------------------

class TestCostParams:

    def test_costs_populated(self):
        td = transform(_make_raw())
        assert td.c_prod[("ITM001", "PLT01")] == 5.0
        assert td.c_inv[("ITM001",  "PLT01")] == 0.5
        assert td.c_bo[("ITM001",   "PLT01")] == 10.0
        assert td.c_ls[("ITM001",   "PLT01")] == 20.0

    # --- AK-PUR2: c_purchase ---

    def test_c_purchase_populated_when_column_present(self):
        """UnitPurchasingCost kolonu varsa c_purchase dolar."""
        td = transform(_make_raw())
        assert td.c_purchase[("ITM001", "PLT01")] == 3.0

    def test_c_purchase_empty_when_column_absent(self):
        """
        UnitPurchasingCost kolonu yoksa c_purchase boş kalır → model_data
        purchase_cost() c_prod bootstrap'ine düşebilir (geriye dönük uyumluluk).
        """
        cost_no_purchase = _cost_df().drop(columns=["UnitPurchasingCost"])
        td = transform(_make_raw(cost_info=cost_no_purchase))
        assert ("ITM001", "PLT01") not in td.c_purchase
        assert td.c_purchase == {}

    def test_c_purchase_zero_value_kept(self):
        """Kolon var ama değer 0 ise 0 yazılır (bootstrap'e düşmez)."""
        cost_zero = _cost_df()
        cost_zero["UnitPurchasingCost"] = [0.0]
        td = transform(_make_raw(cost_info=cost_zero))
        assert td.c_purchase[("ITM001", "PLT01")] == 0.0


# ---------------------------------------------------------------------------
# Talep & sipariş mapping
# ---------------------------------------------------------------------------

class TestDemand:

    def test_demand_at_due_period(self):
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 31),
        )
        raw = _make_raw(order_info=_order_df(due_date=date(2024, 1, 10)))
        td  = transform(raw, cfg)
        assert ("ORD001", 9) in td.d
        assert td.d[("ORD001", 9)] == 100.0

    def test_order_item_plant_populated(self):
        td = transform(_make_raw())
        assert td.order_item["ORD001"]  == "ITM001"
        assert td.order_plant["ORD001"] == "PLT01"

    def test_due_date_before_horizon_clamped_to_zero(self):
        cfg = TransformerConfig(
            horizon_start=date(2024, 2, 1),
            horizon_end=date(2024, 2, 28),
        )
        raw = _make_raw(order_info=_order_df(due_date=date(2024, 1, 1)))
        td  = transform(raw, cfg)
        assert td.order_due_t["ORD001"] == 0

    def test_due_date_after_horizon_clamped_to_last(self):
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 10),
        )
        raw = _make_raw(order_info=_order_df(due_date=date(2024, 3, 1)))
        td  = transform(raw, cfg)
        assert td.order_due_t["ORD001"] == 9


# ---------------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------------

class TestMeta:

    def test_horizon_meta_set(self):
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1),
            horizon_end=date(2024, 1, 31),
        )
        td = transform(_make_raw(), cfg)
        assert td.horizon_start == date(2024, 1, 1)
        assert td.horizon_end   == date(2024, 1, 31)
        assert td.n_periods     == 31



# ---------------------------------------------------------------------------
# v3: lt_after (LT_AfterProduction) testleri
# ---------------------------------------------------------------------------

class TestV3LtAfter:
    """v3 — ItemMaster.LT_AfterProduction → td.lt_after parametresi."""

    def test_lt_after_field_exists(self):
        """TransformedData'da lt_after field default boş olabilir."""
        raw = _make_raw()
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1), horizon_end=date(2024, 1, 10)
        )
        td = transform(raw, cfg)
        assert hasattr(td, "lt_after")
        assert isinstance(td.lt_after, dict)

    def test_lt_after_default_zero(self):
        """LT_AfterProduction kolonu var ama tüm değerler 0 → tüm item'lar 0."""
        raw = _make_raw()
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1), horizon_end=date(2024, 1, 10)
        )
        td = transform(raw, cfg)
        for item in td.items:
            assert td.lt_after[item] == 0.0

    def test_lt_after_nonzero_value(self):
        """LT_AfterProduction değerleri doğru okunmalı."""
        raw = _make_raw(item_master=_item_df(lt_after=[1.0, 3.0]))
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1), horizon_end=date(2024, 1, 10)
        )
        td = transform(raw, cfg)
        assert td.lt_after["ITM001"] == 1.0
        assert td.lt_after["ITM002"] == 3.0

    def test_lt_after_missing_column_defaults_zero(self):
        """LT_AfterProduction kolonu YOK → tüm değerler 0 (backward compat)."""
        df = _item_df()
        df = df.drop(columns=["LT_AfterProduction"])
        raw = _make_raw(item_master=df)
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1), horizon_end=date(2024, 1, 10)
        )
        td = transform(raw, cfg)
        for item in td.items:
            assert td.lt_after.get(item, 0.0) == 0.0


# ---------------------------------------------------------------------------
# v3: I0 / A ayrıştırması (StockEntryDate vs horizon_start)
# ---------------------------------------------------------------------------

def _multi_stock_df(rows: list[dict]) -> pd.DataFrame:
    """Çoklu satır StockInfo helper'ı (v3 testleri için)."""
    return pd.DataFrame(rows)


class TestV3StockSplit:
    """v3 — StockEntryDate'e göre I0 ve A (incoming supply) ayrıştırması."""

    def test_A_field_exists(self):
        """TransformedData'da A field var ve dict tipinde."""
        raw = _make_raw()
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1), horizon_end=date(2024, 1, 10)
        )
        td = transform(raw, cfg)
        assert hasattr(td, "A")
        assert isinstance(td.A, dict)

    def test_past_stock_goes_to_I0(self):
        """StockEntryDate <= horizon_start → I0'a, A'ya değil."""
        h_start = date(2024, 1, 5)
        stock = _multi_stock_df([
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity": 100.0, "StockEntryDate": date(2024, 1, 3)},
        ])
        raw = _make_raw(stock_info=stock)
        cfg = TransformerConfig(horizon_start=h_start, horizon_end=date(2024, 1, 14))
        td = transform(raw, cfg)
        assert ("ITM001", "PLT01") in td.I0
        assert td.I0[("ITM001", "PLT01")] == 100.0
        assert td.A == {}

    def test_stock_exactly_on_horizon_start_goes_to_I0(self):
        """StockEntryDate == horizon_start → I0 (boundary kontrolü)."""
        h_start = date(2024, 1, 5)
        stock = _multi_stock_df([
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity": 100.0, "StockEntryDate": h_start},
        ])
        raw = _make_raw(stock_info=stock)
        cfg = TransformerConfig(horizon_start=h_start, horizon_end=date(2024, 1, 14))
        td = transform(raw, cfg)
        assert td.I0[("ITM001", "PLT01")] == 100.0
        assert td.A == {}

    def test_future_stock_goes_to_A(self):
        """StockEntryDate > horizon_start → A'ya, I0'a değil."""
        h_start = date(2024, 1, 1)
        stock = _multi_stock_df([
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity": 50.0, "StockEntryDate": date(2024, 1, 5)},
        ])
        raw = _make_raw(stock_info=stock)
        cfg = TransformerConfig(horizon_start=h_start, horizon_end=date(2024, 1, 14))
        td = transform(raw, cfg)
        # I0 boş — bu (item, plant) için kayıt yok
        assert ("ITM001", "PLT01") not in td.I0
        # A'da t=4 (5 Ocak - 1 Ocak = 4)
        assert ("ITM001", "PLT01", 4) in td.A
        assert td.A[("ITM001", "PLT01", 4)] == 50.0

    def test_mixed_past_and_future(self):
        """Aynı (item, plant) için hem geçmiş hem gelecek kayıtlar."""
        h_start = date(2024, 1, 5)
        stock = _multi_stock_df([
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity": 100.0, "StockEntryDate": date(2024, 1, 3)},   # → I0
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity":  50.0, "StockEntryDate": date(2024, 1, 8)},   # → A, t=3
        ])
        raw = _make_raw(stock_info=stock)
        cfg = TransformerConfig(horizon_start=h_start, horizon_end=date(2024, 1, 14))
        td = transform(raw, cfg)
        assert td.I0[("ITM001", "PLT01")] == 100.0
        assert td.A[("ITM001", "PLT01", 3)] == 50.0

    def test_multiple_incoming_same_period_summed(self):
        """Aynı (item, plant, t)'de birden fazla incoming → toplanır."""
        h_start = date(2024, 1, 1)
        stock = _multi_stock_df([
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity":  30.0, "StockEntryDate": date(2024, 1, 5)},
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity":  20.0, "StockEntryDate": date(2024, 1, 5)},
        ])
        raw = _make_raw(stock_info=stock)
        cfg = TransformerConfig(horizon_start=h_start, horizon_end=date(2024, 1, 14))
        td = transform(raw, cfg)
        assert td.A[("ITM001", "PLT01", 4)] == 50.0

    def test_future_beyond_horizon_skipped(self):
        """StockEntryDate horizon_end'in ötesinde → A'ya yazılmaz."""
        h_start = date(2024, 1, 1)
        h_end   = date(2024, 1, 10)
        stock = _multi_stock_df([
            {"ItemCode": "ITM001", "PlantCode": "PLT01",
             "Quantity": 99.0, "StockEntryDate": date(2024, 1, 20)},   # horizon dışı
        ])
        raw = _make_raw(stock_info=stock)
        cfg = TransformerConfig(horizon_start=h_start, horizon_end=h_end)
        td = transform(raw, cfg)
        assert td.A == {}
        assert ("ITM001", "PLT01") not in td.I0

    def test_A_empty_when_no_future_stock(self):
        """Tüm stok geçmiş tarihli → A boş."""
        raw = _make_raw()   # default stock: 2024-01-01
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1), horizon_end=date(2024, 1, 10)
        )
        td = transform(raw, cfg)
        assert td.A == {}

    def test_empty_stock_info(self):
        """Boş StockInfo → hem I0 hem A boş."""
        raw = _make_raw(stock_info=pd.DataFrame())
        cfg = TransformerConfig(
            horizon_start=date(2024, 1, 1), horizon_end=date(2024, 1, 10)
        )
        td = transform(raw, cfg)
        assert td.I0 == {}
        assert td.A == {}



# ===========================================================================
# Verifikasyon 1. tur sonrası — yeni davranışlar
# ===========================================================================

class TestBorMultiOperationSum:
    """AK-BOR1: aynı (alt, item, resource) için çok operasyon → katsayılar TOPLANIR."""

    def test_four_operations_summed_to_2_5(self):
        bor = pd.DataFrame({
            "ItemCode":         ["ITM001"] * 4,
            "ResourceCode":     ["RES001"] * 4,
            "UsageRate":        [0.5, 1.0, 0.8, 0.2],
            "UsageType":        ["Hour"] * 4,
            "AlternativeRoute": ["Alternative1"] * 4,
            "OperationNo":      [10, 20, 30, 40],
        })
        td = transform(_make_raw(bor_master=bor))
        assert td.a_bor[("Alternative1", "ITM001", "RES001")] == pytest.approx(2.5)

    def test_distinct_resources_not_summed(self):
        # Farklı resource → ayrı anahtar, toplanmaz
        bor = pd.DataFrame({
            "ItemCode":         ["ITM001", "ITM001"],
            "ResourceCode":     ["RES001", "RES002"],
            "UsageRate":        [0.5, 1.0],
            "UsageType":        ["Hour", "Hour"],
            "AlternativeRoute": ["Alternative1", "Alternative1"],
            "OperationNo":      [10, 20],
        })
        td = transform(_make_raw(bor_master=bor))
        assert td.a_bor[("Alternative1", "ITM001", "RES001")] == 0.5
        assert td.a_bor[("Alternative1", "ITM001", "RES002")] == 1.0


class TestAltLabelLiteral:
    """AK-ALT1: alternatif adı birebir korunur, normalizasyon yok."""

    def test_custom_label_preserved(self):
        bom = _bom_df(); bom["AlternativeBOM"]   = ["Üretim Yolu 1"]
        bor = _bor_df(); bor["AlternativeRoute"] = ["Üretim Yolu 1"]
        td = transform(_make_raw(bom_master=bom, bor_master=bor))
        assert ("Üretim Yolu 1", "ITM001", "RES001") in td.a_bor
        assert ("Üretim Yolu 1", "ITM001", "ITM002") in td.b_piece
        assert "Üretim Yolu 1" in td.alternatives.get("ITM001", [])

    def test_alternative_label_not_renumbered(self):
        # "Alternative10" → "Alt10"e DÖNÜŞMEZ; birebir kalır
        bom = _bom_df(); bom["AlternativeBOM"]   = ["Alternative10"]
        bor = _bor_df(); bor["AlternativeRoute"] = ["Alternative10"]
        td = transform(_make_raw(bom_master=bom, bor_master=bor))
        assert ("Alternative10", "ITM001", "RES001") in td.a_bor


class TestOvertimeCostParam:
    """AK-COST1: UnitOvertimeProductionCost → c_prod_ot (fallback: regular)."""

    def test_c_prod_ot_populated(self):
        td = transform(_make_raw())
        assert td.c_prod_ot[("ITM001", "PLT01")] == 8.0

    def test_c_prod_ot_fallback_when_column_absent(self):
        cost = _cost_df().drop(columns=["UnitOvertimeProductionCost"])
        td = transform(_make_raw(cost_info=cost))
        assert td.c_prod_ot[("ITM001", "PLT01")] == td.c_prod[("ITM001", "PLT01")] == 5.0

    def test_c_prod_ot_fallback_when_value_blank(self):
        cost = _cost_df(); cost["UnitOvertimeProductionCost"] = [None]
        td = transform(_make_raw(cost_info=cost))
        assert td.c_prod_ot[("ITM001", "PLT01")] == 5.0


class TestSafetyStockAlpha:
    """AK-SS1: SafetyStockPenaltyAlpha → ss_alpha (item-bazlı, yalnız girilmişse)."""

    def test_ss_alpha_absent_by_default(self):
        td = transform(_make_raw())
        assert td.ss_alpha == {}

    def test_ss_alpha_populated_when_present(self):
        item = _item_df(); item["SafetyStockPenaltyAlpha"] = [0.2, 0.15]
        td = transform(_make_raw(item_master=item))
        assert td.ss_alpha["ITM001"] == 0.2
        assert td.ss_alpha["ITM002"] == 0.15

    def test_ss_alpha_partial_present(self):
        # Bir item'da var, diğerinde boş → yalnız dolu olan yazılır
        item = _item_df(); item["SafetyStockPenaltyAlpha"] = [0.2, None]
        td = transform(_make_raw(item_master=item))
        assert td.ss_alpha == {"ITM001": 0.2}


class TestOrderLevelOverrides:
    """AK-Z6/Z5/KV-6: sipariş-bazlı opsiyonel override'lar."""

    def test_order_costs_populated_from_fixture(self):
        # _order_df fixture'ında Unit*Cost var
        td = transform(_make_raw())
        assert td.c_bo_order["ORD001"] == 10.0
        assert td.c_ls_order["ORD001"] == 20.0

    def test_order_costs_absent_when_columns_dropped(self):
        order = _order_df().drop(columns=["UnitBackorderCost", "UnitLostSaleCost"])
        td = transform(_make_raw(order_info=order))
        assert "ORD001" not in td.c_bo_order
        assert "ORD001" not in td.c_ls_order

    def test_grace_and_priority_populated_when_present(self):
        order = _order_df()
        order["BackorderGracePeriods"] = [5.0]
        order["OrderPriorityScore"]    = [2.0]
        td = transform(_make_raw(order_info=order))
        assert td.grace_order["ORD001"] == 5.0
        assert td.prio_order["ORD001"]  == 2.0

    def test_grace_and_priority_absent_by_default(self):
        td = transform(_make_raw())
        assert td.grace_order == {}
        assert td.prio_order == {}
