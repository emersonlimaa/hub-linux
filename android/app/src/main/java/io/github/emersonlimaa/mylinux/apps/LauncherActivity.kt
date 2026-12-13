package io.github.emersonlimaa.mylinux.apps

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.drawable.Drawable
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.emersonlimaa.mylinux.ui.MyLinuxTheme
import java.text.Normalizer

private data class PhoneApp(val name: String, val packageName: String, val activity: String, val icon: ImageBitmap) {
    val key: String
        get() = "$packageName/$activity"
}

private val Background = Color(0xFF0B0B0C)
private val Ink = Color(0xFFE6E6E6)
private val Faint = Color(0xFF8A8A8A)
private val Border = Color(0xFF26262A)
private const val ICON_PIXELS = 144

class LauncherActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val apps = load()
        setContent { MyLinuxTheme(dark = true) { AppGrid(apps, ::launch) } }
    }

    private fun load(): List<PhoneApp> {
        val pm = packageManager
        val query = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        return pm.queryIntentActivities(query, 0)
            .filter { it.activityInfo.packageName != packageName }
            .map {
                PhoneApp(
                    it.loadLabel(pm).toString(),
                    it.activityInfo.packageName,
                    it.activityInfo.name,
                    toBitmap(it.loadIcon(pm)).asImageBitmap(),
                )
            }
            .distinctBy { it.key }
            .sortedBy { withoutAccents(it.name) }
    }

    private fun launch(app: PhoneApp) {
        startActivity(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setClassName(app.packageName, app.activity).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }
}

private fun withoutAccents(text: String): String =
    Normalizer.normalize(text, Normalizer.Form.NFD).replace(Regex("\\p{Mn}+"), "").lowercase()

private fun toBitmap(drawable: Drawable): Bitmap {
    val bitmap = Bitmap.createBitmap(ICON_PIXELS, ICON_PIXELS, Bitmap.Config.ARGB_8888)
    drawable.setBounds(0, 0, ICON_PIXELS, ICON_PIXELS)
    drawable.draw(Canvas(bitmap))
    return bitmap
}

@Composable
private fun AppGrid(apps: List<PhoneApp>, onLaunch: (PhoneApp) -> Unit) {
    var search by remember { mutableStateOf("") }
    val shown = remember(search, apps) {
        val query = withoutAccents(search.trim())
        if (query.isEmpty()) apps else apps.filter { withoutAccents(it.name).contains(query) }
    }
    Column(Modifier.fillMaxSize().background(Background).padding(horizontal = 16.dp)) {
        Spacer(Modifier.height(36.dp))
        Text("Apps do celular", color = Ink, fontSize = 22.sp)
        Text("Abrem aqui, na tela do PC. Voltar de um app traz esta lista de novo.", color = Faint, fontSize = 13.sp)
        Spacer(Modifier.height(14.dp))
        SearchField(search) { search = it }
        Spacer(Modifier.height(14.dp))
        LazyVerticalGrid(
            GridCells.Adaptive(88.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.fillMaxSize(),
        ) {
            items(shown, key = { it.key }) { app -> AppTile(app) { onLaunch(app) } }
        }
    }
}

@Composable
private fun SearchField(value: String, onChange: (String) -> Unit) {
    Box(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).border(1.dp, Border, RoundedCornerShape(12.dp))
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        if (value.isEmpty()) Text("Buscar app", color = Faint, fontSize = 16.sp)
        BasicTextField(
            value,
            onChange,
            singleLine = true,
            cursorBrush = SolidColor(Ink),
            textStyle = TextStyle(color = Ink, fontSize = 16.sp),
            modifier = Modifier.fillMaxWidth(),
        )
    }
}

@Composable
private fun AppTile(app: PhoneApp, onClick: () -> Unit) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClick = onClick).padding(vertical = 8.dp),
    ) {
        Image(app.icon, null, Modifier.size(52.dp))
        Spacer(Modifier.height(6.dp))
        Text(
            app.name,
            color = Ink,
            fontSize = 12.sp,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(horizontal = 4.dp),
        )
    }
}
