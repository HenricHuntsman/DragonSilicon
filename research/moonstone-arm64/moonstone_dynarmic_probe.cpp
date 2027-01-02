// Original Alpha028 fixed-fixture adapter for the pinned x86sim/dynarmic API.
// No guest file, host pointer mappings, syscalls, or Darwin runtime.
#include <array>
#include <cstdint>
#include <iostream>
#include <optional>
#include "dynarmic/interface/A64/a64.h"

namespace {
using namespace Dynarmic::A64;
constexpr VAddr base=0x1000, exit_pc=0x2000;
constexpr std::array<std::uint32_t,4> code={
    0xb4000040,0x14000002,0x91001c00,0xd65f03c0
};
struct Callbacks final : UserCallbacks {
    bool fault=false;
    std::uint64_t ticks=32;
    std::optional<std::uint32_t> MemoryReadCode(VAddr v) override {
        if(v>=base && v-base<code.size()*4 && v%4==0)
            return code[(v-base)/4];
        return std::nullopt;
    }
    std::uint8_t MemoryRead8(VAddr) override { fault=true; return 0; }
    std::uint16_t MemoryRead16(VAddr) override { fault=true; return 0; }
    std::uint32_t MemoryRead32(VAddr) override { fault=true; return 0; }
    std::uint64_t MemoryRead64(VAddr) override { fault=true; return 0; }
    Vector MemoryRead128(VAddr) override { fault=true; return {}; }
    void MemoryWrite8(VAddr,std::uint8_t) override { fault=true; }
    void MemoryWrite16(VAddr,std::uint16_t) override { fault=true; }
    void MemoryWrite32(VAddr,std::uint32_t) override { fault=true; }
    void MemoryWrite64(VAddr,std::uint64_t) override { fault=true; }
    void MemoryWrite128(VAddr,Vector) override { fault=true; }
    void InterpreterFallback(VAddr,std::size_t) override { fault=true; }
    void CallSVC(std::uint32_t) override { fault=true; }
    void ExceptionRaised(VAddr,Exception) override { fault=true; }
    void AddTicks(std::uint64_t n) override { ticks=n>=ticks?0:ticks-n; }
    std::uint64_t GetTicksRemaining() override { return ticks; }
    std::uint64_t GetCNTPCT() override { return 0; }
};

bool check(std::uint64_t input,std::uint64_t expected) {
    Callbacks cb;
    UserConfig config{};
    config.callbacks=&cb;
    config.page_table=nullptr;
    config.fastmem_pointer=std::nullopt;
    Jit cpu(config);
    cpu.SetPC(base);
    cpu.SetRegister(0,input);
    cpu.SetRegister(30,exit_pc);
    for(unsigned i=0;i<8 && cpu.GetPC()!=exit_pc;++i) {
        auto reason=cpu.Step();
        if(cb.fault || reason!=Dynarmic::HaltReason::Step) return false;
    }
    return !cb.fault && cpu.GetPC()==exit_pc && cpu.GetRegister(0)==expected;
}
}
int main() {
    for(const auto input:std::array<std::uint64_t,4>{0,1,9,65535}) {
        if(!check(input,input?input:7)) {
            std::cerr<<"Dynarmic fixture failed\n";
            return 1;
        }
    }
    std::cout<<"DYNARMIC_FIXED_RELOC_OK 4\n";
    return 0;
}
