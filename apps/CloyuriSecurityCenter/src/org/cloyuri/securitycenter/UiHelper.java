// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.securitycenter;

import android.app.Activity;
import android.content.Context;
import android.content.res.Configuration;
import android.util.TypedValue;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;

import com.google.android.material.card.MaterialCardView;
import com.google.android.material.color.MaterialColors;
import com.google.android.material.shape.CornerFamily;
import com.google.android.material.shape.ShapeAppearanceModel;

final class UiHelper {
    private UiHelper() {}

    static void setupEdgeToEdge(@NonNull Activity activity, @NonNull View root, boolean applyBottom) {
        WindowCompat.setDecorFitsSystemWindows(activity.getWindow(), false);
        final boolean isNight = (activity.getResources().getConfiguration().uiMode
                & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        final WindowInsetsControllerCompat ctrl = WindowCompat.getInsetsController(
                activity.getWindow(), activity.getWindow().getDecorView());
        if (ctrl != null) {
            ctrl.setAppearanceLightStatusBars(!isNight);
            ctrl.setAppearanceLightNavigationBars(!isNight);
        }
        ViewCompat.setOnApplyWindowInsetsListener(root, (v, insets) -> {
            final Insets bars = insets.getInsets(WindowInsetsCompat.Type.systemBars());
            v.setPadding(bars.left, bars.top, bars.right, applyBottom ? bars.bottom : 0);
            return insets;
        });
    }

    static float dp(@NonNull Context ctx, float v) {
        return TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, ctx.getResources().getDisplayMetrics());
    }

    static int color(@NonNull Context ctx, int attr, int fallback) {
        return MaterialColors.getColor(ctx, attr, fallback);
    }

    /** Android 17 Expressive segmented card shape (22dp outer / 6dp inner). */
    static void styleSegmentedCard(@NonNull MaterialCardView card, int pos, int count) {
        final float big = dp(card.getContext(), 22f);
        final float small = dp(card.getContext(), 6f);
        final boolean first = (pos == 0);
        final boolean last = (pos == count - 1);
        final float top = first ? big : small;
        final float bot = last ? big : small;
        card.setShapeAppearanceModel(
                ShapeAppearanceModel.builder()
                        .setTopLeftCorner(CornerFamily.ROUNDED, top)
                        .setTopRightCorner(CornerFamily.ROUNDED, top)
                        .setBottomLeftCorner(CornerFamily.ROUNDED, bot)
                        .setBottomRightCorner(CornerFamily.ROUNDED, bot)
                        .build());
    }
}
