// Establish local deadlines before reading any bitmap. Either clock can
// expire the card while the Electron renderer or its frame pipe is stalled.
internal readonly struct MusicDeadline(long wall)
{
    public long Wall { get; } = wall;
    private readonly long tick = Environment.TickCount64 +
        Math.Min(5000, Math.Max(0, wall) - DateTimeOffset.UtcNow.ToUnixTimeMilliseconds());

    public long Remaining => Math.Min(Wall - DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),
        tick - Environment.TickCount64);
}

internal sealed partial class Tracker
{
    private sealed record MusicFrame(int Epoch, int Token, int Top, int Width, int Height,
        MusicDeadline Limit, MusicDeadline Evidence, byte[] Pixels)
    {
        public bool Fresh => Limit.Remaining > 0 && Evidence.Remaining > 0;
        public Point Origin(Snapshot view) => new(view.X + (view.Width == 1280 ? 12 : 18), view.Y + Top);
    }

    private LayeredOverlay? musicWindow;
    private MusicFrame? musicFrame;
    private byte musicOpacity;

    // Rewrite+ measures the space between the English panel and Japanese
    // dialogue. Sen3 keeps the original upper-third placement constraint.
    private bool MusicFits(Snapshot view, int top, int height) =>
        top >= 0 && top <= (Rewrite ? view.Height : view.Height / 3) - height;

    public void ClearMusic()
    {
        musicFrame = null;
        musicOpacity = 0;
        musicWindow?.Conceal();
    }

    public void SetMusic(int identity, int token, int top, int width, int height,
        MusicDeadline limit, MusicDeadline evidence, byte[] pixels)
    {
        var view = Refresh();
        // Refresh has already verified the logical client and DPI for the
        // scaled Rewrite+ viewport. The bitmap and offset are physical.
        if (identity != epoch || view.State is not ("windowed" or "fullscreen-window") ||
            !IsSupportedSize(view.Width, view.Height) ||
            (width, height) != (view.Width == 1280 ? (400, 108) : (496, 128)) ||
            !MusicFits(view, top, height)) return;
        ClearMusic();
        musicFrame = new(identity, token, top, width, height, limit, evidence, pixels);
        UpdateMusic(view);
    }

    public void RenewMusic(int identity, int token, int top, MusicDeadline evidence)
    {
        var view = Refresh();
        if (musicFrame is not { } frame || frame.Token != token || frame.Epoch != identity) return;
        if (!frame.Fresh || evidence.Remaining <= 0 || !MusicFits(view, top, frame.Height))
        {
            ClearMusic();
            return;
        }
        // Moving around a subtitle cannot extend a deadline, restart a fade
        // or cause a redraw of either the card or the subtitle.
        musicFrame = frame with { Top = top, Evidence = evidence.Wall == frame.Evidence.Wall ? frame.Evidence : evidence };
        if (top != frame.Top) MoveMusic(view);
        UpdateMusic(view);
    }

    private void MoveMusic(Snapshot view)
    {
        if (musicFrame is not { } frame || musicWindow is null) return;
        var origin = frame.Origin(view);
        try { musicWindow.MoveAlong(origin.X, origin.Y); }
        catch (Exception error) { MusicFailed(error); }
    }

    private void MusicFailed(Exception error)
    {
        ClearMusic();
        Console.Error.WriteLine($"OST card suppressed ({error.GetType().Name}).");
    }

    private void UpdateMusic(Snapshot view)
    {
        if (musicFrame is not { } frame) return;
        bool Current() => epoch == frame.Epoch && frame.Fresh && target == Win32.GetForegroundWindow() &&
            !lookupShowing && (!(ocrInput || lookupGate != 0) || !KeyDown(0x10));
        if (!Current())
        {
            ClearMusic();
            return;
        }
        // Fade only at the end of the notification. Evidence loss and focus
        // transitions are immediate, even during an in-flight fade.
        var opacity = (byte)Math.Clamp(frame.Limit.Remaining * 255 / 250, 1, 255);
        if (opacity == musicOpacity) return;
        try
        {
            musicWindow ??= new LayeredOverlay();
            bool CanShow() => Current() && Win32.IsWindowVisible(target) &&
                !Win32.IsIconic(target) && MeasureClient(target) == view;
            if (!musicWindow.Present(frame.Origin(view), new Point(frame.Width, frame.Height),
                frame.Pixels, CanShow, opacity) || !CanShow())
            {
                ClearMusic();
                return;
            }
            musicOpacity = opacity;
        }
        catch (Exception error) { MusicFailed(error); }
    }
}
