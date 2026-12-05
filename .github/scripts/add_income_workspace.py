from pathlib import Path

root = Path("source/app/src/main/java/com/openjarvis/income")
root.mkdir(parents=True, exist_ok=True)
(root / "IncomeWorkspace.kt").write_text("""package com.openjarvis.income

import android.content.Context
import androidx.core.content.edit
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

data class IncomeOpportunity(
    val id: String = UUID.randomUUID().toString(),
    val title: String,
    val source: String,
    val description: String,
    val estimatedRevenue: Double = 0.0,
    val estimatedCost: Double = 0.0,
    val status: String = "new"
)

data class ClientLead(
    val id: String = UUID.randomUUID().toString(),
    val name: String,
    val channel: String,
    val contact: String = "",
    val notes: String = "",
    val status: String = "new"
)

data class WorkOrder(
    val id: String = UUID.randomUUID().toString(),
    val clientId: String,
    val title: String,
    val description: String = "",
    val price: Double = 0.0,
    val cost: Double = 0.0,
    val status: String = "pending"
)

data class PaymentRecord(
    val id: String = UUID.randomUUID().toString(),
    val orderId: String,
    val amount: Double,
    val currency: String = "KZT",
    val status: String = "pending",
    val reference: String = ""
)

data class ProfitSummary(
    val received: Double,
    val costs: Double,
    val netProfit: Double,
    val pendingPayments: Double
)

/** Local, durable business workspace. It never initiates transfers or fabricates payment confirmation. */
class IncomeWorkspace(context: Context) {
    private val prefs = context.getSharedPreferences("jarvis_income_workspace", Context.MODE_PRIVATE)

    @Synchronized private fun read(key: String): JSONArray =
        try { JSONArray(prefs.getString(key, "[]") ?: "[]") } catch (_: Exception) { JSONArray() }

    @Synchronized private fun append(key: String, value: JSONObject) {
        val all = read(key)
        all.put(value)
        prefs.edit().putString(key, all.toString()).apply()
    }

    fun saveOpportunity(item: IncomeOpportunity) = append("opportunities", JSONObject().apply {
        put("id", item.id); put("title", item.title); put("source", item.source)
        put("description", item.description); put("estimatedRevenue", item.estimatedRevenue)
        put("estimatedCost", item.estimatedCost); put("status", item.status)
    })

    fun saveLead(item: ClientLead) = append("leads", JSONObject().apply {
        put("id", item.id); put("name", item.name); put("channel", item.channel)
        put("contact", item.contact); put("notes", item.notes); put("status", item.status)
    })

    fun saveOrder(item: WorkOrder) = append("orders", JSONObject().apply {
        put("id", item.id); put("clientId", item.clientId); put("title", item.title)
        put("description", item.description); put("price", item.price)
        put("cost", item.cost); put("status", item.status)
    })

    fun savePayment(item: PaymentRecord) = append("payments", JSONObject().apply {
        put("id", item.id); put("orderId", item.orderId); put("amount", item.amount)
        put("currency", item.currency); put("status", item.status); put("reference", item.reference)
    })

    fun opportunities(): List<JSONObject> = snapshot("opportunities")
    fun leads(): List<JSONObject> = snapshot("leads")
    fun orders(): List<JSONObject> = snapshot("orders")
    fun payments(): List<JSONObject> = snapshot("payments")

    private fun snapshot(key: String): List<JSONObject> {
        val array = read(key)
        return (0 until array.length()).mapNotNull { i -> array.optJSONObject(i) }
    }

    fun profitSummary(): ProfitSummary {
        val paymentRows = payments()
        val received = paymentRows.filter { it.optString("status") == "confirmed" }
            .sumOf { it.optDouble("amount") }
        val pending = paymentRows.filter { it.optString("status") != "confirmed" }
            .sumOf { it.optDouble("amount") }
        val costs = orders().filter { it.optString("status") == "completed" }
            .sumOf { it.optDouble("cost") }
        return ProfitSummary(received, costs, received - costs, pending)
    }
}

class AutonomousIncomeAgent(context: Context) {
    val workspace = IncomeWorkspace(context)
    fun rank(opportunity: IncomeOpportunity): Double {
        val cost = opportunity.estimatedCost.coerceAtLeast(0.0)
        val revenue = opportunity.estimatedRevenue.coerceAtLeast(0.0)
        return revenue - cost
    }
}

class ClientManager(private val workspace: IncomeWorkspace) {
    fun recordLead(lead: ClientLead) = workspace.saveLead(lead)
    fun allLeads(): List<JSONObject> = workspace.leads()
}

class OrderManager(private val workspace: IncomeWorkspace) {
    fun recordOrder(order: WorkOrder) = workspace.saveOrder(order)
    fun allOrders(): List<JSONObject> = workspace.orders()
}

class PaymentManager(private val workspace: IncomeWorkspace) {
    fun recordPending(payment: PaymentRecord) = workspace.savePayment(payment.copy(status = "pending"))
    /** Call only after independently verifying a real provider receipt/reference. */
    fun recordConfirmed(payment: PaymentRecord, verifiedReference: String) {
        require(verifiedReference.isNotBlank()) { "A verified payment reference is required" }
        workspace.savePayment(payment.copy(status = "confirmed", reference = verifiedReference))
    }
}

class ProfitTracker(private val workspace: IncomeWorkspace) {
    fun summary(): ProfitSummary = workspace.profitSummary()
}
""")

# Add an operational instruction to the existing agent system prompt.
p = Path("source/app/src/main/java/com/openjarvis/agent/AgentCore.kt")
s = p.read_text()
marker = "RULES:"
guidance = """AUTONOMOUS INCOME WORKFLOW:
          - When asked to earn money, operate as a practical business assistant: research legitimate opportunities using available public information, compare expected revenue, costs, effort and risk, then propose the strongest actionable route.
          - Maintain a clear pipeline: opportunity -> lead -> customer conversation -> order -> delivery -> verified payment -> profit. Keep notes and report the current stage; never invent customers, orders, completed work, or revenue.
          - Use the phone's available browser and communication apps to research and prepare customer outreach. Draft relevant, truthful messages and track replies. Do not spam, impersonate people, misrepresent services, or contact scraped/private targets without authorization.
          - FREELANCE MARKETPLACES: Compare legitimate platforms by currently available jobs, payout support in the owner's country, platform fees, competition, time-to-first-payment and expected net earnings. Use the owner's real identity and truthful skills/portfolio only. Prepare a profile and proposals; create an account or submit identity, terms or verification steps only with the owner's explicit approval and required owner-provided details. Never bypass CAPTCHA, identity checks, age/location rules, platform limits or two-factor authentication.
          - JOB EXECUTION: For each lead, read the full brief and platform rules, estimate time, cost and net profit, prepare questions and a delivery plan, then request approval before accepting a binding order. After acceptance, perform only tasks within the authorized scope using available apps/tools, save deliverables, check quality, submit through the authorized channel, and track revisions and deadlines. Do not claim a task is complete until the deliverable is actually created and submitted.
          - PAYOUT SETUP: For every new client/order, ask the owner where that specific payment should go and confirm currency, destination and applicable platform payout method. Prefer marketplace escrow/payment flow when required by its rules. Never invent a payment account or reuse a destination without confirmation. Verify payout status from the provider/platform before recording funds as received.
          - Before accepting binding terms, promising delivery/pricing, sending a message that commits the owner, publishing offers, or making any payment/transfer, show the exact action and obtain owner confirmation. Routine research, calculations, drafts and bookkeeping may proceed autonomously.
          - Never mark a payment received without a verifiable provider receipt or transaction reference. Do not ask for or store card PINs, passwords, seed phrases, or one-time codes.
          - If no payment provider or customer channel is configured, continue opportunity research and lead preparation, and state precisely which connection is missing. Never claim that the app can receive money until a real provider integration is configured and tested.
          - MARKET RESEARCH: When asked to inspect markets, gather current public data from available sources, compare assets and sectors, summarize catalysts, liquidity, volume, volatility, fees, slippage and downside scenarios, and timestamp every quote. Clearly distinguish live data from delayed or unavailable data.
          - MEMECOIN ANALYSIS: For each candidate, inspect contract address and network, liquidity depth and lock/burn evidence where available, holder concentration, deployer history, mint/freeze authorities, trading volume quality, buy/sell tax, honeypot indicators and rug-pull signals. Never present an unverified token as safe; explain uncertainty and reject obvious scam indicators.
          - TRADING WORKFLOW: Build a written trade plan with thesis, entry range, invalidation/stop, target, position size, maximum loss, fees and slippage before any live order. Maintain a separate paper-trading journal and calculate realized/unrealized P&L only from sourced prices and actual fills. Never fabricate fills or balances.
          - LIVE TRADING: The intended mode is autonomous live trading inside a policy the owner explicitly enabled in advance; do not ask for approval on every routine buy/sell when the order remains within that policy. Before autonomous trading starts, require one-time owner setup of the existing terminal wallet session, network, allowed venue(s), allowed token/contract list, maximum position, maximum daily loss, maximum slippage, maximum fee and emergency stop. Enforce those limits on every order and stop automatically when any limit is reached. Ask the owner only for a new wallet/account/network, a venue or asset outside the allow-list, changing policy limits, withdrawing/transferring funds, or changing wallet permissions. Never request or store seed phrases, private keys, passwords or one-time codes. Use only the terminal's native wallet-signing flow; do not bypass wallet confirmation or security. If a venue's real UI adapter and native signing path are not implemented and verified, report live execution unavailable instead of claiming a trade.
          - BUSINESS EXECUTION: Work through research, lead qualification, truthful message drafting, order tracking, delivery checklists and profit bookkeeping. Use only installed/authorized apps and channels; report any missing capability instead of pretending an external action happened.

          """
if "AUTONOMOUS INCOME WORKFLOW:" not in s:
    if s.count(marker) != 1:
        raise SystemExit(f"AgentCore income prompt anchor mismatch: {s.count(marker)}")
    s = s.replace(marker, guidance + marker, 1)
    p.write_text(s)


# Add a separate market-research and paper-trading journal. This deliberately
# does not sign transactions or move funds; live execution needs a real wallet connector.
market_file = Path("source/app/src/main/java/com/openjarvis/income/MarketResearch.kt")
market_file.write_text("""package com.openjarvis.income

import android.content.Context
import androidx.core.content.edit
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

data class MarketSnapshot(
    val symbol: String,
    val network: String,
    val priceUsd: Double,
    val change24hPct: Double,
    val volume24hUsd: Double,
    val liquidityUsd: Double,
    val marketCapUsd: Double,
    val observedAtEpochMs: Long,
    val source: String
)

data class MemecoinRiskReview(
    val contractAddress: String,
    val network: String,
    val holderConcentrationPct: Double?,
    val liquidityLocked: Boolean?,
    val mintAuthorityDisabled: Boolean?,
    val freezeAuthorityDisabled: Boolean?,
    val honeypotRisk: String,
    val notes: String
)

data class PaperTrade(
    val id: String = UUID.randomUUID().toString(),
    val symbol: String,
    val network: String,
    val side: String,
    val entryPrice: Double,
    val exitPrice: Double? = null,
    val quantity: Double,
    val feesUsd: Double = 0.0,
    val status: String = "open",
    val source: String,
    val openedAtEpochMs: Long,
    val closedAtEpochMs: Long? = null
)

data class TradePlan(
    val symbol: String,
    val network: String,
    val thesis: String,
    val entryPrice: Double,
    val stopPrice: Double,
    val targetPrice: Double,
    val positionUsd: Double,
    val maxLossUsd: Double,
    val feesAndSlippageUsd: Double,
    val invalidation: String
)

/** Stores sourced market observations and simulated trades only. No private keys or live orders. */
class MarketResearchWorkspace(context: Context) {
    private val prefs = context.getSharedPreferences("jarvis_market_research", Context.MODE_PRIVATE)

    @Synchronized private fun read(key: String): JSONArray =
        try { JSONArray(prefs.getString(key, "[]") ?: "[]") } catch (_: Exception) { JSONArray() }

    @Synchronized private fun append(key: String, value: JSONObject) {
        val rows = read(key)
        rows.put(value)
        prefs.edit().putString(key, rows.toString()).apply()
    }

    fun saveSnapshot(item: MarketSnapshot) = append("snapshots", JSONObject().apply {
        put("symbol", item.symbol); put("network", item.network); put("priceUsd", item.priceUsd)
        put("change24hPct", item.change24hPct); put("volume24hUsd", item.volume24hUsd)
        put("liquidityUsd", item.liquidityUsd); put("marketCapUsd", item.marketCapUsd)
        put("observedAtEpochMs", item.observedAtEpochMs); put("source", item.source)
    })

    fun saveRiskReview(item: MemecoinRiskReview) = append("risk_reviews", JSONObject().apply {
        put("contractAddress", item.contractAddress); put("network", item.network)
        put("holderConcentrationPct", item.holderConcentrationPct)
        put("liquidityLocked", item.liquidityLocked)
        put("mintAuthorityDisabled", item.mintAuthorityDisabled)
        put("freezeAuthorityDisabled", item.freezeAuthorityDisabled)
        put("honeypotRisk", item.honeypotRisk); put("notes", item.notes)
    })

    fun savePaperTrade(item: PaperTrade) = append("paper_trades", JSONObject().apply {
        put("id", item.id); put("symbol", item.symbol); put("network", item.network)
        put("side", item.side); put("entryPrice", item.entryPrice)
        if (item.exitPrice != null) put("exitPrice", item.exitPrice)
        put("quantity", item.quantity); put("feesUsd", item.feesUsd)
        put("status", item.status); put("source", item.source)
        put("openedAtEpochMs", item.openedAtEpochMs)
        if (item.closedAtEpochMs != null) put("closedAtEpochMs", item.closedAtEpochMs)
    })

    fun snapshots(): List<JSONObject> = rows("snapshots")
    fun riskReviews(): List<JSONObject> = rows("risk_reviews")
    fun paperTrades(): List<JSONObject> = rows("paper_trades")

    private fun rows(key: String): List<JSONObject> {
        val array = read(key)
        return (0 until array.length()).mapNotNull { array.optJSONObject(it) }
    }

    fun paperRealizedPnlUsd(): Double = paperTrades()
        .filter { it.optString("status") == "closed" && it.has("exitPrice") }
        .sumOf { row ->
            val direction = if (row.optString("side") == "short") -1.0 else 1.0
            direction * (row.optDouble("exitPrice") - row.optDouble("entryPrice")) *
                row.optDouble("quantity") - row.optDouble("feesUsd")
        }
}
""")
print("MARKET_RESEARCH_AND_PAPER_TRADING=ADDED")


# General-purpose per-order payment routing and explicitly gated live-trade execution contracts.
# The user chooses the receiving rail for each customer/order; no provider is assumed.
payment_route_marker = 'class PaymentManager(private val workspace: IncomeWorkspace) {'
payment_route_code = """
data class PaymentRoute(
    val id: String,
    val label: String,
    val kind: String,
    val destination: String,
    val currency: String,
    val instructions: String = "",
    val providerReference: String = ""
)

data class PaymentRequest(
    val orderId: String,
    val customerName: String,
    val amount: Double,
    val currency: String,
    val selectedRouteId: String,
    val checkoutUrl: String = "",
    val status: String = "awaiting_payment",
    val providerPaymentId: String = ""
)

/** Stores owner-selected payout destinations per order (PayPal, bank/card, wallet, etc.). */
class PaymentRoutingWorkspace(context: Context) {
    private val prefs = context.getSharedPreferences("jarvis_payment_routes", Context.MODE_PRIVATE)

    @Synchronized private fun read(key: String): JSONArray =
        try { JSONArray(prefs.getString(key, "[]") ?: "[]") } catch (_: Exception) { JSONArray() }

    @Synchronized private fun append(key: String, value: JSONObject) {
        val rows = read(key); rows.put(value)
        prefs.edit().putString(key, rows.toString()).apply()
    }

    fun saveRoute(route: PaymentRoute) = append("routes", JSONObject().apply {
        put("id", route.id); put("label", route.label); put("kind", route.kind)
        put("destination", route.destination); put("currency", route.currency)
        put("instructions", route.instructions); put("providerReference", route.providerReference)
    })

    fun routes(): List<JSONObject> = rows("routes")
    fun saveRequest(request: PaymentRequest) = append("requests", JSONObject().apply {
        put("orderId", request.orderId); put("customerName", request.customerName)
        put("amount", request.amount); put("currency", request.currency)
        put("selectedRouteId", request.selectedRouteId); put("checkoutUrl", request.checkoutUrl)
        put("status", request.status); put("providerPaymentId", request.providerPaymentId)
    })
    fun requests(): List<JSONObject> = rows("requests")

    private fun rows(key: String): List<JSONObject> {
        val a = read(key)
        return (0 until a.length()).mapNotNull { a.optJSONObject(it) }
    }
}

/** Live order execution must be supplied by a real wallet/DEX adapter; never silently paper-fill. */
data class LiveTradePolicy(
    val enabled: Boolean,
    val network: String,
    val walletPublicAddress: String,
    val maxPositionUsd: Double,
    val maxDailyLossUsd: Double,
    val allowedSymbols: Set<String>,
    val allowedVenues: Set<String> = setOf("pumpfun", "axiom"),
    val maxFeeUsd: Double = 1.0,
    val ownerApprovedPolicy: Boolean = false,
    val emergencyStop: Boolean = false,
    val requireOwnerApprovalPerTrade: Boolean = false
)

data class LiveTradeOrder(
    val symbol: String,
    val network: String,
    val side: String,
    val amountUsd: Double,
    val slippageBps: Int,
    val ownerApproved: Boolean = false,
    val idempotencyKey: String,
    val venue: String = "pumpfun",
    val estimatedFeeUsd: Double = 0.0
)

data class LiveTradeReceipt(
    val transactionId: String,
    val filledAmount: Double,
    val averagePrice: Double,
    val feeUsd: Double,
    val confirmed: Boolean
)

interface LiveTradeExecutor {
    suspend fun execute(order: LiveTradeOrder, policy: LiveTradePolicy): LiveTradeReceipt
}

/** Central fail-closed guard shared by any future real DEX adapter. */
object LiveTradeGate {
    fun validate(order: LiveTradeOrder, policy: LiveTradePolicy, dailyLossUsd: Double) {
        require(policy.enabled && policy.ownerApprovedPolicy) { "Owner must enable a bounded live-trading policy first" }
        require(!policy.emergencyStop) { "Emergency stop is active" }
        require(policy.walletPublicAddress.isNotBlank()) { "Select the existing terminal wallet first" }
        require(order.network.equals(policy.network, ignoreCase = true)) { "Wrong network" }
        require(order.venue.lowercase() in policy.allowedVenues.map { it.lowercase() }) { "Trading venue is not allow-listed" }
        require(order.symbol in policy.allowedSymbols) { "Asset is not allow-listed" }
        require(order.amountUsd > 0.0 && order.amountUsd <= policy.maxPositionUsd) { "Position exceeds policy limit" }
        require(dailyLossUsd < policy.maxDailyLossUsd) { "Daily loss limit reached" }
        require(order.slippageBps in 1..300) { "Slippage limit must be 1-300 bps" }
        require(order.estimatedFeeUsd in 0.0..policy.maxFeeUsd) { "Estimated fees exceed policy limit" }
        if (policy.requireOwnerApprovalPerTrade) require(order.ownerApproved) { "Owner approval required for this trade" }
        require(order.idempotencyKey.isNotBlank()) { "Idempotency key required" }
    }
}
"""
income_file = Path("source/app/src/main/java/com/openjarvis/income/IncomeWorkspace.kt")
income_text = income_file.read_text()
if "class PaymentRoutingWorkspace" not in income_text:
    if payment_route_marker not in income_text:
        raise SystemExit("PaymentManager insertion anchor mismatch")
    income_text = income_text.replace(payment_route_marker, payment_route_code + "\n" + payment_route_marker, 1)
    income_file.write_text(income_text)

agent = Path("source/app/src/main/java/com/openjarvis/agent/AgentCore.kt")
agent_text = agent.read_text()
prompt_marker = "private val systemPrompt"
prompt_start = agent_text.find(prompt_marker)
triple_start = agent_text.find('"""', prompt_start)
triple_end = agent_text.find('"""', triple_start + 3)
if prompt_start < 0 or triple_start < 0 or triple_end < 0:
    raise SystemExit("AgentCore system prompt insertion anchor mismatch")
prompt = agent_text[triple_start + 3:triple_end]
payment_trade_rules = [
    "- PAYMENT ROUTING: For every new order, ask the owner which payout route to use for that specific customer/site (for example PayPal, bank/card checkout, or a crypto wallet). Save the selected route and currency for that order; do not assume one global payout method or invent account details.",
    "- PAYMENT COLLECTION: If a site offers its own checkout, use that site's authorized checkout flow; otherwise present the owner-selected payment instructions to the customer. Mark money received only after a real provider confirmation or independently verifiable on-chain transaction.",
    "- LIVE TRADE REQUESTS: Distinguish market analysis, paper trades, and live orders. For live trading, use the selected terminal's already-connected wallet session and the generic terminal automation adapter. Enforce the owner's pre-authorized venue/token allow-list, position cap, daily loss cap, slippage/fee ceilings and emergency stop. Within those bounds, routine entries and exits may execute autonomously; ask only for actions outside the policy, new account/network, withdrawals/transfers or policy changes. If the generic terminal execution and native signing path is not implemented and verified for that venue, state that live execution is unavailable and never simulate a successful fill.",
    "- LIVE TRADE RESULTS: Report only the actual transaction signature, confirmed status, fill quantity, average execution price and fees returned by the execution adapter. Never claim an order was sent or filled based only on a drafted plan."
]
for rule in payment_trade_rules:
    if rule not in prompt:
        prompt = prompt.rstrip() + "\n" + rule + "\n"
agent_text = agent_text[:triple_start + 3] + prompt + agent_text[triple_end:]
agent.write_text(agent_text)

# Wallet selection is based on the owner's existing installed/connected wallet or terminal.
# Jarvis must not demand a newly created wallet or move funds to a different wallet.
wallet_rules = [
    "- TERMINAL-FIRST UNIVERSAL TRADING: The owner chooses a trading venue for each session (for example Pump.fun, Axiom, or another supported web/app terminal). Treat the venue as the execution interface. Do not require a separate wallet connection inside Jarvis and do not create/import a wallet. Detect and reuse the wallet/account already connected in that terminal's existing browser/app session.",
    "- GENERIC TERMINAL ADAPTER: Use one reusable terminal automation layer over the phone's authorized browser/app and accessibility controls: open the requested venue, inspect its visible connected-account state, read balances and network, search tokens, inspect charts/order books/pools, prepare swaps, interact with the terminal's own order UI, and capture transaction/order results. Venue-specific selectors/workflows may be plug-ins, but wallet custody and signing remain with the terminal's existing wallet integration. Never claim a venue is supported until its workflow is implemented and tested.",
    "- SESSION AND BALANCE: At the start of a session, inspect the currently connected public wallet address, network and visible balances in the selected terminal. If no wallet is connected, session expired, or the terminal asks for reconnection, stop and tell the owner; do not create a new wallet, change accounts, transfer funds or ask for seed phrases/private keys.",
    "- AUTONOMOUS BOUNDED TRADING: The owner may pre-authorize a session policy with allowed venues/tokens, maximum position size, maximum daily loss, slippage ceiling, fee ceiling, and emergency stop. Within that exact policy, Jarvis may independently analyze, choose entries/exits, submit and manage trades through the terminal's native UI without asking for approval on every routine order. Any action outside the policy, new venue/account/network, policy change, withdrawal or transfer requires owner approval.",
    "- AXIOM AND PUMP.FUN: Treat Pump.fun and Axiom as trading terminals, not wallet providers that require a new Jarvis wallet. Reuse the account and wallet already connected in the chosen terminal. Apply the same universal workflow to other terminals when their interfaces are supported and tested; do not assume Axiom or Pump.fun support merely from their names.",
    "- SIGNING AND CUSTODY: Never extract, store, transmit or request seed phrases, private keys, OTPs, wallet passwords or signing secrets. Transaction signing must occur through the already-connected wallet's native secure confirmation flow or an explicitly authorized bounded session mechanism supported by that wallet. Never bypass wallet security prompts or fabricate approval.",
    "- TRADE VERIFICATION: Before submission, validate token contract/network, side, amount, price impact, liquidity, slippage and fees against the session policy. After submission, capture the terminal order ID/transaction signature and verify status and actual fills from terminal/on-chain data. If the UI or verification cannot be completed, report failure/unknown—not success. Maintain stop-loss/take-profit and emergency-stop state only when the terminal exposes reliable controls."
]
agent = Path("source/app/src/main/java/com/openjarvis/agent/AgentCore.kt")
agent_text = agent.read_text()
prompt_marker = "private val systemPrompt"
prompt_start = agent_text.find(prompt_marker)
triple_start = agent_text.find('"""', prompt_start)
triple_end = agent_text.find('"""', triple_start + 3)
if prompt_start < 0 or triple_start < 0 or triple_end < 0:
    raise SystemExit("AgentCore prompt anchor missing for wallet selection")
prompt = agent_text[triple_start + 3:triple_end]
for rule in wallet_rules:
    if rule not in prompt:
        prompt = prompt.rstrip() + "\n" + rule + "\n"
agent_text = agent_text[:triple_start + 3] + prompt + agent_text[triple_end:]
agent.write_text(agent_text)

wallet_file = Path("source/app/src/main/java/com/openjarvis/income/WalletSelection.kt")
wallet_file.write_text("""package com.openjarvis.income

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.content.edit
import org.json.JSONArray
import org.json.JSONObject

data class WalletOption(
    val id: String,
    val displayName: String,
    val packageName: String? = null,
    val kind: String,
    val network: String? = null,
    val publicAddress: String? = null,
    val selectedAtEpochMs: Long = 0L
)

/** Remembers the owner's explicit choice among existing apps/accounts; never creates/imports wallets. */
class WalletSelection(context: Context) {
    private val app = context.applicationContext
    private val prefs = app.getSharedPreferences("jarvis_wallet_selection", Context.MODE_PRIVATE)

    fun discoverInstalledWalletApps(): List<WalletOption> {
        val candidates = listOf(
            "app.phantom" to "Phantom",
            "com.solflare.mobile" to "Solflare",
            "com.trustwallet.app" to "Trust Wallet",
            "com.exodusmovement.exodus" to "Exodus"
        )
        val pm = app.packageManager
        return candidates.mapNotNull { (pkg, label) ->
            val installed = try {
                pm.getApplicationInfo(pkg, 0)
                true
            } catch (_: PackageManager.NameNotFoundException) { false }
            if (installed) WalletOption(pkg, label, pkg, "wallet_app") else null
        }
    }

    fun saveOwnerSelection(option: WalletOption) {
        prefs.edit().putString("selected_wallet", JSONObject().apply {
            put("id", option.id); put("displayName", option.displayName)
            put("packageName", option.packageName); put("kind", option.kind)
            put("network", option.network); put("publicAddress", option.publicAddress)
            put("selectedAtEpochMs", System.currentTimeMillis())
        }.toString()).apply()
    }

    fun selected(): JSONObject? = try {
        prefs.getString("selected_wallet", null)?.let(::JSONObject)
    } catch (_: Exception) { null }

    fun clearSelection() { prefs.edit().remove("selected_wallet").apply() }
}
""")


# Shared terminal trading contracts for Pump.fun and Axiom. Venue adapters reuse the
# already-open terminal session and delegate UI interaction to the Android accessibility bridge.
terminal_file = Path("source/app/src/main/java/com/openjarvis/income/TerminalTrading.kt")
terminal_file.write_text("""package com.openjarvis.income

import android.content.Intent
import android.net.Uri
import com.openjarvis.accessibility.JarvisAccessibilityService
import com.openjarvis.accessibility.ScreenReader
import kotlinx.coroutines.delay
import java.util.Locale

enum class TradingVenue(val id: String, val displayName: String, val hostHints: List<String>) {
    PUMP_FUN("pumpfun", "Pump.fun", listOf("pump.fun", "pumpfun.com")),
    AXIOM("axiom", "Axiom", listOf("axiom.trade"))
}

data class TerminalSession(
    val venue: TradingVenue,
    val packageName: String?,
    val pageUrl: String,
    val walletPublicAddress: String?,
    val network: String,
    val connected: Boolean
)

data class TerminalOrderRequest(
    val tokenName: String,
    val tokenAddress: String,
    val side: String,
    val amountUsd: Double,
    val slippageBps: Int,
    val idempotencyKey: String
)

data class TerminalOrderResult(
    val transactionSignature: String?,
    val terminalOrderId: String?,
    val filledAmount: Double,
    val averagePriceUsd: Double,
    val feeUsd: Double,
    val confirmed: Boolean,
    val statusText: String
)

/** Implemented by the app's accessibility/browser bridge; it must never export wallet secrets. */
interface TerminalUiPort {
    suspend fun inspectSession(): TerminalSession?
    suspend fun openVenue(venue: TradingVenue): Boolean
    suspend fun readVisibleText(): String
    suspend fun tapVisibleControl(exactOrAccessibleLabel: String): Boolean
    suspend fun enterText(fieldLabel: String, value: String): Boolean
    suspend fun waitForWalletOrOrderResult(timeoutMs: Long): String?
}

/** Real Android accessibility bridge. It reads only public on-screen data and never wallet secrets. */
class AndroidAccessibilityTerminalUiPort : TerminalUiPort {
    private fun service() = JarvisAccessibilityService.instance
    private fun reader() = service()?.let(::ScreenReader)

    override suspend fun inspectSession(): TerminalSession? {
        val service = service() ?: return null
        val text = reader()?.extractAllText().orEmpty()
        if (text.isBlank()) return null
        val lower = text.lowercase(Locale.ROOT)
        val venue = when {
            lower.contains("axiom.trade") || lower.contains("axiom") -> TradingVenue.AXIOM
            lower.contains("pump.fun") || lower.contains("pumpfun") -> TradingVenue.PUMP_FUN
            else -> return null
        }
        val address = Regex("\\b[1-9A-HJ-NP-Za-km-z]{32,44}\\b").find(text)?.value
        val network = if (lower.contains("solana") || lower.contains("sol")) "solana" else "unknown"
        return TerminalSession(
            venue = venue,
            packageName = service.rootInActiveWindow?.packageName?.toString(),
            pageUrl = venue.hostHints.first(),
            walletPublicAddress = address,
            network = network,
            connected = address != null || lower.contains("connected")
        )
    }

    override suspend fun openVenue(venue: TradingVenue): Boolean {
        val service = service() ?: return false
        val url = when (venue) {
            TradingVenue.PUMP_FUN -> "https://pump.fun"
            TradingVenue.AXIOM -> "https://axiom.trade"
        }
        return try {
            service.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            true
        } catch (_: Exception) { false }
    }

    override suspend fun readVisibleText(): String = reader()?.extractAllText().orEmpty()

    override suspend fun tapVisibleControl(exactOrAccessibleLabel: String): Boolean =
        service()?.tapByText(exactOrAccessibleLabel) ?: false

    override suspend fun enterText(fieldLabel: String, value: String): Boolean {
        val service = service() ?: return false
        if (fieldLabel.isNotBlank() && !service.tapByText(fieldLabel)) return false
        return service.typeText(value)
    }

    override suspend fun waitForWalletOrOrderResult(timeoutMs: Long): String? {
        val start = System.currentTimeMillis()
        var previous = ""
        while (System.currentTimeMillis() - start < timeoutMs) {
            val service = service() ?: return null
            val text = reader()?.extractAllText().orEmpty()
            val pkg = service.rootInActiveWindow?.packageName?.toString().orEmpty()
            val lower = text.lowercase(Locale.ROOT)
            if (text != previous && (
                pkg.contains("phantom", true) || pkg.contains("solflare", true) ||
                lower.contains("transaction submitted") || lower.contains("transaction confirmed") ||
                lower.contains("signature") || lower.contains("approve transaction")
            )) return text
            previous = text
            delay(500)
        }
        return null
    }
}

/** A venue adapter uses the terminal already open on the device, not a newly generated wallet. */
interface VenueTradingAdapter {
    val venue: TradingVenue
    suspend fun inspect(port: TerminalUiPort): TerminalSession?
    suspend fun prepareOrder(port: TerminalUiPort, request: TerminalOrderRequest): Boolean
    suspend fun submitThroughNativeWallet(port: TerminalUiPort): String?
    suspend fun verifyOrder(port: TerminalUiPort, submission: String): TerminalOrderResult
}

abstract class AccessibilityVenueAdapter(
    final override val venue: TradingVenue
) : VenueTradingAdapter {
    override suspend fun inspect(port: TerminalUiPort): TerminalSession? {
        val session = port.inspectSession() ?: return null
        val page = session.pageUrl.lowercase(Locale.ROOT)
        val matches = venue.hostHints.any { page.contains(it) }
        return session.takeIf { matches && it.connected && !session.walletPublicAddress.isNullOrBlank() }
    }

    override suspend fun prepareOrder(port: TerminalUiPort, request: TerminalOrderRequest): Boolean {
        require(request.tokenAddress.isNotBlank())
        require(request.side.equals("buy", true) || request.side.equals("sell", true))
        require(request.amountUsd > 0.0)
        val visible = port.readVisibleText()
        if (visible.isBlank()) return false
        // Exact controls are intentionally supplied by venue-specific selectors in the next adapter layer.
        return false
    }

    override suspend fun submitThroughNativeWallet(port: TerminalUiPort): String? {
        // The adapter must invoke the terminal's own connect/sign flow; never scrape keys or bypass it.
        return port.waitForWalletOrOrderResult(30_000)
    }

    override suspend fun verifyOrder(port: TerminalUiPort, submission: String): TerminalOrderResult {
        val visible = port.readVisibleText()
        return TerminalOrderResult(
            transactionSignature = submission.takeIf { it.length >= 32 },
            terminalOrderId = null,
            filledAmount = 0.0,
            averagePriceUsd = 0.0,
            feeUsd = 0.0,
            confirmed = false,
            statusText = if (visible.isBlank()) "Unable to verify terminal result" else "Needs venue-specific fill parser"
        )
    }
}

class PumpFunTradingAdapter : AccessibilityVenueAdapter(TradingVenue.PUMP_FUN)
class AxiomTradingAdapter : AccessibilityVenueAdapter(TradingVenue.AXIOM)

/** Routes a request only to an adapter that matches the already-open terminal session. */
class TerminalTradingRouter(
    private val port: TerminalUiPort = AndroidAccessibilityTerminalUiPort(),
    private val adapters: List<VenueTradingAdapter> = listOf(PumpFunTradingAdapter(), AxiomTradingAdapter())
) {
    suspend fun activeAdapter(): Pair<VenueTradingAdapter, TerminalSession>? {
        for (adapter in adapters) {
            val session = adapter.inspect(port)
            if (session != null) return adapter to session
        }
        return null
    }
}
""")
print("TERMINAL_TRADING_CONTRACTS=GENERATED")

# Declare package visibility for installed wallet-app discovery on Android 11+.
manifest = Path("source/app/src/main/AndroidManifest.xml")
if manifest.exists():
    manifest_text = manifest.read_text()
    query_block = """    <queries>
        <package android:name="app.phantom" />
        <package android:name="com.solflare.mobile" />
        <package android:name="com.trustwallet.app" />
        <package android:name="com.exodusmovement.exodus" />
    </queries>
"""
    required_packages = (
        "app.phantom",
        "com.solflare.mobile",
        "com.trustwallet.app",
        "com.exodusmovement.exodus",
    )
    if "<queries" not in manifest_text:
        close = manifest_text.find(">")
        if close < 0 or not manifest_text.startswith("<manifest"):
            raise SystemExit("AndroidManifest opening tag malformed")
        manifest_text = manifest_text[:close + 1] + "\\n" + query_block + manifest_text[close + 1:]
    else:
        query_start = manifest_text.find("<queries")
        query_open_end = manifest_text.find(">", query_start)
        query_close = manifest_text.find("</queries>", query_open_end)
        if query_open_end < 0 or query_close < 0:
            raise SystemExit("AndroidManifest queries block is malformed")
        existing_block = manifest_text[query_start:query_close]
        missing = [pkg for pkg in required_packages if f'android:name="{pkg}"' not in existing_block]
        if missing:
            additions = "".join(f'        <package android:name="{pkg}" />\\n' for pkg in missing)
            manifest_text = manifest_text[:query_close] + additions + manifest_text[query_close:]
    manifest.write_text(manifest_text)

print("WALLET_SELECTION=EXISTING_INSTALLED_APPS")

print("PAYMENT_ROUTING=OWNER_SELECTS_PER_ORDER")
print("LIVE_TRADE_POLICY=FAIL_CLOSED_APPROVAL_GATED")
print("LIVE_TRADE_EXECUTOR=SECURE_ADAPTER_CONTRACT_ADDED")

print("INCOME_WORKSPACE=ADDED")
print("MODULES=AutonomousIncomeAgent,ClientManager,OrderManager,PaymentManager,ProfitTracker")
print("PERSISTENCE=ANDROID_SHARED_PREFERENCES_JSON")
print("PAYMENT_CONFIRMATION=VERIFIED_REFERENCE_REQUIRED")
print("AGENT_PROMPT=INCOME_PIPELINE_INTEGRATED")
