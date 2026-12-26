// SPDX-License-Identifier: GPL-2.0-or-later
package app.speczone2100;

import android.app.Activity;
import android.content.Intent;
import android.content.res.AssetManager;
import android.os.Bundle;
import android.os.StatFs;
import android.util.Base64;
import android.util.Log;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.KeyStore;
import java.security.cert.Certificate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Gets everything the engine reads from disk ready, then starts it. After the first start of a
 * version this takes a fraction of a second and shows nothing.
 */
public class SetupActivity extends Activity {
    private static final String TAG = "Speczone";

    private ProgressBar progress;
    private TextView label;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        label = new TextView(this);
        label.setTextSize(18);
        label.setGravity(Gravity.CENTER);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(1000);
        progress.setVisibility(ProgressBar.INVISIBLE);

        final int pad = (int) (48 * getResources().getDisplayMetrics().density);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setGravity(Gravity.CENTER);
        layout.setPadding(pad, pad, pad, pad);
        layout.addView(label);
        layout.addView(progress, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        setContentView(layout);

        new Thread(this::prepare, "setup").start();
    }

    private void prepare() {
        try {
            exportCertificates(new File(getFilesDir(), "cacert.pem"));
            unpackGameData();
        } catch (NoSpaceException e) {
            showMessage(getString(R.string.no_space, e.megabytesMissing));
            return;
        } catch (Exception e) {
            Log.e(TAG, "Setup failed", e);
            showMessage(getString(R.string.setup_failed, String.valueOf(e.getMessage())));
            return;
        }
        runOnUiThread(() -> {
            if (isFinishing() || isDestroyed()) {
                return;
            }
            Intent game = new Intent(this, GameActivity.class);
            // Only these two reach the engine, and GameActivity checks what they contain
            for (String name : GameActivity.EXTRAS) {
                String value = getIntent().getStringExtra(name);
                if (value != null) {
                    game.putExtra(name, value);
                }
            }
            startActivity(game);
            finish();
            overridePendingTransition(0, 0);
        });
    }

    private void showMessage(String message) {
        runOnUiThread(() -> {
            progress.setVisibility(ProgressBar.INVISIBLE);
            label.setText(message);
        });
    }

    private static class NoSpaceException extends IOException {
        final long megabytesMissing;

        NoSpaceException(long bytes) {
            megabytesMissing = bytes / (1024 * 1024) + 1;
        }
    }

    /** Copies assets/data to files/data, once per version of the data. */
    private void unpackGameData() throws IOException {
        AssetManager assets = getAssets();
        // Written by scripts/06-apk.sh: a version line, then "<size> <path>" for each file
        List<String> lines = new ArrayList<>();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(assets.open("data.list"), StandardCharsets.UTF_8))) {
            for (String line; (line = reader.readLine()) != null; ) {
                if (!line.isEmpty()) {
                    lines.add(line);
                }
            }
        }
        final String version = lines.remove(0);
        final File data = new File(getFilesDir(), "data");
        final File stamp = new File(data, ".version");
        if (stamp.isFile() && version.equals(new String(Files.readAllBytes(stamp.toPath()), StandardCharsets.UTF_8))) {
            return;
        }

        final File partial = new File(getFilesDir(), "data.partial");
        deleteTree(partial);
        deleteTree(data);

        long total = 0;
        for (String line : lines) {
            total += Long.parseLong(line.substring(0, line.indexOf(' ')));
        }
        final long needed = total + 50L * 1024 * 1024;
        final long available = new StatFs(getFilesDir().getPath()).getAvailableBytes();
        if (available < needed) {
            throw new NoSpaceException(needed - available);
        }

        runOnUiThread(() -> {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            label.setText(R.string.unpacking);
            progress.setVisibility(ProgressBar.VISIBLE);
        });

        long done = 0;
        final byte[] buffer = new byte[256 * 1024];
        for (String line : lines) {
            final int space = line.indexOf(' ');
            final long size = Long.parseLong(line.substring(0, space));
            final String path = line.substring(space + 1);
            final File target = new File(partial, path);
            Files.createDirectories(target.getParentFile().toPath());
            long written = 0;
            try (InputStream in = assets.open("data/" + path, AssetManager.ACCESS_STREAMING);
                 OutputStream out = new FileOutputStream(target)) {
                for (int count; (count = in.read(buffer)) > 0; ) {
                    out.write(buffer, 0, count);
                    written += count;
                    done += count;
                    final int permille = (int) (done * 1000 / total);
                    runOnUiThread(() -> progress.setProgress(permille));
                }
            }
            if (written != size) {
                throw new IOException(path + ": expected " + size + " bytes, got " + written);
            }
        }
        Files.write(new File(partial, ".version").toPath(), version.getBytes(StandardCharsets.UTF_8));
        if (!partial.renameTo(data)) {
            throw new IOException("could not move the unpacked files into place");
        }
    }

    private static void deleteTree(File file) {
        File[] children = file.listFiles();
        if (children != null) {
            for (File child : children) {
                deleteTree(child);
            }
        }
        file.delete();
    }

    /** The engine's HTTPS library reads a certificate file, which Android does not have: write one. */
    private static void exportCertificates(File target) throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidCAStore");
        store.load(null);
        StringBuilder pem = new StringBuilder();
        for (String alias : Collections.list(store.aliases())) {
            if (!alias.startsWith("system:")) {
                continue; // like any other app, don't trust authorities added by the user
            }
            Certificate certificate = store.getCertificate(alias);
            pem.append("-----BEGIN CERTIFICATE-----\n")
               .append(Base64.encodeToString(certificate.getEncoded(), Base64.DEFAULT))
               .append("-----END CERTIFICATE-----\n");
        }
        File partial = new File(target.getPath() + ".partial");
        Files.write(partial.toPath(), pem.toString().getBytes(StandardCharsets.US_ASCII));
        if (!partial.renameTo(target)) {
            throw new IOException("could not write the certificate list");
        }
    }
}
