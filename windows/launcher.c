/* BuildWatch.exe: startet das mitgelieferte Python ohne Konsolenfenster.
   Suchpfade stehen in python313._pth. Damit bleibt ein anderes Python auf dem Rechner unberührt. */
#include <windows.h>
#include <stdlib.h>

int Py_Main(int argc, wchar_t **argv);

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, LPWSTR cmd, int show)
{
    int n, i, k = 0, rc;
    wchar_t **in = CommandLineToArgvW(GetCommandLineW(), &n);
    wchar_t **argv = in ? calloc(n + 4, sizeof *argv) : NULL;
    (void)inst; (void)prev; (void)cmd; (void)show;
    if (!argv)
        return 1;
    argv[k++] = in[0];
    argv[k++] = L"-B";
    /* Für Prüfungen: BuildWatch.exe --python skript.py */
    if (n > 2 && !lstrcmpW(in[1], L"--python")) {
        for (i = 2; i < n; i++)
            argv[k++] = in[i];
        return Py_Main(k, argv);
    }
    argv[k++] = L"-m";
    argv[k++] = L"buildwatch";
    for (i = 1; i < n; i++)
        argv[k++] = in[i];
    rc = Py_Main(k, argv);
    if (rc)
        MessageBoxW(NULL, L"BuildWatch wurde mit einem Fehler beendet. Hilft ein Neustart nicht, BuildWatch bitte neu installieren.",
                    L"BuildWatch", MB_OK | MB_ICONERROR);
    return rc;
}
