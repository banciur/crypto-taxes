# Asset domain model

## Purpose and scope

The asset model separates the identity of an economic asset from how each location names it: a contract on a blockchain or a code on an exchange. This lets several sources refer to the same asset, and lets one asset have representations in several locations.

The domain definitions are in [assets.py](../data/src/domain/assets.py). The shared `AssetId` and `Location` types are in [ledger.py](../data/src/domain/ledger.py).

These are models under review, with integration pending. Importers, pricing, persistence, API/UI contracts, and existing data are not migrated to the UUID asset identity and shared `Location` name. The definitions do not constitute a working end-to-end asset catalog.

## Models

| Model | Purpose | Fields |
| --- | --- | --- |
| `Asset` | The economic asset, independent of a network or data source | `id: AssetId`, `symbol`, `is_spam` |
| `AssetRepresentation` | Abstract base: how one location identifies an asset | `asset_id`, `location: Location`, `external_id` (derived) |
| `EvmRepresentation` | A token or native coin on an EVM chain | `contract_address: ContractAddress \| None` |
| `ExchangeRepresentation` | An exchange's asset code | `code` |

`external_id` is the identifier within the location: `contract_address` for an EVM representation, `code` for an exchange representation.

`contract_address` is the ERC-20 contract of a token, stored lowercase so uniqueness holds across sources. `None` marks the chain's native coin. An exchange `code` is the common code the exchange importer maps the exchange's own code to, so the importer's alias table decides which exchange codes share one representation (Kraken's `ETH2.S` is stored as `ETH`).

`Location` is a shared string enum for blockchains, exchanges, and internal activity. `EventOrigin.location` uses it to identify where an event belongs; `AssetRepresentation.location` uses it to identify where the representation is valid. `EVM_LOCATIONS` and `EXCHANGE_LOCATIONS` group its values; an `EvmRepresentation` accepts only an EVM location and an `ExchangeRepresentation` only an exchange location.

## Identity and relationships

- `AssetId` wraps a UUID. It identifies an asset independently of its symbol, is assigned once, and is reused across imports and rebuilds. The models require explicit IDs and do not generate them.
- One asset can have several representations, including several contracts on one chain, such as a token moved to a new contract, or several codes on one exchange. Each representation refers to one asset and one location.
- A representation is identified by `(location, external_id)`. Ledger legs reference only `asset_id`, so a leg does not record which of an asset's contracts it moved, and wallet balances combine all of an asset's representations in the account's location.
- A native representation is found by its location and `external_id is None`.
- An asset can have no representations. Fiat currencies are such assets.

Grouping representations under one asset is a tax decision: FIFO lots are tracked per `asset_id`, so representations of one asset share a lot pool and moving between them is not a disposal. An asset groups the canonical deployment of one token on each network. Several contracts on one network belong to one asset only when one replaced the other: a contract migration, or a bridged token replaced by the issuer's native one. For example, WETH is one asset with a contract on each network, and USDC on Arbitrum groups the issuer's native contract with bridged USDC.e, which it replaced. A wrapped token is separate from the coin it wraps, so WETH and ETH are separate assets.

The catalog enforces uniqueness of `(location, external_id)`, including at most one native representation per chain, and ensures referenced assets exist.

## Example

The following rows describe seven representations of three assets:

| Asset | Representation | Location | External id |
| --- | --- | --- | --- |
| Bitcoin | Kraken code | `KRAKEN` | `BTC` |
| Ether | Native ETH on Ethereum | `ETHEREUM` | `None` |
| Ether | Native ETH on Base | `BASE` | `None` |
| Ether | Kraken code | `KRAKEN` | `ETH` |
| Ether | Coinbase code | `COINBASE` | `ETH` |
| USDC | Issuer-native USDC on Ethereum | `ETHEREUM` | ERC-20 contract on Ethereum |
| USDC | Issuer-native USDC on Base | `BASE` | ERC-20 contract on Base |

The ETH rows share one `asset_id`; the USDC rows share another.

## Catalog

The catalog is stored with corrections and price overrides in `artifacts/various_persistent.db`, which rebuilds do not clear. Corrections and price overrides reference `asset_id`, so catalog IDs must survive every rebuild. A representation, once stored, keeps its asset across rebuilds. The operator may change the catalog by hand, such as moving a representation to another asset or joining two assets, and then reruns the pipeline.

### Seed

Assets that code or configuration refers to by identity, such as the base currency, the numeraire, pegged stables, and the assets in the priced-as mappings, are defined in code with fixed UUIDs. Each definition includes the asset and its contracts. On-chain tokens never join an asset by symbol, so a contract missing from the definition becomes a separate asset. Seeding runs when the catalog database is initialized, before any import, and only inserts missing rows. A seeded representation already mapped to a different asset stops startup, because resolving it means merging two assets. Seeded assets are never spam.

### Resolving assets during import

Importers resolve assets through the catalog on every run, so a change to the catalog applies to all events at the next rebuild.

A representation already in the catalog resolves to its asset. A new representation is resolved by where it comes from:

- **On-chain token:** it gets a new asset, named by the token's symbol and marked spam when the source flags it as spam. It never joins an existing asset, because anyone can deploy a token with any symbol.
- **Exchange code:** it joins the only non-spam asset with the same symbol (ignoring case), because exchanges curate their listings. With no such asset it gets a new asset. When several assets match, the import stops for the operator to decide. Exchange importers map their own codes to common codes first, and the common code is both `external_id` and symbol.

So several representations share one asset only when the seed or the operator puts them together, or when an exchange code shares the symbol of an asset. The seed is stored before any import, so an exchange code always finds a seeded asset with its symbol.

## Spam

`is_spam` marks a token that carries no value and is excluded from the corrected ledger. It is a property of the asset, so one change applies to every event that moves it.

- Raw events keep every leg, including legs of spam assets.
- Building corrected events removes non-fee legs of spam assets and drops an event left with no legs. Fee legs stay, because gas paid is a real cost. Wallet balances, inventory, and valuation therefore never see spam assets.
- The operator is the main source of spam marks, because sources miss many spam tokens.
- A source's spam flag, when the source has one, sets the value of a new asset; without a flag a new asset is not spam.
- After creation only the operator changes `is_spam`. Importers never change it on an existing asset.

The operator marks spam from an event. The event's origin leads to the source transfers and their contracts, which identify the representation to mark. When that representation is the asset's only one, the asset is marked as spam. Otherwise the representation moves to a new spam asset, and the original asset keeps its other representations. Spam marks apply to on-chain tokens; exchanges do not list spam.

## Unsupported networks

Polygon PoS and Celo expose their native coin also as a token contract (on Polygon, `0x0000000000000000000000000000000000001010`). A source can then report one movement twice, as a native transfer and as a token transfer. Mapping both to the same asset doubles the quantity, because the importer sums same-sign legs of one asset. Supporting such a network requires the importer to drop the token transfer that duplicates a native transfer, and the catalog then holds only the native representation.

Neither network is analyzed, so this is not implemented.

## Ownership boundaries

Price-provider identifiers belong inside price sources. Pricing, pegs, underlying-asset relationships, and pool receipts are outside this model's scope.
