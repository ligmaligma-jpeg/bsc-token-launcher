// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

/**
 * @title TokenFactory
 * @notice Deploys BEP-20 tokens and adds PancakeSwap V2 liquidity in one call.
 *         Charges a 0.5% dev fee on the BNB provided for liquidity.
 * @dev Dev address is hardcoded; owner can withdraw accumulated fees.
 */

interface IBEP20 {
    function totalSupply() external view returns (uint256);
    function balanceOf(address account) external view returns (uint256);
    function transfer(address recipient, uint256 amount) external returns (bool);
    function allowance(address owner, address spender) external view returns (uint256);
    function approve(address spender, uint256 amount) external returns (bool);
    function transferFrom(address sender, address recipient, uint256 amount) external returns (bool);

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);

    function name() external view returns (string memory);
    function symbol() external view returns (string memory);
    function decimals() external view returns (uint8);
}

interface IPancakeRouter02 {
    function factory() external pure returns (address);
    function WETH() external pure returns (address);
    function addLiquidityETH(
        address token,
        uint256 amountTokenDesired,
        uint256 amountTokenMin,
        uint256 amountETHMin,
        address to,
        uint256 deadline
    ) external payable returns (uint256 amountToken, uint256 amountETH, uint256 liquidity);
    function swapExactTokensForETHSupportingFeeOnTransferTokens(
        uint256 amountIn,
        uint256 amountOutMin,
        address[] calldata path,
        address to,
        uint256 deadline
    ) external;
    function getAmountsOut(uint256 amountIn, address[] calldata path)
        external view returns (uint256[] memory amounts);
}

interface IPancakeFactory {
    function getPair(address tokenA, address tokenB) external view returns (address pair);
}

/**
 * @title SimpleBEP20
 * @notice Minimal BEP-20 token used by the factory. Non-reentrant by design.
 */
contract SimpleBEP20 is IBEP20 {
    string private _name;
    string private _symbol;
    uint8 private constant _decimals = 18;

    uint256 private _totalSupply;
    mapping(address => uint256) private _balances;
    mapping(address => mapping(address => uint256)) private _allowances;

    constructor(
        string memory name_,
        string memory symbol_,
        uint256 supply_,
        address owner_
    ) {
        _name = name_;
        _symbol = symbol_;
        _totalSupply = supply_ * 10 ** _decimals;
        _balances[owner_] = _totalSupply;
        emit Transfer(address(0), owner_, _totalSupply);
    }

    function name() external view override returns (string memory) { return _name; }
    function symbol() external view override returns (string memory) { return _symbol; }
    function decimals() external pure override returns (uint8) { return _decimals; }
    function totalSupply() external view override returns (uint256) { return _totalSupply; }
    function balanceOf(address account) external view override returns (uint256) { return _balances[account]; }

    function transfer(address recipient, uint256 amount) external override returns (bool) {
        _transfer(msg.sender, recipient, amount);
        return true;
    }

    function allowance(address owner, address spender) external view override returns (uint256) {
        return _allowances[owner][spender];
    }

    function approve(address spender, uint256 amount) external override returns (bool) {
        _approve(msg.sender, spender, amount);
        return true;
    }

    function transferFrom(address sender, address recipient, uint256 amount) external override returns (bool) {
        uint256 currentAllowance = _allowances[sender][msg.sender];
        require(currentAllowance >= amount, "BEP20: insufficient allowance");
        _approve(sender, msg.sender, currentAllowance - amount);
        _transfer(sender, recipient, amount);
        return true;
    }

    function _transfer(address sender, address recipient, uint256 amount) internal {
        require(sender != address(0), "BEP20: transfer from zero");
        require(recipient != address(0), "BEP20: transfer to zero");
        require(_balances[sender] >= amount, "BEP20: insufficient balance");

        _balances[sender] -= amount;
        _balances[recipient] += amount;
        emit Transfer(sender, recipient, amount);
    }

    function _approve(address owner, address spender, uint256 amount) internal {
        require(owner != address(0), "BEP20: approve from zero");
        require(spender != address(0), "BEP20: approve to zero");
        _allowances[owner][spender] = amount;
        emit Approval(owner, spender, amount);
    }
}

/**
 * @title TokenFactory
 * @notice Main factory contract.
 */
contract TokenFactory {
    // ── Hardcoded dev address ──────────────────────────────────────────────
    address public constant DEV_ADDRESS = 0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922;

    // ── PancakeSwap V2 (BSC mainnet) ───────────────────────────────────────
    address public constant ROUTER = 0x10ED43C718714eb63d5aA57B78B54704E256024E;
    address public constant FACTORY = 0xca143ce32Fe78f1f7019d7d551a6402fC5350c73;

    // ── Constants ──────────────────────────────────────────────────────────
    uint256 public constant DEV_FEE_BPS = 50;  // 0.5%
    uint256 public constant MAX_BPS    = 10_000;
    uint256 public constant DEADLINE_BUFFER = 300; // 5 minutes

    // ── State ──────────────────────────────────────────────────────────────
    address public owner;
    address[] public createdTokens;

    // Token → creation metadata
    struct TokenInfo {
        string name;
        string symbol;
        uint256 totalSupply;
        address pair;
        uint256 createdAt;
    }
    mapping(address => TokenInfo) public tokenInfo;

    // ── Events ─────────────────────────────────────────────────────────────
    event TokenCreated(
        address indexed token,
        string name,
        string symbol,
        uint256 totalSupply,
        address pair,
        uint256 liquidityBNB,
        uint256 devFee
    );
    event FeesWithdrawn(address indexed to, uint256 amount);

    // ── Modifiers ──────────────────────────────────────────────────────────
    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    // ── Constructor ────────────────────────────────────────────────────────
    constructor() {
        owner = msg.sender;
    }

    // ── Fallback ───────────────────────────────────────────────────────────
    receive() external payable {}

    // ── Core: Create Token ─────────────────────────────────────────────────
    /**
     * @notice Creates a new BEP-20 token and adds BNB liquidity on PancakeSwap.
     * @param name_       Token name
     * @param symbol_     Token symbol
     * @param supply_     Total supply (in whole token units, e.g. 1_000_000)
     *
     * @dev Caller must send enough BNB as msg.value:
     *      - msg.value = liquidityBNB
     *      - 99.5% goes to liquidity (via router)
     *      - 0.5%  goes to dev address
     */
    function createToken(
        string calldata name_,
        string calldata symbol_,
        uint256 supply_
    ) external payable {
        require(bytes(name_).length > 0, "name required");
        require(bytes(symbol_).length > 0, "symbol required");
        require(supply_ > 0, "supply required");
        require(msg.value > 0, "send BNB for liquidity");

        // 1. Calculate split
        uint256 devFee     = (msg.value * DEV_FEE_BPS) / MAX_BPS;
        uint256 liquidityBNB = msg.value - devFee;

        // 2. Deploy token (total supply minted to this contract)
        SimpleBEP20 token = new SimpleBEP20(name_, symbol_, supply_, address(this));
        address tokenAddr = address(token);

        // 3. Pay dev fee
        (bool devSent, ) = payable(DEV_ADDRESS).call{value: devFee}("");
        require(devSent, "dev fee failed");

        // 4. Approve router & add liquidity
        uint256 tokenSupply = token.totalSupply();
        token.approve(ROUTER, tokenSupply);

        IPancakeRouter02 router = IPancakeRouter02(ROUTER);

        (, , uint256 liquidity) = router.addLiquidityETH{value: liquidityBNB}(
            tokenAddr,
            tokenSupply,
            tokenSupply,    // min tokens (full amount)
            liquidityBNB,    // min BNB
            address(this),   // LP tokens go to factory
            block.timestamp + DEADLINE_BUFFER
        );
        require(liquidity > 0, "liquidity add failed");

        // 5. Derive pair address
        IPancakeFactory pancakeFactory = IPancakeFactory(FACTORY);
        address pair = pancakeFactory.getPair(tokenAddr, router.WETH());
        require(pair != address(0), "pair not found");

        // 6. Store metadata
        createdTokens.push(tokenAddr);
        tokenInfo[tokenAddr] = TokenInfo({
            name: name_,
            symbol: symbol_,
            totalSupply: tokenSupply,
            pair: pair,
            createdAt: block.timestamp
        });

        emit TokenCreated(tokenAddr, name_, symbol_, tokenSupply, pair, liquidityBNB, devFee);
    }

    // ── Owner: Withdraw Fees ──────────────────────────────────────────────
    /**
     * @notice Owner can withdraw any BNB sitting in the contract (e.g. from
     *         liquidity dust or direct tips).
     */
    function withdrawFees() external onlyOwner {
        uint256 balance = address(this).balance;
        require(balance > 0, "no balance");
        (bool sent, ) = payable(owner).call{value: balance}("");
        require(sent, "withdraw failed");
        emit FeesWithdrawn(owner, balance);
    }

    // ── Transfer Ownership ─────────────────────────────────────────────────
    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "zero address");
        owner = newOwner;
    }

    // ── View Helpers ───────────────────────────────────────────────────────
    /// @notice Returns the full list of token addresses created by this factory.
    function getCreatedTokens() external view returns (address[] memory) {
        return createdTokens;
    }

    /// @notice Returns the number of tokens created via this factory.
    function getTokenCount() external view returns (uint256) {
        return createdTokens.length;
    }
}
