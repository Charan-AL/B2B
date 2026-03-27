import requests
import logging
from typing import List
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _is_business_url(url: str) -> bool:
    """
    Check if URL is likely a real business website, not a directory/blog/listing.

    Args:
        url: URL to validate

    Returns:
        True if URL appears to be a real business website
    """
    if not url:
        return False

    url_lower = url.lower()

    # Exclude known non-business domains and patterns
    exclude_patterns = [
        'google.com', 'maps.google', 'youtube.com', 'facebook.com', 'instagram.com',
        'linkedin.com', 'twitter.com', 'reddit.com', 'wikipedia.org', 'quora.com',
        'medium.com', 'substack.com', 'shopify.com', 'wordpress.com', 'wix.com',
        'yelp.com', 'foursquare.com', 'tripadvisor.com', 'glassdoor.com', 'indeed.com',
        'crunchbase.com', 'pitchbook.com', 'chambers.com',
        '/blog/', '/article/', '/news/', '/press/', '/post/',
        'blog.', '-blog-', 'directory', 'listing', 'catalog', 'yellowpages',
        'phonebook', 'database', 'registry',
    ]

    for pattern in exclude_patterns:
        if pattern in url_lower:
            return False

    # URL should have a domain structure that looks like a company website
    # (not a subdirectory of a listing site)
    parts = url_lower.split('/')
    domain = parts[2] if len(parts) > 2 else ''

    # Exclude obvious list/directory domains
    if any(term in domain for term in ['directory', 'listing', 'list-of', 'top-', 'best-', 'ranking']):
        return False

    return True


def find_leads(target_industry: str, num_results: int = 10) -> List[str]:
    """
    Find potential client websites based on target industry.
    Searches for real business websites, not directories or blogs.

    Args:
        target_industry: The industry to search for (e.g., 'law firms', 'restaurants')
        num_results: Number of results to return (default 10)

    Returns:
        List of website URLs of actual businesses
    """
    api_key = os.getenv('SERPAPI_API_KEY')

    if not api_key:
        logger.error("SERPAPI_API_KEY environment variable not set")
        return []

    try:
        logger.info(f"Searching for leads in industry: {target_industry}")

        search_queries = [
            f"{target_industry} companies",
            f"{target_industry} provider",
            f"{target_industry} service",
            f"professional {target_industry}",
            f"{target_industry} business",
        ]

        all_urls = set()

        for query in search_queries:
            try:
                params = {
                    'q': query,
                    'api_key': api_key,
                    'num': num_results * 2,
                    'engine': 'google'
                }

                response = requests.get('https://serpapi.com/search', params=params, timeout=10)
                response.raise_for_status()

                data = response.json()

                if 'organic_results' in data:
                    for result in data['organic_results']:
                        if 'link' in result:
                            url = result['link']
                            if _is_business_url(url):
                                all_urls.add(url)
                                if len(all_urls) >= num_results:
                                    break

                if 'knowledge_graph' in data and 'website' in data['knowledge_graph']:
                    website = data['knowledge_graph'].get('website')
                    if website and _is_business_url(website):
                        all_urls.add(website)

            except Exception as e:
                logger.warning(f"Error with query '{query}': {e}")
                continue

        urls_list = list(all_urls)[:num_results]
        logger.info(f"Found {len(urls_list)} unique business leads for {target_industry}")

        return urls_list

    except Exception as e:
        logger.error(f"Error finding leads: {e}")
        return []


def find_leads_bulk(target_industry: str, num_results: int = 250) -> List[str]:
    """
    Find a large number of potential client websites (Beast Mode).
    Uses multiple search queries to find real business websites.

    Args:
        target_industry: The industry to search for (e.g., 'law firms', 'restaurants')
        num_results: Number of results to return (default 250, max 250+)

    Returns:
        List of website URLs of actual businesses
    """
    api_key = os.getenv('SERPAPI_API_KEY')

    if not api_key:
        logger.error("SERPAPI_API_KEY environment variable not set")
        return []

    try:
        logger.info(f"Beast Mode: Searching for {num_results} leads in industry: {target_industry}")

        search_queries = [
            f"{target_industry} company",
            f"{target_industry} provider",
            f"{target_industry} service",
            f"{target_industry} business",
            f"professional {target_industry}",
            f"{target_industry} consultant",
            f"{target_industry} firm",
            f"{target_industry} agency",
            f"{target_industry} group",
            f"{target_industry} solutions"
        ]

        all_urls = set()
        results_per_query = max(25, num_results // len(search_queries))

        for query in search_queries:
            if len(all_urls) >= num_results:
                break

            try:
                params = {
                    'q': query,
                    'api_key': api_key,
                    'num': min(100, results_per_query * 2),
                    'engine': 'google'
                }

                response = requests.get('https://serpapi.com/search', params=params, timeout=15)
                response.raise_for_status()

                data = response.json()

                if 'organic_results' in data:
                    for result in data['organic_results']:
                        if len(all_urls) >= num_results:
                            break
                        if 'link' in result:
                            url = result['link']
                            if _is_business_url(url):
                                all_urls.add(url)

                if 'knowledge_graph' in data and 'website' in data['knowledge_graph']:
                    website = data['knowledge_graph'].get('website')
                    if website and _is_business_url(website):
                        all_urls.add(website)

                if 'related_searches' in data:
                    for related in data['related_searches'][:3]:
                        if len(all_urls) >= num_results:
                            break
                        related_query = related.get('query', '')
                        if related_query:
                            try:
                                related_params = {
                                    'q': related_query,
                                    'api_key': api_key,
                                    'num': 50,
                                    'engine': 'google'
                                }
                                related_response = requests.get('https://serpapi.com/search', params=related_params, timeout=15)
                                if related_response.status_code == 200:
                                    related_data = related_response.json()
                                    if 'organic_results' in related_data:
                                        for result in related_data['organic_results']:
                                            if len(all_urls) >= num_results:
                                                break
                                            if 'link' in result:
                                                url = result['link']
                                                if _is_business_url(url):
                                                    all_urls.add(url)
                            except:
                                pass

                logger.info(f"Query '{query}': Found {len(all_urls)} total unique URLs so far")

            except Exception as e:
                logger.warning(f"Error with query '{query}': {e}")
                continue

        urls_list = list(all_urls)[:num_results]
        logger.info(f"Beast Mode: Found {len(urls_list)} unique business leads for {target_industry}")

        return urls_list

    except Exception as e:
        logger.error(f"Error in Beast Mode lead finding: {e}")
        return []


def validate_and_clean_urls(urls: List[str]) -> List[str]:
    """
    Validate and clean a list of URLs.
    
    Args:
        urls: List of URLs to validate
        
    Returns:
        List of cleaned, valid URLs
    """
    cleaned_urls = []
    
    for url in urls:
        if not url:
            continue
        
        url = url.strip()
        
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        
        if len(url) > 2000:
            continue
        
        cleaned_urls.append(url)
    
    return cleaned_urls
