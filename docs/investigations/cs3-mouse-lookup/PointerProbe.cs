using System.Runtime.InteropServices;
using System.Text.Json;

// Compiled only into the private presenter. Owns the marker and its short-lived permit.
internal sealed partial class Tracker
{
    [DllImport("user32.dll")] private static extern bool GetCursorPos(out Point position);
    private readonly LayeredOverlay marker = new();
    private EventWaitHandle? permit;
    private Point? lastPoint;
    private static readonly byte[] Cross = MakeCross();

    private static byte[] MakeCross()
    {
        var pixels = new byte[15 * 15 * 4];
        for (int y = 0; y < 15; y++)
        for (int x = 0; x < 15; x++)
        {
            int dx = Math.Abs(x - 7), dy = Math.Abs(y - 7);
            if (dx > 1 && dy > 1) continue;
            int offset = (y * 15 + x) * 4;
            if (dx == 0 || dy == 0) Array.Fill(pixels, (byte)255, offset, 3);
            pixels[offset + 3] = 255;
        }
        return pixels;
    }

    private void StopPointer()
    {
        permit?.Reset();
        permit?.Dispose();
        permit = null;
        if (lastPoint.HasValue && marker.IsHandleCreated && !marker.IsDisposed) marker.Conceal();
        lastPoint = null;
    }

    private void PollPointer(bool held)
    {
        if (!held || lookupGate == 0 || last is not { State: "fullscreen-window", Width: 1920, Height: 1080 } view ||
            !GetCursorPos(out var position) || Win32.GetForegroundWindow() != target)
        {
            StopPointer();
            return;
        }
        var name = Environment.GetEnvironmentVariable("SHIZURU_MOUSE_STUDY")
            ?? throw new InvalidOperationException("Missing research session");
        if (permit is null)
        {
            permit = new EventWaitHandle(false, EventResetMode.ManualReset, name);
            permit.Set();
        }
        if (position == lastPoint) return;
        bool initial = !lastPoint.HasValue;
        lastPoint = position;
        int x = position.X - view.X, y = position.Y - view.Y;
        if (x >= 0 && y >= 0 && x < view.Width && y < view.Height)
            marker.Present(new Point(position.X - 7, position.Y - 7), new Point(15, 15), Cross);
        else marker.Conceal();
        Console.WriteLine(JsonSerializer.Serialize(new {
            lookupInput = lookupGate, shift = true, keys = Array.Empty<string>(), pointer = new[] { x, y }, initial
        }));
    }
}
