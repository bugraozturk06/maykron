# Veri Seti Tanıtımı: Tablet Üretim Verisi (Simonis & Nickel, KIT)

## Kimlik

| | |
|---|---|
| **Tam başlık** | Tablets Manufacturing Processes: Multi-level multi-item capacitated lot-sizing with linked lot sizes and backlogging |
| **Yazar / Sağlayıcı** | Michael Simonis |
| **Depo** | Mendeley Data |
| **DOI** | 10.17632/wt4s58xwj3.5 |
| **Yayın tarihi** | İlk sürüm Haziran 2021, güncel sürüm (v5) 6 Eylül 2024 |
| **Lisans** | CC BY 4.0 (serbest kullanım, sadece atıf gerekli) |
| **Kaynak proje** | Michael Simonis'in KIT'teki doktora tez çalışması |

## Real-World mü?

**Evet — gerçek bir sanayi sürecinden alınmış, anonimleştirilmiş veri.** Sentetik/rastgele üretilmiş bir benchmark değil. Michael Simonis, Camelot Consulting Group'ta (ilaç/kimya sektörüne özel bir danışmanlık şirketi) 7+ yıldır Operations Research analisti olarak çalışıyor; veri, gerçek bir ilaç firmasının tablet paketleme/üretim hatlarından toplanmış ve isim/kimlik bilgileri kaldırılarak (anonimleştirilerek) akademik paylaşıma açılmış.

Veri, dokuz farklı gerçek üretim sürecini kapsıyor:
- 4 tek-seviyeli paketleme robotu (MODEL001–004)
- 5 çok-seviyeli süreç: 2-seviyeli paketleme hatları, bulk mixer + paketleme kombinasyonları, ve 3-seviyeli API (aktif farmasötik bileşen) / bulk / paketleme zinciri (SET1–5)

## Kimler Kullandı, Nerede, Ne Zaman

Bu veri, tek seferlik değil, **aynı araştırma grubunun kendi içinde art arda inşa ettiği bir referans veri seti** olarak kullanılmış:

| Yıl | Yayın | Dergi | Rolü |
|---|---|---|---|
| 2023 | *Generalized data model for real-world capacitated lot-sizing problems with linked lot sizes and backorders* | **Data in Brief** (Elsevier) | Verinin kendisini tanıtan makale |
| 2023 | *A simulation–optimization approach for a cyclic production scheme in a tablets packaging process* | **Computers & Industrial Engineering** (Elsevier) | MODEL001–004 senaryolarını kullanan ilk uygulama makalesi |
| 2023 | *Integration of capacitated lot-sizing problems with probabilistic demand and relational database structures...* | SSRN (ön-baskı) | Veri işleme metodolojisi |
| 2024 | *Integrated shelf-life rules for multi-level pharmaceutical tablets manufacturing processes* | **International Journal of Production Research** (Taylor & Francis) | SET1–5 senaryolarını kullanan, raf ömrü kısıtları eklenmiş genişletilmiş çalışma |
| 2024 | *PostgreSQL: Relational database structures application on capacitated lot-sizing...* | ScienceDirect (Software Impacts / benzeri) | Veriyi ilişkisel veritabanına taşıyan teknik uygulama |
| 2025 | *A simulation-optimization approach for capacitated lot-sizing in a multi-level pharmaceutical tablets manufacturing process* | **European Journal of Operational Research** (Elsevier) | En güncel, en üst düzey dergide yayınlanan devam çalışması |

## Yazarlar / İtibar

**Stefan Nickel** — Karlsruhe Institute of Technology'de (KIT, Almanya'nın önde gelen teknik üniversitelerinden biri) tam profesör, aynı zamanda **Institute of Operations Research'ün direktörlerinden biri**. Tesis yerleşimi ve üretim planlama alanında geniş, uzun soluklu bir yayın geçmişine sahip, alanında tanınan bir isim.

**Michael Simonis** — KIT'te doktora öğrencisi (2021'den beri) + Camelot Consulting Group'ta kıdemli OR analisti. Akademik çalışmalarını doğrudan endüstri tecrübesiyle besleyen bir profil; bu da verinin "sahadan" geldiğinin ayrı bir güvencesi.

## Yayınların Kalitesi

- **European Journal of Operational Research** — Operations Research alanının en üst düzey (Q1, yüksek etki faktörlü) dergilerinden biri
- **Computers & Industrial Engineering**, **International Journal of Production Research** — üretim/endüstri mühendisliği alanında iyi bilinen, hakemli, Q1 seviyesinde dergiler
- **Data in Brief** — veri makalesi formatında, verinin şeffaflığını ve tekrar-kullanılabilirliğini teşvik eden Elsevier dergisi; resmi olarak veriye DOI bağlıyor ve atıf ağını izlenebilir kılıyor

## Verinin Yapısı (Özet)

11 mantıksal tablo (Excel'de 9 sayfa halinde), aralarında:
- **Material** — ürün/malzeme tanımları
- **BOMHeader / BOMItem** — çok seviyeli ürün ağacı, alternatif reçeteler, kayıp/fire oranları
- **Capacity** — makine kapasiteleri (haftalık)
- **Demand** — 7401 satırlık gerçek, mevsimsel dalgalanan haftalık talep (2018–2020 dönemi)
- **MaterialCost** — envanter tutma, backorder (geç teslim) ve destruction (imha/kayıp satış) maliyetleri
- **SetupMatrix** — makine değişim (setup) süre ve maliyetleri

## Bizim Kullanımımız

TASK 3 kapsamında, bu verinin **SET5** alt kümesi (3 seviyeli, 22 ürün, 5 kaynak, tam BOM ağacına sahip en zengin senaryo) `transform_real_data.py` script'i ile bizim `CPDataReqv4` şablonumuza dönüştürüldü. Kaynakta bulunmayan alanlar (StockInfo, CustomerMaster, PlantCode) için yapılan varsayımlar script'in başındaki docstring'de ayrıntılı olarak belgelendi.

## Kaynakça (BibTeX benzeri, atıf için)

```
Simonis, M. (2024). Tablets Manufacturing Processes: Multi-level multi-item
capacitated lot-sizing with linked lot sizes and backlogging. Mendeley Data,
V5. https://doi.org/10.17632/wt4s58xwj3.5

Simonis, M., & Nickel, S. (2023). Generalized data model for real-world
capacitated lot-sizing problems with linked lot sizes and backorders.
Data in Brief. https://doi.org/10.1016/j.dib.2023.109440
```
