using System.ComponentModel;
using System.Runtime.InteropServices;

internal readonly record struct PopupFrame(int Request, Rectangle Popup);

// Rewrite Reader native/Program.cs and native/PopupWheel.cs (owner-authorized).
// All state belongs to the presenter thread, including the low-level mouse callback.
internal sealed class PopupWheel(Func<Point?> wheelOrigin, bool clientWide)
{
    private int lastRequest;

    public void ResetSelection()
    {
        HidePopup();
        lastRequest = 0;
    }

    public bool Accepts(PopupFrame frame, bool lookup, int width, int height)
    {
        var box = frame.Popup;
        if (!lookup) return frame.Request == 0 && box.IsEmpty;
        return frame.Request > 0 && frame.Request >= lastRequest &&
            (box.IsEmpty || (box.X >= 0 && box.Y >= 0 && box.Width > 0 && box.Height > 0 &&
                box.X <= width - box.Width && box.Y <= height - box.Height));
    }

    private Rectangle wheelArea;
    private byte[]? bitmap;
    private int stride;
    private int pending;
    private IntPtr hook;
    private Win32.MouseCallback? callback;
    private bool unavailable;
    public int PopupRequest => bitmap is null ? 0 : lastRequest;

    // Only called after UpdateLayeredWindow and SetWindowPos succeeded.
    public void Show(PopupFrame frame, byte[] pixels, int width, int height)
    {
        if (frame.Request != lastRequest) pending = 0;
        lastRequest = frame.Request;
        if (frame.Popup.IsEmpty || (clientWide && !HasPopupPixels(frame.Popup, pixels, width)))
        {
            HidePopup();
            return;
        }
        wheelArea = clientWide ? new Rectangle(0, 0, width, height) : frame.Popup;
        bitmap = pixels;
        stride = width * 4;
        if (hook != IntPtr.Zero || unavailable) return;
        callback = OnMouse;
        hook = Win32.HookMouse(callback);
        if (hook == IntPtr.Zero)
        {
            unavailable = true;
            Console.Error.WriteLine($"Popup wheel unavailable ({new Win32Exception().Message}).");
        }
    }

    // CS3 can scroll over transparent space. Confirm the entry itself has
    // painted pixels before granting the full client, outside the hook.
    private static bool HasPopupPixels(Rectangle box, byte[] pixels, int width)
    {
        for (int y = box.Top; y < box.Bottom; y++)
        for (int x = box.Left; x < box.Right; x++)
            if (pixels[(y * width + x) * 4 + 3] != 0) return true;
        return false;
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
        if (code == 0 && message == 0x020A /* WM_MOUSEWHEEL */ && bitmap is not null &&
            wheelOrigin() is Point origin)
        {
            var mouse = Marshal.PtrToStructure<MouseEvent>(data);
            int x = mouse.Position.X - origin.X, y = mouse.Position.Y - origin.Y;
            int delta = unchecked((short)(mouse.Data >> 16));
            if (delta != 0 && wheelArea.Contains(x, y) && (clientWide || bitmap[y * stride + x * 4 + 3] != 0))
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
        return delta;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct MouseEvent
    {
        public Point Position;
        public uint Data, Flags, Time;
        public UIntPtr ExtraInfo;
    }
}
