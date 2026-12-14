#!/usr/bin/env -S dotnet run --file
#:property PublishAot=false
#:property TargetFramework=net10.0-windows
#:property StartupObject=Fixture
#:include ../overlay/native/Program.cs
#:include ../overlay/native/RewriteInput.cs
#:include ../overlay/native/MouseLookup.cs
// dotnet run --file tests/rewrite-presenter.cs
// Run the real tracker against a fake foreground client, timers and mouse hook.
// No native windows, hooks, keyboard interaction or running game required.
global using System.Drawing;
global using System.Windows.Forms;
using System.IO.MemoryMappedFiles;
using System.Runtime.InteropServices;
using System.Text.Json;
using Timer = System.Windows.Forms.Timer;

internal static class Fixture
{
    private static void Check(bool ok, string reason)
    {
        if (!ok) throw new Exception(reason);
    }

    public static void Main()
    {
        var output = Console.Out;
        using var events = new StringWriter();
        Console.SetOut(events);
        using var window = new LayeredOverlay();
        using var subtitles = new LayeredOverlay();
        var tracker = new Tracker(window, subtitles, null, true);
        tracker.SetTarget(42, 1);
        Check(events.ToString().Contains("\"rewriteInput\":true"), "missing capability");
        Check(events.ToString().Contains("\"rewriteSubtitles\":true"), "missing subtitle capability");
        void Renew(int gate, bool enabled = true, int epoch = 1) =>
            tracker.RenewRewriteMap(gate, epoch, enabled, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() + 300);
        var pixels = new byte[1280 * 720 * 4];
        pixels[(20 * 1280 + 10) * 4 + 3] = 255;
        var box = new Rectangle(10, 20, 5, 5);
        void Paint(int gate, int hold, int request, Rectangle popup = default) =>
            tracker.Present(gate, 1280, 720, pixels, 10, hold, new RewriteFrame(request, popup));
        var session = Guid.NewGuid().ToString("N");
        using var mapping = MemoryMappedFile.CreateNew($@"Local\ShizuruRewrite-{session}", 4);
        using var permit = mapping.CreateViewAccessor();
        void Subtitle(int gate, uint page) =>
            tracker.PresentRewriteSubtitle(gate, 1280, 720, pixels, session, page);
        JsonElement Poll()
        {
            events.GetStringBuilder().Clear();
            Timer.Fire(10);
            return events.ToString().Length == 0 ? default : JsonSerializer.Deserialize<JsonElement>(events.ToString());
        }
        // Retire the page halfway through a real command-12 read. The clear
        // is next in the same pipe, too late to protect the previous bitmap.
        bool revoked = false;
        var delayed = new FrameStream(() => { revoked = true; permit.Write(0, 0u); });
        using (var writer = new BinaryWriter(delayed, System.Text.Encoding.UTF8, leaveOpen: true))
        {
            foreach (int value in new[] { 12, 1, 1280, 720, 1 }) writer.Write(value);
            writer.Write(Convert.FromHexString(session));
            writer.Write(pixels);
            foreach (int value in new[] { 7, 0, 0, 0 }) writer.Write(value);
        }
        delayed.Position = 0;
        Renew(1, false);
        permit.Write(0, 1u);
        Program.ReadCommands(delayed, window, tracker);
        Check(tracker.ExitCode == 0 && revoked && subtitles.Presentations == 0, "retired frame flashed before clear");
        permit.Write(0, 2u);
        Subtitle(1, 1);
        Check(!subtitles.Shown, "new permit accepted earlier page");
        permit.Write(0, 1u);
        subtitles.BeforeShow = () => permit.Write(0, 0u);
        Subtitle(1, 1);
        Check(subtitles.Presentations == 0, "revoked while copying pixels");
        subtitles.BeforeShow = null;
        permit.Write(0, 1u);
        Program.ReadCommands(new MemoryStream(delayed.ToArray(), 0, 36 + pixels.Length), window, tracker);
        Check(subtitles.Shown && !Timer.Running(10), "subtitle without input");
        Paint(1, -1, 0);
        Check(window.Shown && !Timer.Running(10), "diagnostic without input");
        Thread.Sleep(320);
        Timer.Fire(25);
        Renew(1, false);
        Paint(1, -1, 0);
        Subtitle(1, 1);
        Check(!window.Shown && !subtitles.Shown, "expired pixels reappeared");

        Renew(2);
        Win32.Shift = true;
        var sample = Poll();
        Check(sample.GetProperty("keys").GetArrayLength() == 0 && sample.GetProperty("pointerActive").GetBoolean() &&
            sample.GetProperty("pointer").GetRawText() == "[10,20]", "client pointer");
        Win32.Arrow = 0x28;
        Check(Poll().ValueKind == JsonValueKind.Undefined, "stationary cursor or scrolling before popup");
        Win32.Arrow = 0;
        Poll();
        Paint(2, 0, 3);
        Check(window.Shown && Win32.Mouse is null, "selection alone must not own wheel");
        Paint(2, 0, 3, new Rectangle(-1, 20, 20, 20));
        Check(Win32.Mouse is null, "unclipped popup");
        Paint(2, 0, 3, box);
        permit.Write(0, 2u);
        Subtitle(1, 2);
        Check(!subtitles.Shown, "superseded gate");
        Subtitle(2, 2);
        Check(subtitles.Shown && window.Shown, "concurrent subtitle and popup");
        Check(Win32.Wheel(10, 20) && !Win32.Wheel(11, 20) && !Win32.Wheel(16, 20) &&
            !Win32.Wheel(10, 20, 0x0201), "wheel scope, alpha or click pass-through");
        Renew(2);
        var wheel = Poll();
        Check(wheel.GetProperty("keys").GetArrayLength() == 0 &&
            wheel.GetProperty("wheel").GetInt32() == -120 && wheel.GetProperty("request").GetInt32() == 3,
            "hook queue or renewal");
        Win32.Arrow = 0x27;
        Win32.Cursor = new(-89, 70); // Rewrite+ moves the game cursor on arrow input.
        var moved = Poll();
        Check(moved.GetProperty("keys").GetArrayLength() == 0 &&
            moved.GetProperty("pointer").GetRawText() == "[11,20]", "game cursor motion only");
        Win32.Arrow = 0x28;
        Check(Poll().ValueKind == JsonValueKind.Undefined, "direct Rewrite+ arrow scrolling");
        Win32.Arrow = 0;
        Win32.Foreground = 0;
        Check(!Win32.Wheel(10, 20), "background wheel");
        Win32.Foreground = 1;
        Check(Win32.Wheel(10, 20), "wheel before replacement");
        Paint(2, 0, 4, box);
        Paint(2, 0, 3);
        Check(Win32.Mouse is not null && Poll().ValueKind == JsonValueKind.Undefined, "stale request or queued wheel");
        Win32.Shift = false;
        Check(!Win32.Wheel(10, 20) && !Poll().GetProperty("shift").GetBoolean() &&
            !window.Shown && Win32.Mouse is null, "release");
        Check(subtitles.Shown, "releasing Shift hid the subtitle");
        permit.Write(0, 0u);
        Timer.Fire(25);
        Check(!subtitles.Shown && Timer.Running(10), "resource loss without map retirement");
        Win32.Shift = true;
        Check(Poll().GetProperty("lookupHold").GetInt32() == 1, "new hold");
        Paint(2, 0, 4, box);
        Check(!window.Shown, "stale hold");
        Paint(2, 1, 5, box);
        Thread.Sleep(320);
        Check(!Win32.Wheel(10, 20), "expired wheel before timer");
        Renew(2);
        Paint(2, 1, 5, box);
        Check(!window.Shown && Win32.Mouse is null, "queued renewal after deadline");
        Renew(3);
        Poll();
        Paint(3, 1, 6, box);
        permit.Write(0, 3u);
        Subtitle(3, 3);
        Check(subtitles.Shown, "missing fresh subtitle");
        Check(window.Shown && Win32.Mouse is not null, "fresh gate");
        Win32.Foreground = 0;
        Timer.Fire(25);
        Win32.Foreground = 1;
        Timer.Fire(25);
        Renew(3, epoch: 3);
        Renew(4, epoch: 1);
        Paint(3, 1, 6, box);
        Subtitle(3, 3);
        Check(!subtitles.Shown, "old subtitle after focus loss");
        Check(!window.Shown && Win32.Mouse is null && !Timer.Running(10), "retired gate or obsolete viewport");
        void Open(int gate, int epoch)
        {
            Renew(gate, epoch: epoch);
            Poll();
            Paint(gate, 1, 7, box);
            Check(window.Shown && Win32.Mouse is not null, "missing fresh popup");
        }
        Open(4, 3);
        permit.Write(0, 4u);
        Subtitle(4, 4);
        tracker.SetLookupGate(0, 0);
        Renew(4, epoch: 3);
        Subtitle(4, 4);
        Check(!window.Shown && !subtitles.Shown && Win32.Mouse is null && !Timer.Running(10), "explicit revoke");
        Open(5, 3);
        permit.Write(0, 5u);
        Subtitle(5, 5);
        tracker.SetTarget(0, 2);
        Check(!window.Shown && !subtitles.Shown && Win32.Mouse is null, "detach");
        tracker.SetTarget(42, 3);
        Open(6, 5);
        tracker.Dispose();
        Check(Win32.Mouse is null && !Timer.Running(10) && !Timer.Running(25), "active hook teardown");
        Check(Win32.ArrowPolls == 0, "Rewrite+ must never poll arrow keys");

        using var cs3 = new Tracker(window, subtitles, null, false);
        cs3.SetTarget(42, 1);
        cs3.SetLookupGate(1, 1);
        Poll();
        Win32.Arrow = 0x27;
        Check(Poll().GetProperty("keys")[0].GetString() == "right", "CS3 reading order");
        Win32.Arrow = 0x28;
        Check(Poll().GetProperty("keys")[0].GetString() == "down", "CS3 keyboard scrolling");
        Console.SetOut(output);
        Console.WriteLine("Rewrite presenter checks passed.");
    }
}

internal sealed class FrameStream(Action revoke) : MemoryStream
{
    public override int Read(Span<byte> buffer)
    {
        const int header = 16 + 20;
        if (Position == header) return base.Read(buffer[..(buffer.Length / 2)]);
        if (Position == header + 1280 * 720 * 2) revoke();
        return base.Read(buffer);
    }
}

namespace System.Windows.Forms
{
    internal static class Application { public static void Run() { } public static void ExitThread() { } }
    internal sealed class Timer : IDisposable
    {
        private static readonly Dictionary<int, Timer> timers = [];
        public int Interval { get; init; }
        public event EventHandler? Tick;
        public void Start() => timers[Interval] = this;
        public void Stop() => timers.Remove(Interval);
        public void Dispose() => Stop();
        public static bool Running(int interval) => timers.ContainsKey(interval);
        public static void Fire(int interval) => timers[interval].Tick?.Invoke(null, EventArgs.Empty);
    }
}

internal sealed class LayeredOverlay : IDisposable
{
    public string Text { get; init; } = "";
    public nint Handle => 2;
    public bool Shown;
    public int Presentations;
    public Action? BeforeShow;
    public void Invoke(Action action) => action();
    public void Conceal() => Shown = false;
    public void Present(Point origin, Point size, byte[] pixels, Func<bool>? current = null)
    {
        BeforeShow?.Invoke();
        if (current is not null && !current()) return;
        Presentations++;
        Shown = true;
    }
    public void MoveAlong(int x, int y) { }
    public void Raise() { }
    public void Dispose() { }
}

internal static class Win32
{
    public static nint Foreground = 1;
    public static bool Shift;
    public static int Arrow, ArrowPolls;
    public static Point Cursor = new(-90, 70);
    public static MouseCallback? Mouse;
    public delegate nint MouseCallback(int code, nuint message, nint data);
    public static nint HookMouse(MouseCallback callback) { Mouse = callback; return 1; }
    public static bool UnhookWindowsHookEx(nint hook) { Mouse = null; return true; }
    public static nint CallNextHookEx(nint hook, int code, nuint message, nint data) => 0;
    public static bool Wheel(int x, int y, nuint message = 0x020A)
    {
        var data = Marshal.AllocHGlobal(32);
        try
        {
            Marshal.Copy(new[] { x - 100, y + 50, -120 << 16, 0, 0, 0, 0, 0 }, 0, data, 8);
            return Mouse?.Invoke(0, message, data) == 1;
        }
        finally { Marshal.FreeHGlobal(data); }
    }
    public delegate void EventCallback(nint hook, uint kind, nint handle, int obj, int child, uint thread, uint time);
    public static nint SetWinEventHook(uint a, uint b, nint c, EventCallback d, uint e, uint f, uint g) => 1;
    public static bool UnhookWinEvent(nint hook) => true;
    public static bool SetProcessDpiAwarenessContext(nint context) => true;
    public static nint GetForegroundWindow() => Foreground;
    public static bool IsWindow(nint hwnd) => hwnd != 0;
    public static bool IsWindowVisible(nint hwnd) => true;
    public static bool IsIconic(nint hwnd) => false;
    public static short GetAsyncKeyState(int key)
    {
        if (key is >= 0x25 and <= 0x28) ArrowPolls++;
        return (short)((key == 16 && Shift) || key == Arrow ? -1 : 0);
    }
    public static bool GetCursorPos(out Point point) { point = Cursor; return true; }
    public static nint GetWindow(nint hwnd, uint kind) => 0;
    public static int GetWindowLong(nint hwnd, int index) => 0x00C00000;
    public static void GetWindowThreadProcessId(nint hwnd, out uint pid) => pid = 42;
    public readonly record struct Rect(int Left, int Top, int Right, int Bottom) { public bool Contains(Rect other) => true; }
    public struct MonitorInfo { public int Size; public Rect Monitor; }
    public static bool GetClientRect(nint hwnd, out Rect rect) { rect = new(0, 0, 1280, 720); return true; }
    public static bool ClientToScreen(nint hwnd, ref Point origin) { origin = new(-100, 50); return true; }
    public static uint GetDpiForWindow(nint hwnd) => 120;
    public static nint MonitorFromRect(ref Rect rect, uint flags) => 1;
    public static bool GetMonitorInfo(nint monitor, ref MonitorInfo info) { info.Monitor = default; return true; }
}
