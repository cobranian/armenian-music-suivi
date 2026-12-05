"""Odesli (song.link) en continu sur GitHub Actions : la même piste sur les autres plateformes.

Usage : python odesli.py [MINUTES]     # s'arrête seul après MINUTES (défaut 320)

- odesli-a-faire.json : [[clé, adresse], …] exporté par le PC (scripts/nouveautes.py exporter),
  dans l'ordre de priorité (d'abord les chansons sans Spotify ou sans YouTube).
- etat/odesli.json : {clé: {plateforme: identifiant} | {} | null}, récupéré par le PC
  (scripts/nouveautes.py recevoir) et fusionné dans son cache.
- Clé dans le secret ODESLI_API_KEY ; 10 requêtes par minute (limite de la clé : 600 par heure).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.song.link/v1-alpha.1/links?"
DELAY = 6.2
KEEP = {"spotify": "spotify", "youtube": "youtube", "tidal": "tidal", "amazonMusic": "amazon",
        "youtubeMusic": "ytmusic"}
STATE = os.path.join("etat", "odesli.json")


def parse(d):
    out = {}
    for platform, name in KEEP.items():
        link = (d.get("linksByPlatform") or {}).get(platform)
        e = (d.get("entitiesByUniqueId") or {}).get((link or {}).get("entityUniqueId"))
        if e and e.get("id"):
            out[name] = str(e["id"])
    return out


def save(done):
    with open(STATE, "w", encoding="utf-8", newline="\n") as f:
        json.dump(done, f, ensure_ascii=False, indent=0, sort_keys=True)


def main(minutes=320):
    key = os.environ.get("ODESLI_API_KEY", "").strip()
    if not key:
        sys.exit("ODESLI_API_KEY absente (secret du dépôt)")
    end = time.time() + minutes * 60
    done = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    todo = [(k, u) for k, u in json.load(open("odesli-a-faire.json", encoding="utf-8")) if k not in done]
    before = len(done)
    print(f"odesli : {len(done)} faites, {len(todo)} à faire")
    n = 0
    for k, url in todo:
        if time.time() > end:
            break
        t0 = time.time()
        req = urllib.request.Request(API + urllib.parse.urlencode({"url": url, "key": key}),
                                     headers={"User-Agent": "armenian-music-catalogue"})
        try:
            done[k] = parse(json.load(urllib.request.urlopen(req, timeout=30)))
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                done[k] = None
            elif e.code == 429:  # quota de l'heure atteint (le PC a pu s'en servir aussi)
                print("  429 : pause 5 min")
                save(done)
                time.sleep(300)
                continue
            else:
                print(f"  {k} : HTTP {e.code}")
        except Exception as e:
            print(f"  {k} : {type(e).__name__}")  # jamais le message : il pourrait contenir l'adresse, donc la clé
            time.sleep(20)
        n += 1
        if n % 100 == 0:
            save(done)
            print(f"  {n} : {sum(1 for v in done.values() if v)} trouvées sur {len(done)}", flush=True)
        time.sleep(max(0.0, DELAY - (time.time() - t0)))
    save(done)
    rest = sum(1 for k, _ in todo if k not in done)
    print(f"odesli : {n} demandées dans ce passage, {len(done) - before} enregistrées, {rest} restantes")
    # pour le workflow : relancer un passage tout de suite s'il reste des pistes et que celui-ci a avancé
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"restantes={rest}\ngagnees={len(done) - before}\n")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 320)
