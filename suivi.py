"""Suivi hebdomadaire : nouveautés des artistes connus et liens retirés (Deezer et Apple, sans clé).

Usage : python suivi.py nouveautes | liens
"""
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "music-metadata-script/1.0 python-urllib"}
TODAY = datetime.date.today().isoformat()
RECENT = 60          # jours : au-delà, un album inconnu est un vieux disque ajouté, pas une nouveauté
DEEZER_LINKS = 2000  # pistes Deezer vérifiées par passage (tour complet en 13 semaines environ)
APPLE_LINKS = 3000   # pistes Apple vérifiées par passage (tour complet en un mois environ)


def load(name, default):
    p = os.path.join(HERE, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def dump(name, data):
    p = os.path.join(HERE, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=0, sort_keys=True)
    os.replace(p + ".tmp", p)


class Stop(Exception):
    """Le service refuse ou ne répond plus : on s'arrête là, la suite au prochain passage."""


def get(url, pause):
    for attempt in range(4):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt < 2:
                time.sleep(60)
                continue
            if e.code >= 500 and attempt < 3:
                time.sleep(15)
                continue
            raise Stop(f"HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, ValueError, ConnectionError) as e:
            if attempt < 3:
                time.sleep(15)
                continue
            raise Stop(str(e))
        if isinstance(r, dict) and (r.get("error") or {}).get("code") == 4:  # quota Deezer : 50 requêtes / 5 s
            time.sleep(6)
            continue
        time.sleep(pause)
        return r
    raise Stop("quota")


def deezer(path):
    return get("https://api.deezer.com/" + path, 0.2)


def apple(ids, entity=""):
    url = "https://itunes.apple.com/lookup?id=" + ",".join(map(str, ids))
    return get(url + (f"&entity={entity}&limit=200" if entity else ""), 3.5).get("results", [])


def fresh(date):
    return bool(date) and (datetime.date.today() - datetime.timedelta(days=RECENT)).isoformat() <= date[:10]


def deezer_news(artists, seen, out):
    for n, (aid, name) in enumerate(artists.items(), 1):
        albums, index = [], 0
        while True:
            r = deezer(f"artist/{aid}/albums?limit=100&index={index}")
            albums += r.get("data", [])
            index += len(r.get("data", []))
            if not r.get("next") or not r.get("data"):
                break
        known = set(seen.get(aid, []))
        for al in albums:
            if str(al["id"]) in known or not fresh(al.get("release_date")):
                continue
            for t in deezer(f"album/{al['id']}/tracks?limit=100").get("data", []):
                if str(t.get("artist", {}).get("id")) == aid:  # compilations : seulement ses titres
                    out.append({"artiste": name, "titre": t["title"], "album": al["title"],
                                "date": al["release_date"], "service": "deezer", "id": str(t["id"]),
                                "lien": f"https://www.deezer.com/track/{t['id']}",
                                "pochette": al.get("cover_medium") or "", "isrc": t.get("isrc", "")})
        seen[aid] = sorted(known | {str(al["id"]) for al in albums})
        if n % 100 == 0 or n == len(artists):
            print(f"  deezer [{n}/{len(artists)}] {len(out)} titres")


def apple_news(artists, seen, out):
    ids = list(artists)
    for k in range(0, len(ids), 10):
        batch = ids[k:k + 10]
        found = {a: {} for a in batch}
        for x in apple(batch, "album"):
            a = str(x.get("artistId"))
            if x.get("wrapperType") == "collection" and a in found:
                found[a][str(x["collectionId"])] = x
        new = [c for a in batch for c, x in found[a].items()
               if c not in set(seen.get(a, [])) and fresh(x.get("releaseDate"))]
        local = []
        for j in range(0, len(new), 5):
            for t in apple(new[j:j + 5], "song"):
                a = str(t.get("artistId"))
                if t.get("wrapperType") == "track" and a in found:
                    local.append({"artiste": artists[a], "titre": t["trackName"], "album": t.get("collectionName", ""),
                                  "date": (t.get("releaseDate") or "")[:10], "service": "apple", "id": str(t["trackId"]),
                                  "lien": t.get("trackViewUrl", "").split("&uo=")[0],
                                  "pochette": t.get("artworkUrl100", ""), "isrc": ""})
        out += local
        for a in batch:
            seen[a] = sorted(set(seen.get(a, [])) | set(found[a]))
        if k % 100 == 0 or k + 10 >= len(ids):
            print(f"  apple [{min(k + 10, len(ids))}/{len(ids)}] {len(out)} titres")


def nouveautes():
    artists = load("artistes.json", {})
    news = load("nouveautes.json", [])
    have = {(x["service"], x["id"]) for x in news}
    for v in load("pistes.json", {}).items():  # déjà au catalogue
        have |= {(v[0], i) for i in v[1]}
    failed = False
    for svc, fn in (("deezer", deezer_news), ("apple", apple_news)):
        seen, out = load(f"etat/albums-{svc}.json", {}), []
        try:
            fn(artists.get(svc, {}), seen, out)
        except Stop as e:
            failed = True
            print(f"::warning::{svc} interrompu : {e}")
        add = [x for x in out if (x["service"], x["id"]) not in have]
        have |= {(x["service"], x["id"]) for x in add}
        news += [{**x, "trouve": TODAY} for x in add]
        dump("nouveautes.json", news)
        dump(f"etat/albums-{svc}.json", seen)
        print(f"{svc} : {len(add)} titres nouveaux")
    return failed


def liens():
    tracks = load("pistes.json", {})
    pos, dead = load("etat/position.json", {}), load("etat/liens-morts.json", {})
    failed = False

    def mark(key, ok):
        if ok:
            dead.pop(key, None)
        else:
            d = dead.setdefault(key, {"vu": 0, "depuis": TODAY})
            if d.get("dernier") != TODAY:
                d["vu"] += 1
            d["dernier"] = TODAY

    for svc, budget in (("deezer", DEEZER_LINKS), ("apple", APPLE_LINKS)):
        ids = tracks.get(svc, [])
        if not ids:
            continue
        start = pos.get(svc, 0) % len(ids)
        # les suspects d'abord, puis la tranche du jour
        suspects = [k.split(":")[1] for k, d in dead.items() if k.startswith(svc + ":") and d["vu"] < 2]
        todo = list(dict.fromkeys(suspects + (ids + ids)[start:start + min(budget, len(ids))]))
        done = 0
        try:
            if svc == "deezer":
                for i in todo:
                    r = deezer(f"track/{i}")
                    code = (r.get("error") or {}).get("code")
                    if code in (None, 800):
                        mark(f"deezer:{i}", code is None)
                    done += 1
            else:
                for k in range(0, len(todo), 150):
                    batch = todo[k:k + 150]
                    got = {str(x.get("trackId")) for x in apple(batch)}
                    if got:  # réponse vide pour tout le lot : panne plutôt que 150 retraits
                        for i in batch:
                            mark(f"apple:{i}", i in got)
                    done += len(batch)
        except Stop as e:
            failed = True
            print(f"::warning::liens {svc} interrompus : {e}")
        pos[svc] = (start + max(0, done - len(suspects))) % len(ids)
        sure = sum(k.startswith(svc + ":") and d["vu"] >= 2 for k, d in dead.items())
        print(f"liens {svc} : {done} vérifiés, {sure} morts confirmés")
    dump("etat/position.json", pos)
    dump("etat/liens-morts.json", dead)
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(1 if {"nouveautes": nouveautes, "liens": liens}[sys.argv[1]]() else 0)
