// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.securitycenter;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.LayoutInflater;
import android.view.Menu;
import android.view.MenuItem;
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
import com.google.android.material.card.MaterialCardView;
import com.google.android.material.chip.Chip;
import com.google.android.material.chip.ChipGroup;
import com.google.android.material.materialswitch.MaterialSwitch;

import java.text.Collator;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class AppPermissionListActivity extends AppCompatActivity {
    public static final String EXTRA_MODE = "mode";
    public static final String EXTRA_TITLE_RES = "title_res";

    private static final int MENU_ALLOW_ALL = 1;
    private static final int MENU_DENY_ALL = 2;

    private static final ExecutorService sExecutor = Executors.newSingleThreadExecutor();
    private final Handler mMainHandler = new Handler(Looper.getMainLooper());

    private String mMode = SecurityStore.MODE_SENSORS;
    private final List<AppRow> mAll = new ArrayList<>();
    private final List<AppRow> mFiltered = new ArrayList<>();
    private String mQuery = "";
    private boolean mOnlyDenied = false;
    private boolean mShowSystem = false;

    private AppAdapter mAdapter;
    private View mLoading;
    private View mEmpty;

    private static final class AppRow {
        final ApplicationInfo ai;
        final String label;
        final Drawable icon;
        final boolean isSystem;
        boolean allowed;

        AppRow(ApplicationInfo ai, String label, Drawable icon, boolean isSystem, boolean allowed) {
            this.ai = ai;
            this.label = label;
            this.icon = icon;
            this.isSystem = isSystem;
            this.allowed = allowed;
        }
    }

    @Override
    protected void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_app_list);
        UiHelper.setupEdgeToEdge(this, findViewById(R.id.sec_root), true);

        final String mode = getIntent().getStringExtra(EXTRA_MODE);
        if (!TextUtils.isEmpty(mode)) mMode = mode;
        final int titleRes = getIntent().getIntExtra(EXTRA_TITLE_RES, R.string.sec_sensors_title);

        final MaterialToolbar toolbar = findViewById(R.id.sec_toolbar);
        toolbar.setTitle(titleRes);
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
        mAdapter = new AppAdapter();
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

    @Override
    public boolean onCreateOptionsMenu(Menu menu) {
        menu.add(Menu.NONE, MENU_ALLOW_ALL, Menu.NONE, R.string.sec_allow_all);
        menu.add(Menu.NONE, MENU_DENY_ALL, Menu.NONE, R.string.sec_deny_all);
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(@NonNull MenuItem item) {
        if (item.getItemId() == MENU_ALLOW_ALL || item.getItemId() == MENU_DENY_ALL) {
            final boolean allow = item.getItemId() == MENU_ALLOW_ALL;
            final List<ApplicationInfo> targets = new ArrayList<>();
            for (AppRow row : mFiltered) {
                row.allowed = allow;
                targets.add(row.ai);
            }
            mAdapter.notifyDataSetChanged();
            final Context appCtx = getApplicationContext();
            sExecutor.execute(() -> SecurityStore.setAllAllowed(appCtx, mMode, targets, allow));
            return true;
        }
        return super.onOptionsItemSelected(item);
    }

    private void loadApps() {
        if (mAll.isEmpty()) mLoading.setVisibility(View.VISIBLE);
        final Context appCtx = getApplicationContext();
        sExecutor.execute(() -> {
            final PackageManager pm = appCtx.getPackageManager();
            final Set<String> denied = SecurityStore.readDeniedPackages(appCtx, mMode);
            final List<AppRow> rows = new ArrayList<>();
            for (ApplicationInfo ai : pm.getInstalledApplications(0)) {
                if (ai == null || TextUtils.isEmpty(ai.packageName)) continue;
                if (SecurityStore.isAlwaysAllowed(ai)) continue;
                final boolean isSystem = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                final CharSequence cs = ai.loadLabel(pm);
                final String label = TextUtils.isEmpty(cs) ? ai.packageName : cs.toString();
                rows.add(new AppRow(ai, label, ai.loadIcon(pm), isSystem,
                        !denied.contains(ai.packageName)));
            }
            final Collator collator = Collator.getInstance();
            rows.sort((a, b) -> {
                if (a.allowed != b.allowed) return a.allowed ? 1 : -1;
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
        for (AppRow r : mAll) {
            if (!mShowSystem && r.isSystem && r.allowed) continue;
            if (mOnlyDenied && r.allowed) continue;
            if (!mQuery.isEmpty()
                    && !r.label.toLowerCase(Locale.ROOT).contains(mQuery)
                    && !r.ai.packageName.toLowerCase(Locale.ROOT).contains(mQuery)) {
                continue;
            }
            mFiltered.add(r);
        }
        mAdapter.notifyDataSetChanged();
        mEmpty.setVisibility(mFiltered.isEmpty() && mLoading.getVisibility() != View.VISIBLE
                ? View.VISIBLE : View.GONE);
    }

    private final class AppAdapter extends RecyclerView.Adapter<AppHolder> {
        @NonNull
        @Override
        public AppHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
            final View v = LayoutInflater.from(parent.getContext())
                    .inflate(R.layout.item_sec_app_row, parent, false);
            return new AppHolder(v);
        }

        @Override
        public void onBindViewHolder(@NonNull AppHolder h, int pos) {
            final AppRow row = mFiltered.get(pos);
            UiHelper.styleSegmentedCard(h.card, pos, mFiltered.size());
            h.icon.setImageDrawable(row.icon);
            h.title.setText(row.label);
            h.subtitle.setText(row.allowed ? R.string.sec_row_allowed : R.string.sec_row_denied);
            h.sw.setOnCheckedChangeListener(null);
            h.sw.setChecked(row.allowed);
            h.sw.setOnCheckedChangeListener((btn, checked) -> {
                row.allowed = checked;
                h.subtitle.setText(checked ? R.string.sec_row_allowed : R.string.sec_row_denied);
                final Context appCtx = getApplicationContext();
                sExecutor.execute(() -> SecurityStore.setAllowed(
                        appCtx, mMode, row.ai.packageName, row.ai.uid, checked));
            });
            h.card.setOnClickListener(v -> h.sw.toggle());
        }

        @Override
        public int getItemCount() {
            return mFiltered.size();
        }
    }

    private static final class AppHolder extends RecyclerView.ViewHolder {
        final MaterialCardView card;
        final ImageView icon;
        final TextView title;
        final TextView subtitle;
        final MaterialSwitch sw;

        AppHolder(@NonNull View itemView) {
            super(itemView);
            card = itemView.findViewById(R.id.sec_row_card);
            icon = itemView.findViewById(R.id.sec_row_icon);
            title = itemView.findViewById(R.id.sec_row_title);
            subtitle = itemView.findViewById(R.id.sec_row_subtitle);
            sw = itemView.findViewById(R.id.sec_row_switch);
        }
    }
}
