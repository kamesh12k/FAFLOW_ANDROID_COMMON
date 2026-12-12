package com.faflow.teacher.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val FaflowDisplayFont = FontFamily.SansSerif
val FaflowBodyFont = FontFamily.SansSerif

val Typography = Typography(
    displayLarge = TextStyle(
        fontFamily = FaflowDisplayFont,
        fontWeight = FontWeight.Normal,
        fontSize = 36.sp,
        lineHeight = 44.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextPrimary,
    ),
    displayMedium = TextStyle(
        fontFamily = FaflowDisplayFont,
        fontWeight = FontWeight.Normal,
        fontSize = 32.sp,
        lineHeight = 40.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextPrimary,
    ),
    headlineMedium = TextStyle(
        fontFamily = FaflowDisplayFont,
        fontWeight = FontWeight.Normal,
        fontSize = 24.sp,
        lineHeight = 32.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextPrimary,
    ),
    titleLarge = TextStyle(
        fontFamily = FaflowDisplayFont,
        fontWeight = FontWeight.Normal,
        fontSize = 22.sp,
        lineHeight = 28.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextPrimary,
    ),
    titleMedium = TextStyle(
        fontFamily = FaflowDisplayFont,
        fontWeight = FontWeight.Medium,
        fontSize = 16.sp,
        lineHeight = 24.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextPrimary,
    ),
    bodyLarge = TextStyle(
        fontFamily = FaflowBodyFont,
        fontWeight = FontWeight.Normal,
        fontSize = 16.sp,
        lineHeight = 24.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextPrimary,
    ),
    bodyMedium = TextStyle(
        fontFamily = FaflowBodyFont,
        fontWeight = FontWeight.Normal,
        fontSize = 14.sp,
        lineHeight = 20.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextSecondary,
    ),
    labelLarge = TextStyle(
        fontFamily = FaflowBodyFont,
        fontWeight = FontWeight.Medium,
        fontSize = 14.sp,
        lineHeight = 20.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextPrimary,
    ),
    labelMedium = TextStyle(
        fontFamily = FaflowBodyFont,
        fontWeight = FontWeight.Medium,
        fontSize = 12.sp,
        lineHeight = 16.sp,
        letterSpacing = 0.sp,
        color = FaflowColors.TextSecondary,
    ),
)
