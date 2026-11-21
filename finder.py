#!/usr/bin/env python3
"""
1) Scrapes all 6-letter Turkish words from kelimeler.net (saved to words6.txt)
2) Checks each one as an Instagram username
3) Saves every name that looks available to hits.txt
4) Remembers progress in progress.txt, so you can stop and resume anytime

It never logs in and never changes anything on Instagram.
Claim names yourself: Instagram > Edit profile > Username.
"""
import os, re, sys, time, random, html
from urllib.parse import urljoin
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS_FILE = os.path.join(HERE, "words6.txt")
HITS_FILE = os.path.join(HERE, "hits.txt")
PROGRESS_FILE = os.path.join(HERE, "progress.txt")
MAIN_URL = "https://kelimeler.net/6-harfli-kelimeler"
DELAY = 4.0  # seconds between Instagram checks

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}
TR_MAP = str.maketrans({
    "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
    "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u",
})
VALID = re.compile(r"^[a-z0-9._]+$")
WORD_LINK = re.compile(r'<a[^>]*href="[^"]*-kelimesinin-anlami-nedir"[^>]*>\s*([^<]+?)\s*</a>', re.I)
LETTER_LINK = re.compile(r'href="([^"]*-ile-baslayan-6-harfli-kelimeler)"', re.I)


def to_username(word):
    u = word.strip().translate(TR_MAP).lower()
    return u if VALID.match(u) else None


# ---------------------------------------------------------------- scraping
def get(session, url):
    for attempt in range(4):
        try:
            r = session.get(url, headers=HEADERS, timeout=20)
            if r.status_code == 200:
                return r.text
            print(f"  got HTTP {r.status_code} for {url}, retrying...")
        except requests.RequestException as e:
            print(f"  network error: {e}, retrying...")
        time.sleep(3 * (attempt + 1))
    return ""


def scrape_words():
    s = requests.Session()
    print("Scraping kelimeler.net ...")
    main = get(s, MAIN_URL)
    if not main:
        sys.exit("Could not open kelimeler.net. Check your internet and try again.")

    letter_urls = []
    for href in LETTER_LINK.findall(main):
        u = urljoin(MAIN_URL, html.unescape(href))
        if u not in letter_urls:
            letter_urls.append(u)
    if not letter_urls:
        sys.exit("Could not find the letter pages on kelimeler.net (the site may have changed).")

    words = []
    seen = set()
    for url in letter_urls:
        queue, visited, got = [url], set(), 0
        while queue:
            page = queue.pop(0)
            if page in visited:
                continue
            visited.add(page)
            body = get(s, page)
            for w in WORD_LINK.findall(body):
                w = html.unescape(w).strip()
                if len(w) == 6 and w not in seen:
                    seen.add(w)
                    words.append(w)
                    got += 1
            # follow pagination links if the site has any
            base = url.split("?")[0]
            for href in re.findall(r'href="([^"]+)"', body):
                full = urljoin(page, html.unescape(href))
                if full.startswith(base + "?") and full not in visited:
                    queue.append(full)
            time.sleep(1)
        print(f"  {url.rsplit('/', 1)[-1]}: {got} words")

    with open(WORDS_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(words))
    print(f"Saved {len(words)} words to words6.txt "
          f"(the site says about 6414 exist).")
    return words


def load_words():
    if os.path.exists(WORDS_FILE) and os.path.getsize(WORDS_FILE) > 0:
        with open(WORDS_FILE, encoding="utf-8") as f:
            words = [l.strip() for l in f if l.strip()]
        print(f"Using saved list: {len(words)} words (delete words6.txt to re-scrape).")
        return words
    return scrape_words()


# ---------------------------------------------------------------- instagram
def check(session, username):
    """True = looks free, False = taken, None = blocked/unknown."""
    r = session.get(f"https://www.instagram.com/{username}/",
                    headers=HEADERS, timeout=15, allow_redirects=True)
    if r.status_code == 404:
        return True
    if r.status_code == 200:
        if "Page Not Found" in r.text or "Sayfa Bulunamadı" in r.text:
            return True
        return False
    return None


def calibrate(session):
    """Make sure the check can tell a real account from a made-up one."""
    fake = "zq" + "".join(random.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(18))
    try:
        real, made_up = check(session, "instagram"), check(session, fake)
    except requests.RequestException as e:
        sys.exit(f"Could not reach Instagram: {e}")
    print(f"Self-test: 'instagram' -> {'taken' if real is False else real}, "
          f"random gibberish -> {'free' if made_up else made_up}")
    if real is not False or made_up is not True:
        print("\nWARNING: the self-test failed. Instagram is not giving answers this check")
        print("can trust (it probably shows a login page for everything), so results")
        print("would all say 'taken' even for free names. Stopping so you don't waste hours.")
        print("Tell Claude what you see and we'll switch methods.")
        sys.exit(1)


def main():
    words = load_words()
    usernames, seen = [], set()
    for w in words:
        u = to_username(w)
        if u and len(u) == 6 and u not in seen:
            seen.add(u)
            usernames.append(u)
    print(f"{len(usernames)} unique usernames to check.")

    done = set()
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, encoding="utf-8") as f:
            done = {l.strip() for l in f if l.strip()}
        print(f"Resuming: {len(done)} already checked.")

    session = requests.Session()
    calibrate(session)

    todo = [u for u in usernames if u not in done]
    backoff, found = 60, 0
    est = len(todo) * (DELAY + 1) / 3600
    print(f"Checking {len(todo)} names, about {est:.1f} hours. Ctrl+C to stop (progress is saved).\n")

    i = 0
    try:
        while i < len(todo):
            name = todo[i]
            try:
                result = check(session, name)
            except requests.RequestException as e:
                print(f"network error ({e}), waiting 15s")
                time.sleep(15)
                continue
            if result is None:
                print(f"rate-limited, sleeping {backoff}s")
                time.sleep(backoff)
                backoff = min(backoff * 2, 900)
                continue
            backoff = 60
            n = len(done) + 1
            if result:
                found += 1
                print(f"[{n}/{len(usernames)}] {name}: LOOKS AVAILABLE  <<<<<<", flush=True)
                print("\a", end="")
                with open(HITS_FILE, "a", encoding="utf-8") as f:
                    f.write(name + "\n")
            elif n % 25 == 0:
                print(f"[{n}/{len(usernames)}] {name}: taken (hits so far: {found})", flush=True)
            done.add(name)
            with open(PROGRESS_FILE, "a", encoding="utf-8") as f:
                f.write(name + "\n")
            i += 1
            time.sleep(DELAY + random.uniform(0, 2))
    except KeyboardInterrupt:
        print("\nStopped. Run it again to resume.")
    print(f"\nFinished. {found} available names this run. See hits.txt")


if __name__ == "__main__":
    main()
