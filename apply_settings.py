#!/usr/bin/env python3
"""FuHx main.py settings editor - Termux / PC use.

ONLY edits settings in main.py. Does NOT run the bot, does NOT
create accounts, does NOT connect to any server, does NOT deploy
to Railway. It reads main.py, changes ONLY the lines listed below,
writes a .bak backup, then verifies the result compiles.

Changeable settings (defaults are the values already in your file):
  region            FF_BOT_REGION default, e.g. BD (14 regions in the file)
  clan_id           target_clan_id, default 3107960126
  bio               bio_text, default "[B][C][00FF00]YT, TT & TG: @fsFuHx"
  emote_id          default_emote_id, default 909000001
  head_pic_id       ChooseHeadPic id, default 902000119
  gen_count         GEN_COUNT, default 4 (1-10)
  gen_threads       GEN_THREADS, default 2 (1-4)
  name_prefix       generate_name() prefix, default "FuHx_"
  password_prefix   generate_password() prefix, default "FuHx_"
  accept_all_invite accept_all_team_invite, default True
  auto_accept_friend auto_accept_friend, default True

Usage:
  python3 apply_settings.py --input main.py --bio "hello" --clan-id 123456
  python3 apply_settings.py --input main.py --settings settings.json
  python3 apply_settings.py --input main.py --show   # show current values only
"""
import argparse, json, re, shutil, sys, py_compile
from pathlib import Path

REGIONS = ["BD","IND","ME","ID","VN","TH","PK","TW","RU","SAC","BR","NA","SG","US"]

def fail(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)

def show(text):
    def find(pat, name, flags=0):
        m = re.search(pat, text, flags)
        print(f"{name}: {m.group(1) if m else '(not found)'}")
    find(r'^bio_text = "(.*)"', "bio", re.M)
    find(r'^default_emote_id = (\d+)', "emote_id", re.M)
    find(r'^target_clan_id = (\d+)', "clan_id", re.M)
    find(r'os\.environ\.get\("FF_BOT_REGION", "([A-Z]+)"\)', "region_default")
    find(r'^GEN_COUNT\s+= (\d+)', "gen_count", re.M)
    find(r'^GEN_THREADS = (\d+)', "gen_threads", re.M)
    find(r'async def choose_head_pic.*?1: (\d+)', "head_pic_id", re.S)
    find(r'^accept_all_team_invite = (\w+)', "accept_all_invite", re.M)
    find(r'^auto_accept_friend = (\w+)', "auto_accept_friend", re.M)
    m = re.search(r'def generate_name\(\):.*?return "([^"]+)"', text, re.S)
    print(f"name_prefix: {m.group(1) if m else '(not found)'}")

def apply(text, s):
    changes = []
    def sub(pat, repl, label, count=1, flags=re.M):
        nonlocal text
        new, n = re.subn(pat, repl, text, count=count, flags=flags)
        if n == 0:
            fail(f"pattern not found for {label}: {pat}")
        if new != text:
            changes.append(label)
        text = new

    if "region" in s:
        if s["region"] not in REGIONS:
            fail(f"region must be one of {REGIONS}")
        sub(r'os\.environ\.get\("FF_BOT_REGION", "[A-Z]+"\)',
            f'os.environ.get("FF_BOT_REGION", "{s["region"]}")', "region")
    if "clan_id" in s:
        if not str(s["clan_id"]).isdigit():
            fail("clan_id must be digits only")
        sub(r'^target_clan_id = \d+', f'target_clan_id = {int(s["clan_id"])}', "clan_id")
    if "bio" in s:
        bio = str(s["bio"])
        if "\n" in bio or "\r" in bio:
            fail("bio must be one line")
        if len(bio) > 120:
            fail("bio too long (max 120 chars)")
        if '"' in bio:
            fail('bio must not contain " character')
        if '\\' in bio:
            fail('bio must not contain \\ character')
        sub(r'^bio_text = ".*"', f'bio_text = "{bio}"', "bio")
    if "emote_id" in s:
        if not str(s["emote_id"]).isdigit():
            fail("emote_id must be digits only")
        sub(r'^default_emote_id = \d+', f'default_emote_id = {int(s["emote_id"])}', "emote_id")
    if "head_pic_id" in s:
        if not str(s["head_pic_id"]).isdigit():
            fail("head_pic_id must be digits only")
        # only inside choose_head_pic()
        start = text.find("async def choose_head_pic")
        end = text.find("async def select_preset_loadout", start)
        seg = text[start:end]
        seg2, n = re.subn(r'1: \d+', f'1: {int(s["head_pic_id"])}', seg, count=1)
        if n == 0:
            fail("head_pic pattern not found in choose_head_pic")
        if seg2 != seg:
            changes.append("head_pic_id")
        text = text[:start] + seg2 + text[end:]
    if "gen_count" in s:
        v = int(s["gen_count"])
        if not 1 <= v <= 10:
            fail("gen_count must be 1-10")
        sub(r'^GEN_COUNT\s+= \d+', f'GEN_COUNT   = {v}', "gen_count")
    if "gen_threads" in s:
        v = int(s["gen_threads"])
        if not 1 <= v <= 4:
            fail("gen_threads must be 1-4")
        sub(r'^GEN_THREADS = \d+', f'GEN_THREADS = {v}', "gen_threads")
    if "name_prefix" in s:
        p = str(s["name_prefix"])
        if '"' in p or len(p) > 20:
            fail("name_prefix invalid")
        sub(r'(def generate_name\(\):.*?return ")[^"]+(" \+ korean_letters)',
            rf'\g<1>{p}\g<2>', "name_prefix", flags=re.M | re.S)
    if "password_prefix" in s:
        p = str(s["password_prefix"])
        if '"' in p or len(p) > 20:
            fail("password_prefix invalid")
        sub(r'(def generate_password\(\): return f")[^"]+(\{random)',
            rf'\g<1>{p}\g<2>', "password_prefix")
    if "accept_all_invite" in s:
        v = bool(s["accept_all_invite"])
        sub(r'^accept_all_team_invite = \w+', f'accept_all_team_invite = {v}', "accept_all_invite")
    if "auto_accept_friend" in s:
        v = bool(s["auto_accept_friend"])
        sub(r'^auto_accept_friend = \w+', f'auto_accept_friend = {v}', "auto_accept_friend")
    return text, changes

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="main.py")
    ap.add_argument("--output", default=None)
    ap.add_argument("--settings", default=None)
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--region", default=None)
    ap.add_argument("--clan-id", default=None)
    ap.add_argument("--bio", default=None)
    ap.add_argument("--emote-id", default=None)
    ap.add_argument("--head-pic-id", default=None)
    ap.add_argument("--gen-count", type=int, default=None)
    ap.add_argument("--gen-threads", type=int, default=None)
    ap.add_argument("--name-prefix", default=None)
    ap.add_argument("--password-prefix", default=None)
    ap.add_argument("--accept-all-invite", dest="accept_all_invite", default=None)
    ap.add_argument("--auto-accept-friend", dest="auto_accept_friend", default=None)
    a = ap.parse_args()

    inp = Path(a.input)
    if not inp.exists():
        fail(f"input file not found: {a.input}")
    text = inp.read_text(encoding="utf-8")

    if a.show:
        show(text)
        return

    s = {}
    if a.settings:
        s.update(json.loads(Path(a.settings).read_text(encoding="utf-8")))
    for k, v in [("region", a.region), ("clan_id", a.clan_id), ("bio", a.bio),
                 ("emote_id", a.emote_id), ("head_pic_id", a.head_pic_id),
                 ("gen_count", a.gen_count), ("gen_threads", a.gen_threads),
                 ("name_prefix", a.name_prefix), ("password_prefix", a.password_prefix)]:
        if v is not None:
            s[k] = v
    for k, v in [("accept_all_invite", a.accept_all_invite), ("auto_accept_friend", a.auto_accept_friend)]:
        if v is not None:
            s[k] = str(v).lower() in ("1", "true", "yes", "on")
    if not s:
        fail("nothing to change - give --settings or a --bio / --clan-id / ... option")

    out_text, changes = apply(text, s)
    out = Path(a.output) if a.output else inp
    if out == inp:
        shutil.copyfile(inp, str(inp) + ".bak")
        print(f"backup: {inp}.bak")
    out.write_text(out_text, encoding="utf-8")
    try:
        py_compile.compile(str(out), doraise=True)
    except Exception as e:
        fail(f"edited file does not compile, backup kept: {e}")
    print(f"changed: {', '.join(changes) if changes else '(none)'}")
    print(f"wrote: {out}  (compiles OK)")

if __name__ == "__main__":
    main()
