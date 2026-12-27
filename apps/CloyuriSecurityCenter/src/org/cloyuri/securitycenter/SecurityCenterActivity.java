package org.cloyuri.securitycenter;
import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
public class SecurityCenterActivity extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        Intent intent = new Intent().setClassName("com.android.settings",
                "com.android.settings.security.CloyuriCenterEntryActivity");
        startActivity(intent);
        finish();
    }
}
