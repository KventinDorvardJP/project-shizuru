using System.ComponentModel;
using System.Runtime.InteropServices;

// Adapted from Rewrite Reader native/LayeredOverlay.cs with owner permission.
internal sealed class LayeredOverlay : Form
{
    private const int Layered = 0x80000;
    private const int Transparent = 0x20;
    private const int ToolWindow = 0x80;
    private const int AppWindow = 0x40000;
    private const int NoActivate = 0x08000000;
    private const int Popup = unchecked((int)0x80000000);
    private const uint KeepPositionAndSize = 0x0001 | 0x0002;
    private const uint ShowWithoutFocus = 0x0010 | 0x0040 | 0x0200;
    private static readonly IntPtr Topmost = new(-1);
    private bool showing;
    public bool Showing => showing;
    [DefaultValue(null)]
    public LayeredOverlay? PlaceBelow { get; set; }

    public LayeredOverlay()
    {
        Text = "Shizuru diagnostic overlay";
        FormBorderStyle = FormBorderStyle.None;
    }

    protected override bool ShowWithoutActivation => true;

    protected override CreateParams CreateParams
    {
        get
        {
            var parameters = base.CreateParams;
            parameters.Style |= Popup;
            parameters.ExStyle = (parameters.ExStyle & ~AppWindow) | Layered | Transparent | ToolWindow | NoActivate;
            return parameters;
        }
    }

    public void Conceal()
    {
        if (!showing) return;
        ShowWindow(Handle, 0);
        showing = false;
    }

    public void MoveAlong(int x, int y)
    {
        if (showing && !SetWindowPos(Handle, IntPtr.Zero, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010))
            throw new Win32Exception();
    }

    public void Raise()
    {
        if (showing && !SetWindowPos(Handle, Topmost, 0, 0, 0, 0, KeepPositionAndSize | 0x0010))
            throw new Win32Exception();
    }

    public bool Present(Point origin, Point size, byte[] pixels, Func<bool>? current = null, byte opacity = 255)
    {
        var header = new BitmapHeader
        {
            Size = (uint)Marshal.SizeOf<BitmapHeader>(), Width = size.X, Height = -size.Y,
            Planes = 1, BitsPerPixel = 32,
        };
        IntPtr bitmap = CreateDIBSection(IntPtr.Zero, ref header, 0, out IntPtr bits, IntPtr.Zero, 0);
        if (bitmap == IntPtr.Zero) throw new Win32Exception();
        IntPtr dc = CreateCompatibleDC(IntPtr.Zero);
        if (dc == IntPtr.Zero)
        {
            DeleteObject(bitmap);
            throw new Win32Exception();
        }
        IntPtr old = SelectObject(dc, bitmap);
        try
        {
            Marshal.Copy(pixels, 0, bits, pixels.Length);
            var source = new Point();
            var blend = new Blend { ConstantAlpha = opacity, AlphaFormat = 1 };
            var handle = Handle;
            bool Upload()
            {
                if (current is not null && !current()) return false;
                if (!UpdateLayeredWindow(handle, IntPtr.Zero, ref origin, ref size, dc, ref source, 0, ref blend, 2))
                    throw new Win32Exception();
                return current is null || current();
            }
            if (!Upload()) return false;
            // Moving a hidden WinForms HWND across DPI boundaries can leave
            // its previous size in force despite a successful upload. Retry
            // once at the destination while still hidden, before first show.
            bool Fits() => Win32.GetClientRect(handle, out var r) && r.Right == size.X && r.Bottom == size.Y;
            if (!showing && !Fits() && (!Upload() || !Fits())) return false;
            // Joining the topmost group behind its last member can leave
            // this HWND non-topmost. Join while hidden, then show directly
            // behind the upper layer without flashing in front of it.
            if (!showing && PlaceBelow is { Showing: true })
            {
                if (!SetWindowPos(handle, Topmost, 0, 0, 0, 0, KeepPositionAndSize | 0x0010))
                    throw new Win32Exception();
                if (current is not null && !current()) return false;
            }
            var insertAfter = PlaceBelow is { Showing: true } upper ? upper.Handle : Topmost;
            if ((!showing || opacity == 255) &&
                !SetWindowPos(handle, insertAfter, 0, 0, 0, 0, KeepPositionAndSize | ShowWithoutFocus))
                throw new Win32Exception();
            showing = true;
            return true;
        }
        finally
        {
            SelectObject(dc, old);
            DeleteDC(dc);
            DeleteObject(bitmap);
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct BitmapHeader
    {
        public uint Size;
        public int Width, Height;
        public ushort Planes, BitsPerPixel;
        public uint Compression, ImageSize;
        public int XPixelsPerMeter, YPixelsPerMeter;
        public uint ColorsUsed, ColorsImportant;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Blend { public byte Operation, Flags, ConstantAlpha, AlphaFormat; }

    [DllImport("user32.dll")] private static extern bool ShowWindow(IntPtr window, int command);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool SetWindowPos(IntPtr window, IntPtr insertAfter, int x, int y, int width, int height, uint flags);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool UpdateLayeredWindow(IntPtr window, IntPtr destination, ref Point origin,
        ref Point size, IntPtr source, ref Point offset, uint colorKey, ref Blend blend, uint flags);
    [DllImport("gdi32.dll", SetLastError = true)]
    private static extern IntPtr CreateDIBSection(IntPtr dc, ref BitmapHeader header, uint usage,
        out IntPtr pixels, IntPtr section, uint offset);
    [DllImport("gdi32.dll", SetLastError = true)] private static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] private static extern IntPtr SelectObject(IntPtr dc, IntPtr handle);
    [DllImport("gdi32.dll")] private static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] private static extern bool DeleteObject(IntPtr handle);
}
