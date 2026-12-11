"""Synthetic issue-37 receipt. Addresses, text, glyphs, flags and stores are modeled."""

from copy import deepcopy

from compare import close_observed, compare_pass, typed


def fixture():
    manager, command = 0x100000, 0x200000
    obj = hex(manager + 0x42870)
    cursor, base = 0x300000, 0x400000
    source = b"\x0bA\x01B\x02"
    record = dict(preparation=dict(generation=1, manager=hex(manager), source=hex(cursor),
                                   site_rva=0x3d96e1, entered=dict(seq=1)),
                  prepared=dict(address=hex(cursor), start=0, end=len(source), hex=source.hex(), state="observed",
                                span=dict(start=0, end=len(source), separator=None, boundary=2)),
                  display=dict(seq=2, cursor=hex(cursor), source_offset=0, saved_owner=obj, manager=hex(manager)),
                  capture_text="A\nB", retirement=dict(seq=25))
    locals_ = bytearray(128)
    for pos, value in ((0x50, command), (0x60, manager)):
        locals_[pos:pos + 8] = value.to_bytes(8, "little")
    owner = dict(object=obj, manager=hex(manager), command=hex(command), current=True, vtable_rva=0x7f7e90,
                 source=hex(cursor), effective=hex(cursor), flags=3, input_offset="0")
    steps = [dict(seq=4 + n, offset=n, cursor=hex(cursor + n), lead=source[n], command_flag=0,
                  saved_owner=obj, saved_manager=hex(manager), owner=owner,
                  parser_locals_hex=locals_.hex(), scratch_prefix_hex="00") for n in (0, 1)]
    inv = dict(entry=dict(seq=3), caller_rva=0x3019c5, nested_under=None, mode=3, parser_base=hex(base),
               stack=hex(base + 0x488), input_offset=0, source=hex(cursor), effective_source=hex(cursor),
               active_source=dict(hex=source.hex(), state="observed"), command_owner=hex(command),
               entry_command_flag=0, exit_command_flag=0, entry_owner=owner, binding=owner, exit_owner=owner,
               dispatch=steps, wrappers=[], draws=[], draw_visits=2, wrapper_visits=2, errors=0, dropped=0,
               result="terminal-body-draw", exit=dict(seq=14))
    stack = base - 0x1800
    for n, ch in enumerate(b"AB"):
        inv["wrappers"].append(dict(seq=8+2*n, return_rva=0x304fc5,
                                    registers=dict(rsp=hex(stack+0x720), rbp=hex(stack+0x828), r9=hex(base+0x190))))
        inv["draws"].append(dict(seq=9+2*n, buffer="body", native_callers=True, length=1,
                                 registers=dict(r11=hex(stack), rdi=hex(base+0x190)),
                                 scratch=dict(state="observed", hex=bytes([ch]).hex()),
                                 route=dict(status="stack-observed", saved_frame=hex(stack+0x828),
                                            shared_return_rva=0x305a94, wrapper_return_rva=0x304fc5,
                                            flush_return_rva=(0x3021df, 0x301fc2)[n], source_offset=3+2*n,
                                            saved_cursor=hex(cursor+3+2*n)),
                                 command_flag=0, parser_locals_hex=locals_.hex(), glyph_state="terminated",
                                 glyphs=[dict(id=0, key=ch, metric_offset=128, metric_hex="00"*11)],
                                 metrics=dict(height_bits=0x41c00000, stretch_bits=0x3f800000,
                                              x_bits=0, y_bits=(0, 0x42000000)[n], transform="0x0", fixed=24,
                                              half=12, units=24, count=1, key_count=1)))
    return record, inv


def checks():
    record, inv = fixture()
    result, cells = compare_pass(record, inv)
    assert result["joint"] and [cell.char_index for cell in cells] == [0, 2]
    for field, value in (("manager", "0x0"), ("vtable_rva", 0x814de8), ("object", "0x1430d8"),
                         ("flags", 5), ("source", "0x10"), ("effective", "0x11")):
        changed = dict(inv, exit_owner={**inv["exit_owner"], field: value})
        assert not compare_pass(record, changed)[0]["joint"]
    for key, val in (("scratch_prefix_hex", "41"), ("command_flag", 1), ("saved_owner", "0x0"),
                     ("offset", 2), ("parser_locals_hex", "00"*128)):
        changed = deepcopy(inv)
        changed["dispatch"][1][key] = val
        assert not compare_pass(record, changed)[0]["joint"]
    assert not compare_pass(record, dict(inv, dispatch=inv["dispatch"][:1]))[0]["joint"]
    assert not compare_pass(record, dict(inv, wrappers=inv["wrappers"][:1]))[0]["joint"]
    assert not compare_pass(record, dict(inv, result="partial-reveal"))[0]["joint"]
    changed = deepcopy(inv)
    changed["draws"][1]["glyphs"][0]["key"] = 0
    assert not compare_pass(record, changed)[0]["joint"]
    assert not compare_pass(dict(record, retirement=dict(seq=12)), inv)[0]["joint"]

    owner = inv["entry_owner"]
    bound = dict(seq=6, owner=owner)
    assert typed(owner, record, owner["command"])
    for kind, width, old, operand in (("close", 4, 3, 5), ("reset", 8, 2**32+3, 0)):
        pre = dict(seq=20, kind=kind, width=width, old=str(old), operand=str(operand), owner=owner)
        event = dict(seq=21, pre=pre)
        end = dict(seq=22, reason="post-"+kind, pre=pre, after=str(operand),
                   owner=dict(owner, current=False, flags=operand))
        assert close_observed(record, end, bound, event)
        wrong_width = {**pre, "width": 8 if width == 4 else 4}
        assert not close_observed(record, {**end, "pre": wrong_width}, bound, {**event, "pre": wrong_width})
        for key, value in (("after", "1"), ("reason", "preparation-replaced"), ("seq", 19),
                           ("owner", dict(end["owner"], command="0x0"))):
            assert not close_observed(record, {**end, key: value}, bound, event)
        assert not close_observed(record, end, bound, None)
    print("Modeled same-pass, projection, owner and store controls passed.")


if __name__ == "__main__":
    checks()
