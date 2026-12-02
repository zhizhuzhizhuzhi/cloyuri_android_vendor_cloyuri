// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.securitycenter;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.view.LayoutInflater;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.appcompat.app.AppCompatActivity;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import com.google.android.material.appbar.MaterialToolbar;
import com.google.android.material.card.MaterialCardView;
import com.google.android.material.chip.ChipGroup;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;
import com.google.android.material.materialswitch.MaterialSwitch;

import java.text.Collator;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class AppJumpRulesActivity extends AppCompatActivity {
    public static final String EXTRA_FILTER_SRC_PKG = "filter_src_pkg";

    private static final int MENU_CLEAR_ALL = 1;
    private static final int FILTER_ALL = 0;
    private static final int FILTER_ALLOW = 1;
    private static final int FILTER_DENY = 2;

    private static final ExecutorService sExecutor = Executors.newSingleThreadExecutor();
    private final Handler mMainHandler = new Handler(Looper.getMainLooper());

    private String mFilterSrcPkg;
    private int mFilter = FILTER_ALL;
    private final List<RuleRow> mAll = new ArrayList<>();
    private final List<RuleRow> mVisible = new ArrayList<>();

    private MaterialCardView mGuardCard;
    private TextView mGuardTitle;
    private TextView mGuardSummary;
    private MaterialSwitch mGuardSwitch;
    private RuleAdapter mAdapter;
    private TextView mEmptyView;

    private static final class RuleRow {
        final String srcPkg;
        final String dstPkg;
        final String srcLabel;
        final String dstLabel;
        final Drawable srcIcon;
        final Drawable dstIcon;
        boolean allowed;

        RuleRow(String srcPkg, String dstPkg, String srcLabel, String dstLabel,
                Drawable srcIcon, Drawable dstIcon, boolean allowed) {
            this.srcPkg = srcPkg;
            this.dstPkg = dstPkg;
            this.srcLabel = srcLabel;
            this.dstLabel = dstLabel;
            this.srcIcon = srcIcon;
            this.dstIcon = dstIcon;
            this.allowed = allowed;
        }
    }

    @Override
    protected void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_jump_rules);
        UiHelper.setupEdgeToEdge(this, findViewById(R.id.sec_root), true);

        final MaterialToolbar toolbar = findViewById(R.id.sec_toolbar);
        setSupportActionBar(toolbar);
        toolbar.setNavigationOnClickListener(v -> finish());

        mFilterSrcPkg = getIntent().getStringExtra(EXTRA_FILTER_SRC_PKG);
        if (!TextUtils.isEmpty(mFilterSrcPkg)) {
            toolbar.setSubtitle(SecurityStore.resolveAppLabel(getPackageManager(), mFilterSrcPkg));
        }

        mGuardCard = findViewById(R.id.jump_guard_card);
        mGuardTitle = findViewById(R.id.jump_guard_title);
        mGuardSummary = findViewById(R.id.jump_guard_summary);
        mGuardSwitch = findViewById(R.id.jump_guard_switch);
        mEmptyView = findViewById(R.id.jump_rules_empty);

        final RecyclerView recycler = findViewById(R.id.jump_rules_recycler);
        recycler.setLayoutManager(new LinearLayoutManager(this));
        mAdapter = new RuleAdapter(this);
        recycler.setAdapter(mAdapter);

        final boolean enabled = SecurityStore.isJumpGuardEnabled(this);
        mGuardSwitch.setChecked(enabled);
        updateGuardCardStyle(enabled);
        mGuardSwitch.setOnCheckedChangeListener((btn, checked) -> {
            updateGuardCardStyle(checked);
            final Context appCtx = getApplicationContext();
            sExecutor.execute(() -> SecurityStore.setJumpGuardEnabled(appCtx, checked));
        });
        mGuardCard.setOnClickListener(v -> mGuardSwitch.toggle());

        final ChipGroup chips = findViewById(R.id.jump_filter_group);
        chips.setOnCheckedStateChangeListener((group, ids) -> {
            final int id = ids.isEmpty() ? R.id.jump_chip_all : ids.get(0);
            if (id == R.id.jump_chip_allow) mFilter = FILTER_ALLOW;
            else if (id == R.id.jump_chip_deny) mFilter = FILTER_DENY;
            else mFilter = FILTER_ALL;
            applyFilter();
        });

        findViewById(R.id.jump_btn_add).setOnClickListener(v -> startAddRuleFlow());
    }

    private void updateGuardCardStyle(boolean checked) {
        final int bg = UiHelper.color(this, checked
                ? com.google.android.material.R.attr.colorPrimaryContainer
                : com.google.android.material.R.attr.colorSurfaceContainerHigh, 0xFFEADDFF);
        final int fg = UiHelper.color(this, checked
                ? com.google.android.material.R.attr.colorOnPrimaryContainer
                : com.google.android.material.R.attr.colorOnSurface, 0xFF1D1B20);
        mGuardCard.setCardBackgroundColor(bg);
        mGuardTitle.setTextColor(fg);
        mGuardSummary.setTextColor(fg);
    }

    @Override
    protected void onResume() {
        super.onResume();
        final boolean enabled = SecurityStore.isJumpGuardEnabled(this);
        mGuardSwitch.setChecked(enabled);
        updateGuardCardStyle(enabled);
        loadRules();
    }

    @Override
    public boolean onCreateOptionsMenu(Menu menu) {
        menu.add(Menu.NONE, MENU_CLEAR_ALL, Menu.NONE, R.string.sec_clear);
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(@NonNull MenuItem item) {
        if (item.getItemId() == MENU_CLEAR_ALL) {
            SecurityStore.clearJumpRules(this);
            loadRules();
            return true;
        }
        return super.onOptionsItemSelected(item);
    }

    private void loadRules() {
        final Context appCtx = getApplicationContext();
        sExecutor.execute(() -> {
            final PackageManager pm = appCtx.getPackageManager();
            final List<SecurityStore.JumpRule> raw = SecurityStore.readJumpRules(appCtx);
            final List<RuleRow> rows = new ArrayList<>();
            for (SecurityStore.JumpRule r : raw) {
                if (!TextUtils.isEmpty(mFilterSrcPkg) && !mFilterSrcPkg.equals(r.srcPackage)) {
                    continue;
                }
                rows.add(new RuleRow(
                        r.srcPackage,
                        r.dstPackage,
                        SecurityStore.resolveAppLabel(pm, r.srcPackage),
                        SecurityStore.resolveAppLabel(pm, r.dstPackage),
                        loadIcon(pm, r.srcPackage),
                        loadIcon(pm, r.dstPackage),
                        r.allowed));
            }
            final Collator collator = Collator.getInstance();
            rows.sort((a, b) -> {
                int c = collator.compare(a.srcLabel, b.srcLabel);
                return c != 0 ? c : collator.compare(a.dstLabel, b.dstLabel);
            });
            mMainHandler.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                mAll.clear();
                mAll.addAll(rows);
                applyFilter();
            });
        });
    }

    private void applyFilter() {
        mVisible.clear();
        for (RuleRow r : mAll) {
            if (mFilter == FILTER_ALLOW && !r.allowed) continue;
            if (mFilter == FILTER_DENY && r.allowed) continue;
            mVisible.add(r);
        }
        mAdapter.notifyDataSetChanged();
        mEmptyView.setVisibility(mVisible.isEmpty() ? View.VISIBLE : View.GONE);
    }

    private void showEditRuleDialog(RuleRow row) {
        final CharSequence[] choices = new CharSequence[]{
                getString(R.string.sec_jump_always_allow),
                getString(R.string.sec_jump_always_deny),
                getString(R.string.sec_jump_delete_rule)
        };
        new MaterialAlertDialogBuilder(this)
                .setTitle(row.srcLabel + " → " + row.dstLabel)
                .setItems(choices, (d, which) -> {
                    if (which == 0) {
                        SecurityStore.setJumpRule(this, row.srcPkg, row.dstPkg, true);
                    } else if (which == 1) {
                        SecurityStore.setJumpRule(this, row.srcPkg, row.dstPkg, false);
                    } else {
                        SecurityStore.removeJumpRule(this, row.srcPkg, row.dstPkg);
                    }
                    loadRules();
                })
                .setNegativeButton(android.R.string.cancel, null)
                .show();
    }

    private void startAddRuleFlow() {
        final Context appCtx = getApplicationContext();
        sExecutor.execute(() -> {
            final PackageManager pm = appCtx.getPackageManager();
            final List<ApplicationInfo> apps = new ArrayList<>();
            for (ApplicationInfo ai : pm.getInstalledApplications(0)) {
                if (ai == null || TextUtils.isEmpty(ai.packageName)) continue;
                if (SecurityStore.isAlwaysAllowed(ai)) continue;
                if (pm.getLaunchIntentForPackage(ai.packageName) == null) continue;
                apps.add(ai);
            }
            final Collator collator = Collator.getInstance();
            apps.sort((a, b) -> collator.compare(
                    SecurityStore.resolveAppLabel(pm, a.packageName),
                    SecurityStore.resolveAppLabel(pm, b.packageName)));
            final String[] labels = new String[apps.size()];
            final String[] pkgs = new String[apps.size()];
            for (int i = 0; i < apps.size(); i++) {
                pkgs[i] = apps.get(i).packageName;
                labels[i] = SecurityStore.resolveAppLabel(pm, pkgs[i]);
            }
            mMainHandler.post(() -> {
                if (isFinishing() || isDestroyed() || pkgs.length == 0) return;
                if (!TextUtils.isEmpty(mFilterSrcPkg)) {
                    pickTargetApp(mFilterSrcPkg,
                            SecurityStore.resolveAppLabel(getPackageManager(), mFilterSrcPkg),
                            pkgs, labels);
                } else {
                    pickSourceApp(pkgs, labels);
                }
            });
        });
    }

    private void pickSourceApp(String[] pkgs, String[] labels) {
        new MaterialAlertDialogBuilder(this)
                .setTitle(R.string.sec_jump_pick_src)
                .setItems(labels, (d, which) ->
                        pickTargetApp(pkgs[which], labels[which], pkgs, labels))
                .setNegativeButton(android.R.string.cancel, null)
                .show();
    }

    private void pickTargetApp(String srcPkg, String srcLabel, String[] pkgs, String[] labels) {
        new MaterialAlertDialogBuilder(this)
                .setTitle(R.string.sec_jump_pick_dst)
                .setItems(labels, (d, which) -> {
                    final String dstPkg = pkgs[which];
                    if (srcPkg.equals(dstPkg)) return;
                    final String dstLabel = labels[which];
                    new MaterialAlertDialogBuilder(this)
                            .setTitle(srcLabel + " → " + dstLabel)
                            .setPositiveButton(R.string.sec_jump_always_allow, (dd, w) -> {
                                SecurityStore.setJumpRule(this, srcPkg, dstPkg, true);
                                loadRules();
                            })
                            .setNegativeButton(R.string.sec_jump_always_deny, (dd, w) -> {
                                SecurityStore.setJumpRule(this, srcPkg, dstPkg, false);
                                loadRules();
                            })
                            .show();
                })
                .setNegativeButton(android.R.string.cancel, null)
                .show();
    }

    private static Drawable loadIcon(PackageManager pm, String pkg) {
        try {
            return pm.getApplicationIcon(pkg);
        } catch (Exception e) {
            return pm.getDefaultActivityIcon();
        }
    }

    private final class RuleAdapter extends RecyclerView.Adapter<RuleHolder> {
        private final int mAllowBg;
        private final int mAllowFg;
        private final int mDenyBg;
        private final int mDenyFg;

        RuleAdapter(Context ctx) {
            mAllowBg = UiHelper.color(ctx, com.google.android.material.R.attr.colorPrimaryContainer, 0xFFEADDFF);
            mAllowFg = UiHelper.color(ctx, com.google.android.material.R.attr.colorOnPrimaryContainer, 0xFF21005D);
            mDenyBg = UiHelper.color(ctx, com.google.android.material.R.attr.colorErrorContainer, 0xFFF9DEDC);
            mDenyFg = UiHelper.color(ctx, com.google.android.material.R.attr.colorOnErrorContainer, 0xFF410E0B);
        }

        @NonNull
        @Override
        public RuleHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
            final View v = LayoutInflater.from(parent.getContext())
                    .inflate(R.layout.item_jump_rule_row, parent, false);
            return new RuleHolder(v);
        }

        @Override
        public void onBindViewHolder(@NonNull RuleHolder h, int pos) {
            final RuleRow r = mVisible.get(pos);
            UiHelper.styleSegmentedCard(h.card, pos, mVisible.size());
            h.srcIcon.setImageDrawable(r.srcIcon);
            h.dstIcon.setImageDrawable(r.dstIcon);
            h.label.setText(r.srcLabel + " → " + r.dstLabel);
            h.status.setText(r.allowed
                    ? R.string.sec_jump_always_allow
                    : R.string.sec_jump_always_deny);
            h.status.setBackgroundTintList(ColorStateList.valueOf(r.allowed ? mAllowBg : mDenyBg));
            h.status.setTextColor(r.allowed ? mAllowFg : mDenyFg);
            h.card.setOnClickListener(v -> showEditRuleDialog(r));
        }

        @Override
        public int getItemCount() {
            return mVisible.size();
        }
    }

    private static final class RuleHolder extends RecyclerView.ViewHolder {
        final MaterialCardView card;
        final ImageView srcIcon;
        final ImageView dstIcon;
        final TextView label;
        final TextView status;

        RuleHolder(@NonNull View itemView) {
            super(itemView);
            card = itemView.findViewById(R.id.rule_card);
            srcIcon = itemView.findViewById(R.id.rule_src_icon);
            dstIcon = itemView.findViewById(R.id.rule_dst_icon);
            label = itemView.findViewById(R.id.rule_label);
            status = itemView.findViewById(R.id.rule_status);
        }
    }
}
