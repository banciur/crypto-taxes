# Moralis importer

- Purpose: fetch on-chain transactions via `MoralisService.get_transactions` and translate them into `LedgerEvent`s.
- Scope: ERC20 and native transfers; NFT transfers are ignored.
- Flow:
  - Fetch transactions through `MoralisService` which caches them using `MoralisCacheRepository`.
  - Resolve owned accounts by matching on-chain addresses against configured wallet accounts for the current chain. Built-in exchange accounts are not part of this address-based lookup.
  - Build legs from `native_transfers` and `erc20_transfers` only for owned accounts, unknown counterparties are ignored.
  - Resolve assets through the asset catalog (`doc/ASSET_MODEL.md`) only for transfers that produce an owned leg. Native transfers and gas resolve by the chain's native representation. A token resolves by `(location, contract)`; a contract not in the catalog yet gets a new asset named by its symbol, or its contract address when Moralis has no symbol, and spam when the transfer has `possible_spam`.
  - Parse ERC20 quantities from raw integer `value` plus `token_decimals` when decimals metadata is present.
  - If Moralis omits ERC20 decimals metadata and `value_formatted` is unusable (for example `NaN`), fall back to raw integer `value`.
  - Collapse legs by (`asset_id`, `account_chain_id`, `is_fee`) inside each transaction so same-token round-trips net to one leg.
  - Filter out from native transfers ones that Moralis sends as part of the fee (probably a bug).
  - Add a fee leg from `transaction_fee` in the native asset when tx sender resolves to an owned account (`is_fee=True`).
  - Failed transactions (`receipt_status == "0"`) import only the gas fee leg; all native and ERC20 transfers are dropped because a reverted tx moves no value, and the event `note` is prefixed with `tx failed`. Missing/absent `receipt_status` (pre-Byzantium) is treated as success.
  - Set `LedgerEvent.note` from Moralis `method_label` after trimming whitespace; leave it empty when Moralis does not provide a method label.
  - Event emission: emit an event when there is at least one owned leg; otherwise skip tx.
- Notes: addresses normalized to lowercase; results sorted by timestamp.
