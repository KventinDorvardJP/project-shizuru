// Offline diagnostic. Read one BGRA image on stdin and return private OCR word
// boxes on stdout. The caller handles comparison and publishes numerical results.
#include <windows.h>
#include <io.h>
#include <fcntl.h>
#include <cstdio>
#include <chrono>
#include <array>
#include <string_view>
#include <vector>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Media.Ocr.h>
#include <winrt/Windows.Storage.Streams.h>
#include <winrt/Windows.Data.Json.h>

using namespace winrt;
using namespace winrt::Windows::Data::Json;
using namespace winrt::Windows::Graphics::Imaging;
using namespace winrt::Windows::Media::Ocr;

static int recognize(const OcrEngine& engine, int w, int h) {
    if (w <= 0 || h <= 0 || w > 4096 || h > 4096) return 2;
    std::vector<uint8_t> bytes(static_cast<size_t>(w) * h * 4);
    if (std::fread(bytes.data(), 1, bytes.size(), stdin) != bytes.size()) return 2;
    winrt::Windows::Storage::Streams::DataWriter writer;
    writer.WriteBytes(bytes);
    const auto bitmap = SoftwareBitmap::CreateCopyFromBuffer(writer.DetachBuffer(),
        BitmapPixelFormat::Bgra8, w, h, BitmapAlphaMode::Ignore);
    const auto started = std::chrono::steady_clock::now();
    const auto result = engine.RecognizeAsync(bitmap).get();
    const auto recognition_ms =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
    JsonArray lines;
    for (const auto line : result.Lines()) {
        JsonArray words;
        for (const auto word : line.Words()) {
            JsonArray item;
            item.Append(JsonValue::CreateStringValue(word.Text()));
            auto box = word.BoundingRect();
            for (const float v : {box.X, box.Y, box.Width, box.Height}) item.Append(JsonValue::CreateNumberValue(v));
            words.Append(item);
        }
        lines.Append(words);
    }
    JsonObject output;
    output.Insert(L"lines", lines);
    auto angle = result.TextAngle();
    output.Insert(L"angle", angle ? JsonValue::CreateNumberValue(angle.Value()) : JsonValue::CreateNullValue());
    output.Insert(L"recognition_ms", JsonValue::CreateNumberValue(recognition_ms));
    auto text = to_string(output.Stringify());
    std::fwrite(text.data(), 1, text.size(), stdout);
    return 0;
}

int main(int argc, char** argv) {
    const bool stream = argc == 2 && std::string_view(argv[1]) == "--stream";
    if (!stream && argc != 3) return 2;
    try {
        init_apartment(apartment_type::multi_threaded);
        const auto engine = OcrEngine::TryCreateFromLanguage(winrt::Windows::Globalization::Language(L"ja-JP"));
        if (!engine) { std::fputs("Japanese Windows OCR unavailable\n", stderr); return 1; }
        _setmode(_fileno(stdin), _O_BINARY);
        if (!stream) return recognize(engine, atoi(argv[1]), atoi(argv[2]));
        std::puts("ready");
        std::fflush(stdout);
        std::array<uint32_t, 2> size;
        for (;;) {
            const auto n = std::fread(size.data(), 1, sizeof(size), stdin);
            if (n == 0 && std::feof(stdin)) return 0;
            if (n != sizeof(size)) return 2;
            if (const int error = recognize(engine, size[0], size[1])) return error;
            std::putchar('\n');
            std::fflush(stdout);
        }
    } catch (const hresult_error& e) {
        std::fprintf(stderr,"Windows OCR HRESULT 0x%08x\n",static_cast<unsigned>(e.code().value));
        return 1;
    }
}
