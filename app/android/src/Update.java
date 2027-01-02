package io.github.timompf.buildwatch.vorort;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.os.Build;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.BiConsumer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Neue Fassung der App aus den Veröffentlichungen bei GitHub: suchen, laden, dem System zum Installieren geben.
 * Die Antwort von GitHub sagt nur, dass es etwas gibt. Android fragt vor der Installation nach und lehnt jedes Paket ab,
 * das nicht mit demselben Schlüssel signiert ist wie diese App.
 */
final class Update {
    private static final Pattern PAKET = Pattern.compile("BuildWatch-Vor-Ort-(\\d{1,3})\\.(\\d{1,2})\\.(\\d{1,2})\\.apk");
    private static final Pattern MARKE = Pattern.compile("v\\d+(\\.\\d+){1,3}");
    private static final long MAX = 200L << 20;
    private static final String STAND = "io.github.timompf.buildwatch.vorort.UPDATE";

    private final Context app;
    private final BiConsumer<String, String> melde; // (was, text): text nur aus festen Worten oder Ziffern, er landet in einem Skript
    private String adresse; // erst nach einer erfolgreichen Suche
    private long groesse;
    private volatile int laufend = -1; // Installation, deren Ergebnis zählt
    private final ExecutorService neben = Executors.newSingleThreadExecutor();
    private BroadcastReceiver ohr;

    Update(Context c, BiConsumer<String, String> m) { app = c.getApplicationContext(); melde = m; }

    /** Meldet „update“ mit „Version Bytes“, leer: Die App ist aktuell. */
    void suchen() { neben.execute(() -> {
        try {
            HttpURLConnection c = oeffne(Quelle.LISTE);
            JSONObject j;
            try (InputStream in = c.getInputStream()) { j = new JSONObject(text(in)); }
            String marke = j.getString("tag_name");
            if (!MARKE.matcher(marke).matches()) throw new JSONException("tag_name");
            JSONArray dateien = j.getJSONArray("assets");
            for (int i = 0; i < dateien.length(); i++) {
                Matcher m = PAKET.matcher(dateien.getJSONObject(i).getString("name"));
                long g = dateien.getJSONObject(i).getLong("size");
                if (!m.matches() || g <= 0 || g > MAX) continue;
                if (nummer(m) <= eigene()) break;
                adresse = Quelle.PAKETE + marke + "/" + m.group(); // selbst gebildet, nicht aus der Antwort
                groesse = g;
                melde.accept("update", m.group(1) + "." + m.group(2) + "." + m.group(3) + " " + g);
                return;
            }
            melde.accept("update", "");
        } catch (IOException e) { melde.accept("updateFehler", "GitHub ist nicht erreichbar. Später noch einmal versuchen."); }
        catch (JSONException e) { melde.accept("updateFehler", "GitHub hat unerwartet geantwortet. Später noch einmal versuchen."); }
    }); }

    /** Lädt direkt in eine Installation von Android. Meldet „updateStand“ in Prozent, dann fragt Android nach. */
    void installieren() { neben.execute(() -> {
        if (adresse == null) { melde.accept("updateFehler", "Bitte noch einmal nach Updates suchen."); return; }
        PackageInstaller p = app.getPackageManager().getPackageInstaller();
        laufend = -1;
        for (PackageInstaller.SessionInfo alt : p.getMySessions()) try { p.abandonSession(alt.getSessionId()); } catch (SecurityException e) { /* schon fertig */ }
        int nr = -1;
        try {
            PackageInstaller.SessionParams w = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            w.setAppPackageName(app.getPackageName()); // ein anderes Paket lehnt Android ab
            w.setSize(groesse);
            laufend = nr = p.createSession(w);
            try (PackageInstaller.Session s = p.openSession(nr)) {
                lade(s);
                hoere();
                int frei = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0; // Android trägt das Ergebnis ein
                s.commit(PendingIntent.getBroadcast(app, nr, new Intent(STAND).setPackage(app.getPackageName()), PendingIntent.FLAG_UPDATE_CURRENT | frei).getIntentSender());
            }
        } catch (IOException | SecurityException e) {
            if (nr >= 0) try { p.abandonSession(nr); } catch (SecurityException f) { /* schon fertig */ }
            melde.accept("updateFehler", "Das Update lässt sich nicht laden. Verbindung und freien Speicher prüfen, dann noch einmal versuchen.");
        }
    }); }

    private void lade(PackageInstaller.Session s) throws IOException {
        HttpURLConnection c = oeffne(adresse);
        try (InputStream in = c.getInputStream(); OutputStream out = s.openWrite("app", 0, groesse)) {
            byte[] b = new byte[1 << 16];
            long da = 0, gemeldet = 0;
            for (int n; (n = in.read(b)) > 0; ) {
                if ((da += n) > groesse) throw new IOException("zu groß");
                out.write(b, 0, n);
                long prozent = da * 100 / groesse;
                if (prozent > gemeldet) melde.accept("updateStand", String.valueOf(gemeldet = prozent));
            }
            if (da != groesse) throw new IOException("unvollständig");
            s.fsync(out);
        }
    }

    private synchronized void hoere() {
        if (ohr != null) return;
        ohr = new BroadcastReceiver() {
            @SuppressWarnings("deprecation")
            @Override public void onReceive(Context c, Intent i) {
                if (i.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, -1) != laufend) return; // abgebrochener Versuch
                int stand = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
                if (stand == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                    Intent nachfrage = i.getParcelableExtra(Intent.EXTRA_INTENT);
                    if (nachfrage != null) app.startActivity(nachfrage.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                    melde.accept("updateFrage", "");
                } else if (stand != PackageInstaller.STATUS_SUCCESS) melde.accept("updateFehler", grund(stand)); // bei Erfolg beendet Android die App
            }
        };
        IntentFilter f = new IntentFilter(STAND);
        if (Build.VERSION.SDK_INT >= 33) app.registerReceiver(ohr, f, Context.RECEIVER_NOT_EXPORTED);
        else app.registerReceiver(ohr, f, app.getPackageName() + ".INTERN", null); // nur diese App und das System
    }

    void ende() { neben.shutdown(); if (ohr != null) { app.unregisterReceiver(ohr); ohr = null; } }

    private static String grund(int stand) {
        switch (stand) {
            case PackageInstaller.STATUS_FAILURE_ABORTED: return "Nicht installiert. Die bisherige Fassung bleibt.";
            case PackageInstaller.STATUS_FAILURE_BLOCKED: return "Dieses Gerät erlaubt die Installation nicht.";
            case PackageInstaller.STATUS_FAILURE_CONFLICT: return "Das Paket stammt nicht vom selben Herausgeber und wurde abgelehnt.";
            case PackageInstaller.STATUS_FAILURE_STORAGE: return "Auf dem Gerät ist nicht genug Platz.";
            default: return "Android hat das Update abgelehnt. Die bisherige Fassung bleibt.";
        }
    }

    private long eigene() {
        try { return app.getPackageManager().getPackageInfo(app.getPackageName(), 0).getLongVersionCode(); }
        catch (PackageManager.NameNotFoundException e) { throw new IllegalStateException(e); }
    }

    /** Wie in build.sh. */
    private static long nummer(Matcher m) { return Long.parseLong(m.group(1)) * 10000 + Long.parseLong(m.group(2)) * 100 + Long.parseLong(m.group(3)); }

    private static HttpURLConnection oeffne(String url) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection(); // folgt Weiterleitungen nur innerhalb von https
        c.setRequestProperty("User-Agent", "BuildWatch-App/1.0 (Android)");
        c.setUseCaches(false);
        c.setConnectTimeout(10000);
        c.setReadTimeout(30000);
        if (c.getResponseCode() != 200) { c.disconnect(); throw new IOException("Status"); }
        return c;
    }

    private static String text(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] b = new byte[1 << 14];
        for (int n; (n = in.read(b)) > 0; ) { if (out.size() > 1 << 20) throw new IOException("zu groß"); out.write(b, 0, n); }
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }
}
