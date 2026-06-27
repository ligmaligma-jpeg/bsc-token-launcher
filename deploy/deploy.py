#!/usr/bin/env python3
"""
Deploy TokenFactory.sol to BSC.

Usage:
    python deploy/deploy.py

Environment variables (loaded from .env or system):
    RPC_URL      - BSC RPC endpoint (required)
    PRIVATE_KEY  - Deployer wallet private key with 0x prefix (required)

You can also pass them inline:
    RPC_URL=https://bsc-dataseed.binance.org/ PRIVATE_KEY=0x... python deploy/deploy.py
"""

import os
import sys
import json

from dotenv import load_dotenv
from solcx import compile_standard, install_solc
from web3 import Web3


def load_env() -> tuple[str, str]:
    """Load and validate required environment variables."""
    load_dotenv()
    rpc = os.getenv("RPC_URL")
    pk = os.getenv("PRIVATE_KEY")
    if not rpc:
        raise SystemExit("FATAL: RPC_URL not set. Create a .env file (see .env.example).")
    if not pk:
        raise SystemExit("FATAL: PRIVATE_KEY not set. Create a .env file (see .env.example).")
    if not pk.startswith("0x"):
        pk = "0x" + pk
    return rpc, pk


def ensure_solc(version: str = "0.8.19") -> None:
    """Install solc version if not already present."""
    from solcx import get_installed_solc_versions
    installed = get_installed_solc_versions()
    installed_str = [str(v) for v in installed]
    if version not in installed_str:
        print(f"[*] Installing solc {version} ...")
        install_solc(version)
    else:
        print(f"[✓] solc {version} already installed")


def compile_contract() -> dict:
    """Compile TokenFactory.sol and return the combined JSON output."""
    contract_path = os.path.join(os.path.dirname(__file__), "..", "contracts", "TokenFactory.sol")
    if not os.path.exists(contract_path):
        raise SystemExit(f"FATAL: contract file not found at {contract_path}")

    print(f"[*] Compiling {contract_path} ...")
    with open(contract_path, "r") as f:
        source = f.read()

    compiled = compile_standard(
        {
            "language": "Solidity",
            "sources": {"TokenFactory.sol": {"content": source}},
            "settings": {
                "optimizer": {"enabled": True, "runs": 200},
                "outputSelection": {
                    "*": {"*": ["abi", "evm.bytecode"]}
                },
            },
        },
        solc_version="0.8.19",
    )
    return compiled


def deploy(w3: Web3, account: str, compiled: dict) -> str:
    """Deploy TokenFactory and return its address."""
    contract_data = compiled["contracts"]["TokenFactory.sol"]["TokenFactory"]
    abi = contract_data["abi"]
    bytecode = contract_data["evm"]["bytecode"]["object"]

    Factory = w3.eth.contract(abi=abi, bytecode=bytecode)

    # Estimate gas
    print("[*] Estimating gas for deployment ...")
    try:
        gas_estimate = Factory.constructor().estimate_gas({"from": account})
    except Exception as e:
        print(f"[!] Gas estimation failed ({e}), using default 3M")
        gas_estimate = 3_000_000

    tx = Factory.constructor().build_transaction({
        "from": account,
        "nonce": w3.eth.get_transaction_count(account),
        "gas": gas_estimate,
        "gasPrice": w3.eth.gas_price,
    })

    signed = w3.eth.account.sign_transaction(tx, os.getenv("PRIVATE_KEY"))
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print(f"[*] Deployment tx: {tx_hash.hex()}")

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    address = receipt["contractAddress"]
    print(f"[✓] TokenFactory deployed at: {address}")
    print(f"[✓] Gas used: {receipt['gasUsed']}")

    # Write ABI to disk for reuse
    out_dir = os.path.join(os.path.dirname(__file__), "..", "deploy", "artifacts")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "TokenFactory.abi.json"), "w") as f:
        json.dump(abi, f, indent=2)
    with open(os.path.join(out_dir, "TokenFactory.address.txt"), "w") as f:
        f.write(address)
    print(f"[✓] ABI saved to deploy/artifacts/TokenFactory.abi.json")
    print(f"[✓] Address saved to deploy/artifacts/TokenFactory.address.txt")

    return address


def main():
    rpc, pk = load_env()
    w3 = Web3(Web3.HTTPProvider(rpc))
    if not w3.is_connected():
        raise SystemExit("FATAL: cannot connect to RPC endpoint")

    account = w3.eth.account.from_key(pk).address
    balance = w3.eth.get_balance(account)
    print(f"[✓] Connected to {rpc}")
    print(f"[✓] Deployer account: {account}")
    print(f"[✓] Balance: {w3.from_wei(balance, 'ether'):.4f} BNB")

    if balance == 0:
        raise SystemExit("FATAL: deployer has no BNB. Fund the wallet first.")

    ensure_solc()
    compiled = compile_contract()
    address = deploy(w3, account, compiled)

    print()
    print("=" * 60)
    print(f"  TokenFactory address: {address}")
    print(f"  Save this address — you'll need it for launch.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
