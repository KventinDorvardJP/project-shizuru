using System.ComponentModel;
using System.Diagnostics;

// The click-through marker and permit follow the same physical cursor. The game
// keeps ownership of its input, cursor visibility and clipping rectangle.
internal sealed class MouseLookup : IDisposable
{
    private const int Radius = 7;
    private const int Size = Radius * 2 + 1;
    private static readonly byte[] Cross = MakeCross();
    private readonly EventWaitHandle permit;
    private readonly LayeredOverlay marker;
    private Point? lastLocal;
    private bool shown;
    public bool Active { get; private set; }
    public int Samples { get; private set; }
    public int Moves { get; private set; }
    public long SampleTicks { get; private set; }

    public MouseLookup(Guid session)
    {
        permit = new EventWaitHandle(false, EventResetMode.ManualReset, $@"Local\ShizuruMouse-{session:D}",
            out bool created);
        try
        {
            if (!created) throw new InvalidOperationException("The mouse permit name is already in use.");
            marker = new LayeredOverlay { Text = "Shizuru lookup cursor" };
        }
        catch
        {
            permit.Dispose();
            throw;
        }
    }

    public Point? Sample(Point origin, int width, int height)
    {
        long started = Stopwatch.GetTimestamp();
        try
        {
            Samples++;
            if (!Win32.GetCursorPos(out var screen)) throw new Win32Exception();
            Point local = new(screen.X - origin.X, screen.Y - origin.Y);
            if (local == lastLocal) return null;
            Point markerOrigin = new(screen.X - Radius, screen.Y - Radius);
            bool inside = local.X >= 0 && local.X < width && local.Y >= 0 && local.Y < height;
            if (!inside) marker.Conceal();
            else if (shown) marker.MoveAlong(markerOrigin.X, markerOrigin.Y);
            else marker.Present(markerOrigin, new Point(Size, Size), Cross);
            shown = inside;
            lastLocal = local;
            Moves++;
            if (!Active)
            {
                if (!permit.Set()) throw new InvalidOperationException("Cannot grant the mouse permit.");
                Active = true;
            }
            return local;
        }
        finally
        {
            SampleTicks += Stopwatch.GetTimestamp() - started;
        }
    }

    public void Raise() => marker.Raise();

    public void Revoke()
    {
        if (!Active) return;
        if (!permit.Reset()) throw new InvalidOperationException("Cannot reset the mouse permit.");
        Active = false;
        lastLocal = null;
        marker.Conceal();
        shown = false;
    }

    public void Dispose()
    {
        try { Revoke(); }
        finally
        {
            permit.Dispose();
            marker.Dispose();
        }
    }

    private static byte[] MakeCross()
    {
        var pixels = new byte[Size * Size * 4];
        for (int y = 0; y < Size; y++)
        for (int x = 0; x < Size; x++)
        {
            int dx = Math.Abs(x - Radius), dy = Math.Abs(y - Radius);
            if (dx > 1 && dy > 1) continue;
            int offset = (y * Size + x) * 4;
            if (dx == 0 || dy == 0) Array.Fill(pixels, (byte)255, offset, 3);
            pixels[offset + 3] = 255;
        }
        return pixels;
    }
}
