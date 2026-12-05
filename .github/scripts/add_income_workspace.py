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
          - Before accepting binding terms, promising delivery/pricing, sending a message that commits the owner, publishing offers, or making any payment/transfer, show the exact action and obtain owner confirmation. Routine research, calculations, drafts and bookkeeping may proceed autonomously.
          - Never mark a payment received without a verifiable provider receipt or transaction reference. Do not ask for or store card PINs, passwords, seed phrases, or one-time codes.
          - If no payment provider or customer channel is configured, continue opportunity research and lead preparation, and state precisely which connection is missing. Never claim that the app can receive money until a real provider integration is configured and tested.

          """
if "AUTONOMOUS INCOME WORKFLOW:" not in s:
    if s.count(marker) != 1:
        raise SystemExit(f"AgentCore income prompt anchor mismatch: {s.count(marker)}")
    s = s.replace(marker, guidance + marker, 1)
    p.write_text(s)

print("INCOME_WORKSPACE=ADDED")
print("MODULES=AutonomousIncomeAgent,ClientManager,OrderManager,PaymentManager,ProfitTracker")
print("PERSISTENCE=ANDROID_SHARED_PREFERENCES_JSON")
print("PAYMENT_CONFIRMATION=VERIFIED_REFERENCE_REQUIRED")
print("AGENT_PROMPT=INCOME_PIPELINE_INTEGRATED")
