#!/usr/bin/env -S dotnet run --file
#:property PublishAot=false
#:property TargetFramework=net10.0-windows
#:property UseWindowsForms=true
#:include ../overlay/native/LayeredOverlay.cs
#:include ../overlay/native/Win32.cs
// dotnet run --file tests/overlay-music-presenter.cs
// Exercise the actual WinForms layer on a temporary desktop. Never switch
// the input desktop. Connect displays at different scales for the DPI case.
using System.ComponentModel;
using System.Runtime.InteropServices;

internal static class MusicPresenterFixture
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern nint CreateDesktop(string name, nint device, nint mode, uint flags, uint access, nint security);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool SetThreadDesktop(nint desktop);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool CloseDesktop(nint desktop);
    [DllImport("user32.dll")]
    private static extern bool GetWindowRect(nint window, out Win32.Rect bounds);

    private static void Main()
    {
        if (!Win32.SetProcessDpiAwarenessContext(-4)) throw new Exception("PMv2 unavailable");
        const uint readCreateWrite = 0x01 | 0x02 | 0x80;
        var desktop = CreateDesktop($"ShizuruTest-{Guid.NewGuid():N}", 0, 0, 0, readCreateWrite, 0);
        if (desktop == 0) throw new Win32Exception();
        try
        {
            Exception? failure = null;
            // Bind before initializing any windows, including STA helpers.
            var worker = new Thread(() =>
            {
                try
                {
                    if (!SetThreadDesktop(desktop)) throw new Win32Exception();
                    ExerciseLayer();
                }
                catch (Exception error) { failure = error; }
            });
            worker.Start();
            worker.Join();
            if (failure is not null) throw new Exception("Layer check failed", failure);
        }
        finally
        {
            if (!CloseDesktop(desktop)) throw new Win32Exception();
        }
    }

    private static void ExerciseLayer()
    {
        var displays = Screen.AllScreens.OrderBy(screen => screen.Primary).ToArray();
        using var layer = new LayeredOverlay();
        var scales = new HashSet<uint>();
        int index = 0;
        foreach (var display in displays.Append(displays[0]))
        {
            var origin = new Point(display.Bounds.Left + 30, display.Bounds.Top + 30);
            var size = index++ % 2 == 0 ? new Point(496, 128) : new Point(400, 108);
            var pixels = new byte[size.X * size.Y * 4];
            Array.Fill(pixels, (byte)255);
            void Verify()
            {
                if (!Win32.IsWindowVisible(layer.Handle) || (Win32.GetWindowLong(layer.Handle, -20) & 0x08080020) != 0x08080020)
                    throw new Exception("Missing visible click-through nonactivating layer");
                if (!GetWindowRect(layer.Handle, out var r) || r.Left != origin.X || r.Top != origin.Y ||
                    r.Right - r.Left != size.X || r.Bottom - r.Top != size.Y)
                    throw new Exception($"Expected {origin} {size}, got ({r.Left},{r.Top}) {r.Right-r.Left}x{r.Bottom-r.Top}");
            }
            if (!layer.Present(origin, size, pixels, () => !Win32.IsWindowVisible(layer.Handle)))
                throw new Exception("Layer visible before a complete first submission");
            Verify(); // A second paint can mask an incorrect first size.
            Application.DoEvents();
            Verify();
            var dpi = Win32.GetDpiForWindow(layer.Handle);
            if (dpi == 0) throw new Exception("Missing layer DPI");
            scales.Add(dpi);
            Console.WriteLine($"First frame {size.X}x{size.Y} at {dpi} DPI");
            origin.Offset(12, 8);
            layer.MoveAlong(origin.X, origin.Y);
            Verify();
            if (!layer.Present(origin, size, pixels, () => true, 128)) throw new Exception("Fade rejected");
            Verify();
            layer.Conceal();
            if (layer.Present(origin, size, pixels, () => false) || Win32.IsWindowVisible(layer.Handle))
                throw new Exception("Stale frame shown");

            // The cursor and full-client reading layers share Present.
            origin = display.Bounds.Location;
            foreach (var readingSize in new[] { new Point(15, 15), new Point(1280, 720), new Point(1600, 900), new Point(1920, 1080) })
            {
                if (readingSize.X > display.Bounds.Width || readingSize.Y > display.Bounds.Height) continue;
                size = readingSize;
                if (!layer.Present(origin, size, new byte[size.X * size.Y * 4])) throw new Exception("Reading layer rejected");
                Verify();
                layer.Conceal();
            }
        }
        if (scales.Count < 2) Console.WriteLine("Mixed DPI unavailable on these displays.");

        // Even with a single display, force a wrong size immediately after
        // the first upload, then revoke permission before or during the retry.
        foreach (int revokeAt in new[] { 3, 4 })
        {
            using var interrupted = new LayeredOverlay();
            int checks = 0;
            bool Current()
            {
                if (++checks == 2) interrupted.Size = new Size(233, 211);
                return checks < revokeAt;
            }
            if (interrupted.Present(new Point(20, 20), new Point(400, 108), new byte[400 * 108 * 4], Current) ||
                checks != revokeAt || Win32.IsWindowVisible(interrupted.Handle))
                throw new Exception($"A retry bypassed guard {revokeAt} after {checks} checks");
        }
    }
}
