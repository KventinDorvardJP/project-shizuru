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
        if (mouseSession.HasValue) Console.WriteLine("{\"mouseCapability\":true,\"popupWheel\":true}");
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
                    case 2 or 4 or 8 or 9 or 10 or 12 when tracker.IsSupportedSize(width, height) &&
                        (command is 2 or 10 || (command == 12) == tracker.Rewrite):
                        int? hold = command is 9 or 10 ? reader.ReadInt32() : null;
                        PopupFrame? frame = command == 10 ? new(reader.ReadInt32(),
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
                    case 13 when !tracker.Rewrite:
                        window.Invoke(tracker.ClearCollection);
                        break;
                    case 14 when !tracker.Rewrite && width is 268 or 334 && height is > 0 and <= 320:
                        var offset = reader.ReadInt32();
                        var panel = new byte[width * height * 4];
                        stream.ReadExactly(panel);
                        window.Invoke(() => tracker.SetCollection(argument, width, height, offset, panel));
                        break;
                    case 15 when !tracker.Rewrite:
                        window.Invoke(() => tracker.MoveCollection(argument, width));
                        break;
                    case 16:
                        window.Invoke(tracker.ClearMusic);
                        break;
                    case 17 when (width, height) is (400, 108) or (496, 128):
                        int token = reader.ReadInt32(), top = reader.ReadInt32();
                        var limit = new MusicDeadline(reader.ReadInt64());
                        var evidence = new MusicDeadline(reader.ReadInt64());
                        var card = new byte[width * height * 4];
                        stream.ReadExactly(card);
                        window.Invoke(() => tracker.SetMusic(argument, token, top, width, height, limit, evidence, card));
                        break;
                    case 18:
                        var renewal = new MusicDeadline(reader.ReadInt64());
                        window.Invoke(() => tracker.RenewMusic(argument, width, height, renewal));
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

internal sealed partial class Tracker : IDisposable
{
    private readonly LayeredOverlay window;
    private readonly LayeredOverlay subtitles;
    private LayeredOverlay? collection;
    private const int LeftControl = 0xA2; // VK_LCONTROL, never VK_CONTROL or VK_RCONTROL.
    private sealed record CollectionFrame(int Epoch, int Width, int Height, int Offset, byte[] Pixels);
    private CollectionFrame? panel;
    private readonly Guid? mouseSession;
    private MouseLookup? mouse;
    private readonly RewriteInput? rewrite;
    private readonly PopupWheel popup;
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
    private IntPtr dpiProbe;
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
        if (rewriteMode) rewrite = new RewriteInput();
        popup = new PopupWheel(WheelOrigin, clientWide: !rewriteMode);
        inputTimer.Tick += (_, _) =>
        {
            if (panel is not null)
            {
                try { PollCollection(); }
                catch (Exception error)
                {
                    Console.Error.WriteLine($"Collection panel failed: {error.Message}");
                    ExitCode = 1;
                    Application.ExitThread();
                    return;
                }
                if (lookupGate == 0 && !ocrInput) return;
            }
            PollLookupInput();
        };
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
            var current = Refresh(forceEpoch);
            if (musicFrame is not null) UpdateMusic(current);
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
            ClearCollection();
            ClearMusic();
            epoch++;
            // Python's Windows perf_counter_ns uses the same system-wide performance counter.
            epochNs = ((Int128)Stopwatch.GetTimestamp() * 1_000_000_000 / Stopwatch.Frequency).ToString();
        }
        else if (snapshot.X != last.Value.X || snapshot.Y != last.Value.Y)
        {
            window.MoveAlong(snapshot.X, snapshot.Y);
            subtitles.MoveAlong(snapshot.X, snapshot.Y);
            MoveCollection(snapshot);
            MoveMusic(snapshot);
        }
        if (last != snapshot || forceEpoch)
        {
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                pid, revision, epoch, epoch_ns = epochNs,
                observed_ns = ((Int128)Stopwatch.GetTimestamp() * 1_000_000_000 / Stopwatch.Frequency).ToString(),
                snapshot.State, snapshot.X, snapshot.Y,
                snapshot.Width, snapshot.Height, snapshot.Dpi,
                rewriteClient = snapshot.Client,
                hwnd = snapshot.Target.ToInt64().ToString(),
                subtitleLayer = true, collectionLayer = !Rewrite, musicLayer = true, rewriteMusicAboveEnglish = Rewrite,
                rewriteInput = Rewrite, rewriteSubtitles = Rewrite,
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

    // Bound the bitmap read even for an obsolete epoch. Actual presentation
    // additionally requires a fresh measurement of the foreground window.
    public bool IsSupportedSize(int width, int height) =>
        (width, height) is (1280, 720) or (1920, 1080) || (Rewrite && (width, height) == (1600, 900));

    private static bool HasCaption(IntPtr handle) =>
        (Win32.GetWindowLong(handle, -16) & 0x00C00000) == 0x00C00000;

    private Snapshot MeasureClient(IntPtr handle, bool allowProbeCreation = true)
    {
        if (Rewrite && !Win32.AreDpiAwarenessContextsEqual(Win32.GetThreadDpiAwarenessContext(), new(-4)))
            return new(handle, "rewrite-physical-dpi-unavailable", 0, 0, 0, 0, 0);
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
        var physical = new Snapshot(handle, state, origin.X, origin.Y, width, height, dpi, monitor);
        return Rewrite && state is "windowed" or "fullscreen-window"
            ? MeasureRewriteClient(physical, allowProbeCreation) : physical;
    }

    private uint MonitorDpi(Snapshot view, bool allowCreation)
    {
        // The game's DPI can stay at 96. GetScaleFactorForMonitor also returned
        // 100% in this presenter on a 120-DPI display. Query a PMv2 HWND on
        // the same monitor instead. Cache only the window, never its DPI.
        if (dpiProbe == IntPtr.Zero || Win32.MonitorFromWindow(dpiProbe, 0) != view.Monitor)
        {
            if (!allowCreation) return 0; // Never create or destroy windows in the wheel hook.
            if (dpiProbe != IntPtr.Zero && !Win32.DestroyWindow(dpiProbe)) return 0;
            dpiProbe = Win32.CreateDpiProbe(view.X + view.Width / 2, view.Y + view.Height / 2);
            if (dpiProbe == IntPtr.Zero || Win32.MonitorFromWindow(dpiProbe, 0) != view.Monitor) return 0;
        }
        return Win32.AreDpiAwarenessContextsEqual(Win32.GetWindowDpiAwarenessContext(dpiProbe), new(-4))
            ? Win32.GetDpiForWindow(dpiProbe) : 0;
    }

    private Snapshot MeasureRewriteClient(Snapshot physical, bool allowProbeCreation)
    {
        var unavailable = physical with { State = "rewrite-dpi-unavailable" };
        uint monitorDpi = MonitorDpi(physical, allowProbeCreation);
        if (monitorDpi == 0) return unavailable;
        var context = Win32.GetWindowDpiAwarenessContext(physical.Target);
        int awareness = Win32.GetAwarenessFromDpiAwarenessContext(context);
        if (awareness is not (0 or 1 or 2)) return unavailable;

        // Only this GetClientRect runs in the game's context. Never change
        // either process's awareness, or pump messages before restoring PMv2.
        var previous = Win32.SetThreadDpiAwarenessContext(context);
        if (previous == IntPtr.Zero) return unavailable;
        Win32.Rect logical;
        bool restored;
        try
        {
            if (!Win32.GetClientRect(physical.Target, out logical)) return unavailable;
        }
        finally
        {
            restored = Win32.SetThreadDpiAwarenessContext(previous) != IntPtr.Zero;
        }
        if (!restored || logical.Right <= 0 || logical.Bottom <= 0) return unavailable;
        var view = physical with { Client = new(logical.Right, logical.Bottom, awareness, monitorDpi) };
        var size = (logical.Right, logical.Bottom);
        if (size is (1280, 720) or (1920, 1080) && size == (view.Width, view.Height)) return view;
        if (size != (1280, 720) || view is not { State: "windowed", Width: 1600, Height: 900 })
            return view with { State = "unsupported-rewrite-client" };
        // A native 1600×900 layout or a per-monitor-aware window is not
        // evidence of DPI virtualization. Verify both axes independently.
        return awareness is 0 or 1 && view.Dpi == 96 &&
            (long)logical.Right * monitorDpi == (long)view.Width * view.Dpi &&
            (long)logical.Bottom * monitorDpi == (long)view.Height * view.Dpi
            ? view : view with { State = "rewrite-dpi-mismatch" };
    }

    public void SetLookupGate(int gate, int gateEpoch)
    {
        var nextGate = gateEpoch == epoch ? gate : 0;
        if (lookupGate != nextGate)
        {
            RevokeMouse();
            if (lookupShowing || (Rewrite && lookupGate != 0)) ConcealOverlay();
            if (Rewrite) ConcealSubtitles();
            rewrite?.ResetPointer();
            popup.ResetSelection();
        }
        if (nextGate == 0) rewrite?.Retire();
        lookupGate = nextGate;
        syncInput = true;
        if ((lookupGate == 0 && !ocrInput) || rewrite is { Enabled: false })
        {
            if (panel is null) inputTimer.Stop();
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
        if (gateEpoch != epoch || rewrite is null || gate < rewrite.LastGate ||
            last is not { State: "windowed" or "fullscreen-window" }) return;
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
            (rewrite is null ? mouse?.Active != true : !rewrite.Fresh) ||
            target != Win32.GetForegroundWindow() || !KeyDown(0x10) ||
            !Win32.IsWindowVisible(target) || Win32.IsIconic(target) ||
            !Win32.IsWindowVisible(window.Handle) || MeasureClient(target, allowProbeCreation: false) != view) return null;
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
        popup.HidePopup();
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

    // The cache belongs to the client epoch. A bitmap can arrive while Left
    // Ctrl is up, including after release during a pipe read or a frame copy.
    public void SetCollection(int identity, int width, int height, int offset, byte[] pixels)
    {
        var view = Refresh();
        if (identity != epoch || view.State is not ("windowed" or "fullscreen-window") ||
            (view.Width, view.Height, width) is not ((1280, 720, 268) or (1920, 1080, 334)) ||
            offset < 0 || offset > view.Height - height) return;
        panel = new(identity, width, height, offset, pixels);
        inputTimer.Start();
        PollCollection(updated: true);
    }

    public void MoveCollection(int identity, int offset)
    {
        var view = Refresh();
        if (panel is null || identity != epoch || offset < 0 || offset > view.Height - panel.Height) return;
        panel = panel with { Offset = offset };
        MoveCollection(view);
    }

    private void MoveCollection(Snapshot view)
    {
        if (panel is null || collection?.Showing != true) return;
        if (!KeyDown(LeftControl)) collection.Conceal();
        else collection.MoveAlong(view.X + view.Width - panel.Width, view.Y + panel.Offset);
    }

    public void ClearCollection()
    {
        if (panel is null) return;
        panel = null;
        collection?.Conceal();
        if (lookupGate == 0 && !ocrInput) inputTimer.Stop();
    }

    private void PollCollection(bool updated = false)
    {
        if (panel is not { } frame) return;
        if (!KeyDown(LeftControl))
        {
            collection?.Conceal();
            return;
        }
        if (target != Win32.GetForegroundWindow())
        {
            Refresh();
            return;
        }
        if (!updated && collection?.Showing == true) return;
        var view = Refresh();
        if (frame.Epoch != epoch) return;
        bool Current()
        {
            Refresh();
            return frame.Epoch == epoch && KeyDown(LeftControl);
        }
        collection ??= new LayeredOverlay();
        var origin = new Point(view.X + view.Width - frame.Width, view.Y + frame.Offset);
        if (!collection.Present(origin, new Point(frame.Width, frame.Height), frame.Pixels, Current) || !Current())
        {
            collection.Conceal();
            return;
        }
        if (last is { } current && current != view) MoveCollection(current);
        // Even an unusually tall popup with no free corner has priority.
        subtitles.Raise();
        window.Raise();
        try { mouse?.Raise(); }
        catch (Exception error) { MouseFailed(error); }
    }

    private void PollLookupInput()
    {
        ExpireRewriteMap();
        if (Rewrite && (lookupGate == 0 || !rewrite!.Enabled)) return;
        var held = target != IntPtr.Zero && target == Win32.GetForegroundWindow() && KeyDown(0x10);
        Point? pointer = null;
        int wheel = popup.TakeWheel();
        if (rewrite is not null)
        {
            if (held && last is { } view && Win32.GetCursorPos(out var screen))
            {
                pointer = rewrite.Sample(new Point(screen.X - view.X, screen.Y - view.Y));
                // Input can precede the location event or tracking timer. Only
                // remeasure on a pending sample, including a queued wheel.
                if (pointer.HasValue || wheel != 0 || syncInput)
                {
                    var current = Refresh();
                    if (lookupGate == 0) return;
                    if (current != view)
                    {
                        wheel = 0;
                        rewrite.ResetPointer();
                        pointer = rewrite.Sample(new Point(screen.X - current.X, screen.Y - current.Y));
                    }
                }
            }
            else
            {
                held = false;
                rewrite.ResetPointer();
            }
        }
        if (!held && shift) lookupHold++;
        if (held && musicFrame is not null) ClearMusic();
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
                pointerActive = Rewrite ? held : mouse?.Active == true, request = popup.PopupRequest,
                pointer = pointer is Point point ? new[] { point.X, point.Y } : null }));
        if (wheel != 0 && held && popup.PopupRequest != 0 && WheelOrigin() is not null)
            Console.WriteLine(JsonSerializer.Serialize(new { lookupInput = lookupGate, epoch, lookupHold, shift = true,
                keys = Array.Empty<string>(), pointerActive = true, pointer = (int[]?)null, request = popup.PopupRequest, wheel }));
        shift = held;
        syncInput = false;
    }

    public void ConcealOverlay()
    {
        popup.HidePopup();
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
        subtitles.PlaceBelow = musicWindow;
        if (RewriteSubtitleCurrent() && Paint(subtitles, snapshot, pixels, gate))
            window.Raise();
        ExpireRewriteMap();
    }

    public void Present(int identity, int width, int height, byte[] pixels, int command, int? hold, PopupFrame? frame)
    {
        var snapshot = Refresh();
        if (snapshot.State is not ("windowed" or "fullscreen-window") ||
            width != snapshot.Width || height != snapshot.Height)
            return;
        bool lookup = command is 4 or 9 || (command == 10 && hold != -1);
        if (frame is { } tagged)
        {
            // Rewrite+ can also tag its diagnostic map. A CS3 popup frame
            // always represents a held selection in a mouse-enabled session.
            if (rewrite is null ? !lookup || !mouseSession.HasValue : !rewrite.Fresh || (lookup && !rewrite.Enabled)) return;
            if (!popup.Accepts(tagged, lookup, width, height)) return;
        }
        if (lookup || frame.HasValue)
        {
            if (lookupGate == 0 || identity != lookupGate) return;
            if (lookup && ((hold.HasValue && hold != lookupHold) || (frame.HasValue && !shift) || !KeyDown(0x10))) return;
        }
        else if (identity != epoch) return;
        var layer = command == 8 ? subtitles : window;
        if (!Paint(layer, snapshot, pixels, frame.HasValue ? identity : 0, lookup)) return;
        if (command == 8) window.Raise();
        else
        {
            lookupShowing = lookup;
            if (lookup && frame is { } displayed && (Rewrite || mouse?.Active == true))
                popup.Show(displayed, pixels, width, height);
            else popup.HidePopup();
            ExpireRewriteMap();
        }
        try { mouse?.Raise(); }
        catch (Exception error) { MouseFailed(error); }
    }

    private bool Paint(LayeredOverlay layer, Snapshot view, byte[] pixels, int gate, bool lookup = false)
    {
        int expectedEpoch = epoch;
        bool Current()
        {
            // The client can change while a full bitmap is copied or submitted.
            Refresh();
            return epoch == expectedEpoch && (gate == 0 || gate == lookupGate) &&
                (!lookup || KeyDown(0x10)) && (layer != subtitles || RewriteSubtitleCurrent());
        }

        if (!layer.Present(new Point(view.X, view.Y), new Point(view.Width, view.Height), pixels,
            Rewrite || gate != 0 ? Current : null))
        {
            if (layer == subtitles) ConcealSubtitles();
            else ConcealOverlay();
            return false;
        }
        if (Rewrite && last is { } current && current != view)
            layer.MoveAlong(current.X, current.Y);
        return true;
    }

    public void Dispose()
    {
        timer.Dispose();
        inputTimer.Dispose();
        collection?.Dispose();
        ClearMusic();
        musicWindow?.Dispose();
        subtitlePermit?.Dispose();
        popup.HidePopup();
        try { CloseMouse(); }
        catch (Exception error) { Console.Error.WriteLine($"Mouse lookup cleanup: {error.GetBaseException().Message}"); }
        if (foregroundHook != IntPtr.Zero) Win32.UnhookWinEvent(foregroundHook);
        if (minimizeHook != IntPtr.Zero) Win32.UnhookWinEvent(minimizeHook);
        if (locationHook != IntPtr.Zero) Win32.UnhookWinEvent(locationHook);
        if (dpiProbe != IntPtr.Zero) Win32.DestroyWindow(dpiProbe);
    }

    private readonly record struct RewriteClient(int width, int height, int awareness, uint monitorDpi);

    private readonly record struct Snapshot(IntPtr Target, string State, int X, int Y, int Width, int Height,
        uint Dpi, IntPtr Monitor = default, RewriteClient? Client = null)
    {
        public (IntPtr, string, int, int, uint, IntPtr, RewriteClient?) Layout =>
            (Target, State, Width, Height, Dpi, Monitor, Client);
    }
}
