package io.github.emersonlimaa.mylinux.net

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.InetSocketAddress
import java.net.Socket

object Cable {
    private const val LOOPBACK = "127.0.0.1"
    private const val VALIDITY_MS = 10_000L
    private const val PROBE_TIMEOUT_MS = 250

    @Volatile var active: Boolean = false
        private set
    @Volatile private var checkedAt = 0L

    fun host(networkHost: String): String = if (active) LOOPBACK else networkHost

    suspend fun check(port: Int, now: Long = System.currentTimeMillis()): Boolean {
        if (now - checkedAt < VALIDITY_MS) return active
        checkedAt = now
        active = withContext(Dispatchers.IO) {
            runCatching { Socket().use { it.connect(InetSocketAddress(LOOPBACK, port), PROBE_TIMEOUT_MS) } }.isSuccess
        }
        return active
    }
}
