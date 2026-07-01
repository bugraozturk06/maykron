"""
src/data/transformer.py
=======================
Doğrulanmış RawData → MIP modeli için Sets & Parameters üretimi.

v2 güncelleme:
  - DateOfStockInfo → StockEntryDate
  - StockQuantity   → Quantity
  - OrderQuantity   → OpenQuantity   (modele açık miktar girer)
  - Capacity        → DailyCapacity
  - ProductionCost          → UnitRegularProductionCost
  - InventoryHoldingCost    → UnitInventoryHoldingCost
  - BackorderCost           → UnitBackorderCost
  - LostSalesCost           → UnitLostSaleCost
  - ResourceMaster.PlantCode opsiyonel (single-facility): yoksa
    stock_info / order_info'dan türetilir

v3 güncelleme (toplantı kararları):
  - AK-48 nihai çözüm: bugün yerine horizon_start kullanılıyor
      StockEntryDate <= horizon_start  → I0'a yaz
      StockEntryDate >  horizon_start  → A[item, plant, t]'ye yaz
  - AK-M11 kapandı: Yeni A (incoming supply) parametresi türetiliyor
  - LT_AfterProduction → lt_after parametresi (item → float)
    Üretim sonrası envantere giriş öncesi bekleme süresi (kullanıcı tanımlı)

Verifikasyon 1. tur sonrası güncellemeler:
  - AK-BOR1: Çok-operasyonlu BOR satırlarında aynı (alt, item, resource) için
    UsageRate katsayıları TOPLANIR (üzerine yazma yerine +=).
  - AK-ALT1: Kırılgan _normalize_alt KALDIRILDI; AlternativeBOM/AlternativeRoute
    birebir etiket olarak kullanılır (esnek-ama-tutarlı, KV-9).
  - AK-COST1: UnitOvertimeProductionCost → c_prod_ot (kolon-korumalı; yoksa/boşsa
    regular maliyete düşer).
  - AK-SS1: SafetyStockPenaltyAlpha → ss_alpha (item-bazlı; yalnız girilmişse,
    yoksa model_data global varsayılana düşer).
  - AK-Z6/Z5/KV-6: Sipariş-bazlı opsiyonel override'lar → c_bo_order, c_ls_order,
    grace_order, prio_order (yalnız girilmiş değerler; yoksa downstream fallback).

Periyot yapısı:
  - t = 0, 1, 2, ... (integer index)
  - horizon_start : StockEntryDate'in en küçüğü (veya bugün)
  - horizon_end   : config'den gelir; yoksa en uzak RequestedDueDate
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

import pandas as pd

from src.io.excel_reader import RawData

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# TransformerConfig
# ---------------------------------------------------------------------------

@dataclass
class TransformerConfig:
    """
    horizon_start : date | None  — None → StockInfo'daki en erken tarih
    horizon_end   : date | None  — None → OrderInfo'daki en geç due date
    horizon_days  : int  | None  — horizon_end yerine gün sayısı
    """
    horizon_start: Optional[date] = None
    horizon_end:   Optional[date] = None
    horizon_days:  Optional[int]  = None


# ---------------------------------------------------------------------------
# TransformedData
# ---------------------------------------------------------------------------

@dataclass
class TransformedData:
    """
    MIP modeli için hazırlanmış sets ve parametreler.

    Sets
    ----
    items, plants, resources, orders, periods, period_dates

    Yardımcı alt kümeler
    --------------------
    items_fg, items_sfg, items_rm
    bom_components : dict[str, list[str]]   — ProducedItem → [Component, ...]
    item_resources : dict[str, list[str]]   — Item → [Resource, ...]
    alternatives   : dict[str, list[str]]   — Item → [alt, ...]
    order_item, order_plant, order_due_t

    Parametreler
    ------------
    b_piece : dict[(alt, produced, component), float]
    b_lot   : dict[(alt, produced, component), float]
    a_bor   : dict[(alt, item, resource), float]
    cap_reg : dict[(resource, plant), float]
    cap_ot  : dict[(resource, plant), float]
    I0      : dict[(item, plant), float]       — başlangıç envanteri
    A       : dict[(item, plant, t), float]    — v3: incoming supply (gelecek tarihli)
    SS, lt_fixed, lt_var, lt_after, moq, maxoq, maxinv : dict[str, float]
                                                  lt_after: v3 LT_AfterProduction
    d       : dict[(order_no, t), float]
    c_prod, c_inv, c_bo, c_ls : dict[(item, plant), float]

    Meta
    ----
    horizon_start, horizon_end, n_periods
    """
    # Sets
    items:        list = field(default_factory=list)
    plants:       list = field(default_factory=list)
    resources:    list = field(default_factory=list)
    orders:       list = field(default_factory=list)
    periods:      list = field(default_factory=list)
    period_dates: dict = field(default_factory=dict)

    # Yardımcı alt kümeler
    items_fg:       set  = field(default_factory=set)
    items_sfg:      set  = field(default_factory=set)
    items_rm:       set  = field(default_factory=set)
    bom_components: dict = field(default_factory=dict)
    item_resources: dict = field(default_factory=dict)
    alternatives:   dict = field(default_factory=dict)
    order_item:     dict = field(default_factory=dict)
    order_plant:    dict = field(default_factory=dict)
    order_due_t:    dict = field(default_factory=dict)

    # Parametreler — BOM
    b_piece: dict = field(default_factory=dict)
    b_lot:   dict = field(default_factory=dict)

    # Parametreler — BOR
    a_bor:   dict = field(default_factory=dict)

    # Parametreler — kapasite
    cap_reg: dict = field(default_factory=dict)
    cap_ot:  dict = field(default_factory=dict)

    # Parametreler — stok / item
    I0:       dict = field(default_factory=dict)
    A:        dict = field(default_factory=dict)   # v3 — incoming supply (item, plant, t)
    SS:       dict = field(default_factory=dict)
    lt_fixed: dict = field(default_factory=dict)
    lt_var:   dict = field(default_factory=dict)
    lt_after: dict = field(default_factory=dict)   # v3 — LT_AfterProduction (item → float)
    moq:      dict = field(default_factory=dict)
    maxoq:    dict = field(default_factory=dict)
    maxinv:   dict = field(default_factory=dict)

    # Parametreler — talep / maliyet
    d:      dict = field(default_factory=dict)
    c_prod: dict = field(default_factory=dict)
    c_inv:  dict = field(default_factory=dict)
    c_bo:   dict = field(default_factory=dict)
    c_ls:   dict = field(default_factory=dict)
    c_purchase: dict = field(default_factory=dict)   # AK-PUR2 — UnitPurchasingCost

    # Parametreler — Verifikasyon 1. tur sonrası (opsiyonel)
    c_prod_ot:   dict = field(default_factory=dict)  # AK-COST1 — OT üretim maliyeti (fallback: c_prod)
    ss_alpha:    dict = field(default_factory=dict)  # AK-SS1   — SS ceza katsayısı α (item-bazlı override)
    c_bo_order:  dict = field(default_factory=dict)  # AK-Z6    — sipariş-bazlı backorder maliyeti
    c_ls_order:  dict = field(default_factory=dict)  # AK-Z6    — sipariş-bazlı lost-sale maliyeti
    grace_order: dict = field(default_factory=dict)  # KV-6     — sipariş-bazlı backorder grace
    prio_order:  dict = field(default_factory=dict)  # AK-Z5    — sipariş-bazlı öncelik skoru

    # Meta
    horizon_start: Optional[date] = None
    horizon_end:   Optional[date] = None
    n_periods:     int            = 0


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def _to_date(val) -> date:
    """Pandas Timestamp veya Python date → Python date."""
    if hasattr(val, "date"):
        return val.date()
    return val


# AK-ALT1: Kırılgan _normalize_alt KALDIRILDI. Alternatif adı (AlternativeBOM /
# AlternativeRoute) artık birebir etiket olarak kullanılır — "Alternative1",
# "Üretim Yolu 1" vb. serbest; tek şart BOM ↔ BOR tutarlılığı (validator.py
# ALT_LABEL_CONSISTENCY / ALT_LABEL_NEAR_DUPLICATE ile sağlanır, KV-9).


def _resolve_horizon(raw: RawData, cfg: TransformerConfig) -> tuple[date, date]:
    if cfg.horizon_start is not None:
        h_start = cfg.horizon_start
    elif not raw.stock_info.empty and "StockEntryDate" in raw.stock_info.columns:
        valid = raw.stock_info["StockEntryDate"].dropna()
        h_start = _to_date(valid.min()) if not valid.empty else date.today()
    else:
        h_start = date.today()
        logger.warning("horizon_start belirlenemedi, bugün kullanılıyor: %s", h_start)

    if cfg.horizon_end is not None:
        h_end = cfg.horizon_end
    elif cfg.horizon_days is not None:
        h_end = h_start + timedelta(days=cfg.horizon_days - 1)
    elif not raw.order_info.empty and "RequestedDueDate" in raw.order_info.columns:
        valid = raw.order_info["RequestedDueDate"].dropna()
        if not valid.empty:
            h_end = _to_date(valid.max())
        else:
            h_end = h_start + timedelta(days=29)
            logger.warning("RequestedDueDate boş, 30 günlük horizon.")
    else:
        h_end = h_start + timedelta(days=29)
        logger.warning("horizon_end belirlenemedi, 30 günlük horizon.")

    if h_end < h_start:
        raise ValueError(f"horizon_end ({h_end}) < horizon_start ({h_start}).")
    return h_start, h_end


def _date_to_period(dt: date, h_start: date) -> int:
    return (dt - h_start).days


def _clamp_period(t: int, n_periods: int) -> int:
    return max(0, min(t, n_periods - 1))


# ---------------------------------------------------------------------------
# Alt dönüşüm fonksiyonları
# ---------------------------------------------------------------------------

def _build_periods(h_start: date, h_end: date) -> tuple[list[int], dict]:
    n = (h_end - h_start).days + 1
    periods = list(range(n))
    period_dates = {t: h_start + timedelta(days=t) for t in periods}
    return periods, period_dates


def _build_item_sets(item_master: pd.DataFrame) -> tuple[list, set, set, set]:
    items    = item_master["ItemCode"].dropna().unique().tolist()
    type_map = item_master.set_index("ItemCode")["ItemType"].to_dict()
    items_fg  = {i for i, t in type_map.items() if t == "FG"}
    items_sfg = {i for i, t in type_map.items() if t == "SFG"}
    items_rm  = {i for i, t in type_map.items() if t == "RM"}
    return items, items_fg, items_sfg, items_rm


def _build_bom_params(bom_master: pd.DataFrame) -> tuple[dict, dict, dict]:
    b_piece: dict  = {}
    b_lot: dict    = {}
    bom_comp: dict = {}

    if bom_master.empty:
        return b_piece, b_lot, bom_comp

    for _, row in bom_master.iterrows():
        alt       = str(row["AlternativeBOM"]).strip()   # AK-ALT1: birebir etiket
        produced  = row["ProducedItemCode"]
        component = row["ItemCode"]
        qty       = float(row["Quantity"]) if pd.notna(row["Quantity"]) else 0.0
        usage     = str(row.get("UsageType", "Piece")).strip()

        key = (alt, produced, component)
        if usage == "Lot":
            b_lot[key] = qty
        else:
            b_piece[key] = qty

        bom_comp.setdefault(produced, [])
        if component not in bom_comp[produced]:
            bom_comp[produced].append(component)

    return b_piece, b_lot, bom_comp


def _build_bor_params(bor_master: pd.DataFrame) -> tuple[dict, dict, dict]:
    a_bor: dict    = {}
    item_res: dict = {}
    alts: dict     = {}

    if bor_master.empty:
        return a_bor, item_res, alts

    for _, row in bor_master.iterrows():
        alt      = str(row["AlternativeRoute"]).strip()   # AK-ALT1: birebir etiket
        item     = row["ItemCode"]
        resource = row["ResourceCode"]
        rate     = float(row["UsageRate"]) if pd.notna(row.get("UsageRate")) else 0.0

        # AK-BOR1: aynı (alt, item, resource) için çok operasyon → katsayıları TOPLA
        # (üzerine yazma yerine +=). Örn. 4 operasyon 0.5+1.0+0.8+0.2 = 2.5 saat.
        key = (alt, item, resource)
        a_bor[key] = a_bor.get(key, 0.0) + rate

        item_res.setdefault(item, [])
        if resource not in item_res[item]:
            item_res[item].append(resource)

        alts.setdefault(item, [])
        if alt not in alts[item]:
            alts[item].append(alt)

    return a_bor, item_res, alts


def _build_capacity(
    resource_master: pd.DataFrame,
    default_plants: list[str] | None = None,
) -> tuple[dict, dict]:
    """
    cap_reg ve cap_ot sözlüklerini oluştur.

    PlantCode opsiyonel (single-facility):
      - ResourceMaster'da PlantCode varsa → doğrudan kullanılır.
      - Yoksa → default_plants (stock_info / order_info'dan türetilmiş) kullanılır.
    """
    cap_reg: dict = {}
    cap_ot: dict  = {}

    if resource_master.empty:
        return cap_reg, cap_ot

    has_plant = "PlantCode" in resource_master.columns
    has_ot    = "DailyOverTime" in resource_master.columns

    for _, row in resource_master.iterrows():
        resource  = row["ResourceCode"]
        cap_daily = float(row["DailyCapacity"]) if pd.notna(row["DailyCapacity"]) else 0.0
        cap_ot_val = (
            float(row["DailyOverTime"])
            if has_ot and pd.notna(row.get("DailyOverTime"))
            else 0.0
        )

        # Hangi plant'lere bu resource atanacak?
        if has_plant and pd.notna(row.get("PlantCode")):
            plants_for_resource = [row["PlantCode"]]
        elif default_plants:
            plants_for_resource = default_plants
        else:
            logger.warning(
                "ResourceCode='%s': PlantCode yok ve default_plants boş, atlandı.",
                resource,
            )
            continue

        for plant in plants_for_resource:
            key          = (resource, plant)
            cap_reg[key] = cap_daily
            cap_ot[key]  = cap_ot_val

    return cap_reg, cap_ot


def _build_initial_inventory(stock_info: pd.DataFrame, h_start: date) -> dict:
    """
    İlk dönem stok miktarları (I^0).

    v3 — AK-48 nihai mantığı (horizon_start tabanlı):
      StockEntryDate <= horizon_start  → I0'a yaz  (mevcut/geçmiş stok)
      StockEntryDate >  horizon_start  → atla       (gelecek; A'ya gidecek)
      StockEntryDate boşsa             → I0'a yaz (güvenli taraf)

    Aynı (ItemCode, PlantCode) için yalnızca ilk geçerli kayıt yazılır.
    """
    I0: dict  = {}
    seen: set = set()

    if stock_info.empty:
        return I0

    has_entry_date = "StockEntryDate" in stock_info.columns

    for _, row in stock_info.iterrows():
        if has_entry_date:
            entry_date = row.get("StockEntryDate")
            if pd.notna(entry_date):
                entry_date_obj = _to_date(entry_date)
                if entry_date_obj > h_start:
                    logger.debug(
                        "StockInfo (ItemCode=%s, PlantCode=%s): "
                        "StockEntryDate=%s > horizon_start=%s, I0'a yazılmıyor "
                        "(incoming supply A'ya gidecek).",
                        row["ItemCode"], row["PlantCode"], entry_date_obj, h_start,
                    )
                    continue

        key = (row["ItemCode"], row["PlantCode"])
        if key not in seen:
            I0[key] = float(row["Quantity"]) if pd.notna(row["Quantity"]) else 0.0
            seen.add(key)
    return I0


def _build_incoming_supply(
    stock_info: pd.DataFrame,
    h_start: date,
    n_periods: int,
) -> dict:
    """
    v3 — Incoming Supply (A_{i,j,t}) parametresi.

    Gelecek tarihli StockInfo kayıtları (kesinleşmiş satınalmalar):
      StockEntryDate > horizon_start  → A[(item, plant, t)] = Quantity

    StockEntryDate'in karşılık geldiği periyot horizon dışındaysa atlanır
    (model girmemiş demektir).

    Aynı (item, plant, t) için birden fazla kayıt varsa toplanır.
    """
    A: dict = {}

    if stock_info.empty:
        return A
    if "StockEntryDate" not in stock_info.columns:
        return A

    for _, row in stock_info.iterrows():
        entry_date = row.get("StockEntryDate")
        if pd.isna(entry_date):
            continue
        entry_date_obj = _to_date(entry_date)
        if entry_date_obj <= h_start:
            continue   # I0'a yazıldı

        t = _date_to_period(entry_date_obj, h_start)
        if t < 0 or t >= n_periods:
            logger.warning(
                "StockInfo (ItemCode=%s, PlantCode=%s): StockEntryDate=%s "
                "horizon dışında (t=%d), A'ya yazılmıyor.",
                row["ItemCode"], row["PlantCode"], entry_date_obj, t,
            )
            continue

        qty = float(row["Quantity"]) if pd.notna(row.get("Quantity")) else 0.0
        if qty <= 0:
            continue

        key = (row["ItemCode"], row["PlantCode"], t)
        A[key] = A.get(key, 0.0) + qty

    return A


def _build_item_params(item_master: pd.DataFrame) -> tuple[dict, dict, dict, dict, dict, dict, dict, dict]:
    """
    v3 — lt_after parametresi de okuyor (LT_AfterProduction kolonu).
    Verifikasyon 1. tur sonrası — ss_alpha (AK-SS1) da okunur.
    Dönüş sırası: SS, lt_fixed, lt_var, lt_after, moq, maxoq, maxinv, ss_alpha
    """
    SS: dict       = {}
    lt_fixed: dict = {}
    lt_var: dict   = {}
    lt_after: dict = {}   # v3
    moq: dict      = {}
    maxoq: dict    = {}
    maxinv: dict   = {}
    ss_alpha: dict = {}   # AK-SS1 — SS ceza katsayısı α (item-bazlı override)

    if item_master.empty:
        return SS, lt_fixed, lt_var, lt_after, moq, maxoq, maxinv, ss_alpha

    has_alpha = "SafetyStockPenaltyAlpha" in item_master.columns   # AK-SS1

    for _, row in item_master.iterrows():
        item           = row["ItemCode"]
        SS[item]       = float(row["SafetyStockQuantity"])  if pd.notna(row.get("SafetyStockQuantity"))  else 0.0
        lt_fixed[item] = float(row["LeadTimeFixed"])        if pd.notna(row.get("LeadTimeFixed"))        else 0.0
        lt_var[item]   = float(row["LeadTimeVariable"])     if pd.notna(row.get("LeadTimeVariable"))     else 0.0
        lt_after[item] = float(row["LT_AfterProduction"])   if pd.notna(row.get("LT_AfterProduction"))   else 0.0
        moq[item]      = float(row["MinimumOrderQuantity"]) if pd.notna(row.get("MinimumOrderQuantity")) else 0.0
        maxoq[item]    = float(row["MaximumOrderQuantity"]) if pd.notna(row.get("MaximumOrderQuantity")) else 0.0
        maxinv[item]   = float(row["MaximumInventory"])     if pd.notna(row.get("MaximumInventory"))     else 0.0
        # AK-SS1: yalnız girilmişse yaz; yoksa model_data global varsayılana (config) düşer.
        if has_alpha and pd.notna(row.get("SafetyStockPenaltyAlpha")):
            ss_alpha[item] = float(row["SafetyStockPenaltyAlpha"])

    return SS, lt_fixed, lt_var, lt_after, moq, maxoq, maxinv, ss_alpha


def _build_cost_params(cost_info: pd.DataFrame) -> tuple[dict, dict, dict, dict, dict, dict]:
    """
    v2: Eski alan adları → Unit* prefix'li yeni adlar.
      ProductionCost       → UnitRegularProductionCost
      InventoryHoldingCost → UnitInventoryHoldingCost
      BackorderCost        → UnitBackorderCost
      LostSalesCost        → UnitLostSaleCost

    AK-PUR2: UnitPurchasingCost → c_purchase. Yalnızca kolon mevcutsa doldurulur;
    kolon yoksa c_purchase boş bırakılır ki model_data.purchase_cost() c_prod
    bootstrap'ine düşebilsin (geriye dönük uyumluluk).
    """
    c_prod: dict = {}
    c_prod_ot: dict = {}   # AK-COST1 — overtime üretim maliyeti
    c_inv: dict  = {}
    c_bo: dict   = {}
    c_ls: dict   = {}
    c_purchase: dict = {}

    if cost_info.empty:
        return c_prod, c_prod_ot, c_inv, c_bo, c_ls, c_purchase

    has_purchase = "UnitPurchasingCost" in cost_info.columns          # AK-PUR2
    has_ot       = "UnitOvertimeProductionCost" in cost_info.columns  # AK-COST1

    for _, row in cost_info.iterrows():
        key         = (row["ItemCode"], row["PlantCode"])
        c_prod[key] = float(row["UnitRegularProductionCost"]) \
                      if pd.notna(row.get("UnitRegularProductionCost")) else 0.0
        # AK-COST1: OT üretim maliyeti; kolon yoksa VEYA boşsa regular maliyete düşer.
        if has_ot and pd.notna(row.get("UnitOvertimeProductionCost")):
            c_prod_ot[key] = float(row["UnitOvertimeProductionCost"])
        else:
            c_prod_ot[key] = c_prod[key]
        c_inv[key]  = float(row["UnitInventoryHoldingCost"]) \
                      if pd.notna(row.get("UnitInventoryHoldingCost")) else 0.0
        c_bo[key]   = float(row["UnitBackorderCost"]) \
                      if pd.notna(row.get("UnitBackorderCost")) else 0.0
        c_ls[key]   = float(row["UnitLostSaleCost"]) \
                      if pd.notna(row.get("UnitLostSaleCost")) else 0.0
        if has_purchase:   # AK-PUR2 — kolon varsa (0 dahil) yaz
            c_purchase[key] = float(row["UnitPurchasingCost"]) \
                              if pd.notna(row.get("UnitPurchasingCost")) else 0.0

    return c_prod, c_prod_ot, c_inv, c_bo, c_ls, c_purchase


def _build_demand(
    order_info: pd.DataFrame,
    h_start: date,
    n_periods: int,
) -> tuple[dict, dict, dict, dict, dict, dict, dict, dict]:
    """
    v2: OrderQuantity → OpenQuantity (modele açık miktar girer).
    Verifikasyon 1. tur sonrası: sipariş-bazlı opsiyonel override'lar da okunur
    (AK-Z6: c_bo_order/c_ls_order, KV-6: grace_order, AK-Z5: prio_order) — yalnız
    girilmiş değerler döner; yoksa downstream (model_data) global'e/varsayılana düşer.
    Dönüş: d, order_item, order_plant, order_due_t, c_bo_order, c_ls_order,
           grace_order, prio_order
    """
    d: dict           = {}
    order_item: dict  = {}
    order_plant: dict = {}
    order_due_t: dict = {}
    c_bo_order: dict  = {}   # AK-Z6 — sipariş-bazlı backorder maliyeti
    c_ls_order: dict  = {}   # AK-Z6 — sipariş-bazlı lost-sale maliyeti
    grace_order: dict = {}   # KV-6  — sipariş-bazlı backorder grace
    prio_order: dict  = {}   # AK-Z5 — sipariş-bazlı öncelik skoru

    if order_info.empty:
        return (d, order_item, order_plant, order_due_t,
                c_bo_order, c_ls_order, grace_order, prio_order)

    has_bo    = "UnitBackorderCost" in order_info.columns      # AK-Z6
    has_ls    = "UnitLostSaleCost" in order_info.columns       # AK-Z6
    has_grace = "BackorderGracePeriods" in order_info.columns  # KV-6
    has_prio  = "OrderPriorityScore" in order_info.columns     # AK-Z5

    for _, row in order_info.iterrows():
        order_no = row["OrderNo"]
        item     = row["ItemCode"]
        plant    = row["PlantCode"]
        qty      = float(row["OpenQuantity"]) if pd.notna(row.get("OpenQuantity")) else 0.0

        due_date = row["RequestedDueDate"]
        if pd.isna(due_date):
            logger.warning("OrderNo=%s: RequestedDueDate boş, son periyoda atandı.", order_no)
            t = n_periods - 1
        else:
            due_date = _to_date(due_date)
            t = _date_to_period(due_date, h_start)
            t = _clamp_period(t, n_periods)

        order_item[order_no]  = item
        order_plant[order_no] = plant
        order_due_t[order_no] = t
        d[(order_no, t)]      = qty

        # AK-Z6/Z5/KV-6 — sipariş-bazlı opsiyonel override'lar (yalnız girilmişse)
        if has_bo and pd.notna(row.get("UnitBackorderCost")):
            c_bo_order[order_no] = float(row["UnitBackorderCost"])
        if has_ls and pd.notna(row.get("UnitLostSaleCost")):
            c_ls_order[order_no] = float(row["UnitLostSaleCost"])
        if has_grace and pd.notna(row.get("BackorderGracePeriods")):
            grace_order[order_no] = float(row["BackorderGracePeriods"])
        if has_prio and pd.notna(row.get("OrderPriorityScore")):
            prio_order[order_no] = float(row["OrderPriorityScore"])

    return (d, order_item, order_plant, order_due_t,
            c_bo_order, c_ls_order, grace_order, prio_order)


# ---------------------------------------------------------------------------
# Plants listesi türetme
# ---------------------------------------------------------------------------

def _derive_plants(raw: RawData) -> list[str]:
    """
    Tüm kaynaklardan plant listesini türet.
    Öncelik: ResourceMaster.PlantCode → StockInfo.PlantCode → OrderInfo.PlantCode
    """
    plants: list[str] = []
    seen: set = set()

    def _add(series):
        for val in series.dropna().unique():
            if val not in seen:
                plants.append(val)
                seen.add(val)

    if not raw.resource_master.empty and "PlantCode" in raw.resource_master.columns:
        _add(raw.resource_master["PlantCode"])

    if not raw.stock_info.empty and "PlantCode" in raw.stock_info.columns:
        _add(raw.stock_info["PlantCode"])

    if not raw.order_info.empty and "PlantCode" in raw.order_info.columns:
        _add(raw.order_info["PlantCode"])

    return plants


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def transform(
    raw: RawData,
    cfg: Optional[TransformerConfig] = None,
) -> TransformedData:
    """
    Doğrulanmış RawData → TransformedData.

    Parameters
    ----------
    raw : RawData
    cfg : TransformerConfig | None

    Returns
    -------
    TransformedData
    """
    if cfg is None:
        cfg = TransformerConfig()

    h_start, h_end = _resolve_horizon(raw, cfg)
    periods, period_dates = _build_periods(h_start, h_end)
    n_periods = len(periods)
    logger.info("Horizon: %s → %s (%d periyot)", h_start, h_end, n_periods)

    items, items_fg, items_sfg, items_rm = _build_item_sets(raw.item_master)

    # Plants: tüm kaynaklardan türet
    plants = _derive_plants(raw)

    resources = raw.resource_master["ResourceCode"].dropna().unique().tolist() \
                if not raw.resource_master.empty else []
    orders    = raw.order_info["OrderNo"].dropna().unique().tolist() \
                if not raw.order_info.empty else []

    b_piece, b_lot, bom_components         = _build_bom_params(raw.bom_master)
    a_bor, item_resources, alternatives    = _build_bor_params(raw.bor_master)
    cap_reg, cap_ot                        = _build_capacity(raw.resource_master, default_plants=plants)
    I0                                     = _build_initial_inventory(raw.stock_info, h_start)
    A                                      = _build_incoming_supply(raw.stock_info, h_start, n_periods)
    SS, lt_fixed, lt_var, lt_after, moq, maxoq, maxinv, ss_alpha = _build_item_params(raw.item_master)
    c_prod, c_prod_ot, c_inv, c_bo, c_ls, c_purchase = _build_cost_params(raw.cost_info)
    (d, order_item, order_plant, order_due_t,
     c_bo_order, c_ls_order, grace_order, prio_order) = _build_demand(
        raw.order_info, h_start, n_periods
    )

    logger.info(
        "Transform tamamlandı: %d item, %d plant, %d resource, %d order, %d period",
        len(items), len(plants), len(resources), len(orders), n_periods,
    )

    return TransformedData(
        items=items, plants=plants, resources=resources,
        orders=orders, periods=periods, period_dates=period_dates,
        items_fg=items_fg, items_sfg=items_sfg, items_rm=items_rm,
        bom_components=bom_components, item_resources=item_resources,
        alternatives=alternatives,
        order_item=order_item, order_plant=order_plant, order_due_t=order_due_t,
        b_piece=b_piece, b_lot=b_lot, a_bor=a_bor,
        cap_reg=cap_reg, cap_ot=cap_ot,
        I0=I0, A=A, SS=SS, d=d,
        lt_fixed=lt_fixed, lt_var=lt_var, lt_after=lt_after,
        moq=moq, maxoq=maxoq, maxinv=maxinv,
        c_prod=c_prod, c_inv=c_inv, c_bo=c_bo, c_ls=c_ls, c_purchase=c_purchase,
        c_prod_ot=c_prod_ot, ss_alpha=ss_alpha,
        c_bo_order=c_bo_order, c_ls_order=c_ls_order,
        grace_order=grace_order, prio_order=prio_order,
        horizon_start=h_start, horizon_end=h_end, n_periods=n_periods,
    )
