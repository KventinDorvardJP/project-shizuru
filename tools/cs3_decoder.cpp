// Read-only bridge to the pinned TwnKey CS3 instruction constructors.
// Built locally for preparation. See licenses/sen-scripts-decompiler-MIT.txt.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

static_assert(sizeof(void*) == 8, "Use the x64 compiler");

using uint = unsigned;
struct QByteArray {
    std::string_view view;
    int origin = 0;
    char operator[](int i) const {
        if (i < 0 || i >= size()) throw std::out_of_range("byte");
        return view[i];
    }
    int size() const { return static_cast<int>(view.size()); }
    static QByteArray fromStdString(const std::string&) { throw std::logic_error("header writer"); }
    template<class T> void push_back(T) { throw std::logic_error("header writer"); }
};
QByteArray ReadSubByteArray(QByteArray content, int& addr, int size) {
    if (addr < 0 || size < 0 || addr > content.size() - size) throw std::out_of_range("span");
    QByteArray out{content.view.substr(addr, size), content.origin + addr};
    addr += size;
    return out;
}
QByteArray ReadStringSubByteArray(QByteArray content, int& addr) {
    auto end = content.view.find('\0', addr);
    if (end == std::string_view::npos) throw std::out_of_range("string");
    return ReadSubByteArray(content, addr, static_cast<int>(end) - addr + 1);
}
int ReadIntegerFromByteArray(int at, QByteArray bytes) {
    uint32_t value = 0;
    for (int i = 0; i < 4; ++i) value |= uint32_t(uint8_t(bytes[at+i])) << (8*i);
    return static_cast<int32_t>(value);
}
int16_t ReadShortFromByteArray(int at, QByteArray bytes) {
    return static_cast<int16_t>(uint8_t(bytes[at]) | (uint8_t(bytes[at+1]) << 8));
}
std::string ReadStringFromByteArray(int& at, QByteArray bytes) {
    auto value = ReadStringSubByteArray(bytes, at);
    return std::string(value.view.substr(0, value.view.size()-1));
}
QByteArray GetBytesFromInt(int) { throw std::logic_error("header writer"); }
QByteArray GetBytesFromShort(int) { throw std::logic_error("header writer"); }
void display_text(const char*) {}
void qFatal(const char*, ...) { throw std::runtime_error("unsupported operand"); }
namespace QXlsx {
struct Document {
    struct Cell { int toInt() { throw std::logic_error("spreadsheet reader"); } };
    Cell read(int, int) { return {}; }
};
}
struct Instruction;
struct function {
    std::string name;
    int actual_addr;
    function(int, std::string n, int, int a, int) : name(n), actual_addr(a) {}
    void AddInstruction(std::shared_ptr<Instruction>) { throw std::logic_error("data table"); }
};
auto find_function_by_ID(std::vector<function>& values, int) { return values.begin(); }
struct Builder {
    std::vector<function> FunctionsToParse, FunctionsParsed;
    int idx_current_fun = 0, goal = 0;
    std::string SceneName;
    bool error = false;
    virtual std::shared_ptr<Instruction> CreateInstructionFromDAT(int&, QByteArray&, int) = 0;
    virtual bool CreateHeaderFromDAT(QByteArray&) = 0;
    virtual std::shared_ptr<Instruction> CreateInstructionFromXLSX(int&, int, QXlsx::Document&) = 0;
    virtual QByteArray CreateHeaderBytes() = 0;
};
struct operande {
    std::string_view kind;
    QByteArray bytes;
    operande(int, const char* kind, QByteArray data) : kind(kind), bytes(data) {}
    operande(int, const char*, const std::vector<uint8_t>&) {}
    void setBytesToFill(int) {}
};
struct Instruction {
    Builder* Maker;
    std::vector<int> pointers;
    // Nested expressions use these serialized bytes only for XLSX output.
    QByteArray getBytes() const { return {}; }
    Instruction(int, uint, Builder* b) : Maker(b) {}
    Instruction(int, const char*, uint, Builder* b) : Maker(b) {}
    Instruction(int, int, QXlsx::Document&, const char*, uint, Builder* b) : Maker(b) {}
    void AddOperande(const operande& op) {
        if (op.kind == "pointer") pointers.push_back(op.bytes.origin);
    }
};
#include "upstream/headers/exceptions.h"
#include "upstream/headers/CS3InstructionsSet.h"

extern "C" __declspec(dllexport) int DecodeInstruction(const char* bytes, int end, int pc, int* out) {
    if (!bytes || !out || pc < 0 || pc >= end) return 0;
    try {
        QByteArray input{std::string_view(bytes, end)};
        CS3Builder builder;
        int at = pc;
        auto instruction = builder.CreateInstructionFromDAT(at, input, 0);
        if (!instruction || at <= pc || at > end || instruction->pointers.size() > 256) return 0;
        out[0] = static_cast<int>(instruction->pointers.size());
        std::copy(instruction->pointers.begin(), instruction->pointers.end(), out + 1);
        return at;
    } catch (const std::exception&) {
        return 0;
    }
}

extern "C" __declspec(dllexport) int Cs3DecoderAbi() {
    return 1;
}
