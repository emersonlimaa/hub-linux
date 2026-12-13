package io.github.emersonlimaa.mylinux.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import io.github.emersonlimaa.mylinux.data.SavedPc
import io.github.emersonlimaa.mylinux.data.Store
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.net.Inet4Address
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL
import java.util.Collections
import javax.net.ssl.HttpsURLConnection
import kotlin.math.abs

object Locator {
    data class Found(val host: String, val port: Int)

    private const val HELLO_CONNECT_MS = 1_500
    private const val HELLO_READ_MS = 2_500
    private const val PORT_PROBE_MS = 450
    private const val CONCURRENT_PROBES = 48
    private const val SCAN_DELAY_MS = 300L
    private const val SMALLEST_PREFIX = 24
    private const val LARGEST_PREFIX = 30
    const val LIMIT_MS = 12_000L

    suspend fun hello(host: String, port: Int, fingerprint: String?): Hello? = withContext(Dispatchers.IO) {
        runCatching {
            val connection = URL("https://$host:$port/hello").openConnection() as HttpsURLConnection
            try {
                connection.sslSocketFactory = PinnedTrust(fingerprint).socketFactory()
                connection.hostnameVerifier = MyLinuxClient.ACCEPT_ANY_HOSTNAME
                connection.connectTimeout = HELLO_CONNECT_MS
                connection.readTimeout = HELLO_READ_MS
                connection.useCaches = false
                if (connection.responseCode != 200) return@runCatching null
                val body = connection.inputStream.use { it.readBytes() }.decodeToString()
                MyLinuxClient.JSON.decodeFromString<Hello>(body)
                    .takeIf { fingerprint == null || it.fp.equals(fingerprint, ignoreCase = true) }
            } finally {
                connection.disconnect()
            }
        }.getOrNull()
    }

    suspend fun isPortOpen(host: String, port: Int, timeoutMs: Int = PORT_PROBE_MS): Boolean = withContext(Dispatchers.IO) {
        runCatching { Socket().use { it.connect(InetSocketAddress(host, port), timeoutMs) } }.isSuccess
    }

    suspend fun search(
        fingerprint: String,
        port: Int,
        known: List<String>,
        mdns: Flow<List<FoundPc>>,
        network: List<String>,
        limitMs: Long = LIMIT_MS,
    ): Found? {
        val found = CompletableDeferred<Found?>()
        val tried = Collections.synchronizedSet(mutableSetOf<String>())
        val searching = CoroutineScope(SupervisorJob() + Dispatchers.IO)

        suspend fun tryAddress(host: String, candidatePort: Int) {
            if (found.isCompleted || !tried.add("$host:$candidatePort")) return
            if (hello(host, candidatePort, fingerprint) != null) found.complete(Found(host, candidatePort))
        }

        for (host in known.distinct()) searching.launch { tryAddress(host, port) }
        searching.launch {
            runCatching {
                mdns.collect { pcs ->
                    pcs.filter { it.fingerprint.equals(fingerprint, ignoreCase = true) }
                        .forEach { searching.launch { tryAddress(it.host, it.port) } }
                }
            }
        }
        searching.launch {
            delay(SCAN_DELAY_MS)
            val permits = Semaphore(CONCURRENT_PROBES)
            for (host in network) {
                if (found.isCompleted) break
                launch { permits.withPermit { if (!found.isCompleted && isPortOpen(host, port)) tryAddress(host, port) } }
            }
        }
        return try {
            withTimeoutOrNull(limitMs) { found.await() }
        } finally {
            searching.cancel()
        }
    }

    fun networkAddresses(own: String, prefix: Int): List<String> {
        val parts = own.split(".").mapNotNull { it.toIntOrNull() }
        if (parts.size != 4 || parts.any { it !in 0..255 }) return emptyList()
        val ip = parts.fold(0L) { acc, part -> (acc shl 8) or part.toLong() }
        val bits = prefix.coerceIn(SMALLEST_PREFIX, LARGEST_PREFIX)
        val mask = (0xFFFFFFFFL shl (32 - bits)) and 0xFFFFFFFFL
        val network = ip and mask
        val total = 1L shl (32 - bits)
        return (1 until total - 1).map { network + it }.filter { it != ip }
            .sortedBy { abs(it - ip) }
            .map(::dotted)
    }

    private fun dotted(n: Long) = "${(n shr 24) and 255}.${(n shr 16) and 255}.${(n shr 8) and 255}.${n and 255}"

    fun localNetwork(context: Context): List<String> {
        val cm = context.getSystemService(ConnectivityManager::class.java) ?: return emptyList()
        val network = cm.activeNetwork ?: return emptyList()
        val caps = cm.getNetworkCapabilities(network) ?: return emptyList()
        if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) && !caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) {
            return emptyList()
        }
        val address = cm.getLinkProperties(network)?.linkAddresses?.firstOrNull { it.address is Inet4Address } ?: return emptyList()
        return networkAddresses(address.address.hostAddress ?: return emptyList(), address.prefixLength)
    }

    suspend fun rediscover(context: Context, store: Store, mdns: Boolean = true): SavedPc? {
        val saved = store.load() ?: return null
        val found = search(
            fingerprint = saved.fingerprint,
            port = saved.port,
            known = listOf(saved.host) + store.recent(),
            mdns = if (mdns) Discovery(context).found() else emptyFlow(),
            network = localNetwork(context),
        ) ?: return null
        if (found.host == saved.host && found.port == saved.port) return saved
        val updated = saved.copy(host = found.host, port = found.port)
        store.save(updated)
        return updated
    }
}
