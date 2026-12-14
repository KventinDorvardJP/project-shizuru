using System.Diagnostics;
using System.IO.MemoryMappedFiles;
using System.Text.Json;

// Tracking follows Rewrite Reader native/Program.cs and kiseki-texthooker's GameOverlay.cs.
internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        if (!Console.IsInputRedirected || !Win32.SetProcessDpiAwarenessContext(new(-4)))
        {
            Console.Error.WriteLine("The presenter needs redirected stdin and per-monitor v2 DPI awareness.");
            return 1;
        }
        using var window = new LayeredOverlay();
        using var subtitles = new LayeredOverlay();
        Guid? mouseSession = args.Length == 1 && Guid.TryParseExact(args[0], "D", out var session) ? session : null;
        using var tracker = new Tracker(window, subtitles, mouseSession, args is ["--rewrite"]);
        _ = window.Handle;
        if (mouseSession.HasValue) Console.WriteLine("{\"mouseCapability\":true}");
        var input = new Thread(() => ReadCommands(Console.OpenStandardInput(), window, tracker)) { IsBackground = true };
        input.Start();
        Application.Run();
        return tracker.ExitCode;
    }

    internal static void ReadCommands(Stream stream, LayeredOverlay window, Tracker tracker)
    {
        using var reader = new BinaryReader(stream);
        try
        {
            while (true)
            {
                var command = reader.ReadInt32();
                var argument = reader.ReadInt32();
                var width = reader.ReadInt32();
                var height = reader.ReadInt32();
                switch (command)
                {
                    case 0:
                        window.Invoke(tracker.ConcealOverlay);
                        break;
                    case 1:
                        window.Invoke(() => tracker.SetTarget(checked((uint)argument), width));
                        break;
                    case 2 or 4 or 8 or 9 or 10 or 12 when Tracker.IsSupportedSize(width, height) &&
                        (command == 2 || (command is 10 or 12) == tracker.Rewrite):
                        int? hold = command is 9 or 10 ? reader.ReadInt32() : null;
                        RewriteFrame? frame = command == 10 ? new(reader.ReadInt32(),
                            new Rectangle(reader.ReadInt32(), reader.ReadInt32(), reader.ReadInt32(), reader.ReadInt32())) : null;
                        uint page = command == 12 ? reader.ReadUInt32() : 0;
                        string? attachment = command == 12 ? Convert.ToHexStringLower(reader.ReadBytes(16)) : null;
                        var pixels = new byte[width * height * 4];
                        stream.ReadExactly(pixels);
                        if (attachment is not null)
                            window.Invoke(() => tracker.PresentRewriteSubtitle(argument, width, height, pixels, attachment, page));
                        else window.Invoke(() => tracker.Present(argument, width, height, pixels, command, hold, frame));
                        break;
                    case 3 when !tracker.Rewrite || argument == 0:
                        window.Invoke(() => tracker.SetLookupGate(argument, width));
                        break;
                    case 5 when !tracker.Rewrite:
                        window.Invoke(() => tracker.EnableOcrInput());
                        break;
                    case 6 when !tracker.Rewrite:
                        window.Invoke(() => tracker.SetMouseLookup(argument != 0, width));
                        break;
                    case 7:
                        window.Invoke(tracker.ConcealSubtitles);
                        break;
                    case 11 when tracker.Rewrite && height is 0 or 1:
                        var expires = reader.ReadInt64();
                        window.Invoke(() => tracker.RenewRewriteMap(argument, width, height == 1, expires));
                        break;
                    default:
                        throw new InvalidDataException("Invalid presenter command.");
                }
            }
        }
        catch (EndOfStreamException)
        {
            window.Invoke(Application.ExitThread);
        }
        catch (Exception error)
        {
            Console.Error.WriteLine($"Window presentation failed: {error.GetBaseException().Message}");
            window.Invoke(() =>
            {
                tracker.ExitCode = 1;
                Application.ExitThread();
            });
        }
    }
}

internal sealed class Tracker : IDisposable
{
    private readonly LayeredOverlay window;
    private readonly LayeredOverlay subtitles;
    private readonly Guid? mouseSession;
    private MouseLookup? mouse;
    private readonly RewriteInput? rewrite;
    private MemoryMappedViewAccessor? subtitlePermit;
    private uint subtitlePage;
    public bool Rewrite => rewrite is not null;
    private readonly System.Windows.Forms.Timer timer = new() { Interval = 25 };
    private readonly Win32.EventCallback eventCallback;
    private readonly IntPtr foregroundHook;
    private readonly IntPtr minimizeHook;
    private uint pid;
    private int revision;
    private IntPtr target;
    private Snapshot? last;
    private int epoch;
    private string epochNs = "0";
    private IntPtr locationHook;
    private readonly System.Windows.Forms.Timer inputTimer = new() { Interval = 10 };
    private static readonly string[] ArrowNames = ["left", "up", "right", "down"];
    private readonly long[] repeatAt = new long[4];
    private int lookupGate;
    private int lookupHold;
    private bool shift;
    private bool syncInput;
    private bool lookupShowing;
    private bool ocrInput;
    public int ExitCode { get; set; }

    public Tracker(LayeredOverlay window, LayeredOverlay subtitles, Guid? mouseSession, bool rewriteMode)
    {
        this.window = window;
        this.subtitles = subtitles;
        this.mouseSession = mouseSession;
        if (rewriteMode) rewrite = new RewriteInput(WheelOrigin);
        inputTimer.Tick += (_, _) => PollLookupInput();
        eventCallback = OnWindowEvent;
        foregroundHook = Win32.SetWinEventHook(3, 3, IntPtr.Zero, eventCallback, 0, 0, 0);
        minimizeHook = Win32.SetWinEventHook(0x16, 0x17, IntPtr.Zero, eventCallback, 0, 0, 0);
        if (foregroundHook == IntPtr.Zero || minimizeHook == IntPtr.Zero)
        {
            Dispose();
            throw new InvalidOperationException("Cannot observe foreground and minimize transitions.");
        }
        timer.Tick += (_, _) => RefreshFromEvent();
        timer.Start();
    }

    public void SetTarget(uint nextPid, int nextRevision)
    {
        CloseMouse();
        SetLookupGate(0, 0);
        if (locationHook != IntPtr.Zero) Win32.UnhookWinEvent(locationHook);
        locationHook = IntPtr.Zero;
        pid = nextPid;
        revision = nextRevision;
        target = IntPtr.Zero;
        if (pid != 0)
            locationHook = Win32.SetWinEventHook(0x800B, 0x800B, IntPtr.Zero, eventCallback, pid, 0, 0);
        Refresh(forceEpoch: true);
    }

    private void OnWindowEvent(IntPtr hook, uint kind, IntPtr handle, int objectId, int childId, uint thread, uint time)
    {
        if (pid == 0) return;
        if (kind == 3)
            RefreshFromEvent(forceEpoch: target != IntPtr.Zero && handle != target);
        else if (handle == target && objectId == 0 && childId == 0)
            RefreshFromEvent(forceEpoch: kind is 0x16 or 0x17);
    }

    private void RefreshFromEvent(bool forceEpoch = false)
    {
        try
        {
            Refresh(forceEpoch);
        }
        catch (Exception error)
        {
            Console.Error.WriteLine($"Window tracking failed: {error.Message}");
            ExitCode = 1;
            Application.ExitThread();
        }
    }

    private Snapshot Refresh(bool forceEpoch = false)
    {
        ExpireRewriteMap();
        var foreground = Win32.GetForegroundWindow();
        if (!BelongsToTarget(target) || !Win32.IsWindowVisible(target)) target = IntPtr.Zero;
        if (target != foreground && BelongsToTarget(foreground) && Win32.GetWindow(foreground, 4) == IntPtr.Zero
            && Win32.IsWindowVisible(foreground))
        {
            var candidate = MeasureClient(foreground);
            if (candidate.State == "fullscreen-window" ||
                (candidate.State == "windowed" && IsSupportedSize(candidate.Width, candidate.Height)) ||
                (target == IntPtr.Zero && HasCaption(foreground)))
                target = foreground;
        }

        var snapshot = target == IntPtr.Zero ? new Snapshot(target, "no-target", 0, 0, 0, 0, 0)
            : Win32.IsIconic(target) ? new(target, "minimized", 0, 0, 0, 0, 0)
            : target != foreground ? new(target, "background", 0, 0, 0, 0, 0)
            : MeasureClient(target);
        if (last is null || forceEpoch || last.Value.Layout != snapshot.Layout)
        {
            SetLookupGate(0, 0);
            shift = false;
            ConcealOverlay();
            ConcealSubtitles();
            epoch++;
            // Python's Windows perf_counter_ns uses the same system-wide performance counter.
            epochNs = ((Int128)Stopwatch.GetTimestamp() * 1_000_000_000 / Stopwatch.Frequency).ToString();
        }
        else if (snapshot.X != last.Value.X || snapshot.Y != last.Value.Y)
        {
            window.MoveAlong(snapshot.X, snapshot.Y);
            subtitles.MoveAlong(snapshot.X, snapshot.Y);
        }
        if (last != snapshot || forceEpoch)
        {
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                pid, revision, epoch, epoch_ns = epochNs,
                observed_ns = ((Int128)Stopwatch.GetTimestamp() * 1_000_000_000 / Stopwatch.Frequency).ToString(),
                snapshot.State, snapshot.X, snapshot.Y,
                snapshot.Width, snapshot.Height, snapshot.Dpi,
                hwnd = snapshot.Target.ToInt64().ToString(),
                subtitleLayer = true, rewriteInput = Rewrite, rewriteSubtitles = Rewrite,
            }));
            last = snapshot;
        }
        return snapshot;
    }

    private bool BelongsToTarget(IntPtr handle)
    {
        if (pid == 0 || handle == IntPtr.Zero || !Win32.IsWindow(handle)) return false;
        Win32.GetWindowThreadProcessId(handle, out var owner);
        return owner == pid;
    }

    public static bool IsSupportedSize(int width, int height) =>
        (width, height) is (1280, 720) or (1920, 1080);

    private static bool HasCaption(IntPtr handle) =>
        (Win32.GetWindowLong(handle, -16) & 0x00C00000) == 0x00C00000;

    private static Snapshot MeasureClient(IntPtr handle)
    {
        var origin = new Point();
        if (!Win32.GetClientRect(handle, out var bounds) || !Win32.ClientToScreen(handle, ref origin))
            return new(handle, "geometry-unavailable", 0, 0, 0, 0, 0);
        var dpi = Win32.GetDpiForWindow(handle);
        var width = bounds.Right;
        var height = bounds.Bottom;
        var desktop = new Win32.Rect(origin.X, origin.Y, origin.X + width, origin.Y + height);
        var monitor = Win32.MonitorFromRect(ref desktop, 0);
        var monitorInfo = new Win32.MonitorInfo { Size = System.Runtime.InteropServices.Marshal.SizeOf<Win32.MonitorInfo>() };
        var state = "geometry-unavailable";
        if (dpi != 0 && width > 0 && height > 0 && monitor != IntPtr.Zero &&
            Win32.GetMonitorInfo(monitor, ref monitorInfo) && monitorInfo.Monitor.Contains(desktop))
        {
            // This describes window geometry. It does not identify the swap chain's presentation mode.
            state = HasCaption(handle) ? "windowed"
                : (width, height) is (1920, 1080) && desktop.Contains(monitorInfo.Monitor) ? "fullscreen-window"
                : "unsupported-unframed-window";
        }
        return new(handle, state, origin.X, origin.Y, width, height, dpi, monitor);
    }

    public void SetLookupGate(int gate, int gateEpoch)
    {
        var nextGate = gateEpoch == epoch ? gate : 0;
        if (lookupGate != nextGate)
        {
            RevokeMouse();
            if (lookupShowing || (Rewrite && lookupGate != 0)) ConcealOverlay();
            if (Rewrite) ConcealSubtitles();
            rewrite?.ResetSelection();
        }
        if (nextGate == 0) rewrite?.Retire();
        lookupGate = nextGate;
        syncInput = true;
        if ((lookupGate == 0 && !ocrInput) || rewrite is { Enabled: false })
        {
            inputTimer.Stop();
            shift = false;
        }
        else
        {
            Array.Clear(repeatAt);
            inputTimer.Start();
        }
    }

    // A renewal extends the current map without resetting key repeat, pointer or popup.
    public void RenewRewriteMap(int gate, int gateEpoch, bool enabled, long expires)
    {
        if (gateEpoch != epoch || rewrite is null || gate < rewrite.LastGate) return;
        if (!rewrite.Renew(gate, enabled, expires)) SetLookupGate(0, 0);
        else if (gate != lookupGate) SetLookupGate(gate, gateEpoch);
    }

    private void ExpireRewriteMap()
    {
        if (lookupGate != 0 && rewrite is { Fresh: false }) SetLookupGate(0, 0);
        else if (subtitlePermit is not null && !RewriteSubtitleCurrent()) ConcealSubtitles();
    }

    private Point? WheelOrigin()
    {
        // The hook runs on this window thread. Reject moves/resizes even before
        // the corresponding WinEvent has arrived and the overlay has followed.
        if (!lookupShowing || !shift || lookupGate == 0 || last is not { } view ||
            target != Win32.GetForegroundWindow() || !KeyDown(0x10) ||
            !Win32.IsWindowVisible(window.Handle) || MeasureClient(target) != view) return null;
        return new Point(view.X, view.Y);
    }

    public void SetMouseLookup(bool enabled, int targetRevision)
    {
        if (targetRevision != revision) return;
        if (!enabled) CloseMouse();
        else if (mouse is null)
        {
            try
            {
                mouse = new MouseLookup(mouseSession ?? throw new InvalidOperationException("Missing mouse session ID."));
            }
            catch (Exception error)
            {
                MouseFailed(error);
            }
        }
    }

    private void RevokeMouse()
    {
        try { mouse?.Revoke(); }
        catch (Exception error) { MouseFailed(error); }
    }

    private void CloseMouse()
    {
        var previous = mouse;
        mouse = null;
        if (previous is null) return;
        try { previous.Dispose(); }
        finally
        {
            Console.WriteLine(JsonSerializer.Serialize(new { mouseTiming = true, revision,
                samples = previous.Samples, moves = previous.Moves,
                sample_ms = previous.SampleTicks * 1000.0 / Stopwatch.Frequency }));
        }
    }

    private void MouseFailed(Exception error)
    {
        string reason = error.GetBaseException().Message;
        try { CloseMouse(); }
        catch (Exception cleanup) { reason += $" Cleanup: {cleanup.GetBaseException().Message}"; }
        Console.WriteLine(JsonSerializer.Serialize(new { mouseFailure = reason, revision }));
    }

    public void EnableOcrInput()
    {
        ocrInput = true;
        inputTimer.Start();
    }

    private static bool KeyDown(int key) => Win32.GetAsyncKeyState(key) < 0;

    private void PollLookupInput()
    {
        ExpireRewriteMap();
        if (Rewrite && (lookupGate == 0 || !rewrite!.Enabled)) return;
        var held = target != IntPtr.Zero && target == Win32.GetForegroundWindow() && KeyDown(0x10);
        Point? pointer = null;
        if (rewrite is not null)
        {
            if (held && last is { } view && Win32.GetCursorPos(out var screen))
                pointer = rewrite.Sample(new Point(screen.X - view.X, screen.Y - view.Y));
            else
            {
                held = false;
                rewrite.ResetPointer();
            }
        }
        if (!held && shift) lookupHold++;
        var keys = new List<string>();
        // Rewrite+ already moves the physical cursor in response to arrows.
        // Only CS3 needs a separate keyboard navigation and scrolling path.
        if (!Rewrite)
        {
            var now = Environment.TickCount64;
            for (var i = 0; i < repeatAt.Length; i++)
            {
                if (!KeyDown(0x25 + i)) repeatAt[i] = 0;
                else if (!held || !shift || syncInput) repeatAt[i] = long.MaxValue;
                else if (repeatAt[i] <= now)
                {
                    keys.Add(ArrowNames[i]);
                    repeatAt[i] = i % 2 == 0 ? long.MaxValue : now + (repeatAt[i] == 0 ? 350 : 75);
                }
            }
        }
        if (!held && lookupShowing) ConcealOverlay();
        if (mouse is not null)
        {
            try
            {
                if (held && lookupGate != 0 && last is { State: "fullscreen-window", Width: 1920, Height: 1080 } view)
                    pointer = mouse.Sample(new Point(view.X, view.Y), view.Width, view.Height);
                else mouse.Revoke();
            }
            catch (Exception error) { MouseFailed(error); }
        }
        if (shift != held || (lookupGate != 0 && (syncInput || keys.Count > 0 || pointer.HasValue)))
            Console.WriteLine(JsonSerializer.Serialize(new { lookupInput = lookupGate, epoch, lookupHold, shift = held, keys,
                pointerActive = Rewrite ? held : mouse?.Active == true, request = rewrite?.PopupRequest,
                pointer = pointer is Point point ? new[] { point.X, point.Y } : null }));
        if (held && rewrite is not null && rewrite.TakeWheel() is int wheel && wheel != 0)
            Console.WriteLine(JsonSerializer.Serialize(new { lookupInput = lookupGate, epoch, lookupHold, shift = true,
                keys = Array.Empty<string>(), pointerActive = true, pointer = (int[]?)null, request = rewrite.PopupRequest, wheel }));
        shift = held;
        syncInput = false;
    }

    public void ConcealOverlay()
    {
        rewrite?.HidePopup();
        lookupShowing = false;
        window.Conceal();
    }

    public void ConcealSubtitles()
    {
        subtitles.Conceal();
        subtitlePermit?.Dispose();
        subtitlePermit = null;
    }

    // A revocation in the bitmap pipe alone would arrive after the pixels.
    // The host independently clears this aligned, attachment-local page word.
    private bool RewriteSubtitleCurrent() => rewrite is { Fresh: true } &&
        subtitlePermit?.ReadUInt32(0) == subtitlePage && target == Win32.GetForegroundWindow();

    public void PresentRewriteSubtitle(int gate, int width, int height, byte[] pixels, string attachment, uint page)
    {
        var snapshot = Refresh();
        if (rewrite is null || gate == 0 || gate != lookupGate || page == 0 ||
            snapshot.State is not ("windowed" or "fullscreen-window") ||
            width != snapshot.Width || height != snapshot.Height) return;
        ConcealSubtitles();
        try
        {
            using var permit = MemoryMappedFile.OpenExisting($@"Local\ShizuruRewrite-{attachment}", MemoryMappedFileRights.Read);
            subtitlePermit = permit.CreateViewAccessor(0, sizeof(uint), MemoryMappedFileAccess.Read);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or ArgumentException)
        {
            Console.Error.WriteLine($"Rewrite+ English permit unavailable ({error.GetType().Name}).");
            return;
        }
        subtitlePage = page;
        if (RewriteSubtitleCurrent())
        {
            subtitles.Present(new Point(snapshot.X, snapshot.Y), new Point(width, height), pixels, RewriteSubtitleCurrent);
            window.Raise();
        }
        ExpireRewriteMap();
    }

    public void Present(int identity, int width, int height, byte[] pixels, int command, int? hold, RewriteFrame? frame)
    {
        var snapshot = Refresh();
        if (snapshot.State is not ("windowed" or "fullscreen-window") ||
            width != snapshot.Width || height != snapshot.Height)
            return;
        bool lookup = command is 4 or 9 || (command == 10 && hold != -1);
        if (frame is { } map && (rewrite is null || !rewrite.Accepts(map, lookup, width, height))) return;
        if (lookup || frame.HasValue)
        {
            if (lookupGate == 0 || identity != lookupGate) return;
            if (lookup && ((hold.HasValue && hold != lookupHold) || (Rewrite && !shift) || !KeyDown(0x10))) return;
        }
        else if (identity != epoch) return;
        var layer = command == 8 ? subtitles : window;
        layer.Present(new Point(snapshot.X, snapshot.Y), new Point(width, height), pixels);
        if (command == 8) window.Raise();
        else lookupShowing = lookup;
        if (rewrite is not null)
        {
            if (lookup && frame is { } displayed) rewrite.Show(displayed, pixels, width);
            else rewrite.HidePopup();
            ExpireRewriteMap();
        }
        try { mouse?.Raise(); }
        catch (Exception error) { MouseFailed(error); }
    }

    public void Dispose()
    {
        timer.Dispose();
        inputTimer.Dispose();
        subtitlePermit?.Dispose();
        rewrite?.HidePopup();
        try { CloseMouse(); }
        catch (Exception error) { Console.Error.WriteLine($"Mouse lookup cleanup: {error.GetBaseException().Message}"); }
        if (foregroundHook != IntPtr.Zero) Win32.UnhookWinEvent(foregroundHook);
        if (minimizeHook != IntPtr.Zero) Win32.UnhookWinEvent(minimizeHook);
        if (locationHook != IntPtr.Zero) Win32.UnhookWinEvent(locationHook);
    }

    private readonly record struct Snapshot(IntPtr Target, string State, int X, int Y, int Width, int Height,
        uint Dpi, IntPtr Monitor = default)
    {
        public (IntPtr, string, int, int, uint, IntPtr) Layout => (Target, State, Width, Height, Dpi, Monitor);
    }
}
