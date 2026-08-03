#!/usr/bin/env python3
"""
Scrapmovie - Multi-site movie/series/anime scraper with CLI interface

Author: R4ven :)
Version: 2.2.0
License: MIT
"""

import cloudscraper
from bs4 import BeautifulSoup
import re
import time
import sys
from colorama import init, Fore, Back, Style
from concurrent.futures import ThreadPoolExecutor, as_completed

# Initialize colorama for cross-platform colored output
init(autoreset=True)

# ============================================================================
# CONFIGURATION
# ============================================================================

SITES = [
    {
        "nom": "FrenchStream",
        "domaine": "https://frenchstream.video",
        "formats_recherche": ["/search/{query}/"],
        "pattern_film": "/film/",
        "pattern_serie": "/serie/",
        "actif": True
    },
    {
        "nom": "Flixbaba",
        "domaine": "https://flixbaba.gd",
        "formats_recherche": ["/search?q={query}"],
        "pattern_film": "/movie/",
        "pattern_serie": "/tv/",
        "actif": True
    },

]

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def clean_text(text: str) -> str:
    """
    Clean text by removing newlines and extra spaces.

    Args:
        text: Raw text to clean

    Returns:
        Cleaned text with single spaces
    """
    text = text.replace('\n', ' ').replace('\r', ' ')
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def calculate_relevance(text: str, keywords: list) -> int:
    """
    Calculate relevance score based on keyword presence.

    Args:
        text: Text to analyze
        keywords: List of keywords to look for

    Returns:
        Number of keywords found in text
    """
    text = text.lower()
    return sum(1 for word in keywords if word in text)

def filter_by_language(text: str, selected_lang: str) -> bool:
    """
    Check if text matches the selected language preference.

    Args:
        text: Text to check
        selected_lang: 'vf', 'vo', or 'vostfr'

    Returns:
        True if text matches language preference, False otherwise
    """
    text = text.lower()
    has_vf = "vf" in text or "truefrench" in text
    has_vo = "vo" in text and "vostfr" not in text
    has_vostfr = "vostfr" in text

    # If no language indicator, accept by default
    if not (has_vf or has_vo or has_vostfr):
        return True

    if selected_lang == "vf":
        return has_vf
    elif selected_lang == "vo":
        return has_vo or has_vostfr
    elif selected_lang == "vostfr":
        return has_vostfr
    return True

def check_link_availability(url: str, scraper) -> bool:
    """
    Check if a link is accessible (returns status 200).

    Args:
        url: URL to check
        scraper: Cloudscraper instance

    Returns:
        True if link is available, False otherwise
    """
    try:
        response = scraper.get(url, timeout=5, allow_redirects=True)
        return response.status_code == 200
    except:
        return False

# ============================================================================
# SCRAPING FUNCTIONS
# ============================================================================

def search_site(site: dict, query: str, media_type: str, language: str, scraper) -> list:
    """
    Search a single site for the given query.

    Args:
        site: Site configuration dictionary
        query: Search query (movie/serie title)
        media_type: 'film', 'serie', or 'anime'
        language: 'vf', 'vo', or 'vostfr'
        scraper: Cloudscraper instance

    Returns:
        List of tuples (url, text, relevance_score)
    """
    results = []
    keywords = query.lower().split()

    for format_url in site["formats_recherche"]:
        formatted_query = query.replace(" ", "+")
        url_test = site["domaine"] + format_url.format(query=formatted_query)

        try:
            response = scraper.get(url_test, timeout=10)
            if response.status_code != 200:
                continue

            soup = BeautifulSoup(response.text, 'html.parser')
            all_links = soup.find_all('a')

            for link in all_links:
                href = link.get('href', '')
                text = clean_text(link.text.strip().lower())

                # Special handling for torrent sites
                if site.get("type") == "torrent":
                    if query.lower() in text and ("magnet" in href.lower() or "torrent" in href.lower()):
                        results.append((href, text, 0))
                    continue

                # Filter by media type
                type_correct = False
                if media_type == "film" and site["pattern_film"] in href:
                    type_correct = True
                elif media_type == "serie" and site["pattern_serie"] in href:
                    type_correct = True

                if not type_correct:
                    continue

                # Check if query matches
                if query.lower() in text or query.lower() in href.lower():
                    # Filter by language
                    if not filter_by_language(text, language):
                        continue

                    url = href if href.startswith('http') else site["domaine"] + href
                    relevance = calculate_relevance(text, keywords)
                    results.append((url, text, relevance))

            if results:
                break

        except Exception:
            continue

    return results

# ============================================================================
# DISPLAY FUNCTIONS
# ============================================================================

def print_header():
    """Print the application header."""
    print(Fore.CYAN + "╔" + "═" * 48 + "╗")
    print(Fore.CYAN + "║" + " " * 10 + Fore.YELLOW + "🎬 SCRAPMOVIE v2.2" + Fore.CYAN + " " * 23 + "║")
    print(Fore.CYAN + "║" + Fore.WHITE + " " * 8 + "Multi-site Movie/Search Scraper" + Fore.CYAN + " " * 6 + "║")
    print(Fore.CYAN + "╚" + "═" * 48 + "╝\n")

def print_summary(query: str, media_type: str, language: str):
    """Print search summary."""
    print(Fore.CYAN + "╔" + "═" * 48 + "╗")
    print(Fore.CYAN + "║" + Fore.GREEN + "📊 SEARCH SUMMARY" + Fore.CYAN + " " * 32 + "║")
    print(Fore.CYAN + "╠" + "═" * 48 + "╣")
    print(Fore.CYAN + "║" + Fore.WHITE + f" Title : {query}" + " " * (39 - len(query)) + Fore.CYAN + "║")
    print(Fore.CYAN + "║" + Fore.WHITE + f" Type  : {media_type}" + " " * (40 - len(media_type)) + Fore.CYAN + "║")
    print(Fore.CYAN + "║" + Fore.WHITE + f" Lang  : {language}" + " " * (40 - len(language)) + Fore.CYAN + "║")
    print(Fore.CYAN + "╚" + "═" * 48 + "╝\n")

def print_progress_bar(current: int, total: int, message: str = ""):
    """Print a progress bar."""
    bar_length = 20
    filled = int((current / total) * bar_length)
    bar = "█" * filled + "░" * (bar_length - filled)
    print(Fore.CYAN + "│" + Fore.WHITE + f" [{bar}] {current}/{total}" + Fore.CYAN + " " * 17 + "│")
    if message:
        print(Fore.CYAN + "│" + Fore.WHITE + f"   {message}" + " " * (44 - len(message)) + Fore.CYAN + "│")

def print_results(site_results: dict):
    """Print search results."""
    print(Fore.CYAN + "╔" + "═" * 48 + "╗")
    print(Fore.CYAN + "║" + Fore.GREEN + "🔍 RESULTS" + Fore.CYAN + " " * 38 + "║")
    print(Fore.CYAN + "╠" + "═" * 48 + "╣")

    for site_name, results in site_results.items():
        if results:
            print(Fore.CYAN + "║ " + Fore.GREEN + f"✅ {site_name}" + Fore.WHITE +
                  f" ({len(results)} result{'s' if len(results)>1 else ''})" +
                  " " * (38 - len(site_name) - len(str(len(results)))) + Fore.CYAN + "║")

            for i, (url, text, relevance) in enumerate(results[:10], 1):
                # Truncate URL if too long
                display_url = url[:45] + ("..." if len(url) > 45 else "")
                print(Fore.CYAN + "║   " + Fore.YELLOW + f"{i}." + Fore.CYAN + " " +
                      Fore.WHITE + display_url + " " * (48 - len(display_url) - 4) + Fore.CYAN + "║")

                if text and len(text) > 3:
                    display_text = text[:40] + ("..." if len(text) > 40 else "")
                    print(Fore.CYAN + "║      📝 " + Fore.WHITE + display_text +
                          " " * (46 - len(display_text)) + Fore.CYAN + "║")
        else:
            print(Fore.CYAN + "║ " + Fore.RED + f"❌ {site_name}" + Fore.WHITE +
                  " (No results)" + " " * (36 - len(site_name)) + Fore.CYAN + "║")

    print(Fore.CYAN + "╚" + "═" * 48 + "╝")

def print_stats(active_sites: int, total_results: int, verified: int, query: str):
    """Print final statistics."""
    print(Fore.CYAN + "\n╔" + "═" * 48 + "╗")
    print(Fore.CYAN + "║" + Fore.GREEN + "📊 STATISTICS" + Fore.CYAN + " " * 34 + "║")
    print(Fore.CYAN + "╠" + "═" * 48 + "╣")
    print(Fore.CYAN + "║" + Fore.WHITE + f" Active sites   : {active_sites}" + " " * (38 - len(str(active_sites))) + Fore.CYAN + "║")
    print(Fore.CYAN + "║" + Fore.WHITE + f" Links found    : {total_results}" + " " * (38 - len(str(total_results))) + Fore.CYAN + "║")
    print(Fore.CYAN + "║" + Fore.WHITE + f" Links verified : {verified}" + " " * (38 - len(str(verified))) + Fore.CYAN + "║")
    print(Fore.CYAN + "║" + Fore.WHITE + f" Search query   : {query}" + " " * (39 - len(query)) + Fore.CYAN + "║")
    print(Fore.CYAN + "╚" + "═" * 48 + "╝")

# ============================================================================
# MAIN FUNCTION
# ============================================================================

def main():
    """Main entry point for Scrapmovie."""

    # Display header
    print_header()

    # Get user input
    query = input(Fore.YELLOW + "📝  Movie/Series/Anime name : " + Style.RESET_ALL).strip()
    if not query:
        print(Fore.RED + "❌ Error: Query cannot be empty.")
        sys.exit(1)

    # Validate media type
    while True:
        media_type = input(Fore.YELLOW + "🎯  Type (film/serie/anime) : " + Style.RESET_ALL).strip().lower()
        if media_type in ["film", "serie", "anime"]:
            break
        print(Fore.RED + "   ❌ Invalid choice. Please enter film, serie, or anime.")

    # Validate language
    while True:
        language = input(Fore.YELLOW + "🌍  Language (vf/vo/vostfr) : " + Style.RESET_ALL).strip().lower()
        if language in ["vf", "vo", "vostfr"]:
            break
        print(Fore.RED + "   ❌ Invalid choice. Please enter vf, vo, or vostfr.")

    # Display summary
    print_summary(query, media_type, language)

    # Initialize scraper
    scraper = cloudscraper.create_scraper()

    # Get active sites
    active_sites = [site for site in SITES if site.get("actif", True)]
    total_sites = len(active_sites)

    if total_sites == 0:
        print(Fore.RED + "❌ Error: No active sites configured.")
        sys.exit(1)

    # Progress bar
    print(Fore.CYAN + "🔍 Searching...")
    print(Fore.CYAN + "┌" + "─" * 48 + "┐")

    # Search each site
    all_results = {}
    total_links_found = 0
    verified_links = 0

    for i, site in enumerate(active_sites, 1):
        # Update progress bar
        print_progress_bar(i, total_sites, f"Searching {site['nom']}...")

        # Search site
        results = search_site(site, query, media_type, language, scraper)

        if results:
            # Remove duplicates and sort by relevance
            seen = set()
            unique_results = []
            for url, text, relevance in results:
                if url not in seen:
                    seen.add(url)
                    unique_results.append((url, text, relevance))

            unique_results.sort(key=lambda x: x[2], reverse=True)

            # Verify links (check if available)
            print_progress_bar(i, total_sites, f"Verifying links for {site['nom']}...")

            verified_results = []
            for url, text, relevance in unique_results[:15]:
                if check_link_availability(url, scraper):
                    verified_results.append((url, text, relevance))
                    verified_links += 1

            all_results[site["nom"]] = verified_results
            total_links_found += len(verified_results)
        else:
            all_results[site["nom"]] = []

    print(Fore.CYAN + "└" + "─" * 48 + "┘\n")

    # Display results
    print_results(all_results)

    # Display statistics
    print_stats(total_sites, total_links_found, verified_links, query)

    print(Fore.GREEN + "\n✨ Search complete. Thank you for using Scrapmovie!" + Style.RESET_ALL)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(Fore.YELLOW + "\n\n⚠️  Search cancelled by user.")
        sys.exit(0)
    except Exception as e:
        print(Fore.RED + f"\n❌ Error: {e}")
        sys.exit(1)
