#!/usr/bin/env python3
"""
HTML-based page monitor for new LeBonCoin posts.
"""

import argparse
import fcntl
import json
import os
import random
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urljoin, urlsplit, urlunsplit

VENDOR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
if os.path.isdir(VENDOR_DIR) and VENDOR_DIR not in sys.path:
    sys.path.insert(0, VENDOR_DIR)

import requests
from bs4 import BeautifulSoup, Tag
from dotenv import load_dotenv

try:
    import playsound
except ImportError:
    playsound = None

load_dotenv()

GLOBAL_LOCK_FILE = "/tmp/pagewatch_listing_lock"
DEFAULT_POLL_SECONDS = 25
DEFAULT_REQUEST_TIMEOUT = 20
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
)
LISTING_URL_RE = re.compile(r"https?://www\.leboncoin\.fr/ad/[^/\s?#]+/(\d+)")
DATE_KEYWORDS = (
    "aujourd",
    "hier",
    "lundi",
    "mardi",
    "mercredi",
    "jeudi",
    "vendredi",
    "samedi",
    "dimanche",
)
PROPERTY_KEYWORDS = (
    "appartement",
    "studio",
    "maison",
    "chambre",
    "loft",
    "duplex",
    "pièce",
    "pieces",
    "meubl",
    "m²",
    "m2",
    "surface",
)
IGNORE_MARKERS = (
    "sponsorisé",
    "sponsorise",
    "annonce à la une",
    "à la une",
    "a la une",
    "voir toutes ses annonces",
    "ignorer le carrousel",
    "déposer une annonce",
    "mes recherches",
    "favoris",
    "messages",
    "boutique",
)
NOISE_CHUNKS = {
    "image",
    "logo",
    "carte",
    "pro",
    "meublé",
    "meublée",
}


@dataclass
class ListingPost:
    post_id: str
    url: str
    title: str
    summary: str


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def acquire_listing_lock(timeout: int = 30) -> Optional[int]:
    """Acquire a global lock so only one instance sends alerts at a time."""
    try:
        lock_fd = os.open(
            GLOBAL_LOCK_FILE,
            os.O_CREAT | os.O_WRONLY | os.O_TRUNC,
            0o666,
        )
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                os.write(lock_fd, f"{os.getpid()}:{time.time()}\n".encode())
                print("Acquired listing processing lock")
                return lock_fd
            except BlockingIOError:
                print("Waiting for another instance to finish notifications...")
                time.sleep(0.5)

        os.close(lock_fd)
        print("Timed out waiting for listing lock")
        return None
    except Exception as exc:
        print(f"Error acquiring lock: {exc}")
        return None


def release_listing_lock(lock_fd: int):
    """Release the global listing lock."""
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)
        try:
            os.unlink(GLOBAL_LOCK_FILE)
        except FileNotFoundError:
            pass
        print("Released listing processing lock")
    except Exception as exc:
        print(f"Error releasing lock: {exc}")


def get_page_folder(page_name: str) -> str:
    return os.path.join("pages", page_name)


def get_config_file(page_name: str) -> str:
    return os.path.join(get_page_folder(page_name), "config.json")


def get_state_file(page_name: str) -> str:
    return os.path.join(get_page_folder(page_name), "state.json")


def ensure_page_folder(page_name: str) -> str:
    folder = get_page_folder(page_name)
    os.makedirs(folder, exist_ok=True)
    return folder


def save_config(
    page_name: str,
    monitor_url: str,
    poll_seconds: int = DEFAULT_POLL_SECONDS,
    request_timeout: int = DEFAULT_REQUEST_TIMEOUT,
):
    """Save configuration for a monitored page."""
    ensure_page_folder(page_name)
    config = {
        "page_name": page_name,
        "monitor_mode": "html",
        "monitor_url": monitor_url,
        "poll_seconds": max(7, int(poll_seconds)),
        "request_timeout": max(5, int(request_timeout)),
    }
    with open(get_config_file(page_name), "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    print(f"Saved configuration to {get_config_file(page_name)}")


def load_config(page_name: str) -> Optional[Dict[str, Any]]:
    """Load configuration. Legacy GUI configs are tolerated but need a URL."""
    config_file = get_config_file(page_name)
    if not os.path.exists(config_file):
        return None

    try:
        with open(config_file, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except Exception as exc:
        print(f"Error loading config: {exc}")
        return None

    return {
        "page_name": page_name,
        "monitor_mode": raw.get("monitor_mode", "html"),
        "monitor_url": raw.get("monitor_url"),
        "poll_seconds": max(7, int(raw.get("poll_seconds", DEFAULT_POLL_SECONDS))),
        "request_timeout": max(
            5,
            int(raw.get("request_timeout", DEFAULT_REQUEST_TIMEOUT)),
        ),
    }


def load_state(page_name: str) -> Dict[str, Any]:
    state_file = get_state_file(page_name)
    if not os.path.exists(state_file):
        return {"known_post_ids": [], "posts": {}, "last_checked_at": None}

    try:
        with open(state_file, "r", encoding="utf-8") as handle:
            state = json.load(handle)
        state.setdefault("known_post_ids", [])
        state.setdefault("posts", {})
        state.setdefault("last_checked_at", None)
        return state
    except Exception as exc:
        print(f"Error loading state: {exc}")
        return {"known_post_ids": [], "posts": {}, "last_checked_at": None}


def save_state(page_name: str, posts: List[ListingPost], known_post_ids: Iterable[str]):
    payload = {
        "known_post_ids": sorted(set(known_post_ids)),
        "posts": {post.post_id: asdict(post) for post in posts},
        "last_checked_at": utc_now_iso(),
    }
    with open(get_state_file(page_name), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def setup_mode(page_name: str, monitor_url: Optional[str]):
    """Interactive setup for URL-based monitoring."""
    url = (monitor_url or input("Target URL to monitor: ").strip())
    if not url:
        raise ValueError("A monitor URL is required.")

    try:
        poll_seconds = int(
            input(f"Polling interval in seconds [{DEFAULT_POLL_SECONDS}]: ").strip()
            or DEFAULT_POLL_SECONDS
        )
    except ValueError:
        poll_seconds = DEFAULT_POLL_SECONDS

    try:
        request_timeout = int(
            input(f"HTTP timeout in seconds [{DEFAULT_REQUEST_TIMEOUT}]: ").strip()
            or DEFAULT_REQUEST_TIMEOUT
        )
    except ValueError:
        request_timeout = DEFAULT_REQUEST_TIMEOUT

    save_config(page_name, url, poll_seconds=poll_seconds, request_timeout=request_timeout)
    print(f"Setup complete for page '{page_name}'.")
    print(f"Start monitoring with: python refresh_monitor.py -p {page_name}")


def normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def normalize_url(raw_url: str, base_url: str) -> str:
    absolute = urljoin(base_url, raw_url)
    parts = urlsplit(absolute)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def is_probable_listing_url(url: str) -> bool:
    return bool(LISTING_URL_RE.search(url))


def extract_post_id(url: str) -> str:
    match = LISTING_URL_RE.search(url)
    return match.group(1) if match else url


def is_excluded_text(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in IGNORE_MARKERS)


def looks_like_real_listing(text: str) -> bool:
    lowered = text.lower()
    if is_excluded_text(lowered):
        return False

    score = 0
    if "€" in text or "prix" in lowered:
        score += 2
    if re.search(r"\b\d+(?:[.,]\d+)?\s*m(?:²|2)\b", lowered):
        score += 1
    if any(keyword in lowered for keyword in PROPERTY_KEYWORDS):
        score += 1
    if any(keyword in lowered for keyword in DATE_KEYWORDS):
        score += 1
    if re.search(r"\b75\d{3}\b", lowered):
        score += 1
    return score >= 3


def is_generic_title(title: str) -> bool:
    cleaned = normalize_space(title)
    lowered = cleaned.lower()
    if not cleaned:
        return True
    if lowered in {"à la une", "a la une", "nouvelle annonce"}:
        return True
    if "prix:" in lowered:
        return True
    if re.fullmatch(r"[\d\s,.€]+", cleaned):
        return True
    return False


def extract_text_chunks(container: Tag) -> List[str]:
    chunks: List[str] = []
    for chunk in container.stripped_strings:
        cleaned = normalize_space(chunk)
        if not cleaned:
            continue
        if cleaned.lower() in NOISE_CHUNKS:
            continue
        if chunks and cleaned == chunks[-1]:
            continue
        chunks.append(cleaned)
    return chunks


def find_listing_container(anchor: Tag) -> Tag:
    candidate: Optional[Tag] = None
    for parent in [anchor, *anchor.parents]:
        if not isinstance(parent, Tag):
            continue
        if parent.name in {"article", "li", "section"}:
            return parent
        if parent.name in {"div", "main"}:
            text = normalize_space(parent.get_text(" ", strip=True))
            if 40 <= len(text) <= 900:
                candidate = parent
                break
    return candidate or anchor


def build_summary(chunks: List[str], title: str) -> str:
    useful = [chunk for chunk in chunks if chunk != title]
    if not useful:
        return ""
    return " | ".join(useful[:4])[:280]


def pick_best_title(anchor_title: str, chunks: List[str]) -> str:
    anchor_title = normalize_space(anchor_title)
    if not is_generic_title(anchor_title):
        return anchor_title

    for chunk in chunks:
        lowered = chunk.lower()
        if is_generic_title(chunk):
            continue
        if lowered.startswith("prix:"):
            continue
        if lowered in IGNORE_MARKERS:
            continue
        return chunk

    return anchor_title or "Nouvelle annonce"


def traverse_json(node: Any) -> Iterable[Dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from traverse_json(value)
    elif isinstance(node, list):
        for item in node:
            yield from traverse_json(item)


def summarize_structured_listing(data: Dict[str, Any]) -> str:
    parts: List[str] = []

    offers = data.get("offers")
    if isinstance(offers, dict):
        price = offers.get("price")
        currency = offers.get("priceCurrency")
        if price:
            parts.append(f"{price} {currency or 'EUR'}")

    address = data.get("address")
    if isinstance(address, dict):
        locality = normalize_space(
            " ".join(
                str(address.get(key, ""))
                for key in ("streetAddress", "postalCode", "addressLocality")
            )
        )
        if locality:
            parts.append(locality)

    if data.get("datePublished"):
        parts.append(str(data["datePublished"]))

    return " | ".join(parts[:3])


def extract_posts_from_json_ld(soup: BeautifulSoup, base_url: str) -> List[ListingPost]:
    posts: Dict[str, ListingPost] = {}

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        raw = raw.strip()
        if not raw:
            continue

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue

        for item in traverse_json(payload):
            raw_url = item.get("url")
            if not raw_url:
                continue

            url = normalize_url(str(raw_url), base_url)
            if not is_probable_listing_url(url):
                continue

            post_id = extract_post_id(url)
            title = normalize_space(
                str(item.get("name") or item.get("headline") or "Nouvelle annonce")
            )
            if not title:
                title = "Nouvelle annonce"
            summary = summarize_structured_listing(item)
            if is_excluded_text(f"{title} {summary}"):
                continue

            posts.setdefault(
                post_id,
                ListingPost(
                    post_id=post_id,
                    url=url,
                    title=title,
                    summary=summary,
                ),
            )

    return list(posts.values())


def extract_posts_from_dom(soup: BeautifulSoup, base_url: str) -> List[ListingPost]:
    posts: Dict[str, ListingPost] = {}

    for anchor in soup.find_all("a", href=True):
        url = normalize_url(anchor["href"], base_url)
        if not is_probable_listing_url(url):
            continue

        container = find_listing_container(anchor)
        container_text = normalize_space(container.get_text(" ", strip=True))
        if not looks_like_real_listing(container_text):
            continue

        chunks = extract_text_chunks(container)
        title = pick_best_title(anchor.get_text(" ", strip=True), chunks)

        post_id = extract_post_id(url)
        posts.setdefault(
            post_id,
            ListingPost(
                post_id=post_id,
                url=url,
                title=title,
                summary=build_summary(chunks, title),
            ),
        )

    return list(posts.values())


def extract_posts_from_html(html: str, base_url: str) -> List[ListingPost]:
    soup = BeautifulSoup(html, "html.parser")
    merged: Dict[str, ListingPost] = {}

    for post in extract_posts_from_json_ld(soup, base_url):
        merged[post.post_id] = post

    for post in extract_posts_from_dom(soup, base_url):
        existing = merged.get(post.post_id)
        if not existing:
            merged[post.post_id] = post
        elif is_generic_title(existing.title) and not is_generic_title(post.title):
            merged[post.post_id] = post
        elif len(post.summary) > len(existing.summary):
            merged[post.post_id] = post

    return list(merged.values())


def fetch_search_page(url: str, timeout: int) -> str:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    response = requests.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.text


def bot_message(message: str) -> bool:
    """Send a message via Telegram bot."""
    try:
        bot_token = os.getenv("BOT_TOKEN")
        chat_id = os.getenv("CHAT_ID")
        if not bot_token or not chat_id:
            print("Bot token or chat ID not found in environment variables")
            return False

        response = requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            data={"chat_id": chat_id, "text": message},
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("ok"):
            print("Telegram message sent")
            return True

        print(f"Failed to send Telegram message: {payload}")
        return False
    except Exception as exc:
        print(f"Error sending Telegram message: {exc}")
        return False


def format_notification(page_name: str, post: ListingPost) -> str:
    parts = [
        f"New post detected on {page_name}",
        f"Title: {post.title}",
    ]
    if post.summary:
        parts.append(f"Summary: {post.summary}")
    parts.append(f"URL: {post.url}")
    return "\n".join(parts)


def handle_new_posts(page_name: str, new_posts: List[ListingPost]):
    lock_fd = acquire_listing_lock(timeout=30)
    if lock_fd is None:
        print("Could not acquire notification lock, skipping this batch")
        return

    try:
        if playsound is not None:
            playsound.playsound("media/alert.mp3")
        else:
            print("playsound is not installed; skipping audio alert")
        for post in new_posts:
            print(f"New post: {post.title} -> {post.url}")
            bot_message(format_notification(page_name, post))
    finally:
        release_listing_lock(lock_fd)


def randomized_wait(base_seconds: int) -> float:
    return max(7.0, base_seconds + random.uniform(-5.0, 5.0))


def resolve_runtime_config(
    page_name: str,
    url_override: Optional[str],
    poll_override: Optional[int],
    timeout_override: Optional[int],
) -> Dict[str, Any]:
    config = load_config(page_name) or {}
    if url_override:
        config["monitor_url"] = url_override
    if poll_override is not None:
        config["poll_seconds"] = max(7, poll_override)
    if timeout_override is not None:
        config["request_timeout"] = max(5, timeout_override)

    if not config.get("monitor_url"):
        raise ValueError(
            "No monitor URL configured. Run with --setup or pass --url once."
        )

    config.setdefault("poll_seconds", DEFAULT_POLL_SECONDS)
    config.setdefault("request_timeout", DEFAULT_REQUEST_TIMEOUT)

    if url_override or poll_override is not None or timeout_override is not None:
        save_config(
            page_name,
            config["monitor_url"],
            poll_seconds=config["poll_seconds"],
            request_timeout=config["request_timeout"],
        )

    return config


def run_single_check(page_name: str, config: Dict[str, Any], baseline_if_empty: bool) -> List[ListingPost]:
    html = fetch_search_page(config["monitor_url"], timeout=config["request_timeout"])
    posts = extract_posts_from_html(html, config["monitor_url"])
    if not posts:
        raise RuntimeError("No listing posts were detected in the fetched HTML.")

    state = load_state(page_name)
    known_post_ids = set(state["known_post_ids"])

    if baseline_if_empty and not known_post_ids:
        known_post_ids.update(post.post_id for post in posts)
        save_state(page_name, posts, known_post_ids)
        print(f"Initialized baseline with {len(posts)} posts for '{page_name}'")
        return []

    new_posts = [post for post in posts if post.post_id not in known_post_ids]
    known_post_ids.update(post.post_id for post in posts)
    save_state(page_name, posts, known_post_ids)
    return new_posts


def test_mode(page_name: str, config: Dict[str, Any]):
    html = fetch_search_page(config["monitor_url"], timeout=config["request_timeout"])
    posts = extract_posts_from_html(html, config["monitor_url"])
    if not posts:
        raise RuntimeError("No listing posts were detected in the fetched HTML.")

    print(f"Detected {len(posts)} posts")
    for post in posts[:10]:
        print(f"- {post.post_id}: {post.title}")
        print(f"  {post.url}")
        if post.summary:
            print(f"  {post.summary}")


def main(page_name: str, url_override: Optional[str], poll_override: Optional[int], timeout_override: Optional[int]):
    config = resolve_runtime_config(page_name, url_override, poll_override, timeout_override)
    print(f"Monitoring {page_name}")
    print(f"URL: {config['monitor_url']}")

    cycle = 0
    while True:
        cycle += 1
        try:
            new_posts = run_single_check(page_name, config, baseline_if_empty=True)
            print(f"Cycle #{cycle}: detected {len(new_posts)} new posts")
            if new_posts:
                handle_new_posts(page_name, new_posts)
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print(f"Cycle #{cycle} failed: {exc}")

        wait_time = randomized_wait(config["poll_seconds"])
        print(f"Waiting {wait_time:.1f} seconds until next check...")
        time.sleep(wait_time)


def parse_arguments():
    parser = argparse.ArgumentParser(description="LeBonCoin HTML monitor")
    parser.add_argument(
        "-p",
        "--page",
        type=str,
        required=True,
        help="Page name to monitor (stores config/state under pages/<page>)",
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="Run URL-based setup for this page",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Fetch once and print the posts detected in the HTML",
    )
    parser.add_argument(
        "--url",
        type=str,
        help="Target search URL to monitor",
    )
    parser.add_argument(
        "--poll-seconds",
        type=int,
        help=f"Polling interval override (default {DEFAULT_POLL_SECONDS})",
    )
    parser.add_argument(
        "--request-timeout",
        type=int,
        help=f"HTTP timeout override (default {DEFAULT_REQUEST_TIMEOUT})",
    )
    return parser.parse_args()


if __name__ == "__main__":
    try:
        args = parse_arguments()
        if args.setup:
            setup_mode(args.page, args.url)
        else:
            config = resolve_runtime_config(
                args.page,
                args.url,
                args.poll_seconds,
                args.request_timeout,
            )
            if args.test:
                test_mode(args.page, config)
            else:
                main(
                    args.page,
                    args.url,
                    args.poll_seconds,
                    args.request_timeout,
                )
    except KeyboardInterrupt:
        print("\nMonitoring stopped by user")
    except SystemExit:
        raise
    except Exception as exc:
        print(f"Error: {exc}")
