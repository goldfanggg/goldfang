# Data formats (verified 2026-11-11)

Everything here was read from copies in `work/raw/<timestamp>/`. Originals were never modified.
Paths are found at runtime (registry `Uninstall\World of Warcraft` → `InstallLocation`, then the
sub-folder whose `.flavor.info` says `wowf`). On this machine that is
`C:\Games\Battle.net\World of Warcraft\_forever_`.

## Forever client facts

| Fact | Value | Source |
|---|---|---|
| Product / flavor | `wowf`, folder `_forever_` | `.build.info`, `_forever_\.flavor.info` |
| Client build | `1.60.1.70888` | `.build.info` |
| Addon Interface | **16001** | `QuestieDB_Forever.toc`, `Questie_Forever.toc` (`## Interface: 16001`); TSM/Auctionator multi-version TOCs list 16001 |
| Internal codename | `Camelot` (`Questie_Camelot.toc` = 16001, ATT `db/Camelot`) | addon packaging |
| Account folder | `WTF\Account\<account>` | |
| Realm folder | `WTF\Account\<account>\91\` (numeric, not a name) | |
| Character folders | `Oro-Ember`, `Tarn-Ember`, `Bank-Ember`, `Lira-Ember`, `Zel-Ember` | |
| In-game realm name | `CAMWOW US1 Realm 5 PvE` (normalized `CAMWOWUS1Realm5PvE`; Syndicator shows `PvE`) | DataStore, AuctionatorInsights |
| Character names | first+last, e.g. `Tarn Ember` (with a space) | DataStore, Syndicator |
| Player GUID prefix | `Player-6923-…` | DataStore_CharacterGUIDs |
| AH cut | 5% (`net = 0.95 * gross` on every row) | AuctionatorInsights |

## TSM AppHelper: `Interface\AddOns\TradeSkillMaster_AppHelper\AppData.lua`

The TSM Desktop app writes this file. One Lua call per line:

```lua
select(2, ...).LoadData("AUCTIONDB_NON_COMMODITY_DATA","Normal-Horde",[[return {downloadTime=1794414158,fields={"itemString","minBuyout","numAuctions","marketValueRecent"},data={{14173,CG,1K,FK},{2582,CG,27,CG},...}}]]) --<AUCTIONDB_NON_COMMODITY_DATA,Normal-Horde,1794414158,566>
```

* `itemString`: a decimal item id (`14173`) or a quoted TSM item string (`"i:285282::i1"`).
* Every other column is a **base-32 integer** (digits `0-9A-V`). `CG` = 12·32+16 = 400 copper.
  **Do not parse these as decimal.** `34` means 3·32+4 = 100, not 34. `18K` is one token.
* `regionSalePercent` and `regionSoldPerDay` are ×1000. TSM divides by 1000.
* The trailer `--<TAG,REALM,downloadTime[,n]>` repeats the header.

Blocks present on 2026-11-11 (keys **`Forever-US`** = region, **`Normal-Horde`** = your AH):

| Tag | Key | Rows | Fields → TSM source |
|---|---|---|---|
| AUCTIONDB_REGION_STAT | Forever-US | 6,657 | regionMarketValue → `DBRegionMarketAvg` |
| AUCTIONDB_REGION_HISTORICAL | Forever-US | 6,656 | regionHistorical → `DBRegionHistorical` |
| AUCTIONDB_REGION_SALE | Forever-US | 6,657 | regionSale → `DBRegionSaleAvg`, regionSoldPerDay → `DBRegionSoldPerDay`, regionSalePercent → `DBRegionSaleRate` |
| AUCTIONDB_COMMODITY_HISTORICAL | Forever-US | **0 (empty)** | (no commodity AH data) |
| AUCTIONDB_NON_COMMODITY_DATA | Normal-Horde | 4,959 | minBuyout → `DBMinBuyout`, numAuctions → `DBNumAuctions`, marketValueRecent → `DBRecent` |
| AUCTIONDB_NON_COMMODITY_HISTORICAL | Normal-Horde | 5,566 | historical → `DBHistorical` |
| AUCTIONDB_NON_COMMODITY_SCAN_STAT | Normal-Horde | 5,688 | marketValue → `DBMarket` |
| SHOPPING_SEARCHES | Normal-Horde | — | `greatDeals="i:12808/46g52s15c;i:10050/1g49s15c;…"` |

Download times: realm blocks 11:22 local, region blocks 03:25–03:47 local. Region data refreshes
less often than realm data.

The source-name mapping comes from TSM 4.15.6 `LibTSMApp/Source/Config/AuctionDBConfig.lua`.
`DBAlt*` sources are registered on Forever but have no data (no alt realm is configured).
**`DBRegionMinBuyoutAvg` does not exist** in this TSM build.

Decoder: `wowgold/apphelper.py`. The full list of price sources and functions TSM registers on
Forever is in `wowgold/audit_tsm.py`.

## TSM SavedVariables: `WTF\Account\<acct>\SavedVariables\TradeSkillMaster.lua`

The Forever file was first written 2026-11-11 12:55 (DB `_version` 152). Its format matches the
Classic Era and Anniversary copies, which supplied the larger examples below.

`TradeSkillMasterDB` is a flat table keyed `scope@scopeKey@namespace@key`:

| Scope | scopeKey example | Holds |
|---|---|---|
| `g` | ` ` (space) | global settings, `userData@customPriceSources` |
| `p` | `MyProfile(v1)` | profile: `userData@groups`, `userData@items`, `userData@operations` |
| `r` | `Dreamscythe` (realm) | **accounting CSVs**, `coreOptions@auctionDBAltRealm` |
| `f` | `Alliance - Dreamscythe` | faction-realm data: crafts, mats, guild gold log, crafting queue |
| `s` | `Lira - Alliance - Dreamscythe` | per-character sync data: `goldLog`, `money`, bag/bank/mail/auction quantities, professions |
| `c` | `Lira - Dreamscythe` | per-character UI state, `auctionSaleHints` |

Top-level keys `_currentProfile`, `_scopeKeys` and `_syncOwner` map characters to profiles and scope keys.

### Accounting (scope `r`): CSV strings with a header row

```
r@<realm>@internalData@csvSales     itemString,stackSize,quantity,price,otherPlayer,player,time,source
                                    i:3674,1,1,95,Merchant,Lira,1756667930,Vendor
r@<realm>@internalData@csvBuys      itemString,stackSize,quantity,price,otherPlayer,player,time,source
                                    i:2594,1,1,1500,Merchant,Lira,1756667933,Vendor
r@<realm>@internalData@csvExpired   itemString,stackSize,quantity,player,time
                                    i:15110:760,1,1,Lira,1756692870
r@<realm>@internalData@csvCancelled itemString,stackSize,quantity,player,time
r@<realm>@internalData@csvIncome    type,amount,otherPlayer,player,time
r@<realm>@internalData@csvExpense   type,amount,otherPlayer,player,time
                                    Repair Bill,2385,Merchant,Lira,1756955267
r@<realm>@internalData@saveTime{Sales,Buys,Expires,Cancels}   comma list, one save timestamp per CSV row
r@<realm>@internalData@accountingTrimmed                      TSM prunes old rows, so snapshot often
```

* `price` is copper **per item**. `source` is `Auction`, `Vendor`, `Trade` or `COD`. `time` is Unix seconds.
* `itemString` can carry a suffix (`i:15110:760` = random-enchant variant).
* **There is no row id.** Dedupe by the full tuple, keeping the max multiplicity seen across
  snapshots. Two identical sales in the same second are legitimate.
* **Forever keys (verified 12:55 on 2026-11-11):** TSM uses the *ruleset* as its realm. The keys are
  realm `Normal`, faction-realm `Horde - Normal`, char `Tarn Ember - Normal`, sync
  `Tarn Ember - Horde - Normal`. So the accounting lives at `r@Normal@internalData@csvSales`,
  and the gold log at `s@Tarn Ember - Horde - Normal@internalData@goldLog`.
* The `saveTime*` lists can be empty even when the CSV has rows (first row on Forever: a vendor sale with empty `saveTimeSales`).
* `TradeSkillMaster_AppHelper.lua` holds `TradeSkillMaster_AppHelperDB.region = "US-Forever"`.

### Gold log (scope `s`)

```
s@<char> - <faction> - <realm>@internalData@goldLog   "minute,copper\n28921713,0\n29277748,50000\n…"   (minute = unix_time // 60)
s@<char> - <faction> - <realm>@internalData@money     586091
```

### Profiles (scope `p`)

* `userData@items`: `{"i:3890": "MyProfile(v1)`Non-Stackable`Non-Crafted`Armor`2. Low Demand`Do Not Buy"}`.
  Group paths are joined with a backtick.
* `userData@groups`: `{groupPath: {Auctioning: {1:"opName", override=true}, …}}`. A list without
  `override` mirrors the parent group's operations.
* `userData@operations`: `{Auctioning: {opName: {minPrice=…, normalPrice=…, maxPrice=…, relationships={field: "* Master Operation *"}, …}}, Crafting: {…minProfit, craftPriceMethod…}, Shopping, Sniper, Vendoring, Mailing, Warehousing}`.
  A field named in `relationships` takes its value from the linked operation.

## Other Forever SavedVariables we can use (all exist today)

### `AuctionatorInsights.lua`: `AuctionInsightsDB` (best existing sales history)

```lua
sales = { ["CAMWOW US1 Realm 5 PvE Horde"] = {
  items = { ["Wool Cloth"] = { id=2592, key="2592", q=1, gross=6000, net=5700, sales=4, units=60,
                               posted=30, expired=0, cancelled=0, last=1794369677 } , … },  -- per-item aggregates
  total = { gross=47732, net=45352, sales=56, units=132, expired=13, cancelled=0 },
  days  = { [20764] = { net=2090, units=6 }, … } } }   -- day = unix_days (20764 = 2026-11-07)
vendor   = { [15347]=955, … }        -- 5,360 item → vendor price (copper)
lastPosts= { ["2589"] = { stack=10, duration=3, unit=95 } }
realms   = { ["CAMWOW US1 Realm 5 PvE Horde"] = { firstScan=1794173176, lastScan=1794416027, total=173277,
                                                  snapshot = { ["15248;1;1800"]=1051, … } } }
```

* These are aggregates per item, not individual transactions. Some items lack `id` (keyed by name only).
* The `realms[].snapshot` is an AH scan summary keyed `itemID;quantity;unitPrice`. **The meaning
  of its value is not verified yet.**

### `Auctionator.lua`

* `AUCTIONATOR_POSTING_HISTORY = { ["3820"] = { {price=320, quantity=1, time=1794104268}, … } }`:
  your own posts.
* `AUCTIONATOR_PRICE_DATABASE = { __dbversion=8, PvE = "<binary/compressed blob>" }`: not parsed.
* `AUCTIONATOR_VENDOR_PRICE_CACHE = { ["848"]=1755, … }`.

### `DataStore_Characters.lua`, `DataStore.lua`, `DataStore_Crafts.lua`

* `DataStore_CharacterIDs.List[i]` = `"Default.CAMWOW US1 Realm 5 PvE.Tarn Ember"`. It aligns with
  `DataStore_Characters_Info[i]` (`money`, `played`, `XP`, `maxXP`, `lastLogoutTimestamp`, `zone`, `BaseInfo`).
* Level = `BaseInfo & 0x7F` (decoded; checked against maxXP for levels 1 and 11).
* `DataStore_Crafts_Characters[i].Ranks[j]` = `(maxRank << 16) | currentRank`, e.g. `0x960069` = 105/150.

### `Syndicator.lua`

* `SYNDICATOR_DATA.Characters["Tarn Ember-PvE"]`: `money`, `details{className, race, faction}`,
  `bags`, `bank`, `mail`, `auctions[{itemID, itemCount, expirationTime, auctionID, itemLink}]`.
  This is a second source for gold per character and current listings.

### Other

* `DataStore_Auctions_AuctionsList`: pipe-delimited `"0|3730|12||0|87|28763|45119768"` (itemID, count, …, auctionID).
* `SkillUpForever.lua`: trainer recipe costs per profession, learned spells per character.

## Item existence in Forever (`wowgold/forever_items.py`)

* AllTheThings `db/Camelot/Categories/*.lua`: 13,105 item IDs (plus 125 `NeverImplemented`). No longer read (2026-12-02: its licence file says all rights reserved); `wowgold/forever_items.py`
  uses QuestieDB's items instead.
  Constructor aliases are declared on the first `local …=_.CreateItem,…` line of each file.
* AppHelper: 6,667 item strings seen on the Forever AH.
