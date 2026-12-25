#!/usr/bin/env -S dotnet run --file
#:property PublishAot=false
#:property TargetFramework=net10.0-windows
#:property StartupObject=Fixture
#:include ../overlay/native/Program.cs
#:include ../overlay/native/MusicCard.cs
#:include ../overlay/native/RewriteInput.cs
#:include ../overlay/native/PopupWheel.cs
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

    public static int Main()
    {
        try { Run(); return 0; }
        catch (Exception error) { Console.Error.WriteLine(error); return 1; }
    }

    private static void Run()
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
            tracker.Present(gate, 1280, 720, pixels, 10, hold, new PopupFrame(request, popup));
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
        Check(Win32.ProbeMonitor == 0, "probe leaked on shutdown");
        Check(Win32.ArrowPolls == 0, "Rewrite+ must never poll arrow keys");

        DisplayChanges(window, subtitles, events, session, permit);
        Check(Win32.ProbeMonitor == 0, "replacement probe leaked");
        using (var cs3 = new Tracker(window, subtitles, null, false))
        {
            Check(!cs3.IsSupportedSize(1600, 900), "Rewrite+ size leaked into CS3");
            int measurements = Win32.MonitorReads;
            cs3.SetTarget(42, 1);
            Check(Win32.MonitorReads == measurements, "CS3 entered Rewrite+ measurement path");
            cs3.SetLookupGate(1, 1);
            Poll();
            Win32.Arrow = 0x27;
            Check(Poll().GetProperty("keys")[0].GetString() == "right", "CS3 reading order");
            Win32.Arrow = 0x28;
            Check(Poll().GetProperty("keys")[0].GetString() == "down", "CS3 keyboard scrolling");
            cs3.Present(1, 1280, 720, pixels, 10, 0, new PopupFrame(1, box));
            Check(Win32.Mouse is null, "no mouse opt-in");
        }
        Cs3Wheel(window, subtitles, Poll);
        Check(Win32.ControlPolls == 0, "collector-off polled Ctrl");
        Cs3Collection(window, subtitles, events);
        Music(window, subtitles, events, rewrite: false);
        Music(window, subtitles, events, rewrite: true);
        Console.SetOut(output);
        Console.WriteLine("Rewrite and CS3 presenter checks passed.");
    }

    private static void Music(LayeredOverlay window, LayeredOverlay subtitles, StringWriter events, bool rewrite)
    {
        Win32.Shift = Win32.LeftCtrl = false;
        Win32.Foreground = 1;
        Win32.Caption = true;
        Win32.Origin = new(30, 20);
        Win32.Physical = Win32.Logical = new(1280, 720);
        Win32.Dpi = Win32.ProbeDpi = 96;
        Win32.Awareness = 0;
        LayeredOverlay.Latest = null;
        var tracker = new Tracker(window, subtitles, null, rewrite);
        events.GetStringBuilder().Clear();
        tracker.SetTarget(42, 1);
        Check(events.ToString().Contains("\"musicLayer\":true"), "missing card capability");
        Check(events.ToString().Contains($"\"rewriteMusicAboveEnglish\":{(rewrite ? "true" : "false")}"), "incorrect stacking capability");

        void Send(int kind = 17, int epoch = 1, int token = 1, int top = 12,
            int limit = 5000, int evidence = 2500, bool large = false, Action? duringRead = null)
        {
            int width = large ? 496 : 400, height = large ? 128 : 108;
            using MemoryStream frame = duringRead is null ? new MemoryStream() : new FrameStream(duringRead, 40, width * height * 4);
            using var writer = new BinaryWriter(frame);
            foreach (var value in new[] { kind, epoch, kind == 17 ? width : token, kind == 17 ? height : top })
                writer.Write(value);
            var now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
            if (kind == 17)
            {
                writer.Write(token);
                writer.Write(top);
                writer.Write(now + limit);
            }
            if (kind != 16) writer.Write(now + evidence);
            if (kind == 17) writer.Write(new byte[width * height * 4]);
            frame.Position = 0;
            Program.ReadCommands(frame, window, tracker);
            Check(tracker.ExitCode == 0, "invalid music command");
        }

        Send(epoch: 0);
        Send(large: true);
        Send(top: -1);
        Send(top: 133);
        Send(limit: -1);
        Send(evidence: 50, duringRead: () => Thread.Sleep(80));
        Check(LayeredOverlay.Latest is null, "stale or wrong-size card reached the window");
        Send();
        var card = LayeredOverlay.Latest ?? throw new Exception("missing card");
        Check(card.Shown && card.Opacity == 255 && card.Origin == new Point(42, 32) &&
            !Timer.Running(10) && Win32.Mouse is null, "card affected lookup input");
        Send(18, token: 2, top: 100);
        Send(18, epoch: 2, top: 100);
        Check(card.Origin == new Point(42, 32), "stale renewal moved card");
        Send(18, top: 100);
        Win32.Origin = new(44, 41);
        Timer.Fire(25);
        Check(card.Origin == new Point(56, 141) && card.Presentations == 1, "move or renewal repainted card");
        Send(16);
        Send(18);
        Check(!card.Shown, "renewal revived cleared card");
        void Stacking(int epoch)
        {
            var session = Guid.NewGuid().ToString("N");
            using var mapping = MemoryMappedFile.CreateNew($@"Local\ShizuruRewrite-{session}", 4);
            using var permit = mapping.CreateViewAccessor();
            permit.Write(0, 1u);
            var (width, height) = (Win32.Physical.X, Win32.Physical.Y);
            void English(byte sample)
            {
                tracker.RenewRewriteMap(epoch, epoch, false, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() + 300);
                using var stream = new MemoryStream();
                using var writer = new BinaryWriter(stream);
                foreach (var value in new[] { 12, epoch, width, height, 1 }) writer.Write(value);
                writer.Write(Convert.FromHexString(session));
                var pixels = new byte[width * height * 4];
                pixels[0] = sample;
                writer.Write(pixels);
                stream.Position = 0;
                Program.ReadCommands(stream, window, tracker);
                Check(tracker.ExitCode == 0 && subtitles.Shown && subtitles.Sample == sample, "missing subtitle");
            }
            foreach (var musicFirst in new[] { true, false })
            {
                Send(16);
                tracker.ConcealSubtitles();
                if (!musicFirst) English(1);
                Send(epoch: epoch, large: width == 1600, limit: 230);
                var origin = card.Origin;
                int paints = card.Presentations, clears = card.Conceals;
                if (musicFirst) English(1);
                Check(card.Shown && card.Opacity < 255 && subtitles.PlaceBelow == card, "missing order during fade");
                tracker.ConcealSubtitles();
                English(2);
                Check(card.Shown && card.Conceals == clears && card.Presentations == paints && card.Origin == origin &&
                    subtitles.PlaceBelow == card, "English replacement moved, cleared or restarted the card");
                int englishPaints = subtitles.Presentations;
                Send(16);
                Check(!card.Shown && subtitles.Shown && subtitles.Sample == 2 && subtitles.Presentations == englishPaints,
                    "card removal altered the underlying English");
            }
            tracker.SetLookupGate(0, 0);
        }
        if (rewrite) Stacking(1);
        Send(limit: 190);
        Check(card.Shown && card.Opacity is > 0 and < 255, "card did not fade");
        Send(18);
        Thread.Sleep(210);
        Timer.Fire(25);
        Check(!card.Shown, "renewal extended notification");
        Send(evidence: 50);
        Thread.Sleep(80);
        Send(18);
        Check(!card.Shown, "queued renewal revived expired evidence before timer");
        Send(evidence: 50);
        Thread.Sleep(80);
        Timer.Fire(25);
        Check(!card.Shown, "evidence expiry depended on Electron");
        if (rewrite) tracker.RenewRewriteMap(2, 1, true, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() + 300);
        else tracker.EnableOcrInput();
        Send();
        Win32.Shift = true;
        Timer.Fire(10);
        Check(!card.Shown, "card survived Shift lookup");
        Win32.Shift = false;
        Timer.Fire(10);
        card.BeforeShow = () => Win32.Foreground = 0;
        Send();
        Check(!card.Shown, "focus loss during copy");
        card.BeforeShow = null;
        Timer.Fire(25);
        Win32.Foreground = 1;
        Timer.Fire(25);
        Send();
        Check(!card.Shown, "previous epoch survived focus change");
        Send(epoch: 3);
        Check(card.Shown, "missed fresh card");
        Win32.Origin = new(0, 0);
        Win32.Physical = rewrite ? new(1600, 900) : new(1920, 1080);
        Win32.ProbeDpi = 120;
        Timer.Fire(25);
        Check(!card.Shown, "previous epoch survived resize");
        Send(epoch: 4);
        Check(!card.Shown, "small card on large viewport");
        Send(epoch: 4, top: 18, large: true);
        Check(card.Shown && card.Origin == new Point(18, 18) && card.Size == new Point(496, 128), "missing large card");
        if (rewrite)
        {
            Win32.Origin = new(50, 20);
            Send(18, epoch: 4, top: 172);
            Check(card.Origin == new Point(68, 192), "double-scaled card inset or movement");
            Send(18, epoch: 4, top: 173);
            Check(!card.Shown, "card left upper third");
            Stacking(4);
            Send(epoch: 4, large: true);
            Check(card.Shown, "missing scaled card");
        }
        tracker.SetTarget(0, 2);
        Check(!card.Shown, "card survived detach");
        tracker.SetTarget(42, 3);
        Send(epoch: 6, top: 18, large: true);
        Check(card.Shown, "missing card after reattachment");
        if (rewrite)
        {
            Win32.Logical = Win32.Physical;
            Timer.Fire(25);
            Send(epoch: 7, large: true);
            Check(!card.Shown, "native 1600×900 accepted a card");
            Win32.Logical = new(1280, 720);
            Timer.Fire(25);
            Send(epoch: 8, large: true, duringRead: () => Win32.Origin = new(-1, 30));
            Check(!card.Shown, "clipped client accepted an in-flight card");
            Win32.Origin = new(0, 0);
            Timer.Fire(25);
            Send(epoch: 10, large: true);
            Check(card.Shown, "no card after returning to a measured client");
        }
        tracker.Dispose();
        Check(!card.Shown && !Timer.Running(10) && !Timer.Running(25), "card survived shutdown");
    }

    private static void Cs3Collection(LayeredOverlay window, LayeredOverlay subtitles, StringWriter events)
    {
        Win32.Shift = false;
        Win32.Foreground = 1;
        Win32.Caption = true;
        Win32.MonitorBounds = new(0, 0, 1920, 1080);
        Win32.Origin = new(30, 20);
        Win32.Physical = new(1280, 720);
        LayeredOverlay.Latest = null;
        using var tracker = new Tracker(window, subtitles, null, false);
        events.GetStringBuilder().Clear();
        tracker.SetTarget(42, 1);
        Check(events.ToString().Contains("\"collectionLayer\":true"), "missing collection capability");

        void Send(int command, int epoch, int y, byte sample = 0, int width = 268, Action? duringRead = null)
        {
            const int height = 136;
            using MemoryStream frame = duringRead is null ? new MemoryStream() : new FrameStream(duringRead, 20, width * height * 4);
            using var writer = new BinaryWriter(frame);
            foreach (int value in new[] { command, epoch, command == 14 ? width : y, command == 14 ? height : 0 })
                writer.Write(value);
            if (command == 14)
            {
                var pixels = new byte[width * height * 4];
                pixels[0] = sample;
                writer.Write(y);
                writer.Write(pixels);
            }
            frame.Position = 0;
            Program.ReadCommands(frame, window, tracker);
            Check(tracker.ExitCode == 0, "invalid panel command");
        }

        Send(14, 1, 0, 1);
        Check(Timer.Running(10) && LayeredOverlay.Latest is null, "panel shown by default");
        Win32.RightCtrl = true;
        Timer.Fire(10);
        Send(14, 1, 0, 2);
        Check(LayeredOverlay.Latest is null && Win32.Mouse is null, "Right Ctrl or key interception");
        Win32.LeftCtrl = true;
        Timer.Fire(10);
        var panel = LayeredOverlay.Latest ?? throw new Exception("Left Ctrl did not show panel");
        Check(panel.Shown && panel.Sample == 2 && panel.Origin == new Point(1042, 20), "current hidden counter update");
        var pixels = new byte[1280 * 720 * 4];
        tracker.Present(1, 1280, 720, pixels, 8, null, null);
        tracker.SetLookupGate(1, 1);
        Win32.Shift = true;
        Timer.Fire(10);
        for (int i = 0; i < 4; i++)
        {
            tracker.Present(1, 1280, 720, pixels, 9, 0, null);
            Check(window.Shown && panel.Shown, "simultaneous Shift and Left Ctrl");
            tracker.ConcealOverlay();
            Timer.Fire(10);
            Check(panel.Shown && panel.Presentations == 1, "selection change repainted panel");
        }
        tracker.Present(1, 1280, 720, pixels, 9, 0, null);
        Win32.Shift = false;
        Timer.Fire(10);
        tracker.SetLookupGate(0, 0);
        Check(!window.Shown && panel.Shown && panel.Presentations == 1 && subtitles.Shown, "lookup release affected panel");
        Send(15, 1, 110);
        Win32.Origin = new(40, 50);
        Timer.Fire(25);
        Check(panel.Origin == new Point(1052, 160) && panel.Presentations == 1, "panel move repainted or lost offset");
        Send(14, 1, 110, 3);
        Check(panel.Sample == 3 && panel.Presentations == 2 && panel.Conceals == 0, "held counter update blink");
        Win32.LeftCtrl = false;
        Timer.Fire(10);
        Check(!panel.Shown && subtitles.Shown, "Left Ctrl release while Right Ctrl remains down");
        Win32.RightCtrl = false;
        Win32.LeftCtrl = true;
        Timer.Fire(10);
        Send(14, 1, 0, 4, duringRead: () => Win32.LeftCtrl = false);
        Check(!panel.Shown && panel.Presentations == 3, "late frame after Ctrl release in the pipe");
        Win32.LeftCtrl = true;
        panel.BeforeShow = () => Win32.LeftCtrl = false;
        Timer.Fire(10);
        Check(!panel.Shown && panel.Presentations == 3, "Ctrl released while copying panel");
        panel.BeforeShow = null;
        Win32.LeftCtrl = true;
        Timer.Fire(10);
        Check(panel.Shown && panel.Sample == 4, "repress did not get newest frame");
        Win32.Foreground = 0;
        Timer.Fire(10);
        Check(!panel.Shown && !Timer.Running(10), "panel or polling survived focus loss");
        Win32.Foreground = 1;
        Win32.Caption = false;
        Win32.Origin = new(0, 0);
        Win32.Physical = new(1920, 1080);
        Timer.Fire(25);
        Send(14, 1, 0, 5, width: 334);
        Check(!panel.Shown, "earlier epoch survived focus change");
        Send(14, 3, 0, 6, width: 334);
        Check(panel.Shown && panel.Sample == 6 && panel.Origin.X == 1586, "fresh 1080p panel");
        Send(13, 0, 0);
        Check(!panel.Shown && !Timer.Running(10), "explicit cache clear");
        Send(14, 3, 0, 7, width: 334);
        tracker.SetTarget(0, 2);
        Check(!panel.Shown && !Timer.Running(10), "detach did not revoke panel");
    }

    private static void Cs3Wheel(LayeredOverlay window, LayeredOverlay subtitles, Func<JsonElement> poll)
    {
        Win32.Origin = new(-1920, 0);
        Win32.Physical = new(1920, 1080);
        Win32.MonitorBounds = new(-1920, 0, 0, 1080);
        Win32.Caption = false;
        Win32.Cursor = new(-1910, 20);
        Win32.Arrow = 0;
        Win32.Shift = false;
        var pixels = new byte[1920 * 1080 * 4];
        pixels[(20 * 1920 + 10) * 4 + 3] = 255;
        pixels[(20 * 1920 + 15) * 4 + 3] = 255; // Opaque cell immediately outside the popup.
        var box = new Rectangle(10, 20, 5, 5);
        using (var tracker = new Tracker(window, subtitles, Guid.NewGuid(), false))
        {
            void Paint(int gate, int hold, int request, Rectangle bounds) =>
                tracker.Present(gate, 1920, 1080, pixels, 10, hold, new PopupFrame(request, bounds));
            tracker.SetTarget(42, 1);
            tracker.SetMouseLookup(true, 1);
            tracker.SetLookupGate(1, 1);
            poll();
            Paint(1, 0, 1, box);
            Check(!window.Shown && Win32.Mouse is null, "CS3 unheld input");
            Win32.Shift = true;
            var sample = poll();
            Check(sample.GetProperty("pointerActive").GetBoolean() &&
                sample.GetProperty("pointer").GetRawText() == "[10,20]", "CS3 mouse permit");
            Paint(1, 0, 1, default);
            Paint(1, 0, 1, new Rectangle(10, 20, 1920, 5));
            Paint(1, 0, 1, new Rectangle(100, 20, 5, 5));
            Check(window.Shown && Win32.Mouse is null, "CS3 selection-only, out-of-client or unpainted popup");
            using var frame = new MemoryStream();
            using var writer = new BinaryWriter(frame);
            foreach (int value in new[] { 10, 1, 1920, 1080, 0, 1, 10, 20, 5, 5 }) writer.Write(value);
            writer.Write(pixels);
            frame.Position = 0;
            Program.ReadCommands(frame, window, tracker);
            tracker.Present(1, 1920, 1080, pixels, 8, null, null);
            Check(tracker.ExitCode == 0 && window.Shown && subtitles.Shown && Win32.Mouse is not null,
                "CS3 tagged popup and independent subtitle");
            Check(!Win32.Wheel(-1, 20) && !Win32.Wheel(1920, 20) && !Win32.Wheel(10, -1) &&
                !Win32.Wheel(10, 1080) && !Win32.Wheel(10, 20, 0x0201) && !Win32.Wheel(900, 500, 0x020E),
                "CS3 outside-client, click and horizontal pass-through");
            // Selected cell, gap, transparent and opaque popup pixels, and both client corners.
            foreach (var (x, y, delta) in new[] { (15, 20, -120), (120, 40, -120), (11, 20, 120),
                (10, 20, 120), (0, 0, 60), (1919, 1079, -60) })
            {
                Check(Win32.Wheel(x, y, delta: delta), "CS3 client-wide vertical wheel");
                var scroll = poll();
                Check(scroll.GetProperty("wheel").GetInt32() == delta && scroll.GetProperty("request").GetInt32() == 1 &&
                    scroll.GetProperty("lookupInput").GetInt32() == 1 && scroll.GetProperty("pointer").ValueKind == JsonValueKind.Null,
                    "CS3 wheel request identity or direction");
            }
            Check(Win32.Wheel(10, 20), "CS3 queued wheel");
            Paint(1, 0, 2, default);
            Paint(1, 0, 1, box);
            Check(Win32.Mouse is null && poll().ValueKind == JsonValueKind.Undefined, "CS3 late request or queued wheel");
            Paint(1, 0, 2, box);
            Check(Win32.Wheel(10, 20), "CS3 wheel before dismissal");
            tracker.ConcealOverlay();
            Check(Win32.Mouse is null && poll().ValueKind == JsonValueKind.Undefined && subtitles.Shown,
                "CS3 dismissal, queue or subtitle");
            Paint(1, 0, 3, box);
            Win32.Shift = false;
            Check(!Win32.Wheel(10, 20) && !poll().GetProperty("shift").GetBoolean() &&
                Win32.Mouse is null && !window.Shown, "CS3 Shift release");
            Win32.Shift = true;
            poll();
            Paint(1, 0, 3, box);
            Check(!window.Shown && Win32.Mouse is null, "CS3 stale Shift hold");
            Paint(1, 1, 4, box);
            Check(Win32.Wheel(10, 20), "CS3 wheel after repress");
            Win32.Foreground = 0;
            Check(!Win32.Wheel(10, 20), "CS3 background before tracking tick");
            Timer.Fire(25);
            Win32.Foreground = 1;
            Timer.Fire(25);
            Paint(1, 1, 4, box);
            Check(!window.Shown && !subtitles.Shown && Win32.Mouse is null && !Timer.Running(10),
                "CS3 foreground loss");
            tracker.SetLookupGate(2, 3);
            poll();
            Paint(1, 1, 4, box);
            Check(!window.Shown && Win32.Mouse is null, "CS3 stale gate");
            Paint(2, 1, 5, box);
            Check(Win32.Wheel(10, 20), "CS3 fresh gate");
            tracker.SetMouseLookup(false, 1);
            Check(Win32.Mouse is null && poll().ValueKind == JsonValueKind.Undefined, "CS3 mouse disabled");
            tracker.SetMouseLookup(true, 1);
            poll();
            window.BeforeShow = () => Win32.Shift = false;
            Paint(2, 1, 6, box);
            window.BeforeShow = null;
            Check(!window.Shown && Win32.Mouse is null, "CS3 release during frame copy");
            poll();
            Win32.Shift = true;
            poll();
            Paint(2, 2, 7, box);
            Check(Win32.Wheel(10, 20), "CS3 active before teardown");
        }
        Check(Win32.Mouse is null && !Timer.Running(10) && !Timer.Running(25), "CS3 hook teardown");
    }

    private static void DisplayChanges(LayeredOverlay window, LayeredOverlay subtitles, StringWriter events,
        string session, MemoryMappedViewAccessor permit)
    {
        using var tracker = new Tracker(window, subtitles, null, true);
        int epoch = 0;
        JsonElement Observe(string state, Action? trigger = null, bool move = false)
        {
            events.GetStringBuilder().Clear();
            if (trigger is null) Timer.Fire(25);
            else trigger();
            var view = JsonSerializer.Deserialize<JsonElement>(events.ToString());
            if (!move) epoch++;
            Check(view.GetProperty("State").GetString() == state && view.GetProperty("epoch").GetInt32() == epoch,
                $"unexpected state or epoch: {view}");
            Check(Win32.Context == -4, "PMv2 was not restored");
            if (!move) Check(!window.Shown && !subtitles.Shown && Win32.Mouse is null && !Timer.Running(10),
                "old layers or input survived transition");
            return view;
        }

        Win32.Origin = new(61, 65);
        Win32.MonitorBounds = new(0, 0, 1920, 1080);
        Win32.Physical = new(1600, 900);
        Win32.Awareness = 0;
        Win32.Dpi = 96;
        // Laptop regression: the game reports 96 and the old scale API returned
        // 100%. The independent PMv2 HWND measures 120 on that same monitor.
        Win32.ProbeDpi = 120;
        int created = Win32.ProbesCreated;
        var first = Observe("windowed", () => tracker.SetTarget(42, 1));
        var client = first.GetProperty("rewriteClient");
        Check(first.GetProperty("hwnd").GetString() == "1" && first.GetProperty("Width").GetInt32() == 1600 &&
            first.GetProperty("Height").GetInt32() == 900 && first.GetProperty("Dpi").GetInt32() == 96 &&
            first.GetProperty("X").GetInt32() == 61 && first.GetProperty("Y").GetInt32() == 65 &&
            client.GetProperty("width").GetInt32() == 1280 && client.GetProperty("height").GetInt32() == 720 &&
            client.GetProperty("awareness").GetInt32() == 0 && client.GetProperty("monitorDpi").GetInt32() == 120,
            "physical and game coordinate evidence");
        Check(!tracker.IsSupportedSize(1600, 901) && !tracker.IsSupportedSize(int.MaxValue, 900), "allocation bounds");

        var pixels = new byte[1600 * 900 * 4];
        pixels[(815 * 1600 + 1450) * 4 + 3] = 255;
        void Send(int command, int identity)
        {
            using var stream = new MemoryStream();
            using var writer = new BinaryWriter(stream);
            foreach (int value in new[] { command, identity, 1600, 900 }) writer.Write(value);
            if (command == 10)
                foreach (int value in new[] { 0, 1, 1450, 815, 100, 75 }) writer.Write(value);
            if (command == 12)
            {
                writer.Write(1u);
                writer.Write(Convert.FromHexString(session));
            }
            writer.Write(pixels);
            stream.Position = 0;
            Program.ReadCommands(stream, window, tracker);
            Check(tracker.ExitCode == 0, $"command {command} failed");
        }
        void Renew(int gate, int when) =>
            tracker.RenewRewriteMap(gate, when, true, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() + 300);
        Send(2, epoch);
        Check(window.Shown && window.Origin == Win32.Origin && window.Size == Win32.Physical, "standalone bitmap");
        Renew(1, epoch);
        Win32.Cursor = new(1511, 880);
        events.GetStringBuilder().Clear();
        Timer.Fire(10);
        Check(JsonSerializer.Deserialize<JsonElement>(events.ToString()).GetProperty("pointer").GetRawText() ==
            "[1450,815]", "physical cursor was rescaled");
        permit.Write(0, 1u);
        Send(10, 1);
        Send(12, 1);
        Check(window.Shown && subtitles.Shown && subtitles.Origin == Win32.Origin &&
            subtitles.Size == Win32.Physical && Win32.Mouse is not null, "physical popup and subtitle");
        Win32.Origin = new(130, 100);
        Check(!Win32.Wheel(1450, 815), "wheel during move");
        Observe("windowed", move: true);
        Check(window.Origin == Win32.Origin && subtitles.Origin == Win32.Origin &&
            !Win32.Wheel(1449, 815) && !Win32.Wheel(1451, 815) && Win32.Wheel(1450, 815), "moved hit and misses");
        Win32.Monitor = 2;
        Check(!Win32.Wheel(1450, 815), "wheel after unobserved monitor change");
        Check(Win32.ProbesCreated == created + 1 && Win32.ProbeMonitor == 1,
            "probe recreated during same-monitor move or from mouse hook");
        Observe("windowed", () => Timer.Fire(10)); // Discard pending pointer and wheel before the tracking timer.
        Check(Win32.ProbesCreated == created + 2 && Win32.ProbeMonitor == 2, "probe did not follow changed display");
        Renew(1, epoch);
        Renew(2, epoch - 1);
        Send(2, epoch - 1);
        Send(10, 1);
        Send(12, 1);
        Check(!window.Shown && !subtitles.Shown && !Timer.Running(10), "stale gate, diagnostic or subtitle");
        Renew(2, epoch);
        Timer.Fire(10);
        Send(10, 2);
        Send(12, 2);
        Check(window.Shown && subtitles.Shown, "fresh map on new monitor");

        subtitles.BeforeShow = () => Win32.ProbeDpi = 96;
        int count = subtitles.Presentations;
        Observe("rewrite-dpi-mismatch", () => Send(12, 2));
        Check(subtitles.Presentations == count, "DPI change during subtitle copy");
        subtitles.BeforeShow = null;
        Win32.ProbeDpi = 120;
        Observe("windowed");
        window.BeforeShow = () => Win32.Monitor++;
        count = window.Presentations;
        Observe("windowed", () => Send(2, epoch));
        Check(window.Presentations == count, "monitor change during standalone bitmap copy");
        Renew(3, epoch);
        Timer.Fire(10);
        Observe("windowed", () => Send(10, 3));
        Check(window.Presentations == count, "monitor change during lookup copy");
        window.BeforeShow = null;

        Win32.Awareness = 1;
        Observe("windowed");
        Win32.Awareness = 2;
        Observe("rewrite-dpi-mismatch");
        Win32.Awareness = 0;
        Win32.Logical = Win32.Physical;
        Observe("unsupported-rewrite-client");
        Renew(4, epoch);
        Send(2, epoch);
        Check(!Timer.Running(10) && !window.Shown, "native 1600×900 accepted input or pixels");
        Win32.Logical = new(1280, 719);
        Observe("unsupported-rewrite-client");
        Win32.Logical = new(1280, 720);
        Win32.FailLogical = true;
        Observe("rewrite-dpi-unavailable");
        Win32.FailLogical = false;
        Observe("windowed");
        Win32.FailSwitch = true;
        Observe("rewrite-dpi-unavailable");
        Win32.FailSwitch = false;
        Observe("windowed");
        Win32.ProbeDpi = 0;
        Observe("rewrite-dpi-unavailable");
        Win32.ProbeDpi = 120;
        Observe("windowed");
        Win32.ProbeContext = -1;
        Observe("rewrite-dpi-unavailable");
        Win32.ProbeContext = -4;
        Observe("windowed");
        Win32.Monitor++;
        Win32.FailCreate = true;
        Observe("rewrite-dpi-unavailable");
        Win32.FailCreate = false;
        Observe("windowed");
        Win32.Monitor++;
        Win32.WrongMonitor = true;
        Observe("rewrite-dpi-unavailable");
        Win32.WrongMonitor = false;
        Observe("windowed");
        Win32.Origin = new(-1, 65);
        Observe("geometry-unavailable");
        Win32.Origin = new(0, 0);
        Win32.Caption = false;
        Observe("unsupported-unframed-window");
        Win32.Physical = Win32.Logical = new(1920, 1080);
        Observe("fullscreen-window");
        Win32.Caption = true;
        Win32.Physical = Win32.Logical = new(1280, 720);
        Observe("windowed");
        Send(2, epoch);
        Check(!window.Shown, "oversized frame on a 1:1 viewport");
        tracker.Present(epoch, 1280, 720, new byte[1280 * 720 * 4], 2, null, null);
        Check(window.Shown, "1:1 display at different nominal DPI");
        Win32.ProbeDpi = 96;
        Observe("windowed"); // Same physical, logical and window DPI, only the display scale changed.
        Win32.Awareness = 1;
        Observe("windowed");
        Win32.Dpi = 120;
        Observe("windowed");
    }
}

internal sealed class FrameStream(Action revoke, int header = 36, int length = 1280 * 720 * 4) : MemoryStream
{
    public override int Read(Span<byte> buffer)
    {
        if (Position == header) return base.Read(buffer[..(buffer.Length / 2)]);
        if (Position == header + length / 2) revoke();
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
    public static LayeredOverlay? Latest;
    public LayeredOverlay() => Latest = this;
    public string Text { get; init; } = "";
    public nint Handle => 2;
    public bool Shown;
    public bool Showing => Shown;
    public LayeredOverlay? PlaceBelow { get; set; }
    public byte Sample;
    public int Conceals;
    public int Presentations;
    public byte Opacity;
    public Point Origin, Size;
    public Action? BeforeShow;
    public void Invoke(Action action) => action();
    public void Conceal() { if (Shown) Conceals++; Shown = false; }
    public bool Present(Point origin, Point size, byte[] pixels, Func<bool>? current = null, byte opacity = 255)
    {
        BeforeShow?.Invoke();
        if (current is not null && !current()) return false;
        Origin = origin;
        Size = size;
        Sample = pixels[0];
        Opacity = opacity;
        Presentations++;
        Shown = true;
        return true;
    }
    public void MoveAlong(int x, int y) { if (Shown) Origin = new(x, y); }
    public void Raise() { }
    public void Dispose() { }
}

internal static class Win32
{
    public static nint Foreground = 1;
    public static bool Shift;
    public static bool LeftCtrl, RightCtrl;
    public static int ControlPolls;
    public static int Arrow, ArrowPolls;
    public static Point Cursor = new(-90, 70);
    public static MouseCallback? Mouse;
    public delegate nint MouseCallback(int code, nuint message, nint data);
    public static nint HookMouse(MouseCallback callback) { Mouse = callback; return 1; }
    public static bool UnhookWindowsHookEx(nint hook) { Mouse = null; return true; }
    public static nint CallNextHookEx(nint hook, int code, nuint message, nint data) => 0;
    public static bool Wheel(int x, int y, nuint message = 0x020A, int delta = -120)
    {
        var data = Marshal.AllocHGlobal(32);
        try
        {
            Marshal.Copy(new[] { x + Origin.X, y + Origin.Y, delta << 16, 0, 0, 0, 0, 0 }, 0, data, 8);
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
        if (key is 0xA2 or 0xA3 or 0x11)
        {
            ControlPolls++;
            bool held = key == 0xA2 ? LeftCtrl : key == 0xA3 ? RightCtrl : LeftCtrl || RightCtrl;
            return (short)(held ? -1 : 0);
        }
        if (key is >= 0x25 and <= 0x28) ArrowPolls++;
        return (short)((key == 16 && Shift) || key == Arrow ? -1 : 0);
    }
    public static bool GetCursorPos(out Point point) { point = Cursor; return true; }
    public static nint GetWindow(nint hwnd, uint kind) => 0;
    public static int GetWindowLong(nint hwnd, int index) => Caption ? 0x00C00000 : 0;
    public static void GetWindowThreadProcessId(nint hwnd, out uint pid) => pid = 42;
    public readonly record struct Rect(int Left, int Top, int Right, int Bottom)
    {
        public bool Contains(Rect other) =>
            other.Left >= Left && other.Top >= Top && other.Right <= Right && other.Bottom <= Bottom;
    }
    public struct MonitorInfo { public int Size; public Rect Monitor; }
    public static Point Origin = new(-100, 50), Physical = new(1280, 720), Logical = Physical;
    public static Rect MonitorBounds = new(-1920, 0, 1920, 1080);
    public static nint Monitor = 1, Context = -4;
    public static uint Dpi = 120, ProbeDpi = 120;
    public static int Awareness = 1, MonitorReads, ProbesCreated;
    public static nint ProbeMonitor, ProbeContext = -4;
    public static bool Caption = true, FailSwitch, FailLogical, FailCreate, WrongMonitor;
    public static bool GetClientRect(nint hwnd, out Rect rect)
    {
        if (hwnd != 1) throw new Exception("wrong client");
        Point size = Context == -4 ? Physical : Logical;
        rect = new(0, 0, size.X, size.Y);
        return Context == -4 || !FailLogical;
    }
    public static bool ClientToScreen(nint hwnd, ref Point origin) { origin = Origin; return Context == -4; }
    public static uint GetDpiForWindow(nint hwnd)
    {
        if (hwnd == 1) return Dpi;
        if (hwnd != 3 || ProbeMonitor != Monitor) throw new Exception("probe on wrong monitor");
        MonitorReads++;
        return ProbeDpi;
    }
    public static nint GetWindowDpiAwarenessContext(nint hwnd) => hwnd == 1 ? -1 - Awareness : ProbeContext;
    public static int GetAwarenessFromDpiAwarenessContext(nint context) => -1 - (int)context;
    public static nint GetThreadDpiAwarenessContext() => Context;
    public static bool AreDpiAwarenessContextsEqual(nint a, nint b) => a == b;
    public static nint SetThreadDpiAwarenessContext(nint context)
    {
        if (FailSwitch || context == 0) return 0;
        nint previous = Context;
        Context = context;
        return previous;
    }
    public static nint MonitorFromRect(ref Rect rect, uint flags) => Monitor;
    public static bool GetMonitorInfo(nint monitor, ref MonitorInfo info) { info.Monitor = MonitorBounds; return true; }
    public static nint CreateDpiProbe(int x, int y)
    {
        if (Context != -4 || ProbeMonitor != 0 || !MonitorBounds.Contains(new Rect(x, y, x + 1, y + 1)))
            throw new Exception("wrong probe context, duplicate probe or off-monitor probe");
        if (FailCreate) return 0;
        ProbesCreated++;
        ProbeMonitor = WrongMonitor ? Monitor + 1 : Monitor;
        return 3;
    }
    public static nint MonitorFromWindow(nint hwnd, uint flags) => hwnd == 3 && flags == 0 ? ProbeMonitor : 0;
    public static bool DestroyWindow(nint hwnd)
    {
        if (hwnd != 3 || ProbeMonitor == 0) throw new Exception("destroyed wrong window");
        ProbeMonitor = 0;
        return true;
    }
}
