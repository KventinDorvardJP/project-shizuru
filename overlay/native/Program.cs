using System.Diagnostics;
using System.Text.Json;

// Tracking follows Rewrite Reader native/Program.cs and kiseki-texthooker's GameOverlay.cs.
internal static class Program
{
    [STAThread]
    private static int Main()
    {
        if (!Console.IsInputRedirected || !Win32.SetProcessDpiAwarenessContext(new(-4)))
        {
            Console.Error.WriteLine("The presenter needs redirected stdin and per-monitor v2 DPI awareness.");
            return 1;
        }
        using var window = new LayeredOverlay();
        using var tracker = new Tracker(window);
        _ = window.Handle;
        var input = new Thread(() => ReadCommands(window, tracker)) { IsBackground = true };
        input.Start();
        Application.Run();
        return tracker.ExitCode;
    }

    private static void ReadCommands(LayeredOverlay window, Tracker tracker)
    {
        using var stream = Console.OpenStandardInput();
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
                        window.Invoke(window.Conceal);
                        break;
                    case 1:
                        window.Invoke(() => tracker.SetTarget(checked((uint)argument), width));
                        break;
                    case 2 when width is > 0 and <= 1920 && height is > 0 and <= 1080:
                    case 4 when width == 1280 && height == 720:
                        var pixels = new byte[width * height * 4];
                        stream.ReadExactly(pixels);
                        window.Invoke(() => tracker.Present(argument, width, height, pixels, command == 4));
                        break;
                    case 3:
                        window.Invoke(() => tracker.SetLookupGate(argument, width));
                        break;
                    case 5:
                        window.Invoke(() => tracker.EnableOcrInput());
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
    private bool shift;
    private bool lookupShowing;
    private bool ocrInput;
    public int ExitCode { get; set; }

    public Tracker(LayeredOverlay window)
    {
        this.window = window;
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
        var foreground = Win32.GetForegroundWindow();
        if (!BelongsToTarget(target) || !Win32.IsWindowVisible(target)) target = IntPtr.Zero;
        if (target == IntPtr.Zero && BelongsToTarget(foreground) && Win32.GetWindow(foreground, 4) == IntPtr.Zero
            && (Win32.GetWindowLong(foreground, -16) & 0x00C00000) == 0x00C00000)
            target = foreground;

        var snapshot = Measure(foreground);
        if (last is null || forceEpoch || last.Value.Layout != snapshot.Layout)
        {
            SetLookupGate(0, 0);
            window.Conceal();
            epoch++;
            // Python's Windows perf_counter_ns uses the same system-wide performance counter.
            epochNs = ((Int128)Stopwatch.GetTimestamp() * 1_000_000_000 / Stopwatch.Frequency).ToString();
        }
        else if (snapshot.X != last.Value.X || snapshot.Y != last.Value.Y)
        {
            window.MoveAlong(snapshot.X, snapshot.Y);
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

    private Snapshot Measure(IntPtr foreground)
    {
        if (target == IntPtr.Zero) return new(target, "no-target", 0, 0, 0, 0, 0);
        if (Win32.IsIconic(target)) return new(target, "minimized", 0, 0, 0, 0, 0);
        if (target != foreground || !Win32.IsWindowVisible(target))
            return new(target, "background", 0, 0, 0, 0, 0);

        var origin = new Point();
        if (!Win32.GetClientRect(target, out var bounds) || !Win32.ClientToScreen(target, ref origin))
            return new(target, "geometry-unavailable", 0, 0, 0, 0, 0);
        var dpi = Win32.GetDpiForWindow(target);
        var width = bounds.Right;
        var height = bounds.Bottom;
        var desktop = new Win32.Rect(origin.X, origin.Y, origin.X + width, origin.Y + height);
        var monitor = Win32.MonitorFromRect(ref desktop, 0);
        var monitorInfo = new Win32.MonitorInfo { Size = System.Runtime.InteropServices.Marshal.SizeOf<Win32.MonitorInfo>() };
        var framed = (Win32.GetWindowLong(target, -16) & 0x00C00000) == 0x00C00000;
        var state = !framed ? "windowed-mode-required"
            : dpi == 0 || width <= 0 || height <= 0 || monitor == IntPtr.Zero ||
              !Win32.GetMonitorInfo(monitor, ref monitorInfo) || !monitorInfo.Monitor.Contains(desktop)
                ? "geometry-unavailable" : "windowed";
        return new(target, state, origin.X, origin.Y, width, height, dpi, monitor);
    }

    public void SetLookupGate(int gate, int gateEpoch)
    {
        var nextGate = gateEpoch == epoch ? gate : 0;
        if (lookupGate != nextGate && lookupShowing)
        {
            window.Conceal();
            lookupShowing = false;
        }
        lookupGate = nextGate;
        shift = false;
        if (lookupGate == 0 && !ocrInput) inputTimer.Stop();
        else
        {
            Array.Clear(repeatAt);
            inputTimer.Start();
        }
    }

    public void EnableOcrInput()
    {
        ocrInput = true;
        inputTimer.Start();
    }

    private static bool KeyDown(int key) => Win32.GetAsyncKeyState(key) < 0;

    private void PollLookupInput()
    {
        var held = target != IntPtr.Zero && target == Win32.GetForegroundWindow() && KeyDown(0x10);
        var now = Environment.TickCount64;
        var keys = new List<string>();
        for (var i = 0; i < repeatAt.Length; i++)
        {
            if (!KeyDown(0x25 + i)) repeatAt[i] = 0;
            else if (!held || !shift) repeatAt[i] = long.MaxValue;
            else if (repeatAt[i] <= now)
            {
                keys.Add(ArrowNames[i]);
                repeatAt[i] = i % 2 == 0 ? long.MaxValue : now + (repeatAt[i] == 0 ? 350 : 75);
            }
        }
        if (!held && lookupShowing)
        {
            window.Conceal();
            lookupShowing = false;
        }
        if (shift != held || (lookupGate != 0 && keys.Count > 0))
            Console.WriteLine(JsonSerializer.Serialize(new { lookupInput = lookupGate, shift = held, keys }));
        shift = held;
    }

    public void Present(int identity, int width, int height, byte[] pixels, bool lookup)
    {
        var snapshot = Refresh();
        if (snapshot.State != "windowed" || width > snapshot.Width || height > snapshot.Height)
            return;
        if (lookup ? lookupGate == 0 || identity != lookupGate || !KeyDown(0x10) : identity != epoch) return;
        window.Present(new Point(snapshot.X, snapshot.Y), new Point(width, height), pixels);
        lookupShowing = lookup;
    }

    public void Dispose()
    {
        timer.Dispose();
        inputTimer.Dispose();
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
