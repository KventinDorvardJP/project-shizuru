// The default captures only the color fixture. The optional Japanese CS3 mode
// records private game-window frames for a bounded, clock-paired observation.
#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>
#include <dwmapi.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <cstdio>
#include <cwchar>
#include <vector>
#pragma comment(lib, "dwmapi.lib")

using namespace winrt;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;
using ::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess;

static int phase;
static COLORREF colorFor(int epoch) {
    return RGB(40 + 6 * epoch, 195 - 5 * epoch, 60 + 4 * epoch);
}

static long long qpc100ns() {
    LARGE_INTEGER count, freq;
    QueryPerformanceCounter(&count);
    QueryPerformanceFrequency(&freq);
    return count.QuadPart / freq.QuadPart * 10000000 +
        count.QuadPart % freq.QuadPart * 10000000 / freq.QuadPart;
}

static LRESULT CALLBACK paint(HWND window, UINT message, WPARAM w, LPARAM l) {
    if (message == WM_PAINT) {
        PAINTSTRUCT ps;
        auto dc = BeginPaint(window, &ps);
        RECT bounds;
        GetClientRect(window, &bounds);
        auto brush = CreateSolidBrush(colorFor(phase));
        FillRect(dc, &bounds, brush);
        DeleteObject(brush);
        EndPaint(window, &ps);
        return 0;
    }
    return DefWindowProcW(window, message, w, l);
}

struct Capture {
    com_ptr<ID3D11Device> d3d;
    com_ptr<ID3D11DeviceContext> context;
    Direct3D11CaptureFramePool pool{nullptr};
    GraphicsCaptureSession session{nullptr};
};

static Capture openCapture(HWND window) {
    auto factory = get_activation_factory<GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
    GraphicsCaptureItem item{ nullptr };
    check_hresult(factory->CreateForWindow(window, guid_of<GraphicsCaptureItem>(), put_abi(item)));
    Capture c;
    check_hresult(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr,
        D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, c.d3d.put(), nullptr, c.context.put()));
    com_ptr<IInspectable> inspectable;
    check_hresult(CreateDirect3D11DeviceFromDXGIDevice(c.d3d.as<IDXGIDevice>().get(), inspectable.put()));
    c.pool = Direct3D11CaptureFramePool::CreateFreeThreaded(inspectable.as<IDirect3DDevice>(),
        DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, item.Size());
    c.session = c.pool.CreateCaptureSession(item);
    c.session.IsCursorCaptureEnabled(false);
    return c;
}

static void measure(HWND window) {
    auto [d3d, context, pool, session] = openCapture(window);
    D3D11_TEXTURE2D_DESC desc{};
    desc.Width = desc.Height = desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
    desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    desc.Usage = D3D11_USAGE_STAGING;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    com_ptr<ID3D11Texture2D> pixel;
    check_hresult(d3d->CreateTexture2D(&desc, nullptr, pixel.put()));
    auto start = qpc100ns();
    session.StartCapture();
    int epoch = -1;
    // Intentionally let two old frames accumulate while the painted epoch advances.
    // Comparing an image's contents to event/receipt times tests both clock choices.
    for (auto now = qpc100ns(); now - start < 28000000; now = qpc100ns()) {
        MSG msg;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&msg);
        int next = static_cast<int>((now - start) / 1000000);
        if (next != epoch) {
            epoch = next;
            phase = epoch;
            InvalidateRect(window, nullptr, FALSE);
            UpdateWindow(window);
            std::printf("paint,%d,%lld\n", phase, qpc100ns() - start);
        }
        if (epoch >= 8 && epoch <= 9) { Sleep(2); continue; }
        auto frame = pool.TryGetNextFrame();
        if (!frame) { Sleep(2); continue; }
        auto receipt = qpc100ns() - start;
        auto stamp = frame.SystemRelativeTime().count() - start;
        auto size = frame.ContentSize();
        com_ptr<ID3D11Texture2D> surface;
        check_hresult(frame.Surface().as<IDirect3DDxgiInterfaceAccess>()->GetInterface(
            __uuidof(ID3D11Texture2D), surface.put_void()));
        const UINT x = size.Width / 2, y = size.Height / 2;
        D3D11_BOX box{x, y, 0, x + 1, y + 1, 1};
        context->CopySubresourceRegion(pixel.get(), 0, 0, 0, 0, surface.get(), 0, &box);
        D3D11_MAPPED_SUBRESOURCE mapped{};
        check_hresult(context->Map(pixel.get(), 0, D3D11_MAP_READ, 0, &mapped));
        const auto bgra = static_cast<unsigned char*>(mapped.pData);
        int observed = -1;
        for (int i = 0; i < 28; ++i) {
            if (RGB(bgra[2], bgra[1], bgra[0]) == colorFor(i)) observed = i;
        }
        context->Unmap(pixel.get(), 0);
        std::printf("frame,%d,%lld,%lld,%d,%d\n", observed, stamp, receipt, size.Width, size.Height);
    }
    session.Close();
    pool.Close();
}

static bool gameWindow(HWND hwnd, DWORD pid) {
    DWORD owner = 0;
    GetWindowThreadProcessId(hwnd, &owner);
    if (!pid || owner != pid || !IsWindowVisible(hwnd) || IsIconic(hwnd)) return false;
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!process) return false;
    wchar_t path[MAX_PATH];
    DWORD size = MAX_PATH;
    bool ok = QueryFullProcessImageNameW(process, 0, path, &size);
    CloseHandle(process);
    const auto basename = ok ? wcsrchr(path, L'\\') : nullptr;
    return basename && _wcsicmp(basename+1, L"ed8_3_PC_JP.exe") == 0;
}

static void gameFrames(HWND window, DWORD pid, long long target) {
    if (!gameWindow(window, pid) || target < qpc100ns() || target - qpc100ns() > 50000000) {
        throw hresult_invalid_argument();
    }
    auto [d3d, context, pool, session] = openCapture(window);
    const long long offsets[] = {-300000, 200000, 600000};
    unsigned index = 0;
    session.StartCapture();
    while (index < 3 && qpc100ns() < target + 3500000) {
        auto frame = pool.TryGetNextFrame();
        if (!frame) { Sleep(1); continue; }
        const auto stamp = frame.SystemRelativeTime().count();
        if (stamp < target + offsets[index]) continue;
        if (!gameWindow(window, pid)) break;
        RECT client{}, bounds{};
        POINT origin{};
        check_bool(GetClientRect(window, &client));
        check_bool(ClientToScreen(window, &origin));
        check_hresult(DwmGetWindowAttribute(window, DWMWA_EXTENDED_FRAME_BOUNDS, &bounds, sizeof(bounds)));
        com_ptr<ID3D11Texture2D> surface;
        check_hresult(frame.Surface().as<IDirect3DDxgiInterfaceAccess>()->GetInterface(
            __uuidof(ID3D11Texture2D), surface.put_void()));
        D3D11_TEXTURE2D_DESC desc{};
        surface->GetDesc(&desc);
        const auto size = frame.ContentSize();
        if (size.Width <= 0 || size.Height <= 0 || size.Width > 4096 || size.Height > 4096 ||
            desc.Width != size.Width || desc.Height != size.Height ||
            desc.Format != DXGI_FORMAT_B8G8R8A8_UNORM) throw hresult_invalid_argument();
        desc.Usage = D3D11_USAGE_STAGING;
        desc.BindFlags = desc.MiscFlags = 0;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        com_ptr<ID3D11Texture2D> staging;
        check_hresult(d3d->CreateTexture2D(&desc, nullptr, staging.put()));
        context->CopyResource(staging.get(), surface.get());
        D3D11_MAPPED_SUBRESOURCE mapped{};
        check_hresult(context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &mapped));
        const size_t stride = size.Width * 4;
        std::vector<unsigned char> pixels(stride * size.Height);
        for (int y = 0; y < size.Height; ++y) {
            memcpy(pixels.data() + y * stride, static_cast<unsigned char*>(mapped.pData) + y * mapped.RowPitch, stride);
        }
        context->Unmap(staging.get(), 0);
        char name[128];
        sprintf_s(name, ".local/i10-window-%lld-%u.bgra", target, index);
        auto file = CreateFileA(name, GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) throw_last_error();
        DWORD written = 0;
        bool ok = WriteFile(file, pixels.data(), static_cast<DWORD>(pixels.size()), &written, nullptr);
        CloseHandle(file);
        if (!ok || written != pixels.size()) throw hresult_error(E_FAIL);
        std::printf("game,%u,%lld,%d,%d,%ld,%ld,%ld,%ld,%ld,%ld,%ld,%ld,%u,%d\n", index, stamp,
            size.Width, size.Height, origin.x, origin.y, client.right, client.bottom,
            bounds.left, bounds.top, bounds.right, bounds.bottom, GetDpiForWindow(window), GetForegroundWindow()==window);
        ++index;
    }
    session.Close();
    pool.Close();
}

int wmain(int argc, wchar_t** argv) {
    try {
        init_apartment(apartment_type::multi_threaded);
        if (!GraphicsCaptureSession::IsSupported()) { std::puts("capture unsupported"); return 1; }
        SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        if (argc == 5 && wcscmp(argv[1], L"cs3") == 0) {
            gameFrames(reinterpret_cast<HWND>(_wcstoui64(argv[3], nullptr, 10)),
                wcstoul(argv[2], nullptr, 10), _wcstoi64(argv[4], nullptr, 10));
            return 0;
        }
        if (argc != 1) return 2;
        WNDCLASSW wc{};
        wc.lpfnWndProc = paint;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.lpszClassName = L"ShizuruPrivateClockFixture";
        check_bool(RegisterClassW(&wc));
        HWND window = CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, wc.lpszClassName,
            L"Shizuru timing fixture", WS_POPUP | WS_DISABLED, 10, 10, 96, 48,
            nullptr, nullptr, wc.hInstance, nullptr);
        check_bool(window != nullptr);
        check_bool(SetWindowPos(window, HWND_BOTTOM, 0, 0, 0, 0,
            SWP_SHOWWINDOW | SWP_NOACTIVATE | SWP_NOMOVE | SWP_NOSIZE));
        measure(window);
        DestroyWindow(window);
    } catch (const hresult_error& error) {
        std::fprintf(stderr, "capture HRESULT 0x%08x\n", static_cast<unsigned>(error.code().value));
        return 1;
    }
}
