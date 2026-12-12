package com.faflow.teacher.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp

object FaflowSpacing {
    val Space4 = 4.dp
    val Space8 = 8.dp
    val Space12 = 12.dp
    val Space16 = 16.dp
    val Space24 = 24.dp
    val Space32 = 32.dp
    val ScreenPadding = 16.dp
    val TouchTarget = 48.dp
    val IconSize = 24.dp
    val OutlineWidth = 1.dp
}

object FaflowRadii {
    val Field = 8.dp
    val Card = 12.dp
    val Sheet = 28.dp
    val Dialog = 28.dp
    val Chip = 999.dp
}

val FaflowShapes = Shapes(
    extraSmall = RoundedCornerShape(FaflowRadii.Field),
    small = RoundedCornerShape(FaflowRadii.Field),
    medium = RoundedCornerShape(FaflowRadii.Card),
    large = RoundedCornerShape(FaflowRadii.Sheet),
    extraLarge = RoundedCornerShape(FaflowRadii.Dialog),
)

private val FaflowLightColorScheme = lightColorScheme(
    primary = FaflowColors.Primary,
    onPrimary = FaflowColors.OnPrimary,
    primaryContainer = FaflowColors.PrimaryContainer,
    onPrimaryContainer = FaflowColors.OnPrimaryContainer,
    secondary = FaflowColors.NavyDeep,
    onSecondary = FaflowColors.OnPrimary,
    secondaryContainer = FaflowColors.SurfaceVariant,
    onSecondaryContainer = FaflowColors.TextPrimary,
    background = FaflowColors.Background,
    onBackground = FaflowColors.TextPrimary,
    surface = FaflowColors.Surface,
    onSurface = FaflowColors.OnSurface,
    surfaceVariant = FaflowColors.SurfaceVariant,
    onSurfaceVariant = FaflowColors.OnSurfaceVariant,
    outline = FaflowColors.Outline,
    outlineVariant = FaflowColors.OutlineVariant,
    error = FaflowColors.Error,
    onError = FaflowColors.OnError,
    errorContainer = FaflowColors.ErrorContainer,
    onErrorContainer = FaflowColors.Error,
)

@Composable
fun FAFLOWTeacherTheme(
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = FaflowLightColorScheme,
        typography = Typography,
        shapes = FaflowShapes,
        content = content,
    )
}
