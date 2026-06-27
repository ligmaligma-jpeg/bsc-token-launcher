#!/usr/bin/env python3
"""
Launch a BEP-20 token via TokenFactory with PancakeSwap liquidity.

Usage:
    python launch.py --name "MyToken" --symbol "MTK" --supply 1000000 --liquidity-bnb 0.5

Arguments:
    --name           Token name (required)
    --symbol         Token symbol / ticker (required)
    --supply         Total supply in whole token units (required)
    --liquidity-bnb  BNB amount to provide as liquidity (required)
    --factory        Factory contract address (optional, uses artifacts if omitted)
    --rpc            RPC URL override (optional)
    --private-key    Private key override (optional)
    --gas            Gas limit (default: 300000)
    --dry-run        Estimate costs without sending the transaction
"""

import argparse
import json
import os
import sys

from dotenv import load_dotenv
from web3 import Web3


# ── Paths ─────────────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ARTIFACTS_DIR = os.path.join(SCRIPT_DIR, "deploy", "artifacts")
ABI_PATH = os.path.join(ARTIFACTS_DIR, "TokenFactory.abi.json")
ADDR_PATH = os.path.join(ARTIFACTS_DIR, "TokenFactory.address.txt")


def load_env() -> tuple[str, str]:
    """Load environment variables."""
    load_dotenv()
    rpc = os.getenv("RPC_URL", "")
    pk = os.getenv("PRIVATE_KEY", "")
    if pk and not pk.startswith("0x"):
        pk = "0x" + pk
    return rpc, pk


def load_factory_abi() -> list:
    """Load the factory ABI from the artifacts directory."""
    if not os.path.exists(ABI_PATH):
        raise SystemExit(
            f"FATAL: ABI not found at {ABI_PATH}.\n"
            "  Run deploy/deploy.py first, or check that the file exists."
        )
    with open(ABI_PATH, "r") as f:
        return json.load(f)


def load_factory_address() -> str:
    """Load the factory address from the artifacts directory."""
    if not os.path.exists(ADDR_PATH):
        return ""
    with open(ADDR_PATH, "r") as f:
        return f.read().strip()


def ensure_token_precision(supply: float) -> int:
    """Convert a whole-token supply to wei-equivalent (18 decimals)."""
    return int(supply * 10**18)


def main():
    parser = argparse.ArgumentParser(
        description="Launch a BEP-20 token with PancakeSwap liquidity via TokenFactory."
    )
    parser.add_argument("--name", required=True, help="Token name (e.g. 'My Token')")
    parser.add_argument("--symbol", required=True, help="Token symbol / ticker (e.g. 'MTK')")
    parser.add_argument(
        "--supply",
        required=True,
        type=float,
        help="Total supply in whole token units (e.g. 1000000)",
    )
    parser.add_argument(
        "--liquidity-bnb",
        required=True,
        type=float,
        help="BNB amount to provide as liquidity (e.g. 0.5)",
    )
    parser.add_argument("--factory", default=None, help="Factory contract address")
    parser.add_argument("--rpc", default=None, help="Override RPC URL")
    parser.add_argument("--private-key", default=None, help="Override private key")
    parser.add_argument("--gas", type=int, default=300_000, help="Gas limit per tx")
    parser.add_argument("--dry-run", action="store_true", help="Estimate cost without sending")
    args = parser.parse_args()

    # ── Load config ───────────────────────────────────────────────────────────
    env_rpc, env_pk = load_env()
    rpc = args.rpc or env_rpc
    pk = args.private_key or env_pk

    if not rpc:
        raise SystemExit("FATAL: no RPC URL. Set RPC_URL in .env or pass --rpc.")
    if not pk:
        raise SystemExit("FATAL: no private key. Set PRIVATE_KEY in .env or pass --private-key.")

    factory_addr = args.factory or load_factory_address()
    if not factory_addr:
        raise SystemExit(
            "FATAL: no factory address. Deploy first (deploy/deploy.py) or pass --factory."
        )

    abi = load_factory_abi()

    # ── Connect ───────────────────────────────────────────────────────────────
    w3 = Web3(Web3.HTTPProvider(rpc))
    if not w3.is_connected():
        raise SystemExit(f"FATAL: cannot connect to {rpc}")

    account = w3.eth.account.from_key(pk).address
    balance = w3.eth.get_balance(account)
    balance_eth = w3.from_wei(balance, "ether")

    print(f"[✓] Connected to {rpc}")
    print(f"[✓] Account: {account}")
    print(f"[✓] Balance: {balance_eth:.4f} BNB")
    print(f"[✓] Factory: {factory_addr}")

    liquidity_wei = w3.to_wei(args.liquidity_bnb, "ether")
    if w3.from_wei(balance, "ether") < args.liquidity_bnb * 1.01:
        raise SystemExit(
            f"FATAL: insufficient balance. Need ≥{args.liquidity_bnb * 1.01:.4f} BNB "
            f"(liquidity + fees), have {balance_eth:.4f} BNB."
        )

    # ── Build transaction ─────────────────────────────────────────────────────
    factory = w3.eth.contract(address=Web3.to_checksum_address(factory_addr), abi=abi)
    supply_wei = ensure_token_precision(args.supply)

    nonce = w3.eth.get_transaction_count(account)
    gas_price = w3.eth.gas_price

    tx = factory.functions.createToken(
        args.name,
        args.symbol,
        supply_wei,
    ).build_transaction({
        "from": account,
        "nonce": nonce,
        "gas": args.gas,
        "gasPrice": gas_price,
        "value": liquidity_wei,
    })

    # ── Dry-run ───────────────────────────────────────────────────────────────
    if args.dry_run:
        try:
            gas_est = factory.functions.createToken(
                args.name, args.symbol, supply_wei
            ).estimate_gas({
                "from": account,
                "value": liquidity_wei,
            })
        except Exception as e:
            gas_est = args.gas
            print(f"[!] Estimate failed ({e}), using --gas={args.gas}")

        total_cost = (gas_est * gas_price) + liquidity_wei
        print()
        print("=" * 60)
        print("  DRY RUN — no transaction sent")
        print(f"  Token:          {args.name} ({args.symbol})")
        print(f"  Supply:         {args.supply:,.0f} tokens")
        print(f"  Liquidity BNB:  {args.liquidity_bnb} BNB")
        print(f"  Est. gas:       {gas_est:,}")
        print(f"  Gas price:      {w3.from_wei(gas_price, 'gwei'):.2f} gwei")
        print(f"  Est. gas cost:  {w3.from_wei(gas_est * gas_price, 'ether'):.6f} BNB")
        print(f"  Total required: {w3.from_wei(total_cost, 'ether'):.4f} BNB")
        print(f"  Balance:        {balance_eth:.4f} BNB")
        print("=" * 60)
        return

    # ── Send ──────────────────────────────────────────────────────────────────
    print(f"\n[*] Creating token {args.name} ({args.symbol})...")
    print(f"[*] Sending {args.liquidity_bnb} BNB for liquidity + 0.5% dev fee ...")

    signed = w3.eth.account.sign_transaction(tx, pk)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print(f"[*] Transaction: {tx_hash.hex()}")

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)

    if receipt["status"] != 1:
        raise SystemExit(f"FATAL: transaction reverted. Receipt: {receipt}")

    print(f"[✓] Gas used: {receipt['gasUsed']:,}")
    print(f"[✓] Block: {receipt['blockNumber']}")

    # ── Parse created token from logs ─────────────────────────────────────────
    # TokenCreated(token, name, symbol, totalSupply, pair, liquidityBNB, devFee)
    token_created_event = factory.events.TokenCreated().process_receipt(receipt)

    token_address = ""
    pair_address = ""
    liquidity_used = 0
    dev_fee_paid = 0

    for event in token_created_event:
        args_ = event["args"]
        token_address = args_["token"]
        pair_address = args_["pair"]
        liquidity_used = w3.from_wei(args_["liquidityBNB"], "ether")
        dev_fee_paid = w3.from_wei(args_["devFee"], "ether")
        break

    # ── Results ───────────────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print("  🎉 TOKEN LAUNCHED SUCCESSFULLY")
    print()
    print(f"  Token:     {args.name} ({args.symbol})")
    print(f"  Supply:    {args.supply:,.0f} {args.symbol}")
    print(f"  Address:   {token_address}")
    print(f"  Pair:      {pair_address}")
    print(f"  BSC Scan:  https://bscscan.com/token/{token_address}")
    print(f"  PCS Pair:  https://pancakeswap.finance/swap?outputCurrency={token_address}")
    print()
    print(f"  Liquidity added: {liquidity_used:.4f} BNB")
    print(f"  Dev fee paid:    {dev_fee_paid:.4f} BNB (0.5%)")
    print("=" * 60)


if __name__ == "__main__":
    main()
