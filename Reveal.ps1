param(
    [Parameter(Mandatory=$true)][string]$Target,
    [switch]$SelectFile
)
$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class DownloaderExplorer {
    [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
    static extern int SHParseDisplayName(string name, IntPtr context, out IntPtr id, uint mask, out uint attributes);
    [DllImport("shell32.dll")]
    static extern int SHOpenFolderAndSelectItems(IntPtr item, uint count, IntPtr children, uint flags);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, IntPtr process);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] static extern bool AttachThreadInput(uint from, uint to, bool attach);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr window, int show);
    [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr window);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int w, int h, uint flags);
    [DllImport("user32.dll")] static extern uint GetQueueStatus(uint flags);

    public static void Select(string path) {
        IntPtr id;
        uint attributes;
        Marshal.ThrowExceptionForHR(SHParseDisplayName(path, IntPtr.Zero, out id, 0, out attributes));
        try { Marshal.ThrowExceptionForHR(SHOpenFolderAndSelectItems(id, 0, IntPtr.Zero, 0)); }
        finally { Marshal.FreeCoTaskMem(id); }
    }

    public static bool Activate(IntPtr window) {
        if (GetForegroundWindow() == window) return true;
        GetQueueStatus(0x04ff); // Ensure the helper thread has a message queue.
        uint me = GetCurrentThreadId();
        uint foreground = GetWindowThreadProcessId(GetForegroundWindow(), IntPtr.Zero);
        bool attached = foreground != 0 && foreground != me && AttachThreadInput(me, foreground, true);
        try {
            if (IsIconic(window)) ShowWindowAsync(window, 9); // SW_RESTORE
            BringWindowToTop(window);
            SetForegroundWindow(window);
        } finally {
            if (attached) AttachThreadInput(me, foreground, false);
        }
        if (GetForegroundWindow() == window) return true;
        // Windows may deny keyboard focus to background apps. Raise the window
        // above the browser without leaving Explorer always-on-top.
        const uint noResizeNoMoveNoActivate = 0x13;
        SetWindowPos(window, new IntPtr(-1), 0, 0, 0, 0, noResizeNoMoveNoActivate);
        SetWindowPos(window, new IntPtr(-2), 0, 0, 0, 0, noResizeNoMoveNoActivate);
        return GetForegroundWindow() == window;
    }
}
'@

$shell = New-Object -ComObject Shell.Application
$item = Get-Item -LiteralPath $Target
if ($SelectFile) {
    [DownloaderExplorer]::Select($item.FullName)
    $folder = $item.Directory.FullName
} else {
    $folder = $item.FullName
    $shell.Explore($folder)
}

$deadline = [DateTime]::UtcNow.AddSeconds(4)
do {
    foreach ($window in $shell.Windows()) {
        try {
            if ($window.Document.Folder.Self.Path -ne $folder) { continue }
            if ($SelectFile -and @($window.Document.SelectedItems() | ForEach-Object { $_.Path }) -notcontains $item.FullName) { continue }
            $foreground = [DownloaderExplorer]::Activate([IntPtr]$window.HWND)
            @{opened=$true; foreground=$foreground} | ConvertTo-Json -Compress
            exit 0
        } catch {
            # Explorer can close or change tabs between enumerating and reading a window.
        }
    }
    Start-Sleep -Milliseconds 120
} while ([DateTime]::UtcNow -lt $deadline)
@{opened=$false; foreground=$false} | ConvertTo-Json -Compress
