// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.securitycenter;

import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.appcompat.app.AppCompatActivity;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import com.google.android.material.appbar.MaterialToolbar;
import com.google.android.material.bottomsheet.BottomSheetDialog;
import com.google.android.material.card.MaterialCardView;
import com.google.android.material.chip.Chip;
import com.google.android.material.chip.ChipGroup;
import com.google.android.material.materialswitch.MaterialSwitch;

import java.text.Collator;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class PerAppSecurityActivity extends AppCompatActivity {
    private static final ExecutorService sExecutor = Executors.newSingleThreadExecutor();
    private final Handler mMainHandler = new Handler(Looper.getMainLooper());

    private final List<AppEntry> mAll = new ArrayList<>();
    private final List<AppEntry> mFiltered = new ArrayList<>();
    private String mQuery = "";
    private boolean mOnlyDenied = false;
    private boolean mShowSystem = false;

    private PerAppAdapter mAdapter;
    private View mLoading;
    private View mEmpty;

    private static final class AppEntry {
        final ApplicationInfo ai;
        final String label;
        final Drawable icon;
        final boolean isSystem;
        boolean denyJump;
        boolean denySensors;
        boolean denyAppList;
        boolean denyClipboard;

        AppEntry(ApplicationInfo ai, String label, Drawable icon, boolean isSystem,
                boolean dj, boolean ds, boolean da, boolean dc) {
            this.ai = ai;
            this.label = label;
            this.icon = icon;
            this.isSystem = isSystem;
            this.denyJump = dj;
            this.denySensors = ds;
            this.denyAppList = da;
            this.denyClipboard = dc;
        }

        int deniedCount() {
            return (denyJump ? 1 : 0) + (denySensors ? 1 : 0)
                    + (denyAppList ? 1 : 0) + (denyClipboard ? 1 : 0);
        }
    }

    @Override
    protected void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_app_list);
        UiHelper.setupEdgeToEdge(this, findViewById(R.id.sec_root), true);

        final MaterialToolbar toolbar = findViewById(R.id.sec_toolbar);
        toolbar.setTitle(R.string.sec_by_app_title);
        setSupportActionBar(toolbar);
        toolbar.setNavigationOnClickListener(v -> finish());

        final EditText searchInput = findViewById(R.id.sec_search_input);
        final View searchClear = findViewById(R.id.sec_search_clear);
        final ChipGroup modeGroup = findViewById(R.id.sec_filter_mode_group);
        final Chip chipSystem = findViewById(R.id.sec_chip_system);
        final RecyclerView recycler = findViewById(R.id.sec_recycler);
        mLoading = findViewById(R.id.sec_loading);
        mEmpty = findViewById(R.id.sec_empty);

        recycler.setLayoutManager(new LinearLayoutManager(this));
        mAdapter = new PerAppAdapter(this);
        recycler.setAdapter(mAdapter);

        searchInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable s) {
                mQuery = s == null ? "" : s.toString().trim().toLowerCase(Locale.ROOT);
                searchClear.setVisibility(mQuery.isEmpty() ? View.GONE : View.VISIBLE);
                applyFilter();
            }
        });
        searchClear.setOnClickListener(v -> searchInput.setText(""));

        modeGroup.setOnCheckedStateChangeListener((group, ids) -> {
            final int id = ids.isEmpty() ? R.id.sec_chip_all : ids.get(0);
            mOnlyDenied = (id == R.id.sec_chip_denied);
            applyFilter();
        });
        chipSystem.setOnCheckedChangeListener((btn, checked) -> {
            mShowSystem = checked;
            applyFilter();
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        loadApps();
    }

    private void loadApps() {
        if (mAll.isEmpty()) mLoading.setVisibility(View.VISIBLE);
        final Context appCtx = getApplicationContext();
        sExecutor.execute(() -> {
            final PackageManager pm = appCtx.getPackageManager();
            final Set<String> dj = new HashSet<>();
            for (SecurityStore.JumpRule jr : SecurityStore.readJumpRules(appCtx)) {
                if (!jr.allowed) dj.add(jr.srcPackage);
            }
            final Set<String> ds = SecurityStore.readDeniedPackages(
                    appCtx, SecurityStore.MODE_SENSORS);
            final Set<String> da = SecurityStore.readDeniedPackages(
                    appCtx, SecurityStore.MODE_APP_LIST);
            final Set<String> dc = SecurityStore.readDeniedPackages(
                    appCtx, SecurityStore.MODE_CLIPBOARD);

            final List<AppEntry> rows = new ArrayList<>();
            for (ApplicationInfo ai : pm.getInstalledApplications(0)) {
                if (ai == null || TextUtils.isEmpty(ai.packageName)) continue;
                if (SecurityStore.isAlwaysAllowed(ai)) continue;
                final boolean isSystem = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                final CharSequence cs = ai.loadLabel(pm);
                final String label = TextUtils.isEmpty(cs) ? ai.packageName : cs.toString();
                rows.add(new AppEntry(ai, label, ai.loadIcon(pm), isSystem,
                        dj.contains(ai.packageName), ds.contains(ai.packageName),
                        da.contains(ai.packageName), dc.contains(ai.packageName)));
            }
            final Collator collator = Collator.getInstance();
            rows.sort((a, b) -> {
                if (a.deniedCount() != b.deniedCount()) {
                    return Integer.compare(b.deniedCount(), a.deniedCount());
                }
                return collator.compare(a.label, b.label);
            });
            mMainHandler.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                mLoading.setVisibility(View.GONE);
                mAll.clear();
                mAll.addAll(rows);
                applyFilter();
            });
        });
    }

    private void applyFilter() {
        mFiltered.clear();
        for (AppEntry e : mAll) {
            if (!mShowSystem && e.isSystem && e.deniedCount() == 0) continue;
            if (mOnlyDenied && e.deniedCount() == 0) continue;
            if (!mQuery.isEmpty()
                    && !e.label.toLowerCase(Locale.ROOT).contains(mQuery)
                    && !e.ai.packageName.toLowerCase(Locale.ROOT).contains(mQuery)) {
                continue;
            }
            mFiltered.add(e);
        }
        mAdapter.notifyDataSetChanged();
        mEmpty.setVisibility(mFiltered.isEmpty() && mLoading.getVisibility() != View.VISIBLE
                ? View.VISIBLE : View.GONE);
    }

    private void showAppSheet(AppEntry entry) {
        final BottomSheetDialog dialog = new BottomSheetDialog(this);
        final View view = LayoutInflater.from(this).inflate(R.layout.sheet_per_app, null);
        dialog.setContentView(view);

        ((ImageView) view.findViewById(R.id.sheet_app_icon)).setImageDrawable(entry.icon);
        ((TextView) view.findViewById(R.id.sheet_app_title)).setText(entry.label);
        ((TextView) view.findViewById(R.id.sheet_app_pkg)).setText(entry.ai.packageName);

        int ruleCnt = 0;
        for (SecurityStore.JumpRule jr : SecurityStore.readJumpRules(this)) {
            if (entry.ai.packageName.equals(jr.srcPackage)) ruleCnt++;
        }
        final TextView jumpCount = view.findViewById(R.id.sheet_jump_count);
        jumpCount.setText(ruleCnt > 0
                ? getString(R.string.sec_jump_rule_count, ruleCnt)
                : getString(R.string.sec_jump_add_rule));

        view.findViewById(R.id.sheet_row_jump).setOnClickListener(v -> {
            dialog.dismiss();
            final Intent i = new Intent(this, AppJumpRulesActivity.class);
            i.putExtra(AppJumpRulesActivity.EXTRA_FILTER_SRC_PKG, entry.ai.packageName);
            startActivity(i);
        });

        bindSheetToggle(view, R.id.sheet_row_sensors, R.id.sheet_sw_sensors,
                !entry.denySensors, allow -> {
                    entry.denySensors = !allow;
                    saveAsync(SecurityStore.MODE_SENSORS, entry.ai, allow);
                    mAdapter.notifyDataSetChanged();
                });
        bindSheetToggle(view, R.id.sheet_row_applist, R.id.sheet_sw_applist,
                !entry.denyAppList, allow -> {
                    entry.denyAppList = !allow;
                    saveAsync(SecurityStore.MODE_APP_LIST, entry.ai, allow);
                    mAdapter.notifyDataSetChanged();
                });
        bindSheetToggle(view, R.id.sheet_row_clipboard, R.id.sheet_sw_clipboard,
                !entry.denyClipboard, allow -> {
                    entry.denyClipboard = !allow;
                    saveAsync(SecurityStore.MODE_CLIPBOARD, entry.ai, allow);
                    mAdapter.notifyDataSetChanged();
                });

        dialog.show();
    }

    private interface ToggleCb {
        void onChanged(boolean checked);
    }

    private void bindSheetToggle(View root, int rowId, int swId, boolean checked, ToggleCb cb) {
        final MaterialSwitch sw = root.findViewById(swId);
        sw.setChecked(checked);
        sw.setOnCheckedChangeListener((b, c) -> cb.onChanged(c));
        root.findViewById(rowId).setOnClickListener(v -> sw.toggle());
    }

    private void saveAsync(String mode, ApplicationInfo ai, boolean allow) {
        final Context appCtx = getApplicationContext();
        sExecutor.execute(() -> SecurityStore.setAllowed(appCtx, mode, ai.packageName, ai.uid, allow));
    }

    private final class PerAppAdapter extends RecyclerView.Adapter<PerAppHolder> {
        private final int mNormalBg;
        private final int mNormalFg;
        private final int mDeniedBg;
        private final int mDeniedFg;

        PerAppAdapter(Context ctx) {
            mNormalBg = UiHelper.color(ctx, com.google.android.material.R.attr.colorSecondaryContainer, 0xFFE8DEF8);
            mNormalFg = UiHelper.color(ctx, com.google.android.material.R.attr.colorOnSecondaryContainer, 0xFF1D192B);
            mDeniedBg = UiHelper.color(ctx, com.google.android.material.R.attr.colorErrorContainer, 0xFFF9DEDC);
            mDeniedFg = UiHelper.color(ctx, com.google.android.material.R.attr.colorOnErrorContainer, 0xFF410E0B);
        }

        @NonNull
        @Override
        public PerAppHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
            final View v = LayoutInflater.from(parent.getContext())
                    .inflate(R.layout.item_sec_app_row, parent, false);
            return new PerAppHolder(v);
        }

        @Override
        public void onBindViewHolder(@NonNull PerAppHolder h, int pos) {
            final AppEntry e = mFiltered.get(pos);
            UiHelper.styleSegmentedCard(h.card, pos, mFiltered.size());
            h.icon.setImageDrawable(e.icon);
            h.title.setText(e.label);
            h.subtitle.setText(e.ai.packageName);
            h.sw.setVisibility(View.GONE);
            h.badge.setVisibility(View.VISIBLE);
            h.chevron.setVisibility(View.VISIBLE);
            final int cnt = e.deniedCount();
            h.badge.setText(cnt == 0
                    ? getString(R.string.sec_all_allowed)
                    : getString(R.string.sec_denied_count, cnt));
            h.badge.setBackgroundTintList(ColorStateList.valueOf(cnt == 0 ? mNormalBg : mDeniedBg));
            h.badge.setTextColor(cnt == 0 ? mNormalFg : mDeniedFg);
            h.card.setOnClickListener(v -> showAppSheet(e));
        }

        @Override
        public int getItemCount() {
            return mFiltered.size();
        }
    }

    private static final class PerAppHolder extends RecyclerView.ViewHolder {
        final MaterialCardView card;
        final ImageView icon;
        final TextView title;
        final TextView subtitle;
        final TextView badge;
        final ImageView chevron;
        final MaterialSwitch sw;

        PerAppHolder(@NonNull View itemView) {
            super(itemView);
            card = itemView.findViewById(R.id.sec_row_card);
            icon = itemView.findViewById(R.id.sec_row_icon);
            title = itemView.findViewById(R.id.sec_row_title);
            subtitle = itemView.findViewById(R.id.sec_row_subtitle);
            badge = itemView.findViewById(R.id.sec_row_badge);
            chevron = itemView.findViewById(R.id.sec_row_chevron);
            sw = itemView.findViewById(R.id.sec_row_switch);
        }
    }
}
