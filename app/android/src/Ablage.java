package io.github.timompf.buildwatch.vorort;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;

/** Reicht Dateien aus dem Ordner „ablage“ einzeln an andere Apps: Projektdatei beim Weitergeben, Ziel für Kamerafotos. */
public final class Ablage extends ContentProvider {
    static File ordner(Context c) {
        File f = new File(c.getCacheDir(), "ablage");
        f.mkdirs();
        return f;
    }

    static Uri uri(File f) {
        return new Uri.Builder().scheme("content").authority("io.github.timompf.buildwatch.vorort.ablage").appendPath(f.getName()).build();
    }

    private File datei(Uri u) throws FileNotFoundException {
        String n = u.getLastPathSegment();
        if (n == null || n.contains("/") || n.startsWith(".")) throw new FileNotFoundException();
        return new File(ordner(getContext()), n);
    }

    @Override public boolean onCreate() { return true; }

    @Override public ParcelFileDescriptor openFile(Uri u, String modus) throws FileNotFoundException {
        return ParcelFileDescriptor.open(datei(u), ParcelFileDescriptor.parseMode(modus));
    }

    @Override public String getType(Uri u) {
        return String.valueOf(u.getLastPathSegment()).endsWith(".jpg") ? "image/jpeg" : "application/octet-stream";
    }

    @Override public Cursor query(Uri u, String[] spalten, String s, String[] a, String o) {
        if (spalten == null) spalten = new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
        MatrixCursor c = new MatrixCursor(spalten);
        try {
            File f = datei(u);
            Object[] z = new Object[spalten.length];
            for (int i = 0; i < z.length; i++) z[i] = OpenableColumns.DISPLAY_NAME.equals(spalten[i]) ? f.getName() : OpenableColumns.SIZE.equals(spalten[i]) ? (Object) f.length() : null;
            c.addRow(z);
        } catch (FileNotFoundException e) { /* leere Antwort */ }
        return c;
    }

    @Override public Uri insert(Uri u, ContentValues v) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri u, String s, String[] a) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { throw new UnsupportedOperationException(); }
}
