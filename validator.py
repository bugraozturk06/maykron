"""
src/data/validator.py
=====================
Tablolar arası iş kuralı kontrolleri — RawData üzerinde koşar.

v2 güncellemeleri:
  - COVERAGE_BOR: WARNING → ERROR (A-08)
  - Yeni: FK_ORDER_CUSTOMER (CustomerName → CustomerMaster)
  - Yeni: OPERATION_NO_CONSISTENCY (BOM ↔ BOR cross-check, WARNING)
  - Yeni: USAGE_TYPE_BOM / USAGE_TYPE_BOR (Piece/Lot dışı WARNING)
  - Yeni: LOST_SALES_GEQ_BACKORDER (CostInfo satır bazlı WARNING)
  - Yeni: COST_RM_FG (RM PurchasingCost > 0, FG ProductionCost > 0, WARNING)
  - Yeni: ORDER_DUE_DATE_PAST (RequestedDueDate geçmişte, WARNING)
  - Yeni: EXPIRY_DATE_PAST (ExpiryDate geçmişte, ERROR)
  - AK-45: BOM Cycle Detection → Açık Konu, henüz implementasyonda yok.
  - AK-48: StockEntryDate gelecek tarih → transformer'da yorumlanacak.

Verifikasyon 1. tur sonrası eklenen kontroller:
  - AK-ALT1: ALT_LABEL_CONSISTENCY (BOM↔BOR alternatif adı kümeleri birebir
    örtüşmeli, ERROR) ve ALT_LABEL_NEAR_DUPLICATE (ürün içinde yalnızca
    boşluk/harf farkıyla ayrışan alternatif adları, ERROR — katı). Esnek-ama-
    tutarlı etiket yaklaşımının (KV-9) sert kuralı.
  - AK-Z6v: ORDER_COST_SCALE (sipariş-bazlı Unit*Cost, CostInfo global değerinden
    100×'ten fazla saparsa olası birim/ölçek karışıklığı, WARNING) ve
    ORDER_LOST_SALES_GEQ_BACKORDER (sipariş düzeyi LS ≥ BO, WARNING).

Kapsam DIŞI (→ schemas.py):
  - Tek satır içi kısıtlar (tip, negatif değer, vb.)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

import pandas as pd

from src.io.excel_reader import RawData


# ---------------------------------------------------------------------------
# ValidationIssue
# ---------------------------------------------------------------------------

@dataclass
class ValidationIssue:
    severity: Literal["ERROR", "WARNING"]
    check:    str
    message:  str

    def __str__(self) -> str:
        return f"[{self.severity}] {self.check}: {self.message}"


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def _col_set(df: pd.DataFrame, col: str) -> set:
    """DataFrame kolonunu NaN'siz kümeye çevir."""
    if df.empty or col not in df.columns:
        return set()
    return set(df[col].dropna().unique())


def _today() -> date:
    return date.today()


# ---------------------------------------------------------------------------
# Mevcut kontroller (güncellenmiş)
# ---------------------------------------------------------------------------

def _check_fk_bom(raw: RawData) -> list[ValidationIssue]:
    """BOMMaster: ItemCode ve ProducedItemCode → ItemMaster'da olmalı."""
    issues: list[ValidationIssue] = []
    if raw.bom_master.empty or raw.item_master.empty:
        return issues
    valid_items = _col_set(raw.item_master, "ItemCode")
    for col in ("ProducedItemCode", "ItemCode"):
        for code in sorted(_col_set(raw.bom_master, col) - valid_items):
            issues.append(ValidationIssue(
                severity="ERROR", check="FK_BOM_ITEM",
                message=f"BOMMaster.{col}='{code}' → ItemMaster'da bulunamadı.",
            ))
    return issues


def _check_fk_bor_item(raw: RawData) -> list[ValidationIssue]:
    """BORMaster: ItemCode → ItemMaster'da olmalı."""
    issues: list[ValidationIssue] = []
    if raw.bor_master.empty or raw.item_master.empty:
        return issues
    valid_items = _col_set(raw.item_master, "ItemCode")
    for code in sorted(_col_set(raw.bor_master, "ItemCode") - valid_items):
        issues.append(ValidationIssue(
            severity="ERROR", check="FK_BOR_ITEM",
            message=f"BORMaster.ItemCode='{code}' → ItemMaster'da bulunamadı.",
        ))
    return issues


def _check_fk_bor_resource(raw: RawData) -> list[ValidationIssue]:
    """BORMaster: ResourceCode → ResourceMaster'da olmalı."""
    issues: list[ValidationIssue] = []
    if raw.bor_master.empty or raw.resource_master.empty:
        return issues
    valid_res = _col_set(raw.resource_master, "ResourceCode")
    for code in sorted(_col_set(raw.bor_master, "ResourceCode") - valid_res):
        issues.append(ValidationIssue(
            severity="ERROR", check="FK_BOR_RESOURCE",
            message=f"BORMaster.ResourceCode='{code}' → ResourceMaster'da bulunamadı.",
        ))
    return issues


def _check_fk_stock(raw: RawData) -> list[ValidationIssue]:
    """StockInfo: ItemCode → ItemMaster'da olmalı."""
    issues: list[ValidationIssue] = []
    if raw.stock_info.empty or raw.item_master.empty:
        return issues
    valid_items = _col_set(raw.item_master, "ItemCode")
    for code in sorted(_col_set(raw.stock_info, "ItemCode") - valid_items):
        issues.append(ValidationIssue(
            severity="ERROR", check="FK_STOCK_ITEM",
            message=f"StockInfo.ItemCode='{code}' → ItemMaster'da bulunamadı.",
        ))
    return issues


def _check_fk_order(raw: RawData) -> list[ValidationIssue]:
    """OrderInfo: ItemCode → ItemMaster'da olmalı."""
    issues: list[ValidationIssue] = []
    if raw.order_info.empty or raw.item_master.empty:
        return issues
    valid_items = _col_set(raw.item_master, "ItemCode")
    for code in sorted(_col_set(raw.order_info, "ItemCode") - valid_items):
        issues.append(ValidationIssue(
            severity="ERROR", check="FK_ORDER_ITEM",
            message=f"OrderInfo.ItemCode='{code}' → ItemMaster'da bulunamadı.",
        ))
    return issues


def _check_fk_cost(raw: RawData) -> list[ValidationIssue]:
    """CostInfo: ItemCode → ItemMaster'da olmalı."""
    issues: list[ValidationIssue] = []
    if raw.cost_info.empty or raw.item_master.empty:
        return issues
    valid_items = _col_set(raw.item_master, "ItemCode")
    for code in sorted(_col_set(raw.cost_info, "ItemCode") - valid_items):
        issues.append(ValidationIssue(
            severity="ERROR", check="FK_COST_ITEM",
            message=f"CostInfo.ItemCode='{code}' → ItemMaster'da bulunamadı.",
        ))
    return issues


def _check_fk_order_customer(raw: RawData) -> list[ValidationIssue]:
    """
    OrderInfo: CustomerName → CustomerMaster'da olmalı.
    CustomerMaster boşsa kontrol atlanır (henüz doldurulmamış olabilir).
    """
    issues: list[ValidationIssue] = []
    if raw.order_info.empty or raw.customer_master.empty:
        return issues
    valid_customers = _col_set(raw.customer_master, "CustomerName")
    for name in sorted(_col_set(raw.order_info, "CustomerName") - valid_customers):
        issues.append(ValidationIssue(
            severity="ERROR", check="FK_ORDER_CUSTOMER",
            message=f"OrderInfo.CustomerName='{name}' → CustomerMaster'da bulunamadı.",
        ))
    return issues


def _check_fk_plant_consistency(raw: RawData) -> list[ValidationIssue]:
    """
    StockInfo ↔ ResourceMaster PlantCode tutarlılığı.
    ResourceMaster.PlantCode opsiyonel (v2 single-facility) — kolon yoksa atla.
    """
    issues: list[ValidationIssue] = []
    stock_plants    = _col_set(raw.stock_info,      "PlantCode")
    resource_plants = _col_set(raw.resource_master, "PlantCode")

    # Single-facility durumunda ResourceMaster.PlantCode olmayabilir
    if not stock_plants or not resource_plants:
        return issues

    for p in sorted(stock_plants - resource_plants):
        issues.append(ValidationIssue(
            severity="WARNING", check="PLANT_CONSISTENCY",
            message=f"PlantCode='{p}' StockInfo'da var ama ResourceMaster'da yok.",
        ))
    for p in sorted(resource_plants - stock_plants):
        issues.append(ValidationIssue(
            severity="WARNING", check="PLANT_CONSISTENCY",
            message=f"PlantCode='{p}' ResourceMaster'da var ama StockInfo'da yok.",
        ))
    return issues


def _check_bom_coverage(raw: RawData) -> list[ValidationIssue]:
    """Sipariş olan her FG item için BOMMaster'da kayıt olmalı (ERROR)."""
    issues: list[ValidationIssue] = []
    if raw.order_info.empty or raw.item_master.empty:
        return issues
    fg_items       = set(raw.item_master.loc[raw.item_master["ItemType"] == "FG", "ItemCode"].dropna())
    ordered_items  = _col_set(raw.order_info, "ItemCode")
    produced_items = _col_set(raw.bom_master, "ProducedItemCode")
    for code in sorted((ordered_items & fg_items) - produced_items):
        issues.append(ValidationIssue(
            severity="ERROR", check="COVERAGE_BOM",
            message=f"ItemCode='{code}' (FG) siparişi var ama BOMMaster'da BOM kaydı yok.",
        ))
    return issues


def _check_bor_coverage(raw: RawData) -> list[ValidationIssue]:
    """
    BOMMaster'da üretilen her item için BORMaster'da kaynak tüketimi olmalı.
    A-08: WARNING → ERROR'a yükseltildi.
    """
    issues: list[ValidationIssue] = []
    if raw.bom_master.empty:
        return issues
    produced_items = _col_set(raw.bom_master, "ProducedItemCode")
    bor_items      = _col_set(raw.bor_master, "ItemCode")
    for code in sorted(produced_items - bor_items):
        issues.append(ValidationIssue(
            severity="ERROR", check="COVERAGE_BOR",
            message=(
                f"ItemCode='{code}' BOMMaster'da üretilen item olarak var "
                f"ama BORMaster'da kaynak tüketimi tanımlı değil."
            ),
        ))
    return issues


def _check_cost_coverage(raw: RawData) -> list[ValidationIssue]:
    """Sipariş olan her item için CostInfo'da kayıt olmalı."""
    issues: list[ValidationIssue] = []
    if raw.order_info.empty or raw.cost_info.empty:
        return issues
    ordered_items = _col_set(raw.order_info, "ItemCode")
    costed_items  = _col_set(raw.cost_info,  "ItemCode")
    for code in sorted(ordered_items - costed_items):
        issues.append(ValidationIssue(
            severity="ERROR", check="COVERAGE_COST",
            message=f"ItemCode='{code}' siparişi var ama CostInfo'da maliyet kaydı yok.",
        ))
    return issues


def _check_duplicate_cost(raw: RawData) -> list[ValidationIssue]:
    """CostInfo: (ItemCode, PlantCode) duplicate olmamalı."""
    issues: list[ValidationIssue] = []
    if raw.cost_info.empty:
        return issues
    dupes = raw.cost_info[raw.cost_info.duplicated(subset=["ItemCode", "PlantCode"], keep=False)]
    for key, _ in dupes.groupby(["ItemCode", "PlantCode"]):
        issues.append(ValidationIssue(
            severity="ERROR", check="DUPLICATE_COST",
            message=f"CostInfo'da ('{key[0]}', '{key[1]}') kombinasyonu birden fazla kez var.",
        ))
    return issues


def _check_duplicate_stock(raw: RawData) -> list[ValidationIssue]:
    """StockInfo: (ItemCode, PlantCode) duplicate → WARNING (ilk kayıt kullanılır)."""
    issues: list[ValidationIssue] = []
    if raw.stock_info.empty:
        return issues
    dupes = raw.stock_info[raw.stock_info.duplicated(subset=["ItemCode", "PlantCode"], keep=False)]
    for key, _ in dupes.groupby(["ItemCode", "PlantCode"]):
        issues.append(ValidationIssue(
            severity="WARNING", check="DUPLICATE_STOCK",
            message=f"StockInfo'da ('{key[0]}', '{key[1]}') kombinasyonu birden fazla kez var. İlk kayıt kullanılacak.",
        ))
    return issues


def _check_duplicate_order(raw: RawData) -> list[ValidationIssue]:
    """OrderInfo: aynı OrderNo birden fazla kez geçmemeli."""
    issues: list[ValidationIssue] = []
    if raw.order_info.empty:
        return issues
    dupes = raw.order_info[raw.order_info.duplicated(subset=["OrderNo"], keep=False)]
    for order_no in sorted(dupes["OrderNo"].unique()):
        issues.append(ValidationIssue(
            severity="ERROR", check="DUPLICATE_ORDER",
            message=f"OrderInfo'da OrderNo='{order_no}' birden fazla kez var.",
        ))
    return issues


# ---------------------------------------------------------------------------
# Yeni kontroller (v2)
# ---------------------------------------------------------------------------

def _check_usage_type_bom(raw: RawData) -> list[ValidationIssue]:
    """
    BOMMaster.UsageType: 'Piece' veya 'Lot' beklenir.
    Farklı değer → WARNING (süreç devam eder).
    """
    issues: list[ValidationIssue] = []
    if raw.bom_master.empty or "UsageType" not in raw.bom_master.columns:
        return issues
    valid = {"Piece", "Lot"}
    for _, row in raw.bom_master.iterrows():
        val = str(row.get("UsageType", "")).strip()
        if val and val not in valid:
            issues.append(ValidationIssue(
                severity="WARNING", check="USAGE_TYPE_BOM",
                message=(
                    f"BOMMaster.UsageType='{val}' (ProducedItemCode='{row.get('ProducedItemCode')}', "
                    f"ItemCode='{row.get('ItemCode')}'): 'Piece' veya 'Lot' bekleniyor."
                ),
            ))
    return issues



def _check_operation_no_consistency(raw: RawData) -> list[ValidationIssue]:
    """
    SORU-9: BOMMaster ve BORMaster arasında OperationNo tutarlılığı.
    Bir item için BOM'daki OperationNo'lar BOR'da da bulunmalı (WARNING).
    """
    issues: list[ValidationIssue] = []
    if (raw.bom_master.empty or raw.bor_master.empty
            or "OperationNo" not in raw.bom_master.columns
            or "OperationNo" not in raw.bor_master.columns):
        return issues

    # item bazında BOM ve BOR OperationNo kümelerini karşılaştır
    bom_ops = (
        raw.bom_master.groupby("ProducedItemCode")["OperationNo"]
        .apply(lambda s: set(s.dropna().astype(int)))
        .to_dict()
    )
    bor_ops = (
        raw.bor_master.groupby("ItemCode")["OperationNo"]
        .apply(lambda s: set(s.dropna().astype(int)))
        .to_dict()
    )

    for item, bom_op_set in bom_ops.items():
        bor_op_set = bor_ops.get(item, set())
        missing_in_bor = bom_op_set - bor_op_set
        for op_no in sorted(missing_in_bor):
            issues.append(ValidationIssue(
                severity="WARNING", check="OPERATION_NO_CONSISTENCY",
                message=(
                    f"ItemCode='{item}': BOMMaster'da OperationNo={op_no} var "
                    f"ama BORMaster'da bu operasyon tanımlı değil."
                ),
            ))
    return issues


def _check_lost_sales_geq_backorder(raw: RawData) -> list[ValidationIssue]:
    """
    CostInfo: UnitLostSaleCost ≥ UnitBackorderCost olmalı.
    Aksi halde model hiç backorder kullanmaz, direkt kaybeder.
    WARNING — kullanıcıyı uyarır ama süreç devam eder.
    """
    issues: list[ValidationIssue] = []
    if raw.cost_info.empty:
        return issues
    ls_col = "UnitLostSaleCost"
    bo_col = "UnitBackorderCost"
    if ls_col not in raw.cost_info.columns or bo_col not in raw.cost_info.columns:
        return issues

    for _, row in raw.cost_info.iterrows():
        ls = row.get(ls_col)
        bo = row.get(bo_col)
        try:
            if float(ls) < float(bo):
                issues.append(ValidationIssue(
                    severity="WARNING", check="LOST_SALES_GEQ_BACKORDER",
                    message=(
                        f"CostInfo (ItemCode='{row.get('ItemCode')}', "
                        f"PlantCode='{row.get('PlantCode')}'): "
                        f"UnitLostSaleCost ({ls}) < UnitBackorderCost ({bo}). "
                        "Model tüm talebi backorder yerine lost sales olarak işleyebilir."
                    ),
                ))
        except (TypeError, ValueError):
            pass  # NaN veya dönüştürülemeyen değerler schemas zaten yakalar
    return issues


def _check_cost_rm_fg(raw: RawData) -> list[ValidationIssue]:
    """
    A-47: Maliyet anlamlılık kontrolü (WARNING):
      - RM item'ları: UnitPurchasingCost > 0 beklenir
      - FG/SFG item'ları: UnitRegularProductionCost > 0 beklenir
    """
    issues: list[ValidationIssue] = []
    if raw.cost_info.empty or raw.item_master.empty:
        return issues

    item_types = dict(zip(
        raw.item_master["ItemCode"].dropna(),
        raw.item_master["ItemType"].dropna()
    ))

    for _, row in raw.cost_info.iterrows():
        item   = row.get("ItemCode", "")
        itype  = item_types.get(item, "")

        if itype == "RM":
            val = row.get("UnitPurchasingCost")
            try:
                if float(val) <= 0:
                    issues.append(ValidationIssue(
                        severity="WARNING", check="COST_RM_FG",
                        message=(
                            f"CostInfo ItemCode='{item}' (RM): "
                            f"UnitPurchasingCost={val} → 0 veya negatif. "
                            "RM için satın alma maliyeti bekleniyor."
                        ),
                    ))
            except (TypeError, ValueError):
                pass

        elif itype in ("FG", "SFG"):
            val = row.get("UnitRegularProductionCost")
            try:
                if float(val) <= 0:
                    issues.append(ValidationIssue(
                        severity="WARNING", check="COST_RM_FG",
                        message=(
                            f"CostInfo ItemCode='{item}' ({itype}): "
                            f"UnitRegularProductionCost={val} → 0 veya negatif. "
                            "FG/SFG için üretim maliyeti bekleniyor."
                        ),
                    ))
            except (TypeError, ValueError):
                pass

    return issues


def _check_order_due_date_past(raw: RawData) -> list[ValidationIssue]:
    """
    OrderInfo: RequestedDueDate geçmişte ise WARNING.
    Süreç devam eder — geçmiş tarihli siparişler sistem içinde işlenebilir.
    """
    issues: list[ValidationIssue] = []
    if raw.order_info.empty or "RequestedDueDate" not in raw.order_info.columns:
        return issues

    today = pd.Timestamp(_today())
    for _, row in raw.order_info.iterrows():
        due = row.get("RequestedDueDate")
        if pd.isna(due):
            continue
        if pd.Timestamp(due) < today:
            issues.append(ValidationIssue(
                severity="WARNING", check="ORDER_DUE_DATE_PAST",
                message=(
                    f"OrderNo='{row.get('OrderNo')}': "
                    f"RequestedDueDate={due.date() if hasattr(due, 'date') else due} "
                    "geçmişte. Sipariş hâlâ sisteme alınacak."
                ),
            ))
    return issues


def _check_expiry_date_past(raw: RawData) -> list[ValidationIssue]:
    """
    StockInfo: ExpiryDate geçmişte ise ERROR (raf ömrü dolmuş stok).
    Sadece ExpiryDate dolu olan satırlar kontrol edilir.
    """
    issues: list[ValidationIssue] = []
    if raw.stock_info.empty or "ExpiryDate" not in raw.stock_info.columns:
        return issues

    today = pd.Timestamp(_today())
    for _, row in raw.stock_info.iterrows():
        exp = row.get("ExpiryDate")
        if pd.isna(exp):
            continue
        if pd.Timestamp(exp) < today:
            issues.append(ValidationIssue(
                severity="ERROR", check="EXPIRY_DATE_PAST",
                message=(
                    f"StockInfo (ItemCode='{row.get('ItemCode')}', "
                    f"PlantCode='{row.get('PlantCode')}'): "
                    f"ExpiryDate={exp.date() if hasattr(exp, 'date') else exp} "
                    "geçmişte. Bu stok kullanılamaz."
                ),
            ))
    return issues


# ---------------------------------------------------------------------------
# Verifikasyon 1. tur sonrası — yeni kontroller (AK-ALT1, AK-Z6v)
# ---------------------------------------------------------------------------

def _check_alt_label_consistency(raw: RawData) -> list[ValidationIssue]:
    """
    AK-ALT1: Üretilen her ürün için BOM (AlternativeBOM) ve BOR (AlternativeRoute)
    alternatif adı kümeleri BİREBİR örtüşmeli. Eşleşmeyen alternatif → ERROR:
      - BOM'da olup BOR'da yok → ürün kaynaksız (bedava kapasite) üretilebilir.
      - BOR'da olup BOM'da yok → ürün malzemesiz üretilebilir.
    Esnek-ama-tutarlı etiket yaklaşımının (KV-9) sert kuralı.
    """
    issues: list[ValidationIssue] = []
    bom, bor = raw.bom_master, raw.bor_master
    if (bom.empty or bor.empty
            or "ProducedItemCode" not in bom.columns or "AlternativeBOM" not in bom.columns
            or "ItemCode" not in bor.columns or "AlternativeRoute" not in bor.columns):
        return issues

    bom_alts = (bom.groupby("ProducedItemCode")["AlternativeBOM"]
                .apply(lambda s: set(s.dropna())).to_dict())
    bor_alts = (bor.groupby("ItemCode")["AlternativeRoute"]
                .apply(lambda s: set(s.dropna())).to_dict())

    # Yalnızca hem BOM hem BOR'da görünen (üretilen) ürünleri karşılaştır.
    # Tamamen eksik BOM/BOR coverage ayrı kontrollerin (BOM/BOR_COVERAGE) işidir.
    for item in sorted(set(bom_alts) & set(bor_alts)):
        only_bom = bom_alts[item] - bor_alts[item]
        only_bor = bor_alts[item] - bom_alts[item]
        if only_bom:
            issues.append(ValidationIssue(
                severity="ERROR", check="ALT_LABEL_CONSISTENCY",
                message=(
                    f"ItemCode='{item}': BOM'da tanımlı alternatif(ler) "
                    f"{sorted(only_bom)} BORMaster'da yok — kaynaksız üretim riski. "
                    "BOM ve BOR alternatif adları birebir aynı olmalı."
                ),
            ))
        if only_bor:
            issues.append(ValidationIssue(
                severity="ERROR", check="ALT_LABEL_CONSISTENCY",
                message=(
                    f"ItemCode='{item}': BOR'da tanımlı alternatif(ler) "
                    f"{sorted(only_bor)} BOMMaster'da yok — malzemesiz üretim riski. "
                    "BOM ve BOR alternatif adları birebir aynı olmalı."
                ),
            ))
    return issues


def _norm_alt_label(label: str) -> str:
    """Alternatif adını sadece karşılaştırma amacıyla normalize et (boşluk + harf)."""
    return "".join(str(label).split()).casefold()


def _check_alt_label_near_duplicate(raw: RawData) -> list[ValidationIssue]:
    """
    AK-ALT1 (ürün-içi benzersizlik): Bir ürün içinde alternatif adları yalnızca
    boşluk/büyük-küçük harf farkıyla ayrışıyorsa (ör. 'Alternative1' vs
    'alternative 1'), bunlar birebir-etiket yaklaşımında AYRI alternatif sayılır
    ve sessiz hataya yol açar → ERROR (katı kural; model bütünlüğü için yükleme
    durdurulur). Tek bir tutarlı ad kullanılmalıdır (KV-9).
    """
    issues: list[ValidationIssue] = []
    bom, bor = raw.bom_master, raw.bor_master

    labels: dict[str, set] = {}
    if not bom.empty and {"ProducedItemCode", "AlternativeBOM"} <= set(bom.columns):
        for item, grp in bom.groupby("ProducedItemCode")["AlternativeBOM"]:
            labels.setdefault(item, set()).update(grp.dropna())
    if not bor.empty and {"ItemCode", "AlternativeRoute"} <= set(bor.columns):
        for item, grp in bor.groupby("ItemCode")["AlternativeRoute"]:
            labels.setdefault(item, set()).update(grp.dropna())

    for item in sorted(labels):
        groups: dict[str, set] = {}
        for raw_label in labels[item]:
            groups.setdefault(_norm_alt_label(raw_label), set()).add(raw_label)
        for _, variants in groups.items():
            if len(variants) > 1:
                issues.append(ValidationIssue(
                    severity="ERROR", check="ALT_LABEL_NEAR_DUPLICATE",
                    message=(
                        f"ItemCode='{item}': Yalnızca boşluk/harf farkıyla ayrışan "
                        f"alternatif adları {sorted(variants)} ayrı alternatif sayılır. "
                        "Tek bir tutarlı ad kullanın."
                    ),
                ))
    return issues


# AK-Z6v: sipariş-bazlı maliyet, global değerden bu kat sapınca uyarılır.
_ORDER_COST_SCALE_FACTOR = 100.0


def _check_order_cost_scale(raw: RawData) -> list[ValidationIssue]:
    """
    AK-Z6v: Siparişte girilen UnitBackorderCost / UnitLostSaleCost, aynı
    (ItemCode, PlantCode) için CostInfo'daki global değerle aynı birim/ölçekte
    olmalı. Oran 100×'ten fazla saparsa olası birim/ölçek karışıklığı → WARNING
    (aksi halde beklenmedik öncelik sıralaması). Sipariş maliyetleri opsiyonel
    olduğundan yalnızca girilmiş (NaN olmayan) değerlere uygulanır.
    """
    issues: list[ValidationIssue] = []
    order, cost = raw.order_info, raw.cost_info
    if order.empty or cost.empty:
        return issues

    def _global_map(col: str) -> dict:
        m: dict = {}
        if col not in cost.columns:
            return m
        for _, r in cost.iterrows():
            try:
                m[(r.get("ItemCode"), r.get("PlantCode"))] = float(r.get(col))
            except (TypeError, ValueError):
                pass
        return m

    for col in ("UnitBackorderCost", "UnitLostSaleCost"):
        if col not in order.columns:
            continue
        gmap = _global_map(col)
        for _, r in order.iterrows():
            try:
                ov = float(r.get(col))
            except (TypeError, ValueError):
                continue  # girilmemiş/NaN → atla (opsiyonel)
            gv = gmap.get((r.get("ItemCode"), r.get("PlantCode")))
            if gv is None or gv <= 0 or ov <= 0:
                continue
            factor = max(ov / gv, gv / ov)
            if factor > _ORDER_COST_SCALE_FACTOR:
                issues.append(ValidationIssue(
                    severity="WARNING", check="ORDER_COST_SCALE",
                    message=(
                        f"OrderNo='{r.get('OrderNo')}': {col}={ov} ile CostInfo global "
                        f"değeri ({gv}) arasında ~{factor:.0f}× sapma var — olası "
                        "birim/ölçek karışıklığı."
                    ),
                ))
    return issues


def _check_order_lost_sales_geq_backorder(raw: RawData) -> list[ValidationIssue]:
    """
    AK-Z6v eşlik kontrolü: Bir siparişte HEM UnitLostSaleCost HEM UnitBackorderCost
    girilmişse, UnitLostSaleCost ≥ UnitBackorderCost olmalı (CostInfo'daki
    LOST_SALES_GEQ_BACKORDER kuralının sipariş düzeyi karşılığı). Aksi halde model
    o siparişi backorder yerine doğrudan kaybedebilir → WARNING.
    """
    issues: list[ValidationIssue] = []
    order = raw.order_info
    if order.empty or not ({"UnitLostSaleCost", "UnitBackorderCost"} <= set(order.columns)):
        return issues

    for _, r in order.iterrows():
        try:
            ls = float(r.get("UnitLostSaleCost"))
            bo = float(r.get("UnitBackorderCost"))
        except (TypeError, ValueError):
            continue  # biri girilmemişse atla (opsiyonel)
        if ls < bo:
            issues.append(ValidationIssue(
                severity="WARNING", check="ORDER_LOST_SALES_GEQ_BACKORDER",
                message=(
                    f"OrderNo='{r.get('OrderNo')}': UnitLostSaleCost ({ls}) < "
                    f"UnitBackorderCost ({bo}). Model bu siparişi backorder yerine "
                    "doğrudan lost sales olarak işleyebilir."
                ),
            ))
    return issues


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_ALL_CHECKS = [
    # FK kontrolleri
    _check_fk_bom,
    _check_fk_bor_item,
    _check_fk_bor_resource,
    _check_fk_stock,
    _check_fk_order,
    _check_fk_cost,
    _check_fk_order_customer,
    # Tutarlılık
    _check_fk_plant_consistency,
    _check_operation_no_consistency,
    # Coverage
    _check_bom_coverage,
    _check_bor_coverage,
    _check_cost_coverage,
    # UsageType uyarıları
    _check_usage_type_bom,
    # Alternatif adı tutarlılığı (AK-ALT1)
    _check_alt_label_consistency,
    _check_alt_label_near_duplicate,
    # Maliyet kuralları
    _check_lost_sales_geq_backorder,
    _check_cost_rm_fg,
    # Sipariş-bazlı maliyet tutarlılığı (AK-Z6v)
    _check_order_cost_scale,
    _check_order_lost_sales_geq_backorder,
    # Tarih kontrolleri
    _check_order_due_date_past,
    _check_expiry_date_past,
    # Duplicate kontrolleri
    _check_duplicate_cost,
    _check_duplicate_stock,
    _check_duplicate_order,
]


def validate_raw_data(raw: RawData) -> list[ValidationIssue]:
    """
    RawData üzerinde tüm iş kuralı kontrollerini koştur.

    Returns
    -------
    list[ValidationIssue]
        Boş liste → veri geçerli.
        ERROR içeriyorsa model kurulmamalı.
        WARNING içeriyorsa kullanıcı bilgilendirilmeli.
    """
    issues: list[ValidationIssue] = []
    for check_fn in _ALL_CHECKS:
        issues.extend(check_fn(raw))
    return issues


def has_errors(issues: list[ValidationIssue]) -> bool:
    return any(i.severity == "ERROR" for i in issues)


def format_report(issues: list[ValidationIssue]) -> str:
    if not issues:
        return "=== Validation Report ===\nTüm kontroller geçti. Sorun bulunamadı."
    errors   = [i for i in issues if i.severity == "ERROR"]
    warnings = [i for i in issues if i.severity == "WARNING"]
    lines = [
        "=== Validation Report ===",
        f"ERRORs   : {len(errors)}",
        f"WARNINGs : {len(warnings)}",
        "",
    ]
    for issue in issues:
        lines.append(str(issue))
    return "\n".join(lines)
