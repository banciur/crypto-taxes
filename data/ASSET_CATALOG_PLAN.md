# Asset catalog migration plan

## Goal

Replace symbol-based asset ids with catalog `AssetId`s (UUID) across the whole pipeline. The model rules (identity, representations, grouping, spam, seeding) live in [ASSET_MODEL.md](../doc/ASSET_MODEL.md). This file only tracks how the pipeline gets there.

## How we work

- Move the pipeline over one stage at a time, in the order of `run()` in `src/main.py`.
- `run()` returns early after the last migrated stage. Each step moves that point forward. This cut is a temporary local edit and is removed when the last stage is done.
- A step is done when `uv run src/main.py` runs up to the cut point on real data, and the tests and mypy for the code touched in that step pass. Tests of later stages stay broken until their step.
- Shared test asset ids in `tests/constants.py` refer to seed assets. Tests that depend on stages not migrated yet fail until the step that migrates them.
- Problems found while running go to [Open problems](#open-problems). Solve them when they block the current step; otherwise leave them for the step that owns them.
- Each step is one or more commits on `banciur/proper_asset_model`. The branch is merged to master when the whole pipeline runs.
- Until the corrections step, nothing references catalog ids. Wiping the catalog tables and importing again is an acceptable way to undo a wrong grouping or seed decision.
- Seed assets (fixed UUIDs, defined in code) grow as steps need them: an asset goes into the seed when code or configuration refers to it, together with its contracts.
- Migration-only code uses signals from old data (existing corrections, the grouping analysis) so that importing again from an empty catalog gives the same result. It sits where it is used, is marked with a `TEMP(asset-catalog)` comment, reads its inputs from `artifacts/`, and is removed or replaced in the Finish step. Its inputs stay in `artifacts/` because they name the operator's tokens.

## Steps

- [x] **Model.** `Asset`, `EvmRepresentation`, `ExchangeRepresentation` in `src/domain/assets.py`; rules in `doc/ASSET_MODEL.md`.
- [x] **Catalog persistence.** Tables, uniqueness rules, repository, and seeding in `src/db/asset_catalog/`.
- [x] **Backup and baseline.** The restore point directory in `artifacts/` holds the databases, `.env`, configuration, and the commit hash. Its `crypto_taxes.db` is from a completed run and serves as the baseline for wallet balances and acquisition/disposal totals.
- [x] **Kraken and Coinbase.** `main.py` seeds the catalog from `src/db/asset_catalog/seed.py`, then stops after raw import. Both importers map their aliases to common codes and resolve each code through `AssetCatalogRepository.resolve`, which follows the resolving rule in `doc/ASSET_MODEL.md`. Raw legs store UUID asset ids. The Kraken scripts in `scripts/kraken/` use an in-memory seeded catalog. The raw Kraken and Coinbase events are identical to the baseline.
- [x] **Moralis.** ETH gets its native representation on each EVM location; USDC, USDT, DAI and WETH get their canonical contract on each EVM location, and USDC also the bridged USDC.e contracts on Arbitrum and Optimism. Native transfers and gas resolve by `(location, None)`. A token resolves by `(location, contract_address)` through the resolving rule in `doc/ASSET_MODEL.md`, with the token's symbol and `possible_spam` as the source's spam flag. A token without a symbol uses its contract address as symbol. The importer stops creating discard corrections; source-level auto-suppression is removed.
  - Migration-only grouping: `artifacts/asset_migration_groups.json` lists groups of contracts that are one asset but are not in the seed: tokens on several networks and a contract migration. Each group is one asset with the group's symbol. Startup seeds the groups after the seed, reusing the asset of an already stored member. It comes from an analysis of the cached transactions, confirmed by the operator.
  - Migration-only spam: a new token is spam when every successful transaction that moves it to or from an owned account is claimed by a discard correction with one source and no legs. Existing discards stay until the Finish step, so importing again from an empty catalog gives the same spam marks.
  - Done when raw Moralis events, with asset ids mapped to catalog symbols, equal the baseline, comparing symbols ignoring case.
- [x] **Lido and Stakewise.** The seed gets stETH and rETH2 with their Ethereum contracts, so CSV rewards and Moralis transfers of these tokens share one asset. Lido emits the stETH seed asset. Stakewise maps reward columns to seed assets through a table in the importer and raises on an unknown column; the event's `external_id` keeps the column's code. The raw Lido and Stakewise events, with asset ids mapped to catalog symbols, equal the baseline.
- [ ] **Corrections.** From here catalog ids are referenced, so regrouping follows a procedure: promoting a discovered asset to the seed copies its existing UUID into `seed.py`; merging keeps one id and repoints the other in corrections, price overrides and the CMC mapping, and drops its price cache rows; splitting is manual operator work. Move existing corrections to catalog ids. Correction legs store UUIDs with a foreign key to the assets table, and `PRAGMA foreign_keys` is on. Building corrected events drops non-fee legs of spam assets and events left with no legs.
- [ ] **Wallet projection.** Balances keyed by `(account, AssetId)`.
- [ ] **Acquisition/disposal and pricing.** Pricing constants in `config.py` point at seed assets. Price cache and price overrides move to catalog ids. Open Exchange Rates takes the currency code from the catalog symbol. CoinMarketCap mapping moves from `cmc_config.json` to a `cmc_assets` table, filled by lookup by contract address. Native coins and exchange-only assets have no contract, so their CMC ids are set by hand. The `unpriceable` list moves to catalog ids. Changing an asset's CMC mapping drops its cached prices.
- [ ] **API and UI.** API uses UUID asset ids and offers `GET /assets` and an endpoint that marks spam from an event, as described in the Spam section of `doc/ASSET_MODEL.md`. UI shows catalog symbols, gets an Assets page (with link to filtered events), and the replacement editor picks assets from the catalog. `SystemState` error messages show asset ids as `symbol (uuid)`.
- [ ] **Finish.** Remove the cut in `run()`. Delete discards made redundant by spam assets (one source, no legs, every non-fee leg of the event is a spam asset); the operator reviews discards whose event also moves a non-spam token. Remove the migration-only code and its inputs in `artifacts/`. Full test suite, ruff, and mypy pass. Compare with the baseline: for symbols that map to one asset, events, per-account balances, lots and disposals match exactly; for symbols split into several assets, explain every difference. Update `doc/CURRENT.md`, the README files, and remove the "models under review" paragraph from `doc/ASSET_MODEL.md`. Delete this file.

## Open problems

- Moving existing corrections and price overrides to catalog ids: how to map an old symbol id to one asset when the symbol is ambiguous (for example USDC and USDC.e).
- Moving price cache rows from symbols to catalog ids.
