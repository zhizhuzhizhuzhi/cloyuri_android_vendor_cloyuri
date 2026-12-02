// SPDX-License-Identifier: Apache-2.0
package org.cloyuri.securitycenter;

import android.app.Application;

import com.google.android.material.color.DynamicColors;

public final class SecurityCenterApp extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        SecurityStore.restoreSystemApps(this);
        DynamicColors.applyToActivitiesIfAvailable(this);
    }
}
