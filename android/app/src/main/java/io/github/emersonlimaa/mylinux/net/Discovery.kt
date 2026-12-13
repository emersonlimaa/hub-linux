package io.github.emersonlimaa.mylinux.net

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import java.net.Inet4Address
import java.net.InetAddress
import java.util.concurrent.ConcurrentHashMap
import kotlin.coroutines.resume

data class FoundPc(val name: String, val host: String, val port: Int, val fingerprint: String?)

class Discovery(context: Context) {
    private val nsd = context.getSystemService(NsdManager::class.java)
    private val wifi = context.applicationContext.getSystemService(WifiManager::class.java)

    fun found(): Flow<List<FoundPc>> = callbackFlow {
        val pcs = ConcurrentHashMap<String, FoundPc>()
        val toResolve = Channel<NsdServiceInfo>(Channel.UNLIMITED)
        val multicast = wifi?.createMulticastLock("mylinux")?.apply {
            setReferenceCounted(false)
            acquire()
        }
        fun publish() = trySend(pcs.values.sortedBy { it.name })

        val listener = object : NsdManager.DiscoveryListener {
            override fun onDiscoveryStarted(serviceType: String) = Unit
            override fun onDiscoveryStopped(serviceType: String) = Unit
            override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) {
                close()
            }
            override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) = Unit
            override fun onServiceFound(info: NsdServiceInfo) {
                toResolve.trySend(info)
            }
            override fun onServiceLost(info: NsdServiceInfo) {
                pcs.remove(info.serviceName)
                publish()
            }
        }
        launch {
            for (info in toResolve) {
                resolve(info)?.let {
                    pcs[info.serviceName] = it
                    publish()
                }
            }
        }
        publish()
        nsd.discoverServices(SERVICE_TYPE, NsdManager.PROTOCOL_DNS_SD, listener)
        awaitClose {
            runCatching { nsd.stopServiceDiscovery(listener) }
            multicast?.release()
        }
    }

    @Suppress("DEPRECATION")
    private suspend fun resolve(info: NsdServiceInfo): FoundPc? = suspendCancellableCoroutine { continuation ->
        nsd.resolveService(info, object : NsdManager.ResolveListener {
            override fun onResolveFailed(serviceInfo: NsdServiceInfo, errorCode: Int) {
                if (continuation.isActive) continuation.resume(null)
            }

            override fun onServiceResolved(serviceInfo: NsdServiceInfo) {
                val found = addressOf(serviceInfo)?.hostAddress?.let { host ->
                    FoundPc(
                        name = serviceInfo.serviceName,
                        host = host,
                        port = serviceInfo.port,
                        fingerprint = serviceInfo.attributes["fp"]?.decodeToString(),
                    )
                }
                if (continuation.isActive) continuation.resume(found)
            }
        })
    }

    @Suppress("DEPRECATION")
    private fun addressOf(info: NsdServiceInfo): InetAddress? =
        if (Build.VERSION.SDK_INT >= 34) {
            info.hostAddresses.firstOrNull { it is Inet4Address } ?: info.hostAddresses.firstOrNull()
        } else {
            info.host
        }

    companion object {
        const val SERVICE_TYPE = "_mylinux._tcp"
    }
}
