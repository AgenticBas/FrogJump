#!/usr/bin/env python3
"""Build a minimal Android APK (WebView wrapper) without the Android SDK.

Writes a binary AndroidManifest.xml, a hand-assembled classes.dex with one
Activity that shows assets/index.html in a full-screen WebView, an optional
launcher icon (resources.arsc + PNGs), zips everything, and leaves signing
to jarsigner (APK signature scheme v1; fine for targetSdk < 30).
"""
import hashlib
import os
import struct
import sys
import zipfile
import zlib

PKG = "de.frogjump.game"
ACTIVITY = PKG + ".MainActivity"
APP_LABEL = "Frog Jump"
URL = "file:///android_asset/index.html"
BG_COLOR = 0xFF0D2C47


# --------------------------------------------------------------------------
# helpers
def uleb(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def align(buf, n):
    while len(buf) % n:
        buf.append(0)


# --------------------------------------------------------------------------
# DEX
class Dex:
    """Collects strings/types/protos/methods, then lays out a dex file."""

    def __init__(self):
        self.strings = set()
        self.types = set()
        self.protos = set()     # (ret, (params...))
        self.methods = set()    # (cls, name, (ret, params))

    def s(self, x):
        self.strings.add(x)
        return x

    def t(self, x):
        self.s(x)
        self.types.add(x)
        return x

    def proto(self, ret, params):
        self.t(ret)
        for p in params:
            self.t(p)
        self.s(self.shorty(ret, params))
        p = (ret, tuple(params))
        self.protos.add(p)
        return p

    def m(self, cls, name, ret, params=()):
        self.t(cls)
        self.s(name)
        p = self.proto(ret, params)
        key = (cls, name, p)
        self.methods.add(key)
        return key

    @staticmethod
    def shorty(ret, params):
        f = lambda d: "L" if d[0] in "L[" else d
        return f(ret) + "".join(f(p) for p in params)

    def finalize(self):
        # dex orders strings by UTF-16 code units; all ours are ASCII
        self.str_list = sorted(self.strings)
        self.sidx = {x: i for i, x in enumerate(self.str_list)}
        self.type_list = sorted(self.types, key=lambda t: self.sidx[t])
        self.tidx = {x: i for i, x in enumerate(self.type_list)}
        self.proto_list = sorted(self.protos, key=lambda p: (self.tidx[p[0]], [self.tidx[x] for x in p[1]]))
        self.pidx = {x: i for i, x in enumerate(self.proto_list)}
        self.meth_list = sorted(self.methods, key=lambda m: (self.tidx[m[0]], self.sidx[m[1]], self.pidx[m[2]]))
        self.midx = {x: i for i, x in enumerate(self.meth_list)}


def ins_35c(op, mref, regs):
    """invoke-kind {regs}, meth@mref (format 35c)."""
    a = len(regs)
    regs = list(regs) + [0] * (5 - a)
    c, d, e, f, g = regs
    return [op | (g << 8) | (a << 12), mref, c | (d << 4) | (e << 8) | (f << 12)]


def build_dex():
    d = Dex()
    ACT, CTX, BUN, VIEW = "Landroid/app/Activity;", "Landroid/content/Context;", "Landroid/os/Bundle;", "Landroid/view/View;"
    WIN, WS, WV, STR = "Landroid/view/Window;", "Landroid/webkit/WebSettings;", "Landroid/webkit/WebView;", "Ljava/lang/String;"
    ME = "L" + ACTIVITY.replace(".", "/") + ";"

    m_act_init = d.m(ACT, "<init>", "V")
    m_act_oncreate = d.m(ACT, "onCreate", "V", [BUN])
    m_req = d.m(ACT, "requestWindowFeature", "Z", ["I"])
    m_getwin = d.m(ACT, "getWindow", WIN)
    m_setcv = d.m(ACT, "setContentView", "V", [VIEW])
    m_addflags = d.m(WIN, "addFlags", "V", ["I"])
    m_wv_init = d.m(WV, "<init>", "V", [CTX])
    m_wv_bg = d.m(WV, "setBackgroundColor", "V", ["I"])
    m_wv_settings = d.m(WV, "getSettings", WS)
    m_wv_load = d.m(WV, "loadUrl", "V", [STR])
    m_js = d.m(WS, "setJavaScriptEnabled", "V", ["Z"])
    m_dom = d.m(WS, "setDomStorageEnabled", "V", ["Z"])
    m_media = d.m(WS, "setMediaPlaybackRequiresUserGesture", "V", ["Z"])
    m_me_init = d.m(ME, "<init>", "V")
    m_me_oncreate = d.m(ME, "onCreate", "V", [BUN])
    d.t(ME); d.t(ACT); d.t(WV)
    d.s(URL)
    d.finalize()
    M, T, S = d.midx, d.tidx, d.sidx

    # constructor: registers v0 = this
    init_code = ins_35c(0x70, M[m_act_init], [0]) + [0x000E]
    # onCreate: v0..v3 locals, v4 = this, v5 = savedInstanceState
    P0, P1 = 4, 5
    c = []
    c += ins_35c(0x6F, M[m_act_oncreate], [P0, P1])              # invoke-super onCreate
    c += [0x12 | (0 << 8) | (1 << 12)]                            # const/4 v0, 1  (FEATURE_NO_TITLE)
    c += ins_35c(0x6E, M[m_req], [P0, 0])                         # requestWindowFeature(1)
    c += ins_35c(0x6E, M[m_getwin], [P0])                         # getWindow()
    c += [0x0C | (1 << 8)]                                        # move-result-object v1
    c += [0x13 | (2 << 8), 0x0080]                                # const/16 v2, 128 (KEEP_SCREEN_ON)
    c += ins_35c(0x6E, M[m_addflags], [1, 2])                     # window.addFlags(128)
    c += [0x22 | (0 << 8), T[WV]]                                 # new-instance v0, WebView
    c += ins_35c(0x70, M[m_wv_init], [0, P0])                     # WebView(this)
    c += [0x14 | (1 << 8), BG_COLOR & 0xFFFF, BG_COLOR >> 16]      # const v1, background colour
    c += ins_35c(0x6E, M[m_wv_bg], [0, 1])                        # setBackgroundColor
    c += ins_35c(0x6E, M[m_wv_settings], [0])                     # getSettings()
    c += [0x0C | (1 << 8)]                                        # move-result-object v1
    c += [0x12 | (2 << 8) | (1 << 12)]                            # const/4 v2, 1
    c += ins_35c(0x6E, M[m_js], [1, 2])                           # setJavaScriptEnabled(true)
    c += ins_35c(0x6E, M[m_dom], [1, 2])                          # setDomStorageEnabled(true)
    c += [0x12 | (2 << 8) | (0 << 12)]                            # const/4 v2, 0
    c += ins_35c(0x6E, M[m_media], [1, 2])                        # setMediaPlaybackRequiresUserGesture(false)
    c += ins_35c(0x6E, M[m_setcv], [P0, 0])                       # setContentView(webView)
    c += [0x1A | (1 << 8), S[URL]]                                # const-string v1, URL
    c += ins_35c(0x6E, M[m_wv_load], [0, 1])                      # loadUrl(URL)
    c += [0x000E]                                                 # return-void
    oncreate_code = c

    # ---- layout
    n_str, n_type, n_proto, n_meth = len(d.str_list), len(d.type_list), len(d.proto_list), len(d.meth_list)
    off = 0x70
    string_ids_off = off; off += 4 * n_str
    type_ids_off = off; off += 4 * n_type
    proto_ids_off = off; off += 12 * n_proto
    method_ids_off = off; off += 8 * n_meth
    class_defs_off = off; off += 32
    data_off = off

    data = bytearray()

    def here():
        return data_off + len(data)

    # code items
    align(data, 4)
    code_off = here()
    code_offsets = []
    for regs, ins, outs, insns in [(1, 1, 1, init_code), (6, 2, 2, oncreate_code)]:
        align(data, 4)
        code_offsets.append(here())
        data += struct.pack("<HHHHII", regs, ins, outs, 0, 0, len(insns))
        data += b"".join(struct.pack("<H", x) for x in insns)
    n_code = 2

    # type lists (proto parameters)
    align(data, 4)
    tl_off = here()
    tl_offsets = {}
    for p in d.proto_list:
        if p[1] and p[1] not in tl_offsets:
            align(data, 4)
            tl_offsets[p[1]] = here()
            data += struct.pack("<I", len(p[1])) + b"".join(struct.pack("<H", T[x]) for x in p[1])
    n_tl = len(tl_offsets)

    # string data
    sd_off = here()
    str_offsets = []
    for x in d.str_list:
        str_offsets.append(here())
        data += uleb(len(x)) + x.encode("ascii") + b"\0"

    # class data
    cd_off = here()
    data += uleb(0) + uleb(0) + uleb(1) + uleb(1)
    data += uleb(M[m_me_init]) + uleb(0x10001) + uleb(code_offsets[0])       # public constructor
    data += uleb(M[m_me_oncreate]) + uleb(0x0004) + uleb(code_offsets[1])    # protected onCreate

    # map list
    align(data, 4)
    map_off = here()
    entries = [
        (0x0000, 1, 0), (0x0001, n_str, string_ids_off), (0x0002, n_type, type_ids_off),
        (0x0003, n_proto, proto_ids_off), (0x0005, n_meth, method_ids_off), (0x0006, 1, class_defs_off),
        (0x2001, n_code, code_off), (0x1001, n_tl, tl_off), (0x2002, n_str, sd_off),
        (0x2000, 1, cd_off), (0x1000, 1, map_off),
    ]
    entries = [e for e in entries if e[1]]
    entries.sort(key=lambda e: e[2])
    data += struct.pack("<I", len(entries))
    for typ, size, o in entries:
        data += struct.pack("<HHII", typ, 0, size, o)
    align(data, 4)

    # ---- id sections
    ids = bytearray()
    ids += b"".join(struct.pack("<I", o) for o in str_offsets)
    ids += b"".join(struct.pack("<I", S[t]) for t in d.type_list)
    for p in d.proto_list:
        ids += struct.pack("<III", S[d.shorty(p[0], p[1])], T[p[0]], tl_offsets.get(p[1], 0) if p[1] else 0)
    for (cls, name, p) in d.meth_list:
        ids += struct.pack("<HHI", T[cls], d.pidx[p], S[name])
    ids += struct.pack("<IIIIIIII", T[ME], 0x0001, T[ACT], 0, 0xFFFFFFFF, 0, cd_off, 0)

    file_size = data_off + len(data)
    header = bytearray(b"dex\n035\0" + b"\0" * 24)
    header += struct.pack("<IIIIIIIIIIIIIIIIIIIIII",
                          file_size, 0x70, 0x12345678, 0, 0, map_off,
                          n_str, string_ids_off, n_type, type_ids_off, n_proto, proto_ids_off,
                          0, 0, n_meth, method_ids_off, 1, class_defs_off,
                          len(data), data_off, 0, 0)[:-8]
    assert len(header) == 0x70, len(header)
    dex = bytearray(header) + ids + data
    assert len(dex) == file_size
    dex[12:32] = hashlib.sha1(dex[32:]).digest()
    dex[8:12] = struct.pack("<I", zlib.adler32(bytes(dex[12:])) & 0xFFFFFFFF)
    return bytes(dex)


# --------------------------------------------------------------------------
# binary XML (AndroidManifest.xml)
ANDROID_NS = "http://schemas.android.com/apk/res/android"
ATTR_IDS = {
    "theme": 0x01010000, "label": 0x01010001, "icon": 0x01010002, "name": 0x01010003,
    "exported": 0x01010010, "configChanges": 0x0101001F, "minSdkVersion": 0x0101020C,
    "versionCode": 0x0101021B, "versionName": 0x0101021C, "targetSdkVersion": 0x01010270,
    "screenOrientation": 0x0101001E,
}
T_REF, T_STRING, T_INT_DEC, T_INT_HEX, T_BOOL = 0x01, 0x03, 0x10, 0x11, 0x12


def build_manifest(icon_res_id=None):
    # (tag, [(android?, name, type, value)], children)
    app_attrs = [(True, "label", T_STRING, APP_LABEL)]
    if icon_res_id:
        app_attrs.append((True, "icon", T_REF, icon_res_id))
    tree = ("manifest", [(False, "package", T_STRING, PKG),
                         (True, "versionCode", T_INT_DEC, 7),
                         (True, "versionName", T_STRING, "1.6")], [
        ("uses-sdk", [(True, "minSdkVersion", T_INT_DEC, 24), (True, "targetSdkVersion", T_INT_DEC, 28)], []),
        # needed for online multiplayer (Supabase Realtime over WebSocket)
        ("uses-permission", [(True, "name", T_STRING, "android.permission.INTERNET")], []),
        ("application", app_attrs, [
            ("activity", [(True, "name", T_STRING, ACTIVITY), (True, "exported", T_BOOL, True),
                          (True, "configChanges", T_INT_HEX, 0x04A0)], [
                ("intent-filter", [], [
                    ("action", [(True, "name", T_STRING, "android.intent.action.MAIN")], []),
                    ("category", [(True, "name", T_STRING, "android.intent.category.LAUNCHER")], []),
                ]),
            ]),
        ]),
    ])

    # string pool: resource attribute names first (in resource-map order)
    attr_names = []
    others = []

    def collect(node):
        tag, attrs, kids = node
        others.append(tag)
        for is_android, name, typ, val in attrs:
            if is_android:
                if name not in attr_names:
                    attr_names.append(name)
            else:
                others.append(name)
            if typ == T_STRING:
                others.append(val)
        for k in kids:
            collect(k)
    collect(tree)
    others += ["android", ANDROID_NS]
    pool = list(attr_names)
    for x in others:
        if x not in pool:
            pool.append(x)
    idx = {x: i for i, x in enumerate(pool)}

    def chunk(typ, header_size, body_after_header, header_extra=b""):
        size = 8 + len(header_extra) + len(body_after_header)
        return struct.pack("<HHI", typ, header_size, size) + header_extra + body_after_header

    # string pool chunk (UTF-16)
    strdata = bytearray()
    offs = []
    for x in pool:
        offs.append(len(strdata))
        enc = x.encode("utf-16-le")
        strdata += struct.pack("<H", len(x)) + enc + b"\0\0"
    align(strdata, 4)
    sp_header = struct.pack("<IIIII", len(pool), 0, 0, 28 + 4 * len(pool), 0)
    sp_body = b"".join(struct.pack("<I", o) for o in offs) + bytes(strdata)
    string_pool = chunk(0x0001, 28, sp_body, sp_header)

    resmap = chunk(0x0180, 8, b"".join(struct.pack("<I", ATTR_IDS[n]) for n in attr_names))

    NONE = 0xFFFFFFFF
    nodes = bytearray()
    ns_body = struct.pack("<IIII", 1, NONE, idx["android"], idx[ANDROID_NS])
    nodes += struct.pack("<HHI", 0x0100, 16, 24) + ns_body
    line = [2]

    def emit(node):
        tag, attrs, kids = node
        # sort: attributes with resource ids by id, plain ones first
        def key(a):
            return (1, ATTR_IDS[a[1]]) if a[0] else (0, idx[a[1]])
        attrs = sorted(attrs, key=key)
        ab = bytearray()
        for is_android, name, typ, val in attrs:
            ns = idx[ANDROID_NS] if is_android else NONE
            if typ == T_STRING:
                raw, data = idx[val], idx[val]
            elif typ == T_BOOL:
                raw, data = NONE, 0xFFFFFFFF if val else 0
            else:
                raw, data = NONE, val
            ab += struct.pack("<IIIHBBI", ns, idx[name], raw, 8, 0, typ, data)
        body = struct.pack("<IIIIHHHHHH", line[0], NONE, NONE, idx[tag], 0x14, 0x14, len(attrs), 0, 0, 0) + ab
        nodes.extend(struct.pack("<HHI", 0x0102, 16, 8 + len(body)) + body)
        line[0] += 1
        for k in kids:
            emit(k)
        nodes.extend(struct.pack("<HHI", 0x0103, 16, 24) + struct.pack("<IIII", line[0], NONE, NONE, idx[tag]))
        line[0] += 1
    emit(tree)
    nodes += struct.pack("<HHI", 0x0101, 16, 24) + struct.pack("<IIII", line[0], NONE, idx["android"], idx[ANDROID_NS])

    body = string_pool + resmap + bytes(nodes)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body


# --------------------------------------------------------------------------
# resources.arsc with one drawable (the launcher icon) in several densities
DENSITIES = [("mdpi", 160, 48), ("hdpi", 240, 72), ("xhdpi", 320, 96), ("xxhdpi", 480, 144), ("xxxhdpi", 640, 192)]


def res_string_pool(strings, utf8=True):
    flags = 0x100 if utf8 else 0
    data = bytearray()
    offs = []
    for x in strings:
        offs.append(len(data))
        if utf8:
            b = x.encode("utf-8")
            assert len(x) < 128 and len(b) < 128
            data += bytes([len(x), len(b)]) + b + b"\0"
        else:
            data += struct.pack("<H", len(x)) + x.encode("utf-16-le") + b"\0\0"
    align(data, 4)
    header = struct.pack("<IIIII", len(strings), 0, flags, 28 + 4 * len(strings), 0)
    body = header + b"".join(struct.pack("<I", o) for o in offs) + bytes(data)
    return struct.pack("<HHI", 0x0001, 28, 8 + len(body)) + body


def res_config(density):
    # ResTable_config, 64 bytes (size field included), only density set
    cfg = bytearray(64)
    struct.pack_into("<I", cfg, 0, 64)
    struct.pack_into("<H", cfg, 14, density)   # imsi(4) locale(4) then orientation,touchscreen(2) density(2)
    return bytes(cfg)


def build_arsc():
    paths = [f"res/drawable-{n}-v4/ic_launcher.png" for n, _, _ in DENSITIES]
    global_pool = res_string_pool(paths)
    type_pool = res_string_pool(["drawable"])
    key_pool = res_string_pool(["ic_launcher"])

    # type spec chunk: typeId 1, 1 entry
    spec = struct.pack("<BBHI", 1, 0, 0, 1) + struct.pack("<I", 0x0100)   # CONFIG_DENSITY changes
    spec_chunk = struct.pack("<HHI", 0x0202, 16, 8 + len(spec)) + spec

    type_chunks = b""
    for i, (_, dens, _) in enumerate(DENSITIES):
        cfg = res_config(dens)
        header_size = 8 + 12 + len(cfg) - 0   # ResChunk_header + id/res0/res1/entryCount/entriesStart + config
        header_size = 8 + 4 + 4 + 4 + len(cfg)
        entries_start = header_size + 4       # one u32 offset
        entry = struct.pack("<HHI", 8, 0, 0)  # size, flags, key index 0
        value = struct.pack("<HBBI", 8, 0, T_STRING, i)
        body = struct.pack("<BBHII", 1, 0, 0, 1, entries_start) + cfg + struct.pack("<I", 0) + entry + value
        type_chunks += struct.pack("<HHI", 0x0201, header_size, 8 + len(body)) + body

    name = "de.frogjump.game".encode("utf-16-le")
    name = name + b"\0" * (256 - len(name))
    pkg_header_size = 8 + 4 + 256 + 4 * 5
    type_strings_off = pkg_header_size
    key_strings_off = type_strings_off + len(type_pool)
    pkg_body = (struct.pack("<I", 0x7F) + name +
                struct.pack("<IIIII", type_strings_off, 1, key_strings_off, 1, 0) +
                type_pool + key_pool + spec_chunk + type_chunks)
    pkg_chunk = struct.pack("<HHI", 0x0200, pkg_header_size, 8 + len(pkg_body)) + pkg_body

    body = struct.pack("<I", 1) + global_pool + pkg_chunk
    return struct.pack("<HHI", 0x0002, 12, 8 + len(body)) + body, paths


# --------------------------------------------------------------------------
def main(index_html, icon_dir, out_unsigned):
    arsc, icon_paths = build_arsc()
    files = {
        "AndroidManifest.xml": build_manifest(icon_res_id=0x7F010000),
        "classes.dex": build_dex(),
        "resources.arsc": arsc,
        "assets/index.html": open(index_html, "rb").read(),
    }
    # extra game files next to index.html (multiplayer scripts) go to assets/mp/
    mp_dir = os.path.join(os.path.dirname(os.path.abspath(index_html)), "mp")
    if os.path.isdir(mp_dir):
        for fn in sorted(os.listdir(mp_dir)):
            if fn.endswith(".js"):
                files["assets/mp/" + fn] = open(os.path.join(mp_dir, fn), "rb").read()
    for (dname, _, px), path in zip(DENSITIES, icon_paths):
        files[path] = open(f"{icon_dir}/icon_{px}.png", "rb").read()
    with zipfile.ZipFile(out_unsigned, "w") as z:
        for name, data in files.items():
            # resources.arsc and PNGs are stored uncompressed, like aapt does
            comp = zipfile.ZIP_STORED if name.endswith((".arsc", ".png")) else zipfile.ZIP_DEFLATED
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 11, 28, 0, 0, 0)), data, compress_type=comp)
    print("wrote", out_unsigned, {k: len(v) for k, v in files.items()})


if __name__ == "__main__":
    main(*sys.argv[1:4])
