from pathlib import Path
import re

dashboard_path = Path("source/app/src/main/java/com/openjarvis/ui/dashboard/DashboardScreen.kt")
s = dashboard_path.read_text()

call = "            HeroSection(isSystemActive = isSystemActive)"
replacement = """            JarvisHeroSection(
                isActive = isSystemActive,
                onVoiceClick = onStartOverlay,
                onConnectPhone = onOpenSettings
            )"""
if s.count(call) == 1:
    s = s.replace(call, replacement, 1)
elif replacement not in s:
    raise SystemExit("Dashboard hero insertion anchor mismatch")

hero = r'''@Composable
private fun JarvisHeroSection(isActive: Boolean, onVoiceClick: () -> Unit, onConnectPhone: () -> Unit) {
    val pulse = rememberInfiniteTransition(label = "jarvis_core")
    val glow by pulse.animateFloat(
        initialValue = 0.45f,
        targetValue = 0.95f,
        animationSpec = infiniteRepeatable(tween(1700, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "core_glow"
    )
    val gaze by pulse.animateFloat(
        initialValue = -2.5f,
        targetValue = 2.5f,
        animationSpec = infiniteRepeatable(tween(2400, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "robot_gaze"
    )
    val blink by pulse.animateFloat(
        initialValue = 1f,
        targetValue = 0.12f,
        animationSpec = infiniteRepeatable(
            keyframes {
                durationMillis = 4600
                1f at 0
                1f at 3900
                0.12f at 3960
                1f at 4040
                1f at 4600
            }
        ),
        label = "robot_blink"
    )
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column {
                Text("J.A.R.V.I.S.", color = VoidColor.Cyan, fontSize = 11.sp, letterSpacing = 4.sp, fontWeight = FontWeight.Bold)
                Text("ПЕРСОНАЛЬНЫЙ ИИ-АССИСТЕНТ", color = VoidColor.TextDisabled, fontSize = 9.sp, letterSpacing = 1.5.sp)
            }
            Surface(
                shape = RoundedCornerShape(50),
                color = if (isActive) VoidColor.Green.copy(alpha = 0.12f) else VoidColor.Void800,
                border = BorderStroke(1.dp, if (isActive) VoidColor.Green.copy(alpha = 0.55f) else VoidColor.BorderSubtle)
            ) {
                Row(Modifier.padding(horizontal = 11.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("●", color = if (isActive) VoidColor.Green else VoidColor.TextDisabled, fontSize = 9.sp)
                    Spacer(Modifier.width(6.dp))
                    Text(if (isActive) "АКТИВЕН" else "ОЖИДАЕТ", color = if (isActive) VoidColor.Green else VoidColor.TextSecondary, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        Box(
            modifier = Modifier.fillMaxWidth().height(270.dp),
            contentAlignment = Alignment.Center
        ) {
            Canvas(Modifier.fillMaxSize()) {
                val c = Offset(size.width / 2f, size.height * 0.52f)
                val radius = size.minDimension * 0.37f
                drawCircle(Color(0xFF00BFFF).copy(alpha = 0.06f), radius * 1.18f, c)
                drawCircle(Color(0xFF00BFFF).copy(alpha = 0.14f * glow), radius, c, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                drawCircle(Color(0xFF267DFF).copy(alpha = 0.32f), radius * 0.82f, c, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.dp.toPx()))
                drawCircle(Color(0xFF00D8FF).copy(alpha = 0.38f * glow), radius * 0.62f, c, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.dp.toPx()))
                val headW = radius * 0.76f
                val headH = radius * 0.88f
                val headTop = Offset(c.x - headW / 2f, c.y - headH * 0.78f)
                drawRoundRect(Color(0xFF102C4D), headTop, androidx.compose.ui.geometry.Size(headW, headH), androidx.compose.ui.geometry.CornerRadius(28.dp.toPx()))
                drawRoundRect(Color(0xFF38BFFF).copy(alpha = 0.72f), headTop, androidx.compose.ui.geometry.Size(headW, headH), androidx.compose.ui.geometry.CornerRadius(28.dp.toPx()), style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                drawRoundRect(Color(0xFF050E1B), Offset(headTop.x + headW * 0.10f, headTop.y + headH * 0.40f), androidx.compose.ui.geometry.Size(headW * 0.80f, headH * 0.24f), androidx.compose.ui.geometry.CornerRadius(16.dp.toPx()))
                val eyeHeight = (10.dp.toPx() * blink).coerceAtLeast(1.5.dp.toPx())
                val eyeWidth = 13.dp.toPx()
                val eyeY = c.y - headH * 0.19f
                drawRoundRect(Color(0xFF00D9FF).copy(alpha = glow), Offset(c.x - headW * 0.22f - eyeWidth / 2f + gaze.dp.toPx(), eyeY - eyeHeight / 2f), androidx.compose.ui.geometry.Size(eyeWidth, eyeHeight), androidx.compose.ui.geometry.CornerRadius(eyeHeight))
                drawRoundRect(Color(0xFF00D9FF).copy(alpha = glow), Offset(c.x + headW * 0.22f - eyeWidth / 2f + gaze.dp.toPx(), eyeY - eyeHeight / 2f), androidx.compose.ui.geometry.Size(eyeWidth, eyeHeight), androidx.compose.ui.geometry.CornerRadius(eyeHeight))
                drawRoundRect(Color(0xFF123B63), Offset(c.x - radius * 0.72f, c.y + headH * 0.20f), androidx.compose.ui.geometry.Size(radius * 1.44f, radius * 0.82f), androidx.compose.ui.geometry.CornerRadius(34.dp.toPx()))
                drawRoundRect(Color(0xFF168DCE).copy(alpha = 0.72f), Offset(c.x - radius * 0.72f, c.y + headH * 0.20f), androidx.compose.ui.geometry.Size(radius * 1.44f, radius * 0.82f), androidx.compose.ui.geometry.CornerRadius(34.dp.toPx()), style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                drawCircle(Color(0xFF00DFFF).copy(alpha = glow), radius * 0.16f, Offset(c.x, c.y + headH * 0.58f))
            }
        }
        Spacer(Modifier.height(4.dp))
        OutlinedButton(
            onClick = onConnectPhone,
            modifier = Modifier.fillMaxWidth().height(52.dp),
            shape = RoundedCornerShape(16.dp),
            border = BorderStroke(1.dp, VoidColor.Cyan),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = VoidColor.Cyan)
        ) {
            Text("ПОДКЛЮЧИТЬ ТЕЛЕФОН", fontSize = 13.sp, letterSpacing = 1.2.sp, fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = onVoiceClick,
            modifier = Modifier.fillMaxWidth().height(58.dp),
            shape = RoundedCornerShape(18.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF075A9D), contentColor = Color.White)
        ) {
            Text("🎙  ОТКРЫТЬ ГОЛОСОВОЙ РЕЖИМ", fontSize = 13.sp, letterSpacing = 1.3.sp, fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.height(9.dp))
        Text("ГОЛОСОВОЕ УПРАВЛЕНИЕ  •  ИНТЕЛЛЕКТУАЛЬНЫЙ ПОМОЩНИК", color = VoidColor.TextDisabled, fontSize = 8.sp, letterSpacing = 1.sp)
    }
}

'''
pattern = re.compile(r'(?ms)^@Composable\nprivate fun HeroSection\(isSystemActive: Boolean\) \{.*?(?=^@Composable\nprivate fun StatusBadge)', re.M)
s, n = pattern.subn(lambda _: hero, s, count=1)
if n != 1:
    raise SystemExit("Original HeroSection block was not found exactly once")
dashboard_path.write_text(s)

settings_path = Path("source/app/src/main/java/com/openjarvis/ui/settings/SettingsScreen.kt")
s = settings_path.read_text()
if "import androidx.compose.ui.graphics.Brush" not in s:
    s = s.replace("import androidx.compose.ui.graphics.Color\n", "import androidx.compose.ui.graphics.Color\nimport androidx.compose.ui.graphics.Brush\n", 1)
intro_call = """                SettingsHeroCard()
                
                Spacer(modifier = Modifier.height(22.dp))
                
                SectionLabel("ПОДКЛЮЧЕНИЕ ИИ")"""
if "SettingsHeroCard()" not in s:
    # ProviderSelectorCard remains present after localization passes.
    pos = s.find("ProviderSelectorCard(")
    if pos < 0:
        raise SystemExit("Settings intro insertion anchor mismatch: ProviderSelectorCard not found")
    line_start = s.rfind("\n", 0, pos) + 1
    indent = s[line_start:pos]
    intro = indent + "SettingsHeroCard()\n\n" + indent + "Spacer(modifier = Modifier.height(22.dp))\n\n"
    s = s[:line_start] + intro + s[line_start:]

settings_hero = r'''@Composable
private fun SettingsHeroCard() {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(22.dp),
        color = VoidColor.Void900,
        border = BorderStroke(1.dp, VoidColor.BorderGlow)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(18.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier.size(58.dp).clip(RoundedCornerShape(18.dp))
                    .background(Brush.radialGradient(listOf(Color(0xFF087FC4), Color(0xFF071629)))),
                contentAlignment = Alignment.Center
            ) {
                Text("◈", color = Color(0xFF54D9FF), fontSize = 34.sp, fontWeight = FontWeight.Bold)
            }
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text("ЦЕНТР УПРАВЛЕНИЯ", color = VoidColor.Cyan, fontSize = 9.sp, letterSpacing = 2.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(4.dp))
                Text("Настройте своего Jarvis", color = VoidColor.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                Text("Модель ИИ • голос • доступ к телефону", color = VoidColor.TextDisabled, fontSize = 10.sp)
            }
        }
    }
}

'''
if "private fun SettingsHeroCard()" not in s:
    idx = s.find("@Composable\nprivate fun SettingsHeader")
    if idx < 0:
        raise SystemExit("SettingsHeader insertion anchor mismatch")
    s = s[:idx] + settings_hero + s[idx:]
settings_path.write_text(s)

print("JARVIS_CINEMATIC_DASHBOARD_APPLIED")
print("ANIMATED_ROBOT_CORE_AND_VOICE_CONTROL_APPLIED")
print("SETTINGS_CINEMATIC_HEADER_AND_RUSSIAN_SECTIONS_APPLIED")
