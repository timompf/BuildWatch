package io.github.timompf.buildwatch.vorort;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Insets;
import android.location.LocationManager;
import android.net.Uri;
import android.net.http.HttpResponseCache;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.util.Base64;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** Hülle um die Oberfläche in app/web: Dateien, Kamera, Weitergeben und Kartenabruf. */
public final class Haupt extends Activity {
    private static final String HOST = "appassets.androidplatform.net"; // von Google für App-Inhalte reserviert, geht nie ins Netz
    private static final int WAEHLEN = 1, SICHERN = 2, ORTEN = 3;
    private static final long MAX = 400L << 20;

    private WebView web;
    private Set<String> dienste;
    private ValueCallback<Uri[]> wahl;
    private GeolocationPermissions.Callback ortung;
    private File foto;
    private File ausgabe; // Projektdatei, die gerade weitergegeben wird
    private volatile File eingang;
    private Update update;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        try { HttpResponseCache.install(new File(getCacheDir(), "karten"), 200L << 20); } catch (IOException e) { /* dann ohne Zwischenspeicher */ }
        try (InputStream in = getAssets().open("netz.txt")) { dienste = new HashSet<>(Arrays.asList(new String(alles(in), StandardCharsets.UTF_8).trim().split("\\s+"))); }
        catch (IOException e) { throw new IllegalStateException(e); }
        if ((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0) WebView.setWebContentsDebuggingEnabled(true);
        if (b != null && b.getString("foto") != null) foto = new File(b.getString("foto"));

        update = new Update(this, this::melde);

        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.grund));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        schriftgroesse(getResources().getConfiguration());
        web.addJavascriptInterface(new Geraet(), "Geraet");
        web.setWebViewClient(new Seiten());
        web.setWebChromeClient(new Fenster());
        FrameLayout rahmen = new FrameLayout(this);
        rahmen.setBackgroundColor(getColor(R.color.grund));
        rahmen.addView(web);
        if (Build.VERSION.SDK_INT >= 30) { // seit Android 15 liegt die App unter Leisten und Tastatur
            getWindow().setDecorFitsSystemWindows(false);
            rahmen.setOnApplyWindowInsetsListener((v, i) -> {
                Insets r = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(r.left, r.top, r.right, r.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(rahmen);
        if (b == null) annehmen(getIntent());
        web.loadUrl("https://" + HOST + "/index.html");
    }

    /** Hell und dunkel wechseln, ohne die Seite neu zu laden: Der offene Plan bleibt stehen. */
    @Override public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        schriftgroesse(c);
        int grund = getColor(R.color.grund);
        web.setBackgroundColor(grund);
        ((FrameLayout) web.getParent()).setBackgroundColor(grund);
        getWindow().setStatusBarColor(grund);
        getWindow().setNavigationBarColor(grund);
        if (Build.VERSION.SDK_INT >= 30) {
            int hell = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(getResources().getBoolean(R.bool.hell) ? hell : 0, hell);
        }
    }

    /** Schriftgröße aus den Android-Einstellungen. Über 200 % passen die Leisten nicht mehr. */
    private void schriftgroesse(Configuration c) { web.getSettings().setTextZoom(Math.round(100 * Math.min(c.fontScale, 2f))); }

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        annehmen(i);
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        if (foto != null) b.putString("foto", foto.getPath());
    }

    @Override protected void onPause() {
        super.onPause();
        HttpResponseCache c = HttpResponseCache.getInstalled();
        if (c != null) c.flush();
    }

    @Override protected void onDestroy() {
        update.ende();
        ((FrameLayout) web.getParent()).removeAllViews();
        web.destroy();
        super.onDestroy();
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        web.evaluateJavascript("typeof zurueck === 'function' && zurueck()", r -> { if (!"true".equals(r)) moveTaskToBack(true); });
    }

    private void melde(String was, String text) {
        runOnUiThread(() -> web.evaluateJavascript("typeof vomGeraet === 'function' && vomGeraet('" + was + "', '" + text + "')", null));
    }

    // --- Projektdatei aus Mail, Cloud oder Dateimanager ---
    @SuppressWarnings("deprecation")
    private void annehmen(Intent i) {
        if (i == null || (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return;
        Uri u = Intent.ACTION_VIEW.equals(i.getAction()) ? i.getData() : Intent.ACTION_SEND.equals(i.getAction()) ? (Uri) i.getParcelableExtra(Intent.EXTRA_STREAM) : null;
        if (u == null || !"content".equals(u.getScheme()) || getPackageName().concat(".ablage").equals(u.getAuthority())) return;
        new Thread(() -> {
            File f = new File(getCacheDir(), "eingang");
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream out = new FileOutputStream(f)) {
                if (in == null) throw new IOException();
                kopiere(in, out);
                eingang = f;
                melde("eingang", "");
            } catch (IOException | SecurityException e) { melde("fehler", "Die Datei lässt sich nicht lesen."); }
        }).start();
    }

    // --- Seiten und Karten ---
    private final class Seiten extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !HOST.equals(r.getUrl().getHost()); }

        @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            if ("blob".equals(u.getScheme()) || "data".equals(u.getScheme())) return null;
            if (!HOST.equals(u.getHost())) return antwort(403, "text/plain", null);
            String pfad = String.valueOf(u.getPath()).substring(1);
            try {
                if (pfad.equals("netz")) return karte(u.getQueryParameter("u"));
                if (pfad.equals("eingang")) {
                    File f = eingang;
                    eingang = null;
                    return f == null ? antwort(404, "text/plain", null) : antwort(200, "application/octet-stream", new FileInputStream(f));
                }
                String endung = pfad.substring(pfad.lastIndexOf('.') + 1);
                String art = endung.equals("js") ? "text/javascript" : endung.equals("ttf") ? "font/ttf" : MimeTypeMap.getSingleton().getMimeTypeFromExtension(endung);
                return antwort(200, art == null ? "text/plain" : art, getAssets().open(pfad));
            } catch (IOException e) { return antwort(404, "text/plain", null); }
        }

        @Override public boolean onRenderProcessGone(WebView v, android.webkit.RenderProcessGoneDetail d) { // etwa bei Speichermangel: neu laden, alles ist gesichert
            recreate();
            return true;
        }
    }

    private static WebResourceResponse antwort(int code, String art, InputStream in) {
        return new WebResourceResponse(art, art.startsWith("text/") ? "utf-8" : null, code, code == 200 ? "OK" : "Fehler", Collections.singletonMap("Cache-Control", "no-store"),
                in == null ? new ByteArrayInputStream(new byte[0]) : in);
    }

    /** Nur die Kartendienste aus netz.txt, nur verschlüsselt. */
    private WebResourceResponse karte(String url) {
        try {
            URL u = new URL(url);
            if (!"https".equals(u.getProtocol()) || !dienste.contains(u.getHost())) return antwort(403, "text/plain", null);
            HttpURLConnection c = (HttpURLConnection) u.openConnection();
            c.setRequestProperty("User-Agent", "BuildWatch-App/1.0 (Android)");
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(10000);
            c.setReadTimeout(20000);
            int code = c.getResponseCode();
            if (code != 200) { c.disconnect(); return antwort(code >= 400 && code < 600 ? code : 502, "text/plain", null); }
            String art = c.getContentType();
            return antwort(200, art == null ? "application/octet-stream" : art.split(";")[0].trim(), new ByteArrayInputStream(alles(c.getInputStream())));
        } catch (IOException e) {
            WebResourceResponse a = antwort(504, "text/plain", null);
            a.setResponseHeaders(Map.of("Cache-Control", "no-store", "X-Grund", e.getClass().getSimpleName()));
            return a;
        }
    }

    // --- Dateien und Kamera ---
    private final class Fenster extends WebChromeClient {
        @Override public void onGeolocationPermissionsShowPrompt(String seite, GeolocationPermissions.Callback cb) {
            if (!HOST.equals(Uri.parse(seite).getHost())) { cb.invoke(seite, false, false); return; }
            if (darfOrten()) { cb.invoke(seite, true, false); return; }
            ortung = cb;
            requestPermissions(new String[] {Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, ORTEN);
        }

        @Override public void onGeolocationPermissionsHidePrompt() { ortung = null; }

        @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
            if (wahl != null) wahl.onReceiveValue(null);
            wahl = cb;
            foto = null;
            Intent i;
            if (p.isCaptureEnabled()) {
                foto = new File(Ablage.ordner(Haupt.this), "foto-" + System.currentTimeMillis() + ".jpg");
                Uri ziel = Ablage.uri(foto);
                i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, ziel).addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                i.setClipData(ClipData.newRawUri("", ziel));
            } else {
                boolean bild = p.getAcceptTypes().length > 0 && p.getAcceptTypes()[0].startsWith("image/");
                i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(bild ? "image/*" : "*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            }
            try { startActivityForResult(i, WAEHLEN); }
            catch (ActivityNotFoundException e) {
                wahl = null;
                cb.onReceiveValue(null);
                melde("fehler", p.isCaptureEnabled() ? "Auf diesem Gerät ist keine Kamera-App." : "Auf diesem Gerät ist keine Dateiauswahl.");
            }
            return true;
        }
    }

    private boolean darfOrten() { // „Ungefähr“ reicht, dann ist der Kreis in der Karte größer
        return checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
    }

    @Override public void onRequestPermissionsResult(int was, String[] rechte, int[] antworten) {
        super.onRequestPermissionsResult(was, rechte, antworten);
        if (was != ORTEN || ortung == null) return;
        ortung.invoke("https://" + HOST + "/", darfOrten(), false);
        ortung = null;
    }

    @Override protected void onActivityResult(int was, int code, Intent i) {
        super.onActivityResult(was, code, i);
        if (was == WAEHLEN && wahl != null) {
            Uri[] u = null;
            if (code == RESULT_OK && foto != null) u = foto.length() > 0 ? new Uri[] {Ablage.uri(foto)} : null;
            else if (code == RESULT_OK && i != null && i.getClipData() != null) {
                u = new Uri[i.getClipData().getItemCount()];
                for (int n = 0; n < u.length; n++) u[n] = i.getClipData().getItemAt(n).getUri();
            } else if (code == RESULT_OK && i != null && i.getData() != null) u = new Uri[] {i.getData()};
            wahl.onReceiveValue(u);
            wahl = null;
        } else if (was == SICHERN && code == RESULT_OK && i != null && i.getData() != null && ausgabe != null) {
            Uri ziel = i.getData();
            File von = ausgabe;
            new Thread(() -> {
                try (InputStream in = new FileInputStream(von); OutputStream out = getContentResolver().openOutputStream(ziel, "wt")) {
                    if (out == null) throw new IOException();
                    kopiere(in, out);
                } catch (IOException | SecurityException e) { melde("fehler", "Die Datei lässt sich dort nicht sichern."); return; }
                melde("gesichert", "");
            }).start();
        }
    }

    /** Aufrufe aus app/web/teile.js. Läuft neben der Oberfläche. */
    private final class Geraet {
        @JavascriptInterface public void beginnen(String name) {
            File[] alt = Ablage.ordner(Haupt.this).listFiles(); // die letzte Weitergabe kann noch laufen, ältere nicht mehr
            if (alt != null) for (File f : alt) if (f.lastModified() < System.currentTimeMillis() - 3600_000L) f.delete();
            ausgabe = new File(Ablage.ordner(Haupt.this), new File(name).getName());
            ausgabe.delete();
        }

        @JavascriptInterface public boolean teil(String b64) {
            try (OutputStream out = new FileOutputStream(ausgabe, true)) { out.write(Base64.decode(b64, Base64.DEFAULT)); return true; }
            catch (IOException e) { return false; }
        }

        @JavascriptInterface public void teilen() {
            Uri u = Ablage.uri(ausgabe);
            Intent i = new Intent(Intent.ACTION_SEND).setType("application/octet-stream").putExtra(Intent.EXTRA_STREAM, u).putExtra(Intent.EXTRA_SUBJECT, ausgabe.getName())
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            i.setClipData(ClipData.newRawUri("", u));
            runOnUiThread(() -> startActivity(Intent.createChooser(i, null)));
        }

        @JavascriptInterface public void sichern() {
            Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream").putExtra(Intent.EXTRA_TITLE, ausgabe.getName());
            runOnUiThread(() -> {
                try { startActivityForResult(i, SICHERN); } catch (ActivityNotFoundException e) { melde("fehler", "Auf diesem Gerät ist keine Dateiauswahl."); }
            });
        }

        @JavascriptInterface public boolean ortungAn() {
            LocationManager m = getSystemService(LocationManager.class);
            return m != null && m.isLocationEnabled();
        }

        @JavascriptInterface public void updateSuchen() { update.suchen(); }

        @JavascriptInterface public void updateInstallieren() { update.installieren(); }

        @JavascriptInterface public String eingang() { return eingang == null ? "" : "da"; }
    }

    private static void kopiere(InputStream in, OutputStream out) throws IOException {
        byte[] b = new byte[1 << 16];
        long summe = 0;
        for (int n; (n = in.read(b)) > 0; ) {
            if ((summe += n) > MAX) throw new IOException("zu groß");
            out.write(b, 0, n);
        }
    }

    private static byte[] alles(InputStream in) throws IOException {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        kopiere(in, out);
        in.close();
        return out.toByteArray();
    }
}
