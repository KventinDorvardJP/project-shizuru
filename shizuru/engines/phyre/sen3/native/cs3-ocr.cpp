// Windows Graphics Capture and Windows OCR adapted from the issue #10 probes.
#include <windows.h>
#include <d3d11.h>
#include <dwmapi.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Data.Json.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Media.Ocr.h>
#include <winrt/Windows.Storage.Streams.h>
#include <fcntl.h>
#include <io.h>
#include <algorithm>
#include <cstdio>
#include <vector>

using namespace winrt;
using namespace winrt::Windows::Data::Json;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;
using namespace winrt::Windows::Graphics::Imaging;
using namespace winrt::Windows::Media::Ocr;
using ::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess;

static int64_t qpc100ns() {
    LARGE_INTEGER count{}, frequency{};
    check_bool(QueryPerformanceCounter(&count));
    check_bool(QueryPerformanceFrequency(&frequency));
    return count.QuadPart / frequency.QuadPart * 10000000 +
        count.QuadPart % frequency.QuadPart * 10000000 / frequency.QuadPart;
}

struct View {
    RECT frame{};
    POINT client{};
};

static View measure(HWND window, DWORD pid, int width, int height, UINT dpi, bool fullscreenWindow) {
    DWORD owner = 0;
    GetWindowThreadProcessId(window, &owner);
    RECT client{};
    View view;
    if (!pid || owner != pid || GetForegroundWindow() != window || IsIconic(window) || !IsWindowVisible(window) ||
        GetDpiForWindow(window) != dpi || !GetClientRect(window, &client) ||
        client.right != width || client.bottom != height) throw hresult_error(E_ABORT);
    check_bool(ClientToScreen(window, &view.client));
    const bool framed = (GetWindowLongW(window, GWL_STYLE) & WS_CAPTION) == WS_CAPTION;
    if (framed == fullscreenWindow) throw hresult_error(E_ABORT);
    RECT desktop{view.client.x, view.client.y, view.client.x + width, view.client.y + height};
    MONITORINFO monitor{sizeof(MONITORINFO)};
    RECT visible{};
    if (!GetMonitorInfoW(MonitorFromRect(&desktop, MONITOR_DEFAULTTONULL), &monitor) ||
        !IntersectRect(&visible, &desktop, &monitor.rcMonitor) || !EqualRect(&desktop, &visible) ||
        (fullscreenWindow && !EqualRect(&desktop, &monitor.rcMonitor))) throw hresult_error(E_ABORT);
    check_hresult(DwmGetWindowAttribute(window, DWMWA_EXTENDED_FRAME_BOUNDS, &view.frame, sizeof(view.frame)));
    return view;
}

static std::vector<uint8_t> capture(HWND window, DWORD pid, int width, int height, UINT dpi,
                                    bool fullscreenWindow, JsonObject output) {
    const auto before = measure(window, pid, width, height, dpi, fullscreenWindow);
    auto factory = get_activation_factory<GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
    GraphicsCaptureItem item{nullptr};
    check_hresult(factory->CreateForWindow(window, guid_of<GraphicsCaptureItem>(), put_abi(item)));
    auto size = item.Size();
    const auto left = before.client.x - before.frame.left;
    const auto top = before.client.y - before.frame.top;
    if (size.Width != before.frame.right - before.frame.left || size.Height != before.frame.bottom - before.frame.top ||
        left < 0 || top < 0 || left + width > size.Width || top + height > size.Height) throw hresult_invalid_argument();

    com_ptr<ID3D11Device> d3d;
    com_ptr<ID3D11DeviceContext> context;
    check_hresult(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
        nullptr, 0, D3D11_SDK_VERSION, d3d.put(), nullptr, context.put()));
    com_ptr<IInspectable> device;
    check_hresult(CreateDirect3D11DeviceFromDXGIDevice(d3d.as<IDXGIDevice>().get(), device.put()));
    auto pool = Direct3D11CaptureFramePool::CreateFreeThreaded(device.as<IDirect3DDevice>(),
        DirectXPixelFormat::B8G8R8A8UIntNormalized, 2, size);
    auto session = pool.CreateCaptureSession(item);
    session.IsCursorCaptureEnabled(false);
    const auto started = qpc100ns();
    session.StartCapture();
    Direct3D11CaptureFrame frame{nullptr};
    while (qpc100ns() - started < 5000000) {
        frame = pool.TryGetNextFrame();
        if (frame && frame.SystemRelativeTime().count() >= started) break;
        frame = nullptr;
        Sleep(2);
    }
    const auto dequeued = qpc100ns();
    if (!frame) throw hresult_error(HRESULT_FROM_WIN32(WAIT_TIMEOUT));
    const auto stamp = frame.SystemRelativeTime().count();
    com_ptr<ID3D11Texture2D> surface;
    check_hresult(frame.Surface().as<IDirect3DDxgiInterfaceAccess>()->GetInterface(
        __uuidof(ID3D11Texture2D), surface.put_void()));
    D3D11_TEXTURE2D_DESC desc{};
    surface->GetDesc(&desc);
    const auto content = frame.ContentSize();
    if (content.Width != size.Width || content.Height != size.Height ||
        desc.Width != size.Width || desc.Height != size.Height || desc.Format != DXGI_FORMAT_B8G8R8A8_UNORM)
        throw hresult_invalid_argument();
    desc.Width = width;
    desc.Height = height;
    desc.Usage = D3D11_USAGE_STAGING;
    desc.BindFlags = desc.MiscFlags = 0;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    com_ptr<ID3D11Texture2D> staging;
    check_hresult(d3d->CreateTexture2D(&desc, nullptr, staging.put()));
    D3D11_BOX crop{UINT(left), UINT(top), 0, UINT(left + width), UINT(top + height), 1};
    context->CopySubresourceRegion(staging.get(), 0, 0, 0, 0, surface.get(), 0, &crop);
    std::vector<uint8_t> pixels(size_t(width) * height * 4);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    check_hresult(context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &mapped));
    for (int row = 0; row < height; ++row)
        memcpy(pixels.data() + size_t(row) * width * 4, static_cast<uint8_t*>(mapped.pData) + size_t(row) * mapped.RowPitch,
            size_t(width) * 4);
    context->Unmap(staging.get(), 0);
    const auto after = measure(window, pid, width, height, dpi, fullscreenWindow);
    if (!EqualRect(&before.frame, &after.frame) || before.client.x != after.client.x || before.client.y != after.client.y)
        throw hresult_error(E_ABORT);
    frame.Close();
    session.Close();
    pool.Close();

    output.Insert(L"compositor_ns", JsonValue::CreateStringValue(to_hstring(stamp * 100)));
    output.Insert(L"dequeued_ns", JsonValue::CreateStringValue(to_hstring(dequeued * 100)));
    output.Insert(L"readback_ms", JsonValue::CreateNumberValue((qpc100ns() - dequeued) / 10000.0));
    const auto numbers = [](std::initializer_list<int> values) {
        JsonArray array;
        for (auto value : values) array.Append(JsonValue::CreateNumberValue(value));
        return array;
    };
    output.Insert(L"window_size", numbers({size.Width, size.Height}));
    output.Insert(L"frame_bounds", numbers({int(before.frame.left), int(before.frame.top), int(before.frame.right), int(before.frame.bottom)}));
    output.Insert(L"client_crop", numbers({int(left), int(top), width, height}));
    output.Insert(L"client_origin", numbers({int(before.client.x), int(before.client.y)}));
    output.Insert(L"dpi", JsonValue::CreateNumberValue(dpi));
    return pixels;
}

static OcrEngine japanese_engine() {
    return OcrEngine::TryCreateFromLanguage(winrt::Windows::Globalization::Language(L"ja-JP"));
}

static void recognize(const OcrEngine& engine, const std::vector<uint8_t>& pixels, int width, int height, JsonObject output) {
    if (!engine) {
        output.Insert(L"error", JsonValue::CreateStringValue(L"japanese-ocr-unavailable"));
        return;
    }
    if (unsigned(std::max(width, height)) > OcrEngine::MaxImageDimension()) throw hresult_invalid_argument();
    winrt::Windows::Storage::Streams::DataWriter writer;
    writer.WriteBytes(pixels);
    const auto bitmap = SoftwareBitmap::CreateCopyFromBuffer(writer.DetachBuffer(), BitmapPixelFormat::Bgra8,
        width, height, BitmapAlphaMode::Ignore);
    const auto started = qpc100ns();
    const auto result = engine.RecognizeAsync(bitmap).get();
    output.Insert(L"recognition_ms", JsonValue::CreateNumberValue((qpc100ns() - started) / 10000.0));
    JsonArray lines;
    for (const auto line : result.Lines()) {
        JsonArray words;
        for (const auto word : line.Words()) {
            JsonArray item;
            item.Append(JsonValue::CreateStringValue(word.Text()));
            const auto rect = word.BoundingRect();
            for (float value : {rect.X, rect.Y, rect.Width, rect.Height}) item.Append(JsonValue::CreateNumberValue(value));
            words.Append(item);
        }
        lines.Append(words);
    }
    output.Insert(L"lines", lines);
    const auto angle = result.TextAngle();
    output.Insert(L"angle", angle ? JsonValue::CreateNumberValue(angle.Value()) : JsonValue::CreateNullValue());
}

static bool write_result(JsonObject output) {
    const auto json = to_string(output.Stringify());
    return std::fwrite(json.data(), 1, json.size(), stdout) == json.size() && std::fputc('\n', stdout) != EOF;
}

static DWORD WINAPI exit_with_parent(void* parent) {
    WaitForSingleObject(parent, INFINITE);
    ExitProcess(0);
}

static int recognize_stream(DWORD parentPid) {
    auto parent = OpenProcess(SYNCHRONIZE, FALSE, parentPid);
    if (!parent) return 2;
    auto watcher = CreateThread(nullptr, 0, exit_with_parent, parent, 0, nullptr);
    if (!watcher) {
        CloseHandle(parent);
        return 2;
    }
    CloseHandle(watcher);
    init_apartment(apartment_type::multi_threaded);
    const auto engine = japanese_engine();
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
    for (;;) {
        int32_t size[2]{};
        const auto read = std::fread(size, 1, sizeof(size), stdin);
        if (!read && std::feof(stdin)) return 0;
        const auto [width, height] = size;
        if (read != sizeof(size) || width <= 0 || width > 1920 || height <= 0 || height > 1080) return 2;
        std::vector<uint8_t> pixels(size_t(width) * height * 4);
        if (std::fread(pixels.data(), 1, pixels.size(), stdin) != pixels.size()) return 2;
        JsonObject output;
        recognize(engine, pixels, width, height, output);
        if (!write_result(output) || std::fflush(stdout)) return 1;
    }
}

int wmain(int argc, wchar_t** argv) {
    // The host owns the lifetime, verifies the game image and passes the tracked HWND.
    // Output is one UTF-8 JSON line followed by optional packed, unchanged client BGRA.
    if (argc == 3 && wcscmp(argv[1], L"--recognize-stream") == 0) {
        try { return recognize_stream(wcstoul(argv[2], nullptr, 10)); }
        catch (const hresult_error&) { return 1; }
    }
    if (argc != 8) return 2;
    const auto window = reinterpret_cast<HWND>(_wcstoui64(argv[1], nullptr, 10));
    const auto pid = wcstoul(argv[2], nullptr, 10);
    const auto width = _wtoi(argv[3]), height = _wtoi(argv[4]);
    const auto dpi = wcstoul(argv[5], nullptr, 10);
    const bool fullscreenWindow = wcscmp(argv[6], L"fullscreen-window") == 0;
    if (!fullscreenWindow && wcscmp(argv[6], L"windowed") != 0) return 2;
    const bool captureOnly = wcscmp(argv[7], L"capture-only") == 0;
    const bool retain = captureOnly || wcscmp(argv[7], L"pixels") == 0;
    if (!((!fullscreenWindow && width == 1280 && height == 720) || (width == 1920 && height == 1080))) return 2;
    try {
        init_apartment(apartment_type::multi_threaded);
        check_bool(SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2));
        if (!GraphicsCaptureSession::IsSupported()) throw hresult_not_implemented();
        JsonObject output;
        auto pixels = capture(window, pid, width, height, dpi, fullscreenWindow, output);
        try {
            if (captureOnly) output.Insert(L"capture_only", JsonValue::CreateBooleanValue(true));
            else recognize(japanese_engine(), pixels, width, height, output);
        } catch (const hresult_error& error) {
            output.Insert(L"error", JsonValue::CreateStringValue(L"recognition-failed"));
            output.Insert(L"hresult", JsonValue::CreateNumberValue(error.code().value));
        }
        _setmode(_fileno(stdout), _O_BINARY);
        if (!write_result(output)) return 1;
        if (retain && std::fwrite(pixels.data(), 1, pixels.size(), stdout) != pixels.size()) return 1;
    } catch (const hresult_error& error) {
        std::fprintf(stderr, "capture HRESULT 0x%08x\n", static_cast<unsigned>(error.code().value));
        return 1;
    }
}
