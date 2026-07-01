"""
transform_real_data.py
=======================
Simonis & Nickel (KIT) "Tablets Manufacturing Processes" gercek veri setini
(data.xlsx) bizim CPDataReqv4 sablonuna donusturur.

Kaynak: M. Simonis, S. Nickel (2023), "Generalized data model for real-world
capacitated lot-sizing problems with linked lot sizes and backorders",
Data in Brief. Mendeley Data DOI: 10.17632/wt4s58xwj3.5  (CC BY 4.0)

Kullanilan senaryo: SET5 (3 seviyeli API/bulking/packaging sureci) -- en
zengin ve tam BOM agacina sahip alt kume; validator.py kontrollerini
kaybetmeden gecebilecek tek senaryo.

VARSAYIMLAR (TASK 3 geregi acikca belirtiliyor):
  - PlantCode: kaynak veride tesis bilgisi yok -> tek tesis "PLT01" varsayildi.
  - CustomerMaster / OrderInfo.CustomerName: kaynakta musteri kavrami yok
    (agregatif haftalik talep var, siparis degil) -> tek sentetik musteri
    "Aggregate Demand" atandi, her (materyal, hafta) talep satiri bir
    "siparis" olarak modellendi (OrderNo otomatik uretildi).
  - StockInfo: kaynakta baslangic stok tablosu yok -> tum kalemler icin
    0 birim, StockEntryDate = horizon baslangici varsayildi.
  - UsageType: kaynakta hep "Piece" (Lot ayrimi yok) varsayildi.
  - OperationNo: kaynak veri her urun icin tek operasyon tanimliyor
    (coklu-adim rota yok) -> sabit 100 atandi.
  - AlternativeBOM / AlternativeRoute: kaynakta zaten "ALT001" olarak
    tek alternatif var -> oldugu gibi tasindi (BOM ve BOR'da ayni etiket).
  - MaximumInventory, SafetyStockQuantity: kaynakta yok -> bos birakildi
    (opsiyonel, model_data varsayilanina duser).
"""

import pandas as pd
import openpyxl
from openpyxl import Workbook
from datetime import date, timedelta

SRC = "data.xlsx"
OUT = "CPDataReqv4_RealData_SET5.xlsx"
INSTANCE = "SET5"
PLANT = "PLT01"
CUSTOMER = "Aggregate Demand"

EXCEL_EPOCH = date(1899, 12, 30)  # Excel serial date base


def excel_serial_to_date(v):
    if v is None:
        return None
    if hasattr(v, "date"):
        return v.date()
    return EXCEL_EPOCH + timedelta(days=int(v))


def main():
    xls = pd.ExcelFile(SRC)
    material = xls.parse("Material")
    capacity = xls.parse("Capacity")
    demand = xls.parse("Demand")
    material_cost = xls.parse("MaterialCost")
    bom_header = xls.parse("BOMHeader")
    bom_item = xls.parse("BOMItem")
    problem_instance = xls.parse("ProblemInstance")

    # ---- filter to the chosen instance ----
    material = material[material.probleminstanceid == INSTANCE].copy()
    capacity = capacity[capacity.probleminstanceid == INSTANCE].copy()
    demand = demand[demand.probleminstanceid == INSTANCE].copy()
    material_cost = material_cost[material_cost.probleminstanceid == INSTANCE].copy()
    bom_header = bom_header[bom_header.probleminstanceid == INSTANCE].copy()
    bom_item = bom_item[bom_item.probleminstanceid == INSTANCE].copy()

    horizon_start = problem_instance.loc[
        problem_instance.probleminstanceid == INSTANCE, "planningstartdate"
    ].iloc[0]
    horizon_start_date = excel_serial_to_date(horizon_start)

    # ---- classify item types (FG / SFG / RM) ----
    header_mat = dict(zip(bom_header.bomheaderid, bom_header.materialid))
    produced_items = set(bom_header.materialid)  # everything with an operation
    # materials consumed as a component anywhere in this instance
    component_items = set(bom_item.materialid)
    # produced items that themselves have at least one BOM component row
    # (i.e. have a real recipe, not just a bare receiving/synthesis op)
    headers_with_components = set(bom_item.bomheaderid)
    produced_with_recipe = {
        header_mat[h] for h in headers_with_components if h in header_mat
    }

    fg_items = produced_with_recipe - component_items          # top-level, sold
    sfg_items = produced_with_recipe & component_items         # intermediate, has recipe
    rm_items = component_items - produced_with_recipe          # leaf raw materials

    def item_type(code):
        if code in fg_items:
            return "FG"
        if code in sfg_items:
            return "SFG"
        if code in rm_items:
            return "RM"
        return "RM"  # fallback safety net

    # ---- ItemMaster ----
    bh_by_mat = bom_header.set_index("materialid")
    item_rows = []
    for _, m in material.iterrows():
        code = m.materialid
        bh = bh_by_mat.loc[code] if code in bh_by_mat.index else None
        lead_fixed = float(bh.leadtime) if bh is not None else 0
        moq = float(bh.lotsizemin) if bh is not None and pd.notna(bh.lotsizemin) else 0
        maxoq = (
            float(bh.lotsizemax)
            if bh is not None and pd.notna(bh.lotsizemax)
            else ""
        )
        shelf_life = (
            float(bh.shelflifefix)
            if bh is not None and pd.notna(bh.shelflifefix)
            else ""
        )
        is_perishable = 1 if bh is not None and pd.notna(bh.shelflifetype) else 0
        item_rows.append(
            dict(
                ItemCode=code,
                ItemDescription=m.materialname,
                ItemType=item_type(code),
                UOM=m.baseuom,
                LeadTimeFixed=lead_fixed,
                LeadTimeVariable=0,
                LT_AfterProduction=0,
                MinimumOrderQuantity=moq,
                MaximumOrderQuantity=maxoq,
                MaximumInventory="",
                SafetyStockQuantity="",
                SafetyStockDay="",
                SafetyStockPercentage=0,
                IsPerishable=is_perishable,
                ShelfLife=shelf_life,
                SafetyStockPenaltyAlpha="",
            )
        )
    df_item = pd.DataFrame(item_rows)

    # ---- BOMMaster (only produced_with_recipe items have rows) ----
    mat_name = dict(zip(material.materialid, material.materialname))
    mat_uom = dict(zip(material.materialid, material.baseuom))
    bom_rows = []
    for _, r in bom_item.iterrows():
        produced = header_mat.get(r.bomheaderid)
        if produced is None:
            continue
        bom_rows.append(
            dict(
                ProducedItemCode=produced,
                ItemCode=r.materialid,
                ItemDescription=mat_name.get(r.materialid, r.materialid),
                AlternativeBOM=r.bomalternative,
                OperationNo=100,
                Quantity=float(r.ratio),
                UsageType="Piece",
                UOM=mat_uom.get(r.materialid, ""),
            )
        )
    df_bom = pd.DataFrame(bom_rows)

    # ---- BORMaster (every produced_with_recipe item has one operation/machine) ----
    bor_rows = []
    for _, r in bom_header.iterrows():
        if r.materialid not in produced_with_recipe:
            continue  # RM-leaf receiving ops are not part of BOR (no downstream recipe)
        bor_rows.append(
            dict(
                ItemCode=r.materialid,
                ResourceCode=r.machineid,
                AlternativeRoute="ALT001",
                OperationNo=100,
                UOM="week",
                UsageRate=float(r.productiontime),
            )
        )
    df_bor = pd.DataFrame(bor_rows)

    # ---- ResourceMaster ----
    res_rows = []
    seen = set()
    for _, r in capacity.iterrows():
        if r.machineid in seen:
            continue
        seen.add(r.machineid)
        res_rows.append(
            dict(
                ResourceCode=r.machineid,
                ResourceDescription=r.machinename,
                DailyCapacity=float(r.capacity) / 7.0,  # weekly capacity -> daily
                DailyOverTime=0,
                CapacityUoM="units/day",
                PlantCode=PLANT,
                ResourceType="Machine",
            )
        )
    df_res = pd.DataFrame(res_rows)

    # ---- CostInfo (MaterialCost + BOMHeader.productioncost) ----
    mc_by_mat = material_cost.set_index("materialid")
    cost_rows = []
    for _, m in material.iterrows():
        code = m.materialid
        mc = mc_by_mat.loc[code] if code in mc_by_mat.index else None
        bh = bh_by_mat.loc[code] if code in bh_by_mat.index else None
        cost_rows.append(
            dict(
                ItemCode=code,
                PlantCode=PLANT,
                UnitRegularProductionCost=float(bh.productioncost) if bh is not None else 0,
                UnitOvertimeProductionCost="",  # not in source -> falls back to regular
                UnitInventoryHoldingCost=float(mc.inventoryholding) if mc is not None else 0,
                UnitPurchasingCost=0,
                UnitBackorderCost=float(mc.backorder) if mc is not None else 0,
                UnitLostSaleCost=float(mc.destruction) if mc is not None else 0,
            )
        )
    df_cost = pd.DataFrame(cost_rows)

    # ---- OrderInfo (Demand -> synthetic individual orders) ----
    demand_pos = demand[demand.quantity > 0].copy()
    demand_pos = demand_pos.sort_values(["materialid", "deliverydate"])
    order_rows = []
    for i, (_, r) in enumerate(demand_pos.iterrows(), start=1):
        due = excel_serial_to_date(r.deliverydate)
        order_rows.append(
            dict(
                OrderNo=f"ORD{i:05d}",
                ItemCode=r.materialid,
                PlantCode=PLANT,
                CustomerName=CUSTOMER,
                OrderedQuantity=float(r.quantity),
                OpenQuantity=float(r.quantity),
                OrderDate=horizon_start_date,
                RequestedDueDate=due,
                UnitBackorderCost="",
                UnitLostSaleCost="",
                BackorderGracePeriods="",
                OrderPriorityScore="",
            )
        )
    df_order = pd.DataFrame(order_rows)

    # ---- StockInfo (synthetic zero starting inventory) ----
    stock_rows = []
    for _, m in material.iterrows():
        stock_rows.append(
            dict(
                ItemCode=m.materialid,
                PlantCode=PLANT,
                Quantity=0,
                UnitOfMeasure=m.baseuom,
                StockEntryDate=horizon_start_date,
                ExpiryDate="",
            )
        )
    df_stock = pd.DataFrame(stock_rows)

    # ---- CustomerMaster ----
    df_cust = pd.DataFrame([{"CustomerName": CUSTOMER}])

    # ---- write workbook ----
    with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
        df_item.to_excel(writer, sheet_name="ItemMaster", index=False)
        df_bom.to_excel(writer, sheet_name="BOMMaster", index=False)
        df_bor.to_excel(writer, sheet_name="BORMaster", index=False)
        df_res.to_excel(writer, sheet_name="ResourceMaster", index=False)
        df_stock.to_excel(writer, sheet_name="StockInfo", index=False)
        df_order.to_excel(writer, sheet_name="OrderInfo", index=False)
        df_cost.to_excel(writer, sheet_name="CostInfo", index=False)
        df_cust.to_excel(writer, sheet_name="CustomerMaster", index=False)
        pd.DataFrame(columns=[
            "OrderLineNo", "OrderNo", "ItemCode", "OpenQuantity",
            "OrderedQuantity", "RequestedDueDate", "SupplierCode"
        ]).to_excel(writer, sheet_name="PurchaseOrderInfo", index=False)
        pd.DataFrame(columns=[
            "RequisitionLineNo", "RequisitionNo", "ItemCode", "Quantity",
            "RequestedDueDate"
        ]).to_excel(writer, sheet_name="PurchaseRequisitionInfo", index=False)

    print(f"Yazildi: {OUT}")
    print(f"Items: {len(df_item)} (FG={len(fg_items)}, SFG={len(sfg_items)}, RM={len(rm_items)})")
    print(f"BOM satirlari: {len(df_bom)}")
    print(f"BOR satirlari: {len(df_bor)}")
    print(f"Kaynaklar: {len(df_res)}")
    print(f"Siparisler (talep>0): {len(df_order)}")
    print(f"Horizon start: {horizon_start_date}")


if __name__ == "__main__":
    main()
