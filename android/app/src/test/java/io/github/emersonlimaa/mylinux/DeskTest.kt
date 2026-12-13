package io.github.emersonlimaa.mylinux

import io.github.emersonlimaa.mylinux.desk.Source
import io.github.emersonlimaa.mylinux.desk.autoSource
import org.junit.Assert.assertEquals
import org.junit.Test

class DeskTest {
    @Test
    fun `without pairing it is always the phone`() {
        assertEquals(Source.PHONE, autoSource(paired = false, phonePlaying = null, pcPlaying = true, current = Source.PC))
        assertEquals(Source.PHONE, autoSource(paired = false, phonePlaying = false, pcPlaying = null, current = Source.PC))
    }

    @Test
    fun `paired follows whoever plays and falls back to the phone when the pc is silent`() {
        assertEquals(Source.PHONE, autoSource(paired = true, phonePlaying = true, pcPlaying = true, current = Source.PC))
        assertEquals(Source.PC, autoSource(paired = true, phonePlaying = false, pcPlaying = true, current = Source.PHONE))
        assertEquals(Source.PHONE, autoSource(paired = true, phonePlaying = null, pcPlaying = null, current = Source.PC))
        assertEquals(Source.PC, autoSource(paired = true, phonePlaying = false, pcPlaying = false, current = Source.PC))
    }
}
