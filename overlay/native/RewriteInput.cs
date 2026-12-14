using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;

internal readonly record struct RewriteFrame(int Request, Rectangle Popup);

// Rewrite Reader native/Program.cs and native/PopupWheel.cs (owner-authorized).
// All state belongs to the presenter thread, including the low-level mouse callback.
internal sealed class RewriteInput(Func<Point?> wheelOrigin)
{
    private long expires;
    private long deadline;
    private Point? pointer;
    private int lastRequest;
    public int LastGate { get; private set; }
    public bool Enabled { get; private set; }
    public bool Fresh => Stopwatch.GetTimestamp() < deadline && DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() < expires;

    public bool Renew(int gate, bool enabled, long until)
    {
        // Check the old deadline here too. A queued renewal can run before the
        // next timer tick, but can never re-open a revoked or expired gate.
        if (gate == LastGate)
        {
            if (!Fresh || enabled != Enabled || until < expires) return false;
            if (until == expires) return true;
        }
        LastGate = gate;
        Enabled = enabled;
        long now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        if (until <= now) return false;
        expires = until;
        // Cap local lifetime to the same 300 ms as the native-map host, even
        // if the system clock moves backwards after the map was sent.
        deadline = Stopwatch.GetTimestamp() + Math.Min(300, until - now) * Stopwatch.Frequency / 1000;
        return true;
    }

    public void Retire() => deadline = 0;

    public void ResetSelection()
    {
        lastRequest = 0;
        ResetPointer();
    }

    public void ResetPointer() => pointer = null;

    public Point? Sample(Point local)
    {
        if (pointer == local) return null;
        return pointer = local;
    }

    public bool Accepts(RewriteFrame frame, bool lookup, int width, int height)
    {
        if (!Fresh) return false;
        var box = frame.Popup;
        if (!lookup) return frame.Request == 0 && box.IsEmpty;
        return Enabled && frame.Request > 0 && frame.Request >= lastRequest &&
            (box.IsEmpty || (box.X >= 0 && box.Y >= 0 && box.Width > 0 && box.Height > 0 &&
                box.X <= width - box.Width && box.Y <= height - box.Height));
    }

    private Rectangle popup;
    private byte[]? bitmap;
    private int stride;
    private int pending;
    private IntPtr hook;
    private Win32.MouseCallback? callback;
    private bool unavailable;
    public int PopupRequest => bitmap is null ? 0 : lastRequest;

    // Only called after UpdateLayeredWindow and SetWindowPos succeeded.
    public void Show(RewriteFrame frame, byte[] pixels, int width)
    {
        if (frame.Request != lastRequest) pending = 0;
        lastRequest = frame.Request;
        if (frame.Popup.IsEmpty)
        {
            HidePopup();
            return;
        }
        popup = frame.Popup;
        bitmap = pixels;
        stride = width * 4;
        if (hook != IntPtr.Zero || unavailable) return;
        callback = OnMouse;
        hook = Win32.HookMouse(callback);
        if (hook == IntPtr.Zero)
        {
            unavailable = true;
            Console.Error.WriteLine($"Popup wheel unavailable ({new Win32Exception().Message}). Use Up/Down to scroll.");
        }
    }

    public void HidePopup()
    {
        bitmap = null;
        pending = 0;
        if (hook != IntPtr.Zero && Win32.UnhookWindowsHookEx(hook))
        {
            hook = IntPtr.Zero;
            callback = null;
        }
    }

    private IntPtr OnMouse(int code, UIntPtr message, IntPtr data)
    {
        if (code == 0 && message == 0x020A /* WM_MOUSEWHEEL */ && bitmap is not null && Fresh &&
            wheelOrigin() is Point origin)
        {
            var mouse = Marshal.PtrToStructure<MouseEvent>(data);
            int x = mouse.Position.X - origin.X, y = mouse.Position.Y - origin.Y;
            int delta = unchecked((short)(mouse.Data >> 16));
            if (delta != 0 && popup.Contains(x, y) && bitmap[y * stride + x * 4 + 3] != 0)
            {
                // Drain on the input timer. Never touch the pipe in the hook.
                pending += delta;
                return new IntPtr(1);
            }
        }
        return Win32.CallNextHookEx(hook, code, message, data);
    }

    public int TakeWheel()
    {
        int delta = pending;
        pending = 0;
        return Fresh ? delta : 0;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct MouseEvent
    {
        public Point Position;
        public uint Data, Flags, Time;
        public UIntPtr ExtraInfo;
    }
}
