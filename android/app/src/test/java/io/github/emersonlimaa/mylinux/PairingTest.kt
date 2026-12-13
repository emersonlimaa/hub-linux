package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.net.MyLinuxClient
import io.github.emersonlimaa.mylinux.net.Pairing
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PairingTest {
    @Test
    fun proofMatchesThePc() {
        assertEquals(
            "544e20780ecbc375682b37ee3942aa0ff3d16eae0e59664e5ba98a9521b7fe3a",
            Pairing.proof("123456", "ab".repeat(32), "pedido1", 200_000),
        )
    }

    @Test
    fun shortFingerprintLooksLikeThePcPage() {
        assertEquals("F441 A207 CF05 57C7", Pairing.shortFingerprint("f441a207cf0557c71ba5c5f900ea9607"))
    }

    @Test
    fun parsesAddresses() {
        assertEquals("10.0.0.7" to 47380, MyLinuxClient.parseAddress(" 10.0.0.7 "))
        assertEquals("desktop.local" to 5000, MyLinuxClient.parseAddress("https://desktop.local:5000/"))
        assertNull(MyLinuxClient.parseAddress("10.0.0.7:port"))
        assertNull(MyLinuxClient.parseAddress(""))
    }
}
