
import http.client
import http.server
import json
import os
import re
import secrets
import socket
import ssl
import threading
import sys
import time
import urllib.error
import urllib.request

# ============================ CONFIG ============================
BOT_TOKEN = "8780053752:AAG6HU_olX0hzGYkWVz82JqHGXAb7YqdSC8"          # ekhane token bosao, othoba khali rakho (console-e chaibe)
ADMIN_IDS = [7851656887]  # Admin Telegram ID - sudhu era Admin Panel pabe
OWNER_ID = @TOP_OWNER_ABIR_VAI     # Owner button-e ei ID-te contact hobe
BRAND_NAME = "ARX ULTRA CIPHER"   # output banner-e dekhabe
BRAND_OWNER_USERNAME = ""  # owner username @ chara, khali thakle ID dekhabe
BRAND_BOT_USERNAME = ""    # bot username @ chara, khali thakle bot name
KEEP_ORIGINAL_TITLE = True  # True = panel-er title thakbe, False = "Protected"
MAX_FILE_MB = 10        # er boro HTML file nibe na
BOT_NAME = "ARX OBFUSCATION BOT"
# ================================================================

MARKER_V1 = b"<!-- ARX-OBF v1 -->"
MARKER_V2_RE = re.compile(rb"<!--ARX2:[0-9a-f]{8}-->")
# Custom Base85 alphabet base (62 alnum + 23 symbol = 85).
# Quote, backslash, < > & / iccha kore bad - junk character hisebe use hoy.
B85_BASE = ("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
            "!#$%()*+,-.:;=?@[]^_{|}")
JUNK_CHARS = ["~", "`"]
assert len(B85_BASE) == 85 and len(set(B85_BASE)) == 85


def already_obfuscated(raw):
    return MARKER_V1 in raw or bool(MARKER_V2_RE.search(raw))


# =====================================================================
#  PROTECTION SCRIPT  (decoded page-er bhitore boshe, file-e dekha jay na)
# =====================================================================
PROTECTION = r"""
<script>
(function(){
'use strict';
function isEditable(t){try{return !!(t&&t.closest&&t.closest('input,textarea,select,[contenteditable="true"]'));}catch(e){return false;}}
document.addEventListener('contextmenu',function(e){e.preventDefault();},true);
document.addEventListener('selectstart',function(e){if(!isEditable(e.target))e.preventDefault();},true);
document.addEventListener('copy',function(e){if(!isEditable(e.target))e.preventDefault();},true);
document.addEventListener('cut',function(e){if(!isEditable(e.target))e.preventDefault();},true);
document.addEventListener('dragstart',function(e){e.preventDefault();},true);
document.addEventListener('keydown',function(e){
  var k=(e.key||'').toLowerCase();
  var ctrl=e.ctrlKey||e.metaKey;
  if(e.key==='F12'||(ctrl&&e.shiftKey&&['i','j','c','k'].indexOf(k)>-1)||
     (ctrl&&['u','s','p'].indexOf(k)>-1)){
    e.preventDefault();e.stopPropagation();return false;
  }
},true);
try{if(window.top!==window.self){
  document.addEventListener('DOMContentLoaded',function(){
    document.body.innerHTML='<div style="font-family:sans-serif;background:#05070d;color:#fff;min-height:100vh;display:flex;align-items:center;justify-content:center;text-align:center;padding:24px">Iframe / preview te ei panel cholbe na.<br>Direct browser (Chrome) e open koro.</div>';
  });
}}catch(e){}
setInterval(function(){try{console.clear();}catch(e){}},1500);
document.addEventListener('visibilitychange',function(){
  try{document.documentElement.style.filter=document.hidden?'blur(8px)':'';}catch(e){}
});
var overlay=null;
function showOverlay(){
  if(!document.body)return;
  if(!overlay){
    overlay=document.createElement('div');
    overlay.style.cssText='position:fixed;inset:0;z-index:2147483647;background:rgba(3,5,10,.96);color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:sans-serif;text-align:center;padding:24px';
    overlay.innerHTML='<div style="font-size:44px">\uD83D\uDD12</div><div style="font-size:20px;font-weight:700;margin-top:10px">DevTools Detected</div><div style="opacity:.75;margin-top:6px">Close DevTools to continue.</div>';
    document.body.appendChild(overlay);
  }
  overlay.style.display='flex';
}
function hideOverlay(){if(overlay)overlay.style.display='none';}
setInterval(function(){
  var dw=Math.abs(window.outerWidth-window.innerWidth);
  var dh=Math.abs(window.outerHeight-window.innerHeight);
  if(dw>200||dh>200)showOverlay();else hideOverlay();
},1000);
setInterval(function(){
  var t=performance.now();
  debugger;
  if(performance.now()-t>120)showOverlay();
},2500);
})();
</script>
<style>
*{-webkit-user-select:none!important;user-select:none!important;-webkit-touch-callout:none!important}
input,textarea,select,[contenteditable="true"]{-webkit-user-select:text!important;user-select:text!important}
@media print{body{display:none!important}}
</style>
"""


def inject_protection(html):
    m = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    if m:
        return html[:m.end()] + PROTECTION + html[m.end():]
    m = re.search(r"<html\b[^>]*>", html, re.IGNORECASE)
    if m:
        return html[:m.end()] + "<head>" + PROTECTION + "</head>" + html[m.end():]
    return PROTECTION + html


# =====================================================================
#  CRYPTO / ENCODING LAYERS  (JS VM-e hubuhu ulto algorithm ache)
# =====================================================================
def fnv1a(data):
    h = 2166136261
    for b in data:
        h ^= b
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def stream_xor(data, key, seed):
    state = seed & 0xFFFFFFFF
    out = bytearray(len(data))
    klen = len(key)
    for i, b in enumerate(data):
        state ^= (state << 13) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        out[i] = b ^ ((state >> 24) & 0xFF) ^ key[i % klen] ^ ((i >> 3) & 0xFF)
    return bytes(out)


def rc4(data, key):
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) & 0xFF
        s[i], s[j] = s[j], s[i]
    out = bytearray(len(data))
    i = j = 0
    for n, b in enumerate(data):
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
        out[n] = b ^ s[(s[i] + s[j]) & 0xFF]
    return bytes(out)


def block_reverse(data, block):
    out = bytearray()
    for i in range(0, len(data), block):
        out += data[i:i + block][::-1]
    return bytes(out)


def rolling_add(data, key, mult):
    return bytes((b + ((i * mult + key[i % len(key)]) & 0xFF)) & 0xFF
                 for i, b in enumerate(data))


def rotate_left(data):
    out = bytearray(len(data))
    for i, b in enumerate(data):
        r = (i % 7) + 1
        out[i] = ((b << r) | (b >> (8 - r))) & 0xFF
    return bytes(out)


def extract_title(html):
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
        if title:
            return (title.replace("&", "&amp;").replace("<", "&lt;")
                    .replace(">", "&gt;")[:100])
    return "Protected"


def lz_compress(data):
    """Lossless LZ77 compression. Window 65535, match length 4..258.
    Token: flag byte-er bit 1 = match (offset 2 byte + length 1 byte),
    bit 0 = literal 1 byte. JS VM-e hubuhu ulto decoder ache."""
    n = len(data)
    tokens = []
    index = {}
    i = 0

    def add_pos(pos):
        if pos + 2 < n:
            index.setdefault(data[pos:pos + 3], []).append(pos)

    while i < n:
        best_len = 0
        best_off = 0
        if i + 3 < n:
            for pos in reversed(index.get(data[i:i + 3], [])[-32:]):
                off = i - pos
                if off > 65535:
                    break
                length = 0
                max_len = min(258, n - i)
                while length < max_len and data[pos + length] == data[i + length]:
                    length += 1
                if length > best_len:
                    best_len = length
                    best_off = off
                    if length >= 258:
                        break
        if best_len >= 4:
            tokens.append((1, best_off, best_len))
            for pos in range(i, i + best_len):
                add_pos(pos)
            i += best_len
        else:
            tokens.append((0, data[i]))
            add_pos(i)
            i += 1
    out = bytearray()
    for start in range(0, len(tokens), 8):
        group = tokens[start:start + 8]
        flag = 0
        body = bytearray()
        for bit, token in enumerate(group):
            if token[0] == 1:
                flag |= 1 << bit
                off = token[1] - 1
                body += bytes(((off >> 8) & 0xFF, off & 0xFF, token[2] - 3))
            else:
                body.append(token[1])
        out.append(flag)
        out += body
    return bytes(out)


def lz_decompress(data, orig_len):
    out = bytearray()
    i = 0
    while len(out) < orig_len:
        flag = data[i]
        i += 1
        for bit in range(8):
            if len(out) >= orig_len:
                break
            if flag & (1 << bit):
                off = ((data[i] << 8) | data[i + 1]) + 1
                length = data[i + 2] + 3
                i += 3
                start = len(out) - off
                for q in range(length):
                    out.append(out[start + q])
            else:
                out.append(data[i])
                i += 1
    return bytes(out)


def b85_encode(data, alphabet):
    pad = (-len(data)) % 4
    padded = data + b"\x00" * pad
    out = []
    for i in range(0, len(padded), 4):
        v = int.from_bytes(padded[i:i + 4], "big")
        chars = [""] * 5
        for k in range(4, -1, -1):
            chars[k] = alphabet[v % 85]
            v //= 85
        out.append("".join(chars))
    return "".join(out)


def split_key(key):
    """Key -> 2 share + const byte. key[i] = A[i] ^ B[i] ^ const"""
    const = secrets.randbelow(256)
    share_a = secrets.token_bytes(len(key))
    share_b = bytes(k ^ a ^ const for k, a in zip(key, share_a))
    return [list(share_a), list(share_b)], const


def codes(text):
    return json.dumps([ord(c) for c in text])


# =====================================================================
#  VM OBFUSCATION ENGINE v2
# =====================================================================
def obfuscate_html(source_bytes):
    html = source_bytes.decode("utf-8-sig", errors="replace")
    payload = inject_protection(html).encode("utf-8")
    rng = secrets.SystemRandom()

    # --- random names / sentinel (anti-tamper) ---
    used = set()

    def rname():
        while True:
            n = "_0x" + secrets.token_hex(3)
            if n not in used:
                used.add(n)
                return n

    names = {k: rname() for k in (
        "S", "WIPE", "SENT", "FAKE1", "FAKE2", "RK", "STATE", "GUARD",
        "START", "HOLDER", "HNAME", "COLS", "PROG", "SHARES", "ALPHA",
        "JUNKSET", "CONSTS", "KEY1", "KEY3", "ROLLKEY", "SEED", "PROGKEY",
        "BLOCK", "ROLLMULT", "ORIGLEN", "PAYLOADLEN", "STACK", "PC", "REG", "CHECKSUM",
        "MAP", "T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "LOADID")}
    sentinel_src = "function %s(){return %d;}" % (
        names["SENT"], rng.randrange(10000, 99999))
    sentinel_hash = fnv1a(sentinel_src.encode("ascii"))

    # --- keys & constants ---
    key1 = secrets.token_bytes(32)
    key3 = secrets.token_bytes(32)
    rollkey = secrets.token_bytes(16)
    shares1, const1 = split_key(key1)
    shares3, const3 = split_key(key3)
    shares_r, const_r = split_key(rollkey)
    seed = secrets.randbits(32)
    if (seed ^ sentinel_hash) == 0:
        seed ^= 1
    seed_eff = seed ^ sentinel_hash
    progkey = secrets.randbits(32)
    block = rng.choice([256, 512, 1024])
    rollmult = rng.choice([n for n in range(33, 252) if n % 2 == 1])
    alpha_offset = rng.randrange(3, 40)
    junk_offset = rng.randrange(3, 40)

    alphabet = list(B85_BASE)
    rng.shuffle(alphabet)
    alphabet = "".join(alphabet)

    # --- lossless compression (size kom) + 5-layer cipher + Base85 ---
    compressed = lz_compress(payload)
    is_compressed = 1 if len(compressed) < len(payload) else 0
    packed = compressed if is_compressed else payload
    data = stream_xor(packed, key1, seed_eff)
    data = block_reverse(data, block)
    data = rolling_add(data, rollkey, rollmult)
    data = rotate_left(data)
    data = rc4(data, key3)
    encoded = b85_encode(data, alphabet)
    junked = []
    for i, ch in enumerate(encoded):
        junked.append(ch)
        if (i + 1) % 89 == 0:
            junked.append(JUNK_CHARS[(i // 89) % len(JUNK_CHARS)])
    junked = "".join(junked)
    k_cols = rng.randrange(5, 10)
    columns = [junked[i::k_cols] for i in range(k_cols)]
    perm = list(range(k_cols))
    rng.shuffle(perm)
    stored_cols = [columns[i] for i in perm]
    position = {col: pos for pos, col in enumerate(perm)}

    # --- VM program (random opcode, decoy, encrypted instruction) ---
    op_names = ["LOAD", "DEINT", "STRIP", "B85", "RC4", "ROTR", "UNSUB",
                "UNBLOCK", "XORSTREAM", "DECOMP", "CHECKHI", "CHECKLO", "UTF8",
                "WRITE", "HALT", "NOP", "JUNK"]
    op = dict(zip(op_names, rng.sample(range(11, 251), len(op_names))))
    checksum = fnv1a(payload)
    program = []

    def decoy():
        if rng.randrange(3) == 0:
            program.append([op[rng.choice(["NOP", "JUNK"])],
                            rng.randrange(1 << 24)])

    for col in range(k_cols):
        decoy()
        program.append([op["LOAD"], position[col]])
    for name, arg in (("DEINT", k_cols), ("STRIP", 0), ("B85", 0),
                      ("RC4", 0), ("ROTR", 0), ("UNSUB", 0), ("UNBLOCK", 0),
                      ("XORSTREAM", 0), ("DECOMP", 0), ("CHECKHI", checksum >> 16),
                      ("CHECKLO", checksum & 0xFFFF), ("UTF8", 0),
                      ("WRITE", 0), ("HALT", 0)):
        decoy()
        program.append([op[name], arg])
    packed_program = []
    for i, (opcode, arg) in enumerate(program):
        plain = (opcode << 24) | arg
        mask = (i * 2654435761 + progkey) & 0xFFFFFFFF
        packed_program.append(plain ^ mask)

    # --- data items split across 3 scripts + decoys ---
    seed1 = secrets.randbits(32)
    progkey1 = secrets.randbits(32)
    consts = [seed1, seed ^ seed1, progkey1, progkey ^ progkey1, block,
              rollmult, len(packed), const1, const3, const_r,
              alpha_offset, junk_offset, len(payload), is_compressed]
    real_items = [
        stored_cols,
        packed_program,
        [shares1, shares3, shares_r],
        [ord(c) + alpha_offset for c in alphabet],
        [ord(c) + junk_offset for c in JUNK_CHARS],
        consts,
    ]
    decoy_items = [
        ["".join(rng.choice(B85_BASE) for _ in range(rng.randrange(120, 280)))
         for _ in range(3)],
        [secrets.randbits(32) for _ in range(24)],
        [[list(secrets.token_bytes(16)), list(secrets.token_bytes(16))]],
    ]
    all_items = real_items + decoy_items
    slots = list(range(len(all_items)))
    rng.shuffle(slots)
    slot_of = {id(item): slots[i] for i, item in enumerate(all_items)}
    holder_name = rname()
    holder_codes = codes(holder_name)

    data_scripts = []
    groups = [[], [], []]
    order = list(range(len(all_items)))
    rng.shuffle(order)
    for n, idx in enumerate(order):
        groups[n % 3].append(idx)
    for group in groups:
        assigns = "".join(
            "a[b][%d]=%s;" % (slots[idx], json.dumps(all_items[idx]))
            for idx in group)
        data_scripts.append(
            "<script>(function(){var a=window,b=String.fromCharCode(%s);"
            "a[b]=a[b]||[];%s})();</script>"
            % (",".join(str(ord(c)) for c in holder_name), assigns))

    # --- final VM script (no readable strings) ---
    js = r"""
(function(){
'use strict';
function @@S@@(c){return String.fromCharCode.apply(null,c);}
@@SENTINEL_SRC@@
function @@FAKE1@@(x){var y=x^305419896;for(var i=0;i<7;i++){y=((y<<5)^(y>>>3)^i)>>>0;}return y;}
function @@FAKE2@@(x){return @@FAKE1@@(x+@@FAKECONST@@)^@@FAKE1@@(x^@@FAKECONST2@@);}
function @@WIPE@@(m){try{window[@@S@@(@@C_DOCUMENT@@)][@@S@@(@@C_BODY@@)][@@S@@(@@C_INNERHTML@@)]=m;}catch(e){}}
var @@STATE@@=@@ST_ENV@@,@@GUARD@@=0,@@START@@=0;
while(@@STATE@@!==@@ST_DONE@@&&@@GUARD@@++<10){
switch(@@STATE@@){
case @@ST_ENV@@:
  try{
    if(window.top!==window.self){@@WIPE@@(@@S@@(@@C_IFRAME_MSG@@));return;}
  }catch(e){@@WIPE@@(@@S@@(@@C_IFRAME_MSG@@));return;}
  try{
    var nv=window[@@S@@(@@C_NAVIGATOR@@)];
    if(nv&&nv[@@S@@(@@C_WEBDRIVER@@)]){@@WIPE@@(@@S@@(@@C_IFRAME_MSG@@));return;}
  }catch(e){}
  var dc=window[@@S@@(@@C_DOCUMENT@@)];
  dc[@@S@@(@@C_ADDEVENT@@)](@@S@@(@@C_CONTEXTMENU@@),function(e){e[@@S@@(@@C_PREVENT@@)]();},true);
  dc[@@S@@(@@C_ADDEVENT@@)](@@S@@(@@C_SELECTSTART@@),function(e){e[@@S@@(@@C_PREVENT@@)]();},true);
  dc[@@S@@(@@C_ADDEVENT@@)](@@S@@(@@C_COPY@@),function(e){e[@@S@@(@@C_PREVENT@@)]();},true);
  dc[@@S@@(@@C_ADDEVENT@@)](@@S@@(@@C_KEYDOWN@@),function(e){
    var k=(e[@@S@@(@@C_KEY@@)]||'')[@@S@@(@@C_TOLOWER@@)]();
    var c=e[@@S@@(@@C_CTRL@@)]||e[@@S@@(@@C_META@@)];
    if(e[@@S@@(@@C_KEY@@)]===@@S@@(@@C_F12@@)||(c&&e[@@S@@(@@C_SHIFT@@)]&&['i','j','c','k'].indexOf(k)>-1)||(c&&['u','s','p'].indexOf(k)>-1)){
      e[@@S@@(@@C_PREVENT@@)]();return false;
    }
  },true);
  @@STATE@@=@@ST_DEBUG@@;
  break;
case @@ST_DEBUG@@:
  var @@T1@@=Date.now();
  debugger;
  if(Date.now()-@@T1@@>150){@@WIPE@@(@@S@@(@@C_IFRAME_MSG@@));return;}
  @@STATE@@=@@ST_VM@@;
  break;
case @@ST_VM@@:
  @@START@@=Date.now();
  try{
  var @@HNAME@@=@@S@@(@@C_HOLDER@@);
  var @@HOLDER@@=window[@@HNAME@@];
  var @@COLS@@=@@HOLDER@@[@@SLOT_COLS@@];
  var @@PROG@@=@@HOLDER@@[@@SLOT_PROG@@];
  var @@SHARES@@=@@HOLDER@@[@@SLOT_SHARES@@];
  var @@CONSTS@@=@@HOLDER@@[@@SLOT_CONSTS@@];
  var @@ALPHA@@=@@HOLDER@@[@@SLOT_ALPHA@@].map(function(c){return c-@@CONSTS@@[10];});
  @@ALPHA@@=String.fromCharCode.apply(null,@@ALPHA@@);
  var @@JUNKSET@@={};
  @@HOLDER@@[@@SLOT_JUNK@@].forEach(function(c){@@JUNKSET@@[String.fromCharCode(c-@@CONSTS@@[11])]=1;});
  function @@RK@@(pair,konst){
    var out=[],i;
    for(i=0;i<pair[0].length;i++)out.push(pair[0][i]^pair[1][i]^konst);
    return out;
  }
  var @@KEY1@@=@@RK@@(@@SHARES@@[0],@@CONSTS@@[7]);
  var @@KEY3@@=@@RK@@(@@SHARES@@[1],@@CONSTS@@[8]);
  var @@ROLLKEY@@=@@RK@@(@@SHARES@@[2],@@CONSTS@@[9]);
  var @@SEED@@=(@@CONSTS@@[0]^@@CONSTS@@[1])>>>0;
  var @@PROGKEY@@=(@@CONSTS@@[2]^@@CONSTS@@[3])>>>0;
  var @@BLOCK@@=@@CONSTS@@[4],@@ROLLMULT@@=@@CONSTS@@[5],@@ORIGLEN@@=@@CONSTS@@[6],@@PAYLOADLEN@@=@@CONSTS@@[12];
  var src=@@SENT@@.toString(),sh=2166136261>>>0,si;
  for(si=0;si<src.length;si++){sh^=src.charCodeAt(si);sh=Math.imul(sh,16777619)>>>0;}
  @@SEED@@=(@@SEED@@^sh)>>>0;
  var @@MAP@@={},mi;
  for(mi=0;mi<@@ALPHA@@.length;mi++)@@MAP@@[@@ALPHA@@[mi]]=mi;
  var @@STACK@@=[],@@PC@@=0,@@REG@@=@@FAKE2@@(@@SEED@@),@@CHECKSUM@@=0,guard2=0;
  while(@@PC@@<@@PROG@@.length&&guard2++<2000000){
    var plain=(@@PROG@@[@@PC@@]^((Math.imul(@@PC@@,2654435761)+@@PROGKEY@@)>>>0))>>>0;
    @@PC@@++;
    var o=plain>>>24,a=plain&16777215;
    switch(o){
      case @@OP_LOAD@@: @@STACK@@.push(@@COLS@@[a]); break;
      case @@OP_DEINT@@:
        var parts=@@STACK@@.splice(@@STACK@@.length-a,a),total=0,ci,ii;
        for(ci=0;ci<a;ci++)total+=parts[ci].length;
        var joined=new Array(total);
        for(ci=0;ci<a;ci++)for(ii=0;ii<parts[ci].length;ii++)joined[ii*a+ci]=parts[ci][ii];
        @@STACK@@.push(joined.join(''));
        break;
      case @@OP_STRIP@@:
        var s1=@@STACK@@.pop(),s2='',sj;
        for(sj=0;sj<s1.length;sj++)if(!@@JUNKSET@@[s1[sj]])s2+=s1[sj];
        @@STACK@@.push(s2);
        break;
      case @@OP_B85@@:
        var enc=@@STACK@@.pop(),bytes=new Uint8Array(@@ORIGLEN@@),bi=0,gi,gj;
        for(gi=0;gi<enc.length;gi+=5){
          var v=0;
          for(gj=0;gj<5;gj++)v=v*85+@@MAP@@[enc[gi+gj]];
          for(gj=3;gj>=0;gj--){
            if(bi+gj<@@ORIGLEN@@)bytes[bi+gj]=v&255;
            v=Math.floor(v/256);
          }
          bi+=4;
        }
        @@STACK@@.push(bytes);
        break;
      case @@OP_RC4@@:
        var d=@@STACK@@[@@STACK@@.length-1],sb=[],ri,rj=0,rk;
        for(ri=0;ri<256;ri++)sb.push(ri);
        for(ri=0;ri<256;ri++){
          rj=(rj+sb[ri]+@@KEY3@@[ri%@@KEY3@@.length])&255;
          rk=sb[ri];sb[ri]=sb[rj];sb[rj]=rk;
        }
        ri=0;rj=0;
        for(var rn=0;rn<d.length;rn++){
          ri=(ri+1)&255;rj=(rj+sb[ri])&255;
          rk=sb[ri];sb[ri]=sb[rj];sb[rj]=rk;
          d[rn]^=sb[(sb[ri]+sb[rj])&255];
        }
        break;
      case @@OP_ROTR@@:
        var d2=@@STACK@@[@@STACK@@.length-1],di;
        for(di=0;di<d2.length;di++){
          var r=(di%7)+1,b=d2[di];
          d2[di]=((b>>r)|(b<<(8-r)))&255;
        }
        break;
      case @@OP_UNSUB@@:
        var d3=@@STACK@@[@@STACK@@.length-1],ui;
        for(ui=0;ui<d3.length;ui++)
          d3[ui]=(d3[ui]-((ui*@@ROLLMULT@@+@@ROLLKEY@@[ui%@@ROLLKEY@@.length])&255))&255;
        break;
      case @@OP_UNBLOCK@@:
        var d4=@@STACK@@[@@STACK@@.length-1],bs,lo,hi,tmp;
        for(bs=0;bs<d4.length;bs+=@@BLOCK@@){
          lo=bs;hi=Math.min(bs+@@BLOCK@@,d4.length)-1;
          while(lo<hi){tmp=d4[lo];d4[lo]=d4[hi];d4[hi]=tmp;lo++;hi--;}
        }
        break;
      case @@OP_XORSTREAM@@:
        var d5=@@STACK@@[@@STACK@@.length-1],st=@@SEED@@>>>0,xi;
        for(xi=0;xi<d5.length;xi++){
          st^=st<<13;st>>>=0;st^=st>>>17;st^=st<<5;st>>>=0;
          d5[xi]^=((st>>>24)&255)^@@KEY1@@[xi%@@KEY1@@.length]^((xi>>>3)&255);
        }
        break;
      case @@OP_DECOMP@@:
        var cd=@@STACK@@.pop();
        if(!@@CONSTS@@[13]){@@STACK@@.push(cd);}
        else{
          var ob=new Uint8Array(@@PAYLOADLEN@@),ip=0,oo=0;
          while(oo<@@PAYLOADLEN@@){
            var fl=cd[ip++];
            for(var bt=0;bt<8&&oo<@@PAYLOADLEN@@;bt++){
              if(fl&(1<<bt)){
                var of2=((cd[ip]<<8)|cd[ip+1])+1,ln=cd[ip+2]+3;
                ip+=3;
                var st2=oo-of2;
                for(var qq=0;qq<ln;qq++){ob[oo]=ob[st2+qq];oo++;}
              }else{ob[oo++]=cd[ip++];}
            }
          }
          @@STACK@@.push(ob);
        }
        break;
      case @@OP_CHECKHI@@:
        var d6=@@STACK@@[@@STACK@@.length-1],h=2166136261>>>0,qi;
        for(qi=0;qi<d6.length;qi++){h^=d6[qi];h=Math.imul(h,16777619)>>>0;}
        @@CHECKSUM@@=h;
        if((h>>>16)!==a)throw new Error('x');
        break;
      case @@OP_CHECKLO@@:
        if((@@CHECKSUM@@&65535)!==a)throw new Error('x');
        break;
      case @@OP_UTF8@@:
        var ub=@@STACK@@.pop(),out=[],up=0;
        while(up<ub.length){
          var c0=ub[up++],cp;
          if(c0<128)cp=c0;
          else if((c0&224)===192)cp=((c0&31)<<6)|(ub[up++]&63);
          else if((c0&240)===224)cp=((c0&15)<<12)|((ub[up++]&63)<<6)|(ub[up++]&63);
          else cp=((c0&7)<<18)|((ub[up++]&63)<<12)|((ub[up++]&63)<<6)|(ub[up++]&63);
          if(cp>65535){
            cp-=65536;
            out.push(String.fromCharCode(55296+(cp>>10),56320+(cp&1023)));
          }else out.push(String.fromCharCode(cp));
        }
        @@STACK@@.push(out.join(''));
        break;
      case @@OP_WRITE@@:
        if(Date.now()-@@START@@>12000)throw new Error('x');
        try{delete window[@@HNAME@@];}catch(e){}
        window[@@S@@(@@C_DOCUMENT@@)][@@S@@(@@C_WRITE@@)](@@STACK@@.pop());
        break;
      case @@OP_HALT@@: @@PC@@=@@PROG@@.length; break;
      default: @@REG@@=(Math.imul(@@REG@@,31)+a)>>>0; break;
    }
  }
  }catch(err){
    try{
      var el=window[@@S@@(@@C_DOCUMENT@@)][@@S@@(@@C_GETELEMENT@@)](@@S@@(@@C_LOADID@@));
      if(el)el[@@S@@(@@C_TEXTCONTENT@@)]=@@S@@(@@C_ERROR_MSG@@);
    }catch(e){}
  }
  @@STATE@@=@@ST_DONE@@;
  break;
default:
  @@STATE@@=@@ST_DONE@@;
  break;
}
}
})();
"""
    js = "\n".join(line.strip() for line in js.splitlines() if line.strip())
    iframe_msg = ('<div style="font-family:sans-serif;background:#05070d;'
                  'color:#fff;min-height:100vh;display:flex;align-items:'
                  'center;justify-content:center;text-align:center;'
                  'padding:24px">Blocked. Direct browser (Chrome) e '
                  'open koro.</div>')
    string_map = {
        "C_DOCUMENT": "document", "C_BODY": "body",
        "C_INNERHTML": "innerHTML", "C_NAVIGATOR": "navigator",
        "C_WEBDRIVER": "webdriver", "C_ADDEVENT": "addEventListener",
        "C_CONTEXTMENU": "contextmenu", "C_SELECTSTART": "selectstart",
        "C_COPY": "copy", "C_KEYDOWN": "keydown", "C_PREVENT":
        "preventDefault", "C_KEY": "key", "C_TOLOWER": "toLowerCase",
        "C_CTRL": "ctrlKey", "C_META": "metaKey", "C_SHIFT": "shiftKey",
        "C_F12": "F12", "C_WRITE": "write",
        "C_GETELEMENT": "getElementById", "C_TEXTCONTENT": "textContent",
        "C_HOLDER": holder_name, "C_LOADID": names["LOADID"],
        "C_IFRAME_MSG": iframe_msg,
        "C_ERROR_MSG": "Protected file error: file modified / corrupted.",
    }
    states = rng.sample(range(100, 900), 4)
    js = js.replace("@@SENTINEL_SRC@@", sentinel_src)
    js = js.replace("@@FAKECONST@@", str(secrets.randbits(24)))
    js = js.replace("@@FAKECONST2@@", str(secrets.randbits(24)))
    for token, value in (("ST_ENV", states[0]), ("ST_DEBUG", states[1]),
                         ("ST_VM", states[2]), ("ST_DONE", states[3])):
        js = js.replace("@@%s@@" % token, str(value))
    slot_tokens = ("SLOT_COLS", "SLOT_PROG", "SLOT_SHARES", "SLOT_ALPHA",
                   "SLOT_JUNK", "SLOT_CONSTS")
    for token, item in zip(slot_tokens, real_items):
        js = js.replace("@@%s@@" % token, str(slot_of[id(item)]))
    for token, text in string_map.items():
        js = js.replace("@@%s@@" % token, codes(text))
    for name in op_names:
        js = js.replace("@@OP_%s@@" % name, str(op[name]))
    for token, name in names.items():
        js = js.replace("@@%s@@" % token, name)
    assert "@@" not in js, "unreplaced template token"

    marker = "<!--ARX2:%s-->" % secrets.token_hex(4)
    owner_label = ("@" + BRAND_OWNER_USERNAME) if BRAND_OWNER_USERNAME \
        else ("Admin ID: %d" % OWNER_ID)
    bot_label = ("@" + BRAND_BOT_USERNAME) if BRAND_BOT_USERNAME else BOT_NAME
    sec_hash = "".join(rng.choice(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
        for _ in range(32))
    sig_chars = "👿🔥🥵💀❌π÷£=+&^%*~#@ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    signature = "".join(rng.choice(sig_chars) for _ in range(80))
    banner = (
        "<!--\n"
        "╔══════════════════════════════════════════════════════════════╗\n"
        "║ 🔒 %s - DO NOT MODIFY\n"
        "║══════════════════════════════════════════════════════════════║\n"
        "║  Obfuscated By: %s\n"
        "║  Telegram Bot: %s\n"
        "║  Timestamp: %s\n"
        "║  Security Hash: %s\n"
        "╚══════════════════════════════════════════════════════════════╝\n"
        "-->\n"
        "<!-- CIPHER_SIGNATURE: %s -->\n"
        % (BRAND_NAME, owner_label, bot_label,
           time.strftime("%Y-%m-%d %H:%M:%S"), sec_hash, signature))
    page_title = extract_title(html) if KEEP_ORIGINAL_TITLE else "Protected"
    out = (
        "<!DOCTYPE html>\n" + banner + "<html lang=\"en\">\n<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
        "<title>" + page_title + "</title>\n" + marker + "\n"
        "<style>html,body{margin:0;background:#05070d;color:#fff;"
        "font-family:sans-serif}#" + names["LOADID"] + "{min-height:100vh;"
        "display:flex;align-items:center;justify-content:center;"
        "font-size:16px}</style>\n"
        "</head>\n<body>\n"
        "<div id=\"" + names["LOADID"] + "\">\U0001F512 Loading...</div>\n"
        + "\n".join(data_scripts) + "\n"
        "<script>" + js + "</script>\n"
        "</body>\n</html>\n"
    )
    return out.encode("utf-8")


def size_line(out_size, orig_size):
    if orig_size:
        saved = (1 - out_size / orig_size) * 100
        return ("📦 𝗦𝗶𝘇𝗲: %.1f KB (Original: %.1f KB, %s%.0f%%)"
                % (out_size / 1024.0, orig_size / 1024.0,
                   "Saved " if saved >= 0 else "Boro +", abs(saved)))
    return "📦 𝗦𝗶𝘇𝗲: %.1f KB" % (out_size / 1024.0)


def success_caption(out_name, out_size, orig_size=None):
    return (
        "✅ 𝗢𝗯𝗳𝘂𝘀𝗰𝗮𝘁𝗶𝗼𝗻 𝗦𝘂𝗰𝗰𝗲𝘀𝘀𝗳𝘂𝗹! (𝗛𝗔𝗥𝗗 𝗠𝗢𝗗𝗘 𝘃𝟯)\n\n"
        "📁 𝗙𝗶𝗹𝗲: " + out_name + "\n"
        + size_line(out_size, orig_size) + "\n\n" +
        "🛡️ 𝗣𝗿𝗼𝘁𝗲𝗰𝘁𝗲𝗱 𝘄𝗶𝘁𝗵:\n"
        "  • 🚫 Right Click Block\n"
        "  • ⌨️ Keyboard Block\n"
        "  • 🔍 DevTools Detection\n"
        "  • 📋 Select/Copy Block\n"
        "  • 🧹 Console Clear\n"
        "  • 🛡️ Anti-Scraping\n"
        "  • 🖼️ Iframe/Sandbox Detection\n"
        "  • 🎨 VM Obfuscation Engine\n"
        "  • 🔐 5-Layer Cipher + Custom Base85\n"
        "  • 🗜️ Lossless Compression (Size Optimized)\n"
        "  • 🧬 Anti-Tamper + Anti-Debug\n"
        "  • 🎲 Per-File Random Key/Opcode\n"
        "  • 🌐 Pro Obfuscation\n\n\n"
        "🔒 Your HTML code is now protected!\n\n"
        "⚠️ Disclaimer: HTML, CSS and JavaScript are wrapped together "
        "inside a secure multi-script VM output. Direct Chrome-e open koro. "
        "File beautify/minify korle anti-tamper-e cholbe na."
    )


# =====================================================================
#  TELEGRAM API + ADMIN PANEL  (sudhu stdlib - requests lagbe na)
#  Network fix: DNS fail hole (No address associated with hostname)
#  bot crash korbe na - DoH diye IP ber kore SNI fallback-e connect
#  korbe, tao na hole auto-retry korte thakbe jotokkhon internet ashe.
# =====================================================================
class _SNIConnection(http.client.HTTPSConnection):
    """IP diye connect, kintu TLS SNI + certificate check asol hostname-e."""

    def connect(self):
        sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._context.wrap_socket(
            sock, server_hostname="api.telegram.org")


class Telegram:
    def __init__(self, token):
        self.token = token
        self.base = "https://api.telegram.org/bot" + token
        self.use_fallback = False
        self._fallback_ip = None

    # ---------- DNS-over-HTTPS diye Telegram IP ber kora ----------
    def _doh_resolve(self):
        endpoints = [
            "https://1.1.1.1/dns-query?name=api.telegram.org&type=A",
            "https://8.8.8.8/resolve?name=api.telegram.org&type=A",
        ]
        for url in endpoints:
            try:
                req = urllib.request.Request(
                    url, headers={"Accept": "application/dns-json"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    data = json.loads(r.read().decode("utf-8"))
                for ans in data.get("Answer", []):
                    if ans.get("type") == 1 and ans.get("data"):
                        return ans["data"]
            except Exception:
                continue
        return None

    def _request_fallback(self, http_method, path, body, content_type,
                          timeout):
        ips = []
        if self._fallback_ip:
            ips.append(self._fallback_ip)
        else:
            ip = self._doh_resolve()
            if ip:
                ips.append(ip)
            ips += ["149.154.167.220", "149.154.167.219"]
        last_err = None
        for ip in ips:
            conn = None
            try:
                conn = _SNIConnection(
                    ip, 443, timeout=timeout,
                    context=ssl.create_default_context())
                headers = {"Host": "api.telegram.org",
                           "User-Agent": "ARX-Obfuscation-Bot"}
                if content_type:
                    headers["Content-Type"] = content_type
                if body is not None:
                    headers["Content-Length"] = str(len(body))
                conn.request(http_method, path, body=body, headers=headers)
                resp = conn.getresponse()
                data = resp.read()
                self._fallback_ip = ip
                return resp.status, data
            except Exception as e:
                last_err = e
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
        raise urllib.error.URLError(last_err)

    def _request(self, http_method, path, body=None, content_type=None,
                 timeout=35):
        """(status, body_bytes) ferot dey. DNS fail hole auto fallback."""
        if not self.use_fallback:
            try:
                headers = {"User-Agent": "ARX-Obfuscation-Bot"}
                if content_type:
                    headers["Content-Type"] = content_type
                req = urllib.request.Request(
                    "https://api.telegram.org" + path, data=body,
                    headers=headers, method=http_method)
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()
            except urllib.error.URLError as e:
                reason = getattr(e, "reason", e)
                if isinstance(reason, socket.gaierror):
                    print("⚠️ DNS problem (api.telegram.org resolve hocche "
                          "na). IP fallback diye try korchi...")
                    self.use_fallback = True
                else:
                    raise
        try:
            return self._request_fallback(http_method, path, body,
                                          content_type, timeout)
        except Exception:
            # porer attempt-e abar normal DNS diye try hobe
            self.use_fallback = False
            self._fallback_ip = None
            raise

    def call(self, method, params=None, timeout=35):
        body = json.dumps(params or {}).encode("utf-8")
        status, data = self._request(
            "POST", "/bot%s/%s" % (self.token, method), body,
            "application/json", timeout)
        try:
            parsed = json.loads(data.decode("utf-8"))
        except Exception:
            parsed = {}
        if status >= 400 or not parsed.get("ok", False):
            desc = parsed.get("description") or data[:200]
            raise RuntimeError("Telegram %s error %s: %s"
                               % (method, status, desc))
        return parsed

    def send_message(self, chat_id, text, markup=None):
        params = {"chat_id": chat_id, "text": text}
        if markup:
            params["reply_markup"] = markup
        return self.call("sendMessage", params)

    def edit_message(self, chat_id, message_id, text, markup=None):
        params = {"chat_id": chat_id, "message_id": message_id, "text": text}
        if markup:
            params["reply_markup"] = markup
        return self.call("editMessageText", params)

    def answer_callback(self, callback_id, text=None, alert=False):
        params = {"callback_query_id": callback_id}
        if text:
            params["text"] = text
            params["show_alert"] = alert
        try:
            return self.call("answerCallbackQuery", params)
        except Exception:
            return None

    def copy_message(self, chat_id, from_chat_id, message_id):
        return self.call("copyMessage", {
            "chat_id": chat_id, "from_chat_id": from_chat_id,
            "message_id": message_id})

    def delete_message(self, chat_id, message_id):
        try:
            self.call("deleteMessage",
                      {"chat_id": chat_id, "message_id": message_id})
        except Exception:
            pass

    def download_file(self, file_id, max_bytes):
        info = self.call("getFile", {"file_id": file_id})
        path = info["result"]["file_path"]
        status, data = self._request(
            "GET", "/file/bot%s/%s" % (self.token, path), None, None, 60)
        if status >= 400:
            raise RuntimeError("File download error %s" % status)
        if len(data) > max_bytes:
            raise ValueError("file too large")
        return data

    def send_document(self, chat_id, filename, data, caption="",
                      content_type="text/html", markup=None):
        boundary = "----ARX" + secrets.token_hex(12)
        parts = []
        fields = [("chat_id", str(chat_id)), ("caption", caption)]
        if markup:
            fields.append(("reply_markup", json.dumps(markup)))
        for field, value in fields:
            parts.append(("--" + boundary + "\r\n"
                          "Content-Disposition: form-data; name=\"%s\"\r\n\r\n"
                          "%s\r\n" % (field, value)).encode("utf-8"))
        parts.append(("--" + boundary + "\r\n"
                      "Content-Disposition: form-data; name=\"document\"; "
                      "filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
                      % (filename.replace('"', ""), content_type)
                      ).encode("utf-8"))
        parts.append(data)
        parts.append(("\r\n--" + boundary + "--\r\n").encode("utf-8"))
        status, resp = self._request(
            "POST", "/bot%s/sendDocument" % self.token, b"".join(parts),
            "multipart/form-data; boundary=" + boundary, 120)
        parsed = json.loads(resp.decode("utf-8"))
        if status >= 400 or not parsed.get("ok", False):
            raise RuntimeError("sendDocument error %s: %s"
                               % (status, parsed.get("description")))
        return parsed


def wait_for_connection(tg):
    """Startup-e network na thakle crash na kore auto-retry kore.
    Token vul (401) / onno jaygay bot cholche (409) hole None ferot dey."""
    attempt = 0
    while True:
        attempt += 1
        try:
            return tg.call("getMe")["result"]
        except RuntimeError as e:
            msg = str(e)
            if "401" in msg:
                print("❌ 401: Bot token vul / revoke kora. "
                      "@BotFather theke notun token nao.")
                return None
            if "409" in msg:
                print("❌ 409: Ei bot onno jaygay already cholche. "
                      "Age oita bondho koro.")
                return None
            print("⚠️ Telegram server error:", msg)
        except Exception as e:
            print("⚠️ Internet/DNS problem (attempt %d): %s" % (attempt, e))
            if attempt == 1 or attempt % 5 == 0:
                print("   Check koro: 1) Phone-e internet ON ache kina "
                      "2) WiFi/mobile data bodle dekho "
                      "3) VPN thakle OFF/ON kore dekho "
                      "4) Private DNS OFF kore dekho "
                      "(Settings > Network > Private DNS)")
                print("   Bot bondho hobe na, nije nije abar try korbe...")
        time.sleep(min(5 + attempt * 2, 20))


# =====================================================================
#  DATA STORE  (user list, ban, stats, settings - JSON file-e save hoy)
# =====================================================================
try:
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
except Exception:
    _SCRIPT_DIR = os.getcwd()
DATA_FILE = os.environ.get("DATA_FILE") or os.path.join(
    os.environ.get("DATA_DIR") or _SCRIPT_DIR, "arx_obf_bot_data.json")
DATA = {"users": {}, "total_obf": 0, "maintenance": False,
        "new_user_alert": True}
START_TIME = time.time()
AWAITING = {}        # admin_id -> "broadcast" / "ban" / "unban"
PENDING_BC = {}      # admin_id -> (from_chat_id, message_id)


def load_data():
    global DATA
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        for key in DATA:
            if key in saved:
                DATA[key] = saved[key]
    except Exception:
        pass
    return DATA


def save_data():
    try:
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(DATA, f, ensure_ascii=False, indent=1)
        os.replace(tmp, DATA_FILE)
    except Exception as e:
        print("[data save warning]", e)


def is_admin(user_id):
    return user_id in ADMIN_IDS


def is_banned(user_id):
    return bool(DATA["users"].get(str(user_id), {}).get("banned"))


def register_user(tg, user):
    """User-ke registry-te add/update kore. Notun hole admin-ke alert."""
    if not user or not user.get("id"):
        return False
    uid = str(user["id"])
    now = time.strftime("%Y-%m-%d %H:%M")
    name = " ".join(x for x in (user.get("first_name"),
                                user.get("last_name")) if x) or "User"
    entry = DATA["users"].get(uid)
    is_new = entry is None
    if is_new:
        entry = {"name": name, "username": user.get("username") or "",
                 "first_seen": now, "last_seen": now, "obf_count": 0,
                 "banned": False}
        DATA["users"][uid] = entry
    else:
        entry["name"] = name
        entry["username"] = user.get("username") or entry.get("username", "")
        entry["last_seen"] = now
    save_data()
    if is_new and DATA.get("new_user_alert") and not is_admin(user["id"]):
        uname = "@" + entry["username"] if entry["username"] else "no username"
        for admin_id in ADMIN_IDS:
            try:
                tg.send_message(
                    admin_id,
                    "🆕 New User!\n👤 %s (%s)\n🆔 ID: %s\n👥 Total users: %d"
                    % (name, uname, uid, len(DATA["users"])))
            except Exception:
                pass
    return is_new


# =====================================================================
#  BUTTONS / MENUS
# =====================================================================
def btn(text, data=None, url=None):
    b = {"text": text}
    if url:
        b["url"] = url
    else:
        b["callback_data"] = data
    return b


def main_menu(user_id):
    rows = [
        [btn("🛡️ Obfuscate HTML", "obf"), btn("👑 Owner", "owner")],
        [btn("📊 My Stats", "mystats"), btn("ℹ️ Help", "help")],
    ]
    if is_admin(user_id):
        rows.append([btn("🔐 Admin Panel", "admin")])
    return {"inline_keyboard": rows}


def admin_menu():
    maint = "ON 🔴" if DATA.get("maintenance") else "OFF 🟢"
    alert = "ON 🔔" if DATA.get("new_user_alert") else "OFF 🔕"
    return {"inline_keyboard": [
        [btn("📢 Broadcast All Users", "adm_broadcast")],
        [btn("👥 All Users", "adm_users"),
         btn("📄 Export User IDs", "adm_export")],
        [btn("📊 Bot Stats", "adm_stats")],
        [btn("🚫 Ban User", "adm_ban"), btn("✅ Unban User", "adm_unban")],
        [btn("🔧 Maintenance: " + maint, "adm_maint")],
        [btn("🆕 New User Alert: " + alert, "adm_alert")],
        [btn("🔙 Main Menu", "back")],
    ]}


def back_menu():
    return {"inline_keyboard": [[btn("🔙 Back", "back")]]}


def owner_menu():
    return {"inline_keyboard": [
        [btn("👑 Contact Owner", url="tg://user?id=%d" % OWNER_ID)],
        [btn("🔙 Back", "back")],
    ]}


def start_text(user_id):
    text = (
        "🛡️ " + BOT_NAME + " v3.3 HARD MODE\n\n"
        "Welcome! Nicher button use koro, othoba sorasori .html file "
        "pathiye dao - hard-obfuscated protected file ferot pabe.\n\n"
        "✅ 5-Layer Cipher + Custom Base85 + VM Engine\n"
    "✅ Lossless Compression - output size onek kom, main panel hubuhu thik\n"
        "✅ Anti-Tamper + Anti-Debug + DevTools Block\n"
        "✅ Right Click / Keyboard / Copy Block\n\n"
        "📌 Max file: %d MB | Output direct Chrome-e open korte hobe."
        % MAX_FILE_MB)
    if is_admin(user_id):
        text += "\n\n👑 Tumi Admin - Admin Panel button niche ache."
    return text


HELP_TEXT = (
    "ℹ️ Help\n\n"
    "1. 🛡️ Obfuscate HTML button chapba\n"
    "2. Tomar .html file ta document hisebe pathaba\n"
    "3. Bot obfuscated file ferot dibe\n"
    "4. Output file direct Chrome-e open korba\n\n"
    "⚠️ Iframe/preview te cholbe na. File beautify/minify korle "
    "anti-tamper-e cholbe na. DevTools khola thakle block dekhabe.\n\n"
    "Commands: /start /obf /owner /mystats /help"
)

OBF_TEXT = (
    "🛡️ Obfuscate HTML\n\n"
    "Ekhon tomar .html file ta pathao (document hisebe, text hisebe na).\n"
    "Max size: %d MB.\n\n"
    "File memory-te process hoy, disk-e save hoy na." % MAX_FILE_MB
)

OWNER_TEXT = (
    "👑 Owner\n\n"
    "Ei bot-er owner/admin-er sathe contact korte nicher button chapba.\n"
    "🆔 Owner ID: %d" % OWNER_ID
)


def mystats_text(user_id):
    u = DATA["users"].get(str(user_id), {})
    return ("📊 My Stats\n\n"
            "🆔 Tomar ID: %s\n"
            "👤 Name: %s\n"
            "🛡️ Obfuscate korecho: %d ta file\n"
            "📅 Join: %s"
            % (user_id, u.get("name", "User"), u.get("obf_count", 0),
               u.get("first_seen", "-")))


def uptime_text():
    sec = int(time.time() - START_TIME)
    d, sec = divmod(sec, 86400)
    h, sec = divmod(sec, 3600)
    m, s = divmod(sec, 60)
    return "%dd %dh %dm %ds" % (d, h, m, s)


def stats_text():
    users = DATA["users"]
    banned = sum(1 for u in users.values() if u.get("banned"))
    return ("📊 Bot Stats\n\n"
            "👥 Total Users: %d\n"
            "🚫 Banned: %d\n"
            "🛡️ Total Obfuscation: %d\n"
            "🔧 Maintenance: %s\n"
            "⏱️ Uptime: %s"
            % (len(users), banned, DATA.get("total_obf", 0),
               "ON 🔴" if DATA.get("maintenance") else "OFF 🟢",
               uptime_text()))


def admin_panel_text():
    return ("🔐 Admin Panel\n\n"
            "👥 Users: %d | 🛡️ Obfuscation: %d\n"
            "🔧 Maintenance: %s\n\n"
            "Nicher button diye control koro."
            % (len(DATA["users"]), DATA.get("total_obf", 0),
               "ON 🔴" if DATA.get("maintenance") else "OFF 🟢"))


def users_chunks():
    users = sorted(DATA["users"].items(),
                   key=lambda kv: kv[1].get("first_seen", ""))
    lines = ["👥 All Users (%d)" % len(users), ""]
    for i, (uid, u) in enumerate(users, 1):
        uname = "@" + u["username"] if u.get("username") else "-"
        lines.append("%d. %s (%s)\n    🆔 %s | 🛡️ %d%s"
                     % (i, u.get("name", "User"), uname, uid,
                        u.get("obf_count", 0),
                        " | 🚫 BANNED" if u.get("banned") else ""))
    chunks, cur = [], ""
    for line in lines:
        if len(cur) + len(line) + 1 > 3500 and cur:
            chunks.append(cur)
            cur = line
        else:
            cur = cur + "\n" + line if cur else line
    if cur:
        chunks.append(cur)
    return chunks or ["👥 Kono user nai ekhono."]


def safe_edit(tg, chat_id, message_id, text, markup=None):
    try:
        tg.edit_message(chat_id, message_id, text, markup)
    except Exception:
        try:
            tg.send_message(chat_id, text, markup)
        except Exception:
            pass


# =====================================================================
#  OBFUSCATE HANDLER
# =====================================================================
def handle_document(tg, chat_id, user_id, doc):
    name = doc.get("file_name") or "panel.html"
    size = doc.get("file_size") or 0
    if not name.lower().endswith((".html", ".htm")):
        tg.send_message(chat_id, "❌ Sudhu .html / .htm file pathao.",
                        main_menu(user_id))
        return
    if size > MAX_FILE_MB * 1024 * 1024:
        tg.send_message(chat_id, "❌ File %d MB-er boro. Choto file pathao."
                        % MAX_FILE_MB, main_menu(user_id))
        return

    progress = tg.send_message(chat_id, "⏳ Hard obfuscating... ektu wait koro.")
    progress_id = progress.get("result", {}).get("message_id")
    try:
        raw = tg.download_file(doc["file_id"], MAX_FILE_MB * 1024 * 1024)
        if already_obfuscated(raw):
            tg.send_message(chat_id, "⚠️ Ei file ta already obfuscated. "
                                     "Original HTML file ta pathao.",
                            main_menu(user_id))
            return
        out = obfuscate_html(raw)
        stem = re.sub(r"\.(html|htm)$", "", name, flags=re.IGNORECASE)
        stem = re.sub(r"[\\/:*?\"<>|]", "_", stem).strip() or "panel"
        out_name = stem + " obf.html"
        tg.send_document(chat_id, out_name, out,
                         success_caption(out_name, len(out), len(raw)))
        DATA["total_obf"] = DATA.get("total_obf", 0) + 1
        entry = DATA["users"].get(str(user_id))
        if entry is not None:
            entry["obf_count"] = entry.get("obf_count", 0) + 1
        save_data()
        print("[OK] %s -> %s (%.1f KB) user=%s"
              % (name, out_name, len(out) / 1024, user_id))
        tg.send_message(chat_id, "✅ Done! Aro file obfuscate korte pathao.",
                        main_menu(user_id))
    except Exception as e:
        print("[ERROR]", e)
        tg.send_message(chat_id, "❌ Obfuscation fail holo: %s" % e,
                        main_menu(user_id))
    finally:
        if progress_id:
            tg.delete_message(chat_id, progress_id)


# =====================================================================
#  ADMIN ACTIONS
# =====================================================================
def eligible_broadcast_users():
    return [int(uid) for uid, u in DATA["users"].items()
            if not u.get("banned")]


def do_broadcast(tg, admin_chat, from_chat_id, message_id):
    targets = eligible_broadcast_users()
    ok = fail = 0
    for uid in targets:
        try:
            tg.copy_message(uid, from_chat_id, message_id)
            ok += 1
        except Exception:
            fail += 1
        time.sleep(0.04)
    tg.send_message(
        admin_chat,
        "📢 Broadcast Complete!\n\n✅ Success: %d\n❌ Failed: %d\n👥 Total: %d"
        % (ok, fail, len(targets)), admin_menu())
    print("[BROADCAST] ok=%d fail=%d" % (ok, fail))


def resolve_user_ref(text):
    text = (text or "").strip()
    if text.isdigit():
        return int(text)
    if text.startswith("@"):
        uname = text[1:].lower()
        for uid, u in DATA["users"].items():
            if (u.get("username") or "").lower() == uname:
                return int(uid)
    return None


def set_ban(tg, admin_chat, target_id, banned):
    if target_id in ADMIN_IDS:
        tg.send_message(admin_chat, "⛔ Admin-ke ban kora jabe na.",
                        admin_menu())
        return
    uid = str(target_id)
    entry = DATA["users"].get(uid)
    if entry is None:
        if not banned:
            tg.send_message(admin_chat, "❌ Ei user bot-e nai: %s" % uid,
                            admin_menu())
            return
        entry = {"name": "Unknown", "username": "", "first_seen": "-",
                 "last_seen": "-", "obf_count": 0, "banned": False}
        DATA["users"][uid] = entry
    entry["banned"] = banned
    save_data()
    tg.send_message(
        admin_chat,
        "%s User %s (%s) %s kora hoyeche."
        % ("🚫" if banned else "✅", entry.get("name", "User"), uid,
           "BAN" if banned else "UNBAN"), admin_menu())
    try:
        tg.send_message(target_id,
                        "🚫 Tumi ei bot theke banned." if banned
                        else "✅ Tomar ban tule neya hoyeche. /start dao.")
    except Exception:
        pass


def start_broadcast_prompt(tg, chat_id, admin_id):
    AWAITING[admin_id] = "broadcast"
    tg.send_message(
        chat_id,
        "📢 Broadcast\n\n"
        "Je message ta sob user-ke pathate chao, seta ekhon pathao "
        "(text / photo / video / document - sob cholbe).\n\n"
        "Cancel korte /cancel dao.\n"
        "👥 Pabe: %d jon user" % len(eligible_broadcast_users()))


# =====================================================================
#  MESSAGE / CALLBACK HANDLERS
# =====================================================================
def handle_message(tg, msg, last_use):
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    chat_type = chat.get("type", "private")
    user = msg.get("from") or {}
    user_id = user.get("id")
    if chat_id is None or user_id is None:
        return
    register_user(tg, user)
    text = (msg.get("text") or "").strip()
    admin = is_admin(user_id)

    if is_banned(user_id) and not admin:
        tg.send_message(chat_id, "🚫 Tumi ei bot theke banned.")
        return
    if DATA.get("maintenance") and not admin:
        tg.send_message(chat_id,
                        "🔧 Bot ekhon maintenance-e ache. Ektu pore try koro.",
                        owner_menu())
        return

    # Admin awaiting input (broadcast / ban / unban)
    if admin and user_id in AWAITING:
        action = AWAITING[user_id]
        if text.lower() == "/cancel":
            del AWAITING[user_id]
            PENDING_BC.pop(user_id, None)
            tg.send_message(chat_id, "❌ Cancel kora hoyeche.", admin_menu())
            return
        if action == "broadcast" and not text.startswith("/"):
            del AWAITING[user_id]
            PENDING_BC[user_id] = (chat_id, msg.get("message_id"))
            count = len(eligible_broadcast_users())
            tg.send_message(
                chat_id,
                "📢 Broadcast confirm koro\n\n"
                "Ei message ta %d jon user-ke pathano hobe." % count,
                {"inline_keyboard": [
                    [btn("✅ Send Broadcast", "bc_confirm"),
                     btn("❌ Cancel", "bc_cancel")]]})
            return
        if action in ("ban", "unban") and text and not text.startswith("/"):
            del AWAITING[user_id]
            target = resolve_user_ref(text)
            if target is None:
                tg.send_message(chat_id,
                                "❌ Sothik User ID / @username dao.",
                                admin_menu())
            else:
                set_ban(tg, chat_id, target, action == "ban")
            return
        # onno command ashle awaiting cancel kore normal process
        del AWAITING[user_id]

    if text.startswith(("/start", "/help")) and text.split()[0] in (
            "/start", "/help"):
        if text.startswith("/help"):
            tg.send_message(chat_id, HELP_TEXT, main_menu(user_id))
        else:
            tg.send_message(chat_id, start_text(user_id), main_menu(user_id))
    elif text.startswith("/obf"):
        tg.send_message(chat_id, OBF_TEXT, back_menu())
    elif text.startswith("/owner"):
        tg.send_message(chat_id, OWNER_TEXT, owner_menu())
    elif text.startswith("/mystats"):
        tg.send_message(chat_id, mystats_text(user_id), back_menu())
    elif text.startswith("/cancel"):
        AWAITING.pop(user_id, None)
        PENDING_BC.pop(user_id, None)
        tg.send_message(chat_id, "❌ Cancel kora hoyeche.", main_menu(user_id))
    elif text.startswith(("/admin", "/broadcast", "/users", "/stats",
                           "/ban", "/unban", "/maintenance")):
        if not admin:
            tg.send_message(chat_id, "⛔ Ei command sudhu Admin-er jonno.")
            return
        if chat_type != "private":
            tg.send_message(chat_id, "🔐 Admin Panel private chat-e use koro.")
            return
        parts = text.split()
        cmd = parts[0].lower()
        if cmd == "/admin":
            tg.send_message(chat_id, admin_panel_text(), admin_menu())
        elif cmd == "/broadcast":
            start_broadcast_prompt(tg, chat_id, user_id)
        elif cmd == "/users":
            for chunk in users_chunks():
                tg.send_message(chat_id, chunk)
            tg.send_message(chat_id, "🔐 Admin Panel", admin_menu())
        elif cmd == "/stats":
            tg.send_message(chat_id, stats_text(), admin_menu())
        elif cmd == "/maintenance":
            DATA["maintenance"] = not DATA.get("maintenance")
            save_data()
            tg.send_message(chat_id, admin_panel_text(), admin_menu())
        elif cmd in ("/ban", "/unban"):
            banned = cmd == "/ban"
            if len(parts) > 1:
                target = resolve_user_ref(parts[1])
                if target is None:
                    tg.send_message(chat_id, "❌ Sothik ID dao. Example: "
                                             "/ban 123456789", admin_menu())
                else:
                    set_ban(tg, chat_id, target, banned)
            else:
                AWAITING[user_id] = "ban" if banned else "unban"
                tg.send_message(chat_id,
                                "%s Je user-ke %s korte chao, tar User ID / "
                                "@username pathao. Cancel: /cancel"
                                % ("🚫" if banned else "✅",
                                   "BAN" if banned else "UNBAN"))
    elif msg.get("document"):
        now = time.time()
        if now - last_use.get(user_id, 0) < 3:
            tg.send_message(chat_id, "⏳ Ektu wait kore abar pathao.")
            return
        last_use[user_id] = now
        handle_document(tg, chat_id, user_id, msg["document"])
    elif text:
        tg.send_message(chat_id,
                        "📁 .html file document hisebe pathao, othoba "
                        "nicher button use koro.", main_menu(user_id))


def handle_callback(tg, cb):
    user = cb.get("from") or {}
    user_id = user.get("id")
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    chat_type = chat.get("type", "private")
    message_id = msg.get("message_id")
    data = cb.get("data") or ""
    if user_id is None or chat_id is None:
        tg.answer_callback(cb.get("id"))
        return
    register_user(tg, user)
    admin = is_admin(user_id)

    if is_banned(user_id) and not admin:
        tg.answer_callback(cb["id"], "🚫 Tumi banned.", alert=True)
        return
    if DATA.get("maintenance") and not admin and data != "owner":
        tg.answer_callback(cb["id"], "🔧 Maintenance cholche.", alert=True)
        return

    admin_only = data.startswith("adm_") or data in (
        "admin", "bc_confirm", "bc_cancel")
    if admin_only and not admin:
        tg.answer_callback(cb["id"], "⛔ Sudhu Admin-er jonno.", alert=True)
        return
    if admin_only and chat_type != "private":
        tg.answer_callback(cb["id"], "🔐 Private chat-e use koro.",
                           alert=True)
        return
    tg.answer_callback(cb["id"])

    if data == "back":
        safe_edit(tg, chat_id, message_id, start_text(user_id),
                  main_menu(user_id))
    elif data == "obf":
        safe_edit(tg, chat_id, message_id, OBF_TEXT, back_menu())
    elif data == "owner":
        safe_edit(tg, chat_id, message_id, OWNER_TEXT, owner_menu())
    elif data == "help":
        safe_edit(tg, chat_id, message_id, HELP_TEXT, back_menu())
    elif data == "mystats":
        safe_edit(tg, chat_id, message_id, mystats_text(user_id), back_menu())
    elif data == "admin":
        safe_edit(tg, chat_id, message_id, admin_panel_text(), admin_menu())
    elif data == "adm_stats":
        safe_edit(tg, chat_id, message_id, stats_text(), admin_menu())
    elif data == "adm_users":
        chunks = users_chunks()
        safe_edit(tg, chat_id, message_id, chunks[0],
                  admin_menu() if len(chunks) == 1 else None)
        for chunk in chunks[1:]:
            tg.send_message(chat_id, chunk)
        if len(chunks) > 1:
            tg.send_message(chat_id, "🔐 Admin Panel", admin_menu())
    elif data == "adm_export":
        ids = sorted(DATA["users"].keys(), key=lambda x: int(x))
        body = ("\n".join(ids) + "\n").encode("utf-8")
        tg.send_document(chat_id, "all_user_ids.txt", body,
                         "👥 Total User IDs: %d" % len(ids),
                         content_type="text/plain", markup=admin_menu())
    elif data == "adm_broadcast":
        start_broadcast_prompt(tg, chat_id, user_id)
    elif data == "bc_confirm":
        pending = PENDING_BC.pop(user_id, None)
        if not pending:
            safe_edit(tg, chat_id, message_id,
                      "❌ Broadcast message pawa jay nai.", admin_menu())
        else:
            safe_edit(tg, chat_id, message_id,
                      "📢 Broadcast pathano hocche...")
            do_broadcast(tg, chat_id, pending[0], pending[1])
    elif data == "bc_cancel":
        PENDING_BC.pop(user_id, None)
        safe_edit(tg, chat_id, message_id, "❌ Broadcast cancel.",
                  admin_menu())
    elif data in ("adm_ban", "adm_unban"):
        banned = data == "adm_ban"
        AWAITING[user_id] = "ban" if banned else "unban"
        tg.send_message(chat_id,
                        "%s Je user-ke %s korte chao, tar User ID / "
                        "@username pathao. Cancel: /cancel"
                        % ("🚫" if banned else "✅",
                           "BAN" if banned else "UNBAN"))
    elif data == "adm_maint":
        DATA["maintenance"] = not DATA.get("maintenance")
        save_data()
        safe_edit(tg, chat_id, message_id, admin_panel_text(), admin_menu())
    elif data == "adm_alert":
        DATA["new_user_alert"] = not DATA.get("new_user_alert")
        save_data()
        safe_edit(tg, chat_id, message_id, admin_panel_text(), admin_menu())



def start_health_server():
    """Hosting-er jonno choto HTTP health server (PORT env thakle).
    Render/Railway health check + UptimeRobot ping-e bot jege thake."""
    port = os.environ.get("PORT", "").strip()
    if not port.isdigit():
        return None

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/health"):
                body = json.dumps({
                    "status": "online", "bot": BOT_NAME,
                    "users": len(DATA["users"]),
                    "total_obf": DATA.get("total_obf", 0),
                    "uptime": uptime_text(),
                }).encode("utf-8")
                ctype = "application/json"
            else:
                body = ("🛡️ " + BOT_NAME + " online").encode("utf-8")
                ctype = "text/plain; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print("🌐 Health server chalu: port %s (/health)" % port)
    return server


def run_bot(token):
    load_data()
    start_health_server()
    tg = Telegram(token)
    print("Telegram-e connect korchi...")
    me = wait_for_connection(tg)
    if me is None:
        return
    print("=" * 50)
    print(BOT_NAME, "v3.3 online: @%s" % me.get("username", "?"))
    print("Admin IDs:", ADMIN_IDS, "| Registered users:", len(DATA["users"]))
    print("Telegram-e /start dao, Admin Panel button pabe.")
    print("Bondho korte Ctrl+C / Stop.")
    print("=" * 50)

    offset = None
    try:
        old = tg.call("getUpdates", {"offset": -1, "timeout": 0})
        if old.get("result"):
            offset = old["result"][-1]["update_id"] + 1
    except Exception:
        pass

    last_use = {}
    while True:
        try:
            params = {"timeout": 25,
                      "allowed_updates": ["message", "callback_query"]}
            if offset is not None:
                params["offset"] = offset
            updates = tg.call("getUpdates", params, timeout=35).get("result", [])
        except RuntimeError as e:
            msg = str(e)
            if "409" in msg:
                print("❌ 409 Conflict: ei bot onno jaygay already cholche. "
                      "Age oita bondho koro.")
                return
            if "401" in msg:
                print("❌ 401: Bot token vul / revoke kora. "
                      "@BotFather theke notun token nao.")
                return
            print("[network]", msg, "- 5s pore abar try...")
            time.sleep(5)
            continue
        except Exception as e:
            print("[network]", e, "- 5s pore abar try...")
            time.sleep(5)
            continue

        for upd in updates:
            offset = upd["update_id"] + 1
            try:
                if upd.get("callback_query"):
                    handle_callback(tg, upd["callback_query"])
                elif upd.get("message"):
                    handle_message(tg, upd["message"], last_use)
            except Exception as e:
                print("[update error]", e)


def selftest():
    sample = ("<!DOCTYPE html><html><head><title>Test</title></head>"
              "<body><h1>SECRET_PANEL_TEXT বাংলা 🔥</h1>"
              "<script>var x='SECRET_JS_CODE';</script></body></html>"
              ).encode("utf-8")
    out = obfuscate_html(sample)
    for leak in (b"SECRET_PANEL_TEXT", b"SECRET_JS_CODE", b"atob",
                 b"TextDecoder", b"document.write", b"contextmenu",
                 b"webdriver", b"addEventListener"):
        assert leak not in out, "plaintext leak: %r" % leak
    assert already_obfuscated(out)
    big = (sample * 500)
    assert lz_decompress(lz_compress(big), len(big)) == big
    big_out = obfuscate_html(big)
    assert len(big_out) < len(big), (len(big_out), len(big))
    admin_buttons = json.dumps(main_menu(ADMIN_IDS[0]))
    user_buttons = json.dumps(main_menu(111111111))
    assert "Admin Panel" in admin_buttons and "Obfuscate" in admin_buttons
    assert "Owner" in admin_buttons
    assert "Admin Panel" not in user_buttons
    panel = json.dumps(admin_menu())
    for label in ("Broadcast", "All Users", "Export", "Ban", "Maintenance"):
        assert label in panel, label
    print("SELFTEST OK - v3.3 HARD + ADMIN + HOSTING READY, output %.1f KB, leak nai, "
          "button menu thik ache." % (len(out) / 1024))


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        with open(args[0], "rb") as f:
            raw = f.read()
        if already_obfuscated(raw):
            print("⚠️ Ei file already obfuscated. Original file dao.")
            return
        out = obfuscate_html(raw)
        out_name = re.sub(r"\.(html|htm)$", "", args[0],
                          flags=re.IGNORECASE) + " obf.html"
        with open(out_name, "wb") as f:
            f.write(out)
        print(success_caption(os.path.basename(out_name), len(out), len(raw)))
        print("Saved:", out_name)
        return

    token = (os.environ.get("BOT_TOKEN", "") or BOT_TOKEN).strip()
    if not token:
        try:
            token = input("BotFather theke neya BOT TOKEN paste koro: ").strip()
        except EOFError:
            print("❌ BOT_TOKEN set nai. Hosting-e Environment Variable-e "
                  "BOT_TOKEN = tomar notun bot token bosao.")
            return
    if ":" not in token:
        print("❌ Token format vul. @BotFather theke sothik token nao.")
        return
    try:
        run_bot(token)
    except KeyboardInterrupt:
        print("\nBot bondho holo.")


if __name__ == "__main__":
    main()
