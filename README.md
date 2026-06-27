# BSC Token Launcher

Launch your own BEP-20 token on BSC with PancakeSwap liquidity in minutes.

## Overview

BSC Token Launcher lets you deploy a fully functional BEP-20 token on Binance Smart Chain with automatic PancakeSwap liquidity integration. No coding required — just configure your token parameters and let the contract do the work.

## Features

- **Custom BEP-20 tokens** — Set your own name, symbol, and total supply
- **Auto liquidity** — Tokens are paired with BNB on PancakeSwap automatically
- **Trackable** — All launched tokens are stored on-chain for easy lookup
- **One-click launch** — Deploy and fund liquidity in a single transaction

## Dev Fee

A **0.5% (50 bps) development fee** is charged on the BNB used for liquidity. This fee is hardcoded in the smart contract and sent directly to the dev address.

**Dev address:** `0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922`

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

Copy `.env.example` to `.env` and fill in your details:

```bash
cp .env.example .env
```

| Variable      | Description                              |
|---------------|------------------------------------------|
| `RPC_URL`     | BSC RPC endpoint (mainnet or testnet)    |
| `PRIVATE_KEY` | Wallet private key (with 0x prefix)      |

### 3. Deploy the factory contract

```bash
python deploy/deploy.py
```

This deploys `TokenFactory.sol` to the chain and prints the factory contract address. Save it.

### 4. Launch a token

```bash
python launch.py --name "My Token" --symbol "MTK" --supply 1000000 --liquidity-bnb 0.5
```

The script will:
1. Create the token via the factory
2. Fund liquidity with the specified BNB amount
3. Return the new token address and PancakeSwap pair address

### Command-line options for `launch.py`

| Option              | Required | Default | Description                          |
|---------------------|----------|---------|--------------------------------------|
| `--name`            | Yes      | —       | Token name                           |
| `--symbol`          | Yes      | —       | Token symbol                         |
| `--supply`          | Yes      | —       | Total supply (in token units)        |
| `--liquidity-bnb`   | Yes      | —       | BNB amount to pair as liquidity      |
| `--factory`         | No       | —       | Factory contract address (auto-load from env if set) |
| `--rpc`             | No       | —       | Override RPC URL                     |
| `--private-key`     | No       | —       | Override private key                 |
| `--gas`             | No       | 300000  | Gas limit per transaction            |
| `--dry-run`         | No       | false   | Estimate costs without sending       |

## Contract Architecture

```
User
  │
  ▼
TokenFactory   ← deployed once
  │
  ├── createToken(name, symbol, supply, liquidityBNB)
  │     │
  │     ├── Deploys new BEP-20 token
  │     ├── Sends 99.5% of liquidity BNB → PancakeSwap router
  │     ├── Dev receives 0.5% fee
  │     └── Stores token metadata
  │
  └── getCreatedTokens() → list of all tokens launched
```

## PancakeSwap Integration

The factory uses the **PancakeSwap V2 Router** at `0x10ED43C718714eb63d5aA57B78B54704E256024E` (BSC mainnet). For testnet, update the address in the contract to `0x9Ac64Cc6e4415144C455BD8E4837Fea55603e5c3`.

## License

MIT
