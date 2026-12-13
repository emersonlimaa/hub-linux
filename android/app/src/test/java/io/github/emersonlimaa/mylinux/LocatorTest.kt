package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.net.FoundPc
import io.github.emersonlimaa.mylinux.net.Locator
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.BeforeClass
import org.junit.Test

class LocatorTest {
    companion object {
        private lateinit var server: PcServer
        private lateinit var fingerprint: String

        @BeforeClass
        @JvmStatic
        fun start() {
            server = PcServer.start("mylinux-locator")
            fingerprint = runBlocking { Locator.hello("127.0.0.1", server.port, null) }!!.fp
        }

        @AfterClass
        @JvmStatic
        fun stop() {
            if (::server.isInitialized) server.stop()
        }
    }

    private val port get() = server.port

    @Test
    fun `the network of the phone, nearest first, without itself`() {
        val network = Locator.networkAddresses("10.0.0.2", 24)
        assertEquals(253, network.size)
        assertEquals(listOf("10.0.0.1", "10.0.0.3", "10.0.0.4"), network.take(3))
        assertTrue("10.0.0.2" !in network && "10.0.0.0" !in network && "10.0.0.255" !in network)
        assertEquals(253, Locator.networkAddresses("10.20.30.40", 16).size)
        assertTrue(Locator.networkAddresses("10.20.30.40", 16).all { it.startsWith("10.20.30.") })
        assertEquals(emptyList<String>(), Locator.networkAddresses("not an ip", 24))
    }

    @Test
    fun `hello checks the certificate`() = runBlocking {
        assertEquals(fingerprint, Locator.hello("127.0.0.1", port, fingerprint)?.fp)
        assertNull(Locator.hello("127.0.0.1", port, "00".repeat(32)))
        assertNull(Locator.hello("127.0.0.1", 1, fingerprint))
    }

    @Test
    fun `the old address is dead and the scan finds the PC at the new one`() = runBlocking {
        val start = System.currentTimeMillis()
        val found = Locator.search(fingerprint, port, listOf("10.255.255.1"), emptyFlow(), listOf("127.0.0.9", "127.0.0.1"))
        assertNotNull(found)
        assertTrue(found!!.host.startsWith("127.0.0."))
        assertEquals(port, found.port)
        assertTrue("took ${System.currentTimeMillis() - start} ms", System.currentTimeMillis() - start < 4_000)
    }

    @Test
    fun `mdns alone is enough`() = runBlocking {
        val mdns = flowOf(listOf(FoundPc("Other PC", "127.0.0.1", 1, "ab".repeat(32)), FoundPc("This PC", "127.0.0.3", port, fingerprint)))
        assertEquals(Locator.Found("127.0.0.3", port), Locator.search(fingerprint, port, emptyList(), mdns, emptyList()))
    }

    @Test
    fun `another MyLinux on the network is not this PC`() = runBlocking {
        val start = System.currentTimeMillis()
        assertNull(Locator.search("cd".repeat(32), port, listOf("127.0.0.1"), emptyFlow(), listOf("127.0.0.5"), limitMs = 3_000))
        assertTrue(System.currentTimeMillis() - start < 4_500)
    }
}
