package com.finderx.app.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.NetworkCapabilities
import android.os.Build
import android.telephony.TelephonyManager
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Reads the device's real network state from Android APIs and keeps the
 * FinderX network-bridge JSON fresh. The Python engine already reads this
 * file (FINDERX_NETWORK_BRIDGE) and gives it top priority over every
 * getprop-style fallback — this is what fixes "No DNS IP is currently
 * visible" from the Termux days.
 */
object NetworkBridge {

    data class Snapshot(
        val dnsServers: List<String> = emptyList(),
        val localIps: List<String> = emptyList(),
        val gateways: List<String> = emptyList(),
        val iface: String = "",
        val networkType: String = "",
        val transports: List<String> = emptyList(),
        val operator: String = "",
        val wifiName: String = "",
        val privateDns: String = "",
        val validated: Boolean = false,
        val metered: Boolean = false,
        val downKbps: Int = 0,
        val upKbps: Int = 0,
    )

    fun snapshot(context: Context): Snapshot {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
            ?: return Snapshot()
        val network = try { cm.activeNetwork } catch (e: SecurityException) { null }
            ?: return Snapshot()
        val lp: LinkProperties = try { cm.getLinkProperties(network) } catch (e: Exception) { null }
            ?: return Snapshot()
        val caps: NetworkCapabilities? = try { cm.getNetworkCapabilities(network) } catch (e: Exception) { null }

        val transports = mutableListOf<String>()
        var kind = ""
        if (caps != null) {
            when {
                caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> { transports += "WIFI"; kind = "WiFi" }
                caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> { transports += "CELLULAR"; kind = "Mobile" }
                caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> { transports += "ETHERNET"; kind = "Ethernet" }
            }
            if (caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) transports += "VPN"
        }

        val operator = try {
            val tm = context.getSystemService(Context.TELEPHONY_SERVICE) as? TelephonyManager
            // The operator must follow the ACTIVE DATA SIM. The old
            // read used the default (voice) subscription, so on a
            // dual-SIM phone it pinned SIM 1's carrier forever even
            // when data - and the user - had moved to the other SIM.
            val dataOp = try {
                val sm = context.getSystemService(Context.TELEPHONY_SUBSCRIPTION_SERVICE)
                    as? android.telephony.SubscriptionManager
                val subId = android.telephony.SubscriptionManager.getDefaultDataSubscriptionId()
                if (sm != null && subId != android.telephony.SubscriptionManager.INVALID_SUBSCRIPTION_ID) {
                    val info = try { sm.getActiveSubscriptionInfo(subId) } catch (e: Exception) { null }
                    info?.carrierName?.toString()?.takeIf { it.isNotBlank() }
                        ?: tm?.createForSubscriptionId(subId)?.networkOperatorName
                            ?.takeIf { it.isNotBlank() }
                } else {
                    null
                }
            } catch (e: Exception) {
                null
            }
            (dataOp
                ?: tm?.networkOperatorName?.takeIf { it.isNotBlank() }
                ?: tm?.simOperatorName?.takeIf { it.isNotBlank() }
                ?: "")
        } catch (e: Exception) {
            ""
        }

        // The connected WiFi name (SSID). Android only reveals it with
        // location permission; without it the value stays blank and the
        // UI offers to ask - it must never fall back to the SIM carrier.
        val wifiName = if (kind == "WiFi") {
            try {
                val wm = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as? android.net.wifi.WifiManager
                wm?.connectionInfo?.ssid?.trim()?.trim('"')
                    ?.takeIf { it.isNotBlank() && it != "<unknown ssid>" } ?: ""
            } catch (e: Exception) {
                ""
            }
        } else {
            ""
        }

        val gateways = lp.routes
            .filter { it.isDefaultRoute && it.gateway != null }
            .mapNotNull { it.gateway?.hostAddress }
            .distinct()

        // Every DNS server, not just the first: the active network's list
        // comes first, then any extra servers other networks carry (a
        // secondary like 8.8.4.4 next to 8.8.8.8, extra DHCP servers, or
        // the underlying network while a VPN is the active one). Order is
        // preserved and duplicates are dropped, so nothing gets missed.
        val allDns = lp.dnsServers.mapNotNull { it.hostAddress }.toMutableList()
        try {
            for (other in cm.allNetworks) {
                if (other == network) continue
                val otherLp = try { cm.getLinkProperties(other) } catch (e: Exception) { null }
                    ?: continue
                for (dns in otherLp.dnsServers) {
                    val host = dns.hostAddress ?: continue
                    if (host !in allDns) allDns.add(host)
                }
            }
        } catch (e: Exception) {
            // allNetworks needs no permission on modern Android, but stay
            // safe on OEM builds: the active network's list still stands.
        }

        // Legacy per-interface DNS properties: on dual-SIM phones the
        // second SIM's DNS servers often exist ONLY here (Android gives
        // no Network object for the non-default SIM), which is how
        // secondaries like 8.8.4.4 next to a local resolver got missed.
        try {
            val props = Class.forName("android.os.SystemProperties")
            val get = props.getMethod("get", String::class.java)
            for (i in 1..4) {
                val value = (get.invoke(null, "net.dns$i") as? String)?.trim().orEmpty()
                if (value.isNotEmpty() && value !in allDns) allDns.add(value)
            }
        } catch (e: Exception) {
            // hidden-API reflection can fail on newer Android; the
            // ConnectivityManager lists above still stand.
        }

        val networkType = buildString {
            append(kind.ifBlank { "Unknown" })
            // The operator belongs to the SIM, not to the active network:
            // on WiFi the carrier name must not leak into the label.
            if (kind == "Mobile" && operator.isNotBlank()) append(" · ").append(operator)
            if (transports.contains("VPN")) append(" · VPN")
        }

        val privateDns = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            when {
                lp.isPrivateDnsActive -> lp.privateDnsServerName ?: "On"
                else -> "Off"
            }
        } else ""

        return Snapshot(
            dnsServers = allDns.distinct(),
            localIps = lp.linkAddresses.map { it.address.hostAddress.orEmpty() }.filter { it.isNotBlank() },
            gateways = gateways,
            iface = lp.interfaceName ?: "",
            networkType = networkType,
            transports = transports,
            operator = if (kind == "Mobile") operator else "",
            wifiName = wifiName,
            privateDns = privateDns,
            validated = caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) ?: false,
            metered = caps?.let { !it.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED) } ?: false,
            downKbps = caps?.linkDownstreamBandwidthKbps ?: 0,
            upKbps = caps?.linkUpstreamBandwidthKbps ?: 0,
        )
    }

    fun writeJson(context: Context, file: File) {
        val snap = snapshot(context)
        val json = JSONObject().apply {
            put("timestamp", System.currentTimeMillis() / 1000.0)
            put("dns_servers", JSONArray(snap.dnsServers))
            put("local_ips", JSONArray(snap.localIps))
            put("gateway_ips", JSONArray(snap.gateways))
            put("interface", snap.iface)
            put("network_type", snap.networkType)
            put("transports", JSONArray(snap.transports))
            put("wifi_name", snap.wifiName)
        }
        file.parentFile?.mkdirs()
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.writeText(json.toString())
        tmp.renameTo(file)
    }
}
