package com.luch.mobile

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.isTraversalGroup
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

private data class AnswerActionChip(val label: String, val accessible: String, val icon: Int, val tag: String,
                                    val enabled: Boolean, val highlighted: Boolean, val click: () -> Unit)

private val answerActionHorizontalPadding = 8.dp

/** Native adaptation of the approved Pearl R6 labeled result controls, not a new export path.
 * Measure the actual scaled labels: normally inline, at narrow large type pair adjacent
 * labeled tiles which can fit their complete words. Never reduce font scale or use icon-only.
 * All three are independently focusable native buttons and never execute except by their tap. */
@OptIn(ExperimentalLayoutApi::class)
@Composable internal fun SavedAnswerActions(locale: HomeLocale, suffix: String, enabled: Boolean, speaking: Boolean,
                                             onCopy: () -> Unit, onShare: () -> Unit, onSpeak: () -> Unit) {
    fun label(en: String, ru: String) = if (locale == HomeLocale.RU) ru else en
    val readLabel = label("Read aloud", "Озвучить")
    val stopLabel = label("Stop reading", "Стоп")
    val actions = listOf(
        AnswerActionChip(label("Copy", "Копировать"), label("Copy saved answer", "Копировать сохранённый ответ"),
            R.drawable.luch_answer_copy, "reply-copy-$suffix", enabled, true, onCopy),
        AnswerActionChip(label("Share", "Поделиться"), label("Share saved answer", "Поделиться сохранённым ответом"),
            R.drawable.luch_answer_share, "reply-share-$suffix", enabled, false, onShare),
        AnswerActionChip(if (speaking) stopLabel else readLabel,
            if (speaking) label("Stop reading saved answer", "Остановить озвучивание сохранённого ответа")
            else label("Read saved answer aloud", "Озвучить сохранённый ответ"),
            if (speaking) R.drawable.luch_answer_stop else R.drawable.luch_answer_speak,
            "voice-read-$suffix", speaking || enabled, speaking, onSpeak),
    )
    val style = MaterialTheme.typography.labelMedium // existing Inter 550 secondary-action token, full system scaling
    val measure = rememberTextMeasurer()
    val density = LocalDensity.current
    BoxWithConstraints(Modifier.fillMaxWidth().testTag("saved-answer-actions-$suffix")
        .semantics { isTraversalGroup = true }) {
        fun labelWidth(text: String): Dp {
            val textPx = measure.measure(AnnotatedString(text), style = style, softWrap = false, maxLines = 1).size.width
            // Reserve a little layout rounding room rather than clipping the final glyph
            // when FlowRow measures an intrinsic width with a fractional font scale.
            return with(density) { textPx.toDp() } + 1.dp
        }
        // Keep the third tap target and layout mode stable when it becomes Stop.
        val labelWidths = listOf(labelWidth(actions[0].label), labelWidth(actions[1].label),
            maxOf(labelWidth(readLabel), labelWidth(stopLabel)))
        val inline = labelWidths.map { (it + 24.dp + answerActionHorizontalPadding * 2).coerceAtLeast(58.dp) }
        val stacked = labelWidths.map { (it + answerActionHorizontalPadding * 2).coerceAtLeast(58.dp) }
        val inlinePairFits = (0..1).any { inline[it] + inline[it + 1] + 6.dp <= maxWidth }
        val stackedPair = if (inlinePairFits) null else (0..1).firstOrNull {
            stacked[it] + stacked[it + 1] + 4.dp <= maxWidth
        }
        fun remainingWidth(first: Int) = (maxWidth - stacked[first] - stacked[first + 1] - 4.dp) / 2
        if (stackedPair != null) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                if (stackedPair == 1) SavedAnswerActionButton(actions[0], labelWidths[0], style)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    // Unequal widths are intentional: give each full localized word its
                    // real measured width instead of splitting it across equal columns.
                    SavedAnswerActionButton(actions[stackedPair], labelWidths[stackedPair], style,
                        Modifier.width(stacked[stackedPair] + remainingWidth(stackedPair)), stacked = true)
                    SavedAnswerActionButton(actions[stackedPair + 1], labelWidths[stackedPair + 1], style,
                        Modifier.weight(1f), stacked = true)
                }
                if (stackedPair == 0) SavedAnswerActionButton(actions[2], labelWidths[2], style)
            }
        } else {
            // If neither adjacent pair fits even with stacked icon and label, use extra
            // rows; legibility is more important than a forced two-row presentation.
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                actions.forEachIndexed { index, action -> SavedAnswerActionButton(action, labelWidths[index], style) }
            }
        }
    }
}

@Composable private fun SavedAnswerActionButton(chip: AnswerActionChip, labelWidth: Dp, style: TextStyle,
                                                 modifier: Modifier = Modifier, stacked: Boolean = false) {
    var focused by remember { mutableStateOf(false) }
    OutlinedButton(onClick = chip.click, enabled = chip.enabled,
        shape = if (stacked) RoundedCornerShape(12.dp) else RoundedCornerShape(percent = 50),
        modifier = modifier.heightIn(min = 48.dp).widthIn(min = 48.dp)
            .focusProperties { canFocus = chip.enabled }
            .onFocusChanged { focused = it.hasFocus }.testTag(chip.tag)
            .semantics { contentDescription = chip.accessible },
        border = BorderStroke(if (focused) 2.dp else 1.dp, if (focused) LuchBrand.accent else LuchBrand.line),
        colors = ButtonDefaults.outlinedButtonColors(
            containerColor = if (chip.highlighted) LuchBrand.soft else LuchBrand.white,
            contentColor = LuchBrand.primary, disabledContainerColor = LuchBrand.paper),
        contentPadding = PaddingValues(horizontal = answerActionHorizontalPadding, vertical = if (stacked) 6.dp else 4.dp)) {
        if (stacked) Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Icon(painterResource(chip.icon), contentDescription = null, modifier = Modifier.size(18.dp))
            Text(chip.label, modifier = Modifier.width(labelWidth), style = style, textAlign = TextAlign.Center)
        } else Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(painterResource(chip.icon), contentDescription = null, modifier = Modifier.size(18.dp))
            Text(chip.label, modifier = Modifier.width(labelWidth), style = style, textAlign = TextAlign.Center)
        }
    }
}
