// SPDX-License-Identifier: Apache-2.0
package com.android.settings.system;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.Map;

public final class CloyuriOtaHostTest {
    private static int checks;
    private static final String CURRENT = "Xiaomi/cloyuri_pudding_gapps/pudding:17/ID/10:user/release-keys";
    private static final String NEW = "Xiaomi/cloyuri_pudding_gapps/pudding:17/ID/12:user/release-keys";

    private interface Attempt {
        void run() throws Exception;
    }

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("Check " + checks + " failed");
        checks++;
    }

    private static void reject(Attempt attempt) throws Exception {
        try {
            attempt.run();
            throw new AssertionError("Expected rejection for check " + checks);
        } catch (IOException expected) {
            checks++;
        }
    }

    private static JSONObject entry() throws Exception {
        return new JSONObject().put("from", CURRENT).put("fingerprint", NEW).put("version", "12")
                .put("timestamp", 300).put("url", "https://updates.example.org/p.zip")
                .put("sha256", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
                .put("size", 3);
    }

    private static JSONObject index(JSONObject... entries) throws Exception {
        JSONArray updates = new JSONArray();
        for (JSONObject obj : entries) updates.put(obj);
        return new JSONObject().put("schema", 1).put("device", "pudding")
                .put("variant", "user").put("edition", "gapps").put("updates", updates);
    }

    private static void copy(CloyuriOtaClient.Update update, File out, String text, boolean cancel)
            throws Exception {
        CloyuriOtaClient.copyVerified(update, new ByteArrayInputStream(text.getBytes("UTF-8")), out,
                () -> cancel, percent -> check(percent >= 0 && percent <= 100));
    }

    // The CLI accepts a local index with a single release and its verified ZIP.
    private static void checkRelease(File indexFile, File zip) throws Exception {
        String json = Files.readString(indexFile.toPath());
        JSONObject catalog = new JSONObject(json);
        check(catalog.getJSONArray("updates").length() == 1);
        CloyuriOtaPackageParser.ParsedPackage pkg = CloyuriOtaPackageParser.parse(zip);
        Map<String, String> meta = pkg.metadata;
        String target = meta.get("post-build");
        String[] parts = target.split("/");
        String version = meta.get("post-build-incremental");
        String device = catalog.getString("device");
        String variant = catalog.getString("variant");
        String edition = catalog.getString("edition");
        long time = Long.parseLong(meta.get("post-timestamp"));
        String priorVersion = meta.getOrDefault("pre-build-incremental", "1");
        String priorFingerprint = meta.getOrDefault("pre-build",
                target.replace("/" + version + ":", "/" + priorVersion + ":"));
        CloyuriOtaClient older = new CloyuriOtaClient(device, parts[1], edition, variant,
                priorFingerprint, priorVersion, time - 1);
        CloyuriOtaClient.Update offer = older.select(json);
        check(offer != null && offer.size == zip.length());
        older.checkMetadata(offer, meta);
        older.checkMetadata(null, meta);
        CloyuriOtaClient installed = new CloyuriOtaClient(device, parts[1], edition, variant,
                target, version, time);
        check(installed.select(json) == null);
        reject(() -> installed.checkMetadata(null, meta));
        // Exercise the same streaming validation as a download without accessing the network.
        File copy = File.createTempFile("cloyuri-host-test", ".zip");
        try (FileInputStream input = new FileInputStream(zip)) {
            CloyuriOtaClient.copyVerified(offer, input, copy, () -> false, unused -> {});
            check(copy.length() == offer.size);
            check(CloyuriOtaPackageParser.parse(copy).payloadOffset == pkg.payloadOffset);
        } finally {
            Files.deleteIfExists(copy.toPath());
        }
        System.out.println("Install offered once and signed metadata matched " + target);
    }

    public static void main(String[] args) throws Exception {
        CloyuriOtaClient client = new CloyuriOtaClient("pudding", "cloyuri_pudding_gapps",
                "GApps", "user", CURRENT, "10", 100);
        check(client.indexUrl(" https://updates.example.org/ota/ ")
                .equals("https://updates.example.org/ota/v1/pudding/gapps/user.json"));
        for (String bad : new String[] {"", "ftp://update", "http://host", "https://u:p@host",
                "https://example.org?secret=1", "https://example.org/#private", "https:////",
                "https://example.org:99999", "https://example.org/a/../b"}) {
            reject(() -> client.indexUrl(bad));
        }
        check(client.select(index().toString()) == null);
        reject(() -> client.select("[]"));
        reject(() -> client.select(index().put("schema", 2).toString()));
        reject(() -> client.select(index().put("variant", "userdebug").toString()));
        reject(() -> client.select(index().put("edition", "vanilla").toString()));
        reject(() -> client.select(index().put("device", "HNAAP").toString()));
        reject(() -> client.select(index(entry().put("size", -1)).toString()));
        reject(() -> client.select(index(entry().put("size", 17L << 30)).toString()));
        reject(() -> client.select(index(entry().put("size", "10")).toString()));
        reject(() -> client.select(index(entry().put("url", "http://host/u.zip")).toString()));
        reject(() -> client.select(index(entry().put("sha256", "ff")).toString()));
        reject(() -> client.select("x".repeat(128 * 1024 + 1)));
        for (String wrong : new String[]{NEW.replace("pudding:", "fuxi:"),
                NEW.replace("_gapps", ""), NEW.replace("user/", "userdebug/"),
                NEW.replace("release-keys", "test-keys"), CURRENT}) {
            check(client.select(index(entry().put("fingerprint", wrong)).toString()) == null);
        }
        check(client.select(index(entry().put("from", "older")).toString()) == null);
        check(client.select(index(entry().put("timestamp", 100)).toString()) == null);
        check(client.select(index(entry().put("timestamp", 99)).toString()) == null);
        CloyuriOtaClient.Update good = client.select(index(entry().put("from", "*").put("size", 9),
                entry(), entry().put("timestamp", 200)).toString());
        check(good != null && good.size == 3 && good.timestamp == 300 && good.from.equals(CURRENT));
        Map<String, String> meta = new HashMap<>();
        meta.put("pre-device", "pudding");
        meta.put("ota-type", "AB");
        meta.put("pre-build", CURRENT);
        meta.put("pre-build-incremental", "10");
        meta.put("post-build", NEW);
        meta.put("post-build-incremental", "12");
        meta.put("post-timestamp", "300");
        client.checkMetadata(good, meta);
        client.checkMetadata(null, meta);
        for (String key : new String[]{"pre-device", "ota-type", "pre-build", "pre-build-incremental",
                "post-build", "post-build-incremental", "post-timestamp", "ota-wipe",
                "ota-downgrade", "spl-downgrade"}) {
            Map<String, String> bad = new HashMap<>(meta);
            bad.put(key, "wrong");
            reject(() -> client.checkMetadata(good, bad));
            reject(() -> client.checkMetadata(null, bad));
        }
        CloyuriOtaClient.Update full = client.select(index(entry().put("from", "*")).toString());
        reject(() -> client.checkMetadata(full, meta));
        meta.remove("pre-build");
        reject(() -> client.checkMetadata(null, meta));
        meta.remove("pre-build-incremental");
        client.checkMetadata(full, meta);
        client.checkMetadata(null, meta);
        for (String wrong : new String[]{NEW.replace("_gapps", ""),
                NEW.replace("/pudding:", "/fuxi:"), NEW.replace("user/", "userdebug/"),
                NEW.replace("release-keys", "test-keys"), NEW.replace(":17/", ":/")}) {
            Map<String, String> bad = new HashMap<>(meta);
            bad.put("post-build", wrong);
            reject(() -> client.checkMetadata(null, bad));
        }
        for (String key : new String[]{"post-build", "post-build-incremental", "post-timestamp"}) {
            Map<String, String> bad = new HashMap<>(meta);
            bad.remove(key);
            reject(() -> client.checkMetadata(null, bad));
        }
        for (String timestamp : new String[]{"-1", "0", "100", "100000000000000000000"}) {
            Map<String, String> bad = new HashMap<>(meta);
            bad.put("post-timestamp", timestamp);
            reject(() -> client.checkMetadata(null, bad));
        }
        reject(() -> client.checkMetadata(good, meta));
        File output = File.createTempFile("ota-test", ".part");
        try {
            copy(good, output, "abc", false);
            check("abc".equals(Files.readString(output.toPath())));
            reject(() -> copy(good, output, "zbc", false));
            reject(() -> copy(good, output, "ab", false));
            reject(() -> copy(good, output, "abcd", false));
            reject(() -> copy(good, output, "abc", true));
        } finally {
            Files.deleteIfExists(output.toPath());
        }
        for (int argIndex = 0; argIndex < args.length; ++argIndex) {
            String arg = args[argIndex];
            if ("--release".equals(arg)) {
                checkRelease(new File(args[++argIndex]), new File(args[++argIndex]));
            } else if (arg.startsWith("--reject=")) {
                reject(() -> CloyuriOtaPackageParser.parse(new File(arg.substring(9))));
            } else if (arg.startsWith("--index=")) {
                check(client.select(Files.readString(new File(arg.substring(8)).toPath())) == null);
            } else {
                File zip = new File(arg);
                CloyuriOtaPackageParser.ParsedPackage result = CloyuriOtaPackageParser.parse(zip);
                check("AB".equals(result.metadata.get("ota-type")));
                try (RandomAccessFile raf = new RandomAccessFile(zip, "r")) {
                    raf.seek(result.payloadOffset);
                    check(raf.readInt() == 0x43724155);
                }
                System.out.println("A/B ZIP " + result.getPreDevice() + " offset "
                        + result.payloadOffset + " size " + result.payloadSize);
            }
        }
        System.out.println("Updater host checks passed " + checks);
    }
}
